# DFD dan Arsitektur Sistem JAGA RIMBA DSS KLHK

Disusun 15 Des 2026 (worker-dfd). Dasar: handover 7 Des (§3, §6) dan 15 Des (§2, §4.1, §5), kode BE (`Program.cs`, `Startup.cs`, `Infrastructure/*`, `Dockerfile`, `appsettings.json`, `deploy/openbao`), FE (`next.config.mjs`, `Dockerfile`, `src/api`, `src/utils`, `src/app/peta-kayu-citra`), dan kode OBIA (`kayu_obia/*.py`, `skrip/`, `pendukung/tugas-kayu-sumatra`).

Aturan baca: hanya hal yang terbukti dari kode atau handover. Hal lain diberi tanda **[PERLU KONFIRMASI]** dan dikumpulkan di bagian 9. Tanpa kredensial; IP diambil dari handover.

---

## 1. Ruang lingkup dan notasi

- DFD memakai notasi: persegi = entitas eksternal atau sistem eksternal, persegi bulat = proses, silinder = penyimpanan data. Semua diagram Mermaid `flowchart`.
- Sistem yang digambarkan: JAGA RIMBA DSS (FE Next.js, BE .NET 10, PostgreSQL 17 `dkss_dev`) dan modul Tumpukan Kayu OBIA (Python, server GPU).
- Nama modul Kerawanan/Gakkum mengikuti handover 7 Des: halaman Luas Karhutla GAKKUM (`/jagarimba/gakum-1-1`) dengan tab Kerawanan.

---

## 2. DFD Level 0 (diagram konteks)

```mermaid
flowchart LR
    PGN(["Pengguna KLHK<br/>(Dev, Super Admin, peran lain)"])
    ADM(["Pengelola server / DevOps"])
    SYS(("JAGA RIMBA DSS<br/>FE + BE + DB + OBIA"))
    AWS[["Sentinel-2 L2A<br/>STAC Earth Search + S3 AWS"]]
    GW[["API TMAT KemenLH<br/>(SIMATAG / SIPALAGA)"]]
    ITG[["Sistem terintegrasi KLHK<br/>AKPS, SIMONTANA, SINERGY, AMDAL,<br/>KSDAE, PHL, GAKUM, GOKUPS,<br/>SIPDASRH, SIMPASDOK, ITJEN"]]
    USGS[["USGS M2M<br/>(Landsat)"]]
    GEO[["Geoportal KLHK<br/>planologi, SIGAP, PDASRH, SIMONTANA web"]]
    NAS[["NAS Synology<br/>citra Vantor (hanya baca)"]]
    SPT[["SIPANTAU<br/>[PERLU KONFIRMASI]"]]
    CAP[["Google reCAPTCHA / Cloudflare Turnstile"]]

    PGN -- "login, filter, unggah SHP, permintaan peta/laporan" --> SYS
    SYS -- "peta, kartu, tabel, Excel/PDF, citra sebelum-sesudah" --> PGN
    ADM -- "rilis (build, canary, swap), muat data, konfigurasi" --> SYS
    AWS -- "adegan Sentinel-2 L2A (COG)" --> SYS
    GW -- "data stasiun dan konsesi TMAT" --> SYS
    ITG -- "data modul (sinkron berkala)" --> SYS
    USGS -- "metadata/citra Landsat" --> SYS
    GEO -- "layanan peta/proxy FE" --> SYS
    NAS -- "citra Vantor (NFS, baca)" --> SYS
    SPT <-. "pertukaran data belum terbukti" .-> SYS
    CAP -- "verifikasi captcha" --> SYS
```

Catatan:
- Aliran SIPANTAU belum terbukti di kode yang dibaca; hanya handover 15 Des menyebut SIPANTAU pindah `/posko` ke `/sipantau` (11 Des) dan pekerja unduhan kedua jalan di server `sipantau`/jagarimba. Lihat bagian 9.
- Turnstile: `NEXT_PUBLIC_TURNSTILE_SITE_KEY` di FE Dockerfile dan `UrlCaptcha` (Google reCAPTCHA siteverify) di `appsettings.json` BE.

---

## 3. DFD Level 1 (proses utama)

```mermaid
flowchart TB
    PGN(["Pengguna"])
    ADM(["Pengelola"])
    EXT[["Sistem eksternal KLHK<br/>+ API TMAT KemenLH + USGS"]]
    AWS[["Sentinel-2 AWS"]]

    P1("1.0 Autentikasi dan<br/>kontrol akses")
    P2("2.0 Sinkronisasi data<br/>eksternal (Hangfire)")
    P3("3.0 Analisis Kerawanan<br/>dan Gakkum")
    P4("4.0 Peta dan layanan petak<br/>(MVT / ArcGIS JS)")
    P5("5.0 Unggah dan analisis SHP")
    P6("6.0 Pipeline OBIA<br/>Tumpukan Kayu")
    P7("7.0 Rilis dan operasi")

    D1[("D1 PostgreSQL 17 dkss_dev<br/>tabel domain + Hangfire")]
    D2[("D2 Redis + cache memori BE")]
    D3[("D3 Berkas: wwwroot, temp, MinIO, NAS")]
    D4[("D4 GPU: status.sqlite,<br/>komposit, hasil gpkg")]

    PGN --> P1
    P1 <--> D1
    P1 <--> D2
    PGN --> P3
    PGN --> P4
    PGN --> P5
    P3 <--> D1
    P3 <--> D2
    P4 <--> D1
    P4 <--> D2
    P5 --> D3
    P5 <--> D1
    EXT --> P2
    P2 --> D1
    AWS --> P6
    P6 --> D4
    P6 -- "muat staging + swap atomik" --> D1
    P6 -- "petak citra via BE" --> P4
    ADM --> P7
    P7 -.-> P3
    P7 -.-> P6
```

Rincian proses (bukti):

| Proses | Isi | Bukti |
|---|---|---|
| 1.0 | JWT/identitas, `ACCESS_CONTROL` fail-closed (scope non-publik 503 + `Retry-After` sampai konfigurasi termuat), health check `access-control` | handover 07 §5 butir 13; `Startup.cs` (`AccessControlHealthCheck`, `AccessControlWarmup`) |
| 2.0 | Job Hangfire (penyimpanan PostgreSQL). Aktif di kode: `AirGambutServiceJob` (`0 */3 * * *`), `AirGambutKonsesiServiceJob` (`15 */3 * * *`); job lain (Integration, Landsat, Analisis) dikomentari. Sinkron modul via `ModuleSyncModules` (HD, HKM, HTR, HA, KUPS, PHL, PPKH, SIPDASRH, ITJEN, SIMPASDOK, dll.) | `ConfigureJobHandler.cs`, `ModuleSyncModules.cs`; Hangfire hanya dijalankan di instance dengan `HangFire:Enabled` (`dkss-api` = job/sync) |
| 3.0 | Handler di `JAGA.RIMBA.Core/General/Gakum/Query/` (Kerawanan, Terbakar, Berulang, Infrastruktur Gambut, daftar wilayah/titik) | handover 07 §2 |
| 4.0 | MVT BE (`mvt-be:...`), pemanasan cache tile rawan nasional (hosted service), cache overlay terpisah 600 MB | `Startup.cs` (`PemanasanTileRawanNasional`), handover 07 §7 |
| 5.0 | `AnalisisUploadManager` + `AnalisisUploadWorker` (antrean di proses API, tanpa Hangfire); `upload-and-validate-shp` bisa ±3,5 menit | `Startup.cs`; handover 07 §3 |
| 6.0 | Lihat DFD level 2B (bagian 5) | kode `kayu_obia` |
| 7.0 | Canary, uji asap `--smoke` (18 kasus), swap, rollback | handover 07 §3; `Program.cs` |

---

## 4. DFD Level 2A: Kerawanan / Gakkum

```mermaid
flowchart LR
    PGN(["Pengguna<br/>halaman gakum-1-1"])
    FE("2A.1 FE Next.js<br/>klien API + peta ArcGIS JS 4.30")
    NG("2A.2 nginx<br/>/api-jagarimba-dev/")
    API("2A.3 BE dkss-api-dev<br/>controller + MediatR handler")
    SAR("2A.4 Saring dan versi data<br/>RawanSaring, RawanWilayah,<br/>RawanVersiData")
    POT("2A.5 Basis potongan Terbakar=Ya<br/>KarhutlaRawanPotongan")
    IRS("2A.6 Kerawanan tanpa Terbakar<br/>KarhutlaRawanIrisan")
    OVR("2A.7 Overlay relasi<br/>RawanOverlayRelasi")
    MVT("2A.8 Petak MVT + cache<br/>+ pemanasan")
    AGG("2A.9 Ekspor Excel/PDF<br/>(sisi FE)")

    DB1[("AREAL_KARHUTLA_AR_250K_GABUNGAN<br/>+ _PERIZINAN, _RAWAN, _FEG,<br/>_KANAL, _REF, _TITIK")]
    DB2[("RAWAN_KARHUTLA_2026_*<br/>RINGKAS, DESA, IRISAN,<br/>IZIN/KAWASAN/GAMBUT/FEG/KPH_IRISAN,<br/>REF_IZIN, UNIT_INFRA")]
    DB3[("INFRA_GAMBUT_*<br/>KARHUTLA_TMAT_IZIN/_DESA")]
    DB4[("air_gambut_station<br/>air_gambut_konsesi")]
    CH[("Redis + MemoryCache<br/>kunci cache v= versi data")]

    PGN -- "filter: tahun, wilayah, kelas, izin, Terbakar" --> FE
    FE -- "HTTPS + token" --> NG
    NG --> API
    API --> SAR
    SAR -- "Terbakar=Ya" --> POT
    SAR -- "tanpa Terbakar" --> IRS
    SAR -- "overlay filter" --> OVR
    POT <--> DB1
    IRS <--> DB2
    OVR <--> DB2
    API <--> DB3
    API <--> DB4
    API <--> CH
    API --> MVT
    MVT <--> CH
    MVT <--> DB1
    MVT <--> DB2
    API -- "JSON envelope" --> FE
    MVT -- "petak MVT" --> FE
    FE --> AGG
    FE -- "kartu, grafik, matriks,<br/>peta, daftar" --> PGN
```

Aturan data yang membatasi aliran ini (handover 07 §5): Kerawanan + Terbakar=Ya harus sama dengan Luas Karhutla GAKKUM (toleransi 0,5%, basis potongan sama); TMAT jumlah = titik dalam poligon, nilai = stasiun terdekat ≤ 25 km; kanal di UI = kanal gabungan. Pengisian TMAT: job `AirGambutServiceJob` dan `AirGambutKonsesiServiceJob` mengisi `air_gambut_station` dan `air_gambut_konsesi` dari API gateway KemenLH (lihat bagian 8).

---

## 5. DFD Level 2B: Tumpukan Kayu OBIA

### 5.1 Alur data (Sentinel-2 hingga FE)

```mermaid
flowchart TB
    AWS[["STAC Earth Search (Element84)<br/>+ S3 AWS COG sentinel-2-l2a"]]
    GRID("B1 Siapkan grid sel 0,5 derajat<br/>+ prioritas kawasan hutan<br/>nasional.py siapkan")
    STAC("B2 Cari adegan + SCL overview<br/>pilih adegan rakus")
    DL("B3 Unduh jendela jernih COG<br/>WarpedVRT UTM 10 m")
    KMP("B4 Komposit median per strip<br/>COG int16 + n_valid")
    HAR("B5 Pembaruan harian 02:00 WIB<br/>komposit kini bergulir")
    ANL("B6 Analisis per sel (GPU torch)<br/>dNDVI, OBIA profil sentinel2,<br/>atribut konteks")
    GAB("B7 Gabung<br/>hasil/kandidat_2026.gpkg")
    EKS("B8 Ekstrak + saring<br/>ekstrak.py: wilayah, kawasan hutan, skor 0,7")
    MUAT("B9 Muat ke DB<br/>staging, QC, swap atomik")
    PRV("B10 Pratinjau RGB 3857<br/>+ server petak citra :8765")
    BE("B11 BE KayuObiaUji<br/>kandidat, ringkasan, proksi citra")
    FE("B12 FE halaman<br/>early-warning/tumpukan-kayu")
    PGN(["Pengguna EWS<br/>(Dev, Super Admin)"])

    SQL[("status.sqlite<br/>antrean unduh/analisis")]
    KOM[("komposit/ acuan 2025, kini 2026")]
    CIT[("citra/ pratinjau COG JPEG")]
    HSL[("hasil/sel/*.gpkg + kandidat_2026.gpkg")]
    DB[("dkss_dev<br/>KAYU_OBIA_UJI_KANDIDAT<br/>+ PRA_* (sisa 2)")]

    AWS --> STAC
    GRID --> SQL
    SQL <--> STAC
    STAC --> DL
    AWS -- "baca jendela COG" --> DL
    DL --> KMP
    KMP --> KOM
    KMP --> SQL
    AWS --> HAR
    HAR --> KOM
    KOM --> ANL
    HAR --> ANL
    ANL --> HSL
    ANL --> SQL
    HSL --> GAB
    GAB --> HSL
    HSL --> EKS
    SQL --> EKS
    EKS -- "csv.gz via scp" --> MUAT
    MUAT --> DB
    KOM --> PRV
    PRV --> CIT
    DB --> BE
    CIT -- "HTTP internal GET /citra/periode/z/x/y.png" --> BE
    BE -- "API /api-jagarimba-dev + proksi petak" --> FE
    FE -- "KPI, tabel, peta kluster/poligon, citra geser" --> PGN
```

Bukti per langkah:

| Langkah | Berkas / sumber |
|---|---|
| B1-B4 | `nasional.py`: STAC Earth Search, SCL overview ±160 m, pilih adegan rakus (`target_obs`, `maks_adegan`), unduh jendela 1024×1024 jernih, komposit `torch.nanmedian` per strip 256 baris, COG int16 reflektansi ×10000 |
| B1 sumber STAC | `s2_dasar.py`: `URL_STAC = https://earth-search.aws.element84.com/v1`, koleksi `sentinel-2-l2a`, host S3 divalidasi `*.s3.amazonaws.com` |
| B5 | `harian.py`: kueri STAC massal per hari, rata-rata bergulir eksponensial, riwayat BARU/BERLANJUT/HILANG; timer `kayu-harian.timer` 02:00 WIB (19:00 UTC); sejak 14 Des dibatasi `KAYU_HARIAN_WILAYAH=sumatra` |
| B6-B7 | `analisis_nasional.py` (tile 2048 px, tumpang tindih 256 px, atribut kawasan hutan/PBPH/kabupaten/provinsi), perintah `gabung` |
| B8-B9 | `pendukung/tugas-kayu-sumatra/muat-jagarimba/` (`ekstrak.py`, `01_staging.sql` ... `04_swap.sql`, `qc.sql`, `05_katalog.sql`, `06_bersih_pra.sql`, `99_rollback*.sql`, `muat-ulang.sh` cron 04:30 WIB di jagarimba) |
| B10 | `citra.py` (`pratinjau`, `layani` port 8765), unit `kayu-citra.service`, timer `kayu-citra-pratinjau.timer` tiap jam |
| B11 | BE `KayuObiaUjiController`, `KayuObiaUji.cs`, `KayuObiaRingkasan.cs`, `KayuObiaCitra.cs` (env `KAYU_OBIA_CITRA_URL`) |
| B12 | FE `src/screens/(jagarimba)/(earlywarning)/tumpukan-kayu/`, `src/app/peta-kayu-citra/[periode]/[z]/[x]/[y]/route.ts` meneruskan ke BE `KayuObiaUji/citra/{periode}/{z}/{x}/{y}` |

### 5.2 Pembagian beban unduhan (dua pekerja)

```mermaid
flowchart LR
    subgraph GPU["Server GPU 172.16.3.161"]
        U1("kayu-unduh<br/>(systemd --user, kayu.slice)")
        A1("kayu-analisis<br/>(cuda bila VRAM bebas ≥ 16 GB)")
        SQ[("status.sqlite<br/>koordinator antrean")]
        KP[("komposit/")]
    end
    subgraph JGR["Server jagarimba 172.16.3.106"]
        PJ("pekerja-jagarimba.sh<br/>nasional jarak --pekerja jagarimba<br/>KAYU_TANPA_TORCH=1")
    end
    S2[["Sentinel-2 S3 AWS"]]

    S2 --> U1
    S2 --> PJ
    U1 --> KP
    U1 <--> SQ
    PJ -- "ssh ... nasional rpc (klaim/tandai, lease)" --> SQ
    PJ -- "rsync komposit .part + sha256, batas 40 MB/s" --> KP
    KP --> A1
    A1 --> SQ
```

Pembagian: sel prioritas ganjil ke GPU, genap ke jagarimba (14 Des). Pekerja jagarimba jeda 18:30-21:00 WIB, load5 > 12, MemAvailable < 40 GB.

### 5.3 Status unduhan 15 Des 10:49 WIB (dari handover)

Sumatra 259/512 (50,6%); Kalimantan 195/450 (43,3%, dijeda); nasional 454/2.258 (20,1%). Analisis selesai: Sumatra 126 sel, Kalimantan 97 sel.

---

## 6. Diagram topologi server dan jaringan

```mermaid
flowchart TB
    USR(["Pengguna / peramban"])
    ADMIN(["Pengelola"])
    VPN{{"VPN FortiClient<br/>jaringan 172.16.x.x"}}

    subgraph INET["Internet"]
        AWSN[["Earth Search + S3 AWS"]]
        KG[["geoportal.planologi, sigap,<br/>simontana, ditjen-pdasrh .kehutanan.go.id"]]
        KEM[["api-gateway.kemenlh.go.id (TMAT)"]]
        USGSN[["m2m.cr.usgs.gov"]]
    end

    subgraph JGR["Server jagarimba / sipantau 172.16.3.106 (24 core, 251 GB RAM)"]
        NGX("nginx<br/>/jagarimba/ , /api-jagarimba-dev/")
        FE("dss-fe :3000<br/>Next.js standalone")
        FEC("dss-fe canary :3001/3100")
        BEL("dkss-api-dev :8082<br/>BE untuk web")
        BEJ("dkss-api :8081<br/>BE job/sync Hangfire")
        BEC("canary BE :8093/8094")
        CLS("dkss-classification :5000<br/>layanan klasifikasi Landsat")
        PGD[("PostgreSQL 17 dkss_dev :8057")]
        MIN[("MinIO :9005")]
        RDS[("Redis")]
        FST("Fastify monitoring :1918<br/>via 172.17.0.1")
        PEK("pekerja-jagarimba.sh<br/>unduh + komposit")
        VOL[("volume Docker citra_bin<br/>NFS v3 ro")]
        CRON("cron 04:30 WIB<br/>muat-ulang.sh")
    end

    subgraph GPUS["Server GPU 172.16.3.161 (GPU 46 GB, tanpa Docker)"]
        CITS("kayu-citra.service :8765")
        UNG("kayu-unduh / kayu-analisis<br/>kayu-harian.timer")
        DATA[("/data/kayu_obia<br/>status.sqlite, komposit, citra, keluaran")]
        BND("/mnt/citra_bin<br/>bindfs dari NFS ro")
    end

    subgraph NASS["NAS Synology 172.16.3.134"]
        VNT[("DATA CITRA BIN<br/>10 TB, terpakai 4,4 TB")]
    end

    NAS2[("NAS 172.16.3.143:5001<br/>bucket DSS (kode BE)")]

    USR -- "HTTPS jagarimba.kehutanan.go.id" --> NGX
    ADMIN --> VPN
    VPN -- "SSH" --> JGR
    VPN -- "SSH" --> GPUS
    NGX --> FE
    NGX --> BEL
    FE -- "rewrite /klhk-* , /monitoring-api" --> KG
    FE --> FST
    BEL --> PGD
    BEL --> RDS
    BEL --> MIN
    BEL -- "proksi petak citra" --> CITS
    BEJ --> PGD
    BEJ --> KEM
    BEJ --> USGSN
    BEJ --> CLS
    BEL -.-> NAS2
    PEK --> AWSN
    PEK -- "ssh rpc + rsync" --> DATA
    UNG --> AWSN
    UNG <--> DATA
    CITS --> DATA
    CRON -- "scp csv.gz" --> UNG
    CRON -- "psql staging + swap" --> PGD
    VOL -- "NFS v3" --> VNT
    BND -- "NFS v3" --> VNT
    FEC -.-> BEC
```

Tabel kontainer dan port (handover 07 §3, 15 Des §2):

| Komponen | Server | Port | Keterangan |
|---|---|---|---|
| `dss-fe` | jagarimba | 3000 | FE live, `restart=always`; canary 3001 (skrip 15 Des) atau 3100 (07 Des) |
| `dkss-api-dev` | jagarimba | 8082 | BE web; canary 8094 |
| `dkss-api` | jagarimba | 8081 | BE job/sync Hangfire; jangan swap saat job jalan |
| PostgreSQL 17 `dkss_dev` | jagarimba | 8057 | akses via `docker run --network host postgis/postgis:17-3.5 psql` |
| MinIO | jagarimba | 9005 | `appsettings.json` `Minio:Endpoint` |
| Layanan citra | GPU | 8765 | systemd pengguna, internal |
| Fastify monitoring | host jagarimba | 1918 | dari kontainer `dss-fe` lewat gateway 172.17.0.1 (FE Dockerfile) |

Image BE: multi-stage .NET 10, port 5000, jalan sebagai user non-root. FE: Node 24 Alpine, `output: standalone`, 14 `--build-arg` (nilai tidak dicantumkan). Rahasia dari OpenBao (`deploy/openbao`, `AddOpenBao()` di `Program.cs`) atau `.env`.

Jalur rilis: build image di jagarimba, canary (health 200, 0 ERR, tanpa permintaan panjang), uji asap BE `--smoke` 18 kasus (read-only), swap bila load < 16, rollback via tag `pre-<tag>-AAAAMMDD`. Kontainer cadangan wajib `restart=no`.

---

## 7. Tabel penyimpanan data

| ID | Penyimpanan | Lokasi | Isi | Penulis | Pembaca |
|---|---|---|---|---|---|
| D1 | PostgreSQL 17 `dkss_dev` | jagarimba :8057 | tabel domain (identitas, config, modul sinkron), Hangfire storage, audit log | BE (CQRS), job Hangfire, worker-data (staging + swap) | BE, `--smoke` (sesi read-only) |
| D1a | `AREAL_KARHUTLA_AR_250K_GABUNGAN*` | D1 | potongan areal terbakar 2015-2026 (+ PERIZINAN, RAWAN, FEG, KANAL, REF, TITIK, TITIK_IZIN) | worker-data | handler Gakkum/Kerawanan, MVT |
| D1b | `RAWAN_KARHUTLA_2026_*` | D1 | RINGKAS, DESA, DESA_REF, IRISAN, IZIN/KAWASAN/GAMBUT/FEG/KPH_IRISAN, REF_IZIN, DESA_IZIN, DESA_DI_IZIN, UNIT_INFRA | worker-data | BE |
| D1c | `INFRA_GAMBUT_*`, `KARHUTLA_TMAT_IZIN/_DESA` | D1 | skor 72.612 desa, titik, kanal, DMPG; TMAT per izin/desa | worker-data | BE |
| D1d | `air_gambut_station`, `air_gambut_konsesi` | D1 | stasiun dan konsesi TMAT | job `AirGambut*` | BE |
| D1e | `KAYU_OBIA_UJI_KANDIDAT` (+ `_STG`, `_MUAT`, `_PRA_<waktu>`) | D1 | kandidat tumpukan kayu; PRA disisakan 2 terbaru | `muat-ulang.sh` (user `dkss_owner`) | BE `KayuObiaUji` |
| D1f | tabel `*_lama`, `DESA_KAWASAN_BARU`, `*_CADANGAN_*` | D1 | cadangan; **jangan dihapus** | - | - |
| D2 | Redis + `MemoryCache` | jagarimba | cache hasil/tile; kunci memuat versi data (`RawanVersiData`) | BE | BE |
| D3 | Berkas BE | kontainer `/app/temp`, `/app/Log`, `/app/wwwroot` | unggahan SHP, log Serilog, media | BE | BE |
| D3b | MinIO / NAS (`FileProvider`: LOCAL, MINIO, NAS) | jagarimba :9005; NAS 172.16.3.143:5001 bucket `DSS` | berkas repositori | BE | BE |
| D4 | `status.sqlite` | GPU `/data/kayu_obia` | antrean unduh/analisis, adegan, riwayat | `kayu_obia` (GPU dan RPC dari jagarimba) | `kayu_obia`, `ekstrak.py` |
| D5 | `komposit/{periode}/{sel}.tif` | GPU | komposit median acuan 2025 dan kini 2026 (COG int16 + n_valid) | unduh, harian | analisis, citra |
| D6 | `citra/{periode}/{sel}.tif` | GPU | pratinjau RGB EPSG:3857 (COG JPEG) | `kayu-citra-pratinjau.timer` | layanan petak :8765 |
| D7 | `hasil/sel/*.gpkg`, `hasil/kandidat_2026.gpkg` | GPU | kandidat per sel dan gabungan | analisis, `gabung` | `ekstrak.py` |
| D8 | `keluaran/` (`cakupan_citra_bin.csv`, `vantor_uji`) | GPU | cakupan Vantor, uji profil `vhr` | skrip Vantor | analis |
| D9 | `DATA CITRA BIN` | NAS 172.16.3.134 | 223 pesanan / 229 produk Maxar/Vantor, 5.506 GB, 2016-2026 | pihak NAS | jagarimba (volume `citra_bin`), GPU (`/mnt/citra_bin`), hanya baca |
| D10 | `.env` / OpenBao | server | konfigurasi dan rahasia | pengelola | BE |

Catatan: `/data/kayu_obia/tmp` dibersihkan otomatis oleh pekerja unduhan; jangan dipakai menyimpan hasil (handover 15 Des §5).

---

## 8. Aliran lintas sistem eksternal

| Sistem eksternal | Arah | Mekanisme | Bukti | Status |
|---|---|---|---|---|
| Sentinel-2 (STAC Earth Search + S3 AWS) | masuk | HTTPS STAC + baca COG per jendela (GDAL/rasterio); oleh GPU dan pekerja jagarimba | `s2_dasar.py`, `nasional.py`, `harian.py`, `pekerja-jagarimba.sh` | terbukti |
| SIMATAG / SIPALAGA (TMAT lahan gambut) | masuk | BE memanggil API gateway KemenLH (`AIR_GAMBUT_URL`, `AIR_GAMBUT_KONSESI_URL`, api-key di tabel `config`) lewat job `AirGambutServiceJob` (tiap 3 jam) dan `AirGambutKonsesiServiceJob` (menit 15 tiap 3 jam); hasil ke `air_gambut_station`/`air_gambut_konsesi` | `EnumObject.cs` (`ConfigType`), `ConfigureJobHandler.cs`, handover 07 §6 | pemetaan nama SIMATAG/SIPALAGA ke gateway KemenLH per handover 07 dan `riset-tmat/TMAT.md`; **[PERLU KONFIRMASI]** apakah gateway = SIMATAG atau SIPALAGA |
| AKPS | masuk | `AkpsService` mengambil `AKPS_DASHBOARD` dari `AKPS_API_URL` (tabel `config`); modul `PESAN_AKPS`, `PKPS_DASHBOARD` | `AkpsService.cs`, `ModuleSyncModules.cs` | terbukti (URL tidak ada di repo, **[PERLU KONFIRMASI]**) |
| SIPANTAU | tidak jelas | handover menyebut: server `sipantau`, rute `/posko` pindah `/sipantau` (11 Des), APK mobile belum dibangun; pekerja unduhan disebut "PROD: JAGA RIMBA, SIPANTAU, EWS, DB" | handover 07 §3, 15 §2 dan §4.3, `pekerja-jagarimba.sh` | **[PERLU KONFIRMASI]**: SIPANTAU aplikasi terpisah atau sama dengan server; tidak ada aliran data terbukti di kode BE |
| Integrasi KLHK lain | masuk | `Infrastructure/*`: SIMONTANA, SINERGY, AMDAL, KSDAE, PHL, GAKUM (token), GOKUPS, SIPDASRH (ArcGIS token), SIMPASDOK, ITJEN; URL/kunci di tabel `config` | `ConfigType`, `IntegrationType`, `Infrastructure/*` | terbukti; alamat **[PERLU KONFIRMASI]** |
| Landsat USGS M2M | masuk | `Landsat:Url` ke `m2m.cr.usgs.gov`; klasifikasi lewat `http://dkss-classification:5000/` | `appsettings.json`, `LandsatService.cs` | job Landsat dikomentari di `ConfigureJobHandler`; **[PERLU KONFIRMASI]** apakah aktif |
| NAS Synology 172.16.3.134 (Vantor) | masuk | NFS v3 hanya baca: volume Docker `citra_bin` (jagarimba) dan NFS+`bindfs` (GPU) | handover 15 §5 | terbukti; akun SMB ditolak |
| NAS 172.16.3.143:5001 | dua arah | `NAS:Url`, bucket `DSS`, kontrol file BE | `appsettings.json`, `NasService.cs` | **[PERLU KONFIRMASI]** relasi dengan NAS 172.16.3.134 |
| Geoportal KLHK, SIGAP, SIMONTANA web, PDASRH | masuk (FE) | rewrite Next.js `/klhk-geoportal`, `/klhk-planologi`, `/klhk-nfms`, `/klhk-sigap`, `/klhk-ditjen-pdasrh`, `/klhk-jagarimba` | `next.config.mjs` | terbukti |
| Captcha | masuk | Google reCAPTCHA siteverify (BE `UrlCaptcha`), Turnstile site key (FE) | `appsettings.json`, FE Dockerfile | terbukti |
| Telegram | keluar | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` (notifikasi) | `ConfigType` | **[PERLU KONFIRMASI]** pemakaian aktif |

---

## 9. Daftar [PERLU KONFIRMASI]

1. Peran SIPANTAU: apakah aplikasi terpisah, dan aliran data dua arah dengan DSS (tidak ada di kode BE/FE yang dibaca).
2. Pemetaan SIMATAG dan SIPALAGA ke API gateway KemenLH TMAT (`AIR_GAMBUT_*`).
3. Alamat dan skema API AKPS dan sistem KLHK lain (disimpan di tabel `config`, bukan di repo).
4. Relasi NAS 172.16.3.143:5001 (kode BE `NAS:Url`) dengan NAS Synology 172.16.3.134 (Vantor).
5. Status aktif job Landsat/USGS dan layanan `dkss-classification` (job dikomentari di `ConfigureJobHandler`).
6. Pemakaian aktif notifikasi Telegram.
7. Konfigurasi nginx (lokasi berkas, aturan `/jagarimba/`, `/api-jagarimba-dev/`, `/peta-kayu-citra`): hanya diketahui dari handover, berkas konfigurasi tidak ada di repo yang dibaca.
8. Lokasi Redis (kontainer atau host) dan instance Fastify monitoring: hanya `Redis:ConnectionString` dan `MONITORING_API_INTERNAL_URL` yang terlihat.
9. Port canary FE: handover 07 menyebut 3100, handover 15 menyebut 3001.
10. Keberadaan modul Kerawanan di `dkss-api` vs `dkss-api-dev` (pembagian job/web) di luar uraian handover.
11. Uji nyala ulang GPU setelah `fstab` NFS (belum diuji, handover 15 §5).
12. Pemakaian MinIO dibanding NAS sebagai penyimpan berkas (pemilihan `FileProvider` per modul).
