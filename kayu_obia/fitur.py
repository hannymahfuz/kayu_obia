"""Fitur per objek, dihitung tervektor di torch (index_add_/scatter_reduce, tanpa loop per objek).

Kelompok fitur:
- spektral : rata_<band>, sd_<band>, ndvi, bsi, mndwi, ndwi, kecerahan, sd_kecerahan, indeks_hijau
- tekstur  : varians_lokal, energi_gradien, koherensi_gradien, rasio_arah
             (koherensi = (l1-l2)/(l1+l2) dari tensor struktur gradien di bagian dalam objek; pola garis batang
             kayu yang sejajar memberi koherensi tinggi, tajuk pohon/tanah memberi koherensi rendah)
- bentuk   : luas_m2, keliling_m, kekompakan (4 pi A / P^2), elongasi (akar rasio eigen momen kedua),
             kepersegian (A / luas kotak berputar sepanjang sumbu utama), panjang_m, lebar_m
- konteks  : jarak_<nama>_m = jarak minimum objek ke piksel masker konteks (mis. bukaan, jalan)
- tambahan : rata-rata peta per piksel apa pun yang diberikan (mis. dndvi, frak_bukaan_baru)

Catatan: "kotak minimum berputar" didekati dengan kotak sejajar sumbu utama (momen kedua). Untuk objek
persegi panjang hasilnya sama dengan kotak minimum; untuk bentuk lain sedikit lebih besar.
"""

import math
from dataclasses import dataclass, field

import torch
import torch.nn.functional as F

EPS = 1e-6


@dataclass
class Fitur:
    n: int
    nilai: dict[str, torch.Tensor] = field(default_factory=dict)

    def __getitem__(self, k: str) -> torch.Tensor:
        return self.nilai[k]

    def __contains__(self, k: str) -> bool:
        return k in self.nilai

    def nama(self) -> list[str]:
        return list(self.nilai)

    def ke_numpy(self) -> dict:
        return {k: v.detach().cpu().numpy() for k, v in self.nilai.items()}


# ---------------------------------------------------------------- peta per piksel


def _rasio(a: torch.Tensor, b: torch.Tensor) -> torch.Tensor:
    return (a - b) / (a + b).abs().clamp(min=EPS)


def peta_indeks(citra: torch.Tensor, nama_band: list[str]) -> dict[str, torch.Tensor]:
    """Indeks per piksel yang bisa dihitung dari band yang tersedia."""
    b = {n: citra[i] for i, n in enumerate(nama_band)}
    peta: dict[str, torch.Tensor] = {}
    tampak = [b[n] for n in ("red", "green", "blue") if n in b]
    if tampak:
        peta["kecerahan"] = torch.stack(tampak).mean(0)
    if "nir" in b and "red" in b:
        peta["ndvi"] = _rasio(b["nir"], b["red"])
    if all(n in b for n in ("swir16", "red", "nir", "blue")):
        peta["bsi"] = _rasio(b["swir16"] + b["red"], b["nir"] + b["blue"])
    if "green" in b and "swir16" in b:
        peta["mndwi"] = _rasio(b["green"], b["swir16"])
    if "green" in b and "nir" in b:
        peta["ndwi"] = _rasio(b["green"], b["nir"])
    if all(n in b for n in ("red", "green", "blue")):
        jml = (b["red"] + b["green"] + b["blue"]).clamp(min=EPS)
        peta["indeks_hijau"] = (2 * b["green"] - b["red"] - b["blue"]) / jml
        peta["rasio_biru"] = b["blue"] / jml
        peta["rasio_merah"] = b["red"] / jml
    return peta


def varians_lokal(x: torch.Tensor, jendela: int) -> torch.Tensor:
    """Varians dalam jendela kotak (H, W)."""
    r = jendela // 2
    x4 = x[None, None]
    m = F.avg_pool2d(F.pad(x4, (r, r, r, r), mode="replicate"), jendela, stride=1)
    m2 = F.avg_pool2d(F.pad(x4 * x4, (r, r, r, r), mode="replicate"), jendela, stride=1)
    return (m2 - m * m).clamp(min=0)[0, 0]


def gradien_sobel(x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
    k = torch.tensor([[-1.0, 0.0, 1.0], [-2.0, 0.0, 2.0], [-1.0, 0.0, 1.0]], device=x.device) / 8.0
    x4 = F.pad(x[None, None], (1, 1, 1, 1), mode="replicate")
    gx = F.conv2d(x4, k[None, None])[0, 0]
    gy = F.conv2d(x4, k.T[None, None])[0, 0]
    return gx, gy


def _chamfer(m: torch.Tensor, langkah: float, n_iter: int, besar: float) -> torch.Tensor:
    d = torch.where(m, torch.zeros((), device=m.device), torch.tensor(besar, device=m.device))
    akar2 = math.sqrt(2) * langkah
    for _ in range(n_iter):
        p = F.pad(d[None, None], (1, 1, 1, 1), value=besar)[0, 0]
        silang = torch.minimum(torch.minimum(p[:-2, 1:-1], p[2:, 1:-1]), torch.minimum(p[1:-1, :-2], p[1:-1, 2:]))
        diag = torch.minimum(torch.minimum(p[:-2, :-2], p[:-2, 2:]), torch.minimum(p[2:, :-2], p[2:, 2:]))
        baru = torch.minimum(d, torch.minimum(silang + langkah, diag + akar2))
        if torch.equal(baru, d):
            break
        d = baru
    return d


def jarak_ke_masker(masker: torch.Tensor, ukuran_piksel: float, maks_m: float, maks_iter: int = 64) -> torch.Tensor:
    """Jarak (m) tiap piksel ke piksel True terdekat, chamfer 8-tetangga (1, sqrt 2), dipotong di maks_m.

    Seluruhnya torch (min-pool berulang). Sampai maks_iter piksel jaraknya dihitung di resolusi penuh; bila
    maks_m lebih jauh, sisanya diisi perkiraan dari grid kasar (galat maksimum ~ ukuran sel kasar).
    """
    maks_px = maks_m / ukuran_piksel
    besar = float(maks_m) * 10
    d = _chamfer(masker, ukuran_piksel, min(maks_iter, math.ceil(maks_px) + 1), besar)
    f = max(1, math.ceil(maks_px / maks_iter))
    if f > 1:
        hgt, wid = masker.shape
        ph, pw = (-hgt) % f, (-wid) % f
        mk = F.max_pool2d(F.pad(masker[None, None].float(), (0, pw, 0, ph)), f, stride=f)[0, 0] > 0
        dk = _chamfer(mk, ukuran_piksel * f, min(maks_iter, math.ceil(maks_px / f) + 1), besar)
        dk = dk.repeat_interleave(f, 0).repeat_interleave(f, 1)[:hgt, :wid]
        jangkau = maks_iter * ukuran_piksel  # batas jarak yang pasti tercakup lintasan halus
        d = torch.where(d <= jangkau, d, torch.maximum(dk, torch.tensor(jangkau, device=d.device)))
    return d.clamp(max=maks_m)


# ---------------------------------------------------------------- reduksi per objek


def _jumlah(lab: torch.Tensor, nilai: torch.Tensor, n: int) -> torch.Tensor:
    return torch.zeros(n, device=nilai.device, dtype=nilai.dtype).index_add_(0, lab, nilai)


def _rata_sd(lab: torch.Tensor, x: torch.Tensor, n: int, jml: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
    m = _jumlah(lab, x, n) / jml.clamp(min=1)
    d = x - m[lab]  # dua lintasan (terpusat): lebih teliti daripada E[x^2] - E[x]^2 di float32
    v = _jumlah(lab, d * d, n) / jml.clamp(min=1)
    return m, v.sqrt()


def _eigen2(a: torch.Tensor, b: torch.Tensor, c: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
    """Nilai eigen matriks simetris [[a, b], [b, c]] (l1 >= l2)."""
    tr = a + c
    det = (a - c) ** 2 + 4 * b * b
    akar = det.clamp(min=0).sqrt()
    return (tr + akar) / 2, ((tr - akar) / 2).clamp(min=0)


def hitung_fitur(
    citra: torch.Tensor,
    nama_band: list[str],
    label: torch.Tensor,
    ukuran_piksel: float,
    jendela_tekstur: int = 5,
    peta_tambahan: dict[str, torch.Tensor] | None = None,
    masker_konteks: dict[str, torch.Tensor] | None = None,
    maks_jarak_m: float = 500.0,
    valid: torch.Tensor | None = None,
    cincin_px: int = 5,
) -> Fitur:
    """Fitur per objek untuk citra reflektansi (C, H, W) dan label 0..N-1 (H, W)."""
    dev = citra.device
    c, hgt, wid = citra.shape
    lab = label.reshape(-1)
    n = int(lab.max().item()) + 1
    jml = torch.bincount(lab, minlength=n).float()
    out: dict[str, torch.Tensor] = {"jumlah_piksel": jml}
    citra = torch.nan_to_num(citra, nan=0.0)

    # spektral
    for i, nb in enumerate(nama_band):
        m, s = _rata_sd(lab, citra[i].reshape(-1), n, jml)
        out[f"rata_{nb}"] = m
        out[f"sd_{nb}"] = s
    indeks = peta_indeks(citra, nama_band)
    for k, v in indeks.items():
        m, s = _rata_sd(lab, v.reshape(-1), n, jml)
        out[k] = m
        if k == "kecerahan":
            out["sd_kecerahan"] = s
            out["cv_objek"] = s / m.abs().clamp(min=1e-3)  # sebaran di dalam objek, bebas skala DN
    if valid is not None:
        out["frak_valid"] = _jumlah(lab, valid.reshape(-1).float(), n) / jml.clamp(min=1)

    # tekstur (pada kecerahan; bila tidak ada band tampak, band pertama)
    dasar = indeks.get("kecerahan", citra[0])
    vl = varians_lokal(dasar, jendela_tekstur)
    out["varians_lokal"] = _jumlah(lab, vl.reshape(-1), n) / jml.clamp(min=1)
    # koefisien variasi lokal (simpangan / rata-rata jendela): tidak bergantung skala DN sensor
    r = jendela_tekstur // 2
    mlok = F.avg_pool2d(F.pad(dasar[None, None], (r, r, r, r), mode="replicate"), jendela_tekstur, stride=1)[0, 0]
    cv = vl.sqrt() / mlok.abs().clamp(min=1e-3)
    gx, gy = gradien_sobel(dasar)
    # bagian dalam objek: piksel yang ke-4 tetangganya berlabel sama (tepi objek tidak dihitung)
    dalam = _bagian_dalam(label)
    w = dalam.reshape(-1).float()
    jml_dalam = _jumlah(lab, w, n)
    jxx = _jumlah(lab, (gx * gx).reshape(-1) * w, n)
    jyy = _jumlah(lab, (gy * gy).reshape(-1) * w, n)
    jxy = _jumlah(lab, (gx * gy).reshape(-1) * w, n)
    l1, l2 = _eigen2(jxx, jxy, jyy)
    out["energi_gradien"] = (jxx + jyy) / jml_dalam.clamp(min=1)
    rata_dasar = _jumlah(lab, dasar.reshape(-1), n) / jml.clamp(min=1)
    out["gradien_rel"] = out["energi_gradien"].sqrt() / rata_dasar.abs().clamp(min=1e-3)
    out["koherensi_gradien"] = torch.where(jml_dalam > 0, (l1 - l2) / (l1 + l2 + EPS), torch.zeros_like(l1))
    out["rasio_arah"] = torch.sqrt((l1 + EPS) / (l2 + EPS)).clamp(max=100.0)
    out["frak_dalam"] = jml_dalam / jml.clamp(min=1)
    # gradien bersih |sum g| / sum |g|: ~1 untuk satu tepi (mis. batas tanah-hutan), ~0 untuk garis berulang
    # (gradien berganti tanda di tiap batang), jadi membedakan tumpukan dari tepi bukaan/jalan
    sgx = _jumlah(lab, gx.reshape(-1) * w, n)
    sgy = _jumlah(lab, gy.reshape(-1) * w, n)
    sabs = _jumlah(lab, (gx * gx + gy * gy).sqrt().reshape(-1) * w, n)
    out["gradien_bersih"] = torch.where(
        sabs > 0, torch.sqrt(sgx * sgx + sgy * sgy) / sabs.clamp(min=EPS), torch.ones_like(sabs)
    )
    # cv_lokal di bagian dalam objek (bila objek terlalu kecil untuk punya bagian dalam: seluruh objek)
    cvd = _jumlah(lab, cv.reshape(-1) * w, n)
    cva = _jumlah(lab, cv.reshape(-1), n)
    out["cv_lokal"] = torch.where(jml_dalam > 0, cvd / jml_dalam.clamp(min=1), cva / jml.clamp(min=1))
    # kontras tepi: rata-rata |gradien| relatif di piksel tepi objek (atap/tumpukan bertepi tajam)
    gm = (gx * gx + gy * gy).sqrt() / mlok.abs().clamp(min=1e-3)
    wt = 1.0 - w
    out["kontras_tepi"] = _jumlah(lab, gm.reshape(-1) * wt, n) / _jumlah(lab, wt, n).clamp(min=1)

    # bentuk (koordinat dalam meter)
    yy = (torch.arange(hgt * wid, device=dev) // wid).float() * ukuran_piksel
    xx = (torch.arange(hgt * wid, device=dev) % wid).float() * ukuran_piksel
    luas = jml * ukuran_piksel**2
    out["luas_m2"] = luas
    my = _jumlah(lab, yy, n) / jml.clamp(min=1)
    mx = _jumlah(lab, xx, n) / jml.clamp(min=1)
    dy = yy - my[lab]
    dx = xx - mx[lab]
    cyy = _jumlah(lab, dy * dy, n) / jml.clamp(min=1)
    cxx = _jumlah(lab, dx * dx, n) / jml.clamp(min=1)
    cxy = _jumlah(lab, dx * dy, n) / jml.clamp(min=1)
    e1, e2 = _eigen2(cxx, cxy, cyy)
    piksel_var = ukuran_piksel**2 / 12.0
    out["elongasi"] = torch.sqrt((e1 + piksel_var) / (e2 + piksel_var))
    sudut = 0.5 * torch.atan2(2 * cxy, cxx - cyy)
    cs, sn = torch.cos(sudut)[lab], torch.sin(sudut)[lab]
    u = dx * cs + dy * sn
    v = -dx * sn + dy * cs
    umin = torch.full((n,), float("inf"), device=dev).scatter_reduce_(0, lab, u, reduce="amin")
    umax = torch.full((n,), -float("inf"), device=dev).scatter_reduce_(0, lab, u, reduce="amax")
    vmin = torch.full((n,), float("inf"), device=dev).scatter_reduce_(0, lab, v, reduce="amin")
    vmax = torch.full((n,), -float("inf"), device=dev).scatter_reduce_(0, lab, v, reduce="amax")
    pj = umax - umin + ukuran_piksel
    lb = vmax - vmin + ukuran_piksel
    out["panjang_m"] = torch.maximum(pj, lb)
    out["lebar_m"] = torch.minimum(pj, lb)
    out["kepersegian"] = (luas / (pj * lb).clamp(min=EPS)).clamp(max=1.0)
    out["orientasi_deg"] = torch.rad2deg(sudut)

    # keliling: sisi piksel yang berbatasan dengan label lain atau tepi citra
    tepi = torch.zeros(n, device=dev)
    beda_h = (label[:, :-1] != label[:, 1:]).float()
    tepi.index_add_(0, label[:, :-1].reshape(-1), beda_h.reshape(-1))
    tepi.index_add_(0, label[:, 1:].reshape(-1), beda_h.reshape(-1))
    beda_v = (label[:-1, :] != label[1:, :]).float()
    tepi.index_add_(0, label[:-1, :].reshape(-1), beda_v.reshape(-1))
    tepi.index_add_(0, label[1:, :].reshape(-1), beda_v.reshape(-1))
    for garis in (label[0, :], label[-1, :], label[:, 0], label[:, -1]):
        tepi.index_add_(0, garis.reshape(-1), torch.ones(garis.numel(), device=dev))
    kel = tepi * ukuran_piksel
    out["keliling_m"] = kel
    out["kekompakan"] = (4 * math.pi * luas / (kel * kel).clamp(min=EPS)).clamp(max=1.0)

    # tambahan & konteks
    for k, peta in (peta_tambahan or {}).items():
        out[k] = _jumlah(lab, torch.nan_to_num(peta.float(), nan=0.0).reshape(-1), n) / jml.clamp(min=1)
    hasil = Fitur(n=n, nilai=out)
    if masker_konteks:
        tambah_fitur_konteks(hasil, label, masker_konteks, ukuran_piksel, maks_jarak_m, cincin_px)
    return hasil


def _bagian_dalam(label: torch.Tensor) -> torch.Tensor:
    p = F.pad(label[None, None].float(), (1, 1, 1, 1), mode="replicate")[0, 0]
    lf = label.float()
    return (p[:-2, 1:-1] == lf) & (p[2:, 1:-1] == lf) & (p[1:-1, :-2] == lf) & (p[1:-1, 2:] == lf)


def tambah_fitur_konteks(
    fitur: Fitur,
    label: torch.Tensor,
    masker_konteks: dict[str, torch.Tensor],
    ukuran_piksel: float,
    maks_jarak_m: float = 500.0,
    cincin_px: int = 5,
) -> None:
    """Tambahkan jarak_<nama>_m (jarak minimum objek ke masker) dan frak_<nama>_sekitar (fraksi masker di
    jendela 2r+1 sekitar piksel tepi objek: "apakah objek dikelilingi bukaan?") ke `fitur`."""
    dev = label.device
    lab = label.reshape(-1)
    n = fitur.n
    tepi_obj = (~_bagian_dalam(label)).reshape(-1).float()
    jml_tepi = _jumlah(lab, tepi_obj, n)
    r = max(1, int(cincin_px))
    for k, msk in masker_konteks.items():
        d = jarak_ke_masker(msk, ukuran_piksel, maks_jarak_m)
        fitur.nilai[f"jarak_{k}_m"] = torch.full((n,), float("inf"), device=dev).scatter_reduce_(
            0, lab, d.reshape(-1), reduce="amin"
        )
        # hanya tetangga berlabel lain (cincin di luar objek) yang dihitung
        lp = F.pad(label[None, None].float(), (r, r, r, r), mode="replicate")[0, 0]
        mp = F.pad(msk[None, None].float(), (r, r, r, r), mode="replicate")[0, 0]
        lf = label.float()
        hgt, wid = label.shape
        beda_m = torch.zeros_like(lf)
        beda = torch.zeros_like(lf)
        lompat = max(1, r // 2)  # sampel jendela berjarak agar murah untuk cincin lebar
        for dy in range(0, 2 * r + 1, lompat):
            for dx in range(0, 2 * r + 1, lompat):
                lain = (lp[dy : dy + hgt, dx : dx + wid] != lf).float()
                beda += lain
                beda_m += lain * mp[dy : dy + hgt, dx : dx + wid]
        fitur.nilai[f"frak_{k}_sekitar"] = _jumlah(lab, beda_m.reshape(-1) * tepi_obj, n) / _jumlah(
            lab, beda.reshape(-1) * tepi_obj, n
        ).clamp(min=1)
