"""A conic's features from its equation, for every calculator that analyses one (Cauchy's Conics,
Noether's Analyze conics): its kind, centre, foci, vertices, axes, asymptotes and the rest.

Every equation is read as Ax²+Bxy+Cy²+Dx+Ey+F = 0 from its values at a few points, so any way of
typing it will do, and a tilted conic has its foci, axes and asymptotes as an upright one has.
Order of the answers, as the ClassPad emulator's (check 6, AY5): the focus on the right first,
and an ellipse's vertices from the right, anticlockwise. Nothing here imports Flet or SymPy.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from fractions import Fraction

CIRCLE, ELLIPSE, PARABOLA, HYPERBOLA = "circle", "ellipse", "parabola", "hyperbola"
OTHER = "other"  # a point, a line or two, or nothing at all
NOT_CONIC = "This is not the equation of a conic."
ZERO = 1e-10  # a coefficient this small beside the largest is 0
_ENOUGH = 1e-4  # a square's coefficient this large beside the largest is known well
_POWERS = 16  # conics up to about 10^15 units across

type Number = Fraction | float
type Point = tuple[float, float]
_MOST_DENOMINATOR, _MOST_NUMERATOR = 1000, 100_000  # of a number written exactly


@dataclass(frozen=True)
class Line:
    """The line a·x + b·y = c, with (a, b) of length 1."""

    a: float
    b: float
    c: float


@dataclass(frozen=True)
class Answer:
    """One answer of a G-Solve command: a point, a line, or a named value."""

    point: Point | None = None
    line: Line | None = None
    name: str = ""
    value: float = 0.0


@dataclass(frozen=True)
class Conic:
    """A conic's features. `axis` is the unit vector along its principal axis; `a` and `b` its
    semi-axes along and across it (a parabola's `a` is its focal length, `axis` pointing from
    the vertex to the focus); `centre` a parabola's vertex."""

    kind: str
    centre: Point = (0.0, 0.0)
    axis: Point = (1.0, 0.0)
    a: float = 0.0
    b: float = 0.0

    def at(self, along: float, across: float) -> Point:
        """The point `along` the principal axis and `across` it, from the centre."""
        (x, y), (ux, uy) = self.centre, self.axis
        return tidy(x + along * ux - across * uy), tidy(y + along * uy + across * ux)


def tidy(value: float) -> float:
    near = round(value, 12)
    return near + 0.0 if abs(near - value) < 1e-12 * max(1.0, abs(value)) else value


# ---- the equation -------------------------------------------------------------------------------


def coefficients(g: Callable[[float, float], float]) -> tuple[Number, ...]:
    """A, B, C, D, E and F of g(x, y) = left - right; exact when they are simple fractions.
    Raises ValueError when g is anything else."""
    best: tuple[float, int, tuple[float, ...]] = (0.0, 1, ())
    for power in range(_POWERS):  # out to where the squares count beside the rest
        unit = 10**power
        found = _sampled(lambda x, y, unit=unit: g(unit * x, unit * y))
        share = max(abs(v) for v in found[:3]) / (max(abs(v) for v in found) or 1.0)
        if share > best[0]:
            best = (share, unit, found)
        if share >= _ENOUGH:
            break
    share, unit, found = best
    if share <= ZERO:
        raise ValueError(NOT_CONIC)  # a straight line, or nothing
    size = max(abs(v) for v in found)
    near = [_fraction(v, size) for v in found]
    exact = [v for v in near if v is not None]
    a, b, c, d, e, f = exact if len(exact) == len(near) else found
    return a / unit**2, b / unit**2, c / unit**2, d / unit, e / unit, f


def _sampled(g: Callable[[float, float], float]) -> tuple[float, ...]:
    """The coefficients of g, from its values near the origin; ValueError if it has others."""
    try:
        f = g(0, 0)
        right, left, up, down = g(1, 0), g(-1, 0), g(0, 1), g(0, -1)
        a, d = (right + left) / 2 - f, (right - left) / 2
        c, e = (up + down) / 2 - f, (up - down) / 2
        b = g(1, 1) - a - c - d - e - f
        found = (a, b, c, d, e, f)
        size = max(abs(v) for v in found)
        for x, y in ((2.3, -1.7), (-3.1, 0.6), (0.7, 4.1), (5.2, 3.3)):
            if abs(g(x, y) - _value(found, x, y)) > 1e-8 * size:
                raise ValueError(NOT_CONIC)
    except (ArithmeticError, TypeError) as error:
        raise ValueError(NOT_CONIC) from error
    if not math.isfinite(size):
        raise ValueError(NOT_CONIC)
    return found


def _fraction(value: float, size: float) -> Fraction | None:
    near = Fraction(value).limit_denominator(10_000)
    return near if abs(float(near) - value) <= 1e-13 * size else None


def _value(found: Sequence[Number], x: float, y: float) -> float:
    a, b, c, d, e, f = (float(v) for v in found)
    return a * x * x + b * x * y + c * y * y + d * x + e * y + f


def conic(found: Sequence[Number]) -> Conic:
    """The conic with these coefficients, worked out in a unit near its own size (a power of
    2, which changes no digit), so that a large or a small one has no coefficient lost."""
    a, b, c, d, e, f = (float(v) for v in found)
    square = max(abs(a), abs(b), abs(c))
    across = max(abs(d) / square, abs(e) / square, math.sqrt(abs(f) / square))
    unit = 2.0 ** round(math.log2(across)) if across else 1.0
    size = square * unit * unit
    shape = _conic((a / square, b / square, c / square, d * unit / size, e * unit / size, f / size))
    centre = (tidy(shape.centre[0] * unit), tidy(shape.centre[1] * unit))
    return replace(shape, centre=centre, a=shape.a * unit, b=shape.b * unit)


def _conic(found: tuple[float, ...]) -> Conic:
    a, b, c, d, e, f = found
    # The quadratic part's two principal directions, at an angle that ends its xy term
    turn = math.atan2(b, a - c) / 2 if abs(b) > ZERO else 0.0
    ux, uy = math.cos(turn), math.sin(turn)
    first = a * ux * ux + b * ux * uy + c * uy * uy
    second = a * uy * uy - b * ux * uy + c * ux * ux
    if abs(first) <= ZERO or abs(second) <= ZERO:
        return _parabola((first, second), (ux, uy), (d, e, f))
    spread = 4 * a * c - b * b
    x, y = (b * e - 2 * c * d) / spread, (b * d - 2 * a * e) / spread
    middle = f + (d * x + e * y) / 2  # g at the centre
    if abs(middle) <= ZERO:
        return Conic(OTHER, (x, y))
    along, across = -middle / first, -middle / second  # the squares of the semi-axes
    if along < 0 and across < 0:
        return Conic(OTHER, (x, y))
    centre = (tidy(x), tidy(y))
    if along > 0 and across > 0:
        if abs(along - across) <= ZERO * max(along, across):
            return Conic(CIRCLE, centre, a=math.sqrt(along), b=math.sqrt(along))
        kind, swap = ELLIPSE, across > along
    else:
        kind, swap = HYPERBOLA, across > 0
    axis = _forward((-uy, ux) if swap else (ux, uy))
    long, short = (across, along) if swap else (along, across)
    return Conic(kind, centre, axis, math.sqrt(abs(long)), math.sqrt(abs(short)))


def _forward(axis: Point) -> Point:
    """An axis pointing right, or up if it is vertical."""
    x, y = tidy(axis[0]), tidy(axis[1])
    return (-x + 0.0, -y + 0.0) if x < 0 or (x == 0 and y < 0) else (x, y)


def _parabola(squares: Point, along: Point, rest: tuple[float, float, float]) -> Conic:
    """With one square gone: l·u² + p·u + q·v + f = 0, u across the axis and v along it."""
    ux, uy = along if abs(squares[0]) > ZERO else (-along[1], along[0])
    l = squares[0] if abs(squares[0]) > ZERO else squares[1]  # noqa: E741
    d, e, f = rest
    p, q = d * ux + e * uy, -d * uy + e * ux
    if abs(q) <= ZERO:  # two parallel lines, one, or none
        return Conic(OTHER)
    u, focal = -p / (2 * l), -q / (4 * l)
    v = -(f - p * p / (4 * l)) / q
    centre = (tidy(u * ux - v * uy), tidy(u * uy + v * ux))
    sign = math.copysign(1, focal)
    axis = (tidy(-uy * sign), tidy(ux * sign))
    return Conic(PARABOLA, centre, axis, abs(focal))


# ---- the features -------------------------------------------------------------------------------

FOCUS, VERTEX, DIRECTRIX, SYMMETRY = "focus", "vertex", "directrix", "symmetry"
LATUS, CENTER, RADIUS = "latus", "center", "radius"
ASYMPTOTES, ECCENTRICITY = "asymptotes", "eccentricity"
_OPEN_OR_LONG = frozenset({FOCUS, VERTEX, DIRECTRIX, SYMMETRY, LATUS, ECCENTRICITY})
HAS = {  # which features each kind has
    CIRCLE: frozenset({CENTER, RADIUS, ECCENTRICITY}),
    ELLIPSE: _OPEN_OR_LONG | {CENTER},
    PARABOLA: _OPEN_OR_LONG,
    HYPERBOLA: _OPEN_OR_LONG | {CENTER, ASYMPTOTES},
    OTHER: frozenset[str](),
}


def features(shape: Conic, command: str) -> list[Answer]:
    """A feature's answers in order; none for a kind that has no such feature."""
    if command not in HAS[shape.kind]:
        return []
    kind, a, b = shape.kind, shape.a, shape.b
    parabola = kind == PARABOLA
    c = math.sqrt(a * a - b * b) if kind == ELLIPSE else math.hypot(a, b)
    if command == FOCUS:
        places = [(a, 0.0)] if parabola else [(c, 0.0), (-c, 0.0)]
    elif command == VERTEX:
        ends = [(a, 0.0), (0.0, b), (-a, 0.0), (0.0, -b)]
        places = [(0.0, 0.0)] if parabola else ends if kind == ELLIPSE else ends[::2]
    elif command == CENTER:
        places = [(0.0, 0.0)]
    else:
        return _others(shape, command, c)
    points = [shape.at(*place) for place in places]
    if command == VERTEX and kind == ELLIPSE:  # from the right, anticlockwise
        first = max(range(4), key=lambda at: points[at])
        points = [*points[first:], *points[:first]]
    return [Answer(point=point) for point in points]


def _others(shape: Conic, command: str, c: float) -> list[Answer]:
    (ux, uy), a, b = shape.axis, shape.a, shape.b
    if command == DIRECTRIX:
        places = (-a,) if shape.kind == PARABOLA else (a * a / c, -a * a / c)
        return [Answer(line=_through(shape.at(place, 0), (-uy, ux))) for place in places]
    if command == SYMMETRY:
        ways = [(ux, uy), (-uy, ux)][: 1 if shape.kind == PARABOLA else 2]
        return [Answer(line=_through(shape.centre, way)) for way in ways]
    if command == ASYMPTOTES:
        ways = [(a * ux - s * b * uy, a * uy + s * b * ux) for s in (1, -1)]
        return [Answer(line=_through(shape.centre, way)) for way in ways]
    if command == LATUS:
        return [Answer(name="Length", value=4 * a if shape.kind == PARABOLA else 2 * b * b / a)]
    if command == RADIUS:
        return [Answer(name="r", value=a)]
    return [
        Answer(
            name="e",
            value=1.0 if shape.kind == PARABOLA else c / a if shape.kind != CIRCLE else 0.0,
        )
    ]


def _through(point: Point, way: Point) -> Line:
    """The line through a point in a direction."""
    length = math.hypot(*way)
    a, b = tidy(way[1] / length), tidy(-way[0] / length)
    return Line(a, b, tidy(a * point[0] + b * point[1]))


def equation_of(line: Line, shown: Callable[[float], str]) -> str:
    """A line as `x=2` or `y=1.5x+0.5`."""
    if abs(line.b) <= ZERO:
        return f"x={shown(line.c / line.a)}"
    slope, rise = -line.a / line.b, line.c / line.b + 0.0  # never -0
    if abs(slope) <= ZERO:
        return f"y={shown(rise)}"
    text = {"1": "", "-1": "-"}.get(shown(slope), shown(slope))
    if "/" in text or ")" in text:
        text += "·"  # y=2/3·x: not 2/(3x)
    if abs(rise) <= ZERO * max(1.0, abs(slope)):
        return f"y={text}x"
    return f"y={text}x{'+' if rise > 0 else '-'}{shown(abs(rise))}"


def chords(shape: Conic) -> list[tuple[Point, Point]]:
    """The latus rectum as drawn: the chord across the axis through each focus."""
    if LATUS not in HAS[shape.kind]:
        return []
    if shape.kind == PARABOLA:
        places, half = [shape.a], 2 * shape.a
    else:
        ellipse = shape.kind == ELLIPSE
        c = math.sqrt(shape.a**2 - shape.b**2) if ellipse else math.hypot(shape.a, shape.b)
        places, half = [c, -c], shape.b**2 / shape.a
    return [(shape.at(place, half), shape.at(place, -half)) for place in places]


def exact(value: float, base: float = 0.0) -> str | None:
    """A feature of a conic with whole or fraction coefficients as the calculator writes it:
    `-21/4`, `√(13)`, `3·√(5)/2`, and from a centre at `base`, `√(13)+1` or `1-√(13)`. None for
    any other number."""
    if (whole := _simple(value)) is not None:
        return str(whole)
    start, square = _simple(base), _simple((value - base) ** 2)
    if start is None or square is None:
        return None
    outside, inside = 1, square.numerator * square.denominator
    for factor in range(2, math.isqrt(inside) + 1):
        while inside % factor**2 == 0:
            outside, inside = outside * factor, inside // factor**2
    share = Fraction(outside, square.denominator)
    root = f"{'' if share.numerator == 1 else f'{share.numerator}·'}√({inside})"
    root += "" if share.denominator == 1 else f"/{share.denominator}"
    if value < base:
        return f"{start or ''}-{root}"
    return f"{root}{'+' if start > 0 else ''}{start or ''}"


def _simple(value: float) -> Fraction | None:
    near = Fraction(value).limit_denominator(_MOST_DENOMINATOR)
    close = abs(float(near) - value) <= 1e-11 * max(1.0, abs(value))
    return near if close and abs(near.numerator) <= _MOST_NUMERATOR else None
