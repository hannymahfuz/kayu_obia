import hashlib
import json
from datetime import datetime

import numpy as np
import pytest

from kayu_obia import nasional, pekerja_jarak


def _status(tmp_path, n_sel=10):
    st = nasional.Status(tmp_path / "status.sqlite")
    for i in range(n_sel):
        sid = nasional.Sel(110.0 + i * 0.5, -2.0).id
        st.ubah("insert into sel(sel, urut, wilayah) values (?,?,?)", (sid, i, "kalimantan"))
        for p in nasional.PERIODE:
            st.ubah("insert into unduh(sel, periode, status) values (?,?,'antre')", (sid, p))
    return st


def test_pembagian_deterministik_berbobot_dan_tetap(tmp_path):
    st = _status(tmp_path, 10)
    hit = st.tetapkan_pemilik({"gpu": 0.4, "jagarimba": 0.6})
    assert hit == {"gpu": 4, "jagarimba": 6}
    urut = [r["pemilik"] for r in st.baris("select pemilik from sel order by urut")]
    assert urut.count("jagarimba") == 6 and "gpu" in urut[:3]  # berselang-seling, bukan blok
    # dijalankan ulang dengan bobot lain: pemilik lama tidak berubah
    st.tetapkan_pemilik({"gpu": 0.9, "jagarimba": 0.1})
    assert [r["pemilik"] for r in st.baris("select pemilik from sel order by urut")] == urut


def test_klaim_milik_sendiri_lalu_curi_dari_ujung(tmp_path):
    st = _status(tmp_path, 4)
    st.tetapkan_pemilik({"gpu": 0.5, "jagarimba": 0.5})
    milik = {r["sel"]: r["pemilik"] for r in st.baris("select sel, pemilik from sel")}
    urut = [r["sel"] for r in st.baris("select sel from sel order by urut")]
    sendiri = [s for s in urut if milik[s] == "jagarimba"]
    klaim = [st.ambil_unduh(pekerja="jagarimba") for _ in range(4)]
    assert [k[0] for k in klaim] == [sendiri[0], sendiri[0], sendiri[1], sendiri[1]]
    curi = st.ambil_unduh(pekerja="jagarimba")
    lain = [s for s in urut if milik[s] == "gpu"]
    assert curi[0] == lain[-1]  # curi dari ujung antrean pekerja lain
    assert st.ambil_unduh(pekerja="jagarimba", curi=False) is None
    # tidak ada klaim ganda: gpu mengambil sisa miliknya sendiri yang belum diklaim
    g = st.ambil_unduh(pekerja="gpu")
    assert g[0] == lain[0]


def test_lease_kedaluwarsa_boleh_diklaim_ulang_dan_tandai_berpemilik(tmp_path):
    st = _status(tmp_path, 1)
    j = st.ambil_unduh(pekerja="jagarimba", lease_menit=240)
    assert st.ambil_unduh(pekerja="gpu", hanya=[j[0]]) == (j[0], "2026")  # periode lain masih antre
    assert st.ambil_unduh(pekerja="gpu", hanya=[j[0]]) is None  # klaim jagarimba masih hidup
    st.ubah("update unduh set lease_sampai='2000-01-01T00:00:00Z' where pekerja='jagarimba'")
    j2 = st.ambil_unduh(pekerja="gpu", hanya=[j[0]])
    assert j2 == j
    # jagarimba sudah kehilangan klaim: penandaannya ditolak
    assert st.tandai_unduh(*j, "selesai", pekerja="jagarimba") is False
    assert st.tandai_unduh(*j, "selesai", pekerja="gpu") is True


def test_reset_hanya_milik_sendiri(tmp_path):
    st = _status(tmp_path, 2)
    a = st.ambil_unduh(pekerja="jagarimba")
    b = st.ambil_unduh(pekerja="gpu")
    st.ubah("update unduh set pekerja=null where sel=? and periode=?", b)  # klaim lama sebelum ada kolom pekerja
    st.reset_macet("gpu")
    s = {(r["sel"], r["periode"]): r["status"] for r in st.baris("select sel, periode, status from unduh")}
    assert s[a] == "unduh" and s[b] == "antre"
    st.reset_macet("jagarimba")
    assert st.baris("select status from unduh where sel=? and periode=?", a)[0]["status"] == "antre"


def test_status_jarak_lewat_rpc(tmp_path):
    st = _status(tmp_path, 2)
    st.tetapkan_pemilik({"gpu": 0.5, "jagarimba": 0.5})
    jarak = pekerja_jarak.StatusJarak("x", panggil=lambda data: "log lain\n" + json.dumps(
        nasional.rpc(tmp_path, json.loads(data))))
    j = jarak.ambil_unduh(pekerja="jagarimba")
    assert j is not None
    assert jarak.perpanjang(*j, "jagarimba") is True
    assert jarak.tandai_unduh(*j, "selesai", pekerja="jagarimba", n_jendela=5, detik=1.0) is True
    r = st.baris("select status, n_jendela, pekerja from unduh where sel=? and periode=?", j)[0]
    assert (r["status"], r["n_jendela"], r["pekerja"]) == ("selesai", 5, "jagarimba")


def test_rpc_pasang_komposit_cek_checksum(tmp_path):
    _status(tmp_path, 1)
    folder = tmp_path / "komposit" / "2025"
    folder.mkdir(parents=True)
    (folder / ".A.tif.part").write_bytes(b"isi")
    salah = nasional.rpc(tmp_path, {"aksi": "pasang_komposit", "periode": "2025", "berkas": {"A.tif": "00"}})
    assert salah["ok"] is False and not (folder / "A.tif").exists()
    sha = hashlib.sha256(b"isi").hexdigest()
    ok = nasional.rpc(tmp_path, {"aksi": "pasang_komposit", "periode": "2025", "berkas": {"A.tif": sha}})
    assert ok["ok"] and (folder / "A.tif").read_bytes() == b"isi" and not (folder / ".A.tif.part").exists()


@pytest.mark.parametrize("T", [1, 2, 5, 8])
def test_komposit_numpy_identik_torch(T):
    pytest.importorskip("torch")
    rng = np.random.default_rng(T)
    h, W = 40, 37
    dn = rng.integers(0, 12000, (T, 6, h, W), dtype=np.uint16)
    dn[rng.random((T, 6, h, W)) < 0.05] = 0
    scl = rng.choice(np.array([0, 3, 4, 5, 6, 7, 8, 9, 10, 11], np.uint8), (T, h, W))
    skala = rng.uniform(9e-5, 1.1e-4, (T, 6)).astype(np.float32)
    offset = rng.choice(np.array([0.0, -0.1], np.float32), (T, 6))
    for pel in (0, 2):
        a = nasional.komposit_strip_torch(dn, scl, skala, offset, [4, 5, 6, 11], pel, (pel, pel))
        b = nasional.komposit_strip_np(dn, scl, skala, offset, [4, 5, 6, 11], pel, (pel, pel))
        np.testing.assert_array_equal(a[0], b[0])
        np.testing.assert_array_equal(a[1], b[1])


def test_median_bawah_np():
    x = np.array([[1.0, np.nan, np.nan], [4.0, 2.0, np.nan], [3.0, np.nan, np.nan], [2.0, np.nan, np.nan]],
                 np.float32)
    m = nasional.median_bawah_np(x)
    assert m[0] == 2.0 and m[1] == 2.0 and np.isnan(m[2])  # [1,2,3,4] -> bawah = 2


def test_penjaga_prod():
    nilai = {"jam": datetime(2026, 12, 13, 19, 0, tzinfo=pekerja_jarak.WIB), "load": 1.0, "mem": 100.0}
    tidur = []

    def ganti_tidur(dt):
        tidur.append(dt)
        nilai["jam"] = datetime(2026, 12, 13, 21, 5, tzinfo=pekerja_jarak.WIB)

    pj = pekerja_jarak.PenjagaProd(jam=lambda: nilai["jam"], load=lambda: nilai["load"], mem=lambda: nilai["mem"],
                                   rx=lambda: 0, tidur=ganti_tidur, laju_otomatis=False)
    assert pj.alasan() == "jam_sibuk"
    assert pj() == 60.0 and pj.alasan() is None
    nilai["load"] = 13.0
    assert pj.alasan() == "load"
    nilai["load"], nilai["mem"] = 1.0, 30.0
    assert pj.alasan() == "memori"
    nilai["mem"] = 42.0  # histeresis: lanjut baru >= 45 GB
    assert pj.alasan() == "memori"
    nilai["mem"] = 50.0
    assert pj.alasan() is None
    pj.laju_mbps = 25.0
    assert pj.alasan() == "bandwidth"
    nilai["jam"] = datetime(2026, 12, 13, 18, 29, tzinfo=pekerja_jarak.WIB)
    pj.laju_mbps = 0.0
    assert pj.alasan() is None


def test_jalur_unduh_tidak_mengimpor_torch():
    import subprocess
    import sys

    kode = ("import sys, os; os.environ['KAYU_TANPA_TORCH']='1'; import kayu_obia.nasional, kayu_obia.pekerja_jarak, "
            "kayu_obia.cli; print('torch' in sys.modules)")
    r = subprocess.run([sys.executable, "-c", kode], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-500:]
    assert r.stdout.strip().endswith("False")


def test_rasterio_cog_dan_warp(tmp_path, monkeypatch):
    import rasterio
    from rasterio.vrt import WarpedVRT

    monkeypatch.setenv("KAYU_TANPA_TORCH", "1")
    g = nasional.grid_sel(nasional.Sel(112.0, -2.0))
    kecil = nasional.grid_kasar(g, 16)
    dn = np.full((2, 6, 40, kecil.width), 1500, np.uint16)
    scl = np.full((2, 40, kecil.width), 4, np.uint8)
    med, nv = nasional.komposit_strip(dn, scl, np.full((2, 6), 1e-4, np.float32), np.zeros((2, 6), np.float32),
                                      [4], 0, (0, 0))
    p = tmp_path / "a.tif"
    prof = nasional._profil_cog(kecil, 6, "int16", nasional.NODATA)
    prof.update(height=40)
    with rasterio.open(p, "w", **prof) as d:
        d.write(med)
    nasional.ke_cog(p, tmp_path / "b.tif")
    with rasterio.open(tmp_path / "b.tif") as d:
        assert d.read(1)[0, 0] == 1500 and (nv == 2).all()
        with WarpedVRT(d, crs="EPSG:4326") as v:
            assert v.read(1).max() == 1500
