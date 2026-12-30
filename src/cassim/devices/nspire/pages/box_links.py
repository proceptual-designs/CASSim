"""Which Math Boxes follow from which: after Enter in `a:=5`, those that use `a` are worked out
again at once (emulator check 6 run 15, CH1; FR-NOTE-001)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from cassim.core import ast
from cassim.core.dialect import default_dialect
from cassim.core.errors import TISyntaxError

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from cassim.core.results import VariableInfo


def names(line: str) -> tuple[frozenset[str], frozenset[str]]:
    """The names that `line` stores in, and those it uses; capitals do not count."""
    try:
        statements = default_dialect().parse(line).statements
    except TISyntaxError:
        return frozenset(), frozenset()
    stores: set[str] = set()
    uses: set[str] = set()
    for statement in statements:
        parts: list[object] = [statement]
        if isinstance(statement, ast.Assign | ast.Store | ast.Define):
            target = statement.target
            parts = [statement.body if isinstance(statement, ast.Define) else statement.value]
            if isinstance(target, ast.Name):
                stores.add(target.text.casefold())
            elif isinstance(target, ast.Call):  # a function, or an item of a list
                stores.add(target.func.casefold())
            else:
                stores |= {name.casefold() for name in ast.names_used(target)}
        elif isinstance(statement, ast.Command):  # `DelVar a` changes what it names
            stores |= {name.casefold() for name in ast.names_used(statement)}
        uses |= {name.casefold() for part in parts for name in ast.names_used(part)}
    return frozenset(stores), frozenset(uses)


def followers(changed: str, lines: Sequence[str], variables: Iterable[VariableInfo]) -> list[int]:
    """Which of `lines` are to be worked out again after the line `changed`, in an order that
    leaves each of them right: a line after those that store what it uses."""
    stored, _ = names(changed)
    if not stored:
        return []
    read = [names(line) for line in lines]
    # `f(2)` changes with `a` where f(x) is x+a; and so on through the Problem's variables
    kept = [(row.name.casefold(), names(row.source)[1]) for row in variables if row.source]
    new, waiting, links = set(stored), set[int](), dict(kept)
    while True:
        before = len(new), len(waiting)
        new |= {name for name, uses in links.items() if uses & new}
        for number, (stores, uses) in enumerate(read):
            if number not in waiting and uses & new:
                waiting.add(number)
                new |= stores
        if (len(new), len(waiting)) == before:
            break
    order: list[int] = []
    while waiting:
        ready = [
            number
            for number in sorted(waiting)
            if not any(read[other][0] & read[number][1] for other in waiting - {number})
        ]
        following = ready[0] if ready else min(waiting)  # two that use each other: as written
        order.append(following)
        waiting.remove(following)
    return order
