"""The ClassPad's catalogue: the shared one, with its own versions where the ClassPad differs
(SDD-16 3.1 and 4.1; digest 3.4 and 5).

- Solutions are a list, `{x=-2,x=3}`, a system's `{x=3,y=1}`, and none is `No Solution`; `solve`
  takes `x` when no variable is given.
- Spellings and argument orders are the ClassPad's (digest 3.4 and 6.3): `diff(E[,x[,n[,a]]])`,
  `log(base,x)`, `normCDf(lo,hi,σ,μ)`, `invNormCDf(["L"|"R"|"C",]p[,σ,μ])`, `binomialPDf(x,n,p)`,
  `binomialCDf(lo,hi,n,p)`, `stdDev` and `variance` (the sample forms), `int` truncates and `intg`
  is the floor, `tanLine`, `re`, `im`, `conjg`, `combine`, `simplify`, `cExpand`, `rand(a,b)`.
- `fMin` and `fMax` give the value and where it is, `{MinValue=3,x=2}`, and take bounds.
"""

from collections.abc import Callable, Sequence

from cassim.core import ast
from cassim.core.catalog import SHARED, Catalog
from cassim.core.catalog.registry import EagerEntry, Entry, Host, LazyEntry, eager, lazy
from cassim.core.compat import sympy_adapter as cas
from cassim.core.errors import DATA_TYPE, TIError
from cassim.core.values import Bool, Expr, ListValue, Shown, Str, Value

CATALOG = Catalog(base=SHARED)
NO_SOLUTION = "No Solution"
X = ast.Name("x")  # the ClassPad's variable when none is given (digest 3.4)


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
    if len(parts) == 1:  # one solution of a system, `{x=3,y=1}`; `{-2<x<3}` stays whole
        each = tuple(cas.conjuncts(parts[0]))
        if all(cas.equation_sides(part) is not None for part in each):
            parts = each
    return ListValue(tuple(Expr(part) for part in parts))


def _shared(name: str) -> Entry:
    entry = SHARED.lookup(name)
    assert entry is not None, name
    return entry


def _listed(name: str) -> None:
    """Register the shared `name` again, its result written as a list of solutions, with `x`
    as the variable when none is given."""
    shared = _shared(name)
    assert isinstance(shared, LazyEntry), name
    run = shared.run

    def listed(host: Host, args: tuple[ast.Expr, ...]) -> Value:
        given = args if len(args) > 1 else (*args, X)
        # `solve(E)` with no relation means E=0 (digest 3.4)
        if not _relation(given[0]):
            given = (ast.Compare(given[0], (("=", ast.Number("0")),)), *given[1:])
        return solutions(run(host, given))

    CATALOG.add_function(LazyEntry(shared.name, listed, 1, shared.high, shared.cas))


for _name in ("solve", "cSolve"):
    _listed(_name)


def _relation(node: ast.Expr) -> bool:
    """Whether an argument of solve is already a relation, or relations joined or listed."""
    if isinstance(node, ast.Binary) and node.op in {"and", "or", "|"}:
        return True
    return isinstance(node, ast.Compare | ast.ListLit)


def _reordered(name: str, target: str, order: Sequence[int], low: int, high: int) -> None:
    """`name` is the shared `target` with its arguments in the ClassPad's order: argument i of
    the target is argument `order[i]` of the ClassPad's (those not given are left out)."""
    shared = _shared(target)
    run = shared.run

    def call(host: Host, args: list[Value]) -> Value:
        given = [args[i] for i in order if i < len(args)]
        return run(host, given)  # ty: ignore[invalid-argument-type]

    def call_lazy(host: Host, args: tuple[ast.Expr, ...]) -> Value:
        return run(host, tuple(args[i] for i in order if i < len(args)))  # ty: ignore

    if isinstance(shared, LazyEntry):
        CATALOG.add_function(LazyEntry(name, call_lazy, low, high, shared.cas))
    else:
        CATALOG.add_function(EagerEntry(name, call, low, high, shared.cas))


# name, the shared function, the order of its arguments, and the ClassPad's arity
for _name, _target, _order, _low, _high in (
    ("normCDf", "normCdf", (0, 1, 3, 2), 2, 4),  # (lo,hi,σ,μ) -> (lo,hi,μ,σ)
    ("binomialPDf", "binomPdf", (1, 2, 0), 3, 3),  # (x,n,p) -> (n,p,x)
    ("binomialCDf", "binomCdf", (2, 3, 0, 1), 4, 4),  # (lo,hi,n,p) -> (n,p,lo,hi)
    ("stdDev", "stDevSamp", (0,), 1, 1),
    ("variance", "varSamp", (0,), 1, 1),
    ("int", "iPart", (0,), 1, 1),  # the ClassPad's int truncates: int(-2.5) is -2
    ("intg", "floor", (0,), 1, 1),
    ("tanLine", "tangentLine", (0, 1, 2), 3, 3),
    ("re", "real", (0,), 1, 1),
    ("im", "imag", (0,), 1, 1),
    ("conjg", "conj", (0,), 1, 1),
    ("combine", "comDenom", (0,), 1, 1),
    ("cExpand", "expand", (0,), 1, 1),
):
    _reordered(_name, _target, _order, _low, _high)


@eager("log", 1, 2, into=CATALOG)
def _log(host: Host, args: list[Value]) -> Value:
    """`log(x)` is the common logarithm; `log(base,x)` puts the base first (digest 3.4)."""
    run = _shared("log").run
    return run(host, args if len(args) == 1 else [args[1], args[0]])  # ty: ignore


@eager("simplify", 1, into=CATALOG)
def _simplify(_host: Host, args: list[Value]) -> Value:
    """As far as it goes, trigonometric identities included (`sin(x)^2+cos(x)^2` is 1)."""
    value = args[0]
    return Expr(cas.simplified(value.raw)) if isinstance(value, Expr) else value


@eager("rand", 0, 2, into=CATALOG)
def _rand(host: Host, args: list[Value]) -> Value:
    """`rand()` is a number in [0,1); `rand(a,b)` an integer from a to b (digest 3.4)."""
    if len(args) == 2:  # noqa: PLR2004
        return _shared("randInt").run(host, args)  # ty: ignore[invalid-argument-type]
    return _shared("rand").run(host, args)  # ty: ignore[invalid-argument-type]


# The left-tail area for each tail, as an expression of the given area `p`
_LEFT_AREA = {
    "L": ast.Name("p"),
    "R": ast.Binary("-", ast.Number("1"), ast.Name("p")),
    "C": ast.Binary("/", ast.Binary("+", ast.Number("1"), ast.Name("p")), ast.Number("2")),
}


@eager("invNormCDf", 1, 4, into=CATALOG)
def _inverse_normal(host: Host, args: list[Value]) -> Value:
    """`invNormCDf(["L"|"R"|"C",]p[,σ,μ])`: the bound with area p to its left (L, the default),
    to its right (R), or the upper bound of a central interval of area p (C). σ is 1 and μ is 0
    unless given."""
    tail = "L"
    if args and isinstance(args[0], Str):
        tail, args = args[0].value.upper(), args[1:]
    if tail not in _LEFT_AREA or not args or len(args) > 3:  # noqa: PLR2004
        raise TIError(DATA_TYPE)
    sigma = args[1] if len(args) > 1 else host.expr(ast.Number("1"))
    mu = args[2] if len(args) > 2 else host.expr(ast.Number("0"))  # noqa: PLR2004
    with host.bound({"p": args[0]}):
        area = host.expr(_LEFT_AREA[tail])
    return _shared("invNorm").run(host, [area, mu, sigma])  # ty: ignore[invalid-argument-type]


def _value_at(host: Host, expression: ast.Expr, variable: ast.Expr, where: Value) -> Value:
    """`expression` with `variable` given the value `where`."""
    if not isinstance(variable, ast.Name):
        raise TIError(DATA_TYPE)
    with host.bound({variable.text: where}):
        return host.expr(expression)


@lazy("diff", 1, 4, into=CATALOG)
def _diff(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`diff(E[,x[,n[,a]]])`: the n-th derivative of E in x (x if not given), at x=a if given."""
    expression, variable = args[0], args[1] if len(args) > 1 else X
    order = args[2:3]
    derivative = ast.Call("derivative", (expression, variable, *order))
    if len(args) < 4:  # noqa: PLR2004
        return host.expr(derivative)
    where = host.expr(args[3])
    return _value_at(host, derivative, variable, where)


def _extreme(name: str, label: str) -> Callable[[Host, tuple[ast.Expr, ...]], Value]:
    def run(host: Host, args: tuple[ast.Expr, ...]) -> Value:
        """`fMin(E[,x[,a,b]])`: `{MinValue=…,x=…}`, between a and b if given (digest 3.4)."""
        expression, variable = args[0], args[1] if len(args) > 1 else X
        target: ast.Expr = ast.Call(name, (expression, variable))
        if len(args) >= 4:  # noqa: PLR2004
            bounds = ast.Compare(args[2], (("≤", variable), ("≤", args[3])))
            target = ast.Binary("|", target, bounds)
        found = host.expr(target)
        sides = cas.equation_sides(found.raw) if isinstance(found, Expr) else None
        if sides is None:
            return found
        where = Expr(sides[1])
        extreme = _value_at(host, expression, variable, where)
        if not isinstance(extreme, Expr):
            return found
        value = Expr(cas.equation(cas.symbol(label), extreme.raw))
        return ListValue((value, found))

    return run


for _name, _label in (("fMin", "MinValue"), ("fMax", "MaxValue")):
    # The shared fMin under a name nothing can type (a space in it), so the ClassPad's own can
    # call it with bounds as a `|` condition without calling itself.
    _shared_entry = _shared(_name)
    CATALOG.add_function(
        LazyEntry(f"shared {_name}", _shared_entry.run, 2, 2, cas=True)  # ty: ignore
    )
    CATALOG.add_function(LazyEntry(_name, _extreme(f"shared {_name}", _label), 1, 4, cas=True))
