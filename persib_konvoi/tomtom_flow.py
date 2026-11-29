#!/usr/bin/env python3
"""
tomtom_flow.py - Pengumpul dan penganalisis data TomTom Flow Segment Data
untuk tugas besar Matdis (max flow, kasus parkir liar saat konvoi Persib).

Dua mode:
  collect  : memanggil API TomTom berkala untuk semua edge di edges.csv
             dan menyimpan hasilnya ke tomtom_log.csv
  analyze  : membaca tomtom_log.csv, menghitung rasio kecepatan, delay,
             dan estimasi v/c (fungsi BPR) per edge dan per kondisi,
             lalu menulis edge_summary.csv

Contoh:
  export TOMTOM_API_KEY="isi_api_key_kamu"
  python tomtom_flow.py collect --kondisi hari_kerja_sibuk --interval 10 --jumlah 12
  python tomtom_flow.py collect --kondisi pertandingan --interval 5 --jumlah 24
  python tomtom_flow.py collect --kondisi jam_sibuk_pagi --mulai "2026-11-23 07:00" --interval 10 --jumlah 12
  python tomtom_flow.py analyze

Uji tanpa API key / tanpa internet:
  python tomtom_flow.py collect --mock --interval 0 --jumlah 3 --kondisi uji
  python tomtom_flow.py analyze
"""
import argparse
import csv
import json
import math
import os
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from statistics import mean

# zoom 0..22: makin tinggi, makin banyak jalan kecil yang dikenali. Zoom rendah membuat titik "menempel" ke jalan besar terdekat.
BASE_URL = "https://api.tomtom.com/traffic/services/4/flowSegmentData/absolute/{zoom}/json"
DEFAULT_ZOOM = 22
WIB = timezone(timedelta(hours=7))

EDGES_FILE = "edges.csv"
LOG_FILE = "tomtom_log.csv"
SUMMARY_FILE = "edge_summary.csv"

# Parameter standar fungsi BPR: t = t0 * (1 + ALPHA * (v/c) ** BETA)
ALPHA = 0.15
BETA = 4.0
MAX_VC = 1.2  # batas atas v/c; di atas ini hasil BPR tidak andal

LOG_FIELDS = [
    "timestamp_wib", "kondisi", "edge_id", "nama", "lat", "lon",
    "frc", "current_speed_kmh", "free_flow_speed_kmh",
    "current_travel_time_s", "free_flow_travel_time_s",
    "confidence", "road_closure", "speed_ratio", "delay_pct",
    "zoom", "seg_titik", "seg_panjang_km", "seg_awal", "seg_akhir",
]


# ---------------------------------------------------------------- util edge
def read_edges(path):
    """Baca edges.csv: edge_id,nama,lat,lon,kapasitas_smp_jam (kapasitas boleh kosong)."""
    if not os.path.exists(path):
        sys.exit(f"File {path} tidak ditemukan. Salin edges_template.csv menjadi {path} lalu isi.")
    edges = []
    with open(path, newline="", encoding="utf-8-sig") as f:   # utf-8-sig: aman untuk CSV berBOM
        for row in csv.DictReader(f):
            if not row.get("edge_id") or row["edge_id"].startswith("#"):
                continue
            cap = (row.get("kapasitas_smp_jam") or "").strip()
            edges.append({
                "edge_id": row["edge_id"].strip(),
                "nama": row["nama"].strip(),
                "lat": float(row["lat"]),
                "lon": float(row["lon"]),
                "kapasitas": float(cap) if cap else None,
            })
    if not edges:
        sys.exit(f"{path} kosong.")
    return edges


# ---------------------------------------------------------------- panggil API
def fetch_segment(lat, lon, key, zoom=DEFAULT_ZOOM, retries=3):
    """Panggil Flow Segment Data untuk titik (lat, lon). Kembalikan dict flowSegmentData."""
    params = urllib.parse.urlencode({"key": key, "point": f"{lat},{lon}", "unit": "KMPH"})
    url = f"{BASE_URL.format(zoom=zoom)}?{params}"
    for attempt in range(1, retries + 1):
        try:
            with urllib.request.urlopen(url, timeout=20) as resp:
                return json.loads(resp.read().decode("utf-8"))["flowSegmentData"]
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < retries:   # terlalu banyak permintaan
                time.sleep(5 * attempt)
                continue
            raise RuntimeError(f"HTTP {e.code} dari TomTom untuk titik {lat},{lon}") from e
        except urllib.error.URLError as e:
            if attempt < retries:
                time.sleep(2 * attempt)
                continue
            raise RuntimeError(f"Gagal terhubung ke TomTom: {e.reason}") from e


def haversine_km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def segment_geometry(seg):
    """Ringkas bentuk segmen yang dikembalikan TomTom: jumlah titik, panjang (km), titik awal, titik akhir."""
    pts = (seg.get("coordinates") or {}).get("coordinate") or []
    if isinstance(pts, dict):
        pts = [pts]
    coords = [(p["latitude"], p["longitude"]) for p in pts]
    if len(coords) < 2:
        return len(coords), "", "", ""
    km = sum(haversine_km(a, b) for a, b in zip(coords, coords[1:]))
    return (len(coords), round(km, 3),
            f"{coords[0][0]:.5f},{coords[0][1]:.5f}", f"{coords[-1][0]:.5f},{coords[-1][1]:.5f}")


def mock_segment(lat, lon):
    """Data palsu untuk menguji alur kerja tanpa API key."""
    free_speed = random.choice([30, 40, 50])
    cur_speed = max(5, int(free_speed * random.uniform(0.3, 1.0)))
    length_km = 0.4
    return {
        "frc": "FRC3",
        "currentSpeed": cur_speed,
        "freeFlowSpeed": free_speed,
        "currentTravelTime": int(length_km / cur_speed * 3600),
        "freeFlowTravelTime": int(length_km / free_speed * 3600),
        "confidence": round(random.uniform(0.5, 1.0), 2),
        "roadClosure": False,
        "coordinates": {"coordinate": [{"latitude": lat - 0.001, "longitude": lon - 0.001},
                                       {"latitude": lat + 0.001, "longitude": lon + 0.001}]},
    }


# ---------------------------------------------------------------- jadwal mulai
def parse_start(text):
    """Terima 'YYYY-MM-DD HH:MM' (atau dengan detik), atau 'HH:MM' (hari ini; bila sudah lewat, besok). Zona WIB."""
    now = datetime.now(WIB)
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text.strip(), fmt).replace(tzinfo=WIB)
        except ValueError:
            pass
    try:
        t = datetime.strptime(text.strip(), "%H:%M")
        start = now.replace(hour=t.hour, minute=t.minute, second=0, microsecond=0)
        return start if start > now else start + timedelta(days=1)
    except ValueError:
        sys.exit("Format --mulai salah. Pakai \"2026-11-23 07:00\" atau \"07:00\" (waktu WIB).")


def tunggu_sampai(start):
    now = datetime.now(WIB)
    if start <= now:
        print(f"Waktu mulai {start:%Y-%m-%d %H:%M} sudah lewat, langsung mulai.")
        return
    print(f"Menunggu sampai {start:%Y-%m-%d %H:%M:%S} WIB. Biarkan komputer menyala dan jendela terminal tetap terbuka.")
    while True:
        sisa = (start - datetime.now(WIB)).total_seconds()
        if sisa <= 0:
            break
        time.sleep(min(30, max(sisa, 0.5)))


# ---------------------------------------------------------------- collect
def collect(args):
    edges = read_edges(args.edges)
    key = os.environ.get("TOMTOM_API_KEY", "")
    if not args.mock and not key:
        sys.exit("Set dulu API key: export TOMTOM_API_KEY=\"...\" (atau pakai --mock untuk uji).")

    if args.mulai:
        tunggu_sampai(parse_start(args.mulai))

    new_file = not os.path.exists(args.log)
    with open(args.log, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=LOG_FIELDS)
        if new_file:
            writer.writeheader()

        for i in range(1, args.jumlah + 1):
            now = datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S")
            print(f"[{now}] pengambilan {i}/{args.jumlah} ({len(edges)} edge)")
            for e in edges:
                try:
                    seg = mock_segment(e["lat"], e["lon"]) if args.mock else fetch_segment(e["lat"], e["lon"], key, args.zoom)
                except RuntimeError as err:
                    print(f"  ! {e['edge_id']}: {err}")
                    continue

                cur_v, free_v = seg.get("currentSpeed"), seg.get("freeFlowSpeed")
                cur_t, free_t = seg.get("currentTravelTime"), seg.get("freeFlowTravelTime")
                n_pts, seg_km, seg_a, seg_b = segment_geometry(seg)
                ratio = round(cur_v / free_v, 3) if cur_v is not None and free_v else ""
                delay = round((cur_t - free_t) * 100.0 / free_t, 1) if cur_t is not None and free_t else ""
                writer.writerow({
                    "timestamp_wib": now, "kondisi": args.kondisi,
                    "edge_id": e["edge_id"], "nama": e["nama"], "lat": e["lat"], "lon": e["lon"],
                    "frc": seg.get("frc", ""),
                    "current_speed_kmh": cur_v, "free_flow_speed_kmh": free_v,
                    "current_travel_time_s": cur_t, "free_flow_travel_time_s": free_t,
                    "confidence": seg.get("confidence", ""),
                    "road_closure": seg.get("roadClosure", ""),
                    "speed_ratio": ratio, "delay_pct": delay,
                    "zoom": args.zoom, "seg_titik": n_pts, "seg_panjang_km": seg_km,
                    "seg_awal": seg_a, "seg_akhir": seg_b,
                })
                time.sleep(0.2)  # jeda kecil antar permintaan agar tidak kena limit
            f.flush()
            if i < args.jumlah:
                time.sleep(args.interval * 60)
    print(f"Selesai. Data tersimpan di {args.log}")


# ---------------------------------------------------------------- analisis
def bpr_vc(t, t0, alpha=ALPHA, beta=BETA, max_vc=MAX_VC):
    """
    Balik fungsi BPR: t = t0 * (1 + alpha * (v/c)^beta)
    => v/c = ((t/t0 - 1) / alpha) ** (1/beta)
    Mengembalikan (vc, terpotong). 'terpotong' = True jika hasil melebihi max_vc.
    """
    if not t0 or t is None or t <= t0:
        return 0.0, False
    vc = ((t / t0 - 1.0) / alpha) ** (1.0 / beta)
    if vc > max_vc:
        return max_vc, True
    return vc, False


def analyze(args):
    if not os.path.exists(args.log):
        sys.exit(f"{args.log} belum ada. Jalankan mode collect dulu.")
    caps = {e["edge_id"]: e["kapasitas"] for e in read_edges(args.edges)} if os.path.exists(args.edges) else {}

    groups = defaultdict(list)
    with open(args.log, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            try:
                conf = float(r["confidence"]) if r["confidence"] != "" else 0.0
                if conf < args.min_confidence:
                    continue
                groups[(r["edge_id"], r["kondisi"], r["nama"])].append({
                    "ratio": float(r["speed_ratio"]),
                    "delay": float(r["delay_pct"]),
                    "t": float(r["current_travel_time_s"]),
                    "t0": float(r["free_flow_travel_time_s"]),
                    "conf": conf,
                    "seg": (r.get("seg_awal", ""), r.get("seg_akhir", "")),
                    "km": r.get("seg_panjang_km", ""),
                })
            except (ValueError, KeyError):
                continue  # lewati baris yang datanya tidak lengkap

    fields = ["edge_id", "nama", "kondisi", "n_obs", "confidence_rata2",
              "rasio_kecepatan_rata2", "rasio_kecepatan_min",
              "delay_pct_rata2", "delay_pct_maks",
              "vc_estimasi_rata2", "vc_estimasi_maks", "sebagian_vc_terpotong",
              "kapasitas_smp_jam", "volume_estimasi_smp_jam", "segmen_id", "panjang_segmen_km"]
    rows = []
    seg_ids = {}
    for (edge_id, kondisi, nama), obs in sorted(groups.items()):
        vcs, clipped = [], 0
        for o in obs:
            vc, cut = bpr_vc(o["t"], o["t0"])
            vcs.append(vc)
            clipped += cut
        vc_mean = mean(vcs)
        cap = caps.get(edge_id)
        seg = obs[0]["seg"]
        if seg != ("", ""):
            seg_ids.setdefault(seg, f"S{len(seg_ids) + 1}")
        rows.append({
            "edge_id": edge_id, "nama": nama, "kondisi": kondisi, "n_obs": len(obs),
            "confidence_rata2": round(mean(o["conf"] for o in obs), 2),
            "rasio_kecepatan_rata2": round(mean(o["ratio"] for o in obs), 3),
            "rasio_kecepatan_min": round(min(o["ratio"] for o in obs), 3),
            "delay_pct_rata2": round(mean(o["delay"] for o in obs), 1),
            "delay_pct_maks": round(max(o["delay"] for o in obs), 1),
            "vc_estimasi_rata2": round(vc_mean, 3),
            "vc_estimasi_maks": round(max(vcs), 3),
            "sebagian_vc_terpotong": round(clipped / len(obs), 2),
            "kapasitas_smp_jam": cap if cap is not None else "",
            "volume_estimasi_smp_jam": round(min(vc_mean, 1.0) * cap) if cap is not None else "",  # arus nyata tidak melebihi kapasitas
            "segmen_id": seg_ids.get(seg, ""), "panjang_segmen_km": obs[0]["km"],
        })

    with open(args.summary, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

    print(f"{'edge':<8}{'kondisi':<22}{'n':>4}{'rasio':>8}{'delay%':>8}{'v/c':>7}")
    for r in rows:
        print(f"{r['edge_id']:<8}{r['kondisi']:<22}{r['n_obs']:>4}"
              f"{r['rasio_kecepatan_rata2']:>8}{r['delay_pct_rata2']:>8}{r['vc_estimasi_rata2']:>7}")
    shared = defaultdict(set)
    for r in rows:
        if r["segmen_id"]:
            shared[(r["kondisi"], r["segmen_id"])].add(r["edge_id"])
    dup = {k: v for k, v in shared.items() if len(v) > 1}
    if dup:
        print("\nPERINGATAN: beberapa ruas mendapat segmen TomTom yang SAMA, sehingga nilainya identik dan tidak bisa")
        print("dibandingkan antar ruas. Kemungkinan titik menempel ke jalan besar; coba --zoom lebih tinggi atau geser titik.")
        for (kond, sid), edges_ in sorted(dup.items()):
            print(f"  [{kond}] segmen {sid}: ruas {', '.join(sorted(edges_, key=lambda x: int(x) if x.isdigit() else 0))}")
    elif not seg_ids:
        print("\n(Log ini tidak memuat data segmen; ambil ulang dengan versi skrip terbaru untuk memeriksa tumpang tindih ruas.)")
    print(f"\nRingkasan tersimpan di {args.summary}")
    print("Catatan: v/c dari BPR kurang andal saat jalan sangat jenuh (lihat kolom sebagian_vc_terpotong).")


# ---------------------------------------------------------------- main
def main():
    p = argparse.ArgumentParser(description="Pengumpul dan analisis data TomTom Flow Segment")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("collect", help="ambil data dari TomTom secara berkala")
    c.add_argument("--edges", default=EDGES_FILE)
    c.add_argument("--log", default=LOG_FILE)
    c.add_argument("--kondisi", default="tanpa_label", help="label kondisi, mis. hari_kerja_sibuk / pertandingan")
    c.add_argument("--interval", type=float, default=10, help="jeda antar pengambilan (menit)")
    c.add_argument("--jumlah", type=int, default=6, help="berapa kali pengambilan")
    c.add_argument("--mulai", default=None,
                   help='jadwal mulai (WIB): "2026-11-23 07:00" atau "07:00"; skrip menunggu sampai waktu itu')
    c.add_argument("--zoom", type=int, default=DEFAULT_ZOOM,
                   help="zoom 0-22; 22 (bawaan) mengenali jalan kecil, zoom rendah menempel ke jalan besar")
    c.add_argument("--mock", action="store_true", help="pakai data palsu (uji tanpa API)")
    c.set_defaults(func=collect)

    a = sub.add_parser("analyze", help="hitung rasio kecepatan, delay, dan estimasi v/c")
    a.add_argument("--edges", default=EDGES_FILE)
    a.add_argument("--log", default=LOG_FILE)
    a.add_argument("--summary", default=SUMMARY_FILE)
    a.add_argument("--min-confidence", type=float, default=0.0,
                   help="buang data dengan confidence di bawah nilai ini (mis. 0.6 untuk hanya data cukup live)")
    a.set_defaults(func=analyze)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
