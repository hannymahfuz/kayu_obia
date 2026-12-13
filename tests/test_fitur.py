import math

import numpy as np
import pytest
import torch

from kayu_obia.fitur import hitung_fitur, jarak_ke_masker, peta_indeks


def _citra_rata(h=40, w=60, nilai=(0.1, 0.2, 0.3, 0.5)):
    return torch.tensor(nilai, dtype=torch.float32)[:, None, None].expand(4, h, w).clone()


NB = ["red", "green", "blue", "nir"]


def test_spektral_dan_indeks():
    x = _citra_rata()
    lab = torch.zeros(40, 60, dtype=torch.long)
    lab[:, 30:] = 1
    x[:, :, 30:] *= 2
    f = hitung_fitur(x, NB, lab, 1.0)
    assert f.n == 2
    assert torch.allclose(f["rata_red"], torch.tensor([0.1, 0.2]), atol=1e-6)
    assert torch.allclose(f["sd_red"], torch.zeros(2), atol=1e-4)
    assert torch.allclose(f["ndvi"], torch.tensor([(0.5 - 0.1) / 0.6] * 2), atol=1e-5)
    assert torch.allclose(f["kecerahan"], torch.tensor([0.2, 0.4]), atol=1e-6)


def test_bsi_mndwi_bila_ada_swir():
    x = torch.rand(6, 10, 10) + 0.1
    p = peta_indeks(x, ["blue", "green", "red", "nir", "swir16", "swir22"])
    assert {"ndvi", "bsi", "mndwi", "ndwi", "kecerahan"} <= set(p)


def test_bentuk_persegi_panjang():
    """Persegi panjang 40x10 px pada piksel 0,5 m: luas, panjang, lebar, kepersegian, elongasi."""
    lab = torch.zeros(60, 80, dtype=torch.long)
    lab[20:30, 20:60] = 1
    f = hitung_fitur(_citra_rata(60, 80), NB, lab, 0.5)
    assert f["luas_m2"][1] == pytest.approx(40 * 10 * 0.25)
    assert f["panjang_m"][1] == pytest.approx(20.0, rel=0.02)
    assert f["lebar_m"][1] == pytest.approx(5.0, rel=0.05)
    assert f["kepersegian"][1] == pytest.approx(1.0, abs=0.02)
    assert f["elongasi"][1] == pytest.approx(4.0, rel=0.05)
    assert f["keliling_m"][1] == pytest.approx(2 * (20 + 5))
    assert f["kekompakan"][1] == pytest.approx(4 * math.pi * 100 / 50**2, rel=0.01)


def test_bentuk_persegi_panjang_berputar():
    from rasterio.features import rasterize
    from shapely.affinity import rotate
    from shapely.geometry import box

    p = rotate(box(30, 45, 90, 55), 35, origin="centroid")
    m = rasterize([(p, 1)], out_shape=(100, 120)).astype(np.int64)
    f = hitung_fitur(_citra_rata(100, 120), NB, torch.as_tensor(m), 1.0)
    assert f["kepersegian"][1] > 0.85
    assert f["panjang_m"][1] == pytest.approx(60, rel=0.08)
    assert f["lebar_m"][1] == pytest.approx(10, rel=0.2)


def test_koherensi_garis_vs_bising():
    torch.manual_seed(0)
    h = w = 64
    xx = torch.arange(w).float()
    garis = (0.3 + 0.2 * torch.sin(2 * math.pi * xx / 3.0))[None, :].expand(h, w)
    bising = 0.3 + 0.05 * torch.randn(h, w)
    x = torch.zeros(4, h, 2 * w)
    x[:3, :, :w] = garis
    x[:3, :, w:] = bising
    x[3] = 0.3
    lab = torch.zeros(h, 2 * w, dtype=torch.long)
    lab[:, w:] = 1
    f = hitung_fitur(x, NB, lab, 0.3)
    assert f["koherensi_gradien"][0] > 0.9
    assert f["koherensi_gradien"][1] < 0.3
    # garis berulang: gradien bersih kecil; tepi tunggal: besar
    assert f["gradien_bersih"][0] < 0.2


def test_gradien_bersih_tepi_tunggal():
    h, w = 40, 40
    x = torch.zeros(4, h, w)
    x[:3] = torch.linspace(0.1, 0.5, w)[None, None, :]
    lab = torch.zeros(h, w, dtype=torch.long)
    f = hitung_fitur(x, NB, lab, 1.0)
    assert f["gradien_bersih"][0] > 0.95


def test_jarak_ke_masker():
    m = torch.zeros(50, 50, dtype=torch.bool)
    m[25, 25] = True
    d = jarak_ke_masker(m, 2.0, maks_m=200)
    assert d[25, 25] == 0
    assert float(d[25, 35]) == pytest.approx(20.0, rel=0.01)
    assert float(d[35, 35]) == pytest.approx(math.hypot(20, 20), rel=0.09)
    # grid kasar bila jarak maksimum besar
    d2 = jarak_ke_masker(m, 0.1, maks_m=50.0, maks_iter=16)
    assert float(d2[25, 25]) == 0
    assert float(d2[25, 35]) == pytest.approx(1.0, rel=0.01)  # dalam jangkauan halus: tepat
    assert float(d2[25, 49]) == pytest.approx(2.4, abs=3.2 + 0.1)  # kasar: galat <= sel kasar (3,2 m)
    assert float(d2[25, 49]) >= 1.6


def test_fitur_konteks_dan_tambahan():
    lab = torch.zeros(30, 30, dtype=torch.long)
    lab[10:20, 10:20] = 1
    buka = torch.zeros(30, 30, dtype=torch.bool)
    buka[:, 25:] = True
    tamb = {"dndvi": torch.full((30, 30), 0.3)}
    f = hitung_fitur(_citra_rata(30, 30), NB, lab, 1.0, peta_tambahan=tamb, masker_konteks={"bukaan": buka})
    assert f["jarak_bukaan_m"][1] == pytest.approx(6.0, abs=0.01)
    assert torch.allclose(f["dndvi"], torch.tensor([0.3, 0.3]))
    assert "frak_bukaan_sekitar" in f
