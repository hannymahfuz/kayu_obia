# Jeda Kalimantan, fokus Sumatra: analisis tumpukan kayu (14 Des 2026)

Keputusan pimpinan (via user): analisis tumpukan kayu Kalimantan **dijeda**, Sumatra dijalankan sekarang.
Tanpa perubahan kode `kayu_obia` (repo lokal sedang berisi perubahan sesi lain yang belum di-commit). Hanya memakai
perintah `kayu.sh` yang ada + status antrean di `status.sqlite` (dicadangkan dulu). Bisa dibalik penuh.

## Langkah (setelah VPN tersambung)
**1. Server GPU (172.16.3.161)**, sebagai pemilik `/data/kayu_obia`:
```
bash fokus-sumatra.sh jalankan
```
Isi skrip:
- cadangkan `status.sqlite` ke `/data/kayu_obia/cadangan/`;
- `henti-unduh` dan `henti-harian` (timer harian 02:00 dimatikan karena sel yang sudah selesai semuanya Kalimantan);
- antrean Kalimantan diberi status `jeda` (unduh dan analisis);
- `mulai-unduh --wilayah sumatra` dan `mulai-analisis`;
- ringkasan sebelum/sesudah per wilayah.

Hasil Kalimantan yang sudah selesai tetap ada (`kandidat_2026.gpkg`).

**2. Server jagarimba/sipantau (172.16.3.106)**: pekerja unduh pendamping juga dibatasi ke Sumatra:
```
bash ~/kayu_obia/kode/skrip/pekerja-jagarimba.sh henti
bash ~/kayu_obia/kode/skrip/pekerja-jagarimba.sh mulai --wilayah sumatra
```
Pekerja ini sudah otomatis berhenti pada 18:30–21:00 WIB dan saat load tinggi.
Lokasi skrip di server belum diverifikasi.

## Melanjutkan Kalimantan nanti
```
bash fokus-sumatra.sh lanjut-kalimantan   # jeda -> antre, unduh semua wilayah, timer harian aktif lagi
bash ~/kayu_obia/kode/skrip/pekerja-jagarimba.sh henti && bash ~/kayu_obia/kode/skrip/pekerja-jagarimba.sh mulai
```

## Uji (lokal, 14 Des)
Simulasi dengan kelas `Status` asli `kayu_obia` pada DB sementara:
| Tahap | `siap_analisis` | `ambil_unduh` tanpa filter |
|---|---|---|
| Sebelum jeda | K2 (Kalimantan), S1 (Sumatra) | – |
| Sesudah jeda | S1 saja | S2 (Sumatra) |
| Setelah `lanjut-kalimantan` | S1, K2 | – |

Analisis Kalimantan yang sudah `selesai` tidak berubah.

## Catatan
- Sel Sumatra baru bisa dianalisis setelah kedua periode (acuan 2025 dan kini 2026) terunduh. Jadi kandidat Sumatra pertama muncul setelah unduhan sel pertama selesai.
- `mulai-analisis` akan menunggu (jeda 300 dtk per putaran) bila belum ada sel Sumatra yang siap.
- Timer harian: dipasang lagi saat ada sel Sumatra yang selesai, bila pembaruan harian Sumatra diinginkan. Tidak ada filter wilayah di pembaruan harian tanpa ubah kode.

## Pembaruan harian Sumatra (14 Des 2026, 13:15 WIB)
- `harian.py` mendapat filter `KAYU_HARIAN_WILAYAH` (tes `test_harian_batas_wilayah`). Deteksi adegan baru tetap
  mencatat semua wilayah; yang dibatasi hanya pemrosesan.
- Timer `kayu-harian.timer` aktif lagi (02:00 WIB) dengan drop-in
  `~/.config/systemd/user/kayu-harian.service.d/wilayah.conf` → `KAYU_HARIAN_WILAYAH=sumatra`.
- Cadangan kode lama: `/data/kayu_obia/cadangan/harian.py.sebelum-wilayah`.
- `lanjut-kalimantan` menghapus drop-in ini.

## Unduhan paralel ganjil–genap (14 Des 2026, 13:03 WIB)
- 249 sel Sumatra belum mulai: urutan prioritas ganjil → GPU, genap → jagarimba (cadangan
  `cadangan/status-sebelum-ganjil-genap-202612140603.sqlite`).
- Pekerja jagarimba: `bash ~/kayu_obia/pekerja-jagarimba.sh mulai --wilayah sumatra`.
