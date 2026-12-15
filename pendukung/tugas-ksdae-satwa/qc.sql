-- QC baca-saja katalog satwa KSDAE.
SET default_transaction_read_only = on;
SELECT w.id, w.title, w.uri_title, w.url, w.sublayer, w.category, w.id_group_web_service, w.id_web_service_direktorat, count(p.id) AS atribut
FROM public.web_service w LEFT JOIN public.web_service_properties p ON p.id_web_service = w.id
WHERE w.create_by = 'ksdae-satwa-20261213' GROUP BY w.id ORDER BY w.id;   -- harus 3 baris; atribut 2 / 8 / 3
SELECT 'harimau' t, count(*) FROM public."KSDAE_Harimau_sumatera_20261213"
UNION ALL SELECT 'kantong-gajah', count(*) FROM public."KSDAE_Kantong_Gajah_20261213"
UNION ALL SELECT 'koridor-gajah', count(*) FROM public."KSDAE_Koridor_Antar_Kantong_20261213";   -- 22 / 22 / 5
