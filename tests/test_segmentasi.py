import numpy as np
import torch
from skimage.segmentation import slic as sk_slic

from kayu_obia.segmentasi import (
    gabung_komponen_kecil,
    gabung_wilayah,
    komponen_terhubung,
    komponen_terhubung_torch,
    normalisasi_band,
    pasangan_tetangga,
    segmentasi,
    slic_torch,
)


def _rapat(lab):
    _, b = torch.unique(lab, return_inverse=True)
    return b.view_as(lab)


def test_slic_jumlah_dan_batas(citra_dua_wilayah):
    lab = slic_torch(citra_dua_wilayah, langkah=8, kekompakan=0.4, iterasi=5)
    assert lab.shape == (64, 64)
    n = int(lab.max()) + 1
    assert 40 <= n <= 80  # ~64 superpiksel
    # tidak ada superpiksel yang melintasi batas tegas kolom 32
    for v in torch.unique(lab):
        kol = torch.nonzero(lab == v)[:, 1]
        assert bool((kol < 32).all()) or bool((kol >= 32).all())


def test_slic_tiap_superpiksel_terhubung(citra_dua_wilayah):
    lab = slic_torch(citra_dua_wilayah, langkah=6, kekompakan=0.1, iterasi=5)
    komp = _rapat(komponen_terhubung(lab))
    assert int(komp.max()) == int(lab.max())  # jumlah komponen == jumlah label


def test_komponen_cpu_sama_dengan_torch():
    g = torch.Generator().manual_seed(1)
    lab = torch.randint(0, 3, (40, 50), generator=g)
    a = _rapat(komponen_terhubung(lab))
    b = _rapat(komponen_terhubung_torch(lab))
    # partisi identik: pasangan (a, b) satu-satu
    assert torch.unique(a * 10_000 + b).numel() == torch.unique(a).numel() == torch.unique(b).numel()


def test_gabung_komponen_kecil():
    lab = torch.zeros(20, 20, dtype=torch.long)
    lab[5:7, 5:7] = 1  # 4 piksel
    lab[10:, :] = 2
    hasil = gabung_komponen_kecil(lab, ukuran_min=10)
    assert torch.unique(hasil).numel() == 2


def test_gabung_wilayah_menyatukan_yang_mirip(citra_dua_wilayah):
    lab = slic_torch(citra_dua_wilayah, 8, 0.4, 5)
    g = gabung_wilayah(citra_dua_wilayah, lab, ambang=0.1, maks_ronde=20)
    assert torch.unique(g).numel() == 2


def test_gabung_wilayah_menghormati_ukuran_maks(citra_dua_wilayah):
    lab = slic_torch(citra_dua_wilayah, 8, 0.4, 5)
    g = gabung_wilayah(citra_dua_wilayah, lab, ambang=0.1, maks_ronde=20, ukuran_maks=600)
    assert torch.bincount(_rapat(g).reshape(-1)).max() <= 600


def test_pasangan_tetangga_unik():
    lab = torch.tensor([[0, 0, 1], [2, 2, 1], [2, 3, 3]])
    a, b = pasangan_tetangga(lab)
    pas = set(zip(a.tolist(), b.tolist(), strict=True))
    assert pas == {(0, 1), (0, 2), (1, 2), (1, 3), (2, 3)}


def test_normalisasi_band_rentang():
    x = torch.rand(2, 50, 50) * torch.tensor([10.0, 1000.0])[:, None, None]
    xn = normalisasi_band(x)
    assert xn.min() >= -0.5 and xn.max() <= 1.5
    assert abs(float(xn.median()) - 0.5) < 0.1


def test_kualitas_setara_skimage(adegan_kecil):
    """Recall batas terhadap label sintetis: SLIC torch tidak boleh jauh di bawah skimage."""
    from skimage.segmentation import find_boundaries

    x = normalisasi_band(torch.as_tensor(adegan_kecil.citra))
    lab_t = slic_torch(x, 8, 0.4, 8).numpy()
    n = int(lab_t.max()) + 1
    lab_s = sk_slic(x.permute(1, 2, 0).numpy().astype(np.float64), n_segments=n, compactness=0.4,
                    channel_axis=-1, start_label=0, enforce_connectivity=True)
    gt = find_boundaries(adegan_kecil.label, mode="thick")

    def recall(lab):
        b = find_boundaries(lab, mode="thick")
        from scipy import ndimage

        b2 = ndimage.binary_dilation(b, iterations=2)
        return (gt & b2).sum() / gt.sum()

    assert recall(lab_t) >= 0.85 * recall(lab_s)


def test_segmentasi_dengan_tekstur(adegan_kecil):
    x = normalisasi_band(torch.as_tensor(adegan_kecil.citra))
    tek = torch.rand(x.shape[1:])
    lab = segmentasi(x, tek, 8, 0.4, 5, ambang_gabung=0.1, bobot_tekstur=0.3)
    assert lab.min() == 0 and int(lab.max()) + 1 == torch.unique(lab).numel()
