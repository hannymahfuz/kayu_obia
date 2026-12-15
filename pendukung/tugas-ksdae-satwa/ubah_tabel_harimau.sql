-- Katalog yang SUDAH terpasang (14/12/2026): arahkan kolom informasi table_name layer harimau ke tabel turunan _VALID.
-- Jalankan setelah 04_swap tabel _VALID dan rilis BE yang menunjuk _VALID. Rollback: ubah_tabel_harimau_rollback.sql.
BEGIN;
UPDATE public.web_service SET table_name = 'KSDAE_Harimau_sumatera_20261213_VALID'
WHERE create_by = 'ksdae-satwa-20261213' AND url = 'mvt-be:KsdaePilotKk/harimau/tile/{z}/{x}/{y}' AND table_name = 'KSDAE_Harimau_sumatera_20261213';
SELECT id, table_name FROM public.web_service WHERE create_by = 'ksdae-satwa-20261213' AND url LIKE 'mvt-be:KsdaePilotKk/harimau/%';
COMMIT;
