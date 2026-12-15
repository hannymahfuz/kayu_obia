\set ON_ERROR_STOP on
\copy public."KAYU_OBIA_UJI_KANDIDAT_MUAT" FROM '/w/kandidat_sumatra.csv' WITH (FORMAT csv, HEADER true)
INSERT INTO public."KAYU_OBIA_UJI_KANDIDAT_STG" (id, kelas, label, skor, luas_m2, panjang_m, lebar_m, dndvi, jalan_id, acuan_mulai, acuan_selesai,
  kini_mulai, kini_selesai, sel, provinsi, kabupaten, fungsi_kawasan, dalam_pbph, status_kejadian, tgl_terdeteksi, geom)
SELECT id, kelas, label, skor, luas_m2, panjang_m, lebar_m, dndvi, jalan_id, nullif(acuan_mulai, '')::date, nullif(acuan_selesai, '')::date,
  nullif(kini_mulai, '')::date, nullif(kini_selesai, '')::date, sel, provinsi, kabupaten, fungsi_kawasan, CASE WHEN dalam_pbph = 1 THEN 'Ya' ELSE 'Tidak' END, status_kejadian,
  nullif(tgl_terdeteksi, '')::date, ST_Multi(ST_SetSRID(ST_GeomFromWKB(decode(wkb, 'hex')), 4326))
FROM public."KAYU_OBIA_UJI_KANDIDAT_MUAT";
DROP TABLE public."KAYU_OBIA_UJI_KANDIDAT_MUAT";
