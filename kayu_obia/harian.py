"""Pembaruan harian: deteksi adegan Sentinel-2 L2A baru -> perbarui komposit "kini" bergulir -> analisis ulang sel.

1. Satu kueri STAC massal per hari (bbox Indonesia, datetime sejak penanda terakhir - lookback), adegan dipetakan
   ke sel (STRtree). Pasangan (sel, adegan) yang sudah tercatat di `adegan_baru` dilewati.
2. Tutupan awan di jendela sel dinilai dari SCL overview (~160 m) di darat; di bawah `min_jernih` -> 'berawan'.
3. Bila unit kayu-unduh (unduhan nasional awal) masih aktif, harian HANYA mengantrekan. Selain itu, sel yang
   komposit awal dan analisis awalnya selesai diproses: unduh hanya adegan baru sebatas jendela jernih,
   perbarui komposit kini dengan rata-rata bergulir eksponensial per piksel, lalu analisis ulang sel itu
   terhadap komposit acuan. Riwayat kejadian (BARU / BERLANJUT / HILANG) disimpan tanpa menimpa (riwayat_log).

Komposit bergulir: K' = K + a (x - K), a = max(1/(n+1), alpha_min) pada piksel jernih (SCL + pelebaran awan).
Hanya K dan n_valid yang disimpan (hemat disk/RAM). Dengan alpha_min 0,35, bukaan baru (dNDVI ~0,5) melewati
ambang dNDVI 0,2 setelah ~2 pengamatan jernih: konfirmasi bawaan terhadap sisa awan/bayangan satu adegan.
"""

import json
import logging
import os
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import rasterio
import shapely
import torch
from rasterio.enums import Resampling
from rasterio.windows import Window

from kayu_obia import nasional as n
from kayu_obia import sentinel2 as s2

log = logging.getLogger("kayu_obia.harian")

CFG_HARIAN = {
    "awal": "2026-12-01T00:00:00Z",  # komposit kini awal = 2026-05-01..2026-11-30
    "lookback_hari": 10,  # adegan L2A bisa terbit beberapa hari setelah akuisisi
    "maks_awan_adegan": 80,
    "min_jernih": 0.3,  # fraksi darat sel yang jernih (SCL) agar adegan dipakai
    "alpha_min": 0.35,
    "maks_adegan_per_sel": 6,
    "maks_sel_per_hari": 200,
    "paralel": 6,
    "min_px_jendela": 20,
}

SKEMA_HARIAN = """
create table if not exists penanda(kunci text primary key, nilai text);
create table if not exists adegan_baru(
  sel text, item text, tanggal text, created text, awan real, frak_jernih real, status text, pesan text,
  diperbarui text, primary key(sel, item));
create table if not exists riwayat(
  kid integer primary key autoincrement, sel text, status text, tgl_terdeteksi text, tgl_terakhir text,
  tgl_hilang text, adegan_sumber text, skor real, luas_m2 real, lon real, lat real, fungsi_kawasan text,
  pbph text, kabupaten text, provinsi text, wkt text);
create index if not exists riwayat_sel on riwayat(sel, status);
create table if not exists riwayat_log(kid integer, tanggal text, status text, sumber text);
"""


def pasang_skema(st: n.Status) -> None:
    st.db.executescript(SKEMA_HARIAN)
    if "penanda_harian" not in {r[1] for r in st.db.execute("pragma table_info(sel)")}:
        st.db.execute("alter table sel add column penanda_harian text")


@contextmanager
def kunci(akar: Path, nama: str):
    """Kunci eksklusif antarproses (flock); no-op di platform tanpa fcntl."""
    try:
        import fcntl
    except ImportError:
        yield
        return
    d = akar / "kunci"
    d.mkdir(parents=True, exist_ok=True)
    with open(d / f"{nama}.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def unit_aktif(nama: str = "kayu-unduh") -> bool:
    try:
        r = subprocess.run(["systemctl", "--user", "is-active", "-q", nama], timeout=30)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


# ---------------------------------------------------------------- deteksi adegan baru


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def cari_stac_harian(mulai: datetime, akhir: datetime, maks_awan: float, url: str = s2.URL_STAC) -> list:
    """SATU pencarian massal (bbox Indonesia, berhalaman) untuk semua adegan L2A dalam rentang."""
    from pystac_client import Client

    klien = Client.open(url, timeout=(10, 120))
    for jeda in (10, 30, 90, None):
        try:
            return list(klien.search(
                collections=[s2.KOLEKSI], bbox=list(n.BATAS_INDONESIA), datetime=f"{_iso(mulai)}/{_iso(akhir)}",
                query={"eo:cloud_cover": {"lt": maks_awan}}, limit=200, max_items=20000).items())
        except Exception as e:  # noqa: BLE001
            if jeda is None:
                raise
            log.warning("STAC harian gagal (%s); ulangi %d dtk", str(e)[:100], jeda)
            time.sleep(jeda)
    return []


def petakan_ke_sel(items: list, sel_ids: list[str]) -> list[tuple[str, object]]:
    """Pasangan (sel, adegan) yang bersinggungan (geometri jejak adegan x bujur sangkar sel)."""
    if not items or not sel_ids:
        return []
    kotak = np.array([n.sel_dari_id(s).poligon for s in sel_ids], dtype=object)
    pohon = shapely.STRtree(kotak)
    hasil = []
    for it in items:
        g = shapely.geometry.shape(it.geometry)
        for i in pohon.query(g, predicate="intersects"):
            hasil.append((sel_ids[int(i)], it))
    return hasil


class PenilaiJernih:
    """Fraksi darat sel yang jernih menurut SCL overview (~160 m) satu adegan."""

    def __init__(self, akar: Path, cfg: dict):
        self.akar = akar
        self.cfg = {**n.CFG_BAWAAN, **cfg}
        self._darat: dict[str, np.ndarray] = {}

    def kasar(self, sid: str):
        return n.grid_kasar(n.grid_sel(n.sel_dari_id(sid)), int(self.cfg["faktor_kasar"]))

    def darat(self, sid: str) -> np.ndarray:
        if sid not in self._darat:
            k = self.kasar(sid)
            m = n.masker_darat(n.sel_dari_id(sid), k, self.akar)
            self._darat[sid] = np.ones((k.height, k.width), bool) if m is None else m
        return self._darat[sid]

    def __call__(self, item, sid: str) -> float:
        scl = n.scl_kasar(item, self.kasar(sid), int(self.cfg["overview_scl"]))
        if scl is None:
            return -1.0
        d = self.darat(sid)
        return float((np.isin(scl, self.cfg["scl_valid"]) & d).sum() / max(1, d.sum()))


def deteksi_adegan_baru(st: n.Status, items: list, sel_ids: list[str], cek_jernih, cfg: dict) -> dict:
    """Catat pasangan (sel, adegan) baru di adegan_baru: 'antre' (cukup jernih) atau 'berawan'."""
    sudah = {(r["sel"], r["item"]) for r in st.baris("select sel, item from adegan_baru")}
    baru = [(s, it) for s, it in petakan_ke_sel(items, sel_ids) if (s, it.id) not in sudah]
    log.info("STAC: %d adegan, %d pasangan (sel, adegan) baru untuk dinilai SCL", len(items), len(baru))
    hit = {"adegan_stac": len(items), "pasangan_baru": len(baru), "antre": 0, "berawan": 0, "gagal_scl": 0}
    with ThreadPoolExecutor(int(cfg.get("paralel", 6))) as ex:
        for k, ((sid, it), fr) in enumerate(zip(baru, ex.map(lambda p: cek_jernih(p[1], p[0]), baru)), 1):
            if fr < 0:
                status = "gagal_scl"
            elif fr >= float(cfg["min_jernih"]):
                status = "antre"
            else:
                status = "berawan"
            hit[status] += 1
            tgl = it.datetime.astimezone(timezone.utc).isoformat() if it.datetime else None
            st.ubah("insert or ignore into adegan_baru(sel, item, tanggal, created, awan, frak_jernih, status, "
                    "diperbarui) values (?,?,?,?,?,?,?,?)",
                    (sid, it.id, tgl, (it.properties or {}).get("created"),
                     (it.properties or {}).get("eo:cloud_cover"), round(fr, 4), status, n.sekarang()))
            if k % 500 == 0:
                log.info("SCL dinilai %d/%d: %s", k, len(baru), hit)
    return hit


# ---------------------------------------------------------------- komposit bergulir


def perbarui_strip(K: np.ndarray, nv: np.ndarray, pengamatan: list, scl_valid, pel_px: int,
                   potong: tuple[int, int], alpha_min: float) -> tuple[np.ndarray, np.ndarray]:
    """K (B, h, W) int16 (x10000, NODATA), nv (h, W) uint8; pengamatan = [(dn (B, h+halo, W) uint16,
    scl (h+halo, W) uint8, skala (B,), offset (B,))] urut waktu. Kembalikan (K', nv')."""
    a, b = potong
    Kf = K.astype(np.float32)
    ada = K[0] != n.NODATA
    nvi = nv.astype(np.int32)
    for dn, scl, skala, offset in pengamatan:
        s = torch.from_numpy(np.ascontiguousarray(scl))
        ok = torch.isin(s, torch.tensor(list(scl_valid), dtype=s.dtype))
        ok &= ~n._lebarkan(torch.isin(s, torch.tensor(n.SCL_AWAN, dtype=s.dtype))[None], pel_px)[0]
        ok = ok.numpy() & (dn > 0).all(0)
        hh = ok.shape[0]
        ok = ok[a: hh - b]
        x = dn[:, a: hh - b].astype(np.float32) * np.asarray(skala, np.float32)[:, None, None] + \
            np.asarray(offset, np.float32)[:, None, None]
        x *= 10000.0
        alpha = np.where(ada, np.maximum(1.0 / (nvi + 1), alpha_min), 1.0).astype(np.float32)
        Kf = np.where(ok[None], np.where(ada[None], Kf + alpha[None] * (x - Kf), x), Kf)
        ada |= ok
        nvi = np.where(ok, np.minimum(nvi + 1, 255), nvi)
    keluar = np.where(ada[None], np.clip(np.round(Kf), -32767, 32767), n.NODATA).astype(np.int16)
    return keluar, nvi.astype(np.uint8)


def proses_sel(sid: str, items: list, akar: Path = n.AKAR, cfg: dict | None = None) -> dict:
    """Unduh adegan baru (jendela jernih saja) dan perbarui komposit kini sel `sid` secara bergulir."""
    cfg = {**n.CFG_BAWAAN, **CFG_HARIAN, **(cfg or {})}
    t0 = time.perf_counter()
    sel = n.sel_dari_id(sid)
    grid = n.grid_sel(sel)
    f = int(cfg["faktor_kasar"])
    kasar = n.grid_kasar(grid, f)
    darat = n.masker_darat(sel, kasar, akar)
    items = sorted(items, key=lambda it: it.datetime)[-int(cfg["maks_adegan_per_sel"]):]
    tmp = akar / "tmp" / f"harian_{sid}"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    p_kini = akar / "komposit" / n.PERIODE_KINI / f"{sid}.tif"
    p_nv = akar / "komposit" / n.PERIODE_KINI / f"{sid}_nvalid.tif"
    try:
        pakai, n_jendela = [], 0
        for j, it in enumerate(items):
            scl = n.scl_kasar(it, kasar, int(cfg["overview_scl"]))
            if scl is None:
                continue
            jk = np.isin(scl, cfg["scl_valid"]) & (True if darat is None else darat)
            jendela = n.jendela_jernih(jk, f, int(cfg["blok"]), grid.height, grid.width, int(cfg["min_px_jendela"]))
            if not jendela:
                continue
            gagal = []

            def satu(k, it=it, j=j, jendela=jendela, gagal=gagal):
                rs = Resampling.nearest if k in s2.BAND_10M or k == "scl" else Resampling.bilinear
                dt = np.uint8 if k == "scl" else np.uint16
                try:
                    n.unduh_aset(it.assets[k].href, grid, jendela, tmp / f"{j}_{k}.dat", dt, rs)
                except Exception as e:  # noqa: BLE001
                    gagal.append(f"{k}: {str(e)[:80]}")

            with ThreadPoolExecutor(int(cfg["paralel"])) as ex:
                list(ex.map(satu, (*s2.BAND, "scl")))
            if gagal:
                log.warning("%s adegan %s dilewati: %s", sid, it.id, gagal[0])
                continue
            pakai.append((j, it))
            n_jendela += len(jendela)
        if not pakai:
            return {"adegan_dipakai": [], "n_jendela": 0, "detik": round(time.perf_counter() - t0, 1)}
        H, W = grid.height, grid.width
        pel = int(round(float(cfg["pelebaran_awan_m"]) / 10.0))
        strip = int(cfg["strip"])
        sk = {j: (np.array([s2._skala(it, k)[0] for k in s2.BAND], np.float32),
                  np.array([s2._skala(it, k)[1] for k in s2.BAND], np.float32)) for j, it in pakai}
        fds = {(j, k): os.open(tmp / f"{j}_{k}.dat", os.O_RDONLY) for j, _ in pakai for k in (*s2.BAND, "scl")}

        def baris(j, k, h0, h1):
            dt = np.uint8 if k == "scl" else np.uint16
            isz = np.dtype(dt).itemsize
            buf = os.pread(fds[(j, k)], (h1 - h0) * W * isz, h0 * W * isz)
            return np.frombuffer(buf, dt).reshape(h1 - h0, W)

        o_kom, o_nv = tmp / "kini.tif", tmp / "nvalid.tif"
        try:
            with rasterio.open(p_kini) as src, rasterio.open(p_nv) as snv:
                if (src.width, src.height) != (W, H):
                    raise ValueError("grid komposit kini tidak cocok dengan grid sel")
                tag, tag_nv = src.tags(), snv.tags()
                with rasterio.open(o_kom, "w", **n._profil_cog(grid, len(s2.BAND), "int16", n.NODATA)) as dst, \
                        rasterio.open(o_nv, "w", **n._profil_cog(grid, 1, "uint8", None)) as dnv:
                    for r0 in range(0, H, strip):
                        n.tunggu_memori(cfg["min_tersedia_gb"], cfg["lanjut_tersedia_gb"])
                        r1 = min(H, r0 + strip)
                        h0, h1 = max(0, r0 - pel), min(H, r1 + pel)
                        w = Window(0, r0, W, r1 - r0)
                        K = src.read(window=w)
                        nv = snv.read(1, window=w)
                        obs = [(np.stack([baris(j, k, h0, h1) for k in s2.BAND]), baris(j, "scl", h0, h1), *sk[j])
                               for j, _ in pakai]
                        K2, nv2 = perbarui_strip(K, nv, obs, cfg["scl_valid"], pel, (r0 - h0, h1 - r1),
                                                 float(cfg["alpha_min"]))
                        dst.write(K2, window=w)
                        dnv.write(nv2[None], window=w)
                    riwayat_adegan = json.loads(tag.get("adegan_harian", "[]")) + [
                        {"id": it.id, "tanggal": it.datetime.date().isoformat()} for _, it in pakai]
                    tag.update(adegan_harian=json.dumps(riwayat_adegan), diperbarui=n.sekarang(),
                               metode="median awal + rata-rata bergulir eksponensial (alpha_min "
                                      f"{cfg['alpha_min']})")
                    dst.update_tags(**tag)
                    dnv.update_tags(**tag_nv)
                    for i, bnd in enumerate(s2.BAND, 1):
                        dst.set_band_description(i, bnd)
        finally:
            for fd in fds.values():
                os.close(fd)
        n.ke_cog(o_kom, p_kini, str(cfg["overview_cog"]))
        n.ke_cog(o_nv, p_nv, str(cfg["overview_cog"]))
        n.lepas_cache(p_kini)
        return {"adegan_dipakai": [it.id for _, it in pakai], "n_jendela": n_jendela,
                "detik": round(time.perf_counter() - t0, 1)}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- orkestrasi harian


def _item_dari_stac(item_id: str, url: str = s2.URL_STAC):
    from pystac_client import Client

    klien = Client.open(url, timeout=(10, 60))
    r = list(klien.search(collections=[s2.KOLEKSI], ids=[item_id]).items())
    return r[0] if r else None


def _tanggal_citra(st, sid: str, items: list[str]) -> str | None:
    """Tanggal akuisisi (YYYY-MM-DD) terbaru dari adegan yang dipakai untuk sel ini; None bila tidak tercatat."""
    if not items:
        return None
    r = st.baris(f"select max(tanggal) t from adegan_baru where sel=? and item in ({','.join('?' * len(items))})",
                 (sid, *items))
    t = (r[0]["t"] or "") if r else ""
    return t[:10] or None


def jalankan_harian(akar: Path = n.AKAR, cfg: dict | None = None, cari=cari_stac_harian, cek_jernih=None,
                    nasional_aktif=None, proses=proses_sel, analisis=None, ambil_item=_item_dari_stac,
                    waktu: datetime | None = None) -> dict:
    cfg = {**n.CFG_BAWAAN, **CFG_HARIAN, **(cfg or {})}
    waktu = waktu or datetime.now(timezone.utc)
    hari = waktu.strftime("%Y%m%d")
    (akar / "log").mkdir(parents=True, exist_ok=True)
    fh = logging.FileHandler(akar / "log" / f"harian-{hari}.log", encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    logging.getLogger("kayu_obia").addHandler(fh)
    ring: dict = {"tanggal": waktu.date().isoformat(), "mulai": _iso(waktu)}
    try:
        with kunci(akar, "harian"):
            st = n.Status(akar / "status.sqlite")
            pasang_skema(st)
            r = st.baris("select nilai from penanda where kunci='stac_harian'")
            penanda = datetime.fromisoformat((r[0]["nilai"] if r else cfg["awal"]).replace("Z", "+00:00"))
            awal = datetime.fromisoformat(cfg["awal"].replace("Z", "+00:00"))
            # lookback untuk adegan yang terbit terlambat, tetapi tidak sebelum akhir periode komposit awal
            mulai = max(penanda - timedelta(days=int(cfg["lookback_hari"])), awal)
            items = cari(mulai, waktu, float(cfg["maks_awan_adegan"]))
            sel_ids = [x["sel"] for x in st.baris(
                "select distinct sel from unduh where periode=? and status!='dilewati'", (n.PERIODE_KINI,))]
            cek = cek_jernih or PenilaiJernih(akar, cfg)
            ring["deteksi"] = deteksi_adegan_baru(st, items, sel_ids, cek, cfg)
            ring["rentang_stac"] = [_iso(mulai), _iso(waktu)]
            st.ubah("insert into penanda values ('stac_harian', ?) on conflict(kunci) do update set nilai=excluded.nilai",
                    (_iso(waktu),))
            aktif = (nasional_aktif or unit_aktif)()
            # Batas wilayah pemrosesan (mis. KAYU_HARIAN_WILAYAH=sumatra saat Kalimantan dijeda). Deteksi adegan baru
            # tetap untuk semua sel, jadi adegan wilayah lain tetap tercatat 'antre' dan diproses saat dilanjutkan.
            wil = cfg.get("wilayah") or [w for w in os.environ.get("KAYU_HARIAN_WILAYAH", "").split(",") if w.strip()]
            wil = [w.strip().lower() for w in wil]
            f_wil, a_wil = (f" and s.wilayah in ({','.join('?' * len(wil))})", wil) if wil else ("", [])
            ring["wilayah"] = wil or "semua"
            antre = st.baris(
                "select a.sel, group_concat(a.item) items, max(a.tanggal) t from adegan_baru a join sel s using(sel) "
                "join unduh u1 on u1.sel=a.sel and u1.periode=? and u1.status='selesai' "
                "join unduh u2 on u2.sel=a.sel and u2.periode=? and u2.status='selesai' "
                "join analisis an on an.sel=a.sel and an.status='selesai' "
                "where a.status='antre'" + f_wil + " group by a.sel order by s.urut",
                (n.PERIODE_ACUAN, n.PERIODE_KINI, *a_wil))
            ring["sel_siap_diproses"] = len(antre)
            ring["sel_menunggu_komposit_awal"] = st.baris(
                "select count(distinct a.sel) n from adegan_baru a join sel s using(sel) where a.status='antre'" + f_wil,
                a_wil)[0]["n"] - len(antre)
            if wil:
                ring["sel_ditunda_wilayah_lain"] = st.baris(
                    "select count(distinct a.sel) n from adegan_baru a join sel s using(sel) where a.status='antre' "
                    f"and coalesce(s.wilayah,'') not in ({','.join('?' * len(wil))})", wil)[0]["n"]
            ring["diproses"], ring["gagal"], ring["kandidat_baru_per_provinsi"] = [], [], {}
            if aktif:
                ring["mode"] = "hanya_antre (unduhan nasional kayu-unduh masih berjalan)"
            else:
                ring["mode"] = "proses"
                if analisis is None:
                    from kayu_obia import analisis_nasional as an

                    def analisis(sid, sumber, tanggal):
                        return an.analisis_sel(sid, akar, perangkat=an.pilih_perangkat_aman(),
                                               tanggal=tanggal, sumber=sumber)
                for row in antre[: int(cfg["maks_sel_per_hari"])]:
                    sid = row["sel"]
                    ids = row["items"].split(",")
                    try:
                        with kunci(akar, f"sel-{sid}"):
                            its = [x for x in (ambil_item(i) for i in ids) if x is not None]
                            info = proses(sid, its, akar, cfg)
                            dipakai = info["adegan_dipakai"]
                            # Tanggal kejadian = tanggal CITRA terbaru yang dipakai (bukan tanggal proses), agar riwayat
                            # BARU/BERLANJUT/HILANG mengikuti waktu akuisisi Sentinel-2.
                            tgl_citra = _tanggal_citra(st, sid, dipakai) or waktu.date().isoformat()
                            hasil = analisis(sid, ",".join(dipakai), tgl_citra) if dipakai else None
                        for i in ids:
                            st.ubah("update adegan_baru set status=?, diperbarui=? where sel=? and item=?",
                                    ("diproses" if i in dipakai else "dilewati", n.sekarang(), sid, i))
                        if dipakai:
                            st.ubah("update sel set penanda_harian=? where sel=?", (row["t"], sid))
                        baru = (hasil or {}).get("kejadian", {}).get("BARU_per_provinsi", {})
                        for p, c in baru.items():
                            ring["kandidat_baru_per_provinsi"][p] = ring["kandidat_baru_per_provinsi"].get(p, 0) + c
                        ring["diproses"].append({"sel": sid, "adegan": dipakai, "n_jendela": info["n_jendela"],
                                                 "tanggal_citra": tgl_citra if dipakai else None,
                                                 "kejadian": (hasil or {}).get("kejadian")})
                    except Exception as e:  # noqa: BLE001
                        log.exception("harian %s gagal", sid)
                        for i in ids:
                            st.ubah("update adegan_baru set status='gagal', pesan=?, diperbarui=? where sel=? and "
                                    "item=?", (str(e)[:300], n.sekarang(), sid, i))
                        ring["gagal"].append({"sel": sid, "pesan": f"{type(e).__name__}: {str(e)[:200]}"})
    finally:
        ring["selesai"] = _iso(datetime.now(timezone.utc))
        (akar / "log" / f"harian-{hari}.json").write_text(json.dumps(ring, indent=2, ensure_ascii=False),
                                                         encoding="utf-8")
        log.info("ringkasan harian: %s", json.dumps({k: v for k, v in ring.items() if k != "diproses"},
                                                    ensure_ascii=False))
        logging.getLogger("kayu_obia").removeHandler(fh)
        fh.close()
    return ring
