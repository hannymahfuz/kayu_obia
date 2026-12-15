BEGIN;
UPDATE public.web_service SET table_name = 'KSDAE_Harimau_sumatera_20261213'
WHERE create_by = 'ksdae-satwa-20261213' AND url = 'mvt-be:KsdaePilotKk/harimau/tile/{z}/{x}/{y}' AND table_name = 'KSDAE_Harimau_sumatera_20261213_VALID';
COMMIT;
