-- 99_rollback_katalog.sql: hapus persis baris katalog yang dibuat 05_katalog_web_service.sql (create_by = 'kayu-obia-uji').
\set ON_ERROR_STOP on
BEGIN;
DELETE FROM public.web_service_simbology  WHERE id_web_service IN (SELECT id FROM public.web_service WHERE create_by = 'kayu-obia-uji');
DELETE FROM public.web_service_properties WHERE id_web_service IN (SELECT id FROM public.web_service WHERE create_by = 'kayu-obia-uji');
DELETE FROM public.web_service WHERE create_by = 'kayu-obia-uji';
SELECT count(*) AS sisa FROM public.web_service WHERE create_by = 'kayu-obia-uji';
COMMIT;
