-- Swap atomik staging -> final. Bila final sudah ada (muat ulang), yang lama disimpan sebagai *_PRA_<waktu>.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL lock_timeout = '5s';
DO $$ BEGIN
  IF to_regclass('public."KAYU_OBIA_UJI_KANDIDAT"') IS NOT NULL THEN
    EXECUTE format('ALTER TABLE public."KAYU_OBIA_UJI_KANDIDAT" RENAME TO %I', 'KAYU_OBIA_UJI_KANDIDAT_PRA_' || to_char(now(), 'YYYYMMDDHH24MI'));
    EXECUTE format('ALTER INDEX IF EXISTS public."KAYU_OBIA_UJI_KANDIDAT_geom_gist" RENAME TO %I', 'KAYU_OBIA_UJI_KANDIDAT_PRA_' || to_char(now(), 'YYYYMMDDHH24MI') || '_gist');
  END IF;
END $$;
ALTER TABLE public."KAYU_OBIA_UJI_KANDIDAT_STG" RENAME TO "KAYU_OBIA_UJI_KANDIDAT";
ALTER INDEX public."KAYU_OBIA_UJI_KANDIDAT_STG_geom_gist" RENAME TO "KAYU_OBIA_UJI_KANDIDAT_geom_gist";
COMMENT ON TABLE public."KAYU_OBIA_UJI_KANDIDAT" IS 'HASIL SEMENTARA: kandidat tumpukan kayu (TPn/TPK) OBIA Sentinel-2 10 m, Sumatra, kawasan hutan, skor >= 0,7. BELUM DIVERIFIKASI. Bukan angka resmi.';
COMMIT;
ANALYZE public."KAYU_OBIA_UJI_KANDIDAT";
