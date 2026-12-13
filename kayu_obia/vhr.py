"""OBIA profil `vhr` untuk GeoTIFF unggahan (RGB atau RGB-NIR): reproyeksi ke UTM bila perlu, tile 2048 px
bertumpang tindih, lalu hasil antar tile disatukan tanpa duplikasi.

Tanpa duplikasi: tiap piksel dimiliki tepat satu tile (inti tile = tile tanpa tumpang tindih). Tumpang tindih
hanya memberi konteks segmentasi/fitur. Poligon dibuat dari inti saja, lalu poligon sekelas yang bersinggungan
di batas inti disatukan (`poligon.satukan`).
"""

import json
import math
import time
from pathlib import Path

import numpy as np
import rasterio
import torch
from pyproj import CRS
from rasterio.enums import Resampling
from rasterio.vrt import WarpedVRT
from rasterio.warp import calculate_default_transform
from rasterio.windows import Window
from rasterio.windows import transform as transform_jendela

from kayu_obia import aturan as modul_aturan
from kayu_obia import poligon as modul_poligon
from kayu_obia.obia import jalankan_obia
from kayu_obia.perangkat import Pewaktu, pilih_perangkat
from kayu_obia.segmentasi import hitung_rentang

BAND_BAWAAN = {3: ["red", "green", "blue"], 4: ["red", "green", "blue", "nir"]}


def _perlu_reproyeksi(crs) -> bool:
    if crs is None:
        raise ValueError("GeoTIFF tanpa CRS tidak bisa diproses")
    c = CRS.from_user_input(crs)
    return not (c.is_projected and c.axis_info[0].unit_name in ("metre", "meter"))


def buka_metrik(src):
    """Dataset asli bila sudah proyeksi metrik; selain itu WarpedVRT ke UTM zona tengah citra (resolusi asli)."""
    if not _perlu_reproyeksi(src.crs):
        return src, False
    from rasterio.warp import transform_bounds

    b = transform_bounds(src.crs, "EPSG:4326", *src.bounds)
    epsg = modul_poligon.epsg_utm((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
    tf, w, h = calculate_default_transform(src.crs, f"EPSG:{epsg}", src.width, src.height, *src.bounds)
    vrt = WarpedVRT(src, crs=f"EPSG:{epsg}", transform=tf, width=w, height=h, resampling=Resampling.bilinear)
    return vrt, True


def skala_dn(dtype: str, contoh: np.ndarray) -> float:
    """Pembagi DN -> ~reflektansi. Aturan vhr memakai fitur bebas skala, jadi ini hanya untuk kerapian angka."""
    if dtype == "uint8":
        return 255.0
    if dtype in ("uint16", "int16"):
        p = float(np.percentile(contoh[contoh > 0], 99.9)) if (contoh > 0).any() else 10000.0
        return 10000.0 if p <= 12000 else p
    return 1.0


def daftar_tile(tinggi: int, lebar: int, ukuran: int, tumpang: int):
    """(jendela_baca, jendela_inti) per tile; inti tidak bertumpang tindih dan menutup seluruh citra."""
    for r0 in range(0, tinggi, ukuran):
        for c0 in range(0, lebar, ukuran):
            r1, c1 = min(r0 + ukuran, tinggi), min(c0 + ukuran, lebar)
            br0, bc0 = max(0, r0 - tumpang), max(0, c0 - tumpang)
            br1, bc1 = min(tinggi, r1 + tumpang), min(lebar, c1 + tumpang)
            yield Window(bc0, br0, bc1 - bc0, br1 - br0), Window(c0, r0, c1 - c0, r1 - r0)


def jalankan_vhr(
    path_citra: str | Path,
    keluar: str | Path,
    aturan: str | Path | dict = "vhr",
    urutan_band: list[str] | None = None,
    ukuran_tile: int = 2048,
    tumpang: int = 256,
    perangkat: str | None = None,
    cuplikan: bool = True,
) -> dict:
    t_mulai = time.perf_counter()
    dev = pilih_perangkat(perangkat)
    at = modul_aturan.muat_aturan(aturan)
    pw = Pewaktu(dev)
    keluar = Path(keluar)
    keluar.mkdir(parents=True, exist_ok=True)
    semua: list[modul_poligon.Poligon] = []
    with rasterio.open(path_citra) as src0:
        ds, direproyeksi = buka_metrik(src0)
        try:
            nb = urutan_band or BAND_BAWAAN.get(min(ds.count, 4))
            if nb is None or len(nb) > ds.count:
                raise ValueError(f"tidak bisa menebak urutan band untuk {ds.count} band; beri --band")
            idx_band = list(range(1, len(nb) + 1))
            ukuran_px = abs(ds.transform.a)
            # statistik global dari baca kasar (konsisten untuk semua tile)
            with pw.tahap("statistik"):
                f = max(1, int(math.ceil(max(ds.width, ds.height) / 2048)))
                kasar = ds.read(idx_band, out_shape=(len(nb), max(1, ds.height // f), max(1, ds.width // f)),
                                resampling=Resampling.nearest)
                msk_kasar = ds.read_masks(1, out_shape=kasar.shape[1:], resampling=Resampling.nearest) > 0
                pembagi = skala_dn(str(kasar.dtype), kasar)
                xk = torch.as_tensor(kasar.astype(np.float32) / pembagi, device=dev)
                vk = torch.as_tensor(msk_kasar & (kasar > 0).any(0), device=dev)
                rentang = hitung_rentang(xk, vk)
                tampak = [i for i, n in enumerate(nb) if n in ("red", "green", "blue")] or [0]
                kc = xk[tampak].mean(0)[vk]
                kec_acuan = float(kc.median()) if kc.numel() else 1.0
            n_tile = 0
            for baca, inti in daftar_tile(ds.height, ds.width, ukuran_tile, tumpang):
                with pw.tahap("baca_tile"):
                    arr = ds.read(idx_band, window=baca).astype(np.float32) / pembagi
                    valid = (ds.read_masks(1, window=baca) > 0) & (arr > 0).any(0)
                if valid.mean() < 0.01:
                    continue
                n_tile += 1
                hasil = jalankan_obia(
                    arr, nb, ukuran_px, at, dev, valid=valid, rentang=rentang, pewaktu=pw,
                    kecerahan_acuan=kec_acuan,
                )
                with pw.tahap("poligon"):
                    milik = np.zeros(arr.shape[1:], bool)
                    r0 = int(inti.row_off - baca.row_off)
                    c0 = int(inti.col_off - baca.col_off)
                    milik[r0 : r0 + int(inti.height), c0 : c0 + int(inti.width)] = True
                    milik &= valid
                    semua += modul_poligon.raster_ke_poligon(
                        hasil.kelas_piksel, hasil.skor_piksel, hasil.klas.nama_kelas,
                        transform_jendela(baca, ds.transform), at["kelas_keluaran"], masker_milik=milik,
                    )
            with pw.tahap("satukan"):
                pol = modul_poligon.satukan(semua)
                luas_min = float(at.get("luas_min_m2", 0.0))
                pol = [p for p in pol if p.luas_m2 >= luas_min]
                fc = modul_poligon.ke_geojson(pol, ds.crs, at.get("label_keluaran"))
                modul_poligon.tulis_geojson(fc, keluar / "tumpukan_kayu.geojson")
            if cuplikan:
                with pw.tahap("cuplikan"):
                    _cuplikan(ds, idx_band, nb, pol, keluar / "cuplikan.png")
            ringkasan = {
                "citra": str(path_citra),
                "crs_proses": str(ds.crs),
                "direproyeksi": direproyeksi,
                "ukuran_piksel_m": ukuran_px,
                "ukuran_px": [ds.width, ds.height],
                "band": nb,
                "jumlah_tile": n_tile,
                "jumlah_poligon": len(fc["features"]),
                "perangkat": str(dev),
                "waktu_detik": pw.ringkas(),
                "total_detik": round(time.perf_counter() - t_mulai, 3),
                "profil": at["profil"],
            }
        finally:
            if direproyeksi:
                ds.close()
    (keluar / "ringkasan.json").write_text(json.dumps(ringkasan, indent=2, ensure_ascii=False), encoding="utf-8")
    return ringkasan


def _cuplikan(ds, idx_band, nb, pol, path: Path, maks_px: int = 1600) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    f = max(1, int(math.ceil(max(ds.width, ds.height) / maks_px)))
    rgb_idx = [idx_band[nb.index(n)] for n in ("red", "green", "blue") if n in nb]
    arr = ds.read(rgb_idx, out_shape=(len(rgb_idx), ds.height // f, ds.width // f)).astype(np.float32)
    lo, hi = np.percentile(arr[arr > 0], [2, 98]) if (arr > 0).any() else (0, 1)
    rgb = np.clip((arr - lo) / max(hi - lo, 1e-6), 0, 1).transpose(1, 2, 0)
    b = ds.bounds
    fig, ax = plt.subplots(figsize=(10, 10 * ds.height / max(ds.width, 1)))
    ax.imshow(rgb, extent=(b.left, b.right, b.bottom, b.top))
    for p in pol:
        for g in getattr(p.geom, "geoms", [p.geom]):
            x, y = g.exterior.xy
            ax.plot(x, y, color="cyan", lw=1.2)
    ax.set_title(f"Tumpukan kayu terdeteksi: {len(pol)}")
    ax.set_axis_off()
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)
