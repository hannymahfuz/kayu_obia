-- 05_katalog_web_service.sql: map service (katalog web_service) layer uji kayu OBIA di Peta Interaktif (izin user 14 Des 2026).
-- 2 layer + 11 atribut popup + 4 simbologi legenda. Url "mvt-be:KayuObiaUji/<kode>/tile/{z}/{x}/{y}" (dikenali FE kayuObiaMvt.ts),
-- Sublayer "KayuObiaUji/<kode>/info" (identify).
-- Hak akses: grup + direktorat DISALIN dari layer Kerawanan (web_service 108 "Peta Kerawanan Karhutla"), pola KSDAE Pilot KK;
-- endpoint BE juga dijaga GAKUM/BERANDA.GAKUM. Bisa ditimpa: -v grup=<id> -v direktorat=<id>.
-- URUTAN RILIS: jalankan SETELAH (1) tabel KAYU_OBIA_UJI_* ada di dkss_dev, (2) BE KayuObiaUji live, (3) FE kayuObiaMvt live.
-- Bila dijalankan lebih dulu, Peta Interaktif menampilkan layer yang tidak bisa digambar.
-- Idempoten (cek uri_title); semua baris create_by = 'kayu-obia-uji' → 99_rollback_katalog.sql menghapus persis.
\set ON_ERROR_STOP on
BEGIN;
-- Acuan hak akses: layer Kerawanan. Gagal keras bila acuan tak sesuai harapan.
CREATE TEMP TABLE _acuan ON COMMIT DROP AS
SELECT id_group_web_service AS grup, id_web_service_direktorat AS direktorat
FROM public.web_service WHERE id = 108 AND uri_title = 'Peta Kerawanan Karhutla';
DO $$ BEGIN
  IF (SELECT count(*) FROM _acuan) <> 1 THEN
    RAISE EXCEPTION 'Acuan web_service 108 "Peta Kerawanan Karhutla" tidak ditemukan; isi -v grup/-v direktorat secara manual';
  END IF;
END $$;
\if :{?grup}
UPDATE _acuan SET grup = :grup;
\endif
\if :{?direktorat}
UPDATE _acuan SET direktorat = :direktorat;
\endif
SELECT 'acuan' AS info, grup, direktorat FROM _acuan;

INSERT INTO public.web_service (title, url, uri_title, create_by, id_group_web_service, category, group_category, database_name, schema, table_name, spatial_column, description, is_display, sublayer, id_web_service_direktorat)
SELECT 'Kandidat tumpukan kayu (uji)', 'mvt-be:KayuObiaUji/kandidat/tile/{z}/{x}/{y}', 'Kayu OBIA Uji – Kandidat tumpukan kayu', 'kayu-obia-uji', a.grup, 'Tumpukan Kayu (uji)', 'Gakkum – Tumpukan Kayu (uji)', 'dkss_dev', 'public', 'KAYU_OBIA_UJI_KANDIDAT', 'geom',
       'Hasil uji OBIA Sentinel-2 (10 m), periode 2025 vs 2026, AOI PBPH Sarmiento. Kandidat, belum diverifikasi; bukan angka resmi. Terlihat mulai zoom 11.', true, 'KayuObiaUji/kandidat/info', a.direktorat
FROM _acuan a
WHERE NOT EXISTS (SELECT 1 FROM public.web_service w WHERE w.uri_title = 'Kayu OBIA Uji – Kandidat tumpukan kayu');
INSERT INTO public.web_service (title, url, uri_title, create_by, id_group_web_service, category, group_category, database_name, schema, table_name, spatial_column, description, is_display, sublayer, id_web_service_direktorat)
SELECT 'Bukaan baru S2 (uji)', 'mvt-be:KayuObiaUji/bukaan/tile/{z}/{x}/{y}', 'Kayu OBIA Uji – Bukaan baru', 'kayu-obia-uji', a.grup, 'Tumpukan Kayu (uji)', 'Gakkum – Tumpukan Kayu (uji)', 'dkss_dev', 'public', 'KAYU_OBIA_UJI_BUKAAN', 'geom',
       'Bukaan baru hasil uji OBIA Sentinel-2 (10 m), periode 2025 vs 2026, AOI PBPH Sarmiento. Belum diverifikasi. Terlihat mulai zoom 11.', true, 'KayuObiaUji/bukaan/info', a.direktorat
FROM _acuan a
WHERE NOT EXISTS (SELECT 1 FROM public.web_service w WHERE w.uri_title = 'Kayu OBIA Uji – Bukaan baru');

-- Atribut popup (urutan = index)
INSERT INTO public.web_service_properties (column_name, column_label, "index", create_by, id_web_service)
SELECT v.col, v.lbl, v.idx, 'kayu-obia-uji', w.id
FROM public.web_service w
JOIN (VALUES ('Kayu OBIA Uji – Kandidat tumpukan kayu','kelas','Kelas',0), ('Kayu OBIA Uji – Kandidat tumpukan kayu','skor','Skor keyakinan',1),
             ('Kayu OBIA Uji – Kandidat tumpukan kayu','luas_m2','Luas (m²)',2), ('Kayu OBIA Uji – Kandidat tumpukan kayu','panjang_m','Panjang (m)',3),
             ('Kayu OBIA Uji – Kandidat tumpukan kayu','lebar_m','Lebar (m)',4), ('Kayu OBIA Uji – Kandidat tumpukan kayu','dndvi','Penurunan NDVI',5),
             ('Kayu OBIA Uji – Bukaan baru','kelas','Kelas',0), ('Kayu OBIA Uji – Bukaan baru','skor','Skor',1),
             ('Kayu OBIA Uji – Bukaan baru','luas_m2','Luas (m²)',2), ('Kayu OBIA Uji – Bukaan baru','panjang_m','Panjang (m)',3),
             ('Kayu OBIA Uji – Bukaan baru','lebar_m','Lebar (m)',4)) AS v(uri, col, lbl, idx) ON v.uri = w.uri_title
WHERE NOT EXISTS (SELECT 1 FROM public.web_service_properties p WHERE p.id_web_service = w.id AND p.column_name = v.col);

-- Simbologi legenda (sama dengan KELAS_SKOR_KANDIDAT / WARNA_BUKAAN di FE kayuObiaMvt.ts; urut Id = urut legenda)
INSERT INTO public.web_service_simbology (field, create_by, id_web_service, name, title, literal, fill, stroke, width)
SELECT v.field, 'kayu-obia-uji', w.id, v.title, v.title, v.literal, v.fill, v.stroke, v.width
FROM public.web_service w
JOIN (VALUES (1, 'Kayu OBIA Uji – Kandidat tumpukan kayu', 'skor', 'Skor ≥ 0,8', '>=0.8', '#111111', '#000000', 1.0),
             (2, 'Kayu OBIA Uji – Kandidat tumpukan kayu', 'skor', 'Skor 0,5–0,8', '0.5-0.8', '#5c5c5c', '#000000', 1.0),
             (3, 'Kayu OBIA Uji – Kandidat tumpukan kayu', 'skor', 'Skor < 0,5', '<0.5', '#a3a3a3', '#000000', 1.0),
             (4, 'Kayu OBIA Uji – Bukaan baru', 'layer', 'Bukaan baru (garis)', 'bukaan', '#ffffff', '#ffffff', 1.5))
     AS v(urut, uri, field, title, literal, fill, stroke, width) ON v.uri = w.uri_title
WHERE NOT EXISTS (SELECT 1 FROM public.web_service_simbology s WHERE s.id_web_service = w.id AND s.literal = v.literal)
ORDER BY v.urut;

-- Verifikasi sebelum COMMIT: harus 2 layer, 11 atribut, 4 simbologi.
SELECT (SELECT count(*) FROM public.web_service WHERE create_by = 'kayu-obia-uji') AS layer,
       (SELECT count(*) FROM public.web_service_properties WHERE create_by = 'kayu-obia-uji') AS atribut,
       (SELECT count(*) FROM public.web_service_simbology WHERE create_by = 'kayu-obia-uji') AS simbologi;
DO $$ BEGIN
  IF (SELECT count(*) FROM public.web_service WHERE create_by = 'kayu-obia-uji') <> 2
     OR (SELECT count(*) FROM public.web_service_properties WHERE create_by = 'kayu-obia-uji') <> 11
     OR (SELECT count(*) FROM public.web_service_simbology WHERE create_by = 'kayu-obia-uji') <> 4 THEN
    RAISE EXCEPTION 'Jumlah baris katalog kayu-obia-uji tidak sesuai (harus 2/11/4); transaksi dibatalkan';
  END IF;
END $$;
COMMIT;
