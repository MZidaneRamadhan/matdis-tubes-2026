V# Laporan Akhir dan Panduan Presentasi

## Pemodelan Max-Flow/Min-Cut Jaringan Konvoi Persib dan Kapasitas Parkir

**Status dokumen:** Draf berbasis kode, data, dan keluaran yang tersedia di repositori.

**Tanggal penyusunan:** 30 November 2026
**Kelompok/kelas/anggota:** [Lengkapi nama kelompok, kelas, NIM, dan nama anggota]

> **Batas klaim:** Ini adalah analisis simulasi max-flow/min-cut dengan parameter
> model dan baseline proxy Traffic Stats Juli 2026. Data yang tersedia bukan
> pengukuran arus atau kapasitas aktual pada konvoi Persib 24 Mei 2026. Beberapa
> persyaratan brief juga masih perlu bukti tambahan; daftar periksa ada di akhir.

## Abstrak

Proyek ini memodelkan jaringan akses jalan menuju tujuh kantong parkir sebagai
graf berarah berkapasitas. Ford-Fulkerson dengan pencarian DFS dan Dinic
digunakan untuk menghitung max-flow serta min-cut pada skenario normal,
konvoi, dan variasi kapasitas parkir/jalan. Model memiliki 26 vertex dan 60
arc berarah. Pada parameter bawaan, max-flow normal dan konvoi sama-sama
2.700 smp/jam karena kapasitas parkir menjadi min-cut. Saat parkir dibuat
tidak terbatas, max-flow jaringan jalan turun dari 18.243 menjadi 12.803
smp/jam pada skenario konvoi.

Hasil tersebut menunjukkan sensitivitas struktur model terhadap kapasitas
parkir dan kapasitas jalan. Hasil itu tidak membuktikan volume lalu lintas,
kapasitas jalan, ataupun dampak parkir liar yang benar-benar terjadi saat
konvoi. Traffic Stats Juli 2026 dipakai hanya sebagai konteks proxy; kapasitas
yang dimasukkan ke solver berasal dari parameter model.

## 1. Isu Kontemporer dan Akar Masalah

### 1.1 Pernyataan masalah

Kasus yang dikaji adalah bagaimana keterbatasan jaringan jalan dan kapasitas
parkir dapat membatasi aliran kendaraan dalam skenario konvoi di koridor pusat
Kota Bandung. Model menggunakan parkir sebagai tujuan aliran dan membandingkan
kapasitas jalan normal dengan kapasitas jalan pada skenario konvoi.

### 1.2 Bukti isu nyata dan urgensi

**Bukti berita/laporan resmi belum disertakan dalam berkas proyek yang diperiksa.**
Sebelum laporan dan video dikumpulkan, lengkapi tabel berikut dengan sumber yang
benar-benar dibuka dan diverifikasi. Jangan menyajikan keluaran simulasi sebagai
bukti bahwa kejadian atau dampak tertentu benar-benar terjadi.

| Bukti yang perlu ditambahkan | Isian |
|---|---|
| Judul berita atau laporan resmi | [Lengkapi] |
| Penerbit/instansi dan tanggal | [Lengkapi] |
| URL yang dapat diakses | [Lengkapi] |
| Cuplikan layar yang ditampilkan di video | [Sisipkan atau tautkan berkas] |
| Angka dampak nyata yang dilaporkan sumber | [Lengkapi beserta satuan dan konteks] |

Angka max-flow pada bagian hasil adalah ukuran kapasitas **di dalam model**,
bukan statistik dampak masyarakat. Urgensi masalah harus dijelaskan dengan
angka dari sumber berita/laporan terverifikasi atau observasi lapangan.

### 1.3 Diagram sebab-akibat (Fishbone)

Diagram berikut adalah hipotesis untuk memandu analisis, bukan kesimpulan
faktual tentang penyebab konvoi atau kemacetan. Cocokkan setiap cabang dengan
bukti berita, laporan resmi, atau observasi sebelum menyebutnya sebagai akar
masalah yang terverifikasi.

```text
Manusia             Metode                 Infrastruktur
- pilihan parkir    - pengaturan arus      - kapasitas ruas terbatas
- perilaku pengguna - pengelolaan parkir   - akses/titik masuk terbatas
        \                    |                     /
         \                   |                    /
          +---- Dugaan bottleneck akses dan parkir ----+
         /                   |                    \
        /                    |                     \
Lingkungan             Manajemen acara       Data dan informasi
- konsentrasi massa    - rute dan waktu      - informasi parkir
- geometri koridor     - koordinasi petugas  - kondisi real-time
```

**Akar masalah yang dimodelkan:** kapasitas jaringan akses dan kapasitas
kantong parkir dapat membatasi aliran kendaraan. Pilihan ini adalah fokus
abstraksi model; hubungan sebab-akibatnya belum tervalidasi dengan data
lapangan khusus konvoi.

## 2. Pemodelan Graf dan Justifikasi Kapasitas

### 2.1 Pemetaan dunia nyata ke graf

| Komponen | Representasi pada proyek |
|---|---|
| Vertex fisik | 2 titik rute (GS, VD), 4 pintu masuk (E1-E4), 10 simpul jalan (J1-J10), dan 7 kantong parkir (P1-P7) |
| Vertex virtual | S0 sebagai sumber demand, S sebagai gerbang sumber, dan T sebagai sink |
| Jumlah vertex | 26 total: 23 fisik dan 3 virtual; memenuhi syarat minimal 20 vertex untuk Max-Flow |
| Edge fisik | 27 catatan ruas di `data/edges.csv`; ruas GS-E1 tidak dimasukkan ke aliran solver (`ikut_aliran=False`) |
| Arc solver | 48 arc jalan, 1 arc demand, 4 arc sumber, dan 7 arc parkir; total 60 arc berarah |
| Jenis graf | Graf berarah dan berbobot kapasitas; bukan multigraf berdasarkan pasangan vertex berarah pada data solver |

Aturan ketetanggaan mengikuti ruas yang tercatat di data. Ruas `two`
dikembangkan menjadi dua arc berlawanan arah, sedangkan ruas `one` hanya
memiliki arc sesuai arah yang ditentukan. Arc tambahan menghubungkan sumber ke
pintu masuk dan kantong parkir ke sink.

### 2.2 Fungsi kapasitas

Kapasitas jalan dibentuk menggunakan fungsi skenario:

```text
C_dasar  = jumlah_lajur x C0 x FC_edge x FC_model / smp_per_kendaraan
C_normal = max(0, C_dasar - beban_dasar)
C_konvoi = max(0, C_dasar x (1 - red x I_terdampak) - beban_dasar)
```

`I_terdampak` bernilai 1 untuk ruas yang ditandai terdampak dan 0 untuk ruas
lainnya. Parameter yang dipakai dalam model saat ini:

| Parameter | Nilai pada model | Status dasar |
|---|---:|---|
| `C0` | 1.700 smp/jam/lajur | Asumsi/placeholder proyek; belum dirujuk ke standar resmi pada berkas yang tersedia |
| `FC_edge` dan `FC_model` | 1 | Faktor koreksi yang disederhanakan |
| `smp_per_kendaraan` | 1 | Konversi yang disederhanakan |
| `red` | 0,4 | Pengurangan skenario untuk ruas terdampak; bukan hasil pengukuran |
| `beban_dasar` | Berbeda per ruas | Nilai input model; perlu sumber atau survei untuk validasi empiris |
| Kapasitas parkir | Nilai pada vertex/arc parkir | Dipakai sebagai kapasitas arc dalam horizon satu jam; perlu survei kapasitas dan okupansi untuk klaim aktual |

Contoh ruas dua lajur tanpa beban dasar dan terdampak:

```text
C_normal = 2 x 1.700 = 3.400 smp/jam
C_konvoi = 2 x 1.700 x (1 - 0,4) = 2.040 smp/jam
```

Contoh ruas empat lajur dengan `beban_dasar=1.932` dan terdampak:

```text
C_normal = 4 x 1.700 - 1.932 = 4.868 smp/jam
C_konvoi = 4 x 1.700 x 0,6 - 1.932 = 2.148 smp/jam
```

Rumus menjelaskan bagaimana kapasitas skenario dihitung, tetapi tidak dengan
sendirinya membuktikan nilai parameternya. Berkas yang tersedia belum memuat
rujukan PKJI/standar resmi atau survei arus untuk mengesahkan `C0`, `red`, dan
`beban_dasar`. Nyatakan nilai tersebut sebagai asumsi simulasi sampai ada
verifikasi.

### 2.3 Data lalu lintas dan kualitasnya

Baseline yang digunakan sebagai konteks adalah
`baseline_proxy_minggu_juli_2026.csv`: 684 baris dari 38 arc dan 18 time set.
Cakupan rata-ratanya 56,0%; 149 baris memiliki cakupan minimal 80% dan 535
bercakupan di bawah 80%. Baseline ini adalah data Minggu biasa Juli 2026,
bukan data konvoi Persib 24 Mei 2026.

Retry yang digabung mencakup 45 dari 48 arc jalan. Arc 12, 15, dan 35 tidak
terobservasi. Pada lima arc yang membentuk min-cut skenario jalan-saja,
ringkasan retry terbaru menunjukkan:

| Arc model | Ruas | Cakupan rata-rata | Baris dengan cakupan >=80% |
|---:|---|---:|---:|
| 11 | J5 -> J10 | 84,2% | 60/72 |
| 13 | VD -> J1 | 55,5% | 9/72 |
| 22 | J5 -> P4 | 50,6% | 15/72 |
| 44 | E3 -> P6 | 29,5% | 0/72 |
| 45 | E4 -> P7 | 32,2% | 3/72 |

Traffic Stats menyediakan indikator perjalanan seperti kecepatan, waktu
tempuh, cakupan, dan sampel. Indikator tersebut bukan hitungan kendaraan atau
kapasitas ruas. Data proxy tidak dimasukkan secara numerik ke kapasitas solver;
opsi `--tomtom` pada program hanya menambahkan informasi hasil proxy.

## 3. Algoritma dan Arsitektur Pipeline

### 3.1 Perbandingan algoritma

| Aspek | Basic: Ford-Fulkerson (DFS) | Advance: Dinic |
|---|---|---|
| Strategi | Mencari satu augmenting path pada graf residual dengan DFS, lalu menambah aliran | Membuat level graph dengan BFS, lalu mengirim blocking flow sebelum membangun level graph berikutnya |
| Pembaruan residual | Memperbarui residual setelah setiap augmentasi | Memperbarui residual selama pencarian blocking flow pada fase tersebut |
| Kompleksitas yang relevan | Untuk kapasitas integer, batas pseudo-polinomial umum O(E x F), dengan F nilai max-flow | Batas umum O(V^2 x E) |
| Sifat solusi | Menghasilkan max-flow global jika algoritma berakhir pada kondisi residual yang benar | Menghasilkan max-flow global; tidak menggunakan local optimum |
| Perlakuan perubahan jaringan di program ini | Dijalankan ulang pada jaringan skenario | Dijalankan ulang pada jaringan skenario; belum ada pembaruan inkremental dinamis |

Program membandingkan Ford-Fulkerson dan Dinic secara konseptual dan
eksperimental. Dinic lebih terstruktur untuk graf besar, tetapi graf proyek ini
kecil sehingga overhead BFS/fase dapat lebih besar daripada biaya pencarian
DFS.

### 3.2 Pipeline Input-Proses-Output

```text
Input CSV
  -> validasi vertex dan arc
  -> bentuk graf residual berarah berbobot kapasitas
  -> jalankan Ford-Fulkerson dan Dinic
  -> bandingkan nilai max-flow kedua algoritma
  -> hitung min-cut dan metrik aliran
  -> verifikasi konservasi, batas kapasitas, max-flow = min-cut
  -> ekspor CSV dan peta HTML
```

- **Input:** `data/vertices.csv`, `data/edges.csv`, dan `data/flow_arcs.csv`.
- **Proses:** graf residual dibentuk dari daftar arc; Ford-Fulkerson dan Dinic
  dijalankan untuk skenario yang sama. Hasil aliran diverifikasi secara
  internal dan, jika NetworkX tersedia, dibandingkan dengan NetworkX.
- **Output:** `ringkasan_skenario.csv`, `aliran_per_arc.csv`,
  `aliran_per_vertex.csv`, `sensitivitas.csv`, CSV eksperimen, dan
  `peta_konvoi.html`.
- **Catatan terhadap brief:** brief memberi `.yml` sebagai contoh format
  input; implementasi proyek saat ini memakai CSV. Jelaskan representasi CSV
  ini di presentasi atau konfirmasikan dengan dosen bila format YAML merupakan
  syarat wajib.

Program memverifikasi bahwa kedua algoritma menghasilkan nilai max-flow yang
sama. Pada empat skenario bawaan, pemeriksaan internal lulus dan hasil cocok
dengan NetworkX pada keluaran yang tersedia.

## 4. Eksperimen, Benchmark, dan Gangguan

### 4.1 Skenario bawaan

| Skenario | Max-flow (smp/jam) | Demand tidak terlayani | Min-cut |
|---|---:|---:|---|
| Normal | 2.700 | 2.300 | Parkir |
| Konvoi | 2.700 | 2.300 | Parkir |
| Normal, parkir dan demand tak terbatas | 18.243 | Tidak dihitung | Jalan |
| Konvoi, parkir dan demand tak terbatas | 12.803 | Tidak dihitung | Jalan |

Pada skenario jalan-saja, kapasitas model berkurang 5.440 smp/jam atau sekitar
29,8% dari normal ke konvoi. Angka ini merupakan konsekuensi parameter model,
bukan pengukuran lalu lintas.

### 4.2 Benchmark algoritma

Waktu berikut adalah rata-rata dari 200 pengulangan per algoritma pada mesin
yang menjalankan eksperimen. Karena graf kecil dan waktunya sangat singkat,
angka waktu bersifat indikatif dan dapat dipengaruhi noise sistem.

| Skenario | FF: augmenting path | FF (ms) | Dinic: fase BFS | Dinic: blocking path | Dinic (ms) |
|---|---:|---:|---:|---:|---:|
| Normal | 7 | 0,0394 | 3 | 7 | 0,0937 |
| Konvoi | 7 | 0,0380 | 3 | 7 | 0,0961 |
| Normal jalan-saja | 8 | 0,0383 | 5 | 7 | 0,1328 |
| Konvoi jalan-saja | 8 | 0,0454 | 4 | 6 | 0,1023 |

Pada pengujian kecil ini Ford-Fulkerson lebih cepat berdasarkan waktu terukur.
Itu tidak berarti Ford-Fulkerson lebih baik untuk semua graf; Dinic memiliki
batas kompleksitas yang lebih kuat untuk graf lebih besar. Jumlah augmenting
path Ford-Fulkerson dan jumlah fase/blocking path Dinic adalah metrik operasi
yang berbeda, sehingga tidak boleh dibandingkan sebagai hitungan yang setara.

### 4.3 Sapuan kapasitas parkir

Demand dibuat tak terbatas untuk mengisolasi perubahan kapasitas parkir.
Kapasitas semua arc parkir dikalikan faktor yang sama.

| Pengali parkir | Max-flow normal | Max-flow konvoi | Selisih normal-konvoi | Min-cut konvoi |
|---:|---:|---:|---:|---|
| x1 | 2.700 | 2.700 | 0 | Parkir |
| x2 | 5.400 | 5.400 | 0 | Parkir |
| x3 | 8.100 | 8.100 | 0 | Parkir |
| x4 | 10.800 | 10.723 | 77 | Jalan + parkir |
| x5 | 13.500 | 12.723 | 777 | Jalan + parkir |
| x6 | 16.200 | 12.803 | 3.397 | Jalan |
| Tak terbatas | 18.243 | 12.803 | 5.440 | Jalan |

Interpretasi: pada x1-x3, parkir tetap membatasi hasil sehingga penurunan
kapasitas jalan belum mengubah max-flow. Saat kapasitas parkir dinaikkan,
bottleneck akhirnya bergeser ke jalan. Ini adalah temuan sensitivitas model,
bukan pengukuran bahwa parkir liar aktual memiliki kapasitas tertentu.

### 4.4 Gangguan jalan dan sifat dinamis

Eksperimen yang saat ini tersedia mengalikan kapasitas semua arc jalan dengan
1,0, 0,9, dan 0,8. Pada ketiganya max-flow tetap 2.700 smp/jam dan min-cut
tetap parkir. Kapasitas parkir yang menjadi bottleneck menutupi dampak
perubahan kapasitas jalan pada skenario ini.

Eksperimen tersebut **belum** menutup satu ruas tertentu dan **belum**
memodelkan pembaruan jaringan pada beberapa titik waktu. Untuk memenuhi bagian
gangguan/graf dinamis secara kuat, tambahkan demonstrasi satu arc ditutup atau
kapasitasnya berubah pada waktu t, lalu jalankan ulang kedua algoritma pada
jaringan hasil perubahan dan simpan hasilnya.

Dalam implementasi sekarang, Ford-Fulkerson maupun Dinic dijalankan ulang
untuk setiap kondisi. Jadi, respons keduanya adalah recomputation, bukan
pembaruan solusi inkremental. Untuk setiap graf snapshot yang diberikan,
keduanya mencari solusi max-flow global; istilah local optimum tidak tepat
untuk hasil max-flow yang telah terverifikasi. Tanpa eksperimen penutupan arc,
belum ada hasil terukur untuk menyimpulkan ruas tunggal mana yang mengubah
nilai max-flow.

## 5. Temuan, Batasan, dan Pengembangan

### 5.1 Temuan utama

1. Pada kapasitas parkir dan demand bawaan, min-cut berada pada parkir dan
   max-flow normal maupun konvoi sama-sama 2.700 smp/jam.
2. Jika parkir dan demand dibuat tak terbatas, min-cut berpindah ke jalan dan
   kapasitas model berubah dari 18.243 menjadi 12.803 smp/jam.
3. Sapuan kapasitas parkir menunjukkan pada titik mana gangguan jalan mulai
   memengaruhi max-flow model.
4. Pada graf kecil ini, Ford-Fulkerson lebih cepat dalam benchmark yang
   tersedia. Keunggulan waktu ini hanya berlaku untuk eksperimen dan mesin
   tersebut.
5. Hasil belum membuktikan bahwa kapasitas parkir atau jalan menjadi bottleneck
   aktual pada konvoi Persib.

### 5.2 Batasan

- Belum ada berita/laporan resmi dan screenshot yang disertakan sebagai bukti
  validasi isu nyata dalam berkas proyek yang diperiksa.
- Baseline Traffic Stats Juli 2026 bukan observasi konvoi 24 Mei 2026.
- Baseline kanonis memiliki 38 arc; retry menggabungkan data 45 dari 48 arc.
  Arc 12, 15, dan 35 tetap tidak terobservasi.
- Cakupan rendah pada beberapa arc penting min-cut, terutama arc 44 dan 45.
- Traffic Stats memberi kecepatan/waktu tempuh dan cakupan, bukan volume
  kendaraan atau kapasitas jalan terukur.
- Nilai `C0`, pengurangan `red`, `beban_dasar`, demand, dan kapasitas parkir
  perlu divalidasi dengan standar resmi atau survei lapangan.
- Kapasitas diasumsikan statis selama horizon satu jam; model belum menangkap
  perubahan kondisi lalu lintas real-time.
- Eksperimen gangguan yang tersedia mengubah kapasitas seluruh jalan dan
  hasilnya tetap terbatasi parkir; belum ada penutupan satu arc secara
  terisolasi.
- Data validasi gabungan 17 arc menghasilkan korelasi Spearman sekitar -0,02
  dan -0,10. Hasil ini tidak mendukung klaim validasi model.
- Benchmark waktu pada graf kecil hanya indikatif dan belum cukup untuk
  menyimpulkan performa umum algoritma.

### 5.3 Rencana pengembangan

1. Tambahkan sumber berita/laporan resmi dan bukti kuantitatif untuk
   memvalidasi isu yang diangkat.
2. Validasi jumlah lajur, kapasitas, demand, dan kapasitas/okupansi parkir
   dengan survei lapangan atau standar resmi yang benar-benar dirujuk.
3. Akuisisi data pada tanggal dan koridor yang relevan; tandai eksplisit
   bagian yang tetap berupa proxy.
4. Uji perubahan satu arc (penutupan atau penurunan kapasitas) dan bandingkan
   recomputation kedua algoritma.
5. Jika ingin mengklaim algoritma advance dinamis, implementasikan dan ukur
   pembaruan inkremental; Dinic pada program saat ini bukan algoritma
   incremental-dynamic.
6. Untuk riset lanjutan, bandingkan dengan graf lebih besar dan beberapa
   pengulangan/lingkungan uji yang tercatat.

## 6. Rencana Alur Video 30-40 Menit

Target durasi: **35 menit**. Sesuaikan pembagian bicara dengan jumlah anggota;
semua anggota wajib tampil atau memberikan voice-over aktif dengan porsi
seimbang.

| Waktu video | Bagian brief | Isi dan visual utama |
|---|---|---|
| 00:00-06:00 | Isu kontemporer dan fishbone (5-7 menit) | Tampilkan berita/laporan terverifikasi, angka urgensi, lalu diagram fishbone dan akar masalah yang dipilih |
| 06:00-15:00 | Pemodelan graf dan bobot (8-10 menit) | Pemetaan vertex/edge, tipe graf, jumlah vertex, formula kapasitas, contoh hitung, sumber/asumsi |
| 15:00-24:00 | Algoritma dan pipeline (8-10 menit) | Konsep Ford-Fulkerson vs Dinic, input-proses-output, struktur CSV, verifikasi hasil; jangan membaca kode baris demi baris |
| 24:00-31:00 | Benchmark dan gangguan (6-8 menit) | Tabel waktu/operasi, sapuan parkir, dampak gangguan jalan, recomputation dan keterbatasan eksperimen dinamis |
| 31:00-35:00 | Temuan, batasan, future work, penutup (3-5 menit) | Insight yang kembali ke isu, keterbatasan data, rencana perbaikan, refleksi peran anggota |

Tambahkan chapter/timestamp pada deskripsi video. Pastikan tiap anggota
mendapat porsi penjelasan yang seimbang; nama dan pembagian waktu aktual perlu
diisi oleh kelompok.

## 7. Daftar Berkas Pendukung

Sertakan berkas yang memungkinkan dosen menilai model, data, dan hasil. CSV
lengkap dapat ditempatkan di lampiran digital/repository; isi laporan utama
sebaiknya menampilkan tabel dan grafik yang relevan, bukan menyalin seluruh
baris data.

| Tujuan | Berkas |
|---|---|
| Kode solver | `maxflow_konvoi.py` dan `algoritma.py` |
| Data graf | `data/vertices.csv`, `data/edges.csv`, `data/flow_arcs.csv` |
| Baseline proxy | `baseline_proxy_minggu_juli_2026.csv` |
| Ringkasan cakupan retry | `retry_all_ringkasan_per_arc.csv` |
| Validasi eksploratori | `retry_all_validasi_model.csv` |
| Hasil utama | `hasil_konvoi_parkir_sweep/ringkasan_skenario.csv` dan `hasil_konvoi_parkir_sweep/eksperimen_parkir.csv` |
| Gangguan dan demand | `hasil_konvoi_parkir_sweep/eksperimen_gangguan.csv` dan `hasil_konvoi_parkir_sweep/eksperimen_demand.csv` |
| Visualisasi tambahan | `peta_konvoi.html` dapat dibuat ulang oleh program; tidak wajib untuk paket minimum |
| Metode dan instruksi jalan | `README.md`, `DEMO_BASELINE_PROXY_JULI_2026.md`, dan `TRAFFIC_BASELINE_HANDOFF.md` |

`retry_remaining_validasi_model.csv` memuat 17 baris validasi yang sama dengan
`retry_all_validasi_model.csv` pada data yang diperiksa. Untuk menghindari
duplikasi, gunakan berkas validasi gabungan sebagai lampiran utama kecuali
kelompok memiliki alasan untuk menunjukkan asal retry secara terpisah.

## 8. Checklist Sebelum Pengumpulan

- [ ] Lengkapi berita/laporan resmi, URL, tanggal, cuplikan layar, serta angka
      urgensi yang benar-benar didukung sumber.
- [ ] Tampilkan bukti pengambilan data Traffic Stats/Google Maps dan terangkan
      bahwa data Juli hanya proxy, bukan data aktual konvoi.
- [ ] Tambahkan sumber standar atau survei yang memvalidasi parameter
      kapasitas; jika tidak tersedia, nyatakan parameternya sebagai asumsi.
- [ ] Tambahkan eksperimen penutupan/perubahan satu arc bila bagian graf
      dinamis diwajibkan sebagai demonstrasi langsung.
- [ ] Cantumkan nama, NIM, kelas, dan pembagian bicara semua anggota.
- [ ] Pastikan video 30-40 menit, chapter ada di deskripsi, audio jelas, dan
      semua anggota berkontribusi seimbang.
- [ ] Unggah kode, dataset graf, dan berkas presentasi ke repositori kelompok.
- [ ] Gunakan format nama video/playlist kelas sesuai ketentuan dosen; judul
      video maksimal 10 kata.
- [ ] Jangan membacakan kode baris demi baris.

## Kesimpulan

Proyek berhasil mengimplementasikan dan membandingkan dua algoritma max-flow
serta menunjukkan bagaimana min-cut berubah pada variasi kapasitas parkir.
Kesimpulan yang dapat dipertahankan adalah kesimpulan **di bawah parameter
model yang dinyatakan**. Dengan data yang tersedia, proyek belum dapat
menyatakan bahwa angka tersebut mengukur atau membuktikan kondisi aktual
parkir liar maupun arus kendaraan saat konvoi Persib.
