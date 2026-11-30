# Handoff: Demo Max-Flow Persib dan Baseline Traffic Stats

Dokumen ini menjadi konteks kerja untuk AI/penulis berikutnya yang akan
menyiapkan metode pengujian, naskah demo, atau laporan tentang program
`persib_konvoi`. Gunakan angka dan batasan di bawah; jangan menyebut data proxy
sebagai pengamatan langsung saat konvoi 24 Mei 2026.

## 1. Ringkasan status

- Program memodelkan jaringan jalan Bandung menuju kantong parkir dengan
  max-flow/min-cut.
- Hasil Traffic Stats yang berhasil diperoleh adalah data Juli 2026 untuk
  Festival Asia Afrika (AAF) dan hari Minggu/Sabtu biasa.
- Data tersebut dapat menjadi **baseline proxy lalu lintas hari Minggu/Sabtu**,
  tetapi bukan data aktual konvoi Persib 24 Mei 2026.
- Hasil yang tersedia mencakup 38 dari 48 arc jalan yang direncanakan.
- Kecepatan dan waktu tempuh bukan volume kendaraan atau kapasitas jalan.
  Jangan mengubahnya menjadi kapasitas terukur tanpa model dan asumsi yang
  dijelaskan.
- Handoff proyek umum ada di `../PROJECT_HANDOFF.md`; dokumen ini khusus untuk
  pipeline dan demo `persib_konvoi`.

## 2. Data kanonis dan keluaran

### Baseline proxy untuk analisis lanjutan

Gunakan `baseline_proxy_minggu_juli_2026.csv` sebagai tabel baseline proxy
terfokus. Isinya:

- 684 baris: 38 arc × 18 time set.
- Sumber: rentang **Minggu biasa (Juli 2026)**, bukan tanggal konvoi.
- Time set: base `02:00-04:00` dan jam `07:00-08:00` sampai `23:00-24:00`.
  Data `06:00-07:00` tidak tersedia.
- Kolom mencakup arc/edge, arah rute, jam, jarak, jarak tercakup, cakupan,
  kecepatan harmonik, waktu tempuh rata-rata, rasio terhadap time set dasar,
  ukuran sampel, dan `status_cakupan`.
- Cakupan rata-rata 56,0%; 149 baris berstatus `MEMADAI` (cakupan >= 80%) dan
  535 berstatus `RENDAH`.

Arc yang terwakili: 1-10, 16-30, dan 36-48. Arc yang belum memiliki hasil:
11-15 dan 31-35. Nilai yang tidak ada harus tetap ditandai tidak tersedia;
jangan diisi nol atau diklaim sebagai observasi.

### Master dan analisis turunan yang sudah dibuat

| File | Isi/status |
|---|---|
| `baseline_update_ringkasan_per_arc.csv` | Master ringkasan hasil unduhan yang tersedia; 2.736 baris dari 38 rute, 4 kelompok tanggal × 18 time set. |
| `baseline_update_perbandingan_konvoi.csv` | Perbandingan AAF Juli dengan Sabtu/Minggu biasa Juli; bukan perbandingan konvoi Persib Mei. |
| `baseline_update_validasi_model.csv` | Validasi terbatas pada 11 arc yang memenuhi filter analisis. |
| `baseline_proxy_minggu_juli_2026.csv` | Tabel pilihan untuk baseline proxy hari Minggu biasa. |

File `baseline_ringkasan_per_arc.csv`, `baseline_perbandingan_konvoi.csv`, dan
`baseline_validasi_model.csv` adalah keluaran awal yang sudah dihapus karena
digantikan oleh versi `baseline_update_*`.

### Temuan kuantitatif yang boleh dilaporkan dengan batasan

- `baseline_update_ringkasan_per_arc.csv`: cakupan rata-rata 51,2%;
  2.168 dari 2.736 ringkasan memiliki cakupan di bawah 80%.
- `baseline_update_perbandingan_konvoi.csv`: 1.292 baris, masing-masing 646
  untuk perbandingan Sabtu dan Minggu. Setelah filter cakupan minimum 80%,
  tersisa 101 baris Sabtu dan 61 baris Minggu.
- Pada baris yang lolos filter tersebut, rata-rata rasio waktu tempuh/kecepatan
  adalah 1,064/1,073 untuk Sabtu dan 0,949/1,197 untuk Minggu. Arahnya tidak
  konsisten dan jumlah sampel valid terbatas; jangan jadikan ini klaim kuat
  bahwa AAF menyebabkan peningkatan atau penurunan kemacetan.
- Validasi model mencakup 11 arc: korelasi Spearman perlambatan dengan
  penurunan kapasitas model 0,07 dan dengan utilisasi model -0,26. Ini bukti
  awal yang lemah, bukan validasi model yang konklusif.

## 3. Status pengambilan data

Status terakhir yang tercatat di folder job:

| Folder job | Hasil |
|---|---|
| `ts_jobs_baseline` (batch awal 20/20/8 rute) | Job 1 dan 2 `REJECTED`; job 3 `DONE` (arc 41-48). |
| `ts_jobs_baseline_10` | Job 1 `DONE` (arc 1-10); job 2 `REJECTED` (11-20); job 3 `DONE` (21-30); job 4 `REJECTED` (31-40). |
| `ts_jobs_baseline_retry5` | Job 1 `REJECTED` (11-15); job 2 `DONE` (16-20); job 3 `REJECTED` (31-35); job 4 `DONE` (36-40). |

Lima respons mentah yang sudah diunduh ada di `ts_hasil/job_*.json` dan
mencakup total 38 arc di atas. Job yang ditolak tidak menyediakan data
pengganti untuk arc 11-15 dan 31-35.

`config_trafficstats_baseline.json` mengatur tanggal AAF 11-12 Juli 2026 dan
hari biasa Juli; label konfigurasinya secara eksplisit menyatakan
“BUKAN DATA KONVOI”. `max_rute_per_job` saat ini 10. Konfigurasi utama
`config_trafficstats.json` memang mendefinisikan konvoi Minggu 24 Mei 2026 dan
Minggu biasa Mei-Juni, tetapi workspace saat handoff ini dibuat belum memiliki
`ts_jobs/jobs.json` atau respons sukses yang membuktikan data Mei tersebut
tersedia. Jangan mengklaim bahwa data konvoi Mei sudah berhasil diunduh.

## 4. Batas model: observasi, demand, kapasitas

### Apa yang diukur

Traffic Stats menyediakan indikator perjalanan seperti kecepatan harmonik,
waktu tempuh, rasio terhadap time set dasar, cakupan, dan ukuran sampel. Data
ini tidak berisi jumlah kendaraan, kepadatan kendaraan, atau kapasitas
terukur dalam smp/jam.

### Apa yang dimodelkan

- `data/flow_arcs.csv` berisi kapasitas normal/konvoi yang digunakan solver.
- Arc demand `S0 -> S` (arc 49) saat ini bernilai 5.000; proyek memakai satuan
  smp/jam untuk keluaran aliran.
- `maxflow_konvoi.py` menyediakan skenario normal/konvoi dan sensitivitas
  tingkat konvoi lambda 0, 0,25, 0,5, 0,75, 1 serta beberapa pengali parkir.
- Eksperimen terpisah sudah tersedia:
  - `--demand-sweep` menguji deret demand; default 5.000, 5.500, 6.000, 6.500,
    7.000 smp/jam dengan kapasitas jalan konvoi dan parkir tetap.
  - `--gangguan-faktor` menguji pengali kapasitas jalan; default 1,0, 0,9, 0,8
    pada demand 5.000 smp/jam. Faktor ini asumsi skenario, bukan ukuran TomTom.
- `maxflow_konvoi.py --tomtom edge_summary.csv` hanya menambahkan kolom
  informasi TomTom ke keluaran per arc; ia tidak mengubah kapasitas atau
  menghitung ulang max-flow berdasarkan kecepatan.
- `tomtom_flow.py` ditujukan untuk Flow Segment API dan data edge-summary.
  Itu bukan pembaca langsung hasil historis Route Analysis.

Jangan menyetarakan kenaikan kecepatan dengan kenaikan kapasitas. Untuk
mengubah kecepatan menjadi v/c diperlukan model seperti BPR dan asumsi waktu
bebas; untuk mendapat kapasitas absolut tetap diperlukan volume kendaraan
terukur atau kalibrasi. Jika dipakai untuk demo tanpa data tambahan, nyatakan
pengali kapasitas sebagai skenario/asumsi, bukan hasil observasi TomTom.

## 5. Metode demo yang disarankan

1. Tampilkan graf, sumber `S0`, sink `T`, arc jalan, dan kapasitas normal/konvoi
   yang sudah ada.
2. Tampilkan baseline proxy Minggu Juli pada beberapa arc dan jam. Sertakan
   cakupan untuk membedakan observasi memadai dari rendah.
3. Tegaskan bahwa baseline Juli hanya referensi hari Minggu; bukan pengamatan
   konvoi 24 Mei.
4. Jalankan max-flow/min-cut bawaan dan tunjukkan bottleneck serta kapasitas
   min-cut.
5. Untuk eksperimen kenaikan demand, gunakan `eksperimen_demand.csv`. Kapasitas
    jalan dan parkir tetap pada eksperimen ini; laporkan max-flow, demand tak
    terlayani, dan arc min-cut.
6. Untuk gangguan jalan, gunakan `eksperimen_gangguan.csv`. Pengali kapasitas
    diterapkan pada kapasitas jalan konvoi, sementara kapasitas parkir tetap.
    Nyatakan pengali sebagai asumsi, bukan kapasitas aktual Persib.
7. Jelaskan bahwa max-flow adalah batas aliran yang bisa dilayani oleh model;
   ketika demand melampaui bottleneck, max-flow dapat tetap sama sementara
   demand tak terlayani meningkat.

### Hasil demo yang sudah direproduksi

Keluaran tersimpan di `hasil_konvoi_demo/`. Pada data model saat ini:

- Skenario `normal` dan `konvoi`: max-flow 2.700 smp/jam, demand tak terlayani
   2.300 smp/jam, min-cut parkir 2.700.
- `normal_jalan_saja`: max-flow jalan 18.243 smp/jam; `konvoi_jalan_saja`:
   12.803 smp/jam.
- Demand sweep 5.000-7.000 smp/jam menghasilkan max-flow tetap 2.700;
   demand tak terlayani naik dari 2.300 ke 4.300 smp/jam. Min-cut tetap pada
   kapasitas parkir.
- Gangguan faktor jalan 1,0/0,9/0,8 juga menghasilkan max-flow 2.700 dan
   min-cut parkir. Ini menunjukkan bahwa pada konfigurasi demo, kapasitas
   parkir tetap menjadi bottleneck; ini bukan bukti bahwa gangguan jalan tidak
   penting pada semua konfigurasi.
- Empat skenario bawaan lolos verifikasi internal dan cocok dengan NetworkX.
   `eksperimen_demand.csv` memiliki 5 baris, `eksperimen_gangguan.csv` 3 baris.

Dokumen demo yang memuat tabel dan cara interpretasi ada di
`DEMO_BASELINE_PROXY_JULI_2026.md`; panduan penggunaan ringkas ada di
`README.md`.

## 6. Perintah reproduksi (Windows PowerShell)

Jalankan dari folder `persib_konvoi`. Opsi global harus diletakkan sebelum
subperintah.

```powershell
# Buat ulang ringkasan dari JSON yang telah diunduh; jangan kirim ulang job.
python traffic_stats.py --config config_trafficstats_baseline.json `
  --jobs-dir ts_jobs_baseline_retry5 --hasil-dir ts_hasil `
  --prefix baseline_update olah

# Jalankan simulasi graf; gunakan folder output baru agar hasil lama aman.
python maxflow_konvoi.py --out hasil_konvoi_demo

# Ubah nilai eksperimen tanpa mengubah kapasitas/demand sumber.
python maxflow_konvoi.py --out hasil_konvoi_demo `
  --demand-sweep 5000 5500 6000 6500 7000 `
  --gangguan-faktor 1.0 0.9 0.8
```

Jika Python tidak aktif dari virtual environment, dari folder
`matdis-tubes-2026` aktifkan:

```powershell
.\.venv\Scripts\Activate.ps1
```

Alur API bila perlu melanjutkan job baru: `buat` menghasilkan request JSON,
`kirim` mengirim request (memerlukan `TRAFFICSTATS_API_KEY`), `status`
memeriksa pekerjaan, `status --terima` hanya untuk kondisi `NEED_CONFIRMATION`
setelah cakupan diperiksa, `unduh` hanya mengambil job `DONE`, dan `olah`
membuat CSV. Jangan ulangi `kirim` untuk job yang sudah tercatat; dapat
membuat pengajuan duplikat. `buat` menghapus file `ts_job_*.json` lama di
`--jobs-dir` yang dipilih, jadi gunakan folder baru untuk eksperimen baru.

## 7. Panduan membuat dokumen dari handoff ini

Dokumen laporan/demo sebaiknya memisahkan:

1. data observasi proxy (apa yang benar-benar dikembalikan API),
2. asumsi kapasitas dan demand pada model graf,
3. hasil simulasi max-flow/min-cut,
4. batasan coverage dan arc yang belum tersedia.

Label yang disarankan: **“simulasi max-flow menggunakan baseline proxy
Minggu Juli 2026”**. Hindari judul atau kalimat yang menyiratkan bahwa
kecepatan Juli adalah pengukuran aktual konvoi Persib 24 Mei. Jangan mengarang
volume kendaraan, kapasitas, atau data arc yang ditolak.

## 8. Penanganan file dan keamanan

- Pertahankan `ts_hasil/job_*.json` sebagai sumber mentah agar ringkasan bisa
  diperiksa dan dibuat ulang.
- Pertahankan request JSON dan `rute_peta.json` selama ada rute ditolak yang
  mungkin akan diuji ulang.
- `jobs.json` dapat berisi URL unduhan bertanda tangan. Jangan salin URL,
  token, atau API key ke dokumen, chat publik, atau laporan.
- Handoff ini tidak menyertakan kredensial atau URL unduhan.
