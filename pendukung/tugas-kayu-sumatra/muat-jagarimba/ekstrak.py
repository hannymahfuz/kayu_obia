"""Ekstrak kandidat Sumatra tersaring dari hasil/kandidat_2026.gpkg ke CSV (WKB hex) untuk dimuat ke dkss_dev.
Saringan: wilayah=sumatra, dalam_kawasan_hutan=1, skor>=SKOR_MIN. Periode acuan/kini = tanggal scene sebenarnya per sel (status.sqlite).
Pemakaian (di server GPU, /data/kayu_obia): .venv/bin/python ekstrak.py keluaran.csv [skor_min]"""
import csv, json, sqlite3, sys
from collections import defaultdict

keluar, skor_min = sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 0.7
st = sqlite3.connect("file:status.sqlite?mode=ro", uri=True)
per = defaultdict(dict)  # sel -> periode -> (min, max)
for sel, periode, adegan in st.execute("select sel, periode, adegan from unduh where status='selesai'"):
    tgl = sorted(a["tanggal"] for a in json.loads(adegan or "[]") if a.get("tanggal"))
    if tgl:
        per[sel][periode] = (tgl[0], tgl[-1])
g = sqlite3.connect("file:hasil/kandidat_2026.gpkg?mode=ro", uri=True)

def wkb(b: bytes) -> str:
    assert b[:2] == b"GP", "bukan geometri GPKG"
    env = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[(b[3] >> 1) & 7]
    return b[8 + env:].hex()

n = tanpa_periode = 0
with open(keluar, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["id", "kelas", "label", "skor", "luas_m2", "panjang_m", "lebar_m", "dndvi", "jalan_id", "acuan_mulai", "acuan_selesai",
                "kini_mulai", "kini_selesai", "sel", "provinsi", "kabupaten", "fungsi_kawasan", "dalam_pbph", "status_kejadian",
                "tgl_terdeteksi", "wkb"])
    for r in g.execute("select id, label, skor, luas_m2, panjang_m, lebar_m, dndvi, sel, provinsi, kabupaten, fungsi_kawasan, dalam_pbph, "
                       "status_kejadian, tgl_terdeteksi, geom from kandidat where wilayah='sumatra' and dalam_kawasan_hutan=1 and skor>=? "
                       "order by sel, id", (skor_min,)):
        (i, label, skor, luas, pj, lb, dn, sel, prov, kab, fungsi, pbph, status, tgl, geom) = r
        a = per[sel].get("2025", ("", "")); k = per[sel].get("2026", ("", ""))
        tanpa_periode += not (a[0] and k[0])
        w.writerow([i, "Kandidat TPn/TPK", label, skor, luas, pj, lb, dn, f"S2 nasional {sel}", a[0], a[1], k[0], k[1], sel, prov, kab,
                    fungsi, int(pbph or 0), status, tgl, wkb(geom)])
        n += 1
print(json.dumps({"baris": n, "skor_min": skor_min, "tanpa_periode": tanpa_periode, "berkas": keluar}))
