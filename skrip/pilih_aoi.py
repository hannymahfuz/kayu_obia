"""Pilih AOI ~10x10 km dengan bukaan baru terluas di dalam poligon konsesi (penapisan kasar 100 m).

Pakai: python skrip/pilih_aoi.py data/acuan/pbph_sarmiento.geojson "PT SARMIENTO PARAKANTJA TIMBER" \
         2026-05-01 2026-11-30 data/aoi_terpilih.geojson
Membaca COG Sentinel-2 pada resolusi 100 m (GDAL memakai overview, murah); hasil di cache data/cache/s2.
"""

import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import shapely
import torch
from pyproj import Transformer
from rasterio.features import rasterize
from scipy import ndimage
from shapely.geometry import box, mapping, shape

from kayu_obia import sentinel2 as s2
from kayu_obia.fitur import peta_indeks
from kayu_obia.poligon import ubah_geom
from kayu_obia.perangkat import Pewaktu, atur_thread


def main():
    berkas, nama, mulai, akhir, keluar = sys.argv[1:6]
    atur_thread()
    data = json.loads(Path(berkas).read_text(encoding="utf-8"))
    geom = shapely.union_all([shape(f["geometry"]) for f in data["features"] if f["properties"]["nama"] == nama])
    mulai, akhir = date.fromisoformat(mulai), date.fromisoformat(akhir)
    grid = s2.buat_grid(geom, 100.0)
    pw = Pewaktu()
    cfg = {"maks_adegan": 4, "min_jernih": 0.2, "pelebaran_awan_m": 200}
    pb = s2.PembacaS2(Path(__file__).resolve().parents[1] / "data" / "cache" / "s2")
    dev = torch.device("cpu")
    with pw.tahap("stac"):
        ia = s2.cari_adegan(geom, mulai.replace(year=mulai.year - 1), akhir.replace(year=akhir.year - 1), 70)
        ik = s2.cari_adegan(geom, mulai, akhir, 70)
    print("adegan", len(ia), len(ik))
    ref, vr, _ = s2.komposit(ia, grid, pb, cfg, dev, pw, "acuan")
    kini, vk, _ = s2.komposit(ik, grid, pb, cfg, dev, pw, "kini")
    nb = list(s2.BAND)
    ndr = peta_indeks(torch.nan_to_num(ref), nb)["ndvi"]
    ndk = peta_indeks(torch.nan_to_num(kini), nb)["ndvi"]
    baru = ((ndr >= 0.6) & (ndk <= 0.5) & (ndr - ndk >= 0.2) & vr & vk).numpy()
    ke = Transformer.from_crs(4326, grid.crs, always_xy=True).transform
    dalam = rasterize([(ubah_geom(geom, ke), 1)], out_shape=baru.shape, transform=grid.transform).astype(bool)
    jendela = 100  # 100 px x 100 m = 10 km
    jumlah = ndimage.uniform_filter((baru & dalam).astype(float), jendela, mode="constant") * jendela**2
    frak_dalam = ndimage.uniform_filter(dalam.astype(float), jendela, mode="constant")
    jumlah[frak_dalam < 0.8] = 0
    r, c = np.unravel_index(np.argmax(jumlah), jumlah.shape)
    t = grid.transform
    x0, y1 = t * (c - jendela // 2, r - jendela // 2)
    x1, y0 = t * (c + jendela // 2, r + jendela // 2)
    ke_wgs = Transformer.from_crs(grid.crs, 4326, always_xy=True).transform
    aoi = ubah_geom(box(x0, y0, x1, y1), ke_wgs)
    print("bukaan baru di AOI (ha, kasar 100 m):", jumlah[r, c] * 1.0, "waktu", pw.ringkas())
    fc = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {
        "nama": f"AOI uji {nama}", "bukaan_baru_ha_kasar": float(jumlah[r, c])}, "geometry": mapping(aoi)}]}
    Path(keluar).write_text(json.dumps(fc), encoding="utf-8")
    print("AOI", [round(v, 5) for v in aoi.bounds])


if __name__ == "__main__":
    main()
