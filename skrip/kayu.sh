#!/bin/bash
# Pengelola proses nasional kayu_obia di server GPU (systemd --user, slice kayu.slice: MemoryMax 8G, CPU 800%).
#
#   bash kayu.sh status            ringkasan antrean, ETA, disk, memori, unit
#   bash kayu.sh mulai-unduh [--wilayah kalimantan,sumatra]   unit kayu-unduh (tahan putus SSH; linger=yes)
#   bash kayu.sh henti-unduh       hentikan unduhan (pekerjaan berjalan kembali ke antrean)
#   bash kayu.sh mulai-analisis    jalankan unit kayu-analisis (cpu selama training; cuda otomatis setelahnya)
#   bash kayu.sh henti-analisis
#   bash kayu.sh gabung            bangun ulang hasil/kandidat_2026.gpkg dari hasil per sel
#   bash kayu.sh log [unduh|analisis]
#   bash kayu.sh ulang-gagal       kembalikan semua yang gagal ke antrean (percobaan direset)
#   bash kayu.sh pasang-harian     pasang + aktifkan kayu-harian.timer (02:00 WIB tiap hari)
#   bash kayu.sh pasang-citra      server petak citra sebelum/sesudah (8765) + timer pratinjau tiap jam; henti-citra; pratinjau-sekarang
#   bash kayu.sh harian-sekarang   paksa jalan pembaruan harian sekarang (systemctl --user start kayu-harian)
#   bash kayu.sh henti-harian      nonaktifkan timer harian
set -u
AKAR=${KAYU_AKAR:-/data/kayu_obia}
PY="$AKAR/.venv/bin/python -m kayu_obia.cli -v --thread 8"
UMUM=(--slice kayu.slice -p MemorySwapMax=0 -p Nice=19 -p IOSchedulingClass=idle -p TimeoutStopSec=60
      -p WorkingDirectory="$AKAR" -E KAYU_AKAR="$AKAR" -E OMP_NUM_THREADS=8 -E KAYU_THREAD=8 -E MKL_NUM_THREADS=8)

pastikan_slice() {
  if [ ! -f ~/.config/systemd/user/kayu.slice ]; then
    mkdir -p ~/.config/systemd/user
    printf '[Unit]\nDescription=Batas gabungan kayu_obia\n\n[Slice]\nMemoryMax=8G\nMemorySwapMax=0\nCPUQuota=800%%\nCPUWeight=20\nIOWeight=10\n' \
      > ~/.config/systemd/user/kayu.slice
    systemctl --user daemon-reload
  fi
}

case "${1:-status}" in
  mulai-unduh)
    pastikan_slice
    rm -f "$AKAR/BERHENTI_UNDUH"
    systemd-run --user --unit kayu-unduh "${UMUM[@]}" -p MemoryMax=5G -p Restart=on-failure -p RestartSec=300 \
      -E KAYU_PERANGKAT=cpu -E CUDA_VISIBLE_DEVICES= \
      bash -c "exec $PY nasional unduh ${*:2} >> $AKAR/log/unduh.log 2>&1"
    ;;
  henti-unduh)
    touch "$AKAR/BERHENTI_UNDUH"
    systemctl --user stop kayu-unduh
    ;;
  mulai-analisis)
    pastikan_slice
    rm -f "$AKAR/BERHENTI_ANALISIS"
    # 4 thread: epoch training ~3% lebih lambat saat analisis 8 thread ikut jalan
    # Tanpa KAYU_PERANGKAT: perangkat dipilih per sel (cuda hanya bila proses training tidak ada dan VRAM bebas >= 16 GB)
    systemd-run --user --unit kayu-analisis "${UMUM[@]}" -p MemoryMax=5G -p Restart=on-failure -p RestartSec=300 \
      -E KAYU_THREAD=4 -E OMP_NUM_THREADS=4       bash -c "exec ${PY/--thread 8/--thread 4} nasional analisis >> $AKAR/log/analisis.log 2>&1"
    ;;
  henti-analisis)
    touch "$AKAR/BERHENTI_ANALISIS"
    systemctl --user stop kayu-analisis
    ;;
  gabung)
    systemd-run --user --wait --pipe -q "${UMUM[@]}" -p MemoryMax=6G -E KAYU_PERANGKAT=cpu $PY nasional gabung
    ;;
  ulang-gagal)
    "$AKAR/.venv/bin/python" - "$AKAR/status.sqlite" <<'P'
import sqlite3, sys
db = sqlite3.connect(sys.argv[1])
print("unduh", db.execute("update unduh set status='antre', percobaan=0 where status='gagal'").rowcount)
print("analisis", db.execute("update analisis set status='antre', percobaan=0 where status='gagal'").rowcount)
db.commit()
P
    ;;
  pasang-citra)
    # server petak citra sebelum/sesudah (port 8765, jaringan internal) + pratinjau tiap jam
    pastikan_slice
    cp "$AKAR/kode/skrip/systemd/kayu-citra.service" "$AKAR/kode/skrip/systemd/kayu-citra-pratinjau.service"        "$AKAR/kode/skrip/systemd/kayu-citra-pratinjau.timer" ~/.config/systemd/user/
    systemctl --user daemon-reload
    systemctl --user enable --now kayu-citra.service kayu-citra-pratinjau.timer
    systemctl --user list-timers kayu-citra-pratinjau.timer --no-pager
    ;;
  henti-citra)
    systemctl --user disable --now kayu-citra.service kayu-citra-pratinjau.timer
    ;;
  pratinjau-sekarang)
    systemctl --user start --no-block kayu-citra-pratinjau.service
    ;;
  pasang-harian)
    pastikan_slice
    cp "$AKAR/kode/skrip/systemd/kayu-harian.service" "$AKAR/kode/skrip/systemd/kayu-harian.timer" ~/.config/systemd/user/
    systemctl --user daemon-reload
    systemctl --user enable --now kayu-harian.timer
    systemctl --user list-timers kayu-harian.timer --no-pager
    ;;
  harian-sekarang)
    systemctl --user start --no-block kayu-harian.service
    ;;
  henti-harian)
    systemctl --user disable --now kayu-harian.timer
    systemctl --user stop kayu-harian.service
    ;;
  log)
    tail -n 40 -f "$AKAR/log/${2:-unduh}.log"
    ;;
  status)
    KAYU_PERANGKAT=cpu "$AKAR/.venv/bin/python" -m kayu_obia.cli nasional status
    for u in kayu-unduh kayu-analisis kayu-harian kayu-harian.timer; do
      printf '%-14s %s  mem=%s\n' "$u" "$(systemctl --user is-active $u)" \
        "$(systemctl --user show $u -p MemoryCurrent --value 2>/dev/null)"
    done
    printf 'slice mem=%s peak=%s\n' "$(systemctl --user show kayu.slice -p MemoryCurrent --value)" \
      "$(systemctl --user show kayu.slice -p MemoryPeak --value 2>/dev/null)"
    ;;
  *)
    sed -n 2,12p "$0"
    ;;
esac
