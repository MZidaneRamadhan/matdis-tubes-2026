# Max flow kasus parkir liar saat konvoi Persib

Model: sumber S0 (demand) -> gerbang S -> pintu masuk E1..E4 -> jaringan jalan -> kantong parkir P1..P7 -> sink T.
Data: `data/vertices.csv`, `data/flow_arcs.csv`, `data/edges.csv` (dari kamu, tidak diubah).

## Cara pakai
```
pip install folium networkx     # opsional: peta HTML dan verifikasi silang
python maxflow_konvoi.py
```
Hasil ada di `hasil_konvoi/`:
| File | Isi |
|---|---|
| `ringkasan_skenario.csv` | max flow, demand tak terlayani, iterasi dan waktu FF vs Dinic's, min-cut |
| `aliran_per_arc.csv` | kapasitas efektif, flow, utilisasi, status min-cut tiap arc (per skenario) |
| `aliran_per_vertex.csv` | aliran masuk/keluar tiap vertex, isi kantong parkir, sisi min-cut (S/T) |
| `sensitivitas.csv` | max flow untuk tingkat konvoi x kapasitas parkir x mode demand |
| `eksperimen_demand.csv` | demand 5000, 5500, 6000, 6500, 7000 smp/jam dengan kapasitas jalan dan parkir tetap |
| `eksperimen_gangguan.csv` | pengali kapasitas jalan 1,0; 0,9; 0,8 sebagai asumsi skenario |
| `eksperimen_parkir.csv` | max-flow normal/konvoi pada sapuan kapasitas parkir; demand tak terbatas |
| `peta_konvoi.html` | peta berlapis per skenario (pakai kontrol layer di kanan atas) |
| `titik_tomtom.csv` | titik tengah tiap ruas untuk `tomtom_flow.py` |

## Skenario
- `normal` dan `konvoi`: demand (5000) dan kapasitas parkir sesuai data.
- `normal_jalan_saja` dan `konvoi_jalan_saja`: demand dan parkir dibuat tak terbatas, sehingga yang terukur hanya kapasitas jaringan jalan.
- `sensitivitas.csv`: tingkat konvoi lam = 0 (normal) sampai 1 (konvoi), diinterpolasi linear antara kapasitas_normal dan kapasitas_konvoi.
- `eksperimen_demand.csv`: kenaikan demand dengan kapasitas jalan konvoi dan kapasitas parkir tetap.
- `eksperimen_gangguan.csv`: pengali kapasitas jalan sebagai asumsi, bukan kapasitas yang diukur dari TomTom.
- `eksperimen_parkir.csv`: membandingkan kapasitas jalan normal/konvoi saat semua kapasitas parkir dikalikan 1-6; demand dibuat tak terbatas dan satu baris tambahan memakai parkir tak terbatas.
- Eksperimen dapat diubah lewat `--demand-sweep`, `--gangguan-faktor`, dan `--parkir-sweep`.
- Max-flow memakai kapasitas di `data/flow_arcs.csv`; baseline proxy TomTom hanya konteks dan tidak mengubah kapasitas atau hasil solver.

## Data TomTom per ruas (opsional)
```
export TOMTOM_API_KEY="isi_api_key_kamu"
python tomtom_flow.py collect --edges hasil_konvoi/titik_tomtom.csv --kondisi hari_kerja_sibuk --interval 10 --jumlah 12
python tomtom_flow.py analyze --edges hasil_konvoi/titik_tomtom.csv
python maxflow_konvoi.py --tomtom edge_summary.csv
```
Titik tengah dihitung lurus antar-vertex, jadi bisa meleset dari badan jalan pada ruas yang melengkung.
Setelah pengambilan pertama, cek koordinat ruas yang dikembalikan TomTom.

## Catatan model
- Ruas 1 (Gedung Sate - E1) tidak ikut aliran, jadi GS tidak muncul di arc.
- J9 (Simpang Lima) hanya punya arc keluar (ruas 6 satu arah ke E2), jadi tidak pernah menerima flow.
- Kapasitas parkir (satuan kendaraan) dipakai sebagai kapasitas arc P->T bersama kapasitas jalan (smp/jam);
  ini sah bila horizon analisis 1 jam. Tulis sebagai asumsi.
- Folder `contoh_sederhana/` berisi contoh format lama (data karangan), tidak dipakai untuk data aslimu.

## Konfigurasi Traffic Stats konvoi 24 Mei 2026 (belum ada hasil unduhan)
Kasus yang dimodelkan: konvoi juara Persib Minggu, 24 Mei 2026. Skrip `traffic_stats.py` menyiapkan permintaan
Route Analysis (satu rute per arc jalan di graf), mengirimnya, dan mengolah hasilnya. Konfigurasi tanggal dan jam
ada di `config_trafficstats.json`. Date range 2024 nonaktif secara bawaan (rute 2024 berbeda dari graf; data lebih
dari sekitar 2 tahun hanya terbatas). Aktifkan dengan mengubah `aktif` menjadi true.

```
python traffic_stats.py buat        # menulis ts_jobs/ts_job_N.json (tanpa API key)
export TRAFFICSTATS_API_KEY="..."   # key dari MOVE Portal, BUKAN key Maps
python traffic_stats.py kirim       # mode MANUAL: kamu bisa cek cakupan jalan sebelum diproses
python traffic_stats.py status      # tampilkan cakupan; tambahkan --terima untuk melanjutkan
python traffic_stats.py unduh       # hasil JSON ke ts_hasil/
python traffic_stats.py olah        # ringkasan, perbandingan konvoi vs hari biasa, validasi terhadap model
```
Keluaran `olah`: `ts_ringkasan_per_arc.csv`, `ts_perbandingan_konvoi.csv` (rasio waktu tempuh dan kecepatan per arc
per jam), `ts_validasi_model.csv` (perlambatan teramati vs penurunan kapasitas dan utilisasi di model, plus korelasi peringkat).

Catatan: alur ini diuji dengan server tiruan lokal, belum dengan API TomTom sungguhan. Cakupan Bandung belum
terkonfirmasi (dokumentasi menyebut Indonesia tercakup terbatas pada kota tertentu); periksa di status NEED_CONFIRMATION.
Folder ini belum memiliki `ts_jobs/jobs.json` atau respons sukses yang membuktikan data 24 Mei 2026 tersedia.

## Baseline Traffic Stats Juli 2026 (proxy Minggu, bukan konvoi Mei)

Tabel terfokus: `baseline_proxy_minggu_juli_2026.csv`, 684 baris dari 38 arc dan 18 time set.
Sumbernya Minggu biasa Juli 2026, bukan pengamatan konvoi 24 Mei 2026. Tabel kanonis ini tetap berisi 38 arc.
Retry terisolasi tersedia di `retry_all_ringkasan_per_arc.csv` (45 arc); arc 12, 15, dan 35 tetap tidak
terobservasi, demikian juga time set 06:00-07:00. Cakupan rata-rata tabel kanonis 56,0%; 149 baris `MEMADAI`
dan 535 `RENDAH`. Cakupan retry berbeda-beda dan perlu diperiksa sebelum dipakai.
Kecepatan harmonik dan waktu tempuh bukan volume kendaraan atau kapasitas jalan. Rincian, batasan, dan perintah
reproduksi ada di `TRAFFIC_BASELINE_HANDOFF.md`.
