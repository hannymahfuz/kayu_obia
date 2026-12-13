"""Tes alur: OBIA pada adegan sintetis, VHR berubin (tanpa duplikasi), evaluasi, dan Sentinel-2 luring."""

import json

import numpy as np
import pytest
import torch
from shapely.geometry import box

from kayu_obia import aturan, obia, sintetis
from kayu_obia.evaluasi import cocokkan, evaluasi_berkas, evaluasi_geom
from kayu_obia.vhr import daftar_tile, jalankan_vhr


def test_daftar_tile_inti_menutup_tanpa_tumpang():
    hit = np.zeros((5000, 4100), int)
    for baca, inti in daftar_tile(5000, 4100, 2048, 256):
        r, c = int(inti.row_off), int(inti.col_off)
        hit[r : r + int(inti.height), c : c + int(inti.width)] += 1
        assert baca.row_off <= inti.row_off and baca.col_off <= inti.col_off
    assert (hit == 1).all()


def test_obia_sintetis_menemukan_tumpukan(adegan_kecil):
    at = aturan.muat_aturan("vhr")
    h = obia.jalankan_obia(adegan_kecil.citra, ["red", "green", "blue", "nir"], 0.3, at, torch.device("cpu"))
    pk = h.klas.nama_kelas.index("tumpukan_kayu")
    pred = h.kelas_piksel == pk
    benar = adegan_kecil.label == sintetis.KAYU
    assert benar.sum() > 0
    assert (pred & benar).sum() / benar.sum() > 0.6  # recall piksel
    assert (pred & benar).sum() / max(pred.sum(), 1) > 0.4  # presisi piksel
    assert h.skor_piksel.min() >= 0 and h.skor_piksel.max() <= 1


def test_obia_rgb_saja(adegan_kecil):
    at = aturan.muat_aturan("vhr")
    h = obia.jalankan_obia(adegan_kecil.citra[:3], ["red", "green", "blue"], 0.3, at, torch.device("cpu"))
    assert "ndvi" not in h.fitur  # syarat ndvi opsional dilewati
    pk = h.klas.nama_kelas.index("tumpukan_kayu")
    benar = adegan_kecil.label == sintetis.KAYU
    assert ((h.kelas_piksel == pk) & benar).sum() / benar.sum() > 0.5


def test_vhr_berubin_tanpa_duplikasi(tmp_path):
    ad = sintetis.buat_adegan((900, 900), 0.3, seed=5, n_bukaan=4)
    tif = tmp_path / "s.tif"
    sintetis.tulis_geotiff(tif, ad)
    sintetis.tulis_acuan(tmp_path / "acuan.geojson", ad)
    # tile kecil (400 px) agar banyak tumpukan terpotong batas tile
    r1 = jalankan_vhr(tif, tmp_path / "a", ukuran_tile=400, tumpang=64, cuplikan=False)
    r2 = jalankan_vhr(tif, tmp_path / "b", ukuran_tile=2048, tumpang=64, cuplikan=False)
    assert r1["jumlah_tile"] == 9 and r2["jumlah_tile"] == 1
    fa = json.loads((tmp_path / "a" / "tumpukan_kayu.geojson").read_text(encoding="utf-8"))["features"]
    fb = json.loads((tmp_path / "b" / "tumpukan_kayu.geojson").read_text(encoding="utf-8"))["features"]
    # tidak ada poligon hasil tile yang saling tumpang tindih (duplikasi)
    from shapely.geometry import shape

    ga = [shape(f["geometry"]) for f in fa]
    for i in range(len(ga)):
        for j in range(i + 1, len(ga)):
            assert ga[i].intersection(ga[j]).area < 1e-12
    # hasil berubin mendekati hasil satu tile
    assert abs(len(fa) - len(fb)) <= max(2, 0.25 * len(fb))
    ev = evaluasi_berkas(tmp_path / "a" / "tumpukan_kayu.geojson", tmp_path / "acuan.geojson")
    assert ev["iou_0.3"]["recall"] >= 0.6


def test_vhr_reproyeksi_dari_4326(tmp_path):
    import rasterio
    from rasterio.warp import calculate_default_transform, reproject

    ad = sintetis.buat_adegan((400, 400), 0.3, seed=2, n_bukaan=2, awan=False)
    src = tmp_path / "utm.tif"
    sintetis.tulis_geotiff(src, ad)
    dst = tmp_path / "wgs.tif"
    with rasterio.open(src) as s:
        tf, w, h = calculate_default_transform(s.crs, "EPSG:4326", s.width, s.height, *s.bounds)
        prof = s.profile | {"crs": "EPSG:4326", "transform": tf, "width": w, "height": h}
        with rasterio.open(dst, "w", **prof) as d:
            for i in range(1, s.count + 1):
                reproject(rasterio.band(s, i), rasterio.band(d, i))
    r = jalankan_vhr(dst, tmp_path / "o", cuplikan=False)
    assert r["direproyeksi"] is True and r["crs_proses"].endswith("32749")


def test_evaluasi_metrik():
    acuan = [box(0, 0, 10, 4), box(20, 0, 30, 4), box(50, 50, 60, 54)]
    pred = [box(1, 0, 11, 4), box(20, 0, 30, 4), box(100, 100, 105, 105)]
    assert len(cocokkan(pred, acuan, 0.5)) == 2
    ev = evaluasi_geom(pred, acuan, (0.5,))
    assert ev["iou_0.5"]["presisi"] == pytest.approx(2 / 3, abs=1e-3)
    assert ev["iou_0.5"]["recall"] == pytest.approx(2 / 3, abs=1e-3)
    assert ev["luas"]["irisan_m2"] == pytest.approx(36 + 40)


def test_sentinel2_luring(tmp_path, monkeypatch):
    """Alur Sentinel-2 tanpa jaringan: STAC dan pembaca COG diganti adegan buatan."""
    from datetime import date, datetime

    from kayu_obia import sentinel2 as s2

    class Aset:
        def __init__(self):
            self.href = "https://x.s3.amazonaws.com/a.tif"
            self.extra_fields = {"raster:bands": [{"scale": 0.0001, "offset": 0}]}

    class Item:
        def __init__(self, i, tgl):
            self.id = f"S2A_49MDT_{tgl:%Y%m%d}_0_L2A_{i}"
            self.datetime = datetime(tgl.year, tgl.month, tgl.day)
            self.properties = {"eo:cloud_cover": 5.0, "earthsearch:boa_offset_applied": True}
            self.assets = {k: Aset() for k in (*s2.BAND, "scl")}

    def cari(aoi, a, b, maks_awan, url=None):
        return [Item(0, a), Item(1, b)]

    rng = np.random.default_rng(0)

    def scl(self, item, grid):
        return np.full((grid.height, grid.width), 4, np.uint8)

    def band(self, item, grid):
        h, w = grid.height, grid.width
        hutan = np.array([300, 600, 300, 3500, 1500, 700])[:, None, None]
        tanah = np.array([900, 1100, 1400, 2200, 2600, 2000])[:, None, None]
        dn = np.broadcast_to(hutan, (6, h, w)).copy()
        if item.datetime.year == 2026:  # bukaan baru 8x8 piksel di dekat jalan
            dn[:, 20:28, 20:28] = tanah
            dn[:, 10:12, 5:60] = tanah
        return (dn + rng.integers(0, 30, dn.shape)).astype(np.uint16)

    monkeypatch.setattr(s2, "cari_adegan", cari)
    monkeypatch.setattr(s2.PembacaS2, "scl", scl)
    monkeypatch.setattr(s2.PembacaS2, "band", band)
    r = s2.jalankan_sentinel2("112.10,-1.50,112.106,-1.494", date(2026, 6, 1), date(2026, 9, 30), tmp_path,
                              folder_cache=tmp_path / "c", cuplikan=False)
    assert r["luas_bukaan_baru_ha"] > 0.5
    assert r["jumlah_kandidat"] >= 1
    fc = json.loads((tmp_path / "kandidat.geojson").read_text(encoding="utf-8"))
    assert fc["features"][0]["properties"]["label"] == "kandidat_tpn_tpk"
