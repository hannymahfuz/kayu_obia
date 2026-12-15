# Tugas terbuka dan tertunda, 7 Des 2026

Per peran. Prioritas: **P1** = lakukan dulu / menahan hal lain, **P2** = penting, **P3** = bisa menunggu. Status berdasarkan laporan sampai 7 Des 2026 pagi; cek `git log` kedua repo dan Lead sebelum mulai. Tidak ada kredensial di berkas ini.

## Lead (t1)
| P | Tugas | Status | Kriteria selesai | Rujukan |
|---|---|---|---|---|
| P1 | **Prune Docker** | menunggu izin user (disk server sempat 98%; prune sebelumnya hanya setelah persetujuan) | user setuju → prune image/container lama kecuali tag `pre-karhutlaNN` terbaru dan live; disk bebas ≥ 30 GB | `dokumen/prosedur-rilis-be.md` |
| P1 | **Tugas 180: pengaturan PostgreSQL multi-core** (Selasa 8 Des 09:00 WIB) | pengingat; butuh izin user (konfigurasi server) | user memutuskan parameter (`max_parallel_workers*`, `work_mem`); diuji tanpa mengganggu aplikasi | memori `analisis-db-paralel` |
| P1 | **Tugas 174: putuskan** (Selasa 8 Des 09:02 WIB): (a) eksperimen generalisasi per kelas dengan kriteria Sangat Tinggi menyusut ≤ 1,5%, atau (b) tutup 174, peta tetap | menunggu keputusan | keputusan tercatat; bila (a) tugaskan worker-data; bila (b) tandai tutup | `dokumen/tugas174/README.md` |
| P2 | Redis | **ditunda** (cache tetap in-memory) | ditinjau ulang bila memori cache overlay menjadi masalah | worker-be |
| P2 | Uji Chrome pasca-rilis terbaru (butuh login) | belum | alur Kerawanan (Tanpa Izin, daftar titik, Zoom) tanpa error | `dokumen/qa-fungsional/` |

## worker-be (t3t)
| P | Tugas | Status | Kriteria selesai | Rujukan |
|---|---|---|---|---|
| P1 | **Izin × FEG / program tanpa Terbakar = sebagian** | izin/FEG tetap terskala saat tanpa Terbakar (`RawanOverlayRelasi.Status` = "sebagian") | tabel relasi IRISAN untuk FEG/program atau keputusan menerima perkiraan; QA M13/M18 OK | `KarhutlaRawanOverlayRelasi.cs`, `KarhutlaRawanIrisan.cs` |
| P1 | **Optimasi urut tmat/sumur/sekat/kanal ≈ 5 dtk** (daftar wilayah, dingin) | pemanasan ada; sebagian kombinasi ±4–5 dtk | semua kombinasi urut dingin < 5 dtk di log; tanpa 500/kedaluwarsa | PR #216/#217; `RawanVersiData.cs` |
| P1 | **Pemantauan memori cache overlay** | cache tile overlay terpisah 600 MB (petak vektor 100 MB), TTL 24 jam untuk berisi | grafik memori `dkss-api-dev` stabil setelah pemanasan; tak ada OOM/restart | PR #224–#226 |
| P2 | Perketat uji asap: tile-overlay sempat 0 byte | PR perketatan | `--smoke` gagal bila tile kosong yang seharusnya berisi | `KarhutlaRawanUjiAsap.cs` |
| P2 | Filter desa luas Tanpa Izin ≈ 0 (ambang 0,005 ha) | sebagian (PR #215) | daftar wilayah Tanpa Izin ST+Terbakar 2026 = 11.760 desa | `qa-konsistensi` M19 |
| P3 | Temuan #3: SAWIT/Perhutani/RHL di daftar putih `TabelIzin` | menunggu | tes daftar putih sesuai | `temuan-aplikasi/DAFTAR-TEMUAN.md` |

## worker-fe (t3s)
| P | Tugas | Status | Kriteria selesai | Rujukan |
|---|---|---|---|---|
| P2 | Keterangan ambang kartu "DMPG desa" (120) vs luas dari 482 desa | belum | tooltip ⓘ menjelaskan ambang (≥ 1 ha dan ≥ 1% luas desa) | `qa-konsistensi` Lampiran 19 |
| P2 | Zoom konsisten di semua tab (sisa tab Luas Karhutla) | FE152 sebagian | semua Zoom memakai `ModalZoomKerawanan` | `modalZoomKerawanan.tsx` |
| P3 | Perbaikan keterbacaan nilai layar sub-tab Infrastruktur Gambut vs tabel | menunggu angka layar | 2–3 desa cocok dengan `INFRA_GAMBUT_DESA_SKOR` | `tugas177/README.md` |

## worker-peta (t3p)
| P | Tugas | Status | Kriteria selesai | Rujukan |
|---|---|---|---|---|
| P1 | Uji Chrome pasca-rilis (BE154/FE153): overlay, Zoom, daftar titik | belum penuh (tab sempat membeku ±45 dtk pada uji cepat) | laporan di `dokumen/qa-fungsional/`; tanpa galat konsol | `214-215/laporan-uji-visual.md` |
| P2 | Nilai layar Berulang Riau+SAWIT dan KPHP+HGU; kolom TMAT di layar | belum | dicocokkan ke QA M15 / BE111 | `qa-konsistensi` Lampiran 14–16 |
| P3 | Peta halus z3–z6 | tergantung keputusan 174 | sesuai keputusan Selasa | `dokumen/tugas174/` |

## worker-data (t3q)
| P | Tugas | Status | Kriteria selesai | Rujukan |
|---|---|---|---|---|
| P1 | Siaga untuk 180/174 sesuai keputusan Selasa | menunggu | rencana paralel + staging + `ANALYZE` + swap atomik | memori `analisis-db-paralel` |
| P3 | TMAT #8 | **tuntas** (jumlah = `ST_Intersects` titik master; `TMAT_IZIN/_DESA` = nilai stasiun terdekat ≤ 25 km, disengaja, berlabel) | jalankan ulang M12 tiap rilis | `qa-konsistensi` Lampiran 12 |
| P3 | Tinjau 26 tabel `*_lama`/cadangan (±2,4 GB) | **jangan hapus** tanpa izin user | daftar + usulan tertulis ke user | memori `tabel-lama-rawan-tunda-hapus` |

## worker-dokumen (t3v)
| P | Tugas | Status | Kriteria selesai | Rujukan |
|---|---|---|---|---|
| P1 | Jalankan ulang M18 (K5b = 1.030) dan M19 setelah rilis BE berikutnya; uji API daftar-wilayah Tanpa Izin (11.760 desa, tanpa desa luas 0) | menunggu rilis/akses uji | semua OK, Lampiran baru | `qa-konsistensi/laporan-2026-12-06.md` |
| P1 | Jalankan ulang `jalankan.sh` penuh setiap rilis BE/FE besar | rutin | `laporan-<tanggal>.md` baru | `qa-konsistensi/README.md` |
| P2 | Catat Obsidian tiap tugas besar / akhir hari (6–7 Des sudah) | rutin | catatan + `00 Index.md` | `Apps/klhk-dss/` |
| P3 | User manual: 42 pertanyaan konfirmasi | menunggu jawaban user | penanda [PERLU KONFIRMASI] ditutup | `user-manual/99-DAFTAR-KONFIRMASI.md` |
| P3 | Dokumen prioritas desa (matriks Kerawanan × Berulang) | draf diskusi | keputusan user atas §6 | `prioritas/usulan-prioritas-kerawanan-berulang.md` |

## Keputusan user yang masih terbuka
1. Prune Docker (izin).
2. Konfigurasi PostgreSQL (tugas 180) dan nasib tugas 174 — Selasa 8 Des.
3. Redis — ditunda, tinjau bila memori cache bermasalah.
4. Kebijakan parameter skor Infrastruktur Gambut (`bakar_ref`, kanal per sekat, ha per sumur) — rumus disetujui; parameter tetap usulan kebijakan, bukan standar KLHK.

## Larangan umum (berlaku semua peran)
Tanpa kredensial di repo/log/chat. Tanpa DDL/hapus data tanpa izin. Jangan hapus `*_lama`, `_DESA_KAWASAN_BARU`, `_CADANGAN_*`. Hindari kerja berat 18:30–21:00 WIB. Kerawanan + Terbakar=Ya harus = Gakkum (≤ 0,5%).
