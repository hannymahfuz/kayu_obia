# UML Class Diagram dan Sequence Diagram - BE JAGA RIMBA DSS

Sumber: `klhk-dkss-be-wt-baca` (.NET 10, MediatR). Dibuat 15 Des 2026 dari pembacaan kode saja (tanpa build, tes, DB, atau jaringan). Konteks: handover 7 Des 2026 bagian 2.
Tanda **[PERLU KONFIRMASI]** = tidak terverifikasi langsung di kode yang dibaca.

Jalur singkat setiap permintaan: `Controller (BaseController<T>)` -> `IMediator.Send(Request)` -> `IRequestHandler` (di `JAGA.RIMBA.Core`) -> `ApplicationDBContext` / `IUnitOfWork<ApplicationDBContext>` (`JAGA.RIMBA.Data`) atau layanan `Infrastructure/*`.

---

## 1. Class Diagram

### 1.1 Arsitektur berlapis

```mermaid
classDiagram
    direction LR
    class BaseController~T~ {
        <<abstract>>
        #IMediator _mediator
        #IMapper _mapper
        #Token : TokenObject
        #Wrapper(val) IActionResult
    }
    class AuthorizeFilter {
        <<global IAsyncAuthorizationFilter>>
        +OnAuthorizationAsync(context)
    }
    class IAccessControlService {
        <<interface>>
        +GetSettingsAsync(ct)
        +GetPermissionsAsync(roleIds, ct)
        +GetApplicationsAsync(roleIds, ct)
        +LogAsync(entry, ct)
    }
    class AccessDecisionEngine {
        <<static>>
        +Decide(req, principal, settings)
        +DecideLogin(apps, app, username, settings)
    }
    class IMediator {
        <<MediatR>>
        +Send(request)
    }
    class IRequestHandler~TReq,TRes~ {
        <<interface>>
        +Handle(request, ct)
    }
    class ApplicationDBContext
    class IUnitOfWork~TDbContext~ {
        <<interface>>
        +Entity~T~()
        +Commit()
        +UpdateSave(entity)
    }
    class IAkpsService {
        <<interface>>
        +PostFeedback(request)
    }
    class IGakumService {
        <<interface>>
        +GetSebaran(request)
        +GetSummary(request)
        +GetMarker(request)
    }
    class IKsdaeService {
        <<interface>>
        +GetToken()
        +GetListKawasanKonservasi()
    }
    BaseController~T~ --> IMediator : Send(Request)
    AuthorizeFilter ..> IAccessControlService
    AuthorizeFilter ..> AccessDecisionEngine
    IMediator ..> IRequestHandler : dispatch
    IRequestHandler --> ApplicationDBContext : EF / Npgsql
    IRequestHandler --> IUnitOfWork~TDbContext~
    IUnitOfWork~TDbContext~ ..> ApplicationDBContext
    IRequestHandler --> IAkpsService
    IRequestHandler --> IGakumService
    IRequestHandler --> IKsdaeService
```

Catatan: `DbContext` lain di `JAGA.RIMBA.Data`: `DssDbContext`, `KlhkDbContext`, `SigapDbContext`, `SigapAppContext`, `SigapTrialDbContext`, `SimontanaDbContext` (peran tiap konteks **[PERLU KONFIRMASI]**). Proyek Infrastructure: AIRGAMBUT, AKPS, AMDAL, GAKUM, GOKUPS, ITJEN, KSDAE, LANDSAT, NAS, PHL, SIMONTANA, SIMPASDOK, SINERGY, SIPDASRH (tiap proyek punya `Interface/I*Service` dan `Service/*Service`, didaftarkan lewat `DependencyInjection`, mis. `RegisterAkps`).

### 1.2 Modul Identity / Hak akses (ACCESS_CONTROL)

```mermaid
classDiagram
    class UserController {
        +Login(LoginRequest) AllowAnonymous
        +Logoff() AuthenticatedOnly
        +Create(CreateUserRequest) AlwaysEnforce
    }
    class LoginRequest {
        +Username
        +Password
        +App
    }
    class LoginUserHandler {
        <<internal>>
        +Handle(LoginRequest, ct) ObjectResponse~TokenObject~
    }
    class GenerateTokenRequest
    class LoginGate {
        <<static>>
        +Message(app)
    }
    class AccessControlService {
        +CacheKey(kind, roleIds, version)
        +Invalidate()
    }
    class AccessSettings {
        +Mode : AccessMode
    }
    class AccessApp {
        <<static>>
        +Normalize(app)
    }
    class TokenBlackListMiddleware {
        +AddToBlacklist(token)
        +IsTokenBlacklisted(token)
    }
    class AuditContext {
        +Login(action, id, username, fullname, app, msg)
    }
    UserController --> LoginRequest
    LoginRequest ..> LoginUserHandler : MediatR
    LoginUserHandler --> IAccessControlService
    LoginUserHandler --> AccessDecisionEngine : DecideLogin
    LoginUserHandler ..> GenerateTokenRequest : Send
    LoginUserHandler --> AuditContext
    LoginUserHandler ..> LoginGate
    IAccessControlService <|.. AccessControlService
    AccessControlService --> AccessSettings
    UserController --> TokenBlackListMiddleware : logoff
```

Mode `AccessMode`: OFF, AUDIT, ENFORCE (dari komentar `AuthorizeFilter`). Atribut endpoint: `RequirePermission`, `AllowApp`, `AuthenticatedOnly`, `AlwaysEnforce` (di `JAGA.RIMBA.Shared/Attributes/AccessAttributes.cs`).

### 1.3 Modul Gakum / Kerawanan Karhutla

```mermaid
classDiagram
    class KarhutlaRawanNasionalController {
        +DaftarWilayah(level, provinsi, kabkot, ...)
        +DesaIzin(idDesa, ...)
    }
    class GetKarhutlaRawanNasionalDaftarWilayahRequest {
        +Level
        +Provinsi
        +Kabkot
        +Kecamatan
        +Urut
        +Start
        +Length
        +Csv
        +Saring : RawanSaring
    }
    class GetKarhutlaRawanNasionalDaftarWilayahHandler {
        +BatasDetik = 40
        +Handle(r, ct) ObjectResponse~RawanDaftarWilayahDto~
    }
    class RawanDaftarWilayah {
        <<static>>
        +Validasi(...)
        +KunciCache(r, s)
        +Basis(level, prov, kab, kec, s)
    }
    class RawanSaring {
        +Dari(...)
        +DenganFeg()
        +DenganTerbakar()
        +Validasi()
    }
    class RawanVersiData {
        <<static>>
        +AmbilAsync(db, cache, ct)
        +Akhiran(s, versi)
    }
    class RawanPotongan {
        <<static>>
        +SqlInfraWilayah()
    }
    class RawanDaftarWilayahDto {
        +Total
        +TotalSemua
        +Ketepatan
        +Baris : List~RawanDaftarWilayahBaris~
    }
    class KarhutlaGakkumTile {
        <<static>>
        +OpenAsync(db, ct)
    }
    class IMemoryCache
    KarhutlaRawanNasionalController --> GetKarhutlaRawanNasionalDaftarWilayahRequest
    GetKarhutlaRawanNasionalDaftarWilayahRequest ..> GetKarhutlaRawanNasionalDaftarWilayahHandler
    GetKarhutlaRawanNasionalDaftarWilayahRequest --> RawanSaring
    GetKarhutlaRawanNasionalDaftarWilayahHandler --> RawanDaftarWilayah
    GetKarhutlaRawanNasionalDaftarWilayahHandler --> RawanVersiData
    GetKarhutlaRawanNasionalDaftarWilayahHandler --> RawanPotongan
    GetKarhutlaRawanNasionalDaftarWilayahHandler --> KarhutlaGakkumTile
    GetKarhutlaRawanNasionalDaftarWilayahHandler --> IMemoryCache
    GetKarhutlaRawanNasionalDaftarWilayahHandler --> ApplicationDBContext
    GetKarhutlaRawanNasionalDaftarWilayahHandler ..> RawanDaftarWilayahDto
```

File lain dalam modul (folder `JAGA.RIMBA.Core/General/Gakum/Query/`): `KarhutlaRawanPotongan.cs`, `KarhutlaRawanIrisan.cs`, `KarhutlaRawanOverlayRelasi.cs`, `KarhutlaRawanUjiAsap.cs`, `KarhutlaGakkumHandlers.cs`, dan handler `GetGakum*Handler`. Cabang data Gakkum eksternal memakai `IGakumService`.

### 1.4 Modul Workflow persetujuan

```mermaid
classDiagram
    class WorkflowController {
        +Task(GetWorkflowTaskInternalRequest)
        +Add(WorkflowFieldValueRequest) task_value_validation
        +Process(ProcessWorkflowTaskInternalRequest) task_process
        +TaskHistory(module, recordId)
    }
    class ProcessWorkflowTaskRequest {
        +Inputer
        +IdUser
        +IdWorkflowInstance
        +IsDraft
        +Status : WorkflowTransitionType
        +FieldValues
        +Signature
    }
    class ProcessWorkflowTaskHandler {
        <<internal>>
        +Handle(request, ct) StatusResponse
        -LoadQcFactsAsync(instanceId)
        -SiapkanReferensiRnrAsync(instance, fieldValues)
        -UpdateEntityStatus(...)
        -TriggerWorkflowHook(...)
    }
    class ValidateAddWorkflowFieldValueRequest
    class AddWorkflowQrSignatureRequest
    class TriggerWorkflowNotificationRequest {
        +IdWorkflowTransition
        +IdUser
        +RecordId
    }
    class WorkflowTransitionType {
        <<enumeration>>
        SUBMIT
        PARAF
        KEMBALIKAN
        DITERBITKAN
        SIMPAN
        TOLAK
    }
    class WorkflowInstance
    class WorkflowTransition
    class WorkflowStep
    class WorkflowStepField
    class WorkflowInstanceFieldValue
    WorkflowController --> ProcessWorkflowTaskRequest
    ProcessWorkflowTaskRequest ..> ProcessWorkflowTaskHandler
    ProcessWorkflowTaskRequest --> WorkflowTransitionType
    ProcessWorkflowTaskHandler --> IUnitOfWork~TDbContext~
    ProcessWorkflowTaskHandler ..> ValidateAddWorkflowFieldValueRequest : Send
    ProcessWorkflowTaskHandler ..> AddWorkflowQrSignatureRequest : Send
    ProcessWorkflowTaskHandler ..> TriggerWorkflowNotificationRequest : Send
    ProcessWorkflowTaskHandler --> IAkpsService : PostFeedback
    ProcessWorkflowTaskHandler --> WorkflowInstance
    WorkflowInstance --> WorkflowTransition : CurrentIdWorkflowTransition
    WorkflowTransition --> WorkflowStep : StepFrom / StepTo
    WorkflowStep --> WorkflowStepField
    WorkflowInstance --> WorkflowInstanceFieldValue
```

Pembantu aturan di `JAGA.RIMBA.Core/Helper`: `WorkflowFlowRules` (`IsAlurBaru`, `IsTerminalAction`, `KeepAssignment`), `WorkflowQcRules`, `RnrFieldReferences`. Skrip DDL/DML workflow ada di `Workflow/*.sql`. Modul turunan: `PhlPersetujuan`, `PppkhPersetujuan` (controller ada; isi tidak dibaca, **[PERLU KONFIRMASI]**).

### 1.5 Modul upload SHP (Permohonan) dan KayuObiaUji

```mermaid
classDiagram
    class PermohonanPbphController {
        +ParseShp(ParsePermohonanShpRequest) parse-shp
        +UploadMultiple(UploadMultiplePermohonanShpRequest) upload-multiple
    }
    class ParsePermohonanShpHandler
    class UploadMultiplePermohonanShpHandler {
        -TambahAsync(request, values, shp)
    }
    class PermohonanShpSource {
        <<internal static>>
        +ReadAsync(shp, geomHelper, context)
    }
    class ShpUpload {
        <<static>>
        +Read(shp, tempRoot)
        +SingleFeatureZip(content, index, tempRoot, nama)
    }
    class GeomHelper {
        +GetSrid(prjBase64)
    }
    class ShpAttributeMapping {
        <<static>>
        +Map(module, attributes)
        +KunciWajib(module)
        +Dikecualikan(module, values)
    }
    class PermohonanShpImport {
        <<static>>
        +RunAsync(module, content, items, add, tempRoot)
        +Bind(target, values)
    }
    class AddPermohonanPbphRequest
    PermohonanPbphController --> ParsePermohonanShpHandler
    PermohonanPbphController --> UploadMultiplePermohonanShpHandler
    ParsePermohonanShpHandler --> PermohonanShpSource
    UploadMultiplePermohonanShpHandler --> PermohonanShpSource
    UploadMultiplePermohonanShpHandler --> PermohonanShpImport
    PermohonanShpSource --> ShpUpload
    PermohonanShpSource --> GeomHelper
    ParsePermohonanShpHandler --> ShpAttributeMapping
    PermohonanShpImport --> ShpAttributeMapping
    UploadMultiplePermohonanShpHandler ..> AddPermohonanPbphRequest : Send (scope DI baru)
```

```mermaid
classDiagram
    class KayuObiaUjiController {
        <<RequirePermission GAKUM, BERANDA_GAKUM, EWS>>
        +Tile(kode, z, x, y)
        +Ringkasan()
        +Citra(periode, z, x, y)
        +Info(kode, lon, lat, z, px, max)
    }
    class GetKayuObiaUjiTileHandler
    class GetKayuObiaRingkasanHandler
    class GetKayuObiaUjiInfoHandler
    class GetKayuObiaCitraRequest {
        +Periode
        +Z
        +X
        +Y
    }
    class GetKayuObiaCitraHandler {
        +Handle(r, ct) ObjectResponse~byte[]~
    }
    class KayuObiaCitra {
        <<static>>
        +Periode = 2025, 2026
        +ZoomMin = 6
        +ZoomMaks = 15
        +Alamat (env KAYU_OBIA_CITRA_URL)
        +Http : HttpClient 30 dtk
        +Cache : MemoryCache 64 MB
        +Validasi(periode, z, x, y)
        +Url(periode, z, x, y)
    }
    class KayuObiaUji {
        <<static>>
        +Semua : kandidat, bukaan
        +Cari(kode)
        +ZoomMin = 10
    }
    class ServerCitraKayuObia {
        <<eksternal citra.py>>
    }
    KayuObiaUjiController --> GetKayuObiaUjiTileHandler
    KayuObiaUjiController --> GetKayuObiaRingkasanHandler
    KayuObiaUjiController --> GetKayuObiaUjiInfoHandler
    KayuObiaUjiController --> GetKayuObiaCitraRequest
    GetKayuObiaCitraRequest ..> GetKayuObiaCitraHandler
    GetKayuObiaCitraHandler --> KayuObiaCitra
    KayuObiaCitra ..> ServerCitraKayuObia : HTTP GET /citra/periode/z/x/y.png
    GetKayuObiaUjiTileHandler --> KayuObiaUji
    GetKayuObiaUjiTileHandler --> ApplicationDBContext
```

---

## 2. Sequence Diagram

### 2.1 Login dan pemeriksaan ACCESS_CONTROL

Kode: `UserController.Login`, `LoginUserHandler.Handle`, `AuthorizeFilter.OnAuthorizationAsync`. Rute: `POST api-jagarimba-dev/v{versi}/User/login` (segmen `[controller]`; nama persis segmen **[PERLU KONFIRMASI]**).

```mermaid
sequenceDiagram
    autonumber
    actor FE as Klien (FE)
    participant C as UserController
    participant M as IMediator
    participant H as LoginUserHandler
    participant DB as ApplicationDBContext
    participant A as IAccessControlService
    participant G as GenerateTokenRequest handler
    FE->>C: POST login {Username, Password, App}
    Note over C: AllowAnonymous, AuthorizeFilter dilewati
    C->>M: Send(LoginRequest)
    M->>H: Handle
    H->>DB: cari User + UserRole + Role + RoleMenu
    alt user tidak ada
        H-->>FE: NotFound (audit LOGIN_USER_NOT_FOUND)
    else akun terkunci
        H-->>FE: Forbidden (LOGIN_LOCKED)
    else password salah
        H->>DB: AccessFailedCount++ (kunci bila > MaximumLoginRetry)
        H-->>FE: Forbidden
    else password benar
        H->>A: GetSettingsAsync
        alt Mode bukan OFF
            H->>A: GetApplicationsAsync(roleIds)
            H->>H: AccessDecisionEngine.DecideLogin
            opt diblokir
                H->>A: LogAsync
                H-->>FE: Forbidden (LoginGate.Message)
            end
        end
        H->>M: Send(GenerateTokenRequest)
        M->>G: Handle
        G-->>H: TokenObject (JWT + RefreshToken)
        H->>DB: UpdateSave(user.Token)
        H-->>FE: 200 TokenObject (audit LOGIN_SUCCESS)
    end
    Note over FE,A: Permintaan berikutnya (Bearer token)
    FE->>C: endpoint terproteksi
    participant F as AuthorizeFilter
    C->>F: OnAuthorizationAsync
    F->>F: token blacklist? -> 401; claim Role kosong -> 401
    F->>A: GetSettingsAsync
    F->>A: GetPermissionsAsync / GetApplicationsAsync(roleIds)
    F->>F: AccessDecisionEngine.Decide(requirement, principal, settings)
    alt konfigurasi belum termuat
        F-->>FE: 503 Retry-After 5
    else diblokir
        F->>A: LogAsync
        F-->>FE: 403
    else izin
        F-->>C: lanjut ke action
    end
```

### 2.2 Daftar wilayah Kerawanan (dengan cache)

Kode: `KarhutlaRawanNasionalController.DaftarWilayah` (`GET .../daftar-wilayah`), `GetKarhutlaRawanNasionalDaftarWilayahHandler`.

```mermaid
sequenceDiagram
    autonumber
    actor FE as Klien (FE)
    participant C as KarhutlaRawanNasionalController
    participant H as GetKarhutlaRawanNasionalDaftarWilayahHandler
    participant V as RawanVersiData
    participant K as IMemoryCache
    participant DB as PostgreSQL (Npgsql)
    FE->>C: GET daftar-wilayah?level&fRawan&fTerbakar&start&length&urut
    C->>H: Send(GetKarhutlaRawanNasionalDaftarWilayahRequest)
    H->>H: RawanDaftarWilayah.Validasi + Saring.Validasi
    alt tidak sah
        H-->>FE: 400 BadRequest
    else sah
        H->>V: AmbilAsync (cache rawan-nasional:versi-data-terbakar, 1 menit)
        V->>DB: SQL versi tabel (hanya bila cache kosong)
        H->>H: kunci = KunciCache + Akhiran(":v"+versi)
        H->>K: TryGetValue(kunci)
        alt cache hit
            K-->>H: RawanDaftarWilayahDto
        else cache miss
            H->>DB: KarhutlaGakkumTile.OpenAsync, RawanRasioTerbakar.MuatAsync
            H->>DB: SqlTotalSemua, kueri halaman (CommandTimeout 40 dtk)
            opt urut infra (gambut/tmat/sumur/sekat/kanal)
                H->>DB: SqlSemuaKunci lalu metrik per kunci
                Note over H: lebih dari 6000 baris -> 400
            end
            H->>K: Set(kunci, dto, 30 menit) bila bukan CSV
        end
        alt timeout (Kedaluwarsa)
            H-->>FE: galat jelas (bukan 500 lambat)
        else
            H-->>C: ObjectResponse OK
            C-->>FE: JSON (format=csv: berkas CSV UTF-8)
        end
    end
```

Format galat timeout persisnya tidak dibaca (**[PERLU KONFIRMASI]**).

### 2.3 Upload SHP dan validasi (Permohonan PBPH)

Kode: `PermohonanPbphController.ParseShp` dan `UploadMultiple`; modul lain dengan pola sama: Ha, Khdtk, Khkp.

```mermaid
sequenceDiagram
    autonumber
    actor FE as Klien (FE)
    participant C as PermohonanPbphController
    participant P as ParsePermohonanShpHandler
    participant U as UploadMultiplePermohonanShpHandler
    participant S as PermohonanShpSource
    participant Z as ShpUpload
    participant GH as GeomHelper
    participant DB as ApplicationDBContext
    participant I as PermohonanShpImport
    participant M as IMediator (scope baru)
    FE->>C: POST parse-shp {Shp: zip base64, maks 30 MB}
    C->>P: Send(ParsePermohonanShpRequest, Module=PERMOHONAN_PBPH)
    P->>S: ReadAsync
    S->>Z: Read(shp, temp)
    Z-->>S: ShpContent (atau ShpUploadException -> 400)
    S->>GH: GetSrid(PrjBase64)
    GH-->>S: SRID (gagal layanan -> galat; SRID <= 0 -> 400)
    S->>DB: cek SRID di spatial_ref_sys
    P->>P: ShpAttributeMapping.Map, peringatan (Polygon/MultiPolygon, Nama wajib, Dikecualikan)
    P-->>FE: preview fitur + GeometriValid + Peringatan
    FE->>C: POST upload-multiple {Shp, Items (koreksi preview)}
    C->>U: Send(UploadMultiplePermohonanShpRequest, Inputer)
    U->>S: ReadAsync (validasi ulang)
    U->>I: RunAsync(module, content, items, add)
    loop tiap fitur
        I->>I: validasi geometri, nama, pengecualian
        I->>Z: SingleFeatureZip
        I->>M: AddPermohonanPbphRequest (scope DI baru, MultipleUpload=true)
        M-->>I: StatusResponse (gagal satu, lanjut berikutnya)
    end
    U-->>FE: {Total, Berhasil, Gagal, Hasil[]}
```

Analisis SHP asinkron lain (`AnalisisUploadManager`/`AnalisisUploadWorker` di modul LayerService, didaftarkan di `Startup.cs`) tidak dibaca rinci (**[PERLU KONFIRMASI]**).

### 2.4 Persetujuan workflow

Kode: `WorkflowController` (`task_value_validation`, `task_process`), `ProcessWorkflowTaskHandler`.

```mermaid
sequenceDiagram
    autonumber
    actor FE as Petugas (FE)
    participant C as WorkflowController
    participant M as IMediator
    participant V as ValidateValidateAddWorkflowFieldValueHandler
    participant H as ProcessWorkflowTaskHandler
    participant DB as IUnitOfWork ApplicationDBContext
    participant Q as AddWorkflowQrSignature handler
    participant N as TriggerWorkflowNotificationHandler
    participant AK as IAkpsService
    FE->>C: POST task_value_validation (pratinjau isian)
    C->>M: Send(ValidateAddWorkflowFieldValueRequest)
    M->>V: Handle
    V-->>FE: {Valid, IsOverlap, Layer, Color}
    FE->>C: POST task_process {IdWorkflowInstance, Status, FieldValues}
    C->>M: Send(ProcessWorkflowTaskRequest, Inputer, IdUser)
    M->>H: Handle
    H->>DB: muat WorkflowInstance + transisi, step, field, penugasan
    alt tidak ada / terkunci / sudah terminal
        H-->>FE: 404 / 400
    else IsDraft
        H->>DB: simpan nilai draf, Commit
    else proses
        H->>M: Send(AddWorkflowFieldValueRequest) per isian (validasi)
        opt alur baru + aksi Drafter + step awal
            H->>H: LoadQcFactsAsync + WorkflowQcRules (syarat kirim)
        end
        H->>DB: cari WorkflowTransition (TransitionType = Status)
        H->>DB: set Status, CurrentIdWorkflowTransition, penugasan otomatis
        H->>DB: catat riwayat step, Commit
        opt Signature (tanda tangan QR)
            H->>M: Send(AddWorkflowQrSignatureRequest)
        end
        H->>M: Send(TriggerWorkflowNotificationRequest)
        M->>N: Handle
        H->>H: UpdateEntityStatus + TriggerWorkflowHook
        opt umpan balik AKPS
            H->>AK: PostFeedback(RequestFeedbackAkps)
        end
        H-->>FE: 200 OK
    end
```

Bagian `PostFeedback` dipicu pada kondisi modul tertentu yang tidak dirinci di sini (**[PERLU KONFIRMASI]**).

### 2.5 Citra Tumpukan Kayu (BE meneruskan ke server citra)

Kode: `KayuObiaUjiController.Citra` (`GET .../KayuObiaUji/citra/{periode}/{z}/{x}/{y}`), `GetKayuObiaCitraHandler`, `KayuObiaCitra`.

```mermaid
sequenceDiagram
    autonumber
    actor FE as Peta Early Warning (FE)
    participant F as AuthorizeFilter
    participant C as KayuObiaUjiController
    participant H as GetKayuObiaCitraHandler
    participant KC as KayuObiaCitra.Cache (MemoryCache 64 MB)
    participant SV as Server citra kayu_obia (citra.py)
    FE->>F: GET citra/2026/12/3300/2100.png (Bearer)
    F->>F: permission GAKUM / BERANDA_GAKUM / EWS
    F-->>FE: 401 / 403 bila tidak berhak
    F->>C: lanjut
    Note over C: LimitRequests 300 per detik
    C->>H: Send(GetKayuObiaCitraRequest)
    H->>H: KayuObiaCitra.Validasi (periode 2025/2026, zoom 6-15, petak dalam jangkauan)
    alt tidak sah
        H-->>FE: 400
    else sah
        H->>KC: TryGetValue("periode/z/x/y")
        alt hit
            KC-->>H: PNG
        else miss
            H->>SV: HTTP GET {KAYU_OBIA_CITRA_URL}/citra/periode/z/x/y.png (timeout 30 dtk)
            alt 204
                SV-->>H: kosong (tidak ada citra)
            else 2xx
                SV-->>H: PNG
            else non-2xx / tak terjangkau
                H-->>FE: 502 (server citra)
            end
            H->>KC: Set (2025: 12 jam, 2026: 1 jam)
        end
        H-->>C: byte[]
        alt kosong
            C-->>FE: 204 No Content
        else
            C-->>FE: 200 image/png, Cache-Control private max-age=3600
        end
    end
```

Alamat bawaan server citra tertulis di kode (`KayuObiaCitra.AlamatBawaan`, jaringan internal); nilai produksi lewat env `KAYU_OBIA_CITRA_URL`. Pernyataan bahwa server citra memakai GPU **tidak terlihat di kode BE**: BE hanya meneruskan HTTP (**[PERLU KONFIRMASI]**, lihat `kayu_obia/citra.py`).

---

## 3. Butir [PERLU KONFIRMASI]

1. Peran tiap DbContext selain `ApplicationDBContext` (Dss, Klhk, Sigap, SigapApp, SigapTrial, Simontana).
2. Segmen rute persis `[controller]` untuk `UserController` (kelas ber-namespace `JAGA.RIMBA.API.Controllers`, bukan `.V1.General`).
3. Isi `PhlPersetujuan` / `PppkhPersetujuan` dan `AnalisisUploadManager`/`AnalisisUploadWorker` (tidak dibaca).
4. Bentuk respons galat timeout pada daftar-wilayah.
5. Kondisi pemicu `IAkpsService.PostFeedback` pada workflow.
6. Server citra memakai GPU (tidak terlihat di BE; di luar cakupan kode BE).
7. Nama tepat handler `GenerateTokenRequest` dan `AddWorkflowQrSignature` (nama file ada: `GenerateTokenHandler.cs`, `AddWorkflowQrSignatureHandler.cs`; nama kelas tidak dibuka).
