# Berkas pendukung JAGA RIMBA DSS

Salinan berkas kerja dari `D:\app\dss` (Windows Server) per 15 Des 2026, di luar repo FE (`AbeLegend/klhk-dss`) dan BE (`yogichandras/klhk-dkss-be`).

| Folder | Isi |
|---|---|
| `claude-agents/` | definisi subagent Claude Code; salin ke `<akar kerja>/.claude/agents/` |
| `handover/`, `catatan/` | handover 7 Des 2026, tugas terbuka, brief, rancangan, laporan uji GPU |
| `dss/dokumen/output/pengawasan/` | Excel pengawasan proyek terhadap KAK + skrip pembuatnya + laporan |
| `tugas-kayu-sumatra/`, `tugas-kayu-obia-uji/` | SQL/skrip muat kandidat tumpukan kayu ke DB `dkss_dev` |
| `tugas-ksdae-satwa/` | SQL layer satwa KSDAE |
| `mockup/` | mockup menu |

Tidak termasuk (siapkan sendiri): `.env` BE (kredensial), kunci SSH, VPN, berkas KAK (PDF), dan data di server GPU `/data/kayu_obia`.
Jalur di dalam skrip masih memakai `D:\app\dss` atau `/d/app/dss`; sesuaikan bila dijalankan di mesin lain.
