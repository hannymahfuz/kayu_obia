"""Ukur presisi/recall aturan `vhr` pada beberapa adegan sintetis (alur lengkap: GeoTIFF -> tile -> GeoJSON).

Pakai: python skrip/uji_vhr_sintetis.py [--seed 20 21 22] [--ukuran 3072] [--band rgbn rgb]
Hasil per adegan + gabungan ke keluaran/uji_vhr_sintetis.json.
"""

import argparse
import json
from pathlib import Path

from kayu_obia import sintetis
from kayu_obia.evaluasi import evaluasi_berkas
from kayu_obia.perangkat import atur_thread
from kayu_obia.vhr import jalankan_vhr

AKAR = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, nargs="+", default=[20, 21, 22])
    ap.add_argument("--ukuran", type=int, default=3072)
    ap.add_argument("--band", nargs="+", default=["rgbn", "rgb"])
    ap.add_argument("--thread", type=int, default=16)
    ap.add_argument("--keluar", default=str(AKAR / "keluaran" / "uji_vhr_sintetis.json"))
    a = ap.parse_args()
    atur_thread(a.thread)
    hasil = {"ukuran_px": a.ukuran, "resolusi_m": 0.3, "adegan": []}
    total = {b: {"tp50": 0, "tp30": 0, "pred": 0, "acuan": 0, "detik": 0.0} for b in a.band}
    for seed in a.seed:
        ad = sintetis.buat_adegan((a.ukuran, a.ukuran), 0.3, seed=seed)
        folder = AKAR / "data" / "sintetis"
        acuan = folder / f"uji_{a.ukuran}_s{seed}_acuan.geojson"
        sintetis.tulis_acuan(acuan, ad)
        for b in a.band:
            tif = folder / f"uji_{a.ukuran}_s{seed}_{b}.tif"
            sintetis.tulis_geotiff(tif, ad, b)
            out = AKAR / "keluaran" / f"vhr_sintetis_s{seed}_{b}"
            r = jalankan_vhr(tif, out, cuplikan=(seed == a.seed[0]))
            ev = evaluasi_berkas(out / "tumpukan_kayu.geojson", acuan)
            baris = {"seed": seed, "band": b, "jumlah_acuan": len(ad.tumpukan), "evaluasi": ev,
                     "waktu_detik": r["waktu_detik"], "total_detik": r["total_detik"], "jumlah_tile": r["jumlah_tile"]}
            print(json.dumps({k: baris[k] for k in ("seed", "band", "jumlah_acuan", "total_detik")}),
                  ev["iou_0.5"], ev["iou_0.3"]["recall"], ev["luas"]["iou_luas"])
            hasil["adegan"].append(baris)
            t = total[b]
            t["tp50"] += ev["iou_0.5"]["tp"]
            t["tp30"] += ev["iou_0.3"]["tp"]
            t["pred"] += ev["jumlah_prediksi"]
            t["acuan"] += ev["jumlah_acuan"]
            t["detik"] += r["total_detik"]
    hasil["gabungan"] = {
        b: {
            "presisi_iou50": round(t["tp50"] / max(t["pred"], 1), 4),
            "recall_iou50": round(t["tp50"] / max(t["acuan"], 1), 4),
            "presisi_iou30": round(t["tp30"] / max(t["pred"], 1), 4),
            "recall_iou30": round(t["tp30"] / max(t["acuan"], 1), 4),
            "jumlah_prediksi": t["pred"], "jumlah_acuan": t["acuan"],
            "rata_detik_per_adegan": round(t["detik"] / len(a.seed), 2),
        }
        for b, t in total.items()
    }
    print(json.dumps(hasil["gabungan"], indent=2))
    Path(a.keluar).parent.mkdir(parents=True, exist_ok=True)
    Path(a.keluar).write_text(json.dumps(hasil, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
