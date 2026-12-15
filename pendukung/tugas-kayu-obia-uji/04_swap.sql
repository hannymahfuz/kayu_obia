-- 04_swap.sql: satu transaksi singkat; staging -> nama final. Jalankan hanya bila qc.sql lulus.
-- Tabel final belum pernah ada (data baru); bila ada (muat ulang), yang lama disimpan sebagai *_PRA_<tanggal> lalu ditangani terpisah dengan izin.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL lock_timeout = '5s';
DO $$
BEGIN
  IF to_regclass('public."KAYU_OBIA_UJI_KANDIDAT"') IS NOT NULL THEN
    EXECUTE format('ALTER TABLE public."KAYU_OBIA_UJI_KANDIDAT" RENAME TO %I', 'KAYU_OBIA_UJI_KANDIDAT_PRA_' || to_char(now(), 'YYYYMMDDHH24MI'));
  END IF;
  IF to_regclass('public."KAYU_OBIA_UJI_BUKAAN"') IS NOT NULL THEN
    EXECUTE format('ALTER TABLE public."KAYU_OBIA_UJI_BUKAAN" RENAME TO %I', 'KAYU_OBIA_UJI_BUKAAN_PRA_' || to_char(now(), 'YYYYMMDDHH24MI'));
  END IF;
END $$;
ALTER TABLE public."KAYU_OBIA_UJI_KANDIDAT_STG" RENAME TO "KAYU_OBIA_UJI_KANDIDAT";
ALTER TABLE public."KAYU_OBIA_UJI_BUKAAN_STG"   RENAME TO "KAYU_OBIA_UJI_BUKAAN";
ALTER INDEX public."KAYU_OBIA_UJI_KANDIDAT_STG_geom_gist" RENAME TO "KAYU_OBIA_UJI_KANDIDAT_geom_gist";
ALTER INDEX public."KAYU_OBIA_UJI_BUKAAN_STG_geom_gist"   RENAME TO "KAYU_OBIA_UJI_BUKAAN_geom_gist";
COMMENT ON TABLE public."KAYU_OBIA_UJI_KANDIDAT" IS 'UJI: kandidat tumpukan kayu OBIA Sentinel-2 10 m, BELUM DIVERIFIKASI. Bukan angka resmi.';
COMMENT ON TABLE public."KAYU_OBIA_UJI_BUKAAN"   IS 'UJI: bukaan baru OBIA Sentinel-2 10 m, BELUM DIVERIFIKASI. Bukan angka resmi.';
COMMIT;
ANALYZE public."KAYU_OBIA_UJI_KANDIDAT";
ANALYZE public."KAYU_OBIA_UJI_BUKAAN";
