"""Elementary functions: roots, exponentials, logarithms, trigonometry, rounding and counting."""

from collections.abc import Callable

from cassim.core import angles, errors
from cassim.core.catalog import matrix_functions
from cassim.core.catalog.registry import Host, eager
from cassim.core.compat import sympy_adapter as cas
from cassim.core.errors import TIError
from cassim.core.settings import Angle
from cassim.core.valueops import as_expr, map_value, raw_of
from cassim.core.values import Bool, Expr, ListValue, MatrixValue, Raw, Shown, Value

_FORWARD_TRIG = frozenset({"sin", "cos", "tan", "sec", "csc", "cot"})
_INVERSE_TRIG = frozenset({"arcsin", "arccos", "arctan", "arcsec", "arccsc", "arccot"})
_HYPERBOLIC = frozenset({"sinh", "cosh", "tanh", "sech", "csch", "coth"})
_INVERSE_HYPERBOLIC = frozenset({"arcsinh", "arccosh", "arctanh", "arcsech", "arccsch", "arccoth"})


def _compute(name: str, raw: Raw, angle: Angle) -> Raw:
    function = cas.FUNCTIONS[name]
    if name in _FORWARD_TRIG:
        # A symbolic argument stays as typed, so sin(x) in Degree mode prints as sin(x).
        is_number = cas.number_value(raw) is not None
        return function(angles.to_radians(raw, angle) if is_number else raw)
    if name in _INVERSE_TRIG:
        result = function(raw)
        return result if cas.is_symbolic(result) else angles.from_radians(result, angle)
    if name in _HYPERBOLIC:
        return cas.hyperbolic(name, raw)
    if name in _INVERSE_HYPERBOLIC:
        return cas.inverse_hyperbolic(name, raw)
    return function(raw)


def _kept_as_typed(name: str, raw: Raw, result: Raw, angle: Angle) -> bool:
    """Is this a trig function of a plain number that stays unevaluated, such as `sin(1)` in
    Degree mode (where SymPy holds `sin(π/180)`)? TI shows it as it was typed."""
    return (
        name in _FORWARD_TRIG
        and angle is not Angle.RADIAN
        and cas.number_value(raw) is not None
        and result.is_Function
    )


def _note_non_real(host: Host, raw: Raw, result: Raw) -> None:
    """In Real mode a real number that gives a complex result (√-1, ln(-1), sin⁻¹(2)) is an error
    unless the final value is real, as in √(-1)·√(-1) (device: -1 with a warning triangle)."""
    if _is_new_non_real(host, raw, result):
        host.note_non_real()


def _is_new_non_real(host: Host, raw: Raw, result: Raw) -> bool:
    real = host.settings.domain == "real" and raw.is_real is True
    return real and cas.is_non_real_number(result)


def _unary(name: str) -> Callable[[Host, list[Value]], Value]:
    def run(host: Host, args: list[Value]) -> Value:
        settings = host.settings
        given = args[0]
        if (
            isinstance(given, MatrixValue)
            and name in matrix_functions.NAMES
            and host.syntax.functions_of_matrices
        ):
            return matrix_functions.of_matrix(host, name, given)

        def of_side(side: Raw) -> Raw:
            result = _compute(name, side, settings.angle)
            if _is_new_non_real(host, side, result):
                raise TIError(errors.NON_REAL)
            return result

        def one(value: Value) -> Value:
            raw = raw_of(value)
            if cas.is_equation(raw):  # `√(x=4)` is `√(x)=2`, on both (check 6, CO3)
                return Expr(cas.on_each_side(of_side, raw))
            if cas.relation_sides(raw) is not None:  # it need not follow of an inequality
                raise TIError(errors.DATA_TYPE)
            result = _compute(name, raw, settings.angle)
            _note_non_real(host, raw, result)
            if _kept_as_typed(name, raw, result, settings.angle):
                return Shown(Expr(result), f"{name}({host.text(Expr(raw))})")
            return Expr(result)

        return map_value(one, given)

    return run


for _name in cas.FUNCTIONS:
    eager(_name, 1)(_unary(_name))


@eager("approx", 1)
def approx(host: Host, args: list[Value]) -> Value:
    return map_value(lambda value: Expr(cas.approximate(raw_of(value))), args[0])


@eager("exact", 1, cas=True)
def exact(host: Host, args: list[Value]) -> Value:
    return map_value(lambda value: Expr(cas.exact(raw_of(value))), args[0])


@eager("isPrime", 1)
def is_prime(host: Host, args: list[Value]) -> Value:
    """true or false for a whole number; a Domain error for anything else."""
    answer = cas.is_prime(raw_of(args[0]))
    if answer is None:
        raise TIError(errors.DOMAIN)
    return Bool(answer)


@eager("log", 1, 2)
def log(host: Host, args: list[Value]) -> Value:
    if isinstance(args[0], MatrixValue) and host.syntax.functions_of_matrices:
        return matrix_functions.logarithm(host, args[0], args[1] if len(args) > 1 else None)
    base = raw_of(args[1]) if len(args) > 1 else None

    def one(value: Value) -> Value:
        raw = raw_of(value)
        result = cas.log(raw, base)
        _note_non_real(host, raw, result)
        return Expr(result)

    return map_value(one, args[0])


@eager("iPart", 1)
def integer_part(host: Host, args: list[Value]) -> Value:
    return map_value(lambda value: Expr(cas.integer_part(raw_of(value))), args[0])


@eager("fPart", 1)
def fractional_part(host: Host, args: list[Value]) -> Value:
    return map_value(lambda value: Expr(cas.fractional_part(raw_of(value))), args[0])


@eager("round", 1, 2)
def round_value(host: Host, args: list[Value]) -> Value:
    # With no digits, round to 12 places: `round(2.5)` is 2.5 on the handheld (check 6, D4).
    places = 12
    if len(args) > 1:
        wanted = cas.integer_value(raw_of(args[1]))
        if wanted is None:
            raise TIError(errors.DOMAIN)
        places = wanted

    def one(value: Value) -> Value:
        raw = raw_of(value)
        if cas.number_value(raw) is None:
            raise TIError(errors.DATA_TYPE)
        return Expr(cas.round_to(raw, places))

    return map_value(one, args[0])


def _pair(function: Callable[[Raw, Raw], Raw]) -> Callable[[Host, list[Value]], Value]:
    def run(host: Host, args: list[Value]) -> Value:
        left, right = as_expr(args[0]), as_expr(args[1])
        return Expr(function(left.raw, right.raw))

    return run


eager("remain", 2)(_pair(cas.remainder))


@eager("root", 2)
def root(host: Host, args: list[Value]) -> Value:
    """The nth-root template, `root(radicand, index)`. In Real mode an even root of a negative
    number is an error, as on the device (²√-4 gives "Non-real result")."""
    radicand = as_expr(args[0]).raw
    result = cas.nth_root(radicand, as_expr(args[1]).raw)
    _note_non_real(host, radicand, result)
    return Expr(result)


eager("nPr", 2)(_pair(cas.permutations))
eager("nCr", 2)(_pair(cas.combinations))
eager("gcd", 2)(_pair(cas.gcd))
eager("lcm", 2)(_pair(cas.lcm))
eager("mod", 2)(_pair(cas.modulo))


@eager("intDiv", 2)
def integer_quotient(host: Host, args: list[Value]) -> Value:
    """The whole part of a quotient, towards 0: `intDiv(-7,2)` is -3."""

    def divide(left: Value, right: Value) -> Value:
        top, bottom = raw_of(left), raw_of(right)
        if bottom == 0:
            return Expr(cas.constant("undef"))
        return Expr(cas.integer_part(top / bottom))

    return _pairwise(divide, args[0], args[1])


def _pairwise(function: Callable[[Value, Value], Value], left: Value, right: Value) -> Value:
    """A function of two values, element by element over two lists or two matrices of one size,
    or over one of them with a single value."""
    if isinstance(left, ListValue) and isinstance(right, ListValue):
        if len(left.items) != len(right.items):
            raise TIError(errors.DIMENSION_MISMATCH)
        pairs = zip(left.items, right.items, strict=True)
        return ListValue(tuple(_pairwise(function, a, b) for a, b in pairs))
    if isinstance(left, MatrixValue) and isinstance(right, MatrixValue):
        if (len(left.rows), len(left.rows[0])) != (len(right.rows), len(right.rows[0])):
            raise TIError(errors.DIMENSION_MISMATCH)
        rows = zip(left.rows, right.rows, strict=True)
        return MatrixValue(
            tuple(
                tuple(as_expr(function(a, b)) for a, b in zip(*pair, strict=True)) for pair in rows
            )
        )
    if isinstance(left, ListValue | MatrixValue):
        return map_value(lambda item: _pairwise(function, item, right), left)
    if isinstance(right, ListValue | MatrixValue):
        return map_value(lambda item: _pairwise(function, left, item), right)
    return function(left, right)


@eager("approxRational", 1, 2)
def approximate_rational(host: Host, args: list[Value]) -> Value:
    """`approxRational(value[, tolerance])`: a fraction within the tolerance (5ᴇ-14)."""
    tolerance = cas.real_float(raw_of(args[1])) if len(args) > 1 else cas.APPROX_FRACTION_TOLERANCE
    if tolerance is None or tolerance <= 0:
        raise TIError(errors.DOMAIN)
    return map_value(lambda item: Expr(cas.nearby_fraction(raw_of(item), tolerance)), args[0])


# ---- polar and rectangular coordinates ---------------------------------------------------------


def _polar(host: Host, args: list[Value], part: int) -> Value:
    def one(length: Value, turn: Value) -> Value:
        angle = raw_of(turn)
        if cas.number_value(angle) is not None:
            angle = angles.to_radians(angle, host.settings.angle)
        return Expr(cas.polar_point(raw_of(length), angle)[part])

    return _pairwise(one, args[0], args[1])


@eager("P▶Rx", 2)
def polar_to_x(host: Host, args: list[Value]) -> Value:
    """`P▶Rx(r,θ)`: the x-coordinate."""
    return _polar(host, args, 0)


@eager("P▶Ry", 2)
def polar_to_y(host: Host, args: list[Value]) -> Value:
    """`P▶Ry(r,θ)`: the y-coordinate."""
    return _polar(host, args, 1)


@eager("R▶Pr", 2)
def rectangular_to_length(host: Host, args: list[Value]) -> Value:
    """`R▶Pr(x,y)`: the length r."""
    return _pairwise(lambda x, y: Expr(cas.cylindrical(raw_of(x), raw_of(y))[0]), args[0], args[1])


@eager("R▶Pθ", 2)
@eager("R▶Ptheta", 2)
def rectangular_to_angle(host: Host, args: list[Value]) -> Value:
    """`R▶Pθ(x,y)`: the angle θ in the document's unit; with a variable, the device's form
    `90·sign(y)-tan⁻¹(x/y)`."""

    def one(x: Value, y: Value) -> Value:
        across, up = raw_of(x), raw_of(y)
        if cas.is_symbolic(across) or cas.is_symbolic(up):
            quarter = angles.from_radians(cas.pi / 2, host.settings.angle)
            return Expr(cas.polar_angle(across, up, quarter))
        return Expr(angles.from_radians(cas.polar_angle(across, up), host.settings.angle))

    return _pairwise(one, args[0], args[1])
