"""Antarmuka baris perintah.

  python -m kayu_obia.cli sentinel2 --aoi <geojson|minlon,minlat,maxlon,maxlat> --mulai 2026-05-01 \
      --akhir 2026-10-31 --keluar keluaran/s2 [--acuan-mulai ... --acuan-akhir ...] [--aturan berkas.yaml]
  python -m kayu_obia.cli vhr --citra citra.tif --keluar keluaran/vhr [--band red,green,blue,nir]
  python -m kayu_obia.cli sintetis --keluar data/sintetis [--ukuran 3072] [--seed 0]
  python -m kayu_obia.cli -v nasional {siapkan|unduh|analisis|gabung|status} [--sel ...] [--maks N] [--sekali]
"""

import argparse
import json
import logging
from datetime import date

from kayu_obia.perangkat import atur_thread


def _tanggal(s: str) -> date:
    return date.fromisoformat(s)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="kayu_obia", description="OBIA deteksi penumpukan kayu (TPn/TPK)")
    ap.add_argument("--perangkat", help="cuda / cpu (bawaan: cuda bila ada)")
    ap.add_argument("--thread", type=int, default=0, help="jumlah thread CPU torch")
    ap.add_argument("-v", "--verbose", action="store_true")
    sub = ap.add_subparsers(dest="perintah", required=True)

    s2 = sub.add_parser("sentinel2", help="penapisan kandidat TPn/TPK dari Sentinel-2 L2A")
    s2.add_argument("--aoi", required=True)
    s2.add_argument("--mulai", required=True, type=_tanggal)
    s2.add_argument("--akhir", required=True, type=_tanggal)
    s2.add_argument("--acuan-mulai", type=_tanggal)
    s2.add_argument("--acuan-akhir", type=_tanggal)
    s2.add_argument("--keluar", required=True)
    s2.add_argument("--aturan", default="sentinel2")
    s2.add_argument("--cache")
    s2.add_argument("--resolusi", type=float, default=10.0)
    s2.add_argument("--tanpa-cuplikan", action="store_true")

    vh = sub.add_parser("vhr", help="deteksi tumpukan kayu pada GeoTIFF VHR/drone")
    vh.add_argument("--citra", required=True)
    vh.add_argument("--keluar", required=True)
    vh.add_argument("--aturan", default="vhr")
    vh.add_argument("--band", help="urutan band, mis. red,green,blue,nir")
    vh.add_argument("--tile", type=int, default=2048)
    vh.add_argument("--tumpang", type=int, default=256)
    vh.add_argument("--tanpa-cuplikan", action="store_true")

    si = sub.add_parser("sintetis", help="buat citra VHR sintetis berlabel + poligon acuan")
    si.add_argument("--keluar", required=True)
    si.add_argument("--ukuran", type=int, default=3072)
    si.add_argument("--resolusi", type=float, default=0.3)
    si.add_argument("--seed", type=int, default=0)
    si.add_argument("--rgb", action="store_true", help="tulis hanya RGB (tanpa NIR)")

    na = sub.add_parser("nasional", help="pengolahan nasional per sel 0,5 derajat (lihat kayu_obia/nasional.py)")
    na.add_argument("aksi", choices=["siapkan", "unduh", "analisis", "gabung", "status", "harian"])
    na.add_argument("--akar", help="folder kerja (bawaan KAYU_AKAR atau /data/kayu_obia)")
    na.add_argument("--sel", help="batasi ke daftar sel, mis. E112.0_S2.0,E113.5_S1.0")
    na.add_argument("--maks", type=int, help="unduh: maksimum pekerjaan (sel, periode)")
    na.add_argument("--wilayah", help="unduh: batasi wilayah, mis. kalimantan,sumatra")
    na.add_argument("--sekali", action="store_true", help="analisis: jangan menunggu sel baru")
    na.add_argument("--min-vram-gb", type=float, default=16.0)

    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO if a.verbose else logging.WARNING,
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")
    atur_thread(a.thread)

    if a.perintah == "nasional":
        from pathlib import Path

        from kayu_obia import nasional

        akar = Path(a.akar) if a.akar else nasional.AKAR
        hanya = a.sel.split(",") if a.sel else None
        if a.aksi == "siapkan":
            hasil = nasional.siapkan(akar)
        elif a.aksi == "unduh":
            wil = a.wilayah.split(",") if a.wilayah else None
            hasil = {"pekerjaan": nasional.jalankan_unduh(akar, hanya, a.maks, wilayah=wil),
                     **nasional.ringkasan_status(akar)}
        elif a.aksi == "analisis":
            from kayu_obia import analisis_nasional as an

            hasil = {"sel": an.jalankan_analisis(akar, terus=not a.sekali, hanya=hanya, min_vram_gb=a.min_vram_gb)}
        elif a.aksi == "harian":
            from kayu_obia import harian

            r = harian.jalankan_harian(akar)
            hasil = {k: v for k, v in r.items() if k != "diproses"} | {"sel_diproses": len(r.get("diproses", []))}
        elif a.aksi == "gabung":
            from kayu_obia import analisis_nasional as an

            hasil = an.gabung(akar)
        else:
            hasil = nasional.ringkasan_status(akar)
    elif a.perintah == "sentinel2":
        from kayu_obia.sentinel2 import jalankan_sentinel2

        hasil = jalankan_sentinel2(
            a.aoi, a.mulai, a.akhir, a.keluar, a.acuan_mulai, a.acuan_akhir, a.aturan, a.cache, a.perangkat,
            a.resolusi, not a.tanpa_cuplikan,
        )
    elif a.perintah == "vhr":
        from kayu_obia.vhr import jalankan_vhr

        hasil = jalankan_vhr(
            a.citra, a.keluar, a.aturan, a.band.split(",") if a.band else None, a.tile, a.tumpang, a.perangkat,
            not a.tanpa_cuplikan,
        )
    else:
        from pathlib import Path

        from kayu_obia import sintetis

        ad = sintetis.buat_adegan((a.ukuran, a.ukuran), a.resolusi, a.seed)
        k = Path(a.keluar)
        nama = f"sintetis_{a.ukuran}_s{a.seed}{'_rgb' if a.rgb else ''}"
        sintetis.tulis_geotiff(k / f"{nama}.tif", ad, "rgb" if a.rgb else "rgbn")
        sintetis.tulis_acuan(k / f"{nama}_acuan.geojson", ad)
        hasil = {"citra": str(k / f"{nama}.tif"), "acuan": str(k / f"{nama}_acuan.geojson"),
                 "jumlah_tumpukan": len(ad.tumpukan)}
    print(json.dumps(hasil, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
