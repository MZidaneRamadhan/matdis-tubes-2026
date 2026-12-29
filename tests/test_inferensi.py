import pytest
import yaml

from tes_beta.task_kelompok import DEFAULT_CONFIG, analyze
from tes_beta.tutorial01 import (
    UnificationFailure, Variable, apply_substitution, format_term, parse_term, unify,
)


def test_numbered_variables_and_integer_constants():
    pattern = parse_term("terhubung(?1, ?2)")
    values = unify(pattern, parse_term("terhubung(1, 2)"))
    assert values == {Variable("?1"): 1, Variable("?2"): 2}
    assert format_term(apply_substitution(pattern, values)) == "terhubung(1, 2)"
    with pytest.raises(UnificationFailure):
        unify(parse_term("terhubung(1, ?1)"), parse_term("terhubung(3, 4)"))
    with pytest.raises(UnificationFailure, match="Occurs Check"):
        unify(parse_term("?1"), parse_term("f(?1)"))


def test_module_8_queries_and_resolution(capsys):
    analyze()
    output = capsys.readouterr().out
    assert "parkir_liar_marak(?1) -> {?1 = 2}" in output
    assert "kapasitas_jalur_turun(?1) -> {?1 = 2}" in output
    assert "wajib_pengalihan_arus(2) -> True" in output
    assert "macet_menjalar(?1, ?2) -> {?1 = 2, ?2 = 3}" in output
    assert "wajib_pengalihan_arus(3) -> False" in output
    assert "EMPTY CLAUSE" in output


def test_custom_query_and_multiple_solutions(capsys):
    analyze(custom_query="gangguan_masuk_koridor(1, ?2)")
    assert "gangguan_masuk_koridor(1, ?2) -> {?2 = 2}" in capsys.readouterr().out
    analyze(custom_query="terhubung(2, ?1)")
    assert "terhubung(2, ?1) -> {?1 = 3} | {?1 = 4}" in capsys.readouterr().out


def test_missing_fact_breaks_chain(tmp_path, capsys):
    config = yaml.safe_load(DEFAULT_CONFIG.read_text(encoding="utf-8"))
    config["facts"].remove("massa_membludak(2)")
    path = tmp_path / "inferensi.yaml"
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    analyze(path)
    output = capsys.readouterr().out
    assert "parkir_liar_marak(?1) -> {?1 = 2}" in output
    assert "kapasitas_jalur_turun(?1) -> False" in output
    assert "wajib_pengalihan_arus(2) -> False" in output
    assert "macet_menjalar(?1, ?2) -> False" in output
    assert "EMPTY CLAUSE" not in output


def test_road_scenario_uses_both_endpoints_and_active_scenario(tmp_path, capsys):
    road = DEFAULT_CONFIG.with_name("inferensi_ruas.yaml")
    config = yaml.safe_load(road.read_text(encoding="utf-8"))
    scenario = yaml.safe_load((road.parent / config["base_scenario"]).read_text(encoding="utf-8"))
    next(n for n in scenario["nodes"] if n["id"] == "J5")["macet"] = False
    config["base_scenario"] = "scenario.yaml"
    path = tmp_path / road.name
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    scenario_file = tmp_path / "scenario.yaml"
    scenario_file.write_text(yaml.safe_dump(scenario), encoding="utf-8")
    analyze(path)
    output = capsys.readouterr().out
    assert "MGU = {?3 = 10}" in output
    assert "Efektif = 1923" in output
    scenario["parameters"]["scen"] = "normal"
    scenario_file.write_text(yaml.safe_dump(scenario), encoding="utf-8")
    analyze(path)
    output = capsys.readouterr().out
    assert "kapasitas_menurun(5, 10) -> False" in output
    assert "Efektif = 4643" in output
