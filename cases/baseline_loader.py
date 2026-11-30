import csv
from dataclasses import dataclass
from pathlib import Path

from config.settings import PROJECT_ROOT


@dataclass(frozen=True)
class BaselineArc:
    arc_id: str
    edge_id: str
    start: str
    end: str


@dataclass(frozen=True)
class BaselineObservation:
    arc_id: str
    edge_id: str
    start: str
    end: str
    period: str
    speed_kmh: float | None
    coverage: float | None
    covered_distance_m: float | None
    coverage_status: str


@dataclass(frozen=True)
class ProxyBaseline:
    label: str
    date_label: str
    periods: tuple[str, ...]
    arcs: tuple[BaselineArc, ...]
    observations: dict[tuple[str, str, str], BaselineObservation]


def _optional_float(value: str) -> float | None:
    return float(value) if value else None


def load_proxy_baseline(path: str | Path | None = None) -> ProxyBaseline:
    baseline_path = Path(path) if path else (
        PROJECT_ROOT / "persib_konvoi" / "baseline_proxy_minggu_juli_2026.csv"
    )
    observations: dict[tuple[str, str, str], BaselineObservation] = {}
    periods: list[str] = []
    arc_path = PROJECT_ROOT / "persib_konvoi" / "data" / "flow_arcs.csv"
    with arc_path.open(encoding="utf-8-sig", newline="") as handle:
        arcs = tuple(
            BaselineArc(
                arc_id=row["arc_id"],
                edge_id=row["edge_id"],
                start=row["from"],
                end=row["to"],
            )
            for row in csv.DictReader(handle)
            if row["jenis_arc"] == "jalan"
        )

    with baseline_path.open(encoding="utf-8-sig", newline="") as handle:
        rows = csv.DictReader(handle)
        first_row = next(rows, None)
        if first_row is None:
            raise ValueError(f"Data baseline kosong: {baseline_path}")

        label = first_row["label_baseline"]
        date_label = first_row["tanggal"]
        for row in (first_row, *rows):
            period = row["jam"]
            if not period.startswith("Dasar ") and period not in periods:
                periods.append(period)
            observation = BaselineObservation(
                arc_id=row["arc_id"],
                edge_id=row["edge_id"],
                start=row["dari"],
                end=row["ke"],
                period=period,
                speed_kmh=_optional_float(row["kecepatan_harmonik_kmh"]),
                coverage=_optional_float(row["cakupan"]),
                covered_distance_m=_optional_float(row["jarak_tercakup_m"]),
                coverage_status=row["status_cakupan"],
            )
            key = (observation.start, observation.end, observation.period)
            if key in observations:
                raise ValueError(
                    f"Data baseline memiliki duplikat ruas dan periode: {key}"
                )
            observations[key] = observation

    return ProxyBaseline(label, date_label, tuple(periods), arcs, observations)
