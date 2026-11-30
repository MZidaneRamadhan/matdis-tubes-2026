from html import escape

import folium

from cases.baseline_loader import ProxyBaseline
from core.flow_model import edge_capacity
from core.graph_model import FlowParameters, GraphEdge, GraphModel
from core.simulation_runner import ScenarioResult


BASE_EDGE_COLORS = {
    "konvoi": "#d9481e",
    "asia_afrika": "#555555",
    "jaringan": "#2563eb",
}
ALGORITHM_PALETTES = {
    "Dinic": ("#60a5fa", "#2563eb", "#1e3a8a"),
    "Ford-Fulkerson": ("#c084fc", "#9333ea", "#581c87"),
    "Push-Relabel": ("#5eead4", "#0d9488", "#134e4a"),
}
NODE_COLORS = {
    "Pintu masuk": "darkred",
    "Kantong parkir": "green",
    "Gmaps": "blue",
    "Simpul koridor": "cadetblue",
}


def _format(value: float) -> str:
    return f"{value:,.0f}"


def _edge_color(index: int, edge_type: str, result: ScenarioResult | None) -> str:
    if result is None:
        return BASE_EDGE_COLORS[edge_type]
    flow = result.edge_results.get(index, {}).get("flow", 0.0)
    capacity = result.edge_results.get(index, {}).get("capacity", 0.0)
    if capacity <= 0 or flow <= 0:
        return "#94a3b8"
    utilization = flow / capacity
    palette = ALGORITHM_PALETTES[result.algorithm]
    if utilization >= 0.99:
        return palette[2]
    if utilization >= 0.5:
        return palette[1]
    return palette[0]


def _baseline_popup(
    edge: GraphEdge,
    baseline: ProxyBaseline | None,
    period: str | None,
    show_low_coverage: bool,
) -> str:
    if baseline is None or period is None:
        return ""

    directions = [(edge.u, edge.v)]
    if edge.dir == "two":
        directions.append((edge.v, edge.u))

    details = (
        "<hr><b>Baseline proxy — bukan input kapasitas</b><br>"
        f"{escape(baseline.label)} · {escape(baseline.date_label)}<br>"
        f"Periode: {escape(period)}"
    )
    for start, end in directions:
        observation = baseline.observations.get((start, end, period))
        safe_direction = f"{escape(start)} → {escape(end)}"
        if observation is None:
            details += f"<br>{safe_direction}: TIDAK ADA DATA"
            continue

        speed = (
            f"{observation.speed_kmh:.2f} km/jam"
            if observation.speed_kmh is not None
            else "Tidak tersedia"
        )
        low_coverage = observation.coverage_status == "RENDAH"
        if low_coverage and not show_low_coverage:
            speed = "Disembunyikan (cakupan rendah)"
        elif low_coverage:
            speed = f'<span style="color:#808080">{speed}</span>'
        coverage = (
            f"{observation.coverage:.1%}"
            if observation.coverage is not None
            else "Tidak tersedia"
        )
        details += (
            f"<br>{safe_direction}: {speed}"
            f" · cakupan {coverage} · {escape(observation.coverage_status)}"
            f" · Arc {escape(observation.arc_id)}, edge {escape(observation.edge_id)}"
        )
    return details


def build_map(
    graph: GraphModel,
    parameters: FlowParameters,
    result: ScenarioResult | None = None,
    baseline: ProxyBaseline | None = None,
    baseline_period: str | None = None,
    show_low_coverage: bool = False,
) -> folium.Map:
    graph.validate()
    center = [-6.9195, 107.6095]
    if graph.nodes:
        center = [
            sum(node.lat for node in graph.nodes.values()) / len(graph.nodes),
            sum(node.lon for node in graph.nodes.values()) / len(graph.nodes),
        ]
    map_view = folium.Map(location=center, zoom_start=14, control_scale=True)

    # Gambar aliran positif terakhir agar tidak tertutup arc balik beraliran nol.
    ordered_edges = sorted(enumerate(graph.edges), key=lambda item:
                           result.edge_results.get(item[0], {}).get("flow", 0) if result else 0)
    for index, edge in ordered_edges:
        start = graph.nodes[edge.u]
        end = graph.nodes[edge.v]
        safe_start = escape(edge.u)
        safe_end = escape(edge.v)
        capacity = (
            result.edge_results.get(index, {}).get("capacity", 0.0)
            if result
            else edge_capacity(edge, parameters, parameters.scen)
        )
        flow = result.edge_results.get(index, {}).get("flow", 0.0) if result else 0.0
        popup = (
            f"<b>{safe_start} → {safe_end}</b><br>"
            f"{edge.type}, {'satu arah' if edge.dir == 'one' else 'dua arah'}<br>"
            f"Kapasitas ({result.scenario if result else 'pilih skenario'}): "
            f"{_format(capacity)} smp/jam"
        )
        if result:
            popup += f"<br>Algoritma: {escape(result.algorithm)}<br>Aliran: {_format(flow)} smp/jam"
        popup += _baseline_popup(
            edge, baseline, baseline_period, show_low_coverage
        )
        if edge.flow:
            folium.PolyLine(
                locations=[(start.lat, start.lon), (end.lat, end.lon)],
                color=_edge_color(index, edge.type, result),
                weight=5 if edge.type == "asia_afrika" else 3,
                opacity=0.9,
                dash_array="10, 8" if edge.type == "konvoi" else None,
                tooltip=f"{safe_start} → {safe_end}",
                popup=folium.Popup(popup, max_width=320),
            ).add_to(map_view)
        else:
            folium.PolyLine(
                locations=[(start.lat, start.lon), (end.lat, end.lon)],
                color="#94a3b8",
                weight=2,
                opacity=0.5,
                dash_array="3, 8",
                tooltip=f"{safe_start} → {safe_end} (tidak dihitung)",
                popup=folium.Popup(popup, max_width=320),
            ).add_to(map_view)

    for key, node in graph.nodes.items():
        safe_key = escape(key)
        safe_name = escape(node.nama)
        details = (
            f"<b>{safe_key} — {safe_name}</b><br>{node.jenis}"
            f"<br>Koordinat: {node.lat:.6f}, {node.lon:.6f}"
        )
        if node.pcap is not None:
            details += f"<br>Kapasitas parkir: {_format(node.pcap)} smp/jam"
        if node.macet:
            details += "<br>Titik macet dilaporkan"
        folium.Marker(
            location=(node.lat, node.lon),
            tooltip=f"{safe_key}: {safe_name}",
            popup=folium.Popup(details, max_width=320),
            icon=folium.Icon(
                color=NODE_COLORS[node.jenis],
                icon="info-sign",
            ),
        ).add_to(map_view)

    folium.LayerControl().add_to(map_view)
    return map_view
