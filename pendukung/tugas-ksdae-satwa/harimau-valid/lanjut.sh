#!/bin/bash
# Lanjutan setelah dihentikan 20:01 WIB (jam sibuk): tunggu >= 21:05 WIB (14:05 UTC), lalu Leuser (id 9) + indeks + ANALYZE + QC staging. TANPA swap.
set -u; cd /w; PSQL="psql -h 127.0.0.1 -p $PGPORT -U $PGUSER -d $PGDATABASE -X -v ON_ERROR_STOP=1"
log() { echo "$(date -u +%T)Z $*" >> jalankan.log; }
target=$(date -u -d "today 14:05" +%s); now=$(date -u +%s); [ $now -lt $target ] && { log "tunggu $((target-now)) dtk sampai 14:05Z (21:05 WIB)"; sleep $((target-now)); }
log "LANJUT: sisa id $($PSQL -At -c 'SELECT string_agg(id::text, \$\$,\$\$) FROM public."KSDAE_Harimau_sumatera_20261213" s WHERE NOT EXISTS (SELECT 1 FROM public."KSDAE_Harimau_sumatera_20261213_VALID_STG" v WHERE v.id = s.id)')"
$PSQL -f 02_pekerja_0.sql > 02_pekerja_0.log 2>&1 || { log "GAGAL pekerja 0"; tail -3 02_pekerja_0.log >> jalankan.log; exit 1; }
log "pekerja 0 selesai: $(grep -i '^Time' 02_pekerja_0.log | tail -1)"
$PSQL -f 03_indeks_analyze.sql >> jalankan.log 2>&1 || { log "GAGAL 03"; exit 1; }
log "QC staging"; $PSQL -At -v tabel=KSDAE_Harimau_sumatera_20261213_VALID_STG -f qc.sql > qc_staging.txt 2>&1; cat qc_staging.txt >> jalankan.log
log "SELESAI_STAGING"
