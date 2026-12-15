#!/bin/bash
# fokus-sumatra.sh: jeda analisis tumpukan kayu KALIMANTAN, jalankan SUMATRA dulu (keputusan pimpinan, 14 Des 2026).
# Dijalankan DI SERVER GPU (172.16.3.161) sebagai pemilik /data/kayu_obia. Tanpa ubah kode; hanya memakai kayu.sh
# dan status antrean di status.sqlite (dicadangkan dulu). Bisa dibalik penuh dengan:  bash fokus-sumatra.sh lanjut-kalimantan
#
#   bash fokus-sumatra.sh jalankan           jeda Kalimantan + mulai unduh/analisis Sumatra
#   bash fokus-sumatra.sh lanjut-kalimantan  kembalikan antrean Kalimantan (status jeda -> antre), timer harian aktif lagi
#   bash fokus-sumatra.sh status             ringkasan per wilayah
#
# Yang dilakukan "jalankan":
#   1. cadangkan status.sqlite (sqlite backup API, aman saat proses berjalan)
#   2. henti-unduh + henti-harian (unduh berjalan kembali ke antrean; timer harian 02:00 dimatikan karena sel
#      yang sudah selesai sekarang semuanya Kalimantan)
#   3. antrean Kalimantan: unduh antre/gagal -> 'jeda'; analisis antre/gagal/belum ada -> 'jeda'
#      (siap_analisis hanya mengambil antre/gagal/belum-ada, ambil_unduh hanya antre/gagal/lease kedaluwarsa)
#   4. mulai-unduh --wilayah sumatra; mulai-analisis (hanya menemukan sel Sumatra yang dua periodenya sudah terunduh)
#   Hasil Kalimantan yang sudah selesai TIDAK dihapus dan tetap ada di kandidat_2026.gpkg.
set -euo pipefail
AKAR=${KAYU_AKAR:-/data/kayu_obia}
KAYU="bash $AKAR/kode/skrip/kayu.sh"
[ -f "$AKAR/kode/skrip/kayu.sh" ] || KAYU="bash $AKAR/kayu.sh"
PY="$AKAR/.venv/bin/python"
DB="$AKAR/status.sqlite"

ringkas() {
  "$PY" - "$DB" <<'P'
import sqlite3, sys
db = sqlite3.connect(sys.argv[1])
for tabel in ("unduh", "analisis"):
    print(f"[{tabel}]")
    for w, s, n in db.execute(f"select s.wilayah, t.status, count(*) from {tabel} t join sel s using(sel) "
                              f"where s.wilayah in ('kalimantan','sumatra') group by 1,2 order by 1,2"):
        print(f"  {w:<11} {s:<8} {n}")
siap = db.execute("select count(*) from sel s where s.wilayah='sumatra'").fetchone()[0]
print(f"sel sumatra total: {siap}")
P
}

case "${1:-status}" in
  jalankan)
    echo "== $(TZ=Asia/Jakarta date '+%F %H:%M WIB') sebelum"; ringkas
    "$PY" - "$DB" "$AKAR/cadangan/status-sebelum-fokus-sumatra-$(date +%Y%m%d%H%M).sqlite" <<'P'
import sqlite3, sys, pathlib
pathlib.Path(sys.argv[2]).parent.mkdir(parents=True, exist_ok=True)
src = sqlite3.connect(sys.argv[1]); dst = sqlite3.connect(sys.argv[2]); src.backup(dst); dst.close()
print("cadangan:", sys.argv[2])
P
    $KAYU henti-unduh || true
    $KAYU henti-harian || true
    "$PY" - "$DB" <<'P'
import sqlite3, sys, time
db = sqlite3.connect(sys.argv[1], timeout=60)
kal = "select sel from sel where wilayah='kalimantan'"
u = db.execute(f"update unduh set status='jeda' where status in ('antre','gagal','unduh') and sel in ({kal})").rowcount
a1 = db.execute(f"update analisis set status='jeda' where status in ('antre','gagal') and sel in ({kal})").rowcount
a2 = db.execute(f"insert or ignore into analisis(sel, status, percobaan) select sel, 'jeda', 0 from sel "
                f"where wilayah='kalimantan'").rowcount
db.commit()
print(f"jeda kalimantan: unduh {u}, analisis diubah {a1}, analisis baru {a2}")
P
    $KAYU mulai-unduh --wilayah sumatra
    # analisis yang sedang aktif tidak diganggu (hanya mengambil sel siap = Sumatra setelah jeda)
    systemctl --user is-active -q kayu-analisis || $KAYU mulai-analisis
    sleep 5
    echo "== sesudah"; ringkas; $KAYU status | tail -6
    ;;
  lanjut-kalimantan)
    "$PY" - "$DB" <<'P'
import sqlite3, sys
db = sqlite3.connect(sys.argv[1], timeout=60)
kal = "select sel from sel where wilayah='kalimantan'"
u = db.execute(f"update unduh set status='antre' where status='jeda' and sel in ({kal})").rowcount
a = db.execute(f"update analisis set status='antre' where status='jeda' and sel in ({kal})").rowcount
db.commit(); print(f"lanjut kalimantan: unduh {u}, analisis {a}")
P
    $KAYU henti-unduh || true
    $KAYU mulai-unduh
    rm -f ~/.config/systemd/user/kayu-harian.service.d/wilayah.conf   # lepas batas KAYU_HARIAN_WILAYAH=sumatra
    systemctl --user daemon-reload
    $KAYU pasang-harian
    ringkas
    ;;
  status) ringkas; $KAYU status | tail -6 ;;
  *) sed -n 2,9p "$0" ;;
esac
