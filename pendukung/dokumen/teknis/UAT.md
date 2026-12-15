# Rencana dan Skenario UAT, JAGA RIMBA DSS KLHK

Versi 1.0, 15 Des 2026. Disusun dari kode FE (`klhk-dss`, rute `src/app/jagarimba/...`, `src/lib/jagarimba/akses.ts`), kode BE (`klhk-dkss-be`, controller `Presentation/JAGA.RIMBA.API/Controllers/V1`), dan handover 7 serta 15 Des 2026. Tanda **[PERLU KONFIRMASI]** menandai hal yang belum dapat dipastikan dari kode.

## 1. Tujuan dan ruang lingkup

Tujuan: memastikan fitur utama JAGA RIMBA DSS berfungsi sesuai kebutuhan pengguna KLHK sebelum serah terima, dan angka yang tampil konsisten dengan sumbernya.

Dalam ruang lingkup:
- Login dan pembatasan akses berbasis peran/izin.
- Peta Interaktif (menu Beranda).
- Modul PKHL > Gakkum: tab Hotspot, Luas Karhutla GAKKUM, dan **Kerawanan** (filter, kartu, Zoom, daftar wilayah, Excel).
- Early Warning > **Tumpukan Kayu (OBIA)**: KPI, peta kluster/poligon, citra sebelum/sesudah.
- KSDAE (Kawasan Konservasi dan layer satwa di peta).
- Manajemen Akun dan Role.

Di luar ruang lingkup: modul PHL, PBPH, PS, PDASRH, Setjen, Itjen, BP2SDM; uji beban; uji keamanan penetrasi; aplikasi mobile SIPANTAU; kalibrasi model OBIA (hasil Tumpukan Kayu masih "sementara, belum diverifikasi", sehingga yang diuji adalah fungsi tampilan dan konsistensi angka, bukan akurasi deteksi).

## 2. Peran uji

| Kode | Peran | Hak yang diuji | Catatan |
|---|---|---|---|
| R1 | Dev | Semua menu, termasuk Tumpukan Kayu | Menurut handover, menu Tumpukan Kayu kini hanya untuk Dev dan Super Admin |
| R2 | Super Admin | Semua menu, Manajemen (izin `ADMIN.*`), Tumpukan Kayu | |
| R3 | EWS | Izin `EWS` (menu Early Warning) | Tumpukan Kayu hanya bila halamannya ada di menu peran (`AllowedRoutes`) |
| R4 | Pengguna Beranda/Gakkum (Viewer) | Izin `BERANDA`, menu PKHL | Nama peran persis **[PERLU KONFIRMASI]** |
| R5 | Pengguna tanpa izin ADMIN | Memastikan Manajemen tertutup | |
| R6 | Pengguna KSDAE | Menu Kawasan Konservasi | Nama peran **[PERLU KONFIRMASI]** |

Akun uji dibuat/diberikan pengelola. Kredensial tidak ditulis di dokumen ini; penguji menyimpannya di luar berkas.

## 3. Prasyarat

1. Lingkungan: FE `dss-fe` dan BE `dkss-api-dev` di server jagarimba (atau canary FE port 3001 / BE port 8094 bila disepakati). Alamat dan akun diberikan pengelola.
2. Peramban: Chrome versi terbaru; resolusi layar minimal 1366x768. Sambungan VPN KLHK aktif bila diperlukan.
3. Akun uji R1-R6 aktif dan sudah dicek dapat masuk.
4. Data: tabel kerawanan nasional (`RAWAN_KARHUTLA_2026_*`) terisi; data kandidat Tumpukan Kayu sudah termuat (muat ulang otomatis 04:30 WIB; handover 15 Des mencatat muat ulang 15 Des gagal karena kata sandi DB, jadi periksa dulu bahwa halaman Tumpukan Kayu tidak menampilkan "Belum ada data kandidat").
5. Layanan citra GPU (`kayu-citra.service`, port 8765) menyala untuk skenario citra sebelum/sesudah.
6. Angka acuan: penguji menyiapkan angka dari sumber (query DB atau berkas Excel acuan) untuk skenario pembandingan.
7. Penguji tidak mengubah data produksi di luar skenario Manajemen Akun; akun yang dibuat diberi awalan `uat-` dan dihapus setelah uji.

## 4. Kriteria lulus dan gagal

Tingkat keparahan temuan:
- **Kritis**: tidak bisa masuk, akses terbuka untuk peran yang tidak berhak, data/angka salah besar, halaman gagal total.
- **Mayor**: fitur utama tidak berjalan atau angka tidak konsisten antar tampilan (di atas toleransi).
- **Minor**: tampilan, teks, atau perilaku kecil yang tidak menghambat tujuan.

Aturan:
- Skenario **Lulus** bila semua hasil diharapkan terpenuhi.
- Skenario **Gagal** bila ada satu hasil diharapkan tidak terpenuhi; catat langkah, tangkapan layar, dan keparahan.
- **Blokir** bila tidak dapat dijalankan karena prasyarat tidak ada.
- Konsistensi angka: ringkasan versus detil versus sumber harus sama; selisih ≤ 0,5% untuk luas, selisih jumlah unit harus 0. Angka Kerawanan "Terbakar = Ya" harus identik dengan Gakkum pada basis potongan areal yang sama (toleransi ≤ 0,5%).
- UAT **diterima** bila: tidak ada temuan Kritis terbuka; skenario prioritas Tinggi lulus 100%; skenario prioritas Sedang lulus ≥ 90%; temuan Mayor yang tersisa punya rencana perbaikan yang disetujui; penanggung jawab KLHK menandatangani berita acara.

Prioritas: T = Tinggi, S = Sedang, R = Rendah.

## 5. Skenario per modul

Kolom **Hasil** diisi penguji: Lulus / Gagal / Blokir. Kolom **Catatan** diisi bebas (tanggal, penguji, nomor temuan).

### 5.1 Login dan akses (AKS)

| ID | Modul | Langkah | Hasil diharapkan | Peran | Prior. | Hasil | Catatan |
|---|---|---|---|---|---|---|---|
| UAT-001 | Login | Buka `/jagarimba/login`; isi Username dan Password yang benar; klik **Masuk** | Masuk berhasil; diarahkan ke halaman pertama yang diizinkan (Peta Interaktif bila punya izin `BERANDA`, selain itu menu pertama peran) | R1-R6 | T | | |
| UAT-002 | Login | Isi Username benar dan Password salah; klik **Masuk** | Login ditolak dengan pesan galat; tidak masuk; kata sandi tidak tampil di layar | R4 | T | | |
| UAT-003 | Login | Kosongkan Username atau Password; klik **Masuk** | Validasi form mencegah pengiriman atau pesan galat jelas | R4 | S | | |
| UAT-004 | Akses | Tanpa login, buka langsung `/jagarimba/map-interaktif` | Dialihkan ke halaman login; data peta tidak tampil | Tanpa login | T | | |
| UAT-005 | Akses | Login sebagai peran tanpa izin `ADMIN.MENU`; buka `/jagarimba/manajemen/menu` | Akses ditolak (halaman 403/pengalihan); menu Manajemen tidak tampil di navigasi | R5 | T | | |
| UAT-006 | Akses | Login sebagai peran tanpa izin `ANALISIS`; buka `/jagarimba/analisis` | Akses ditolak | R5 | S | | |
| UAT-007 | Akses | Login sebagai peran tanpa `ITJEN.AUDIT_LOG`; buka `/jagarimba/itjen-1-6` | Akses ditolak (halaman Audit Log dibatasi izin khusus) | R5 | S | | |
| UAT-008 | Logout | Setelah login, pilih keluar (logoff); tekan tombol Kembali peramban | Sesi berakhir; halaman terproteksi tidak terbuka lagi tanpa login. Letak tombol keluar **[PERLU KONFIRMASI]** | R4 | T | | |
| UAT-009 | Akses | Akses rute ujicoba `/jagarimba/tes` dan `/jagarimba/monev` | Keduanya ditolak untuk semua peran (aturan `syarat: () => false`) | R1 | R | | |

### 5.2 Peta Interaktif (PTA)

| ID | Modul | Langkah | Hasil diharapkan | Peran | Prior. | Hasil | Catatan |
|---|---|---|---|---|---|---|---|
| UAT-010 | Peta | Buka `/jagarimba/map-interaktif` | Peta dimuat tanpa galat; kontrol zoom dan daftar layer tampil | R4 | T | | |
| UAT-011 | Peta | Nyalakan dan matikan satu layer dari daftar layer; ubah zoom dan geser peta | Layer tampil/hilang sesuai pilihan; legenda sesuai | R4 | S | | |
| UAT-012 | Peta | Klik satu objek pada layer aktif (identify) | Panel info muncul dengan atribut objek; teks tampil sebagai teks (tanpa HTML mentah) | R4 | S | | |
| UAT-013 | Peta | Buka `/jagarimba/map-analisis` | Halaman terbuka untuk pemegang izin `BERANDA`; fungsi dasar peta berjalan. Isi fitur analisis **[PERLU KONFIRMASI]** | R4 | R | | |
| UAT-014 | Peta | Login sebagai peran tanpa izin `BERANDA`; buka `/jagarimba/map-interaktif` | Ditolak | R5 | T | | |

### 5.3 PKHL Gakkum, tab Kerawanan (KRW)

Menu: PKHL (`/jagarimba/gakum-1-1`), tab **Kerawanan**. Sub-tab: Ringkasan, Berulang, Wilayah, Kawasan, Perizinan, Infrastruktur Gambut.

| ID | Modul | Langkah | Hasil diharapkan | Peran | Prior. | Hasil | Catatan |
|---|---|---|---|---|---|---|---|
| UAT-020 | Kerawanan | Buka `/jagarimba/gakum-1-1`; klik tab **Kerawanan** | Peta kerawanan nasional dan tiga kartu KPI tampil; sub-tab Ringkasan aktif; tanpa galat | R4 | T | | |
| UAT-021 | Kerawanan | Pada grup "Kelas kerawanan", klik satu kelas | Peta hanya menampilkan kelas itu; angka kartu berubah; klik kelas yang sama lagi mengembalikan semua | R4 | T | | |
| UAT-022 | Kerawanan | Pada filter **Terbakar**, pilih Ya, lalu pilih **Tahun terbakar** | Peta dan angka hanya areal yang beririsan areal karhutla; muncul chip filter Terbakar | R4 | T | | |
| UAT-023 | Kerawanan | Klik **Hapus filter Terbakar** (ikon x pada chip) | Filter terlepas; angka kembali ke nilai sebelum filter | R4 | S | | |
| UAT-024 | Kerawanan | Pilih filter wilayah (provinsi lalu kabupaten/desa; ketik minimal 2 huruf di "Cari desa") | Peta dan KPI menyempit ke wilayah; chip "Filter wilayah aktif" tampil; tombol hapus pada chip bekerja | R4 | T | | |
| UAT-025 | Kerawanan | Klik angka pada kartu "Jumlah unit" | Modal Daftar Wilayah terbuka (atau pindah ke sub-tab Wilayah) dengan daftar yang jumlahnya sama dengan angka kartu | R4 | T | | |
| UAT-026 | Kerawanan | Pada daftar wilayah, klik **Zoom** di satu baris | Peta diperbesar ke wilayah itu (tooltip "Perbesar peta ke wilayah ini"); batas wilayah tersorot | R4 | T | | |
| UAT-027 | Kerawanan | Buka modal Zoom Kerawanan; ganti peta dasar; nyalakan layer Sekat, Sumur Bor, dan Kanal | Peta modal terpisah, peta utama tidak bergeser; layer tambahan tampil dengan legenda | R4 | S | | |
| UAT-028 | Kerawanan | Pada daftar level desa, periksa kolom **Perizinan**; arahkan kursor ke "+N izin lain" | Menampilkan 3 izin terluas (jenis, pemegang, luas) dan "+N izin lain"; tooltip memuat daftar lengkap. Izin SAWIT/Perhutani/RHL tampil tanpa nama pemegang | R4 | S | | |
| UAT-029 | Kerawanan | Pada daftar wilayah, klik **Unduh CSV** | Berkas CSV terunduh; isi baris sama dengan daftar di layar; kolom perizinan memuat hingga 100 izin | R4 | S | | |
| UAT-030 | Kerawanan | Klik **Export Excel** dengan beberapa filter aktif | Tombol berubah "Menyiapkan Excel…", lalu berkas Excel terunduh (7 sheet) yang isinya mengikuti SEMUA filter aktif; angka sheet ringkasan sama dengan kartu di layar | R4 | T | | |
| UAT-031 | Kerawanan | Buka sub-tab Wilayah, Kawasan, dan Perizinan bergantian | Setiap sub-tab memuat tabel/ringkasan tanpa galat; total luas tiap sub-tab konsisten dengan sub-tab Ringkasan pada filter yang sama (selisih ≤ 0,5%) | R4 | T | | |
| UAT-032 | Kerawanan | Buka sub-tab Infrastruktur Gambut; nyalakan layer sekat/sumur; klik **Export Excel** | Titik dan poligon tampil di peta; Excel 5 sheet terunduh sesuai filter tab | R4 | S | | |
| UAT-033 | Kerawanan | Buka sub-tab Berulang; ubah periode; nyalakan layer HGU; klik satu objek HGU | Ringkasan berulang berubah sesuai periode; info HGU tampil; tombol Tutup menutup info | R4 | S | | |
| UAT-034 | Kerawanan | Bandingkan angka Kerawanan dengan filter Terbakar=Ya (tahun T) terhadap tab Luas Karhutla GAKKUM tahun T | Luas identik pada basis potongan areal yang sama; selisih ≤ 0,5% | R4 | T | | |

### 5.4 PKHL Gakkum, tab lain (GKM)

| ID | Modul | Langkah | Hasil diharapkan | Peran | Prior. | Hasil | Catatan |
|---|---|---|---|---|---|---|---|
| UAT-040 | Gakkum | Buka tab **Laporan Harian Hotspot** | Laporan tampil untuk tanggal terbaru tanpa galat | R4 | S | | |
| UAT-041 | Gakkum | Buka tab **Laporan Mingguan Hotspot** | Laporan mingguan tampil; tombol PDF (bila ada) menghasilkan berkas | R4 | S | | |
| UAT-042 | Gakkum | Buka tab **Summary Hotspot** dan **Sebaran Hotspot** | Ringkasan dan sebaran memuat; total di Summary sama dengan jumlah di Sebaran untuk periode sama | R4 | T | | |
| UAT-043 | Gakkum | Buka tab **Marker Hotspot**; klik satu titik | Marker tampil di peta; klik menampilkan atribut titik | R4 | S | | |
| UAT-044 | Gakkum | Buka tab **Luas Karhutla GAKKUM**; ubah periode dan filter; buka rekap dan detil | Angka ringkasan sama dengan jumlah baris detil; sesuai sumber (uji sampel) | R4 | T | | |
| UAT-045 | Gakkum | Buka tab **Analisis Hotspot** dan **Luas Kebakaran** | Kedua tab memuat tanpa galat; grafik dan tabel terisi | R4 | R | | |

### 5.5 Early Warning, Tumpukan Kayu (TKY)

Rute: `/jagarimba/early-warning/tumpukan-kayu`. Syarat: izin `EWS` dan halaman ada di menu peran.

| ID | Modul | Langkah | Hasil diharapkan | Peran | Prior. | Hasil | Catatan |
|---|---|---|---|---|---|---|---|
| UAT-050 | Tumpukan Kayu | Login Dev/Super Admin; buka menu Early Warning > Tumpukan Kayu | Halaman "Tumpukan Kayu (OBIA)" terbuka; lencana "Hasil sementara - belum diverifikasi" dan catatan "Sumatra, di dalam kawasan hutan" tampil | R1, R2 | T | | |
| UAT-051 | Tumpukan Kayu | Login peran EWS yang halamannya tidak ada di menu; buka rute langsung | Akses ditolak (EWS saja tidak cukup) | R3 | T | | |
| UAT-052 | Tumpukan Kayu | Login peran tanpa izin EWS; buka rute | Akses ditolak | R4 | T | | |
| UAT-053 | Tumpukan Kayu | Amati empat KPI: Kandidat, Luas total (ha), Di dalam PBPH, Sel analisis | Keempat KPI terisi angka format Indonesia; "Di dalam PBPH" menampilkan persen dari kandidat; angka Kandidat sama dengan jumlah baris tabel provinsi | R1 | T | | |
| UAT-054 | Tumpukan Kayu | Periksa kartu **Periode citra** | Citra acuan, citra kini, citra terakhir, dan tanggal data dimuat terisi dan masuk akal (musim kemarau yang sama) | R1 | S | | |
| UAT-055 | Tumpukan Kayu | Periksa tabel Sebaran per provinsi, per fungsi kawasan, dan 10 kabupaten teratas | Jumlah per tabel menjumlah ke total kandidat (selisih 0); kolom persen benar; angka cocok dengan query DB sampel | R1 | T | | |
| UAT-056 | Tumpukan Kayu | Pada peta, zoom keluar (jauh) | Tampil kluster lingkaran berangka (jumlah kandidat); legenda "Kluster kandidat" tampil | R1 | T | | |
| UAT-057 | Tumpukan Kayu | Zoom mendekat hingga mulai zoom 11; klik satu poligon | Poligon kandidat bertingkat skor tampil; klik menampilkan panel info dengan atribut (17 atribut) | R1 | T | | |
| UAT-058 | Tumpukan Kayu | Klik kluster | Peta memperbesar ke titik kluster | R1 | S | | |
| UAT-059 | Tumpukan Kayu | Pada tabel kandidat skor tertinggi, klik **Lihat di peta** pada satu baris | Peta berpindah ke koordinat baris itu; poligon kandidat terlihat | R1 | S | | |
| UAT-060 | Tumpukan Kayu | Pilih "Citra Sentinel-2" = Sebelum (Mei-Nov 2025), lalu Sesudah (Mei-Nov 2026) | Citra komposit tampil bergantian; zoom citra bekerja; poligon kandidat disamarkan saat citra aktif | R1 | T | | |
| UAT-061 | Tumpukan Kayu | Pilih mode Bandingkan; geser garis tengah | Kiri = sebelum (2025), kanan = sesudah (2026); penggeser berfungsi | R1 | T | | |
| UAT-062 | Tumpukan Kayu | Ganti peta dasar (Citra + label, Citra, Topografi) | Peta dasar berganti tanpa kehilangan layer kandidat | R1 | R | | |
| UAT-063 | Tumpukan Kayu | Simulasikan data belum ada (bila memungkinkan di lingkungan uji) atau bila muncul | Muncul "Belum ada data kandidat" dengan pesan, bukan layar kosong/galat; pada galat jaringan tampil "Ringkasan kandidat gagal dimuat" dan tombol coba lagi bekerja | R1 | S | | |

### 5.6 KSDAE (KSD)

| ID | Modul | Langkah | Hasil diharapkan | Peran | Prior. | Hasil | Catatan |
|---|---|---|---|---|---|---|---|
| UAT-070 | KSDAE | Buka menu Kawasan Konservasi (`/jagarimba/ksdae-1`) | Halaman dengan tab Data terbuka; tabel memuat data | R6 | T | | |
| UAT-071 | KSDAE | Ubah "Jumlah Tampilan" (10/50/100/1000) dan paginasi | Jumlah baris mengikuti pilihan; paginasi benar | R6 | S | | |
| UAT-072 | KSDAE | Di Peta Interaktif, nyalakan layer satwa (Lanskap Harimau; Kantong dan Koridor Gajah) | Layer tampil dengan legenda (mis. Gajah Sumatera, Gajah Kalimantan); klik objek menampilkan atribut. Letak layer di daftar peta **[PERLU KONFIRMASI]** | R4, R6 | S | | |
| UAT-073 | KSDAE | Zoom ke z5-8 pada layer harimau | Layer tetap tampil; catat waktu muat (handover mencatat 4-9 detik, optimasi belum dikerjakan) | R4 | R | | |

### 5.7 Manajemen akun dan role (USR)

Rute: `/jagarimba/manajemen/user-management` (judul "Manajemen Akun", tab Akun dan Role). Aksi tambah/kunci/aktif/hapus hanya untuk izin `ADMIN.USER`.

| ID | Modul | Langkah | Hasil diharapkan | Peran | Prior. | Hasil | Catatan |
|---|---|---|---|---|---|---|---|
| UAT-080 | Pengguna | Buka Manajemen > Manajemen Akun, tab **Akun** | Daftar akun tampil; kotak **Cari** dan "Jumlah Tampilan" bekerja | R2 | T | | |
| UAT-081 | Pengguna | Klik **Tambah Akun**; isi data akun uji `uat-...` dan pilih role; simpan | Akun baru muncul di daftar; dapat login dengan akun itu | R2 | T | | |
| UAT-082 | Pengguna | Klik **Lihat** pada akun uji; ubah data (edit info); simpan | Perubahan tersimpan dan tampil kembali | R2 | S | | |
| UAT-083 | Pengguna | Pada akun uji pilih **Kunci Akun**; coba login dengan akun itu; lalu **Aktifkan Akun** | Akun terkunci tidak bisa login; setelah diaktifkan bisa login | R2 | T | | |
| UAT-084 | Pengguna | Reset kata sandi akun uji (bila tombolnya ada); login dengan sandi baru | Sandi lama tidak berlaku; sandi baru berlaku. Letak tombol **[PERLU KONFIRMASI]** | R2 | S | | |
| UAT-085 | Pengguna | Hapus akun uji: klik hapus, lalu **Ya, Hapus Akun** pada konfirmasi (uji juga **Tidak, Batal**) | Batal tidak menghapus; konfirmasi menghapus akun dari daftar | R2 | S | | |
| UAT-086 | Pengguna | Tab **Role**: **Tambah Role** uji, atur izin/menu, simpan; login dengan akun ber-role itu | Menu dan akses akun sesuai izin role (menu yang tidak diberikan tertutup); setelah selesai hapus role (**Ya, Hapus Role**) | R2 | T | | |
| UAT-087 | Pengguna | Login peran tanpa `ADMIN.USER`; buka halaman manajemen akun | Tombol tambah/kunci/hapus tidak tersedia atau server menolak (403); perubahan tidak tersimpan | R5 | T | | |
| UAT-088 | Pengguna | Ubah menu role akun uji (tambah halaman Tumpukan Kayu ke menu role EWS uji); login ulang | Menu Tumpukan Kayu muncul dan halaman terbuka; setelah dihapus dari menu, akses ditolak. Cache izin sampai 5 menit **[PERLU KONFIRMASI]** | R2, R3 | S | | |

## 6. Ringkasan jumlah skenario

| Modul | Jumlah |
|---|---|
| Login dan akses | 9 |
| Peta Interaktif | 5 |
| Kerawanan | 15 |
| Gakkum (tab lain) | 6 |
| Tumpukan Kayu | 14 |
| KSDAE | 4 |
| Manajemen akun dan role | 9 |
| **Total** | **62** |

## 7. Butir [PERLU KONFIRMASI]

1. Nama peran persis untuk R4 (Viewer Beranda/Gakkum) dan R6 (KSDAE), serta daftar akun uji.
2. Letak tombol keluar (logoff) dan tombol reset kata sandi di antarmuka.
3. Isi fungsi `/jagarimba/map-analisis`.
4. Letak layer satwa KSDAE pada daftar layer Peta Interaktif.
5. Rute persis Manajemen Akun (`/jagarimba/manajemen/user-management`) dan nama menunya di navigasi.
6. Peran akun pimpinan untuk menu Tumpukan Kayu (handover: kini hanya Dev dan Super Admin).
7. Lama cache izin setelah perubahan role (kode BE menyebut cache 5 menit; perilaku yang dapat diterima pengguna belum disepakati).
8. Batas toleransi dan angka acuan resmi dari KLHK untuk uji konsistensi.

## 8. Pelaksanaan dan persetujuan

| Tahap | Keterangan |
|---|---|
| Persiapan | Akun, data acuan, dan lingkungan siap (bagian 3) |
| Eksekusi | Penguji mengisi kolom Hasil dan Catatan; temuan dicatat dengan tangkapan layar |
| Perbaikan | Tim pengembang memperbaiki temuan Kritis dan Mayor; uji ulang skenario terkait |
| Penutupan | Rekap hasil; berita acara ditandatangani |

| Peran | Nama | Tanda tangan | Tanggal |
|---|---|---|---|
| Penanggung jawab KLHK | | | |
| Pengembang | | | |
| Penguji | | | |
