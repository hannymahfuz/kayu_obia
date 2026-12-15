-- Katalog layer kandidat tumpukan kayu (Sumatra, hasil sementara) di Peta Interaktif. Izin user 14 Des 2026.
-- Hanya layer kandidat (data nasional tidak punya layer bukaan). Hak akses disalin dari web_service 108 "Peta Kerawanan Karhutla"
-- (grup Gakkum); endpoint BE dijaga GAKUM/BERANDA.GAKUM (Gakkum + Super Admin). Idempoten; create_by = 'kayu-obia-uji'.
\set ON_ERROR_STOP on
BEGIN;
CREATE TEMP TABLE _acuan ON COMMIT DROP AS
SELECT id_group_web_service AS grup, id_web_service_direktorat AS direktorat FROM public.web_service WHERE id = 108 AND uri_title = 'Peta Kerawanan Karhutla';
DO $$ BEGIN IF (SELECT count(*) FROM _acuan) <> 1 THEN RAISE EXCEPTION 'Acuan web_service 108 tidak ditemukan'; END IF; END $$;
INSERT INTO public.web_service (title, url, uri_title, create_by, id_group_web_service, category, group_category, database_name, schema, table_name, spatial_column, description, is_display, sublayer, id_web_service_direktorat)
SELECT 'Kandidat tumpukan kayu – Sumatra (sementara)', 'mvt-be:KayuObiaUji/kandidat/tile/{z}/{x}/{y}', 'Kayu OBIA Uji – Kandidat tumpukan kayu', 'kayu-obia-uji', a.grup, 'Tumpukan Kayu (uji)', 'Gakkum – Tumpukan Kayu (uji)', 'dkss_dev', 'public', 'KAYU_OBIA_UJI_KANDIDAT', 'geom',
       'HASIL SEMENTARA, BELUM DIVERIFIKASI. Kandidat lokasi TPn/TPK dari OBIA Sentinel-2 10 m: bukaan baru di kawasan hutan Sumatra (skor >= 0,7), citra acuan Mei–Nov 2025 vs kini Mei–Nov 2026. Bukan angka resmi; perlu dipastikan dengan citra resolusi tinggi/lapangan. Terlihat mulai zoom 10.', true, 'KayuObiaUji/kandidat/info', a.direktorat
FROM _acuan a WHERE NOT EXISTS (SELECT 1 FROM public.web_service w WHERE w.uri_title = 'Kayu OBIA Uji – Kandidat tumpukan kayu');
INSERT INTO public.web_service_properties (column_name, column_label, "index", create_by, id_web_service)
SELECT v.col, v.lbl, v.idx, 'kayu-obia-uji', w.id FROM public.web_service w
JOIN (VALUES ('kelas','Kelas',0), ('skor','Skor keyakinan',1), ('luas_m2','Luas (m²)',2), ('panjang_m','Panjang (m)',3), ('lebar_m','Lebar (m)',4),
             ('dndvi','Penurunan NDVI',5), ('jalan_id','Jalan analisis',6), ('acuan_mulai','Acuan mulai',7), ('acuan_selesai','Acuan selesai',8),
             ('kini_mulai','Kini mulai',9), ('kini_selesai','Kini selesai',10)) AS v(col, lbl, idx) ON w.uri_title = 'Kayu OBIA Uji – Kandidat tumpukan kayu'
WHERE NOT EXISTS (SELECT 1 FROM public.web_service_properties p WHERE p.id_web_service = w.id AND p.column_name = v.col);
INSERT INTO public.web_service_simbology (field, create_by, id_web_service, name, title, literal, fill, stroke, width)
SELECT 'skor', 'kayu-obia-uji', w.id, v.title, v.title, v.literal, v.fill, '#000000', 1.0 FROM public.web_service w
JOIN (VALUES ('Skor ≥ 0,8', '>=0.8', '#111111'), ('Skor 0,5–0,8', '0.5-0.8', '#5c5c5c'), ('Skor < 0,5', '<0.5', '#a3a3a3')) AS v(title, literal, fill) ON w.uri_title = 'Kayu OBIA Uji – Kandidat tumpukan kayu'
WHERE NOT EXISTS (SELECT 1 FROM public.web_service_simbology s WHERE s.id_web_service = w.id AND s.literal = v.literal);
SELECT 'verifikasi' info, (SELECT count(*) FROM public.web_service WHERE create_by = 'kayu-obia-uji') layer,
       (SELECT count(*) FROM public.web_service_properties WHERE create_by = 'kayu-obia-uji') atribut,
       (SELECT count(*) FROM public.web_service_simbology WHERE create_by = 'kayu-obia-uji') simbologi;   -- harus 1 / 11 / 3
COMMIT;
