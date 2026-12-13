"""Bandingkan SLIC torch (kayu_obia) dengan skimage.segmentation.slic: waktu dan kualitas.

Kedua implementasi menyelesaikan fungsi jarak yang sama: D = |c|^2 + (m/S)^2 |xy|^2. skimage menskalakan citra ke
0..1 (min-maks global) lalu membagi dengan `compactness`, jadi compactness skimage = m / rentang_citra.
Kualitas diukur terhadap label sintetis: recall batas (toleransi 2 px) dan galat undersegmentasi.

Pakai: python skrip/bench_slic.py [--ukuran 1024 2048] [--thread 16] [--ulang 2] [--keluar keluaran/bench_slic.json]
"""

import argparse
import json
import time
from pathlib import Path

import numpy as np
import torch
from scipy import ndimage
from skimage.segmentation import find_boundaries
from skimage.segmentation import slic as sk_slic

from kayu_obia import sintetis
from kayu_obia.perangkat import pilih_perangkat, sinkron
from kayu_obia.segmentasi import normalisasi_band, slic_torch


def recall_batas(lab: np.ndarray, gt: np.ndarray, tol: int = 2) -> float:
    b = ndimage.binary_dilation(find_boundaries(lab, mode="thick"), iterations=tol)
    g = find_boundaries(gt, mode="thick")
    return float((g & b).sum() / max(g.sum(), 1))


def galat_undersegmentasi(lab: np.ndarray, gt: np.ndarray) -> float:
    """(sum_superpiksel min(irisan, luas - irisan) terhadap tiap wilayah acuan) / N  (Neubert & Protzel)."""
    n_s, n_g = lab.max() + 1, gt.max() + 1
    ct = np.zeros((n_s, n_g), np.int64)
    np.add.at(ct, (lab.ravel(), gt.ravel()), 1)
    luas = ct.sum(1, keepdims=True)
    return float(np.minimum(ct, luas - ct).sum() / lab.size)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ukuran", type=int, nargs="+", default=[1024, 2048])
    ap.add_argument("--thread", type=int, default=16)
    ap.add_argument("--ulang", type=int, default=2)
    ap.add_argument("--langkah", type=int, default=8)
    ap.add_argument("--kekompakan", type=float, default=0.4)
    ap.add_argument("--iterasi", type=int, default=10)
    ap.add_argument("--keluar", default="keluaran/bench_slic.json")
    a = ap.parse_args()
    torch.set_num_threads(a.thread)
    dev = pilih_perangkat()
    hasil = {"perangkat": str(dev), "thread_torch": a.thread, "langkah_px": a.langkah, "kekompakan": a.kekompakan,
             "iterasi": a.iterasi, "uji": []}
    for uk in a.ukuran:
        ad = sintetis.buat_adegan((uk, uk), 0.3, seed=7)
        x = normalisasi_band(torch.as_tensor(ad.citra)).to(dev)
        xn = x.permute(1, 2, 0).cpu().numpy().astype(np.float64)
        rentang = float(xn.max() - xn.min())
        n_seg = int(np.ceil(uk / a.langkah) ** 2)
        # torch (pemanasan sekali)
        slic_torch(x[:, :256, :256], a.langkah, a.kekompakan, 2)
        wt = []
        for _ in range(a.ulang):
            sinkron(dev)
            t = time.perf_counter()
            lt = slic_torch(x, a.langkah, a.kekompakan, a.iterasi)
            sinkron(dev)
            wt.append(time.perf_counter() - t)
        lt = lt.cpu().numpy()
        ws = []
        for _ in range(a.ulang):
            t = time.perf_counter()
            ls = sk_slic(xn, n_segments=n_seg, compactness=a.kekompakan / rentang, max_num_iter=a.iterasi,
                         channel_axis=-1, start_label=0, enforce_connectivity=True)
            ws.append(time.perf_counter() - t)
        baris = {
            "ukuran_px": uk, "megapiksel": round(uk * uk / 1e6, 2),
            "torch": {"detik": round(min(wt), 3), "jumlah_segmen": int(lt.max() + 1),
                      "recall_batas": round(recall_batas(lt, ad.label), 4),
                      "galat_underseg": round(galat_undersegmentasi(lt, ad.label), 4)},
            "skimage": {"detik": round(min(ws), 3), "jumlah_segmen": int(ls.max() + 1),
                        "recall_batas": round(recall_batas(ls, ad.label), 4),
                        "galat_underseg": round(galat_undersegmentasi(ls, ad.label), 4)},
        }
        baris["rasio_kecepatan_torch_vs_skimage"] = round(baris["skimage"]["detik"] / baris["torch"]["detik"], 2)
        print(json.dumps(baris))
        hasil["uji"].append(baris)
    Path(a.keluar).parent.mkdir(parents=True, exist_ok=True)
    Path(a.keluar).write_text(json.dumps(hasil, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
