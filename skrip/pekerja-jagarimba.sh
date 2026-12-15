#!/bin/bash
# Pekerja unduh+komposit kayu_obia di server jagarimba (PROD: JAGA RIMBA, SIPANTAU, EWS, DB).
# Koordinator = status.sqlite di server GPU (lewat ssh). Hanya unduh + komposit; analisis tetap di GPU.
#
#   bash pekerja-jagarimba.sh mulai [--wilayah kalimantan] [--maks N]   jalan di latar (setsid nohup, tahan logout)
#   bash pekerja-jagarimba.sh henti        berhenti setelah pekerjaan berjalan selesai (klaim dilepas/dikirim)
#   bash pekerja-jagarimba.sh henti-paksa  hentikan sekarang (pekerjaan berjalan dilanjutkan saat mulai lagi)
#   bash pekerja-jagarimba.sh status       proses, beban, memori, laju, log terakhir
#   bash pekerja-jagarimba.sh log
#
# Pengaman (tanpa sudo; user ipsdh tidak punya linger sehingga systemd --user tidak bisa menahan proses latar):
#   nice 19 + ionice idle, maks 4 thread (OMP) dan 3 baca S3 paralel, ulimit -v 12 GB, MALLOC_ARENA_MAX=2,
#   jeda otomatis 18:30-21:00 WIB, load5 > 12, MemAvailable < 40 GB (lanjut >= 45), laju terima > 40 MB/s,
#   rsync ke GPU dibatasi 40 MB/s lewat jaringan internal. Tidak menyentuh docker/nginx/DB, tanpa port.
set -u
AKAR=${KAYU_AKAR:-$HOME/kayu_obia}
PID=$AKAR/pekerja.pid

jalan() { [ -f "$PID" ] && kill -0 "$(cat "$PID")" 2>/dev/null; }

case "${1:-status}" in
  mulai)
    if jalan; then echo "sudah berjalan (pid $(cat "$PID"))"; exit 0; fi
    rm -f "$AKAR/BERHENTI_UNDUH"
    setsid nohup bash "$0" _loop "${@:2}" >> "$AKAR/log/pekerja.log" 2>&1 < /dev/null &
    echo $! > "$PID"
    echo "mulai pid $(cat "$PID")"
    ;;
  _loop)
    while [ ! -f "$AKAR/BERHENTI_UNDUH" ]; do
      (
        ulimit -v 12000000
        export MALLOC_ARENA_MAX=2 KAYU_TANPA_TORCH=1 KAYU_AKAR="$AKAR" OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 \
               MKL_NUM_THREADS=4 GDAL_NUM_THREADS=2
        exec nice -n 19 ionice -c3 "$AKAR/.venv/bin/python" -m kayu_obia.cli -v nasional jarak --pekerja jagarimba \
          --tujuan-berkas "$AKAR/tujuan_gpu" --maks-mbps 40 "${@:2}" >> "$AKAR/log/unduh.log" 2>&1
      )
      rc=$?
      echo "$(date -u +%FT%TZ) pekerja keluar rc=$rc"
      [ "$rc" -eq 0 ] && break           # antrean habis atau berhenti diminta
      sleep 300                          # galat/terbunuh: coba lagi (unduhan dilanjutkan)
    done
    rm -f "$PID"
    ;;
  henti)
    touch "$AKAR/BERHENTI_UNDUH"
    pkill -TERM -u "$(id -u)" -f "kayu_obia.cli -v nasional jarak" || true
    echo "berhenti setelah pekerjaan berjalan selesai"
    ;;
  henti-paksa)
    touch "$AKAR/BERHENTI_UNDUH"
    pkill -KILL -u "$(id -u)" -f "kayu_obia.cli -v nasional jarak" || true
    [ -f "$PID" ] && kill "$(cat "$PID")" 2>/dev/null; rm -f "$PID"
    ;;
  log)
    tail -n 40 -f "$AKAR/log/unduh.log"
    ;;
  status)
    jalan && echo "pekerja: jalan (pid $(cat "$PID"))" || echo "pekerja: tidak jalan"
    ps -o pid,ni,pcpu,rss,etime,args -u "$(id -u)" | grep "[n]asional jarak" | cut -c1-140
    echo "load: $(cut -d' ' -f1-3 /proc/loadavg)  MemAvailable: $(awk '/MemAvailable/{printf "%.0f GB", $2/1048576}' /proc/meminfo)"
    a=$(awk '/ens5:/{print $2}' /proc/net/dev); sleep 5; b=$(awk '/ens5:/{print $2}' /proc/net/dev)
    echo "laju terima ens5: $(( (b - a) / 5 / 1000000 )) MB/s"
    du -sh "$AKAR/tmp" "$AKAR/komposit" 2>/dev/null
    grep -E "selesai|gagal|jeda|terkirim" "$AKAR/log/unduh.log" 2>/dev/null | tail -5 | cut -c1-200
    ;;
  *)
    sed -n 2,16p "$0"
    ;;
esac
