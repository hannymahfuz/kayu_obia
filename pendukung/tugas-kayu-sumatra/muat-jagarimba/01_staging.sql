-- Kandidat tumpukan kayu Sumatra (hasil sementara, belum diverifikasi) untuk layer Kayu OBIA Uji di Peta Interaktif. Izin user 14 Des 2026.
-- Hanya tabel milik tugas ini: KAYU_OBIA_UJI_KANDIDAT_STG (+ _MUAT sementara). Aman diulang.
\set ON_ERROR_STOP on
BEGIN;
DROP TABLE IF EXISTS public."KAYU_OBIA_UJI_KANDIDAT_STG";
DROP TABLE IF EXISTS public."KAYU_OBIA_UJI_KANDIDAT_MUAT";
CREATE TABLE public."KAYU_OBIA_UJI_KANDIDAT_MUAT" (
  id integer, kelas text, label text, skor double precision, luas_m2 double precision, panjang_m double precision, lebar_m double precision,
  dndvi double precision, jalan_id text, acuan_mulai text, acuan_selesai text, kini_mulai text, kini_selesai text, sel text, provinsi text,
  kabupaten text, fungsi_kawasan text, dalam_pbph integer, status_kejadian text, tgl_terdeteksi text, wkb text);
CREATE TABLE public."KAYU_OBIA_UJI_KANDIDAT_STG" (
  gid serial PRIMARY KEY, id integer NOT NULL, kelas text NOT NULL, label text NOT NULL, skor double precision, luas_m2 double precision,
  panjang_m double precision, lebar_m double precision, dndvi double precision, jalan_id text NOT NULL,
  acuan_mulai date, acuan_selesai date, kini_mulai date, kini_selesai date,
  sel text, provinsi text, kabupaten text, fungsi_kawasan text, dalam_pbph text, status_kejadian text, tgl_terdeteksi date,
  geom geometry(MultiPolygon, 4326) NOT NULL, UNIQUE (jalan_id, id));
COMMIT;
