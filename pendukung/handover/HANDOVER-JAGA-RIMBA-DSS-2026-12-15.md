# Handover JAGA RIMBA DSS, 15 Des 2026

Pelengkap `HANDOVER-JAGA-RIMBA-DSS-2026-12-07.md` (gambaran proyek, aturan baku, tabel data, prosedur rilis tetap berlaku). Dokumen ini memuat pekerjaan 8–15 Des 2026 dan keadaan terakhir, untuk dilanjutkan dari mesin lain (Mac). Dibuat oleh worker-data. **Tanpa kata sandi, token, atau string koneksi.**

## 1. Yang perlu disiapkan di mesin baru

| Hal | Keterangan |
|---|---|
| Repo FE | `AbeLegend/klhk-dss`, cabang `main` |
| Repo BE | `yogichandras/klhk-dkss-be`, cabang kerja `feat/persetujuan` |
| Repo OBIA + pendukung | `kayu_obia` (commit lokal `982d5e4` di `D:\app\dss\kayu_obia`); **belum punya remote**, lihat §7 |
| `.env` BE | tidak ada di git; minta dari pengelola. Kunci: `SSH_LOGIN_*`, `Host_DB`/`Port_DB`/`Database`/`Username`/`Password`, `host_gpu`/`user_gpu`/`pass_gpu`/`port_gpu`, `host_NAS`/`port_NAS`/`Mount_Path_NAS`/`Share_NAS_CITRA`/`user_NAS`/`pass_NAS`, `REDIS_*` |
| Kunci SSH | kunci `id_ed25519` mesin ini terdaftar di server jagarimba, server GPU, dan GitHub `hannymahfuz`; mesin baru perlu kuncinya sendiri didaftarkan |
| VPN | FortiClient ke jaringan 172.16.x.x. Di Windows Server sering putus tiap beberapa menit; jalankan pekerjaan panjang dengan `setsid nohup` di server |
| Agen Claude Code | salin `pendukung/claude-agents/*.md` ke `<akar kerja>/.claude/agents/` (lead, worker-be, worker-fe, worker-data, worker-dokumen, worker-peta, penjaga-proyek) |

Jalur di skrip memakai `D:\app\dss` atau `/d/app/dss`; sesuaikan di Mac.

## 2. Server

| Server | Alamat | Peran |
|---|---|---|
| jagarimba (sipantau) | 172.16.3.106 | Docker: `dkss-api-dev` (BE live), `dkss-api`, `dss-fe` (FE live), PostgreSQL 17 `dkss_dev` port 8057; pekerja unduhan Sentinel kedua |
| GPU | 172.16.3.161 | `/data/kayu_obia` (kode di `kode/`, venv `.venv`, `status.sqlite`, `komposit/`, `citra/`, `keluaran/`); tanpa Docker; GPU 46 GB |
| NAS Synology | 172.16.3.134 | folder bersama `DATA CITRA BIN` (citra Vantor, 10 TB, terpakai 4,4 TB) |

Akses DB: `docker run --network host postgis/postgis:17-3.5 psql` di jagarimba, kata sandi lewat stdin dari `.env` (`Username`/`Password`), jangan dicetak.

## 3. Yang live per 15 Des 2026

| Komponen | Versi | Rollback |
|---|---|---|
| BE `dkss-api-dev` | image `dkss-api-dev:desaizin-20261215` (commit `8f8ed918`) | `dkss-api-dev:pre-desaizin-20261215`; sebelumnya `pre-citra-20261215`, `pre-kluster-20261214` |
| FE `dss-fe` | commit `8e27b942` | `dss-fe:pre-desaizin-20261215`; sebelumnya `pre-citra-20261215`, `pre-petakayu-20261214` |

Skrip rilis di server jagarimba: `~/.be-<tag>.sh build|canary|swap` (canary port 8094 + uji asap) dan `~/.fe-<tag>.sh build|canary|swap` (canary port 3001). Skrip terakhir: `~/.be-desaizin.sh`, `~/.fe-desaizin.sh`; buat tag baru dengan `sed` dari skrip terakhir. Selalu canary dulu, lalu swap.

Gerbang tes: BE `dotnet test` (3.029 lulus; 1 gagal lama `AkpsRnrCheckTests.Shp_EntriAnehDiabaikan_EkstensiBesarDiterima` sejak `d08a48a4`, bukan dari pekerjaan ini). FE `npx vitest run` (tes kinerja `kerawanan-excel` sesekali gagal saat CPU sibuk; lulus bila dijalankan sendiri).

## 4. Pekerjaan 8–15 Des

### 4.1 Modul Tumpukan Kayu (OBIA Sentinel-2)
- Halaman `/jagarimba/early-warning/tumpukan-kayu` (hanya izin EWS; menu untuk peran Dev dan Super Admin): KPI, periode citra, tabel, peta kluster (z4–9) dan poligon (z≥10), klik info 17 atribut.
- Citra sebelum (2025) / sesudah (2026) / bandingkan (geser): layanan petak di GPU port 8765 (`kayu_obia/citra.py`, unit systemd pengguna `kayu-citra.service`, pratinjau tiap jam `kayu-citra-pratinjau.timer`); BE meneruskan lewat `KayuObiaUji/citra/{periode}/{z}/{x}/{y}` (env `KAYU_OBIA_CITRA_URL`); FE lewat `/peta-kayu-citra/...`.
- BE: `KayuObiaUji.cs`, `KayuObiaRingkasan.cs`, `KayuObiaCitra.cs`, `KayuObiaUjiController`. FE: `src/screens/(jagarimba)/(earlywarning)/tumpukan-kayu/`, `src/lib/jagarimba/tumpukanKayuPeta.ts`, `src/utils/kayuObiaRingkasan.ts`.
- Unduhan komposit (15 Des 10:49 WIB): Sumatra 259/512 (50,6%), Kalimantan 195/450 (43,3%, dijeda), nasional 454/2.258 (20,1%). Analisis: Sumatra 126 sel, Kalimantan 97 sel selesai. Timer harian `kayu-harian.timer` 02:00 WIB.
- Muat ke DB: `tugas-kayu-sumatra/muat-jagarimba/` (staging → swap atomik, QC, rollback, `06_bersih_pra.sql` menyisakan 2 tabel PRA). Cron jagarimba 04:30 WIB (`muat-ulang.sh`).

### 4.2 Kolom Perizinan di daftar desa Kerawanan (15 Des)
- BE `KarhutlaRawanNasionalDaftarWilayah.cs`: level desa mengirim `Perizinan` (jenis, nama pemegang, luas; maks 20, CSV 100), `JumlahPerizinan`, `PerizinanTersedia`; sumber `RAWAN_KARHUTLA_2026_IZIN_IRISAN` × `RAWAN_KARHUTLA_2026_REF_IZIN`; mengikuti filter jenis izin dan kelas. SAWIT/Perhutani/RHL dilebur tanpa nama.
- FE `modalDaftarWilayah.tsx`, `karhutlaKerawananDaftarWilayah.ts`: 3 izin terluas + "+N izin lain", tooltip daftar lengkap.
- Tidak ada perubahan skema DB.

### 4.3 Lain-lain
- Layer satwa KSDAE (Lanskap Harimau, Kantong dan Koridor Gajah): `tugas-ksdae-satwa/`, BE `KsdaePilotKk`.
- SIPANTAU pindah `/posko` → `/sipantau` (11 Des); APK mobile baru belum dibangun.
- Agen `penjaga-proyek` + Excel pengawasan terhadap KAK: `dss/dokumen/output/pengawasan/PENGAWASAN-PROYEK-JAGA-RIMBA.xlsx`, `buat_pengawasan.py`, `laporan-2026-12-15.md`. Capaian awal ±34% dari 74 butir; pembaruan siang oleh sesi lain mencatat 39,7% (lihat laporan). Kesenjangan terbesar: dokumen Roadmap, UML/DFD/ERD, UAT, pelatihan, video, citra NICFI/Gaofen.

## 5. NAS dan citra Vantor (15 Des)

| Server | Cara mount | Catatan |
|---|---|---|
| jagarimba | volume Docker `citra_bin` (NFS v3, hanya-baca): `-v citra_bin:/mnt/citra_bin:ro` | tanpa sudo; batalkan dengan `docker volume rm citra_bin` |
| GPU | NFS v3 hanya-baca ke `/mnt/.citra_bin_nfs` (hanya root), lalu `bindfs` ke `/mnt/citra_bin` (terbaca `dev-ai`) | paket `nfs-common` dan `bindfs` dipasang; dua baris di `/etc/fstab` (`nofail`); cadangan `/etc/fstab.sebelum-citra-bin-20261215`; nyala ulang server belum diuji |

- NAS mengizinkan NFS untuk 172.16.3.106 dan 172.16.3.161; hanya root yang dipetakan (itu sebabnya ada `bindfs` di GPU).
- Akun `user_NAS`/`pass_NAS` di `.env` **ditolak** NAS (SMB dan antarmuka web).
- Isi: 223 pesanan / 229 produk Maxar/Vantor (bukan Planet), pansharpened 4 band (B, G, R, NIR) 16 bit, resolusi 0,31–1,23 m (median 0,40 m), 5.506 GB. Wilayah: Aceh 39.336 km², Sumatera Utara 18.646, Sumatera Barat 15.954, sedikit Riau/Jambi/Bengkulu; luas unik 75.630 km². Rekaman 2016–2026 (215 produk dari 2024–2026). Terekam ≥ 2 tanggal: 26.012 km² (34%). Rincian: GPU `/data/kayu_obia/keluaran/cakupan_citra_bin.csv`.
- Kecepatan baca dari GPU: 103 MB/dtk; jendela 4.096 px × 4 band 2 dtk.

### Uji OBIA pada Vantor
- Profil `vhr` (`kayu_obia/konfigurasi/vhr.yaml`, `kayu_obia/vhr.py`) dijalankan pada 3 potongan 2,4 × 2,4 km (skrip `skrip/vantor/`; hasil di GPU `/data/kayu_obia/keluaran/vantor_uji`).
- Hasil: 801 poligon di satu potongan (deteksi palsu di gosong pasir sungai, larik tanam, tepi ladang), 0 di dua lainnya. **Profil `vhr` belum layak**: ambangnya dari citra sintetis.
- Tiga kandidat Sentinel berskor tertinggi di area itu jatuh di kebun/sawah, bukan area tebangan (indikasi positif palsu; tanggal citra tidak sama, jadi belum bukti kuat).
- Lanjutan: butuh contoh lokasi tumpukan kayu/TPK nyata untuk kalibrasi, batasi ke PBPH/kawasan hutan, dan GPU (CPU ±12,5 dtk/km²; seluruh cakupan ±260 jam).
- Jangan menaruh hasil di `/data/kayu_obia/tmp`: dibersihkan otomatis oleh pekerja unduhan.

## 6. Masalah terbuka

| P | Masalah | Keadaan | Langkah |
|---|---|---|---|
| P1 | Muat ulang kandidat 04:30 WIB gagal 15 Des | kata sandi di `~/.pgpass_kayu` (jagarimba) ditolak untuk `dkss_owner`; data halaman Tumpukan Kayu belum diperbarui | perbarui berkas itu dengan kata sandi yang berlaku (mode 600), jalankan `muat-ulang.sh` |
| P1 | Isi `~/.pgpass_kayu` sempat tercetak di keluaran sesi worker-data | kata sandi itu sudah ditolak server | ganti bila masih dipakai di tempat lain |
| P1 | Kalibrasi OBIA Vantor | lihat §5 | minta contoh lokasi dari user |
| P2 | GPU penuh | pelatihan `forecast_fire` (PID 118988, sejak 10 Des) memakai 44,5/46 GB; jangan dihentikan tanpa izin | jadwalkan OBIA setelah selesai, atau CPU |
| P2 | 9 unduhan Sumatra gagal | galat baca S3 (sebagian besar dari pekerja jagarimba) | ulangi; pertimbangkan pindah antrean ke GPU |
| P2 | Uji tampilan dengan login | citra sebelum/sesudah dan kolom Perizinan belum dilihat di peramban dengan akun | uji Chrome |
| P2 | `tgl_terdeteksi` data lama = tanggal proses | semua status masih BARU | terisi benar setelah analisis harian berikutnya |
| P2 | Tes BE AKPS gagal | sejak `d08a48a4` | worker-be |
| P3 | Penjaga-proyek sebagai subagent | hanya bisa diluncurkan dari sesi induk (`dss-server`/Lead), bukan dari worker | jalankan dari sesi Lead |
| P3 | Optimasi tile harimau z5–8 (4–9 dtk) | belum | tabel versi sederhana |

## 7. Keputusan yang menunggu user

1. Repositori GitHub untuk `kayu_obia` (belum ada; buat kosong di akun `hannymahfuz`, lalu `git remote add origin ... && git push -u origin main`).
2. Contoh lokasi tumpukan kayu/TPK untuk kalibrasi Vantor.
3. Citra Sentinel langsung dari AWS di peramban (opsi B) sebagai alternatif layanan citra GPU.
4. Peran akun pimpinan untuk menu Tumpukan Kayu (kini Dev dan Super Admin).
5. Akun NAS yang berlaku bila ingin akses SMB.
6. Butir "Perlu konfirmasi" di Excel pengawasan (domain `pktl.menlhk.go.id` vs `jagarimba.kehutanan.go.id`, laporan, rapat, personel).

## 8. Aturan yang tetap berlaku

- Kredensial hanya dari lingkungan/stdin; tidak dicetak, dikomit, atau ditulis di dokumen.
- Tanpa DDL/hapus data tanpa izin; jangan hapus `*_lama`, `RAWAN_KARHUTLA_2026_DESA_KAWASAN_BARU`, `*_CADANGAN_*`. Izin khusus: hapus `KAYU_OBIA_UJI_KANDIDAT_PRA_*` sisakan 2.
- Analisis berat: paralel ke staging, `ANALYZE`, swap atomik; hindari 18:30–21:00 WIB.
- Rilis lewat canary; ubahan konfigurasi server/PostgreSQL butuh izin.
- Jangan sentuh `/tmp/uji4`, `/tmp/mask_test.*` di server; jangan ubah checkout `main` BE.
- Merge boleh tanpa tanya bila tanpa error dan konflik.
