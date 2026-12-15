"""Pengolahan nasional Sentinel-2 per sel 0,5 derajat: grid, prioritas kawasan hutan, status SQLite, unduh+komposit.

Alur per (sel, periode), hemat RAM:
1. STAC Earth Search: semua adegan L2A yang beririsan sel (awan adegan < maks_awan).
2. SCL dibaca dari overview COG (~160 m) -> masker jernih kasar per adegan (murah, beberapa KB).
3. Pilih adegan secara rakus: tiap langkah ambil adegan yang paling banyak menambah piksel yang belum punya
   `target_obs` pengamatan jernih; berhenti bila tambahannya kecil atau `maks_adegan` tercapai.
4. Unduh: per (adegan, band) satu handle COG + WarpedVRT ke grid UTM 10 m sel; hanya jendela 1024x1024 yang
   jernih menurut masker kasar yang dibaca; hasil ditulis ke memmap renggang di disk (bukan RAM).
5. Komposit median per strip 256 baris (torch.nanmedian, atau numpy murni bila KAYU_TANPA_TORCH=1) + masker SCL dengan pelebaran awan -> COG int16
   (reflektansi x 10000, nodata -32768) dan COG n_valid (uint8). Memmap mentah dihapus setelah komposit jadi.

Penjaga memori: bila MemAvailable sistem < `min_tersedia_gb`, proses berhenti sementara sampai pulih.
"""

import os

os.environ.setdefault("GDAL_CACHEMAX", "256")  # MB; bawaan GDAL 5% RAM fisik (~6 GB) melampaui batas cgroup
os.environ.setdefault("VSI_CACHE_SIZE", str(16 * 1024 * 1024))
os.environ.setdefault("CPL_VSIL_CURL_CACHE_SIZE", str(64 * 1024 * 1024))
os.environ.setdefault("GDAL_HTTP_MAX_RETRY", "5")
os.environ.setdefault("GDAL_HTTP_RETRY_DELAY", "3")
os.environ.setdefault("GDAL_HTTP_TIMEOUT", "180")  # tautan server ~10-15 MB/s dibagi beberapa aliran: 60 dtk terlalu ketat
# koneksi yang merayap (< 100 KB/s selama 20 dtk; terlihat sesekali ke S3 us-west-2) dibatalkan lalu diulang
os.environ.setdefault("GDAL_HTTP_LOW_SPEED_LIMIT", "100000")
os.environ.setdefault("GDAL_HTTP_LOW_SPEED_TIME", "20")

import gzip  # noqa: E402
import json  # noqa: E402
import logging  # noqa: E402
import math  # noqa: E402
import shutil  # noqa: E402
import signal  # noqa: E402
import sqlite3  # noqa: E402
import time  # noqa: E402
from concurrent.futures import ThreadPoolExecutor  # noqa: E402
from dataclasses import dataclass  # noqa: E402
from datetime import date, datetime, timedelta, timezone  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402
import rasterio  # noqa: E402
import shapely  # noqa: E402
from affine import Affine  # noqa: E402
from rasterio.enums import Resampling  # noqa: E402
from rasterio.vrt import WarpedVRT  # noqa: E402
from rasterio.windows import Window  # noqa: E402
from shapely.geometry import box  # noqa: E402

from kayu_obia import s2_dasar as s2  # noqa: E402

log = logging.getLogger("kayu_obia.nasional")
for _nama in ("rasterio", "pyogrio", "urllib3"):
    logging.getLogger(_nama).setLevel(logging.WARNING)

AKAR = Path(os.environ.get("KAYU_AKAR", "/data/kayu_obia"))
PEKERJA_UTAMA = "gpu"  # server GPU: pemegang status.sqlite (sumber kebenaran)
UKURAN_SEL = 0.5
BATAS_INDONESIA = (94.5, -11.5, 141.5, 6.5)
PERIODE = {
    "2025": (date(2025, 5, 1), date(2025, 11, 30)),  # acuan
    "2026": (date(2026, 5, 1), date(2026, 11, 30)),  # kini
}
PERIODE_ACUAN, PERIODE_KINI = "2025", "2026"
URUT_WILAYAH = ["kalimantan", "sumatra", "papua", "sulawesi", "lain"]
SCL_AWAN = (3, 8, 9, 10)
NODATA = -32768

CFG_BAWAAN = {
    "maks_awan_adegan": 80,
    "target_obs": 4,  # pengamatan jernih per piksel yang dikejar pemilihan adegan
    "maks_adegan": 16,
    "min_tambah": 0.005,  # berhenti bila adegan berikutnya menambah < 0,5% piksel sel
    "faktor_kasar": 16,  # 10 m x 16 = 160 m untuk masker SCL kasar
    "overview_scl": 2,  # overview ke-3 SCL 20 m = 160 m
    "blok": 1024,
    "strip": 256,
    "scl_valid": [4, 5, 6, 11],
    "pelebaran_awan_m": 60,
    "paralel": 6,  # permintaan baca simultan ke S3 (tautan ~10-15 MB/s; lebih banyak tidak menambah laju)
    "hanya_darat": True,
    "min_px_jendela": 20,  # piksel kasar (160 m) kontribusi minimum agar jendela 1024 px suatu adegan diunduh  # jendela laut (di luar batas kabupaten + ~160 m) tidak diunduh
    "min_tersedia_gb": 20,
    "lanjut_tersedia_gb": 24,
    "overview_cog": "NONE",
    "maks_percobaan": 3,
}


def sekarang() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------- penjaga memori


def memori_tersedia_gb() -> float:
    try:
        for baris in Path("/proc/meminfo").read_text().splitlines():
            if baris.startswith("MemAvailable:"):
                return int(baris.split()[1]) / 1024**2
    except OSError:
        pass
    return float("inf")


def tunggu_memori(min_gb: float, lanjut_gb: float, cek=memori_tersedia_gb, tidur=time.sleep) -> float:
    """Tahan proses selama MemAvailable < min_gb, lanjut setelah >= lanjut_gb. Kembalikan detik menunggu."""
    t0 = time.monotonic()
    m = cek()
    if m >= min_gb:
        return 0.0
    log.warning("MemAvailable %.1f GB < %.0f GB: jeda sampai >= %.0f GB", m, min_gb, lanjut_gb)
    while m < lanjut_gb:
        tidur(30)
        m = cek()
    dt = time.monotonic() - t0
    log.warning("memori pulih (%.1f GB) setelah %.0f dtk", m, dt)
    return dt


PENJAGA = None  # callable() -> detik menunggu; dipasang pekerja di server prod (jam sibuk, load, bandwidth)


def jaga(cfg: dict | None = None) -> float:
    """Titik jeda bersama: penjaga memori + penjaga tambahan (bila terpasang). Kembalikan detik menunggu."""
    cfg = cfg or CFG_BAWAAN
    dt = tunggu_memori(cfg["min_tersedia_gb"], cfg["lanjut_tersedia_gb"])
    if PENJAGA is not None:
        dt += PENJAGA()
    return dt


def byte_jaringan() -> int:
    """Total byte diterima semua antarmuka non-lo (perkiraan volume unduhan; seluruh sistem)."""
    total = 0
    try:
        for baris in Path("/proc/net/dev").read_text().splitlines()[2:]:
            nama, _, data = baris.partition(":")
            if nama.strip() != "lo":
                total += int(data.split()[0])
    except OSError:
        pass
    return total


# ---------------------------------------------------------------- grid sel


@dataclass(frozen=True)
class Sel:
    lon0: float
    lat0: float

    @property
    def id(self) -> str:
        return id_sel(self.lon0, self.lat0)

    @property
    def poligon(self) -> shapely.Geometry:
        return box(self.lon0, self.lat0, self.lon0 + UKURAN_SEL, self.lat0 + UKURAN_SEL)


def id_sel(lon0: float, lat0: float) -> str:
    return f"E{lon0:05.1f}_{'S' if lat0 < 0 else 'N'}{abs(lat0):04.1f}"


def sel_dari_id(s: str) -> Sel:
    lon, lat = s.split("_")
    v = float(lat[1:])
    return Sel(float(lon[1:]), -v if lat[0] == "S" else v)


def daftar_sel(batas=BATAS_INDONESIA) -> list[Sel]:
    x0, y0, x1, y1 = batas
    nx, ny = round((x1 - x0) / UKURAN_SEL), round((y1 - y0) / UKURAN_SEL)
    return [Sel(round(x0 + i * UKURAN_SEL, 2), round(y0 + j * UKURAN_SEL, 2)) for j in range(ny) for i in range(nx)]


def grid_sel(sel: Sel, resolusi: float = 10.0) -> s2.Grid:
    return s2.buat_grid(sel.poligon, resolusi)


def grid_kasar(grid: s2.Grid, faktor: int) -> s2.Grid:
    t = grid.transform
    return s2.Grid(grid.crs, Affine(t.a * faktor, 0, t.c, 0, t.e * faktor, t.f),
                   math.ceil(grid.width / faktor), math.ceil(grid.height / faktor), grid.aoi_wgs)


def luas_km2(geom_wgs: shapely.Geometry) -> float:
    """Luas perkiraan (km2) geometri lon/lat kecil (skala cos lintang di pusat)."""
    if geom_wgs.is_empty:
        return 0.0
    lat = geom_wgs.centroid.y
    return geom_wgs.area * 111.32**2 * math.cos(math.radians(lat))


# ---------------------------------------------------------------- kawasan hutan & wilayah


def nama_fungsi(kode: int | None) -> str:
    if kode is None:
        return "APL/non-kawasan"
    kode = int(kode)
    if kode == 100100:
        return "HL"
    if 100200 <= kode < 100300:
        return "KSA/KPA"
    return {100300: "HP", 100400: "HPT", 100500: "HPK", 100700: "APL"}.get(kode, str(kode))


def kelompok_fungsi(kode: int) -> str:
    n = nama_fungsi(kode)
    return {"HP": "produksi", "HPT": "produksi", "HPK": "produksi", "HL": "lindung", "KSA/KPA": "konservasi"}.get(
        n, "lain")


SUMATRA = {"aceh", "sumatera utara", "sumatera barat", "riau", "jambi", "sumatera selatan", "bengkulu", "lampung",
           "kepulauan bangka belitung", "bangka belitung", "kepulauan riau"}


def wilayah_provinsi(nama: str | None) -> str:
    n = (nama or "").strip().lower()
    if "kalimantan" in n:
        return "kalimantan"
    if n in SUMATRA or "sumatera" in n:
        return "sumatra"
    if "papua" in n:
        return "papua"
    if "sulawesi" in n or "gorontalo" in n:
        return "sulawesi"
    return "lain"


def perbaiki_geom(g: shapely.Geometry) -> shapely.Geometry:
    """Geometri (multi)poligon valid: buffer(0), atau make_valid bila buffer menghilangkan luas."""
    try:
        b = g.buffer(0)
        if b.is_valid and not b.is_empty and b.area >= 0.9 * abs(g.area):
            return b
    except shapely.errors.GEOSException:
        pass
    try:
        v = shapely.make_valid(g)
    except shapely.errors.GEOSException:
        return g.buffer(0)
    if v.geom_type == "GeometryCollection":
        v = shapely.union_all([x for x in v.geoms if x.geom_type in ("Polygon", "MultiPolygon")])
    return v


def baca_ndjson(path: Path) -> tuple[list, list[dict]]:
    buka = gzip.open if str(path).endswith(".gz") else open
    geoms, props = [], []
    with buka(path, "rt", encoding="utf-8") as f:
        for baris in f:
            baris = baris.strip()
            if not baris:
                continue
            ft = json.loads(baris)
            g = shapely.geometry.shape(ft["geometry"])
            if not g.is_valid:  # pembulatan koordinat 5 desimal bisa membuat simpul bersinggungan
                g = perbaiki_geom(g)
            if g.is_empty:
                continue
            geoms.append(g)
            props.append(ft["properties"])
    return geoms, props


# ---------------------------------------------------------------- status SQLite


SKEMA = """
create table if not exists sel(
  sel text primary key, lon0 real, lat0 real, wilayah text, provinsi text, urut integer,
  luas_kh_km2 real, luas_produksi_km2 real, luas_lindung_km2 real, luas_konservasi_km2 real,
  luas_pbph_km2 real, epsg text);
create table if not exists unduh(
  sel text, periode text, status text, percobaan integer default 0, pesan text,
  n_adegan_ditemukan integer, n_adegan_dipakai integer, adegan text, mb_jaringan real, mb_simpan real,
  detik real, detik_tunggu_memori real, frak_valid real, mulai text, diperbarui text,
  primary key(sel, periode));
create table if not exists analisis(
  sel text primary key, status text, percobaan integer default 0, pesan text, n_kandidat integer,
  perangkat text, detik real, diperbarui text);
"""


class Status:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, timeout=120, isolation_level=None, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("pragma journal_mode=wal")
        self.db.executescript(SKEMA)
        kol = {r[1] for r in self.db.execute("pragma table_info(sel)")}
        if "luas_darat_km2" not in kol:
            self.db.execute("alter table sel add column luas_darat_km2 real")
        kol_u = {r[1] for r in self.db.execute("pragma table_info(unduh)")}
        for k, t in (("n_jendela", "integer"), ("pekerja", "text"), ("lease_sampai", "text")):
            if k not in kol_u:
                self.db.execute(f"alter table unduh add column {k} {t}")
        if "pemilik" not in {r[1] for r in self.db.execute("pragma table_info(sel)")}:
            self.db.execute("alter table sel add column pemilik text")

    def ubah(self, sql: str, arg=()) -> None:
        for i in range(10):
            try:
                self.db.execute(sql, arg)
                return
            except sqlite3.OperationalError as e:
                if "locked" not in str(e) or i == 9:
                    raise
                time.sleep(2)

    def baris(self, sql: str, arg=()) -> list[sqlite3.Row]:
        return self.db.execute(sql, arg).fetchall()

    def reset_macet(self, pekerja: str = PEKERJA_UTAMA) -> None:
        """Pekerjaan milik `pekerja` yang terputus (proses mati) kembali ke antrean. Klaim pekerja lain tidak
        disentuh (mereka kedaluwarsa sendiri lewat lease). Baris lama tanpa pekerja = milik pekerja utama."""
        if pekerja == PEKERJA_UTAMA:
            self.ubah("update unduh set status='antre', pekerja=null, lease_sampai=null where status='unduh' and "
                      "(pekerja=? or pekerja is null)", (pekerja,))
            self.ubah("update analisis set status='antre' where status='proses'")
        else:
            self.ubah("update unduh set status='antre', pekerja=null, lease_sampai=null where status='unduh' and "
                      "pekerja=?", (pekerja,))

    def tetapkan_pemilik(self, bobot: dict[str, float]) -> dict[str, int]:
        """Bagi sel antre secara deterministik dan berselang-seling menurut bobot (round robin berbobot halus,
        urut prioritas yang sama). Pemilik yang sudah tercatat tidak diubah -> tetap saat dilanjutkan."""
        sel = [r["sel"] for r in self.baris(
            "select s.sel from sel s where exists (select 1 from unduh u where u.sel=s.sel and "
            "u.status!='dilewati') order by s.urut")]
        pemilik_lama = {r["sel"]: r["pemilik"] for r in self.baris("select sel, pemilik from sel")}
        kredit = {k: 0.0 for k in bobot}
        total = sum(bobot.values())
        hit: dict[str, int] = {k: 0 for k in bobot}
        for sid in sel:
            for k in kredit:
                kredit[k] += bobot[k]
            pilih = max(sorted(kredit), key=lambda k: kredit[k])
            kredit[pilih] -= total
            if pemilik_lama.get(sid) is None:
                self.ubah("update sel set pemilik=? where sel=?", (pilih, sid))
            hit[pemilik_lama.get(sid) or pilih] = hit.get(pemilik_lama.get(sid) or pilih, 0) + 1
        return hit

    def ambil_unduh(self, hanya: list[str] | None = None, maks_percobaan: int = 3,
                    wilayah: list[str] | None = None, pekerja: str = PEKERJA_UTAMA, lease_menit: int = 240,
                    curi: bool = True):
        """Klaim atomik satu (sel, periode). Urutan: sel milik sendiri (urut prioritas), lalu -- bila habis dan
        `curi` -- sel milik pekerja lain dari UJUNG antreannya. Klaim yang lease-nya kedaluwarsa boleh diambil."""
        now = sekarang()
        lease = (datetime.now(timezone.utc) + timedelta(minutes=lease_menit)).strftime("%Y-%m-%dT%H:%M:%SZ")
        filt = ""
        arg: list = [maks_percobaan, now]
        if hanya:
            filt = f" and u.sel in ({','.join('?' * len(hanya))})"
            arg += hanya
        if wilayah:
            filt += f" and s.wilayah in ({','.join('?' * len(wilayah))})"
            arg += wilayah
        milik = f"coalesce(s.pemilik, '{PEKERJA_UTAMA}')"
        if not curi:
            filt += f" and {milik}=?"
            arg.append(pekerja)
        arg += [pekerja, pekerja]
        for i in range(30):
            try:
                self.db.execute("begin immediate")
                break
            except sqlite3.OperationalError as e:
                if "locked" not in str(e) or i == 29:
                    raise
                time.sleep(2)
        try:
            r = self.db.execute(
                "select u.sel, u.periode from unduh u join sel s using(sel) where (u.status='antre' or "
                "(u.status='gagal' and u.percobaan < ?) or (u.status='unduh' and u.lease_sampai < ?))" + filt +
                f" order by ({milik} != ?), (u.status='gagal'), "
                f"case when {milik} = ? then s.urut else -s.urut end, u.periode limit 1", arg).fetchall()
            if r:
                self.db.execute("update unduh set status='unduh', pekerja=?, lease_sampai=?, mulai=?, diperbarui=? "
                                "where sel=? and periode=?", (pekerja, lease, now, now, r[0]["sel"], r[0]["periode"]))
            self.db.execute("commit")
        except Exception:
            self.db.execute("rollback")
            raise
        return (r[0]["sel"], r[0]["periode"]) if r else None

    def perpanjang(self, sel: str, periode: str, pekerja: str, lease_menit: int = 240) -> bool:
        lease = (datetime.now(timezone.utc) + timedelta(minutes=lease_menit)).strftime("%Y-%m-%dT%H:%M:%SZ")
        c = self.db.execute("update unduh set lease_sampai=?, diperbarui=? where sel=? and periode=? and "
                            "status='unduh' and pekerja=?", (lease, sekarang(), sel, periode, pekerja))
        return c.rowcount == 1

    def tandai_unduh(self, sel: str, periode: str, status: str, pekerja: str | None = None, **kolom) -> bool:
        """Perbarui status; bila `pekerja` diberikan, hanya berlaku bila klaim masih milik pekerja itu."""
        kolom["status"] = status
        kolom["diperbarui"] = sekarang()
        if status != "unduh":
            kolom["lease_sampai"] = None
        set_ = ", ".join(f"{k}=?" for k in kolom)
        tambah = ", percobaan=percobaan+1" if status in ("selesai", "gagal") else ""
        syarat, arg = "", []
        if pekerja is not None:
            syarat, arg = " and pekerja=?", [pekerja]
        for i in range(10):
            try:
                c = self.db.execute(f"update unduh set {set_}{tambah} where sel=? and periode=?{syarat}",
                                    (*kolom.values(), sel, periode, *arg))
                return c.rowcount == 1
            except sqlite3.OperationalError as e:
                if "locked" not in str(e) or i == 9:
                    raise
                time.sleep(2)
        return False

    def siap_analisis(self, maks_percobaan: int = 3) -> list[str]:
        r = self.baris(
            "select s.sel from sel s join unduh a on a.sel=s.sel and a.periode=? and a.status='selesai' "
            "join unduh k on k.sel=s.sel and k.periode=? and k.status='selesai' "
            "left join analisis n on n.sel=s.sel "
            "where n.sel is null or n.status='antre' or (n.status='gagal' and n.percobaan < ?) "
            "order by (n.status='gagal'), s.urut", (PERIODE_ACUAN, PERIODE_KINI, maks_percobaan))
        return [x["sel"] for x in r]

    def tandai_analisis(self, sel: str, status: str, **kolom) -> None:
        self.ubah("insert or ignore into analisis(sel, status, percobaan) values (?, 'antre', 0)", (sel,))
        kolom["status"] = status
        kolom["diperbarui"] = sekarang()
        set_ = ", ".join(f"{k}=?" for k in kolom)
        tambah = ", percobaan=percobaan+1" if status in ("selesai", "gagal") else ""
        self.ubah(f"update analisis set {set_}{tambah} where sel=?", (*kolom.values(), sel))

    def unduh_tersisa(self, maks_percobaan: int = 3) -> int:
        return self.baris("select count(*) n from unduh where status in ('antre','unduh') or "
                          "(status='gagal' and percobaan < ?)", (maks_percobaan,))[0]["n"]


# ---------------------------------------------------------------- siapkan grid + prioritas


def siapkan(akar: Path = AKAR, min_luas_km2: float = 0.5) -> dict:
    """Bangun daftar sel, irisan kawasan hutan per kelompok fungsi, urutan prioritas, dan vektor.gpkg."""
    import geopandas as gpd

    data = akar / "data"
    kh_g, kh_p = baca_ndjson(data / "kh.ndjson.gz")
    pb_g, pb_p = baca_ndjson(data / "pbph.ndjson.gz")
    kb_g, kb_p = baca_ndjson(data / "kab.ndjson.gz")
    log.info("kawasan %d, pbph %d, kab %d", len(kh_g), len(pb_g), len(kb_g))
    vg = data / "vektor.gpkg"
    if not vg.exists():
        tmp = vg.with_suffix(".tmp.gpkg")
        tmp.unlink(missing_ok=True)
        kh_df = gpd.GeoDataFrame(kh_p, geometry=kh_g, crs=4326)
        kh_df["nama_fungsi"] = [nama_fungsi(k) for k in kh_df["fungsi"]]
        kh_df.to_file(tmp, layer="kawasan_hutan", driver="GPKG")
        gpd.GeoDataFrame(pb_p, geometry=pb_g, crs=4326).to_file(tmp, layer="pbph", driver="GPKG")
        gpd.GeoDataFrame(kb_p, geometry=kb_g, crs=4326).to_file(tmp, layer="kabupaten", driver="GPKG")
        tmp.rename(vg)

    semua = daftar_sel()
    kotak = np.array([s.poligon for s in semua], dtype=object)
    kh_arr = np.array(kh_g, dtype=object)
    kel = np.array([kelompok_fungsi(p["fungsi"]) for p in kh_p])
    prov = np.array([p.get("provinsi") or "" for p in kh_p])
    luas = {k: np.zeros(len(semua)) for k in ("kh", "produksi", "lindung", "konservasi", "pbph")}
    prov_luas: list[dict] = [{} for _ in semua]
    i_sel, i_kh = shapely.STRtree(kh_arr).query(kotak, predicate="intersects")
    log.info("pasangan sel x kawasan: %d", len(i_sel))
    for a in range(0, len(i_sel), 2000):
        s_, k_ = i_sel[a:a + 2000], i_kh[a:a + 2000]
        irisan = shapely.intersection(kotak[s_], kh_arr[k_])
        for s, k, g in zip(s_.tolist(), k_.tolist(), irisan, strict=True):
            lu = luas_km2(g)
            luas["kh"][s] += lu
            if kel[k] in luas:
                luas[kel[k]][s] += lu
            prov_luas[s][prov[k]] = prov_luas[s].get(prov[k], 0.0) + lu
    pb_arr = np.array(pb_g, dtype=object)
    i_sel, i_pb = shapely.STRtree(pb_arr).query(kotak, predicate="intersects")
    for s, k in zip(i_sel.tolist(), i_pb.tolist(), strict=True):
        luas["pbph"][s] += luas_km2(shapely.intersection(kotak[s], pb_arr[k]))
    kb_arr = np.array(kb_g, dtype=object)
    i_sel, i_kb = shapely.STRtree(kb_arr).query(kotak, predicate="intersects")
    prov_admin: list[dict] = [{} for _ in semua]
    for s, k in zip(i_sel.tolist(), i_kb.tolist(), strict=True):
        p = kb_p[k].get("provinsi") or ""
        prov_admin[s][p] = prov_admin[s].get(p, 0.0) + luas_km2(shapely.intersection(kotak[s], kb_arr[k]))

    st = Status(akar / "status.sqlite")
    baris = []
    for i, s in enumerate(semua):
        darat = sum(prov_admin[i].values())
        if luas["kh"][i] <= 0 and darat <= 0:
            continue  # laut / di luar Indonesia: tidak dicatat
        sumber = prov_luas[i] if luas["kh"][i] > 0 else prov_admin[i]
        provinsi = max(sumber, key=sumber.get) if sumber else ""
        baris.append((s, provinsi, wilayah_provinsi(provinsi),
                      {**{k: float(v[i]) for k, v in luas.items()}, "darat": float(darat)}))
    # urutan: wilayah, lalu luas hutan produksi + PBPH, lalu luas kawasan
    baris.sort(key=lambda b: (URUT_WILAYAH.index(b[2]), -(b[3]["produksi"] + b[3]["pbph"]), -b[3]["kh"]))
    n_antre = n_lewat = 0
    for urut, (s, provinsi, wil, lu) in enumerate(baris):
        epsg = grid_sel(s).crs
        st.ubah(
            "insert into sel(sel, lon0, lat0, wilayah, provinsi, urut, luas_kh_km2, luas_produksi_km2, "
            "luas_lindung_km2, luas_konservasi_km2, luas_pbph_km2, epsg, luas_darat_km2) "
            "values (?,?,?,?,?,?,?,?,?,?,?,?,?) on conflict(sel) do update set wilayah=excluded.wilayah,"
            " provinsi=excluded.provinsi, urut=excluded.urut, luas_kh_km2=excluded.luas_kh_km2, "
            "luas_produksi_km2=excluded.luas_produksi_km2, luas_lindung_km2=excluded.luas_lindung_km2, "
            "luas_konservasi_km2=excluded.luas_konservasi_km2, luas_pbph_km2=excluded.luas_pbph_km2, "
            "luas_darat_km2=excluded.luas_darat_km2",
            (s.id, s.lon0, s.lat0, wil, provinsi, urut, lu["kh"], lu["produksi"], lu["lindung"], lu["konservasi"],
             lu["pbph"], epsg, lu["darat"]))
        if lu["kh"] >= min_luas_km2:
            status, pesan = "antre", None
            n_antre += 1
        else:
            status = "dilewati"
            pesan = ("tidak beririsan kawasan hutan (KWSHUTAN_AR_250K_062026 fungsi HL/KSA-KPA/HP/HPT/HPK)"
                     if lu["kh"] <= 0 else f"irisan kawasan hutan hanya {lu['kh']:.2f} km2 (< {min_luas_km2})")
            n_lewat += 1
        for p in PERIODE:
            st.ubah("insert or ignore into unduh(sel, periode, status, pesan, diperbarui) values (?,?,?,?,?)",
                    (s.id, p, status, pesan, sekarang()))
    ring = {"sel_darat_atau_kawasan": len(baris), "antre": n_antre, "dilewati": n_lewat}
    for w in URUT_WILAYAH:
        ring[f"antre_{w}"] = sum(1 for b in baris if b[2] == w and b[3]["kh"] >= min_luas_km2)
    log.info("siapkan: %s", ring)
    return ring


# ---------------------------------------------------------------- pemilihan adegan


def pilih_rakus(jernih: list[np.ndarray], target: int, maks: int, min_tambah: float,
                n_acuan: int | None = None, kontribusi: list | None = None) -> list[int]:
    """Indeks adegan terpilih: tiap langkah adegan dengan tambahan piksel 'masih butuh' terbanyak.

    `kontribusi` (opsional) diisi masker piksel yang benar-benar ditambah tiap adegan terpilih (untuk memilih
    jendela yang perlu diunduh)."""
    if not jernih:
        return []
    butuh = np.full(jernih[0].shape, target, np.int16)
    n_px = n_acuan or butuh.size
    sisa = set(range(len(jernih)))
    pilih: list[int] = []
    while sisa and len(pilih) < maks:
        perlu = butuh > 0
        tambah = {i: int((jernih[i] & perlu).sum()) for i in sisa}
        terbaik = max(tambah, key=lambda i: (tambah[i], -i))
        if tambah[terbaik] < max(1, min_tambah * n_px):
            break
        pilih.append(terbaik)
        sisa.discard(terbaik)
        if kontribusi is not None:
            kontribusi.append(jernih[terbaik] & perlu)
        butuh[jernih[terbaik]] -= 1
    return pilih


def jendela_jernih(jernih_kasar: np.ndarray, faktor: int, blok: int, tinggi: int, lebar: int,
                   min_px: int = 1) -> list[Window]:
    """Jendela blok (grid penuh) yang memuat >= min_px piksel kasar masker (dilebarkan 1 piksel kasar)."""
    from scipy import ndimage

    lebar_m = ndimage.binary_dilation(jernih_kasar, iterations=1)
    k = blok // faktor
    hasil = []
    for r0 in range(0, tinggi, blok):
        for c0 in range(0, lebar, blok):
            sub = lebar_m[r0 // faktor: r0 // faktor + k, c0 // faktor: c0 // faktor + k]
            if int(sub.sum()) >= min_px:
                hasil.append(Window(c0, r0, min(blok, lebar - c0), min(blok, tinggi - r0)))
    return hasil


# ---------------------------------------------------------------- baca COG


def _buka_ulang(fungsi, ulang: int = 4, jeda: float = 4.0):
    for i in range(ulang + 1):
        try:
            return fungsi()
        except rasterio.errors.RasterioIOError as e:
            if i == ulang:
                raise
            log.warning("baca gagal (%s); ulangi %d dalam %.0f dtk", str(e)[:100], i + 1, jeda * 2**i)
            time.sleep(jeda * 2**i)
    raise RuntimeError("tidak tercapai")


def scl_kasar(item, kasar: s2.Grid, overview: int) -> np.ndarray | None:
    url = s2.href_aman(item.assets["scl"].href)

    def baca():
        tingkat = [lv for lv in range(overview, -1, -1)] + [None]
        for i, lv in enumerate(tingkat):
            try:
                buka = rasterio.open(url) if lv is None else rasterio.open(url, overview_level=lv)
                break
            except rasterio.errors.RasterioIOError:
                if i == len(tingkat) - 1:
                    raise
        with buka as src, WarpedVRT(src, crs=kasar.crs, transform=kasar.transform, width=kasar.width,
                                    height=kasar.height, resampling=Resampling.nearest, src_nodata=0,
                                    nodata=0) as vrt:
            return vrt.read(1)

    try:
        return _buka_ulang(baca).astype(np.uint8)
    except rasterio.errors.RasterioIOError as e:
        log.warning("SCL kasar %s dilewati: %s", item.id, str(e)[:120])
        return None


def unduh_aset(href: str, grid: s2.Grid, jendela: list[Window], path: Path, dtype, resampling,
               ulang: int = 5, jeda: float = 4.0) -> None:
    """Baca jendela-jendela satu aset COG ke berkas mentah renggang (H, W) di disk.

    Ditulis dengan pwrite + fdatasync + POSIX_FADV_DONTNEED per jendela (tanpa memmap): halaman kotor tidak
    menumpuk di page cache cgroup (dengan IO kelas idle, writeback bisa tertahan dan memicu OOM cgroup).
    Gagal baca diulang per jendela (handle dibuka ulang, jeda eksponensial); jendela yang sudah terbaca tidak
    diunduh lagi."""
    url = s2.href_aman(href)
    isz = np.dtype(dtype).itemsize
    W = grid.width
    sisa = list(jendela)
    percobaan = 0
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        os.ftruncate(fd, grid.height * W * isz)
        while sisa:
            try:
                with rasterio.open(url) as src, WarpedVRT(
                    src, crs=grid.crs, transform=grid.transform, width=grid.width, height=grid.height,
                    resampling=resampling, src_nodata=0, nodata=0,
                ) as vrt:
                    while sisa:
                        if PENJAGA is not None:
                            PENJAGA()
                        w = sisa[0]
                        r0, c0 = int(w.row_off), int(w.col_off)
                        arr = np.ascontiguousarray(vrt.read(1, window=w).astype(dtype, copy=False))
                        for i in range(arr.shape[0]):
                            os.pwrite(fd, arr[i].tobytes(), ((r0 + i) * W + c0) * isz)
                        os.fdatasync(fd)
                        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
                        sisa.pop(0)
            except rasterio.errors.RasterioIOError as e:
                percobaan += 1
                if percobaan > ulang:
                    raise
                t = jeda * 2 ** (percobaan - 1)
                log.warning("baca %s gagal (%s); sisa %d jendela, ulangi %d dalam %.0f dtk", url.rsplit("/", 2)[-2:],
                            str(e)[:80], len(sisa), percobaan, t)
                time.sleep(t)
    finally:
        os.close(fd)


def lepas_cache(path: Path) -> None:
    """Buang halaman berkas dari page cache (dihitung ke batas memori cgroup) setelah ditulis."""
    try:
        fd = os.open(path, os.O_RDONLY)
        try:
            os.fdatasync(fd)
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        finally:
            os.close(fd)
    except (OSError, AttributeError):
        pass


def masker_darat(sel: Sel, kasar: s2.Grid, akar: Path) -> np.ndarray | None:
    """Masker darat (kabupaten, dilebarkan 1 piksel kasar ~160 m) pada grid kasar; None bila vektor tidak ada."""
    vg = akar / "data" / "vektor.gpkg"
    if not vg.exists():
        return None
    import pyogrio
    import pyogrio.raw
    from pyproj import Transformer
    from rasterio.features import rasterize
    from scipy import ndimage

    # pyogrio.raw (tanpa geopandas/pandas: pekerja jagarimba hanya punya numpy/rasterio/shapely)
    _, _, wkb, _ = pyogrio.raw.read(vg, layer="kabupaten", bbox=sel.poligon.buffer(0.05).bounds, columns=[])
    if wkb is None or not len(wkb):
        return np.zeros((kasar.height, kasar.width), bool)
    ubah = Transformer.from_crs(4326, kasar.crs, always_xy=True).transform
    from kayu_obia.poligon import ubah_geom

    geoms = [ubah_geom(g, ubah) for g in shapely.from_wkb(wkb) if g is not None and not g.is_empty]
    m = rasterize([(g, 1) for g in geoms], out_shape=(kasar.height, kasar.width), transform=kasar.transform,
                  fill=0, all_touched=True, dtype="uint8").astype(bool)
    return ndimage.binary_dilation(m, iterations=1)


# ---------------------------------------------------------------- komposit


def tanpa_torch() -> bool:
    """KAYU_TANPA_TORCH=1: jangan pernah mengimpor torch (CPU tanpa SSE4.2/AVX -> SIGILL yang tak tertangkap)."""
    return os.environ.get("KAYU_TANPA_TORCH", "") == "1"


def _lebarkan(m, r: int):
    """Pelebaran biner persegi (T, H, W) dengan max_pool2d (tensor torch bool)."""
    import torch

    if r <= 0:
        return m
    return torch.nn.functional.max_pool2d(m.float()[:, None], 2 * r + 1, stride=1, padding=r)[:, 0] > 0


def _lebarkan_np(m: np.ndarray, r: int) -> np.ndarray:
    """Padanan numpy `_lebarkan`: pelebaran persegi (2r+1) per lapis T, tepi dianggap 0."""
    if r <= 0:
        return m
    from scipy import ndimage

    return ndimage.maximum_filter(m, size=(1, 2 * r + 1, 2 * r + 1), mode="constant", cval=False)


def median_bawah_np(x: np.ndarray) -> np.ndarray:
    """Median sepanjang sumbu 0 yang mengabaikan NaN, mengambil nilai tengah BAWAH untuk jumlah genap
    (sama dengan torch.nanmedian). NaN bila semua NaN."""
    urut = np.sort(x, axis=0)  # NaN di akhir
    k = np.isfinite(x).sum(0)
    idx = np.maximum(k - 1, 0) // 2
    med = np.take_along_axis(urut, idx[None], axis=0)[0]
    return np.where(k > 0, med, np.float32(np.nan)).astype(np.float32)


def komposit_strip(dn: np.ndarray, scl: np.ndarray, skala: np.ndarray, offset: np.ndarray, scl_valid,
                   pel_px: int, potong: tuple[int, int]) -> tuple[np.ndarray, np.ndarray]:
    """dn (T, B, h, W) uint16, scl (T, h, W) uint8 -> (median int16 (B, h', W), n_valid uint8 (h', W)).

    `potong` = (atas, bawah) baris halo yang dibuang setelah pelebaran awan. Median per band (puncak memori
    ~ T x h x W x 4 byte). Mesin torch, atau numpy murni bila KAYU_TANPA_TORCH=1 (hasil identik, lihat tes)."""
    if tanpa_torch():
        return komposit_strip_np(dn, scl, skala, offset, scl_valid, pel_px, potong)
    return komposit_strip_torch(dn, scl, skala, offset, scl_valid, pel_px, potong)


def komposit_strip_np(dn, scl, skala, offset, scl_valid, pel_px, potong):
    ok = np.isin(scl, list(scl_valid))
    ok &= ~_lebarkan_np(np.isin(scl, SCL_AWAN), pel_px)
    ok &= (dn > 0).all(1)
    a, b = potong
    hh = ok.shape[1]
    ok = ok[:, a: hh - b]
    n_band = dn.shape[1]
    keluar = np.empty((n_band, hh - a - b, dn.shape[3]), np.int16)
    for i in range(n_band):
        x = dn[:, i, a: hh - b].astype(np.float32)
        x *= skala[:, i].astype(np.float32)[:, None, None]
        x += offset[:, i].astype(np.float32)[:, None, None]
        x[~ok] = np.nan
        med = median_bawah_np(x)
        del x
        keluar[i] = np.where(np.isfinite(med), np.clip(np.round(med * np.float32(10000)), -32767, 32767),
                             NODATA).astype(np.int16)
    return keluar, ok.sum(0).astype(np.uint8)


def komposit_strip_torch(dn, scl, skala, offset, scl_valid, pel_px, potong):
    import torch

    s = torch.from_numpy(np.ascontiguousarray(scl))
    ok = torch.isin(s, torch.tensor(list(scl_valid), dtype=s.dtype))
    awan = torch.isin(s, torch.tensor(SCL_AWAN, dtype=s.dtype))
    ok &= ~_lebarkan(awan, pel_px)
    del s, awan
    ok &= torch.from_numpy((dn > 0).all(1))
    a, b = potong
    hh = ok.shape[1]
    ok = ok[:, a: hh - b].contiguous()
    tidak = ~ok
    n_band = dn.shape[1]
    keluar = np.empty((n_band, hh - a - b, dn.shape[3]), np.int16)
    for i in range(n_band):
        x = torch.from_numpy(dn[:, i, a: hh - b].astype(np.float32))
        x.mul_(torch.from_numpy(skala[:, i].astype(np.float32))[:, None, None])
        x.add_(torch.from_numpy(offset[:, i].astype(np.float32))[:, None, None])
        x[tidak] = float("nan")
        med = torch.nanmedian(x, dim=0).values
        del x
        keluar[i] = torch.where(torch.isfinite(med), torch.round(med * 10000).clamp(-32767, 32767),
                                torch.tensor(float(NODATA))).to(torch.int16).numpy()
    nv = ok.sum(0).to(torch.uint8).numpy()
    return keluar, nv


def _profil_cog(grid: s2.Grid, count: int, dtype: str, nodata) -> dict:
    return {"driver": "GTiff", "width": grid.width, "height": grid.height, "count": count, "dtype": dtype,
            "crs": grid.crs, "transform": grid.transform, "nodata": nodata, "tiled": True, "blockxsize": 512,
            "blockysize": 512, "compress": "deflate", "predictor": 2, "zlevel": 6, "BIGTIFF": "IF_SAFER"}


def ke_cog(sumber: Path, tujuan: Path, overview: str = "NONE") -> None:
    from rasterio.shutil import copy as rcopy

    tmp = tujuan.with_name(tujuan.name + ".tmp")
    rcopy(sumber, tmp, driver="COG", COMPRESS="DEFLATE", PREDICTOR="2", LEVEL="6", BLOCKSIZE="512",
          OVERVIEWS=overview, NUM_THREADS="4", BIGTIFF="IF_SAFER")
    os.replace(tmp, tujuan)


def komposit_sel(sel: Sel, periode: str, akar: Path = AKAR, cfg: dict | None = None, stac: str = s2.URL_STAC) -> dict:
    """Unduh + komposit median satu (sel, periode). Kembalikan metadata untuk status."""
    cfg = {**CFG_BAWAAN, **(cfg or {})}
    t0 = time.perf_counter()
    net0 = byte_jaringan()
    tunggu = 0.0
    mulai, akhir = PERIODE[periode]
    grid = grid_sel(sel)
    f = int(cfg["faktor_kasar"])
    kasar = grid_kasar(grid, f)
    items = s2.cari_adegan(sel.poligon, mulai, akhir, float(cfg["maks_awan_adegan"]), stac)
    if not items:
        raise RuntimeError("tidak ada adegan L2A")
    with ThreadPoolExecutor(int(cfg["paralel"])) as ex:
        scls = list(ex.map(lambda it: scl_kasar(it, kasar, int(cfg["overview_scl"])), items))
    valid = list(cfg["scl_valid"])
    darat = masker_darat(sel, kasar, akar) if cfg.get("hanya_darat", True) else None
    calon = [(it, np.isin(s, valid) & (True if darat is None else darat))
             for it, s in zip(items, scls, strict=True) if s is not None]
    n_darat = None if darat is None else max(1, int(darat.sum()))
    kontribusi: list[np.ndarray] = []
    idx = pilih_rakus([c[1] for c in calon], int(cfg["target_obs"]), int(cfg["maks_adegan"]),
                      float(cfg["min_tambah"]), n_darat, kontribusi)
    if not idx:
        raise RuntimeError(f"tidak ada adegan jernih dari {len(items)} adegan")
    # jendela diunduh hanya bila adegan menambah pengamatan yang masih kurang di jendela itu
    pilih = [(calon[i][0], k) for i, k in zip(idx, kontribusi, strict=True)]
    log.info("%s/%s: %d adegan ditemukan, %d SCL terbaca, %d dipilih", sel.id, periode, len(items), len(calon),
             len(pilih))

    tmp = akar / "tmp" / f"{sel.id}_{periode}"
    rencana = {"adegan": [it.id for it, _ in pilih], "min_px_jendela": cfg["min_px_jendela"], "blok": cfg["blok"]}
    p_rencana = tmp / "rencana.json"
    if p_rencana.exists() and json.loads(p_rencana.read_text()) == rencana:
        log.info("%s/%s: lanjutkan unduhan terputus (%d aset sudah ada)", sel.id, periode,
                 len(list(tmp.glob("*.ok"))))
    else:
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        p_rencana.write_text(json.dumps(rencana))
    berhasil = False
    try:
        tugas = []
        n_jendela = 0
        for j, (it, jk) in enumerate(pilih):
            jendela = jendela_jernih(jk, f, int(cfg["blok"]), grid.height, grid.width, int(cfg["min_px_jendela"]))
            n_jendela += len(jendela)
            for k in (*s2.BAND, "scl"):
                if k == "scl":
                    rs, dt = Resampling.nearest, np.uint8
                elif k in s2.BAND_10M:
                    rs, dt = Resampling.nearest, np.uint16
                else:
                    rs, dt = Resampling.bilinear, np.uint16
                tugas.append((j, k, it.assets[k].href, jendela, tmp / f"{j}_{k}.dat", dt, rs))
        gagal: set[int] = set()

        def jalankan(t):
            nonlocal tunggu
            j, k, href, jendela, path, dt, rs = t
            if j in gagal or path.with_suffix(".ok").exists():
                return
            tunggu += jaga(cfg)
            try:
                unduh_aset(href, grid, jendela, path, dt, rs)
                path.with_suffix(".ok").touch()
            except Exception as e:  # noqa: BLE001 - satu adegan rusak tidak menggagalkan sel
                log.warning("%s/%s adegan %s band %s gagal: %s", sel.id, periode, pilih[j][0].id, k, str(e)[:150])
                gagal.add(j)

        t_unduh = time.perf_counter()
        with ThreadPoolExecutor(int(cfg["paralel"])) as ex:
            list(ex.map(jalankan, tugas))
        t_unduh = time.perf_counter() - t_unduh
        pakai = [j for j in range(len(pilih)) if j not in gagal]
        if len(pakai) < max(1, len(pilih) // 2):
            raise RuntimeError(f"{len(gagal)} dari {len(pilih)} adegan gagal dibaca")

        skala = np.array([[s2._skala(pilih[j][0], k)[0] for k in s2.BAND] for j in pakai], np.float32)
        offset = np.array([[s2._skala(pilih[j][0], k)[1] for k in s2.BAND] for j in pakai], np.float32)
        H, W = grid.height, grid.width
        berkas = {(j, k): os.open(tmp / f"{j}_{k}.dat", os.O_RDONLY) for j in pakai for k in (*s2.BAND, "scl")}

        def baris(j, k, h0, h1):
            """Baris h0:h1 satu aset via pread (tanpa memmap; halaman dilepas dari page cache)."""
            dt = np.uint8 if k == "scl" else np.uint16
            isz = np.dtype(dt).itemsize
            fd = berkas[(j, k)]
            buf = os.pread(fd, (h1 - h0) * W * isz, h0 * W * isz)
            os.posix_fadvise(fd, h0 * W * isz, (h1 - h0) * W * isz, os.POSIX_FADV_DONTNEED)
            return np.frombuffer(buf, dt).reshape(h1 - h0, W)
        pel = int(round(float(cfg["pelebaran_awan_m"]) / 10.0))
        strip = int(cfg["strip"])
        p_kom = tmp / "komposit.tif"
        p_nv = tmp / "nvalid.tif"
        n_ok = 0
        t_kom = time.perf_counter()
        with rasterio.open(p_kom, "w", **_profil_cog(grid, len(s2.BAND), "int16", NODATA)) as dst, \
                rasterio.open(p_nv, "w", **_profil_cog(grid, 1, "uint8", None)) as dnv:
            for r0 in range(0, H, strip):
                tunggu += jaga(cfg)
                r1 = min(H, r0 + strip)
                h0, h1 = max(0, r0 - pel), min(H, r1 + pel)
                dn = np.stack([np.stack([baris(j, k, h0, h1) for k in s2.BAND]) for j in pakai])
                scl = np.stack([baris(j, "scl", h0, h1) for j in pakai])
                med, nv = komposit_strip(dn, scl, skala, offset, valid, pel, (r0 - h0, h1 - r1))
                w = Window(0, r0, W, r1 - r0)
                dst.write(med, window=w)
                dnv.write(nv[None], window=w)
                n_ok += int((nv > 0).sum())
                del dn, scl, med, nv
            meta_adegan = [{"id": pilih[j][0].id, "tanggal": pilih[j][0].datetime.date().isoformat(),
                            "awan_adegan": pilih[j][0].properties.get("eo:cloud_cover")} for j in pakai]
            tag = {"sel": sel.id, "periode": periode, "rentang": f"{mulai.isoformat()}/{akhir.isoformat()}",
                   "band": ",".join(s2.BAND), "skala": "reflektansi x 10000", "adegan": json.dumps(meta_adegan)}
            dst.update_tags(**tag)
            dnv.update_tags(**{k: v for k, v in tag.items() if k != "band"})
            for i, b in enumerate(s2.BAND, 1):
                dst.set_band_description(i, b)
        for fd_ in berkas.values():
            os.close(fd_)
        t_kom = time.perf_counter() - t_kom
        keluar = akar / "komposit" / periode
        keluar.mkdir(parents=True, exist_ok=True)
        ke_cog(p_kom, keluar / f"{sel.id}.tif", str(cfg["overview_cog"]))
        ke_cog(p_nv, keluar / f"{sel.id}_nvalid.tif", str(cfg["overview_cog"]))
        lepas_cache(keluar / f"{sel.id}.tif")
        lepas_cache(keluar / f"{sel.id}_nvalid.tif")
        berhasil = True
    finally:
        if berhasil:  # bila gagal/terputus, aset yang sudah terunduh dipakai lagi pada percobaan berikutnya
            shutil.rmtree(tmp, ignore_errors=True)
    mb_simpan = ((keluar / f"{sel.id}.tif").stat().st_size + (keluar / f"{sel.id}_nvalid.tif").stat().st_size) / 1e6
    hasil = {
        "n_adegan_ditemukan": len(items), "n_adegan_dipakai": len(pakai), "adegan": json.dumps(meta_adegan),
        "mb_jaringan": round((byte_jaringan() - net0) / 1e6, 1), "mb_simpan": round(mb_simpan, 1),
        "detik": round(time.perf_counter() - t0, 1), "detik_tunggu_memori": round(tunggu, 1),
        "frak_valid": round(n_ok / (H * W), 4), "n_jendela": n_jendela,
    }
    import resource

    log.info("%s/%s selesai: %s (unduh %.0f dtk, komposit %.0f dtk, maxrss %d MB)", sel.id, periode,
             {k: v for k, v in hasil.items() if k != "adegan"}, t_unduh, t_kom,
             resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024)
    return hasil


# ---------------------------------------------------------------- pekerja unduh


_BERHENTI = False


def _sinyal(signum, _frame):
    global _BERHENTI
    _BERHENTI = True
    log.warning("sinyal %d: berhenti setelah pekerjaan ini", signum)


def bersihkan_tmp(st: Status, akar: Path, maks_percobaan: int) -> None:
    """Hapus folder tmp milik pekerjaan yang sudah selesai/menyerah; sisakan yang masih akan dicoba."""
    hidup = {f"{r['sel']}_{r['periode']}" for r in st.baris(
        "select sel, periode from unduh where status='antre' or (status='gagal' and percobaan < ?)",
        (maks_percobaan,))}
    for d in (akar / "tmp").glob("*"):
        if d.name not in hidup:
            shutil.rmtree(d, ignore_errors=True)


def jalankan_unduh(akar: Path = AKAR, hanya: list[str] | None = None, maks: int | None = None,
                   cfg: dict | None = None, wilayah: list[str] | None = None, pekerja: str = PEKERJA_UTAMA,
                   st=None, setelah=None, curi: bool = True) -> int:
    """Pekerja unduh. `st`: Status lokal (bawaan) atau koordinator jarak jauh (StatusJarak). `setelah(sid,
    periode, info)`: dipanggil setelah komposit jadi (mis. kirim ke server GPU) sebelum ditandai selesai."""
    cfg = {**CFG_BAWAAN, **(cfg or {})}
    signal.signal(signal.SIGTERM, _sinyal)
    lokal = st is None
    st = st or Status(akar / "status.sqlite")
    st.reset_macet(pekerja)
    if lokal:
        bersihkan_tmp(st, akar, int(cfg["maks_percobaan"]))
    n = 0
    while not _BERHENTI and (maks is None or n < maks):
        if (akar / "BERHENTI_UNDUH").exists():
            log.warning("berkas BERHENTI_UNDUH ada: keluar")
            break
        jaga(cfg)
        job = st.ambil_unduh(hanya, int(cfg["maks_percobaan"]), wilayah, pekerja=pekerja, curi=curi)
        if job is None:
            log.info("antrean unduh kosong")
            break
        sid, periode = job
        if not lokal:  # pekerja jarak jauh: tmp pekerjaan lain (klaimnya sudah dilepas) tidak dilanjutkan
            for d in (akar / "tmp").glob("*"):
                if d.name != f"{sid}_{periode}":
                    shutil.rmtree(d, ignore_errors=True)
        try:
            info = komposit_sel(sel_dari_id(sid), periode, akar, cfg)
            if setelah is not None:
                st.perpanjang(sid, periode, pekerja)
                setelah(sid, periode, info)
            if not st.tandai_unduh(sid, periode, "selesai", pekerja=pekerja, pesan=None, **info):
                log.warning("%s/%s: klaim sudah bukan milik %s saat ditandai selesai", sid, periode, pekerja)
        except Exception as e:  # noqa: BLE001 - catat, lanjut ke sel lain
            log.exception("%s/%s gagal", sid, periode)
            st.tandai_unduh(sid, periode, "gagal", pekerja=pekerja,
                            pesan=f"{pekerja}: {type(e).__name__}: {str(e)[:280]}")
            if lokal:
                bersihkan_tmp(st, akar, int(cfg["maks_percobaan"]))
        n += 1
    return n


# ---------------------------------------------------------------- koordinasi jarak jauh (RPC lewat ssh)


def sha256_berkas(path: Path) -> str:
    import hashlib

    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def rpc(akar: Path, minta: dict) -> dict:
    """Satu panggilan koordinator di server GPU (pekerja jarak jauh memanggilnya lewat ssh, JSON di stdin).

    aksi: ambil | tandai | perpanjang | reset | pasang_komposit."""
    st = Status(akar / "status.sqlite")
    aksi = minta["aksi"]
    if aksi == "ambil":
        j = st.ambil_unduh(minta.get("hanya"), int(minta.get("maks_percobaan", 3)), minta.get("wilayah"),
                           pekerja=minta["pekerja"], lease_menit=int(minta.get("lease_menit", 240)),
                           curi=bool(minta.get("curi", True)))
        return {"job": list(j) if j else None}
    if aksi == "tandai":
        ok = st.tandai_unduh(minta["sel"], minta["periode"], minta["status"], pekerja=minta["pekerja"],
                             **minta.get("kolom", {}))
        return {"ok": ok}
    if aksi == "perpanjang":
        return {"ok": st.perpanjang(minta["sel"], minta["periode"], minta["pekerja"],
                                    int(minta.get("lease_menit", 240)))}
    if aksi == "reset":
        st.reset_macet(minta["pekerja"])
        return {"ok": True}
    if aksi == "pasang_komposit":
        # berkas .part sudah dikirim (rsync); cocokkan sha256 lalu pindahkan atomik ke tempatnya
        folder = akar / "komposit" / minta["periode"]
        for nama, sha in minta["berkas"].items():
            part = folder / f".{nama}.part"
            if not part.exists() or sha256_berkas(part) != sha:
                return {"ok": False, "pesan": f"checksum {nama} tidak cocok"}
        for nama in minta["berkas"]:
            os.replace(folder / f".{nama}.part", folder / nama)
        return {"ok": True}
    raise ValueError(f"aksi rpc tidak dikenal: {aksi}")


# ---------------------------------------------------------------- ringkasan status


def ringkasan_status(akar: Path = AKAR) -> dict:
    st = Status(akar / "status.sqlite")
    hasil: dict = {"waktu": sekarang()}
    hasil["unduh"] = {f"{r['periode']}:{r['status']}": r["n"] for r in st.baris(
        "select periode, status, count(*) n from unduh group by 1, 2 order by 1, 2")}
    hasil["analisis"] = {r["status"]: r["n"] for r in st.baris("select status, count(*) n from analisis group by 1")}
    r = st.baris("select count(*) n, avg(detik) d, avg(mb_jaringan) mb, avg(mb_simpan) ms, sum(mb_simpan) tot "
                 "from unduh where status='selesai'")[0]
    sisa = st.unduh_tersisa()
    if r["n"]:
        hasil["rata_per_sel_periode"] = {"detik": round(r["d"], 1), "mb_jaringan": round(r["mb"], 1),
                                         "mb_simpan": round(r["ms"], 1)}
        hasil["sisa_sel_periode"] = sisa
        hasil["eta_jam"] = round(sisa * r["d"] / 3600, 1)
        hasil["perkiraan_simpan_total_gb"] = round((r["tot"] + sisa * r["ms"]) / 1000, 1)
    # ETA berbasis jendela: detik/jendela terukur x perkiraan jendela tersisa (rata-rata sampel per wilayah)
    rj = st.baris("select sum(detik) d, sum(n_jendela) j, sum(mb_jaringan) mb from unduh where status='selesai' "
                  "and n_jendela > 0 and mb_jaringan > 50")[0]
    p_sampel = akar / "log" / "sampel_jendela.json"
    if rj["j"] and p_sampel.exists():
        sampel = json.loads(p_sampel.read_text())
        rata = {w: np.mean([x["jendela"] for x in sampel if x["wilayah"] == w] or [0]) for w in URUT_WILAYAH}
        sisa_w = {r["wilayah"]: r["n"] for r in st.baris(
            "select s.wilayah, count(*) n from unduh u join sel s using(sel) where u.status in ('antre','unduh') "
            "group by 1")}
        jendela = sum(rata.get(w, 0) * n for w, n in sisa_w.items())
        dpj = rj["d"] / rj["j"]
        hasil["eta_berbasis_jendela"] = {
            "detik_per_jendela": round(dpj, 2), "mb_per_jendela": round(rj["mb"] / rj["j"], 2),
            "jendela_tersisa": int(jendela), "jam": round(jendela * dpj / 3600, 1),
            "per_wilayah_jam": {w: round(rata.get(w, 0) * n * dpj / 3600, 1) for w, n in sisa_w.items()}}
    hasil["per_wilayah"] = [dict(x) for x in st.baris(
        "select s.wilayah, u.status, count(*) n from unduh u join sel s using(sel) where u.periode=? "
        "group by 1, 2 order by 1, 2", (PERIODE_KINI,))]
    du = shutil.disk_usage(akar)
    hasil["disk_bebas_gb"] = round(du.free / 1e9, 1)
    hasil["memori_tersedia_gb"] = round(memori_tersedia_gb(), 1)
    return hasil
