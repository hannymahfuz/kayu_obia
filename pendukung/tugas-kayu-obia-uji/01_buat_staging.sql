-- 01_buat_staging.sql: tabel staging layer uji kandidat tumpukan kayu (OBIA S2). Izin DDL user 14 Des 2026.
-- Hanya membuat tabel *_STG milik tugas ini. Aman diulang (drop staging milik sendiri dulu).
\set ON_ERROR_STOP on
BEGIN;
DROP TABLE IF EXISTS public."KAYU_OBIA_UJI_KANDIDAT_STG";
DROP TABLE IF EXISTS public."KAYU_OBIA_UJI_BUKAAN_STG";
CREATE TABLE public."KAYU_OBIA_UJI_KANDIDAT_STG" (
  gid           serial PRIMARY KEY,
  id            integer NOT NULL,
  kelas         text NOT NULL,
  label         text NOT NULL,
  skor          double precision,
  luas_m2       double precision,
  panjang_m     double precision,
  lebar_m       double precision,
  dndvi         double precision,
  jalan_id      text NOT NULL,
  acuan_mulai   date, acuan_selesai date,
  kini_mulai    date, kini_selesai  date,
  geom          geometry(MultiPolygon, 4326) NOT NULL,
  UNIQUE (jalan_id, id)
);
CREATE TABLE public."KAYU_OBIA_UJI_BUKAAN_STG" (
  gid           serial PRIMARY KEY,
  id            integer NOT NULL,
  kelas         text NOT NULL,
  label         text NOT NULL,
  skor          double precision,
  luas_m2       double precision,
  panjang_m     double precision,
  lebar_m       double precision,
  jalan_id      text NOT NULL,
  acuan_mulai   date, acuan_selesai date,
  kini_mulai    date, kini_selesai  date,
  geom          geometry(MultiPolygon, 4326) NOT NULL,
  UNIQUE (jalan_id, id)
);
COMMENT ON TABLE public."KAYU_OBIA_UJI_KANDIDAT_STG" IS 'UJI: kandidat tumpukan kayu OBIA Sentinel-2 10 m, BELUM DIVERIFIKASI. Bukan angka resmi.';
COMMENT ON TABLE public."KAYU_OBIA_UJI_BUKAAN_STG" IS 'UJI: bukaan baru OBIA Sentinel-2 10 m, BELUM DIVERIFIKASI. Bukan angka resmi.';
COMMIT;
