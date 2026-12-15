# Prototipe cache masker per zona UTM untuk STEP 4 devegetasi Landsat (11 Des 2026)

Uji di salinan pada server GPU (172.16.3.161, folder `~/dss/uji-cache-masker/`). Tidak ada perubahan repo, DB, container, atau rilis produksi, dan tidak ada commit. GPU tidak dipakai; semua perhitungan berjalan di CPU (`taskset -c 0-7`, `nice -n 10`).

**Label angka:** TERUKUR (diukur di uji ini), ESTIMASI (perkiraan), PROYEKSI (hitungan dari angka terukur, belum diuji).

## 1. Metode

1. **Data masker.** `hutan.shp` (985,9 MB, 1 fitur) dan `apl_danau_air.shp` (254,9 MB, 1 fitur), lengkap dengan .dbf/.shx/.prj/.cpg/.sbn/.sbx, berasal dari `~/apps/klhk-dkss-classification/{hutan,apl_danau_air}` di jagarimba. Folder itu di-bind ke `/app/hutan` dan `/app/apl_danau_air` di container `dkss-classification`. Berkas disalin dengan rsync jagarimba → server GPU lewat LAN, `nice -n 10`, `--bwlimit`.
2. **Lingkungan.** venv baru `~/dss/uji-cache-masker/venv` (Python 3.12) dengan versi pustaka yang sama dengan container produksi:
   - rasterio 1.4.4 (GDAL 3.10.3)
   - geopandas 1.1.4, pyogrio 0.13.0
   - shapely 2.1.2, pyproj 3.7.1, numpy 2.2.6

   Satu-satunya perbedaan: container memakai Python 3.10.
3. **Baseline.** Baseline memakai salinan persis `pipeline.rasterize_mask` produksi (baris 84-102): `read_file` → `to_crs(crs adegan)` → `rasterize(value 1, fill 0, dtype uint8, all_touched=False bawaan)` → `astype(bool)`.
4. **Grid Landsat zona 50** (TERUKUR, metadata STAC Planetary Computer, Juni-Juli 2024):
   - Semua adegan di area Indonesia memakai EPSG:326xx (zona utara), juga yang di selatan khatulistiwa. Contoh: 116/066 Lombok/Sumbawa, y0 = −843.885.
   - Ada 52 path/row dengan EPSG:32650. Semuanya punya `x0 mod 30 = 15` dan `y0 mod 30 = 15`.
   - Grid satu path/row bisa bergeser antar tanggal. Contoh 118/062: x0 56.985 (5 Nov 2023) dan 53.085 (2 Jul 2024), beda 130 kolom; ukuran 7731×7581 dan 7731×7591.
5. **Master zona 50.**
   - Luas: gabungan bbox 179 item zona 50 (baris WRS ≥ 057, Kalimantan, Sulawesi barat, Bali-Nusa Tenggara Barat, Jawa Timur bagian timur), ditambah margin 15 km, lalu disejajarkan ke kisi 30 m dengan offset 15 m.
   - Transform: x0 = 38.085, y0 (atas) = 610.815. Ukuran 62.071 × 30.481 px = 1,89 miliar px.
   - Disimpan sebagai GeoTIFF uint8 NBITS=1, DEFLATE, ubin 512.
   - Dibangun dengan dua cara:
     - (A) "setia": persis logika produksi, satu panggilan `rasterize` untuk seluruh master.
     - (B) "ubin": geometri dibaca dan di-`to_crs` sekali. Lalu per ubin 8192 px geometri dipotong dengan `shapely.clip_by_rect` (ubin + margin 3 km) dan dirasterisasi pada transform ubin. Dikerjakan 4 proses paralel.
6. **Adegan uji.** Ada 6 grid dari 5 path/row. Grid 118/062 diambil dari berkas SR_B3 lokal; grid lain dari header QA_PIXEL lewat `/vsicurl` (hanya header). Untuk semua grid, header sama dengan `proj:transform`/`proj:shape` STAC (TERUKUR).
7. **Pembandingan.** Untuk setiap adegan dan setiap lapisan:
   - (a) baseline;
   - (b) baca jendela master dengan offset bilangan bulat, `(x0_adegan − x0_master)/30`. Skrip memeriksa bahwa offset benar-benar bulat.

   Hasil (a) dan (b) dibandingkan piksel demi piksel. Proses hutan dan APL berjalan paralel (2 proses).

## 2. Tabel per adegan (TERUKUR, server GPU)

| Path/row | Adegan (tanggal) | Wilayah | Grid (baris × kolom), x0 / y0 | Offset di master (kolom, baris) | Baseline hutan | Baseline APL | Potong master hutan / APL | Piksel 1 hutan / APL | Piksel beda |
|---|---|---|---|---|---|---|---|---|---|
| 118/062 | LC09 20231105 (adegan produksi) | Kalteng/Kalsel | 7731×7581, 56.985 / −204.585 | 630, 27.180 | 93,4 dtk | 71,2 dtk | 0,065 / 0,104 dtk | 13.737.685 / 19.512.079 | **0 / 0** |
| 118/062 | LC09 20240702 (grid lain) | Kalteng/Kalsel | 7731×7591, 53.085 / −204.585 | 500, 27.180 | 93,4 dtk | 78,6 dtk | 0,065 / 0,099 dtk | 13.641.954 / 19.368.572 | **0 / 0** |
| 116/059 | LC09 20240704 | Kaltim | 7731×7591, 498.585 / 275.415 | 15.350, 11.180 | 70,0 dtk | 89,4 dtk | 0,066 / 0,067 dtk | 18.551.959 / 13.983.361 | **0 / 0** |
| 118/058 | LC09 20240702 | Kaltara/perbatasan Sabah | 7741×7601, 189.885 / 435.615 | 5.060, 5.840 | 70,2 dtk | 79,7 dtk | 0,059 / 0,103 dtk | 28.248.155 / 2.509.103 | **0 / 0** |
| 116/066 | LC09 20240704 | Lombok/Sumbawa | 7721×7601, 259.185 / −843.885 | 7.370, 48.490 | 75,7 dtk | 56,1 dtk | 0,062 / 0,056 dtk | 1.851.234 / 8.022.516 | **0 / 0** |
| 114/064 | LC08 20240628 | Sulawesi Selatan/Selayar | 7771×7631, 671.685 / −524.085 | 21.120, 37.830 | 81,8 dtk | 65,9 dtk | 0,071 / 0,117 dtk | 1.787.629 / 8.668.796 | **0 / 0** |

Catatan:

- Jumlah piksel adegan 118/062 20231105 (hutan 13.737.685, APL 19.512.079) sama persis dengan angka produksi di jagarimba (MATRIKS bagian 2). Ini memastikan baseline di server GPU setara dengan produksi.
- RAM puncak baseline: 6,9-7,1 GB (hutan) dan 3,2 GB (APL) per proses (TERUKUR).
- Waktu baseline di server GPU (56-93 dtk) lebih cepat daripada jagarimba (151,3 / 107,6 dtk), karena CPU-nya berbeda.

## 3. Tabel master zona 50 (TERUKUR)

| Varian | Lapisan | Waktu bangun (baca / to_crs / rasterisasi / tulis) | Ukuran di disk | RAM puncak | Piksel 1 | Beda vs master setia |
|---|---|---|---|---|---|---|
| A setia (1 proses) | hutan | 212,2 dtk (11,6 / 4,9 / 193,8 / 1,8) | 5,2 MiB | 10,4 GB | 297.321.665 | - |
| A setia (1 proses) | APL | 273,6 dtk (13,3 / 2,4 / 256,0 / 1,9) | 2,6 MiB | 6,7 GB | 207.273.854 | - |
| B ubin 8192 px, 4 proses | hutan | 30,8 dtk (baca+to_crs 17,5; rasterisasi+tulis 13,3) | 5,2 MiB | induk 4,5 GB, anak maks 1,8 GB | 297.321.665 | **0** |
| B ubin 8192 px, 4 proses | APL | 25,7 dtk (16,5; 9,2) | 2,6 MiB | induk 2,5 GB, anak maks 1,0 GB | 207.273.854 | **0** |

- Master 1,89 miliar piksel ternyata sangat kecil setelah dikompresi: NBITS=1 + DEFLATE, total 7,8 MiB untuk dua lapisan. Karena itu tidak perlu memecah berkas menjadi ubin terpisah; satu GeoTIFF berubin internal 512 px sudah cukup.
- Varian B 7-10× lebih cepat dan hasilnya identik dengan A.
- Penyebab dugaan (ESTIMASI): waktu rasterisasi GDAL kira-kira sebanding dengan (jumlah baris raster × jumlah tepi poligon). Kedua shapefile adalah satu multipoligon se-Indonesia, jadi setiap baris memindai semua tepi. Pemotongan per ubin mengurangi jumlah tepi.

## 4. Kesimpulan

1. **Master per zona aman, hasilnya identik** (TERUKUR). Uji mencakup 12 perbandingan (6 grid × 2 lapisan), termasuk dua grid berbeda pada path/row yang sama dan dua adegan di luar Kalimantan (Lombok/Sumbawa, Sulawesi Selatan). Semuanya 0 piksel beda. Syarat: semua adegan zona 50 berada di kisi yang sama (sel 30 m, x0 dan y0 ≡ 15 mod 30), sehingga offsetnya selalu bilangan bulat. Syarat ini terverifikasi untuk 52 path/row zona 50.
2. **STEP 4 per adegan.**
   - TERUKUR: memotong jendela master butuh 0,06-0,12 dtk per lapisan, jadi ±0,13-0,2 dtk untuk dua lapisan. Baseline di server GPU 126-174 dtk.
   - PROYEKSI: di jagarimba STEP 4 turun dari 258,9 dtk ke ±0,2 dtk. Total pipeline turun dari 273,2 ke ±14,5 dtk per adegan, ±19×. Angka ini sesuai dengan proyeksi "cache mask STEP 4" di MATRIKS, tetapi sekarang berlaku untuk **semua adegan dan tanggal di zona tersebut**, bukan hanya grid yang sama.
3. **Biaya master** (PROYEKSI): Indonesia memakai 9 zona (EPSG 32646-32654, TERUKUR dari STAC). Dengan varian B, ±0,5-1 menit per lapisan per zona, jadi ±10-20 menit sekali bangun untuk seluruh Indonesia. Penyimpanan ±8 MiB per zona, ±70 MiB total. Master hanya perlu dibangun ulang bila shapefile berubah.
4. **Temuan sampingan** (ESTIMASI, belum diuji langsung): pemotongan geometri dengan `clip_by_rect` sebelum rasterisasi juga bisa mempercepat rasterisasi langsung per adegan, karena ubin 8192 px selesai dalam detik. Varian B menunjukkan hasilnya identik pada skala ubin. Ini bisa menjadi cadangan bila adegan jatuh di luar master.

## 5. Keterbatasan

1. Hanya zona 50 dan 6 grid yang diuji. Zona lain belum diuji (PROYEKSI). Margin master 15 km dari bbox adegan Jun-Jul 2024; grid tanggal lain bisa bergeser beberapa km. Implementasi produksi wajib memeriksa bahwa jendela adegan berada di dalam master. Bila keluar, isi 0 (`boundless`) hanya benar kalau di luar master tidak ada geometri; lebih aman fallback ke rasterisasi langsung.
2. Uji berjalan di venv Python 3.12 server GPU, bukan di container produksi (Python 3.10). Versi rasterio, GDAL, geopandas, shapely, dan pyproj sama. Kesetaraan dengan produksi didukung oleh jumlah piksel 118/062 yang sama persis.
3. Waktu baseline diukur di server GPU dengan 2 proses paralel. Waktu jagarimba tetap memakai angka MATRIKS (TERUKUR sebelumnya).
4. Master harus dikaitkan dengan versi shapefile, misalnya md5 `.shp`: hutan `4623ff0d…`, APL `aa054a63…`. Bila shapefile berubah, master dibangun ulang.
5. Rasterisasi GPU (cuSpatial) tidak diuji. Sebabnya, varian ubin di CPU sudah ±30 dtk per zona, sehingga GPU tidak memberi manfaat berarti.
6. Saat uji (07:12-07:22 UTC), proses `ffg sp2c train` sudah tidak terlihat berjalan; uji ini tidak menghentikannya. RAM uji maksimal ±10,4 GB per proses, ±14 GB saat dua proses berjalan bersamaan. Disk server GPU hanya tersisa ±15 GB (94% terpakai); folder uji memakai 1,6 GB, sebagian besar salinan shapefile dan venv. Pembaruan 11 Des sore: folder uji sudah dipindah ke disk data `/data` (1 TB), dan disk sistem kini kosong 38 GB.

## 6. Berkas di server GPU (`~/dss/uji-cache-masker/`)

| Berkas | Isi |
|---|---|
| `scenes.py` | Daftar path/row dan EPSG dari STAC |
| `pick.py` | Grid adegan uji dan grid master (`scenes_test.json`, `master_grid.json`) |
| `build_master.py` | Varian A |
| `build_master_tiles.py` | Varian B, termasuk pembandingan dengan A |
| `compare.py` | Baseline vs potong master |
| `run_master.sh`, `run_compare.sh` | Skrip jalan |
| `master.log`, `compare.log`, `out/*.json(l)`, `out/time_master_*.txt` | Log |
| `out/master_z50_{hutan,apl_danau_air}.tif` | Master |
