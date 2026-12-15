# HANDOVER JAGA RIMBA DSS KLHK, 7 Des 2026

Untuk agen Claude Code/herdr BARU di server Windows (kerja di `D:\app\dss`). Dibuat oleh worker-dokumen (t3v) atas tugas 219. **Tanpa kata sandi, token, api-key, atau string koneksi** — semua rahasia ada di `.env` / OpenBao di server dan tidak boleh dicetak, dikomit, atau dikirim ke chat/log.

> Tanda **[PERLU KONFIRMASI]** = tidak terverifikasi di kode/dokumen oleh penulis. Rilis terakhir BE154/FE153 (live 7 Des 08:27 WIB) menurut Lead; head git origin pukul ±08:12 dicek penulis.

---

## 1. Gambaran proyek

**JAGA RIMBA DSS** (Decision Support System KLHK). URL publik aplikasi: `https://jagarimba.kehutanan.go.id/jagarimba/` (login: `/jagarimba/login`). Modul yang sedang aktif dikerjakan (Gakkum / PKHL):

| Modul | Isi |
|---|---|
| **Luas Karhutla GAKKUM** (`/jagarimba/gakum-1-1`) | luas areal terbakar per tahun (2015–2026) dari tabel `AREAL_KARHUTLA_AR_250K_GABUNGAN*`; kartu, grafik, modal daftar, Berulang |
| **Kerawanan** (tab di halaman yang sama, 6 sub-tab) | peta + kartu + matriks kelas rawan (Sangat Tinggi/Tinggi/Sedang/Rendah) × fungsi/gambut/pengelola/izin/FEG, daftar wilayah/unit/titik, Berulang, Infrastruktur Gambut |
| **Webgis / peta interaktif** | peta ArcGIS JS: layer kerawanan (MVT), overlay filter, terbakar, kanal gabungan, sumur/sekat, TMAT, batas desa, identify |
| **KSDAE** | layer Batas Resor & Bangunan Resor Pilot KK, identify KSDAE |

Hal yang dibangun 6–7 Des: Kerawanan + Terbakar = Gakkum (tugas 212), IRISAN eksak (185), peta ikut filter + overlay beririsan (214–217), Infrastruktur Gambut (177), TMAT, daftar titik, Zoom seragam. Rincian: catatan Obsidian `Apps/klhk-dss/Kerawanan GAKKUM dan infrastruktur gambut 2026-12-06.md` dan `...-07.md`.

---

## 2. Repo, branch, stack, file kunci

| | FE | BE |
|---|---|---|
| Repo | `AbeLegend/klhk-dss` | `yogichandras/klhk-dkss-be` |
| Branch live | `main` | `feat/persetujuan` |
| Stack | Next.js 14 (App Router) + TypeScript + vitest + ArcGIS JS 4.30 | .NET 10, MediatR, Npgsql, Hangfire, solusi `JAGA.RIMBA.sln` |
| Gate | `npx tsc --noEmit`, `npm run lint` (`next lint`), `npm test` (`vitest`) | `dotnet test` (±2.850 tes) |
| DB | PostgreSQL 17, database `dkss_dev`, port **8057** (host/user/password dari `.env`, jangan dicetak) | |

Struktur penting BE (`klhk-dkss-be/`): `Presentation/JAGA.RIMBA.API` (controller, `Program.cs` dengan mode `--smoke`), `JAGA.RIMBA.Core/General/Gakum/Query/` (semua handler/SQL Kerawanan & Gakkum), `JAGA.RIMBA.Data`, `Infrastructure/*` (integrasi: AIRGAMBUT, GAKUM, KSDAE, LANDSAT, ...), `Tests/`, `Database.sql`.

**File kunci BE** (semua di `JAGA.RIMBA.Core/General/Gakum/Query/`):
- `KarhutlaRawanPotongan.cs` — basis potongan areal terbakar (Terbakar=Ya); `TabelInline`, `SqlInfraIzin`, `SqlUnitIzin/Atribut`, `SyaratPotongan`.
- `KarhutlaRawanIrisan.cs` — Kerawanan tanpa Terbakar dari tabel `RAWAN_KARHUTLA_2026_IRISAN`.
- `KarhutlaRawanOverlayRelasi.cs` — `RawanOverlayRelasi.SqlUnit*`: daftar kunci unit overlay yang beririsan filter (tugas 216).
- `KarhutlaRawanNasionalSaring.cs` (`RawanSaring`, filter dimensi), `KarhutlaRawanNasional.cs`, `KarhutlaRawanIzinInfra.cs` (infra per izin, Tanpa Izin), `KarhutlaRawanBerulang*.cs`, `KarhutlaRawanDaftarTitik.cs`, `RawanWilayah.cs` (filter wilayah multi), `RawanVersiData.cs` (versi data → kunci cache `v=`).
- Daftar wilayah: **`GetKarhutlaRawanNasionalDaftarWilayahHandler`** di `KarhutlaRawanNasionalDaftarWilayah.cs`.
- **`KarhutlaRawanUjiAsap.cs`** — gerbang uji asap (lihat §3).

**File kunci FE** (`klhk-dss/src/`):
- `utils/karhutlaRawanNasional.ts` — klien API Kerawanan, tipe, parser envelope.
- `utils/karhutlaOverlayFilter.ts` — overlay peta per filter + palet warna (tes jarak warna RGB ≥ 80).
- `utils/karhutlaKerawananDaftarTitik.ts` — daftar titik sumur/sekat/TMAT.
- `screens/(jagarimba)/(gakum)/1/1/` — halaman Luas Karhutla GAKKUM + Kerawanan; `modalZoomKerawanan.tsx` = **modal Zoom standar**.
- `vitest.config.ts`, tes di sebelah berkasnya / folder `tests`.

---

## 3. Server `sipantau` dan prosedur rilis

Server produksi/dev: **`sipantau` (172.16.3.106)**, akses lewat **VPN FortiClient** + SSH (kredensial dari pengelola; jangan disimpan di repo). Spesifikasi: 24 core, 251 GB RAM. Aplikasi jalan di Docker:

| Container | Port | Peran |
|---|---|---|
| `dss-fe` | 3000 | FE Next.js (live) |
| `dkss-api-dev` | 8082 | BE untuk web (`/api-jagarimba-dev/` lewat nginx) |
| `dkss-api` | 8081 | BE job/sync (Hangfire; jangan swap saat ada job berjalan) |
| `*-canary` | 3100 (FE), 8093/8094 (BE) | container pendamping untuk uji sebelum swap |

**Tag/gambar:** rilis `karhutlaNN-20261206` (mis. `dss-fe:karhutla153-…`, `dkss-api-dev:karhutla154-…`); rollback `pre-karhutlaNN-AAAAMMDD`; kontainer cadangan hasil rename **WAJIB `restart=no`** (insiden reboot 6 Des: ±150 cadangan `restart=always` berebut port). Hanya `dss-fe`, `dkss-api-dev`, `dkss-api` yang `restart=always`.

### Prosedur rilis BE (rujuk `dokumen/prosedur-rilis-be.md`)
1. `git fetch` + `pull --ff-only` di `~/apps/klhk-dkss-be-dev`; tag rollback `dkss-api-dev:pre-karhutlaNN-AAAAMMDD`.
2. Build image `dkss-api-dev:karhutlaNN-AAAAMMDD` (log di `~/build-dev-karhutlaNN.log`).
3. **Canary** (container pendamping, port 8094): `/health` 200, 0 ERR di log, tanpa upload/permintaan panjang berjalan (`upload-and-validate-shp` bisa ±3,5 menit; swap 4 Des 13:47 memutus upload pengguna).
4. **Gerbang UJI ASAP (wajib lulus)**: `--smoke` menjalankan 18 kasus (16 di BE151, 18 sejak BE152, PR #222/#223) (handler MediatR kunci langsung ke DB, sesi `default_transaction_read_only=on`, tanpa HTTP/token/Hangfire; batas 45 dtk/kasus, 170 dtk total). Gagal sekecil apa pun → **jangan swap**. Catatan: smoke tile-overlay sempat lemah (0 byte) — periksa apakah sudah diperketat.
5. **Swap** bila load < 16: stop lama → rename ke `<nama>-pre-karhutlaNN` → `docker update --restart=no` pada hasil rename → run baru `--restart always`.
6. Pantau 5–6 menit (ERR, load); pemanasan cache otomatis mulai ±120 dtk (selesai ±260 dtk).
7. Lapor ke Lead (versi, uji asap, load, rollback tag).

### Prosedur rilis FE
Skrip di server: `~/.fe-karhutlaNN.sh` (`canary`/`swap`) dan `~/.karhutlaNN-runner.sh` (pull `main`, tag `pre-karhutlaNN`, build, cek; **tidak swap**). Salin dengan `sed` ke NN+1, jalankan runner dengan `nohup`, tunggu **`SELESAI` ATAU `GAGAL`** di `~/karhutlaNN.log`, lalu `bash ~/.fe-karhutlaNN.sh swap`. Build ±12 menit; `docker build` memakai 14 `--build-arg` (jangan tampilkan nilainya); canary `127.0.0.1:3100` dengan `--env-file ~/apps/klhk-dss/.env`; live `-p 3000:3000 --restart=always --env-file ~/apps/klhk-dss/.env`. Bila build gagal mengambil `docker/dockerfile:1.6` lewat IPv6 (`network is unreachable`), cek `curl` ke registry lalu ulangi. Cek bundel: `jagarimba.kehutanan.go.id` ada, `localhost:5000` tidak. Health FE: `/jagarimba/login` 200 (`/login` memang 404).

**Izin swap (user, 1 Des 2026):** langsung swap tanpa bertanya bila build berhasil DAN semua cek canary lolos tanpa error. Ada error → jangan swap, lapor. Selalu simpan container/image lama untuk rollback.

**Rollback:** stop container baru, jalankan container `*-pre-karhutlaNN` (atau image `pre-karhutlaNN-…`) dengan opsi yang sama, set restart policy, verifikasi health. Contoh nyata: BE149 → rollback ke BE148 (500 pada daftar-titik), diperbaiki di BE150.

**Pemulihan pasca reboot:** stop cadangan yang naik, `docker start dkss-api dkss-api-dev dss-fe`, cek health 200, login FE 200, bundel memuat "Export Excel" dan tab "Kerawanan".

---

## 4. Gate PR dan kerja git

- **FE:** `tsc --noEmit`, `eslint`, `vitest` hijau. **BE:** `dotnet test` hijau. Merge **hanya bila lulus**; cek konflik + gate + diff. Lead boleh merge PR sendiri tanpa tanya (izin permanen 5 Des); worker tidak merge kecuali diminta.
- `git fetch` + **`git pull --ff-only` sebelum coding** (cegah conflict). Pakai **worktree** untuk tiap tugas (`klhk-dss-wt-*`, `klhk-dkss-be-wt-*`); jangan campur pekerjaan.
- Jangan komit kredensial/`.env`, hasil Semgrep mentah, atau koleksi Postman lokal (sudah di `.gitignore`).
- Pesan commit gaya `feat|fix|perf|test(area): ... (tugas N)`.

---

## 5. ATURAN BAKU (dari user; sumber memori Lead & laporan)

1. **Tanpa kredensial** di repo/log/chat/dokumen. Kredensial hanya dari `.env`/OpenBao melalui lingkungan atau stdin.
2. **Tanpa DDL / hapus data tanpa izin user.** DB analisis = baca saja kecuali tugas data yang disetujui (worker-data, staging + swap atomik).
3. **JANGAN hapus** `*_lama` (mis. `RAWAN_KARHUTLA_2026_{REF_IZIN,DESA_IZIN,RINGKAS}_lama`), `RAWAN_KARHUTLA_2026_DESA_KAWASAN_BARU`, `*_CADANGAN_*` (±26 tabel, ±2,4 GB); jangan tulis `DROP` untuknya di skrip mana pun.
4. **Hindari kerja berat 18:30–21:00 WIB** (job sync/pemanasan jalan; load tinggi).
5. **Analisis DB berat = paralel multi-sesi** (6–12 sesi, sisakan core untuk aplikasi live) + tabel staging + `ANALYZE` di antara tahap + satu transaksi swap atomik; jalankan di server (`setsid nohup`), bukan dari laptop. Pelajaran 185: tanpa `ANALYZE` planner memakai nested loop dan 8 chunk macet >75 menit.
6. **QA ringkasan = detil = sumber** sebelum lapor fitur rekap selesai (`dokumen/qa-konsistensi/`, 69 blok; jalankan ulang tiap rilis BE/FE besar).
7. **Kerawanan + Terbakar=Ya HARUS = Luas Karhutla GAKKUM** (basis potongan sama; toleransi ≤ 0,5%).
8. **Warna overlay peta tak boleh sama** dengan palet kerawanan/terbakar (tes palet: jarak RGB ≥ 80); izin berwarna per unit.
9. **Tanpa catatan teks oranye/kuning** di UI: pakai **tooltip ⓘ**.
10. **Tautan = hitam bergaris bawah** (kelas `TAUTAN` bersama); angka FEG bisa diklik.
11. **Semua Zoom = modal Zoom standar** (`ModalZoomKerawanan`).
12. **TMAT:** jumlah = **titik di dalam poligon** (bukan radius); nilai = **stasiun terdekat ≤ 25 km** (berlabel "Stasiun terdekat (≤25 km)"); kelas baku dari nilai **cm** (Tergenang/Normal/Rawan/Sangat Rawan/Tanpa Data).
13. **ACCESS_CONTROL fail-closed:** scope non-publik → 503 + `Retry-After` sampai konfigurasi termuat.
14. **Kanal di UI = kanal gabungan** (kanal resmi tidak ditampilkan).
15. **Konservasi bernama** = `nama_konservasi IS NOT NULL` di kedua mode overlay pengelola.
16. **Lead distribusi:** setiap perintah ke Lead dibagi ke worker; Lead tidak mengerjakan sendiri.
17. **Deploy selalu lewat canary** dulu; jangan swap dengan permintaan panjang berjalan.
18. **Uji browser fokus Hotspot/PKHL**, jangan ke modul lain (PHL/PBPH). Semua pengembangan pakai **Claude Code saja** (bukan OpenCode/AI CLI lain).
19. Catat ke **vault Obsidian** `Apps/klhk-dss/` setiap tugas besar selesai / akhir hari (aturan tetap 7 Des).

---

## 6. Tabel data kunci (DB `dkss_dev`)

| Tabel | Fungsi |
|---|---|
| `AREAL_KARHUTLA_AR_250K_GABUNGAN` | potongan areal terbakar tahun 2015–2026 (id, tahun, id_desa, fungsi, pengelola, gambut, luas) = basis Gakkum & Terbakar=Ya |
| `…_GABUNGAN_PERIZINAN`, `_RAWAN`, `_FEG`, `_KANAL`, `_REF` | per potongan: izin (jenis, id_izin), kelas rawan per-izin, FEG, kanal (m), referensi poligon kawasan/gambut/FEG/KPH (`GABUNGAN_REF`) |
| `…_GABUNGAN_TITIK`, `_TITIK_IZIN` | sumur/sekat/stasiun per potongan (+ per izin) |
| `RAWAN_KARHUTLA_2026_RINGKAS`, `_DESA`, `_DESA_REF` | ringkasan kerawanan per desa × dimensi; referensi wilayah |
| `…_IRISAN` | desa × kelas × fungsi × gambut × pengelola (tugas 185) |
| `…_IZIN_IRISAN`, `_KAWASAN_IRISAN`, `_GAMBUT_IRISAN`, `_FEG_IRISAN`, `_KPH_IRISAN` | relasi izin/poligon atribut × desa × kelas (overlay 216) |
| `…_REF_IZIN`, `_DESA_IZIN`, `_DESA_DI_IZIN` | daftar izin; luas izin per desa; union izin per desa (Tanpa Izin eksak) |
| `…_UNIT_INFRA`, `KARHUTLA_TMAT_IZIN`, `KARHUTLA_TMAT_DESA` | infra (sumur/sekat/TMAT/kanal) per unit; TMAT per izin/desa |
| `INFRA_GAMBUT_*` (`DESA_SKOR`, `TITIK`, `TITIK_DESA`, `TITIK_TERBAKAR`, `KANAL`, `KANAL_RAWAN`, `KANAL_TERBAKAR`, `DMPG*`) | Infrastruktur Gambut: skor prioritas 72.612 desa, titik, kanal, DMPG |
| `air_gambut_station`, `air_gambut_konsesi` | stasiun TMAT (SIMATAG/SIPALAGA) dan titik konsesi (master TMAT) |
| `Sumur_Bor_20261206`, `IRG_2023_20261205`, `kanal_gabungan_dump_20261206`, `BATASWILAYAH_DESA_20260601` | sumber sumur, sekat, kanal, batas desa |
| `IDN_RAWAN_KARHUTLA_AR_250K_2026`, `KARHUTLA_REF_KAWASAN_HUTAN` | peta rawan sumber; referensi kawasan hutan (konservasi bernama) |
| `RAWAN_KARHUTLA_2026_GEN_Z3_6` | **tidak dibuat** (tugas 174 dihentikan) |

Versi data tabel masuk kunci cache BE (`RawanVersiData`); membangun ulang tabel = versi baru = cache lama tak terpakai.

---

## 7. Riwayat ringkas 6–7 Des dan status rilis

Rujukan lengkap: catatan Obsidian `Apps/klhk-dss/Kerawanan GAKKUM dan infrastruktur gambut 2026-12-06.md` dan `...-07.md`.

- **6 Des:** TMAT konsesi + master titik (BE72+), kolom infra, matriks Kelas × Perizinan, Tanpa Izin eksak (210/210b), 212 (Kerawanan+Terbakar = Gakkum, BE105–BE118), 185 IRISAN (BE119), overlay filter (214/215), Infrastruktur Gambut (177). Insiden: VPN putus, 185 stuck statistik, 503 overlay, disk 98% (prune Docker 343 GB disetujui).
- **7 Des dini hari–pagi:** overlay 216 PR-1…PR-5 + konservasi bernama (BE137/138), identify izin 217, Tanpa Izin BE144 (sebelumnya 0 baris), ambang luas 0,005 ha, modal daftar wilayah 96 dtk → < 5 dtk (BE146/147), kelas baku TMAT (BE140), daftar titik (BE141–142), kelas rawan titik (BE148), regresi BE149 → rollback → BE150, gerbang uji asap (BE151), Zoom seragam (FE151/152), pemanasan/cache overlay (BE152–BE154: uji asap 18 kasus, TTL 24 jam, cache overlay terpisah 600 MB).
- **Status terakhir (dari Lead):** **BE154 / FE153** live per 7 Des 08:27 WIB (BE154 = #226 cache tile overlay terpisah 600 MB; FE153 = #337). Terverifikasi di git (origin) pukul ±08:12 7 Des: BE head `dbb111bf` (PR #226 cache overlay 600 MB), FE head `d7e7d586` (PR #337 daftar titik langsung bila Terbakar=Ya). Cek `git log` terbaru untuk keadaan sekarang.
- **QA:** `dokumen/qa-konsistensi/laporan-2026-12-06.md` (Lampiran 2–21; M8–M19). Semua dimensi Terbakar=Ya ≤ 0,5% terhadap Gakkum; M17 (Infrastruktur Gambut) dan M18 (overlay) OK; M19: Tanpa Izin ST+Terbakar 2026 = 2.508.959,1 ha di 12.667 desa (907 desa ≈ 0 ha harus tersaring).

---

## 8. Tugas tersisa dan keputusan tertunda

- **Prune Docker** menunggu izin user (disk server sempat 98%; prune sebelumnya hanya setelah persetujuan).
- **Selasa 8 Des 2026 (pengingat hanya hidup di sesi Claude Code Lead):** 09:00 WIB tugas **180** (pengaturan PostgreSQL multi-core); 09:02 WIB tugas **174** — putuskan (a) eksperimen generalisasi per kelas dengan kriteria Sangat Tinggi menyusut ≤ 1,5%, atau (b) tutup 174 dan peta tetap. (174 dihentikan karena Sangat Tinggi menyusut −5…−43% pada tabel generalisasi `GEN_Z3_6`.)
- **Redis: tidak sekarang** (keputusan: cache tetap in-memory).
- **Izin × FEG / program tanpa Terbakar** masih sebagian (izin/FEG tetap terskala saat tanpa Terbakar; `RawanOverlayRelasi.Status` = "sebagian").
- Uji API daftar-wilayah Tanpa Izin (11.760 desa, tanpa desa luas 0) setelah PR ambang 0,005 ha; ulang M18 (K5b) & M19.
- Nilai layar sub-tab Infrastruktur Gambut vs tabel; Berulang Riau+SAWIT dan KPHP+HGU; kolom TMAT di layar.
- TMAT #8 **sudah tuntas**: JUMLAH stasiun di semua jalur = `ST_Intersects` titik master (`UNIT_INFRA.stasiun_n` dibangun ulang 7 Des). `KARHUTLA_TMAT_IZIN/_DESA` berisi NILAI stasiun terdekat ≤ 25 km **dengan sengaja**, berlabel "Stasiun terdekat (≤25 km)" (BE111/#180).
- Temuan #3 (SAWIT/Perhutani/RHL di daftar putih `TabelIzin`) menunggu worker-be; daftar temuan aplikasi: `dokumen/temuan-aplikasi/DAFTAR-TEMUAN.md`.
- Smoke tile-overlay lemah (0 byte) → PR perketatan.
- User manual: 42 pertanyaan konfirmasi di `dokumen/user-manual/99-DAFTAR-KONFIRMASI.md`.

---

## 9. Peran worker herdr dan koordinasi

Sesi berjalan di aplikasi **Herdr desktop** (bukan CLI `herdr` TUI). Perintah: `hc send <t> "<teks>"`, `hc read <t>`, `hc wait <t> --timeout N`, `hc get <t>`, `herdr-app ls`. Worker = sub-agent Lead: `hc run --bg --keep --name <nama> --outlive-parent --cwd <dir> claude --resume <session-id> "<pesan>"`. Worker harus Claude Code. Alamat `t…` **berubah tiap restart**; pakai nama. Setelah restart Herdr: cari session-id terbaru tiap worker di `~/.claude/projects/<proyek>/*.jsonl` (pesan pertama "Kamu worker-<x>") lalu jalankan ulang. Bila `hc send` ditolak "blocked (question)": baca layar dengan `hc read`, jangan `--force` sembarangan.

| Alamat (7 Des) | Peran | Tugas |
|---|---|---|
| **t1** | **Lead** | koordinasi, distribusi, merge PR, rilis, lapor ke user |
| t3p | worker-peta | peta/FE visual, uji Chrome, QA fungsional |
| t3q | worker-data | DB: tabel turunan, analisis berat, staging/swap |
| t3t | worker-be | .NET BE, PR, tes, rilis BE |
| t3s | worker-fe | Next.js FE, PR, tes, rilis FE |
| t3v | worker-dokumen / QA | QA konsistensi rekap vs detil vs sumber, dokumen, catatan Obsidian |

Pola: Lead memberi tugas bernomor → worker mengerjakan di worktree → PR + gate → Lead merge → rilis (build → canary → uji asap → swap) → QA t3v menjalankan ulang `jalankan.sh` blok terkait → lapor ke Lead dengan `hc send t1`.

---

## 10. Dokumen rujukan (di `dokumen/`)

| Path | Isi |
|---|---|
| `prosedur-rilis-be.md` | prosedur rilis BE + aturan restart policy |
| `qa-konsistensi/` (`README.md`, `cek_konsistensi.sql`, `jalankan.sh`, `laporan-2026-12-06.md`, `hasil-2026-12-06.tsv`) | QA permanen 69 blok |
| `qa-fungsional/` | `laporan-1830.md`, `214-215/laporan-uji-visual.md` (uji Chrome) |
| `brief/` dan `brief/revisi/` (138 berkas) | brief tugas per nomor, kontrak BE/FE, `tmat-bukti-warna-kelas.md`, `webgis-mvt*.md` |
| `tugas174/` | generalisasi peta z3–z6 (dihentikan; skrip + README) |
| `tugas177/` | Infrastruktur Gambut: `README.md` (rumus skor), `01…09_*.sql` |
| `tugas181/`, `tugas204/`, `tugas210/`, `tugas216/`, `tugas118…`, `tugas130…`, `tugas149/`, `tugas159/`, `tugas162/` | skrip/README tugas bersangkutan |
| `prioritas/usulan-prioritas-kerawanan-berulang.md` | usulan metode prioritas desa (matriks P1–P4, backtest) |
| `riset-tmat/TMAT.md` | riset TMAT SIMATAG/SIPALAGA |
| `temuan-aplikasi/DAFTAR-TEMUAN.md`, `temuan-menu-peran/` | temuan QA aplikasi |
| `user-manual/` (+ `99-DAFTAR-KONFIRMASI.md`, `L1-glosarium.md`) | draf user manual |
| `handover/HANDOVER-JAGA-RIMBA-DSS-2026-12-07.md` | berkas ini |

Memori Claude Lead (`~/.claude/projects/-Users-waindo-app-dss/memory/`) memuat aturan di §5 secara terperinci; vault Obsidian `Apps/klhk-dss/` (mulai dari `00 Index.md`) memuat catatan harian.

---

## Langkah awal untuk agen baru (Windows `D:\app\dss`)

1. Clone: FE `AbeLegend/klhk-dss` (`main`), BE `yogichandras/klhk-dkss-be` (`feat/persetujuan`); `git pull --ff-only` sebelum bekerja; siapkan `.env` lokal dari pengelola (jangan dicetak).
2. Pasang Node (FE: `npm ci`, `npx tsc --noEmit`, `npm test`) dan .NET 10 SDK (BE: `dotnet test`).
3. Sambungkan VPN FortiClient ke jaringan KLHK; SSH ke `sipantau`; baca `dokumen/prosedur-rilis-be.md` dan memori §5 sebelum rilis apa pun.
4. Mulai membaca: catatan Obsidian 6 & 7 Des → `dokumen/qa-konsistensi/laporan-2026-12-06.md` → kode file kunci §2.
5. Hubungi Lead (t1) untuk tugas; jangan mengubah DB/server tanpa izin.
