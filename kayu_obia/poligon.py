"""Raster kelas -> poligon: gabung objek bertetangga sekelas, hitung luas/panjang di UTM, tulis GeoJSON EPSG:4326."""

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import shapely
from affine import Affine
from pyproj import CRS, Transformer
from rasterio.features import shapes
from scipy import ndimage
from shapely.geometry import mapping, shape
from shapely.strtree import STRtree


@dataclass
class Poligon:
    geom: shapely.Geometry  # koordinat CRS metrik (UTM)
    kelas: str
    skor: float
    luas_m2: float
    panjang_m: float
    lebar_m: float
    atribut: dict | None = None


def epsg_utm(lon: float, lat: float) -> int:
    zona = int((lon + 180) // 6) + 1
    return (32600 if lat >= 0 else 32700) + zona


def crs_metrik(crs) -> CRS:
    """CRS UTM untuk perhitungan luas: crs itu sendiri bila sudah proyeksi bersatuan meter."""
    c = CRS.from_user_input(crs)
    if c.is_projected and c.axis_info[0].unit_name in ("metre", "meter"):
        return c
    raise ValueError("crs bukan proyeksi metrik; reproyeksi ke UTM lebih dulu")


def ubah_geom(geom: shapely.Geometry, fungsi) -> shapely.Geometry:
    """Terapkan fungsi transformasi koordinat (x, y) -> (x', y') (mis. Transformer.transform) ke geometri."""
    return shapely.transform(geom, lambda xy: np.column_stack(fungsi(xy[:, 0], xy[:, 1])))


def ukur(geom: shapely.Geometry) -> tuple[float, float, float]:
    """(luas, panjang, lebar) dalam satuan CRS (meter); panjang/lebar dari kotak minimum berputar."""
    kotak = shapely.minimum_rotated_rectangle(geom)
    if kotak.geom_type != "Polygon":
        return float(geom.area), float(kotak.length), 0.0
    xy = np.asarray(kotak.exterior.coords)[:4]
    s1 = math.dist(xy[0], xy[1])
    s2 = math.dist(xy[1], xy[2])
    return float(geom.area), max(s1, s2), min(s1, s2)


def raster_ke_poligon(
    kelas_piksel: np.ndarray,
    skor_piksel: np.ndarray,
    nama_kelas: list[str],
    transform: Affine,
    kelas_keluaran: list[str],
    luas_min_m2: float = 0.0,
    sederhanakan_m: float = 0.0,
    masker_milik: np.ndarray | None = None,
    atribut_piksel: dict[str, np.ndarray] | None = None,
) -> list[Poligon]:
    """Poligon untuk tiap komponen terhubung (4-tetangga) kelas keluaran.

    Objek bertetangga sekelas otomatis menyatu karena poligon dibentuk dari raster kelas per piksel.
    masker_milik: hanya piksel True yang dipoligonkan (dipakai tile VHR: inti tile tanpa tumpang tindih).
    atribut_piksel: peta tambahan yang dirata-ratakan per poligon (mis. dndvi).
    Transform harus dalam CRS metrik.
    """
    hasil: list[Poligon] = []
    luas_px = abs(transform.a * transform.e)
    for nama in kelas_keluaran:
        if nama not in nama_kelas:
            continue
        msk = kelas_piksel == nama_kelas.index(nama)
        if masker_milik is not None:
            msk &= masker_milik
        if not msk.any():
            continue
        komp, n = ndimage.label(msk)
        idx = np.arange(1, n + 1)
        skor = ndimage.mean(skor_piksel, komp, idx)
        jml = ndimage.sum(msk, komp, idx)
        tambahan = {k: ndimage.mean(v, komp, idx) for k, v in (atribut_piksel or {}).items()}
        for g, v in shapes(komp.astype(np.int32), mask=msk, connectivity=4, transform=transform):
            i = int(v) - 1
            if jml[i] * luas_px < luas_min_m2:
                continue
            geom = shape(g)
            if sederhanakan_m > 0:
                geom = geom.simplify(sederhanakan_m, preserve_topology=True)
            luas, pj, lb = ukur(geom)
            hasil.append(
                Poligon(
                    geom, nama, float(skor[i]), luas, pj, lb,
                    {k: float(t[i]) for k, t in tambahan.items()} or None,
                )
            )
    return hasil


def satukan(poligon: list[Poligon]) -> list[Poligon]:
    """Satukan poligon sekelas yang bersinggungan/tumpang tindih (antar tile). Skor = rata-rata berbobot luas."""
    if not poligon:
        return []
    geoms = [p.geom for p in poligon]
    pohon = STRtree(geoms)
    induk = list(range(len(poligon)))

    def akar(i):
        while induk[i] != i:
            induk[i] = induk[induk[i]]
            i = induk[i]
        return i

    kiri, kanan = pohon.query(geoms, predicate="intersects")
    for i, j in zip(kiri.tolist(), kanan.tolist(), strict=True):
        if i < j and poligon[i].kelas == poligon[j].kelas:
            a, b = akar(i), akar(j)
            if a != b:
                induk[max(a, b)] = min(a, b)
    kelompok: dict[int, list[int]] = {}
    for i in range(len(poligon)):
        kelompok.setdefault(akar(i), []).append(i)
    hasil = []
    for anggota in kelompok.values():
        if len(anggota) == 1:
            hasil.append(poligon[anggota[0]])
            continue
        geom = shapely.union_all([poligon[i].geom for i in anggota]).buffer(0)
        bobot = np.array([poligon[i].luas_m2 for i in anggota])
        skor = float(np.average([poligon[i].skor for i in anggota], weights=np.maximum(bobot, 1e-9)))
        atr = None
        if poligon[anggota[0]].atribut:
            atr = {
                k: float(np.average([poligon[i].atribut[k] for i in anggota], weights=np.maximum(bobot, 1e-9)))
                for k in poligon[anggota[0]].atribut
            }
        luas, pj, lb = ukur(geom)
        hasil.append(Poligon(geom, poligon[anggota[0]].kelas, skor, luas, pj, lb, atr))
    return hasil


def ke_geojson(poligon: list[Poligon], crs, label_keluaran: dict | None = None, presisi: int = 7) -> dict:
    """FeatureCollection EPSG:4326 (lon, lat) dengan atribut kelas, skor, luas_m2, panjang_m, lebar_m."""
    ubah = Transformer.from_crs(CRS.from_user_input(crs), CRS.from_epsg(4326), always_xy=True).transform
    fitur = []
    for i, p in enumerate(sorted(poligon, key=lambda p: -p.skor)):
        g = shapely.set_precision(ubah_geom(p.geom, ubah), 10.0 ** (-presisi))
        prop = {
            "id": i + 1,
            "kelas": p.kelas,
            "label": (label_keluaran or {}).get(p.kelas, p.kelas),
            "skor": round(p.skor, 4),
            "luas_m2": round(p.luas_m2, 2),
            "panjang_m": round(p.panjang_m, 2),
            "lebar_m": round(p.lebar_m, 2),
        }
        if p.atribut:
            prop.update({k: round(v, 4) for k, v in p.atribut.items()})
        fitur.append({"type": "Feature", "properties": prop, "geometry": mapping(g)})
    return {"type": "FeatureCollection", "features": fitur}


def tulis_geojson(fc: dict, path: str | Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(fc, ensure_ascii=False), encoding="utf-8")
