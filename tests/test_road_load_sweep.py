import sys
from pathlib import Path

from cases.scenario_loader import load_persib_scenario
from core.flow_model import build_flow_arcs
from core.simulation_runner import solve_scenario
from scripts.run_simulation import _road_load_sweep_rows


PERSIB_DIR = Path(__file__).resolve().parents[1] / "persib_konvoi"
sys.path.insert(0, str(PERSIB_DIR))

from maxflow_konvoi import (  # noqa: E402
    DEFAULT_BEBAN_DASAR_M,
    eksperimen_beban_dasar,
    find_terminals,
    load,
)


EXPECTED_FLOWS = {
    0: (2700, 2700),
    25: (2700, 2700),
    50: (2700, 2700),
    60: (2700, 2700),
    70: (2700, 2700),
    75: (2700, 2681),
    80: (2700, 2545),
    85: (2516, 1920),
    90: (1824, 1280),
}


def test_flow_arc_multiplier_scales_only_road_arcs():
    scenario = load_persib_scenario()
    normal_arcs = build_flow_arcs(
        scenario.graph, scenario.parameters, "normal"
    )
    scaled_arcs = build_flow_arcs(
        scenario.graph,
        scenario.parameters,
        "normal",
        road_capacity_multiplier=0.5,
    )

    for original, scaled in zip(normal_arcs, scaled_arcs):
        if original.kind == "jalan":
            assert scaled.capacity == int(round(original.capacity * 0.5))
        else:
            assert scaled.capacity == original.capacity


def test_standalone_sweep_matches_expected_flows_and_verifies_each_case():
    vertices, arcs, _ = load(PERSIB_DIR / "data")
    source, sink = find_terminals(vertices)

    rows = eksperimen_beban_dasar(
        vertices, arcs, source, sink, demand_value=5000
    )

    assert len(rows) == len(DEFAULT_BEBAN_DASAR_M) * 2
    assert list(rows[0]) == [
        "beban_dasar_persen",
        "lam",
        "max_flow",
        "demand_tak_terlayani",
        "jenis_arc_min_cut",
        "arc_min_cut",
    ]
    for row in rows:
        expected_normal, expected_convoy = EXPECTED_FLOWS[
            row["beban_dasar_persen"]
        ]
        expected = expected_normal if row["lam"] == 0 else expected_convoy
        assert row["max_flow"] == expected
        assert row["demand_tak_terlayani"] == 5000 - expected

    threshold_rows = eksperimen_beban_dasar(
        vertices, arcs, source, sink, demand_value=5000,
        jalan_m=(0.26, 0.25, 0.17, 0.16),
    )
    threshold_flows = {
        (row["beban_dasar_persen"], row["lam"]): row["max_flow"]
        for row in threshold_rows
    }
    assert threshold_flows == {
        (74.0, 0.0): 2700,
        (74.0, 1.0): 2700,
        (75.0, 0.0): 2700,
        (75.0, 1.0): 2681,
        (83.0, 0.0): 2700,
        (83.0, 1.0): 2177,
        (84.0, 0.0): 2631,
        (84.0, 1.0): 2048,
    }


def test_application_sweep_is_independent_of_existing_background_checkbox():
    scenario = load_persib_scenario()
    scenario.parameters.Q = 1
    scenario.parameters.bg = True
    scenario.graph.edges[0].bg = 10_000
    scenario.graph.edges[0].convoy_capacity = None

    rows = _road_load_sweep_rows(scenario.graph, scenario.parameters)
    by_percent = {row["Beban dasar jalan (%)"]: row for row in rows}

    assert (by_percent[0]["Normal"], by_percent[0]["Konvoi"]) == (2700, 2700)
    assert (by_percent[90]["Normal"], by_percent[90]["Konvoi"]) == (1824, 1280)
    assert scenario.parameters.Q == 1
    assert scenario.parameters.bg is True
    assert scenario.graph.edges[0].bg == 10_000
