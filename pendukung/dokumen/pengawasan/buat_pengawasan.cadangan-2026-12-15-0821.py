"""Penyusun Excel pengawasan proyek JAGA RIMBA DSS terhadap KAK (penjaga-proyek, 15 Des 2026).

Jalankan: python buat_pengawasan.py  ->  PENGAWASAN-PROYEK-JAGA-RIMBA.xlsx di folder ini.
Status hanya "Selesai" bila ada bukti yang bisa diperiksa (rute FE, controller BE, tabel, commit, berkas).
Tanpa bukti = "Perlu konfirmasi". Sumber KAK: kak/KAK+Dashboard+Kehutanan+2026+11062026+2++Copy+2.pdf (29 hlm).
Bukti kode: FE AbeLegend/klhk-dss origin/main 5a500b9a, BE yogichandras/klhk-dkss-be origin/feat/persetujuan 6a44e0c7
(keduanya 14 Des 2026 22:40 WIB). Folder dokumen/ (qa-konsistensi, user-manual, brief) ada di mesin Lead, tidak diperiksa.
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
     "Tata letak tools peta", "Perlu konfirmasi", f"{FE}: FloatNavbar, map-interaktif", "worker-fe", "Kriteria 'proporsional' perlu disepakati dengan pengguna (mockup)."),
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
    ("4.8 / hlm 5", "H. Roadmap", "Kajian kondisi eksisting dan kebutuhan pengembangan DSS", "Bagian dokumen roadmap", "Belum",
     "Tidak ditemukan di repo/root", "TA Roadmap", ""),
    ("4.8 / hlm 5", "H. Roadmap", "Analisis kesenjangan (gap analysis) dan arah pengembangan", "Bagian dokumen roadmap", "Belum", "-", "TA Roadmap",
     "Excel pengawasan ini dapat menjadi masukan gap analysis aplikasi."),
    ("4.8 / hlm 5", "H. Roadmap", "Roadmap data, aplikasi, layanan, interoperabilitas", "Bagian dokumen roadmap", "Belum", "-", "TA Roadmap", ""),
    ("4.8 / hlm 5", "H. Roadmap", "Roadmap pemanfaatan AI, machine learning, EWS", "Bagian dokumen roadmap", "Belum",
     "Bahan: RANCANGAN-MODUL-TUMPUKAN-KAYU-OBIA-2026-12-13.md, USULAN-PERCEPATAN-FORECAST-FIRE-1KM-2026-12-11.md", "TA Roadmap", ""),
    ("4.8 / hlm 5", "H. Roadmap", "Roadmap infrastruktur, tata kelola, kapasitas SDM", "Bagian dokumen roadmap", "Belum", "-", "TA Roadmap", ""),
    ("4.8 / hlm 5", "H. Roadmap", "Tahapan implementasi, prioritas, rekomendasi strategis", "Bagian dokumen roadmap", "Belum", "-", "TA Roadmap", ""),
    ("4.8 / hlm 5", "H. Roadmap", "Roadmap kebijakan pengembangan DSS", "Bagian dokumen roadmap", "Belum", "-", "TA Roadmap", ""),
    ("4.8 / hlm 5", "H. Roadmap", "Roadmap keamanan data DSS", "Bagian dokumen roadmap", "Belum", "-", "TA Roadmap", ""),
    ("4.8 / hlm 5", "H. Roadmap", "Dokumen Roadmap Pengembangan DSS Kehutanan Jaga Rimba", "Dokumen final", "Belum", "-", "TA Roadmap", "Keluaran wajib no. 5."),
    ("4.9 / hlm 5", "I. Pelatihan & dukungan", "Pelatihan pengguna tools DSS", "Pelatihan + materi", "Belum", "-", "Lead", "Terjadwal bulan 6 (Lampiran 1, 6.7)."),
    ("4.10 / hlm 5", "I. Pelatihan & dukungan", "2 tenaga ahli IT/GIS selama kontrak", "Personel", "Perlu konfirmasi", "Administratif, di luar repo", "PPK/Lead", ""),
    ("4.11 / hlm 5", "I. Pelatihan & dukungan", "Maintenance sistem 12 bulan sejak serah terima", "Pemeliharaan", "Di luar lingkup",
     "Dimulai setelah serah terima", "Lead", "Belum jatuh tempo; siapkan SOP rilis/rollback sebagai bekal (sudah ada prosedur canary)."),
    # ---------------- 5. Keluaran ----------------
    ("5.1 / hlm 5", "J. Keluaran", "Dokumen & softcopy desain sistem DSS", "Dokumen desain", "Perlu konfirmasi",
     "Brief tugas & rancangan modul di dokumen/brief (mesin Lead), RANCANGAN-MODUL-TUMPUKAN-KAYU-OBIA", "worker-dokumen", "Belum ada dokumen desain sistem terpadu."),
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
    ("5.5 / hlm 6", "J. Keluaran", "Dokumen Roadmap Pengembangan DSS", "Dokumen", "Belum", "-", "TA Roadmap", ""),
    ("5.6a / hlm 6", "K. Dokumen teknis", "Komponen fitur dan fungsi tools DSS", "Dokumen", "Perlu konfirmasi", "dokumen/user-manual (draf, mesin Lead)", "worker-dokumen", ""),
    ("5.6b-i / hlm 6", "K. Dokumen teknis", "UML Use Case diagram", "Diagram", "Belum", "Tidak ditemukan", "worker-dokumen", ""),
    ("5.6b-ii / hlm 6", "K. Dokumen teknis", "UML Activity diagram", "Diagram", "Belum", "Tidak ditemukan", "worker-dokumen", ""),
    ("5.6c / hlm 6", "K. Dokumen teknis", "Data Flow Diagram (DFD)", "Diagram", "Belum", "Tidak ditemukan", "worker-dokumen", ""),
    ("5.6d / hlm 6", "K. Dokumen teknis", "Entity Relationship Diagram (ERD)", "Diagram", "Belum", "Database.sql di BE dapat jadi sumber", "worker-dokumen", ""),
    ("5.6e / hlm 6", "K. Dokumen teknis", "Class Diagram", "Diagram", "Belum", "Tidak ditemukan", "worker-dokumen", ""),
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
    ("3.2.g / hlm 3", "M. Keamanan (BSSN 4/2021)", "Proteksi data", "Server diperkuat", "Perlu konfirmasi", "Server sipantau (Docker)", "Lead", "Butuh bukti hardening."),
    ("3.2.h / hlm 3", "M. Keamanan (BSSN 4/2021)", "Keamanan komunikasi (HTTPS/SSL)", "HTTPS", "Selesai", "https://jagarimba.kehutanan.go.id", "Lead", ""),
    ("3.2.i / hlm 4", "M. Keamanan (BSSN 4/2021)", "Pengendalian kode bahaya", "Anti-malware", "Perlu konfirmasi", "-", "Lead", ""),
    ("3.2.j / hlm 4", "M. Keamanan (BSSN 4/2021)", "Logika bisnis sesuai alur", "Workflow", "Sebagian", "Workflow engine BE", "worker-be", ""),
    ("3.2.k / hlm 4", "M. Keamanan (BSSN 4/2021)", "File: batas ukuran, tipe, jumlah; simpan di luar web root", "Validasi unggahan", "Sebagian",
     "Batas SHP 30 MB (d08a48a4), NasService", "worker-be", "Tes SHP gagal (lihat 4.2.1 Upload SHP)."),
    ("3.2.l / hlm 4", "M. Keamanan (BSSN 4/2021)", "Keamanan API dan web service", "API aman", "Sebagian",
     f"{BE}: LimitRequests (128 berkas), RequirePermission, proksi token di FE", "worker-be", "Uji penetrasi belum tercatat."),
    ("3.2.m / hlm 4", "M. Keamanan (BSSN 4/2021)", "Keamanan konfigurasi", "Konfigurasi aman", "Sebagian",
     "Rahasia di OpenBao/env, rilis canary + uji asap", "Lead", "Password Redis direset butuh token OpenBao (ditunda)."),
    ("3.2.n / hlm 4", "M. Keamanan (BSSN 4/2021)", "Penggunaan domain pktl.menlhk.go.id", "Domain", "Perlu konfirmasi",
     "Live di jagarimba.kehutanan.go.id", "PPK/Lead", "Deviasi dari KAK (nomenklatur kementerian berubah) - minta konfirmasi tertulis PPK."),
    ("3.2.o / hlm 4", "M. Keamanan (BSSN 4/2021)", "Database tetap di sistem eksisting; baca spesifik per aplikasi/API", "Arsitektur data", "Sebagian",
     "Integrasi lewat API unit; namun banyak tabel turunan disalin ke dkss_dev", "worker-data", "Perlu justifikasi tabel turunan (kinerja) di dokumen desain."),
    ("3.2.p / hlm 4", "M. Keamanan (BSSN 4/2021)", "Hanya membaca data sumber, tidak mengubah sumber unit", "Read-only sumber", "Perlu konfirmasi",
     "Aturan kerja worker: baca saja; belum diaudit per integrasi", "worker-be", ""),
    ("3.1 / hlm 3", "N. Proses SDLC", "Tahapan SDLC: perencanaan, analisis, desain awal (mockup), desain program, implementasi, uji coba",
     "Artefak per tahap", "Sebagian", "Implementasi & uji (tes otomatis BE ±3.000, FE ±2.600) kuat; artefak perencanaan/desain kurang", "Lead", ""),
]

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
    ("Dokumen non-kode (Roadmap, UML/DFD/ERD, UAT, video, pelatihan) belum dimulai", "Keluaran wajib KAK tak terpenuhi saat serah terima", "Tinggi",
     "Tugaskan TA Roadmap & worker-dokumen; jadwalkan per Lampiran 1", "Lead", "Terbuka"),
    ("VPN ke server KLHK sering putus (14-15 Des)", "Rilis, pemantauan, unduhan tertunda", "Tinggi", "Jalankan pekerjaan panjang dengan setsid/nohup di server; jalur cadangan", "Lead", "Terbuka"),
    ("Tes BE AkpsRnrCheckTests gagal sejak d08a48a4", "Gate 'tanpa error' tidak bersih; regresi unggah SHP", "Sedang", "worker-be memperbaiki", "worker-be", "Terbuka"),
    ("Domain live berbeda dari KAK (pktl.menlhk.go.id)", "Temuan saat pemeriksaan serah terima", "Sedang", "Minta konfirmasi tertulis PPK", "Lead", "Terbuka"),
    ("Sumber citra NICFI/Gaofen belum ada", "Butir 4.2.2 & 5.3.2a tidak lengkap", "Sedang", "Putuskan sumber/lisensi; catat sebagai di luar kemampuan bila tak tersedia", "Lead", "Terbuka"),
    ("Unduhan Sentinel nasional lambat (jagarimba ±1 jam/pekerjaan)", "Cakupan nasional molor", "Sedang", "Pindahkan antrean ke GPU; tinjau jaringan S3", "worker-data", "Terbuka"),
    ("kayu_obia belum punya remote git & banyak perubahan belum di-commit", "Source code tidak lengkap saat serah terima (5.4)", "Sedang", "Buat repo remote + commit teratur", "Lead", "Terbuka"),
    ("Dokumen rujukan (dokumen/) hanya di mesin Lead", "Bukti sulit diverifikasi lintas mesin", "Rendah", "Sinkronkan ke repo atau share", "worker-dokumen", "Terbuka"),
]

JADWAL = [
    ("1.1-1.3", "Persiapan: rencana kerja, laporan pendahuluan, kickoff", "Bln 1", "Perlu konfirmasi"),
    ("2.1-2.5", "Kajian & analisis kebutuhan (eksisting, user requirement, gap)", "Bln 1-2", "Belum"),
    ("3.1-3.4", "Perancangan sistem, konsep roadmap, mockup, FGD I", "Bln 2-3", "Sebagian"),
    ("4.1-4.4", "Pengembangan algoritma, dashboard, EWS", "Bln 3-5", "Sedang dikerjakan"),
    ("4.5-4.6", "Roadmap data/aplikasi/AI/EWS/infra/tata kelola/SDM, FGD II", "Bln 4", "Belum"),
    ("5.1-5.6", "Integrasi, penyempurnaan, draft roadmap, FGD III, uji coba & UAT", "Bln 5", "Sebagian"),
    ("6.1-6.9", "Finalisasi: UAT, roadmap final, laporan akhir, panduan, video, repo, pelatihan, BAST", "Bln 6", "Belum"),
    ("7.1-7.2", "Konsultasi & laporan bulanan", "Bln 1-6", "Perlu konfirmasi"),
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

ws5 = wb.create_sheet("Riwayat")
lembar(ws5, ["Tanggal", "Perubahan", "Oleh", "Sumber"],
       [(HARI.isoformat(), f"Penyusunan awal: {len(L)} butir lingkup KAK, status awal berbukti", "penjaga-proyek (dijalankan dari sesi worker-data)",
         f"KAK 29 hlm; {FE}; {BE}"),
        (HARI.isoformat(), "Pemeriksaan 13 butir 'Perlu konfirmasi' terhadap folder dokumen/ dan handover/: tidak ada bukti baru "
         "(dokumen/ di mesin ini hanya berisi pengawasan/; user-manual, qa-*, brief ada di mesin Lead). Status tidak berubah. "
         "Rilis citra sebelum/sesudah Tumpukan Kayu (BE citra-20261215, FE 4d8284a8) tercatat.",
         "penjaga-proyek (dijalankan dari sesi worker-data)", "ls dokumen/, handover/, HANDOVER-2026-12-07, TUGAS-TERBUKA-2026-12-07")],
       [12, 70, 40, 60])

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
    "1. Dokumen Roadmap DSS (4.8, 5.5) belum dimulai - keluaran wajib, perlu TA Roadmap.",
    "2. Dokumen teknis UML/DFD/ERD/Class & UAT (5.6, 5.7) belum ada.",
    "3. Unduh otomatis NICFI/Gaofen (4.2.2) belum ada; Sentinel nasional baru Sumatra ±19%.",
    "4. Pelatihan, video tutorial, laporan akhir (4.9, 5.10, 5.8c) belum - terjadwal bulan 6.",
    "5. Banyak butir administratif (laporan, rapat, personel, domain) perlu konfirmasi PPK/Lead.",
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
