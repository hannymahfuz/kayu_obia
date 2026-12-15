"""Bagian dasar Sentinel-2 tanpa torch: pengaturan GDAL, grid UTM AOI, STAC Earth Search, skala reflektansi.

Dipakai oleh `sentinel2` (alur OBIA) dan `nasional` (unduh + komposit). Modul ini sengaja tidak mengimpor torch
agar pekerja unduh bisa berjalan di CPU tanpa SSE4.2/AVX (server jagarimba).
"""

import hashlib
import json
import logging
import os
import re
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path

GDAL_BAWAAN = {
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
    "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif,.tiff",
    "GDAL_HTTP_MULTIPLEX": "YES",
    "GDAL_HTTP_VERSION": "2",
    "GDAL_HTTP_MERGE_CONSECUTIVE_RANGES": "YES",
    "GDAL_INGESTED_BYTES_AT_OPEN": "32768",
    "VSI_CACHE": "TRUE",
    "CPL_VSIL_CURL_CACHE_SIZE": str(256 * 1024 * 1024),
    "GDAL_HTTP_MAX_RETRY": "3",
    "GDAL_HTTP_RETRY_DELAY": "2",
    "GDAL_HTTP_TIMEOUT": "60",
    "GDAL_HTTP_CONNECTTIMEOUT": "15",
}
for _k, _v in GDAL_BAWAAN.items():
    os.environ.setdefault(_k, _v)

import numpy as np  # noqa: E402
import rasterio  # noqa: E402
import shapely  # noqa: E402
from affine import Affine  # noqa: E402
from pyproj import Transformer  # noqa: E402
from shapely.geometry import box, mapping, shape  # noqa: E402

from kayu_obia import poligon as modul_poligon  # noqa: E402

log = logging.getLogger(__name__)

BAND = ("blue", "green", "red", "nir", "swir16", "swir22")
BAND_10M = {"blue", "green", "red", "nir"}
URL_STAC = "https://earth-search.aws.element84.com/v1"
KOLEKSI = "sentinel-2-l2a"
_HOST_S3 = re.compile(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]\.s3(\.[a-z0-9-]+)?\.amazonaws\.com")


# ---------------------------------------------------------------- AOI & grid


@dataclass
class Grid:
    crs: str
    transform: Affine
    width: int
    height: int
    aoi_wgs: shapely.Geometry

    @property
    def kunci(self) -> str:
        t = self.transform
        s = f"{self.crs}|{t.a:.3f}|{t.c:.3f}|{t.f:.3f}|{self.width}|{self.height}"
        return hashlib.sha1(s.encode()).hexdigest()[:12]

    @property
    def ukuran_piksel(self) -> float:
        return abs(self.transform.a)


def baca_aoi(aoi: str) -> shapely.Geometry:
    """AOI dari path GeoJSON (gabungan semua geometri) atau teks bbox 'minlon,minlat,maxlon,maxlat'."""
    p = Path(aoi)
    if p.is_file():
        data = json.loads(p.read_text(encoding="utf-8"))
        if data.get("type") == "FeatureCollection":
            geoms = [shape(f["geometry"]) for f in data["features"]]
        elif data.get("type") == "Feature":
            geoms = [shape(data["geometry"])]
        else:
            geoms = [shape(data)]
        return shapely.union_all(geoms)
    bagian = [float(x) for x in aoi.split(",")]
    if len(bagian) != 4:
        raise ValueError("AOI harus path GeoJSON atau bbox 'minlon,minlat,maxlon,maxlat'")
    return box(*bagian)


def buat_grid(aoi_wgs: shapely.Geometry, resolusi: float = 10.0) -> Grid:
    c = aoi_wgs.centroid
    epsg = modul_poligon.epsg_utm(c.x, c.y)
    ke_utm = Transformer.from_crs(4326, epsg, always_xy=True).transform
    minx, miny, maxx, maxy = modul_poligon.ubah_geom(aoi_wgs, ke_utm).bounds
    minx, miny = np.floor(minx / resolusi) * resolusi, np.floor(miny / resolusi) * resolusi
    maxx, maxy = np.ceil(maxx / resolusi) * resolusi, np.ceil(maxy / resolusi) * resolusi
    w, h = int(round((maxx - minx) / resolusi)), int(round((maxy - miny) / resolusi))
    return Grid(f"EPSG:{epsg}", Affine(resolusi, 0, minx, 0, -resolusi, maxy), w, h, aoi_wgs)


# ---------------------------------------------------------------- STAC


def href_aman(href: str) -> str:
    """s3:// -> https; hanya https ke bucket S3 publik yang diterima (lihat ews pembaca.href_aman)."""
    if href.startswith("s3://"):
        bucket, _, kunci = href.removeprefix("s3://").partition("/")
        href = f"https://{bucket}.s3.amazonaws.com/{kunci}"
    if any(c.isspace() or c == "\\" for c in href) or "#" in href or not href.startswith("https://"):
        raise ValueError("href aset ditolak")
    otoritas = href.removeprefix("https://").partition("/")[0]
    if "@" in otoritas or _HOST_S3.fullmatch(otoritas) is None:
        raise ValueError("href aset di luar host S3 yang diizinkan")
    return href


def cari_adegan(aoi_wgs, mulai: date, akhir: date, maks_awan: float, url: str = URL_STAC) -> list:
    from pystac_client import Client

    klien = Client.open(url, timeout=(10, 60))
    for jeda in (5, 15, 45, None):
        try:
            items = list(
                klien.search(
                    collections=[KOLEKSI], intersects=mapping(aoi_wgs),
                    datetime=f"{mulai.isoformat()}/{akhir.isoformat()}",
                    query={"eo:cloud_cover": {"lt": maks_awan}}, max_items=500,
                ).items()
            )
            break
        except Exception as e:  # noqa: BLE001 - jaringan/API: ulangi dengan jeda
            if jeda is None:
                raise
            log.warning("STAC gagal (%s); ulangi %s dtk", str(e)[:80], jeda)
            time.sleep(jeda)
    # satu adegan per (tanggal, petak MGRS): id tertinggi = pemrosesan terbaru
    per: dict = {}
    for it in items:
        kunci = (it.datetime.date() if it.datetime else None, it.properties.get("s2:mgrs_tile") or it.id)
        if kunci not in per or it.id > per[kunci].id:
            per[kunci] = it
    return sorted(per.values(), key=lambda it: it.datetime)


def _skala(item, kunci: str) -> tuple[float, float]:
    rb = (item.assets[kunci].extra_fields.get("raster:bands") or [{}])[0]
    skala = float(rb.get("scale", 0.0001))
    if (item.properties or {}).get("earthsearch:boa_offset_applied"):
        return skala, 0.0
    return skala, float(rb.get("offset", 0.0))


