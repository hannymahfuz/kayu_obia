"""Pekerja unduh+komposit jarak jauh (server jagarimba/SIPANTAU), dikoordinasi oleh status.sqlite di server GPU.

- Koordinasi: tiap klaim/penandaan = satu panggilan `ssh <gpu> python -m kayu_obia.cli nasional rpc` (JSON di
  stdin). Klaim memakai lease; pembagian sel deterministik (`sel.pemilik`), curi dari ujung antrean lain bila
  antrean sendiri habis. Tidak ada status lokal yang bisa bercabang.
- Hasil: komposit dikirim lewat rsync ke `<gpu>:/data/kayu_obia/komposit/{periode}/.{nama}.part`, server GPU
  mencocokkan sha256 lalu memindahkan atomik; setelah itu berkas lokal dihapus dan sel ditandai selesai.
- Tanpa torch (KAYU_TANPA_TORCH=1): CPU jagarimba tanpa SSE4.2/AVX.
- Penjaga prod: jeda 18:30-21:00 WIB, load average 5 menit > 12, MemAvailable < 40 GB, laju terima antarmuka
  > batas MB/s.
"""

import json
import logging
import os
import subprocess
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from kayu_obia import nasional as n

log = logging.getLogger("kayu_obia.pekerja_jarak")

WIB = timezone(timedelta(hours=7))


class StatusJarak:
    """Antarmuka sama dengan nasional.Status untuk yang dipakai jalankan_unduh, lewat ssh ke server GPU."""

    def __init__(self, tujuan: str, python: str = "/data/kayu_obia/.venv/bin/python", akar: str = "/data/kayu_obia",
                 ulang: int = 6, panggil=None):
        self.tujuan = tujuan
        self.cmd = (f"cd {akar} && KAYU_AKAR={akar} KAYU_TANPA_TORCH=1 KAYU_PERANGKAT=cpu CUDA_VISIBLE_DEVICES= "
                    f"{python} -m kayu_obia.cli nasional rpc")
        self.ulang = ulang
        self._panggil = panggil or self._ssh

    def _ssh(self, data: str) -> str:
        r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=20", "-o", "ServerAliveInterval=30",
                            self.tujuan, self.cmd], input=data, capture_output=True, text=True, timeout=600)
        if r.returncode != 0:
            raise RuntimeError(f"rpc ssh gagal ({r.returncode}): {r.stderr.strip()[-300:]}")
        return r.stdout

    def rpc(self, minta: dict) -> dict:
        for i in range(self.ulang):
            try:
                keluar = self._panggil(json.dumps(minta))
                return json.loads(keluar.strip().splitlines()[-1])
            except Exception as e:  # noqa: BLE001 - jaringan internal: ulangi dengan jeda
                if i == self.ulang - 1:
                    raise
                log.warning("rpc %s gagal (%s); ulangi %d", minta.get("aksi"), str(e)[:150], i + 1)
                time.sleep(15 * (i + 1))
        return {}

    def reset_macet(self, pekerja: str) -> None:
        self.rpc({"aksi": "reset", "pekerja": pekerja})

    def ambil_unduh(self, hanya=None, maks_percobaan=3, wilayah=None, pekerja="jagarimba", curi=True,
                    lease_menit=240):
        j = self.rpc({"aksi": "ambil", "hanya": hanya, "maks_percobaan": maks_percobaan, "wilayah": wilayah,
                      "pekerja": pekerja, "curi": curi, "lease_menit": lease_menit})["job"]
        return tuple(j) if j else None

    def perpanjang(self, sel, periode, pekerja, lease_menit=240) -> bool:
        return self.rpc({"aksi": "perpanjang", "sel": sel, "periode": periode, "pekerja": pekerja,
                         "lease_menit": lease_menit})["ok"]

    def tandai_unduh(self, sel, periode, status, pekerja=None, **kolom) -> bool:
        return self.rpc({"aksi": "tandai", "sel": sel, "periode": periode, "status": status, "pekerja": pekerja,
                         "kolom": kolom})["ok"]


def pengirim(tujuan: str, akar_lokal: Path, akar_gpu: str = "/data/kayu_obia", st: StatusJarak | None = None,
             bwlimit_kb: int = 40000):
    """Fungsi `setelah(sid, periode, info)`: kirim komposit + n_valid ke GPU, cocokkan sha256, hapus lokal."""

    def kirim(sid: str, periode: str, info: dict) -> None:
        folder = akar_lokal / "komposit" / periode
        berkas = {f"{sid}.tif": folder / f"{sid}.tif", f"{sid}_nvalid.tif": folder / f"{sid}_nvalid.tif"}
        sha = {nama: n.sha256_berkas(p) for nama, p in berkas.items()}
        for nama, p in berkas.items():
            tujuan_p = f"{tujuan}:{akar_gpu}/komposit/{periode}/.{nama}.part"
            for i in range(5):
                r = subprocess.run(["rsync", "-a", "--partial", f"--bwlimit={bwlimit_kb}", "-e",
                                    "ssh -o BatchMode=yes -o ConnectTimeout=20", str(p), tujuan_p],
                                   capture_output=True, text=True, timeout=3600)
                if r.returncode == 0:
                    break
                log.warning("rsync %s gagal (%s); ulangi", nama, r.stderr.strip()[-200:])
                time.sleep(30 * (i + 1))
            else:
                raise RuntimeError(f"rsync {nama} gagal")
        hasil = (st or StatusJarak(tujuan)).rpc({"aksi": "pasang_komposit", "periode": periode, "berkas": sha})
        if not hasil.get("ok"):
            raise RuntimeError(f"pasang komposit ditolak GPU: {hasil.get('pesan')}")
        for p in berkas.values():
            p.unlink(missing_ok=True)
        log.info("%s/%s terkirim ke GPU (sha256 cocok), salinan lokal dihapus", sid, periode)

    return kirim


# ---------------------------------------------------------------- penjaga server prod


def baca_load5() -> float:
    try:
        return float(Path("/proc/loadavg").read_text().split()[1])
    except (OSError, ValueError, IndexError):
        return 0.0


def baca_rx(antarmuka: str) -> int:
    try:
        for baris in Path("/proc/net/dev").read_text().splitlines()[2:]:
            nama, _, data = baris.partition(":")
            if nama.strip() == antarmuka:
                return int(data.split()[0])
    except OSError:
        pass
    return 0


class PenjagaProd:
    """Dipanggil sebelum tiap jendela/strip/pekerjaan; menahan proses selama ada alasan jeda. Kembalikan detik."""

    def __init__(self, jeda_wib=((18, 30), (21, 0)), maks_load5: float = 12.0, min_mem_gb: float = 40.0,
                 lanjut_mem_gb: float = 45.0, maks_mbps: float = 20.0, antarmuka: str = "ens5",
                 jam=None, load=None, mem=None, rx=None, tidur=time.sleep, laju_otomatis: bool = True):
        self.jeda_wib = jeda_wib
        self.maks_load5 = maks_load5
        self.min_mem_gb = min_mem_gb
        self.lanjut_mem_gb = lanjut_mem_gb
        self.maks_mbps = maks_mbps
        self.jam = jam or (lambda: datetime.now(WIB))
        self.load = load or baca_load5
        self.mem = mem or n.memori_tersedia_gb
        self.rx = rx or (lambda: baca_rx(antarmuka))
        self.tidur = tidur
        self.laju_mbps = 0.0
        self._kunci = threading.Lock()
        self._mem_rendah = False
        self.statistik = {"detik_jeda": 0.0, "alasan": {}}
        if laju_otomatis:
            threading.Thread(target=self._ukur_laju, daemon=True).start()

    def _ukur_laju(self):
        a, t = self.rx(), time.monotonic()
        while True:
            time.sleep(5)
            b, u = self.rx(), time.monotonic()
            self.laju_mbps = (b - a) / max(u - t, 1e-3) / 1e6
            a, t = b, u

    def alasan(self) -> str | None:
        j = self.jam()
        (h0, m0), (h1, m1) = self.jeda_wib
        menit = j.hour * 60 + j.minute
        if h0 * 60 + m0 <= menit < h1 * 60 + m1:
            return "jam_sibuk"
        if self.load() > self.maks_load5:
            return "load"
        m = self.mem()
        if m < self.min_mem_gb or (self._mem_rendah and m < self.lanjut_mem_gb):
            self._mem_rendah = True
            return "memori"
        self._mem_rendah = False
        if self.laju_mbps > self.maks_mbps:
            return "bandwidth"
        return None

    def __call__(self) -> float:
        total = 0.0
        terakhir = None
        while True:
            with self._kunci:
                a = self.alasan()
            if a is None:
                if terakhir:
                    log.warning("lanjut setelah jeda %s %.0f dtk", terakhir, total)
                return total
            if a != terakhir:
                log.warning("jeda: %s (load5 %.1f, mem %.0f GB, laju %.1f MB/s)", a, self.load(), self.mem(),
                            self.laju_mbps)
                terakhir = a
            dt = 2.0 if a == "bandwidth" else 60.0
            self.tidur(dt)
            total += dt
            self.statistik["detik_jeda"] += dt
            self.statistik["alasan"][a] = self.statistik["alasan"].get(a, 0) + dt


def jalankan(akar: Path, tujuan: str, pekerja: str = "jagarimba", wilayah=None, maks=None, cfg: dict | None = None,
             maks_mbps: float = 20.0) -> int:
    """Loop pekerja jagarimba: klaim -> unduh+komposit (numpy) -> kirim -> tandai selesai."""
    os.environ["KAYU_TANPA_TORCH"] = "1"
    st = StatusJarak(tujuan)
    n.PENJAGA = PenjagaProd(maks_mbps=maks_mbps)
    cfg = {"paralel": 3, "min_tersedia_gb": 40, "lanjut_tersedia_gb": 45, **(cfg or {})}
    return n.jalankan_unduh(akar, maks=maks, cfg=cfg, wilayah=wilayah, pekerja=pekerja, st=st,
                            setelah=pengirim(tujuan, akar, st=st))
