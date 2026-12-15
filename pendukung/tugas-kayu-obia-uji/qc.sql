-- qc.sql: QC BACA SAJA. Bawaan memeriksa staging. Untuk tabel final:
--   psql -v tk=KAYU_OBIA_UJI_KANDIDAT -v tb=KAYU_OBIA_UJI_BUKAAN -f qc.sql
-- Syarat lulus: kandidat 421, bukaan 956; semua valid & tak kosong; bbox di dalam AOI;
-- jumlah luas_m2 = 2.280.000 (kandidat) dan 7.800.600 (bukaan); selisih ST_Area geografis vs luas_m2 <= 1%.
SET default_transaction_read_only = on;
\if :{?tk} \else \set tk KAYU_OBIA_UJI_KANDIDAT_STG \endif
\if :{?tb} \else \set tb KAYU_OBIA_UJI_BUKAAN_STG \endif
SELECT 'kandidat' AS lapis, count(*) AS n,
       count(*) FILTER (WHERE NOT ST_IsValid(geom) OR ST_IsEmpty(geom)) AS tak_valid,
       round(sum(luas_m2)::numeric, 2) AS luas_atribut_m2,
       round(sum(ST_Area(geom::geography))::numeric, 2) AS luas_geom_m2,
       round((100 * (sum(ST_Area(geom::geography)) - sum(luas_m2)) / NULLIF(sum(luas_m2), 0))::numeric, 3) AS selisih_pct,
       ST_Extent(geom)::text AS bbox,
       bool_and(ST_Within(geom, ST_MakeEnvelope(112.190, -1.899, 112.282, -1.806, 4326))) AS di_aoi,
       min(skor) AS skor_min, max(skor) AS skor_maks, string_agg(DISTINCT jalan_id, ',') AS jalan
FROM public.:"tk"
UNION ALL
SELECT 'bukaan', count(*),
       count(*) FILTER (WHERE NOT ST_IsValid(geom) OR ST_IsEmpty(geom)),
       round(sum(luas_m2)::numeric, 2), round(sum(ST_Area(geom::geography))::numeric, 2),
       round((100 * (sum(ST_Area(geom::geography)) - sum(luas_m2)) / NULLIF(sum(luas_m2), 0))::numeric, 3),
       ST_Extent(geom)::text,
       bool_and(ST_Within(geom, ST_MakeEnvelope(112.190, -1.899, 112.282, -1.806, 4326))),
       min(skor), max(skor), string_agg(DISTINCT jalan_id, ',')
FROM public.:"tb";
