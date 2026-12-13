"""Analisis per sel dari komposit nasional: bukaan baru (dNDVI) -> OBIA profil `sentinel2` -> kandidat TPn/TPK.

Komposit acuan dan kini (COG int16 reflektansi x 10000, grid UTM 10 m yang sama) dibaca per tile 2048 px dengan
tumpang tindih 256 px. Tile tanpa piksel bukaan baru dilewati (jalur cepat; mayoritas hutan utuh). Poligon
hanya dari inti tile x bujur sangkar sel (tanpa duplikat antar tile/sel), disatukan, lalu diberi atribut konteks:
kawasan hutan (fungsi), PBPH, kabupaten/provinsi. Kandidat di luar kawasan hutan TIDAK dibuang, hanya ditandai.

Hasil per sel: hasil/sel/{sel}.gpkg + {sel}.json; nasional: `gabung()` -> hasil/kandidat_2026.gpkg
(lapisan kandidat, ringkasan_sel) + ringkasan_provinsi.csv.
"""

import json
import logging
import math
import os
import signal
import subprocess
import time
from pathlib import Path

import numpy as np
import rasterio
import shapely
import torch
from pyproj import Transformer
from rasterio.enums import Resampling
from rasterio.features import rasterize
from rasterio.windows import transform as transform_jendela

from kayu_obia import aturan as modul_aturan
from kayu_obia import nasional
from kayu_obia import poligon as modul_poligon
from kayu_obia.fitur import peta_indeks
from kayu_obia.obia import jalankan_obia, masker_dari_syarat
from kayu_obia.perangkat import Pewaktu
from kayu_obia.segmentasi import hitung_rentang
from kayu_obia.sentinel2 import BAND
from kayu_obia.vhr import daftar_tile

log = logging.getLogger("kayu_obia.analisis")

POLA_TRAINING = "ffg sp2c train"


# ---------------------------------------------------------------- pemilihan perangkat


def training_berjalan() -> bool:
    r = subprocess.run(["pgrep", "-f", POLA_TRAINING], capture_output=True, text=True)
    return r.returncode == 0 and bool(r.stdout.strip())


def vram_bebas_gb() -> float:
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=30)
        return min(float(x) for x in r.stdout.split()) / 1024
    except (OSError, ValueError, subprocess.SubprocessError):
        return 0.0


def pilih_perangkat_aman(min_vram_gb: float = 16.0) -> torch.device:
    """cuda hanya bila training forecast_fire sudah tidak ada DAN VRAM bebas >= min_vram_gb; selain itu cpu.
    KAYU_PERANGKAT=cpu memaksa cpu. CUDA tidak disentuh sama sekali selama syarat belum terpenuhi."""
    if os.environ.get("KAYU_PERANGKAT", "").startswith("cpu"):
        return torch.device("cpu")
    if training_berjalan():
        return torch.device("cpu")
    if vram_bebas_gb() < min_vram_gb:
        return torch.device("cpu")
    return torch.device("cuda")


# ---------------------------------------------------------------- baca komposit


def _baca(ds, jendela=None, out_shape=None) -> torch.Tensor:
    arr = ds.read(window=jendela, out_shape=out_shape, resampling=Resampling.nearest)
    x = arr.astype(np.float32) / 10000.0
    x[arr == nasional.NODATA] = np.nan
    return torch.from_numpy(x)


def analisis_sel(sid: str, akar: Path = nasional.AKAR, aturan="sentinel2", perangkat: torch.device | None = None,
                 ukuran_tile: int = 2048, tumpang: int = 256, tanggal: str | None = None,
                 sumber: str | None = None) -> dict:
    """tanggal/sumber: tanggal deteksi dan adegan sumber untuk riwayat kejadian (bawaan: hari ini, komposit awal)."""
    t0 = time.perf_counter()
    dev = perangkat or torch.device("cpu")
    at = modul_aturan.muat_aturan(aturan)
    cfg = at.get("sentinel2", {})
    pw = Pewaktu(dev)
    sel = nasional.sel_dari_id(sid)
    p_a = akar / "komposit" / nasional.PERIODE_ACUAN / f"{sid}.tif"
    p_k = akar / "komposit" / nasional.PERIODE_KINI / f"{sid}.tif"
    nb = list(BAND)
    semua: list[modul_poligon.Poligon] = []
    n_tile = n_lewat = 0
    px_baru = px_valid = 0
    with rasterio.open(p_a) as da, rasterio.open(p_k) as dk:
        if da.transform != dk.transform or da.shape != dk.shape or da.crs != dk.crs:
            raise ValueError("grid komposit acuan dan kini berbeda")
        H, W, tr, crs = dk.height, dk.width, dk.transform, dk.crs
        ke_utm = Transformer.from_crs(4326, crs, always_xy=True).transform
        milik_sel = rasterize([(modul_poligon.ubah_geom(sel.poligon, ke_utm), 1)], out_shape=(H, W), transform=tr,
                              fill=0, dtype="uint8").astype(bool)
        with pw.tahap("statistik"):
            f = max(1, math.ceil(max(H, W) / 2048))
            xk = _baca(dk, out_shape=(len(nb), H // f, W // f))
            vk = torch.isfinite(xk).all(0)
            if int(vk.sum()) < 100:
                raise RuntimeError("komposit kini hampir kosong")
            rentang = hitung_rentang(xk, vk)
            kec_acuan = float(xk[[nb.index("red"), nb.index("green"), nb.index("blue")]].mean(0)[vk].median())
            rentang = (rentang[0].to(dev), rentang[1].to(dev))
            del xk, vk
        for baca, inti in daftar_tile(H, W, ukuran_tile, tumpang):
            nasional.tunggu_memori(nasional.CFG_BAWAAN["min_tersedia_gb"], nasional.CFG_BAWAAN["lanjut_tersedia_gb"])
            r0, c0 = int(baca.row_off), int(baca.col_off)
            h, w = int(baca.height), int(baca.width)
            milik = np.zeros((h, w), bool)
            ir, ic = int(inti.row_off) - r0, int(inti.col_off) - c0
            milik[ir: ir + int(inti.height), ic: ic + int(inti.width)] = True
            milik &= milik_sel[r0: r0 + h, c0: c0 + w]
            if not milik.any():
                continue
            with pw.tahap("baca"):
                ref = _baca(da, baca).to(dev)
                kini = _baca(dk, baca).to(dev)
            valid = torch.isfinite(ref).all(0) & torch.isfinite(kini).all(0)
            milik_t = torch.as_tensor(milik, device=dev)
            px_valid += int((valid & milik_t).sum())
            if not bool((valid & milik_t).any()):
                continue
            with pw.tahap("bukaan_baru"):
                ind_ref = peta_indeks(torch.nan_to_num(ref, nan=0.0), nb)
                ind_kini = peta_indeks(torch.nan_to_num(kini, nan=0.0), nb)
                dndvi = ind_ref["ndvi"] - ind_kini["ndvi"]
                peta = {**ind_kini, **{k: torch.nan_to_num(kini[i], nan=0.0) for i, k in enumerate(nb)},
                        "ndvi_acuan": ind_ref["ndvi"], "dndvi": dndvi}
                baru = masker_dari_syarat(at.get("bukaan_baru", []), peta, valid.shape, dev) & valid
            nb_milik = int((baru & milik_t).sum())
            px_baru += nb_milik
            if nb_milik == 0:
                n_lewat += 1
                continue
            n_tile += 1
            k = max(3, int(round(float(cfg.get("jendela_kepadatan_m", 400)) / 10.0)) | 1)
            padat = torch.nn.functional.avg_pool2d(baru.float()[None, None], k, stride=1, padding=k // 2,
                                                   count_include_pad=False)[0, 0]
            tambahan = {"dndvi": dndvi, "ndvi_acuan": ind_ref["ndvi"], "frak_bukaan_baru": baru.float(),
                        "kepadatan_baru_sekitar": padat}
            kini_isi = torch.nan_to_num(kini, nan=0.0)
            del ref, ind_ref, ind_kini, peta
            hasil = jalankan_obia(
                kini_isi, nb, 10.0, at, dev, valid=valid, peta_tambahan=tambahan,
                kanal_segmentasi={"dndvi": float(cfg.get("bobot_dndvi_segmentasi", 2.0))}, rentang=rentang,
                pewaktu=pw, kecerahan_acuan=kec_acuan,
            )
            with pw.tahap("poligon"):
                lab = hasil.label2 if hasil.label2 is not None else hasil.label
                ft = hasil.fitur2 if hasil.fitur2 is not None else hasil.fitur
                atr = {"dndvi": dndvi.cpu().numpy()}
                for nama in ("kepadatan_baru_sekitar", "jarak_jalan_m", "frak_bukaan_sekitar"):
                    if nama in ft.nilai:
                        v = torch.nan_to_num(ft[nama].float(), posinf=float(at["konteks"].get("maks_jarak_m", 500)))
                        atr[nama] = v[lab].cpu().numpy()
                semua += modul_poligon.raster_ke_poligon(
                    hasil.kelas_piksel, hasil.skor_piksel, hasil.klas.nama_kelas, transform_jendela(baca, tr),
                    at["kelas_keluaran"], masker_milik=milik & valid.cpu().numpy(), atribut_piksel=atr,
                )
            del hasil, kini, kini_isi, tambahan, valid, baru
            if dev.type == "cuda":
                torch.cuda.empty_cache()
        with pw.tahap("satukan"):
            pol = modul_poligon.satukan(semua)
            pol = [p for p in pol if p.luas_m2 >= float(at.get("luas_min_m2", 0.0))]
            fc = modul_poligon.ke_geojson(pol, crs, at.get("label_keluaran"))
    with pw.tahap("atribut"):
        gdf = beri_atribut(fc, sel, akar)
        tanggal = tanggal or time.strftime("%Y-%m-%d", time.gmtime())
        gdf, kejadian = perbarui_riwayat(nasional.Status(akar / "status.sqlite"), sid, gdf, tanggal,
                                         sumber or f"komposit_{nasional.PERIODE_KINI}")
    keluar = akar / "hasil" / "sel"
    keluar.mkdir(parents=True, exist_ok=True)
    tmp = keluar / f"{sid}.tmp.gpkg"
    tmp.unlink(missing_ok=True)
    if len(gdf):
        gdf.to_file(tmp, layer="kandidat", driver="GPKG")
        os.replace(tmp, keluar / f"{sid}.gpkg")
    else:
        (keluar / f"{sid}.gpkg").unlink(missing_ok=True)
    ring = {
        "sel": sid, "jumlah_kandidat": len(gdf),
        "jumlah_dalam_kawasan": int(gdf["dalam_kawasan_hutan"].sum()) if len(gdf) else 0,
        "jumlah_dalam_pbph": int(gdf["dalam_pbph"].sum()) if len(gdf) else 0,
        "luas_bukaan_baru_ha": round(px_baru * 100 / 1e4, 2), "frak_valid_sel": round(px_valid / max(1, milik_sel.sum()), 4),
        "tile_dianalisis": n_tile, "tile_tanpa_bukaan": n_lewat, "perangkat": str(dev),
        "kejadian": kejadian,
        "waktu_detik": pw.ringkas(), "total_detik": round(time.perf_counter() - t0, 1),
    }
    (keluar / f"{sid}.json").write_text(json.dumps(ring, indent=2, ensure_ascii=False), encoding="utf-8")
    return ring


def perbarui_riwayat(st: nasional.Status, sid: str, gdf, tanggal: str, sumber: str):
    """Riwayat kejadian per kandidat (pola EWS): kandidat yang beririsan kandidat aktif sebelumnya -> BERLANJUT,
    selain itu BARU; kandidat aktif yang tidak muncul lagi -> HILANG. Baris lama tidak dihapus; tiap transisi
    dicatat di riwayat_log. Menambah kolom kid, status_kejadian, tgl_terdeteksi, adegan_sumber ke gdf."""
    from kayu_obia.harian import pasang_skema

    pasang_skema(st)
    aktif = st.baris("select kid, wkt, tgl_terdeteksi, adegan_sumber from riwayat where sel=? and "
                     "status in ('BARU','BERLANJUT')", (sid,))
    g_aktif = [shapely.from_wkt(r["wkt"]) for r in aktif]
    pohon = shapely.STRtree(g_aktif) if g_aktif else None
    kena: set[int] = set()
    kid, status, tgl, src = [], [], [], []
    per_prov: dict[str, int] = {}
    for i, row in enumerate(gdf.itertuples()):
        hit = [] if pohon is None else [int(j) for j in pohon.query(row.geometry, predicate="intersects")]
        if hit:
            for j in hit:
                if j not in kena:
                    kena.add(j)
                    st.ubah("update riwayat set status='BERLANJUT', tgl_terakhir=?, skor=? where kid=?",
                            (tanggal, float(row.skor), aktif[j]["kid"]))
                    st.ubah("insert into riwayat_log values (?,?,?,?)", (aktif[j]["kid"], tanggal, "BERLANJUT", sumber))
            a = aktif[hit[0]]
            kid.append(a["kid"])
            status.append("BERLANJUT")
            tgl.append(a["tgl_terdeteksi"])
            src.append(a["adegan_sumber"])
        else:
            cur = st.db.execute(
                "insert into riwayat(sel, status, tgl_terdeteksi, tgl_terakhir, adegan_sumber, skor, luas_m2, lon, lat,"
                " fungsi_kawasan, pbph, kabupaten, provinsi, wkt) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (sid, "BARU", tanggal, tanggal, sumber, float(row.skor), float(row.luas_m2), float(row.lon),
                 float(row.lat), row.fungsi_kawasan, row.pbph if isinstance(row.pbph, str) else None,
                 row.kabupaten if isinstance(row.kabupaten, str) else None,
                 row.provinsi if isinstance(row.provinsi, str) else None, row.geometry.wkt))
            k = cur.lastrowid
            st.ubah("insert into riwayat_log values (?,?,?,?)", (k, tanggal, "BARU", sumber))
            kid.append(k)
            status.append("BARU")
            tgl.append(tanggal)
            src.append(sumber)
            p = row.provinsi if isinstance(row.provinsi, str) else "?"
            per_prov[p] = per_prov.get(p, 0) + 1
    hilang = 0
    for j, a in enumerate(aktif):
        if j not in kena:
            hilang += 1
            st.ubah("update riwayat set status='HILANG', tgl_hilang=? where kid=?", (tanggal, a["kid"]))
            st.ubah("insert into riwayat_log values (?,?,?,?)", (a["kid"], tanggal, "HILANG", sumber))
    gdf = gdf.copy()
    gdf["kid"] = kid
    gdf["status_kejadian"] = status
    gdf["tgl_terdeteksi"] = tgl
    gdf["adegan_sumber"] = src
    ringkas = {"BARU": status.count("BARU"), "BERLANJUT": status.count("BERLANJUT"), "HILANG": hilang,
               "BARU_per_provinsi": per_prov}
    return gdf, ringkas


def beri_atribut(fc: dict, sel: nasional.Sel, akar: Path):
    """GeoDataFrame kandidat + atribut kawasan hutan, PBPH, kabupaten/provinsi (dari titik pusat poligon)."""
    import geopandas as gpd

    kolom = ["sel", "wilayah", "kelas", "label", "skor", "luas_m2", "panjang_m", "lebar_m", "dndvi",
             "kepadatan_baru_sekitar", "jarak_jalan_m", "frak_bukaan_sekitar", "fungsi_kawasan", "kode_fungsi",
             "dalam_kawasan_hutan", "pbph", "dalam_pbph", "kabupaten", "provinsi", "lon", "lat"]
    if not fc["features"]:
        return gpd.GeoDataFrame(columns=[*kolom, "geometry"], geometry="geometry", crs=4326)
    gdf = gpd.GeoDataFrame.from_features(fc["features"], crs=4326)
    titik = gdf.representative_point()
    gdf["lon"], gdf["lat"] = titik.x.round(6), titik.y.round(6)
    vg = akar / "data" / "vektor.gpkg"
    bbox = tuple(np.array(sel.poligon.buffer(0.02).bounds))
    tp = gpd.GeoDataFrame({"i": range(len(gdf))}, geometry=titik.values, crs=4326)

    def gabung(layer, ambil: dict):
        try:
            v = gpd.read_file(vg, layer=layer, bbox=bbox)
        except Exception as e:  # noqa: BLE001
            log.warning("baca %s gagal: %s", layer, e)
            v = None
        hasil = {k: [None] * len(gdf) for k in ambil}
        if v is not None and len(v):
            j = gpd.sjoin(tp, v, predicate="within", how="inner").drop_duplicates("i")
            for k, sumber in ambil.items():
                for i, x in zip(j["i"], j[sumber], strict=True):
                    hasil[k][i] = x
        return hasil

    kh = gabung("kawasan_hutan", {"kode_fungsi": "fungsi", "fungsi_kawasan": "nama_fungsi"})
    pb = gabung("pbph", {"pbph": "nama"})
    kb = gabung("kabupaten", {"kabupaten": "kabupaten", "provinsi": "provinsi"})
    for d in (kh, pb, kb):
        for k, v in d.items():
            gdf[k] = v
    gdf["dalam_kawasan_hutan"] = gdf["kode_fungsi"].notna()
    gdf["fungsi_kawasan"] = gdf["fungsi_kawasan"].fillna("APL/non-kawasan")
    gdf["dalam_pbph"] = gdf["pbph"].notna()
    gdf["sel"] = sel.id
    st = nasional.Status(akar / "status.sqlite")
    r = st.baris("select wilayah, provinsi from sel where sel=?", (sel.id,))
    gdf["wilayah"] = r[0]["wilayah"] if r else None
    if r:
        gdf["provinsi"] = gdf["provinsi"].fillna(r[0]["provinsi"])
    for k in kolom:
        if k not in gdf:
            gdf[k] = None
    return gdf[[*kolom, "geometry"]]


# ---------------------------------------------------------------- gabung nasional


def gabung(akar: Path = nasional.AKAR, nama: str = "kandidat_2026.gpkg") -> dict:
    """Satukan hasil per sel -> GeoPackage nasional (kandidat + ringkasan_sel) dan ringkasan_provinsi.csv."""
    import geopandas as gpd
    import pandas as pd

    folder = akar / "hasil" / "sel"
    bagian = [gpd.read_file(p, layer="kandidat") for p in sorted(folder.glob("E*.gpkg")) if ".tmp." not in p.name]
    bagian = [b for b in bagian if len(b)]
    st = nasional.Status(akar / "status.sqlite")
    sel_df = pd.DataFrame([dict(r) for r in st.baris(
        "select s.sel, s.wilayah, s.provinsi, s.urut, s.luas_kh_km2, s.luas_produksi_km2, s.luas_pbph_km2, "
        "a.status status_2025, k.status status_2026, a.pesan pesan_unduh, n.status status_analisis, n.n_kandidat, "
        "n.perangkat, n.detik detik_analisis from sel s left join unduh a on a.sel=s.sel and a.periode=? "
        "left join unduh k on k.sel=s.sel and k.periode=? left join analisis n on n.sel=s.sel",
        (nasional.PERIODE_ACUAN, nasional.PERIODE_KINI))])
    tujuan = akar / "hasil" / nama
    tmp = tujuan.with_suffix(".tmp.gpkg")
    tmp.unlink(missing_ok=True)
    if bagian:
        semua = pd.concat(bagian, ignore_index=True)
        semua.insert(0, "id", range(1, len(semua) + 1))
        semua = gpd.GeoDataFrame(semua, geometry="geometry", crs=4326)
    else:
        semua = gpd.GeoDataFrame(columns=["id", "geometry"], geometry="geometry", crs=4326)
    semua.to_file(tmp, layer="kandidat", driver="GPKG")
    geom = [nasional.sel_dari_id(s).poligon for s in sel_df["sel"]]
    gpd.GeoDataFrame(sel_df, geometry=geom, crs=4326).to_file(tmp, layer="ringkasan_sel", driver="GPKG")
    try:
        rw = pd.DataFrame([dict(r) for r in st.baris("select * from riwayat")])
    except Exception:  # noqa: BLE001 - tabel riwayat belum ada
        rw = pd.DataFrame()
    if len(rw):
        g_rw = shapely.from_wkt(rw.pop("wkt").to_numpy())
        gpd.GeoDataFrame(rw, geometry=g_rw, crs=4326).to_file(tmp, layer="riwayat", driver="GPKG")
    if len(semua):
        prov = semua.groupby(semua["provinsi"].fillna("?")).agg(
            jumlah_kandidat=("id", "size"), dalam_kawasan=("dalam_kawasan_hutan", "sum"),
            dalam_pbph=("dalam_pbph", "sum"), luas_ha=("luas_m2", lambda x: round(x.sum() / 1e4, 1)),
            jumlah_sel=("sel", "nunique")).reset_index()
    else:
        prov = pd.DataFrame(columns=["provinsi", "jumlah_kandidat"])
    os.replace(tmp, tujuan)
    prov.to_csv(akar / "hasil" / "ringkasan_provinsi.csv", index=False)
    sel_df.to_csv(akar / "hasil" / "ringkasan_sel.csv", index=False)
    return {"kandidat": len(semua), "sel_berhasil": len(bagian), "berkas": str(tujuan)}


# ---------------------------------------------------------------- pekerja


_BERHENTI = False


def _sinyal(signum, _frame):
    global _BERHENTI
    _BERHENTI = True


def jalankan_analisis(akar: Path = nasional.AKAR, terus: bool = True, jeda: int = 300, gabung_tiap: int = 10,
                      hanya: list[str] | None = None, min_vram_gb: float = 16.0) -> int:
    """Analisis sel yang kedua komposisinya selesai. Perangkat dipilih ulang per sel (cpu selama training)."""
    signal.signal(signal.SIGTERM, _sinyal)
    st = nasional.Status(akar / "status.sqlite")
    st.ubah("update analisis set status='antre' where status='proses'")
    n = 0
    sejak_gabung = 0
    while not _BERHENTI:
        if (akar / "BERHENTI_ANALISIS").exists():
            break
        siap = [s for s in st.siap_analisis() if not hanya or s in hanya]
        if not siap:
            if sejak_gabung:
                log.info("gabung nasional: %s", gabung(akar))
                sejak_gabung = 0
            if not terus or st.unduh_tersisa() == 0:
                break
            time.sleep(jeda)
            continue
        sid = siap[0]
        dev = pilih_perangkat_aman(min_vram_gb)
        st.tandai_analisis(sid, "proses", perangkat=str(dev))
        from kayu_obia.harian import kunci

        try:
            with kunci(akar, f"sel-{sid}"):  # tidak bertumpuk dengan pembaruan harian sel yang sama
                try:
                    r = analisis_sel(sid, akar, perangkat=dev)
                except torch.cuda.OutOfMemoryError:
                    log.warning("analisis %s: VRAM habis, ulang di cpu", sid)
                    torch.cuda.empty_cache()
                    dev = torch.device("cpu")
                    r = analisis_sel(sid, akar, perangkat=dev)
            st.tandai_analisis(sid, "selesai", n_kandidat=r["jumlah_kandidat"], detik=r["total_detik"], pesan=None,
                               perangkat=str(dev))
            log.info("analisis %s: %d kandidat (%s, %.0f dtk)", sid, r["jumlah_kandidat"], dev, r["total_detik"])
        except Exception as e:  # noqa: BLE001
            log.exception("analisis %s gagal", sid)
            st.tandai_analisis(sid, "gagal", pesan=f"{type(e).__name__}: {str(e)[:300]}")
        n += 1
        sejak_gabung += 1
        if sejak_gabung >= gabung_tiap:
            log.info("gabung nasional: %s", gabung(akar))
            sejak_gabung = 0
    if sejak_gabung:
        log.info("gabung nasional: %s", gabung(akar))
    return n
