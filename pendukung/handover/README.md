# Paket handover JAGA RIMBA DSS (7 Des 2026)

Untuk agen Claude Code/herdr baru di server Windows (kerja di `D:\app\dss`). Tanpa kredensial: rahasia (`.env`, OpenBao, akses VPN/SSH) diminta dari pengelola dan tidak pernah dikomit.

## Isi
| Berkas | Fungsi |
|---|---|
| `HANDOVER-JAGA-RIMBA-DSS-2026-12-07.md` | gambaran proyek, repo, server, prosedur rilis, aturan baku, tabel data, riwayat, peran |
| `TUGAS-TERBUKA-2026-12-07.md` | tugas terbuka per peran, prioritas, kriteria selesai, keputusan tertunda |
| `agents/lead.md`, `worker-peta.md`, `worker-data.md`, `worker-be.md`, `worker-fe.md`, `worker-dokumen.md` | definisi subagent Claude Code (frontmatter `name`, `description`, `tools` + system prompt Indonesia) |

## Cara pasang
1. Clone: FE `AbeLegend/klhk-dss` (branch `main`), BE `yogichandras/klhk-dkss-be` (branch `feat/persetujuan`) ke `D:\app\dss`.
2. Salin `agents\*.md` ke `D:\app\dss\.claude\agents\` (buat foldernya bila belum ada).
3. Taruh `HANDOVER-JAGA-RIMBA-DSS-2026-12-07.md` dan `TUGAS-TERBUKA-2026-12-07.md` di root `D:\app\dss\`. Sebagian rujukan memakai folder `dokumen/` (QA, brief, tugas); salin juga folder `dokumen/` bila ingin dokumen itu tersedia.
4. Pasang Node (FE: `npm ci`, `npx tsc --noEmit`, `npm test`) dan .NET 10 SDK (BE: `dotnet test`). Sambungkan VPN FortiClient dan siapkan SSH ke server sipantau (dari pengelola).
5. Mulai Claude Code di `D:\app\dss` (`claude`). Subagent di `.claude\agents` otomatis dikenali; periksa dengan `/agents`.

## Perintah pertama ke Lead
Mulai sesi dengan agen `lead` (pilih agen lead, mis. lewat `/agents` atau minta: "gunakan agen lead"), lalu kirim:

> Baca `HANDOVER-JAGA-RIMBA-DSS-2026-12-07.md` dan `TUGAS-TERBUKA-2026-12-07.md`. Lakukan `git pull --ff-only` di kedua repo, jalankan gate (tsc/lint/vitest dan dotnet test), laporkan status rilis terakhir (BE/FE live), lalu usulkan urutan tugas P1 dan bagikan ke worker. Jangan mengubah DB/server atau menghapus apa pun tanpa izin saya.

## Catatan
- Pengingat terjadwal (Selasa 8 Des 09:00 tugas 180, 09:02 tugas 174) hanya hidup di sesi Claude Code lama; tulis ulang di sesi baru.
- Angka rilis (BE154/FE153) dari Lead; verifikasi dengan `git log` dan server sebelum mengandalkannya.
- Pada Windows, perintah server (`docker`, skrip `~/.fe-karhutlaNN.sh`) dijalankan lewat SSH ke sipantau, bukan di Windows.
