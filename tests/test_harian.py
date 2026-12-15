from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import numpy as np
import pytest
from shapely.geometry import box, mapping

from kayu_obia import harian, nasional


def _item(iid, kotak, hari=0, awan=10.0):
    return SimpleNamespace(id=iid, geometry=mapping(box(*kotak)),
                           datetime=datetime(2026, 12, 5, tzinfo=timezone.utc) + timedelta(days=hari),
                           properties={"eo:cloud_cover": awan, "created": "2026-12-06T00:00:00Z"}, assets={})


def _status(tmp_path, sel_ids, selesai=True):
    st = nasional.Status(tmp_path / "status.sqlite")
    for i, sid in enumerate(sel_ids):
        st.ubah("insert into sel(sel, urut, wilayah, provinsi) values (?,?,?,?)", (sid, i, "kalimantan", "Kalteng"))
        for p in nasional.PERIODE:
            st.ubah("insert into unduh(sel, periode, status) values (?,?,?)", (sid, p, "selesai" if selesai else "antre"))
        if selesai:
            st.tandai_analisis(sid, "selesai", n_kandidat=0)
    harian.pasang_skema(st)
    return st


def test_petakan_ke_sel():
    sel = ["E112.0_S02.0", "E112.5_S02.0", "E120.0_S02.0"]
    it = _item("A", (112.2, -1.9, 112.7, -1.6))
    pas = harian.petakan_ke_sel([it], sel)
    assert sorted(s for s, _ in pas) == ["E112.0_S02.0", "E112.5_S02.0"]


def test_deteksi_adegan_baru_dedupe_dan_awan(tmp_path):
    sel = ["E112.0_S02.0", "E112.5_S02.0"]
    st = _status(tmp_path, sel)
    items = [_item("A", (112.1, -1.9, 112.2, -1.8)), _item("B", (112.6, -1.9, 112.7, -1.8))]
    jernih = {"A": 0.8, "B": 0.1}
    cfg = {**harian.CFG_HARIAN}
    r = harian.deteksi_adegan_baru(st, items, sel, lambda it, sid: jernih[it.id], cfg)
    assert r["pasangan_baru"] == 2 and r["antre"] == 1 and r["berawan"] == 1
    st_ = {(x["item"]): x["status"] for x in st.baris("select item, status from adegan_baru")}
    assert st_ == {"A": "antre", "B": "berawan"}
    r2 = harian.deteksi_adegan_baru(st, items, sel, lambda it, sid: 1.0, cfg)  # kueri berulang: tidak dobel
    assert r2["pasangan_baru"] == 0


def test_perbarui_strip_rata_bergulir():
    B, h, W = 6, 4, 3
    K = np.full((B, h, W), 1000, np.int16)
    K[:, 0, 0] = nasional.NODATA  # belum ada nilai
    nv = np.full((h, W), 3, np.uint8)
    nv[0, 0] = 0
    dn = np.full((B, h, W), 3000, np.uint16)
    scl = np.full((h, W), 4, np.uint8)
    scl[3, 2] = 9  # awan: tidak diperbarui
    sk, of = np.full(B, 1e-4, np.float32), np.zeros(B, np.float32)
    K2, nv2 = harian.perbarui_strip(K, nv, [(dn, scl, sk, of)], [4, 5, 6, 11], 0, (0, 0), 0.35)
    assert K2[0, 0, 0] == 3000 and nv2[0, 0] == 1  # piksel kosong langsung terisi
    assert K2[0, 1, 1] == 1700 and nv2[1, 1] == 4  # 1000 + 0.35 * 2000 (1/(3+1)=0.25 < alpha_min)
    assert K2[0, 3, 2] == 1000 and nv2[3, 2] == 3
    # dua pengamatan berturut-turut mendekati nilai baru (konfirmasi)
    K3, _ = harian.perbarui_strip(K, nv, [(dn, scl, sk, of), (dn, scl, sk, of)], [4, 5, 6, 11], 0, (0, 0), 0.35)
    assert 2100 < K3[0, 1, 1] < 2300


def test_riwayat_baru_berlanjut_hilang(tmp_path):
    gpd = pytest.importorskip("geopandas")
    from kayu_obia.analisis_nasional import perbarui_riwayat

    st = _status(tmp_path, ["E112.0_S02.0"])

    def gdf(kotak):
        return gpd.GeoDataFrame({"skor": [0.8] * len(kotak), "luas_m2": [1000.0] * len(kotak),
                                 "lon": [k[0] for k in kotak], "lat": [k[1] for k in kotak],
                                 "fungsi_kawasan": ["HP"] * len(kotak), "pbph": [None] * len(kotak),
                                 "kabupaten": ["Katingan"] * len(kotak), "provinsi": ["Kalteng"] * len(kotak)},
                                geometry=[box(*k) for k in kotak], crs=4326)

    a, b, c = (112.1, -1.9, 112.101, -1.899), (112.2, -1.9, 112.201, -1.899), (112.3, -1.9, 112.301, -1.899)
    g1, k1 = perbarui_riwayat(st, "E112.0_S02.0", gdf([a, b]), "2026-12-13", "komposit_2026")
    assert k1["BARU"] == 2 and list(g1["status_kejadian"]) == ["BARU", "BARU"]
    g2, k2 = perbarui_riwayat(st, "E112.0_S02.0", gdf([a, c]), "2026-12-14", "S2A_X")
    assert (k2["BARU"], k2["BERLANJUT"], k2["HILANG"]) == (1, 1, 1)
    assert list(g2["tgl_terdeteksi"]) == ["2026-12-13", "2026-12-14"]
    assert list(g2["adegan_sumber"]) == ["komposit_2026", "S2A_X"]
    assert k2["BARU_per_provinsi"] == {"Kalteng": 1}
    status = dict(st.db.execute("select kid, status from riwayat").fetchall())
    assert sorted(status.values()) == ["BARU", "BERLANJUT", "HILANG"]
    assert st.db.execute("select count(*) from riwayat_log").fetchone()[0] == 5


def _jalan(tmp_path, aktif, st):
    items = [_item("S2A_BARU", (112.1, -1.9, 112.2, -1.8))]
    diproses = []

    def proses(sid, its, akar, cfg):
        diproses.append((sid, [i.id for i in its]))
        return {"adegan_dipakai": [i.id for i in its], "n_jendela": 3}

    def analisis(sid, sumber, tanggal):
        diproses.append(("tanggal", tanggal))
        return {"kejadian": {"BARU": 2, "BARU_per_provinsi": {"Kalteng": 2}}}

    r = harian.jalankan_harian(
        tmp_path, cari=lambda m, a, aw: items, cek_jernih=lambda it, sid: 0.9, nasional_aktif=lambda: aktif,
        proses=proses, analisis=analisis, ambil_item=lambda i: next(x for x in items if x.id == i),
        waktu=datetime(2026, 12, 13, 19, tzinfo=timezone.utc))
    return r, diproses


def test_harian_hanya_antre_saat_unduhan_nasional(tmp_path):
    st = _status(tmp_path, ["E112.0_S02.0"])
    r, diproses = _jalan(tmp_path, True, st)
    assert r["mode"].startswith("hanya_antre") and diproses == []
    assert st.baris("select status from adegan_baru")[0]["status"] == "antre"
    assert (tmp_path / "log" / "harian-20261213.json").exists()
    assert st.baris("select nilai from penanda where kunci='stac_harian'")[0]["nilai"] == "2026-12-13T19:00:00Z"


def test_harian_proses_sel_siap(tmp_path):
    st = _status(tmp_path, ["E112.0_S02.0"])
    r, diproses = _jalan(tmp_path, False, st)
    # tanggal kejadian = tanggal akuisisi citra (5 Des), bukan tanggal proses (13 Des)
    assert diproses == [("E112.0_S02.0", ["S2A_BARU"]), ("tanggal", "2026-12-05")]
    assert r["diproses"][0]["tanggal_citra"] == "2026-12-05"
    assert r["kandidat_baru_per_provinsi"] == {"Kalteng": 2}
    assert st.baris("select status from adegan_baru")[0]["status"] == "diproses"
    assert st.baris("select penanda_harian from sel")[0]["penanda_harian"].startswith("2026-12-05")
    # hari berikutnya tanpa adegan baru: tidak ada yang diproses ulang
    r2, d2 = _jalan(tmp_path, False, st)
    assert d2 == [] and r2["deteksi"]["pasangan_baru"] == 0


def test_harian_batas_wilayah(tmp_path, monkeypatch):
    # sel kalimantan (fixture) tidak diproses saat hanya sumatra; adegannya tetap tercatat antre
    st = _status(tmp_path, ["E112.0_S02.0"])
    monkeypatch.setenv("KAYU_HARIAN_WILAYAH", "sumatra")
    r, diproses = _jalan(tmp_path, False, st)
    assert diproses == [] and r["wilayah"] == ["sumatra"] and r["sel_ditunda_wilayah_lain"] == 1
    assert r["sel_menunggu_komposit_awal"] == 0
    assert st.baris("select status from adegan_baru")[0]["status"] == "antre"
    # dilanjutkan: tanpa batas -> sel yang tertunda diproses
    monkeypatch.setenv("KAYU_HARIAN_WILAYAH", "")
    r2, d2 = _jalan(tmp_path, False, st)
    assert d2[0] == ("E112.0_S02.0", ["S2A_BARU"]) and r2["wilayah"] == "semua"


def test_harian_sel_belum_lengkap_menunggu(tmp_path):
    st = _status(tmp_path, ["E112.0_S02.0"], selesai=False)
    r, diproses = _jalan(tmp_path, False, st)
    assert diproses == [] and r["sel_menunggu_komposit_awal"] == 1
