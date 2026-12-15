# Matriks uji pipeline Landsat: CPU jagarimba vs server GPU (10 Des 2026)

Laporan uji fungsional server GPU sebagai lingkungan uji, 10-11 Desember 2026, atas permintaan Kementerian Kehutanan. Tujuan: membandingkan waktu penyelesaian pekerjaan di CPU jagarimba dan di server GPU.

**Sumber angka:**

- Bagian 1-4 (pipeline devegetasi Landsat per tahap, cache mask STEP 4, proyeksi): diukur sesi uji Landsat (t11) di jagarimba dan disusun worker-data; STEP 8 diukur sesi uji GPU.
- Bagian 5-8 (uji paralel serentak, dNBR hotspot, Ollama, pelatihan 1 km forecast_fire, matriks gabungan): diukur langsung oleh sesi uji GPU di kedua server.

Semua pengujian memakai salinan kode dan data di server GPU atau berjalan dengan prioritas rendah di jagarimba. Tidak ada perubahan kode, DB, atau rilis produksi. Perubahan operasional atas persetujuan Kementerian Kehutanan: di jagarimba, pembaruan Ollama 0.4.7 ke 0.40.21, pemasangan model qwen3:32b untuk uji perbandingan, dan kebijakan restart container hotspot; di server GPU, pendaftaran kunci SSH jagarimba. Laporan ini tidak memuat kredensial.

**Mesin:** jagarimba (VM KVM, Xeon Silver 4309Y, 24 core, RAM 251 GB, kode produksi) dan server GPU 172.16.3.161 (Xeon 6737P, 32 core, RAM 121 GB, NVIDIA L40S 46 GB).

**Adegan Landsat uji (bagian 1-5):** `LC09_L2SP_118062_20231105_02_T1`, 7731 × 7581 = 58,6 juta piksel, EPSG:32650.

**Label angka:** TERUKUR (diukur sesi uji), ESTIMASI (perkiraan dari ukuran lain), PROYEKSI (hitungan dari angka terukur, belum diuji), BELUM TERUKUR (kosong, ada alasan).

## 1. Matriks per tahap

| Tahap | jagarimba CPU (kode produksi) | server GPU numpy 1 thread | server GPU (torch) | Hasil identik per piksel? | Catatan |
|---|---|---|---|---|---|
| Unduh 6 pita (409 MiB, 24 koneksi) | 366 dtk (TERUKUR) | 416,1 dtk (TERUKUR) | - | - | Server GPU, satu koneksi ±72 KiB/s: ±5.800 dtk (ESTIMASI). Unduh produksi belum diverifikasi. |
| STEP 2 baca raster | 2,9 dtk (TERUKUR) | 1,5 dtk (TERUKUR) | - | - | |
| STEP 3 scene mask | 0,5 dtk (TERUKUR) | - | - | - | |
| STEP 4 rasterisasi `hutan.shp` + `apl_danau_air.shp` | 258,9 dtk = 94,8% total (TERUKUR) | - | - | - | Hutan 151,3 dtk, APL 107,6 dtk (TERUKUR). Tidak dipindah ke GPU (GEOS/GDAL, CPU). |
| STEP 5 gabung mask | 0,1 dtk (TERUKUR) | - | - | - | |
| STEP 6 indeks + STEP 7 awan (buffer 4 px) + STEP 9 klasifikasi | 1,1 + 1,2 + 0,8 = 3,1 dtk (TERUKUR) | 2,10 dtk (TERUKUR; air = 0) | 0,33 dtk dengan transfer (6,4×); 0,043 dtk hanya komputasi (49×) (TERUKUR) | Ya, 0 piksel beda (TERUKUR) | Awan 7.494.254; vegetasi 17.589.738; terbuka 1.647.900; lainnya 14.060.088 piksel. |
| STEP 8 deteksi air (reproject watermask JRC 30 m, nearest, lalu `(air==1)&valid`) | 1,1 dtk (TERUKUR); reproject saja 1,2-1,6 dtk di container (3x) | 13,1 ms (TERUKUR, hanya logika `(air==1)&valid`) | 0,42 ms komputasi; 9,0 ms dengan transfer (TERUKUR) | ya, identik (6.303.100 piksel) | Reproject GDAL tetap CPU (±1,2 dtk), GPU hanya mempercepat logika (ms). valid = scene mask B3>0, bukan hasil STEP 4. Diukur sesi uji GPU 2026-12-10. |
| STEP 10 raster ke poligon | 3,9 dtk (TERUKUR) | - | - | - | Vektor, CPU. |
| STEP 11 optimasi | 1,4 dtk (TERUKUR) | - | - | - | Vektor, CPU. |
| STEP 12 dissolve | 1,2 dtk (TERUKUR) | - | - | - | Vektor, CPU, tidak bisa di GPU. |
| STEP 13–14 | ≈ 0 (TERUKUR) | - | - | - | |
| **TOTAL tanpa unduh** | **273,2 dtk** (TERUKUR) | - | - | - | Puncak memori 8.062 MiB per adegan (TERUKUR). Tahap raster dan vektor selain STEP 4 total ±14 dtk. |

## 2. Uji cache mask STEP 4

| Varian | Waktu | Hasil | Label |
|---|---|---|---|
| Baseline (hutan) | 151,3 dtk | - | TERUKUR |
| bbox-filter | 171,3 dtk (0,9×, lebih lambat) | `hutan.shp` hanya 1 fitur, jadi filter tidak berguna | TERUKUR |
| Cache mask dimuat | 0,04 dtk, 0,3 MiB | Identik | TERUKUR |
| Hutan: cache (13.737.685 piksel) | 0,04 dtk, 0,3 MiB | Identik | TERUKUR |
| APL: baseline | 107,6 dtk | - | TERUKUR |
| APL: bbox-filter | 137,9 dtk (0,8×, lebih lambat) | `apl_danau_air.shp` hanya 1 fitur | TERUKUR |
| APL: cache dimuat (19.512.079 piksel) | 0,03 dtk, 0,2 MiB | Identik | TERUKUR |

Sumber: update t11 10 Des 2026 (log di jagarimba akan dihapus, jadi angka ini jadi rujukan). Hutan 151,3 + APL 107,6 = 258,9 dtk, cocok dengan STEP 4. Dengan kedua cache dimuat, STEP 4 menjadi sekitar 0,07 dtk.

## 3. Amdahl dan proyeksi

Hitungan penyusun dari angka terukur. Semuanya PROYEKSI, kecuali masukannya.

| Skenario | Per adegan | Percepatan | Per ±250 adegan/minggu | Label |
|---|---|---|---|---|
| Sekarang (CPU) | 273,2 dtk | 1× | ±19 jam | PROYEKSI dari TERUKUR |
| GPU saja (STEP 6+7+9: 3,1 jadi 0,33 dtk) | ≈ 270,4 dtk | ≈ 1,01× | ≈ 18,8 jam | PROYEKSI |
| Seluruh tahap raster dianggap nol (≈ 7,7 dtk) | ≈ 265,5 dtk | maks ≈ 1,03× | - | PROYEKSI (batas atas) |
| Cache mask STEP 4 saja | ≈ 14,3 dtk | ≈ 19× | ±1 jam | PROYEKSI |
| Cache mask + GPU | ±8 dtk menurut t11 | ≈ 34× | ±0,6 jam | PROYEKSI |

Catatan hitung ulang: dengan cache STEP 4 (258,9 jadi 0,04 dtk) dan GPU hanya STEP 6+7+9 (hemat 2,77 dtk), saya mendapat ≈ 11,6 dtk, bukan ±8. Dengan STEP 2 versi GPU (hemat 1,4 dtk lagi) ≈ 10,2 dtk. Angka ±8 dtk dari t11 perlu dicek asumsinya. Kesimpulan tidak berubah: sekitar 1 jam per minggu.

Kesimpulan: pembatas utama adalah STEP 4 (GEOS/GDAL), bukan komputasi raster. GPU saja tidak berarti (≈ 1,01×). Keuntungan nyata berasal dari cache mask STEP 4.

## 4. Status uji STEP 8

Selesai (diukur sesi uji GPU, bukan worker). Reproject watermask JRC ke grid adegan: 1,56/1,17/1,19 dtk di container dkss-classification (`nice 19`). Logika `(air==1)&valid` numpy 13,1 ms vs GPU 0,42 ms (9,0 ms dengan transfer), hasil identik. Kesimpulan: GPU tidak mempercepat STEP 8 secara berarti; yang dominan adalah reproject GDAL di CPU.
1. Di container `dkss-classification` (`nice -n 19`): reproject watermask ke grid adegan (grid dari header `QA_PIXEL.TIF`), ukur waktu, simpan npz packbits di `/tmp/uji8` (<5 MiB).
2. Salin hanya file kecil itu ke server GPU. Ukur `(air==1)&valid` numpy vs torch, cek identik.
3. Hapus `/tmp/uji8` di container dan jagarimba. Jangan sentuh `/tmp/uji4` dan `/tmp/mask_test.*`.
4. Jangan jalankan 18:30–21:00 WIB.

## 5. Keterbatasan

1. Hanya satu adegan.
2. CPU kedua mesin berbeda (Xeon 6737P vs Silver 4309Y), jadi perbandingan numpy server GPU vs jagarimba tidak sebanding murni.
3. `valid_mask` pada uji GPU adalah scene mask, bukan hasil STEP 4. Hasil klasifikasi memakai air = 0.
4. Unduh produksi belum diverifikasi. Angka 5.800 dtk satu koneksi hanya estimasi.
5. Cache mask butuh grid yang sama per path/row. Belum diuji multi-tanggal.
7. Proyeksi mingguan memakai asumsi ±250 adegan yang sama bebannya dengan adegan uji.

## 5. Uji paralel serentak jagarimba vs server GPU (2026-12-10, mulai bersama 13:44:22 UTC / 20:44:22 WIB)

Skrip dan data sama (STEP 6+7+9: indeks, awan + buffer 4 px, klasifikasi; air=0; valid = scene mask). Dijalankan serentak dengan jam mulai yang sama di kedua server, detached (tahan VPN putus). Semua angka TERUKUR.

| Ukuran | jagarimba (Xeon Silver 4309Y, 24 core, container dkss-classification, nice 19) | server GPU numpy (Xeon 6737P, 32 core) | server GPU torch (L40S) |
|---|---|---|---|
| Baca 6 raster | 2,2 dtk | 1,5 dtk | 1,5 dtk (sama, dari disk) |
| STEP 6+7+9 | 3.716 ms | 2.109 ms | 330 ms dengan transfer; 43 ms komputasi |
| Relatif terhadap jagarimba | 1,0x | 1,8x | 11,3x dengan transfer; 86x komputasi |
| Waktu dinding skrip (mulai-selesai) | 21 dtk (13:44:22-13:44:43) | 15 dtk (13:44:22-13:44:37, termasuk uji GPU + verifikasi) | (dalam 15 dtk yang sama) |
| Kelas awan / vegetasi / terbuka / lainnya | 7.494.254 / 17.589.738 / 1.647.900 / 14.060.088 | sama | sama |
| Hasil identik | ya | ya | ya, 0 piksel beda |

Catatan: jagarimba berjalan dengan nice 19 di samping layanan live (load 2,46), dan di jendela 18:30-21:00 WIB atas instruksi Kementerian Kehutanan. Angka jagarimba (3,7 dtk) sedikit di atas STEP 6+7+9 pipeline asli (3,1 dtk) karena prioritas rendah dan beban layanan.

## 6. Uji paralel dNBR Landsat hotspot (fungsi produksi `hitung_sel_landsat`), mulai serentak 14:02:00 UTC / 21:02 WIB

8 sel 0,05 derajat (Kalteng, gx 2270-2273, gy -46/-45), periode 2026-09-01 s/d 09-30, titik hotspot buatan, Konfig = default + migrasi hotspot, tanpa DB/tulis. Kedua sisi dibatasi 8 core. Semua angka TERUKUR.

| Tahap | jagarimba (container image hotspot-worker-dnbr, --cpus 8, nice 19) | server GPU (CPU, taskset 8 core) | server GPU (GPU L40S) |
|---|---|---|---|
| Mulai / selesai | 14:02:00 / 14:03:32 | 14:02:00 / 14:03:14 | - |
| Waktu dinding (termasuk start container/Python) | 92 dtk | 74 dtk | - |
| Total 8 sel | 72,9 dtk (9,1 dtk/sel) | 70,8 dtk (8,9 dtk/sel) | - |
| 1 Katalog STAC | 2,27 dtk | 1,83 dtk | - |
| 2 Baca citra + NBR (jumlah semua thread, 81 scene) | 219,60 dtk | 214,33 dtk | - |
| 3 WorldCover | 0,27 dtk | 0,03 dtk | - |
| 4 Komposit median/min (16 stack 278x280) | 0,34 dtk (ulang: 128,7 ms) | 0,13 dtk (ulang: 78,5 ms) | 10,9 ms dengan transfer, 0 piksel beda |
| 5 Rangkum (ambang, petak, poligon) | 0,05 dtk | 0,01 dtk | - |
| 6 Poligon per tanggal | 0,02 dtk | 0,01 dtk | - |
| Hasil per sel (scene pra/pasca, luas teramati, luas terbakar) | identik dengan server GPU | identik | - |

Kesimpulan: dNBR hotspot terikat I/O jaringan (baca COG Landsat dari Planetary Computer); komputasi < 1% waktu. GPU mempercepat komposit ±7-12x tetapi dampak total ~0. Luas terbakar 0 di semua sel di kedua server (titik hotspot buatan, kemungkinan memang tidak ada area terbakar di sel uji). Run harian produksi (log 29 Nov - 4 Des 2026, Sentinel-2 + Landsat): 2,3-4,6 jam.

## 7. Ollama qwen3:32b (Q4_K_M, 20 GB): jagarimba CPU vs server GPU (2026-12-10). Skrip uji sama, suhu 0, seed 42, think=false, num_thread 8, num_ctx 4096.

| Ukuran | jagarimba (CPU tanpa AVX, 8 thread, Ollama 0.40.21) | server GPU (L40S, Ollama 0.40.21) | Selisih |
|---|---|---|---|
| Tarik model 20 GB | 255 dtk | 199 dtk | - |
| Muat model (cold) | 21,6 dtk | 36,8 dtk | - |
| Uji pendek (40 token prompt, 64 token jawab) | baca 0,42 tok/s, tulis 0,37 tok/s, total 265,8 dtk | tulis 34,0 tok/s, total 3,4 dtk (pengulangan; run pertama 36,4 dtk = pemanasan) | ±92x (tulis) |
| Uji dokumen (1.515 token prompt pasal UU 32/2009) | dihentikan setelah 45 menit, tanpa hasil | baca 2.556 tok/s, tulis 33,4 tok/s, total 2,5 dtk | >1.000x |
| Uji alat (JSON pemanggilan fungsi, 89 token prompt) | tidak dijalankan | tulis 34,3 tok/s, total 1,6 dtk, JSON benar | - |
| Beban server | load1 rata-rata 10 (puncak 19), llama-server ±8 core, RAM 20 GB, prioritas normal | GPU 97-99% saat menjawab, VRAM 20,6 GB | - |
| Isi jawaban | sama (uji pendek) | benar di ketiga uji | - |

Kesimpulan: di jagarimba, qwen3:32b tidak layak untuk pengguna (4,4 menit untuk 64 token; prompt dokumen >45 menit) dan membebani server produksi. Di server GPU, jawaban 1,6-3,4 dtk. Semua angka TERUKUR kecuali yang ditandai.

### 7.1 Dampak bagi pengguna aplikasi jagarimba (PROYEKSI dari laju TERUKUR di atas)

| Skenario pertanyaan pengguna | CPU jagarimba (baca 0,42 tok/s, tulis 0,37 tok/s) | Server GPU (baca 2.556 tok/s, tulis 34 tok/s) |
|---|---|---|
| Jawaban singkat angka luas kebakaran (prompt ±500 token + hasil fungsi, jawab ±150 token) | ±27 menit | ±5 dtk |
| Jawaban sedang (prompt ±1.000 token, jawab ±300 token) | ±53 menit | ±9 dtk |
| Pertanyaan peraturan dengan konteks RAG (prompt ±4.000 token, jawab ±400 token) | ±3 jam | ±14 dtk |
| Dampak ke aplikasi produksi lain | Menyita ±8 core selama menjawab (load1 sampai 19) | Tidak ada; GPU terpisah dari jagarimba |

Batas waktu tunggu yang wajar untuk pengguna adalah puluhan detik. Hanya server GPU yang memenuhi.

### 7.2 Konfigurasi terpasang

| Item | jagarimba | Server GPU |
|---|---|---|
| Ollama | 0.40.21 (/usr/local/bin; cadangan 0.4.7 di ollama.bak-0.4.7) | 0.40.21 user-space (~/dss/ollama), 127.0.0.1:11434 |
| Autostart | layanan sistem bawaan | cron `@reboot` + cek tiap 5 menit (`mulai.sh`) |
| Model | qwen3:32b (uji perbandingan), llama3:latest | qwen3:32b |
| Catatan | VM tanpa AVX: Ollama jalan di jalur CPU paling lambat | VRAM 20,6 GB terpakai dari 46 GB; sisa cukup untuk embedding bge-m3 + reranker |

### 7.3 Rekomendasi

1. Layani AI jagarimba dari server GPU (qwen3:32b), dipanggil backend jagarimba lewat LAN (latensi 0,3 ms). Ollama di jagarimba hanya untuk perbandingan; qwen3:32b di jagarimba dapat dihapus setelah laporan disetujui.
2. Angka resmi (luas kebakaran, analisis spasial) lewat pemanggilan fungsi yang sudah diuji, bukan dihitung model. Dokumen peraturan lewat RAG (bge-m3 + bge-reranker-v2-m3) di server GPU.
3. Sebelum produksi: uji 20-30 pertanyaan nyata, uji beban beberapa pengguna serentak, dan batasi akses Ollama ke LAN/backend saja.

## 8. Matriks gabungan CPU jagarimba vs server GPU (11 Des 2026)

Spesifikasi: jagarimba = VM KVM, Xeon Silver 4309Y, 24 core, RAM 251 GB, **tanpa SSE4.2/AVX/AVX2/AVX-512 di VM** (dicek 11 Des). Server GPU = Xeon 6737P, 32 core, RAM 121 GB, NVIDIA L40S 46 GB.

### Ringkasan: pekerjaan di mana server GPU unggul

**A. GPU unggul pada pekerjaan utuh (dampak langsung bagi pengguna atau tim)**

| No | Pekerjaan | CPU jagarimba | Server GPU (L40S) | Percepatan | Dampak | Label |
|---|---|---|---|---|---|---|
| 1 | AI qwen3:32b membaca dokumen UU (1.515 token) | >45 menit, dihentikan tanpa hasil | 2,5 dtk | >1.000× | Dari tidak bisa dipakai menjadi bisa dipakai | TERUKUR |
| 2 | AI pertanyaan peraturan dengan RAG (±4.000 token prompt, ±400 token jawab) | ±3 jam | ±14 dtk | ±770× | Jawaban dalam batas tunggu pengguna | PROYEKSI dari laju TERUKUR |
| 3 | AI jawaban pendek (64 token) | 265,8 dtk (0,37 tok/s) | 3,4 dtk (34 tok/s) | ±92× | Sama | TERUKUR |
| 4 | Pelatihan ConvLSTM 1 km, latih per jangkar | 102,1 dtk | 1,75 dtk nyata; 0,52 dtk `ukur` | ±58× nyata; ±196× `ukur` | - | TERUKUR |
| 5 | Pelatihan ConvLSTM 1 km, satu epoch fold 1 | ±22,5 jam | ±29 menit | ±46× | - | CPU PROYEKSI; GPU TERUKUR |
| 6 | Pelatihan ConvLSTM 1 km, validasi per jangkar | 18,2 dtk | 1,34 dtk | ±14× | - | TERUKUR |
| 7 | Pelatihan ConvLSTM 1 km, total | 399,8 hari | ±9 hari nyata; ±2 hari setelah penyiapan batch diperbaiki | ±43×, berpotensi ±196× | Dari tidak mungkin menjadi mungkin | PROYEKSI |
| 8 | Beban ke layanan produksi saat menjalankan AI | ±8 core tersita, load1 sampai 19 | 0 (GPU terpisah dari jagarimba) | - | Aplikasi jagarimba tidak terganggu | TERUKUR |

**B. GPU unggul pada langkah komputasi, tetapi dampak ke pekerjaan utuh kecil**

| No | Langkah | CPU | GPU dengan transfer | GPU komputasi saja | Hasil sama? | Porsi dari pekerjaan utuh | Label |
|---|---|---|---|---|---|---|---|
| 9 | Landsat STEP 6+7+9 (indeks, awan, klasifikasi) | 3.716 ms (jagarimba) | 330 ms (±11×) | 43 ms (±86×) | Ya, 0 piksel beda | ±1% devegetasi; ±21% setelah cache masker | TERUKUR |
| 10 | dNBR komposit median/min (16 stack) | 128,7 ms (jagarimba) | 10,9 ms (±12×) | - | Ya, 0 piksel beda | <1% dNBR (terikat jaringan) | TERUKUR |
| 11 | Landsat STEP 8 logika air | 13,1 ms (numpy di CPU server GPU) | 9,0 ms (±1,5×) | 0,42 ms (±31×) | Ya | <0,01% devegetasi (reproject GDAL ±1,2 dtk tetap CPU) | TERUKUR |

**C. GPU tidak unggul (untuk perbandingan)**

| Pekerjaan | Hambatan | Yang mempercepat |
|---|---|---|
| Devegetasi Landsat per adegan (1,01×) | STEP 4 rasterisasi masker, 94,8% waktu | Cache masker per zona UTM (±19×, CPU saja; lihat 8.4) |
| dNBR Landsat (1,03×) | Baca citra lewat jaringan | Baca per ubin (±9-13×, CPU saja; lihat 8.4), worker/koneksi paralel |
| Unduh citra (0,9×) | Jaringan | Bandwidth, unduh paralel |
| Rasterisasi, poligonisasi, dissolve vektor | GEOS/GDAL hanya CPU | AVX di VM jagarimba (`host-passthrough`) |

Kesimpulan: GPU unggul jelas untuk dua jenis pekerjaan, yaitu **AI bahasa (LLM)** dan **pelatihan model deep learning**. Di kedua pekerjaan ini percepatannya 40 sampai lebih dari 1.000 kali, dan CPU jagarimba praktis tidak bisa menjalankannya. Untuk pipeline citra, GPU hanya mempercepat langkah aritmetika raster, yang porsinya kecil.

### 8.1 Total waktu per pekerjaan

| Pekerjaan | CPU jagarimba | Server GPU | Percepatan total | Hambatan utama | Label |
|---|---|---|---|---|---|
| Pelatihan ConvLSTM 1 km (forecast_fire) | 399,8 hari | ±9 hari (laju nyata); 2,0 hari (`ukur` dengan sync) | ±43× nyata; 196× `ukur` | Penyiapan batch di CPU satu thread (GPU sebagian besar 0%) | CPU & `ukur` TERUKUR per jangkar, total PROYEKSI |
| AI qwen3:32b jawaban pendek | 265,8 dtk (0,37 tok/s) | 3,4 dtk (34 tok/s) | ±92× | Komputasi model | TERUKUR |
| AI qwen3:32b dokumen UU (1.515 token) | >45 menit, dihentikan | 2,5 dtk | >1.000× | Komputasi model | TERUKUR |
| AI qwen3:32b pertanyaan RAG peraturan (±4.000 token prompt, ±400 token jawab) | ±3 jam | ±14 dtk | ±770× | Komputasi model | PROYEKSI (lihat 7.1) |
| Devegetasi Landsat per adegan (tanpa unduh) | 273,2 dtk | ±270 dtk | 1,01× | STEP 4 rasterisasi masker (94,8%) | PROYEKSI dari TERUKUR |
| dNBR Landsat 8 sel | 72,9 dtk | 70,8 dtk (CPU server GPU) | 1,03× | Baca citra lewat jaringan | TERUKUR |
| Devegetasi Landsat se-Indonesia, 1 bulan (±788 adegan, olah saja) | ±59,8 jam | ±59,2 jam | 1,01× | STEP 4 rasterisasi masker | PROYEKSI (lihat 8.5) |
| Devegetasi Landsat se-Indonesia, 1 bulan (±788 adegan, unduh saja) | ±80,1 jam | ±91,1 jam | 0,9× | Jaringan (±1,1 MiB/dtk per adegan) | PROYEKSI (lihat 8.5) |
| dNBR se-Indonesia menyeluruh, 1 periode bulanan (±61.500 sel daratan) | ±155,5 jam (±6,5 hari) | ±152 jam (±6,3 hari) | ±1,02× | Baca citra lewat jaringan | PROYEKSI (lihat 8.5) |
| Unduh 6 pita Landsat (409 MiB) | 366 dtk | 416 dtk | 0,9× | Jaringan | TERUKUR |

### 8.2 Langkah komputasi saja

| Langkah | CPU jagarimba | GPU dengan transfer | GPU komputasi saja | Hasil sama? |
|---|---|---|---|---|
| Landsat STEP 6+7+9 | 3.716 ms | 330 ms (11×) | 43 ms (86×) | Ya, 0 piksel beda |
| Landsat STEP 8 logika air | 13,1 ms (numpy, CPU server GPU) | 9,0 ms | 0,42 ms | Ya |
| dNBR komposit median/min | 128,7 ms | 10,9 ms (12×) | - | Ya, 0 piksel beda |
| ConvLSTM per jangkar latih | 102,1 dtk | 1,75 dtk nyata (2,4 dtk termasuk validasi); 0,52 dtk `ukur` | - | - |

### 8.3 Pelatihan 1 km: CPU jagarimba vs server GPU

Sumber CPU: uji ukur Tahap 0 di jagarimba, 25 Nov 2026 (`data_1km/sp2/ukur/20261125-191258.json`, log `tahap0.log`; 12 utas torch, batch 2, 1,32 juta sel). Pelatihan penuh tidak pernah dijalankan di CPU karena perkiraannya ±400 hari. Sumber GPU: run `gerbang-1km-gpu-20261210`.

**Per satuan kerja**

| Ukuran | CPU jagarimba | Server GPU | Percepatan | Label |
|---|---|---|---|---|
| Latih per jangkar | 102,1 dtk | 1,75 dtk nyata; 0,52 dtk `ukur` | ±58× nyata; ±196× `ukur` | TERUKUR |
| Validasi per jangkar | 18,2 dtk | 1,34 dtk nyata | ±14× | TERUKUR |
| Satu epoch fold 1 (728 jangkar latih + 362 validasi) | ±80.900 dtk (±22,5 jam) | ±1.740 dtk (±29 menit) | ±46× | CPU PROYEKSI dari ukur; GPU TERUKUR |
| Prediksi harian (1 hari, 30 lintasan MC) | 116,9 dtk | belum diukur | - | TERUKUR (CPU) |
| Memori puncak | RSS 43,4 GB | VRAM 44,7 GB + RAM 41-88 GB | - | TERUKUR |
| Durasi uji `ukur` | 4.682 dtk (78 menit) | ±10 menit | - | CPU TERUKUR; GPU ESTIMASI dari cap waktu file hasil |
| **Perkiraan total latih** | **399,8 hari (LEWAT ambang 7 hari)** | **±9 hari nyata (LEWAT ambang); 2,0 hari `ukur`** | ±43× nyata | PROYEKSI |

**Per tahap**

| Tahap | CPU jagarimba | Server GPU | Status GPU |
|---|---|---|---|
| 1 Fitur | tidak dijalankan (kubus jagarimba saat ukur hanya 123 hari) | 1.054 dtk (17,6 menit) | Selesai (ERA5 2026 89,1%: pengembangan, tidak sah untuk gerbang) |
| 2 Baseline (6 pembanding, berjalan di CPU) | tidak dijalankan | 18.921 dtk (5 jam 15 menit) | Selesai |
| 3 Latih percobaan 1 | - | 2.062 dtk | Gagal: CUDA OOM 35,25 GiB di validasi (`EVAL_BATCH` 8) |
| 3 Latih percobaan 2 | - | 311 dtk | Gagal: penjaga versi kode (spec.json lama) |
| 3 Latih percobaan 3 (`EVAL_BATCH` 2, expandable_segments) | ±399,8 hari (proyeksi ukur) | fold 1 mode waktu, epoch 1-11: 1.765 / 1.741 / 1.741 / 1.740 / 1.739 / 1.741 / 1.738 / 1.731 / 1.727 / 1.720 / 1.730 dtk (rata-rata 1.738 dtk ≈ 29 menit) | Berjalan sejak 2026-12-10 23:15 UTC; per 11 Des 05:11 UTC epoch 12 berjalan (total 5 jam 56 menit) |
| 4 Hibrida | tidak dijalankan | - | Menunggu |

| Epoch | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Loss latih | 0,159 | 0,141 | 0,133 | 0,122 | 0,116 | 0,115 | 0,111 | 0,105 | 0,105 | 0,101 | 0,099 |
| Loss validasi | 0,363 | 0,295 | 0,337 | 0,283 | 0,286 | 0,309 | 0,289 | **0,280** | 0,287 | 0,310 | 0,374 |

Loss latih terus turun, loss validasi naik sejak epoch 10 (model mulai *overfitting*). Berhenti dini (patience 8) memakai checkpoint terbaik (epoch 8) dan menghentikan fold 1 paling cepat setelah epoch 16 (±14:00 WIB). Waktu per epoch sangat stabil (1.720-1.765 dtk), jadi laju nyata GPU dapat diandalkan untuk proyeksi. **Status sementara per 11 Des 2026 12:11 WIB; angka diperbarui setelah fold 1 selesai.**

Perkiraan total latih ±9 hari = 2,0 hari × (2,4 / 0,52), dengan asumsi jumlah unit dan epoch sama seperti model `ukur`. Melewati ambang 7 hari. Usulan percepatan: `USULAN-PERCEPATAN-FORECAST-FIRE-1KM-2026-12-11.md` (dikirim ke sesi forecast_fire).

### 8.4 Alternatif tanpa GPU

| Perbaikan | Dampak | Label |
|---|---|---|
| Cache masker STEP 4 (master per zona UTM) | Masker per adegan 56-93 dtk → 0,06-0,12 dtk per lapisan, 0 piksel beda (TERUKUR, prototipe 11 Des); pipeline 273 → ±14,5 dtk per adegan (±19×) | TERUKUR + PROYEKSI |
| CPU VM jagarimba `host-passthrough` (aktifkan AVX/AVX-512) | Beberapa kali lebih cepat untuk numpy, PyTorch, Ollama; perlu restart VM | BELUM DIUKUR |
| dNBR baca per ubin 8 × 8 sel (bukan per sel) | 1 adegan 1.165 sel: 3,1-4,5 jam → 21,2 menit (8,8-12,8×), data dibaca ±3× lebih sedikit, hasil identik pada sel zona UTM sama (prototipe 11 Des) | TERUKUR + PROYEKSI |
| Prefetch paralel di pelatihan forecast_fire | ±9 hari menuju 2-3 hari | PROYEKSI |

**Matriks prototipe cache masker STEP 4 (11 Des 2026, server GPU, CPU saja)**

Metode: masker hutan dan APL/danau/air dirasterisasi sekali per zona UTM (master zona 50, 62.071 × 30.481 px, sel 30 m). Untuk setiap adegan, jendela master dipotong dengan offset bilangan bulat, lalu dibandingkan piksel demi piksel dengan rasterisasi langsung cara produksi.

| Path/row | Tanggal | Wilayah | Rasterisasi langsung hutan / APL | Potong master hutan / APL | Percepatan | Piksel beda hutan / APL |
|---|---|---|---|---|---|---|
| 118/062 | 5 Nov 2023 (adegan produksi) | Kalteng/Kalsel | 93,4 / 71,2 dtk | 0,065 / 0,104 dtk | ±970× | 0 / 0 |
| 118/062 | 2 Jul 2024 (grid bergeser 130 kolom) | Kalteng/Kalsel | 93,4 / 78,6 dtk | 0,065 / 0,099 dtk | ±1.050× | 0 / 0 |
| 116/059 | 4 Jul 2024 | Kaltim | 70,0 / 89,4 dtk | 0,066 / 0,067 dtk | ±1.200× | 0 / 0 |
| 118/058 | 2 Jul 2024 | Kaltara | 70,2 / 79,7 dtk | 0,059 / 0,103 dtk | ±930× | 0 / 0 |
| 116/066 | 4 Jul 2024 | Lombok/Sumbawa | 75,7 / 56,1 dtk | 0,062 / 0,056 dtk | ±1.120× | 0 / 0 |
| 114/064 | 28 Jun 2024 | Sulawesi Selatan | 81,8 / 65,9 dtk | 0,071 / 0,117 dtk | ±790× | 0 / 0 |

Semua angka di tabel ini TERUKUR. Jumlah piksel adegan 118/062 5 Nov 2023 (hutan 13.737.685, APL 19.512.079) sama persis dengan hasil produksi jagarimba (bagian 2).

| Biaya bangun master zona 50 | Hutan | APL | Ukuran di disk | RAM puncak | Label |
|---|---|---|---|---|---|
| Varian A, satu panggilan rasterize (persis logika produksi) | 212,2 dtk | 273,6 dtk | 5,2 + 2,6 MiB | 10,4 GB | TERUKUR |
| Varian B, ubin 8192 px, 4 proses (0 piksel beda vs A) | 30,8 dtk | 25,7 dtk | 5,2 + 2,6 MiB | 4,5 GB | TERUKUR |
| Se-Indonesia, 9 zona (EPSG 32646-32654), varian B | ±10-20 menit sekali bangun | | ±70 MiB | ±4,5 GB | PROYEKSI |

**Perbandingan cache masker vs GPU, devegetasi Landsat per adegan**

| Tahap | (1) CPU jagarimba sekarang | (2) GPU saja (STEP 6+7+9 di L40S) | (3) Cache masker, CPU saja | (4) Cache masker + GPU | Label |
|---|---|---|---|---|---|
| STEP 4 masker hutan + APL | 258,9 dtk | 258,9 dtk (GEOS/GDAL, tidak bisa di GPU) | ±0,2 dtk | ±0,2 dtk | (1) TERUKUR; (3) laju potong TERUKUR |
| STEP 6+7+9 indeks, awan, klasifikasi | 3,1 dtk | 0,33 dtk | 3,1 dtk | 0,33 dtk | TERUKUR |
| STEP 2 baca raster | 2,9 dtk | 2,9 dtk | 2,9 dtk | 2,9 dtk | TERUKUR |
| Tahap lain (STEP 3, 5, 8, 10-14, vektor) | ±8,3 dtk | ±8,3 dtk | ±8,3 dtk | ±8,3 dtk | TERUKUR |
| **Total per adegan** | **273,2 dtk** | **±270,4 dtk** | **±14,5 dtk** | **±11,7 dtk** | PROYEKSI dari TERUKUR |
| **Percepatan** | 1× | ±1,01× | ±19× | ±23× | PROYEKSI |
| Se-Indonesia per bulan (±788 adegan) | ±59,8 jam | ±59,2 jam | ±3,2 jam | ±2,6 jam | PROYEKSI |
| Se-Indonesia per tahun (±9.581 adegan) | ±727 jam (±30,3 hari) | ±720 jam | ±38,6 jam (±1,6 hari) | ±31,1 jam (±1,3 hari) | PROYEKSI |
| Perlu GPU? | Tidak | Ya | Tidak | Ya | - |
| Perubahan kode | - | Port STEP 6+7+9 ke torch/CuPy | Bangun master per zona + potong jendela di STEP 4 | Keduanya | - |

Kesimpulan perbandingan:

1. GPU saja hanya menghemat ±2,8 dtk per adegan (±1%), karena 94,8% waktu ada di STEP 4. Rasterisasi vektor ini tidak bisa dijalankan di GPU dengan pustaka produksi.
2. Cache masker menghapus hambatan STEP 4 tanpa GPU: ±19×, hasil identik per piksel.
3. Setelah cache masker, GPU menambah dari ±19× ke ±23×, atau sekitar 7 jam per tahun se-Indonesia. Tambahan ini kecil dibanding unduh citra (±974 jam per tahun dari jagarimba), yang menjadi pembatas berikutnya.
4. Rasterisasi masker di GPU (cuSpatial) tidak diuji. Membangun master per zona di CPU sudah ±30 dtk per lapisan dan hanya dilakukan sekali, sehingga GPU tidak memberi manfaat berarti.

Syarat produksi:

1. Periksa bahwa jendela adegan berada di dalam master; margin master hanya 15 km. Bila keluar, kembali ke rasterisasi langsung.
2. Kaitkan master dengan versi shapefile (md5) dan bangun ulang bila shapefile berubah.

Rincian ada di `PROTOTIPE-CACHE-MASKER-UTM-2026-12-11.md`.

**Matriks prototipe dNBR per ubin (11 Des 2026, server GPU, CPU 8 core)**

Metode:

- **Data uji:** adegan Landsat 118/062 (Kalteng), periode 1-30 Sep 2023 (kebakaran gambut nyata). Hotspot VIIRS S-NPP FIRMS: 8.650 titik di 381 sel. Adegan mencakup 1.165 sel 0,05°.
- **Cara produksi (per sel):** setiap sel membaca sendiri jendela semua scene-nya.
- **Prototipe (per ubin):** setiap scene dibaca sekali per ubin 8 × 8 sel, lalu komposit dibuat per ubin dan dipotong per sel. Pemilihan scene, ambang, dan poligon memakai fungsi produksi yang sama.

| Ukuran | Per sel (produksi) | Per ubin (prototipe) | Percepatan / hemat | Label |
|---|---|---|---|---|
| Ubin A (64 sel yang sama) | 613,9 dtk (9,59 dtk/sel) | 80,7 dtk | 7,6× | TERUKUR |
| Ubin A: jumlah pembacaan scene | 646 | 26 | 25× lebih sedikit | TERUKUR |
| Ubin A: volume data dibaca | 356 MiB | 107 MiB | 3,3× lebih sedikit | TERUKUR |
| Seluruh adegan (1.165 sel) | 3,1-4,5 jam | 21,2 menit | 8,8-12,8× | Per sel PROYEKSI (dari 40 sel tersebar, 13,99 dtk/sel); per ubin TERUKUR |
| Volume seluruh adegan | 6,3-9,4 GiB | 2,44 GiB | ±3× lebih sedikit | Per sel PROYEKSI; per ubin TERUKUR |
| Porsi baca citra dalam total | ±96% | ±96% (1.220 dari 1.271 dtk) | - | TERUKUR |
| Komposit di CPU vs GPU (ubin terbesar) | - | 827 ms CPU vs 31 ms GPU (26,6×, identik, VRAM 63 MiB) | Total adegan hanya ±1,03× | TERUKUR (komposit), PROYEKSI (total) |
| RAM puncak | - | 5,2 GB | - | TERUKUR |
| Se-Indonesia (±61.500 sel, 1 proses 8 core) | 164-239 jam (6,8-10 hari), ±335-497 GiB | ±12-19 jam, ±100-126 GiB | ±9-13× | PROYEKSI |

**Validasi hasil (TERUKUR)**

| Kelompok sel | Pilihan scene sama | Array dNBR identik | Luas terbakar per sel vs per ubin |
|---|---|---|---|
| Ubin A, 51 sel ber-hotspot (zona UTM sama dengan citra) | 51/51 | Ya, 0 dari 3,97 juta piksel beda; poligon dan tanggal sama | 20.444,04 ha vs 20.444,04 ha |
| 40 sel tersebar (sebagian lintas zona UTM) | 40/40 | 21/40; 1,06% piksel beda | 5.004,76 ha vs 5.006,16 ha (+0,03%) |
| Seluruh adegan | - | - | 64.252 ha di 381 sel, tanpa galat |

- Selisih pada sel lintas zona UTM berasal dari toleransi bawaan WarpedVRT (0,125 px): hasil proyeksi ulang bergantung pada ukuran jendela baca, juga pada cara produksi sekarang.
- Dengan `tolerance=1e-4`, potongan per sel dan per ubin identik (0 piksel beda, TERUKUR).
- Syarat produksi: setel `tolerance` kecil di WarpedVRT agar hasil tidak bergantung pada jendela baca.

Kesimpulan: dNBR dipercepat dengan mengurangi pembacaan citra lewat jaringan (baca per ubin), bukan dengan GPU. GPU mempercepat komposit 26,6×, tetapi total tetap ±1,03× karena baca citra ±96% waktu. Rincian ada di `PROTOTIPE-DNBR-PER-ADEGAN-2026-12-11.md`.

Keterbatasan: satu adegan, satu periode, satu kali jalan per cara; hotspot dari FIRMS, bukan `hotspot_raw` produksi. Paralel lebih dari satu proses per ubin belum diukur; laju unduh baru ±2 MiB/dtk, jadi kemungkinan masih ada ruang percepatan.

### 8.5 Proyeksi skala Indonesia: devegetasi Landsat dan dNBR

Semua angka di bagian ini PROYEKSI dari laju TERUKUR di atas, dihitung sebagai satu proses berurutan. Asumsi:

| Asumsi | Nilai | Label |
|---|---|---|
| Jumlah path/row Landsat WRS-2 yang mencakup daratan Indonesia | ±210 | ESTIMASI (perlu dicocokkan dengan daftar WRS-2 resmi) |
| Kunjungan ulang Landsat 8 + 9 | 8 hari per path/row | Spesifikasi misi |
| Adegan per minggu / bulan (30 hari) / tahun | ±184 / ±788 / ±9.581 | PROYEKSI |
| Beban per adegan sama dengan adegan uji `LC09_L2SP_118062_20231105_02_T1` | olah 273,2 dtk; unduh 366 dtk (jagarimba), 416 dtk (server GPU); 409 MiB | TERUKUR |
| Luas daratan Indonesia | ±1,905 juta km² | Data BPS |
| Sel dNBR 0,05° (±5,57 × 5,57 km = ±31 km²) | ±61.500 sel daratan (tanpa sel pesisir parsial) | ESTIMASI |
| Beban per sel dNBR sama dengan uji 8 sel Kalteng (1 periode bulanan, ±10 adegan dibaca per sel) | 9,1 dtk/sel (jagarimba), 8,9 dtk/sel (server GPU); komposit 128,7 ms CPU vs 10,9 ms GPU | TERUKUR |

**Devegetasi Landsat se-Indonesia (olah, tanpa unduh)**

| Skenario | Per adegan | Per minggu (±184) | Per bulan (±788) | Per tahun (±9.581) | Percepatan |
|---|---|---|---|---|---|
| CPU jagarimba sekarang | 273,2 dtk | ±14,0 jam | ±59,8 jam (±2,5 hari) | ±727 jam (±30,3 hari) | 1× |
| Server GPU, GPU untuk STEP 6+7+9 | ±270,4 dtk | ±13,8 jam | ±59,2 jam | ±720 jam (±30,0 hari) | ±1,01× |
| Cache mask STEP 4 (CPU), laju potong TERUKUR prototipe 11 Des | ±14,5 dtk | ±45 menit | ±3,2 jam | ±38,6 jam (±1,6 hari) | ±19× |
| Cache mask STEP 4 + GPU | ±11,7 dtk | ±36 menit | ±2,6 jam | ±31,1 jam (±1,3 hari) | ±23× |

**Devegetasi Landsat se-Indonesia (unduh 6 pita)**

| Ukuran | Per minggu | Per bulan | Per tahun |
|---|---|---|---|
| Volume data | ±73,5 GiB | ±315 GiB | ±3,74 TiB |
| Waktu unduh dari jagarimba (366 dtk/adegan) | ±18,7 jam | ±80,1 jam (±3,3 hari) | ±974 jam (±40,6 hari) |
| Waktu unduh dari server GPU (416 dtk/adegan) | ±21,3 jam | ±91,1 jam | ±1.107 jam (±46,1 hari) |

**dNBR se-Indonesia menyeluruh (semua sel daratan, 1 periode bulanan)**

| Skenario | Per sel | Total ±61.500 sel | Percepatan |
|---|---|---|---|
| CPU jagarimba (8 core) | 9,1 dtk | ±155,5 jam (±6,5 hari) | 1× |
| CPU server GPU (8 core) | 8,9 dtk | ±152 jam (±6,3 hari) | ±1,02× |
| CPU jagarimba + komposit di GPU (hemat ±0,12 dtk/sel) | ±9,0 dtk | ±153,5 jam (±6,4 hari) | ±1,01× |
| Baca per ubin 8 × 8 sel, CPU 8 core (prototipe 11 Des, laju terukur 1 adegan) | ±0,7-1,1 dtk | ±12-19 jam | ±9-13× |
| Produksi sekarang (hanya sel ber-hotspot, Sentinel-2 + Landsat) | - | 2,3-4,6 jam per malam | TERUKUR (log 29 Nov-4 Des 2026) |

**Catatan skala Indonesia**

1. Pada skala Indonesia, waktu tetap ditentukan unduh/baca citra lewat jaringan dan rasterisasi masker STEP 4, bukan komputasi raster. GPU tetap ±1,01×.
2. Devegetasi: tanpa cache, olah sebulan ±2,5 hari dan unduh ±3,3 hari, jadi satu proses berurutan hampir tidak mengejar data baru (±788 adegan per bulan). Dengan cache mask STEP 4, olah sebulan turun ke ±3 jam dan unduh menjadi pembatas tunggal.
3. dNBR menyeluruh (bukan hanya sel ber-hotspot) butuh ±6,5 hari per periode bulanan dengan satu worker 8 core. Karena terikat jaringan, percepatan datang dari menambah worker atau koneksi paralel sejauh bandwidth dan batas layanan Planetary Computer mengizinkan, bukan dari GPU.
4. Paralel N proses membagi waktu olah ±N kali bila core dan RAM cukup (puncak devegetasi ±8 GB per adegan). Unduh tidak ikut terbagi bila bandwidth sudah jenuh (±1,1 MiB/dtk per adegan saat uji, dengan 24 koneksi).
5. Adegan Indonesia banyak berawan; beban per adegan dianggap sama dengan adegan uji. Angka perlu divalidasi dengan uji multi-adegan dari beberapa pulau.

### 8.6 Asumsi pengerjaan se-Indonesia: semua pekerjaan, CPU jagarimba vs server GPU

Semua angka PROYEKSI dari laju TERUKUR di bagian sebelumnya, kecuali yang diberi label lain.

**Asumsi**

| Asumsi | Nilai | Label |
|---|---|---|
| Grid 1 km Kalimantan (`kalimantan_1km`) | 108,5-119,5 BT, 4,5 LS-7,5 LU, sel 0,01°: 1.100 × 1.200 = 1,32 juta sel | TERUKUR (kode `ffg/grid.py`) |
| Pembagian Indonesia per wilayah (kotak batas 0,01°) | Sumatra ±1,44 jt; Jawa-Bali ±0,39 jt; Kalimantan 1,32 jt; Sulawesi ±0,60 jt; Nusa Tenggara ±0,36 jt; Maluku ±1,27 jt; Papua ±0,98 jt; total ±6,3 juta sel (±4,8× Kalimantan) | ESTIMASI |
| Waktu latih dan prediksi sebanding dengan jumlah sel | Faktor ±4,8× | ESTIMASI |
| Satu model per wilayah, dilatih berurutan di satu GPU L40S | VRAM Kalimantan sudah 44,7 GB dari 46 GB; Sumatra (1,44 jt sel) perlu dibagi dua | TERUKUR (VRAM), ESTIMASI (pembagian) |
| Devegetasi dan dNBR | Sama dengan bagian 8.5 (±788 adegan per bulan; ±61.500 sel dNBR) | PROYEKSI |
| Pengguna AI se-Indonesia | 100 pengguna × 10 pertanyaan per hari = 1.000 pertanyaan per hari; puncak 10 pengguna serentak | ASUMSI (perlu data pengguna nyata) |

**Matriks se-Indonesia**

| Pekerjaan | CPU jagarimba | Server GPU sekarang | Server GPU setelah perbaikan | Pemenang | Label |
|---|---|---|---|---|---|
| Latih ConvLSTM 1 km, satu epoch (semua wilayah) | ±108 jam (±4,5 hari) | ±2,3 jam | - | GPU ±46× | PROYEKSI |
| Latih ConvLSTM 1 km, total semua wilayah | ±1.920 hari (±5,3 tahun) | ±43 hari | ±10 hari (penyiapan batch diperbaiki, laju `ukur`) | GPU ±43-196× | PROYEKSI |
| Prediksi harian 1 km (30 lintasan MC) | ±9,4 menit per hari (116,9 dtk × 4,8) | belum diukur | - | CPU masih layak | PROYEKSI (CPU) |
| AI: 1.000 pertanyaan RAG per hari | ±3.000 jam per hari (tidak mungkin) | ±3,9 jam waktu GPU per hari (14 dtk/pertanyaan) | Lebih cepat dengan `OLLAMA_NUM_PARALLEL` (BELUM DIUKUR) | GPU ±770× | PROYEKSI |
| AI: 10 pengguna bertanya serentak | Antrean ±30 jam | Antrean terburuk ±140 dtk (berurutan) | ±14-40 dtk (paralel, BELUM DIUKUR) | GPU | PROYEKSI |
| Devegetasi Landsat, olah 1 bulan (±788 adegan) | ±59,8 jam; dengan cache masker ±3,2 jam | ±59,2 jam; cache + GPU ±2,6 jam | - | Cache masker (CPU) | PROYEKSI |
| Devegetasi Landsat, unduh 1 bulan | ±80,1 jam | ±91,1 jam | - | Sama, terikat jaringan | PROYEKSI |
| dNBR menyeluruh, 1 periode bulanan | ±155,5 jam (±6,5 hari); baca per ubin ±12-19 jam | ±152 jam (±6,3 hari) | - | Baca per ubin (CPU), bukan GPU | PROYEKSI |

**Kebutuhan sumber daya se-Indonesia**

| Sumber daya | Kalimantan (TERUKUR) | Se-Indonesia (ESTIMASI) | Catatan |
|---|---|---|---|
| Disk mapstore pelatihan 1 km | 79,9 GB | ±380 GB | Tidak perlu disk baru. Server GPU sudah punya disk data 1 TB di `/data`, yang sejak 11 Des dapat ditulis user `dev-ai` dan masih kosong ±968 GB. Ollama dan folder uji sudah dipindah ke sana. Data forecast_fire (±170 GB) dipindah ke `/data` setelah pelatihan berjalan selesai. Disk sistem `/` sekarang 84% terisi, kosong 38 GB (TERUKUR) |
| VRAM per model | 44,7 GB | ≤46 GB per wilayah (model per wilayah) | Satu model se-Indonesia tidak muat di satu L40S |
| RAM pelatihan | 41-88 GB | Sama per wilayah, bila berurutan | RAM server GPU 121 GB |
| Master masker devegetasi | 7,8 MiB (zona 50) | ±70 MiB (9 zona) | Sekali bangun ±10-20 menit |
| VRAM AI qwen3:32b | 20,6 GB | 20,6 GB + embedding RAG | Bersaing dengan pelatihan bila berjalan bersamaan |

**Catatan**

1. Pelatihan 1 km se-Indonesia praktis hanya bisa dijalankan di server GPU. Di CPU jagarimba butuh ±5 tahun; di server GPU ±43 hari sekarang, atau ±10 hari setelah penyiapan batch diperbaiki.
2. AI (qwen3:32b) dan pelatihan memakai GPU yang sama: VRAM 20,6 + 44,7 GB melebihi 46 GB. Perlu jadwal, misalnya pelatihan malam hari dan AI siang hari, atau GPU kedua.
3. Prediksi harian 1 km se-Indonesia masih layak di CPU (±9,4 menit per hari), jadi jagarimba tetap bisa menjalankan produksi harian setelah model dilatih di server GPU.
4. Devegetasi dan dNBR se-Indonesia tidak membutuhkan GPU. Pembatasnya masker (selesai dengan cache masker) dan jaringan.
5. Kotak batas per wilayah adalah ESTIMASI penyusun dan masih mencakup laut. Jumlah sel sebenarnya bergantung pada pembagian wilayah yang dipilih tim forecast_fire.

### 8.7 Kesimpulan

1. Server GPU layak untuk pelatihan model forecast_fire dan layanan AI (Ollama, nanti embedding RAG). Keduanya tidak terpakai di CPU jagarimba.
2. Pipeline citra yang berjalan (devegetasi Landsat, dNBR, prakiraan harian) tidak dipercepat GPU; hambatannya rasterisasi vektor, jaringan, dan I/O.
3. GPU baru bekerja penuh untuk pelatihan setelah penyiapan data diperbaiki.
4. Mengaktifkan AVX di VM jagarimba adalah langkah murah yang berdampak ke semua beban CPU.
