#!/bin/bash
# Muat ulang harian kandidat tumpukan kayu ke dkss_dev (di server jagarimba, user ipsdh). Usulan jadwal: 04:30 WIB, setelah kayu-harian (02:00).
#   1) ekstrak di server GPU (ekstrak.py, saringan sama) -> unduh csv.gz   2) staging -> QC -> swap (jalankan.sh, TANPA tunggu jam)
# Kata sandi DB dibaca dari ~/.pgpass_kayu (mode 600; izin user 14 Des 2026).
# Tabel lama tersimpan sebagai KAYU_OBIA_UJI_KANDIDAT_PRA_<waktu>; 06_bersih_pra.sql menyisakan 2 terbaru (izin user 14 Des 2026).
set -u
D=$HOME/tugas-kayu-sumatra/muat-jagarimba; cd "$D"
J=$(TZ=Asia/Jakarta date +%H%M); [ "$J" -ge 1830 ] && [ "$J" -lt 2100 ] && { echo "jam sibuk, batal"; exit 0; }
[ -r ~/.pgpass_kayu ] || { echo "~/.pgpass_kayu tidak ada"; exit 1; }
GPU=$(cat ~/kayu_obia/tujuan_gpu | cut -d: -f1)
scp -q ekstrak.py "$GPU:/data/kayu_obia/tmp/" && ssh "$GPU" 'cd /data/kayu_obia && nice .venv/bin/python tmp/ekstrak.py tmp/kandidat_sumatra.csv 0.7 && gzip -f tmp/kandidat_sumatra.csv' || { echo "GAGAL ekstrak"; exit 1; }
scp -q "$GPU:/data/kayu_obia/tmp/kandidat_sumatra.csv.gz" . && gunzip -f kandidat_sumatra.csv.gz && ssh "$GPU" 'rm -f /data/kayu_obia/tmp/kandidat_sumatra.csv.gz /data/kayu_obia/tmp/ekstrak.py'
sed 's/^t=\$(date -u -d "today 14:05".*$/: # tanpa tunggu/' jalankan.sh > jalankan-ulang.sh
mv -f jalankan.log "jalankan-$(date +%Y%m%d%H%M).log" 2>/dev/null
PGPASSWORD=$(cat ~/.pgpass_kayu) docker run --rm --network host -e PGPASSWORD -e PGPORT=8057 -e PGUSER=dkss_owner -e PGDATABASE=dkss_dev \
  -v "$D:/w" postgis/postgis:17-3.5 bash /w/jalankan-ulang.sh
grep -q "SELESAI$" jalankan.log && PGPASSWORD=$(cat ~/.pgpass_kayu) docker run --rm --network host -e PGPASSWORD -e PGPORT=8057 -e PGUSER=dkss_owner -e PGDATABASE=dkss_dev -v "$D:/w" postgis/postgis:17-3.5 psql -h 127.0.0.1 -X -f /w/06_bersih_pra.sql >> jalankan.log 2>&1
tail -4 jalankan.log
