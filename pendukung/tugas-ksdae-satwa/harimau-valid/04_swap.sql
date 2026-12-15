-- Swap atomik: staging -> nama final (gagal bila final sudah ada; tidak menimpa apa pun).
BEGIN;
ALTER TABLE public."KSDAE_Harimau_sumatera_20261213_VALID_STG" RENAME TO "KSDAE_Harimau_sumatera_20261213_VALID";
ALTER INDEX public."ksdae_harimau_valid_stg_geom_gix" RENAME TO "ksdae_harimau_valid_geom_gix";
ALTER INDEX public."KSDAE_Harimau_sumatera_20261213_VALID_STG_pkey" RENAME TO "KSDAE_Harimau_sumatera_20261213_VALID_pkey";
SELECT count(*) AS baris_final FROM public."KSDAE_Harimau_sumatera_20261213_VALID";
COMMIT;
