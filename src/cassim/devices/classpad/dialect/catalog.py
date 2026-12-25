"""The ClassPad's catalogue: the shared one, with its own versions where the ClassPad differs
(SDD-16 3.1 and 4.1; digest 3.4 and 5).

- Solutions are a list, `{x=-2,x=3}`, a system's `{x=3,y=1}`, and none is `No Solution`; `solve`
  takes `x` when no variable is given.
- Spellings and argument orders are the ClassPad's (digest 3.4 and 6.3): `diff(E[,x[,n[,a]]])`,
  `log(base,x)`, `normCDf(lo,hi,σ,μ)`, `invNormCDf(["L"|"R"|"C",]p[,σ,μ])`, `binomialPDf(x,n,p)`,
  `binomialCDf(lo,hi,n,p)`, `normPDf(x,σ,μ)`, `poissonPDf(x,λ)`, `poissonCDf(lo,hi,λ)`,
  `invPoissonCDf(p,λ)`, `stdDev` and `variance` (the sample forms), `int` truncates and `intg`
  is the floor, `tanLine`, `re`, `im`, `conjg`, `combine`, `simplify`, `cExpand`, `rand(a,b)`.
- `fMin` and `fMax` give the value and where it is, `{MinValue=3,x=2}`, and take bounds.
"""

import math
from collections.abc import Callable, Iterator, Sequence

from cassim.core import angles, ast
from cassim.core.catalog import SHARED, Catalog
from cassim.core.catalog.registry import EagerEntry, Entry, Host, LazyEntry, eager, lazy
from cassim.core.compat import sympy_adapter as cas
from cassim.core.errors import DATA_TYPE, DIMENSION_MISMATCH, DOMAIN, NON_REAL, SYNTAX, TIError
from cassim.core.settings import Angle, Calc, Domain, variable_key
from cassim.core.valueops import (
    map_value,
    matrix_of,
    raw_list,
    raw_of,
    raw_rows,
    vector_parts,
)
from cassim.core.values import Bool, Expr, ListValue, Raw, Shown, Str, Unevaluated, Value
from cassim.devices.classpad.dialect import action, finance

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
    parts = [_without_conditions(part) for part in parts]
    if len(parts) == 1:  # one solution of a system, `{x=3,y=1}`; `{-2<x<3}` stays whole
        each = tuple(cas.conjuncts(parts[0]))
        if all(cas.equation_sides(part) is not None for part in each):
            parts = each
    return ListValue(tuple(Expr(part) for part in cas.separate_families(_in_order(parts))))


def _without_conditions(part: Raw) -> Raw:
    """`y=√(4-x^2) and 4-x^2≥0` as `y=√(4-x^2)`: the ClassPad does not show where a solution
    is real [TBC]. A system's `x=3 and y=1` and an interval `-2<x<3` are kept."""
    each = cas.conjuncts(part)
    equations = [item for item in each if cas.equation_sides(item) is not None]
    return equations[0] if len(each) > 1 and len(equations) == 1 else part


def _in_order(parts: list[Raw] | tuple[Raw, ...]) -> list[Raw] | tuple[Raw, ...]:
    """Solutions `x=…` for one variable with a complex one among them, real ones first."""
    sides = [side for part in parts if (side := cas.equation_sides(part)) is not None]
    names = {name for name, _value in sides}
    if len(sides) != len(parts) or len(names) != 1:
        return parts
    ordered = cas.complex_order([value for _name, value in sides])
    if ordered is None:
        return parts
    (name,) = names
    return [cas.equation(name, value) for value in ordered]


def _shared(name: str) -> Entry:
    entry = SHARED.lookup(name)
    assert entry is not None, name
    return entry


def _listed(name: str) -> None:
    """Register the shared `name` again, its result written as a list of solutions, with `x`
    as the variable when none is given."""
    shared = _shared(name)
    assert isinstance(shared, LazyEntry), name
    complex_solve = _shared("cSolve")
    assert isinstance(complex_solve, LazyEntry)
    run, complex_run = shared.run, complex_solve.run

    def listed(host: Host, args: tuple[ast.Expr, ...]) -> Value:
        given = args if len(args) > 1 else (*args, X)
        # A condition inside, `solve(cos(2x)|0≤x≤2π,x)`, restricts the solutions as one after
        # does (2024 Methods 4MbXL-xzfqA 3:50: `{x=π/4,x=3·π/4,x=5·π/4,x=7·π/4}`)
        first = given[0]
        if isinstance(first, ast.Binary) and first.op == "|":
            inner = ast.Call(shared.name, (first.left, *given[1:]))
            return host.expr(ast.Binary("|", inner, first.right))
        # `solve(E)` with no relation means E=0 (digest 3.4)
        if not _relation(host, given[0]):
            given = (ast.Compare(given[0], (("=", ast.Number("0")),)), *given[1:])
        # In Complex, solve finds the complex solutions too (digest 3.2)
        real = name != "solve" or host.settings.domain is Domain.REAL
        return _in_listed_order(host, solutions((run if real else complex_run)(host, given)), given)

    CATALOG.add_function(LazyEntry(shared.name, listed, 1, shared.high, shared.cas))


def _in_listed_order(host: Host, found: Value, given: Sequence[ast.Expr]) -> Value:
    """A system's solution in the order its variables were listed: `solve({x+y=3,x-y=1},{y,x})`
    is `{y=1,x=2}` (ClassPad emulator check 1, F4a)."""
    if len(given) < 2 or not isinstance(given[1], ast.ListLit) or not isinstance(found, ListValue):  # noqa: PLR2004
        return found
    names = [item.text for item in given[1].items if isinstance(item, ast.Name)]

    def place(item: Value) -> int:
        sides = cas.equation_sides(item.raw) if isinstance(item, Expr) else None
        name = host.text(Expr(sides[0])) if sides is not None else ""
        return names.index(name) if name in names else len(names)

    return ListValue(tuple(sorted(found.items, key=place)))


for _name in ("solve", "cSolve"):
    _listed(_name)


def _relation(host: Host, node: ast.Expr) -> bool:
    """Whether an argument of solve is already a relation, or relations joined or listed: as
    typed, or as stored (`solve(ans,y)` after an equation)."""
    if isinstance(node, ast.Binary) and node.op in {"and", "or", "|"}:
        return True
    if isinstance(node, ast.Name):
        value = host.expr(node)
        return not isinstance(value, Expr) or cas.is_boolean(value.raw)
    return isinstance(node, ast.Compare | ast.ListLit)


def _placed[T](args: Sequence[T], order: Sequence[int], missing: dict[int, T]) -> list[T]:
    """The target's arguments: argument i is `args[order[i]]`. One the ClassPad leaves out is
    `missing[...]` when a later one is given, and is left off the end otherwise."""
    placed: list[T | None] = [
        args[i] if i < len(args) else missing.get(i) if any(j < len(args) for j in order[at:])
        else None
        for at, i in enumerate(order)
    ]  # fmt: skip
    while placed and placed[-1] is None:
        placed.pop()
    if None in placed:
        raise TIError(SYNTAX)
    return [arg for arg in placed if arg is not None]


def _reordered(
    name: str, target: str, order: Sequence[int], arity: tuple[int, int], missing: int | None = None
) -> None:
    """`name` is the shared `target` with its arguments in the ClassPad's order: argument i of
    the target is argument `order[i]` of the ClassPad's. Those not given are left off the end;
    `missing`, if given, is the default of the ClassPad's last argument when an argument the
    target takes after it is given (`normCDf(lo,hi,σ)` has μ=0)."""
    shared = _shared(target)
    run = shared.run
    gap = {} if missing is None else {len(order) - 1: missing}

    def call(host: Host, args: list[Value]) -> Value:
        fill = {at: Expr(cas.integer(value)) for at, value in gap.items()}
        return run(host, _placed(args, order, fill))  # ty: ignore[invalid-argument-type]

    def call_lazy(host: Host, args: tuple[ast.Expr, ...]) -> Value:
        fill = {at: ast.Number(str(value)) for at, value in gap.items()}
        return run(host, tuple(_placed(args, order, fill)))  # ty: ignore

    if isinstance(shared, LazyEntry):
        CATALOG.add_function(LazyEntry(name, call_lazy, *arity, shared.cas))
    else:
        CATALOG.add_function(EagerEntry(name, call, *arity, shared.cas))


# name, the shared function, the order of its arguments, the ClassPad's arity, and the default
# of its last argument when it is left out before a given one
for _row in (
    ("normCDf", "normCdf", (0, 1, 3, 2), (2, 4), 0),  # (lo,hi,σ,μ) -> (lo,hi,μ,σ); μ is 0
    ("normPDf", "normPdf", (0, 2, 1), (1, 3), 0),  # (x,σ,μ) -> (x,μ,σ); μ is 0
    ("poissonPDf", "poissPdf", (1, 0), (2, 2)),  # (x,λ) -> (λ,x)
    ("poissonCDf", "poissCdf", (2, 0, 1), (3, 3)),  # (lo,hi,λ) -> (λ,lo,hi)
    ("binomialPDf", "binomPdf", (1, 2, 0), (3, 3)),  # (x,n,p) -> (n,p,x)
    ("binomialCDf", "binomCdf", (2, 3, 0, 1), (4, 4)),  # (lo,hi,n,p) -> (n,p,lo,hi)
    ("stdDev", "stDevSamp", (0,), (1, 1)),
    ("variance", "varSamp", (0,), (1, 1)),
    ("int", "iPart", (0,), (1, 1)),  # the ClassPad's int truncates: int(-2.5) is -2
    ("intg", "floor", (0,), (1, 1)),
    ("tanLine", "tangentLine", (0, 1, 2), (3, 3)),
    ("normal", "normalLine", (0, 1, 2), (3, 3)),  # right side only (check 1, F5)
    ("re", "real", (0,), (1, 1)),
    ("im", "imag", (0,), (1, 1)),
    ("conjg", "conj", (0,), (1, 1)),
    ("combine", "comDenom", (0,), (1, 1)),
    ("cExpand", "expand", (0,), (1, 1)),
    ("arg", "angle", (0,), (1, 1)),
    ("toFrac", "exact", (0,), (1, 1)),
):
    _reordered(*_row)


@eager("log", 1, 2, into=CATALOG)
def _log(host: Host, args: list[Value]) -> Value:
    """`log(x)` is the common logarithm; `log(base,x)` puts the base first (digest 3.4)."""
    run = _shared("log").run
    return run(host, args if len(args) == 1 else [args[1], args[0]])  # ty: ignore


@eager("sum", 1, 3, into=CATALOG)
def _sum(host: Host, args: list[Value]) -> Value:
    """`sum(list[,frequencies])`: `sum({1,2,3},{5,4,6})` is 31 (check 6 AP32). A second
    argument that is not a list is the item to start from, as in the shared one [TBC]."""
    if len(args) != 2 or not isinstance(args[1], ListValue):  # noqa: PLR2004
        run = _shared("sum").run
        return run(host, args)  # ty: ignore
    items, times = (raw_list(arg) for arg in args)
    if len(items) != len(times):
        raise TIError(DIMENSION_MISMATCH)
    return Expr(cas.add_all([item * time for item, time in zip(items, times, strict=True)]))


@eager("dms", 1, 3, into=CATALOG)
def _dms(_host: Host, args: list[Value]) -> Value:
    """`dms(degrees[,minutes][,seconds])`: the degrees-only value, exact in Standard:
    `dms(3,5,6)` is 617/200 and `dms(2,30,0)` is 5/2; minutes and seconds left out are 0
    (ClassPad check 2, K17 and G9b). Decimal mode gives 3.085."""
    total = raw_of(args[0])
    for value, part in zip(args[1:], (60, 3600), strict=False):
        total = total + raw_of(value) / part
    return Expr(total)


@lazy("piecewise", 2, 3, into=CATALOG)
def _piecewise(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`piecewise(condition, value[, otherwise])`: the condition first, and a second row
    nested as the otherwise, `piecewise(x<0,x^2,piecewise(x≥0,x,1/0))` (ClassPad check 2, G9a
    and K14). The shared function takes the value first."""
    run = _shared("piecewise").run
    return run(host, (args[1], args[0], *args[2:]))  # ty: ignore


_SHARED_PROP_FRAC = _shared("propFrac")


@eager("propFrac", 1, 2, into=CATALOG)
def _prop_frac(host: Host, args: list[Value]) -> Value:
    """As the shared `propFrac`, but a negative number has its fraction first: `propFrac(-7/3)`
    is `-1/3-2`, while `propFrac(7/3)` is `2+1/3` (ClassPad check 2, K23)."""

    def proper(value: Value) -> Value:
        raw = raw_of(value)
        if not (raw.is_Rational and not raw.is_Integer and raw < -1):
            run = _SHARED_PROP_FRAC.run
            return run(host, [value])  # ty: ignore
        whole, rest = cas.proper_fraction_text(-raw)
        return Shown(Expr(raw), f"-{host.text(Expr(rest))}-{host.text(Expr(whole))}")

    return map_value(proper, args[0])


@eager("ref", 1, 2, into=CATALOG)
def row_echelon(host: Host, args: list[Value]) -> Value:
    """Row echelon form without the Nspire's choice of the largest entry: down each column the
    first row whose entry is not zero is the pivot (ClassPad check 5 AN9: `[[1,2,3][4,5,6]]`
    gives `[[1,2,3][0,1,2]]`, where the Nspire gives `[[1,5/4,3/2][0,1,2]]`)."""
    tolerance = raw_of(args[1]) if len(args) > 1 else None
    return matrix_of(cas.matrix_ref(raw_rows(args[0]), tolerance, largest=False))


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
        # The expression's value there, substituted rather than evaluated again, so that a
        # stored expression (`fMin(ans,t,0,3)`) gets the value too
        whole = host.expr(expression)
        if not isinstance(whole, Expr):
            return found
        extreme = cas.integer_simplified(cas.substitute(whole.raw, sides[0], sides[1]))
        found = Expr(cas.equation(sides[0], cas.integer_simplified(sides[1])))
        value = Expr(cas.equation(cas.symbol(label), extreme))
        if len(args) >= 4 and not cas.has_arbitrary_integer(sides[1]):  # noqa: PLR2004
            ties = _every_point(host, expression, variable, extreme, (args[2], args[3]))
            if ties:
                return ListValue((value, *ties))
        return ListValue((value, found))

    return run


_EXTREME = "extreme value"  # a name nothing can type (a space in it)
# Ties are looked for only when the extreme value is this simple. Solving for where a sum of
# sines equals a nest of radicals does not finish (2024 Methods B Q3: the device itself gives one
# point there, a decimal found numerically: cp notes, Chajgm1wP-8 5:55).
_SIMPLE_EXTREME = 6


def _every_point(
    host: Host,
    expression: ast.Expr,
    variable: ast.Expr,
    extreme: Raw,
    bounds: tuple[ast.Expr, ast.Expr],
) -> list[Expr]:
    """Every x between the bounds where `expression` takes the value `extreme`: with bounds the
    ClassPad lists them all, `{MaxValue=3,x=π/2,x=3·π/2,…}` (cp-video-notes, UFV-8H32TFw 2:50).
    Empty when solve does not give a list of equations, or the value is not simple enough to
    solve for."""
    if cas.operation_count(extreme) > _SIMPLE_EXTREME:
        return []
    equation = ast.Compare(expression, (("=", ast.Name(_EXTREME)),))
    between = ast.Compare(bounds[0], (("≤", variable), ("≤", bounds[1])))
    try:
        with host.bound({_EXTREME: Expr(extreme)}):
            found = host.expr(ast.Binary("|", ast.Call("solve", (equation, variable)), between))
    except TIError:
        return []
    if not isinstance(found, ListValue):
        return []
    points = [p for p in found.items if isinstance(p, Expr) and cas.equation_sides(p.raw)]
    return points if len(points) == len(found.items) else []


for _name, _label in (("fMin", "MinValue"), ("fMax", "MaxValue")):
    # The shared fMin under a name nothing can type (a space in it), so the ClassPad's own can
    # call it with bounds as a `|` condition without calling itself.
    _shared_entry = _shared(_name)
    CATALOG.add_function(
        LazyEntry(f"shared {_name}", _shared_entry.run, 2, 2, cas=True)  # ty: ignore
    )
    # A fifth argument, from the "numerically" dialog (check 1, C6), sets the search precision
    CATALOG.add_function(LazyEntry(_name, _extreme(f"shared {_name}", _label), 1, 5, cas=True))


# ---- arbitrary constants ------------------------------------------------------------------------
# `constn(1)` and `const(1)`, as the ClassPad writes them (conventions.py), read back as the
# arbitrary integer `@n1` and the constant `c1`.


def _arbitrary(prefix: str) -> Callable[[Host, list[Value]], Value]:
    def run(_host: Host, args: list[Value]) -> Value:
        number = cas.integer_value(raw_of(args[0]))
        if number is None or number < 1:
            raise TIError(DATA_TYPE)
        return Expr(cas.symbol(f"{prefix}{number}"))

    return run


for _name, _prefix in (("constn", "@n"), ("const", "c")):
    CATALOG.add_function(EagerEntry(_name, _arbitrary(_prefix), 1, 1, cas=True))


# ---- matrices and vectors ---------------------------------------------------------------------


@lazy("trn", 1, into=CATALOG)
def _transpose(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`trn(A)`: the transpose, `Aᵀ` on the Nspire."""
    return host.expr(ast.Postfix("ᵀ", args[0]))


def _in_angle_unit(host: Host, radians: Raw) -> Expr:
    if host.settings.angle is Angle.RADIAN:
        return Expr(radians)
    return Expr(angles.from_radians(radians, host.settings.angle))


@eager("angle", 1, 2, into=CATALOG)
def _angle(host: Host, args: list[Value]) -> Value:
    """`angle(u,v)`: the angle between two vectors, in the angle mode (digest 3.4). With one
    argument it is the argument of a complex number, as `arg`."""
    if len(args) == 1:
        return _shared("angle").run(host, args)  # ty: ignore[invalid-argument-type]
    left, right = vector_parts(args[0]), vector_parts(args[1])
    if len(left) != len(right):
        raise TIError(DIMENSION_MISMATCH)
    return _in_angle_unit(host, cas.vector_angle(left, right))


# ---- complex numbers --------------------------------------------------------------------------


@eager("compToPol", 1, into=CATALOG)
def _complex_to_polar(host: Host, args: list[Value]) -> Value:
    """`compToPol(z)`: z as `r*ⅇ^(θ*ⅈ)`, as the Nspire's ▶Polar writes it [TBC: the order]."""
    polar = SHARED.lookup_conversion("Polar")
    assert polar is not None
    return polar(host, args[0], [])


@eager("compToTrig", 1, into=CATALOG)
def _complex_to_trig(host: Host, args: list[Value]) -> Value:
    """`compToTrig(z)`: z as `r*(cos(θ)+sin(θ)*ⅈ)` [TBC: the form]."""
    modulus, argument = cas.polar_parts(raw_of(args[0]))
    turn = host.text(_in_angle_unit(host, argument))
    factor = "" if modulus == 1 else f"{host.text(Expr(modulus))}*"
    return Shown(args[0], f"{factor}(cos({turn})+sin({turn})*ⅈ)")


# ---- calculus and equations -------------------------------------------------------------------


def _name_of(host: Host, node: ast.Expr) -> str:
    if not isinstance(node, ast.Name):
        raise TIError(SYNTAX)
    return variable_key(host.settings, node.text)


@lazy("impDiff", 3, into=CATALOG)
def _implicit_derivative(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`impDiff(E,x,y)`: `y'=…` (digest 3.4) [TBC: the form]."""
    found = _shared("impDif").run(host, args)  # ty: ignore[invalid-argument-type]
    if not isinstance(found, Expr):
        return found
    return Expr(cas.equation(cas.symbol(_name_of(host, args[2]) + "'"), found.raw))


@lazy("arcLen", 4, into=CATALOG)
def _arc_length(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`arcLen(E,x,a,b)`: the length of the curve y=E from x=a to x=b."""
    expression, variable, low, high = args
    slope = ast.Call("derivative", (expression, variable))
    square = ast.Binary("^", slope, ast.Number("2"))
    length = ast.Call("√", (ast.Binary("+", ast.Number("1"), square),))
    return host.expr(ast.Call("∫", (length, variable, low, high)))


@eager("absExpand", 1, into=CATALOG)
def _abs_expand(host: Host, args: list[Value]) -> Value:
    """`absExpand(|u|=v)`: `u=v or u=-v`, the positive case first (ClassPad emulator check 1,
    abs-equation; equations only for now)."""
    value = args[0]
    cases = cas.absolute_value_case_list(value.raw) if isinstance(value, Expr) else None
    if cases is None:
        return value
    text = " or ".join(host.text(Expr(case)) for case in cases)
    return Shown(Expr(cas.absolute_value_cases(raw_of(value))), text)


_MAX_ORDER = 4  # up to the fourth derivative


def _primes(name: str) -> list[str]:
    return [name + "'" * order for order in range(1, _MAX_ORDER + 1)]


@lazy("dSolve", 3, 3 + 2 * _MAX_ORDER, into=CATALOG)
def _d_solve(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`dSolve(E,x,y[,x=a,y=b[,x=c,y'=d]])`: the solution as a list, `{y=3*ⅇ^(2*x)}`. A
    condition is a pair, a value of x and the value there of y or of a derivative (digest 3.4),
    or one equation `y(0)=2`, as the Interactive dialog enters it (ClassPad emulator check 1,
    C11). Without a solution the equation comes back in a list, `{y'=x^2+y^2}` (check 1,
    dsolve.no-analytic; with initial values [TBC])."""
    x, y = _name_of(host, args[1]), _name_of(host, args[2])
    variable = cas.symbol(x)
    bindings: dict[str, Value] = {x: Expr(variable), y: Expr(cas.function_of(y, variable))}
    for order, primed in enumerate(_primes(y), start=1):
        bindings[primed] = Expr(cas.derivative_of_function(y, variable, order))
    with host.bound(bindings):
        conditions = raw_of(host.expr(args[0]))
    for condition in _initial_values(host, (x, y), args[3:]):
        conditions = cas.conjunction(conditions, condition)
    solution = cas.solve_ode(conditions, variable, y)
    if solution is None:
        return ListValue((host.expr(args[0]),))
    return ListValue((Expr(solution),))


def _initial_values(host: Host, names: tuple[str, str], args: Sequence[ast.Expr]) -> Iterator[Raw]:
    """dSolve's conditions, each `y(a)=b` (or `y'(a)=b`) or a pair `x=a,y=b`."""
    at = 0
    while at < len(args):
        written = _called_condition(host, names, args[at])
        if written is not None:
            yield written
            at += 1
        elif at + 1 < len(args):
            yield _initial_value(host, names, args[at], args[at + 1])
            at += 2
        else:
            raise TIError(DATA_TYPE)


def _called_condition(host: Host, names: tuple[str, str], condition: ast.Expr) -> Raw | None:
    """`y(a)=b` or `y'(a)=b` as the condition y(a)=b; None for anything else."""
    x, y = names
    if not (isinstance(condition, ast.Compare) and len(condition.rest) == 1):
        return None
    called = condition.first
    if not (isinstance(called, ast.Call) and len(called.args) == 1):
        return None
    if called.func.rstrip("'") != y:
        return None
    order = len(called.func) - len(y)
    point = raw_of(host.expr(called.args[0]))
    value = raw_of(host.expr(condition.rest[0][1]))
    return cas.equation(cas.derivative_at(y, cas.symbol(x), order, point), value)


def _initial_value(host: Host, names: tuple[str, str], where: ast.Expr, what: ast.Expr) -> Raw:
    """`x=a` and `y=b` (or `y'=b`) as the condition y(a)=b (or y'(a)=b)."""
    x, y = names
    if not (isinstance(where, ast.Compare) and isinstance(what, ast.Compare)):
        raise TIError(DATA_TYPE)
    if len(where.rest) != 1 or len(what.rest) != 1 or _name_of(host, where.first) != x:
        raise TIError(DATA_TYPE)
    named = _name_of(host, what.first)
    order = len(named) - len(named.rstrip("'"))
    if named.rstrip("'") != y:
        raise TIError(DATA_TYPE)
    point, value = raw_of(host.expr(where.rest[0][1])), raw_of(host.expr(what.rest[0][1]))
    return cas.equation(cas.derivative_at(y, cas.symbol(x), order, point), value)


@eager("rSolve", 1, 3, into=CATALOG)
def _r_solve(_host: Host, args: list[Value]) -> Value:
    """`rSolve(a(n+1)=…,a(1)=b)`: the n-th term as a list, `{a(n)=2*3^(n-1)}` (digest 3.4)."""
    found = cas.solve_recurrence(raw_of(args[0]), [raw_of(arg) for arg in args[1:]])
    if found is None:
        return Unevaluated("rSolve", tuple(args))
    return ListValue((Expr(found),))


def _factor_complex(host: Host, args: list[Value]) -> Value:
    """`factor` factors over the complex numbers in Complex mode, and there is no `cFactor`:
    the ClassPad keeps `cFactor(z^2+9)` as an unknown function (emulator check 1, factor-over-c)."""
    real = _shared("factor")
    assert isinstance(real, EagerEntry)
    if host.settings.calc is Calc.APPROXIMATE and all(raw_of(arg).is_number for arg in args):
        return args[0]  # in Decimal a number stays one [TBC]; the Nspire writes `(2.)^3·…`
    if host.settings.domain is Domain.REAL:
        return real.run(host, args)
    if len(args) > 1:
        return real.run(host, args)

    def each(value: Value) -> Value:
        raw = raw_of(value)
        if raw.is_Rational:  # a number is factored into primes in any mode
            return real.run(host, [value])
        return Expr(cas.factor_over_complex(raw))

    return map_value(each, args[0])


CATALOG.add_function(EagerEntry("factor", _factor_complex, 1, 2, cas=False))
CATALOG.hide("cFactor")
# The TI-Nspire's own functions, which the ClassPad does not have (its own `rotate`, `shift` and
# the like are registered in this catalogue and are not hidden by this)
_NSPIRE_ONLY = """
    approxRational arccoth arccsch arcsech centralDiff char charPoly constructMat corrMat count
    countIf cPolyRoots dbd dbd_DMY dbd_MDY dominantTerm exp▶list format freqTable▶list frequency
    getLangInfo getLockInfo getPlatform getType getVarInfo ifFn inString intDiv interpolate irr
    mirr newList npv ord P▶Rx P▶Ry R▶Pr R▶Pθ R▶Ptheta randMat randPoly randSamp rk23 rotate
    setMode     deltaTmpCnv seqn series shift sumIf system tmpCnv ΔtmpCnv
"""
for _nspire_only in _NSPIRE_ONLY.split():
    CATALOG.hide(_nspire_only)


_SHARED_INTEGRAL = _shared("∫")


@lazy("∫", 2, 5, into=CATALOG)
def _integral(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`∫(E,x[,a,b[,tol]])`: with a tolerance, as the Numeric choice of the Interactive dialog
    enters it (ClassPad emulator check 1, C2c), the definite integral as a decimal."""
    found = _SHARED_INTEGRAL.run(host, args[:4])  # ty: ignore[invalid-argument-type]
    if len(args) < 5:  # noqa: PLR2004
        return found
    return map_value(lambda value: Expr(cas.approximate(raw_of(value))), found)


_AREA_TOLERANCE = 1e-12  # a cumulative area equal to the one given, to rounding, is enough


@eager("invPoissonCDf", 2, into=CATALOG)
def _inverse_poisson(host: Host, args: list[Value]) -> Value:
    """`invPoissonCDf(p,λ)`: the smallest x with P(X<=x) at least p (the Examples booklet's
    `0714`: p 0.8074 and λ 2.26 give 3)."""
    del host
    area, rate = (cas.real_float(raw_of(arg)) for arg in args)
    if area is None or rate is None:
        raise TIError(DATA_TYPE)
    if not 0 <= area <= 1 or rate <= 0:
        raise TIError(DOMAIN)
    # A running total of the terms, each from its logarithm so a large λ neither overflows nor
    # underflows: milliseconds even for λ = 10^5, where adding up poissCdf from 0 at each count
    # took minutes. The answer is within a few hundred σ of λ, so the search stops there.
    below = 0.0
    last = int(rate + 400 * math.sqrt(rate) + 100)
    for count in range(last + 1):
        below += math.exp(count * math.log(rate) - rate - math.lgamma(count + 1))
        if below >= area - _AREA_TOLERANCE:
            return Expr(cas.integer(count))
    return Expr(cas.integer(last))


@eager("gamma", 1, 1, into=CATALOG)
def _gamma(_host: Host, args: list[Value]) -> Value:
    """Γ, from the Advance keyboard's template (check 3, N14: `Γ(5)` is 24)."""
    return map_value(lambda value: Expr(cas.gamma(raw_of(value))), args[0])


# Advanced Format's Fourier Transform setting is one of these named definitions, not a number
# (check 5 P24); the function's fourth argument is its place in this list, 0 to 4, matching the
# constants `cas.fourier` uses. Advanced Format is not built: the device's default, Pure Math,
# is the fourth argument when none is given, as the F□(□)[□] template copies it (`,1`: N14)
FOURIER_DEFINITIONS = (
    "Modern Physics", "Pure Math", "Probability", "Classical Physics", "Signal Processing"
)  # fmt: skip
FOURIER_DEFAULT = FOURIER_DEFINITIONS.index("Pure Math")


@eager("fourier", 3, 4, into=CATALOG)
def _fourier(host: Host, args: list[Value]) -> Value:
    """`fourier(f(x),x,ω[,n])` (check 3, N14: `fourier(t,x,1,1)` is 0). A transform with ⅈ
    in it is Non-Real in Calc in Real mode (check 5 P25: `fourier(sin(x),x,w,1)`)."""
    n = cas.real_float(raw_of(args[3])) if len(args) > 3 else FOURIER_DEFAULT  # noqa: PLR2004
    if n is None or n != int(n):
        raise TIError(DATA_TYPE)
    found = cas.fourier(raw_of(args[0]), raw_of(args[1]), raw_of(args[2]), int(n))
    if found is None:
        return Unevaluated("fourier", tuple(args))
    if host.settings.domain is Domain.REAL and cas.has_imaginary_unit(found):
        raise TIError(NON_REAL)
    return Expr(found)


# ---- Action ▸ Financial (UG 11-4) ---------------------------------------------------------------

for _entry in finance.entries():
    CATALOG.add_function(_entry)

action.register(CATALOG)
