"""More of the commands on the ClassPad's Action menu, each as ClassPad check 6 recorded it
(rows AU1 to AU21 of the evidence repository's `classpad-check6-results.md`).

`catalog.py` holds the ones built before. Still greyed: Clear_a_z and DispStat, which act on the
application rather than give a value, and the bond functions.
"""

from __future__ import annotations

from collections.abc import Callable
from fractions import Fraction

from cassim.core import angles, ast
from cassim.core.catalog import SHARED, Catalog
from cassim.core.catalog.registry import Host, eager, lazy
from cassim.core.compat import sympy_adapter as cas
from cassim.core.errors import (
    DATA_TYPE,
    DIMENSION_MISMATCH,
    DOMAIN,
    NON_REAL,
    VARIABLE_NAME_NEEDED,
    TIError,
)
from cassim.core.settings import Angle, Domain, variable_key
from cassim.core.valueops import (
    list_of,
    map_value,
    matrix_of,
    raw_list,
    raw_of,
    raw_rows,
    vector_parts,
)
from cassim.core.values import Expr, ListValue, Raw, Shown, Unevaluated, Value, Void

type Rows = list[list[Raw]]
_X = "x"  # the variable when none is given


def _shared(host: Host, name: str, *args: Value) -> Value:
    entry = SHARED.lookup(name)
    assert entry is not None, name
    return entry.run(host, list(args))  # ty: ignore[invalid-argument-type]


def _whole(value: Value, low: int = 0) -> int:
    number = cas.integer_value(raw_of(value))
    if number is None:
        raise TIError(DATA_TYPE)
    if number < low:
        raise TIError(DOMAIN)
    return number


def _number(value: Value) -> float:
    number = cas.real_float(raw_of(value))
    if number is None:
        raise TIError(DATA_TYPE)
    return number


def _chance(value: Value) -> Raw:
    raw = raw_of(value)
    number = cas.real_float(raw)
    if number is None:
        raise TIError(DATA_TYPE)
    if not 0 <= number <= 1:
        raise TIError(DOMAIN)
    return raw


def _real_mode_only(host: Host, found: Raw) -> Expr:
    """An answer with ⅈ in it is Non-Real in Calc in Real mode."""
    if host.settings.domain is Domain.REAL and cas.has_imaginary_unit(found):
        raise TIError(NON_REAL)
    return Expr(found)


def _repeated(args: list[Value]) -> list[Raw]:
    """A list's items, each as many times as its frequency when a second list gives them."""
    items = raw_list(args[0])
    if len(args) == 1:
        return items
    counts = raw_list(args[1])
    if len(counts) != len(items):
        raise TIError(DIMENSION_MISMATCH)
    times = [_whole(Expr(count)) for count in counts]
    if sum(times) > _MOST_ITEMS:
        raise TIError(DOMAIN)
    return [item for item, count in zip(items, times, strict=True) for _ in range(count)]


_MOST_ITEMS = 100_000  # a guard on fill and on frequencies, not the device's limit


def register(catalog: Catalog) -> None:
    """Put every command here in the ClassPad's catalogue."""
    _transformation(catalog)
    _advanced(catalog)
    _lists(catalog)
    _list_calculation(catalog)
    _statistics(catalog)
    _matrices(catalog)
    _vectors(catalog)
    _equations(catalog)
    _distributions(catalog)


# ---- Transformation, Calculation and Complex (AU1 to AU5, AU15) ---------------------------------


def _transformation(catalog: Catalog) -> None:
    def each(function: Callable[[Raw], Raw]) -> Callable[[Host, list[Value]], Value]:
        return lambda _host, args: map_value(lambda v: Expr(function(raw_of(v))), args[0])

    def fraction(raw: Raw) -> tuple[Raw, Raw]:
        if cas.relation_sides(raw) is not None:  # an equation is not a fraction
            raise TIError(DATA_TYPE)
        return cas.numerator_denominator(raw)

    eager("rFactor", 1, into=catalog)(
        each(lambda raw: cas.on_each_side(cas.factor_over_reals, raw))
    )
    eager("numerator", 1, into=catalog)(each(lambda raw: fraction(raw)[0]))
    # not factored: `denominator(x/(2x+4))` is `2·x+4` (AU4)
    eager("denominator", 1, into=catalog)(each(lambda raw: cas.expand(fraction(raw)[1])))
    # The device leaves `2·(1/2+√3·ⅈ/2)`; ours is multiplied out, `1+√3·ⅈ`
    eager("compToRect", 1, into=catalog)(each(cas.rectangular))

    @eager("factorOut", 2, into=catalog)
    def factor_out(_host: Host, args: list[Value]) -> Value:
        divisor = raw_of(args[1])
        if divisor == 0:
            raise TIError(DOMAIN)
        return map_value(
            lambda v: Expr(cas.on_each_side(lambda raw: cas.factored_out(raw, divisor), raw_of(v))),
            args[0],
        )

    @eager("collect", 1, 2, into=catalog)
    def collect(_host: Host, args: list[Value]) -> Value:
        variable = raw_of(args[1]) if len(args) > 1 else cas.symbol(_X)
        return map_value(
            lambda v: Expr(cas.on_each_side(lambda raw: cas.collected(raw, variable), raw_of(v))),
            args[0],
        )

    @eager("expToTrig", 1, into=catalog)
    def exp_to_trig(host: Host, args: list[Value]) -> Value:
        return map_value(
            lambda v: _real_mode_only(host, cas.exponentials_as_trig(raw_of(v))), args[0]
        )

    @eager("trigToExp", 1, into=catalog)
    def trig_to_exp(host: Host, args: list[Value]) -> Value:
        return map_value(
            lambda v: _real_mode_only(host, cas.trig_as_exponentials(raw_of(v))), args[0]
        )

    @eager("toDMS", 1, into=catalog)
    def to_dms(host: Host, args: list[Value]) -> Value:
        """A number of degrees, whatever the angle unit (AU3)."""
        convert = SHARED.lookup_conversion("DMS")
        assert convert is not None
        unit = host.settings.angle
        given = map_value(lambda v: Expr(angles.convert(raw_of(v), Angle.DEGREE, unit)), args[0])
        return convert(host, given, [])

    @eager("rangeAppoint", 3, into=catalog)
    def range_appoint(_host: Host, args: list[Value]) -> Value:
        """A list's items from one place to another; an expression comes back in a list."""
        if not isinstance(args[0], ListValue):
            return ListValue((args[0],))
        return _part(args)


# ---- Advanced (AU19) ----------------------------------------------------------------------------


def _advanced(catalog: Catalog) -> None:
    def transform(
        name: str, work: Callable[[Raw, Raw, Raw], Raw | None]
    ) -> Callable[[Host, list[Value]], Value]:
        def run(host: Host, args: list[Value]) -> Value:
            found = work(raw_of(args[0]), raw_of(args[1]), raw_of(args[2]))
            return Unevaluated(name, tuple(args)) if found is None else _real_mode_only(host, found)

        return run

    eager("laplace", 3, into=catalog)(transform("laplace", cas.laplace))
    eager("invLaplace", 3, into=catalog)(transform("invLaplace", cas.inverse_laplace))

    @eager("invFourier", 3, 4, into=catalog)
    def inverse_fourier(host: Host, args: list[Value]) -> Value:
        n = _whole(args[3]) if len(args) > 3 else 1  # noqa: PLR2004 (Pure Math, as fourier)
        work = transform("invFourier", lambda f, w, x: cas.inverse_fourier(f, w, x, n))
        return work(host, args)

    @eager("FFT", 1, into=catalog)
    def fft(host: Host, args: list[Value]) -> Value:
        found = cas.discrete_fourier(raw_list(args[0]))
        return ListValue(tuple(_real_mode_only(host, item) for item in found))

    @eager("IFFT", 1, into=catalog)
    def ifft(host: Host, args: list[Value]) -> Value:
        found = cas.discrete_fourier(raw_list(args[0]), inverse=True)
        return ListValue(tuple(_real_mode_only(host, item) for item in found))

    eager("heaviside", 1, into=catalog)(
        lambda _host, args: map_value(lambda v: Expr(cas.heaviside(raw_of(v))), args[0])
    )
    # `delta(-2)` is 0 (AP38)
    eager("delta", 1, into=catalog)(
        lambda _host, args: map_value(lambda v: Expr(cas.dirac_delta(raw_of(v))), args[0])
    )


# ---- List ▸ Create and Calculation (AU8 to AU10) ------------------------------------------------


def _part(args: list[Value]) -> Value:
    items = raw_list(args[0])
    start = _whole(args[1], 1) if len(args) > 1 else 1
    end = _whole(args[2], 1) if len(args) > 2 else len(items)  # noqa: PLR2004
    if not start <= end <= len(items):
        raise TIError(DOMAIN)
    return list_of(items[start - 1 : end])


def _places(args: list[Value]) -> int:
    """How far shift and rotate move a list: to the left if positive, one to the right when not
    given."""
    if len(args) == 1:
        return -1
    places = cas.integer_value(raw_of(args[1]))
    if places is None:
        raise TIError(DATA_TYPE)
    return places


def _lists(catalog: Catalog) -> None:
    eager("subList", 1, 3, into=catalog)(lambda _host, args: _part(args))
    eager("cuml", 1, into=catalog)(lambda host, args: _shared(host, "cumulativeSum", args[0]))
    eager("⊿list", 1, into=catalog)(lambda host, args: _shared(host, "ΔList", args[0]))

    @eager("fill", 2, 3, into=catalog)
    def fill(_host: Host, args: list[Value]) -> Value:
        """`fill(v,n)` a list, `fill(items,counts)` each item so many times, `fill(v,r,c)` a
        matrix."""
        if len(args) == 2 and isinstance(args[0], ListValue):  # noqa: PLR2004
            return list_of(_repeated(args))
        sizes = [_whole(size, 1) for size in args[1:]]
        if sizes[0] * sizes[-1] > _MOST_ITEMS:
            raise TIError(DOMAIN)
        value = raw_of(args[0])
        if len(sizes) == 1:
            return list_of([value] * sizes[0])
        return matrix_of([[value] * sizes[1] for _ in range(sizes[0])])

    @eager("shift", 1, 2, into=catalog)
    def shift(_host: Host, args: list[Value]) -> Value:
        """The places left empty are Undefined."""
        items, by = raw_list(args[0]), _places(args)
        size = len(items)
        return list_of([items[k + by] if 0 <= k + by < size else cas.undef() for k in range(size)])

    @eager("rotate", 1, 2, into=catalog)
    def rotate(_host: Host, args: list[Value]) -> Value:
        items, by = raw_list(args[0]), _places(args)
        by = by % len(items) if items else 0
        return list_of([*items[by:], *items[:by]])

    @eager("listToMat", 1, None, into=catalog)
    def list_to_matrix(_host: Host, args: list[Value]) -> Value:
        """Each list is a column."""
        columns = [raw_list(arg) for arg in args]
        if len({len(column) for column in columns}) != 1:
            raise TIError(DIMENSION_MISMATCH)
        return matrix_of([list(row) for row in zip(*columns, strict=True)])

    @eager("matToList", 2, into=catalog)
    def matrix_to_list(_host: Host, args: list[Value]) -> Value:
        rows, column = raw_rows(args[0]), _whole(args[1], 1)
        if column > len(rows[0]):
            raise TIError(DOMAIN)
        return list_of([row[column - 1] for row in rows])


def _list_calculation(catalog: Catalog) -> None:
    @eager("prod", 1, 2, into=catalog)
    def product(_host: Host, args: list[Value]) -> Value:
        """With frequencies, `prod({2,3},{2,1})` is 2²·3."""
        items = raw_list(args[0])
        powers = raw_list(args[1]) if len(args) > 1 else [cas.integer(1)] * len(items)
        if len(powers) != len(items):
            raise TIError(DIMENSION_MISMATCH)
        return Expr(cas.multiply_all([i**p for i, p in zip(items, powers, strict=True)]))

    @eager("percent", 1, into=catalog)
    def percent(_host: Host, args: list[Value]) -> Value:
        """Each item as a percentage of the total."""
        items = raw_list(args[0])
        total = cas.add_all(items)
        if total == 0:
            raise TIError(DOMAIN)
        return list_of([100 * item / total for item in items])

    def formula(args: list[Value]) -> tuple[Raw, Raw]:
        """The least polynomial through a list's items at 1, 2, …, or through two lists."""
        first = raw_list(args[0])
        given = len(args) > 1
        ys = raw_list(args[1]) if given else first
        xs = first if given else [cas.integer(k) for k in range(1, len(ys) + 1)]
        if len(xs) != len(ys) or not ys:
            raise TIError(DIMENSION_MISMATCH)
        if len(set(xs)) != len(xs):
            raise TIError(DOMAIN)
        variable = raw_of(args[2]) if len(args) > 2 else cas.symbol(_X)  # noqa: PLR2004
        return cas.sequence_formula(xs, ys, variable), variable

    eager("sequence", 1, 3, into=catalog)(lambda _host, args: Expr(formula(args)[0]))
    eager("sumSeq", 1, 3, into=catalog)(
        lambda _host, args: Expr(cas.summed_from_one(*formula(args)))
    )


# ---- List ▸ Statistics (AU6, AU7) ---------------------------------------------------------------


def _ordered(args: list[Value]) -> list[Raw]:
    items = _repeated(args)
    if not items or any(cas.real_float(item) is None for item in items):
        raise TIError(DATA_TYPE)
    return [items[at] for at in cas.sort_order(items)]


def _between(items: list[Raw], place: Fraction) -> Raw:
    """The value `place` items along an ordered list, between two in proportion."""
    at = int(place)
    rest = place - at
    if not rest:
        return items[at]
    return items[at] + cas.fraction(rest.numerator, rest.denominator) * (items[at + 1] - items[at])


def _statistics(catalog: Catalog) -> None:
    @eager("mode", 1, 2, into=catalog)
    def mode(_host: Host, args: list[Value]) -> Value:
        """Always a list: every value as common as the commonest."""
        items = _ordered(args)
        most = max(items.count(item) for item in items)
        return list_of([v for v in dict.fromkeys(items) if items.count(v) == most])

    def quartile(*, upper: bool) -> Callable[[Host, list[Value]], Value]:
        """The median of a half, without the middle item of an odd number."""

        def run(_host: Host, args: list[Value]) -> Value:
            items = _ordered(args)
            size = len(items) // 2
            half = (items[-size:] if upper else items[:size]) if size else items
            return Expr(_between(half, Fraction(len(half) - 1, 2)))

        return run

    eager("Q₁", 1, 2, into=catalog)(quartile(upper=False))
    eager("Q₃", 1, 2, into=catalog)(quartile(upper=True))

    @eager("percentile", 2, into=catalog)
    def percentile(_host: Host, args: list[Value]) -> Value:
        """`percentile({1,4,9,16,25},40)` is 7: 40% of the way along, between items."""
        items, percent = _ordered(args[:1]), Fraction(str(_number(args[1])))
        if not 0 <= percent <= 100:  # noqa: PLR2004
            raise TIError(DOMAIN)
        return Expr(_between(items, (len(items) - 1) * percent / 100))


# ---- Matrix (AU11, AU12) ------------------------------------------------------------------------


def _store_parts(host: Host, names: tuple[ast.Expr, ...], parts: tuple[Rows, Rows]) -> Value:
    for node, rows in zip(names, parts, strict=True):
        if not isinstance(node, ast.Name):
            raise TIError(VARIABLE_NAME_NEEDED)
        host.scope.define(variable_key(host.settings, node.text), matrix_of(rows))
    return Void()


def _matrices(catalog: Catalog) -> None:
    eager("ident", 1, into=catalog)(lambda host, args: _shared(host, "identity", *args))
    eager("swap", 3, into=catalog)(lambda host, args: _shared(host, "rowSwap", *args))
    eager("rank", 1, into=catalog)(
        lambda _host, args: Expr(cas.integer(cas.matrix_rank(raw_rows(args[0]))))
    )

    @lazy("LU", 3, into=catalog)
    def lower_upper(host: Host, args: tuple[ast.Expr, ...]) -> Value:
        """`LU(m,l,u)` stores L, with ones on its diagonal, and U. A matrix that needs a row
        swap is an error [TBC]."""
        rows = raw_rows(host.expr(args[0]))
        if len(rows) != len(rows[0]):
            raise TIError(DIMENSION_MISMATCH)
        parts = cas.lu_parts(rows)
        if parts is None:
            raise TIError(DOMAIN)
        return _store_parts(host, args[1:], parts)

    @lazy("QR", 3, into=catalog)
    def orthogonal_upper(host: Host, args: tuple[ast.Expr, ...]) -> Value:
        """`QR(m,q,r)` stores Q and R, exact."""
        rows = raw_rows(host.expr(args[0]))
        if cas.matrix_rank(rows) < len(rows[0]):
            raise TIError(DOMAIN)
        return _store_parts(host, args[1:], cas.qr_parts(rows))


# ---- Vector (AU14) ------------------------------------------------------------------------------


def _rectangular_parts(host: Host, node: ast.Expr) -> list[Raw]:
    """A vector's x, y (and z). Typed with an angle it is polar, `[2,∠(π/3)]`; with a third
    part, cylindrical, or spherical when that is an angle too."""
    row = node.rows[0] if isinstance(node, ast.Matrix) and len(node.rows) == 1 else ()
    turned = [isinstance(item, ast.Unary) and item.op == "∠" for item in row]
    if not any(turned):
        return vector_parts(host.expr(node))
    if turned not in ([False, True], [False, True, False], [False, True, True]):
        raise TIError(DATA_TYPE)
    parts = [
        angles.to_radians(raw_of(host.expr(item.operand)), host.settings.angle)
        if isinstance(item, ast.Unary) and item.op == "∠"
        else raw_of(host.expr(item))
        for item in row
    ]
    length, turn = parts[0], parts[1]
    if turned[-1] and len(parts) == 3:  # noqa: PLR2004
        across, height = cas.polar_point(length, parts[2])[::-1]
        return [*cas.polar_point(across, turn), height]
    return [*cas.polar_point(length, turn), *parts[2:]]


def _vectors(catalog: Catalog) -> None:
    def form(
        name: str, sizes: tuple[int, ...], parts: Callable[[list[Raw]], tuple[list[Raw], int]]
    ) -> None:
        """`name(v)` shows a vector's parts another way, `name(v,n)` gives the nth. `parts`
        gives them with how many after the first are angles."""

        def run(host: Host, args: tuple[ast.Expr, ...]) -> Value:
            given = _rectangular_parts(host, args[0])
            if len(given) not in sizes:
                raise TIError(DIMENSION_MISMATCH)
            found, turns = parts(given)
            unit = host.settings.angle
            shown = [
                angles.from_radians(part, unit) if 1 <= at <= turns else part
                for at, part in enumerate(found)
            ]
            if len(args) > 1:
                chosen = _whole(host.expr(args[1]), 1)
                if chosen > len(shown):
                    raise TIError(DOMAIN)
                return Expr(shown[chosen - 1])
            if not turns:
                return matrix_of([shown])
            texts = [
                f"∠({host.text(Expr(part))})" if 1 <= at <= turns else host.text(Expr(part))
                for at, part in enumerate(shown)
            ]
            return Shown(matrix_of([given]), f"[{' '.join(texts)}]")

        lazy(name, 1, 2, into=catalog)(run)

    form("toRect", (2, 3), lambda given: (given, 0))
    form("toPol", (2,), lambda given: (list(cas.cylindrical(*given)), 1))
    form("toCyl", (3,), lambda given: ([*cas.cylindrical(*given[:2]), given[2]], 1))
    form("toSph", (3,), lambda given: (list(cas.spherical(*given)), 2))


# ---- Equation/Inequality and Assistant (AU16, AU17) ---------------------------------------------


def _sides(value: Value) -> tuple[Raw, Raw]:
    sides = cas.relation_sides(value.raw) if isinstance(value, Expr) else None
    if sides is None:
        raise TIError(DATA_TYPE)
    return sides


def _equations(catalog: Catalog) -> None:
    def each(function: Callable[[Raw, Raw, Raw], Raw]) -> Callable[[Host, list[Value]], Value]:
        """A function of a relation and its two sides."""
        return lambda _host, args: map_value(
            lambda v: Expr(function(raw_of(v), *_sides(v))), args[0]
        )

    eager("getLeft", 1, into=catalog)(each(lambda _all, left, _right: left))
    eager("getRight", 1, into=catalog)(each(lambda _all, _left, right: right))
    eager("exchange", 1, into=catalog)(each(lambda whole, _left, _right: cas.exchanged(whole)))
    eager("rewrite", 1, into=catalog)(
        each(
            lambda whole, left, right: cas.with_sides(
                whole, cas.expand(left - right), cas.integer(0)
            )
        )
    )

    @eager("andConnect", 2, into=catalog)
    def and_connect(_host: Host, args: list[Value]) -> Value:
        for arg in args:
            _sides(arg)
        return Expr(cas.conjunction(raw_of(args[0]), raw_of(args[1])))

    @eager("eliminate", 3, into=catalog)
    def eliminate(_host: Host, args: list[Value]) -> Value:
        """`eliminate(x+y=3,y,x-y=1)`: the second equation solved for y and put in the first,
        `2·x-1=3`."""
        left, right = _sides(args[0])
        other_left, other_right = _sides(args[2])
        variable = raw_of(args[1])
        found = cas.linear_solve([other_left - other_right], [variable])
        if not found or found[0].has(variable):
            raise TIError(DOMAIN)
        sides = [cas.expand(cas.substitute(side, variable, found[0])) for side in (left, right)]
        return Expr(cas.with_sides(raw_of(args[0]), *sides))

    # With the Assistant in Alg, an entry is worked out before these see it (AU17)
    eager("arrange", 1, into=catalog)(lambda _host, args: args[0])
    eager("replace", 1, into=catalog)(lambda _host, args: args[0])

    @eager("invert", 1, 3, into=catalog)
    def invert(_host: Host, args: list[Value]) -> Value:
        """x and y (or the two given) change places: `invert(y=2x+1)` is `x=2·y+1`."""
        if len(args) == 2:  # noqa: PLR2004
            raise TIError(VARIABLE_NAME_NEEDED)
        first, second = (raw_of(a) for a in args[1:]) if len(args) > 1 else map(cas.symbol, "xy")
        return map_value(lambda v: Expr(cas.swapped(raw_of(v), first, second)), args[0])


# ---- Distribution (AU20, AU21) ------------------------------------------------------------------


def _draws(args: list[Value]) -> tuple[int, int, int]:
    """n drawn from N of which M are marked, as given at the end of the arguments."""
    drawn, marked, size = (_whole(arg) for arg in args)
    if not (drawn <= size and marked <= size):
        raise TIError(DOMAIN)
    return drawn, marked, size


def _distributions(catalog: Catalog) -> None:
    one = Expr(cas.integer(1))
    eager("chiPDf", 2, into=catalog)(lambda host, args: _shared(host, "χ²Pdf", *args))
    eager("chiCDf", 3, into=catalog)(lambda host, args: _shared(host, "χ²Cdf", *args))
    eager("geoPDf", 2, into=catalog)(lambda host, args: _shared(host, "geomPdf", args[1], args[0]))
    eager("geoCDf", 3, into=catalog)(
        lambda host, args: _shared(host, "geomCdf", args[2], args[0], args[1])
    )

    def upper(target: str) -> Callable[[Host, list[Value]], Value]:
        """t, χ² and F take their probability from the upper tail."""

        def run(host: Host, args: list[Value]) -> Value:
            area = Expr(raw_of(one) - _chance(args[0]))
            return _shared(host, target, area, *args[1:])

        return run

    eager("invTCDf", 2, into=catalog)(upper("invt"))
    eager("invChiCDf", 2, into=catalog)(upper("invχ²"))
    eager("invFCDf", 3, into=catalog)(upper("invF"))
    # the discrete ones from the lower
    eager("invBinomialCDf", 3, into=catalog)(lambda host, args: _shared(host, "invBinom", *args))

    @eager("invGeoCDf", 2, into=catalog)
    def inverse_geometric(_host: Host, args: list[Value]) -> Value:
        """The fewest trials for P(X≤x) at least the probability."""
        area, chance = _number(Expr(_chance(args[0]))), _number(Expr(_chance(args[1])))
        if not (chance > 0 and area < 1):
            raise TIError(DOMAIN)
        return Expr(cas.integer(cas.least_trials(area, chance)))

    @eager("hypergeoPDf", 4, into=catalog)
    def hypergeometric(_host: Host, args: list[Value]) -> Value:
        """`hypergeoPDf(x,n,M,N)`."""
        return Expr(cas.hypergeometric_term(_whole(args[0]), *_draws(args[1:])))

    @eager("hypergeoCDf", 5, into=catalog)
    def hypergeometric_between(_host: Host, args: list[Value]) -> Value:
        """`hypergeoCDf(lower,upper,n,M,N)`."""
        low, high = _whole(args[0]), _whole(args[1])
        draws = _draws(args[2:])
        terms = [cas.hypergeometric_term(k, *draws) for k in range(low, min(high, draws[0]) + 1)]
        return Expr(cas.add_all(terms))

    @eager("invHypergeoCDf", 4, into=catalog)
    def inverse_hypergeometric(_host: Host, args: list[Value]) -> Value:
        area, draws = _number(Expr(_chance(args[0]))), _draws(args[1:])
        total = cas.integer(0)
        for k in range(draws[0] + 1):
            total = total + cas.hypergeometric_term(k, *draws)
            if (cas.real_float(total) or 0.0) >= area - _AREA_TOLERANCE:
                return Expr(cas.integer(k))
        return Expr(cas.integer(draws[0]))


_AREA_TOLERANCE = 1e-12
