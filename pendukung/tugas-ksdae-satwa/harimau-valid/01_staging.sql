-- Tabel turunan harimau: geometri valid (ST_MakeValid method=structure, tanpa penyederhanaan) + GiST untuk vector tile.
-- Sumber KSDAE_Harimau_sumatera_20261213 TIDAK diubah. Staging -> swap (04) -> nama final KSDAE_Harimau_sumatera_20261213_VALID.
CREATE TABLE IF NOT EXISTS public."KSDAE_Harimau_sumatera_20261213_VALID_STG" (
  id integer PRIMARY KEY,
  "Identity" character varying,
  "Luas_2014" double precision,
  n_simpul_asal integer,
  geom geometry(MultiPolygon, 4326)
);
TRUNCATE public."KSDAE_Harimau_sumatera_20261213_VALID_STG";
