-- Rollback: jalankan 99_rollback_katalog.sql DULU. Hanya tabel milik tugas ini (KAYU_OBIA_UJI_KANDIDAT, _STG, _MUAT).
-- Tabel *_PRA_* hasil muat ulang TIDAK dihapus di sini (tangani terpisah dengan izin).
\set ON_ERROR_STOP on
BEGIN;
DROP TABLE IF EXISTS public."KAYU_OBIA_UJI_KANDIDAT_MUAT";
DROP TABLE IF EXISTS public."KAYU_OBIA_UJI_KANDIDAT_STG";
DROP TABLE IF EXISTS public."KAYU_OBIA_UJI_KANDIDAT";
COMMIT;
