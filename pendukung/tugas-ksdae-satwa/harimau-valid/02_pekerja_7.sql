SET statement_timeout = '40min';
SET application_name = 'harimau-valid-7';
\timing on
INSERT INTO public."KSDAE_Harimau_sumatera_20261213_VALID_STG" (id, "Identity", "Luas_2014", n_simpul_asal, geom)
SELECT id, "Identity", "Luas_2014", ST_NPoints(geom), ST_Multi(ST_CollectionExtract(ST_MakeValid(ST_Force2D(geom), 'method=structure'), 3))
FROM public."KSDAE_Harimau_sumatera_20261213" WHERE id IN (15,19,7,11);
