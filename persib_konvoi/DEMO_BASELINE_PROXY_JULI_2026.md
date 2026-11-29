# Simulasi max-flow menggunakan baseline proxy Minggu Juli 2026

Naskah demo dan laporan dari folder `persib_konvoi` memakai label di atas. Dokumen ini memisahkan empat bagian yang sering tercampur: data observasi proxy, asumsi pada model graf, hasil simulasi max-flow/min-cut, dan batasan data. Seluruh angka di bawah berasal dari CSV di folder ini atau dari keluaran simulasi yang dapat dibuat ulang.

## 1. Data observasi proxy

Yang benar-benar dikembalikan API adalah indikator perjalanan dari Traffic Stats Route Analysis: kecepatan harmonik, waktu tempuh rata-rata, rasio terhadap time set dasar, cakupan, dan ukuran sampel. Respons mentahnya ada di `ts_hasil/job_*.json` untuk lima job `DONE`. Tabel turunannya dibuat ulang dengan `traffic_stats.py ... olah`, bukan dengan mengirim job baru.

Tabel baseline terfokus adalah `baseline_proxy_minggu_juli_2026.csv`:

- 684 baris, yaitu 38 arc dikali 18 time set.
- Sumbernya Minggu biasa Juli 2026. Ini bukan pengamatan konvoi Persib 24 Mei 2026.
- Time set dasar `02:00-04:00` ditambah jam `07:00-08:00` sampai `23:00-24:00`. Data `06:00-07:00` tidak tersedia.
- Arc yang terwakili: 1-10, 16-30, dan 36-48. Arc 11-15 serta 31-35 tidak memiliki hasil, jadi tidak diisi nol dan tidak diklaim sebagai observasi.
- Cakupan rata-rata 56,0%. Sebanyak 149 baris berstatus `MEMADAI` (cakupan minimal 80%) dan 535 baris `RENDAH`.

Kecepatan dan waktu tempuh bukan volume kendaraan dan bukan kapasitas jalan terukur. Mengubahnya menjadi v/c memerlukan model seperti BPR dan asumsi waktu bebas. Kapasitas absolut memerlukan volume kendaraan terukur atau kalibrasi. Karena itu, naskah tidak menyebut kecepatan Juli sebagai kapasitas aktual Persib.

Konfigurasi `config_trafficstats.json` memang mendefinisikan konvoi 24 Mei 2026, tetapi workspace ini tidak memiliki `ts_jobs/jobs.json` atau respons sukses yang membuktikan data Mei berhasil diunduh. Jangan menyampaikan sebaliknya.

## 2. Asumsi pada model graf

Model memakai 26 vertex dan 60 arc dari `data/vertices.csv` dan `data/flow_arcs.csv`, dengan sumber `S0`, sink `T`, dan Kapasitas arc jalan normal/konvoi. Demand arc `S0 -> S` bernilai 5.000 smp/jam. Kapasitas parkir `P1..P7 -> T` diperlakukan sebagai kapasitas arc dengan satuan smp/jam pada horizon analisis satu jam. Ini adalah asumsi pemodelan, bukan hasil pengukuran parkir.

Skenario bawaan `normal` dan `konvoi` memakai interpolasi linear antara kapasitas normal dan kapasitas konvoi lewat parameter `lam`. Skenario `normal_jalan_saja` dan `konvoi_jalan_saja` membuat demand dan parkir tak terbatas sehingga yang terlihat adalah kapasitas jaringan jalan murni.

Dua sumbu eksperimen di `maxflow_konvoi.py` sengaja dipisah:

- `--demand-sweep`: demand dinaikkan dengan kapasitas jalan konvoi dan kapasitas parkir tetap.
- `--gangguan-faktor`: pengali kapasitas jalan 1,0; 0,9; 0,8 diterapkan sebagai asumsi skenario. Pengali ini bukan kapasitas yang diukur TomTom.

Opsi `--tomtom` hanya menambahkan kolom informasi ke `aliran_per_arc.csv`. Opsi itu tidak mengubah kapasitas dan tidak menghitung ulang max-flow dari kecepatan.

## 3. Hasil simulasi

Semua angka berikut dari folder `hasil_konvoi_demo`.

### Skenario bawaan

| Skenario | Max-flow (smp/jam) | Demand tak terlayani | Min-cut | Arc min-cut |
|---|---:|---:|---|---|
| `normal` | 2.700 | 2.300 | park, 2.700 | P1>T P2>T P3>T P4>T P5>T P6>T P7>T |
| `konvoi` | 2.700 | 2.300 | park, 2.700 | P1>T P2>T P3>T P4>T P5>T P6>T P7>T |
| `normal_jalan_saja` | 18.243 | tidak dihitung | jalan, 18.243 | J5>J10 VD>J1 J5>P4 E3>P6 E4>P7 |
| `konvoi_jalan_saja` | 12.803 | tidak dihitung | jalan, 12.803 | J5>J10 VD>J1 J5>P4 E3>P6 E4>P7 |

Verifikasi internal dan verifikasi silang networkx menunjukkan hasil yang cocok untuk keempat skenario.

### Kenaikan demand, kapasitas tetap

| Demand (smp/jam) | Max-flow | Demand tak terlayani | Min-cut |
|---:|---:|---:|---|
| 5.000 | 2.700 | 2.300 | park, 2.700 |
| 5.500 | 2.700 | 2.800 | park, 2.700 |
| 6.000 | 2.700 | 3.300 | park, 2.700 |
| 6.500 | 2.700 | 3.800 | park, 2.700 |
| 7.000 | 2.700 | 4.300 | park, 2.700 |

Max-flow tetap 2.700 karena bottleneck ada pada kapasitas parkir. Saat demand naik, yang bertambah adalah demand tak terlayani. Ini contoh langsung dari batas aliran yang bisa dilayani model.

### Gangguan kapasitas jalan sebagai asumsi

| Pengali kapasitas jalan | Demand (smp/jam) | Max-flow | Demand tak terlayani | Min-cut |
|---:|---:|---:|---:|---|
| 1,0 | 5.000 | 2.700 | 2.300 | park, 2.700 |
| 0,9 | 5.000 | 2.700 | 2.300 | park, 2.700 |
| 0,8 | 5.000 | 2.700 | 2.300 | park, 2.700 |

Pada tiga pengali tersebut min-cut tetap berada di parkir, sehingga max-flow tidak berubah. Ini bukan bukti bahwa gangguan jalan tidak berpengaruh secara umum. Dalam model ini, faktor yang diuji belum cukup untuk memindahkan bottleneck ke jalan. Nyatakan pengali sebagai asumsi skenario, bukan kapasitas aktual Persib.

## 4. Angka pendukung dan cara membacanya

- `baseline_update_ringkasan_per_arc.csv`: 2.736 baris dari 38 rute, empat kelompok tanggal, dan 18 time set. Cakupan rata-rata 51,2%; 2.168 dari 2.736 ringkasan memiliki cakupan di bawah 80%.
- `baseline_update_perbandingan_konvoi.csv`: 1.292 baris, terdiri dari 646 perbandingan Sabtu dan 646 Minggu. Artinya AAF Juli 2026 dibandingkan dengan Sabtu/Minggu biasa Juli 2026, bukan konvoi Persib Mei terhadap hari biasa. Setelah filter cakupan minimal 80%, tersisa 101 baris Sabtu dan 61 baris Minggu. Pada baris yang lolos filter, rata-rata rasio waktu tempuh dan kecepatan berturut-turut 1,064 dan 1,073 untuk Sabtu serta 0,949 dan 1,197 untuk Minggu. Arahnya tidak konsisten dan sampel valid terbatas, jadi jangan menyimpulkan bahwa AAF menyebabkan kenaikan atau penurunan kemacetan.
- `baseline_update_validasi_model.csv`: 11 arc lolos filter analisis. Korelasi Spearman perlambatan teramati dengan penurunan kapasitas model adalah 0,07 dan dengan utilisasi model adalah -0,26. Ini bukti awal yang lemah, bukan validasi model konklusif.

## 5. Batasan yang wajib disampaikan

1. Baseline Juli adalah referensi hari Minggu biasa, bukan pengamatan konvoi 24 Mei 2026.
2. Data arc 11-15 dan 31-35 tidak tersedia. Time set 06:00-07:00 tidak tersedia.
3. Kecepatan, waktu tempuh, dan rasio tidak sama dengan volume kendaraan atau kapasitas jalan.
4. Cakupan banyak berstatus `RENDAH`, jadi tampilkan status cakupan setiap kali baseline dipakai.
5. Demand 5.000 smp/jam, kapasitas parkir, dan pengali gangguan adalah input model. Jangan menyebutnya sebagai hasil observasi TomTom.
6. Max-flow adalah batas aliran yang bisa dilayani model. Ketika demand melebihi bottleneck, max-flow dapat tetap sama sementara demand tak terlayani meningkat.

## 6. Reproduksi

Jalankan dari folder `persib_konvoi`. Opsi global harus berada sebelum subperintah. Aktifkan dulu `.\.venv\Scripts\Activate.ps1` dari folder `matdis-tubes-2026` bila Python belum aktif.

```powershell
python traffic_stats.py --config config_trafficstats_baseline.json `
  --jobs-dir ts_jobs_baseline_retry5 --hasil-dir ts_hasil `
  --prefix baseline_update olah

python maxflow_konvoi.py --out hasil_konvoi_demo
```

Dua perintah tersebut juga menghasilkan `eksperimen_demand.csv` dan `eksperimen_gangguan.csv` karena nilai default sudah diisi. Nilainya dapat diubah tanpa mengubah data:

```powershell
python maxflow_konvoi.py --out hasil_konvoi_demo `
  --demand-sweep 5000 5500 6000 6500 7000 `
  --gangguan-faktor 1.0 0.9 0.8
```

Jangan menjalankan `traffic_stats.py kirim` untuk job yang sudah tercatat. `status --terima` hanya untuk kondisi `NEED_CONFIRMATION` setelah cakupan diperiksa. `unduh` hanya mengambil job `DONE`. `buat` menghapus `ts_job_*.json` lama di `--jobs-dir` yang dipilih, jadi pakai folder baru untuk eksperimen baru. Jangan menyalin URL bertanda tangan, token, atau API key ke dokumen atau chat publik.
