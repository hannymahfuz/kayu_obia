# ERD JAGA RIMBA DSS KLHK

Dibuat 15 Des 2026 oleh worker-erd. Sumber: repo BE `klhk-dkss-be-wt-baca` (`Database.sql`, `JAGA.RIMBA.Data/ApplicationDBContext.cs` bagian `HasForeignKey`, model EF `JAGA.RIMBA.Data/Model`, folder `Migrations`, kueri `JAGA.RIMBA.Core/General/Gakum/Query`) dan handover 7 Des (§6) serta 15 Des 2026. Tanpa akses DB: seluruh isi berasal dari DDL dan kode, bukan dari skema hidup `dkss_dev`.

## 1. Ringkasan

- DB PostgreSQL + PostGIS (`dkss_dev`). Dua kelompok tabel:
  1. **Tabel aplikasi** (EF Core, pemilik skema BE): pengguna, akses, alur kerja, layanan peta, data perizinan/permohonan. Relasi **FK nyata** (dari `HasForeignKey` EF atau `REFERENCES` di migrasi).
  2. **Tabel analitik** (dimuat lewat skrip staging + swap atomik, huruf besar: `RAWAN_KARHUTLA_2026_*`, `AREAL_KARHUTLA_*`, `INFRA_GAMBUT_*`, `KAYU_OBIA_UJI_*`): **tanpa FK di DB**. Relasinya adalah kunci logis (`id_desa`, `id_gabungan`, `sumber_izin`+`id_izin`, `id_titik`) yang terbukti dari JOIN di kode BE.
- Legenda: `||--o{` = satu ke banyak. Garis berlabel "FK" = terbukti dari DDL/EF. Garis berlabel "logis" = terbukti dari JOIN di kode, tidak ada FK di DB. Garis berlabel "[PERLU KONFIRMASI]" = dugaan.
- Hanya kolom kunci yang digambar; daftar kolom lengkap ada di berkas model EF atau skrip muat.
- Catatan beda sumber: `Database.sql` (skrip awal) mendefinisikan `role.id` sebagai `VARCHAR(50)` (`ADM`, `MBR`), sedangkan model EF dan migrasi `202610271000_AccessControl.sql` memakai `uuid`. Diagram mengikuti EF/migrasi (versi terkini). [PERLU KONFIRMASI] apakah skema hidup sudah seluruhnya uuid.

## 2. Pengguna dan akses

```mermaid
erDiagram
    USER ||--o{ USER_ROLE : "FK id_user"
    ROLE ||--o{ USER_ROLE : "FK id_role"
    USER ||--o{ NOTIFICATION : "FK id_user (Database.sql)"
    USER ||--o{ USER_NOTIFICATION : "[PERLU KONFIRMASI] model EF UserNotification"
    ESELON1 ||--o{ ESELON2 : "FK id_eselon1"
    ESELON1 ||--o{ USER : "FK id_eselon1"
    ESELON2 ||--o{ USER : "FK id_eselon2"
    JABATAN ||--o{ USER : "FK id_jabatan"
    REPOSITORY ||--o{ USER : "FK foto profil / tanda tangan"
    ROLE ||--o{ ROLE_MENU : "FK id_role"
    MENU ||--o{ ROLE_MENU : "FK id_menu"
    MENU ||--o{ MENU : "FK id_parent (pohon menu)"
    MENU ||--o{ MENU_PERMISSION : "FK id_menu"
    PERMISSION ||--o{ MENU_PERMISSION : "FK id_permission"
    ROLE ||--o{ ROLE_PERMISSION : "FK id_role"
    PERMISSION ||--o{ ROLE_PERMISSION : "FK id_permission"
    ROLE ||--o{ ROLE_APPLICATION : "FK id_role"
    APPLICATION ||--o{ ROLE_APPLICATION : "FK id_application"
    USER ||--o{ ACCESS_DECISION_LOG : "logis id_user (tanpa FK)"

    USER {
        uuid id PK
        varchar username
        varchar mail
        int id_eselon1 FK
        int id_eselon2 FK
        int id_jabatan FK
        uuid id_repository_profile FK
        uuid id_repository_signature FK
        bool is_lockout
        bool is_deleted
    }
    ROLE {
        uuid id PK
        varchar name
        bool is_deleted
    }
    USER_ROLE {
        uuid id PK
        uuid id_user FK
        uuid id_role FK
    }
    MENU {
        uuid id PK
        uuid id_parent FK
        varchar code
        varchar navigation
    }
    PERMISSION {
        smallint id PK
        varchar code
        varchar kind
    }
    APPLICATION {
        smallint id PK
        varchar code
    }
    ACCESS_DECISION_LOG {
        bigint id PK
        uuid id_user
        varchar decision
        varchar path
    }
```

Tabel terkait tanpa relasi ke tabel lain: `audit_log`, `api_log`, `system_log`, `repository` (berkas), `config`, `sms_blasting`.

## 3. Alur kerja dan persetujuan (workflow)

```mermaid
erDiagram
    WORKFLOW_MODULE ||--o{ WORKFLOW_DEFINITION : "FK id_workflow_module"
    WORKFLOW_MODULE ||--o{ WORKFLOW_FIELD : "FK id_workflow_module"
    WORKFLOW_DEFINITION ||--o{ WORKFLOW_STEP : "FK id_workflow_definition"
    WORKFLOW_DEFINITION ||--o{ WORKFLOW_TRANSITION : "FK id_workflow_definition"
    WORKFLOW_DEFINITION ||--o{ WORKFLOW_INSTANCE : "FK id_workflow_definition"
    WORKFLOW_STEP ||--o{ WORKFLOW_TRANSITION : "FK id_workflow_step_from / _to"
    WORKFLOW_TRANSITION ||--o{ WORKFLOW_TRANSITION_HOOKS : "FK id_workflow_transition"
    WORKFLOW_TRANSITION ||--o{ WORKFLOW_INSTANCE : "FK current_id_workflow_transition"
    WORKFLOW_STEP ||--o{ WORKFLOW_STEP_ASSIGNMENT : "FK id_workflow_step"
    WORKFLOW_STEP ||--o{ WORKFLOW_STEP_FIELD : "FK id_workflow_step"
    WORKFLOW_STEP ||--o{ WORKFLOW_NOTIFICATION : "FK id_workflow_step"
    WORKFLOW_FIELD ||--o{ WORKFLOW_STEP_FIELD : "FK id_workflow_field"
    WORKFLOW_FIELD ||--o{ WORKFLOW_FIELD_VALIDATION : "FK id_workflow_field"
    WORKFLOW_FIELD ||--o{ WORKFLOW_FIELD_DYNAMIC : "FK id_workflow_field"
    WORKFLOW_INSTANCE ||--o{ WORKFLOW_FIELD_DYNAMIC : "FK id_workflow_instance"
    WORKFLOW_INSTANCE ||--o{ WORKFLOW_INSTANCE_STEP : "FK id_workflow_instance"
    WORKFLOW_INSTANCE ||--o{ WORKFLOW_INSTANCE_FIELD_VALUE_DRAFT : "FK id_workflow_instance"
    WORKFLOW_STEP ||--o{ WORKFLOW_INSTANCE_STEP : "FK id_workflow_step"
    WORKFLOW_INSTANCE_STEP ||--o{ WORKFLOW_INSTANCE_FIELD_VALUE : "FK id_workflow_instance_step"
    WORKFLOW_INSTANCE_STEP ||--o{ WORKFLOW_INSTANCE_FIELD_SIGNATURE : "FK id_workflow_instance_step"
    WORKFLOW_STEP_FIELD ||--o{ WORKFLOW_INSTANCE_FIELD_VALUE : "FK id_workflow_step_field"
    WORKFLOW_FIELD ||--o{ WORKFLOW_INSTANCE_FIELD_VALUE : "FK id_workflow_field"
    WORKFLOW_FIELD ||--o{ WORKFLOW_INSTANCE_FIELD_VALUE_DRAFT : "FK id_workflow_field"
    WORKFLOW_FIELD_DYNAMIC ||--o{ WORKFLOW_INSTANCE_FIELD_VALUE : "FK id_workflow_field_dynamic"
    LAYER_SERVICE ||--o{ WORKFLOW_INSTANCE_FIELD_VALUE : "FK id_layer_service"
    REPOSITORY ||--o{ WORKFLOW_INSTANCE_FIELD_VALUE : "FK id_repository"
    USER ||--o{ WORKFLOW_INSTANCE : "FK assignment_user_id"
    USER ||--o{ WORKFLOW_INSTANCE_STEP : "FK assigned_to"
    USER ||--o{ WORKFLOW_INSTANCE_FIELD_SIGNATURE : "FK id_signer"
    USER ||--o{ WORKFLOW_STEP : "FK pengguna (EF: User.WorkflowStep)"
    ESELON1 ||--o{ WORKFLOW_STEP_ASSIGNMENT : "FK id_eselon1"
    ESELON2 ||--o{ WORKFLOW_STEP_ASSIGNMENT : "FK id_eselon2"
    JABATAN ||--o{ WORKFLOW_STEP_ASSIGNMENT : "FK id_jabatan"

    WORKFLOW_INSTANCE {
        uuid id PK
        uuid id_workflow_definition FK
        uuid record_id "logis ke baris data permohonan (polimorfik)"
        uuid current_id_workflow_transition FK
        uuid assignment_user_id FK
    }
    WORKFLOW_STEP {
        uuid id PK
        uuid id_workflow_definition FK
    }
    WORKFLOW_TRANSITION {
        uuid id PK
        uuid id_workflow_step_from FK
        uuid id_workflow_step_to FK
    }
    WORKFLOW_INSTANCE_STEP {
        uuid id PK
        uuid id_workflow_instance FK
        uuid id_workflow_step FK
        uuid assigned_to FK
    }
    WORKFLOW_INSTANCE_FIELD_VALUE {
        uuid id PK
        uuid id_workflow_instance_step FK
        uuid id_workflow_step_field FK
        uuid id_workflow_field FK
        uuid id_layer_service FK
        uuid id_repository FK
    }
```

Catatan: `workflow_instance.record_id` menunjuk ke baris data modul (mis. `permohonan_pbph`, `khkp`, `hd`, `papa`, `kerja_sama`, `kemitraan_konservasi`, `phl_definitif`) yang dibuat bersamaan oleh handler `Add*Handler`; tabel tujuan bergantung modul, jadi tidak ada FK. Nama kolom `assigned_to` dan `assignment_user_id` diambil dari navigasi EF (`AssignedToNavigation`, `AssignmentUser`); nama kolom persisnya [PERLU KONFIRMASI] terhadap skema hidup. Tabel `workflow_references` (daftar referensi pilihan) berdiri sendiri.

## 4. PBPH, perizinan, dan permohonan

```mermaid
erDiagram
    REPOSITORY ||--o{ LAYER_SERVICE : "FK id_repository"
    LANDSAT ||--o{ LAYER_SERVICE : "FK id_landsat"
    LAYER_SERVICE ||--o{ LAYER_SERVICE : "FK id_layer_service (induk)"
    LAYER_SERVICE ||--o{ LAYER_SERVICE_DETAIL : "FK id_layer_service"
    LAYER_SERVICE ||--o{ PERMOHONAN_PBPH : "FK id_layer_service"
    LAYER_SERVICE ||--o{ PHL : "FK id_layer_service"
    LAYER_SERVICE ||--o{ PHL_DEFINITIF : "FK id_layer_service"
    LAYER_SERVICE ||--o{ PHL_PERSETUJUAN : "FK id_layer_service"
    LAYER_SERVICE ||--o{ PHL_PEMBATALAN : "FK id_layer_service"
    LAYER_SERVICE ||--o{ PPKH : "FK id_layer_service"
    LAYER_SERVICE ||--o{ PPPKH : "FK id_layer_service"
    LAYER_SERVICE ||--o{ PPPKH_PERSETUJUAN : "FK id_layer_service"
    LAYER_SERVICE ||--o{ KHDTK : "FK id_layer_service"
    LAYER_SERVICE ||--o{ KHKP : "FK id_layer_service"
    LAYER_SERVICE ||--o{ KTH : "FK id_layer_service"
    LAYER_SERVICE ||--o{ HA : "FK id_layer_service"
    LAYER_SERVICE ||--o{ HD : "FK id_layer_service"
    LAYER_SERVICE ||--o{ HKM : "FK id_layer_service"
    LAYER_SERVICE ||--o{ HTR : "FK id_layer_service"
    LAYER_SERVICE ||--o{ NTE : "FK id_layer_service"
    LAYER_SERVICE ||--o{ PAPA : "FK id_layer_service"
    LAYER_SERVICE ||--o{ REHAB_DAS : "FK id_layer_service"
    LAYER_SERVICE ||--o{ PBPSWA_DATA : "FK id_layer_service"
    LAYER_SERVICE ||--o{ PBPSWA_DATA_TERBIT : "FK id_layer_service"
    PHL_PERSETUJUAN ||--o{ PHL : "[PERLU KONFIRMASI] kolom id_phl_persetujuan"
    PHL_PERSETUJUAN ||--o{ PHL_DEFINITIF : "[PERLU KONFIRMASI] kolom id_phl_persetujuan"
    KAWASAN_KONSERVASI ||--o{ KAWASAN_KONSERVASI_KABKOT : "FK id_kawasan_konservasi"
    KAWASAN_KONSERVASI ||--o{ PBPSWA : "FK id_kawasan_konservasi"
    PBPSWA ||--o{ PBPSWA_PROVINSI : "FK id_pbpswa"
    KUPS ||--o{ KUPS_POTENSI : "FK id_kups"
    KUPS ||--o{ KUPS_PRODUK : "FK id_kups"
    GAKUM_MARKER ||--o{ GAKUM_MARKER_PERIZINAN : "FK id_gakum_marker"
    GAKUM_GEOM ||--o{ GAKUM_MARKER : "FK geom_id"
    GAKUM_GEOM ||--o{ GAKUM_MARKER_PERIZINAN : "FK geom_id"
    LANDSAT ||--o{ LANDSAT_DOWNLOAD : "FK id_landsat"
    REPOSITORY ||--o{ LANDSAT_DOWNLOAD : "FK id_repository"
    LANDSAT_SUMMARY ||--o{ LANDSAT_SUMMARY_GEOM : "FK id_landsat_summary"
    LANDSAT_SUMMARY ||--o{ LANDSAT_SUMMARY_KABKOT : "FK id_landsat_summary"
    LANDSAT_SUMMARY ||--o{ LANDSAT_SUMMARY_KPH : "FK id_landsat_summary"
    LANDSAT_SUMMARY ||--o{ LANDSAT_SUMMARY_PROV : "FK id_landsat_summary"
    SENTINEL_SUMMARY ||--o{ SENTINEL_SUMMARY_GEOM : "FK id_sentinel_summary"
    SENTINEL_SUMMARY ||--o{ SENTINEL_SUMMARY_KABKOT : "FK id_sentinel_summary"
    SENTINEL_SUMMARY ||--o{ SENTINEL_SUMMARY_KPH : "FK id_sentinel_summary"
    SENTINEL_SUMMARY ||--o{ SENTINEL_SUMMARY_PROV : "FK id_sentinel_summary"

    LAYER_SERVICE {
        uuid id PK
        varchar name
        uuid id_repository FK
        uuid id_landsat FK
        uuid id_layer_service FK
        varchar category
    }
    PERMOHONAN_PBPH {
        uuid id PK
        uuid id_layer_service FK
        varchar nama_pemohon
        varchar kode_pbph
        varchar nib
        varchar status_permohonan
        varchar status_rule_relation
        geometry geom
    }
    PHL_DEFINITIF {
        uuid id PK
        uuid id_phl_persetujuan
        uuid id_layer_service FK
        varchar id_sumber
    }
    PBPSWA {
        uuid id PK
        uuid id_kawasan_konservasi FK
        varchar no_izin
        int tahun
    }
    GAKUM_MARKER {
        uuid id PK
        date date_hotspot
        bigint geom_id FK
    }
```

Tabel referensi spasial yang berdiri sendiri (tanpa FK, dipakai analisis tumpang-tindih): `pbph_ar_50k_*`, `iphps_ar_50k_*`, `igt_*` (peta IGT), `perizinan_*` / `perizinan_gabungan*`, `kwshutan_*`, `kphk_*`, `kphl`, `tora`, `sk_tora`, `lahan_kritis_analisis`, `v_igt_*` (view), `mv_analisis_union_igt_*` (materialized view), serta `admin_desa`, `admin_kab`, `province`, `city`.

Tabel permohonan lain yang tidak punya FK dan terhubung ke alur kerja lewat `workflow_instance.record_id`: `ps_permohonan` (+ `ps_wilayah`), `kemitraan_kehutanan_permohonan`, `permohonan_manual`, `permohonan_pptpkh`. Tautan ini [PERLU KONFIRMASI] per modul.

## 5. Karhutla dan kerawanan (Gakkum, Terbakar = Ya, Kerawanan 2026)

Tanpa FK di DB. Kunci logis: `id_gabungan` (= `AREAL_KARHUTLA_AR_250K_GABUNGAN.id`), `id_desa`, pasangan `sumber_izin` + `id_izin`.

```mermaid
erDiagram
    AREAL_KARHUTLA_AR_250K_GABUNGAN ||--o{ GABUNGAN_RAWAN : "logis id_gabungan"
    AREAL_KARHUTLA_AR_250K_GABUNGAN ||--o{ GABUNGAN_FEG : "logis id_gabungan"
    AREAL_KARHUTLA_AR_250K_GABUNGAN ||--o{ GABUNGAN_PERIZINAN : "logis id_gabungan"
    AREAL_KARHUTLA_AR_250K_GABUNGAN ||--o{ GABUNGAN_KANAL : "logis id_gabungan"
    AREAL_KARHUTLA_AR_250K_GABUNGAN ||--o{ GABUNGAN_TITIK : "logis id_gabungan"
    AREAL_KARHUTLA_AR_250K_GABUNGAN ||--o{ GABUNGAN_TITIK_IZIN : "logis id_gabungan + tahun"
    AREAL_KARHUTLA_AR_250K_GABUNGAN ||--o{ GABUNGAN_PL2025 : "[PERLU KONFIRMASI] id_gabungan"
    AREAL_KARHUTLA_AR_250K_GABUNGAN }o--|| RAWAN_2026_DESA_REF : "logis id_desa"
    RAWAN_2026_DESA_REF ||--o{ RAWAN_2026_RINGKAS : "logis id_desa"
    RAWAN_2026_DESA_REF ||--o{ RAWAN_2026_IRISAN : "logis id_desa"
    RAWAN_2026_DESA_REF ||--o{ RAWAN_2026_DESA_IZIN : "logis id_desa"
    RAWAN_2026_DESA_REF ||--o{ RAWAN_2026_DESA_DI_IZIN : "logis id_desa"
    RAWAN_2026_DESA_REF ||--o{ RAWAN_2026_IZIN_IRISAN : "logis id_desa"
    RAWAN_2026_DESA_REF ||--o{ RAWAN_2026_KAWASAN_IRISAN : "[PERLU KONFIRMASI] id_desa"
    RAWAN_2026_DESA_REF ||--o{ RAWAN_2026_GAMBUT_IRISAN : "[PERLU KONFIRMASI] id_desa"
    RAWAN_2026_DESA_REF ||--o{ RAWAN_2026_FEG_IRISAN : "[PERLU KONFIRMASI] id_desa"
    RAWAN_2026_DESA_REF ||--o{ RAWAN_2026_KPH_IRISAN : "[PERLU KONFIRMASI] id_desa"
    RAWAN_2026_DESA_REF ||--o{ RAWAN_2026_UNIT_INFRA : "[PERLU KONFIRMASI] id_desa"
    RAWAN_2026_DESA_REF ||--o{ RAWAN_2026_DESA_KANAL : "[PERLU KONFIRMASI] id_desa"
    RAWAN_2026_DESA_REF ||--o{ KARHUTLA_TMAT_DESA : "[PERLU KONFIRMASI] id_desa"
    RAWAN_2026_REF_IZIN ||--o{ RAWAN_2026_IZIN_IRISAN : "logis sumber_izin + id_izin"
    RAWAN_2026_REF_IZIN ||--o{ RAWAN_2026_DESA_IZIN : "[PERLU KONFIRMASI] sumber_izin + id_izin"
    RAWAN_2026_REF_IZIN ||--o{ GABUNGAN_TITIK_IZIN : "logis sumber_izin + id_izin"
    RAWAN_2026_REF_IZIN ||--o{ KARHUTLA_TMAT_IZIN : "[PERLU KONFIRMASI] sumber_izin + id_izin"
    AIR_GAMBUT_STATION ||--o{ AIR_GAMBUT_KONSESI : "[PERLU KONFIRMASI] station_id"
    AIR_GAMBUT_KONSESI ||--o{ AIR_GAMBUT_KONSESI_HISTORY : "FK kode_titik (ON DELETE CASCADE)"

    AREAL_KARHUTLA_AR_250K_GABUNGAN {
        bigint id PK
        int tahun
        int id_desa
        varchar fungsi_kawasan
        varchar kawasan_konservasi
        varchar pengelola
        varchar gambut
        varchar kedalaman_gambut
        float luas_ha
        geometry geom
    }
    GABUNGAN_RAWAN {
        bigint id_gabungan
        varchar kelas
        float luas_ha
    }
    GABUNGAN_FEG {
        bigint id_gabungan
        float luas_ha
    }
    GABUNGAN_PERIZINAN {
        bigint id_gabungan
        varchar jenis_perizinan
        bigint id_izin
        float luas_ha
    }
    GABUNGAN_TITIK_IZIN {
        bigint id_gabungan
        int tahun
        varchar sumber_izin
        bigint id_izin
        bigint id_titik
        varchar jenis
    }
    RAWAN_2026_DESA_REF {
        int id_desa PK
        varchar kode_desa
        varchar provinsi
        varchar kecamatan
        varchar desa
        float luas_desa_ha
    }
    RAWAN_2026_RINGKAS {
        int id_desa
        varchar dimensi
        varchar kategori
        varchar sub
        varchar kelas
        float luas_ha
    }
    RAWAN_2026_REF_IZIN {
        varchar sumber_izin
        bigint id_izin
        varchar nama_perizinan
        varchar jenis_perizinan
    }
    RAWAN_2026_IZIN_IRISAN {
        int id_desa
        varchar sumber_izin
        bigint id_izin
        varchar jenis_perizinan
        varchar kelas
        float luas_ha
    }
    AIR_GAMBUT_STATION {
        varchar station_id PK
        varchar provinsi
        varchar status
    }
    AIR_GAMBUT_KONSESI {
        varchar kode_titik PK
    }
```

Catatan: `Terbakar = Ya` dan Gakkum memakai potongan `AREAL_KARHUTLA_AR_250K_GABUNGAN` yang sama (aturan baku). Kelas rawan per izin di `GABUNGAN_RAWAN`/`GABUNGAN_PERIZINAN`; desa memakai `RAWAN_2026_*` (nama lengkap `RAWAN_KARHUTLA_2026_*`, disingkat di diagram). Tabel bernama `_DESA_KAWASAN_BARU`, `*_lama`, dan `*_CADANGAN_20261203` adalah cadangan/staging yang wajib dipertahankan, tidak digambar.

## 6. Infrastruktur gambut

Tanpa FK di DB. Nama lengkap `INFRA_GAMBUT_*` (disingkat di diagram). Kunci logis: `id_desa` ke `RAWAN_KARHUTLA_2026_DESA_REF`, `id_titik`, `kdepum` (kode unit DMPG).

```mermaid
erDiagram
    RAWAN_2026_DESA_REF ||--o{ IG_DESA_SKOR : "logis id_desa"
    RAWAN_2026_DESA_REF ||--o{ IG_TITIK_DESA : "logis id_desa"
    RAWAN_2026_DESA_REF ||--o{ IG_KANAL_RAWAN : "logis id_desa"
    RAWAN_2026_DESA_REF ||--o{ IG_KANAL_TERBAKAR : "logis id_desa"
    RAWAN_2026_DESA_REF ||--o{ IG_DMPG_DESA : "logis id_desa"
    IG_TITIK ||--o{ IG_TITIK_DESA : "logis id_titik"
    IG_TITIK ||--o{ IG_TITIK_TERBAKAR : "logis id_titik"
    IG_DMPG ||--o{ IG_DMPG_DESA : "logis kdepum"
    IG_DMPG ||--o{ IG_DMPG_RAWAN : "logis kdepum"
    IG_DMPG ||--o{ IG_DMPG_TERBAKAR : "logis kdepum"

    IG_DESA_SKOR {
        int id_desa PK
        float luas_desa_ha
        int n_sekat
        int n_sumur
        float kanal_km
        float kepadatan_kanal
        float rawan_tinggi_ha
        float terbakar_ha
    }
    IG_TITIK {
        bigint id PK
        varchar jenis "sekat IRG atau sumur bor"
        varchar bangunan
        int tahun_bangun
    }
    IG_TITIK_DESA {
        bigint id_titik
        int id_desa
        int urutan "kelas rawan"
    }
    IG_TITIK_TERBAKAR {
        bigint id_titik
        int tahun
    }
    IG_KANAL_RAWAN {
        int id_desa
        varchar sumber
        varchar kelas
        int urutan
        float panjang_km
    }
    IG_KANAL_TERBAKAR {
        int id_desa
        varchar sumber
        int tahun
        float panjang_km
    }
    IG_DMPG {
        varchar kdepum PK
    }
    IG_DMPG_DESA {
        varchar kdepum
        int id_desa
        float luas_irisan_ha
    }
    IG_DMPG_RAWAN {
        varchar kdepum
        varchar kelas
        int urutan
        float luas_ha
    }
    IG_DMPG_TERBAKAR {
        varchar kdepum
        int tahun
        float luas_ha
    }
```

Sumber mentah (handover §6): `Sumur_Bor_20261206`, `IRG_2023_20261205`, `kanal_gabungan_dump_20261206`, `BATASWILAYAH_DESA_20260601`. Data TMAT: `air_gambut_station`, `air_gambut_konsesi` (+ `_history`), `KARHUTLA_TMAT_IZIN`, `KARHUTLA_TMAT_DESA` (lihat bagian 5). `kdepum` sebagai kunci DMPG disimpulkan dari kueri `KarhutlaRawanInfraGambut.cs`.

## 7. Tumpukan kayu OBIA

Dua tabel hasil uji, dimuat ulang harian (staging, swap atomik; cron 04:30 WIB, `muat-ulang.sh`). Berdiri sendiri: tanpa FK dan tanpa kunci logis ke tabel lain. Hubungan dengan PBPH hanya berupa atribut teks `dalam_pbph` (Ya/Tidak) yang dihitung saat muat, bukan relasi.

```mermaid
erDiagram
    KAYU_OBIA_UJI_KANDIDAT {
        varchar kelas
        varchar status_kejadian
        date tgl_terdeteksi
        float skor
        float luas_m2
        float panjang_m
        float lebar_m
        float dndvi
        varchar provinsi
        varchar kabupaten
        varchar fungsi_kawasan
        varchar dalam_pbph
        date acuan_mulai
        date acuan_selesai
        date kini_mulai
        date kini_selesai
        varchar jalan_id "sel analisis"
        geometry geom "SRID 4326"
    }
    KAYU_OBIA_UJI_BUKAAN {
        varchar kelas
        float skor
        float luas_m2
        float panjang_m
        float lebar_m
        varchar jalan_id
        date acuan_mulai
        date kini_selesai
        geometry geom "SRID 4326"
    }
    KAYU_OBIA_UJI_KANDIDAT }o--o{ KAYU_OBIA_UJI_BUKAAN : "[PERLU KONFIRMASI] jalan_id sama (sel analisis)"
```

Kandidat berstatus uji, belum diverifikasi (bukan angka resmi). Tabel `KAYU_OBIA_UJI_KANDIDAT_PRA_*` adalah salinan sementara hasil staging; sisakan dua (aturan handover 15 Des). Ringkasan KPI (`KayuObiaRingkasan.cs`) membaca langsung dari `KAYU_OBIA_UJI_KANDIDAT` (kolom `sel`, `skor`, `luas`, `dalam_pbph`).

## 8. Kamus tabel

### 8.1 Pengguna dan akses
| Tabel | Fungsi | Kolom kunci |
|---|---|---|
| `user` | akun pengguna (soft delete) | `id`, `username`, `mail`, `id_eselon1/2`, `id_jabatan`, `id_repository_profile/_signature` |
| `role` | peran | `id`, `name` |
| `user_role` | pengguna x peran | `id_user`, `id_role` |
| `menu` | pohon menu | `id`, `id_parent`, `code`, `navigation` |
| `role_menu` | peran x menu | `id_role`, `id_menu` |
| `permission`, `menu_permission`, `role_permission` | izin akses per menu/peran | `id`, `id_menu`, `id_role`, `id_permission` |
| `application`, `role_application` | aplikasi (modul) per peran | `id`, `id_role`, `id_application` |
| `access_decision_log` | log keputusan akses | `id`, `id_user`, `decision`, `path` |
| `notification`, `user_notification` | notifikasi pengguna | `id_user`, `is_open` |
| `eselon1`, `eselon2`, `jabatan` | referensi organisasi | `id`, `id_eselon1` |
| `repository` | metadata berkas unggahan | `id`, `code`, `module`, `file_name` |
| `audit_log`, `api_log`, `system_log` | log | `id`, `path`, `create_date` |

### 8.2 Alur kerja
| Tabel | Fungsi | Kolom kunci |
|---|---|---|
| `workflow_module` | modul alur | `id` |
| `workflow_definition` | definisi alur per modul | `id`, `id_workflow_module` |
| `workflow_step` | langkah | `id`, `id_workflow_definition` |
| `workflow_transition` | perpindahan antarlangkah | `id_workflow_step_from/_to`, `id_workflow_definition` |
| `workflow_transition_hooks` | aksi otomatis pada transisi | `id_workflow_transition` |
| `workflow_step_assignment` | penugasan langkah (eselon/jabatan) | `id_workflow_step`, `id_eselon1/2`, `id_jabatan` |
| `workflow_step_field` | kolom yang tampil per langkah | `id_workflow_step`, `id_workflow_field` |
| `workflow_field`, `workflow_field_validation`, `workflow_field_dynamic` | kolom isian, validasi, kolom dinamis | `id`, `id_workflow_module`, `id_workflow_field` |
| `workflow_references` | referensi pilihan isian | `id`, `label`, `value`, `value_parent` |
| `workflow_notification` | notifikasi langkah | `id_workflow_step` |
| `workflow_instance` | satu permohonan berjalan | `id`, `id_workflow_definition`, `record_id`, `current_id_workflow_transition`, `assignment_user_id` |
| `workflow_instance_step` | riwayat langkah per instans | `id_workflow_instance`, `id_workflow_step`, `assigned_to` |
| `workflow_instance_field_value`, `_draft` | isian terkirim dan draf | `id_workflow_instance_step`, `id_workflow_field`, `id_layer_service`, `id_repository` |
| `workflow_instance_field_signature` | tanda tangan | `id_workflow_instance_step`, `id_signer` |

### 8.3 PBPH, perizinan, layanan peta
| Tabel | Fungsi | Kolom kunci |
|---|---|---|
| `layer_service`, `layer_service_detail` | berkas peta terunggah dan geometrinya | `id`, `id_repository`, `id_layer_service` |
| `permohonan_pbph` | permohonan PBPH (hasil OSS) | `id`, `id_layer_service`, `nib`, `kode_pbph`, `status_rule_relation` |
| `phl`, `phl_persetujuan`, `phl_definitif`, `phl_pembatalan` | PHL tahapan usulan hingga definitif | `id`, `id_layer_service`, `id_phl_persetujuan`, `id_sumber` |
| `ppkh`, `pppkh`, `pppkh_persetujuan` | PPKH dan persetujuan | `id_layer_service`, `id_reference` |
| `khdtk`, `khkp`, `kth`, `ha`, `hd`, `hkm`, `htr`, `nte`, `papa`, `rehab_das`, `kerja_sama`, `kemitraan_konservasi` | data modul perhutanan sosial/KSDAE (satu tabel per modul) | `id`, `id_layer_service` |
| `pbpswa`, `pbpswa_provinsi`, `pbpswa_data`, `pbpswa_data_terbit` | izin usaha wisata alam | `id`, `id_kawasan_konservasi`, `id_pbpswa` |
| `kawasan_konservasi`, `kawasan_konservasi_kabkot` | referensi kawasan konservasi | `id`, `register_kawasan` |
| `kups`, `kups_potensi`, `kups_produk` | kelompok usaha PS | `id`, `id_kups` |
| `gakum_marker`, `gakum_marker_perizinan`, `gakum_geom`, `gakum_sync_log` | penanda hotspot dan irisan izin | `id`, `id_gakum_marker`, `geom_id` |
| `landsat*`, `sentinel_summary*` | produk pemantauan citra dan ringkasannya | `id_landsat`, `id_landsat_summary`, `id_sentinel_summary` |
| `ps_permohonan`, `ps_wilayah`, `kemitraan_kehutanan_permohonan`, `permohonan_manual`, `permohonan_pptpkh` | permohonan lain | (tanpa FK) |
| `igt_*`, `pbph_ar_50k_*`, `perizinan_*`, `kwshutan_*`, dst. | peta referensi izin dan kawasan untuk analisis spasial | `geom` |

### 8.4 Karhutla dan kerawanan
| Tabel | Fungsi | Kolom kunci |
|---|---|---|
| `AREAL_KARHUTLA_AR_250K_GABUNGAN` | potongan areal terbakar 2015-2026, basis Gakkum dan Terbakar=Ya | `id`, `tahun`, `id_desa`, `fungsi_kawasan`, `pengelola`, `gambut`, `luas_ha` |
| `..._GABUNGAN_PERIZINAN` | izin per potongan | `id_gabungan`, `jenis_perizinan`, `id_izin`, `luas_ha` |
| `..._GABUNGAN_RAWAN` | kelas rawan per potongan | `id_gabungan`, `kelas`, `luas_ha` |
| `..._GABUNGAN_FEG` | FEG per potongan | `id_gabungan`, `luas_ha` |
| `..._GABUNGAN_KANAL`, `_TITIK`, `_TITIK_IZIN` | kanal, sumur/sekat/stasiun per potongan (dan per izin) | `id_gabungan`, `id_titik`, `sumber_izin`, `id_izin`, `tahun` |
| `..._GABUNGAN_REF`, `_UNIK`, `_PL2025` | referensi poligon; sel kisi 100 m luas unik; irisan PL2025 | `id_gabungan` |
| `RAWAN_KARHUTLA_2026_DESA_REF` | referensi desa | `id_desa`, `kode_desa`, `luas_desa_ha` |
| `RAWAN_KARHUTLA_2026_RINGKAS`, `_DESA` | ringkasan kerawanan per desa x dimensi | `id_desa`, `dimensi`, `kategori`, `kelas`, `luas_ha` |
| `RAWAN_KARHUTLA_2026_IRISAN` | desa x kelas x fungsi x gambut x pengelola | `id_desa`, `kelas` |
| `..._IZIN_IRISAN`, `_KAWASAN_IRISAN`, `_GAMBUT_IRISAN`, `_FEG_IRISAN`, `_KPH_IRISAN` | irisan per atribut x desa x kelas | `id_desa`, `kelas` |
| `..._REF_IZIN`, `_DESA_IZIN`, `_DESA_DI_IZIN` | daftar izin; luas izin per desa; union izin per desa | `sumber_izin`, `id_izin`, `id_desa` |
| `..._UNIT_INFRA`, `_DESA_KANAL` | infra per unit; kanal per desa | `id_desa` |
| `KARHUTLA_TMAT_IZIN`, `KARHUTLA_TMAT_DESA` | TMAT per izin dan desa | `id_izin`, `id_desa` |
| `air_gambut_station`, `air_gambut_konsesi`, `air_gambut_konsesi_history` | stasiun TMAT dan titik konsesi (histori) | `station_id`, `kode_titik` |
| `IDN_RAWAN_KARHUTLA_AR_250K_2026`, `KARHUTLA_REF_KAWASAN_HUTAN` | peta rawan sumber; referensi kawasan hutan | `geom` |

### 8.5 Infrastruktur gambut
| Tabel | Fungsi | Kolom kunci |
|---|---|---|
| `INFRA_GAMBUT_DESA_SKOR` | skor prioritas 72.612 desa | `id_desa`, `n_sekat`, `n_sumur`, `kanal_km`, `rawan_tinggi_ha`, `terbakar_ha` |
| `INFRA_GAMBUT_TITIK`, `_TITIK_DESA`, `_TITIK_TERBAKAR` | sekat/sumur, kelas rawan per desa, kejadian terbakar | `id`, `id_titik`, `id_desa`, `jenis`, `tahun_bangun` |
| `INFRA_GAMBUT_KANAL_RAWAN`, `_KANAL_TERBAKAR` | panjang kanal per kelas rawan; kanal terbakar | `id_desa`, `sumber`, `kelas`, `panjang_km`, `tahun` |
| `INFRA_GAMBUT_DMPG`, `_DMPG_DESA`, `_DMPG_RAWAN`, `_DMPG_TERBAKAR` | unit DMPG dan irisannya | `kdepum`, `id_desa`, `kelas`, `luas_ha` |

### 8.6 Tumpukan kayu OBIA
| Tabel | Fungsi | Kolom kunci |
|---|---|---|
| `KAYU_OBIA_UJI_KANDIDAT` | kandidat tumpukan kayu hasil OBIA Sentinel-2 (uji), 17 atribut info | `kelas`, `status_kejadian`, `tgl_terdeteksi`, `skor`, `luas_m2`, `dalam_pbph`, `jalan_id`, `geom` |
| `KAYU_OBIA_UJI_BUKAAN` | bukaan baru S2 (uji) | `kelas`, `skor`, `luas_m2`, `jalan_id`, `geom` |
| `KAYU_OBIA_UJI_KANDIDAT_PRA_*` | salinan pra-swap (sisakan 2) | sama dengan kandidat |

## 9. Daftar butir [PERLU KONFIRMASI]

1. `role.id`: `VARCHAR(50)` di `Database.sql` lawan `uuid` di EF/migrasi.
2. `user_notification` vs `notification`: dua tabel notifikasi; mana yang aktif, dan FK `id_user` di `user_notification`.
3. Nama kolom persis `assigned_to` / `assignment_user_id` di `workflow_instance(_step)` (diambil dari navigasi EF).
4. `workflow_instance.record_id`: tabel tujuan per modul (polimorfik, tanpa FK).
5. `phl.id_phl_persetujuan` dan `phl_definitif.id_phl_persetujuan` menunjuk ke `phl_persetujuan.id` (kolom ada, FK tidak terlihat di EF).
6. `AREAL_KARHUTLA_..._GABUNGAN_PL2025` berkunci `id_gabungan`.
7. Kunci `id_desa` pada `_KAWASAN_IRISAN`, `_GAMBUT_IRISAN`, `_FEG_IRISAN`, `_KPH_IRISAN`, `_UNIT_INFRA`, `_DESA_KANAL`, `KARHUTLA_TMAT_DESA` (nama tabel dan handover mendukung, JOIN tidak terlihat di kode yang dibaca).
8. `RAWAN_KARHUTLA_2026_DESA_IZIN` dan `KARHUTLA_TMAT_IZIN` memakai pasangan `sumber_izin` + `id_izin` ke `REF_IZIN`.
9. `air_gambut_konsesi.station_id` ke `air_gambut_station`.
10. Kunci `kdepum` pada tabel `INFRA_GAMBUT_DMPG*` (dari kueri; DDL pembuat tabel tidak ada di repo BE).
11. `KAYU_OBIA_UJI_BUKAAN` dan `_KANDIDAT` berbagi `jalan_id` (sel analisis) sebagai relasi.
12. Tautan `ps_permohonan`, `kemitraan_kehutanan_permohonan`, `permohonan_manual`, `permohonan_pptpkh` ke `workflow_instance`.
13. Skema hidup `dkss_dev` belum diperiksa (tanpa akses DB); tabel analitik dibuat oleh skrip muat di luar repo BE, sehingga tipe dan kolom di bagian 5 sampai 7 berasal dari kode kueri dan handover.
