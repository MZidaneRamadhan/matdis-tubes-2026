from dataclasses import dataclass
import math

from core.graph_model import FlowParameters, GraphEdge, GraphModel


SOURCE = "S0"
SOURCE_GATE = "S"
SINK = "T"
INF_CAPACITY = float("inf")


@dataclass(frozen=True)
class FlowArc:
    start: str
    end: str
    capacity: float
    edge_id: int | None = None
    kind: str = "jalan"
    node: str | None = None


def edge_capacity(edge: GraphEdge, parameters: FlowParameters, scenario: str) -> float:
    # Kapasitas efektif dari dataset Persib sudah memperhitungkan gangguan.
    if edge.man is not None and edge.convoy_capacity is not None:
        return edge.convoy_capacity if scenario == "konvoi" else edge.man
    if edge.man is not None:
        capacity = edge.man
    else:
        capacity = edge.lanes * parameters.c0 * edge.fc * parameters.fc / parameters.smp
    if scenario == "konvoi" and edge.hit:
        capacity *= 1 - parameters.red
    if parameters.bg:
        capacity -= edge.bg
    return max(0.0, capacity)


def build_flow_arcs(
    graph: GraphModel,
    parameters: FlowParameters,
    scenario: str,
    road_capacity_multiplier: float = 1.0,
) -> list[FlowArc]:
    if scenario not in ("normal", "konvoi"):
        raise ValueError(f"Skenario aliran tidak dikenal: {scenario!r}.")
    if not math.isfinite(road_capacity_multiplier) or not 0 <= road_capacity_multiplier <= 1:
        raise ValueError("Pengali kapasitas jalan harus berada di antara 0 dan 1.")

    arcs: list[FlowArc] = []
    for index, edge in enumerate(graph.edges):
        if not edge.flow:
            continue
        capacity = edge_capacity(edge, parameters, scenario)
        if road_capacity_multiplier != 1.0:
            capacity = int(round(capacity * road_capacity_multiplier))
        arcs.append(FlowArc(edge.u, edge.v, capacity, edge_id=index))
        if edge.dir == "two":
            arcs.append(FlowArc(edge.v, edge.u, capacity, edge_id=index))

    arcs.append(FlowArc(SOURCE, SOURCE_GATE, parameters.Q, kind="demand"))
    for key, node in graph.nodes.items():
        if node.jenis == "Pintu masuk":
            arcs.append(FlowArc(SOURCE_GATE, key, INF_CAPACITY, kind="source"))
        elif node.jenis == "Kantong parkir":
            arcs.append(FlowArc(key, SINK, node.pcap or 0, kind="park", node=key))
    return arcs
