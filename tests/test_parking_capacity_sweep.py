import sys
from pathlib import Path


PERSIB_DIR = Path(__file__).resolve().parents[1] / "persib_konvoi"
sys.path.insert(0, str(PERSIB_DIR))

from maxflow_konvoi import eksperimen_parkir, find_terminals, load


def test_parking_capacity_sweep_reveals_road_bottleneck():
    verts, arcs, _ = load(PERSIB_DIR / "data")
    src, snk = find_terminals(verts)

    rows = eksperimen_parkir(verts, arcs, src, snk, [1, 2, 3, 4, 5, 6])

    assert [
        (
            row["pengali_kapasitas_parkir"],
            row["max_flow_normal_smp_jam"],
            row["max_flow_konvoi_smp_jam"],
            row["selisih_normal_minus_konvoi_smp_jam"],
        )
        for row in rows
    ] == [
        (1, 2700, 2700, 0),
        (2, 5400, 5400, 0),
        (3, 8100, 8100, 0),
        (4, 10800, 10723, 77),
        (5, 13500, 12723, 777),
        (6, 16200, 12803, 3397),
        ("tak terbatas", 18243, 12803, 5440),
    ]
    assert all(row["demand"] == "tak terbatas" for row in rows)
