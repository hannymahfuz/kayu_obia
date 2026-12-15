"""Citra Sentinel-2 sebelum/sesudah untuk peta Early Warning › Tumpukan Kayu (15 Des 2026).

Sumber = komposit median yang dipakai analisis (komposit/<periode>/<sel>.tif, int16 reflektansi x 10000, UTM 10 m,
band blue, green, red, nir, swir16, swir22). Dua langkah:

1. `perbarui_pratinjau`: per (periode, sel) buat pratinjau RGB uint8 EPSG:3857 10 m, COG JPEG + overview
   (citra/<periode>/<sel>.tif). Dibuat ulang bila komposit lebih baru (pembaruan harian periode kini).
2. `petak(periode, z, x, y)`: petak XYZ 256 px (PNG, transparan di luar data) dari pratinjau yang beririsan.
   `layani` = server HTTP kecil (GET /citra/<periode>/<z>/<x>/<y>.png) untuk diproksikan BE (hak akses di BE).

Peregangan warna tetap (bukan per petak) supaya sebelum/sesudah bisa dibandingkan apa adanya.
"""

from __future__ import annotations

import logging
import math
import os
import re
import warnings
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
import rasterio
import rasterio.shutil
from rasterio.enums import Resampling
from rasterio.errors import NotGeoreferencedWarning
from rasterio.io import MemoryFile
from rasterio.vrt import WarpedVRT
from rasterio.windows import from_bounds

from kayu_obia import nasional

log = logging.getLogger(__name__)

PERIODE_SAH = (nasional.PERIODE_ACUAN, nasional.PERIODE_KINI)
# urutan band komposit (s2_dasar.BAND): blue=1, green=2, red=3
BAND_RGB = (3, 2, 1)
# reflektansi x 10000 -> 0..255; batas atas per band (merah, hijau, biru) + gamma: hutan tropis gelap, tanah terbuka terang
BATAS_ATAS = (1800.0, 1500.0, 1300.0)
GAMMA = 1 / 1.35
UKURAN = 256
ZOOM_MIN, ZOOM_MAKS = 6, 15
SETENGAH = 20037508.342789244
RE_PETAK = re.compile(r"^/citra/(\d{4})/(\d{1,2})/(\d{1,6})/(\d{1,6})\.png$")


def folder_citra(akar: Path, periode: str) -> Path:
    return akar / "citra" / periode


def regangkan(dn: np.ndarray, batas: float) -> np.ndarray:
    """int16 reflektansi x 10000 -> uint8 (0 = nodata dicadangkan; data valid minimal 1)."""
    v = np.clip(dn.astype(np.float32) / batas, 0, 1) ** GAMMA
    return np.clip(np.round(v * 254) + 1, 1, 255).astype(np.uint8)


def buat_pratinjau(sumber: Path, tujuan: Path) -> None:
    """Komposit UTM int16 -> RGB uint8 EPSG:3857 10 m, COG JPEG YCbCr + mask internal + overview."""
    tujuan.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(sumber) as src, WarpedVRT(src, crs="EPSG:3857", resampling=Resampling.bilinear,
                                                 nodata=nasional.NODATA) as vrt:
        data = vrt.read(BAND_RGB)
        sah = np.all(data != nasional.NODATA, axis=0)
        rgb = np.stack([regangkan(data[i], BATAS_ATAS[i]) for i in range(3)])
        rgb[:, ~sah] = 0
        profil = {"driver": "GTiff", "width": vrt.width, "height": vrt.height, "count": 3, "dtype": "uint8",
                  "crs": vrt.crs, "transform": vrt.transform, "tiled": True, "blockxsize": 512, "blockysize": 512}
    sementara = tujuan.with_suffix(".tmp.tif")
    with MemoryFile() as mem:
        with mem.open(**profil) as dst:
            dst.write(rgb)
            dst.write_mask((sah * 255).astype(np.uint8))
        with mem.open() as m:
            rasterio.shutil.copy(m, sementara, driver="COG", COMPRESS="JPEG", QUALITY="85", OVERVIEWS="AUTO",
                                 OVERVIEW_RESAMPLING="AVERAGE", BLOCKSIZE="512", NUM_THREADS="2")
    os.replace(sementara, tujuan)


def perbarui_pratinjau(akar: Path = nasional.AKAR, sel: list[str] | None = None) -> dict:
    """Buat/perbarui pratinjau yang belum ada atau lebih lama dari kompositnya. Kembalikan jumlah per status."""
    hasil = {"dibuat": 0, "terkini": 0, "gagal": 0}
    for periode in PERIODE_SAH:
        for p in sorted((akar / "komposit" / periode).glob("*.tif")):
            sid = p.stem
            if sid.endswith("_nvalid") or (sel and sid not in sel):
                continue
            t = folder_citra(akar, periode) / f"{sid}.tif"
            if t.exists() and t.stat().st_mtime >= p.stat().st_mtime:
                hasil["terkini"] += 1
                continue
            try:
                buat_pratinjau(p, t)
                hasil["dibuat"] += 1
                log.info("pratinjau %s/%s dibuat", periode, sid)
            except Exception:  # noqa: BLE001
                hasil["gagal"] += 1
                log.exception("pratinjau %s/%s gagal", periode, sid)
    return hasil


def batas_petak(z: int, x: int, y: int) -> tuple[float, float, float, float]:
    """Batas petak XYZ dalam EPSG:3857 (xmin, ymin, xmax, ymax)."""
    lebar = 2 * SETENGAH / 2**z
    return (-SETENGAH + x * lebar, SETENGAH - (y + 1) * lebar, -SETENGAH + (x + 1) * lebar, SETENGAH - y * lebar)


def ke_lonlat(mx: float, my: float) -> tuple[float, float]:
    return math.degrees(mx / 6378137.0), math.degrees(2 * math.atan(math.exp(my / 6378137.0)) - math.pi / 2)


def sel_beririsan(b: tuple[float, float, float, float]) -> list[str]:
    """Id sel 0,5° (grid nasional) yang beririsan batas 3857."""
    lon0, lat0 = ke_lonlat(b[0], b[1])
    lon1, lat1 = ke_lonlat(b[2], b[3])
    x0b, y0b = nasional.BATAS_INDONESIA[0], nasional.BATAS_INDONESIA[1]
    u = nasional.UKURAN_SEL
    i0, i1 = math.floor((lon0 - x0b) / u), math.floor((lon1 - x0b) / u - 1e-9)
    j0, j1 = math.floor((lat0 - y0b) / u), math.floor((lat1 - y0b) / u - 1e-9)
    if i1 - i0 > 40 or j1 - j0 > 40:  # petak terlalu besar (zoom kecil): ditolak di atas, penjaga saja
        return []
    return [nasional.id_sel(round(x0b + i * u, 1), round(y0b + j * u, 1)) for i in range(i0, i1 + 1) for j in range(j0, j1 + 1)]


def petak(periode: str, z: int, x: int, y: int, akar: Path = nasional.AKAR) -> bytes | None:
    """PNG RGBA 256 px; None bila tak ada data sama sekali di petak itu."""
    if periode not in PERIODE_SAH or not (ZOOM_MIN <= z <= ZOOM_MAKS) or not (0 <= x < 2**z and 0 <= y < 2**z):
        raise ValueError("petak tidak sah")
    b = batas_petak(z, x, y)
    rgb = np.zeros((3, UKURAN, UKURAN), np.uint8)
    alfa = np.zeros((UKURAN, UKURAN), bool)
    for sid in sel_beririsan(b):
        p = folder_citra(akar, periode) / f"{sid}.tif"
        if not p.exists():
            continue
        # buka per permintaan (COG lokal, murah): aman lintas-utas dan selalu versi pratinjau terbaru
        with rasterio.open(p) as ds:
            w = from_bounds(*b, transform=ds.transform)
            data = ds.read((1, 2, 3), window=w, out_shape=(3, UKURAN, UKURAN), boundless=True, fill_value=0,
                           resampling=Resampling.bilinear)
            m = ds.read_masks(1, window=w, out_shape=(UKURAN, UKURAN), boundless=True, resampling=Resampling.nearest)
        baru = (m > 0) & ~alfa
        rgb[:, baru] = data[:, baru]
        alfa |= baru
    if not alfa.any():
        return None
    with warnings.catch_warnings(), MemoryFile() as mem:
        warnings.simplefilter("ignore", NotGeoreferencedWarning)
        with mem.open(driver="PNG", width=UKURAN, height=UKURAN, count=4, dtype="uint8") as dst:
            dst.write(rgb, (1, 2, 3))
            dst.write((alfa * 255).astype(np.uint8), 4)
        return mem.read()


def layani(host: str = "0.0.0.0", port: int = 8765, akar: Path = nasional.AKAR) -> None:
    """Server petak (dipanggil BE; hanya jaringan internal). 204 = tak ada data."""

    class H(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            m = RE_PETAK.match(self.path.split("?")[0])
            if not m:
                self.send_error(404)
                return
            try:
                isi = petak(m[1], int(m[2]), int(m[3]), int(m[4]), akar)
            except ValueError:
                self.send_error(400)
                return
            except Exception:  # noqa: BLE001
                log.exception("petak %s gagal", self.path)
                self.send_error(500)
                return
            if isi is None:
                self.send_response(204)
                self.send_header("Cache-Control", "public, max-age=3600")
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(isi)))
            self.send_header("Cache-Control", "public, max-age=3600")
            self.end_headers()
            self.wfile.write(isi)

        def log_message(self, *a):  # noqa: D401 - senyap
            pass

    srv = ThreadingHTTPServer((host, port), H)
    log.info("server citra %s:%d akar %s", host, port, akar)
    srv.serve_forever()


if __name__ == "__main__":
    import argparse

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="aksi", required=True)
    a = sub.add_parser("pratinjau")
    a.add_argument("--sel", nargs="*")
    a = sub.add_parser("layani")
    a.add_argument("--host", default="0.0.0.0")
    a.add_argument("--port", type=int, default=8765)
    arg = ap.parse_args()
    if arg.aksi == "pratinjau":
        print(perbarui_pratinjau(sel=arg.sel))
    else:
        layani(arg.host, arg.port)
