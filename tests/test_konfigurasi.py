"""Pembacaan konfigurasi profil bawaan: semua fitur yang dirujuk aturan memang dihasilkan fitur.py."""

import torch

from kayu_obia.aturan import muat_aturan
from kayu_obia.fitur import hitung_fitur, tambah_fitur_konteks


def _nama_fitur(nama_band, tambahan=(), konteks=("bukaan", "jalan")):
    x = torch.rand(len(nama_band), 20, 20) + 0.05
    lab = torch.zeros(20, 20, dtype=torch.long)
    lab[:, 10:] = 1
    f = hitung_fitur(x, nama_band, lab, 1.0, peta_tambahan={k: torch.rand(20, 20) for k in tambahan})
    tambah_fitur_konteks(f, lab, {k: torch.rand(20, 20) > 0.5 for k in konteks}, 1.0)
    return set(f.nama())


def _rujukan(at):
    nama = set()
    for isi in at["kelas"].values():
        for s in isi["syarat"]:
            nama.add((s["fitur"], s["opsional"]))
        for alt in isi["alternatif"]:
            for s in alt["syarat"]:
                nama.add((s["fitur"], s["opsional"]))
    for r in at["tingkat2"]:
        for s in r["syarat"]:
            nama.add((s["fitur"], s["opsional"]))
    return nama


def test_profil_vhr_fitur_tersedia_rgbn():
    tersedia = _nama_fitur(["red", "green", "blue", "nir"], tambahan=("kecerahan_rel",))
    for nama, opsional in _rujukan(muat_aturan("vhr")):
        assert nama in tersedia, nama


def test_profil_vhr_rgb_hanya_ndvi_opsional():
    tersedia = _nama_fitur(["red", "green", "blue"], tambahan=("kecerahan_rel",))
    for nama, opsional in _rujukan(muat_aturan("vhr")):
        assert nama in tersedia or opsional, nama


def test_profil_sentinel2_fitur_tersedia():
    tersedia = _nama_fitur(
        ["blue", "green", "red", "nir", "swir16", "swir22"], tambahan=("dndvi", "ndvi_acuan", "frak_bukaan_baru", "kepadatan_baru_sekitar")
    )
    for nama, opsional in _rujukan(muat_aturan("sentinel2")):
        assert nama in tersedia, nama


def test_konfigurasi_sentinel2_punya_bagian_khusus():
    at = muat_aturan("sentinel2")
    assert at["sentinel2"]["stac"].startswith("https://")
    assert at["bukaan_baru"] and at["konteks"]["jalan_objek"]
    assert at["label_keluaran"]["tumpukan_kayu"] == "kandidat_tpn_tpk"
