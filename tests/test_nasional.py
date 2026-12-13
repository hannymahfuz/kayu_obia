import json

import numpy as np
import pytest
import rasterio
import torch
from affine import Affine

from kayu_obia import nasional


def test_id_sel_bolak_balik():
    for lon, lat in [(112.0, -2.0), (95.5, 5.5), (140.5, -9.0), (100.0, 0.0), (120.5, -0.5)]:
        s = nasional.Sel(lon, lat)
        assert nasional.sel_dari_id(s.id) == s
    assert nasional.Sel(112.0, -2.0).id == "E112.0_S02.0"


def test_daftar_sel_menutup_batas():
    sel = nasional.daftar_sel()
    assert len(sel) == 94 * 36
    assert len({s.id for s in sel}) == len(sel)


def test_grid_sel_utm_10m():
    g = nasional.grid_sel(nasional.Sel(112.0, -2.0))
    assert g.crs == "EPSG:32749"
    assert 5500 < g.width < 5700 and 5500 < g.height < 5700
    k = nasional.grid_kasar(g, 16)
    assert k.width == -(-g.width // 16) and abs(k.transform.a) == 160


def test_wilayah_dan_fungsi():
    assert nasional.wilayah_provinsi("Kalimantan Tengah") == "kalimantan"
    assert nasional.wilayah_provinsi("Riau") == "sumatra"
    assert nasional.wilayah_provinsi("Papua Barat Daya") == "papua"
    assert nasional.wilayah_provinsi("Gorontalo") == "sulawesi"
    assert nasional.wilayah_provinsi("Jawa Barat") == "lain"
    assert nasional.nama_fungsi(100300) == "HP"
    assert nasional.nama_fungsi(100220) == "KSA/KPA"
    assert nasional.kelompok_fungsi(100400) == "produksi"
    assert nasional.kelompok_fungsi(100100) == "lindung"


def test_pilih_rakus_menutup_piksel():
    a = np.zeros((10, 10), bool)
    a[:, :5] = True  # kiri
    b = np.zeros((10, 10), bool)
    b[:, 5:] = True  # kanan
    c = np.zeros((10, 10), bool)
    c[:1, :1] = True  # hampir kosong
    pilih = nasional.pilih_rakus([a, c, b], target=1, maks=5, min_tambah=0.05)
    assert sorted(pilih) == [0, 2]
    pilih2 = nasional.pilih_rakus([a, a, b, b, a], target=2, maks=10, min_tambah=0.01)
    assert len(pilih2) == 4


def test_jendela_jernih_hanya_blok_beririsan():
    jk = np.zeros((8, 8), bool)  # faktor 16, blok 64 -> 4 px kasar per blok
    jk[0, 0] = True
    w = nasional.jendela_jernih(jk, 16, 64, 128, 128)
    assert len(w) == 1 and (w[0].row_off, w[0].col_off) == (0, 0)


def test_komposit_strip_median_dan_masker():
    T, B, h, W = 3, 6, 6, 5
    dn = np.full((T, B, h, W), 1000, np.uint16)
    dn[1] = 2000
    dn[2] = 9000  # adegan berawan
    scl = np.full((T, h, W), 4, np.uint8)
    scl[2] = 9  # awan tinggi
    skala = np.full((T, B), 1e-4, np.float32)
    offset = np.zeros((T, B), np.float32)
    med, nv = nasional.komposit_strip(dn, scl, skala, offset, [4, 5, 6, 11], 0, (1, 1))
    assert med.shape == (B, h - 2, W) and med.dtype == np.int16
    assert (nv == 2).all()
    # nanmedian torch mengambil nilai bawah untuk jumlah genap: 0,1
    assert set(np.unique(med)) <= {1000, 1500}
    scl[:] = 9
    med, nv = nasional.komposit_strip(dn, scl, skala, offset, [4, 5, 6, 11], 0, (0, 0))
    assert (med == nasional.NODATA).all() and (nv == 0).all()


def test_komposit_strip_pelebaran_awan():
    dn = np.full((1, 6, 9, 9), 1000, np.uint16)
    scl = np.full((1, 9, 9), 4, np.uint8)
    scl[0, 4, 4] = 8
    _, nv = nasional.komposit_strip(dn, scl, np.full((1, 6), 1e-4, np.float32), np.zeros((1, 6), np.float32),
                                    [4], 1, (0, 0))
    assert nv[3:6, 3:6].sum() == 0 and nv.sum() == 81 - 9


def test_status_alur(tmp_path):
    st = nasional.Status(tmp_path / "s.sqlite")
    for i, sid in enumerate(["E112.0_S02.0", "E100.0_N00.0"]):
        st.ubah("insert into sel(sel, urut, wilayah) values (?,?,?)", (sid, i, "x"))
        for p in nasional.PERIODE:
            st.ubah("insert into unduh(sel, periode, status) values (?,?,'antre')", (sid, p))
    assert st.ambil_unduh(wilayah=["papua"]) is None
    j = st.ambil_unduh()
    assert j == ("E112.0_S02.0", "2025")
    st.tandai_unduh(*j, "gagal", pesan="x")
    j2 = st.ambil_unduh()
    assert j2 == ("E112.0_S02.0", "2026")  # gagal diulang setelah antrean biasa
    st.tandai_unduh(*j2, "selesai", detik=10.0, mb_simpan=1.0)
    st.reset_macet()
    j3 = st.ambil_unduh()
    assert j3 == ("E100.0_N00.0", "2025")
    st.reset_macet()  # j3 kembali antre
    assert st.baris("select status from unduh where sel=? and periode=?", j3)[0]["status"] == "antre"
    assert st.siap_analisis() == []
    st.tandai_unduh("E112.0_S02.0", "2025", "selesai")
    assert st.siap_analisis() == ["E112.0_S02.0"]
    st.tandai_analisis("E112.0_S02.0", "selesai", n_kandidat=3)
    assert st.siap_analisis() == []


def test_tunggu_memori():
    nilai = iter([10, 15, 22, 30])
    tidur = []
    dt = nasional.tunggu_memori(20, 24, cek=lambda: next(nilai), tidur=tidur.append)
    assert dt >= 0 and len(tidur) == 3
    assert nasional.tunggu_memori(20, 24, cek=lambda: 100, tidur=tidur.append) == 0.0


def _tulis(path, arr, transform):
    prof = {"driver": "GTiff", "width": arr.shape[2], "height": arr.shape[1], "count": arr.shape[0],
            "dtype": "int16", "crs": "EPSG:32749", "transform": transform, "nodata": nasional.NODATA}
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(path, "w", **prof) as d:
        d.write(arr)


def test_analisis_sel_sintetis(tmp_path):
    pytest.importorskip("geopandas")
    from kayu_obia import analisis_nasional as an

    rng = np.random.default_rng(0)
    hutan = np.array([300, 600, 300, 3500, 1500, 700])[:, None, None]
    tanah = np.array([800, 1000, 1400, 2000, 3000, 2500])[:, None, None]
    n = 400
    acuan = (hutan + rng.normal(0, 30, (6, n, n))).astype(np.int16)
    kini = acuan.copy()
    kini[:, 200:208, 150:160] = tanah + rng.normal(0, 30, (6, 8, 10))  # bukaan baru 0,8 ha
    g = nasional.grid_sel(nasional.Sel(112.0, -2.0))
    t = Affine(10, 0, g.transform.c + 20000, 0, -10, g.transform.f - 20000)  # di tengah sel
    sid = "E112.0_S02.0"
    _tulis(tmp_path / "komposit" / "2025" / f"{sid}.tif", acuan, t)
    _tulis(tmp_path / "komposit" / "2026" / f"{sid}.tif", kini, t)
    st = nasional.Status(tmp_path / "status.sqlite")
    st.ubah("insert into sel(sel, urut, wilayah, provinsi) values (?,0,'kalimantan','Kalimantan Tengah')", (sid,))
    from kayu_obia.aturan import muat_aturan

    at = muat_aturan("sentinel2")  # uji alur, bukan aturan jalan: buang syarat jarak jalan
    syarat = at["kelas"]["tumpukan_kayu"]["syarat"]
    at["kelas"]["tumpukan_kayu"]["syarat"] = [x for x in syarat if x.get("fitur") != "jarak_jalan_m"]
    r = an.analisis_sel(sid, tmp_path, aturan=at, perangkat=torch.device("cpu"), ukuran_tile=256, tumpang=64)
    assert r["luas_bukaan_baru_ha"] >= 0.5
    assert r["jumlah_kandidat"] >= 1
    assert (tmp_path / "hasil" / "sel" / f"{sid}.gpkg").exists()
    ring = json.loads((tmp_path / "hasil" / "sel" / f"{sid}.json").read_text())
    assert ring["sel"] == sid
    st.ubah("insert into unduh(sel, periode, status) values (?, '2025', 'selesai'), (?, '2026', 'selesai')",
            (sid, sid))
    gb = an.gabung(tmp_path)
    assert gb["kandidat"] == r["jumlah_kandidat"]
    assert (tmp_path / "hasil" / "ringkasan_provinsi.csv").exists()


def test_perangkat_aman_cpu_saat_training(monkeypatch):
    from kayu_obia import analisis_nasional as an

    monkeypatch.delenv("KAYU_PERANGKAT", raising=False)
    monkeypatch.setattr(an, "training_berjalan", lambda: True)
    monkeypatch.setattr(an, "vram_bebas_gb", lambda: 40.0)
    assert an.pilih_perangkat_aman().type == "cpu"
    monkeypatch.setattr(an, "training_berjalan", lambda: False)
    monkeypatch.setattr(an, "vram_bebas_gb", lambda: 8.0)
    assert an.pilih_perangkat_aman().type == "cpu"
    monkeypatch.setattr(an, "vram_bebas_gb", lambda: 40.0)
    assert an.pilih_perangkat_aman().type == "cuda"
    monkeypatch.setenv("KAYU_PERANGKAT", "cpu")
    assert an.pilih_perangkat_aman().type == "cpu"
