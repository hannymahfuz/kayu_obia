#!/bin/bash
# Di dalam container postgis (docker run -d), PGPASSWORD dari env. Tunggu >= 21:05 WIB. Berhenti sebelum swap bila QC tidak cocok.
set -u; cd /w; PSQL="psql -h 127.0.0.1 -p $PGPORT -U $PGUSER -d $PGDATABASE -X -v ON_ERROR_STOP=1"
log() { echo "$(date -u +%T)Z $*" >> jalankan.log; }
t=$(date -u -d "today 14:05" +%s); n=$(date -u +%s); [ $n -lt $t ] && { log "tunggu $((t-n)) dtk (21:05 WIB)"; sleep $((t-n)); }
B=$(($(wc -l < kandidat_sumatra.csv) - 1)); log "MULAI baris csv $B"
$PSQL -f 01_staging.sql >> jalankan.log 2>&1 || { log GAGAL 01; exit 1; }
$PSQL -f 02_muat.sql >> jalankan.log 2>&1 || { log GAGAL 02; exit 1; }
$PSQL -f 03_indeks_analyze.sql >> jalankan.log 2>&1 || { log GAGAL 03; exit 1; }
$PSQL -v tabel=KAYU_OBIA_UJI_KANDIDAT_STG -v csv_baris=$B -f qc.sql > qc_staging.txt 2>&1; cat qc_staging.txt >> jalankan.log
R=$($PSQL -At -c "SELECT count(*) = $B AND $B > 0 AND coalesce(sum((NOT ST_IsValid(geom))::int), 0) = 0 AND coalesce(sum((ST_SRID(geom) <> 4326)::int), 0) = 0 FROM public.\"KAYU_OBIA_UJI_KANDIDAT_STG\"")
log "cek QC staging: $R"; [ "$R" = t ] || { log "QC TIDAK LULUS (jumlah/validitas/SRID) - berhenti sebelum swap"; exit 1; }
$PSQL -f 04_swap.sql >> jalankan.log 2>&1 || { log GAGAL 04; exit 1; }
$PSQL -v tabel=KAYU_OBIA_UJI_KANDIDAT -v csv_baris=$B -f qc.sql > qc_final.txt 2>&1; cat qc_final.txt >> jalankan.log
$PSQL -f 05_katalog.sql >> jalankan.log 2>&1 || { log GAGAL 05; exit 1; }
log SELESAI
