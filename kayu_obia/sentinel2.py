"""Penapisan Sentinel-2 L2A (STAC Earth Search, COG publik): kandidat bukaan TPn/TPK baru.

Alur:
1. AOI (GeoJSON/bbox) -> grid UTM 10 m.
2. Cari adegan L2A di dua rentang (acuan dan kini), satu adegan per (akuisisi, petak MGRS).
3. Baca SCL dulu (murah) untuk menilai fraksi jernih di AOI; pilih adegan terjernih.
4. Baca band (blue, green, red, nir, swir16, swir22) hanya sebatas AOI (WarpedVRT pada COG, jendela),
   simpan ke cache npz di data/cache/s2 agar tidak diunduh ulang.
5. Masker awan SCL (+ pelebaran), komposit median per rentang (torch.nanmedian).
6. Bukaan baru = hutan di acuan, terbuka di kini (dNDVI); lalu OBIA profil `sentinel2`.

Pola baca dan pengaturan GDAL mengikuti ews_devegetasi (pembaca.py/katalog.py).
"""

import hashlib
import json
import logging
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from pathlib import Path

GDAL_BAWAAN = {
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
    "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif,.tiff",
    "GDAL_HTTP_MULTIPLEX": "YES",
    "GDAL_HTTP_VERSION": "2",
    "GDAL_HTTP_MERGE_CONSECUTIVE_RANGES": "YES",
    "GDAL_INGESTED_BYTES_AT_OPEN": "32768",
    "VSI_CACHE": "TRUE",
    "CPL_VSIL_CURL_CACHE_SIZE": str(256 * 1024 * 1024),
    "GDAL_HTTP_MAX_RETRY": "3",
    "GDAL_HTTP_RETRY_DELAY": "2",
    "GDAL_HTTP_TIMEOUT": "60",
    "GDAL_HTTP_CONNECTTIMEOUT": "15",
}
for _k, _v in GDAL_BAWAAN.items():
    os.environ.setdefault(_k, _v)

import numpy as np  # noqa: E402
import rasterio  # noqa: E402
import shapely  # noqa: E402
import torch  # noqa: E402
from affine import Affine  # noqa: E402
from pyproj import Transformer  # noqa: E402
from rasterio.enums import Resampling  # noqa: E402
from rasterio.vrt import WarpedVRT  # noqa: E402
from shapely.geometry import box, mapping, shape  # noqa: E402

from kayu_obia import aturan as modul_aturan  # noqa: E402
from kayu_obia import poligon as modul_poligon  # noqa: E402
from kayu_obia.fitur import peta_indeks  # noqa: E402
from kayu_obia.obia import jalankan_obia, masker_dari_syarat  # noqa: E402
from kayu_obia.perangkat import Pewaktu, pilih_perangkat  # noqa: E402

log = logging.getLogger(__name__)

BAND = ("blue", "green", "red", "nir", "swir16", "swir22")
BAND_10M = {"blue", "green", "red", "nir"}
URL_STAC = "https://earth-search.aws.element84.com/v1"
KOLEKSI = "sentinel-2-l2a"
_HOST_S3 = re.compile(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]\.s3(\.[a-z0-9-]+)?\.amazonaws\.com")


# ---------------------------------------------------------------- AOI & grid


@dataclass
class Grid:
    crs: str
    transform: Affine
    width: int
    height: int
    aoi_wgs: shapely.Geometry

    @property
    def kunci(self) -> str:
        t = self.transform
        s = f"{self.crs}|{t.a:.3f}|{t.c:.3f}|{t.f:.3f}|{self.width}|{self.height}"
        return hashlib.sha1(s.encode()).hexdigest()[:12]

    @property
    def ukuran_piksel(self) -> float:
        return abs(self.transform.a)


def baca_aoi(aoi: str) -> shapely.Geometry:
    """AOI dari path GeoJSON (gabungan semua geometri) atau teks bbox 'minlon,minlat,maxlon,maxlat'."""
    p = Path(aoi)
    if p.is_file():
        data = json.loads(p.read_text(encoding="utf-8"))
        if data.get("type") == "FeatureCollection":
            geoms = [shape(f["geometry"]) for f in data["features"]]
        elif data.get("type") == "Feature":
            geoms = [shape(data["geometry"])]
        else:
            geoms = [shape(data)]
        return shapely.union_all(geoms)
    bagian = [float(x) for x in aoi.split(",")]
    if len(bagian) != 4:
        raise ValueError("AOI harus path GeoJSON atau bbox 'minlon,minlat,maxlon,maxlat'")
    return box(*bagian)


def buat_grid(aoi_wgs: shapely.Geometry, resolusi: float = 10.0) -> Grid:
    c = aoi_wgs.centroid
    epsg = modul_poligon.epsg_utm(c.x, c.y)
    ke_utm = Transformer.from_crs(4326, epsg, always_xy=True).transform
    minx, miny, maxx, maxy = modul_poligon.ubah_geom(aoi_wgs, ke_utm).bounds
    minx, miny = np.floor(minx / resolusi) * resolusi, np.floor(miny / resolusi) * resolusi
    maxx, maxy = np.ceil(maxx / resolusi) * resolusi, np.ceil(maxy / resolusi) * resolusi
    w, h = int(round((maxx - minx) / resolusi)), int(round((maxy - miny) / resolusi))
    return Grid(f"EPSG:{epsg}", Affine(resolusi, 0, minx, 0, -resolusi, maxy), w, h, aoi_wgs)


# ---------------------------------------------------------------- STAC


def href_aman(href: str) -> str:
    """s3:// -> https; hanya https ke bucket S3 publik yang diterima (lihat ews pembaca.href_aman)."""
    if href.startswith("s3://"):
        bucket, _, kunci = href.removeprefix("s3://").partition("/")
        href = f"https://{bucket}.s3.amazonaws.com/{kunci}"
    if any(c.isspace() or c == "\\" for c in href) or "#" in href or not href.startswith("https://"):
        raise ValueError("href aset ditolak")
    otoritas = href.removeprefix("https://").partition("/")[0]
    if "@" in otoritas or _HOST_S3.fullmatch(otoritas) is None:
        raise ValueError("href aset di luar host S3 yang diizinkan")
    return href


def cari_adegan(aoi_wgs, mulai: date, akhir: date, maks_awan: float, url: str = URL_STAC) -> list:
    from pystac_client import Client

    klien = Client.open(url, timeout=(10, 60))
    for jeda in (5, 15, 45, None):
        try:
            items = list(
                klien.search(
                    collections=[KOLEKSI], intersects=mapping(aoi_wgs),
                    datetime=f"{mulai.isoformat()}/{akhir.isoformat()}",
                    query={"eo:cloud_cover": {"lt": maks_awan}}, max_items=500,
                ).items()
            )
            break
        except Exception as e:  # noqa: BLE001 - jaringan/API: ulangi dengan jeda
            if jeda is None:
                raise
            log.warning("STAC gagal (%s); ulangi %s dtk", str(e)[:80], jeda)
            time.sleep(jeda)
    # satu adegan per (tanggal, petak MGRS): id tertinggi = pemrosesan terbaru
    per: dict = {}
    for it in items:
        kunci = (it.datetime.date() if it.datetime else None, it.properties.get("s2:mgrs_tile") or it.id)
        if kunci not in per or it.id > per[kunci].id:
            per[kunci] = it
    return sorted(per.values(), key=lambda it: it.datetime)


def _skala(item, kunci: str) -> tuple[float, float]:
    rb = (item.assets[kunci].extra_fields.get("raster:bands") or [{}])[0]
    skala = float(rb.get("scale", 0.0001))
    if (item.properties or {}).get("earthsearch:boa_offset_applied"):
        return skala, 0.0
    return skala, float(rb.get("offset", 0.0))


# ---------------------------------------------------------------- pembacaan jendela + cache


def _baca_ke_grid(href: str, grid: Grid, resampling: Resampling, ulang: int = 3) -> np.ndarray:
    """Baca satu aset COG ke grid (hanya blok yang beririsan AOI yang diambil lewat HTTP range)."""
    url = href_aman(href)
    for i in range(ulang + 1):
        try:
            with rasterio.open(url) as src, WarpedVRT(
                src, crs=grid.crs, transform=grid.transform, width=grid.width, height=grid.height,
                resampling=resampling, src_nodata=0, nodata=0,
            ) as vrt:
                return vrt.read(1)
        except rasterio.errors.RasterioIOError as e:
            if i == ulang:
                raise
            log.warning("baca COG gagal (%s), ulangi ke-%d", str(e)[:80], i + 1)
            time.sleep(3 * (i + 1))
    raise RuntimeError("tidak tercapai")


def _aman(fungsi, *arg):
    """Panggil fungsi baca; None bila tetap gagal setelah pengulangan (adegan dilewati, bukan menggagalkan job)."""
    try:
        return fungsi(*arg)
    except rasterio.errors.RasterioIOError as e:
        log.warning("adegan dilewati: %s", str(e)[:120])
        return None


class PembacaS2:
    def __init__(self, folder_cache: str | Path, paralel: int = 8):
        self.cache = Path(folder_cache)
        self.cache.mkdir(parents=True, exist_ok=True)
        self.paralel = paralel
        self.statistik = {"unduh": 0, "cache": 0}

    def _path(self, item, grid: Grid, jenis: str) -> Path:
        return self.cache / f"{item.id}_{grid.kunci}_{jenis}.npz"

    def scl(self, item, grid: Grid) -> np.ndarray:
        p = self._path(item, grid, "scl")
        if p.is_file():
            self.statistik["cache"] += 1
            return np.load(p)["scl"]
        arr = _baca_ke_grid(item.assets["scl"].href, grid, Resampling.nearest).astype(np.uint8)
        np.savez_compressed(p, scl=arr)
        self.statistik["unduh"] += 1
        return arr

    def band(self, item, grid: Grid) -> np.ndarray:
        """(6, H, W) uint16 DN (0 = nodata)."""
        p = self._path(item, grid, "band")
        if p.is_file():
            self.statistik["cache"] += 1
            return np.load(p)["dn"]
        rs = lambda k: Resampling.bilinear if k not in BAND_10M or grid.ukuran_piksel > 10 else Resampling.nearest  # noqa: E731
        with ThreadPoolExecutor(len(BAND)) as ex:
            arr = list(ex.map(lambda k: _baca_ke_grid(item.assets[k].href, grid, rs(k)), BAND))
        dn = np.stack(arr).astype(np.uint16)
        np.savez_compressed(p, dn=dn)
        self.statistik["unduh"] += 1
        return dn


def reflektansi(item, dn: np.ndarray) -> np.ndarray:
    hasil = np.empty(dn.shape, np.float32)
    for i, k in enumerate(BAND):
        s, o = _skala(item, k)
        hasil[i] = np.where(dn[i] == 0, np.nan, dn[i].astype(np.float32) * s + o)
    return hasil


# ---------------------------------------------------------------- komposit


def masker_jernih(scl: np.ndarray, valid_scl, pelebaran_px: int) -> np.ndarray:
    ok = np.isin(scl, list(valid_scl))
    if pelebaran_px > 0:
        from scipy import ndimage

        awan = np.isin(scl, [3, 8, 9, 10])
        awan = ndimage.binary_dilation(awan, iterations=pelebaran_px)
        ok &= ~awan
    return ok


def komposit(
    items: list, grid: Grid, pembaca: PembacaS2, cfg: dict, perangkat, pw: Pewaktu, nama: str
) -> tuple[torch.Tensor, torch.Tensor, list[dict]]:
    """Komposit median (6, H, W) dari adegan terjernih + masker valid + metadata adegan terpakai."""
    pel = int(round(cfg.get("pelebaran_awan_m", 40) / grid.ukuran_piksel))
    valid_scl = cfg.get("scl_valid", [4, 5, 6, 7, 11])
    with pw.tahap(f"{nama}_scl"):
        with ThreadPoolExecutor(pembaca.paralel) as ex:
            scls = list(ex.map(lambda it: _aman(pembaca.scl, it, grid), items))
    aoi_px = _masker_aoi(grid)
    nilai = []
    for it, s in zip(items, scls, strict=True):
        if s is None:
            continue
        jernih = masker_jernih(s, valid_scl, pel)
        frak = float((jernih & aoi_px).sum() / max(aoi_px.sum(), 1))
        nilai.append((frak, it, jernih))
    nilai.sort(key=lambda x: -x[0])
    pilih = [x for x in nilai if x[0] >= cfg.get("min_jernih", 0.3)][: int(cfg.get("maks_adegan", 6))]
    if not pilih:
        pilih = nilai[:1]
    if not pilih:
        raise RuntimeError(f"tidak ada adegan Sentinel-2 untuk rentang {nama}")
    with pw.tahap(f"{nama}_band"):
        with ThreadPoolExecutor(max(1, pembaca.paralel // 2)) as ex:
            dns = list(ex.map(lambda x: _aman(pembaca.band, x[1], grid), pilih))
        pilih = [p for p, d in zip(pilih, dns, strict=True) if d is not None]
        dns = [d for d in dns if d is not None]
        if not pilih:
            raise RuntimeError(f"semua adegan {nama} gagal dibaca")
    with pw.tahap(f"{nama}_komposit"):
        tumpuk = []
        for (frak, it, jernih), dn in zip(pilih, dns, strict=True):
            r = torch.as_tensor(reflektansi(it, dn), device=perangkat)
            m = torch.as_tensor(jernih, device=perangkat) & torch.isfinite(r).all(0)
            tumpuk.append(torch.where(m[None], r, torch.full_like(r, float("nan"))))
        st = torch.stack(tumpuk)  # (T, 6, H, W)
        med = torch.nanmedian(st, dim=0).values
        valid = torch.isfinite(med).all(0)
    meta = [
        {"id": it.id, "tanggal": it.datetime.date().isoformat(), "awan_adegan": it.properties.get("eo:cloud_cover"),
         "frak_jernih_aoi": round(frak, 4)}
        for frak, it, _ in pilih
    ]
    return med, valid, meta


def _masker_aoi(grid: Grid) -> np.ndarray:
    from rasterio.features import rasterize

    ke_utm = Transformer.from_crs(4326, grid.crs, always_xy=True).transform
    g = modul_poligon.ubah_geom(grid.aoi_wgs, ke_utm)
    return rasterize([(g, 1)], out_shape=(grid.height, grid.width), transform=grid.transform, fill=0,
                     dtype="uint8").astype(bool)


# ---------------------------------------------------------------- alur utama


def jalankan_sentinel2(
    aoi: str | shapely.Geometry,
    mulai: date,
    akhir: date,
    keluar: str | Path,
    acuan_mulai: date | None = None,
    acuan_akhir: date | None = None,
    aturan: str | Path | dict = "sentinel2",
    folder_cache: str | Path | None = None,
    perangkat: str | None = None,
    resolusi: float = 10.0,
    cuplikan: bool = True,
) -> dict:
    t0 = time.perf_counter()
    dev = pilih_perangkat(perangkat)
    at = modul_aturan.muat_aturan(aturan)
    cfg = at.get("sentinel2", {})
    pw = Pewaktu(dev)
    keluar = Path(keluar)
    keluar.mkdir(parents=True, exist_ok=True)
    aoi_wgs = baca_aoi(aoi) if isinstance(aoi, str) else aoi
    grid = buat_grid(aoi_wgs, resolusi)
    acuan_mulai = acuan_mulai or mulai.replace(year=mulai.year - 1)
    acuan_akhir = acuan_akhir or akhir.replace(year=akhir.year - 1)
    folder_cache = folder_cache or Path(__file__).resolve().parents[1] / "data" / "cache" / "s2"
    pembaca = PembacaS2(folder_cache, int(cfg.get("paralel", 8)))

    with pw.tahap("stac"):
        maks_awan = float(cfg.get("maks_awan_adegan", 80))
        it_acuan = cari_adegan(aoi_wgs, acuan_mulai, acuan_akhir, maks_awan, cfg.get("stac", URL_STAC))
        it_kini = cari_adegan(aoi_wgs, mulai, akhir, maks_awan, cfg.get("stac", URL_STAC))
    log.info("adegan acuan %d, kini %d", len(it_acuan), len(it_kini))
    ref, v_ref, meta_ref = komposit(it_acuan, grid, pembaca, cfg, dev, pw, "acuan")
    kini, v_kini, meta_kini = komposit(it_kini, grid, pembaca, cfg, dev, pw, "kini")

    with pw.tahap("bukaan_baru"):
        aoi_px = torch.as_tensor(_masker_aoi(grid), device=dev)
        valid = v_ref & v_kini & aoi_px
        nb = list(BAND)
        ind_ref = peta_indeks(torch.nan_to_num(ref, nan=0.0), nb)
        ind_kini = peta_indeks(torch.nan_to_num(kini, nan=0.0), nb)
        dndvi = ind_ref["ndvi"] - ind_kini["ndvi"]
        peta = {**ind_kini, **{k: torch.nan_to_num(kini[i], nan=0.0) for i, k in enumerate(nb)},
                "ndvi_acuan": ind_ref["ndvi"], "dndvi": dndvi}
        baru = masker_dari_syarat(at.get("bukaan_baru", []), peta, valid.shape, dev) & valid
        # kepadatan bukaan baru di sekitar (jendela ~400 m): TPn/TPK terpencil -> rendah; pembukaan lahan luas -> tinggi
        k = max(3, int(round(float(cfg.get("jendela_kepadatan_m", 400)) / grid.ukuran_piksel)) | 1)
        padat = torch.nn.functional.avg_pool2d(baru.float()[None, None], k, stride=1, padding=k // 2,
                                                count_include_pad=False)[0, 0]
        tambahan = {"dndvi": dndvi, "ndvi_acuan": ind_ref["ndvi"], "frak_bukaan_baru": baru.float(),
                    "kepadatan_baru_sekitar": padat}

    kini_isi = torch.where(valid[None], kini, torch.nan_to_num(kini, nan=0.0))
    hasil = jalankan_obia(
        kini_isi, nb, grid.ukuran_piksel, at, dev, valid=valid, peta_tambahan=tambahan,
        kanal_segmentasi={"dndvi": float(cfg.get("bobot_dndvi_segmentasi", 2.0))}, pewaktu=pw,
    )
    with pw.tahap("poligon"):
        dnd_np = dndvi.cpu().numpy()
        pol = modul_poligon.raster_ke_poligon(
            hasil.kelas_piksel, hasil.skor_piksel, hasil.klas.nama_kelas, grid.transform,
            at["kelas_keluaran"], luas_min_m2=float(at.get("luas_min_m2", 0.0)),
            masker_milik=valid.cpu().numpy(), atribut_piksel={"dndvi": dnd_np},
        )
        fc = modul_poligon.ke_geojson(pol, grid.crs, at.get("label_keluaran"))
        modul_poligon.tulis_geojson(fc, keluar / "kandidat.geojson")
        # semua bukaan baru (piksel) sebagai lapisan rujukan
        from kayu_obia.poligon import Poligon, ukur

        bb = []
        from rasterio.features import shapes

        for g, v in shapes(baru.cpu().numpy().astype(np.uint8), mask=baru.cpu().numpy(), transform=grid.transform):
            geom = shape(g)
            if geom.area >= 500:
                bb.append(Poligon(geom, "bukaan_baru", 1.0, *ukur(geom)))
        modul_poligon.tulis_geojson(modul_poligon.ke_geojson(bb, grid.crs), keluar / "bukaan_baru.geojson")
    if cuplikan:
        with pw.tahap("cuplikan"):
            gambar_cuplikan(ref, kini, dnd_np, hasil, pol, bb, grid, keluar / "cuplikan.png", valid.cpu().numpy())

    kelas_hitung = {}
    kp = hasil.kelas_piksel[valid.cpu().numpy()]
    for i, n in enumerate(hasil.klas.nama_kelas):
        kelas_hitung[n] = round(float((kp == i).sum()) * grid.ukuran_piksel**2 / 1e4, 2)
    ringkasan = {
        "aoi_bbox_wgs84": list(aoi_wgs.bounds),
        "crs_proses": grid.crs,
        "ukuran_px": [grid.width, grid.height],
        "rentang_acuan": [acuan_mulai.isoformat(), acuan_akhir.isoformat()],
        "rentang_kini": [mulai.isoformat(), akhir.isoformat()],
        "jumlah_adegan_ditemukan": {"acuan": len(it_acuan), "kini": len(it_kini)},
        "adegan_acuan": meta_ref,
        "adegan_kini": meta_kini,
        "frak_valid_aoi": round(float(valid.sum() / aoi_px.sum().clamp(min=1)), 4),
        "luas_bukaan_baru_ha": round(float(baru.sum()) * grid.ukuran_piksel**2 / 1e4, 2),
        "luas_per_kelas_ha": kelas_hitung,
        "jumlah_objek_tingkat1": hasil.fitur.n,
        "jumlah_kandidat": len(fc["features"]),
        "perangkat": str(dev),
        "cache": pembaca.statistik,
        "waktu_detik": pw.ringkas(),
        "total_detik": round(time.perf_counter() - t0, 3),
    }
    (keluar / "ringkasan.json").write_text(json.dumps(ringkasan, indent=2, ensure_ascii=False), encoding="utf-8")
    return ringkasan


def _rgb(x: torch.Tensor) -> np.ndarray:
    a = torch.nan_to_num(x[[2, 1, 0]], nan=0.0).cpu().numpy()
    lo, hi = np.nanpercentile(a[a > 0], [2, 98]) if (a > 0).any() else (0, 1)
    return np.clip((a - lo) / max(hi - lo, 1e-6), 0, 1).transpose(1, 2, 0)


def gambar_cuplikan(ref, kini, dndvi, hasil, pol, bukaan, grid: Grid, path: Path, valid_np=None) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    t = grid.transform
    ext = (t.c, t.c + grid.width * t.a, t.f + grid.height * t.e, t.f)
    fig, ax = plt.subplots(1, 3, figsize=(24, 8.6))
    ax[0].imshow(_rgb(ref), extent=ext)
    ax[0].set_title("Komposit acuan (RGB)")
    ax[1].imshow(_rgb(kini), extent=ext)
    ax[1].set_title("Komposit kini (RGB) + bukaan baru (kuning)")
    for p in bukaan:
        for g in getattr(p.geom, "geoms", [p.geom]):
            ax[1].plot(*g.exterior.xy, color="yellow", lw=0.6)
    cm = matplotlib.colormaps["magma"].copy()
    cm.set_bad("0.6")  # tanpa data (awan/di luar AOI): abu-abu
    dv = np.ma.masked_invalid(np.where(hasil.kelas_piksel >= 0, dndvi, np.nan))
    if valid_np is not None:
        dv = np.ma.masked_where(~valid_np, dv)
    im = ax[2].imshow(np.clip(dv, -0.2, 0.6), extent=ext, cmap=cm)
    ax[2].set_title(f"dNDVI + kandidat TPn/TPK (cyan, n={len(pol)})")
    for p in pol:
        for g in getattr(p.geom, "geoms", [p.geom]):
            ax[2].plot(*g.exterior.xy, color="cyan", lw=1.2)
    fig.colorbar(im, ax=ax[2], fraction=0.04)
    for a in ax:
        a.set_xticks([])
        a.set_yticks([])
    fig.tight_layout()
    fig.savefig(path, dpi=100)
    plt.close(fig)
