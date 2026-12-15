# Brief: layer uji "Kandidat tumpukan kayu (uji)" di Webgis JAGA RIMBA (pilihan A)

Tanggal: 14 Des 2026. Penyusun: worker-data. Penerima: Lead (t1), lalu dibagi ke worker-data, worker-be, worker-fe, dan worker-dokumen.
Status: **disetujui user sebagai arah (pilihan A)**. Butir bertanda **[IZIN]** tetap butuh persetujuan user sebelum dijalankan. Butir **[PERLU KONFIRMASI]** belum diverifikasi penyusun di kode.
Tanpa kredensial di brief, PR, log, maupun chat.

## 1. Tujuan
Menampilkan hasil prototipe OBIA Sentinel-2 sebagai **layer uji** di Webgis utama. Layer hanya untuk peran terbatas (Gakkum), diberi label **"kandidat, perlu verifikasi"**, dan tidak masuk rekap, kartu, maupun angka resmi.

Di luar cakupan: modul penuh (`api-kayu`, worker GPU, unggah VHR, verifikasi). Itu pilihan B di `RANCANGAN-MODUL-TUMPUKAN-KAYU-OBIA-2026-12-13.md`.

## 2. Data sumber
Folder `D:\app\dss\kayu_obia\keluaran\s2_sarmiento\` (jalan 13 Des 2026 17:02):

| Berkas | Isi |
|---|---|
| `kandidat.geojson` | 421 poligon. Atribut: `id`, `kelas`, `label`, `skor`, `luas_m2`, `panjang_m`, `lebar_m`, `dndvi` |
| `bukaan_baru.geojson` | 956 poligon. Atribut sama tanpa `dndvi` |
| `ringkasan.json` | Metadata jalan: AOI, rentang acuan 2025-05-01 s.d. 2025-11-30, rentang kini 2026-05-01 s.d. 2026-11-30, adegan, waktu |

- **CRS:** WGS84 bawaan GeoJSON. Proses dikerjakan di EPSG:32749.
- **AOI:** sekitar 112,191–112,281 BT dan 1,807–1,898 LS (±10 × 10 km, PBPH Sarmiento).
- **Cara pakai:** salin ke server sebagai berkas kecil (<5 MiB). Jangan dialirkan besar lewat VPN.

## 3. Pola yang diikuti
Ikuti pola **KSDAE Pilot KK (tugas 164/166)** yang sudah live:
- BE: `JAGA.RIMBA.Core/General/Gakum/Query/KsdaePilotKk.cs` berisi `KsdaePilotKk`, `GetKsdaePilotKkTileHandler` (MVT), dan `GetKsdaePilotKkInfoHandler` (identify). Controller-nya `Presentation/JAGA.RIMBA.API/Controllers/V1/General/KsdaePilotKkController.cs`. Tesnya `Tests/JAGA.RIMBA.Core.Tests/KsdaePilotKk166Tests.cs`.
- FE: `src/lib/jagarimba/ksdaeMvt.ts` memakai penanda katalog `mvt-be:` dan daftar putih kode layer. Proxy-nya `src/app/peta-ksdae/[kode]/[z]/[x]/[y]/route.ts`.
- Katalog layer: tabel `web_service` dengan `Url = "mvt-be:<Controller>/<kode>/tile/{z}/{x}/{y}"` dan `Sublayer = "<Controller>/<kode>/info"`.

Acuan head git saat brief disusun: BE `origin/feat/persetujuan` = `cd141163` (13 Des 16:21), FE `main` = `a2b7e74b` (13 Des 16:18). Jalankan `git fetch` dan `pull --ff-only` sebelum mulai.

## 4. Pembagian tugas

### 4.1 worker-data: tabel data **[IZIN: DDL di `dkss_dev`]**
1. Muat kedua GeoJSON ke tabel staging, lalu swap ke nama final (data kecil, satu sesi cukup):
   - `KAYU_OBIA_UJI_KANDIDAT` dengan kolom `id`, `kelas`, `label`, `skor`, `luas_m2`, `panjang_m`, `lebar_m`, `dndvi`, `jalan_id`, `tanggal_acuan`, `tanggal_kini`, `geom` (MultiPolygon, 4326);
   - `KAYU_OBIA_UJI_BUKAAN` dengan kolom serupa;
   - `jalan_id` diisi `s2_sarmiento_20261213`, untuk membedakan jalan berikutnya.
2. Buat indeks GiST pada `geom`, lalu `ANALYZE`.
3. Siapkan skrip di `dokumen/tugas<N>/`: `01_buat_staging.sql`, `02_muat.(sh|sql)` (`ogr2ogr` atau `psql \copy`; kredensial dari lingkungan), `03_swap.sql`, `99_rollback.sql` (hanya `DROP` dua tabel baru ini; dilarang menyentuh `*_lama`, `*_CADANGAN_*`, maupun `DESA_KAWASAN_BARU`), `qc.sql` (baca saja), dan README.
4. **QC (baca saja), syaratnya:**
   - jumlah baris 421 dan 956;
   - semua geometri `ST_IsValid` dan tidak kosong;
   - bbox berada di dalam AOI pada §2;
   - jumlah `luas_m2` sama dengan jumlah di berkas;
   - `luas_m2` cocok dengan `ST_Area(geom::geography)` dengan toleransi ≤ 1%.
5. Jangan bekerja pada 18:30–21:00 WIB.

### 4.2 worker-be: endpoint tile + identify
1. Tambah `KayuObiaUji.cs` (pola `KsdaePilotKk.cs`) dengan dua kode layer di daftar putih, `kandidat` dan `bukaan`:
   - Tile MVT `GET .../KayuObiaUji/{kode}/tile/{z}/{x}/{y}`, dengan atribut `id`, `kelas`, `skor`, `luas_m2`.
   - Identify `GET .../KayuObiaUji/{kode}/info?...` mengembalikan atribut lengkap ditambah teks tetap "Kandidat hasil uji OBIA Sentinel-2 10 m, belum diverifikasi".
2. Batasi akses ke peran Gakkum. Pakai mekanisme yang sudah ada; ACCESS_CONTROL harus fail-closed, yaitu 503 + `Retry-After` bila konfigurasi belum termuat. **[PERLU KONFIRMASI]**: cara membatasi layer per peran; cek apakah lewat permission menu, scope controller, atau atribut `web_service`.
3. Kode layer di luar daftar putih harus ditolak dengan 404 atau 400.
4. Tile kosong di luar AOI boleh, dengan cache pendek. Ini tidak boleh mengganggu cache overlay 600 MB.
5. Tes unit: daftar putih, SQL memakai `ST_AsMVT` dan `ST_TileEnvelope`, serta penolakan kode tak dikenal.
6. Tambahkan kasus `--smoke` bila memungkinkan: tile di dalam AOI pada zoom 12 harus > 0 byte. Ini sejalan dengan perketatan smoke tile 0 byte.
7. Gate: `dotnet test` hijau, lalu PR ke `feat/persetujuan`.

### 4.3 worker-fe: layer di Webgis
1. Tambah definisi layer `kayu-obia-kandidat` dan `kayu-obia-bukaan` di modul baru `src/lib/jagarimba/kayuObiaMvt.ts`, mengikuti pola `ksdaeMvt.ts` dengan daftar putih dan proxy `mvt-be:`.
2. Judul layer: "Kandidat tumpukan kayu (uji)" dan "Bukaan baru S2 (uji)". Di daftar layer ada tooltip ⓘ, bukan teks oranye/kuning: "Hasil uji OBIA Sentinel-2 (10 m), periode 2025 vs 2026, AOI PBPH Sarmiento. Kandidat, perlu verifikasi lapangan atau citra resolusi tinggi."
3. Simbol:
   - warna kandidat diwarnai bertingkat menurut `skor`;
   - jarak RGB ≥ 80 dari palet kerawanan, terbakar, dan overlay, sesuai tes palet di `karhutlaOverlayFilter.ts`;
   - bukaan baru berupa garis tepi tanpa isi.
4. Identify menampilkan `kelas`, `skor`, `luas_m2` (dalam ha; angka tanpa pembulatan berlebih), `panjang_m`, `lebar_m`, `dndvi`, dan teks "belum diverifikasi".
5. Zoom ke AOI memakai modal Zoom standar (`ModalZoomKerawanan`) bila ada tombol Zoom.
6. Layer **tidak** masuk kartu, rekap, ekspor Excel, maupun filter Kerawanan.
7. Gate: `npx tsc --noEmit`, `npm run lint`, dan `npm test` hijau, termasuk tes palet.

### 4.4 Katalog `web_service` **[IZIN: tulis ke DB prod/dev]**
Isi dua baris katalog sesuai pola KSDAE, dengan `Url` `mvt-be:` dan `Sublayer` info. Pemiliknya worker-data atau worker-be, ditentukan Lead. Siapkan SQL pembatalan yang hanya menghapus dua baris itu.

### 4.5 worker-dokumen: QA
1. QA konsistensi: jumlah fitur di tile/identify pada beberapa petak sama dengan tabel, dan tabel sama dengan berkas sumber.
2. Uji fungsional (worker-peta/Chrome): layer muncul hanya untuk peran Gakkum; peran lain tidak melihatnya dan endpoint menolak; identify memuat teks "belum diverifikasi"; tidak ada galat Console.
3. Catat di Obsidian `Apps/klhk-dss/` setelah rilis.

## 5. Rilis
Urutannya: PR → gate → Lead merge → build → **canary** → uji asap → swap. Swap hanya bila load < 16 dan tidak ada unggahan atau permintaan panjang berjalan. Rollback mengikuti tag `pre-karhutlaNN`. Tidak dirilis pada 18:30–21:00 WIB.

Urutan antar-worker: tabel (4.1) → BE (4.2) → katalog (4.4) → FE (4.3). FE boleh dikembangkan paralel dengan data tiruan.

## 6. Kriteria selesai
- Layer tampil di Webgis untuk peran Gakkum pada AOI Sarmiento; tile > 0 byte di dalam AOI.
- Identify menampilkan atribut dan teks "belum diverifikasi".
- Peran non-Gakkum tidak melihat layer, dan endpoint menolak.
- QC data lulus (§4.1), gate BE/FE hijau, uji asap lulus, QA tile = tabel = berkas OK.
- Rekap dan angka Kerawanan/Gakkum tidak berubah; `RawanVersiData` tidak ikut berubah.
- Rollback siap: tabel, katalog, dan image `pre-karhutlaNN`.

## 7. Risiko dan batasan
- Aturan OBIA belum disetel dan belum ada data latih. Angka "tumpukan kayu 228 ha" pada `ringkasan.json` **tidak boleh** ditampilkan sebagai fakta.
- Sentinel-2 10 m hanya untuk penapisan, bukan konfirmasi.
- Cakupannya satu AOI dan satu jalan. Jalan berikutnya perlu `jalan_id` baru, dan perlu keputusan apakah ditambahkan atau diganti.
- Pembatasan per peran belum dipastikan mekanismenya **[PERLU KONFIRMASI]**.
- Lokasi menu jangka panjang (GAKKUM atau EWS) baru diputuskan saat pilihan B.

## 8. Keputusan user (14 Des 2026)
1. **Disetujui:** DDL membuat dua tabel `KAYU_OBIA_UJI_*` di `dkss_dev` (§4.1).
2. **Disetujui:** menulis dua baris katalog `web_service` (§4.4).
3. **Peran yang boleh melihat layer: Gakkum dan Super Admin.** Ini berlaku untuk pembatasan endpoint BE (§4.2), uji per peran (§4.5), dan kriteria selesai (§6).

Skrip data sudah disiapkan di `D:\app\dss\tugas-kayu-obia-uji\` (README, QC, rollback). Pra-QC lokal: 421 dan 956 poligon valid, selisih luas +0,03%.
