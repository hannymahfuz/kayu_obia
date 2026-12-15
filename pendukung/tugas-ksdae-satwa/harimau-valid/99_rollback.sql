-- Rollback: hapus HANYA tabel turunan yang dibuat tugas ini (sumber KSDAE_Harimau_sumatera_20261213 tidak disentuh).
-- Pastikan BE tidak lagi menunjuk ke tabel _VALID sebelum menjalankan ini.
DROP TABLE IF EXISTS public."KSDAE_Harimau_sumatera_20261213_VALID_STG";
DROP TABLE IF EXISTS public."KSDAE_Harimau_sumatera_20261213_VALID";
