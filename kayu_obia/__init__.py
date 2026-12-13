"""Prototipe OBIA deteksi penumpukan kayu (TPn/TPK), fase 0.

Alur: segmentasi (SLIC torch + penggabungan wilayah) -> fitur per objek (torch, tervektor)
-> klasifikasi berbasis aturan (YAML/JSON) -> poligon GeoJSON EPSG:4326.
"""

import importlib.util
import os
from pathlib import Path

__version__ = "0.0.1"


def _pakai_data_proj_rasterio() -> None:
    """Pakai proj.db/gdal_data bawaan wheel rasterio. PROJ_LIB/GDAL_DATA milik instalasi lain (mis. PostGIS)
    yang tersisa di lingkungan membuat EPSG tidak dikenal karena versi basis data PROJ berbeda."""
    spec = importlib.util.find_spec("rasterio")
    if spec is None or not spec.submodule_search_locations:
        return
    akar = Path(next(iter(spec.submodule_search_locations)))
    if (akar / "proj_data").is_dir():
        os.environ["PROJ_DATA"] = str(akar / "proj_data")
        os.environ["PROJ_LIB"] = str(akar / "proj_data")
    if (akar / "gdal_data").is_dir():
        os.environ["GDAL_DATA"] = str(akar / "gdal_data")


if os.environ.get("KAYU_PERTAHANKAN_PROJ") != "1":
    _pakai_data_proj_rasterio()
