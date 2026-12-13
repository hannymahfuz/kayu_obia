import json

import numpy as np
import pytest
from affine import Affine
from shapely.geometry import box, shape

from kayu_obia.poligon import Poligon, epsg_utm, ke_geojson, raster_ke_poligon, satukan, tulis_geojson, ukur

TF = Affine(0.5, 0, 650_000, 0, -0.5, 9_850_000)  # UTM 49S, piksel 0,5 m
NAMA = ["tumpukan_kayu", "tanah_terbuka", "lainnya"]


def test_objek_bertetangga_sekelas_menyatu():
    kelas = np.full((40, 40), 1, np.int16)
    kelas[5:15, 5:25] = 0  # dua objek tumpukan bersebelahan -> satu poligon
    kelas[15:20, 5:25] = 0
    kelas[30:35, 30:38] = 0  # objek terpisah
    skor = np.where(kelas == 0, 0.8, 0.1).astype(np.float32)
    pol = raster_ke_poligon(kelas, skor, NAMA, TF, ["tumpukan_kayu"])
    assert len(pol) == 2
    besar = max(pol, key=lambda p: p.luas_m2)
    assert besar.luas_m2 == pytest.approx(15 * 20 * 0.25)
    assert besar.panjang_m == pytest.approx(10.0)
    assert besar.lebar_m == pytest.approx(7.5)
    assert besar.skor == pytest.approx(0.8)


def test_luas_minimum_dan_milik():
    kelas = np.full((20, 20), 1, np.int16)
    kelas[2:4, 2:4] = 0  # 1 m2
    kelas[10:20, 10:20] = 0  # 25 m2
    skor = np.ones((20, 20), np.float32)
    pol = raster_ke_poligon(kelas, skor, NAMA, TF, ["tumpukan_kayu"], luas_min_m2=5)
    assert len(pol) == 1
    milik = np.zeros((20, 20), bool)
    milik[:, :15] = True
    pol = raster_ke_poligon(kelas, skor, NAMA, TF, ["tumpukan_kayu"], luas_min_m2=5, masker_milik=milik)
    assert pol[0].luas_m2 == pytest.approx(10 * 5 * 0.25)


def test_satukan_antar_tile():
    a = box(0, 0, 10, 5)
    b = box(10, 0, 20, 5)  # bersinggungan di x=10
    c = box(50, 50, 55, 55)
    d = box(0, 0, 10, 5)  # kelas lain di tempat yang sama tidak ikut disatukan
    pol = [Poligon(a, "tumpukan_kayu", 0.6, *ukur(a)), Poligon(b, "tumpukan_kayu", 1.0, *ukur(b)),
           Poligon(c, "tumpukan_kayu", 0.5, *ukur(c)), Poligon(d, "tanah_terbuka", 0.5, *ukur(d))]
    hasil = satukan(pol)
    assert len(hasil) == 3
    gab = [p for p in hasil if p.kelas == "tumpukan_kayu" and p.luas_m2 > 90][0]
    assert gab.luas_m2 == pytest.approx(100)
    assert gab.panjang_m == pytest.approx(20)
    assert gab.skor == pytest.approx(0.8)


def test_geojson_4326(tmp_path):
    g = box(650_000, 9_849_990, 650_020, 9_850_000)
    fc = ke_geojson([Poligon(g, "tumpukan_kayu", 0.75, *ukur(g))], "EPSG:32749", {"tumpukan_kayu": "tk"})
    f = fc["features"][0]
    assert f["properties"]["kelas"] == "tumpukan_kayu"
    assert f["properties"]["label"] == "tk"
    assert f["properties"]["luas_m2"] == pytest.approx(200)
    assert f["properties"]["panjang_m"] == pytest.approx(20)
    lon, lat = shape(f["geometry"]).centroid.coords[0]
    assert 112 < lon < 113 and -2 < lat < -1  # zona 49S, Kalimantan
    p = tmp_path / "x.geojson"
    tulis_geojson(fc, p)
    assert json.loads(p.read_text(encoding="utf-8"))["type"] == "FeatureCollection"


def test_epsg_utm():
    assert epsg_utm(112.1, -1.5) == 32749
    assert epsg_utm(106.8, 0.5) == 32648
