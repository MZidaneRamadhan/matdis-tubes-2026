# Bahan Presentasi: Simulasi Max-Flow, dengan Baseline Proxy Juli 2026 sebagai Konteks

## Pesan utama

Program menghitung max-flow dan min-cut pada model jaringan jalan menuju
kantong parkir. Data Traffic Stats Juli 2026 dipakai sebagai **baseline proxy**
untuk memberi konteks kecepatan dan waktu tempuh; data itu bukan pengamatan
langsung konvoi Persib 24 Mei 2026 dan bukan pengukuran kapasitas jalan.
Baseline proxy tidak menjadi input numerik solver. Sapuan kapasitas parkir
adalah eksperimen sensitivitas model; eksperimen demand dan gangguan jalan
merupakan skenario tambahan.

---

## Slide 1 — Tujuan dan pertanyaan

**Judul:** Analisis Max-Flow/Min-Cut Jaringan Konvoi Persib

- Memodelkan pergerakan kendaraan dari sumber `S0` menuju tujuan `T` melalui
  pintu masuk, jaringan jalan, dan kantong parkir.
- Menentukan aliran maksimum yang dapat dilayani jaringan dan ruas/kapasitas
  yang menjadi min-cut.
- Menguji kapan bottleneck bergeser dari parkir ke jalan saat kapasitas parkir
  model dinaikkan.

**Narasi:** Max-flow di sini adalah hasil perhitungan pada graf dan parameter
model, bukan angka max-flow yang dikembalikan oleh TomTom.

**Visual:** Diagram sederhana `S0 -> S -> pintu masuk -> jalan -> parkir -> T`.

---

## Slide 2 — Data dan perubahan pendekatan

- Tujuan awal: mencari data lalu lintas pada tanggal konvoi, 24 Mei 2026.
- Data historis tanggal tersebut tidak berhasil diperoleh secara lengkap dari
  TomTom Traffic Stats.
- Analisis kemudian menggunakan data AAF dan hari biasa Juli 2026 sebagai
  **proxy kondisi lalu lintas**, bukan sebagai data konvoi Mei.
- Route Analysis memberi indikator perjalanan per rute: kecepatan harmonik,
  waktu tempuh, rasio terhadap time set dasar, dan cakupan.

**Narasi:** API tidak memberikan max-flow atau jumlah kendaraan. Max-flow
dihitung oleh program dari kapasitas arc dan demand yang ditetapkan.

**Visual:** Alur `Traffic Stats -> indikator kecepatan/waktu -> konteks proxy`;
dan terpisah `kapasitas + demand model -> max-flow/min-cut`.

---

## Slide 3 — Cakupan dan kualitas baseline proxy

Baseline utama: `baseline_proxy_minggu_juli_2026.csv`.

- 684 baris: 38 arc × 18 time set.
- Arc tersedia: 1-10, 16-30, dan 36-48 (38 dari 48 arc yang direncanakan).
- Ini baseline kanonis; retry terisolasi menambah hasil untuk arc 11, 13, 14,
  dan 31-34. Gabungan respons mentah mencakup 45 arc.
- Arc 12, 15, dan 35 tetap tidak terobservasi setelah job satu-rute ditolak.
- Cakupan rata-rata: 56,0%.
- 149 baris memiliki cakupan >= 80%; 535 baris di bawah 80%.
- Time set: base 02:00-04:00 dan jam 07:00-24:00. Data 06:00-07:00 tidak
  tersedia.
- Ringkasan retry ada di `retry_all_ringkasan_per_arc.csv`; cakupannya
  bervariasi dan bukan pengganti baseline kanonis.

**Narasi:** Data rendah cakupannya tetap ditandai, bukan diisi nol. Untuk
perbandingan, prioritaskan baris dengan cakupan minimal 80%.

**Visual:** Diagram batang jumlah baris cakupan memadai vs rendah; peta/rute
arc tersedia vs belum tersedia.

---

## Slide 4 — Transformasi masalah nyata menjadi graf

### Vertex (V)

Setiap simpul fisik merepresentasikan lokasi penting atau titik temu ruas pada
koridor:

- 2 titik rute Gmaps: `GS` (Gedung Sate) dan `VD` (Viaduct).
- 4 pintu masuk kawasan: `E1`–`E4`.
- 10 simpul koridor/persimpangan: `J1`–`J10`.
- 7 kantong parkir: `P1`–`P7`.
- 3 simpul bantu algoritma: `S0` (sumber demand), `S` (gerbang sumber), dan
  `T` (sink).

Jadi terdapat **26 vertex** (23 fisik + 3 virtual), melebihi syarat minimal
20 vertex untuk Max-Flow.

### Edge dan jenis graf (E)

- 27 edge fisik mewakili ruas jalan yang menghubungkan lokasi tersebut.
- `two` berarti ruas dua arah dan diekspansi menjadi dua arc berlawanan arah;
  `one` berarti hanya satu arah.
- Edge `GS–E1` ditandai `ikut_aliran=False`: ada pada data/peta ruas, tetapi
  tidak masuk jaringan aliran solver.
- Setelah ekspansi arah serta penambahan arc demand, sumber, dan parkir,
  jaringan solver memiliki **60 arc berarah**: 48 arc jalan, 1 arc demand,
  4 arc sumber, dan 7 arc parkir.

Graf yang dipakai adalah **graf berarah berkapasitas**; bobot arc menyatakan
kapasitas, bukan jarak. Pemeriksaan `flow_arcs.csv` menemukan 0 pasangan
`from -> to` yang berulang, sehingga jaringan ini bukan multigraf berdasarkan
pasangan terarah. Arc dua arah muncul sebagai dua arah yang berbeda, bukan
dua edge paralel searah.

**Aturan ketetanggaan:** dua vertex fisik terhubung jika ada ruas jalan yang
dimodelkan di antara keduanya; arah arc mengikuti aturan satu/dua arah pada
data. Arc bantu menghubungkan sumber ke pintu masuk dan kantong parkir ke
sink.

**Catatan Graph Coloring:** dokumen ini menguji Max-Flow, bukan Graph Coloring.
Jangan memakai graf jalan ini untuk pewarnaan tanpa mendefinisikan makna
konflik. Jika algoritma pewarnaan juga diwajibkan, buat graf konflik terpisah
(misalnya vertex = gerakan kendaraan pada persimpangan, edge = dua gerakan
yang tidak boleh mendapat fase hijau bersamaan) dengan sedikitnya 10–15
vertex dan aturan konflik yang dapat dibuktikan dari geometri/sinyal.

**Visual:** Graf dengan `S0 -> S -> E1..E4 -> J1..J10 -> P1..P7 -> T`;
bedakan simpul fisik dan virtual serta tampilkan panah arah.

---

## Slide 5 — Fungsi kapasitas dan kedalaman asumsi

Untuk tiap ruas jalan, model menghitung kapasitas tersedia dengan bentuk:

```text
C_dasar = jumlah_lajur × C0 × FC_edge × FC_model / smp_per_kendaraan
C_normal = max(0, C_dasar - beban_dasar)
C_konvoi = max(0, C_dasar × (1 - red × I_terdampak) - beban_dasar)
```

`I_terdampak` bernilai 1 untuk ruas yang ditandai terdampak dan 0 selainnya.
Parameter pada model saat ini: `C0=1.700 smp/jam/lajur`, `FC_edge=1`,
`FC_model=1`, `smp_per_kendaraan=1`, `red=0,4`, dan pengurangan `beban_dasar`
aktif. Nilai-nilai tersebut adalah **asumsi/placeholder proyek**, bukan
kapasitas hasil pengukuran TomTom dan bukan klaim standar resmi PKJI.

**Contoh hitung dari `data/edges.csv`:**

- Ruas 2 lajur, tanpa beban dasar, terdampak:
  `C_normal = 2 × 1.700 = 3.400`; `C_konvoi = 3.400 × 0,6 = 2.040
  smp/jam`.
- Ruas 4 lajur dengan `beban_dasar=1.932`, terdampak:
  `C_normal = 4 × 1.700 - 1.932 = 4.868`; `C_konvoi = 4 × 1.700 × 0,6 -
  1.932 = 2.148 smp/jam`.

**Mengapa bentuk ini:** jumlah lajur menjadi skala kapasitas awal; faktor
koreksi menyesuaikan kondisi ruas; beban dasar dikurangkan untuk mewakili
kapasitas yang sudah terpakai; `red` mensimulasikan pengurangan pada ruas
terdampak. Ini formulasi skenario yang transparan, tetapi belum tervalidasi
lapangan.

**Bukti dan batas justifikasi:** baseline Traffic Stats menyediakan kecepatan,
waktu tempuh, cakupan, dan sampel untuk sebagian rute. Data itu mendukung
konteks/perbandingan kondisi perjalanan, **bukan** nilai `C0`, volume arus,
atau `red=0,4`. Dalam berkas proyek saat ini belum ada rujukan PKJI resmi atau
survei volume yang memvalidasi parameter tersebut. Sebelum presentasi,
cantumkan sumber resmi yang benar-benar diperiksa atau nyatakan eksplisit
bahwa parameter adalah asumsi simulasi. Jangan menyebutnya angka standar.

**Visual:** Tampilkan rumus, definisi variabel, dan satu contoh 2 lajur.

---

## Slide 6 — Skenario bawaan dan hasil

| Skenario | Max-flow (smp/jam) | Demand tak terlayani | Min-cut |
|---|---:|---:|---|
| `normal` | 2.700 | 2.300 | Parkir, 2.700 |
| `konvoi` | 2.700 | 2.300 | Parkir, 2.700 |
| `normal_jalan_saja` | 18.243 | Tidak dihitung | Jalan, 18.243 |
| `konvoi_jalan_saja` | 12.803 | Tidak dihitung | Jalan, 12.803 |

Pada skenario jalan saja, kapasitas model turun 5.440 smp/jam (sekitar 29,8%)
dari normal ke konvoi. Ini berasal dari parameter kapasitas model, bukan
pengukuran TomTom.

**Narasi:** Pada skenario dengan demand dan kapasitas parkir sesuai input
model, parkir menjadi bottleneck sehingga max-flow normal dan konvoi
sama-sama 2.700.

**Visual:** Diagram batang max-flow empat skenario; tandai min-cut parkir/jalan.

---

## Slide 7 — Uji sensitivitas kapasitas parkir (utama)

Demand dibuat tak terbatas untuk mengisolasi kapasitas parkir. Semua arc parkir
dikalikan faktor yang sama; ini skenario sensitivitas, bukan proyeksi kapasitas
parkir nyata.

| Pengali parkir | Max-flow normal | Max-flow konvoi | Selisih |
|---:|---:|---:|---:|
| ×1 | 2.700 | 2.700 | 0 |
| ×2 | 5.400 | 5.400 | 0 |
| ×3 | 8.100 | 8.100 | 0 |
| ×4 | 10.800 | 10.723 | 77 |
| ×5 | 13.500 | 12.723 | 777 |
| ×6 | 16.200 | 12.803 | 3.397 |
| tak terbatas | 18.243 | 12.803 | 5.440 |

**Interpretasi:** Pada ×1-3, parkir tetap menjadi min-cut sehingga max-flow
normal dan konvoi sama. Mulai ×4 perbedaan kapasitas jalan tampak; pada ×6 dan
parkir tak terbatas, jalan menjadi bottleneck. Ini menjawab sensitivitas
struktur model, bukan membuktikan dampak aktual konvoi.

**Visual:** Grafik dua seri max-flow normal/konvoi terhadap pengali parkir;
tandai transisi min-cut parkir ke jalan.

---

## Slide 8 — Eksperimen tambahan: demand dan gangguan jalan

Kedua uji mempertahankan kapasitas parkir bawaan. Karena parkir tetap menjadi
bottleneck, hasil max-flow tidak berubah; uji ini bukan bukti bahwa jalan tidak
berpengaruh pada kondisi dengan kapasitas parkir berbeda.

| Uji | Variasi | Max-flow | Temuan |
|---:|---:|---:|---|
| Demand | 5.000–7.000 | 2.700 | demand tak terlayani bertambah |
| Gangguan jalan | faktor 1,0/0,9/0,8 | 2.700 | min-cut tetap parkir |

Faktor gangguan adalah asumsi skenario, bukan hasil ukur TomTom. Sapuan demand
dan gangguan jalan tersedia sebagai eksperimen tambahan di CSV.

---

## Slide 9 — Temuan utama dan batasan penelitian

### Temuan utama (Key Findings)

- Pada model saat ini, max-flow 2.700 smp/jam dan min-cut berada pada arc
  parkir untuk demand 5.000–7.000 smp/jam serta faktor jalan 1,0–0,8.
- Sapuan kapasitas parkir menunjukkan normal/konvoi mulai berbeda pada faktor
  ×4, dan mencapai 18.243/12.803 smp/jam saat parkir tak terbatas.
- Jika parkir dikeluarkan untuk mengisolasi jaringan jalan, kapasitas model
  turun dari 18.243 ke 12.803 smp/jam pada skenario konvoi. Ini menunjukkan
  hasil sensitif pada definisi dan parameter model, bukan ukuran arus nyata.
- Implikasi untuk isu konvoi: hasil simulasi membantu mengidentifikasi
  pertanyaan yang perlu diuji—kecukupan parkir dan pengelolaan demand—tetapi
  **tidak membuktikan** bahwa parkir adalah bottleneck aktual konvoi Persib.

### Batasan penelitian (Limitations)

- Data Juli 2026 bukan observasi konvoi Persib 24 Mei 2026.
- Baseline kanonis mencakup 38 arc; gabungan respons retry mencakup 45 dari
  48 arc. Arc 12, 15, dan 35 tetap tidak terobservasi. Cakupan rata-rata
  baseline 56%, dan time set 06:00–07:00 tidak tersedia.
- Traffic Stats tidak memberikan volume kendaraan atau kapasitas jalan
  terukur; kecepatan proxy tidak dikonversi langsung menjadi kapasitas.
- `C0=1.700`, `red=0,4`, beban dasar, demand 5.000 smp/jam, dan kapasitas
  parkir belum divalidasi dengan survei lapangan/rujukan standar yang
  dicantumkan dalam proyek.
- Kapasitas dianggap statis pada horizon satu jam; model belum menangkap
  perubahan waktu, cuaca, perilaku pengemudi, insiden, pengaturan lalu lintas,
  atau dinamika parkir secara terukur.
- Hasil min-cut bergantung pada kapasitas input. Karena parkir menjadi
  bottleneck pada skenario yang diuji, perubahan jalan dapat tertutup oleh
  kapasitas parkir yang tetap.
- Korelasi Spearman validasi awal pada 11 arc (0,07 dan -0,26) jauh di bawah
  nilai kritis kasar sekitar |rho|=0,62 untuk uji dua sisi 5%; hasil tidak
  dapat dibedakan dari nol dan hanya eksploratori. Hasil retry 17 arc
  (-0,02 dan -0,10) juga tidak mendukung klaim validasi.
- Graf 26 vertex memenuhi syarat ukuran Max-Flow; hasil dokumen ini tidak
  menyatakan telah memenuhi tugas Path Finding, MST, atau Graph Coloring.

**Kalimat penutup yang disarankan:** “Hasil ini adalah simulasi max-flow
berdasarkan model kapasitas dan skenario yang dinyatakan, dengan baseline
proxy Minggu Juli 2026 sebagai konteks kondisi lalu lintas—bukan pengukuran
langsung pada konvoi 24 Mei.”

---

## File pendukung dan reproduksi

### CSV data

- `baseline_proxy_minggu_juli_2026.csv`: baseline Minggu biasa Juli per arc
  dan time set.
- `baseline_update_ringkasan_per_arc.csv`: ringkasan seluruh data yang
  berhasil diunduh.
- `baseline_update_perbandingan_konvoi.csv`: perbandingan AAF Juli dengan
  hari biasa Juli; bukan perbandingan Persib Mei.
- `baseline_update_validasi_model.csv`: validasi terbatas berdasarkan filter
  cakupan.
- `retry_all_ringkasan_per_arc.csv`: ringkasan retry; 45 arc dan cakupan
  bervariasi, dengan arc 12, 15, dan 35 tetap tidak terobservasi.
- `data/vertices.csv`, `data/edges.csv`, dan `data/flow_arcs.csv`: definisi
  vertex, ruas fisik, arah, dan kapasitas arc model.
- `hasil_konvoi_parkir_sweep/eksperimen_parkir.csv`: hasil sapuan parkir utama.
- `hasil_konvoi_parkir_sweep/eksperimen_demand.csv` dan
  `hasil_konvoi_parkir_sweep/eksperimen_gangguan.csv`: skenario tambahan.
- `hasil_konvoi_demo/ringkasan_skenario.csv`: skenario bawaan dan min-cut.

### Perintah

Jalankan dari folder `persib_konvoi`:

```powershell
python maxflow_konvoi.py --out hasil_konvoi_parkir_sweep `
  --parkir-sweep 1 2 3 4 5 6 `
  --demand-sweep 5000 5500 6000 6500 7000 `
  --gangguan-faktor 1.0 0.9 0.8
```

Jangan masukkan API key atau URL bertanda tangan ke slide. Untuk mengulang
pengambilan data, gunakan alur `buat -> kirim -> status -> unduh`; `kirim`
menghubungi API dan dapat membuat job baru.
