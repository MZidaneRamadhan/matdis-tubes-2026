#!/usr/bin/env python3
"""
maxflow_konvoi.py - Max flow kasus parkir liar saat konvoi Persib (data: vertices.csv + flow_arcs.csv)
Ford-Fulkerson (DFS) vs Dinic's, skenario normal vs konvoi.

Skenario bawaan:
  normal             : kapasitas_normal, demand dan kapasitas parkir sesuai data
  konvoi             : kapasitas_konvoi, demand dan kapasitas parkir sesuai data
  normal_jalan_saja  : kapasitas_normal, demand dan parkir tak terbatas -> kapasitas JARINGAN JALAN murni
  konvoi_jalan_saja  : kapasitas_konvoi, demand dan parkir tak terbatas

Output (folder hasil_konvoi/):
  ringkasan_skenario.csv  max flow, jumlah iterasi, waktu, min-cut, demand tak terlayani
  aliran_per_arc.csv      kapasitas efektif, flow, utilisasi, status min-cut tiap arc/ruas
  aliran_per_vertex.csv   aliran masuk/keluar tiap vertex, isi kantong parkir, sisi min-cut
  sensitivitas.csv        max flow untuk kombinasi tingkat konvoi x kapasitas parkir x mode demand
  eksperimen_demand.csv   demand 5000, 5500, ... dengan kapasitas jalan tetap
  eksperimen_gangguan.csv pengali kapasitas jalan 1,0, 0,9, 0,8 sebagai asumsi
  eksperimen_beban_dasar.csv sensitivitas max-flow terhadap beban dasar jalan
  eksperimen_parkir.csv   max flow normal/konvoi saat kapasitas parkir dinaikkan
  peta_konvoi.html        peta berlapis per skenario (butuh folium)
  titik_tomtom.csv        titik tengah tiap ruas untuk tomtom_flow.py

Contoh:
  python maxflow_konvoi.py
  python maxflow_konvoi.py --tomtom edge_summary.csv
"""
import argparse
import csv
import math
import os
import sys
import time

from algoritma import Network, ford_fulkerson, dinic, reachable_from

BIG = 10 ** 9   # pengganti INF
DEFAULT_BEBAN_DASAR_M = (1.0, 0.75, 0.5, 0.4, 0.3, 0.25, 0.2, 0.15, 0.1)


# ------------------------------------------------------------ baca data
def read_csv(path):
    if not os.path.exists(path):
        sys.exit(f"File {path} tidak ditemukan.")
    with open(path, newline="", encoding="utf-8-sig") as f:   # utf-8-sig: buang BOM Excel
        return list(csv.DictReader(f))


def to_bool(x):
    return str(x).strip().lower() in ("true", "1", "ya", "yes")


def to_cap(x, where):
    x = str(x).strip()
    if x.upper() == "INF":
        return BIG
    try:
        return float(x)
    except ValueError:
        sys.exit(f"{where}: kapasitas '{x}' bukan angka atau INF")


def load(data_dir):
    verts = {}
    for r in read_csv(os.path.join(data_dir, "vertices.csv")):
        verts[r["vertex_id"].strip()] = {
            "nama": r["nama"].strip(), "jenis": r["jenis"].strip(),
            "lat": float(r["latitude"]) if r.get("latitude") else None,
            "lon": float(r["longitude"]) if r.get("longitude") else None,
            "titik_macet": to_bool(r.get("titik_macet", "")),
            "kap_parkir": float(r["kapasitas_parkir"]) if r.get("kapasitas_parkir") else None,
        }
    arcs = []
    for r in read_csv(os.path.join(data_dir, "flow_arcs.csv")):
        a, b = r["from"].strip(), r["to"].strip()
        for v in (a, b):
            if v not in verts:
                sys.exit(f"flow_arcs.csv: arc {r['arc_id']} memakai vertex '{v}' yang tidak ada di vertices.csv")
        arcs.append({
            "arc_id": r["arc_id"].strip(), "dari": a, "ke": b, "jenis_arc": r["jenis_arc"].strip(),
            "kap_normal": to_cap(r["kapasitas_normal"], f"arc {r['arc_id']}"),
            "kap_konvoi": to_cap(r["kapasitas_konvoi"], f"arc {r['arc_id']}"),
            "edge_id": (r.get("edge_id") or "").strip(),
        })
    edges = {}
    p = os.path.join(data_dir, "edges.csv")
    if os.path.exists(p):
        for r in read_csv(p):
            edges[r["edge_id"].strip()] = {
                "dari": r["from"].strip(), "ke": r["to"].strip(), "arah": r["arah"].strip(),
                "jenis_edge": r["jenis_edge"].strip(), "terdampak": to_bool(r["terdampak"]),
                "ikut_aliran": to_bool(r["ikut_aliran"]), "kap_normal": r["kapasitas_normal"],
            }
    return verts, arcs, edges


# ------------------------------------------------------------ skenario
SKENARIO_BAWAAN = [
    # nama, lam (0=normal, 1=konvoi), pengali parkir (None=tak terbatas), demand ("asli"/"bebas"), deskripsi
    ("normal", 0.0, 1.0, "asli", "Kapasitas normal; demand dan kapasitas parkir sesuai data"),
    ("konvoi", 1.0, 1.0, "asli", "Kapasitas saat konvoi; demand dan kapasitas parkir sesuai data"),
    ("normal_jalan_saja", 0.0, None, "bebas", "Kapasitas jaringan jalan murni, normal (parkir dan demand tak terbatas)"),
    ("konvoi_jalan_saja", 1.0, None, "bebas", "Kapasitas jaringan jalan murni, saat konvoi (parkir dan demand tak terbatas)"),
]


def arc_capacity(a, lam, park_mul, demand_mode, demand_value=None, jalan_mul=1.0):
    kind = a["jenis_arc"]
    if kind == "demand":
        if demand_mode == "bebas":
            return BIG
        return int(round(a["kap_normal"] if demand_value is None else demand_value))
    if kind == "park":
        return BIG if park_mul is None else int(round(a["kap_normal"] * park_mul))
    if a["kap_normal"] >= BIG:                      # arc sumber (INF)
        return BIG
    n, k = a["kap_normal"], a["kap_konvoi"]
    return int(round((n - lam * (n - k)) * jalan_mul))


def build(verts, arcs, lam, park_mul, demand_mode, demand_value=None, jalan_mul=1.0):
    ids = list(verts)
    index = {v: i for i, v in enumerate(ids)}
    net = Network(len(ids))
    caps, eidx = [], []
    for a in arcs:
        c = arc_capacity(a, lam, park_mul, demand_mode, demand_value, jalan_mul)
        caps.append(c)
        eidx.append(net.add_edge(index[a["dari"]], index[a["ke"]], c))
    return net, index, ids, caps, eidx


def solve_flow_cut(verts, arcs, src, snk, lam, park_mul, demand_mode, demand_value=None, jalan_mul=1.0):
    net, index, _, caps, _ = build(verts, arcs, lam, park_mul, demand_mode, demand_value, jalan_mul)
    flow, _, _, residual = dinic(net, index[src], index[snk], BIG)
    side = reachable_from(net, residual, index[src])
    cut = [i for i, arc in enumerate(arcs)
           if index[arc["dari"]] in side and index[arc["ke"]] not in side and caps[i] < BIG]
    return (
        int(flow),
        int(sum(caps[i] for i in cut)),
        "+".join(sorted({arcs[i]["jenis_arc"] for i in cut})),
        " ".join(f"{arcs[i]['dari']}>{arcs[i]['ke']}" for i in cut),
    )


def find_terminals(verts):
    src = [v for v, d in verts.items() if d["jenis"].lower() == "sumber"]
    snk = [v for v, d in verts.items() if d["jenis"].lower() == "tujuan"]
    if len(src) != 1 or len(snk) != 1:
        sys.exit("vertices.csv harus punya tepat satu vertex jenis 'Sumber' dan satu jenis 'Tujuan'.")
    return src[0], snk[0]


def mean_ms(fn, repeat):
    t0 = time.perf_counter()
    for _ in range(repeat):
        fn()
    return (time.perf_counter() - t0) / repeat * 1000


def fmt_cap(c):
    return "INF" if c >= BIG else c


def nx_check(verts, arcs, caps, src, snk, expected):
    try:
        import networkx as nx
    except ImportError:
        return "networkx tidak terpasang"
    G = nx.DiGraph()
    for a, c in zip(arcs, caps):
        if c >= BIG:
            G.add_edge(a["dari"], a["ke"])          # tanpa atribut capacity = tak terbatas
        else:
            G.add_edge(a["dari"], a["ke"], capacity=c)
    try:
        return "cocok" if nx.maximum_flow_value(G, src, snk) == expected else "BEDA"
    except nx.NetworkXUnbounded:
        return "tak terbatas"


def verifikasi_solusi(verts, arcs, caps, flows, src, snk, maxflow, cut_cap):
    """Periksa solusi tanpa bergantung pada algoritma: batas kapasitas, konservasi aliran, dan max-flow = min-cut."""
    for a, c, f in zip(arcs, caps, flows):
        if f < 0 or f > c:
            return f"GAGAL: kapasitas dilanggar di arc {a['arc_id']}"
    net = {v: 0 for v in verts}
    for a, f in zip(arcs, flows):
        net[a["ke"]] += f
        net[a["dari"]] -= f
    for v, x in net.items():
        if v not in (src, snk) and x != 0:
            return f"GAGAL: konservasi aliran tidak terpenuhi di {v}"
    if net[snk] != maxflow or -net[src] != maxflow:
        return "GAGAL: aliran keluar sumber / masuk sink tidak sama dengan max flow"
    if cut_cap != maxflow:
        return "GAGAL: kapasitas min-cut tidak sama dengan max flow"
    return "lolos"


def run_scenario(name, desk, lam, park_mul, demand_mode, verts, arcs, edges, src, snk, repeat):
    net, index, ids, caps, eidx = build(verts, arcs, lam, park_mul, demand_mode)
    S, T = index[src], index[snk]
    ff_flow, ff_aug, _ = ford_fulkerson(net, S, T)
    d_flow, d_phase, d_paths, res = dinic(net, S, T, BIG)
    if ff_flow != d_flow:
        sys.exit(f"[{name}] hasil berbeda: FF={ff_flow}, Dinic={d_flow}")
    ff_ms = mean_ms(lambda: ford_fulkerson(net, S, T), repeat)
    d_ms = mean_ms(lambda: dinic(net, S, T, BIG), repeat)

    side = reachable_from(net, res, S)
    cut = [i for i, a in enumerate(arcs)
           if index[a["dari"]] in side and index[a["ke"]] not in side and caps[i] < BIG]
    cut_cap = sum(caps[i] for i in cut)
    jenis_cut = sorted({arcs[i]["jenis_arc"] for i in cut})

    flows = [caps[i] - res[eidx[i]] for i in range(len(arcs))]
    inflow = {v: 0 for v in verts}
    outflow = {v: 0 for v in verts}
    rows_arc = []
    for i, a in enumerate(arcs):
        f = flows[i]
        inflow[a["ke"]] += f
        outflow[a["dari"]] += f
        e = edges.get(a["edge_id"], {})
        rows_arc.append({
            "skenario": name, "arc_id": a["arc_id"], "edge_id": a["edge_id"], "jenis_arc": a["jenis_arc"],
            "jenis_edge": e.get("jenis_edge", ""), "terdampak_konvoi": e.get("terdampak", ""),
            "dari": a["dari"], "dari_nama": verts[a["dari"]]["nama"],
            "ke": a["ke"], "ke_nama": verts[a["ke"]]["nama"],
            "kapasitas_normal": fmt_cap(a["kap_normal"]), "kapasitas_konvoi": fmt_cap(a["kap_konvoi"]),
            "kapasitas_efektif": fmt_cap(caps[i]), "flow": int(f),
            "utilisasi": round(f / caps[i], 3) if caps[i] < BIG and caps[i] > 0 else "",
            "di_min_cut": int(i in cut),
        })
    # isi kantong parkir = flow pada arc parkir (P -> T), bukan total aliran masuk (kantong juga dilalui lalu lintas transit)
    park_flow = {a["dari"]: flows[i] for i, a in enumerate(arcs) if a["jenis_arc"] == "park"}
    rows_vert = []
    for v, d in verts.items():
        isi = park_flow.get(v, "") if d["kap_parkir"] else ""
        rows_vert.append({
            "skenario": name, "vertex_id": v, "nama": d["nama"], "jenis": d["jenis"],
            "titik_macet": d["titik_macet"], "kapasitas_parkir": d["kap_parkir"] if d["kap_parkir"] else "",
            "aliran_masuk": int(inflow[v]), "aliran_keluar": int(outflow[v]),
            "parkir_terisi": int(isi) if isi != "" else "",
            "utilisasi_parkir": round(isi / d["kap_parkir"], 3) if d["kap_parkir"] else "",
            "sisi_min_cut": "S" if index[v] in side else "T",
        })

    demand_cap = next((caps[i] for i, a in enumerate(arcs) if a["jenis_arc"] == "demand"), None)
    unmet = int(demand_cap - d_flow) if demand_cap is not None and demand_cap < BIG else ""
    verif = verifikasi_solusi(verts, arcs, caps, flows, src, snk, d_flow, cut_cap)
    summary = {
        "skenario": name, "deskripsi": desk, "max_flow_smp_jam": int(d_flow),
        "demand_smp_jam": demand_cap if demand_cap is not None and demand_cap < BIG else "tak terbatas",
        "demand_tak_terlayani": unmet,
        "ff_jumlah_augmenting_path": ff_aug, "ff_waktu_ms": round(ff_ms, 4),
        "dinic_jumlah_fase_bfs": d_phase, "dinic_jumlah_blocking_path": d_paths, "dinic_waktu_ms": round(d_ms, 4),
        "jenis_arc_min_cut": "+".join(jenis_cut), "kapasitas_min_cut": int(cut_cap),
        "arc_min_cut": " ".join(f"{arcs[i]['dari']}>{arcs[i]['ke']}" for i in cut),
        "verifikasi_networkx": nx_check(verts, arcs, caps, src, snk, d_flow),
        "verifikasi_internal": verif,
    }
    return summary, rows_arc, rows_vert


def sensitivity(verts, arcs, src, snk):
    rows = []
    for demand_mode in ("asli", "bebas"):
        for park_mul in (1.0, 1.5, 2.0, None):
            for lam in (0.0, 0.25, 0.5, 0.75, 1.0):
                flow, _, cut_type, cut_arcs = solve_flow_cut(
                    verts, arcs, src, snk, lam, park_mul, demand_mode
                )
                rows.append({
                    "demand": demand_mode, "pengali_kapasitas_parkir": "tak terbatas" if park_mul is None else park_mul,
                    "tingkat_konvoi_lam": lam, "max_flow_smp_jam": int(flow),
                    "jenis_arc_min_cut": cut_type,
                    "arc_min_cut": cut_arcs,
                })
    return rows


def eksperimen(verts, arcs, src, snk, lam, demand_value, jalan_mul, asumsi):
    flow, cut_cap, cut_type, cut_arcs = solve_flow_cut(
        verts, arcs, src, snk, lam, 1.0, "asli", demand_value, jalan_mul
    )
    return {
        "asumsi": asumsi,
        "tingkat_konvoi_lam": lam,
        "demand_smp_jam": int(round(demand_value)),
        "pengali_kapasitas_parkir": 1.0,
        "pengali_kapasitas_jalan": jalan_mul,
        "max_flow_smp_jam": int(flow),
        "demand_tak_terlayani": int(round(demand_value)) - int(flow),
        "kapasitas_min_cut": cut_cap,
        "jenis_arc_min_cut": cut_type,
        "arc_min_cut": cut_arcs,
    }


def eksperimen_beban_dasar(
    verts,
    arcs,
    src,
    snk,
    demand_value=5000,
    jalan_m=DEFAULT_BEBAN_DASAR_M,
):
    rows = []
    for multiplier in jalan_m:
        if not math.isfinite(multiplier) or not 0 <= multiplier <= 1:
            raise ValueError("Pengali jalan m harus berada di antara 0 dan 1.")
        beban_dasar_persen = round((1 - multiplier) * 100, 2)

        for lam in (0.0, 1.0):
            net, index, _, caps, eidx = build(
                verts,
                arcs,
                lam,
                1.0,
                "asli",
                demand_value,
                multiplier,
            )
            flow, _, _, residual = dinic(net, index[src], index[snk], BIG)
            side = reachable_from(net, residual, index[src])
            cut = [
                i for i, arc in enumerate(arcs)
                if index[arc["dari"]] in side
                and index[arc["ke"]] not in side
                and caps[i] < BIG
            ]
            cut_capacity = sum(caps[i] for i in cut)
            flows = [caps[i] - residual[eidx[i]] for i in range(len(arcs))]
            internal_check = verifikasi_solusi(
                verts, arcs, caps, flows, src, snk, flow, cut_capacity
            )
            if internal_check != "lolos":
                raise RuntimeError(
                    f"Verifikasi internal gagal pada beban dasar "
                    f"{beban_dasar_persen}% (lam={lam}): {internal_check}"
                )
            networkx_check = nx_check(verts, arcs, caps, src, snk, flow)
            if networkx_check != "cocok":
                raise RuntimeError(
                    f"Verifikasi NetworkX gagal pada beban dasar "
                    f"{beban_dasar_persen}% (lam={lam}): {networkx_check}"
                )

            rows.append(
                {
                    "beban_dasar_persen": beban_dasar_persen,
                    "lam": lam,
                    "max_flow": int(flow),
                    "demand_tak_terlayani": int(round(demand_value)) - int(flow),
                    "jenis_arc_min_cut": "+".join(
                        sorted({arcs[i]["jenis_arc"] for i in cut})
                    ),
                    "arc_min_cut": " ".join(
                        f"{arcs[i]['dari']}>{arcs[i]['ke']}" for i in cut
                    ),
                }
            )
    return rows


def eksperimen_parkir(verts, arcs, src, snk, factors):
    rows = []
    for park_mul in [*factors, None]:
        normal, _, normal_cut, normal_arcs = solve_flow_cut(
            verts, arcs, src, snk, 0.0, park_mul, "bebas"
        )
        konvoi, _, konvoi_cut, konvoi_arcs = solve_flow_cut(
            verts, arcs, src, snk, 1.0, park_mul, "bebas"
        )
        rows.append({
            "demand": "tak terbatas",
            "pengali_kapasitas_parkir": "tak terbatas" if park_mul is None else park_mul,
            "max_flow_normal_smp_jam": normal,
            "max_flow_konvoi_smp_jam": konvoi,
            "selisih_normal_minus_konvoi_smp_jam": normal - konvoi,
            "min_cut_normal": normal_cut,
            "arc_min_cut_normal": normal_arcs,
            "min_cut_konvoi": konvoi_cut,
            "arc_min_cut_konvoi": konvoi_arcs,
        })
    return rows


# ------------------------------------------------------------ TomTom (opsional) + titik
def write_tomtom_points(path, verts, edges):
    rows = []
    for eid, e in edges.items():
        a, b = verts[e["dari"]], verts[e["ke"]]
        if not e["ikut_aliran"] or a["lat"] is None or b["lat"] is None:
            continue
        rows.append({"edge_id": eid, "nama": f"{a['nama']} - {b['nama']}",
                     "lat": round((a["lat"] + b["lat"]) / 2, 6), "lon": round((a["lon"] + b["lon"]) / 2, 6),
                     "kapasitas_smp_jam": e["kap_normal"]})
    write_csv(path, rows)
    return len(rows)


def merge_tomtom(rows_arc, path):
    if not os.path.exists(path):
        print(f"(!) {path} tidak ditemukan, data TomTom dilewati")
        return
    data, conds = {}, []
    for r in read_csv(path):
        data[(r["edge_id"], r["kondisi"])] = r
        if r["kondisi"] not in conds:
            conds.append(r["kondisi"])
    for row in rows_arc:
        for c in conds:
            r = data.get((row["edge_id"], c)) if row["edge_id"] else None
            row[f"tomtom_rasio_kec_{c}"] = r["rasio_kecepatan_rata2"] if r else ""
            row[f"tomtom_vc_{c}"] = r["vc_estimasi_rata2"] if r else ""


# ------------------------------------------------------------ peta
def util_color(u):
    return "green" if u < 0.5 else "orange" if u < 0.9 else "darkorange"


def make_map(path, runs, verts, arcs):
    try:
        import folium
    except ImportError:
        return False
    pts = [(d["lat"], d["lon"]) for d in verts.values() if d["lat"] is not None]
    m = folium.Map(location=[sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)],
                   zoom_start=16, tiles="OpenStreetMap")

    base = folium.FeatureGroup(name="Vertex", show=True)
    kolor = {"Pintu masuk": "blue", "Kantong parkir": "green", "Simpul koridor": "gray", "Gmaps": "black"}
    for v, d in verts.items():
        if d["lat"] is None:
            continue
        info = f"{v}: {d['nama']} ({d['jenis']})" + (f"<br>kapasitas parkir {int(d['kap_parkir'])}" if d["kap_parkir"] else "") \
               + ("<br>titik macet" if d["titik_macet"] else "")
        folium.CircleMarker((d["lat"], d["lon"]), radius=5, color=kolor.get(d["jenis"], "gray"), fill=True,
                            weight=3 if d["titik_macet"] else 1, tooltip=info).add_to(base)
    base.add_to(m)

    for k, (summary, rows_arc, rows_vert) in enumerate(runs):
        grp = folium.FeatureGroup(name=f"Skenario: {summary['skenario']} (max flow {summary['max_flow_smp_jam']})",
                                  show=(k == 0))
        for a, r in zip(arcs, rows_arc):
            p, q = verts[a["dari"]], verts[a["ke"]]
            if p["lat"] is None or q["lat"] is None:
                continue
            dy, dx = q["lat"] - p["lat"], q["lon"] - p["lon"]
            L = math.hypot(dx, dy) or 1
            off = 0.00004                                   # geser kecil agar dua arah tidak menumpuk
            ox, oy = -dy / L * off, dx / L * off
            line = [(p["lat"] + oy, p["lon"] + ox), (q["lat"] + oy, q["lon"] + ox)]
            u = r["utilisasi"] if r["utilisasi"] != "" else 0
            tip = (f"arc {r['arc_id']} (ruas {r['edge_id']}): {r['dari']} > {r['ke']}"
                   f"<br>kapasitas efektif {r['kapasitas_efektif']}, flow {r['flow']} (utilisasi {u})")
            folium.PolyLine(line, color=util_color(u), weight=3, opacity=0.9, tooltip=tip).add_to(grp)
        for rv in rows_vert:
            d = verts[rv["vertex_id"]]
            if d["kap_parkir"] and d["lat"] is not None:
                u = rv["utilisasi_parkir"]
                folium.CircleMarker((d["lat"], d["lon"]), radius=11, color="red" if u >= 0.999 else "green",
                                    fill=True, fill_color=util_color(u), fill_opacity=0.6, weight=3,
                                    tooltip=f"{rv['vertex_id']} {rv['nama']}<br>terisi {rv['parkir_terisi']} / {int(d['kap_parkir'])}"
                                            f" (utilisasi {u})").add_to(grp)
        grp.add_to(m)
    folium.LayerControl(collapsed=False).add_to(m)
    m.save(path)
    return True


# ------------------------------------------------------------ main
def write_csv(path, rows):
    if not rows:
        return
    fields = list(rows[0])
    for r in rows:
        for k in r:
            if k not in fields:
                fields.append(k)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:   # utf-8-sig: aman dibuka di Excel
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def main():
    p = argparse.ArgumentParser(description="Max flow konvoi Persib: Ford-Fulkerson vs Dinic's")
    p.add_argument("--data", default="data", help="folder berisi vertices.csv, flow_arcs.csv, edges.csv")
    p.add_argument("--out", default="hasil_konvoi")
    p.add_argument("--ulang", type=int, default=200, help="pengulangan untuk rata-rata waktu eksekusi")
    p.add_argument("--tomtom", default=None, help="edge_summary.csv dari tomtom_flow.py (opsional)")
    p.add_argument("--demand-sweep", nargs="+", type=float, default=(5000, 5500, 6000, 6500, 7000),
                   metavar="SMP_JAM", help="deret demand dengan kapasitas jalan dan parkir tetap")
    p.add_argument("--gangguan-faktor", nargs="+", type=float, default=(1.0, 0.9, 0.8),
                   metavar="FAKTOR", help="pengali kapasitas jalan sebagai asumsi skenario")
    p.add_argument(
        "--beban-dasar-m",
        nargs="+",
        type=float,
        default=DEFAULT_BEBAN_DASAR_M,
        metavar="M",
        help="pengali kapasitas jalan m=1-beban dasar; default m=1, 0.75, ..., 0.1",
    )
    p.add_argument("--parkir-sweep", nargs="+", type=float, default=(1, 2, 3, 4, 5, 6),
                   metavar="FAKTOR", help="pengali kapasitas parkir; demand tak terbatas, ditambah skenario parkir tak terbatas")
    args = p.parse_args()
    if any(not math.isfinite(factor) or factor < 0 for factor in args.parkir_sweep):
        p.error("--parkir-sweep harus berisi angka finite dan nonnegatif")
    if any(not math.isfinite(m) or not 0 <= m <= 1 for m in args.beban_dasar_m):
        p.error("--beban-dasar-m harus berisi angka finite antara 0 dan 1")

    verts, arcs, edges = load(args.data)
    src, snk = find_terminals(verts)
    os.makedirs(args.out, exist_ok=True)

    runs = []
    for name, lam, park_mul, demand_mode, desk in SKENARIO_BAWAAN:
        runs.append(run_scenario(name, desk, lam, park_mul, demand_mode, verts, arcs, edges, src, snk, args.ulang))
    if args.tomtom:
        for _, rows_arc, _ in runs:
            merge_tomtom(rows_arc, args.tomtom)

    write_csv(os.path.join(args.out, "ringkasan_skenario.csv"), [r[0] for r in runs])
    write_csv(os.path.join(args.out, "aliran_per_arc.csv"), [x for r in runs for x in r[1]])
    write_csv(os.path.join(args.out, "aliran_per_vertex.csv"), [x for r in runs for x in r[2]])
    write_csv(os.path.join(args.out, "sensitivitas.csv"), sensitivity(verts, arcs, src, snk))
    demand_asli = next(a["kap_normal"] for a in arcs if a["jenis_arc"] == "demand")
    rows_demand = [eksperimen(verts, arcs, src, snk, 1.0, d, 1.0,
                              "Kapasitas jalan konvoi dan parkir sesuai data tetap")
                   for d in args.demand_sweep]
    rows_gangguan = [eksperimen(verts, arcs, src, snk, 1.0, demand_asli, f,
                                "Pengali kapasitas jalan adalah asumsi skenario, bukan kapasitas terukur")
                     for f in args.gangguan_faktor]
    rows_beban_dasar = eksperimen_beban_dasar(
        verts, arcs, src, snk, demand_asli, args.beban_dasar_m
    )
    rows_parkir = eksperimen_parkir(verts, arcs, src, snk, args.parkir_sweep)
    write_csv(os.path.join(args.out, "eksperimen_demand.csv"), rows_demand)
    write_csv(os.path.join(args.out, "eksperimen_gangguan.csv"), rows_gangguan)
    write_csv(
        os.path.join(args.out, "eksperimen_beban_dasar.csv"),
        rows_beban_dasar,
    )
    write_csv(os.path.join(args.out, "eksperimen_parkir.csv"), rows_parkir)
    n_pts = write_tomtom_points(os.path.join(args.out, "titik_tomtom.csv"), verts, edges)
    peta = make_map(os.path.join(args.out, "peta_konvoi.html"), runs, verts, arcs)

    print(f"Graf: {len(verts)} vertex, {len(arcs)} arc, sumber={src}, sink={snk}\n")
    print(f"{'skenario':<19}{'maxflow':>8}{'tak terlayani':>14}{'FF path':>9}{'FF ms':>8}{'Dinic fase':>11}{'Dinic ms':>9}  min-cut")
    for s, _, _ in runs:
        cut = s["jenis_arc_min_cut"] + f" ({s['kapasitas_min_cut']})"
        print(f"{s['skenario']:<19}{s['max_flow_smp_jam']:>8}{str(s['demand_tak_terlayani']):>14}"
              f"{s['ff_jumlah_augmenting_path']:>9}{s['ff_waktu_ms']:>8}{s['dinic_jumlah_fase_bfs']:>11}"
              f"{s['dinic_waktu_ms']:>9}  {cut}  [networkx: {s['verifikasi_networkx']}; internal: {s['verifikasi_internal']}]")
    print(f"\nEksperimen demand: {len(rows_demand)} skenario di eksperimen_demand.csv; "
          f"gangguan: {len(rows_gangguan)} skenario di eksperimen_gangguan.csv; "
          f"beban dasar: {len(rows_beban_dasar)} skenario diverifikasi internal + NetworkX "
          "di eksperimen_beban_dasar.csv; "
          f"sapuan parkir: {len(rows_parkir)} skenario di eksperimen_parkir.csv")
    print(f"Hasil di '{args.out}/' (peta: {'peta_konvoi.html' if peta else 'folium tidak terpasang'}; "
          f"{n_pts} titik tengah ruas untuk TomTom di titik_tomtom.csv)")


if __name__ == "__main__":
    main()
