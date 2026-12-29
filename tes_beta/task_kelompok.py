"""Inferensi unifikasi dan resolusi konvoi Persib dari YAML."""

import argparse
import sys
from dataclasses import dataclass, replace
from graphlib import TopologicalSorter
from itertools import count
from pathlib import Path
from typing import Iterator

import yaml

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cases.scenario_loader import load_scenario
from core.flow_model import edge_capacity
from tes_beta.tutorial01 import (
    Compound, Term, UnificationFailure, Variable, apply_substitution,
    format_substitution, format_term, parse_term, unify,
)

DEFAULT_CONFIG = Path(__file__).with_name("inferensi.yaml")


@dataclass(frozen=True)
class Clause:
    head: Term
    body: tuple[Term, ...] = ()


@dataclass(frozen=True)
class Step:
    goal: Term
    clause: int
    mgu: dict[Variable, Term]
    remaining: tuple[Term, ...]


def variables(terms):
    for term in terms:
        if isinstance(term, Variable):
            yield term
        elif isinstance(term, Compound):
            yield from variables(term.arguments)


def fresh_clause(clause, pending):
    """Pisahkan variabel lokal aturan dari variabel subgoal yang belum terikat."""
    local = set(variables((clause.head, *clause.body)))
    active = set(variables(pending))
    used = local | active
    names = (Variable(f"?{n}") for n in count(1))
    free = (var for var in names if var not in used)
    renaming = {v: next(free) for v in sorted(local & active, key=lambda v: v.name)}
    if not renaming:
        return clause
    return Clause(
        apply_substitution(clause.head, renaming),
        tuple(apply_substitution(t, renaming) for t in clause.body),
    )


def resolve(pending: tuple[Term, ...], clauses: list[Clause]) -> Iterator[list[Step]]:
    """Resolusi SLD. Coba klausa lain jika salah satu subgoal gagal."""
    if not pending:
        yield []
        return
    goal, *rest = pending
    for number, clause in enumerate(clauses, 1):
        rule = fresh_clause(clause, pending) if clause.body else clause
        try:
            mgu = unify(goal, rule.head)
        except UnificationFailure:
            continue
        remaining = tuple(apply_substitution(t, mgu) for t in (*rule.body, *rest))
        for proof in resolve(remaining, clauses):
            yield [Step(goal, number, mgu, remaining), *proof]


def predicate(term):
    if isinstance(term, Compound):
        return term.name, len(term.arguments)
    if isinstance(term, str):
        return term, 0
    raise ValueError(f"Predikat tidak valid: {format_term(term)}")


def read_rules(items):
    rules = []
    dependencies = TopologicalSorter()
    for item in items:
        if not isinstance(item["body"], list) or not item["body"]:
            raise ValueError("Body aturan harus berupa daftar premis yang tidak kosong.")
        head = parse_term(item["head"])
        body = tuple(parse_term(t) for t in item["body"])
        dependencies.add(predicate(head), *map(predicate, body))
        rules.append(Clause(head, body))
    # Tugas ini menggunakan aturan tanpa rekursi.
    dependencies.prepare()
    return rules


def road_facts(path, config, goal):
    """Turunkan fakta ruas dari skenario graf untuk contoh J5 ke J10."""
    scenario = load_scenario(path.parent / config["base_scenario"])
    graph, params = scenario.graph, scenario.parameters
    if not (isinstance(goal, Compound) and len(goal.arguments) == 2
            and all(isinstance(n, int) for n in goal.arguments)):
        raise ValueError("Goal ruas harus memiliki dua nomor simpul.")
    start, end = goal.arguments
    nodes = config["nodes"]
    if start not in nodes or end not in nodes:
        raise ValueError("Kedua nomor simpul goal harus terdaftar di nodes.")
    u, v = nodes[start], nodes[end]
    edge = next((e for e in graph.edges if (e.u, e.v) == (u, v)
                 or (e.dir == "two" and (e.v, e.u) == (u, v))), None)
    if edge is None:
        raise ValueError(f"Ruas {u} -> {v} tidak ditemukan di skenario.")

    facts = []
    if edge.type == "asia_afrika":
        facts.append(Compound("ruas_koridor", (start, end)))
    for n in (start, end):
        facts.append(Compound("ujung_ruas", (start, end, n)))
        if graph.nodes[nodes[n]].macet:
            facts.append(Compound("simpul_macet", (n,)))
    if params.scen == "konvoi":
        facts.append("konvoi_aktif")
    if edge.man is not None and edge.convoy_capacity is not None:
        reduction = edge.convoy_capacity < edge.man
    else:
        reduction = edge.hit and params.red > 0
    if reduction and edge_capacity(edge, params, "normal") > 0:
        facts.append(Compound("reduksi_aktif", (start, end)))

    print(f"Ruas: {u} -> {v} ({start} -> {end})")
    raw = replace(params, bg=False)
    print("Kapasitas ruas (kendaraan/jam)")
    print(f"  Awal = {edge_capacity(edge, raw, 'normal'):g}")
    print(f"  Skenario {params.scen} = {edge_capacity(edge, raw, params.scen):g}")
    print(f"  Efektif = {edge_capacity(edge, params, params.scen):g}")
    return facts


def answer(query, proof):
    """Terapkan MGU berurutan dan tampilkan hanya variabel milik kueri."""
    values = {var: var for var in variables((query,))}
    for step in proof:
        values = {v: apply_substitution(t, step.mgu) for v, t in values.items()}
    return format_substitution(values) if values else "True"


def show_proof(goal, clauses, proof):
    print("\nA. ANALISIS RANTAI UNIFIKASI")
    print(f"Goal: {format_term(goal)}")
    for i, step in enumerate(proof or [], 1):
        print(f"Langkah {i}: {format_term(step.goal)} dengan C{step.clause}, "
              f"MGU = {format_substitution(step.mgu)}")

    print("\nB. CLAUSAL FORM DAN PEMBUKTIAN RESOLUSI")
    for i, clause in enumerate(clauses, 1):
        literals = [f"NOT {format_term(t)}" for t in clause.body]
        print(f"C{i}: " + " OR ".join([*literals, format_term(clause.head)]))
    print(f"C{len(clauses) + 1}: NOT {format_term(goal)} (negasi goal)")
    if proof is None:
        print(f"Kesimpulan: {format_term(goal)} tidak terbukti.")
        return
    for step in proof:
        result = " OR ".join(f"NOT {format_term(t)}" for t in step.remaining)
        print(f"  Dengan C{step.clause} -> {result or 'EMPTY CLAUSE (kontradiksi)'}")
    print(f"Kesimpulan: {format_term(goal)} terbukti.")


def analyze(path: Path = DEFAULT_CONFIG, custom_query: str | None = None) -> None:
    config = yaml.safe_load(path.read_text(encoding="utf-8"))
    rules = read_rules(config["rules"])
    queries = [parse_term(q) for q in config["queries"]]
    number = config["proof_query"]
    if not isinstance(number, int) or not 1 <= number <= len(queries):
        raise ValueError("Nomor proof_query di luar daftar queries.")
    goal = queries[number - 1]
    facts = [parse_term(t) for t in config.get("facts", [])]
    for fact in facts:
        predicate(fact)
        if any(variables((fact,))):
            raise ValueError(f"Fakta harus berupa nilai tetap: {format_term(fact)}")

    print(f"TASK KELOMPOK - KONVOI PERSIB ({path.name})")
    for code, name in config.get("locations", {}).items():
        print(f"  {code} = {name}")
    if "base_scenario" in config:
        facts.extend(road_facts(path, config, goal))
    if custom_query:
        queries.append(parse_term(custom_query))
        number = len(queries)
        goal = queries[-1]

    clauses = rules + [Clause(fact) for fact in facts]
    print("\nAturan:")
    for i, rule in enumerate(rules, 1):
        print(f"R{i}: {format_term(rule.head)} :- {', '.join(map(format_term, rule.body))}.")
    print("\nHasil inferensi:")
    selected = None
    for i, query in enumerate(queries, 1):
        predicate(query)
        proofs = list(resolve((query,), clauses))
        results = dict.fromkeys(answer(query, proof) for proof in proofs)
        print(f"{i}. {format_term(query)} -> {' | '.join(results) or 'False'}")
        if i == number and proofs:
            selected = proofs[0]
    show_proof(goal, clauses, selected)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path, nargs="?", default=DEFAULT_CONFIG)
    parser.add_argument("--query", help="Tampilkan pembuktian kueri tambahan.")
    args = parser.parse_args()
    try:
        analyze(args.config, args.query)
    except (OSError, KeyError, ValueError, yaml.YAMLError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
