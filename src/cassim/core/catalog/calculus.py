"""Calculus: derivatives, integrals, limits, series, extrema, tangents and ODEs."""

import functools
from collections.abc import Callable

from cassim.core import angles, ast, errors
from cassim.core.catalog.registry import Host, lazy
from cassim.core.compat import runge_kutta
from cassim.core.compat import sympy_adapter as cas
from cassim.core.errors import TIError
from cassim.core.settings import CasMode, variable_key
from cassim.core.valueops import map_value, matrix_of, raw_of
from cassim.core.values import Expr, ListValue, Raw, Value

# The order of the highest derivative that deSolve reads (`y''''`).
_MAX_ODE_ORDER = 4
# Argument counts at which an optional argument is present.
_WITH_ORDER = 3  # derivative(expr, x, n)
_INTEGRAL_UNBOUNDED_ARGS = 2
_INTEGRAL_BOUNDED_ARGS = 4
_WITH_DIRECTION = 4  # limit(expr, x, point, direction)
_WITH_POINT = 4  # taylor(expr, x, order, point)
_AVG_RC_WITH_STEP = 3  # avgRC(expr, x, step)


def _name_of(host: Host, node: ast.Expr) -> str:
    if not isinstance(node, ast.Name):
        raise TIError(errors.SYNTAX)
    return variable_key(host.settings, node.text)


def _expression(host: Host, node: ast.Expr, names: list[str]) -> Raw:
    """Evaluate `node` with the variables of the calculation left symbolic, its trig in
    radians: the functions here work in radians, and `_in_unit` writes their results in the
    document's unit (d/dx(sin(x)) is `π·cos(x)/180` in Degree mode)."""
    return raw_of(_value(host, node, names))


def _value(host: Host, node: ast.Expr, names: list[str]) -> Value:
    """Like `_expression`, but a list or matrix stays one, for calculus element by element."""
    symbols: dict[str, Value] = {name: Expr(cas.symbol(name)) for name in names}
    with host.bound(symbols):
        value = host.expr(node)
    return _converted(value, lambda raw: angles.trig_to_radians(raw, host.settings.angle))


def _point_of(host: Host, node: ast.Expr) -> Raw:
    """A bound, a point or a step, its trig in radians as `_expression` has it: `sin(a)` as an
    integral's end comes out as it went in."""
    return angles.trig_to_radians(raw_of(host.expr(node)), host.settings.angle)


def _converted(value: Value, convert: Callable[[Raw], Raw]) -> Value:
    return map_value(
        lambda item: Expr(convert(item.raw)) if isinstance(item, Expr) else item, value
    )


type _Lazy = Callable[[Host, tuple[ast.Expr, ...]], Value]


def _in_unit(function: _Lazy) -> _Lazy:
    """A function whose result has its trig in radians, giving it in the document's unit."""

    @functools.wraps(function)
    def run(host: Host, args: tuple[ast.Expr, ...]) -> Value:
        found = function(host, args)
        return _converted(found, lambda raw: angles.trig_from_radians(raw, host.settings.angle))

    return run


def _count(host: Host, node: ast.Expr) -> int:
    value = cas.integer_value(raw_of(host.expr(node)))
    if value is None or value < 1:
        raise TIError(errors.DOMAIN)
    return value


def _at_current(host: Host, raw: Raw, name: str, current: Value | None) -> Raw:
    """If the variable already had a value, such as a function's argument, put it in."""
    if isinstance(current, Expr):
        value = angles.trig_to_radians(current.raw, host.settings.angle)
        return cas.substitute(raw, cas.symbol(name), value)
    return raw


def _result(raw: Raw | None, call: str, expression: Raw, name: str) -> Value:
    """A finished value, or the call as it was understood if SymPy had no closed form."""
    if raw is None:
        return Expr(cas.undefined_function(call, (expression, cas.symbol(name))))
    return Expr(raw)


@lazy("derivative", 2, 3)
@_in_unit
def derivative(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`derivative(expr, x[, n])`. A value the variable already has is put in afterwards, so that
    `df(x):=derivative(f(x),x)` gives `df(3)=6`, as TI does."""
    name = _name_of(host, args[1])
    order = _count(host, args[2]) if len(args) == _WITH_ORDER else 1
    current = host.lookup(name)

    def differentiate(item: Value) -> Value:
        if cas.derivative_widens_domain(raw_of(item), cas.symbol(name), order):
            host.warn(errors.DOMAIN_WIDER)  # `d/dx((x+1)/(x-1))` (emulator run 7, R7-A1a)
        derived = cas.differentiate(raw_of(item), cas.symbol(name), order)
        result = _at_current(host, derived, name, current)
        if host.settings.cas_mode != CasMode.ON and cas.is_symbolic(result):
            raise TIError(errors.USE_DERIVATIVE_AT_POINT)
        return Expr(result)

    try:
        value = _value(host, args[0], [name])
    except TIError as error:
        given = args[0]
        if error.code != errors.UNDECIDED_TEST or current is not None or len(args) == _WITH_ORDER:
            raise
        if not isinstance(given, ast.Call) or len(given.args) != 1:
            raise
        # a function with an `If` in it: left as typed (emulator run 14, BT3)
        called = cas.undefined_function(given.func, (_expression(host, given.args[0], [name]),))
        return _result(None, "derivative", called, name)
    # A vector-valued function is differentiated element by element (emulator check 6, K7).
    return map_value(differentiate, value)


@lazy("integral", 2, 4)
@lazy("∫", 2, 4)
@_in_unit
def integral(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`integral(expr, x)` or `integral(expr, x, lower, upper)`, element by element for a list
    or matrix."""
    if len(args) not in (_INTEGRAL_UNBOUNDED_ARGS, _INTEGRAL_BOUNDED_ARGS):
        raise TIError(errors.TOO_FEW_ARGUMENTS)
    name = _name_of(host, args[1])
    bounds = [_point_of(host, arg) for arg in args[2:]]
    try:
        value = _value(host, args[0], [name])
    except TIError as error:
        if error.code != errors.UNDECIDED_TEST or not bounds:
            raise
        # a function with an `If` in it: a decimal (emulator run 14, BT3)
        pieces = host.each_way(lambda: _expression(host, args[0], [name]), name)
        return Expr(cas.pieces_integrated(pieces, cas.symbol(name), bounds[0], bounds[1]))
    lower, upper = bounds if bounds else (None, None)

    def integrate(item: Value) -> Value:
        expression = raw_of(item)
        result = cas.integrate(expression, cas.symbol(name), lower, upper)
        if result is None and bounds:
            # Echoed with its bounds: `∫` without them would be a different calculation.
            call = (expression, cas.symbol(name), *bounds)
            return Expr(cas.undefined_function("integral", call))
        return _result(result, "integral", expression, name)

    return map_value(integrate, value)


def _series(host: Host, args: tuple[ast.Expr, ...], call: str, *, product: bool) -> Value:
    name = _name_of(host, args[1])
    expression = _expression(host, args[0], [name])
    lower, upper = (_point_of(host, arg) for arg in args[2:])
    result = cas.series_total(expression, cas.symbol(name), lower, upper, product=product)
    return _result(result, call, expression, name)


@lazy("sumSeq", 4)
@lazy("Σ", 4)
@lazy("∑", 4)
@_in_unit
def sum_seq(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`sumSeq(expr, k, low, high)`: the template `Σ(expr, k, low, high)`; `high` may be `∞`."""
    return _series(host, args, "sumSeq", product=False)


@lazy("prodSeq", 4)
@lazy("Π", 4)
@lazy("∏", 4)
@_in_unit
def prod_seq(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`prodSeq(expr, k, low, high)`: the template `Π(expr, k, low, high)`."""
    return _series(host, args, "prodSeq", product=True)


@lazy("limit", 3, 4, cas=True)
@lazy("lim", 3, 4, cas=True)
@_in_unit
def limit(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`limit(expr, x, point[, direction])`: direction 1 is from the right, -1 from the left."""
    name = _name_of(host, args[1])
    expression = _expression(host, args[0], [name])
    point = _point_of(host, args[2])
    direction = None
    if len(args) == _WITH_DIRECTION:
        direction = cas.integer_value(raw_of(host.expr(args[3])))
        if direction not in (-1, 0, 1):
            raise TIError(errors.DOMAIN)
        direction = direction or None
    result = cas.limit(expression, cas.symbol(name), point, direction)
    return _result(result, "limit", expression, name)


@lazy("taylor", 3, 4, cas=True)
@_in_unit
def taylor(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`taylor(expr, x, order[, point])`."""
    name = _name_of(host, args[1])
    expression = _expression(host, args[0], [name])
    order = cas.integer_value(raw_of(host.expr(args[2])))
    if order is None or order < 0:
        raise TIError(errors.DOMAIN)
    point = _point_of(host, args[3]) if len(args) == _WITH_POINT else cas.integer(0)
    return Expr(cas.taylor(expression, cas.symbol(name), order, point))


def _limits(host: Host) -> list[Raw]:
    """The conditions after `|`, their trig in radians."""
    return [angles.trig_to_radians(raw, host.settings.angle) for raw in host.constraints]


def _extremum(host: Host, args: tuple[ast.Expr, ...], *, maximum: bool) -> Value:
    name = _name_of(host, args[1])
    expression = _expression(host, args[0], [name])
    found = cas.extremum(expression, cas.symbol(name), _limits(host), maximum=maximum)
    if found is not None and cas.underflows_at_infinity(expression, cas.symbol(name), found):
        host.warn(errors.UNDERFLOW)  # `fMin(ⅇ^(-x),x)` (emulator run 9, R9-A4)
    return _result(found, "fMax" if maximum else "fMin", expression, name)


def _numeric_extremum(host: Host, args: tuple[ast.Expr, ...], *, maximum: bool) -> Value:
    """`nfMax(expr, x[, low[, high]])`: a decimal x where expr is greatest, in [low, high] when
    bounds are given; the call as typed if there is none (Catalog run 9, part F)."""
    name = _name_of(host, args[1])
    expression = _expression(host, args[0], [name])
    bounds = [_point_of(host, arg) for arg in args[2:]]
    if cas.has_other_variables(expression, cas.symbol(name)):
        # a variable with no value besides x: no single decimal answer (emulator run 11, U3)
        raise TIError(errors.ARGUMENT)
    found = cas.numeric_extremum(
        expression, cas.symbol(name), _limits(host), bounds, maximum=maximum
    )
    if found is not None and cas.approaches_a_limit(expression, cas.symbol(name), found):
        host.warn(errors.NOT_REACHED)  # `nfMax(-ⅇ^(-x),x)` (emulator run 11, Q6)
    return _result(found, "nfMax" if maximum else "nfMin", expression, name)


@lazy("nfMax", 2, 4)
@_in_unit
def nf_max(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    return _numeric_extremum(host, args, maximum=True)


@lazy("nfMin", 2, 4)
@_in_unit
def nf_min(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    return _numeric_extremum(host, args, maximum=False)


@lazy("fMax", 2, cas=True)
@_in_unit
def f_max(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    return _extremum(host, args, maximum=True)


@lazy("fMin", 2, cas=True)
@_in_unit
def f_min(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    return _extremum(host, args, maximum=False)


def _line(host: Host, args: tuple[ast.Expr, ...], *, tangent: bool) -> Value:
    name = _name_of(host, args[1])
    expression = _expression(host, args[0], [name])
    point = _point_of(host, args[2])
    build = cas.tangent_line if tangent else cas.normal_line
    return Expr(build(expression, cas.symbol(name), point))


@lazy("tangentLine", 3, cas=True)
@_in_unit
def tangent_line(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    return _line(host, args, tangent=True)


@lazy("normalLine", 3, cas=True)
@_in_unit
def normal_line(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    return _line(host, args, tangent=False)


@lazy("impDif", 3, cas=True)
@_in_unit
def implicit_derivative(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`impDif(equation, x, y)`: dy/dx."""
    x, y = _name_of(host, args[1]), _name_of(host, args[2])
    equation = _expression(host, args[0], [x, y])
    return Expr(cas.implicit_derivative(equation, cas.symbol(x), cas.symbol(y)))


def _point(host: Host, node: ast.Expr) -> tuple[str, Raw | None]:
    """A variable with an optional value after it, as in `x=3`."""
    if isinstance(node, ast.Compare) and len(node.rest) == 1 and node.rest[0][0] == "=":
        return _name_of(host, node.first), _point_of(host, node.rest[0][1])
    return _name_of(host, node), None


@lazy("nDerivative", 2, 3)
@_in_unit
def n_derivative(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`nDerivative(expr, x=value[, order])`, as a decimal."""
    name, point = _point(host, args[1])
    if point is None:
        raise TIError(errors.SYNTAX)
    order = _count(host, args[2]) if len(args) == _WITH_ORDER else 1
    expression = _expression(host, args[0], [name])
    symbol = cas.symbol(name)
    slope = cas.substitute(cas.differentiate(expression, symbol, order), symbol, point)
    return Expr(cas.approximate(slope))


# The step avgRC uses when none is given.
_DEFAULT_STEP = 0.001


@lazy("avgRC", 2, 3)
@_in_unit
def avg_rc(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`avgRC(expr, x[=value][, step])`: the average rate of change from x to x+step."""
    name, point = _point(host, args[1])
    if point is None:
        now = raw_of(host.lookup(name) or Expr(cas.symbol(name)))
        point = angles.trig_to_radians(now, host.settings.angle)
    step = (
        _point_of(host, args[2])
        if len(args) == _AVG_RC_WITH_STEP
        else cas.decimal("0.001", exact=True)
    )
    expression = _expression(host, args[0], [name])
    symbol = cas.symbol(name)
    here = cas.substitute(expression, symbol, point)
    there = cas.substitute(expression, symbol, point + step)
    return Expr((there - here) / step)


@lazy("nInt", 4)
@_in_unit
def n_int(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`nInt(expr, x, lower, upper)`, as a decimal."""
    name = _name_of(host, args[1])
    expression = _expression(host, args[0], [name])
    lower, upper = (_point_of(host, arg) for arg in args[2:])
    return Expr(cas.numerical_integral(expression, cas.symbol(name), lower, upper))


@lazy("nSolve", 2, 3)
@_in_unit
def n_solve(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`nSolve(equation, x[=guess])`: one real root near the guess, as a decimal."""
    name, guess = _point(host, args[1])
    equation = _expression(host, args[0], [name])
    root = cas.numerical_root(equation, cas.symbol(name), guess)
    if root is None:
        raise TIError(errors.NO_SOLUTION)
    return Expr(root)


@lazy("deSolve", 3, cas=True)
@_in_unit
def de_solve(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`deSolve(ode, x, y)`, with `y'=...` and optionally `and y(a)=b`."""
    x, y = _name_of(host, args[1]), _name_of(host, args[2])
    symbol = cas.symbol(x)
    bindings: dict[str, Value] = {x: Expr(symbol), y: Expr(cas.function_of(y, symbol))}
    for order in range(1, _MAX_ODE_ORDER + 1):
        derivative_of_y = cas.derivative_of_function(y, symbol, order)
        bindings[y + "'" * order] = Expr(derivative_of_y)
    with host.bound(bindings):
        conditions = raw_of(host.expr(args[0]))
    conditions = angles.trig_to_radians(conditions, host.settings.angle)
    solution = cas.solve_ode(conditions, symbol, y)
    if solution is None:
        raise TIError(errors.NO_SOLUTION)
    return Expr(solution)


@lazy("domain", 2, cas=True)
@_in_unit
def domain(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`domain(expr, x)`: where `expr` is defined in the reals, as a condition on `x` (`-∞<x<∞`,
    `-∞<x<-1`, `x≠0`). Echoed if it cannot be found."""
    name = _name_of(host, args[1])
    expression = _expression(host, args[0], [name])
    found = cas.domain_of(expression, cas.symbol(name))
    if found is None:
        return _result(None, "domain", expression, name)
    return Expr(found)


_EULER_WITH_SUBSTEPS = 7


@lazy("euler", 6, 7)
def euler(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`euler(expr, t, y, {t0, tMax}, y0, step[, substeps])`: Euler's method for y'=expr, as a
    matrix of the t values over the y values, in decimals (emulator check 6, K7)."""
    t, y = _name_of(host, args[1]), _name_of(host, args[2])
    expression = _expression(host, args[0], [t, y])
    span = host.expr(args[3])
    if not isinstance(span, ListValue) or len(span.items) != 2:  # noqa: PLR2004
        raise TIError(errors.DIMENSION)
    start, end = (raw_of(item) for item in span.items)
    initial, step = raw_of(host.expr(args[4])), raw_of(host.expr(args[5]))
    substeps = _count(host, args[6]) if len(args) == _EULER_WITH_SUBSTEPS else 1
    if cas.real_float(step) is None or cas.real_float(step) == 0:
        raise TIError(errors.DOMAIN)
    t_symbol, y_symbol = cas.symbol(t), cas.symbol(y)

    def slope(t_value: Raw, y_value: Raw) -> Raw:
        at_t = cas.substitute(expression, t_symbol, t_value)
        return cas.approximate(cas.substitute(at_t, y_symbol, y_value))

    rows = cas.euler_table(slope, (start, end), initial, step, substeps)
    return matrix_of(rows)


@lazy("arcLen", 4)
def arc_length(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`arcLen(Expr,Var,Start,End)`: the integral of √(1+(dy/dx)²) from Start to End; a list
    of expressions gives a list of lengths. A length with π or an inverse trig function in it
    is a decimal, even in Auto mode: `arcLen(√(1-x^2),x,0,1/2)` is 0.52359878, not π/6, while
    √x and x² from 0 to 1 are exact (emulator runs 12 and 13, AN5 and AP5; that π is the
    reason is CASSim's reading of four curves)."""
    expression, variable, low, high = args
    if isinstance(expression, ast.ListLit):
        return ListValue(
            tuple(arc_length(host, (item, variable, low, high)) for item in expression.items)
        )
    slope = ast.Call("derivative", (expression, variable))
    square = ast.Binary("^", slope, ast.Number("2"))
    length = ast.Call("√", (ast.Binary("+", ast.Number("1"), square),))
    integral = ast.Call("∫", (length, variable, low, high))
    exact = host.expr(integral)
    circular = isinstance(exact, Expr) and cas.has_circular_measure(exact.raw)
    return host.expr(ast.Call("approx", (integral,))) if circular else exact


# ---- series, central differences and Runge-Kutta ----------------------------------------------


@lazy("series", 3, 4, cas=True)
@_in_unit
def series(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`series(expr, x, order[, point])`: the power series up to that degree, with negative and
    fractional powers where it needs them; the call as typed if there is none."""
    name = _name_of(host, args[1])
    order = raw_of(host.expr(args[2]))
    if not cas.is_rational(order):
        raise TIError(errors.DOMAIN)
    point = _point_of(host, args[3]) if len(args) == _WITH_POINT else cas.integer(0)

    def expand(item: Value) -> Value:
        expression = raw_of(item)
        found = cas.generalized_series(expression, cas.symbol(name), order, point)
        if found is None:
            about = (point,) if len(args) == _WITH_POINT else ()
            typed = (expression, cas.symbol(name), order, *about)
            return Expr(cas.undefined_function("series", typed))
        return Expr(found)

    return map_value(expand, _value(host, args[0], [name]))


_WITH_TERM_POINT = 3


@lazy("dominantTerm", 2, 3, cas=True)
@_in_unit
def dominant_term(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`dominantTerm(expr, x[, point])`: the first term of the power series about the point, the
    highest power at ∞. With the domain warning at ∞, as on the device (calculator run 9)."""
    name = _name_of(host, args[1])
    point = _point_of(host, args[2]) if len(args) == _WITH_TERM_POINT else cas.integer(0)

    def first(item: Value) -> Value:
        expression = raw_of(item)
        found = cas.dominant_term(expression, cas.symbol(name), point)
        if found is None:
            about = (point,) if len(args) == _WITH_TERM_POINT else ()
            typed = (expression, cas.symbol(name), *about)
            return Expr(cas.undefined_function("dominantTerm", typed))
        if cas.is_infinite(point):
            host.warn(errors.DOMAIN_WIDER)
        return Expr(found)

    return map_value(first, _value(host, args[0], [name]))


_CENTRAL_WITH_STEP = 3


@lazy("centralDiff", 2, 3)
@_in_unit
def central_difference(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`centralDiff(expr, x[=value][, step])`: (f(x+h)-f(x-h))/(2h), h being 0.001 unless given;
    a list of steps gives a list."""
    name, point = _point(host, args[1])
    if point is None:
        now = raw_of(host.lookup(name) or Expr(cas.symbol(name)))
        point = angles.trig_to_radians(now, host.settings.angle)
    symbol = cas.symbol(name)
    steps: Value = Expr(cas.from_float(_DEFAULT_STEP))
    if len(args) == _CENTRAL_WITH_STEP:
        steps = _converted(
            host.expr(args[2]), lambda raw: angles.trig_to_radians(raw, host.settings.angle)
        )
    body = _value(host, args[0], [name])

    def difference(item: Value, step: Raw) -> Value:
        expression = raw_of(item)
        ahead = cas.substitute(expression, symbol, point + step)
        behind = cas.substitute(expression, symbol, point - step)
        return Expr(cas.central_quotient(ahead, behind, step))

    if isinstance(steps, ListValue):
        return ListValue(tuple(difference(body, raw_of(step)) for step in steps.items))
    return map_value(lambda item: difference(item, raw_of(steps)), body)


_RK_WITH_TOLERANCE = 7
_MOST_POINTS = 10_000


@lazy("rk23", 6, 7)
def rk23(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`rk23(expr, t, y, {t0, tMax}, y0, step[, tolerance])`: the Runge-Kutta method for
    y'=expr, as a matrix of the t values over the y values. For a system, lists of expressions,
    names and starting values give a row for each."""
    t = _name_of(host, args[1])
    system = isinstance(args[2], ast.ListLit)
    names = (
        [_name_of(host, node) for node in args[2].items]
        if isinstance(args[2], ast.ListLit)
        else [_name_of(host, args[2])]
    )
    slopes = _value(host, args[0], [t, *names])
    parts = slopes.items if system and isinstance(slopes, ListValue) else (slopes,)
    starts = host.expr(args[4])
    first = starts.items if system and isinstance(starts, ListValue) else (starts,)
    if not len(parts) == len(names) == len(first):
        raise TIError(errors.DIMENSION_MISMATCH)
    span = host.expr(args[3])
    if not isinstance(span, ListValue) or len(span.items) != 2:  # noqa: PLR2004
        raise TIError(errors.DIMENSION)
    low, high = (_decimal_of(item) for item in span.items)
    step = _decimal_of(host.expr(args[5]))
    tolerance = _decimal_of(host.expr(args[6])) if len(args) == _RK_WITH_TOLERANCE else 0.001
    if step == 0 or tolerance <= 0 or (high - low) * step < 0 or (high - low) / step > _MOST_POINTS:
        raise TIError(errors.DOMAIN)
    symbols = [cas.symbol(name) for name in (t, *names)]
    expressions = [raw_of(part) for part in parts]

    def slope(time: float, values: list[float]) -> list[float]:
        return cas.numbers_at(expressions, symbols, [time, *values])

    try:
        rows = runge_kutta.table(
            slope, (low, high), [_decimal_of(value) for value in first], step, tolerance
        )
    except ValueError, OverflowError, ZeroDivisionError:
        raise TIError(errors.DOMAIN) from None
    return matrix_of([[cas.from_float(number) for number in row] for row in rows])


def _decimal_of(value: Value) -> float:
    number = cas.real_float(raw_of(value))
    if number is None:
        raise TIError(errors.DATA_TYPE)
    return number
