"""Conversions (`x▶Base16`, `x▶Polar`, ...), `string`, `expr`, `list▶mat` and `mat▶list`."""

import re
from collections.abc import Callable, Sequence
from dataclasses import replace

from cassim.core import angles, ast, errors, units
from cassim.core.catalog.registry import Host, conversion, eager, lazy
from cassim.core.compat import sympy_adapter as cas
from cassim.core.errors import TIError
from cassim.core.parser import parse
from cassim.core.settings import Angle, Base, Calc, Settings, UnitSystem, VectorFormat
from cassim.core.valueops import (
    list_of,
    map_value,
    matrix_of,
    raw_list,
    raw_of,
    raw_rows,
    vector_parts,
)
from cassim.core.values import Expr, ListValue, MatrixValue, Raw, Shown, Str, Value

_WORD_BITS = 64
_ATOM = re.compile(r"-?[\w.ⅇⅈπ∞]+")
_SEXAGESIMAL = 60
_SECONDS_PRECISION = 6
_SPACE_VECTOR_PARTS = 3


def _show(host: Host, raw: Raw) -> str:
    return host.text(Expr(cas.finish(raw, host.settings)))


def _with_unit(text: str, unit: str) -> str:
    """`30°` for a plain number, `(18000/π)ᵍ` for anything that needs brackets."""
    return text + unit if _ATOM.fullmatch(text) else f"({text}){unit}"


# ---- number bases ----------------------------------------------------------------------------


def _integer(value: Value) -> int:
    number = cas.integer_value(raw_of(value))
    if number is None:
        raise TIError(errors.DOMAIN)
    return number


_BASES = {Base.HEX: ("0h", "X"), Base.BINARY: ("0b", "b")}


def _based(host: Host, value: Value, base: Base, *, strict: bool) -> Value:
    """A whole number of up to 64 bits (`cas.signed_word`) in hexadecimal or binary, a negative
    one as its two's complement; and each one in a list or matrix. Anything else is an error
    when `strict` (▶Base16), and is otherwise left as it is (the Base setting)."""
    if isinstance(value, ListValue):
        return ListValue(tuple(_based(host, item, base, strict=strict) for item in value.items))
    if isinstance(value, MatrixValue):
        rows = [[_based(host, cell, base, strict=strict) for cell in row] for row in value.rows]
        text = ";".join(",".join(host.text(cell) for cell in row) for row in rows)
        return Shown(value, f"[{text}]")
    if not strict and (not isinstance(value, Expr) or cas.integer_value(value.raw) is None):
        return value
    number = cas.signed_word(_integer(value))
    prefix, letter = _BASES[base]
    written = prefix + format(number % (1 << _WORD_BITS), letter)
    return Shown(Expr(cas.integer(number)), written)


@conversion("Base16")
def to_hexadecimal(host: Host, value: Value, args: list[Value]) -> Value:
    return _based(host, value, Base.HEX, strict=True)


@conversion("Base2")
def to_binary(host: Host, value: Value, args: list[Value]) -> Value:
    return _based(host, value, Base.BINARY, strict=True)


@conversion("Base10")
def to_decimal_base(host: Host, value: Value, args: list[Value]) -> Value:
    return map_value(lambda item: Expr(cas.integer(_integer(item))), value)


def _in_base(host: Host, value: Value) -> Value:
    """A result as the document's Base shows it. Only the display changes; fractions, decimals
    and expressions keep their decimal numbers (a guess: `simulator-todo.md`, BP)."""
    base = host.settings.base
    return value if base is Base.DECIMAL else _based(host, value, base, strict=False)


# ---- decimals and fractions ------------------------------------------------------------------


@conversion("Decimal")
def to_decimal(host: Host, value: Value, args: list[Value]) -> Value:
    return map_value(lambda v: Expr(cas.approximate(raw_of(v))), value)


@conversion("approxFraction")
def approx_fraction(host: Host, value: Value, args: list[Value]) -> Value:
    tolerance = cas.real_float(raw_of(args[0])) if args else cas.APPROX_FRACTION_TOLERANCE
    if tolerance is None or tolerance <= 0:
        raise TIError(errors.DOMAIN)
    return map_value(lambda v: Expr(cas.nearby_fraction(raw_of(v), tolerance)), value)


# ---- angles ----------------------------------------------------------------------------------


def _angle(host: Host, value: Value, target: Angle, unit_text: str) -> Value:
    settings = host.settings

    def convert(item: Value) -> Value:
        raw = angles.convert(raw_of(item), settings.angle, target)
        return Shown(Expr(raw), _with_unit(_show(host, raw), unit_text))

    return map_value(convert, value)


@conversion("DD")
def to_degrees(host: Host, value: Value, args: list[Value]) -> Value:
    return _angle(host, value, Angle.DEGREE, "°")


@conversion("Rad")
def to_radians(host: Host, value: Value, args: list[Value]) -> Value:
    return _angle(host, value, Angle.RADIAN, "ʳ")


@conversion("Grad")
def to_gradians(host: Host, value: Value, args: list[Value]) -> Value:
    return _angle(host, value, Angle.GRADIAN, "ᵍ")


def _sexagesimal(degrees: float) -> str:
    sign = "-" if degrees < 0 else ""
    total = round(abs(degrees) * 3600, _SECONDS_PRECISION)
    whole, rest = divmod(total, 3600)
    minutes, seconds = divmod(rest, _SEXAGESIMAL)
    # Trailing zero parts are left out: `30▶DMS` is `30°` (emulator check 6, B10).
    tail = f"{int(minutes)}'" if minutes or seconds else ""
    if seconds:
        tail += f'{seconds:g}"'
    return f"{sign}{int(whole)}°{tail}"


@conversion("DMS")
def to_degrees_minutes_seconds(host: Host, value: Value, args: list[Value]) -> Value:
    settings = host.settings

    def convert(item: Value) -> Value:
        degrees = angles.convert(raw_of(item), settings.angle, Angle.DEGREE)
        number = cas.real_float(cas.approximate(degrees))
        if number is None:
            raise TIError(errors.DATA_TYPE)
        return Shown(Expr(degrees), _sexagesimal(number))

    return map_value(convert, value)


# ---- complex numbers and vectors -------------------------------------------------------------


def _exponential_form(host: Host, modulus: Raw, argument: Raw) -> str:
    """`ⅇ^(ⅈ*θ)*r` as the device writes it: the modulus last, and left out when it is 1."""
    angle = host.text(Expr(argument))
    if argument.is_Add:
        angle = f"({angle})"
    sign, angle = ("-", angle[1:]) if angle.startswith("-") else ("", angle)
    text = f"ⅇ^({sign}ⅈ*{angle})"
    if modulus == 1:
        return text
    size = host.text(Expr(modulus))
    return f"{text}*({size})" if modulus.is_Add else f"{text}*{size}"


def _written(host: Host, value: Value, write: Callable[[Callable[[Raw], str]], str]) -> Shown:
    """`value` as `write` has it, given how to write each part; and the same with its parts as
    decimals, which ctrl+Enter shows."""
    decimal = replace(host.settings, calc=Calc.APPROXIMATE)
    return Shown(
        value,
        write(lambda raw: _show(host, raw)),
        decimal=(write(lambda raw: host.text(Expr(cas.finish(raw, decimal)))), ""),
    )


def polar_form(value: Expr, host: Host) -> Value:
    """A complex number written as `r*ⅇ^(ⅈ*θ)`, or `(r∠θ)` when the angle is not in radians,
    with the host's settings."""
    settings = host.settings
    number = cas.number_value(value.raw)
    if number is None or number.imag == 0:
        return value
    modulus, argument = cas.polar_parts(value.raw)
    if settings.angle is Angle.RADIAN:
        # Finish the two parts, but not their product, which would turn back into a+bⅈ.
        texts = [
            _exponential_form(host, cas.finish(modulus, each), cas.finish(argument, each))
            for each in (settings, replace(settings, calc=Calc.APPROXIMATE))
        ]
        return Shown(value, texts[0], decimal=(texts[1], ""))
    turned = angles.from_radians(argument, settings.angle)
    return _written(host, value, lambda show: f"({show(modulus)}∠{_quarter_first(show(turned))})")


def _quarter_first(angle: str) -> str:
    """The quarter turn first, as the device writes it: `90-tan⁻¹(3/4)`, `π/2-tan⁻¹(1/2)`."""
    return re.sub(r"^-([^+]*)\+(\d+|π/2)$", r"\2-\1", angle)


def is_turned(node: ast.Expr) -> bool:
    """Whether a vector's part is typed as an angle, `∠π/6`."""
    return isinstance(node, ast.Unary) and node.op == "∠"


def rectangular_parts(host: Host, parts: Sequence[ast.Expr]) -> list[Raw]:
    """x, y (and z) of a vector typed with angles, in the document's angle unit: polar `[r,∠θ]`,
    cylindrical `[r,∠θ,z]` or spherical `[r,∠θ,∠φ]`, φ from the z axis (Catalog run 9)."""
    turned = [is_turned(part) for part in parts]
    if turned not in ([False, True], [False, True, False], [False, True, True]):
        raise TIError(errors.DATA_TYPE)
    length, turn, *rest = (
        angles.to_radians(raw_of(host.expr(part.operand)), host.settings.angle)
        if isinstance(part, ast.Unary) and part.op == "∠"
        else raw_of(host.expr(part))
        for part in parts
    )
    if turned[-1] and rest:
        height, across = cas.polar_point(length, rest[0])
        return [*cas.polar_point(across, turn), height]
    return [*cas.polar_point(length, turn), *rest]


_PLANE_VECTOR_PARTS = 2


@conversion("Polar")
def to_polar(host: Host, value: Value, args: list[Value]) -> Value:
    """A complex number, or a vector of two parts as `[r ∠θ]`; the vector itself is unchanged."""
    if _is_vector(value):
        parts = vector_parts(value)
        if len(parts) != _PLANE_VECTOR_PARTS:
            raise TIError(errors.DIMENSION_MISMATCH)
        assert isinstance(value, MatrixValue)
        radius, turn = cas.cylindrical(*parts)
        turned = angles.from_radians(turn, host.settings.angle)
        origin = all(part.is_zero for part in parts)
        column = len(value.rows) > 1

        def write(show: Callable[[Raw], str]) -> str:
            direction = "R▶Pθ(0,0)" if origin else _quarter_first(show(turned))
            return f"[{(';' if column else ' ').join((show(radius), '∠' + direction))}]"

        return _written(host, value, write)
    return map_value(lambda v: polar_form(Expr(raw_of(v)), host), value)


@conversion("Rect")
def to_rectangular(host: Host, value: Value, args: list[Value]) -> Value:
    return map_value(lambda v: Expr(cas.rectangular(raw_of(v))), value)


def as_set(host: Host, line: ast.Node, value: Value, *, based: bool) -> Value:
    """The result of `line`, an entry or one expression of a program, as the document's Vector
    format and Unit system and, when `based`, its Base show it."""
    conversion = _last_conversion(line)
    if host.syntax.units:
        value = map_value(lambda item: _in_named_unit(item, host.settings), value)
    if conversion != "rect":
        value = _in_vector_format(host, value)
    return _in_base(host, value) if based and conversion != "base10" else value


def _in_named_unit(value: Value, settings: Settings) -> Value:
    if not isinstance(value, Expr) or not cas.has_units(value.raw):
        return value
    if settings.unit_system is UnitSystem.US:
        return Expr(cas.in_us_units(value.raw, exact=settings.calc == Calc.EXACT))
    return Expr(cas.in_named_unit(value.raw))


def _converted_temperature(host: Host, args: tuple[ast.Expr, ...], *, difference: bool) -> Value:
    """`tmpCnv(100_°C,_°F)` is `212.·_°F` (Catalog run 9, part F)."""
    value, target = args
    end = target.text if isinstance(target, ast.Name) else ""
    quantity = raw_of(host.expr(value))
    # 0_°C is 0 by the time it is worked out: its unit is only in what was typed
    zero = cas.exact_fraction(quantity) == 0
    named = set(ast.names_used(value)) if zero else cas.names_in(quantity)
    start = next((name for name in units.TEMPERATURES if name in named), "")
    if not start or end not in units.TEMPERATURES:
        raise TIError(errors.INVALID_UNITS)
    number = quantity if zero else cas.quotient(quantity, cas.unit_symbol(start))
    number = cas.exact_fraction(number)
    if number is None:
        raise TIError(errors.INVALID_UNITS)
    answer = units.converted_temperature(number, start, end, difference=difference)
    exact = host.settings.calc == Calc.EXACT
    return Expr(cas.quantity(answer, (0,) * len(units.BASE), exact=exact) * cas.unit_symbol(end))


def temperature_shown(host: Host, typed: ast.Expr, value: Value, end: str) -> Value | None:
    """`20_°C▶_°F` shows `68.·_°F` (emulator run 14, BQ4) and keeps the temperature as it was;
    None for a value that is not a number of degrees."""
    if not isinstance(value, Expr):
        return None
    raw = raw_of(value)
    zero = cas.exact_fraction(raw) == 0  # 0_°C is 0 by now: its unit is only in what was typed
    named = set(ast.names_used(typed)) if zero else cas.names_in(raw)
    start = next((name for name in units.TEMPERATURES if name in named), "")
    if not start:
        return None
    number = cas.exact_fraction(raw if zero else cas.quotient(raw, cas.unit_symbol(start)))
    if number is None:
        return None
    answer = units.converted_temperature(number, start, end, difference=False)
    exact = host.settings.calc == Calc.EXACT
    text = host.text(Expr(cas.quantity(answer, (0,) * len(units.BASE), exact=exact)))
    written = f"{text}*{end}"
    return Shown(value, written, decimal=(written, ""))


@lazy("tmpCnv", 2)
def temperature(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    return _converted_temperature(host, args, difference=False)


@lazy("ΔtmpCnv", 2)
def temperature_difference(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    return _converted_temperature(host, args, difference=True)


@lazy("deltaTmpCnv", 2)
def temperature_difference_typed(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """The keyboard's spelling of ΔtmpCnv."""
    return _converted_temperature(host, args, difference=True)


def _last_conversion(line: ast.Node) -> str:
    """The conversion an entry ends in, in small letters: after ▶Rect a vector is shown by its
    parts whatever the Vector format, and after ▶Base10 a number is decimal whatever the Base."""
    last: ast.Node | None = line
    if isinstance(line, ast.Line):
        last = line.statements[-1] if line.statements else None
    if isinstance(last, ast.Assign | ast.Store):
        last = last.value
    if isinstance(last, ast.Convert) and isinstance(last.target, ast.Name):
        return last.target.text.casefold()
    return ""


def _is_vector(value: Value) -> bool:
    """One row or one column of two or three numbers."""
    if not isinstance(value, MatrixValue):
        return False
    sizes = sorted((len(value.rows), len(value.rows[0])))
    return sizes[0] == 1 and sizes[1] in (2, _SPACE_VECTOR_PARTS)


def _vector_row(texts: list[str]) -> str:
    return "[" + " ".join(texts) + "]"


def _three_parts(value: Value) -> list[Raw]:
    parts = vector_parts(value)
    if len(parts) != _SPACE_VECTOR_PARTS:
        raise TIError(errors.DIMENSION_MISMATCH)
    return parts


@conversion("Cylind")
def to_cylindrical(host: Host, value: Value, args: list[Value]) -> Value:
    x, y, z = _three_parts(value)
    radius, azimuth = cas.cylindrical(x, y)
    settings = host.settings
    turned = angles.from_radians(azimuth, settings.angle)
    return _written(
        host,
        value,
        lambda show: _vector_row([show(radius), "∠" + _quarter_first(show(turned)), show(z)]),
    )


@conversion("Sphere")
def to_spherical(host: Host, value: Value, args: list[Value]) -> Value:
    x, y, z = _three_parts(value)
    radius, azimuth, polar = cas.spherical(x, y, z)
    turns = [angles.from_radians(turn, host.settings.angle) for turn in (azimuth, polar)]
    return _written(
        host,
        value,
        lambda show: _vector_row(
            [show(radius), *("∠" + _quarter_first(show(turn)) for turn in turns)]
        ),
    )


def _in_vector_format(host: Host, value: Value) -> Value:
    """A result as the document's Vector format shows it: a one-row or one-column matrix of
    two or three parts by its length and angles. Only the display changes. Two parts are
    `[r ∠θ]` in both formats (a guess: `simulator-todo.md`, AS4)."""
    vector = host.settings.vector
    if vector is VectorFormat.RECTANGULAR or not _is_vector(value):
        return value
    assert isinstance(value, MatrixValue)
    column = len(value.rows) > 1
    cells = [row[0] for row in value.rows] if column else list(value.rows[0])
    if not all(isinstance(cell, Expr) for cell in cells):
        return value  # an empty element, say
    parts = [raw_of(cell) for cell in cells]
    angle = host.settings.angle
    if len(parts) == _SPACE_VECTOR_PARTS and vector is VectorFormat.SPHERICAL:
        if all(part.is_zero for part in parts):
            return value  # it has no direction (the device: "Non-real result", run 13, AS23)
        radius, *turns = cas.spherical(*parts)
        rest: list[Raw] = []
    else:
        radius, turn = cas.cylindrical(parts[0], parts[1])
        turns, rest = [turn], parts[2:]
    written = [
        "∠" + _quarter_first(_show(host, angles.from_radians(turn, angle))) for turn in turns
    ]
    if parts[0].is_zero and parts[1].is_zero:
        written[0] = "∠R▶Pθ(0,0)"  # no direction in the plane, so no angle (run 13, AS23)
    shown = [
        _show(host, radius),
        *written,
        *(_show(host, part) for part in rest),
    ]
    return Shown(value, f"[{';'.join(shown)}]" if column else _vector_row(shown))


# ---- strings, lists and matrices -------------------------------------------------------------


@eager("string", 1)
def string(host: Host, args: list[Value]) -> Value:
    return Str(host.text(args[0]))


@eager("expr", 1)
def expression(host: Host, args: list[Value]) -> Value:
    """Read a string as an entry and evaluate it."""
    text = args[0]
    if not isinstance(text, Str):
        raise TIError(errors.DATA_TYPE)
    statements = parse(text.value, host.syntax).statements
    if len(statements) != 1:
        raise TIError(errors.SYNTAX)
    (statement,) = statements
    if isinstance(statement, ast.Assign | ast.Store | ast.Define | ast.Command):
        raise TIError(errors.SYNTAX)
    return host.expr(statement)


@eager("list▶mat", 1, 2)
def list_to_matrix(host: Host, args: list[Value]) -> Value:
    """A list becomes a one-row matrix, or a matrix with the given number of columns."""
    items = raw_list(args[0])
    if len(args) == 1:
        return matrix_of([items])
    columns = cas.integer_value(raw_of(args[1]))
    if columns is None or columns < 1 or len(items) % columns:
        raise TIError(errors.DIMENSION_MISMATCH)
    return matrix_of([items[i : i + columns] for i in range(0, len(items), columns)])


@eager("mat▶list", 1)
def matrix_to_list(host: Host, args: list[Value]) -> Value:
    if not isinstance(args[0], MatrixValue):
        raise TIError(errors.DATA_TYPE)
    return list_of([cell for row in raw_rows(args[0]) for cell in row])


# ---- Convert expression (Menu ▸ Algebra) -----------------------------------------------------


def _rewrite_as(target: str) -> Callable[[Host, Value, list[Value]], Value]:
    def run(host: Host, value: Value, args: list[Value]) -> Value:
        return map_value(lambda v: Expr(cas.rewritten(raw_of(v), target)), value)

    return run


conversion("exp")(_rewrite_as("exp"))
conversion("sin")(_rewrite_as("sin"))
conversion("cos")(_rewrite_as("cos"))


def _logarithm_form(host: Host, value: Value, base: Raw | None) -> Value:
    """An expression with its logarithms written in one base. Only the writing changes."""

    def one(item: Value) -> Value:
        raw = raw_of(item)
        changed = cas.logarithms_in(raw, base)
        return Shown(Expr(raw), host.text(Expr(changed)))

    return map_value(one, value)


@conversion("ln")
def to_natural_logarithms(host: Host, value: Value, args: list[Value]) -> Value:
    """`log(x,2)▶ln` is `ln(x)/ln(2)` (emulator check 6, run 12)."""
    return _logarithm_form(host, value, None)


@conversion("logbase")
def to_logarithms_in_base(host: Host, value: Value, args: list[Value]) -> Value:
    """`ln(x)▶logbase(2)` is `log(x,2)/log(ⅇ,2)`."""
    if len(args) != 1:
        raise TIError(errors.TOO_FEW_ARGUMENTS if not args else errors.TOO_MANY_ARGUMENTS)
    return _logarithm_form(host, value, raw_of(args[0]))
