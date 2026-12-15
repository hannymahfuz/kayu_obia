# Prototipe dNBR Landsat per adegan/ubin vs per sel (produksi), 11 Des 2026

Ini uji di server GPU (`~/dss/adegan`), bukan implementasi produksi. Repo, DB, container, dan rilis produksi tidak disentuh, dan tidak ada commit. Proses dibatasi 8 core (`taskset -c 0-7`, `nice -n 10`), RAM puncak 5,2 GB, disk 330 MB.

Label angka: **T** = TERUKUR, **E** = ESTIMASI, **P** = PROYEKSI.

## 1. Metode dan pilihan

| Item | Pilihan |
|---|---|
| Adegan | Landsat WRS-2 path/row **118/062** (Kalteng: Palangka Raya, Pulang Pisau, Kapuas; lon 113,0-115,0, lat -3,9 s/d -1,9). Jejak = irisan geometri L8/L9 di kedua jendela. |
| Periode | **1-30 Sept 2023** (kebakaran gambut nyata). Pra = 3 Jul-31 Agu 2023 (`hari_sebelum` 60). |
| Titik hotspot | VIIRS S-NPP FIRMS (CSV publik negara Indonesia 2023), confidence `n`/`h` (= Medium/High), 2 Agu-30 Sep 2023 (`hotspot_hari_sebelum` 30): **8.650 titik, 381 sel ber-hotspot** dari **1.165 sel** yang titik tengahnya ada di jejak adegan (termasuk sel laut). |
| Konfig | Sama dengan `bench_dnbr.py` (Konfig default + migrasi hotspot), `periode_mulai` 2023-09-01. WorldCover dari salinan lokal (`DNBR_WORLDCOVER_DIR`, seperti volume produksi). Pengaturan GDAL dari `app/dnbr.py` (cache /vsicurl/ 512 MB per proses). |
| Baseline per sel | `hitung_sel_landsat` produksi, satu sel demi satu, satu proses. **A** = ubin 8×8 sel (gx 2288-2295, gy -56..-49; 51 sel ber-hotspot dan 13 tanpa) dalam urutan produksi (gy, gx), jadi cache COG antar-sel tetangga ikut terpakai. **B** = 40 sel ber-hotspot acak (seed 1) yang tersebar di adegan. |
| Prototipe per ubin | (1) Dua pencarian STAC untuk seluruh adegan, lalu pilihan scene per sel dihitung dengan `pilih_landsat` produksi tanpa I/O. (2) Ubin 8×8 sel (±2.230×2.230 piksel 20 m) di UTM zona sel, sejajar dengan grid `grid_sel`. Tiap scene yang dipilih sel mana pun dibaca **sekali per ubin** (nir08, swir22, qa_pixel; WarpedVRT nearest seperti `_baca_band`), 4 scene × 3 pita = 12 koneksi. Lalu NBR dan masker QA persis seperti `nbr_landsat`. (3) `komposit` median/min dan `tanggal_terendah` dihitung per ubin, satu kali per kombinasi scene. (4) Potong per sel, lalu `masker_dalam_sel`, `masker_buffer`, `baca_tutupan`, `rangkum_lengkap`, dan `bidang_per_tanggal` produksi. |
| Volume baca | Statistik jaringan GDAL (`CPL_VSIL_NETWORK_STATS_ENABLED`, byte GET ke berkas Landsat), per proses. |

Catatan struktur: pilihan scene produksi berlaku per path/row dengan tutupan awan seluruh scene. Sel di daerah tumpang-tindih (117/118/119, 061/062/063) memakai 8-12 scene pra dan 8-12 scene pasca. Karena itu satu ubin membaca 8-35 scene (rata-rata 19) dan punya 1-11 kombinasi scene. Komposit per ubin dihitung per kombinasi, sehingga hasilnya sama dengan aturan per sel.

## 2. Waktu per tahap (detik)

| Tahap | Per sel A (64 sel, 1 ubin) | Per ubin A (ubin yang sama) | Per sel B (40 sel tersebar) | Per ubin, seluruh adegan (1.165 sel, 27 ubin) |
|---|---|---|---|---|
| Katalog STAC | 1,66 | 4,20 (seluruh adegan) | 8,68 | 4,03 |
| Baca citra (jumlah thread) | 1.834,4 (termasuk NBR) | 246,1 | 1.762,9 (termasuk NBR) | 4.496,7 |
| NBR (jumlah thread) | (di atas) | 0,94 | (di atas) | 13,7 |
| Baca + NBR, dinding | ±605 (E) | 67,7 | ±535 (E) | 1.220,3 |
| Komposit median/min (+tanggal untuk per ubin) | 0,70 | 1,18 | 0,58 | 34,9 |
| WorldCover | 0,20 | (di baris bawah) | 13,9 (termasuk unduh petak pertama) | (di baris bawah) |
| Rangkum + poligon per tanggal | 1,59 | 7,56 (masker+WorldCover+rangkum+poligon, 51 sel) | 0,70 | 11,2 (381 sel ber-hotspot) |
| **Total dinding** | **613,9 (9,59/sel; median 9,0; 3,8-17,1)** | **80,7** | **559,6 (13,99/sel; median 14,4; 7,4-33,8)** | **1.270,8 (21,2 menit; 1,09/sel)** |
| RAM puncak | 0,5 GB | 1,9 GB | 0,6 GB | 5,2 GB |

Semua angka di tabel ini T, kecuali yang ditandai E. Per sel B lebih mahal dari A karena rata-rata membaca 13,3 scene/sel (A: 10,1). Banyak sel B berada di daerah tumpang-tindih path/row, dan tidak ada cache dari sel tetangga.

## 3. Jumlah baca dan volume

| Ukuran | Per sel A | Per ubin A | Rasio | Per sel B | Per ubin seluruh adegan |
|---|---|---|---|---|---|
| Pembacaan scene | 646 | 26 | 24,8× | 533 | 517 (61 scene unik) |
| Permintaan HTTP GET | 1.843 | 156 | 11,8× | 1.749 | 1.797 |
| Volume Landsat | 356 MiB (5,57 MiB/sel) | 107 MiB (1,67 MiB/sel) | 3,3× | 331 MiB (8,27 MiB/sel) | 2.440 MiB (2,09 MiB/sel) |
| Laju unduh efektif | ±0,6 MiB/dtk | ±1,6 MiB/dtk | | ±0,6 MiB/dtk | ±2,0 MiB/dtk |

Semua angka T. Volume per sel lebih kecil dari "jumlah scene × ukuran ubin" karena cache /vsicurl/ 512 MB per proses (sel tetangga berbagi blok COG). Meski begitu, volume tetap 3,3× lebih besar, dan jumlah permintaan kecil (latensi) tetap jauh lebih banyak.

## 4. Perbandingan untuk adegan 118/062

| Skenario | Per sel | Per ubin | Percepatan | Label |
|---|---|---|---|---|
| Ubin A (64 sel) | 613,9 dtk | 80,7 dtk | 7,6× | T |
| Seluruh adegan, semua 1.165 sel | 11.170-16.300 dtk (3,1-4,5 jam) | 1.271 dtk (21 menit) | 8,8-12,8× | per sel P (laju A/B × 1.165), per ubin T |
| Hanya 381 sel ber-hotspot (mode produksi sekarang) | 3.650-5.330 dtk (1,0-1,5 jam) | ≤1.271 dtk | ≥2,9-4,2× | P / T |
| Volume, semua 1.165 sel | 6,3-9,4 GiB | 2,4 GiB | 2,6-3,9× | P / T |

## 5. Validasi (sel sampel; `banding.py`)

| Ukuran | A: 51 sel ber-hotspot, zona UTM 50 | B: 40 sel tersebar (18 di zona 49) |
|---|---|---|
| Scene pra/pasca terpilih sama | 51/51 dan 51/51 | 40/40 dan 40/40 |
| Array komposit pra, pasca, dan dNBR identik | 51/51; 0 dari 3.966.510 piksel beda | 21/40; dNBR beda di 32.977 dari 3.115.855 piksel (1,06%) |
| Luas teramati (per sel / per ubin) | 100.250,00 / 100.250,00 ha | 54.824,60 / 54.823,72 ha |
| Luas terbakar (sedang-rendah + sedang-tinggi + tinggi) | 20.444,04 / 20.444,04 ha | 5.004,76 / 5.006,16 ha (+1,40 ha; +0,03%) |
| Kemungkinan terbakar | 30.463,76 / 30.463,76 ha | 21.982,36 / 21.980,48 ha |
| Terbakar tanpa hotspot | 719,24 / 719,24 ha | 914,28 / 914,28 ha |
| Semua luas identik per sel | 51/51 | 22/40 |
| Poligon WKT identik | 51/51 | 31/40 (beda simetris total 13,2 ha) |
| Tanggal citra per poligon sama | 51/51 | 40/40 |

Semua angka T. Untuk seluruh adegan, cara per ubin menghitung 64.252 ha terbakar dan 563.131 ha teramati di 381 sel ber-hotspot, tanpa galat (T; ini keluaran metode, bukan validasi lapangan).

**Penyebab perbedaan di B:** semua sel zona 49, ditambah satu sel zona 50 yang memakai scene 118/063 (berkas asli EPSG:32649). Pada sel-sel ini citra harus diproyeksikan ulang antarzona UTM. WarpedVRT memakai transformasi pendekatan dengan toleransi bawaan 0,125 piksel, dan interpolasinya bergantung pada jendela keluaran (sel ±280×280 vs ubin ±2.230×2.230). Akibatnya ±1% piksel nearest-neighbour mengambil piksel 30 m tetangga. `uji_toleransi.py` mengujinya: dengan toleransi bawaan, sel vs ubin beda di 1.080 dan 1.015 dari ±77.800 piksel. Dengan toleransi 1e-4, bedanya 0 (T). Bila zona citra sama dengan zona sel, hasil identik bit-demi-bit. Jadi perbedaan ini bukan kesalahan cara per ubin. Hasil produksi sendiri bergantung pada jendela baca. Bila hasil harus identik, set `tolerance` WarpedVRT kecil (mis. 1e-4) di kedua cara. Pemilihan scene tidak berbeda di 91 sel sampel, karena cara per ubin memakai aturan `pilih_landsat` per sel yang sama.

## 6. Proyeksi se-Indonesia (1 periode bulanan, 1 proses 8 core, 12 koneksi)

Dasar: ±61.500 sel daratan (E) dan ±210 path/row (E).

| Cara | Dasar | Waktu | Volume | Label |
|---|---|---|---|---|
| Per sel, sekarang (uji 2026: 9,1 dtk/sel) | laju bagian 8.5 matriks | ±155 jam (6,5 hari) | - | P |
| Per sel, laju A (berurutan, cache tetangga) | 9,59 dtk/sel, 5,57 MiB/sel | ±164 jam (6,8 hari) | ±335 GiB | P |
| Per sel, laju B (tersebar/tumpang-tindih) | 13,99 dtk/sel, 8,27 MiB/sel | ±239 jam (10,0 hari) | ±497 GiB | P |
| **Per ubin** | 0,71 dtk/sel (rata-rata ubin penuh 64 sel) s/d 1,09 dtk/sel (seluruh adegan termasuk ubin pesisir/parsial); 1,67-2,09 MiB/sel | **±12-19 jam** | **±100-126 GiB** | P |
| Per ubin, dihitung per path/row (210 × 1.271 dtk) | batas atas; tumpang-tindih path/row dan laut terhitung ganda | ±74 jam | ±500 GiB | P (pesimistis) |

Percepatan restrukturisasi ±9-13× (P). Dengan cara per ubin, dNBR menyeluruh se-Indonesia masuk ke satu malam sampai satu hari dengan satu worker. Waktu baca tetap ±96% (1.220 dari 1.271 dtk, T), dan laju unduh per ubin hanya ±2 MiB/dtk dengan rata-rata ±3,7 scene dibaca serentak. Jadi menambah proses paralel (batas ≤16 koneksi Planetary Computer) kemungkinan masih mempercepat, tetapi ini belum diukur.

## 7. Peran GPU setelah restrukturisasi

| Ukuran (stack ubin A terbesar: 4 pra + 4 pasca × 2.215×1.950 piksel, 132 MiB) | CPU numpy (`dnbr.komposit` produksi) | GPU L40S torch (blok 256 baris, termasuk transfer) | Label |
|---|---|---|---|
| Median + min | 827 ms | 31 ms (26,6×), VRAM puncak 63 MiB | T |
| Beda hasil | - | 0 piksel (median memakai rumus numpy rata-rata dua nilai tengah; bukan `torch.nanmedian`) | T |
| Komposit seluruh adegan | 34,9 dtk (2,7% dari 1.271 dtk; termasuk `tanggal_terendah`) | ±1,3 dtk | CPU T, GPU P |
| Total adegan | 1.271 dtk | ±1.237 dtk (±1,03×) | P |
| Se-Indonesia | ±12-19 jam | hemat ±0,3-0,5 jam | P |

Restrukturisasi membuat komposit layak di GPU (stack besar, 27× lebih cepat, VRAM <100 MB), tetapi dampak totalnya tetap kecil (±3%) karena baca jaringan masih dominan. GPU baru relevan bila citra di-cache lokal (baca disk) atau bila banyak periode/indeks dihitung dari stack yang sama. Saat uji GPU, `nvidia-smi` menunjukkan VRAM 0 MiB terpakai (pelatihan ffg tidak sedang berjalan). Uji tetap dibatasi <100 MiB.

## 8. Keterbatasan

1. Satu adegan, satu periode, satu kali jalan per cara. Laju jaringan Planetary Computer berubah-ubah, dan proses per sel serta per ubin dijalankan berurutan (07:14-07:55 UTC), bukan bersamaan.
2. Titik hotspot dari VIIRS S-NPP FIRMS, bukan tabel `hotspot_raw` produksi (sumber dan zona waktu tanggal bisa berbeda). Benih tetangga (`sel.benih`) tidak dipakai di kedua cara.
3. Prototipe tidak menulis ke DB, tidak menjalankan `_tidak_berubah` (lewati sel yang sama), dan tidak memperhitungkan run harian inkremental. Pada run harian, hanya sel yang terkena citra baru yang dihitung ulang; per ubin juga bisa inkremental per scene baru.
4. Jumlah sel daratan (61.500), jumlah path/row (210), dan jumlah ubin Indonesia adalah estimasi. Proyeksi per ubin memakai laju per sel dari adegan ini, yang padat tumpang-tindih path/row (8-35 scene per ubin). Adegan pulau lain bisa lebih ringan atau lebih berat.
5. RAM per ubin ±2 GB per proses (puncak 5,2 GB pada ubin dengan 35 scene). Ubin lebih besar mengurangi baca berulang di tepi ubin tetapi menambah memori.
6. Beda nearest-neighbour antarzona UTM (bagian 5) belum diperbaiki. Kedua cara perlu `tolerance` yang sama kecil bila hasil harus identik.

## 9. Berkas di server GPU (`~/dss/adegan/`)

`umum.py` (konfig, sel, jejak, statistik jaringan), `sampel.py`, `per_sel.py` (baseline produksi), `per_adegan.py` (prototipe), `banding.py` (validasi), `gpu_komposit.py`, `uji_toleransi.py`, `jalan.sh`. Hasil: `per_sel_A.json`, `per_sel_B.json`, `per_adegan.json`, `per_adegan_286x-7.json`, `banding.json`, `gpu_komposit.json`, `log_*.log`, `hasil_sel/`, `hasil_adegan/` (npz sel sampel), `stack_ubinA_*.npy` (132 MiB, boleh dihapus).
