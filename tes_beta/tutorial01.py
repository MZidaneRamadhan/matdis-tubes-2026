"""Simulasi unifikasi term FOL sederhana untuk praktikum Modul 9."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Variable:
    name: str


@dataclass(frozen=True)
class Compound:
    name: str
    arguments: tuple[Term, ...]


Term = Variable | Compound | str | int
TOKEN_PATTERN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|\?[0-9]+|[0-9]+|[(),]")


class UnificationFailure(Exception):
    """Raised when two terms cannot be unified."""


class TermParser:
    """Parse constants, variables, and nested function/predicate terms."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.tokens: list[str] = []
        position = 0

        while position < len(text):
            if text[position].isspace():
                position += 1
                continue

            match = TOKEN_PATTERN.match(text, position)
            if match is None:
                raise ValueError(
                    f"Karakter tidak valid pada posisi {position}: "
                    f"{text[position]!r}"
                )
            self.tokens.append(match.group())
            position = match.end()

        self.position = 0

    def parse(self) -> Term:
        if not self.tokens:
            raise ValueError("Term tidak boleh kosong.")

        term = self._parse_term()
        if self.position != len(self.tokens):
            raise ValueError(f"Token tidak terduga: {self.tokens[self.position]}")
        return term

    def _parse_term(self) -> Term:
        if self.position >= len(self.tokens):
            raise ValueError("Term tidak lengkap.")

        name = self.tokens[self.position]
        if name in {"(", ")", ","}:
            raise ValueError(f"Nama term tidak valid: {name}")
        self.position += 1

        if name.isdigit():
            return int(name)

        is_variable = name.startswith("?") or name[0].isupper()
        if self._has_next("("):
            if is_variable:
                raise ValueError("Variabel tidak dapat memiliki argumen.")
            self.position += 1
            arguments: list[Term] = []

            if not self._has_next(")"):
                while True:
                    arguments.append(self._parse_term())
                    if self._has_next(","):
                        self.position += 1
                        continue
                    break

            self._expect(")")
            return Compound(name, tuple(arguments))

        if is_variable:
            return Variable(name)
        return name

    def _has_next(self, token: str) -> bool:
        return self.position < len(self.tokens) and self.tokens[self.position] == token

    def _expect(self, token: str) -> None:
        if not self._has_next(token):
            raise ValueError(f"Term tidak lengkap: diharapkan {token!r}.")
        self.position += 1


def parse_term(text: str) -> Term:
    return TermParser(text).parse()


def dereference(term: Term, substitutions: dict[Variable, Term]) -> Term:
    while isinstance(term, Variable) and term in substitutions:
        term = substitutions[term]
    return term


def occurs(
    variable: Variable, term: Term, substitutions: dict[Variable, Term]
) -> bool:
    term = dereference(term, substitutions)
    if term == variable:
        return True
    if isinstance(term, Compound):
        return any(occurs(variable, arg, substitutions) for arg in term.arguments)
    return False


def unify(term1: Term, term2: Term) -> dict[Variable, Term]:
    """Return the most general unifier, or raise UnificationFailure."""
    substitutions: dict[Variable, Term] = {}
    pending = [(term1, term2)]

    while pending:
        left, right = pending.pop()
        left = dereference(left, substitutions)
        right = dereference(right, substitutions)

        if left == right:
            continue

        if isinstance(left, Variable):
            if occurs(left, right, substitutions):
                raise UnificationFailure(
                    "Occurs Check: variabel muncul di dalam term penggantinya."
                )
            substitutions[left] = right
            continue

        if isinstance(right, Variable):
            if occurs(right, left, substitutions):
                raise UnificationFailure(
                    "Occurs Check: variabel muncul di dalam term penggantinya."
                )
            substitutions[right] = left
            continue

        if isinstance(left, Compound) and isinstance(right, Compound):
            if left.name != right.name:
                raise UnificationFailure(
                    "Nama predikat/fungsi berbeda "
                    f"({left.name} vs {right.name})."
                )
            if len(left.arguments) != len(right.arguments):
                raise UnificationFailure(
                    "Jumlah argumen berbeda "
                    f"({len(left.arguments)} vs {len(right.arguments)})."
                )
            pending.extend(zip(left.arguments, right.arguments))
            continue

        if isinstance(left, Compound) or isinstance(right, Compound):
            raise UnificationFailure(
                "Struktur fungsi/predikat tidak cocok dengan konstanta."
            )
        raise UnificationFailure(f"Konstanta dasar berbeda ({left} vs {right}).")

    return substitutions


def apply_substitution(
    term: Term, substitutions: dict[Variable, Term]
) -> Term:
    term = dereference(term, substitutions)
    if isinstance(term, Compound):
        return Compound(
            term.name,
            tuple(apply_substitution(arg, substitutions) for arg in term.arguments),
        )
    return term


def format_term(term: Term) -> str:
    if isinstance(term, Variable):
        return term.name
    if isinstance(term, Compound):
        arguments = ", ".join(format_term(arg) for arg in term.arguments)
        return f"{term.name}({arguments})"
    return str(term)


def format_substitution(substitutions: dict[Variable, Term]) -> str:
    if not substitutions:
        return "{}"

    entries = []
    for variable in sorted(substitutions, key=lambda item: item.name):
        value = apply_substitution(substitutions[variable], substitutions)
        entries.append(f"{variable.name} = {format_term(value)}")
    return "{" + ", ".join(entries) + "}"


def run_case(term1_text: str, term2_text: str) -> None:
    print(f"Mengunifikasi: {term1_text} dengan {term2_text}")
    print("-" * 40)

    try:
        term1 = parse_term(term1_text)
        term2 = parse_term(term2_text)
        substitutions = unify(term1, term2)
    except (ValueError, UnificationFailure) as error:
        print("Hasil: GAGAL")
        print(f"Alasan: {error}")
    else:
        print("Hasil: BERHASIL. Ditemukan Substitusi Paling Umum (MGU).")
        print(f"Substitusi: {format_substitution(substitutions)}")

    print("-" * 40)
    print()


def main() -> None:
    print("--- DEMO UNIFIKASI DASAR (Variabel dan Konstanta) ---")
    run_case("5", "5")
    run_case("5", "10")
    run_case("?1", "10")
    run_case("?1", "?2")

    print("--- DEMO UNIFIKASI PREDIKAT/FUNGSI ---")
    run_case("ruas_koridor(5, 10)", "ruas_koridor(5, ?1)")
    run_case("ujung_ruas(?1, 10, ?1)", "ujung_ruas(5, ?2, 5)")
    run_case("ruas_koridor(5, ?1)", "kapasitas_menurun(5, 10)")
    run_case("p(5, ?2, f(?3))", "p(5, 10, f(6))")

    print("--- DEMO UNIFIKASI RUMIT (Chain Substitution & Occurs Check) ---")
    run_case("p(?1, ?1)", "p(5, ?2)")
    run_case("p(?1, f(?1))", "p(?2, 10)")
    run_case("p(?1, f(?1))", "p(?2, f(g(?2)))")


if __name__ == "__main__":
    main()
