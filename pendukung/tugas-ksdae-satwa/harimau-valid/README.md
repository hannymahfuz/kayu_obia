# Tabel turunan harimau valid (14 Des 2026)
Tujuan: layer peta `harimau` lambat di zoom 5–8 (3,9–7,7 dtk/petak) karena 22 poligon sumber tidak valid dan rinci (2,3 jt simpul).
Hasil: `KSDAE_Harimau_sumatera_20261213_VALID` = ST_MakeValid(method=structure) tanpa penyederhanaan + GiST. Sumber tidak diubah.

Urutan: 01_staging → 02_pekerja_0..9 (paralel 10 sesi) → 03_indeks_analyze → qc (staging) → 04_swap → qc (final).
Rollback: 99_rollback.sql (hanya tabel turunan). BE perlu menunjuk `harimau` ke tabel _VALID (KsdaePilotKk.cs) lalu rilis.
