"""The Conics application (UG ch. 4; check 6 AY5): a conic's features from its six
coefficients, the ten Conics Forms, and an equation written in one of them. Without the screen.

Every equation is read as Ax²+Bxy+Cy²+Dx+Ey+F = 0 from its values at a few points, so any way of
typing it will do, and a tilted conic has its foci, axes and asymptotes as an upright one has.
Order of the answers, as the emulator's: the ellipse's focus on the right first, and its
vertices from the right, anticlockwise. Nothing here imports Flet or SymPy.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from fractions import Fraction

TITLE = "Conics"
CIRCLE, ELLIPSE, PARABOLA, HYPERBOLA = "circle", "ellipse", "parabola", "hyperbola"
OTHER = "other"  # a point, a line or two, or nothing at all
# The Select Conics Form list, in the emulator's order, as Cauchy types them
FORMS = (
    ("horizontal_parabola_1", "x=A*(y-K)^2+H"),
    ("horizontal_parabola_2", "x=A*y^2+B*y+C"),
    ("vertical_parabola_1", "y=A*(x-H)^2+K"),
    ("vertical_parabola_2", "y=A*x^2+B*x+C"),
    ("circle_1", "(x-H)^2+(y-K)^2=R^2"),
    ("circle_2", "A*x^2+A*y^2+B*x+C*y+D=0"),
    ("ellipse", "(x-H)^2/A^2+(y-K)^2/B^2=1"),
    ("horizontal_hyperbola", "(x-H)^2/A^2-(y-K)^2/B^2=1"),
    ("vertical_hyperbola", "(y-K)^2/A^2-(x-H)^2/B^2=1"),
    ("general", "A*x^2+B*x*y+C*y^2+D*x+E*y+F=0"),
)
NO_EQUATION = "Type an equation in x and y, such as x^2+y^2=4, or choose a form."
NOT_CONIC = "This is not the equation of a conic."
NO_FIT = "This equation cannot be written in that form."
_ZERO = 1e-10  # a coefficient this small beside the largest is 0
_ENOUGH = 1e-4  # a square's coefficient this large beside the largest is known well
_POWERS = 16  # conics up to about 10^15 units across

type Number = Fraction | float
type Point = tuple[float, float]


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
        return _tidy(x + along * ux - across * uy), _tidy(y + along * uy + across * ux)


def _tidy(value: float) -> float:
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
    if share <= _ZERO:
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
    centre = (_tidy(shape.centre[0] * unit), _tidy(shape.centre[1] * unit))
    return replace(shape, centre=centre, a=shape.a * unit, b=shape.b * unit)


def _conic(found: tuple[float, ...]) -> Conic:
    a, b, c, d, e, f = found
    # The quadratic part's two principal directions, at an angle that ends its xy term
    turn = math.atan2(b, a - c) / 2 if abs(b) > _ZERO else 0.0
    ux, uy = math.cos(turn), math.sin(turn)
    first = a * ux * ux + b * ux * uy + c * uy * uy
    second = a * uy * uy - b * ux * uy + c * ux * ux
    if abs(first) <= _ZERO or abs(second) <= _ZERO:
        return _parabola((first, second), (ux, uy), (d, e, f))
    spread = 4 * a * c - b * b
    x, y = (b * e - 2 * c * d) / spread, (b * d - 2 * a * e) / spread
    middle = f + (d * x + e * y) / 2  # g at the centre
    if abs(middle) <= _ZERO:
        return Conic(OTHER, (x, y))
    along, across = -middle / first, -middle / second  # the squares of the semi-axes
    if along < 0 and across < 0:
        return Conic(OTHER, (x, y))
    centre = (_tidy(x), _tidy(y))
    if along > 0 and across > 0:
        if abs(along - across) <= _ZERO * max(along, across):
            return Conic(CIRCLE, centre, a=math.sqrt(along), b=math.sqrt(along))
        kind, swap = ELLIPSE, across > along
    else:
        kind, swap = HYPERBOLA, across > 0
    axis = _forward((-uy, ux) if swap else (ux, uy))
    long, short = (across, along) if swap else (along, across)
    return Conic(kind, centre, axis, math.sqrt(abs(long)), math.sqrt(abs(short)))


def _forward(axis: Point) -> Point:
    """An axis pointing right, or up if it is vertical."""
    x, y = _tidy(axis[0]), _tidy(axis[1])
    return (-x + 0.0, -y + 0.0) if x < 0 or (x == 0 and y < 0) else (x, y)


def _parabola(squares: Point, along: Point, rest: tuple[float, float, float]) -> Conic:
    """With one square gone: l·u² + p·u + q·v + f = 0, u across the axis and v along it."""
    ux, uy = along if abs(squares[0]) > _ZERO else (-along[1], along[0])
    l = squares[0] if abs(squares[0]) > _ZERO else squares[1]  # noqa: E741
    d, e, f = rest
    p, q = d * ux + e * uy, -d * uy + e * ux
    if abs(q) <= _ZERO:  # two parallel lines, one, or none
        return Conic(OTHER)
    u, focal = -p / (2 * l), -q / (4 * l)
    v = -(f - p * p / (4 * l)) / q
    centre = (_tidy(u * ux - v * uy), _tidy(u * uy + v * ux))
    sign = math.copysign(1, focal)
    axis = (_tidy(-uy * sign), _tidy(ux * sign))
    return Conic(PARABOLA, centre, axis, abs(focal))


# ---- G-Solve ------------------------------------------------------------------------------------

FOCUS, VERTEX, DIRECTRIX, SYMMETRY = "focus", "vertex", "directrix", "symmetry"
LATUS, CENTER, RADIUS = "latus", "center", "radius"
ASYMPTOTES, ECCENTRICITY = "asymptotes", "eccentricity"
X_INTERCEPT, Y_INTERCEPT, X_CAL, Y_CAL = "x_intercept", "y_intercept", "x_cal", "y_cal"
# Which commands each kind has; the others are greyed (AY5). The rest any equation has.
COMMANDS = {
    CIRCLE: frozenset({CENTER, RADIUS}),
    ELLIPSE: frozenset({FOCUS, VERTEX, CENTER, ECCENTRICITY}),
    PARABOLA: frozenset({FOCUS, VERTEX, DIRECTRIX, SYMMETRY, LATUS, ECCENTRICITY}),
    HYPERBOLA: frozenset({FOCUS, VERTEX, CENTER, ASYMPTOTES, ECCENTRICITY}),
    OTHER: frozenset[str](),
}
FEATURES = frozenset().union(*COMMANDS.values())


def answers(shape: Conic, command: str) -> list[Answer]:
    """A feature's answers, in the order ◀ and ▶ go through them."""
    if command not in COMMANDS[shape.kind]:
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
        return [Answer(line=_through(shape.at(-a, 0), (-uy, ux)))]
    if command == SYMMETRY:
        return [Answer(line=_through(shape.centre, (ux, uy)))]
    if command == ASYMPTOTES:
        ways = [(a * ux - s * b * uy, a * uy + s * b * ux) for s in (1, -1)]
        return [Answer(line=_through(shape.centre, way)) for way in ways]
    if command == LATUS:
        return [Answer(name="Length", value=4 * a)]
    if command == RADIUS:
        return [Answer(name="r", value=a)]
    return [Answer(name="e", value=1.0 if shape.kind == PARABOLA else c / a)]


def _through(point: Point, way: Point) -> Line:
    """The line through a point in a direction."""
    length = math.hypot(*way)
    a, b = _tidy(way[1] / length), _tidy(-way[0] / length)
    return Line(a, b, _tidy(a * point[0] + b * point[1]))


def crossings(found: Sequence[Number], command: str, given: float = 0.0) -> list[Answer]:
    """Where the curve meets y = given (x-Cal, x-Intercept) or x = given, from the left or
    from below."""
    a, b, c, d, e, f = (float(v) for v in found)
    level = command in {X_CAL, X_INTERCEPT}
    if not level:
        a, c, d, e = c, a, e, d
    roots = _roots(a, b * given + d, c * given * given + e * given + f)
    return [Answer(point=(root, given) if level else (given, root)) for root in roots]


def _roots(a: float, b: float, c: float) -> list[float]:
    """The real roots of ax²+bx+c, in order."""
    size = max(abs(a), abs(b), abs(c))
    if abs(a) <= _ZERO * size:
        return [] if abs(b) <= _ZERO * size else [_tidy(-c / b)]
    under = b * b - 4 * a * c
    if abs(under) <= 1e-12 * max(b * b, abs(4 * a * c)):
        return [_tidy(-b / (2 * a))]
    if under < 0:
        return []
    q = -(b + math.copysign(math.sqrt(under), b)) / 2  # no digits lost by subtracting
    return sorted(_tidy(root) for root in (q / a, c / q))


def equation_of(line: Line, shown: Callable[[float], str]) -> str:
    """A line as `x=2` or `y=1.5x+0.5`."""
    if abs(line.b) <= _ZERO:
        return f"x={shown(line.c / line.a)}"
    slope, rise = -line.a / line.b, line.c / line.b + 0.0  # never -0
    if abs(slope) <= _ZERO:
        return f"y={shown(rise)}"
    text = {"1": "", "-1": "-"}.get(shown(slope), shown(slope))
    if abs(rise) <= _ZERO * max(1.0, abs(slope)):
        return f"y={text}x"
    return f"y={text}x{'+' if rise > 0 else '-'}{shown(abs(rise))}"


# ---- the forms ----------------------------------------------------------------------------------


def fit(found: Sequence[Number], form: str) -> str:
    """The equation in one of the Conics Forms, with numbers for its letters. Raises ValueError
    when it cannot be."""
    a, b, c, d, e, f = found
    if form == "general":
        return _sum((a, "x^2"), (b, "x*y"), (c, "y^2"), (d, "x"), (e, "y"), (f, "")) + "=0"
    size = max(abs(v) for v in found)

    def none(value: Number) -> bool:
        return abs(value) <= _ZERO * size

    if none(b):
        if form.startswith("horizontal_parabola") and none(a) and not none(d):
            return "x=" + _parabola_text(form, (-c / d, -e / d, -f / d), "y")
        if form.startswith("vertical_parabola") and none(c) and not none(e):
            return "y=" + _parabola_text(form, (-a / e, -d / e, -f / e), "x")
        if not none(a) and not none(c):
            return _centred(found, form)
    raise ValueError(NO_FIT)


def _parabola_text(form: str, parts: tuple[Number, Number, Number], letter: str) -> str:
    a, b, c = parts
    if form.endswith("2"):
        return _sum((a, f"{letter}^2"), (b, letter), (c, ""))
    middle = -b / (2 * a)
    return _sum((a, _square(letter, middle)), (c - a * middle * middle, ""))


def _centred(found: Sequence[Number], form: str) -> str:
    a, _, c, d, e, f = found
    h, k = -d / (2 * a), -e / (2 * c)
    middle = a * h * h + c * k * k - f
    x, y = _square("x", h), _square("y", k)
    if middle == 0:
        raise ValueError(NO_FIT)
    along, across = middle / a, middle / c  # what is under (x-H)² and (y-K)²
    if form.startswith("circle") and along > 0 and abs(a - c) <= _ZERO * abs(a):
        if form == "circle_2":
            return _sum((a, "x^2"), (a, "y^2"), (d, "x"), (e, "y"), (f, "")) + "=0"
        return f"{x}+{y}={_squared(along)}"
    if form == "ellipse" and along > 0 and across > 0:
        return f"{x}/{_squared(along)}+{y}/{_squared(across)}=1"
    if form == "horizontal_hyperbola" and along > 0 > across:
        return f"{x}/{_squared(along)}-{y}/{_squared(-across)}=1"
    if form == "vertical_hyperbola" and across > 0 > along:
        return f"{y}/{_squared(across)}-{x}/{_squared(-along)}=1"
    raise ValueError(NO_FIT)


def _text(value: Number) -> str:
    if isinstance(value, Fraction):
        return str(value)
    mantissa, _, power = f"{value:.10g}".partition("e")
    return f"{mantissa}ᴇ{int(power)}" if power else mantissa


def _sum(*terms: tuple[Number, str]) -> str:
    """`2*x^2-x+1/2` from its coefficients and what they multiply."""
    text = ""
    for value, what in terms:
        if value == 0:
            continue
        size = _text(abs(value))
        term = size if not what else what if size == "1" else f"{size}*{what}"
        text += ("-" if value < 0 else "+" if text else "") + term
    return text or "0"


def _square(letter: str, middle: Number) -> str:
    if middle == 0:
        return f"{letter}^2"
    return f"({letter}{'-' if middle > 0 else '+'}{_text(abs(middle))})^2"


def _squared(value: Number) -> str:
    """A number that a form has squared: `3^2`, `(3/2)^2`, or `5` when it is no square."""
    if isinstance(value, Fraction):
        top, bottom = math.isqrt(value.numerator), math.isqrt(value.denominator)
        if top * top == value.numerator and bottom * bottom == value.denominator:
            return f"{top}^2" if bottom == 1 else f"({top}/{bottom})^2"
        return str(value) if value.denominator == 1 else f"({value})"
    return _text(value)


# ---- drawing ------------------------------------------------------------------------------------

_POINTS = 240
_HALF_HEIGHT = 3.8  # the least the graph shows above and below the x axis at first


def pieces(shape: Conic, window: Sequence[float]) -> list[list[Point]]:
    """The curve as lists of points, as far as the window's farthest corner."""
    if shape.kind == OTHER:
        return []
    x_min, x_max, y_min, y_max = window
    corners = [(x, y) for x in (x_min, x_max) for y in (y_min, y_max)]
    reach = max(math.dist(shape.centre, corner) for corner in corners) + shape.a
    steps = [2 * n / _POINTS - 1 for n in range(_POINTS + 1)]  # -1 to 1
    if shape.kind == PARABOLA:
        most = min(reach, math.sqrt(4 * shape.a * reach))
        return [[shape.at((most * s) ** 2 / (4 * shape.a), -most * s) for s in steps]]
    if shape.kind == HYPERBOLA:
        most = math.asinh(reach / min(shape.a, shape.b))
        most = min(most, math.acosh(max(reach / shape.a, 1.0)) + 1e-9)
        return [
            [
                shape.at(side * shape.a * math.cosh(most * s), shape.b * math.sinh(most * s))
                for s in steps
            ]
            for side in (1, -1)
        ]
    turns = [math.pi * s for s in steps]
    return [[shape.at(shape.a * math.cos(t), shape.b * math.sin(t)) for t in turns]]


def first_window(shape: Conic, ratio: float) -> tuple[float, float, float, float]:
    """A window that shows the conic with equal scales; `ratio` is the graph's width over its
    height. The origin is in the middle unless the conic is too far from it."""
    places = [shape.centre]
    if shape.kind == PARABOLA:
        places += [shape.at(4 * shape.a, side * 4 * shape.a) for side in (1, -1)]
    elif shape.kind != OTHER:
        places += [shape.at(i * shape.a, j * shape.b) for i in (1, -1) for j in (1, -1)]
    half = _HALF_HEIGHT
    if all(abs(x) <= half * ratio and abs(y) <= half for x, y in places):
        return -half * ratio, half * ratio, -half, half
    xs, ys = [0.0, *(x for x, _ in places)], [0.0, *(y for _, y in places)]
    half = 0.6 * max((max(xs) - min(xs)) / ratio, max(ys) - min(ys))
    x, y = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    return x - half * ratio, x + half * ratio, y - half, y + half


# ---- what the document keeps --------------------------------------------------------------------


@dataclass
class Editor:
    """The equation, its letters' values as typed, and the window (None: chosen to fit)."""

    equation: str = ""
    values: dict[str, str] = field(default_factory=dict)
    window: tuple[float, float, float, float] | None = None

    def to_dict(self) -> dict[str, object]:
        if self == Editor():
            return {}
        window = None if self.window is None else list(self.window)
        return {"equation": self.equation, "values": dict(self.values), "window": window}

    @classmethod
    def from_dict(cls, raw: object) -> Editor:
        found = cls()
        if not isinstance(raw, dict):
            return found
        found.equation = str(raw.get("equation") or "")
        values, window = raw.get("values"), raw.get("window")
        if isinstance(values, dict):
            found.values = {str(name): str(value) for name, value in values.items()}
        if (
            isinstance(window, list)
            and len(window) == 4  # noqa: PLR2004 (xmin, xmax, ymin, ymax)
            and all(isinstance(v, int | float) and math.isfinite(v) for v in window)
            and window[0] < window[1]
            and window[2] < window[3]
        ):
            found.window = (window[0], window[1], window[2], window[3])
        return found
