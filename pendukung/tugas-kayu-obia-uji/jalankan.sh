#!/bin/bash
# jalankan.sh: muat layer uji kayu OBIA ke dkss_dev. Dijalankan DI SERVER (bukan laptop), di luar 18:30-21:00 WIB.
# Kredensial dari lingkungan (PGHOST/PGPORT/PGUSER/PGDATABASE + ~/.pgpass atau PGPASSWORD); tidak pernah dicetak.
# Tahap: staging -> muat -> indeks+ANALYZE -> QC (berhenti bila gagal) -> swap -> ANALYZE -> QC final.
set -euo pipefail
cd "$(dirname "$0")"
J=$(TZ=Asia/Jakarta date +%H%M); if [ "$J" -ge 1830 ] && [ "$J" -lt 2100 ]; then echo "STOP: 18:30-21:00 WIB"; exit 1; fi
P="psql -X -v ON_ERROR_STOP=1"
$P -f 01_buat_staging.sql
$P -f 02_muat.sql
$P -f 03_indeks_analyze.sql
$P -A -F $'\t' -f qc.sql | tee qc_staging.tsv
# Syarat lulus (kolom: lapis n tak_valid luas_atribut luas_geom selisih_pct bbox di_aoi ...)
awk -F'\t' 'NR>1 && $1=="kandidat"{k=($2==421 && $3==0 && $8=="t" && ($6<=1 && $6>=-1))} NR>1 && $1=="bukaan"{b=($2==956 && $3==0 && $8=="t" && ($6<=1 && $6>=-1))} END{exit !(k&&b)}' qc_staging.tsv \
  || { echo "QC GAGAL: tidak swap. Periksa qc_staging.tsv; staging dibiarkan untuk diperiksa."; exit 2; }
$P -f 04_swap.sql
$P -A -F $'\t' -v tk=KAYU_OBIA_UJI_KANDIDAT -v tb=KAYU_OBIA_UJI_BUKAAN -f qc.sql | tee qc_final.tsv
echo SELESAI
