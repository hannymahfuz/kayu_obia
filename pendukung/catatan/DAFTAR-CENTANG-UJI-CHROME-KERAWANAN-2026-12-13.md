# Daftar centang uji Chrome: Luas Karhutla GAKKUM + Kerawanan (13 Des 2026)

Untuk penguji (worker-peta/t3p atau manusia). Disusun worker-data dari handover 7 Des dan tugas terbuka. Hanya uji; tanpa kredensial.
URL: `https://jagarimba.kehutanan.go.id/jagarimba/gakum-1-1` (login: `/jagarimba/login`).
Fokus Hotspot/PKHL; jangan ke modul PHL/PBPH. Hindari uji berat 18:30–21:00 WIB.

Cara pakai: beri tanda `[x]` bila lulus. Bila gagal, catat nilai layar, nilai yang diharapkan, dan tangkapan layar. Buka DevTools (F12) > Console dan Network sebelum mulai.

**Sebelum mulai:** versi rilis yang diuji = ______ (BE___ / FE___). Tahun data = ______. Waktu = ______.

## A. Dasar dan galat
- [ ] A1. Halaman `gakum-1-1` termuat tanpa galat merah di Console.
- [ ] A2. Tidak ada permintaan jaringan berstatus 500/503 (Network, filter `Fetch/XHR`). Bila 503 + `Retry-After`: konfigurasi akses belum termuat; catat dan ulangi setelah beberapa menit.
- [ ] A3. Tab tidak membeku lebih dari beberapa detik saat berpindah tab/sub-tab (uji cepat sebelumnya sempat membeku ±45 dtk).
- [ ] A4. Tidak ada teks oranye/kuning di UI; keterangan memakai tooltip ⓘ.
- [ ] A5. Tautan berwarna hitam bergaris bawah.

## B. Luas Karhutla GAKKUM vs Kerawanan (aturan emas)
- [ ] B1. Catat luas Gakkum tahun T (kartu): ______ ha.
- [ ] B2. Di tab Kerawanan, pilih Terbakar = Ya, tahun T yang sama: total = ______ ha.
- [ ] B3. Selisih B2 terhadap B1 ≤ 0,5%. Ulangi untuk 2–3 tahun lain (mis. 2023, 2025, 2026).
- [ ] B4. Ulangi B2–B3 dengan satu dimensi: fungsi kawasan, gambut, pengelola, izin, FEG. Tiap dimensi ≤ 0,5% terhadap Gakkum.
- [ ] B5. Jumlah matriks kelas (Sangat Tinggi + Tinggi + Sedang + Rendah) = total kartu.

## C. Tanpa Izin
- [ ] C1. Pilih Izin = Tanpa Izin, Terbakar = Ya, 2026: luas ≈ 2.508.959,1 ha (acuan QA M19).
- [ ] C2. Daftar wilayah Tanpa Izin ST + Terbakar 2026 ≈ 11.760 desa (tanpa desa luas 0). Catat nilai: ______. (Angka 12.667 desa adalah hasil QA sebelum ambang 0,005 ha; 907 desa ≈ 0 ha harus tersaring.)
- [ ] C3. Tidak ada baris desa dengan luas 0 di daftar.
- [ ] C4. Modal daftar wilayah terbuka < 5 dtk (catat: ______ dtk).

## D. Daftar titik (sumur, sekat, TMAT)
- [ ] D1. Daftar titik terbuka tanpa galat; jumlah titik konsisten dengan kartu.
- [ ] D2. Terbakar = Ya: daftar titik langsung tampil (FE153).
- [ ] D3. TMAT: kelas baku dari nilai cm (Tergenang/Normal/Rawan/Sangat Rawan/Tanpa Data).
- [ ] D4. TMAT berlabel "Stasiun terdekat (≤25 km)"; jumlah stasiun = titik di dalam poligon.
- [ ] D5. Kelas rawan titik tampil (BE148).

## E. Peta, overlay, dan filter
- [ ] E1. Layer kerawanan tampil di z3–z6 (peta halus nasional) dan z7+; tidak kosong.
- [ ] E2. Peta mengikuti filter (kelas, wilayah, tahun, Terbakar).
- [ ] E3. Overlay beririsan filter tampil; warna overlay berbeda jelas dari palet kerawanan/terbakar; izin berwarna per unit.
- [ ] E4. Konservasi bernama (`nama_konservasi` terisi) muncul di overlay pengelola.
- [ ] E5. Identify izin menampilkan atribut izin yang benar.
- [ ] E6. Kanal di peta/UI = kanal gabungan (kanal resmi tidak tampil).
- [ ] E7. Tile tidak kosong (0 byte) untuk filter yang seharusnya berisi (Network, respons `.pbf`).

## F. Zoom
- [ ] F1. Semua tombol Zoom membuka modal Zoom standar yang sama di setiap tab/sub-tab Luas Karhutla dan Kerawanan.
- [ ] F2. Modal Zoom menutup dengan baik dan tidak menggeser tampilan di belakangnya.
- [ ] F3. Catat tab yang Zoom-nya masih berbeda: ______ (sisa FE152).

## G. Berulang dan Infrastruktur Gambut
- [ ] G1. Berulang Riau + SAWIT dan KPHP + HGU: angka layar dicatat: ______ (dicocokkan ke QA M15).
- [ ] G2. Infrastruktur Gambut: pilih 2–3 desa, catat skor dan komponen: ______ (dicocokkan ke `INFRA_GAMBUT_DESA_SKOR`).
- [ ] G3. Kartu "DMPG desa" memiliki tooltip ⓘ yang menjelaskan ambang (≥ 1 ha dan ≥ 1% luas desa).

## H. Kinerja
- [ ] H1. Urut daftar wilayah (tmat/sumur/sekat/kanal) dingin ≈ 5 dtk; catat waktu per urutan: ______.
- [ ] H2. Muat ulang halaman: tidak ada kedaluwarsa atau 500.

## Nilai yang saya butuhkan balik
Kirim nilai yang dicatat (B1–B4, C1–C2, G1–G2). Worker-data membandingkannya dengan tabel sumber hanya bila akses baca DB sudah ada. Sampai itu, perbandingan dilakukan worker-dokumen (t3v) lewat `qa-konsistensi`.

## Acuan dan sumber
- Handover 7 Des 2026 (§5 aturan baku, §7–8).
- `dokumen/qa-konsistensi/laporan-2026-12-06.md` (M8–M19).
- Acuan angka C1 dan C2 berasal dari handover/QA; belum diverifikasi ulang oleh penyusun.
