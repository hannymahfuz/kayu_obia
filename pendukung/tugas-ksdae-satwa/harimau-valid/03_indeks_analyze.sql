CREATE INDEX IF NOT EXISTS "ksdae_harimau_valid_stg_geom_gix" ON public."KSDAE_Harimau_sumatera_20261213_VALID_STG" USING gist (geom);
ANALYZE public."KSDAE_Harimau_sumatera_20261213_VALID_STG";
