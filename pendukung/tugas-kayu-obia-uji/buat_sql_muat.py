"""Membuat 02_muat.sql dari GeoJSON hasil OBIA (tanpa ogr2ogr/psql di laptop).

Pakai:  python -I buat_sql_muat.py <folder_s2_sarmiento> <folder_keluaran>
Hanya membaca GeoJSON dan menulis SQL; tidak menyambung ke DB. Tanpa kredensial.
"""
import json
import sys
from pathlib import Path

JALAN = "s2_sarmiento_20261213"


def main(sumber: Path, keluar: Path) -> None:
    ring = json.loads((sumber / "ringkasan.json").read_text(encoding="utf-8"))
    acuan = ring["rentang_acuan"]
    kini = ring["rentang_kini"]
    baris = [
        "-- 02_muat.sql: isi tabel staging dari GeoJSON (dibuat otomatis oleh buat_sql_muat.py).",
        "-- Jalankan dalam satu transaksi. Hanya INSERT ke tabel *_STG milik tugas ini.",
        r"\set ON_ERROR_STOP on",
        "BEGIN;",
    ]
    for berkas, tabel, ada_dndvi in (
        ("kandidat.geojson", "KAYU_OBIA_UJI_KANDIDAT_STG", True),
        ("bukaan_baru.geojson", "KAYU_OBIA_UJI_BUKAAN_STG", False),
    ):
        fitur = json.loads((sumber / berkas).read_text(encoding="utf-8"))["features"]
        kol = "id, kelas, label, skor, luas_m2, panjang_m, lebar_m, " + ("dndvi, " if ada_dndvi else "") + \
              "jalan_id, acuan_mulai, acuan_selesai, kini_mulai, kini_selesai, geom"
        baris.append(f'INSERT INTO public."{tabel}" ({kol}) VALUES')
        nilai = []
        for f in fitur:
            p = f["properties"]
            geo = json.dumps(f["geometry"], separators=(",", ":"))
            if "$g$" in geo:
                raise ValueError("geometri memuat penanda $g$")
            v = [str(int(p["id"])), "'" + p["kelas"].replace("'", "''") + "'", "'" + p["label"].replace("'", "''") + "'",
                 repr(float(p["skor"])), repr(float(p["luas_m2"])), repr(float(p["panjang_m"])), repr(float(p["lebar_m"]))]
            if ada_dndvi:
                v.append(repr(float(p["dndvi"])) if p.get("dndvi") is not None else "NULL")
            v += [f"'{JALAN}'", f"DATE '{acuan[0]}'", f"DATE '{acuan[1]}'", f"DATE '{kini[0]}'", f"DATE '{kini[1]}'",
                  f"ST_Multi(ST_SetSRID(ST_GeomFromGeoJSON($g${geo}$g$), 4326))"]
            nilai.append("(" + ", ".join(v) + ")")
        baris.append(",\n".join(nilai) + ";")
    baris.append("COMMIT;")
    (keluar / "02_muat.sql").write_text("\n".join(baris) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
