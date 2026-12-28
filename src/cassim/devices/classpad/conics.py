"""The Conics application (UG ch. 4; check 6 AY5): the ten Conics Forms, an equation written in
one of them, and the G-Solve commands. The features come from `cassim.graph.conics`, which
Noether's Analyze conics shares. Without the screen.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from fractions import Fraction

from cassim.graph.conics import (
    ASYMPTOTES,
    CENTER,
    CIRCLE,
    DIRECTRIX,
    ECCENTRICITY,
    ELLIPSE,
    FOCUS,
    HYPERBOLA,
    LATUS,
    OTHER,
    PARABOLA,
    RADIUS,
    SYMMETRY,
    VERTEX,
    ZERO,
    Answer,
    Conic,
    Number,
    Point,
    equation_of,
    features,
    tidy,
)

TITLE = "Conics"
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
NO_FIT = "This equation cannot be written in that form."


# ---- G-Solve ------------------------------------------------------------------------------------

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
    """A G-Solve command's answers, in the order ◀ and ▶ go through them."""
    if command not in COMMANDS[shape.kind]:
        return []
    found = features(shape, command)
    if command == FOCUS and shape.kind == HYPERBOLA:  # the left one first (check 7, BH2)
        found.sort(key=lambda answer: answer.point or (0.0, 0.0))
    return found


def asymptotes_text(found: Sequence[Number], shape: Conic) -> str:
    """Both asymptotes as the device writes them: `y=-3·(x-1)/2+2,y=3·(x-1)/2+2`, exact where
    the equation is (check 7, BH2)."""
    a, b, c, *_ = found
    if abs(b) > ZERO * max(abs(v) for v in found) or not a or not c:
        lines = [answer.line for answer in features(shape, ASYMPTOTES)]
        return ",".join(equation_of(line, _text) for line in lines if line is not None)
    steep = -a / c  # the gradient squared
    slope = _root(steep) if isinstance(steep, Fraction) else None
    slope = math.sqrt(steep) if slope is None else slope
    across, up = -found[3] / (2 * a), -found[4] / (2 * c)
    top, under = (slope.numerator, slope.denominator) if isinstance(slope, Fraction) else (slope, 1)
    x = "x" if across == 0 else f"(x{'-' if across > 0 else '+'}{_text(abs(across))})"
    size = "" if top == 1 else f"{_text(top) if isinstance(top, float) else top}·"
    part = f"{size}{x}" + (f"/{under}" if under != 1 else "")
    rise = "" if up == 0 else f"{'+' if up > 0 else '-'}{_text(abs(up))}"
    return f"y=-{part}{rise},y={part}{rise}"


def _root(value: Fraction) -> Fraction | None:
    """The exact square root, where there is one."""
    top, bottom = math.isqrt(value.numerator), math.isqrt(value.denominator)
    exact = top * top == value.numerator and bottom * bottom == value.denominator
    return Fraction(top, bottom) if exact else None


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
    if abs(a) <= ZERO * size:
        return [] if abs(b) <= ZERO * size else [tidy(-c / b)]
    under = b * b - 4 * a * c
    if abs(under) <= 1e-12 * max(b * b, abs(4 * a * c)):
        return [tidy(-b / (2 * a))]
    if under < 0:
        return []
    q = -(b + math.copysign(math.sqrt(under), b)) / 2  # no digits lost by subtracting
    return sorted(tidy(root) for root in (q / a, c / q))


# ---- the forms ----------------------------------------------------------------------------------


def fit(found: Sequence[Number], form: str) -> str:
    """The equation in one of the Conics Forms, with numbers for its letters. Raises ValueError
    when it cannot be."""
    a, b, c, d, e, f = found
    if form == "general":
        return _sum((a, "x^2"), (b, "x*y"), (c, "y^2"), (d, "x"), (e, "y"), (f, "")) + "=0"
    size = max(abs(v) for v in found)

    def none(value: Number) -> bool:
        return abs(value) <= ZERO * size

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
    if form.startswith("circle") and along > 0 and abs(a - c) <= ZERO * abs(a):
        if form == "circle_2":
            return _sum((a, "x^2"), (a, "y^2"), (d, "x"), (e, "y"), (f, "")) + "=0"
        return f"{x}+{y}={_text(along)}"  # `=4`, not `=2^2` (check 7, BH3)
    if form == "ellipse" and along > 0 and across > 0 and abs(a - c) > ZERO * abs(a):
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
