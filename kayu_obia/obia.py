"""Alur OBIA untuk satu larik citra: normalisasi -> segmentasi -> fitur -> aturan -> raster kelas/skor.

Dipakai bersama oleh `sentinel2.py` (komposit per AOI) dan `vhr.py` (per tile).
"""

from dataclasses import dataclass

import numpy as np
import torch
import torch.nn.functional as F

from kayu_obia import aturan as modul_aturan
from kayu_obia.fitur import Fitur, hitung_fitur, peta_indeks, tambah_fitur_konteks, varians_lokal
from kayu_obia.perangkat import Pewaktu
from kayu_obia.segmentasi import komponen_terhubung, normalisasi_band, segmentasi


@dataclass
class HasilObia:
    label: torch.Tensor  # (H, W) long
    fitur: Fitur
    klas: modul_aturan.HasilKlasifikasi
    kelas_piksel: np.ndarray  # (H, W) int16, indeks ke klas.nama_kelas
    skor_piksel: np.ndarray  # (H, W) float32
    masker_konteks: dict[str, torch.Tensor]
    label2: torch.Tensor | None = None  # objek tingkat 2 (gabungan sekelas), bila ada aturan tingkat2
    fitur2: Fitur | None = None


def _ganjil(x: float, minimum: int = 3) -> int:
    v = max(minimum, int(round(x)))
    return v if v % 2 == 1 else v + 1


def haluskan(x: torch.Tensor, k: int) -> torch.Tensor:
    """Penghalusan kotak dua kali (~Gauss) per band, (C, H, W)."""
    r = k // 2
    y = x[None]
    for _ in range(2):
        y = F.avg_pool2d(F.pad(y, (r, r, r, r), mode="replicate"), k, stride=1)
    return y[0]


def masker_dari_syarat(syarat: list[dict], peta: dict[str, torch.Tensor], bentuk, dev) -> torch.Tensor:
    """Masker piksel: semua syarat {peta, min, maks} terpenuhi (keras). Peta yang tidak ada -> galat."""
    m = torch.ones(bentuk, dtype=torch.bool, device=dev)
    for s in syarat:
        if s["peta"] not in peta:
            if s.get("opsional"):
                continue
            raise modul_aturan.GalatKonfigurasi(f"konteks: peta `{s['peta']}` tidak tersedia")
        x = peta[s["peta"]]
        if s.get("min") is not None:
            m &= x >= float(s["min"])
        if s.get("maks") is not None:
            m &= x <= float(s["maks"])
    return m


def objek_dari_syarat(syarat: list[dict], fitur: Fitur) -> torch.Tensor:
    """Objek (N,) bool yang memenuhi semua syarat keras {fitur, min, maks}."""
    dev = next(iter(fitur.nilai.values())).device
    m = torch.ones(fitur.n, dtype=torch.bool, device=dev)
    for s in syarat:
        x = fitur[s["fitur"]]
        if s.get("min") is not None:
            m &= x >= float(s["min"])
        if s.get("maks") is not None:
            m &= x <= float(s["maks"])
    return m


def jalankan_obia(
    citra: np.ndarray | torch.Tensor,
    nama_band: list[str],
    ukuran_piksel: float,
    aturan: dict,
    perangkat: torch.device,
    valid: np.ndarray | torch.Tensor | None = None,
    peta_tambahan: dict[str, np.ndarray | torch.Tensor] | None = None,
    kanal_segmentasi: dict[str, float] | None = None,
    rentang: tuple[torch.Tensor, torch.Tensor] | None = None,
    pewaktu: Pewaktu | None = None,
    kecerahan_acuan: float | None = None,
) -> HasilObia:
    """citra: reflektansi (C, H, W). kanal_segmentasi: {nama peta_tambahan: bobot} yang ikut disegmentasi."""
    pw = pewaktu or Pewaktu(perangkat)
    ts = lambda x: torch.as_tensor(x, device=perangkat)  # noqa: E731
    seg = aturan.get("segmentasi", {})
    kon = aturan.get("konteks", {})
    with pw.tahap("siapkan"):
        x = ts(citra).float()
        v = None if valid is None else ts(valid).bool()
        tambahan = {k: ts(a).float() for k, a in (peta_tambahan or {}).items()}
        xn = normalisasi_band(x, v, rentang=rentang)
        kecerahan_n = xn.mean(0)
        jt = _ganjil(seg.get("jendela_tekstur_m", 5 * ukuran_piksel) / ukuran_piksel)
        tekstur = varians_lokal(kecerahan_n, jt).sqrt()
        tekstur = tekstur / torch.quantile(tekstur.reshape(-1)[:: max(1, tekstur.numel() // 500_000)], 0.98).clamp(
            min=1e-6
        )
        hk = seg.get("haluskan_m", 0.0) / ukuran_piksel
        if hk >= 1.5:  # haluskan band untuk segmentasi (pola garis batang tidak memecah superpiksel)
            xn_seg = haluskan(xn, _ganjil(hk))
        else:
            xn_seg = xn
        masukan = [xn_seg]
        for k, b in (kanal_segmentasi or {}).items():
            masukan.append(b * torch.nan_to_num(tambahan[k], nan=0.0)[None])
        xs = torch.cat(masukan, 0)
    with pw.tahap("segmentasi"):
        langkah = max(2, int(round(seg.get("langkah_m", 10 * ukuran_piksel) / ukuran_piksel)))
        gb = seg.get("gabung") or {}
        luas_maks = gb.get("luas_maks_m2")
        label = segmentasi(
            xs,
            tekstur,
            langkah=langkah,
            kekompakan=float(seg.get("kekompakan", 0.1)),
            iterasi=int(seg.get("iterasi", 10)),
            ambang_gabung=gb.get("ambang"),
            bobot_tekstur=float(gb.get("bobot_tekstur", 1.0)),
            ronde_gabung=int(gb.get("ronde", 10)),
            ukuran_maks_gabung=None if luas_maks is None else int(luas_maks / ukuran_piksel**2),
            valid=v,
        )
    with pw.tahap("fitur"):
        peta = {**peta_indeks(torch.nan_to_num(x, nan=0.0), nama_band), **tambahan}
        if "kecerahan" in peta and "kecerahan_rel" not in tambahan:
            acuan = kecerahan_acuan
            if acuan is None:
                kc = peta["kecerahan"] if v is None else peta["kecerahan"][v]
                acuan = float(kc.reshape(-1)[:: max(1, kc.numel() // 1_000_000)].median()) if kc.numel() else 1.0
            tambahan["kecerahan_rel"] = peta["kecerahan"] / max(acuan, 1e-6)
            peta["kecerahan_rel"] = tambahan["kecerahan_rel"]
        masker = {}
        if kon.get("bukaan"):
            masker["bukaan"] = masker_dari_syarat(kon["bukaan"], peta, label.shape, perangkat)
            if v is not None:
                masker["bukaan"] &= v
        cincin = max(1, int(round(kon.get("cincin_m", 3 * ukuran_piksel) / ukuran_piksel)))
        maks_jarak = float(kon.get("maks_jarak_m", 500.0))
        fitur = hitung_fitur(
            x, nama_band, label, ukuran_piksel, jendela_tekstur=jt, peta_tambahan=tambahan,
            masker_konteks=masker, maks_jarak_m=maks_jarak, valid=v, cincin_px=cincin,
        )
        if kon.get("jalan_objek"):
            jalan = objek_dari_syarat(kon["jalan_objek"], fitur)[label]
            masker["jalan"] = jalan
            tambah_fitur_konteks(fitur, label, {"jalan": jalan}, ukuran_piksel, maks_jarak, cincin)
    with pw.tahap("klasifikasi"):
        klas = modul_aturan.klasifikasi(fitur, aturan)
        kelas_t = klas.kelas[label]
        skor_t = klas.skor[label].float()
    label2 = fitur2 = None
    if aturan.get("tingkat2"):
        with pw.tahap("tingkat2"):
            # objek tingkat 2 = komponen terhubung sekelas; fitur bentuk dihitung ulang pada objek gabungan
            label2 = _rapatkan_label(komponen_terhubung(kelas_t))
            n2 = int(label2.max()) + 1
            l2 = label2.reshape(-1)
            kelas2 = torch.zeros(n2, dtype=torch.int64, device=perangkat).scatter_reduce_(
                0, l2, kelas_t.reshape(-1), reduce="amax", include_self=False
            )
            jml2 = torch.bincount(l2, minlength=n2).float()
            skor2 = torch.zeros(n2, device=perangkat).index_add_(0, l2, skor_t.reshape(-1)) / jml2.clamp(min=1)
            fitur2 = hitung_fitur(
                x, nama_band, label2, ukuran_piksel, jendela_tekstur=jt, peta_tambahan=tambahan,
                masker_konteks=masker, maks_jarak_m=maks_jarak, valid=v, cincin_px=cincin,
            )
            kelas2, skor2 = modul_aturan.terapkan_tingkat2(fitur2, kelas2, skor2, klas.nama_kelas, aturan)
            kelas_t = kelas2[label2]
            skor_t = skor2[label2]
    kelas_piksel = kelas_t.to(torch.int16).cpu().numpy()
    skor_piksel = skor_t.cpu().numpy()
    return HasilObia(label, fitur, klas, kelas_piksel, skor_piksel, masker, label2, fitur2)


def _rapatkan_label(label: torch.Tensor) -> torch.Tensor:
    _, balik = torch.unique(label, return_inverse=True)
    return balik.view_as(label)
