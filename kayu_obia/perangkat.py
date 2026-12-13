"""Pemilihan perangkat torch (GPU bila ada, selain itu CPU) dan pengukur waktu per tahap."""

import os
import time
from contextlib import contextmanager

import torch


def pilih_perangkat(nama: str | None = None) -> torch.device:
    """`nama` ('cuda', 'cpu', 'cuda:1') atau env KAYU_PERANGKAT; bawaan cuda bila tersedia, selain itu cpu."""
    nama = nama or os.environ.get("KAYU_PERANGKAT")
    if nama:
        return torch.device(nama)
    return torch.device("cuda" if torch.cuda.is_available() else "cpu")


def atur_thread(n: int | None = None) -> None:
    """Jumlah thread CPU torch (env KAYU_THREAD); tidak berpengaruh pada GPU.

    Bawaan min(16, jumlah inti fisik ~ cpu_count/2): operasi SLIC dibatasi bandwidth memori, dan di mesin uji
    (18 inti/36 thread) 12-16 thread lebih cepat daripada 32."""
    n = n or int(os.environ.get("KAYU_THREAD") or 0)
    if n <= 0:
        n = max(1, min(16, (os.cpu_count() or 2) // 2))
    torch.set_num_threads(n)


def sinkron(perangkat: torch.device) -> None:
    if perangkat.type == "cuda":
        torch.cuda.synchronize(perangkat)


class Pewaktu:
    """Mencatat durasi (detik) per tahap; dengan GPU disinkronkan dulu agar waktunya jujur."""

    def __init__(self, perangkat: torch.device | None = None):
        self.perangkat = perangkat or torch.device("cpu")
        self.catatan: dict[str, float] = {}

    @contextmanager
    def tahap(self, nama: str):
        sinkron(self.perangkat)
        t0 = time.perf_counter()
        try:
            yield
        finally:
            sinkron(self.perangkat)
            self.catatan[nama] = self.catatan.get(nama, 0.0) + time.perf_counter() - t0

    def ringkas(self) -> dict[str, float]:
        return {k: round(v, 3) for k, v in self.catatan.items()}
