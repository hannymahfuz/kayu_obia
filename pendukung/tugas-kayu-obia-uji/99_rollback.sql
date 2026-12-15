-- 99_rollback.sql: membatalkan tugas layer uji kayu OBIA. HANYA menghapus tabel milik tugas ini
-- (KAYU_OBIA_UJI_KANDIDAT/_BUKAAN dan *_STG). Tidak menyentuh tabel lain, *_lama, *_CADANGAN_*, maupun DESA_KAWASAN_BARU.
-- Bila katalog sudah dipasang, jalankan 99_rollback_katalog.sql DULU agar Webgis tak menunjuk tabel yang hilang.
\set ON_ERROR_STOP on
BEGIN;
DROP TABLE IF EXISTS public."KAYU_OBIA_UJI_KANDIDAT_STG";
DROP TABLE IF EXISTS public."KAYU_OBIA_UJI_BUKAAN_STG";
DROP TABLE IF EXISTS public."KAYU_OBIA_UJI_KANDIDAT";
DROP TABLE IF EXISTS public."KAYU_OBIA_UJI_BUKAAN";
COMMIT;
