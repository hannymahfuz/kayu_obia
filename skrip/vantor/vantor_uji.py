"""Uji profil vhr pada potongan citra Vantor: pilih kandidat Sentinel berskor tinggi di dalam jejak citra 2026 rendah awan,
potong 2,4 km x 2,4 km dari NAS ke disk lokal, jalankan OBIA vhr, tulis pratinjau PNG."""
import csv, glob, json, os, sqlite3, sys, time
import numpy as np, rasterio
from rasterio.windows import Window
from pyproj import Transformer

AKAR, KEL = "/mnt/citra_bin", "/data/kayu_obia/keluaran/vantor_uji"
os.makedirs(KEL, exist_ok=True)
prod = [r for r in csv.DictReader(open("/data/kayu_obia/keluaran/cakupan_citra_bin.csv")) if r["tanggal"] >= "2026-01-01" and float(r["awan"] or 1) <= 0.05 and r["n_tif"] == "1"]
c = sqlite3.connect("file:/data/kayu_obia/status.sqlite?mode=ro", uri=True)
pilih = []
for r in prod:
    k = c.execute("select kid, lon, lat, skor, luas_m2, tgl_terdeteksi from riwayat where lon between ? and ? and lat between ? and ? order by skor desc, luas_m2 desc limit 1",
                  (float(r["lon_min"]) + .02, float(r["lon_maks"]) - .02, float(r["lat_min"]) + .02, float(r["lat_maks"]) - .02)).fetchone()
    if k: pilih.append((k[3], k, r))
pilih.sort(key=lambda x: -x[0])
print("produk 2026 awan<=5%%: %d, yang memuat kandidat Sentinel: %d" % (len(prod), len(pilih)))
N = int(sys.argv[1]) if len(sys.argv) > 1 else 3
hasil = []
for skor, k, r in pilih[:N]:
    f = glob.glob(f"{AKAR}/{r['media']}/{r['pesanan']}/*_PSH/*.TIF")[0]
    with rasterio.open(f) as src:
        x, y = Transformer.from_crs(4326, src.crs, always_xy=True).transform(k[1], k[2])
        row, col = src.index(x, y)
        n = int(2400 / abs(src.transform.a))
        w = Window(max(0, col - n // 2), max(0, row - n // 2), n, n).intersection(Window(0, 0, src.width, src.height))
        t = time.time(); a = src.read(window=w); dt = time.time() - t
        if (a > 0).any(0).mean() < 0.9:
            print("lewati (di luar citra):", r["pesanan"]); continue
        nama = f"{KEL}/{r['pesanan']}_k{k[0]}"
        prof = src.profile | dict(width=int(w.width), height=int(w.height), transform=src.window_transform(w), compress="deflate", tiled=True, blockxsize=512, blockysize=512, BIGTIFF="NO")
        with rasterio.open(nama + ".tif", "w", **prof) as dst: dst.write(a)
    hasil.append(dict(tif=nama + ".tif", pesanan=r["pesanan"], satelit=r["satelit"], tanggal=r["tanggal"], gsd=r["gsd_m"], kid=k[0], lon=k[1], lat=k[2], skor_s2=k[3], luas_s2=k[4], tgl_s2=k[5], baca_dtk=round(dt, 1), px=[int(w.width), int(w.height)]))
    print(hasil[-1])
json.dump(hasil, open(KEL + "/daftar.json", "w"), indent=1)
