# Usulan percepatan pelatihan ConvLSTM 1 km (forecast_fire)

Tanggal: 11 Desember 2026. Untuk: tim forecast_fire. Dasar: run uji `gerbang-1km-gpu-20261210` di server GPU (NVIDIA L40S 46 GB, 32 core, RAM 121 GB), kode cabang `grid-1km` (95b3f32). Ini salinan uji; tidak ada yang diubah di repo atau di jagarimba.

## Ringkasan

GPU hampir tidak bekerja selama pelatihan. Waktu habis di penyiapan batch di CPU, satu thread. Perkiraan `sp2c ukur` (2,0 hari di GPU) terlalu optimistis karena `ukur` tidak mengukur penyiapan data. Percepatan terbesar ada di jalur data, bukan di perangkat keras.

## Bukti

| Ukuran | Nilai | Sumber |
|---|---|---|
| `ukur` CPU jagarimba, per jangkar latih | 102,1 s (perkiraan latih 399,8 hari) | `data_1km/sp2/ukur/20261125-191258.json` |
| `ukur` GPU, per jangkar latih (dengan `cuda.synchronize`) | 0,52 s (perkiraan 2,0 hari) | ukur ulang 10 Des, run GPU |
| `ukur` GPU tanpa sinkronisasi | 0,036 s (0,15 hari): TIDAK VALID | `ukur.py` tidak memanggil `cuda.synchronize` |
| Laju nyata `sp2c train`, epoch 1 fold 1 (728 jangkar) | ±29 menit, ±2,4 s/jangkar | log run uji |
| Utilisasi GPU selama latih | 0% hampir sepanjang waktu, sesekali 7-37% | `nvidia-smi`, sampel tiap 3 s |
| CPU proses latih | 1 core, 100% | `top` |
| Peta harian | 79,9 GB float16 (memmap), batch masukan ±3,0 GB | log `train` |
| Memori host | swap ±8 GB terpakai | `vmstat` |
| VRAM | 44,5 GB terisi; validasi `EVAL_BATCH=8` butuh +35,25 GiB -> OOM | log run uji |

## Penyebab (dari kode)

1. `MapSampler.sample()` membangun masukan penuh `(L=7, C, 1200, 1100)` float32 di CPU per jangkar: array NaN penuh, salin dari memmap, `norm.apply` seluruh kanal, lalu `np.concatenate` dengan `np.broadcast_to(static_block)` dan kanal musim. `concatenate` mewujudkan salinan statis dan musim untuk tiap hari L.
2. `inputs()` memanggil `sample()` berurutan di satu thread; `_tensors()` lalu menyalin ±3 GB float32 ke GPU secara sinkron. Tidak ada tumpang tindih CPU dan GPU.
3. Loss hanya dihitung di 46.675 sel gambut (±3,5% dari 1,32 juta sel), tetapi masukan, aktivasi, dan validasi memakai seluruh peta Kalimantan.
4. `ukur` membangun `x` di luar pengukuran waktu dan tanpa sinkronisasi, jadi angkanya tidak mewakili run nyata.

## Usulan (urut dari dampak per usaha)

| # | Usulan | Perkiraan dampak | Risiko / catatan |
|---|---|---|---|
| 1 | **Prefetch paralel:** `torch.utils.data.DataLoader` atas indeks jangkar dengan `num_workers` 4-8, `pin_memory=True`, `prefetch_factor=2`; transfer `non_blocking=True` | Menutup sebagian besar waktu tunggu GPU; laju mendekati batas CPU/IO dibagi jumlah worker | Memori: worker x prefetch x ±3 GB per batch; mulai dari 4 worker. Urutan batch tetap ditentukan `epoch_seed`, jadi keterulangan terjaga |
| 2 | **Rakit masukan di GPU:** blok statis ternormalisasi dan kanal musim disimpan/dibuat di GPU sekali per tahun LC; CPU hanya mengirim kanal dinamis mentah float16; `norm.apply` dan `concatenate` dikerjakan di GPU | Transfer turun lebih dari separuh; salinan broadcast hilang dari CPU | Perlu uji kesetaraan bit/toleransi dengan `sample()` lama |
| 3 | **Perbaiki `ukur`:** ukur seluruh langkah (`sampler.inputs` + transfer + latih) dengan `torch.cuda.synchronize()` (atau `torch.mps.synchronize()`) sebelum membaca waktu | Perkiraan Tahap 0 menjadi jujur; mencegah keputusan gerbang memakai angka 0,15 atau 2,0 hari | Kecil; tambahkan uji di Task 6 |
| 4 | **Validasi hemat memori:** `EVAL_BATCH` 2 (sudah dipakai di run uji) atau `torch.autocast` saat validasi | Mencegah OOM di GPU 46 GB | Loss validasi = jumlah/jumlah, tidak bergantung ukuran batch |
| 5 | **Latih per petak (patch) di sekitar gambut:** potongan, misalnya 256x256, yang memuat sel gambut, dengan margin sebesar medan reseptif model | Masukan dan aktivasi bisa turun 5-20x; latih jauh lebih cepat | **Perubahan metode**: perlu keputusan spec (konteks spasial, tepi petak); validasi tetap peta penuh |
| 6 | **Presisi campuran** (`torch.autocast` bf16) untuk latih | 1,5-2x di sisi GPU | Baru berarti setelah 1-2 selesai; cek stabilitas loss |
| 7 | **Memori host:** pastikan peta 80 GB muat di page cache (RAM 121 GB); hindari proses besar lain saat latih; pertimbangkan simpan dinamis sebagai float16 siap pakai per hari (tata letak `(T, C, ny, nx)` bersebelahan) agar baca memmap berurutan | Mengurangi swap dan baca acak | Mengubah format cache `mapstore` |

## Saran langkah

1. Terapkan 3 (ukur jujur) dan 4 (validasi) lebih dulu: kecil dan langsung mencegah keputusan salah.
2. Terapkan 1 (prefetch), ukur ulang dengan `ukur` yang sudah diperbaiki dan dengan 1 epoch nyata.
3. Bila belum memenuhi ambang 7 hari, lanjut ke 2, lalu bahas 5 sebagai keputusan spec.

Angka "perkiraan dampak" di atas adalah perkiraan teknis, belum diukur. Run uji GPU tetap berjalan dan laju aktual per epoch akan ditambahkan setelah tersedia.
