-- QC baca-saja. -v tabel=KAYU_OBIA_UJI_KANDIDAT_STG | KAYU_OBIA_UJI_KANDIDAT ; -v csv_baris=<jumlah baris CSV>
SET default_transaction_read_only = on;
SELECT count(*) baris, :csv_baris AS baris_csv, count(*) = :csv_baris AS cocok, sum((NOT ST_IsValid(geom))::int) tdk_valid,
       sum((ST_SRID(geom) <> 4326)::int) srid_salah, min(skor) skor_min, round(sum(luas_m2)::numeric / 1e4, 2) luas_ha_atribut,
       round((sum(ST_Area(geom::geography)) / 1e4)::numeric, 2) luas_ha_geom, sum((acuan_mulai IS NULL OR kini_mulai IS NULL)::int) tanpa_periode,
       min(acuan_mulai) acuan_awal, max(acuan_selesai) acuan_akhir, min(kini_mulai) kini_awal, max(kini_selesai) kini_akhir
FROM public.:"tabel";
SELECT provinsi, count(*), round(sum(luas_m2)::numeric / 1e4, 1) ha FROM public.:"tabel" GROUP BY 1 ORDER BY 2 DESC;
SELECT fungsi_kawasan, count(*), sum((dalam_pbph = 'Ya')::int) dalam_pbph FROM public.:"tabel" GROUP BY 1 ORDER BY 2 DESC;
