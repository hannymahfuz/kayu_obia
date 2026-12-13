import json

import pytest
import torch
import yaml

from kayu_obia.aturan import (
    KELAS_LAIN,
    GalatKonfigurasi,
    keanggotaan,
    klasifikasi,
    muat_aturan,
    terapkan_tingkat2,
)
from kayu_obia.fitur import Fitur

ATURAN_MINI = {
    "profil": "uji",
    "kelas": {
        "vegetasi": {"syarat": [{"fitur": "ndvi", "min": 0.5, "lunak": 0.2}]},
        "tanah_terbuka": {"syarat": [{"fitur": "ndvi", "maks": 0.3, "lunak": 0.2}, {"fitur": "ndvi", "min": -0.2}]},
        "air": {
            "syarat": [{"fitur": "mndwi", "min": 0.2}],
            "alternatif": [{"syarat": [{"fitur": "ndvi", "maks": -0.3}]}],
        },
    },
    "ambang_skor": 0.4,
    "kelas_keluaran": ["tanah_terbuka"],
}


def test_muat_profil_bawaan():
    for nama in ("sentinel2", "vhr"):
        a = muat_aturan(nama)
        assert a["profil"] == nama
        assert "tumpukan_kayu" in a["kelas"]
        assert a["kelas_keluaran"] == ["tumpukan_kayu"]


def test_muat_yaml_dan_json(tmp_path):
    p_yaml = tmp_path / "a.yaml"
    p_yaml.write_text(yaml.safe_dump(ATURAN_MINI), encoding="utf-8")
    p_json = tmp_path / "a.json"
    p_json.write_text(json.dumps(ATURAN_MINI), encoding="utf-8")
    a, b = muat_aturan(p_yaml), muat_aturan(p_json)
    assert a == b
    assert a["kelas"]["vegetasi"]["syarat"][0]["bobot"] == 1.0  # nilai bawaan dilengkapi


@pytest.mark.parametrize(
    "ubah, pesan",
    [
        (lambda d: d.pop("kelas"), "kunci wajib"),
        (lambda d: d["kelas"].update({"kucing": {"syarat": [{"fitur": "x", "min": 1}]}}), "tidak dikenal"),
        (lambda d: d["kelas"]["vegetasi"]["syarat"][0].update({"maks": 0.1}), "min > maks"),
        (lambda d: d["kelas"]["vegetasi"]["syarat"][0].pop("min"), "min`/`maks"),
        (lambda d: d["kelas"]["vegetasi"]["syarat"][0].update({"lunak": -1}), "lunak"),
        (lambda d: d["kelas"]["vegetasi"]["syarat"][0].update({"min": "tinggi"}), "angka"),
        (lambda d: d.update({"kelas_keluaran": ["bangunan_atap"]}), "kelas_keluaran"),
        (lambda d: d.update({"tingkat2": [{"dari": "vegetasi", "ke": "x", "syarat": []}]}), "tingkat2"),
    ],
)
def test_validasi_menolak(ubah, pesan):
    import copy

    d = copy.deepcopy(ATURAN_MINI)
    ubah(d)
    with pytest.raises(GalatKonfigurasi, match=pesan):
        muat_aturan(d)


def test_berkas_tidak_ada():
    with pytest.raises(GalatKonfigurasi):
        muat_aturan("tidak_ada.yaml")


def test_keanggotaan_lunak_dan_keras():
    x = torch.tensor([0.0, 0.4, 0.5, 0.6, 1.0])
    assert torch.allclose(keanggotaan(x, 0.5, None, 0.2), torch.tensor([0.0, 0.0, 0.5, 1.0, 1.0]), atol=1e-6)
    assert torch.equal(keanggotaan(x, 0.5, None, 0.0), torch.tensor([0.0, 0.0, 1.0, 1.0, 1.0]))
    assert torch.allclose(keanggotaan(x, None, 0.5, 0.2), torch.tensor([1.0, 1.0, 0.5, 0.0, 0.0]), atol=1e-6)


def _fitur(**kol):
    n = len(next(iter(kol.values())))
    return Fitur(n=n, nilai={k: torch.tensor(v, dtype=torch.float32) for k, v in kol.items()})


def test_klasifikasi_dan_skor():
    a = muat_aturan(ATURAN_MINI)
    f = _fitur(ndvi=[0.8, 0.1, 0.4, -0.5], mndwi=[-0.5, -0.4, -0.3, -0.1])
    h = klasifikasi(f, a)
    nama = [h.nama_kelas[i] for i in h.kelas.tolist()]
    assert nama[0] == "vegetasi"
    assert nama[1] == "tanah_terbuka"
    assert nama[2] == KELAS_LAIN  # ndvi 0,4: tanggung, skor < ambang
    assert nama[3] == "air"  # lewat alternatif (ATAU)
    assert torch.all((h.skor >= 0) & (h.skor <= 1))
    assert h.skor[0] > 0.9


def test_fitur_hilang_galat_kecuali_opsional():
    a = muat_aturan(ATURAN_MINI)
    with pytest.raises(GalatKonfigurasi, match="mndwi"):
        klasifikasi(_fitur(ndvi=[0.1]), a)
    import copy

    d = copy.deepcopy(ATURAN_MINI)
    d["kelas"]["air"]["syarat"][0]["opsional"] = True
    d["kelas"]["air"]["alternatif"][0]["syarat"][0]["opsional"] = True
    h = klasifikasi(_fitur(ndvi=[0.1]), muat_aturan(d))
    assert h.nama_kelas[int(h.kelas[0])] == "tanah_terbuka"


def test_tingkat2_memindahkan_kelas():
    d = dict(ATURAN_MINI)
    d["tingkat2"] = [{"dari": "tanah_terbuka", "ke": "vegetasi", "syarat": [{"fitur": "luas_m2", "maks": 10}]}]
    a = muat_aturan(d)
    nama = ["vegetasi", "tanah_terbuka", "air", KELAS_LAIN]
    f2 = _fitur(luas_m2=[5.0, 50.0])
    k, s = terapkan_tingkat2(f2, torch.tensor([1, 1]), torch.tensor([0.9, 0.9]), nama, a)
    assert k.tolist() == [0, 1]
    assert s.tolist()[1] == pytest.approx(0.9)
