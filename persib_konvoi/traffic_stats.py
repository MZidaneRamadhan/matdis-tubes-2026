#!/usr/bin/env python3
"""
traffic_stats.py - Permintaan dan pengolahan data historis TomTom Traffic Stats (Route Analysis)
untuk kasus konvoi juara Persib 24 Mei 2026, memakai graf di data/ (vertices.csv, flow_arcs.csv, edges.csv).

Langkah:
  python traffic_stats.py buat                  -> ts_jobs/ts_job_N.json (tanpa API key)
  export TRAFFICSTATS_API_KEY="..."             -> key dari MOVE Portal (BUKAN key Maps yang dipakai tomtom_flow.py)
  python traffic_stats.py kirim                 -> kirim semua job (mode MANUAL: kamu bisa cek cakupan dulu)
  python traffic_stats.py status                -> cek status dan cakupan jalan; tambahkan --terima untuk menerima
  python traffic_stats.py unduh                 -> unduh hasil job yang sudah DONE ke ts_hasil/
  python traffic_stats.py olah                  -> ringkasan, perbandingan konvoi vs hari biasa, validasi terhadap model
Konfigurasi tanggal dan jam: config_trafficstats.json
"""
import argparse
import csv
import glob
import gzip
import json
import math
import os
import sys
import urllib.error
import urllib.request
from collections import defaultdict

from maxflow_konvoi import load

BASE = os.environ.get("TRAFFICSTATS_BASE_URL", "https://api.tomtom.com")
JOBS_DIR, RESULT_DIR, PREFIX = "ts_jobs", "ts_hasil", "ts"   # dapat diganti lewat --jobs-dir, --hasil-dir, --prefix


# ------------------------------------------------------------ util
def load_cfg(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def api_key():
    key = os.environ.get("TRAFFICSTATS_API_KEY", "")
    if not key:
        sys.exit('Set dulu key MOVE Portal: export TRAFFICSTATS_API_KEY="..." (bukan key Maps).')
    return key


def http(method, url, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else (b"" if method == "POST" else None)
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code} dari {url.split('?')[0]}: {e.read().decode('utf-8', 'replace')[:300]}")
    except urllib.error.URLError as e:
        sys.exit(f"Gagal terhubung: {e.reason}")
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    return raw


def fmt_hours(h0, h1):
    return [f"{h:02d}:00-{h + 1:02d}:00" for h in range(h0, h1)]


# ------------------------------------------------------------ buat
def build_request_parts(cfg, verts, arcs):
    routes, peta = [], {}
    for a in arcs:
        if a["jenis_arc"] != "jalan":
            continue
        p, q = verts[a["dari"]], verts[a["ke"]]
        if p["lat"] is None or q["lat"] is None:
            continue
        name = f"arc{a['arc_id']}|edge{a['edge_id']}|{a['dari']}>{a['ke']}"
        routes.append({
            "name": name,
            "start": {"latitude": p["lat"], "longitude": p["lon"]},
            "via": [{"latitude": round((p["lat"] + q["lat"]) / 2, 6), "longitude": round((p["lon"] + q["lon"]) / 2, 6)}],
            "end": {"latitude": q["lat"], "longitude": q["lon"]},
            "fullTraversal": cfg["fullTraversal"], "zoneId": cfg["zoneId"], "probeSource": cfg["probeSource"],
        })
        peta[name] = {"arc_id": a["arc_id"], "edge_id": a["edge_id"], "dari": a["dari"], "ke": a["ke"]}

    date_ranges = []
    for t in cfg["tanggal"]:
        if t.get("aktif", True):
            d = {"name": t["name"], "from": t["from"], "to": t["to"]}
            for k in ("exclusions", "excludedDaysOfWeek"):
                if t.get(k):
                    d[k] = t[k]
            date_ranges.append(d)
    j = cfg["jam"]
    names = [f"Dasar {j['dasar']}"] + fmt_hours(j["mulai"], j["akhir"])
    times = [j["dasar"]] + fmt_hours(j["mulai"], j["akhir"])   # set pertama = Base Set untuk rasio waktu tempuh
    time_sets = [{"name": n, "timeGroups": [{"days": cfg["hari"], "times": [t]}]} for n, t in zip(names, times)]
    return routes, peta, date_ranges, time_sets


def cmd_buat(args):
    cfg = load_cfg(args.config)
    verts, arcs, _ = load(args.data)
    routes, peta, drs, tss = build_request_parts(cfg, verts, arcs)
    if args.maks_rute and args.maks_rute < len(routes):          # contoh sebar merata, untuk uji cakupan kecil
        step = len(routes) / args.maks_rute
        routes = [routes[int(i * step)] for i in range(args.maks_rute)]
        peta = {r["name"]: peta[r["name"]] for r in routes}
    if len(tss) > 24 or len(drs) > 24:
        sys.exit("Maksimum 24 time set dan 24 date range per job.")
    os.makedirs(JOBS_DIR, exist_ok=True)
    for old in glob.glob(os.path.join(JOBS_DIR, "ts_job_*.json")):
        os.remove(old)
    n = cfg["max_rute_per_job"]
    chunks = [routes[i:i + n] for i in range(0, len(routes), n)]
    for i, ch in enumerate(chunks, 1):
        save_json(os.path.join(JOBS_DIR, f"ts_job_{i}.json"), {
            "jobName": f"{cfg.get('label', 'Persib konvoi 24 Mei 2026')} - bagian {i} dari {len(chunks)}",
            "distanceUnit": cfg["distanceUnit"], "acceptMode": cfg["acceptMode"],
            "routes": ch, "dateRanges": drs, "timeSets": tss})
    save_json(os.path.join(JOBS_DIR, "rute_peta.json"), peta)
    print(f"{len(routes)} rute (satu per arc jalan) -> {len(chunks)} job; {len(drs)} date range; {len(tss)} time set")
    print("Date range aktif:", "; ".join(d["name"] for d in drs))
    print(f"File ada di {JOBS_DIR}/. Kirim lewat API: python traffic_stats.py kirim")
    print(f"Atau manual: curl -X POST -H 'Content-type: application/json' -d @{JOBS_DIR}/ts_job_1.json "
          "'https://api.tomtom.com/traffic/trafficstats/routeanalysis/1?key=KEY_MOVE'")


# ------------------------------------------------------------ kirim / status / unduh
def jobs_path():
    return os.path.join(JOBS_DIR, "jobs.json")


def cmd_kirim(args):
    key = api_key()
    files = sorted(glob.glob(os.path.join(JOBS_DIR, "ts_job_*.json")))
    if not files:
        sys.exit("Belum ada ts_jobs/ts_job_*.json. Jalankan: python traffic_stats.py buat")
    jobs = []
    for fpath in files:
        with open(fpath, encoding="utf-8") as f:
            body = json.load(f)
        resp = json.loads(http("POST", f"{BASE}/traffic/trafficstats/routeanalysis/1?key={key}", body))
        print(f"{os.path.basename(fpath)} -> jobId {resp.get('jobId')} ({resp.get('responseStatus')})")
        jobs.append({"file": os.path.basename(fpath), "jobId": str(resp.get("jobId")), "state": "NEW"})
    save_json(jobs_path(), jobs)
    print("Maks. 5 job berjalan bersamaan; sisanya antre. Jangan kirim ulang, cukup cek: python traffic_stats.py status")


def coverage_summary(url, threshold):
    data = json.loads(http("GET", url))
    per_route = defaultdict(list)
    for s in data.get("summaries", []):
        if s.get("networkLength"):
            per_route[s["locationName"]].append(s["coveredNetworkLength"] / s["networkLength"])
    low = {r: min(v) for r, v in per_route.items() if min(v) < threshold}
    avg = sum(min(v) for v in per_route.values()) / len(per_route) if per_route else 0
    return len(per_route), avg, low


def cmd_status(args):
    key = api_key()
    if not os.path.exists(jobs_path()):
        sys.exit("Belum ada jobs.json. Jalankan dulu: python traffic_stats.py kirim")
    cfg = load_cfg(args.config)
    with open(jobs_path(), encoding="utf-8") as f:
        jobs = json.load(f)
    for j in jobs:
        st = json.loads(http("GET", f"{BASE}/traffic/trafficstats/status/1/{j['jobId']}?key={key}"))
        j["state"] = st.get("jobState", "?")
        if st.get("urls"):
            j["urls"] = st["urls"]
        print(f"{j['file']}  jobId {j['jobId']}: {j['state']}")
        if j["state"] == "NEED_CONFIRMATION" and st.get("sampleDetailsUrl"):
            n, avg, low = coverage_summary(st["sampleDetailsUrl"], cfg["ambang_cakupan"])
            print(f"   cakupan data jalan: rata-rata terburuk per rute {avg:.0%} dari {n} rute")
            for r, v in sorted(low.items(), key=lambda x: x[1])[:8]:
                print(f"   ! cakupan rendah ({v:.0%}): {r}")
            if args.terima:
                http("POST", f"{BASE}/traffic/trafficstats/status/1/{j['jobId']}/accept?key={key}")
                print("   -> diterima, pemrosesan dilanjutkan")
            else:
                print("   Cakupan cukup? Jalankan: python traffic_stats.py status --terima")
    save_json(jobs_path(), jobs)


def cmd_unduh(args):
    if not os.path.exists(jobs_path()):
        sys.exit("Belum ada jobs.json.")
    os.makedirs(RESULT_DIR, exist_ok=True)
    with open(jobs_path(), encoding="utf-8") as f:
        jobs = json.load(f)
    for j in jobs:
        if j.get("state") != "DONE":
            print(f"{j['file']}: belum DONE ({j.get('state')}), dilewati. Jalankan status dulu.")
            continue
        cand = [u for u in j.get("urls", []) if "json" in u.lower() and "geo" not in u.lower()]
        if not cand:
            print(f"{j['file']}: tautan JSON tidak ditemukan di respons")
            continue
        out = os.path.join(RESULT_DIR, f"job_{j['jobId']}.json")
        with open(out, "wb") as f:
            f.write(http("GET", cand[0]))
        print(f"{j['file']}: tersimpan di {out}")


# ------------------------------------------------------------ olah
def hour_of(name):
    try:
        return int(name.split(":")[0])
    except ValueError:
        return None


def ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(x, y):
    if len(x) < 4:
        return None
    rx, ry = ranks(x), ranks(y)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return num / den if den else None


def write_csv(path, rows):
    if not rows:
        return
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def cmd_olah(args):
    cfg = load_cfg(args.config)
    peta_path = os.path.join(JOBS_DIR, "rute_peta.json")
    if not os.path.exists(peta_path):
        sys.exit(f"{peta_path} tidak ada. Jalankan: python traffic_stats.py buat")
    with open(peta_path, encoding="utf-8") as f:
        peta = json.load(f)
    files = sorted(glob.glob(os.path.join(RESULT_DIR, "*.json")))
    if not files:
        sys.exit(f"Tidak ada hasil di {RESULT_DIR}/ (jalankan unduh, atau taruh file JSON hasil di folder itu).")

    rows = []
    for fpath in files:
        with open(fpath, "rb") as f:
            raw = f.read()
        if raw[:2] == b"\x1f\x8b":
            raw = gzip.decompress(raw)
        res = json.loads(raw)
        dr = {d["@id"]: d["name"] for d in res["dateRanges"]}
        ts = {t["@id"]: t["name"] for t in res["timeSets"]}
        for rt in res["routes"]:
            info = peta.get(rt["routeName"], {})
            samples = defaultdict(list)
            for seg in rt.get("segmentResults", []):
                for st in seg.get("segmentTimeResults", []):
                    if st.get("normalizedSampleSize") is not None:
                        samples[(st["dateRange"], st["timeSet"])].append(st["normalizedSampleSize"])
            for s in rt.get("summaries", []):
                key = (s["dateRange"], s["timeSet"])
                dist, cov = s.get("distance") or 0, s.get("coveredDistance") or 0
                rows.append({
                    "arc_id": info.get("arc_id", ""), "edge_id": info.get("edge_id", ""),
                    "dari": info.get("dari", ""), "ke": info.get("ke", ""), "rute": rt["routeName"],
                    "tanggal": dr[s["dateRange"]], "jam": ts[s["timeSet"]],
                    "jarak_m": round(dist, 1), "jarak_tercakup_m": round(cov, 1),
                    "cakupan": round(cov / dist, 3) if dist else "",
                    "kecepatan_harmonik_kmh": s.get("harmonicAverageSpeed", ""),
                    "waktu_tempuh_rata2_s": s.get("averageTravelTime", ""),
                    "rasio_vs_dasar": s.get("averageTravelTimeRatio", ""),
                    "sampel_rata2": round(sum(samples[key]) / len(samples[key]), 3) if samples.get(key) else "",
                })
    write_csv(f"{PREFIX}_ringkasan_per_arc.csv", rows)
    print(f"{PREFIX}_ringkasan_per_arc.csv: {len(rows)} baris dari {len(files)} file hasil")

    idx = {(r["rute"], r["tanggal"], r["jam"]): r for r in rows}
    comp, rute_list = [], sorted({r["rute"] for r in rows})
    jam_list = [j for j in dict.fromkeys(r["jam"] for r in rows) if hour_of(j) is not None and not j.startswith("Dasar")]
    for ev, base in cfg["pasangan_perbandingan"]:
        for rute in rute_list:
            for jam in jam_list:
                a, b = idx.get((rute, ev, jam)), idx.get((rute, base, jam))
                if not a or not b:
                    continue
                try:
                    tt_a, tt_b = float(a["waktu_tempuh_rata2_s"]), float(b["waktu_tempuh_rata2_s"])
                    v_a, v_b = float(a["kecepatan_harmonik_kmh"]), float(b["kecepatan_harmonik_kmh"])
                except (TypeError, ValueError):
                    continue
                comp.append({
                    "pembanding": f"{ev} vs {base}", "arc_id": a["arc_id"], "edge_id": a["edge_id"], "rute": rute,
                    "jam": jam, "waktu_tempuh_kejadian_s": tt_a, "waktu_tempuh_biasa_s": tt_b,
                    "rasio_waktu_tempuh": round(tt_a / tt_b, 3) if tt_b else "",
                    "rasio_kecepatan": round(v_a / v_b, 3) if v_b else "",
                    "cakupan_min": min(float(a["cakupan"] or 0), float(b["cakupan"] or 0)),
                })
    write_csv(f"{PREFIX}_perbandingan_konvoi.csv", comp)
    print(f"{PREFIX}_perbandingan_konvoi.csv: {len(comp)} baris")

    # validasi terhadap model: korelasi peringkat antara perlambatan teramati dan indikator model per arc
    if not os.path.exists(args.model) or not cfg["pasangan_perbandingan"]:
        print("(Validasi terhadap model dilewati: file model tidak ditemukan atau pasangan_perbandingan kosong)")
        return
    ev0 = cfg["pasangan_perbandingan"][0]
    label = f"{ev0[0]} vs {ev0[1]}"
    j0, j1 = [int(x.split(":")[0]) for x in cfg["jendela_validasi"].split("-")]
    obs = defaultdict(list)
    for c in comp:
        h = hour_of(c["jam"])
        if c["pembanding"] == label and c["rasio_kecepatan"] != "" and j0 <= h < j1 and c["cakupan_min"] >= cfg["ambang_cakupan"]:
            obs[c["arc_id"]].append(1 - c["rasio_kecepatan"])
    model = {}
    with open(args.model, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r["skenario"] == args.skenario_model and r["jenis_arc"] == "jalan":
                try:
                    n, e = float(r["kapasitas_normal"]), float(r["kapasitas_efektif"])
                    model[r["arc_id"]] = {"penurunan": 1 - e / n, "utilisasi": float(r["utilisasi"] or 0)}
                except ValueError:
                    pass
    val = []
    for arc, v in sorted(obs.items(), key=lambda x: int(x[0]) if x[0].isdigit() else 0):
        if arc in model:
            val.append({"arc_id": arc, "perlambatan_teramati": round(sum(v) / len(v), 3),
                        "penurunan_kapasitas_model": round(model[arc]["penurunan"], 3),
                        "utilisasi_model": round(model[arc]["utilisasi"], 3)})
    write_csv(f"{PREFIX}_validasi_model.csv", val)
    print(f"{PREFIX}_validasi_model.csv: {len(val)} arc (jendela {cfg['jendela_validasi']}, {label})")
    if len(val) >= 4:
        obsv = [r["perlambatan_teramati"] for r in val]
        for nama, kol in (("penurunan kapasitas model", "penurunan_kapasitas_model"), ("utilisasi model", "utilisasi_model")):
            rho = spearman(obsv, [r[kol] for r in val])
            print(f"  korelasi peringkat (Spearman) perlambatan teramati vs {nama}: "
                  + (f"{rho:.2f}" if rho is not None else "tak terdefinisi (nilai model konstan)"))
    else:
        print("  Arc terlalu sedikit untuk korelasi (butuh minimal 4 dengan cakupan cukup).")


# ------------------------------------------------------------ main
def main():
    p = argparse.ArgumentParser(description="TomTom Traffic Stats untuk kasus konvoi Persib 24 Mei 2026")
    p.add_argument("--data", default="data")
    p.add_argument("--config", default="config_trafficstats.json")
    p.add_argument("--model", default=os.path.join("hasil_konvoi", "aliran_per_arc.csv"))
    p.add_argument("--skenario-model", default="konvoi_jalan_saja")
    p.add_argument("--jobs-dir", default="ts_jobs", help="folder file permintaan job (pisahkan per konfigurasi agar tidak saling menimpa)")
    p.add_argument("--hasil-dir", default="ts_hasil", help="folder hasil unduhan")
    p.add_argument("--maks-rute", type=int, default=0, help="batasi jumlah rute (dipilih merata) untuk uji cakupan kecil; 0 = semua")
    p.add_argument("--prefix", default="ts", help="awalan nama CSV keluaran olah")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("buat").set_defaults(func=cmd_buat)
    sub.add_parser("kirim").set_defaults(func=cmd_kirim)
    s = sub.add_parser("status"); s.add_argument("--terima", action="store_true"); s.set_defaults(func=cmd_status)
    sub.add_parser("unduh").set_defaults(func=cmd_unduh)
    sub.add_parser("olah").set_defaults(func=cmd_olah)
    args = p.parse_args()
    global JOBS_DIR, RESULT_DIR, PREFIX
    JOBS_DIR, RESULT_DIR, PREFIX = args.jobs_dir, args.hasil_dir, args.prefix
    args.func(args)


if __name__ == "__main__":
    main()
