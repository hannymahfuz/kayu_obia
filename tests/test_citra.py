import math

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from kayu_obia import citra, nasional


def _komposit(akar, periode, sid, nilai_merah=1200):
    """Komposit sintetis kecil (UTM 47S, 10 m) di pojok kiri bawah sel E101.5_S00.5."""
    p = akar / "komposit" / periode / f"{sid}.tif"
    p.parent.mkdir(parents=True, exist_ok=True)
    # E101.5, S0.5 di UTM 47S ~ x 777000, y 9944700
    data = np.full((6, 200, 200), 400, np.int16)
    data[2] = nilai_merah
    data[:, :20, :20] = nasional.NODATA
    with rasterio.open(p, "w", driver="GTiff", width=200, height=200, count=6, dtype="int16", crs="EPSG:32747",
                       transform=from_origin(777000, 9946700, 10, 10), nodata=nasional.NODATA) as d:
        d.write(data)
    return p


def _xyz(lon, lat, z):
    n = 2**z
    x = int((lon + 180) / 360 * n)
    y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    return x, y


def test_regangkan_nodata_dicadangkan():
    r = citra.regangkan(np.array([0, 900, 1800, 5000], np.int16), 1800)
    assert r[0] == 1 and r[-1] == 255 and r[2] == 255 and 1 < r[1] < 255


def test_sel_beririsan_petak_kecil():
    b = citra.batas_petak(12, *_xyz(101.6, -0.4, 12))
    assert citra.sel_beririsan(b) == ["E101.5_S00.5"]


def test_pratinjau_dan_petak(tmp_path):
    _komposit(tmp_path, "2025", "E101.5_S00.5", 600)
    _komposit(tmp_path, "2026", "E101.5_S00.5", 1700)
    h = citra.perbarui_pratinjau(tmp_path)
    assert h == {"dibuat": 2, "terkini": 0, "gagal": 0}
    assert citra.perbarui_pratinjau(tmp_path)["terkini"] == 2
    with rasterio.open(citra.folder_citra(tmp_path, "2026") / "E101.5_S00.5.tif") as d:
        assert d.crs.to_epsg() == 3857 and d.count == 3 and d.dtypes[0] == "uint8"
    lon, lat = 777000, 9946700  # cari lon/lat pusat data lewat rasterio.warp
    from rasterio.warp import transform as tf
    (lo,), (la,) = tf("EPSG:32747", "EPSG:4326", [lon + 1000], [lat - 1000])
    x, y = _xyz(lo, la, 15)
    png = {p: citra.petak(p, 15, x, y, tmp_path) for p in ("2025", "2026")}
    assert all(v and v[:8] == b"\x89PNG\r\n\x1a\n" for v in png.values())
    with rasterio.MemoryFile(png["2026"]) as m, m.open() as d:
        a26 = d.read()
    with rasterio.MemoryFile(png["2025"]) as m, m.open() as d:
        a25 = d.read()
    ada = a26[3] > 0
    assert ada.mean() > 0.5
    assert a26[0][ada].mean() > a25[0][ada].mean() + 50  # merah 2026 lebih terang: sebelum/sesudah dibedakan
    # petak jauh dari data: None
    assert citra.petak("2026", 15, *_xyz(110.0, -5.0, 15), tmp_path) is None


@pytest.mark.parametrize("args", [("2024", 10, 0, 0), ("2026", 3, 0, 0), ("2026", 16, 0, 0), ("2026", 10, 1024, 0)])
def test_petak_tidak_sah(tmp_path, args):
    with pytest.raises(ValueError):
        citra.petak(*args, akar=tmp_path)


def test_pola_url():
    assert citra.RE_PETAK.match("/citra/2025/12/3200/2000.png")
    assert not citra.RE_PETAK.match("/citra/../12/1/1.png")
