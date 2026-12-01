"""The ClassPad's catalogue: the shared one, with its own versions where the ClassPad differs
(SDD-16 3.1 and 4.1; digest 3.4 and 5).

- `solve` gives its solutions as a list, `{x=-2,x=3}`; no solution is `No Solution` (digest 5).
"""

from cassim.core.catalog import SHARED, Catalog
from cassim.core.catalog.registry import EagerEntry, Entry, Host, LazyEntry
from cassim.core.compat import sympy_adapter as cas
from cassim.core.values import Bool, Expr, ListValue, Shown, Value

CATALOG = Catalog(base=SHARED)
NO_SOLUTION = "No Solution"


def solutions(value: Value) -> Value:
    """A result of solve as the ClassPad shows it: a list of its alternatives."""
    if isinstance(value, Bool) and not value.value:
        return Shown(value, NO_SOLUTION)
    if not isinstance(value, Expr):
        return value
    parts = cas.alternatives(value.raw)
    if parts is None:
        return value
    if not parts:
        return Shown(value, NO_SOLUTION)
    return ListValue(tuple(Expr(part) for part in parts))


def _listed(name: str) -> None:
    """Register the shared `name` again, its result written as a list of solutions."""
    shared = SHARED.lookup(name)
    assert shared is not None, name
    entry: Entry
    if isinstance(shared, LazyEntry):
        run_lazy = shared.run
        entry = LazyEntry(
            shared.name, lambda host, args: solutions(run_lazy(host, args)), shared.low,
            shared.high, shared.cas,
        )  # fmt: skip
    else:
        run_eager = shared.run

        def eager(host: Host, args: list[Value]) -> Value:
            return solutions(run_eager(host, args))

        entry = EagerEntry(shared.name, eager, shared.low, shared.high, shared.cas)
    CATALOG.add_function(entry)


for _name in ("solve", "cSolve"):
    _listed(_name)
