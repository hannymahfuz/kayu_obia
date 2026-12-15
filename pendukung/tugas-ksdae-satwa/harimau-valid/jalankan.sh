#!/bin/bash
# Dijalankan DI DALAM container postgis (docker run -d), PGPASSWORD dari env. Log ke /w/jalankan.log
set -u; cd /w; PSQL="psql -h 127.0.0.1 -p $PGPORT -U $PGUSER -d $PGDATABASE -X -v ON_ERROR_STOP=1"
log() { echo "$(date -u +%T)Z $*" >> jalankan.log; }
log "MULAI"; $PSQL -f 01_staging.sql >> jalankan.log 2>&1 || { log "GAGAL 01"; exit 1; }
for f in 02_pekerja_*.sql; do ( $PSQL -f $f > ${f%.sql}.log 2>&1; echo "$? $f" >> rc.txt ) & done; wait
log "pekerja selesai: $(grep -c '^0 ' rc.txt)/10 rc0"; grep -v '^0 ' rc.txt >> jalankan.log && { log "GAGAL pekerja"; exit 1; }
$PSQL -f 03_indeks_analyze.sql >> jalankan.log 2>&1 || { log "GAGAL 03"; exit 1; }
log "QC staging"; $PSQL -At -v tabel=KSDAE_Harimau_sumatera_20261213_VALID_STG -f qc.sql > qc_staging.txt 2>&1; cat qc_staging.txt >> jalankan.log
log "SELESAI_STAGING"
