"""Segmentasi: SLIC berbasis torch (GPU/CPU) dan penggabungan wilayah (RAG) sederhana.

Semua operasi berat memakai tensor torch di perangkat citra masukan, sehingga kode yang sama jalan di CPU
dan GPU. Label keluaran: tensor long (H, W) bernomor 0..N-1 berurutan.

SLIC (Achanta dkk. 2012): pusat awal di grid berlangkah S; tiap piksel dibandingkan dengan pusat di 3x3 sel
grid sekitarnya, jarak D = |c_p - c_k|^2 + (m/S)^2 |xy_p - xy_k|^2 (m = kekompakan, satuan sama dengan
warna ternormalisasi). Setelah iterasi, konektivitas ditegakkan: komponen terhubung dilabeli ulang dan
komponen kecil (< ukuran_min) digabung ke tetangga terbesar.
"""

import math

import numpy as np
import torch
import torch.nn.functional as F

# ---------------------------------------------------------------- utilitas


def _rapatkan(label: torch.Tensor) -> tuple[torch.Tensor, int]:
    """Nomori ulang label menjadi 0..N-1 berurutan."""
    unik, balik = torch.unique(label, return_inverse=True)
    return balik.view_as(label), int(unik.numel())


def pasangan_tetangga(label: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
    """Pasangan (a, b) label berbeda yang bersebelahan (4-tetangga), a < b, unik."""
    h = torch.stack([label[:, :-1].reshape(-1), label[:, 1:].reshape(-1)])
    v = torch.stack([label[:-1, :].reshape(-1), label[1:, :].reshape(-1)])
    p = torch.cat([h, v], dim=1)
    p = p[:, p[0] != p[1]]
    a = torch.minimum(p[0], p[1])
    b = torch.maximum(p[0], p[1])
    n = int(label.max().item()) + 1 if label.numel() else 1
    kunci = torch.unique(a * n + b)
    return kunci // n, kunci % n


def komponen_terhubung(label: torch.Tensor, maks_iter: int = 10_000) -> torch.Tensor:
    """Komponen terhubung 4-tetangga dari citra label (piksel bertetangga berlabel sama = satu komponen).

    Di GPU: propagasi label minimum + lompatan penunjuk (pointer jumping), seluruhnya di torch. Di CPU dipakai
    scipy.ndimage.label per nilai (jauh lebih cepat daripada propagasi iteratif untuk komponen besar).
    Keluaran: id komponen (belum dirapatkan).
    """
    if label.device.type == "cpu" and not _PAKSA_TORCH_CC:
        return _komponen_cpu(label)
    return komponen_terhubung_torch(label, maks_iter)


_PAKSA_TORCH_CC = False


def _komponen_cpu(label: torch.Tensor) -> torch.Tensor:
    from skimage.measure import label as sk_label

    arr = label.numpy().astype(np.int64)
    # skimage: piksel bertetangga bernilai sama = satu komponen; background=-1 (tidak ada latar)
    return torch.from_numpy(sk_label(arr - arr.min(), background=-1, connectivity=1).astype(np.int64))


def komponen_terhubung_torch(label: torch.Tensor, maks_iter: int = 10_000) -> torch.Tensor:
    """Versi torch murni (dipakai di GPU, dan di tes untuk dibandingkan dengan versi CPU)."""
    hgt, wid = label.shape
    komp = torch.arange(hgt * wid, device=label.device).view(hgt, wid)
    sama_h = label[:, :-1] == label[:, 1:]
    sama_v = label[:-1, :] == label[1:, :]
    for _ in range(maks_iter):
        lama = komp
        k = komp.clone()
        # kiri<->kanan, atas<->bawah
        k[:, :-1] = torch.where(sama_h, torch.minimum(k[:, :-1], komp[:, 1:]), k[:, :-1])
        k[:, 1:] = torch.where(sama_h, torch.minimum(k[:, 1:], komp[:, :-1]), k[:, 1:])
        k[:-1, :] = torch.where(sama_v, torch.minimum(k[:-1, :], komp[1:, :]), k[:-1, :])
        k[1:, :] = torch.where(sama_v, torch.minimum(k[1:, :], komp[:-1, :]), k[1:, :])
        # lompatan penunjuk: tiap piksel menunjuk ke id komponen piksel yang ditunjuknya
        datar = k.reshape(-1)
        for _ in range(4):
            datar = datar[datar]
        komp = datar.view(hgt, wid)
        if torch.equal(komp, lama):
            break
    return komp


def gabung_komponen_kecil(label: torch.Tensor, ukuran_min: int, maks_ronde: int = 8) -> torch.Tensor:
    """Gabungkan wilayah berukuran < ukuran_min ke tetangga terbesarnya (berulang). Label dirapatkan."""
    label, n = _rapatkan(label)
    for _ in range(maks_ronde):
        ukuran = torch.bincount(label.reshape(-1), minlength=n)
        kecil = ukuran < ukuran_min
        if not bool(kecil.any()) or n <= 1:
            break
        a, b = pasangan_tetangga(label)
        # tiap arah: wilayah kecil x memilih tetangga y dengan ukuran terbesar (seri: id terbesar)
        x = torch.cat([a, b])
        y = torch.cat([b, a])
        pilih = kecil[x]
        x, y = x[pilih], y[pilih]
        if x.numel() == 0:
            break
        kunci = ukuran[y].to(torch.int64) * n + y
        terbaik = torch.full((n,), -1, dtype=torch.int64, device=label.device)
        terbaik.scatter_reduce_(0, x, kunci, reduce="amax", include_self=True)
        peta = torch.arange(n, device=label.device)
        ada = terbaik >= 0
        peta[ada] = terbaik[ada] % n
        # cegah siklus a->b, b->a antar dua wilayah kecil: arahkan ke id yang lebih kecil
        siklus = peta[peta] == torch.arange(n, device=label.device)
        peta = torch.where(siklus, torch.minimum(peta, torch.arange(n, device=label.device)), peta)
        for _ in range(6):
            peta = peta[peta]
        label, n = _rapatkan(peta[label])
    return label


# ---------------------------------------------------------------- SLIC


def slic_torch(
    citra: torch.Tensor,
    langkah: int,
    kekompakan: float = 0.1,
    iterasi: int = 10,
    ukuran_min_rasio: float = 0.25,
    valid: torch.Tensor | None = None,
    potongan_baris: int = 256,
) -> torch.Tensor:
    """SLIC pada citra (C, H, W) float (band sudah ternormalisasi, mis. 0..1 atau z-skor).

    langkah: jarak grid pusat awal (piksel). kekompakan: bobot jarak ruang relatif terhadap warna.
    valid: masker (H, W) bool opsional; piksel tidak valid tetap diberi label tetapi tidak ikut memperbarui
    pusat. NaN di citra harus sudah diisi (lihat `normalisasi_band`).
    """
    c, hgt, wid = citra.shape
    dev = citra.device
    s = max(int(langkah), 1)
    ny, nx = math.ceil(hgt / s), math.ceil(wid / s)
    k = ny * nx
    # pusat awal di tengah tiap sel grid
    gy = torch.clamp((torch.arange(ny, device=dev) * s + s // 2), max=hgt - 1)
    gx = torch.clamp((torch.arange(nx, device=dev) * s + s // 2), max=wid - 1)
    py, px = torch.meshgrid(gy, gx, indexing="ij")
    py = py.reshape(-1).float()
    px = px.reshape(-1).float()
    warna = citra[:, py.long(), px.long()].T.contiguous()  # (K, C)
    bobot_ruang = (kekompakan / s) ** 2

    sel_y = (torch.arange(hgt, device=dev) // s).clamp(max=ny - 1)
    sel_x = (torch.arange(wid, device=dev) // s).clamp(max=nx - 1)
    kx = torch.arange(wid, device=dev, dtype=torch.float32)
    datar = citra.reshape(c, -1)
    label = torch.zeros(hgt * wid, dtype=torch.int64, device=dev)
    pakai = None if valid is None else valid.reshape(-1)

    for _ in range(iterasi):
        for r0 in range(0, hgt, potongan_baris):
            r1 = min(r0 + potongan_baris, hgt)
            ry = torch.arange(r0, r1, device=dev, dtype=torch.float32)
            cy = sel_y[r0:r1]
            terbaik_d = torch.full((r1 - r0, wid), float("inf"), device=dev)
            terbaik_k = torch.zeros((r1 - r0, wid), dtype=torch.int64, device=dev)
            blok = citra[:, r0:r1, :]  # (C, h, W)
            for dy in (-1, 0, 1):
                yy = cy + dy
                oky = (yy >= 0) & (yy < ny)
                yy = yy.clamp(0, ny - 1)
                for dx in (-1, 0, 1):
                    xx = sel_x + dx
                    okx = (xx >= 0) & (xx < nx)
                    xx = xx.clamp(0, nx - 1)
                    idx = yy[:, None] * nx + xx[None, :]  # (h, W)
                    dw = blok - warna[idx].permute(2, 0, 1)
                    d = (dw * dw).sum(0)
                    d = d + bobot_ruang * ((ry[:, None] - py[idx]) ** 2 + (kx[None, :] - px[idx]) ** 2)
                    d = torch.where(oky[:, None] & okx[None, :], d, torch.full_like(d, float("inf")))
                    lebih = d < terbaik_d
                    terbaik_d = torch.where(lebih, d, terbaik_d)
                    terbaik_k = torch.where(lebih, idx, terbaik_k)
            label[r0 * wid : r1 * wid] = terbaik_k.reshape(-1)
        # perbarui pusat
        lab = label if pakai is None else label[pakai]
        kol = datar if pakai is None else datar[:, pakai]
        yy_all = torch.arange(hgt * wid, device=dev) // wid
        xx_all = torch.arange(hgt * wid, device=dev) % wid
        if pakai is not None:
            yy_all, xx_all = yy_all[pakai], xx_all[pakai]
        jml = torch.bincount(lab, minlength=k).float()
        ada = jml > 0
        jumlah_w = torch.zeros((k, c), device=dev).index_add_(0, lab, kol.T)
        sy = torch.zeros(k, device=dev).index_add_(0, lab, yy_all.float())
        sx = torch.zeros(k, device=dev).index_add_(0, lab, xx_all.float())
        warna = torch.where(ada[:, None], jumlah_w / jml.clamp(min=1)[:, None], warna)
        py = torch.where(ada, sy / jml.clamp(min=1), py)
        px = torch.where(ada, sx / jml.clamp(min=1), px)

    label = label.view(hgt, wid)
    label = komponen_terhubung(label)
    label = gabung_komponen_kecil(label, max(1, int(ukuran_min_rasio * s * s)))
    return label


# ---------------------------------------------------------------- penggabungan wilayah


def gabung_wilayah(
    fitur_piksel: torch.Tensor,
    label: torch.Tensor,
    ambang: float,
    maks_ronde: int = 10,
    ukuran_maks: int | None = None,
) -> torch.Tensor:
    """Gabung wilayah bertetangga yang mirip (RAG, pasangan tetangga-terbaik-timbal-balik per ronde).

    fitur_piksel: (D, H, W) - mis. band ternormalisasi + tekstur berbobot. Bobot sisi = jarak Euklides
    rata-rata fitur kedua wilayah. Tiap ronde, wilayah a dan b digabung bila b adalah tetangga paling mirip a,
    a tetangga paling mirip b, dan jaraknya < ambang. Cara ini mencegah efek rantai (single linkage) yang
    menelan wilayah besar sekaligus. ukuran_maks (piksel) opsional membatasi besar hasil gabungan.
    """
    d, hgt, wid = fitur_piksel.shape
    dev = fitur_piksel.device
    label, n = _rapatkan(label)
    datar = fitur_piksel.reshape(d, -1).T
    lab = label.reshape(-1)
    jumlah = torch.zeros((n, d), device=dev).index_add_(0, lab, datar)
    ukuran = torch.bincount(lab, minlength=n).float()
    a, b = pasangan_tetangga(label)
    peta_total = torch.arange(n, device=dev)
    for _ in range(maks_ronde):
        if a.numel() == 0:
            break
        rata = jumlah / ukuran.clamp(min=1)[:, None]
        w = torch.linalg.vector_norm(rata[a] - rata[b], dim=1)
        if ukuran_maks is not None:
            w = torch.where(ukuran[a] + ukuran[b] > ukuran_maks, torch.full_like(w, float("inf")), w)
        x = torch.cat([a, b])
        y = torch.cat([b, a])
        ww = torch.cat([w, w])
        minw = torch.full((n,), float("inf"), device=dev).scatter_reduce_(0, x, ww, reduce="amin")
        calon = ww == minw[x]
        terbaik = torch.full((n,), -1, dtype=torch.int64, device=dev)
        terbaik.scatter_reduce_(0, x[calon], y[calon], reduce="amin", include_self=False)
        idx = torch.arange(n, device=dev)
        ok = (terbaik >= 0) & (minw < ambang)
        tb = terbaik.clamp(min=0)
        timbal = ok & ok[tb] & (terbaik[tb] == idx)
        if not bool(timbal.any()):
            break
        tujuan = torch.where(timbal, torch.minimum(idx, tb), idx)
        # rapatkan id baru
        unik, baru = torch.unique(tujuan, return_inverse=True)
        n2 = int(unik.numel())
        jumlah = torch.zeros((n2, d), device=dev).index_add_(0, baru, jumlah)
        ukuran = torch.zeros(n2, device=dev).index_add_(0, baru, ukuran)
        peta_total = baru[peta_total]
        a2, b2 = baru[a], baru[b]
        beda = a2 != b2
        a2, b2 = torch.minimum(a2[beda], b2[beda]), torch.maximum(a2[beda], b2[beda])
        kunci = torch.unique(a2 * n2 + b2)
        a, b = kunci // n2, kunci % n2
        n = n2
    return peta_total[label]


# ---------------------------------------------------------------- normalisasi


def hitung_rentang(
    citra: torch.Tensor, valid: torch.Tensor | None = None, persen=(2.0, 98.0)
) -> tuple[torch.Tensor, torch.Tensor]:
    """Persentil bawah/atas tiap band (sampel maks 1 juta piksel valid) -> (lo, hi), masing-masing (C,)."""
    c = citra.shape[0]
    datar = citra.reshape(c, -1)
    pilih = torch.isfinite(datar).all(0)
    if valid is not None:
        pilih &= valid.reshape(-1)
    contoh = datar[:, pilih]
    if contoh.shape[1] > 1_000_000:
        g = torch.Generator(device="cpu").manual_seed(0)
        idx = torch.randperm(contoh.shape[1], generator=g)[:1_000_000].to(contoh.device)
        contoh = contoh[:, idx]
    if contoh.shape[1] == 0:
        return torch.zeros(c, device=citra.device), torch.ones(c, device=citra.device)
    q = torch.quantile(contoh.float(), torch.tensor([persen[0] / 100, persen[1] / 100], device=citra.device), dim=1)
    return q[0], q[1]


def normalisasi_band(
    citra: torch.Tensor,
    valid: torch.Tensor | None = None,
    persen=(2.0, 98.0),
    rentang: tuple[torch.Tensor, torch.Tensor] | None = None,
) -> torch.Tensor:
    """Skala tiap band ke ~0..1 memakai persentil (atau `rentang` yang sudah dihitung, mis. sama untuk semua
    tile satu citra); NaN diisi 0."""
    lo, hi = rentang if rentang is not None else hitung_rentang(citra, valid, persen)
    lo, hi = lo.to(citra.device)[:, None, None], hi.to(citra.device)[:, None, None]
    hasil = ((citra - lo) / (hi - lo).clamp(min=1e-6)).clamp(-0.5, 1.5)
    return torch.nan_to_num(hasil, nan=0.0)


def segmentasi(
    citra_norm: torch.Tensor,
    tekstur: torch.Tensor | None,
    langkah: int,
    kekompakan: float,
    iterasi: int,
    ambang_gabung: float | None,
    bobot_tekstur: float = 1.0,
    ronde_gabung: int = 10,
    ukuran_maks_gabung: int | None = None,
    valid: torch.Tensor | None = None,
) -> torch.Tensor:
    """SLIC + (opsional) penggabungan wilayah pada [band, bobot_tekstur * tekstur]."""
    label = slic_torch(citra_norm, langkah, kekompakan, iterasi, valid=valid)
    if ambang_gabung:
        f = citra_norm if tekstur is None else torch.cat([citra_norm, bobot_tekstur * tekstur[None]], 0)
        label = gabung_wilayah(f, label, ambang_gabung, ronde_gabung, ukuran_maks_gabung)
    label, _ = _rapatkan(label)
    return label


def lebarkan(masker: torch.Tensor, r: int) -> torch.Tensor:
    """Dilasi biner (H, W) dengan kotak (2r+1)."""
    if r <= 0:
        return masker
    return F.max_pool2d(masker[None, None].float(), 2 * r + 1, stride=1, padding=r)[0, 0] > 0
