"""Penyusun Excel pengawasan proyek JAGA RIMBA DSS terhadap KAK (penjaga-proyek, 15 Des 2026).

Jalankan: python buat_pengawasan.py  ->  PENGAWASAN-PROYEK-JAGA-RIMBA.xlsx di folder ini.
Status hanya "Selesai" bila ada bukti yang bisa diperiksa (rute FE, controller BE, tabel, commit, berkas).
Tanpa bukti = "Perlu konfirmasi". Sumber KAK: kak/KAK+Dashboard+Kehutanan+2026+11062026+2++Copy+2.pdf (29 hlm).
Bukti kode: FE AbeLegend/klhk-dss origin/main 5a500b9a, BE yogichandras/klhk-dkss-be origin/feat/persetujuan 6a44e0c7
(keduanya 14 Des 2026 22:40 WIB). Folder dokumen/ (qa-konsistensi, user-manual, brief) ada di mesin Lead, tidak diperiksa.

Pembaruan 15 Des 2026 (sore, subagent penjaga-proyek): butir "Perlu konfirmasi" diperiksa ulang terhadap kode
(FE origin/main 8e27b942, BE origin/feat/persetujuan 8f8ed918, BE origin/main 739574e3) dan berkas di D:\app\dss.
Perubahan status dicatat di RIWAYAT (jangan menghapus baris lama; tambahkan baris baru di bawah).
Kolom "Bab / hlm KAK" kini memakai nomor halaman PDF (lihat HLM_PDF), bukan perkiraan.
"""
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

HARI = date(2026, 12, 15)
KELUAR = Path(__file__).with_name("PENGAWASAN-PROYEK-JAGA-RIMBA.xlsx")
STATUS = ["Selesai", "Sebagian", "Sedang dikerjakan", "Belum", "Di luar lingkup", "Perlu konfirmasi"]
WARNA = {"Selesai": "C6EFCE", "Sebagian": "FFEB9C", "Sedang dikerjakan": "FFEB9C", "Belum": "FFC7CE",
         "Perlu konfirmasi": "E7E6E6", "Di luar lingkup": "DDEBF7"}
BOBOT = {"Selesai": 1.0, "Sebagian": 0.5, "Sedang dikerjakan": 0.5, "Belum": 0.0, "Perlu konfirmasi": 0.0}

FE = "FE main 5a500b9a"
BE = "BE feat/persetujuan 6a44e0c7"
FE2 = "FE origin/main 8e27b942"
BE2 = "BE origin/feat/persetujuan 8f8ed918"
BEM = "BE origin/main 739574e3"
USER_ROADMAP = "Pernyataan user 15 Des 2026"
CAT_ROADMAP = "Menurut user (15 Des 2026) dokumen sudah ada dari tim lain; menunggu berkas/lokasi sebagai bukti"
PIC_ROADMAP = "Tim lain (di luar tim DSS)"

# Keputusan user 15 Des 2026: semua dokumen keluaran dikumpulkan di D:/app/dss/output/ dan diperiksa sebagai bukti.
OUTPUT = Path(__file__).resolve().parents[2] / "output"


def draf_teknis(nama):
    """(bukti, catatan) untuk draf dokumen teknis; path hanya ditulis bila berkasnya benar-benar ada saat skrip dijalankan."""
    f = OUTPUT / "dokumen-teknis" / nama
    if f.is_file() and f.stat().st_size > 0:
        return f"output/dokumen-teknis/{nama} ({f.stat().st_size} bita saat diperiksa)", "Draf 15 Des 2026, belum ditinjau/disahkan"
    return "-", "Draf sedang disusun worker-dokumen (berkas belum ada di output/dokumen-teknis saat diperiksa)"


# (bab/hlm, kelompok, butir lingkup, keluaran diminta, status, bukti, PIC, catatan/kesenjangan)
L = [
    # ---------------- 4. Ruang lingkup ----------------
    ("4.1 / hlm 4", "A. Ruang lingkup", "Voice command menyajikan data kehutanan (spasial & non-spasial) dalam bentuk peta, grafik, tabel",
     "Fitur perintah suara", "Sebagian",
     f"{FE}: src/components/jagarimba/organisms/VoiceCommandButton, hook useVoiceCommand, lib/jagarimba/voiceDecision (dipasang di ContainerApp)",
     "worker-fe", "Ada tombol & keputusan perintah; cakupan perintah ke peta/grafik/tabel semua modul belum diverifikasi. Uji fungsional belum ada."),
    ("4.2.1 / hlm 4", "B. Dashboard - Tools", "Sinkronisasi data Monitoring dan data Dashboard",
     "Data dashboard = data monitoring", "Sebagian",
     f"{BE}: BackgroundJob (Hangfire, 33 berkas: AirGambut, Analisis, sinkron Gakum, PPKH); FE rute monitoring/, monitoring-server/",
     "worker-be", "Sinkron terjadwal ada untuk sebagian unit; belum ada matriks sinkron per unit Eselon I dan bukti kesegaran data per sumber."),
    ("4.2.1 / hlm 4", "B. Dashboard - Tools", "Penyajian data dashboard berdasarkan alur proses bisnis: tabular, grafik, peta terkini; menarik, terstruktur, user friendly",
     "Halaman dashboard per unit", "Sebagian",
     f"{FE}: ±180 halaman jagarimba (planologi-*, phl-*, ps-*, gakum-*, pdas-*, ksdae-*, bp2sdm-*, setjen-*, itjen-*, dashboard-1-*); grafik 64 berkas",
     "worker-fe", "Modul Gakkum/PKHL (Luas Karhutla, Kerawanan) paling matang; konsistensi alur proses bisnis per unit belum dinilai; mockup final belum disahkan (lihat Keluaran 2)."),
    ("4.2.1 / hlm 4", "C. Web GIS", "Identify dan Summary menggambarkan analisis spasial antar IGT",
     "Identify + summary antar IGT", "Sebagian",
     f"{BE}: WebServiceController.Identify.cs, WebServiceAnalisisUnionIgt, General/WebService/Identify/IdentifyDb.cs; {FE}: PanelIdentify, lib/jagarimba/identifyJalan.ts",
     "worker-be / worker-peta", "Identify berjalan (termasuk layer MVT BE); 'summary antar IGT' (union) ada endpoint, uji fungsional pasca-rilis belum tercatat di repo."),
    ("4.2.1 / hlm 4", "C. Web GIS", "Upload SHP berfungsi responsif",
     "Unggah SHP", "Selesai",
     f"{FE}: OverlaySHP, lib/jagarimba/util/shpMultiUpload.ts; {BE}: AkpsGeometryReader (pasangan .prj, batas SHP 30 MB, commit d08a48a4)",
     "worker-fe", "Tes AkpsRnrCheckTests.Shp_EntriAnehDiabaikan_EkstensiBesarDiterima GAGAL sejak d08a48a4 (temuan 14 Des) - perlu perbaikan worker-be."),
    ("4.2.1 / hlm 4", "C. Web GIS", "Fungsi pencarian menampilkan lokasi spesifik (AOI)",
     "Pencarian lokasi", "Selesai",
     f"{FE}: molecules/OverlaySearch, templates/FloatNavbar (widget Search ArcGIS)", "worker-fe", "Verifikasi visual pasca-rilis disarankan."),
    ("4.2.1 / hlm 4", "C. Web GIS", "Penampilan IGT sesuai aturan skala penyajian (generalisasi)",
     "Generalisasi per skala", "Sebagian",
     f"{BE}: ZoomMin/ST_Simplify di tile MVT (KarhutlaGakkum*, InfraGambut, KsdaePilotKk, KayuObiaUji kluster z4-9); {FE}: minScale di lib/general/arcgisLayer.ts",
     "worker-data / worker-peta", "Tugas 174 (generalisasi z3-z6 Kerawanan) dihentikan; layer harimau z5-z8 masih 4-9 dtk per petak (14 Des). Layer ArcGIS eksternal tidak dikendalikan."),
    ("4.2.1 / hlm 4", "C. Web GIS", "Penempatan tools proporsional",
     "Tata letak tools peta", "Perlu konfirmasi", f"{FE2}: src/components/jagarimba/templates/FloatNavbar, src/app/jagarimba/map-interaktif/page.tsx", "worker-fe",
     "Komponen tools ada di kode; kriteria 'proporsional' bersifat penilaian pengguna dan belum ada mockup/berita acara yang mengesahkannya."),
    ("4.2.2 / hlm 4", "D. Early Warning", "Otomatisasi pengunduhan data setiap ketersediaan citra se-Indonesia: MODIS/VIIRS",
     "Unduh otomatis hotspot", "Sebagian",
     f"{BE}: integrasi GAKUM (hotspot/sebaran, sinkron terjadwal), FE gakum-1-*", "worker-be", "Bersumber dari layanan unit (bukan unduh citra mentah); cakupan & jadwal perlu dicatat."),
    ("4.2.2 / hlm 4", "D. Early Warning", "Otomatisasi pengunduhan citra Sentinel-2",
     "Unduh otomatis Sentinel", "Sedang dikerjakan",
     "kayu_obia (nasional.py, harian.py; server GPU + jagarimba, timer harian 02:00 WIB); Sumatra 97/512 unduhan (14 Des 21:19)",
     "worker-data", "Nasional bertahap: Kalimantan dijeda, Sumatra berjalan; laju jagarimba lambat (gagal baca S3)."),
    ("4.2.2 / hlm 4", "D. Early Warning", "Otomatisasi pengunduhan citra Landsat",
     "Unduh otomatis Landsat", "Sebagian",
     f"{BE}: Infrastructure LANDSAT, LandsatSummary*, ProcessFormulaLandsat; FE manajemen/landsat, early-warning/*",
     "worker-be / worker-data", "Prototipe GPU dNBR/masker UTM (11 Des) belum produksi."),
    ("4.2.2 / hlm 4", "D. Early Warning", "Otomatisasi pengunduhan citra NICFI dan Gaofen",
     "Unduh otomatis NICFI/Gaofen", "Belum", "Tidak ditemukan kata kunci NICFI/Planet/Gaofen di FE/BE", "Lead", "Perlu keputusan sumber & lisensi (NICFI Planet, Gaofen)."),
    ("4.2.2 / hlm 4", "D. Early Warning", "Optimalisasi algoritma devegetasi (EWS eksisting)",
     "Algoritma devegetasi teroptimasi", "Sebagian",
     "Root: MATRIKS-UJI-GPU-LANDSAT-2026-12-10.md, PROTOTIPE-DNBR-PER-ADEGAN-2026-12-11.md, LAPORAN-KEUNGGULAN-GPU-2026-12-11.pdf",
     "worker-data", "Uji & prototipe GPU ada; belum menggantikan EWS eksisting di produksi."),
    ("4.3 / hlm 4", "E. Manajemen pengguna", "Manajemen pengguna untuk dashboard / Early Warning",
     "Kelola user, role, menu, permission", "Selesai",
     f"{FE}: manajemen/user-management, manajemen/menu; {BE}: UserController, RoleController, Permission, RequirePermission (113 berkas), lib/jagarimba/akses.ts",
     "worker-be", "Kontrol akses per halaman & endpoint aktif (hak akses 27/10/2026)."),
    ("4.4 / hlm 4", "F. Satu data & integrasi", "Layanan satu data berdasarkan proses bisnis unit Eselon I (Planologi/PHL/PS/GAKUM/PDASRH/KSDAE/BP2SDM/SEKJEN/lainnya)",
     "Integrasi data unit", "Sebagian",
     f"{BE}: Infrastructure AIRGAMBUT, AKPS, AMDAL, GAKUM, GOKUPS, ITJEN, KSDAE, LANDSAT, NAS, PHL, SIMONTANA, SIMPASDOK, SINERGY, SIPDASRH; FE halaman per unit",
     "worker-be", "Matriks sumber per unit (API vs salinan DB, frekuensi) belum ada; status integrasi PS/BP2SDM/SEKJEN perlu konfirmasi."),
    ("4.5 / hlm 5", "F. Satu data & integrasi", "Rules and relations per proses bisnis Eselon I",
     "Aturan & relasi bisnis", "Sebagian",
     f"{BE}: Workflow* (Definition/Step/Transition/Field/Notification); FE */tindak-lanjut/*", "worker-be", "Workflow generik ada; pemetaan aturan per unit belum terdokumentasi."),
    ("4.6 / hlm 5", "G. Analisis & visualisasi", "Algoritma model perhitungan (tools DSS) spasial berbasis vektor",
     "Model perhitungan vektor", "Sebagian",
     f"{BE}: Kerawanan (RAWAN_KARHUTLA_2026_*), Irisan, Infrastruktur Gambut (skor), Berulang, TMAT; kayu_obia OBIA tumpukan kayu",
     "worker-data", "Kuat di Gakkum/PKHL; unit lain belum punya model perhitungan. Parameter skor Infra Gambut masih usulan kebijakan."),
    ("4.7 / hlm 5", "G. Analisis & visualisasi", "Visualisasi data & hasil analisis terintegrasi dalam display interaktif",
     "Display interaktif", "Sebagian",
     f"{FE}: map-interaktif, gakum-1-1 (kartu+grafik+peta+modal Zoom), early-warning/tumpukan-kayu (peta kluster+poligon)", "worker-fe", ""),
    ("4.8 / hlm 5", "H. Roadmap", "Kajian kondisi eksisting dan kebutuhan pengembangan DSS", "Bagian dokumen roadmap", "Perlu konfirmasi",
     USER_ROADMAP, PIC_ROADMAP, CAT_ROADMAP + "."),
    ("4.8 / hlm 5", "H. Roadmap", "Analisis kesenjangan (gap analysis) dan arah pengembangan", "Bagian dokumen roadmap", "Perlu konfirmasi",
     USER_ROADMAP, PIC_ROADMAP, CAT_ROADMAP + ". Excel pengawasan ini dapat menjadi masukan gap analysis aplikasi."),
    ("4.8 / hlm 5", "H. Roadmap", "Roadmap data, aplikasi, layanan, interoperabilitas", "Bagian dokumen roadmap", "Perlu konfirmasi",
     USER_ROADMAP, PIC_ROADMAP, CAT_ROADMAP + "."),
    ("4.8 / hlm 5", "H. Roadmap", "Roadmap pemanfaatan AI, machine learning, EWS", "Bagian dokumen roadmap", "Perlu konfirmasi",
     USER_ROADMAP, PIC_ROADMAP, CAT_ROADMAP + ". Bahan dari tim DSS: RANCANGAN-MODUL-TUMPUKAN-KAYU-OBIA-2026-12-13.md, USULAN-PERCEPATAN-FORECAST-FIRE-1KM-2026-12-11.md."),
    ("4.8 / hlm 5", "H. Roadmap", "Roadmap infrastruktur, tata kelola, kapasitas SDM", "Bagian dokumen roadmap", "Perlu konfirmasi",
     USER_ROADMAP, PIC_ROADMAP, CAT_ROADMAP + "."),
    ("4.8 / hlm 5", "H. Roadmap", "Tahapan implementasi, prioritas, rekomendasi strategis", "Bagian dokumen roadmap", "Perlu konfirmasi",
     USER_ROADMAP, PIC_ROADMAP, CAT_ROADMAP + "."),
    ("4.8 / hlm 5", "H. Roadmap", "Roadmap kebijakan pengembangan DSS", "Bagian dokumen roadmap", "Perlu konfirmasi",
     USER_ROADMAP, PIC_ROADMAP, CAT_ROADMAP + "."),
    ("4.8 / hlm 5", "H. Roadmap", "Roadmap keamanan data DSS", "Bagian dokumen roadmap", "Perlu konfirmasi",
     USER_ROADMAP, PIC_ROADMAP, CAT_ROADMAP + "."),
    ("4.8 / hlm 5", "H. Roadmap", "Dokumen Roadmap Pengembangan DSS Kehutanan Jaga Rimba", "Dokumen final", "Perlu konfirmasi",
     USER_ROADMAP, PIC_ROADMAP, CAT_ROADMAP + ". Keluaran wajib no. 5."),
    ("4.9 / hlm 5", "I. Pelatihan & dukungan", "Pelatihan pengguna tools DSS", "Pelatihan + materi", "Belum", "-", "Lead", "Terjadwal bulan 6 (Lampiran 1, 6.7)."),
    ("4.10 / hlm 5", "I. Pelatihan & dukungan", "2 tenaga ahli IT/GIS selama kontrak", "Personel", "Perlu konfirmasi", "Administratif, di luar repo", "PPK/Lead", ""),
    ("4.11 / hlm 5", "I. Pelatihan & dukungan", "Maintenance sistem 12 bulan sejak serah terima", "Pemeliharaan", "Di luar lingkup",
     "Dimulai setelah serah terima", "Lead", "Belum jatuh tempo; siapkan SOP rilis/rollback sebagai bekal (sudah ada prosedur canary)."),
    # ---------------- 5. Keluaran ----------------
    ("5.1 / hlm 5", "J. Keluaran", "Dokumen & softcopy desain sistem DSS", "Dokumen desain", "Sebagian",
     "D:/app/dss/RANCANGAN-MODUL-TUMPUKAN-KAYU-OBIA-2026-12-13.md; klhk-dkss-be/docs/superpowers/specs/2026-12-12-pusbang-roadmap-karhutla-design.md "
     "(draf konsep modul PUSBANG, 'menunggu persetujuan', berkas di working tree, tidak terlacak git); klhk-dkss-be/deploy/openbao/README.md; "
     "HANDOVER-JAGA-RIMBA-DSS-2026-12-07.md (arsitektur & prosedur rilis)",
     "worker-dokumen", "Hanya rancangan per modul (2 modul) dan catatan serah-terima; belum ada dokumen desain sistem terpadu DSS "
     "(arsitektur, data, integrasi) dalam format keluaran KAK. dokumen/brief tidak ada di mesin ini."),
    ("5.2 / hlm 5", "J. Keluaran", "Mockup finalisasi Dashboard & Early Warning", "Mockup final", "Sebagian",
     "mockup/menu-jagarimba (atas.html, index.html)", "worker-fe", "Hanya mockup menu; mockup per halaman dan pengesahan belum ada."),
    ("5.3.1a / hlm 6", "J. Keluaran", "Website dashboard Kehutanan tersedia", "Website live", "Selesai",
     "https://jagarimba.kehutanan.go.id/jagarimba/ (login 200, 14 Des)", "Lead", "Domain berbeda dengan KAK (lihat 3.2.n)."),
    ("5.3.1b / hlm 6", "J. Keluaran", "API terintegrasi antar sistem unit kerja (Planologi/PHL/PS/GAKUM/PDAS/KSDAE/SEKJEN/lainnya)",
     "Integrasi API", "Sebagian", "Lihat baris 4.4", "worker-be", ""),
    ("5.3.2a / hlm 6", "J. Keluaran", "Terunduhnya data citra se-Indonesia (MODIS/VIIRS/Sentinel/Landsat/NICFI)", "Data citra terunduh", "Sebagian",
     "Lihat baris 4.2.2; Sentinel Sumatra ±19% (14 Des), Kalimantan dijeda", "worker-data", "NICFI belum."),
    ("5.3.2b / hlm 6", "J. Keluaran", "Manajemen pengguna dashboard/EWS", "Fitur", "Selesai", "Lihat baris 4.3", "worker-be", ""),
    ("5.3.2c / hlm 6", "J. Keluaran", "Modul monitoring EWS berdasarkan waktu, provinsi, kab/kota, pengelola (PBPH, PPKH, KPH, PS, Pelepasan, dll.)",
     "Modul monitoring EWS", "Sebagian",
     f"{FE}: early-warning/[landsatSummaryId]/[provId]/[kabkotId], screens (earlywarning) prov/kabkot/kph/landsat, EwsSummaryTab/EwsAnalysisTab",
     "worker-fe", "Filter waktu/prov/kab/KPH ada; pengelola PBPH/PPKH/PS/Pelepasan perlu diverifikasi."),
    ("5.3.2d / hlm 6", "J. Keluaran", "Pesan singkat EWS terkirim ke pengguna terdaftar lewat pesan digital", "Notifikasi pesan", "Sebagian",
     f"{FE}: early-warning/*/*/sms, manajemen/sms-blast; {BE}: SmsBlastingController, GakumHguSawitBlastJob, Notification/UserNotification",
     "worker-be", "Pengiriman nyata ke pengguna terdaftar & kanal (SMS/WA) perlu bukti uji kirim."),
    ("5.3.2e / hlm 6", "J. Keluaran", "Terbangunnya sistem early warning", "Sistem EWS", "Sebagian",
     "EWS devegetasi (Landsat), Tumpukan Kayu OBIA (halaman + peta, 14 Des), Kerawanan karhutla", "Lead", ""),
    ("5.4 / hlm 6", "J. Keluaran", "Source code diserahkan dalam repository git", "Repo git", "Selesai",
     "GitHub AbeLegend/klhk-dss (853 commit sejak Jun 2026), yogichandras/klhk-dkss-be (634 commit); kayu_obia lokal (8 commit, belum di remote?)",
     "Lead", "kayu_obia: banyak perubahan belum di-commit dan belum punya remote [PERLU KONFIRMASI]."),
    ("5.5 / hlm 6", "J. Keluaran", "Dokumen Roadmap Pengembangan DSS", "Dokumen", "Perlu konfirmasi", USER_ROADMAP, PIC_ROADMAP,
     CAT_ROADMAP + ". Butir yang sama dengan 4.8 (dokumen final). Berkas docs/Roadmap Karhut 11 Des Malam di repo BE adalah "
     "Roadmap Pencegahan Kebakaran Hutan 2027 (78 hlm), bukan Roadmap DSS."),
    ("5.6a / hlm 6", "K. Dokumen teknis", "Komponen fitur dan fungsi tools DSS", "Dokumen", "Perlu konfirmasi", "dokumen/user-manual (draf, mesin Lead)", "worker-dokumen", ""),
    ("5.6b-i / hlm 6", "K. Dokumen teknis", "UML Use Case diagram", "Diagram", "Sedang dikerjakan", *draf_teknis("01-UML-USE-CASE.md")[:1], "worker-dokumen", draf_teknis("01-UML-USE-CASE.md")[1]),
    ("5.6b-ii / hlm 6", "K. Dokumen teknis", "UML Activity diagram", "Diagram", "Sedang dikerjakan", *draf_teknis("02-UML-ACTIVITY.md")[:1], "worker-dokumen", draf_teknis("02-UML-ACTIVITY.md")[1]),
    ("5.6c / hlm 6", "K. Dokumen teknis", "Data Flow Diagram (DFD)", "Diagram", "Sedang dikerjakan", *draf_teknis("03-DFD.md")[:1], "worker-dokumen", draf_teknis("03-DFD.md")[1]),
    ("5.6d / hlm 6", "K. Dokumen teknis", "Entity Relationship Diagram (ERD)", "Diagram", "Sedang dikerjakan", *draf_teknis("04-ERD.md")[:1], "worker-dokumen", draf_teknis("04-ERD.md")[1]),
    ("5.6e / hlm 6", "K. Dokumen teknis", "Class Diagram", "Diagram", "Sedang dikerjakan", *draf_teknis("05-CLASS-DIAGRAM.md")[:1], "worker-dokumen", draf_teknis("05-CLASS-DIAGRAM.md")[1]),
    ("5.6f / hlm 6", "K. Dokumen teknis", "Dokumen metodologi pelaksanaan pekerjaan", "Dokumen", "Perlu konfirmasi", "Bagian Laporan Pendahuluan", "Lead", ""),
    ("5.7 / hlm 6", "K. Dokumen teknis", "Dokumen User Acceptance Test (UAT)", "Dokumen UAT", "Belum",
     "QA konsistensi & uji Chrome ada (dokumen/qa-*), bukan UAT formal", "worker-dokumen", "Terjadwal bulan 5 (Lampiran 1, 5.5)."),
    ("5.8a / hlm 6", "L. Laporan & rapat", "Laporan pendahuluan (≤1 bln sejak SPMK, 2 eks A4)", "Laporan", "Perlu konfirmasi", "Di luar repo", "Lead", ""),
    ("5.8b / hlm 6", "L. Laporan & rapat", "Laporan bulanan (bulan 2-6)", "Laporan", "Perlu konfirmasi", "Di luar repo", "Lead", ""),
    ("5.8c / hlm 7", "L. Laporan & rapat", "Laporan akhir", "Laporan", "Belum", "-", "Lead", "Akhir kontrak."),
    ("5.9 / hlm 7", "L. Laporan & rapat", "Manual penggunaan (2 eks A4)", "Manual", "Sebagian",
     "dokumen/user-manual (draf; 42 pertanyaan konfirmasi menunggu user, TUGAS-TERBUKA 7 Des)", "worker-dokumen", ""),
    ("5.10 / hlm 7", "L. Laporan & rapat", "Video tutorial (animasi/screen recorder)", "Video", "Belum", "-", "worker-dokumen", ""),
    ("5.11a / hlm 7", "L. Laporan & rapat", "Rapat kick-off (konsinyasi, 30 org)", "Rapat", "Perlu konfirmasi", "Di luar repo", "Lead", ""),
    ("5.11b / hlm 7", "L. Laporan & rapat", "3x rapat pembahasan progres", "Rapat", "Perlu konfirmasi", "Di luar repo", "Lead", ""),
    ("5.11c / hlm 7", "L. Laporan & rapat", "Rapat laporan akhir & pelatihan (Bogor)", "Rapat", "Belum", "-", "Lead", ""),
    # ---------------- 3. Standar keamanan & teknis ----------------
    ("3.2.a / hlm 3", "M. Keamanan (BSSN 4/2021)", "Otentikasi", "Login aman", "Selesai",
     f"{BE}: Identity User/Application, Captcha (GenerateCaptcha/ValidateCaptcha), token JWT; FE login + Turnstile", "worker-be", ""),
    ("3.2.b / hlm 3", "M. Keamanan (BSSN 4/2021)", "Manajemen sesi", "Sesi", "Sebagian", "Cookie token + kedaluwarsa (axios 401 -> login)", "worker-be",
     "Kebijakan timeout & pencabutan sesi perlu ditinjau."),
    ("3.2.c / hlm 3", "M. Keamanan (BSSN 4/2021)", "Kontrol akses", "RBAC", "Selesai",
     f"{BE}: RequirePermission (AnyOf), AlwaysEnforce, AllowApp; FE useGuardHalaman/akses.ts", "worker-be", ""),
    ("3.2.d / hlm 3", "M. Keamanan (BSSN 4/2021)", "Validasi input", "Validasi", "Sebagian",
     "Validasi parameter petak/kode daftar-putih (tile, info, citra), validasi SHP", "worker-be", "Belum ada audit menyeluruh semua endpoint."),
    ("3.2.e / hlm 3", "M. Keamanan (BSSN 4/2021)", "Kriptografi", "Enkripsi", "Sebagian", "HTTPS publik; rahasia di OpenBao (OpenBaoConfiguration, RequiredSecrets)", "worker-be", ""),
    ("3.2.f / hlm 3", "M. Keamanan (BSSN 4/2021)", "Penanganan error dan pencatatan log", "Log aktivitas", "Selesai",
     f"{BE}: General/Audit (AuditLogHandlers, AuditLogQueue); FE itjen-1-6 (audit log)", "worker-be", ""),
    ("3.2.g / hlm 3", "M. Keamanan (BSSN 4/2021)", "Proteksi data", "Server diperkuat", "Sebagian",
     f"{BE2}: Dockerfile baris 50 'USER $APP_UID' (kontainer non-root, commit 4e055b99); rahasia lewat OpenBao (deploy/openbao: kebijakan dkss-api/dkss-job); "
     f"{BEM}: SECURITY_REVIEW.md, SECURITY_RESCAN_2026-11-23.md, SECURITY_RECHECK_2026-11-24.md (commit 050494bb)",
     "Lead", "Bukti hanya tingkat aplikasi/kontainer. Penguatan host server (firewall, patch, cadangan, akses SSH) belum ada buktinya. "
     "Temuan 4 review keamanan: rahasia lama masih di riwayat git, rotasi belum tercatat [PERLU KONFIRMASI]; "
     "rekomendasi peran DB non-superuser untuk SQL tersimpan belum terlihat tindak lanjutnya."),
    ("3.2.h / hlm 3", "M. Keamanan (BSSN 4/2021)", "Keamanan komunikasi (HTTPS/SSL)", "HTTPS", "Selesai", "https://jagarimba.kehutanan.go.id", "Lead", ""),
    ("3.2.i / hlm 4", "M. Keamanan (BSSN 4/2021)", "Pengendalian kode bahaya", "Anti-malware", "Sebagian",
     f"{BE2}: JAGA.RIMBA.Core/Helper/UploadFileRules.cs (daftar izin ekstensi per FileType, tolak berkas eksekusi/skrip) + Tests/UploadFileRulesTests.cs; "
     "WorkflowFieldValidationSqlSafety.cs (penyaring SQL tersimpan, termasuk ts_stat) + SqlSafetyTests.cs",
     "Lead", "Hanya pencegahan lewat penyaringan tipe berkas dan SQL. Tidak ditemukan pemindaian malware/antivirus atas berkas unggahan "
     "(kata kunci clamav/antivirus/malware nihil di BE); perlindungan di server tidak dapat diperiksa."),
    ("3.2.j / hlm 4", "M. Keamanan (BSSN 4/2021)", "Logika bisnis sesuai alur", "Workflow", "Sebagian", "Workflow engine BE", "worker-be", ""),
    ("3.2.k / hlm 4", "M. Keamanan (BSSN 4/2021)", "File: batas ukuran, tipe, jumlah; simpan di luar web root", "Validasi unggahan", "Sebagian",
     "Batas SHP 30 MB (d08a48a4), NasService", "worker-be", "Tes SHP gagal (lihat 4.2.1 Upload SHP)."),
    ("3.2.l / hlm 4", "M. Keamanan (BSSN 4/2021)", "Keamanan API dan web service", "API aman", "Sebagian",
     f"{BE}: LimitRequests (128 berkas), RequirePermission, proksi token di FE", "worker-be", f"Review keamanan kode (bukan uji penetrasi) tercatat 23-24 Nov 2026 di {BEM} SECURITY_*.md; tindak lanjut terlihat di kode: "
     "migrasi 202611301000/202612030900 AccessControlEnforce (mode ENFORCE), AlwaysEnforce di Role/UserController. Uji penetrasi dinamis belum tercatat."),
    ("3.2.m / hlm 4", "M. Keamanan (BSSN 4/2021)", "Keamanan konfigurasi", "Konfigurasi aman", "Sebagian",
     "Rahasia di OpenBao/env, rilis canary + uji asap", "Lead", "Password Redis direset butuh token OpenBao (ditunda)."),
    ("3.2.n / hlm 4", "M. Keamanan (BSSN 4/2021)", "Penggunaan domain pktl.menlhk.go.id", "Domain", "Perlu konfirmasi",
     "Live di jagarimba.kehutanan.go.id (pencatatan 14 Des; cek HTTP 15 Des dari mesin ini gagal tersambung untuk kedua domain, kemungkinan jaringan)", "PPK/Lead",
     "Deviasi dari KAK hlm 6 (pktl.menlhk.go.id) - minta konfirmasi tertulis PPK."),
    ("3.2.o / hlm 4", "M. Keamanan (BSSN 4/2021)", "Database tetap di sistem eksisting; baca spesifik per aplikasi/API", "Arsitektur data", "Sebagian",
     "Integrasi lewat API unit; namun banyak tabel turunan disalin ke dkss_dev", "worker-data", "Perlu justifikasi tabel turunan (kinerja) di dokumen desain."),
    ("3.2.p / hlm 4", "M. Keamanan (BSSN 4/2021)", "Hanya membaca data sumber, tidak mengubah sumber unit", "Read-only sumber", "Sebagian",
     f"{BE2}: audit kata kunci di 14 proyek Infrastructure/*: tidak ada PUT/DELETE/PATCH ke sistem unit; POST dipakai untuk token/pencarian "
     "(KSDAE, SIPDASRH, SIMPASDOK, SIMONTANA, Landsat) dan layanan milik sendiri (NAS, pipeline Landsat). "
     "Pengecualian: AkpsService.PostFeedback -> AKPS '/Jagarimba/Feedback', dipanggil ProcessWorkflowTaskHandler.cs:782",
     "worker-be", "Ada satu jalur tulis ke sistem unit (umpan balik workflow ke AKPS). Perlu konfirmasi tertulis bahwa jalur ini disepakati pemilik AKPS; "
     "bila ya, catat sebagai pengecualian di dokumen desain. Audit berbasis kata kunci, bukan penelusuran tiap job sinkron/akses DB langsung."),
    ("3.1 / hlm 3", "N. Proses SDLC", "Tahapan SDLC: perencanaan, analisis, desain awal (mockup), desain program, implementasi, uji coba",
     "Artefak per tahap", "Sebagian", "Implementasi & uji (tes otomatis BE ±3.000, FE ±2.600) kuat; artefak perencanaan/desain kurang", "Lead", ""),
]

# ---------------- Pembaruan 15 Des 2026 (siang-2): bukti dari D:/app/dss/output/ ----------------
# Lima PDF dibaca lewat ekstraksi teks (PyMuPDF); nomor halaman = halaman PDF.
LP = "output/Laporan Pendahuluan.pdf"
LB1, LB2, LB3, LB4 = (f"output/Laporan Bulanan/Laporan Bulanan {i}.pdf" for i in (1, 2, 3, 4))
PIC_RM = "TA Penyusun Roadmap, PT Waindo SpecTerra (menurut user: tim lain)"
CAT_RM = ("Dokumen Roadmap sendiri belum ada di output/; bukti hanya ringkasan paparan 28 Okt 2026 (draf). "
          f"Menurut {LB4} hlm 20 & 86 finalisasi mundur ke Nov, dokumen final diusulkan 14 Des 2026. Menunggu berkas.")
BUKTI_RM = f"{LB4} hlm 53-87 (Lampiran 4, paparan Roadmap 2027-2031: dokumen induk + 01-08 + Proses Bisnis)"

# kunci: (kode, awal teks butir) -> (status baru | None, bukti baru | None, PIC baru | None, catatan baru | None, mode)
# mode "ganti" mengganti bukti/catatan; "tambah" menambahkannya di belakang isi lama.
PEMBARUAN_2 = {
    ("5.8a", "Laporan pendahuluan"): ("Sebagian",
        f"{LP} (154 hlm; sampul hlm 1: PT Waindo SpecTerra; kata pengantar hlm 2: Jakarta, Juli 2026; metodologi hlm 69-115; personel hlm 121-122; "
        f"jadwal hlm 148-152). {LB1} hlm 5: 'telah diselesaikan dan diserahkan'",
        "Penyedia (PT Waindo SpecTerra) / Lead",
        "Dokumen ada dan memuat isi yang diminta KAK (program kerja, metodologi, personel, rencana, keluaran, jadwal). Belum Selesai karena: "
        "tidak ada tanda terima/pengesahan PPK maupun bukti 2 eksemplar; tanggal serah (batas 1 bulan sejak 2 Jul 2026) tidak tercatat; "
        "hlm 149 dan 151 masih memuat catatan 'pada dokumen final ... akan disajikan' (Gantt, matriks keterlacakan), jadi salinan ini tampak belum final; "
        "personel hanya per jabatan, tanpa nama.", "ganti"),
    ("5.8b", "Laporan bulanan"): ("Sebagian",
        f"{LB1} (36 hlm, 2-31 Jul 2026); {LB2} (100 hlm, 1-31 Agu); {LB3} (33 hlm, 1-30 Sep); {LB4} (131 hlm, 1-31 Okt)",
        "Penyedia (PT Waindo SpecTerra) / Lead",
        "KAK hlm 10: tiap akhir bulan mulai bulan ke-2 s.d. ke-6 = 5 laporan (RAB hlm 28: 10 eks = 5 x 2). Ada 4 (penyedia menomori Juli sebagai ke-1 dan "
        "merencanakan 6). Laporan ke-5 (November) sudah jatuh tempo tetapi tidak ada di output/; ke-6 belum jatuh tempo. Tanpa tanda terima/pengesahan. "
        f"{LB3} hlm 28-29 menyebut dirinya masih draf (bukti realisasi belum lengkap) dan mencatat selisih Faktur Termin 1 vs Kurva-S belum direkonsiliasi. "
        "Lampiran 'Risalah & Dokumentasi' Bulan 1-3 disebut di daftar lampiran tetapi tidak termuat di PDF.", "ganti"),
    ("5.6f", "Dokumen metodologi"): ("Sebagian",
        f"{LP} Bab 3 Metodologi Pelaksanaan (hlm 69-115) dan Bab 4 Manajemen Proyek (hlm 116-144: tahapan I-IX, WBS, mutu, risiko)",
        "Penyedia / Lead",
        "Metodologi ada sebagai bagian Laporan Pendahuluan, bukan dokumen teknis tersendiri seperti butir 6f; belum ada pengesahan.", "ganti"),
    ("5.6a", "Komponen fitur"): ("Sebagian",
        f"{LP} hlm 98-101 (Functional Requirement Specification, Tabel 3.13-3.19: dashboard, EWS, integrasi, data, pengguna, analitik); "
        f"{LB4} hlm 121-124 (panduan voice command: daftar perintah)",
        "Penyedia / worker-dokumen",
        "Yang ada adalah daftar kebutuhan fungsional (rencana, Juli 2026) dan panduan satu fitur; belum ada dokumen komponen fitur dan fungsi sesuai aplikasi "
        "yang terbangun. dokumen/user-manual tidak ada di mesin ini.", "ganti"),
    ("5.11a", "Rapat kick-off"): ("Sebagian",
        f"{LB1} hlm 5: Rapat Pendahuluan 14 Jul 2026, Intercontinental Hotel Jakarta; {LB1} hlm 32-34: tindak lanjut 7 poin bahasan rapat",
        "Penyedia / Lead",
        "Hanya pernyataan di laporan penyedia. Lampiran 'Risalah & Dokumentasi' (hlm 35) tidak termuat di PDF: tidak ada notulen, daftar hadir 30 peserta, "
        "atau foto yang bisa diperiksa.", "ganti"),
    ("5.11b", "3x rapat"): ("Sebagian",
        f"I: 24 Agu 2026, Hotel FX Sudirman ({LB2} hlm 41, 47; materi narasumber hlm 58-99). II: 28 Sep 2026 ({LB3} hlm 15). "
        f"III: 28 Okt 2026, Hotel Harris FX Sudirman ({LB4} hlm 126-130: MoM No. 004/WS-Kemenhut/IT/X/2026 + 4 foto bergeotag)",
        "Penyedia / Lead",
        "Ketiga rapat dilaporkan terlaksana. Hanya rapat III yang bernotulen dan berfoto di PDF; rapat I hanya materi paparan; rapat II hanya disebut "
        "(lampiran MoM tidak termuat). Tidak ada daftar hadir; tanda tangan MoM tidak terlihat.", "ganti"),
    ("4.10", "2 tenaga ahli"): (None,
        f"{LP} hlm 121-122 (Tabel 4.1: 10 personel per jabatan, tanpa nama); {LB1} hlm 5 (Team Leader disebut nama); {LB4} hlm 128 (System Analyst disebut nama)",
        None,
        "Komposisi tim inti ada, tetapi 2 tenaga ahli IT/GIS pendukung (KAK 4.10 dan Bab 10) tidak teridentifikasi; butuh SK/kontrak/daftar personel bernama.", "ganti"),
    ("4.2.1", "Penempatan tools"): (None, None, None,
        f" Laporan bulanan tidak memuat mockup/pengesahan tata letak tools peta ({LB2} hlm 41 hanya mencatat bobot 'penyusunan mockup').", "tambah"),
    ("3.2.n", "Penggunaan domain"): (None,
        f"; {LP} hlm 29: penyedia menulis 'pktl.menlhk.go.id (dalam hal ini kemenhut.go.id)'; {LB4} hlm 48: tautan jagarimba.kehutanan.go.id", None,
        " Tafsir penyedia di Laporan Pendahuluan bukan persetujuan PPK, dan domain live (kehutanan.go.id) juga berbeda dari yang ditulisnya.", "tambah"),
    ("5.1", "Dokumen & softcopy desain"): (None,
        f"; {LP} hlm 67 (Tabel 2.3 arsitektur enterprise), hlm 84 (ringkasan assessment EA); {LB1} hlm 3-5 (baseline 9 sistem, tech stack, arsitektur target)", None,
        f" Laporan Pendahuluan hlm 148 menjadwalkan Dokumen Desain Sistem di bulan II; {LB3} hlm 29 masih merencanakan Technical Architecture Document "
        "formal di bulan IV. Dokumen itu tidak ada di output/.", "tambah"),
    ("5.2", "Mockup finalisasi"): (None, f"; klaim penyedia: {LB2} hlm 41 (penyusunan mockup 5,71%), {LB4} hlm 4 (mockup modul Permohonan PBPH selesai)", None,
        " Berkas mockup penyedia dan pengesahannya tidak ada di output/.", "tambah"),
    ("4.1", "Voice command"): (None, f"; {LB4} hlm 121-124 (Lampiran 6 panduan/SOP voice command), hlm 5 (didemokan pada FGD 28 Okt 2026)", None,
        " Panduan memuat perintah buka halaman, layer peta, filter, cari; penyajian grafik/tabel lewat suara tidak terlihat di panduan.", "tambah"),
    ("4.2.2", "Otomatisasi pengunduhan data setiap ketersediaan citra se-Indonesia: MODIS"): (None,
        f"; {LB2} hlm 12 & 51, {LB4} hlm 127: sinkron hotspot SIPONGI otomatis 4x sehari (00/06/12/18)", None, None, "tambah"),
    ("4.2.2", "Otomatisasi pengunduhan citra Landsat"): (None, None, None,
        f" Laporan bulanan hanya mencatat penambahan map service Landsat per periode sebagai tugas ({LB3} hlm 24, {LB4} hlm 7), "
        f"sedangkan otomatisasi unduh citra baru menjadi target ({LB2} hlm 43).", "tambah"),
    ("5.3.1b", "API terintegrasi"): (None, f"; {LB4} hlm 12-13 (Tabel 4.3: Gakkum live; AKPS 2 dari 3 tahap; PHL, Sinergy, KSDAE on-going)", None, None, "tambah"),
    ("5.3.2d", "Pesan singkat EWS"): (None, f"; {LB2} hlm 12 (blasting Telegram, Done), {LB3} hlm 19-23 (kanal Telegram per Eselon I, ATR/BPN)", None,
        " Kanal yang dilaporkan adalah Telegram per unit, bukan pengguna terdaftar di manajemen pengguna EWS.", "tambah"),
    ("5.7", "Dokumen User Acceptance Test"): (None, None, None,
        f" {LB4} hlm 14 & 22: UAT dijadwalkan penyedia di bulan V (Nov 2026); hasil/dokumennya tidak ada di output/.", "tambah"),
    ("4.9", "Pelatihan pengguna"): (None, None, None, f" {LB4} hlm 15 & 23: pelatihan direncanakan Des 2026 (WBS 5.2.6.3); belum ada bukti pelaksanaan.", "tambah"),
    ("3.2.l", "Keamanan API"): (None, None, None,
        f" {LB2} hlm 39: draf surat pengajuan penetration test ke Pusdatin disusun; hasil uji tidak ada.", "tambah"),
    ("3.2.p", "Hanya membaca data sumber"): (None, None, None,
        f" {LB4} hlm 5 & 12: rapat 28 Okt 2026 menyepakati skema PULL (AKPS/Sinergi mengambil feedback dari DSS); kode masih memiliki "
        "PostFeedback (DSS mengirim ke AKPS) - perlu diselaraskan atau dikonfirmasi.", "tambah"),
    # Roadmap: 7 dari 9 butir 4.8 + keluaran 5.5 terbukti sedang disusun (draf); 2 butir tanpa dokumen khusus tetap Perlu konfirmasi.
    ("4.8", "Kajian kondisi eksisting"): ("Sedang dikerjakan", f"{LB4} hlm 68-69 (Dokumen 01 Asesmen kondisi eksisting); {LP} hlm 70-84 (assessment eksisting)",
        PIC_RM, CAT_RM, "ganti"),
    ("4.8", "Analisis kesenjangan"): ("Sedang dikerjakan", f"{LP} hlm 102-106 (Gap Analysis 3.9-3.10); {LB2} hlm 58-64 (paparan kondisi eksisting & gap, 24 Agu 2026)",
        PIC_RM, CAT_RM + " Gap analysis awal ada di Laporan Pendahuluan; versi di dokumen roadmap tidak terlihat.", "ganti"),
    ("4.8", "Roadmap data, aplikasi"): ("Sedang dikerjakan", f"{LB4} hlm 74-77 (Dokumen 03 Data, 04 Aplikasi); hlm 55-56 (S2 data tertelusur dan interoperabel)",
        PIC_RM, CAT_RM, "ganti"),
    ("4.8", "Roadmap pemanfaatan AI"): ("Sedang dikerjakan", f"{LB4} hlm 78-79 (Dokumen 05 AI dan analitik); {LB2} hlm 65-78 (paparan roadmap 2027-2030)",
        PIC_RM, CAT_RM, "ganti"),
    ("4.8", "Roadmap infrastruktur"): ("Sedang dikerjakan", f"{LB4} hlm 80-83 (Dokumen 06 Infrastruktur, 07 Tata kelola dan SDM)", PIC_RM,
        CAT_RM + " Inventaris server 'menunggu data pengembang' (hlm 81, 86).", "ganti"),
    ("4.8", "Tahapan implementasi"): ("Sedang dikerjakan", f"{LB4} hlm 84-85 (Dokumen 08 Tahapan implementasi dan rekomendasi)", PIC_RM, CAT_RM, "ganti"),
    ("4.8", "Roadmap kebijakan"): (None, f"Pernyataan user 15 Des 2026; {LB4} hlm 53-87 tidak memuat dokumen/bagian khusus roadmap kebijakan", PIC_RM,
        "Tidak terlihat di paparan 28 Okt 2026 (kata 'kebijakan' nihil di hlm 53-87). Menunggu berkas Roadmap untuk memastikan.", "ganti"),
    ("4.8", "Roadmap keamanan data"): (None, f"Pernyataan user 15 Des 2026; {LB4} hlm 80-85: keamanan hanya disinggung di Dokumen 06-08 (akses per peran, audit, BSSN 4/2021)",
        PIC_RM, "Tidak ada dokumen/bagian khusus roadmap keamanan data di paparan 28 Okt 2026. Menunggu berkas Roadmap untuk memastikan.", "ganti"),
    ("4.8", "Dokumen Roadmap Pengembangan DSS Kehutanan Jaga Rimba"): ("Sedang dikerjakan",
        BUKTI_RM + f"; {LB3} hlm 2 & 15; {LB4} hlm 2, 9, 20, 86", PIC_RM,
        CAT_RM + f" {LB3} hlm 2 menulis roadmap 'telah diserahkan kepada PPK', tetapi hlm 15 dan {LB4} hlm 2 menyebutnya konsep awal/draf. Keluaran wajib no. 5.", "ganti"),
    ("5.5", "Dokumen Roadmap Pengembangan DSS"): ("Sedang dikerjakan", BUKTI_RM, PIC_RM,
        CAT_RM + " Butir yang sama dengan 4.8 (dokumen final). Berkas docs/Roadmap Karhut 11 Des Malam di repo BE adalah Roadmap Pencegahan Kebakaran Hutan 2027, bukan Roadmap DSS.",
        "ganti"),
}


def _terapkan(b):
    kode = b[0].split(" / ")[0]
    cocok = [k for k in PEMBARUAN_2 if k[0] == kode and b[2].startswith(k[1])]
    if not cocok:
        return b
    k = max(cocok, key=lambda x: len(x[1]))
    _DIPAKAI.add(k)
    st, bukti, pic, cat, mode = PEMBARUAN_2[k]
    b = list(b)
    if st:
        b[4] = st
    if bukti:
        b[5] = bukti if mode == "ganti" else b[5] + bukti
    if pic:
        b[6] = pic
    if cat:
        b[7] = cat if mode == "ganti" else (b[7] + cat).strip()
    return tuple(b)


_DIPAKAI = set()
L = [_terapkan(b) for b in L]
assert _DIPAKAI == set(PEMBARUAN_2), set(PEMBARUAN_2) - _DIPAKAI


# Nomor halaman PDF KAK (diverifikasi 15 Des 2026 dari teks PDF 29 hlm; sampul = hlm 1).
def HLM_PDF(kode):
    k = kode.split(" / ")[0]
    if k == "3.1":
        h = "4-5"
    elif k.startswith("3.2."):
        h = "5" if k[-1] in "abcdefg" else ("6" if k[-1] in "hijklmn" else "7")
    elif k in ("4.1", "4.2.1", "4.2.2", "4.3", "4.4"):
        h = "7"
    elif k.startswith("4.") or k in ("5.1", "5.2"):
        h = "8"
    elif k in ("5.8b", "5.8c", "5.9", "5.10", "5.11a", "5.11b"):
        h = "10"
    elif k == "5.11c":
        h = "11"
    else:
        h = "9"
    return f"{k} / hlm {h}"


L = [(HLM_PDF(b[0]),) + tuple(b[1:]) for b in L]

LUAR_KAK = [
    ("Layer KSDAE satwa: Lanskap Harimau Sumatera, Kantong & Koridor Gajah", "Peta Interaktif (KsdaePilotKk)", "14 Des 2026", "Mendukung 4.4/4.7 (KSDAE)."),
    ("Layer uji Kayu OBIA + halaman Tumpukan Kayu (ringkasan, peta kluster, citra sebelum/sesudah [belum rilis])", "early-warning/tumpukan-kayu", "14-15 Des 2026",
     "Mendukung 4.2.2 EWS & AI/ML; status hasil sementara."),
    ("Kerawanan Karhutla nasional (6 sub-tab), Infrastruktur Gambut, TMAT, Berulang", "gakum-1-1", "Nov-Des 2026", "Mendukung 4.6 model perhitungan."),
    ("SIPANTAU (/sipantau) aplikasi lapangan karhutla", "AllowApp SIPANTAU", "11 Des 2026", "APK mobile baru belum dibangun."),
    ("Prototipe GPU (dNBR per adegan, cache masker UTM), forecast fire 1 km (usulan)", "berkas root", "10-11 Des 2026", "Bahan roadmap AI/EWS."),
    ("Modul kepegawaian & aset SETJEN/BP2SDM (Ortala, IzinBelajar, Siman, Diklat, dll.)", "setjen-*, bp2sdm-*", "-", "Bagian 4.4 satu data; cakupan melebihi dashboard."),
]

RISIKO = [
    ("Dokumen non-kode: UML Use Case/Activity, DFD, ERD berupa draf 15 Des (belum disahkan), Class diagram masih disusun; UAT, video, pelatihan belum ada buktinya; Roadmap DSS masih draf per 28 Okt (berkas dokumen belum terlihat)",
     "Keluaran wajib KAK tak terpenuhi saat serah terima", "Tinggi",
     "Minta berkas/lokasi Roadmap dari user; tugaskan worker-dokumen untuk dokumen teknis & UAT; jadwalkan per Lampiran 1", "Lead", "Terbuka"),
    ("Masa kontrak 2 Jul - 30 Des 2026 (SPK 2 Jul 2026, 182 hari; Laporan Bulanan 1-4 hlm 3): per 15 Des = hari ke-167, bulan ke-6, sisa 15 hari",
     "UAT, pelatihan, video, laporan akhir, roadmap final, laporan bulanan ke-5, BAST belum berbukti; penyedia sendiri menargetkan semua keluaran rampung "
     "sebelum 15 Des (Laporan Bulanan 4 hlm 20, 23)", "Tinggi",
     "Minta bukti keluaran bulan V-VI ditaruh di output/; putuskan prioritas 15 hari terakhir; siapkan opsi adendum bila perlu", "Lead / PPK", "Terbuka"),
    ("Klaim progres penyedia 69,35% per 31 Okt (rencana 85,56% akhir Nov) vs capaian berbukti di Excel", "Tahap Perancangan Sistem & Roadmap diklaim 100% "
     "padahal roadmap masih draf dan dokumen desain/TAD belum ada; pimpinan meminta 100% akhir Okt (MoM 28 Okt)", "Tinggi",
     "Rekonsiliasi bobot Kurva-S dengan butir keluaran KAK; minta bukti per WBS", "Lead", "Terbuka"),
    ("Laporan bulanan ke-5 (November) tidak ada di output/ dan tidak satu pun laporan bertanda terima", "Butir 5.8 tidak dapat ditutup; bulan V (UAT, FGD uji coba) tanpa bukti",
     "Sedang", "Minta laporan ke-5 dan tanda terima/berita acara serah laporan", "Lead", "Terbuka"),
    ("Temuan review keamanan 24 Nov: rahasia lama di riwayat git (rotasi belum tercatat); SQL tersimpan dijalankan dengan login DB berhak tinggi",
     "Butir 3.2.g/3.2.m tidak dapat ditutup; risiko keamanan nyata", "Tinggi",
     "Konfirmasi rotasi rahasia; peran DB khusus non-superuser baca-saja untuk SQL tersimpan", "worker-be / Lead", "Terbuka"),
    ("Jalur tulis ke sistem unit: umpan balik workflow ke AKPS (/Jagarimba/Feedback)", "Menyimpang dari KAK 3.2.p (hanya membaca) bila tidak disepakati", "Sedang",
     "Konfirmasi tertulis pemilik AKPS/PPK; dokumentasikan sebagai pengecualian", "worker-be", "Terbuka"),
    ("HANDOVER/TUGAS-TERBUKA terakhir bertanggal 7 Des 2026 (8 hari)", "Keputusan tugas 174/180 (8 Des), prune Docker, 42 pertanyaan user manual tidak diketahui statusnya",
     "Sedang", "Lead memperbarui TUGAS-TERBUKA; user menjawab keputusan yang terbuka", "Lead", "Terbuka"),
    ("VPN ke server KLHK sering putus (14-15 Des)", "Rilis, pemantauan, unduhan tertunda", "Tinggi", "Jalankan pekerjaan panjang dengan setsid/nohup di server; jalur cadangan", "Lead", "Terbuka"),
    ("Tes BE AkpsRnrCheckTests gagal sejak d08a48a4", "Gate 'tanpa error' tidak bersih; regresi unggah SHP", "Sedang", "worker-be memperbaiki", "worker-be", "Terbuka"),
    ("Domain live berbeda dari KAK (pktl.menlhk.go.id)", "Temuan saat pemeriksaan serah terima", "Sedang", "Minta konfirmasi tertulis PPK", "Lead", "Terbuka"),
    ("Sumber citra NICFI/Gaofen belum ada", "Butir 4.2.2 & 5.3.2a tidak lengkap", "Sedang", "Putuskan sumber/lisensi; catat sebagai di luar kemampuan bila tak tersedia", "Lead", "Terbuka"),
    ("Unduhan Sentinel nasional lambat (jagarimba ±1 jam/pekerjaan)", "Cakupan nasional molor", "Sedang", "Pindahkan antrean ke GPU; tinjau jaringan S3", "worker-data", "Terbuka"),
    ("kayu_obia belum punya remote git & banyak perubahan belum di-commit", "Source code tidak lengkap saat serah terima (5.4)", "Sedang", "Buat repo remote + commit teratur", "Lead", "Terbuka"),
    ("Dokumen rujukan (dokumen/) hanya di mesin Lead", "Bukti sulit diverifikasi lintas mesin; 5 butir Perlu konfirmasi bergantung padanya", "Sedang", "Sinkronkan ke repo atau share", "worker-dokumen", "Terbuka"),
]

JADWAL = [
    ("1.1-1.3", "Persiapan: rencana kerja, laporan pendahuluan, kickoff (Jul 2026)", "Bln 1", "Sebagian"),
    ("2.1-2.5", "Kajian & analisis kebutuhan (eksisting, user requirement, gap) (Jul-Agu 2026)", "Bln 1-2", "Sebagian"),
    ("3.1-3.4", "Perancangan sistem, konsep roadmap, mockup, FGD I", "Bln 2-3", "Sebagian"),
    ("4.1-4.4", "Pengembangan algoritma, dashboard, EWS", "Bln 3-5", "Sedang dikerjakan"),
    ("4.5-4.6", "Roadmap data/aplikasi/AI/EWS/infra/tata kelola/SDM, FGD II (FGD II 28 Sep 2026)", "Bln 4", "Sedang dikerjakan"),
    ("5.1-5.6", "Integrasi, penyempurnaan, draft roadmap, FGD III, uji coba & UAT", "Bln 5", "Sebagian"),
    ("6.1-6.9", "Finalisasi: UAT, roadmap final, laporan akhir, panduan, video, repo, pelatihan, BAST", "Bln 6", "Belum"),
    ("7.1-7.2", "Konsultasi & laporan bulanan (4 laporan ada; ke-5 belum terlihat)", "Bln 1-6", "Sebagian"),
    ("-", "Kalender: bulan 1 = 2-31 Jul 2026; bulan 6 = Des 2026; kontrak berakhir 30 Des 2026; posisi 15 Des = hari ke-167 dari 182", "-", "Sedang dikerjakan"),
]

tipis = Side(style="thin", color="D0D0D0")
BINGKAI = Border(left=tipis, right=tipis, top=tipis, bottom=tipis)
KEPALA = PatternFill("solid", fgColor="14532D")
FONT_KEPALA = Font(bold=True, color="FFFFFF")
BUNGKUS = Alignment(wrap_text=True, vertical="top")


def lembar(ws, kepala, baris, lebar):
    ws.append(kepala)
    for c in ws[1]:
        c.fill, c.font, c.alignment, c.border = KEPALA, FONT_KEPALA, Alignment(wrap_text=True, vertical="center"), BINGKAI
    for b in baris:
        ws.append(list(b))
    for r in ws.iter_rows(min_row=2):
        for c in r:
            c.alignment, c.border = BUNGKUS, BINGKAI
    for i, w in enumerate(lebar, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions


def warnai_status(ws, kolom, n):
    rng = f"{kolom}2:{kolom}{n + 1}"
    dv = DataValidation(type="list", formula1='"' + ",".join(STATUS) + '"', allow_blank=False)
    ws.add_data_validation(dv)
    dv.add(rng)
    for s, w in WARNA.items():
        ws.conditional_formatting.add(rng, FormulaRule(formula=[f'${kolom}2="{s}"'], fill=PatternFill("solid", fgColor=w)))


wb = Workbook()
ring = wb.active
ring.title = "Ringkasan"

ws = wb.create_sheet("Lingkup KAK")
kepala = ["No", "Bab / hlm KAK", "Kelompok", "Butir lingkup", "Keluaran diminta", "Status", "Bukti", "Tanggal bukti", "PIC", "Catatan / kesenjangan"]
lembar(ws, kepala, [(i + 1, b[0], b[1], b[2], b[3], b[4], b[5], HARI.isoformat(), b[6], b[7]) for i, b in enumerate(L)],
       [5, 13, 22, 48, 22, 16, 60, 12, 18, 50])
warnai_status(ws, "F", len(L))

ws2 = wb.create_sheet("Dibangun di luar KAK")
lembar(ws2, ["No", "Fitur / pekerjaan", "Lokasi", "Waktu", "Kaitan / catatan"], [(i + 1, *b) for i, b in enumerate(LUAR_KAK)], [5, 60, 30, 16, 50])

ws3 = wb.create_sheet("Risiko & Isu")
lembar(ws3, ["No", "Isu", "Dampak", "Tingkat", "Mitigasi", "Pemilik", "Status"], [(i + 1, *b) for i, b in enumerate(RISIKO)], [5, 50, 40, 10, 45, 14, 12])

ws4 = wb.create_sheet("Jadwal Lampiran 1")
lembar(ws4, ["Kode", "Kegiatan", "Rencana", "Status"], JADWAL, [10, 70, 12, 18])
warnai_status(ws4, "D", len(JADWAL))

# Riwayat: JANGAN menghapus/mengubah baris lama; tambahkan baris baru di akhir daftar.
RIWAYAT = [
        (HARI.isoformat(), f"Penyusunan awal: {len(L)} butir lingkup KAK, status awal berbukti", "penjaga-proyek (dijalankan dari sesi worker-data)",
         f"KAK 29 hlm; {FE}; {BE}"),
        (HARI.isoformat(), "Pemeriksaan 13 butir 'Perlu konfirmasi' terhadap folder dokumen/ dan handover/: tidak ada bukti baru "
         "(dokumen/ di mesin ini hanya berisi pengawasan/; user-manual, qa-*, brief ada di mesin Lead). Status tidak berubah. "
         "Rilis citra sebelum/sesudah Tumpukan Kayu (BE citra-20261215, FE 4d8284a8) tercatat.",
         "penjaga-proyek (dijalankan dari sesi worker-data)", "ls dokumen/, handover/, HANDOVER-2026-12-07, TUGAS-TERBUKA-2026-12-07"),
    (HARI.isoformat(), "5.1 Dokumen desain sistem: Perlu konfirmasi -> Sebagian (rancangan 2 modul + handover; belum ada dokumen desain terpadu)", "penjaga-proyek (subagent, sesi utama)",
     "RANCANGAN-MODUL-TUMPUKAN-KAYU-OBIA-2026-12-13.md; klhk-dkss-be/docs/superpowers/specs/2026-12-12-pusbang-roadmap-karhutla-design.md"),
    (HARI.isoformat(), "3.2.g Proteksi data: Perlu konfirmasi -> Sebagian (kontainer non-root, OpenBao, laporan review keamanan; penguatan host belum berbukti)", "penjaga-proyek (subagent, sesi utama)",
     f"{BE2} Dockerfile:50, commit 4e055b99; {BEM} SECURITY_*.md commit 050494bb"),
    (HARI.isoformat(), "3.2.i Pengendalian kode bahaya: Perlu konfirmasi -> Sebagian (penyaringan tipe berkas & SQL tersimpan; tanpa pemindai malware)", "penjaga-proyek (subagent, sesi utama)",
     f"{BE2} UploadFileRules.cs, UploadFileRulesTests.cs, WorkflowFieldValidationSqlSafety.cs, SqlSafetyTests.cs"),
    (HARI.isoformat(), "3.2.p Hanya membaca sumber: Perlu konfirmasi -> Sebagian (audit Infrastructure/*: tanpa PUT/DELETE/PATCH; satu jalur tulis AKPS PostFeedback)", "penjaga-proyek (subagent, sesi utama)",
     f"{BE2} git grep Infrastructure; AkpsService.cs:268, ProcessWorkflowTaskHandler.cs:782"),
    (HARI.isoformat(), "Roadmap: 9 butir 4.8 (kelompok H) dan keluaran 5.5: Belum -> Perlu konfirmasi; PIC -> Tim lain (di luar tim DSS). "
     "User menyatakan dokumen sudah ada dari tim lain; berkas belum terlihat di mesin ini (pencarian nama 'roadmap'/'peta jalan' hanya menemukan "
     "Roadmap Pencegahan Kebakaran Hutan 2027, bukan Roadmap DSS)", "penjaga-proyek (subagent, sesi utama)", "Pernyataan user 15 Des 2026 (diteruskan sesi utama)"),
    (HARI.isoformat(), "Tanpa perubahan status: 4.2.1 penempatan tools, 4.10, 5.6a, 5.6f, 5.8a, 5.8b, 5.11a, 5.11b, 3.2.n tetap Perlu konfirmasi (tidak ada bukti di mesin ini). "
     "Catatan 3.2.l diperbarui (review keamanan kode tercatat). Kolom Bab/hlm dikoreksi ke nomor halaman PDF. "
     "Lembar Risiko: +4 isu (tanggal SPMK, temuan keamanan, jalur tulis AKPS, handover usang). Jadwal 2.1-2.5 dan 4.5-4.6: Belum -> Perlu konfirmasi (ikut Roadmap). "
     "Cadangan Excel lama: PENGAWASAN-PROYEK-JAGA-RIMBA.cadangan-2026-12-15-0821.xlsx", "penjaga-proyek (subagent, sesi utama)",
     f"KAK PDF 29 hlm; {FE2}; {BE2}; {BEM}; D:/app/dss (dokumen/ hanya berisi pengawasan/)"),
    (HARI.isoformat(), "5.6b-i, 5.6b-ii, 5.6c, 5.6d, 5.6e (UML Use Case, Activity, DFD, ERD, Class): Belum -> Sedang dikerjakan. "
     "Keputusan user: dokumen keluaran dikumpulkan di D:/app/dss/output/ dan folder itu menjadi lokasi bukti. "
     "Saat diperiksa output/dokumen-teknis/ baru berisi _KONVENSI.md; kelima draf belum ada berkasnya", "penjaga-proyek (subagent, sesi utama)",
     "Arahan sesi utama 15 Des 2026; output/README.md; ls output/dokumen-teknis"),
    (HARI.isoformat(), "Pemeriksaan 5 PDF di output/ (Laporan Pendahuluan 154 hlm; Laporan Bulanan 1-4: 36, 100, 33, 131 hlm). "
     "5.8a, 5.8b, 5.6f, 5.6a, 5.11a, 5.11b: Perlu konfirmasi -> Sebagian (dokumen/laporan ada; tanpa tanda terima, notulen lengkap, atau daftar hadir)", "penjaga-proyek (subagent, sesi utama)",
     f"{LP}; {LB1}; {LB2}; {LB3}; {LB4} (halaman per butir di kolom Bukti)"),
    (HARI.isoformat(), "Roadmap: 7 butir 4.8 (kajian eksisting, gap analysis, data/aplikasi, AI/ML/EWS, infrastruktur/tata kelola/SDM, tahapan, dokumen final) "
     "dan keluaran 5.5: Perlu konfirmasi -> Sedang dikerjakan (paparan draf 28 Okt 2026; dokumen belum terlihat). "
     "2 butir (roadmap kebijakan, roadmap keamanan data) tetap Perlu konfirmasi. PIC -> TA Penyusun Roadmap PT Waindo SpecTerra", "penjaga-proyek (subagent, sesi utama)",
     f"{LB4} hlm 53-87, 20, 86; {LB3} hlm 2, 15; {LB2} hlm 58-78; {LP} hlm 102-106"),
    (HARI.isoformat(), "5.6b-i, 5.6b-ii, 5.6c, 5.6d: status tetap Sedang dikerjakan, kolom Bukti kini berisi path draf di output/dokumen-teknis (01-04). "
     "5.6e tetap tanpa path (05-CLASS-DIAGRAM.md belum ada)", "penjaga-proyek (subagent, sesi utama)", "ls output/dokumen-teknis (15 Des 2026 12:13)"),
    (HARI.isoformat(), "Tanpa perubahan status, bukti/catatan ditambah: 4.1, 4.2.1, 4.2.2 (hotspot, Landsat), 4.9, 4.10, 5.1, 5.2, 5.3.1b, 5.3.2d, 5.7, 3.2.l, 3.2.n, 3.2.p. "
     "Tanggal kontrak ditemukan: SPK 2 Jul 2026, masa 2 Jul - 30 Des 2026 (182 hari); 15 Des = hari ke-167. "
     "Risiko: isu 'tanggal SPMK tidak diketahui' diganti isu sisa 15 hari; +2 isu (klaim progres 69,35% vs bukti; laporan ke-5 dan tanda terima). "
     "Jadwal 1.1-1.3, 2.1-2.5, 7.1-7.2 -> Sebagian; 4.5-4.6 -> Sedang dikerjakan. "
     "Cadangan: PENGAWASAN-PROYEK-JAGA-RIMBA.cadangan-2026-12-15-1143.xlsx", "penjaga-proyek (subagent, sesi utama)",
     f"{LB1} hlm 3; {LB4} hlm 3, 14-16, 20-23, 126-130"),
]

ws5 = wb.create_sheet("Riwayat")
lembar(ws5, ["Tanggal", "Perubahan", "Oleh", "Sumber"], RIWAYAT, [12, 70, 40, 60])

# ---------- Ringkasan (rumus, ikut berubah bila status diedit) ----------
ring.append(["PENGAWASAN PROYEK JAGA RIMBA DSS terhadap KAK (Kode AWP E.3.3.5.1)"])
ring["A1"].font = Font(bold=True, size=14, color="14532D")
ring.append([f"Diperbarui {HARI.isoformat()} oleh penjaga-proyek. Persentase = (Selesai + 0,5 x Sebagian/Sedang) / butir terukur "
             "(tanpa 'Di luar lingkup'). 'Perlu konfirmasi' dihitung 0 sampai ada bukti."])
ring.append([])
ring.append(["Kelompok", "Butir", "Selesai", "Sebagian", "Sedang dikerjakan", "Belum", "Perlu konfirmasi", "Di luar lingkup", "% capaian"])
for c in ring[4]:
    c.fill, c.font, c.border = KEPALA, FONT_KEPALA, BINGKAI
kelompok = list(dict.fromkeys(b[1] for b in L))
LK = "'Lingkup KAK'"
n = len(L) + 1
for i, k in enumerate(kelompok + ["TOTAL"]):
    r = 5 + i
    syarat = f'{LK}!$C$2:$C${n},$A{r}' if k != "TOTAL" else None

    def hit(s, r=r, k=k):
        if k == "TOTAL":
            return f'=COUNTIF({LK}!$F$2:$F${n},"{s}")'
        return f'=COUNTIFS({LK}!$C$2:$C${n},$A{r},{LK}!$F$2:$F${n},"{s}")'

    ring.append([k, f"=COUNTIF({LK}!$C$2:$C${n},$A{r})" if k != "TOTAL" else f"=COUNTA({LK}!$D$2:$D${n})",
                 hit("Selesai"), hit("Sebagian"), hit("Sedang dikerjakan"), hit("Belum"), hit("Perlu konfirmasi"), hit("Di luar lingkup"),
                 f"=IFERROR((C{r}+0.5*(D{r}+E{r}))/(B{r}-H{r}),0)"])
    for c in ring[r]:
        c.border = BINGKAI
    ring[f"I{r}"].number_format = "0%"
    if k == "TOTAL":
        for c in ring[r]:
            c.font = Font(bold=True)
akhir = 5 + len(kelompok)
ring.append([])
ring.append(["Kesenjangan terbesar"])
ring[f"A{akhir + 2}"].font = Font(bold=True)
for t in [
    "1. Keluaran bulan V-VI tanpa bukti padahal kontrak berakhir 30 Des 2026 (sisa 15 hari per 15 Des): UAT (5.7), pelatihan (4.9), video (5.10), laporan akhir (5.8c), rapat akhir (5.11c).",
    "2. Roadmap DSS (4.8, 5.5) masih draf per 28 Okt 2026; dokumen belum ada di output/; roadmap kebijakan dan keamanan data tidak terlihat.",
    "3. Dokumen teknis: UML/DFD/ERD draf 15 Des belum disahkan, Class diagram belum ada, dokumen desain sistem/TAD tidak ada.",
    "4. Early Warning: NICFI/Gaofen belum ada; unduh citra otomatis masih target; Sentinel nasional baru Sumatra ±19% (14 Des).",
    "5. Administrasi: laporan bulanan ke-5 tidak ada, tidak ada tanda terima/pengesahan laporan, notulen dan daftar hadir rapat tidak lengkap, domain belum dikonfirmasi PPK.",
]:
    ring.append([t])
ring.append([])
ring.append(["Catatan pembacaan angka (15 Des 2026)"])
ring[f"A{ring.max_row}"].font = Font(bold=True)
for t in [
    "Kontrak: SPK 2 Jul 2026, masa 2 Jul - 30 Des 2026 (182 hari). Posisi 15 Des 2026 = hari ke-167, bulan ke-6, sisa 15 hari.",
    "Klaim penyedia (Laporan Bulanan 4): 69,35% per 31 Okt 2026 berdasarkan bobot Kurva-S; angka Excel ini menghitung butir keluaran KAK yang berbukti, jadi tidak sebanding langsung.",
    "Roadmap: 8 butir berstatus Sedang dikerjakan (0,5) atas bukti paparan draf; skenario bila ke-10 butir Roadmap terbukti Selesai: total naik sekitar 8,2 poin persen.",
    "5.6e (Class diagram) berstatus Sedang dikerjakan atas arahan sesi utama tanpa berkas; 5.6b-i s.d. 5.6d berbukti draf di output/dokumen-teknis.",
    "Lokasi bukti dokumen: D:/app/dss/output/ (keputusan user 15 Des 2026).",
]:
    ring.append([t])
ring.column_dimensions["A"].width = 34
for col in "BCDEFGHI":
    ring.column_dimensions[col].width = 13
for r in ring.iter_rows(min_row=1, max_row=2):
    r[0].alignment = Alignment(wrap_text=False)

wb.save(KELUAR)
print(f"{KELUAR} : {len(L)} butir, {len(kelompok)} kelompok")
for s in STATUS:
    print(f"  {s}: {sum(1 for b in L if b[4] == s)}")
