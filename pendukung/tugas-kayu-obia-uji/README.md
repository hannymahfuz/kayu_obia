# Layer uji "Kandidat tumpukan kayu (uji)": bagian data (worker-data)

Brief: `D:\app\dss\BRIEF-LAYER-UJI-KANDIDAT-TUMPUKAN-KAYU-2026-12-14.md` (§4.1 dan §4.4).
**Izin user (14 Des 2026):**
- DDL membuat tabel `KAYU_OBIA_UJI_KANDIDAT` dan `KAYU_OBIA_UJI_BUKAAN` di `dkss_dev`;
- menulis 2 baris katalog `web_service`;
- peran yang boleh melihat layer: **Gakkum dan Super Admin**.

Tanpa kredensial di berkas mana pun. Skrip memakai variabel lingkungan `PG*` / `~/.pgpass` di server.

## Berkas
| Berkas | Isi |
|---|---|
| `buat_sql_muat.py` | Membuat `02_muat.sql` dari GeoJSON. Hanya baca berkas, tanpa DB. `python -I buat_sql_muat.py <folder_s2_sarmiento> <folder_keluaran>` |
| `01_buat_staging.sql` | Membuat `KAYU_OBIA_UJI_KANDIDAT_STG` dan `KAYU_OBIA_UJI_BUKAAN_STG` (MultiPolygon 4326, `UNIQUE(jalan_id, id)`) |
| `02_muat.sql` | 1.377 INSERT (421 kandidat + 956 bukaan) dalam satu transaksi. Ukuran 1,7 MB, aman disalin lewat VPN |
| `03_indeks_analyze.sql` | Membuat indeks GiST lalu `ANALYZE` staging |
| `qc.sql` | QC **baca saja** (`default_transaction_read_only`). Bawaannya memeriksa staging; pakai `-v tk=… -v tb=…` untuk tabel final |
| `04_swap.sql` | Satu transaksi singkat (`lock_timeout` 5 dtk): rename staging ke final, lalu `ANALYZE` |
| `05_katalog_web_service.sql` | **Map service Peta Interaktif**: 2 layer + 11 atribut popup + 4 simbologi legenda, `create_by = 'kayu-obia-uji'`, idempoten, verifikasi 2/11/4 sebelum COMMIT. Grup dan direktorat (hak akses) **disalin otomatis dari layer Kerawanan** (`web_service` 108); bisa ditimpa `-v grup=… -v direktorat=…`. **Jalankan hanya setelah tabel ada di `dkss_dev` dan BE + FE live.** Sudah diuji pada tabel tiruan di DB pengembangan: jalan 1 = 2/11/4, jalan 2 tidak menambah baris, rollback = 0 sisa |
| `99_rollback_katalog.sql` | Menghapus persis baris katalog `kayu-obia-uji` |
| `99_rollback.sql` | `DROP` **hanya** 4 tabel milik tugas ini (final + staging). Tidak menyentuh `*_lama`, `*_CADANGAN_*`, maupun `DESA_KAWASAN_BARU` |
| `jalankan.sh` | Urutan lengkap di server: staging → muat → indeks + ANALYZE → QC (berhenti bila gagal) → swap → QC final. Menolak jalan pada 18:30–21:00 WIB |

## Cara menjalankan (di server, bukan laptop)
1. Salin folder ini ke server (±1,7 MB).
2. Siapkan lingkungan `PGHOST`, `PGPORT=8057`, `PGDATABASE=dkss_dev`, dan `PGUSER`, dengan kata sandi lewat `~/.pgpass`. Jangan dicetak.
3. Jalankan `setsid nohup ./jalankan.sh > jalankan.log 2>&1 &`, lalu tunggu `SELESAI` atau `QC GAGAL` di `jalankan.log`.
4. Laporkan `qc_final.tsv` ke Lead dan worker-dokumen.
5. Katalog (`05_…`) dijalankan setelah BE dan FE live: `psql -X -v ON_ERROR_STOP=1 -f 05_katalog_web_service.sql` (kredensial `dkss_dev`). Pembatalan: `99_rollback_katalog.sql`.

Satu sesi cukup karena datanya kecil, jadi aturan paralel multi-sesi tidak diperlukan. Staging, `ANALYZE`, dan swap atomik tetap dipakai.

## Syarat QC (dicek otomatis oleh `jalankan.sh`)
| Lapis | n | Tak valid | Di dalam AOI | Σ luas_m2 atribut | Σ luas geometri (geodesik) | Selisih |
|---|---|---|---|---|---|---|
| kandidat | 421 | 0 | ya | 2.280.000 | ≤ 1% | |
| bukaan | 956 | 0 | ya | 7.800.600 | ≤ 1% | |

**Pra-QC lokal (14 Des, dari GeoJSON dengan shapely + pyproj, bukan dari DB):**
- kandidat: 421 poligon, 0 tak valid, semua di dalam AOI, luas geometri 2.280.742,5 m², selisih +0,033%;
- bukaan: 956 poligon, 0 tak valid, semua di dalam AOI, luas geometri 7.803.127,0 m², selisih +0,032%;
- bbox gabungan: 112,1913–112,2812 BT dan 1,8072–1,8977 LS.

## Status eksekusi (14 Des 2026 ±05:25 WIB): DB pengembangan
Atas arahan user ("untuk pengembangan, jalankan di server jagarimba, selama tidak conflict"), data dimuat ke **DB pengembangan terpisah** di sipantau (172.16.3.106), **bukan** ke `dkss_dev`:
- Container `kayu-obia-dev-db` dengan image `postgis/postgis:17-3.5` (PostgreSQL 17.5, PostGIS 3.5.2).
  - Port `127.0.0.1:55433` saja, `restart=no`, `--cpus 2 --memory 2g`, label `tugas=kayu-obia-uji`, volume `kayu_obia_dev_pg`.
- DB `kayu_obia_dev`, user `kayu`. Kata sandi acak di `~/tugas-kayu-obia-uji/.dev_env` dan `.pgpass_dev` (mode 600, tidak pernah dicetak).
- Hasil `jalankan.sh`: **SELESAI**.
  - QC staging dan final lulus: kandidat 421 baris, 0 tak valid, di dalam AOI, selisih luas +0,033%, skor 0,2785–0,9955; bukaan 956 baris, 0 tak valid, di dalam AOI, selisih +0,032%.
  - Uji MVT pada petak z12/3324/2069: 122 kandidat, 9.989 byte (> 0).
- Tidak ada bentrokan: `dkss-api-dev /health` 200, `dss-fe /jagarimba/login` 200, load ±1,4–1,6, container memakai ±26 MiB.
- Katalog `web_service` **tidak** dijalankan karena tabel `web_service` hanya ada di `dkss_dev`, dan endpoint BE belum ada.

Koneksi untuk worker-be (di server): `PGHOST=127.0.0.1 PGPORT=55433 PGDATABASE=kayu_obia_dev PGUSER=kayu PGPASSFILE=~/tugas-kayu-obia-uji/.pgpass_dev`.

**Membersihkan DB pengembangan** (hanya milik tugas ini): `docker rm -f kayu-obia-dev-db && docker volume rm kayu_obia_dev_pg`.

**Untuk rilis** (layer tampil di Webgis produksi), tabel tetap harus dimuat ke `dkss_dev`. Jalankan `jalankan.sh` dengan kredensial `dkss_dev` dari pemegang akses; skripnya sama. Setelah endpoint BE live, jalankan katalog `05_…`.

## Catatan
- `luas_m2` berasal dari hitungan piksel 10 m, sehingga berupa kelipatan 100 m². Selisih kecil terhadap luas geodesik itu wajar.
- Data ini **uji, belum diverifikasi**. Komentar tabel dan deskripsi katalog menyebutkannya. Tabel ini tidak masuk rekap dan tidak mengubah `RawanVersiData`.
- Untuk jalan OBIA berikutnya: regenerasi `02_muat.sql`, lalu ubah `JALAN` di `buat_sql_muat.py`, dan putuskan apakah ditambahkan atau diganti. Swap ulang menyimpan tabel lama sebagai `*_PRA_<waktu>`. Menghapusnya butuh izin.
