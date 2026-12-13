"""Evaluasi deteksi terhadap poligon acuan: pencocokan objek satu-satu berbasis IoU, presisi, recall, F1,
serta metrik luas (irisan / luas prediksi, irisan / luas acuan).

Pakai: python -m kayu_obia.evaluasi --prediksi hasil.geojson --acuan acuan.geojson [--ambang-iou 0.5 0.3]
Kedua berkas GeoJSON (EPSG:4326 atau CRS lain dengan member "crs"); dihitung di UTM zona tengah acuan.
"""

import argparse
import json
from pathlib import Path

import shapely
from pyproj import CRS, Transformer
from shapely.geometry import shape
from shapely.ops import transform as transform_geom
from shapely.strtree import STRtree

from kayu_obia.poligon import epsg_utm


def baca_poligon(path: str | Path, kelas: str | None = None) -> tuple[list, CRS]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    crs = CRS.from_epsg(4326)
    nama_crs = ((data.get("crs") or {}).get("properties") or {}).get("name")
    if nama_crs:
        crs = CRS.from_user_input(nama_crs)
    geoms = []
    for f in data.get("features", []):
        if kelas and (f.get("properties") or {}).get("kelas", kelas) != kelas:
            continue
        g = shape(f["geometry"])
        if not g.is_empty:
            geoms.append(g.buffer(0) if not g.is_valid else g)
    return geoms, crs


def ke_utm(geoms: list, crs: CRS, epsg: int) -> list:
    t = Transformer.from_crs(crs, CRS.from_epsg(epsg), always_xy=True).transform
    return [transform_geom(t, g) for g in geoms]


def cocokkan(prediksi: list, acuan: list, ambang_iou: float) -> list[tuple[int, int, float]]:
    """Pencocokan rakus satu-satu berdasarkan IoU menurun; pasangan dengan IoU >= ambang."""
    if not prediksi or not acuan:
        return []
    pohon = STRtree(acuan)
    calon = []
    ip, ia = pohon.query(prediksi, predicate="intersects")
    for i, j in zip(ip.tolist(), ia.tolist(), strict=True):
        irisan = prediksi[i].intersection(acuan[j]).area
        gabung = prediksi[i].area + acuan[j].area - irisan
        iou = irisan / gabung if gabung > 0 else 0.0
        if iou >= ambang_iou:
            calon.append((iou, i, j))
    calon.sort(reverse=True)
    pakai_p, pakai_a, hasil = set(), set(), []
    for iou, i, j in calon:
        if i in pakai_p or j in pakai_a:
            continue
        pakai_p.add(i)
        pakai_a.add(j)
        hasil.append((i, j, iou))
    return hasil


def evaluasi_geom(prediksi: list, acuan: list, ambang_iou=(0.5, 0.3)) -> dict:
    """Metrik untuk poligon yang sudah dalam CRS metrik yang sama."""
    hasil = {"jumlah_prediksi": len(prediksi), "jumlah_acuan": len(acuan)}
    for amb in ambang_iou:
        pas = cocokkan(prediksi, acuan, amb)
        tp = len(pas)
        p = tp / len(prediksi) if prediksi else 0.0
        r = tp / len(acuan) if acuan else 0.0
        f1 = 2 * p * r / (p + r) if p + r > 0 else 0.0
        hasil[f"iou_{amb}"] = {
            "tp": tp, "fp": len(prediksi) - tp, "fn": len(acuan) - tp,
            "presisi": round(p, 4), "recall": round(r, 4), "f1": round(f1, 4),
            "rata_iou_cocok": round(sum(x[2] for x in pas) / tp, 4) if tp else 0.0,
        }
    up = shapely.union_all(prediksi) if prediksi else shapely.Polygon()
    ua = shapely.union_all(acuan) if acuan else shapely.Polygon()
    ir = up.intersection(ua).area
    hasil["luas"] = {
        "prediksi_m2": round(up.area, 2), "acuan_m2": round(ua.area, 2), "irisan_m2": round(ir, 2),
        "presisi_luas": round(ir / up.area, 4) if up.area else 0.0,
        "recall_luas": round(ir / ua.area, 4) if ua.area else 0.0,
        "iou_luas": round(ir / (up.area + ua.area - ir), 4) if (up.area + ua.area - ir) else 0.0,
    }
    return hasil


def evaluasi_berkas(prediksi: str | Path, acuan: str | Path, ambang_iou=(0.5, 0.3), kelas: str | None = None) -> dict:
    gp, cp = baca_poligon(prediksi, kelas)
    ga, ca = baca_poligon(acuan)
    semua = ga or gp
    if not semua:
        return evaluasi_geom([], [], ambang_iou)
    pusat = transform_geom(Transformer.from_crs(ca if ga else cp, CRS.from_epsg(4326), always_xy=True).transform,
                           semua[0]).centroid
    epsg = epsg_utm(pusat.x, pusat.y)
    return evaluasi_geom(ke_utm(gp, cp, epsg), ke_utm(ga, ca, epsg), ambang_iou)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Evaluasi poligon prediksi vs acuan (IoU, presisi, recall)")
    ap.add_argument("--prediksi", required=True)
    ap.add_argument("--acuan", required=True)
    ap.add_argument("--ambang-iou", type=float, nargs="+", default=[0.5, 0.3])
    ap.add_argument("--kelas", default="tumpukan_kayu", help="saring fitur prediksi menurut properti `kelas`")
    ap.add_argument("--keluar", help="tulis hasil JSON ke berkas ini")
    a = ap.parse_args(argv)
    hasil = evaluasi_berkas(a.prediksi, a.acuan, tuple(a.ambang_iou), a.kelas)
    teks = json.dumps(hasil, indent=2, ensure_ascii=False)
    print(teks)
    if a.keluar:
        Path(a.keluar).write_text(teks, encoding="utf-8")


if __name__ == "__main__":
    main()
