-- QC baca-saja: jumlah, validitas, selisih luas per lanskap terhadap sumber (harus ~0%).
SET default_transaction_read_only = on;
\set t :tabel
SELECT count(*) n, sum((NOT ST_IsValid(v.geom))::int) tdk_valid, sum((ST_IsEmpty(v.geom))::int) kosong,
       round(sum(ST_Area(v.geom::geography))::numeric / 1e6, 2) km2_valid, round(sum(v."Luas_2014")::numeric, 2) km2_luas2014
FROM public.:"t" v;
SELECT v.id, v."Identity", v.n_simpul_asal, ST_NPoints(v.geom) n_valid,
       round((ST_Area(v.geom::geography) / 1e6)::numeric, 2) km2, round(v."Luas_2014"::numeric, 2) luas2014,
       round(((ST_Area(v.geom::geography) / 1e6 - v."Luas_2014") / v."Luas_2014" * 100)::numeric, 3) selisih_pct
FROM public.:"t" v ORDER BY abs(ST_Area(v.geom::geography) / 1e6 - v."Luas_2014") / v."Luas_2014" DESC LIMIT 6;
