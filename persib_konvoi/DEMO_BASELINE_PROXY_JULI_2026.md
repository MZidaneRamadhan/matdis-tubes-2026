# Simulasi max-flow, dengan baseline proxy Minggu Juli 2026 sebagai konteks

Naskah demo dan laporan dari folder `persib_konvoi` memakai label di atas. Baseline proxy tidak menjadi input numerik solver: max-flow dihitung dari kapasitas di `data/flow_arcs.csv` dan demand yang ditetapkan. Dokumen ini memisahkan data observasi proxy, asumsi pada model graf, hasil simulasi max-flow/min-cut, dan batasan data.

## 1. Data observasi proxy

Yang benar-benar dikembalikan API adalah indikator perjalanan dari Traffic Stats Route Analysis: kecepatan harmonik, waktu tempuh rata-rata, rasio terhadap time set dasar, cakupan, dan ukuran sampel. Respons mentahnya ada di `ts_hasil/job_*.json`; per 30 November 2026 terdapat 12 respons yang mencakup 45 arc. Tabel turunannya dibuat ulang dengan `traffic_stats.py ... olah`, bukan dengan mengirim job baru.

Tabel baseline terfokus adalah `baseline_proxy_minggu_juli_2026.csv`:

- 684 baris, yaitu 38 arc dikali 18 time set.
- Sumbernya Minggu biasa Juli 2026. Ini bukan pengamatan konvoi Persib 24 Mei 2026.
- Time set dasar `02:00-04:00` ditambah jam `07:00-08:00` sampai `23:00-24:00`. Data `06:00-07:00` tidak tersedia.
- File baseline kanonis tetap memuat arc 1-10, 16-30, dan 36-48. File ini belum digabung dengan hasil retry.
- Cakupan rata-rata 56,0%. Sebanyak 149 baris berstatus `MEMADAI` (cakupan minimal 80%) dan 535 baris `RENDAH`.

Hasil retry terpisah tersedia di `retry_all_ringkasan_per_arc.csv`: 3.240 baris untuk 45 arc. Retry menambah data arc 11, 13, 14, dan 31-34, tetapi arc 12, 15, dan 35 tetap tidak terobservasi setelah job satu-rute ditolak. Jangan isi arc yang ditolak dengan nol atau kapasitas asumsi.

Data retry memiliki cakupan bervariasi. Rata-rata cakupan dan jumlah baris >=80% dari 72 baris per arc adalah: arc 11 84,2% (60), 13 55,5% (9), 14 49,0% (20), 31 39,6% (0), 32 47,9% (10), 33 47,3% (11), dan 34 83,9% (60). Cakupan nol tetap termasuk pada rata-rata; periksa per time set sebelum menarik kesimpulan.

Pemeriksaan silang dengan router publik menemukan titik pada arc 12, 15, dan 35 tersnap ke jaringan jalan yang berbeda/jauh dari edge model. Pemeriksaan tersebut bukan hasil TomTom dan tidak membenarkan pemindahan titik secara sembarang. Pertahankan kapasitas model sebagai asumsi, dan tandai ketiga arc sebagai tidak terobservasi sampai geometri jalan atau akses kendaraan diverifikasi.

Kecepatan dan waktu tempuh bukan volume kendaraan dan bukan kapasitas jalan terukur. Mengubahnya menjadi v/c memerlukan model seperti BPR dan asumsi waktu bebas. Kapasitas absolut memerlukan volume kendaraan terukur atau kalibrasi. Karena itu, naskah tidak menyebut kecepatan Juli sebagai kapasitas aktual Persib.

Konfigurasi `config_trafficstats.json` memang mendefinisikan konvoi 24 Mei 2026, tetapi workspace ini tidak memiliki `ts_jobs/jobs.json` atau respons sukses yang membuktikan data Mei berhasil diunduh. Jangan menyampaikan sebaliknya.

## 2. Asumsi pada model graf

Model memakai 26 vertex dan 60 arc dari `data/vertices.csv` dan `data/flow_arcs.csv`, dengan sumber `S0`, sink `T`, dan Kapasitas arc jalan normal/konvoi. Demand arc `S0 -> S` bernilai 5.000 smp/jam. Kapasitas parkir `P1..P7 -> T` diperlakukan sebagai kapasitas arc dengan satuan smp/jam pada horizon analisis satu jam. Ini adalah asumsi pemodelan, bukan hasil pengukuran parkir.

Skenario bawaan `normal` dan `konvoi` memakai interpolasi linear antara kapasitas normal dan kapasitas konvoi lewat parameter `lam`. Skenario `normal_jalan_saja` dan `konvoi_jalan_saja` membuat demand dan parkir tak terbatas sehingga yang terlihat adalah kapasitas jaringan jalan murni.

Tiga eksperimen di `maxflow_konvoi.py` sengaja dipisah:

- `--demand-sweep`: demand dinaikkan dengan kapasitas jalan konvoi dan kapasitas parkir tetap.
- `--gangguan-faktor`: pengali kapasitas jalan 1,0; 0,9; 0,8 diterapkan sebagai asumsi skenario. Pengali ini bukan kapasitas yang diukur TomTom.
- `--parkir-sweep`: demand dibuat tak terbatas, lalu semua kapasitas parkir dikalikan 1-6; satu skenario tambahan membuat kapasitas parkir tak terbatas. Ini menguji kapan bottleneck bergeser dari parkir ke jalan.

Opsi `--tomtom` hanya menambahkan kolom informasi ke `aliran_per_arc.csv`. Opsi itu tidak mengubah kapasitas dan tidak menghitung ulang max-flow dari kecepatan.

## 3. Hasil simulasi

Hasil skenario bawaan ada di `hasil_konvoi_demo`; sapuan kapasitas parkir
direproduksi di `hasil_konvoi_parkir_sweep`.

### Skenario bawaan

| Skenario | Max-flow (smp/jam) | Demand tak terlayani | Min-cut | Arc min-cut |
|---|---:|---:|---|---|
| `normal` | 2.700 | 2.300 | park, 2.700 | P1>T P2>T P3>T P4>T P5>T P6>T P7>T |
| `konvoi` | 2.700 | 2.300 | park, 2.700 | P1>T P2>T P3>T P4>T P5>T P6>T P7>T |
| `normal_jalan_saja` | 18.243 | tidak dihitung | jalan, 18.243 | J5>J10 VD>J1 J5>P4 E3>P6 E4>P7 |
| `konvoi_jalan_saja` | 12.803 | tidak dihitung | jalan, 12.803 | J5>J10 VD>J1 J5>P4 E3>P6 E4>P7 |

Verifikasi internal dan verifikasi silang networkx menunjukkan hasil yang cocok untuk keempat skenario.

### Sapuan kapasitas parkir, demand tak terbatas

| Pengali parkir | Max-flow normal | Max-flow konvoi | Selisih |
|---:|---:|---:|---:|
| ×1 | 2.700 | 2.700 | 0 |
| ×2 | 5.400 | 5.400 | 0 |
| ×3 | 8.100 | 8.100 | 0 |
| ×4 | 10.800 | 10.723 | 77 |
| ×5 | 13.500 | 12.723 | 777 |
| ×6 | 16.200 | 12.803 | 3.397 |
| tak terbatas | 18.243 | 12.803 | 5.440 |

Saat parkir dikalikan 1-3, kapasitas parkir masih membatasi aliran sehingga hasil normal dan konvoi sama. Pada ×4 mulai tampak perbedaan; pada ×6 dan parkir tak terbatas, max-flow konvoi mencapai kapasitas jaringan jalannya, 12.803 smp/jam.

Ini adalah **uji sensitivitas model**, bukan usulan bahwa kapasitas parkir nyata dapat dinaikkan 4-6 kali. Demand tak terbatas dan pengali kapasitas parkir adalah asumsi untuk mengisolasi pergeseran min-cut. Hasilnya menunjukkan kondisi ketika kapasitas jalan model mulai membatasi aliran; bukan bukti dampak aktual konvoi.

### Kenaikan demand, kapasitas tetap (eksperimen tambahan)

Demand 5.000-7.000 smp/jam menghasilkan max-flow tetap 2.700 dan min-cut parkir. Eksperimen ini menunjukkan demand tak terlayani bertambah, tetapi tidak membedakan kapasitas jalan normal dan konvoi karena kapasitas parkir tetap menjadi bottleneck.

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
- `retry_all_ringkasan_per_arc.csv`: gabungan 12 respons mentah; 3.240 baris untuk 45 arc. Hasil ini mencakup retry terisolasi, dan tidak menggantikan baseline proxy kanonis 38 arc.
- `baseline_update_validasi_model.csv`: pada n=11, Spearman 0,07 dan -0,26; keduanya jauh di bawah nilai kritis kasar sekitar |rho|=0,62 untuk uji dua sisi 5%. Hasil tidak dapat dibedakan dari nol dan hanya eksploratori, bukan bukti validasi.
- `retry_all_validasi_model.csv`: 17 arc lolos filter setelah retry; korelasi Spearman -0,02 dan -0,10. Nilai ini juga dekat nol dan tidak mendukung klaim validasi.

## 5. Batasan yang wajib disampaikan

1. Baseline Juli adalah referensi hari Minggu biasa, bukan pengamatan konvoi 24 Mei 2026.
2. Pada baseline kanonis, arc 11-15 dan 31-35 belum tersedia. Hasil retry menambah observasi untuk 11, 13, 14, dan 31-34; arc 12, 15, dan 35 tetap tidak terobservasi. Time set 06:00-07:00 tidak tersedia.
3. Kecepatan, waktu tempuh, dan rasio tidak sama dengan volume kendaraan atau kapasitas jalan.
4. Cakupan banyak berstatus `RENDAH`, jadi tampilkan status cakupan setiap kali baseline dipakai.
5. Demand 5.000 smp/jam, kapasitas parkir, dan pengali gangguan adalah input model. Jangan menyebutnya sebagai hasil observasi TomTom.
6. Max-flow adalah batas aliran yang bisa dilayani model. Ketika demand melebihi bottleneck, max-flow dapat tetap sama sementara demand tak terlayani meningkat.

## 6. Reproduksi

Jalankan dari folder `persib_konvoi`. Opsi global harus berada sebelum subperintah. Aktifkan dulu `.\.venv\Scripts\Activate.ps1` dari folder `matdis-tubes-2026` bila Python belum aktif.

```powershell
# Olah semua respons mentah; hasil retry disimpan dengan prefix terpisah.
python traffic_stats.py --config config_trafficstats_baseline.json `
  --jobs-dir ts_jobs_retry_remaining --hasil-dir ts_hasil `
  --prefix retry_all olah

# Jalankan simulasi graf.
python maxflow_konvoi.py --out hasil_konvoi_demo
```

Perintah simulasi menghasilkan `eksperimen_parkir.csv` (sapuan parkir bawaan 1-6 ditambah tak terbatas), `eksperimen_demand.csv`, dan `eksperimen_gangguan.csv`. Nilai sapuan dapat diubah tanpa mengubah data:

```powershell
python maxflow_konvoi.py --out hasil_konvoi_parkir_sweep `
  --parkir-sweep 1 2 3 4 5 6 `
  --demand-sweep 5000 5500 6000 6500 7000 `
  --gangguan-faktor 1.0 0.9 0.8
```

Jangan menjalankan `traffic_stats.py kirim` untuk job yang sudah tercatat. `status --terima` hanya untuk kondisi `NEED_CONFIRMATION` setelah cakupan diperiksa. `unduh` hanya mengambil job `DONE`. `buat` menghapus `ts_job_*.json` lama di `--jobs-dir` yang dipilih, jadi pakai folder baru untuk eksperimen baru. Jangan menyalin URL bertanda tangan, token, atau API key ke dokumen atau chat publik.
