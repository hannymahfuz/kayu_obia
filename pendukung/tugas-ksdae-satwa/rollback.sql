-- Rollback katalog satwa KSDAE (13/12/2026): hapus persis baris yang dibuat katalog.sql. Tabel data tidak disentuh.
BEGIN;
DELETE FROM public.web_service_simbology WHERE id_web_service IN (SELECT id FROM public.web_service WHERE create_by = 'ksdae-satwa-20261213');
DELETE FROM public.web_service_properties WHERE id_web_service IN (SELECT id FROM public.web_service WHERE create_by = 'ksdae-satwa-20261213');
DELETE FROM public.web_service WHERE create_by = 'ksdae-satwa-20261213';
SELECT count(*) AS sisa FROM public.web_service WHERE create_by = 'ksdae-satwa-20261213';
COMMIT;
