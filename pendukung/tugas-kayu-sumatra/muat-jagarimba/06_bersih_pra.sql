-- Hapus tabel KAYU_OBIA_UJI_KANDIDAT_PRA_<YYYYMMDDHHMI> lama, sisakan 2 terbaru. Hanya nama yang cocok persis pola ini (izin user 14 Des 2026).
\set ON_ERROR_STOP on
DO $$
DECLARE r record;
BEGIN
  FOR r IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename ~ '^KAYU_OBIA_UJI_KANDIDAT_PRA_[0-9]{12}$'
           ORDER BY tablename DESC OFFSET 2 LOOP
    EXECUTE format('DROP TABLE public.%I', r.tablename);
    RAISE NOTICE 'dihapus %', r.tablename;
  END LOOP;
END $$;
SELECT string_agg(tablename, ', ' ORDER BY tablename) AS pra_tersisa FROM pg_tables WHERE schemaname = 'public' AND tablename LIKE 'KAYU_OBIA_UJI_KANDIDAT_PRA_%';
