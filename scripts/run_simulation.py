import csv
from dataclasses import asdict
import io
import json
import math

import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from algorithms import AlgorithmRegistry
from cases.baseline_loader import ProxyBaseline, load_proxy_baseline
from cases.scenario_loader import load_persib_scenario
from core.flow_model import build_flow_arcs, edge_capacity
from core.graph_model import (
    EDGE_TYPES,
    FlowParameters,
    GraphEdge,
    GraphModel,
    GraphNode,
    NODE_TYPES,
)
from core.simulation_runner import (
    ScenarioResult,
    compare_algorithms,
    solve_scenario,
    solve_both_scenarios,
)
from core.visualizer import ALGORITHM_PALETTES, build_map


DEFAULT_BEBAN_DASAR_PERSEN = (0, 25, 50, 60, 70, 75, 80, 85, 90)


def _clear_results() -> None:
    st.session_state.results = None
    st.session_state.comparison = None


def _on_algorithm_change() -> None:
    st.session_state.algorithm_changed = True


def _render_algorithm_status(results, comparison, scenario: str) -> None:
    current = results[scenario]
    other_name = "Ford-Fulkerson" if current.algorithm == "Dinic" else "Dinic"
    other = comparison[other_name][scenario]
    if st.session_state.pop("algorithm_changed", False):
        st.toast(f"Tampilan beralih ke {current.algorithm}.", icon="✅")
    with st.container(border=True):
        st.markdown(f"### Algoritma aktif: {current.algorithm}")
        st.caption(f"Hasil dan peta di bawah menggunakan {current.algorithm} · skenario {scenario}.")
        columns = st.columns(3)
        phase_help = (
            "Ford-Fulkerson menjalankan satu BFS untuk tiap jalur augmentasi, "
            "lalu satu BFS terakhir yang gagal untuk memastikan tidak ada jalur lagi."
            if current.algorithm == "Ford-Fulkerson"
            else "Dinic membentuk level graph per fase BFS, lalu mengirim aliran "
            "melalui beberapa path sebelum membangun level graph berikutnya."
        )
        if current.algorithm == "Ford-Fulkerson":
            phases = current.stats.get("phases", 0)
            augmentations = current.stats.get("augmentations", 0)
            phase_help += (
                f" Hasil ini: {augmentations} BFS menemukan jalur dan "
                f"{max(0, phases - augmentations)} BFS terakhir tidak menemukan jalur."
            )
        for column, label, stat, help_text in (
            (columns[0], "BFS / fase", "phases", phase_help),
            (columns[1], "Penambahan aliran", "augmentations", "Jumlah augmentasi aliran yang dilakukan algoritma."),
            (columns[2], "Pemeriksaan edge", "edge_scans", "Jumlah pemeriksaan edge selama proses algoritma."),
        ):
            value = current.stats.get(stat, 0)
            difference = value - other.stats.get(stat, 0)
            column.metric(label, str(value), f"{difference:+} dibanding {other_name}",
                          delta_color="off", help=help_text)
        same_flow = math.isclose(current.flow_result.max_flow, other.flow_result.max_flow)
        same_arcs = len(current.flow_result.arc_flows) == len(other.flow_result.arc_flows) and all(
            math.isclose(a, b, abs_tol=1e-9)
            for a, b in zip(current.flow_result.arc_flows, other.flow_result.arc_flows)
        )
        if same_flow and same_arcs:
            st.info("Pilihan algoritma sudah diterapkan. Max-flow dan aliran setiap ruas sama "
                    "pada kedua algoritma. Palet peta berubah untuk menandai algoritma aktif; "
                    "perubahan warna tidak berarti nilai alirannya berubah. "
                    "Perbedaan prosesnya terlihat pada statistik di atas.")
        elif same_flow:
            st.info("Max-flow kedua algoritma sama. Pembagian aliran per ruas berbeda; "
                    "peta mengikuti algoritma aktif.")


def _initialize_state() -> None:
    if "graph" not in st.session_state or st.session_state.get("data_version") != "persib_csv":
        scenario = load_persib_scenario()
        st.session_state.data_version = "persib_csv"
        st.session_state.graph = scenario.graph
        st.session_state.parameters = scenario.parameters
        st.session_state.results = None
        st.session_state.comparison = None
        st.session_state.map_click = None
        st.session_state.map_location_version = 0
        st.session_state.algorithm = "dinic"


def _add_node(
    graph: GraphModel,
    key: str,
    name: str,
    kind: str,
    lat: float,
    lon: float,
    congested: bool,
    parking_capacity: float,
) -> None:
    key = key.strip().upper()
    if not key or key in graph.nodes:
        raise ValueError("Kode node wajib diisi dan harus unik.")
    node_data = {
        "lat": lat,
        "lon": lon,
        "nama": name.strip() or key,
        "jenis": kind,
        "macet": congested,
        "pcap": parking_capacity if kind == "Kantong parkir" else None,
    }
    graph.nodes[key] = GraphNode.from_dict(node_data)
    graph.validate()


def _export_json(graph: GraphModel, parameters: FlowParameters) -> str:
    graph_data = graph.to_dict()
    return json.dumps(
        {
            "nodes": graph_data["nodes"],
            "edges": graph_data["edges"],
            "p": asdict(parameters),
        },
        ensure_ascii=False,
        indent=2,
    )


def _export_csv(
    graph: GraphModel,
    parameters: FlowParameters,
    export_type: str,
) -> str:
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    if export_type == "nodes":
        writer.writerow(
            ["Kode", "Nama", "Latitude", "Longitude", "Jenis", "Titik_Macet",
             "Laju_Masuk_Parkir"]
        )
        for key, node in graph.nodes.items():
            writer.writerow(
                [key, node.nama, node.lat, node.lon, node.jenis, node.macet, node.pcap]
            )
    elif export_type == "edges":
        writer.writerow(
            ["From", "To", "Jenis", "Arah", "Lajur_per_arah", "Lebar_m", "FCLJ",
             "Kapasitas_manual", "Beban_dasar", "Terdampak", "Ikut_aliran",
             "Kap_normal", "Kap_konvoi", "Kapasitas_konvoi_efektif"]
        )
        for edge in graph.edges:
            writer.writerow(
                [
                    edge.u,
                    edge.v,
                    edge.type,
                    edge.dir,
                    edge.lanes,
                    edge.w,
                    edge.fc,
                    edge.man,
                    edge.bg,
                    edge.hit,
                    edge.flow,
                    edge_capacity(edge, parameters, "normal"),
                    edge_capacity(edge, parameters, "konvoi"),
                    edge.convoy_capacity,
                ]
            )
    elif export_type == "arcs":
        writer.writerow(["Skenario", "From", "To", "Kapasitas", "Jenis"])
        for scenario in ("normal", "konvoi"):
            for arc in build_flow_arcs(graph, parameters, scenario):
                writer.writerow(
                    [
                        scenario,
                        arc.start,
                        arc.end,
                        "INF" if arc.capacity == float("inf") else arc.capacity,
                        arc.kind,
                    ]
                )
    else:
        raise ValueError(f"Jenis ekspor CSV tidak dikenal: {export_type}")
    return output.getvalue()


def _render_results(
    results: dict[str, ScenarioResult],
    selected: str,
    comparison: dict[str, dict[str, ScenarioResult]] | None = None,
) -> None:
    st.subheader("Seberapa banyak yang bisa mengalir?")
    columns = st.columns(2)
    for column, scenario in zip(columns, ("normal", "konvoi")):
        result = results[scenario]
        with column:
            st.metric(
                f"Max-flow — {scenario.capitalize()}",
                f"{result.flow_result.max_flow:,.0f} smp/jam",
                help=f"Demand yang belum tertampung: {result.unserved:,.0f} smp/jam",
            )
            st.caption(
                f"Belum tertampung: {result.unserved:,.0f} · "
                f"Kapasitas parkir: {result.parking_capacity:,.0f}"
            )

    result = results[selected]
    cuts = [result.arcs[i] for i in result.flow_result.min_cut]
    if cuts:
        kind = "parkir" if all(arc.kind == "park" for arc in cuts) else " / ".join(sorted({arc.kind for arc in cuts}))
        st.info(f"Batas aliran pada skenario {selected}: {kind}. "
                f"Kapasitas min-cut {sum(arc.capacity for arc in cuts):,.0f} smp/jam.")
        with st.expander("Lihat ruas pembatas (min-cut)"):
            st.dataframe([{"Dari": a.start, "Ke": a.end, "Jenis": a.kind, "Kapasitas (smp/jam)": a.capacity} for a in cuts], hide_index=True, width="stretch")
    if not comparison:
        return

    st.markdown(f"**Perbandingan algoritma max-flow (skenario: {selected})**")
    comp_rows = []
    for label, algo_key in (
        ("Ford-Fulkerson", "Ford-Fulkerson"),
        ("Dinic", "Dinic"),
    ):
        res_norm = comparison[algo_key]["normal"]
        res_konv = comparison[algo_key]["konvoi"]
        res_sel = comparison[algo_key][selected]
        stats = res_sel.stats
        comp_rows.append(
            {
                "Ditampilkan": "Aktif" if algo_key == result.algorithm else "",
                "Algoritma": label,
                "Max-Flow Normal (smp/jam)": f"{res_norm.flow_result.max_flow:,.0f}",
                "Max-Flow Konvoi (smp/jam)": f"{res_konv.flow_result.max_flow:,.0f}",
                "Belum Tertampung (smp/jam)": f"{res_sel.unserved:,.0f}",
                "Fase BFS": stats.get("phases", "-"),
                "Augmenting Path": stats.get(
                    "augmentations", res_sel.flow_result.augmentations
                ),
                "Edge Scan": stats.get("edge_scans", "-"),
                "Waktu Eksekusi (ms)": f"{res_sel.elapsed_ms:.4f}",
            }
        )
    st.dataframe(comp_rows, width="stretch", hide_index=True)

    ff_sel = comparison["Ford-Fulkerson"][selected]
    dn_sel = comparison["Dinic"][selected]
    edge_rows = []
    for index, edge in enumerate(st.session_state.graph.edges):
        if not edge.flow:
            continue
        ff_flow = ff_sel.edge_results.get(index, {}).get("flow", 0.0)
        dn_flow = dn_sel.edge_results.get(index, {}).get("flow", 0.0)
        cap = dn_sel.edge_results.get(index, {}).get("capacity", 0.0)
        if ff_flow <= 0 and dn_flow <= 0:
            continue
        edge_rows.append(
            {
                "Ruas Jalan": f"{edge.u} → {edge.v}",
                "Kapasitas (smp/jam)": f"{cap:,.0f}",
                "Aliran Ford-Fulkerson": f"{ff_flow:,.0f}",
                "Aliran Dinic's": f"{dn_flow:,.0f}",
                "Utilisasi (%)": f"{(dn_flow / cap * 100) if cap > 0 else 0:.1f}%",
            }
        )
    if edge_rows:
        with st.expander(
            f"Detail perbandingan aliran per ruas jalan ({selected})",
            expanded=False,
        ):
            st.dataframe(edge_rows, width="stretch", hide_index=True)


def _render_node_editor(graph: GraphModel) -> None:
    st.subheader("Edit node")
    keys = sorted(graph.nodes)
    selected = st.selectbox(
        "Pilih node",
        keys,
        format_func=lambda key: f"{key} — {graph.nodes[key].nama}",
        key="selected_node",
    )
    node = graph.nodes[selected]
    with st.form(f"edit_node_{selected}"):
        name = st.text_input("Nama lokasi", value=node.nama, key=f"node_name_{selected}")
        kind = st.selectbox(
            "Jenis node",
            NODE_TYPES,
            index=NODE_TYPES.index(node.jenis),
            key=f"node_type_{selected}",
        )
        latitude = st.number_input(
            "Latitude",
            value=node.lat,
            format="%.7f",
            key=f"node_lat_{selected}",
        )
        longitude = st.number_input(
            "Longitude",
            value=node.lon,
            format="%.7f",
            key=f"node_lon_{selected}",
        )
        congested = st.checkbox(
            "Titik macet dilaporkan",
            value=node.macet,
            key=f"node_congested_{selected}",
        )
        parking_capacity = st.number_input(
            "Kapasitas parkir (smp/jam)",
            min_value=0.0,
            value=float(node.pcap if node.pcap is not None else 300),
            key=f"node_pcap_{selected}",
            disabled=kind != "Kantong parkir",
        )
        if st.form_submit_button("Simpan node"):
            try:
                updated = GraphNode.from_dict(
                    {
                        "lat": latitude,
                        "lon": longitude,
                        "nama": name,
                        "jenis": kind,
                        "macet": congested,
                        "pcap": parking_capacity if kind == "Kantong parkir" else None,
                    }
                )
                graph.nodes[selected] = updated
                graph.validate()
                _clear_results()
                st.success(f"Node {selected} berhasil diperbarui.")
                st.rerun()
            except ValueError as error:
                st.error(str(error))
    if len(graph.nodes) == 1:
        st.info("Graf harus memiliki setidaknya satu node.")
    elif st.button("Hapus node dan edge terkait", key=f"delete_node_{selected}"):
        del graph.nodes[selected]
        graph.edges = [
            edge for edge in graph.edges if edge.u != selected and edge.v != selected
        ]
        _clear_results()
        st.rerun()


def _baseline_table_rows(
    baseline: ProxyBaseline,
    period: str,
    show_low_coverage: bool = False,
) -> list[dict[str, object]]:
    rows = []
    for arc in baseline.arcs:
        observation = baseline.observations.get((arc.start, arc.end, period))
        if observation and (
            observation.arc_id != arc.arc_id or observation.edge_id != arc.edge_id
        ):
            raise ValueError(
                f"ID ruas baseline tidak cocok untuk arc {arc.arc_id}."
            )
        low_coverage = observation is not None and observation.coverage_status == "RENDAH"
        rows.append(
            {
                "Arc (arc_id)": arc.arc_id,
                "Edge (edge_id)": arc.edge_id,
                "Ruas": f"{arc.start} → {arc.end}",
                "Kecepatan baseline (km/jam)": (
                    observation.speed_kmh
                    if observation and (show_low_coverage or not low_coverage)
                    else None
                ),
                "Cakupan (%)": (
                    round(observation.coverage * 100, 1)
                    if observation and observation.coverage is not None
                    else None
                ),
                "Jarak tercakup (m)": (
                    observation.covered_distance_m if observation else None
                ),
                "Status cakupan": (
                    observation.coverage_status if observation else "TIDAK ADA DATA"
                ),
                "Min-cut jalan-saja": "Ya" if arc.arc_id in ("11", "13") else "",
            }
        )
    return rows


@st.cache_data(show_spinner=False)
def _compute_parking_sweep(graph_json: str, parameters_json: str) -> list[dict[str, object]]:
    source_graph = GraphModel.from_dict(json.loads(graph_json))
    source_parameters = FlowParameters.from_dict(json.loads(parameters_json))
    unbounded_value = 1_000_000_000.0
    rows = []

    for factor in range(1, 9):
        test_graph = GraphModel.from_dict(source_graph.to_dict())
        for node in test_graph.nodes.values():
            if node.pcap is not None:
                node.pcap *= factor
        test_parameters = FlowParameters.from_dict(
            {**asdict(source_parameters), "Q": unbounded_value}
        )
        rows.append(
            {
                "Kapasitas parkir": f"x{factor}",
                "Normal": solve_scenario(
                    test_graph, test_parameters, "normal", repeats=1
                ).flow_result.max_flow,
                "Konvoi": solve_scenario(
                    test_graph, test_parameters, "konvoi", repeats=1
                ).flow_result.max_flow,
            }
        )

    test_graph = GraphModel.from_dict(source_graph.to_dict())
    for node in test_graph.nodes.values():
        if node.pcap is not None:
            node.pcap = unbounded_value
    test_parameters = FlowParameters.from_dict(
        {**asdict(source_parameters), "Q": unbounded_value}
    )
    rows.append(
        {
            "Kapasitas parkir": "Tak terbatas",
            "Normal": solve_scenario(
                test_graph, test_parameters, "normal", repeats=1
            ).flow_result.max_flow,
            "Konvoi": solve_scenario(
                test_graph, test_parameters, "konvoi", repeats=1
            ).flow_result.max_flow,
        }
    )
    return rows


def _parking_sweep_rows(
    graph: GraphModel,
    parameters: FlowParameters,
) -> list[dict[str, object]]:
    return _compute_parking_sweep(
        json.dumps(graph.to_dict(), sort_keys=True),
        json.dumps(asdict(parameters), sort_keys=True),
    )


def _solve_road_load_point(
    graph_json: str,
    parameters_json: str,
    load_percent: int,
) -> dict[str, object]:
    graph = GraphModel.from_dict(json.loads(graph_json))
    parameters = FlowParameters.from_dict(json.loads(parameters_json))
    parameters.bg = False
    parameters.Q = 5000
    multiplier = 1 - load_percent / 100
    return {
        "Beban dasar jalan (%)": load_percent,
        "Normal": solve_scenario(
            graph,
            parameters,
            "normal",
            repeats=1,
            road_capacity_multiplier=multiplier,
        ).flow_result.max_flow,
        "Konvoi": solve_scenario(
            graph,
            parameters,
            "konvoi",
            repeats=1,
            road_capacity_multiplier=multiplier,
        ).flow_result.max_flow,
    }


@st.cache_data(show_spinner=False)
def _compute_road_load_point(
    graph_json: str,
    parameters_json: str,
    load_percent: int,
) -> dict[str, object]:
    return _solve_road_load_point(graph_json, parameters_json, load_percent)


@st.cache_data(show_spinner=False)
def _compute_road_load_sweep(
    graph_json: str,
    parameters_json: str,
) -> list[dict[str, object]]:
    return [
        _solve_road_load_point(graph_json, parameters_json, load_percent)
        for load_percent in DEFAULT_BEBAN_DASAR_PERSEN
    ]


def _road_load_sweep_rows(
    graph: GraphModel,
    parameters: FlowParameters,
) -> list[dict[str, object]]:
    return _compute_road_load_sweep(
        json.dumps(graph.to_dict(), sort_keys=True),
        json.dumps(asdict(parameters), sort_keys=True),
    )


def _road_load_point(
    graph: GraphModel,
    parameters: FlowParameters,
    load_percent: int,
) -> dict[str, object]:
    if not 0 <= load_percent <= 90:
        raise ValueError("Beban dasar jalan harus berada antara 0 dan 90 persen.")
    return _compute_road_load_point(
        json.dumps(graph.to_dict(), sort_keys=True),
        json.dumps(asdict(parameters), sort_keys=True),
        load_percent,
    )


def _render_add_node(graph: GraphModel) -> None:
    st.subheader("Tambah node dari peta")
    location = st.session_state.map_click
    if location:
        st.caption(f"Lokasi peta: {location[0]:.6f}, {location[1]:.6f}")
    else:
        st.caption("Klik peta untuk memilih koordinat node baru.")

    version = st.session_state.map_location_version
    with st.form("add_node"):
        key = st.text_input("Kode unik", placeholder="Contoh: J11").strip().upper()
        name = st.text_input("Nama lokasi", placeholder="Nama tempat")
        kind = st.selectbox("Jenis node baru", NODE_TYPES, index=0)
        default_lat, default_lon = location or (-6.9195, 107.6095)
        lat = st.number_input(
            "Latitude baru", value=float(default_lat), format="%.7f",
            key=f"new_lat_{version}",
        )
        lon = st.number_input(
            "Longitude baru", value=float(default_lon), format="%.7f",
            key=f"new_lon_{version}",
        )
        congested = st.checkbox("Titik macet", key=f"new_congested_{version}")
        pcap = st.number_input(
            "Kapasitas parkir (smp/jam)",
            min_value=0.0,
            value=300.0,
            disabled=kind != "Kantong parkir",
            key=f"new_pcap_{version}",
        )
        if st.form_submit_button("Tambah node"):
            try:
                _add_node(graph, key, name, kind, lat, lon, congested, pcap)
                st.session_state.map_click = None
                st.session_state.map_location_version += 1
                _clear_results()
                st.success(f"Node {key} berhasil ditambahkan.")
                st.rerun()
            except ValueError as error:
                st.error(str(error))


def _render_edge_editors(graph: GraphModel) -> None:
    st.subheader("Edit edge")
    if graph.edges:
        edge_labels = {
            index: f"{index + 1}. {edge.u} → {edge.v} ({edge.type})"
            for index, edge in enumerate(graph.edges)
        }
        selected = st.selectbox(
            "Pilih edge",
            list(edge_labels),
            format_func=edge_labels.get,
            key="selected_edge",
        )
        edge = graph.edges[selected]
        node_keys = sorted(graph.nodes)
        with st.form(f"edit_edge_{selected}"):
            col1, col2 = st.columns(2)
            start = col1.selectbox(
                "Dari",
                node_keys,
                index=node_keys.index(edge.u),
                key=f"edge_start_{selected}",
            )
            end = col2.selectbox(
                "Ke",
                node_keys,
                index=node_keys.index(edge.v),
                key=f"edge_end_{selected}",
            )
            direction = st.selectbox(
                "Arah lalu lintas",
                ("one", "two"),
                index=("one", "two").index(edge.dir),
                format_func=lambda value: "Satu arah" if value == "one" else "Dua arah",
                key=f"edge_direction_{selected}",
            )
            edge_type = st.selectbox(
                "Jenis edge",
                EDGE_TYPES,
                index=EDGE_TYPES.index(edge.type),
                key=f"edge_type_{selected}",
            )
            col1, col2 = st.columns(2)
            lanes = col1.number_input(
                "Lajur per arah", min_value=0.0, value=edge.lanes,
                key=f"edge_lanes_{selected}",
            )
            width = col2.number_input(
                "Lebar jalur (m)", min_value=0.0, value=float(edge.w or 0),
                key=f"edge_width_{selected}",
            )
            col1, col2 = st.columns(2)
            lane_factor = col1.number_input(
                "FC lebar lajur", min_value=0.0, value=edge.fc,
                key=f"edge_fc_{selected}",
            )
            manual_capacity_enabled = st.checkbox(
                "Gunakan kapasitas manual",
                value=edge.man is not None,
                key=f"edge_manual_enabled_{selected}",
            )
            manual_capacity = col2.number_input(
                "Kapasitas manual",
                min_value=0.0,
                value=float(edge.man or 0),
                key=f"edge_manual_{selected}",
                disabled=not manual_capacity_enabled,
            )
            convoy_enabled = st.checkbox(
                "Gunakan kapasitas konvoi tersendiri", value=edge.convoy_capacity is not None,
                key=f"edge_convoy_enabled_{selected}",
                help="Kapasitas efektif dari dataset; tidak dikurangi lagi oleh parameter model.",
            )
            convoy_capacity = st.number_input(
                "Kapasitas konvoi (smp/jam)", min_value=0.0,
                value=float(edge.convoy_capacity or 0), key=f"edge_convoy_{selected}",
                disabled=not (convoy_enabled and manual_capacity_enabled),
            )
            base_flow = st.number_input(
                "Beban dasar (smp/jam)",
                min_value=0.0,
                value=edge.bg,
                key=f"edge_bg_{selected}",
            )
            affected = st.checkbox(
                "Terdampak parkir liar atau konvoi",
                value=edge.hit,
                key=f"edge_hit_{selected}",
            )
            included = st.checkbox(
                "Ikut jaringan aliran",
                value=edge.flow,
                key=f"edge_flow_{selected}",
            )
            save_col, del_col = st.columns(2)
            save_edge = save_col.form_submit_button("Simpan edge")
            delete_edge = del_col.form_submit_button("Hapus edge")
        if save_edge:
            try:
                updated = GraphEdge.from_dict(
                    {
                        "u": start,
                        "v": end,
                        "type": edge_type,
                        "dir": direction,
                        "lanes": lanes,
                        "w": width or None,
                        "fc": lane_factor,
                        "man": manual_capacity if manual_capacity_enabled else None,
                        "convoy_capacity": convoy_capacity if convoy_enabled and manual_capacity_enabled else None,
                        "bg": base_flow,
                        "hit": affected,
                        "flow": included,
                    }
                )
                graph.edges[selected] = updated
                graph.validate()
                _clear_results()
                st.success("Edge berhasil diperbarui.")
                st.rerun()
            except ValueError as error:
                st.error(str(error))
        elif delete_edge:
            graph.edges.pop(selected)
            _clear_results()
            st.rerun()


def _render_add_edge(graph: GraphModel) -> None:
    st.subheader("Tambah edge")
    node_keys = sorted(graph.nodes)
    if len(node_keys) < 2:
        st.info("Tambahkan setidaknya dua node untuk membuat edge.")
        return
    with st.form("add_edge"):
        col1, col2 = st.columns(2)
        start = col1.selectbox("Dari node", node_keys, key="new_edge_start")
        end = col2.selectbox(
            "Ke node", node_keys, index=min(1, len(node_keys) - 1), key="new_edge_end"
        )
        col1, col2 = st.columns(2)
        direction = col1.selectbox(
            "Arah edge baru",
            ("two", "one"),
            format_func=lambda value: "Dua arah" if value == "two" else "Satu arah",
            key="new_edge_direction",
        )
        edge_type = col2.selectbox("Jenis edge baru", EDGE_TYPES, key="new_edge_type")
        lanes = st.number_input("Lajur per arah baru", min_value=0.0, value=2.0)
        if st.form_submit_button("Tambah edge"):
            try:
                edge = GraphEdge.from_dict(
                    {
                        "u": start,
                        "v": end,
                        "type": edge_type,
                        "dir": direction,
                        "lanes": lanes,
                        "hit": graph.nodes[start].macet or graph.nodes[end].macet,
                    }
                )
                graph.edges.append(edge)
                graph.validate()
                _clear_results()
                st.success(f"Edge {start} → {end} berhasil ditambahkan.")
                st.rerun()
            except ValueError as error:
                st.error(str(error))


def _render_parameter_editor(parameters: FlowParameters) -> None:
    st.subheader("Coba skenariomu")
    st.caption("Ruas dari data terbaru memakai kapasitas efektif normal dan konvoi. C0, FC, reduksi dan beban dasar berlaku untuk ruas tanpa pasangan kapasitas efektif. Parkir diasumsikan untuk horizon satu jam.")
    with st.form("model_parameters"):
        col1, col2 = st.columns(2)
        c0 = col1.number_input("C0 per lajur (smp/jam)", min_value=0.01, value=parameters.c0)
        fc = col2.number_input("FC lain", min_value=0.01, value=parameters.fc, step=0.01)
        col1, col2 = st.columns(2)
        smp = col1.number_input("smp per kendaraan", min_value=0.01, value=parameters.smp, step=0.01)
        demand = col2.number_input("Demand Q (smp/jam)", min_value=0.0, value=parameters.Q)
        col1, col2 = st.columns(2)
        reduction = col1.number_input(
            "Reduksi kapasitas konvoi", min_value=0.0, max_value=1.0,
            value=parameters.red, step=0.05,
        )
        scenario = col2.selectbox(
            "Skenario peta",
            ("normal", "konvoi"),
            index=("normal", "konvoi").index(parameters.scen),
        )
        deduct_base = st.checkbox(
            "Kurangi beban dasar lalu lintas", value=parameters.bg
        )
        if st.form_submit_button("Simpan parameter"):
            try:
                updated = FlowParameters.from_dict(
                    {
                        "c0": c0,
                        "fc": fc,
                        "smp": smp,
                        "Q": demand,
                        "red": reduction,
                        "bg": deduct_base,
                        "scen": scenario,
                    }
                )
                st.session_state.parameters = updated
                _clear_results()
                st.success("Parameter berhasil diperbarui.")
                st.rerun()
            except ValueError as error:
                st.error(str(error))


def main() -> None:
    st.set_page_config(
        page_title="Konvoi Persib | Editor Aliran",
        page_icon="🗺️",
        layout="wide",
    )
    st.markdown("""<style>
    :root {color-scheme: light;}
    .stApp {background: radial-gradient(ellipse at 8% 5%, #e4edf2 0%, transparent 40%),
        radial-gradient(ellipse at 90% 30%, #e7dff3 0%, transparent 38%), #eeece7; color: #292c30;}
    .block-container {padding: 2.5rem 3rem; max-width: 1420px;}
    h1, h2, h3 {color: #262c32; letter-spacing: -.035em; font-weight: 600;}
    h1 {font-size: 3rem !important; line-height: 1.12;}
    [data-testid="stHeader"] {background: transparent;}
    [data-testid="stMetric"], [data-testid="stForm"], [data-testid="stExpander"] {
        background: rgba(255, 253, 246, .64); border: 1px solid rgba(255,255,255,.86);
        border-radius: 22px; box-shadow: 0 12px 30px rgba(80,73,61,.07); backdrop-filter: blur(18px);}
    [data-testid="stMetric"] {padding: 1.3rem 1.5rem;}
    [data-testid="stMetricValue"] {font-size: clamp(1.2rem, 2.2vw, 2rem); color: #334c68;}
    [data-testid="stForm"] {padding: 1.4rem;}
    [data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {
        color: #374151 !important; opacity: 1; font-weight: 500;}
    .stButton button, .stDownloadButton button, [data-testid="stFormSubmitButton"] button {
        border-radius: 999px; border-color: #d4d8db; padding: .55rem 1.1rem;
        background: #fffdf8; color: #30363e; box-shadow: 0 4px 12px #5555550a;}
    button[kind="primary"], button[kind="primaryFormSubmit"] {
        background: #263b50; border-color: #263b50; color: white;}
    .stTextInput input, .stNumberInput input {color: #292c30;}
    [data-baseweb="input"], [data-baseweb="select"] > div {background: #fffdf8; border-color: #deddd7; border-radius: 12px;}
    [data-testid="stAlert"] {background: #f7f6f0; color: #374452; border-radius: 18px;}
    .hero {background: linear-gradient(115deg, #fffdf4dd 32%, #dbedf0bb 72%, #ddd2efaa);
        border: 1px solid #ffffffde; border-radius: 30px; padding: 2.2rem 2.5rem;
        box-shadow: 0 18px 45px #6c605918; margin-bottom: 1.5rem;}
    .hero .eyebrow {letter-spacing: .16em; font-size: .72rem; color: #51677a; font-weight: 600;}
    .hero h1 {margin: .6rem 0;}
    .hero p {color: #5b6470; max-width: 650px; margin: .3rem 0;}
    iframe {border-radius: 22px;}
    @media(max-width: 700px) {.block-container {padding: 1.2rem;} .hero {padding: 1.5rem;} h1 {font-size: 2rem !important;}}
    </style>""", unsafe_allow_html=True)
    _initialize_state()
    st.markdown("""<div class="hero"><div class="eyebrow">MATEMATIKA DISKRIT / EKSPLORASI JARINGAN</div>
        <h1>Simulasi max-flow<br>dengan baseline proxy sebagai konteks</h1>
        <p>Simulasi konvoi Persib di koridor Asia Afrika. Jelajahi jaringan, atur kapasitas,
        dan lihat bagaimana kendaraan mengalir menuju kantong parkir.</p></div>""", unsafe_allow_html=True)
    st.caption("Sumber: persib_konvoi/data · Baseline Juli 2026 adalah proxy Minggu biasa, bukan pengukuran saat konvoi. Proxy tidak mengubah kapasitas model.")
    if st.button("Reset ke data awal"):
        scenario = load_persib_scenario()
        st.session_state.graph = scenario.graph
        st.session_state.parameters = scenario.parameters
        st.session_state.results = None
        st.session_state.comparison = None
        st.session_state.map_click = None
        st.session_state.map_location_version += 1
        st.rerun()

    graph: GraphModel = st.session_state.graph
    parameters: FlowParameters = st.session_state.parameters
    st.caption(f"{len(graph.nodes)} titik peta + 3 vertex virtual · "
               f"{len(build_flow_arcs(graph, parameters, parameters.scen))} arc aliran")
    algorithm = st.selectbox(
        "Algoritma max-flow (untuk visualisasi peta)",
        ["dinic", "ford_fulkerson"],
        format_func={
            "dinic": "Dinic",
            "ford_fulkerson": "Ford-Fulkerson",
        }.get,
        key="algorithm",
        on_change=_on_algorithm_change,
        help="Pergantian langsung diterapkan pada hasil dan peta. Nilai max-flow dapat tetap sama; statistik proses menunjukkan perbedaannya.",
    )
    recalculate = st.button("Hitung ulang & ukur waktu", type="primary",
                            help="Menjalankan ulang kedua algoritma dan memperbarui hasil serta waktu eksekusinya.")
    st.caption("Hasil awal dihitung otomatis. Pilihan algoritma mengganti tampilan; tombol ini menjalankan ulang perbandingan dan pengukuran waktu.")
    if recalculate or st.session_state.comparison is None:
        try:
            graph.validate()
            comparison = compare_algorithms(
                graph,
                parameters,
                ("Ford-Fulkerson", "Dinic"),
            )
            st.session_state.comparison = comparison
        except (ValueError, RuntimeError) as error:
            st.error(f"Perhitungan gagal: {error}")
            st.session_state.results = None
            st.session_state.comparison = None

    if st.session_state.comparison:
        active_name = {"dinic": "Dinic", "ford_fulkerson": "Ford-Fulkerson"}[algorithm]
        st.session_state.results = st.session_state.comparison[active_name]
    results = st.session_state.results
    if results:
        _render_algorithm_status(results, st.session_state.comparison, parameters.scen)
        _render_results(results, parameters.scen, st.session_state.get("comparison"))

    with st.expander("Sapuan kapasitas parkir · demand tak terbatas"):
        sweep_rows = _parking_sweep_rows(graph, parameters)
        sweep_frame = pd.DataFrame(sweep_rows).set_index("Kapasitas parkir")
        st.line_chart(
            sweep_frame,
            x_label="Kapasitas parkir",
            y_label="Max-flow (smp/jam)",
        )
        st.caption(
            "Garis konvoi mulai berada di bawah normal pada kapasitas parkir x4. "
            "Kapasitas parkir dan demand tak terbatas dimodelkan dengan batas "
            "numerik non-pembatas 1.000.000.000."
        )

    with st.expander("Sapuan beban dasar lalu lintas"):
        beban_dasar_persen = st.slider(
            "Beban dasar lalu lintas (% kapasitas jalan)",
            min_value=0,
            max_value=90,
            value=0,
            step=1,
            key="road_load_sensitivity_percent",
        )
        road_sweep_rows = _road_load_sweep_rows(graph, parameters)
        road_sweep_frame = pd.DataFrame(road_sweep_rows)
        st.line_chart(
            road_sweep_frame,
            x="Beban dasar jalan (%)",
            y=["Normal", "Konvoi"],
            x_label="Beban dasar lalu lintas (% kapasitas jalan)",
            y_label="Max-flow (smp/jam)",
        )
        selected_point = next(
            (
                row for row in road_sweep_rows
                if row["Beban dasar jalan (%)"] == beban_dasar_persen
            ),
            None,
        )
        if selected_point is None:
            selected_point = _road_load_point(
                graph, parameters, beban_dasar_persen
            )
        normal_column, convoy_column = st.columns(2)
        normal_column.metric(
            f"Max-flow normal · beban dasar {beban_dasar_persen}%",
            f"{selected_point['Normal']:,.0f} smp/jam",
        )
        convoy_column.metric(
            f"Max-flow konvoi · beban dasar {beban_dasar_persen}%",
            f"{selected_point['Konvoi']:,.0f} smp/jam",
        )
        st.caption(
            "Skenario sensitivitas, bukan pengukuran. Proxy TomTom tidak dapat "
            "dikonversi menjadi beban dasar. Parkir mulai bukan satu-satunya "
            "bottleneck sekitar 74% untuk konvoi dan 83% untuk normal. Pengali "
            "m = 1 - beban dasar; "
            "hanya kapasitas arc jalan yang dikalikan. Demand ditetapkan 5.000 "
            "smp/jam dan kapasitas parkir mengikuti graf. Eksperimen ini terpisah "
            "dari opsi Kurangi beban dasar lalu lintas."
        )

    left, right = st.columns([1.55, 1])
    with left:
        st.subheader("Peta jaringan")
        result = results.get(parameters.scen) if results else None
        baseline = load_proxy_baseline()
        baseline_period = st.selectbox(
            "Jam baseline",
            baseline.periods,
            index=baseline.periods.index("13:00-14:00")
            if "13:00-14:00" in baseline.periods
            else 0,
            help="Perubahan jam hanya mengubah informasi baseline yang ditampilkan, "
            "bukan kapasitas atau hasil max-flow.",
        )
        show_low_coverage = st.checkbox(
            "Tampilkan data cakupan rendah",
            value=False,
            key="show_low_coverage_baseline",
            help="Kecepatan berstatus RENDAH disembunyikan secara default. "
            "Jika diaktifkan, nilainya ditampilkan berwarna abu-abu.",
        )
        st.caption(
            f"Lapisan data: {baseline.label} · {baseline.date_label}. "
            "Kecepatan dan cakupan ditampilkan sebagai konteks; tidak digunakan "
            "untuk menghitung kapasitas atau hasil solver."
        )
        if result:
            st.caption(f"Menampilkan aliran {result.algorithm} · {parameters.scen}. "
                       "Dinic: biru · Ford-Fulkerson: ungu · semakin gelap, semakin tinggi utilisasi.")
        map_data = st_folium(
            build_map(
                graph, parameters, result, baseline, baseline_period,
                show_low_coverage,
            ),
            height=540,
            use_container_width=True,
            returned_objects=["last_clicked"],
            key=f"network_map_{algorithm}",
        )
        clicked = map_data.get("last_clicked") if map_data else None
        if clicked:
            location = (float(clicked["lat"]), float(clicked["lng"]))
            if location != st.session_state.map_click:
                st.session_state.map_click = location
                st.session_state.map_location_version += 1
        st.caption("Klik peta untuk memilih lokasi node baru.")
        with st.expander("Tabel baseline proxy per ruas"):
            st.caption(
                f"Tabel untuk jam {baseline_period}. Nilai kecepatan RENDAH "
                f"{'ditampilkan (abu-abu)' if show_low_coverage else 'disembunyikan'}; "
                "cakupan dan status sumber tetap ditampilkan."
            )
            table_rows = _baseline_table_rows(
                baseline, baseline_period, show_low_coverage
            )
            table = pd.DataFrame(table_rows)
            if show_low_coverage:
                table = table.style.apply(
                    lambda row: [
                        "color: #808080"
                        if row["Status cakupan"] == "RENDAH"
                        and column == "Kecepatan baseline (km/jam)"
                        else ""
                        for column in row.index
                    ],
                    axis=1,
                )
            st.dataframe(table, hide_index=True, width="stretch")
            st.caption(
                "Sumber: TomTom Traffic Stats (Route Analysis), rata-rata Minggu "
                "biasa Juli 2026. Proxy, bukan pengukuran konvoi. Proxy tidak "
                "mengubah kapasitas model."
            )
        if result is None:
            st.markdown(
                """
                <div style="display:flex;flex-wrap:wrap;gap:14px;align-items:center;font-size:0.88rem;padding:8px 12px;border-radius:8px;background:rgba(148,163,184,0.12);">
                    <b>Keterangan Garis (Sebelum Dihitung):</b>
                    <span><span style="display:inline-block;width:18px;height:4px;background:#555555;vertical-align:middle;margin-right:6px;"></span>Koridor Asia Afrika</span>
                    <span><span style="display:inline-block;width:18px;height:4px;background:#2563eb;vertical-align:middle;margin-right:6px;"></span>Jaringan jalan penghubung</span>
                    <span><span style="display:inline-block;width:18px;height:0;border-top:3px dashed #d9481e;vertical-align:middle;margin-right:6px;"></span>Jalur rute konvoi</span>
                    <span><span style="display:inline-block;width:18px;height:0;border-top:2px dashed #94a3b8;vertical-align:middle;margin-right:6px;"></span>Tidak ikut jaringan aliran</span>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            light, medium, dark = ALGORITHM_PALETTES[result.algorithm]
            st.markdown(
                f"""
                <div style="display:flex;flex-wrap:wrap;gap:14px;align-items:center;font-size:0.88rem;padding:8px 12px;border-radius:8px;background:rgba(148,163,184,0.12);">
                    <b>Utilisasi aliran · {result.algorithm}:</b>
                    <span><span style="display:inline-block;width:18px;height:4px;background:{light};vertical-align:middle;margin-right:6px;"></span>Rendah (&gt; 0 – &lt; 50%)</span>
                    <span><span style="display:inline-block;width:18px;height:4px;background:{medium};vertical-align:middle;margin-right:6px;"></span>Sedang (50 – &lt; 99%)</span>
                    <span><span style="display:inline-block;width:18px;height:4px;background:{dark};vertical-align:middle;margin-right:6px;"></span>Jenuh (≥ 99%)</span>
                    <span><span style="display:inline-block;width:18px;height:4px;background:#94a3b8;vertical-align:middle;margin-right:6px;"></span><b>Abu-abu</b>: Tidak dilewati aliran (0 smp/jam)</span>
                    <span><span style="display:inline-block;width:18px;height:0;border-top:3px dashed #64748b;vertical-align:middle;margin-right:6px;"></span><b>Putus-putus</b>: Jalur konvoi / non-aliran</span>
                </div>
                """,
                unsafe_allow_html=True,
            )

    with right:
        _render_parameter_editor(parameters)

    st.divider()
    st.subheader("Bentuk jaringanmu")
    st.caption("Perubahan tersimpan selama sesi. Unduh JSON untuk melanjutkannya nanti.")
    nodes_tab, edges_tab, files_tab = st.tabs(["Titik & parkir", "Ruas jalan", "Impor & ekspor"])
    with nodes_tab:
        row1_left, row1_right = st.columns(2)
        with row1_left:
            _render_node_editor(graph)
        with row1_right:
            _render_add_node(graph)
    with edges_tab:
        row2_left, row2_right = st.columns(2)
        with row2_left:
            _render_edge_editors(graph)
        with row2_right:
            _render_add_edge(graph)
    with files_tab:
        st.subheader("Impor dan ekspor")
        export_columns = st.columns(4)
        export_columns[0].download_button(
            "JSON graf",
            _export_json(graph, parameters),
            file_name="graf_asia_afrika.json",
            mime="application/json",
        )
        for column, export_type, label, filename in (
            (export_columns[1], "nodes", "CSV node", "node_graf_asia_afrika.csv"),
            (export_columns[2], "edges", "CSV edge", "edge_graf_asia_afrika.csv"),
            (export_columns[3], "arcs", "CSV jaringan aliran", "jaringan_aliran.csv"),
        ):
            column.download_button(
                label,
                _export_csv(graph, parameters, export_type),
                file_name=filename,
                mime="text/csv",
            )

        uploaded = st.file_uploader("Impor JSON graf", type=["json"])
        if uploaded and st.button("Muat graf JSON", key="load_json"):
            try:
                data = json.loads(uploaded.getvalue())
                if not isinstance(data, dict):
                    raise ValueError("Isi file JSON harus berupa objek.")
                imported_graph = GraphModel.from_dict(data)
                imported_parameters = FlowParameters.from_dict(data.get("p") or {})
                st.session_state.graph = imported_graph
                st.session_state.parameters = imported_parameters
                _clear_results()
                st.session_state.map_click = None
                st.session_state.map_location_version += 1
                st.success("Graf JSON berhasil dimuat.")
                st.rerun()
            except (json.JSONDecodeError, ValueError, KeyError, TypeError) as error:
                st.error(f"File JSON tidak valid: {error}")


if __name__ == "__main__":
    main()
