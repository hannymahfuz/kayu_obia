"""Citra VHR sintetis berlabel (RGB-NIR reflektansi) untuk tes unit dan pengukuran presisi/recall aturan `vhr`.

Isi adegan: hutan bertajuk (latar), bukaan tanah dan jalan sarad, tumpukan kayu (persegi panjang berpola garis
batang sejajar, di dalam bukaan), atap bangunan (seragam, bertepi tajam, berbayang), badan air, awan dan
bayangannya. Label piksel memakai indeks KELAS_SINTETIS. Poligon acuan tumpukan dalam CRS UTM (EPSG:32749).
"""

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import rasterio
from affine import Affine
from scipy import ndimage
from shapely.affinity import rotate
from shapely.geometry import Polygon, box

KELAS_SINTETIS = ("vegetasi", "tanah_terbuka", "tumpukan_kayu", "bangunan_atap", "air", "awan_bayangan")
VEG, TANAH, KAYU, ATAP, AIR, AWAN = range(6)
CRS_SINTETIS = "EPSG:32749"


@dataclass
class Adegan:
    citra: np.ndarray  # (4, H, W) float32: red, green, blue, nir
    label: np.ndarray  # (H, W) uint8
    transform: Affine
    crs: str
    tumpukan: list[Polygon]  # poligon acuan (UTM)
    resolusi: float


def _bising_halus(rng, bentuk, sigma) -> np.ndarray:
    z = ndimage.gaussian_filter(rng.standard_normal(bentuk), sigma)
    return z / (z.std() + 1e-9)


def _jendela(x0, y0, x1, y1, h, w):
    """Irisan (baris, kolom) kotak piksel yang dipotong ke batas citra."""
    r0, r1 = max(0, int(math.floor(y0))), min(h, int(math.ceil(y1)) + 1)
    c0, c1 = max(0, int(math.floor(x0))), min(w, int(math.ceil(x1)) + 1)
    return slice(r0, max(r0, r1)), slice(c0, max(c0, c1))


def _isi_lokal(poli: Polygon, sy: slice, sx: slice) -> np.ndarray:
    """Rasterisasi poligon (koordinat piksel; pusat piksel di x+0,5) ke jendela lokal."""
    from rasterio.features import rasterize
    from shapely.affinity import translate

    bentuk = (sy.stop - sy.start, sx.stop - sx.start)
    if bentuk[0] <= 0 or bentuk[1] <= 0 or poli.is_empty:
        return np.zeros((max(bentuk[0], 0), max(bentuk[1], 0)), bool)
    g = translate(poli, -sx.start, -sy.start)
    return rasterize([(g, 1)], out_shape=bentuk, fill=0, dtype="uint8").astype(bool)


def _isi_poligon(bentuk, poli_px: Polygon) -> np.ndarray:
    from rasterio.features import rasterize

    return rasterize([(poli_px, 1)], out_shape=bentuk, fill=0, dtype="uint8").astype(bool)


def buat_adegan(
    ukuran: tuple[int, int] = (1024, 1024),
    resolusi: float = 0.3,
    seed: int = 0,
    n_bukaan: int | None = None,
    awan: bool = True,
    asal: tuple[float, float] = (650_000.0, 9_850_000.0),
) -> Adegan:
    rng = np.random.default_rng(seed)
    h, w = ukuran
    r = resolusi
    luas_km = h * w * r * r / 1e6
    n_bukaan = n_bukaan if n_bukaan is not None else max(2, int(round(luas_km / 0.02)))
    yy, xx = np.mgrid[0:h, 0:w]

    # --- latar hutan: tajuk (bising multi-skala) + celah gelap
    tajuk = 0.6 * _bising_halus(rng, (h, w), 2.0 / r) + 0.4 * _bising_halus(rng, (h, w), 0.8 / r)
    t = np.clip(1.0 + 0.28 * tajuk, 0.35, 1.7)
    warna_veg = np.array([0.045, 0.085, 0.035, 0.40])[:, None, None]
    citra = warna_veg * t[None]
    label = np.full((h, w), VEG, np.uint8)
    tumpukan_px: list[Polygon] = []

    def poli_rot(cx, cy, pj, lb, sudut):
        return rotate(box(cx - pj / 2, cy - lb / 2, cx + pj / 2, cy + lb / 2), sudut, origin=(cx, cy))

    # --- jalan sarad (lebar 5-7 m) melintasi adegan
    tanah_mask = np.zeros((h, w), bool)
    for _ in range(max(1, n_bukaan // 3)):
        y0, y1 = rng.uniform(0, h, 2)
        lebar = rng.uniform(5, 7) / r
        a, b = (y1 - y0) / w, y0
        d = np.abs(yy - (a * xx + b)) / math.sqrt(1 + a * a)
        tanah_mask |= d < lebar / 2

    # --- bukaan (elips tak beraturan 25-70 m); digambar per jendela lokal
    pusat = []
    tepi_bising = 0.15 * _bising_halus(rng, (h, w), 4 / r)
    for _ in range(n_bukaan):
        cy, cx = rng.uniform(0.1 * h, 0.9 * h), rng.uniform(0.1 * w, 0.9 * w)
        ra, rb = rng.uniform(12, 35) / r, rng.uniform(12, 30) / r
        sud = rng.uniform(0, math.pi)
        sy, sx = _jendela(cx - 1.3 * ra, cy - 1.3 * ra, cx + 1.3 * ra, cy + 1.3 * ra, h, w)
        dy, dx = yy[sy, sx] - cy, xx[sy, sx] - cx
        u = (dx * math.cos(sud) + dy * math.sin(sud)) / ra
        v = (-dx * math.sin(sud) + dy * math.cos(sud)) / rb
        tanah_mask[sy, sx] |= (u * u + v * v) < 1 + tepi_bising[sy, sx]
        pusat.append((cx, cy, ra, rb, sud))
    tanah_var = 1 + 0.08 * _bising_halus(rng, (h, w), 3 / r) + 0.03 * rng.standard_normal((h, w))
    warna_tanah = np.array([0.30, 0.22, 0.15, 0.33])[:, None, None]
    citra = np.where(tanah_mask[None], warna_tanah * tanah_var[None], citra)
    label[tanah_mask] = TANAH

    # --- tumpukan kayu di dalam bukaan
    for cx, cy, ra, rb, sud in pusat:
        for _ in range(int(rng.integers(1, 4))):
            pj = rng.uniform(8, 22) / r
            lb = rng.uniform(3, 7) / r
            # posisi acak di dalam elips (setengah jari-jari)
            ang, rr = rng.uniform(0, 2 * math.pi), rng.uniform(0, 0.45)
            px = cx + rr * ra * math.cos(ang) * math.cos(sud) - rr * rb * math.sin(ang) * math.sin(sud)
            py = cy + rr * ra * math.cos(ang) * math.sin(sud) + rr * rb * math.sin(ang) * math.cos(sud)
            sudut = rng.uniform(0, 180)
            poli = poli_rot(px, py, pj, lb, sudut)
            if any(poli.intersects(p.buffer(2 / r)) for p in tumpukan_px):
                continue
            sy, sx = _jendela(*poli.buffer(2 / r).bounds, h, w)
            m = _isi_lokal(poli, sy, sx)
            if m.sum() < 20 or (label[sy, sx][m] != TANAH).mean() > 0.2:
                continue
            # pola batang: garis sejajar sumbu panjang, diameter 0,4-0,9 m
            th = math.radians(sudut)
            lx, ly = xx[sy, sx] - px, yy[sy, sx] - py
            v = -lx * math.sin(th) + ly * math.cos(th)
            u = lx * math.cos(th) + ly * math.sin(th)
            diam = rng.uniform(0.4, 0.9) / r
            idx_batang = np.floor(v / diam)
            fase = (v / diam) - idx_batang
            profil = 0.35 + 0.75 * np.sin(np.pi * fase) ** 1.5  # silinder: terang di puncak, gelap di celah
            acak_batang = 0.85 + 0.3 * ((np.sin(idx_batang * 12.9898) * 43758.5453) % 1.0)
            ujung = 1 + 0.15 * np.sin(u / (rng.uniform(2, 4) / r))
            warna_kayu = np.array([0.36, 0.27, 0.17, 0.36])[:, None, None]
            pola = warna_kayu * (profil * acak_batang * ujung)[None]
            sub = citra[:, sy, sx]
            sub = np.where(m[None], pola, sub)
            lab_sub = label[sy, sx]
            lab_sub[m] = KAYU
            tumpukan_px.append(poli)
            # bayangan tumpukan di sisi tenggara
            bay = _isi_lokal(poli.buffer(1.2 / r).difference(poli), sy, sx) & (lab_sub == TANAH) & ((lx + ly) > 0)
            citra[:, sy, sx] = np.where(bay[None], sub * 0.55, sub)

    # --- atap bangunan di tepi bukaan
    atap_px: list[Polygon] = []
    for k in range(max(2, n_bukaan // 2) * 10):
        if len(atap_px) >= max(2, n_bukaan // 2):
            break
        cx, cy, ra, rb, sud = pusat[k % len(pusat)]
        pj, lb = rng.uniform(8, 16) / r, rng.uniform(5, 9) / r
        ang = rng.uniform(0, 2 * math.pi)
        px, py = cx + 0.7 * ra * math.cos(ang), cy + 0.7 * rb * math.sin(ang)
        sudut = rng.uniform(0, 180)
        poli = poli_rot(px, py, pj, lb, sudut)
        if not (0 < px < w and 0 < py < h):
            continue
        if any(poli.intersects(p.buffer(3 / r)) for p in tumpukan_px + atap_px):
            continue
        sy, sx = _jendela(*poli.buffer(3 / r).bounds, h, w)
        m = _isi_lokal(poli, sy, sx)
        if m.sum() < 20:
            continue
        atap_px.append(poli)
        jenis = rng.integers(0, 3)
        warna = [np.array([0.50, 0.50, 0.52, 0.48]), np.array([0.33, 0.12, 0.08, 0.30]),
                 np.array([0.12, 0.20, 0.40, 0.25])][jenis]
        th = math.radians(sudut)
        lx, ly = xx[sy, sx] - px, yy[sy, sx] - py
        v = -lx * math.sin(th) + ly * math.cos(th)
        sisi = np.where(v > 0, 1.0, 0.85)  # atap pelana: dua sisi beda terang
        sub = np.where(m[None], warna[:, None, None] * sisi[None], citra[:, sy, sx])
        lab_sub = label[sy, sx]
        lab_sub[m] = ATAP
        bay = _isi_lokal(poli.buffer(2.0 / r).difference(poli), sy, sx) & (lab_sub != ATAP) & ((lx + ly) > 0)
        citra[:, sy, sx] = np.where(bay[None], sub * 0.4, sub)

    # --- badan air (sungai kecil/kolam)
    cy, cx = rng.uniform(0.2 * h, 0.8 * h), rng.uniform(0.2 * w, 0.8 * w)
    ra, rb = rng.uniform(20, 45) / r, rng.uniform(10, 20) / r
    dy, dx = yy - cy, xx - cx
    air = (dx / ra) ** 2 + (dy / rb) ** 2 < 1 + 0.1 * _bising_halus(rng, (h, w), 5 / r)
    air &= (label != KAYU) & (label != ATAP)
    air_warna = np.array([0.03, 0.05, 0.06, 0.015])[:, None, None]
    citra = np.where(air[None], air_warna * (1 + 0.05 * rng.standard_normal((h, w)))[None], citra)
    label[air] = AIR

    # --- awan & bayangan
    if awan:
        cy, cx = rng.uniform(0.15 * h, 0.85 * h), rng.uniform(0.15 * w, 0.85 * w)
        rad = rng.uniform(15, 30) / r
        f = ((yy - cy) ** 2 + (xx - cx) ** 2) / rad**2 + 0.25 * _bising_halus(rng, (h, w), 4 / r)
        awan_m = f < 1
        geser = int(25 / r)
        bayang_m = np.roll(np.roll(awan_m, geser, 0), geser, 1) & ~awan_m
        citra = np.where(bayang_m[None], citra * 0.3, citra)
        citra = np.where(awan_m[None], np.array([0.70, 0.70, 0.72, 0.68])[:, None, None], citra)
        label[awan_m | bayang_m] = AWAN
        # tumpukan yang tertutup awan/bayangan tidak lagi dianggap acuan
        tumpukan_px = [p for p in tumpukan_px if (label[_isi_poligon((h, w), p)] == KAYU).mean() > 0.5]

    # --- sensor: blur PSF + bising
    citra = ndimage.gaussian_filter(citra, (0, 0.6, 0.6))
    citra = citra + 0.006 * rng.standard_normal(citra.shape)
    citra = np.clip(citra, 0.001, 1.0).astype(np.float32)

    tf = Affine(r, 0, asal[0], 0, -r, asal[1])
    tumpukan = [Polygon([(tf.c + tf.a * x, tf.f + tf.e * y) for x, y in p.exterior.coords]) for p in tumpukan_px]
    return Adegan(citra, label, tf, CRS_SINTETIS, tumpukan, r)


def tulis_geotiff(path: str | Path, adegan: Adegan, band: str = "rgbn", tipe: str = "uint8") -> None:
    """Tulis adegan sebagai GeoTIFF seperti citra unggahan: uint8 (0..255, skala 1/0,8) atau uint16 (x10000)."""
    idx = {"rgbn": [0, 1, 2, 3], "rgb": [0, 1, 2]}[band]
    data = adegan.citra[idx]
    if tipe == "uint8":
        dn = np.clip(np.round(data / 0.8 * 255), 1, 255).astype(np.uint8)
    else:
        dn = np.clip(np.round(data * 10000), 1, 65535).astype(np.uint16)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        path, "w", driver="GTiff", height=dn.shape[1], width=dn.shape[2], count=dn.shape[0], dtype=dn.dtype,
        crs=adegan.crs, transform=adegan.transform, tiled=True, blockxsize=512, blockysize=512, compress="deflate",
    ) as dst:
        dst.write(dn)


def tulis_acuan(path: str | Path, adegan: Adegan) -> None:
    """Poligon acuan tumpukan kayu sebagai GeoJSON EPSG:4326."""
    from kayu_obia.poligon import Poligon as P
    from kayu_obia.poligon import ke_geojson, tulis_geojson, ukur

    pol = [P(g, "tumpukan_kayu", 1.0, *ukur(g)) for g in adegan.tumpukan]
    tulis_geojson(ke_geojson(pol, adegan.crs), path)
