from cases.scenario_loader import load_scenario, load_persib_scenario
from core.flow_model import edge_capacity


def test_scenario_loads_the_original_map_parameters_and_nodes():
    scenario = load_scenario()

    assert scenario.case_id == "asia_afrika"
    assert scenario.parameters.Q == 5000
    assert scenario.graph.nodes["GS"].nama.startswith("Gedung Sate")
    assert scenario.graph.nodes["P1"].pcap == 500
    assert scenario.graph.nodes["J5"].macet


def test_convoy_reduction_is_applied_only_to_affected_edges():
    scenario = load_scenario()
    edge = next(edge for edge in scenario.graph.edges if edge.u == "E1")

    assert edge_capacity(edge, scenario.parameters, "normal") == 3400
    assert edge_capacity(edge, scenario.parameters, "konvoi") == 2040


def test_background_traffic_cannot_make_capacity_negative():
    scenario = load_scenario()
    edge = next(edge for edge in scenario.graph.edges if edge.type == "asia_afrika")
    edge.bg = 100_000

    assert edge_capacity(edge, scenario.parameters, "normal") == 0


def test_persib_editor_matches_latest_model_and_road_bottleneck():
    from core.flow_model import build_flow_arcs
    from core.simulation_runner import solve_scenario

    scenario = load_persib_scenario()
    graph, parameters = scenario.graph, scenario.parameters
    assert len(graph.nodes) + 3 == 26
    assert len(build_flow_arcs(graph, parameters, "normal")) == 60
    for algorithm in ("Ford-Fulkerson", "Dinic"):
        for condition in ("normal", "konvoi"):
            result = solve_scenario(graph, parameters, condition, algorithm, repeats=1)
            assert result.flow_result.max_flow == 2700
            assert {result.arcs[i].kind for i in result.flow_result.min_cut} == {"park"}

    parameters.Q = 1_000_000
    for node in graph.nodes.values():
        if node.pcap is not None:
            node.pcap = 1_000_000
    assert solve_scenario(graph, parameters, "normal", repeats=1).flow_result.max_flow == 18243
    assert solve_scenario(graph, parameters, "konvoi", repeats=1).flow_result.max_flow == 12803


def test_persib_effective_capacities_survive_json_roundtrip():
    import json
    from core.graph_model import GraphModel
    from core.flow_model import build_flow_arcs

    scenario = load_persib_scenario()
    restored = GraphModel.from_dict(json.loads(json.dumps(scenario.graph.to_dict())))
    for condition in ("normal", "konvoi"):
        assert build_flow_arcs(restored, scenario.parameters, condition) == build_flow_arcs(
            scenario.graph, scenario.parameters, condition
        )
