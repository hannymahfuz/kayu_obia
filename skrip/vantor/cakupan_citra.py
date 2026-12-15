"""Survei cakupan citra di /mnt/citra_bin (baca metadata .IMD saja; tidak membaca piksel). Keluaran: CSV + ringkasan."""
import csv, glob, os, re, sqlite3, sys, collections
from shapely.geometry import Polygon
from shapely.ops import unary_union, transform
import pyproj

AKAR = "/mnt/citra_bin"
KELUAR = "/data/kayu_obia/keluaran/cakupan_citra_bin.csv"
ke_luas = pyproj.Transformer.from_crs(4326, "+proj=cea +lon_0=110 +datum=WGS84", always_xy=True).transform
km2 = lambda g: transform(ke_luas, g).area / 1e6

def nilai(t, k, kelompok=None):
    if kelompok:
        m = re.search(r"BEGIN_GROUP = %s\b(.*?)END_GROUP = %s\b" % (kelompok, kelompok), t, re.S)
        t = m.group(1) if m else ""
    m = re.search(r"^\s*%s = \"?([^\";\n]*)\"?;" % k, t, re.M)
    return m.group(1) if m else ""

baris, galat = [], []
for d in sorted(glob.glob(AKAR + "/usbshare*/SUMKEMENHUT*")):
    imd = sorted(glob.glob(d + "/*/*.IMD"))
    if not imd:
        galat.append((d, "tanpa IMD")); continue
    for f in imd:
        t = open(f, errors="replace").read()
        band = re.search(r"BEGIN_GROUP = (BAND_\w+)", t).group(1)
        p = Polygon([(float(nilai(t, a + "Lon", band)), float(nilai(t, a + "Lat", band))) for a in ("UL", "UR", "LR", "LL")])
        tif = sorted(glob.glob(os.path.dirname(f) + "/*.TIF"))
        img = [m for m in re.findall(r"BEGIN_GROUP = (IMAGE_\d+)", t)]
        baris.append(dict(
            pesanan=os.path.basename(d), media=d.split("/")[3], produk=os.path.basename(os.path.dirname(f)).rsplit("_", 1)[-1],
            satelit="+".join(sorted({nilai(t, "satId", i) for i in img})), band=nilai(t, "bandId"), level=nilai(t, "productLevel"),
            tanggal=min(nilai(t, "firstLineTime", i) for i in img)[:10], n_strip=len(img),
            gsd_m=nilai(t, "meanCollectedGSD", img[0]), awan=nilai(t, "cloudCover"), off_nadir=nilai(t, "meanOffNadirViewAngle", img[0]),
            zona_utm=nilai(t, "mapZone") + nilai(t, "mapHemi"), baris_px=nilai(t, "numRows"), kolom_px=nilai(t, "numColumns"), bit=nilai(t, "bitsPerPixel"),
            n_tif=len(tif), gb=round(sum(os.path.getsize(x) for x in tif) / 1e9, 2), luas_km2=round(km2(p), 1),
            lon_min=round(p.bounds[0], 4), lat_min=round(p.bounds[1], 4), lon_maks=round(p.bounds[2], 4), lat_maks=round(p.bounds[3], 4), _p=p))

os.makedirs(os.path.dirname(KELUAR), exist_ok=True)
kol = [k for k in baris[0] if k != "_p"]
with open(KELUAR, "w", newline="") as f:
    w = csv.DictWriter(f, kol, extrasaction="ignore"); w.writeheader(); w.writerows(baris)

C = collections.Counter
print("pesanan:", len({b["pesanan"] for b in baris}), "| produk (IMD):", len(baris), "| galat:", galat)
print("media:", dict(C(b["media"] for b in baris)))
for k in ("produk", "satelit", "band", "level", "bit", "zona_utm", "n_strip"):
    print(k + ":", dict(C(b[k] for b in baris).most_common()))
print("bulan rekam:", dict(sorted(C(b["tanggal"][:7] for b in baris).items())))
print("tanggal:", min(b["tanggal"] for b in baris), "s.d.", max(b["tanggal"] for b in baris))
g = sorted(float(b["gsd_m"]) for b in baris if b["gsd_m"]); print("gsd m: min %.2f median %.2f maks %.2f" % (g[0], g[len(g) // 2], g[-1]))
a = sorted(float(b["awan"]) for b in baris if b["awan"]); print("awan: median %.3f maks %.3f | >0,1: %d | >0,3: %d" % (a[len(a) // 2], a[-1], sum(x > .1 for x in a), sum(x > .3 for x in a)))
print("ukuran: %.0f GB total, terbesar %.1f GB, n_tif %s" % (sum(b["gb"] for b in baris), max(b["gb"] for b in baris), dict(C(b["n_tif"] for b in baris))))
gab = unary_union([b["_p"] for b in baris])
print("luas: jumlah %.0f km2 | gabungan (tanpa tumpang) %.0f km2 | kotak %s" % (sum(b["luas_km2"] for b in baris), km2(gab), [round(x, 2) for x in gab.bounds]))
# tumpang tindih antar tanggal berbeda
ulang = []
for i, x in enumerate(baris):
    for y in baris[i + 1:]:
        if x["tanggal"] != y["tanggal"] and x["_p"].intersects(y["_p"]):
            s = x["_p"].intersection(y["_p"])
            if not s.is_empty: ulang.append(s)
print("areal terekam >= 2 tanggal: %.0f km2 (%d pasang)" % (km2(unary_union(ulang)) if ulang else 0, len(ulang)))
# provinsi + sel analisis dari status.sqlite (sel 0,5 derajat)
c = sqlite3.connect("file:/data/kayu_obia/status.sqlite?mode=ro", uri=True)
sel = c.execute("select s.sel, s.lon0, s.lat0, s.provinsi, s.wilayah, (select status from analisis a where a.sel = s.sel) from sel s").fetchall()
from shapely.geometry import box
prov, wil, an = C(), C(), C()
for s, lon, lat, p, w, st in sel:
    k = box(lon, lat, lon + .5, lat + .5)
    if k.intersects(gab):
        l = km2(k.intersection(gab))
        if l > 0: prov[p or "?"] += l; wil[w or "?"] += l; an[st or "belum"] += l
print("luas per wilayah (km2):", {k: round(v) for k, v in wil.most_common()})
print("luas per provinsi (km2):", {k: round(v) for k, v in prov.most_common()})
print("irisan dgn sel OBIA Sentinel menurut status analisis (km2):", {k: round(v) for k, v in an.most_common()})
print("CSV:", KELUAR)
