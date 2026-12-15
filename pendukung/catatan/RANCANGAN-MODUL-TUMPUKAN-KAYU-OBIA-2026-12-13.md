# Rancangan Modul Deteksi Penumpukan Kayu (OBIA + GPU)

Tanggal: 13 Desember 2026. Status: usulan, menunggu persetujuan.

## Keputusan user
- **Citra:** campuran. Sentinel-2 (10 m) dipakai untuk menapis lokasi, citra resolusi sangat tinggi (≤3 m, VHR) atau drone untuk memastikan.
- **Input:** keduanya.
  - Sentinel-2 diunduh otomatis, seperti EWS.
  - Citra VHR atau drone diunggah user dalam bentuk GeoTIFF.
- **Data latih:** belum ada.
  - Fase 1 memakai OBIA berbasis aturan yang bisa disetel, ditambah verifikasi user.
  - Hasil verifikasi menjadi bahan latih untuk fase 2.

## Kondisi yang ditemukan (pemetaan EWS, 13 Des)
- **EWS devegetasi Sentinel** ada di `jagarimba:/home/ipsdh/ews_devegetasi`.
  - Susunannya FastAPI + Celery + Redis + PostGIS, dengan halaman `/ews/` sendiri dan auth memakai token JAGA RIMBA.
  - Di prod hanya `api-ews`, `db`, dan `redis` yang hidup. Worker dan beat tidak berjalan, dan data terakhir 15 Nov 2026.
  - FE Next.js belum memakai `/ews/v2`.
- **Dasbor EWS di FE/BE .NET** hanya membaca `landsat_summary*`/`sentinel_summary*`. Pipeline Landsat lama memakai Hangfire, lalu Flask `dkss-classification` (HTTP sinkron), dan jadwalnya mati.
- **Server GPU:** L40S 46 GB, 32 core, RAM 121 GB, `/data` bebas 801 GB, ada `venv-gpu` (torch + rasterio).
  - Belum ada Docker, Redis, layanan API, cuCIM, scikit-image, atau OpenCV.
  - VRAM sedang dipakai training forecast_fire sampai ±17 Des.

## Arsitektur usulan
```
FE Next.js (halaman baru, izin TUMPUKAN_KAYU)
  -> nginx /kayu/ -> FastAPI "api-kayu" di jagarimba (auth token JAGA RIMBA, pola ews_devegetasi)
       - POST /v1/unggah (GeoTIFF VHR/drone, simpan di MinIO/disk) -> job antre
       - POST /v1/job (AOI + tanggal -> penapisan Sentinel-2)
       - GET  /v1/job/{id}, /v1/kandidat (GeoJSON, kursor), /v1/ringkasan, /v1/tile/{z}/{x}/{y}.png
       - POST /v1/kandidat/{id}/verifikasi (benar/salah/ragu + catatan) -> bahan latih
  PostGIS milik modul (bukan DB DKSS); tabel job, citra, segmen, kandidat, verifikasi, aturan
  -> antrean job: tabel job di PostGIS (SELECT ... FOR UPDATE SKIP LOCKED)
Worker GPU di server GPU (systemd, venv-gpu)
  - menarik job lewat HTTPS ke api-kayu (token layanan); Redis tidak dibuka ke jaringan
  - mengunduh citra -> OBIA di GPU -> mengunggah hasil (GeoJSON + cuplikan PNG)
  - batas VRAM per job; menunggu bila GPU penuh (training forecast_fire)
```
Alasan worker menarik job: server GPU tidak perlu membuka port, dan Redis tidak perlu terbuka ke jaringan. Ini sejalan dengan temuan Redis 6379 yang terbuka di 0.0.0.0.

## Algoritma OBIA (fase 1, berbasis aturan)
**Tahap A: penapisan Sentinel-2 (otomatis, per AOI/sel 0,5°)**
1. Ambil COG L2A dari STAC (dipakai ulang dari `katalog.py`/`pembaca.py` EWS) dan buang awan memakai SCL.
2. Hitung indeks di GPU (torch): NDVI, NBR, BSI, dan kecerahan. Bandingkan dengan komposit acuan untuk mencari bukaan baru di dalam masker hutan.
3. Segmentasi: SLIC di GPU (implementasi torch) pada stack band.
4. Untuk tiap objek, hitung fitur:
   - spektral: rata-rata dan sebaran band;
   - tekstur: GLCM dan varians lokal;
   - bentuk: luas, rasio bentuk, dan kekompakan;
   - konteks: jarak ke jalan/sungai dan ke tepi hutan.
5. Terapkan aturan "bukaan + tanah terbuka + dekat jalan". Hasilnya **kandidat lokasi** TPn/TPK dengan skor, yang lalu disarankan untuk dicek dengan citra VHR.

**Tahap B: konfirmasi VHR/drone (unggahan)**
1. Normalisasi: proyeksi ulang ke UTM, resample ke resolusi asli, lalu potong per tile 2048 px dengan tumpang tindih.
2. Segmentasi multiskala di GPU memakai SLIC dan penggabungan wilayah (region merging) berdasarkan kemiripan spektral dan tekstur.
3. Fitur objek dihitung di GPU:
   - kecerahan dan rasio RGB/NIR;
   - tekstur arah (Gabor/gradien) untuk pola garis batang kayu yang sejajar;
   - persegi panjang, elongasi, dan luas 20–5.000 m²;
   - konteks berupa kedekatan dengan bukaan dan jalan sarad.
4. Klasifikasi memakai aturan yang ambangnya disimpan di DB (tabel `aturan`) supaya bisa disetel tanpa deploy. Kelas: tumpukan kayu, tanah terbuka, vegetasi, bangunan/atap, air, dan awan/bayangan.
5. Objek bertetangga sekelas digabung, lalu dibuat poligon. Hasilnya diberi skor keyakinan dan dicatat luas serta perkiraan panjang tumpukan.

**Fase 2 (setelah ada ±300+ verifikasi):** latih Random Forest/XGBoost (GPU) di atas fitur objek yang sama. Aturan tetap dipakai sebagai cadangan.

## Tampilan FE
- Halaman baru, misalnya **GAKKUM › Tumpukan Kayu (OBIA)** atau **EWS › Tumpukan Kayu**. Lokasinya perlu keputusan user.
- **Tab Penapisan:** pilih AOI (wilayah atau gambar poligon) dan rentang tanggal, jalankan, lalu lihat kandidat di peta. Pola peta dan filter mengikuti peta Kerawanan.
- **Tab Unggah citra:** unggah GeoTIFF dan lihat progres job; hasilnya poligon tumpukan kayu di atas citra (tile).
- **Tab Hasil:** tabel kandidat (wilayah, luas, skor, status verifikasi), verifikasi benar/salah, dan unduh SHP/GeoJSON/Excel. Angka ditampilkan tanpa pembulatan.
- **Riwayat job** beserta status: antre, berjalan, selesai, gagal.

## Rencana kerja
| Fase | Isi | Perkiraan |
|---|---|---|
| 0 | Prototipe OBIA di server GPU (CPU dulu bila VRAM penuh) pada 2–3 contoh citra; pasang scikit-image/opencv di venv terpisah | 2–3 hari |
| 1a | Layanan `kayu_obia`: api-kayu + PostGIS + antrean tabel di jagarimba, worker GPU penarik job, tes | 4–5 hari |
| 1b | FE: halaman, izin, peta, unggah, tabel, verifikasi; migrasi menu/permission di DB DKSS (perlu konfirmasi user karena menulis ke prod) | 3–4 hari |
| 1c | Rilis canary, uji dengan citra nyata, penyetelan aturan | 2 hari |
| 2 | Klasifikasi terlatih dari hasil verifikasi | setelah data cukup |

## Risiko
- **Akurasi Sentinel-2 10 m terbatas** untuk tumpukan kecil. Sentinel-2 hanya menapis lokasi, bukan memastikan.
- **Tanpa data latih**, aturan fase 1 perlu disetel dengan contoh nyata. Butuh 2–3 citra VHR atau drone yang memuat tumpukan kayu.
- **GPU dipakai bersama forecast_fire.** Worker harus menunggu atau mengalah. Uji GPU penuh baru bisa dilakukan setelah training selesai (±17 Des).
- **Konektivitas server GPU ↔ jagarimba** (HTTPS) perlu dicek, begitu pula aturan firewall.
- **Penyimpanan citra unggahan.** Ukuran per citra bisa beberapa GB, jadi perlu kuota dan masa simpan.
