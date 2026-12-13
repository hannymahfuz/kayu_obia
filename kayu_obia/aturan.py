"""Klasifikasi objek berbasis aturan yang bisa disetel (YAML/JSON; nanti baris tabel `aturan` di DB).

Tiap kelas punya daftar syarat {fitur, min, maks, lunak, bobot, opsional}. Keanggotaan tiap syarat bersifat
"fuzzy" linear: bernilai 0,5 tepat di ambang, naik/turun ke 1/0 dalam selang selebar `lunak` (satuan fitur).
`lunak: 0` berarti syarat keras (0 atau 1).

Skor kelas = rata-rata geometrik berbobot keanggotaan syaratnya (satu syarat bernilai 0 -> skor 0).
Kelas pemenang = skor tertinggi (seri: `prioritas` lebih kecil menang). Bila skor tertinggi < `ambang_skor`,
objek diberi kelas `lainnya`.
Keyakinan (0..1) = s1 - 0,5 * s2 (s1, s2 = skor tertinggi dan kedua): tinggi bila pemenang jelas.
"""

import copy
import json
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

import torch
import yaml

from kayu_obia.fitur import Fitur

KELAS_BAKU = ("tumpukan_kayu", "tanah_terbuka", "vegetasi", "bangunan_atap", "air", "awan_bayangan")
KELAS_LAIN = "lainnya"
PROFIL_BAWAAN = ("sentinel2", "vhr")


class GalatKonfigurasi(ValueError):
    pass


# ---------------------------------------------------------------- pemuatan & validasi


def _baca_berkas(path: Path) -> dict:
    teks = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        return json.loads(teks)
    return yaml.safe_load(teks)


def muat_aturan(sumber: str | Path | dict) -> dict:
    """Muat konfigurasi: nama profil bawaan ('sentinel2', 'vhr'), path .yaml/.yml/.json, atau dict.

    Hasilnya sudah divalidasi dan dilengkapi nilai bawaan.
    """
    if isinstance(sumber, dict):
        data = copy.deepcopy(sumber)
    elif isinstance(sumber, str) and sumber in PROFIL_BAWAAN:
        teks = resources.files("kayu_obia.konfigurasi").joinpath(f"{sumber}.yaml").read_text(encoding="utf-8")
        data = yaml.safe_load(teks)
    else:
        path = Path(sumber)
        if not path.is_file():
            raise GalatKonfigurasi(f"berkas aturan tidak ditemukan: {path}")
        data = _baca_berkas(path)
    return validasi(data)


def _angka(nilai, jalur: str) -> float:
    if isinstance(nilai, bool) or not isinstance(nilai, (int, float)):
        raise GalatKonfigurasi(f"{jalur} harus angka, bukan {nilai!r}")
    return float(nilai)


def validasi(data: dict) -> dict:
    if not isinstance(data, dict):
        raise GalatKonfigurasi("konfigurasi harus objek/dict")
    for k in ("profil", "kelas"):
        if k not in data:
            raise GalatKonfigurasi(f"kunci wajib hilang: {k}")
    kelas = data["kelas"]
    if not isinstance(kelas, dict) or not kelas:
        raise GalatKonfigurasi("`kelas` harus dict tidak kosong")
    for nama, isi in kelas.items():
        if nama not in KELAS_BAKU:
            raise GalatKonfigurasi(f"kelas tidak dikenal: {nama} (yang sah: {', '.join(KELAS_BAKU)})")
        if not isinstance(isi, dict) or not isinstance(isi.get("syarat"), list) or not isi["syarat"]:
            raise GalatKonfigurasi(f"kelas {nama}: `syarat` harus daftar tidak kosong")
        isi.setdefault("prioritas", KELAS_BAKU.index(nama))
        alt = isi.setdefault("alternatif", [])
        if not isinstance(alt, list) or any(not isinstance(a, dict) or not a.get("syarat") for a in alt):
            raise GalatKonfigurasi(f"kelas {nama}: `alternatif` harus daftar {{syarat: [...]}}")
        himpunan = [("syarat", isi["syarat"])] + [(f"alternatif[{j}].syarat", a["syarat"]) for j, a in enumerate(alt)]
        for jalur_h, daftar in himpunan:
            if not isinstance(daftar, list) or not daftar:
                raise GalatKonfigurasi(f"kelas {nama}.{jalur_h}: harus daftar tidak kosong")
            _validasi_syarat(nama, jalur_h, daftar)
    data["ambang_skor"] = _angka(data.get("ambang_skor", 0.3), "ambang_skor")
    t2 = data.setdefault("tingkat2", [])
    if not isinstance(t2, list):
        raise GalatKonfigurasi("`tingkat2` harus daftar aturan {dari, ke, syarat}")
    for j, r in enumerate(t2):
        if not isinstance(r, dict) or r.get("dari") not in kelas or r.get("ke") not in (*kelas, KELAS_LAIN):
            raise GalatKonfigurasi(f"tingkat2[{j}]: `dari`/`ke` harus kelas yang didefinisikan")
        if not isinstance(r.get("syarat"), list) or not r["syarat"]:
            raise GalatKonfigurasi(f"tingkat2[{j}]: `syarat` harus daftar tidak kosong")
        _validasi_syarat(f"tingkat2[{j}]", "syarat", r["syarat"])
        r["ambang"] = _angka(r.get("ambang", 0.5), f"tingkat2[{j}].ambang")
    keluar = data.setdefault("kelas_keluaran", ["tumpukan_kayu"])
    for k in keluar:
        if k not in kelas:
            raise GalatKonfigurasi(f"kelas_keluaran memuat kelas yang tidak didefinisikan: {k}")
    data.setdefault("label_keluaran", {})
    data.setdefault("segmentasi", {})
    data.setdefault("konteks", {})
    return data


def _validasi_syarat(nama: str, jalur_h: str, daftar: list) -> None:
    for i, s in enumerate(daftar):
        jalur = f"{nama}.{jalur_h}[{i}]" if nama.startswith("tingkat2") else f"kelas.{nama}.{jalur_h}[{i}]"
        if not isinstance(s, dict) or not isinstance(s.get("fitur"), str):
            raise GalatKonfigurasi(f"{jalur}: `fitur` wajib (teks)")
        if "min" not in s and "maks" not in s:
            raise GalatKonfigurasi(f"{jalur}: minimal salah satu dari `min`/`maks`")
        for k in ("min", "maks"):
            if k in s and s[k] is not None:
                s[k] = _angka(s[k], f"{jalur}.{k}")
        if s.get("min") is not None and s.get("maks") is not None and s["min"] > s["maks"]:
            raise GalatKonfigurasi(f"{jalur}: min > maks")
        s["lunak"] = _angka(s.get("lunak", 0.0), f"{jalur}.lunak")
        s["bobot"] = _angka(s.get("bobot", 1.0), f"{jalur}.bobot")
        if s["lunak"] < 0 or s["bobot"] <= 0:
            raise GalatKonfigurasi(f"{jalur}: lunak >= 0 dan bobot > 0")
        s["opsional"] = bool(s.get("opsional", False))


# ---------------------------------------------------------------- klasifikasi


@dataclass
class HasilKlasifikasi:
    nama_kelas: list[str]  # urutan indeks; indeks terakhir = `lainnya`
    kelas: torch.Tensor  # (N,) long
    skor: torch.Tensor  # (N,) keyakinan 0..1
    skor_kelas: torch.Tensor  # (N, K) skor mentah tiap kelas

    def nama(self, i: int) -> str:
        return self.nama_kelas[i]


def keanggotaan(x: torch.Tensor, mn: float | None, mk: float | None, lunak: float) -> torch.Tensor:
    mu = torch.ones_like(x)
    if mn is not None:
        mu = mu * (((x - mn) / lunak + 0.5).clamp(0, 1) if lunak > 0 else (x >= mn).float())
    if mk is not None:
        mu = mu * (((mk - x) / lunak + 0.5).clamp(0, 1) if lunak > 0 else (x <= mk).float())
    return torch.nan_to_num(mu, nan=0.0)


def skor_syarat(fitur: Fitur, daftar: list[dict], nama: str = "") -> torch.Tensor:
    """Rata-rata geometrik berbobot keanggotaan satu daftar syarat (N,)."""
    log_jml = torch.zeros(fitur.n, device=next(iter(fitur.nilai.values())).device)
    bobot = 0.0
    for s in daftar:
        if s["fitur"] not in fitur:
            if s["opsional"]:
                continue
            raise GalatKonfigurasi(f"kelas {nama}: fitur `{s['fitur']}` tidak tersedia untuk citra ini")
        mu = keanggotaan(fitur[s["fitur"]].float(), s.get("min"), s.get("maks"), s["lunak"])
        log_jml = log_jml + s["bobot"] * torch.log(mu.clamp(min=1e-6))
        bobot += s["bobot"]
    sk = torch.exp(log_jml / bobot) if bobot > 0 else torch.zeros_like(log_jml)
    return torch.where(sk <= 1e-5, torch.zeros_like(sk), sk)


def klasifikasi(fitur: Fitur, aturan: dict) -> HasilKlasifikasi:
    nama_kelas = sorted(aturan["kelas"], key=lambda k: aturan["kelas"][k]["prioritas"])
    skor = []
    for k in nama_kelas:
        isi = aturan["kelas"][k]
        sk = skor_syarat(fitur, isi["syarat"], k)
        for alt in isi.get("alternatif", []):  # ATAU: skor tertinggi di antara himpunan syarat
            sk = torch.maximum(sk, skor_syarat(fitur, alt["syarat"], k))
        skor.append(sk)
    m = torch.stack(skor, 1)  # (N, K), urut prioritas -> argmax mengambil indeks terkecil saat seri
    if m.shape[1] >= 2:
        top2 = torch.topk(m, 2, dim=1)
        s1, s2 = top2.values[:, 0], top2.values[:, 1]
    else:
        s1, s2 = m[:, 0], torch.zeros_like(m[:, 0])
    kelas = torch.argmax(m, dim=1)
    lain = s1 < aturan["ambang_skor"]
    kelas = torch.where(lain, torch.full_like(kelas, len(nama_kelas)), kelas)
    yakin = torch.where(lain, 1 - s1, (s1 - 0.5 * s2).clamp(0, 1))
    return HasilKlasifikasi([*nama_kelas, KELAS_LAIN], kelas, yakin, m)


def terapkan_tingkat2(
    fitur2: Fitur, kelas2: torch.Tensor, skor2: torch.Tensor, nama_kelas: list[str], aturan: dict
) -> tuple[torch.Tensor, torch.Tensor]:
    """Aturan tingkat 2 pada objek gabungan (komponen terhubung sekelas hasil tingkat 1).

    Tiap aturan {dari, ke, syarat, ambang}: objek berkelas `dari` yang skor syaratnya >= ambang berpindah ke
    kelas `ke` (mis. kandidat tumpukan terlalu kecil -> tanah_terbuka; tanah persegi bertepi tajam ->
    bangunan_atap). Aturan diterapkan berurutan. Skor objek yang berpindah = skor syarat aturan itu.
    """
    kelas2 = kelas2.clone()
    skor2 = skor2.clone()
    for r in aturan.get("tingkat2", []):
        i_dari = nama_kelas.index(r["dari"])
        i_ke = nama_kelas.index(r["ke"])
        sk = skor_syarat(fitur2, r["syarat"], f"tingkat2 {r['dari']}->{r['ke']}")
        pindah = (kelas2 == i_dari) & (sk >= r["ambang"])
        kelas2 = torch.where(pindah, torch.full_like(kelas2, i_ke), kelas2)
        skor2 = torch.where(pindah, sk, skor2)
    return kelas2, skor2
