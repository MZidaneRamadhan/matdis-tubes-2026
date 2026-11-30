from dataclasses import dataclass
import csv
from pathlib import Path
from typing import Any

import yaml

from config.settings import DEFAULT_SCENARIO, PROJECT_ROOT
from core.graph_model import FlowParameters, GraphModel


@dataclass(frozen=True)
class Scenario:
    case_id: str
    title: str
    description: str
    graph: GraphModel
    parameters: FlowParameters


def load_persib_scenario() -> Scenario:
    """Adaptasi data hasil pull untuk editor yang sudah ada, tanpa menyalin dataset."""
    data_dir = PROJECT_ROOT / "persib_konvoi" / "data"
    def read(name):
        with (data_dir / name).open(encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))

    vertices = read("vertices.csv")
    raw_arcs = read("flow_arcs.csv")
    # S0, S, T tetap dibentuk oleh build_flow_arcs seperti pada editor semula.
    nodes = {row["vertex_id"]: {
        "nama": row["nama"], "jenis": row["jenis"],
        "lat": row["latitude"], "lon": row["longitude"],
        "macet": row["titik_macet"].lower() == "true",
        "pcap": row["kapasitas_parkir"] or None,
    } for row in vertices if row["latitude"] and row["longitude"]}
    edges = []
    metadata = {row["edge_id"]: row for row in read("edges.csv")}
    # Satu arc terarah per baris agar kapasitas/asimetri flow_arcs tidak hilang.
    for arc in raw_arcs:
        if arc["jenis_arc"] != "jalan":
            continue
        row = metadata[arc["edge_id"]]
        edges.append({"u": arc["from"], "v": arc["to"], "dir": "one",
                      "type": row["jenis_edge"], "lanes": row["jumlah_lajur"],
                      "w": row["lebar_m"] or None,
                      "man": arc["kapasitas_normal"],
                      "convoy_capacity": arc["kapasitas_konvoi"],
                      "hit": row["terdampak"].lower() == "true"})
    # Ruas rute yang tidak ikut aliran tetap terlihat di peta.
    for row in metadata.values():
        if row["ikut_aliran"].lower() == "true":
            continue
        edges.append({"u": row["from"], "v": row["to"], "dir": row["arah"],
                      "type": row["jenis_edge"], "flow": False,
                      "man": row["kapasitas_normal"],
                      "convoy_capacity": row["kapasitas_konvoi"]})
    demand = next(float(row["kapasitas_normal"]) for row in raw_arcs if row["jenis_arc"] == "demand")
    return Scenario("persib_konvoi", "Konvoi Persib · Asia Afrika", "Model kelompok dari data CSV terbaru.",
                    GraphModel.from_dict({"nodes": nodes, "edges": edges}),
                    FlowParameters.from_dict({"Q": demand, "bg": False}))


def load_scenario(path: str | Path = DEFAULT_SCENARIO) -> Scenario:
    scenario_path = Path(path)
    with scenario_path.open(encoding="utf-8") as scenario_file:
        data: Any = yaml.safe_load(scenario_file)
    if not isinstance(data, dict):
        raise ValueError(f"Format skenario tidak valid: {scenario_path}")
    graph = GraphModel.from_dict(data)
    parameters = FlowParameters.from_dict(data.get("parameters") or {})
    case_id = str(data.get("case_id", "")).strip()
    title = str(data.get("title", "")).strip()
    if not case_id or not title:
        raise ValueError("Skenario harus memiliki 'case_id' dan 'title'.")
    return Scenario(
        case_id=case_id,
        title=title,
        description=str(data.get("description", "")),
        graph=graph,
        parameters=parameters,
    )
