"""The Differential Equation Graph application, DiffEq-Graph on the menu (UG ch. 5): slope
fields, phase planes and solution curves, without the screen.

From the emulator (check 6 AY4): the editor's tabs are DiffEq, IC and Graphs. Type gives
`y' = f(x, y)` with a slope field (1st), `x'` and `y'` in x, y and t with a phase plane (2nd), or
`y1'`, `y2'`… in x and the y's with solution curves only (Nth): a second-order equation goes in
as a system. The window starts at x from -7.7 to 7.7 and y from -2.2566 to 2.2566, with 12 field
arrows across, and a solution runs both ways from its start point.

A solution is followed by the fourth-order Runge-Kutta method. Each step is checked against two
half steps, and made smaller until they agree; where they never do (an asymptote, or a vertical
tangent) the curve stops, as the solution does. Guesses (row BF1): the arrows are all one
length, an Nth-order graph is y1 against x, and at most four equations. Nothing here imports
Flet or SymPy.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from cassim.graph.sampling import Viewport, Window
from cassim.graph.scene import Polyline, Segments, Stroke

TITLE = "DiffEq-Graph"
DIFFEQ, IC, GRAPHS = "DiffEq", "IC", "Graphs"
TABS = (DIFFEQ, IC, GRAPHS)
FIRST, SECOND, NTH = "1st", "2nd", "Nth"
TYPES = {FIRST: "1st (Slope Field)", SECOND: "2nd (Phase Plane)", NTH: "Nth (No Field)"}
_ORDERS = range(1, 11)  # Nth's ten lines (check 7, BF1)
HEADS = {FIRST: ("y'",), SECOND: ("x'", "y'"), NTH: tuple(f"y{n}'" for n in _ORDERS)}
STARTS = {
    FIRST: ("xi", "yi"),
    SECOND: ("xi", "yi"),
    NTH: ("xi", *(f"y{n}i" for n in _ORDERS)),
}
# Each type's independent variable, then the names its equations may use
VARIABLES = {
    FIRST: ("x", "y"),
    SECOND: ("t", "x,y"),
    NTH: ("x", ",".join(f"y{n}" for n in _ORDERS)),
}
FUNCTIONS = ("y1", "y2", "y3")  # the Graphs tab's lines
ARROWS, LINE, NO_FIELD = "arrows", "line", "none"
FIELDS = {LINE: "Line", ARROWS: "Arrows", NO_FIELD: "None"}
BOTH, FORWARD, BACKWARD = "both", "forward", "backward"
DIRECTIONS = {BOTH: "Both", FORWARD: "Forward", BACKWARD: "Backward"}
MOST_STEPS = 40
MOST_CONDITIONS = 12
DEFAULT_WINDOW = (-7.7, 7.7, -2.2566, 2.2566)

type State = tuple[float, ...]
type System = Callable[[float, State], State | None]  # the slopes at (t, state)
type Point = tuple[float, float]


@dataclass
class Condition:
    """One initial condition: whether its curve is drawn, and its boxes as typed."""

    values: list[str]
    ticked: bool = True


@dataclass
class Editor:
    """Everything typed: each type keeps its own equations and conditions."""

    tab: str = DIFFEQ
    kind: str = FIRST
    equations: dict[str, list[str]] = field(
        default_factory=lambda: {kind: [""] * len(heads) for kind, heads in HEADS.items()}
    )
    conditions: dict[str, list[Condition]] = field(
        default_factory=lambda: {kind: [] for kind in TYPES}
    )
    functions: list[str] = field(default_factory=lambda: [""] * len(FUNCTIONS))
    shown: list[bool] = field(default_factory=lambda: [False] * len(FUNCTIONS))
    window: tuple[float, float, float, float] = DEFAULT_WINDOW
    field: str = ARROWS
    unit: bool = False  # Edit ▸ Unit Vectors: a phase plane's arrows all one length
    steps: int = 12
    direction: str = BOTH
    times: tuple[float, float, float] = (0.0, -7.7, 7.7)  # 2nd: t0, tmin and tmax

    def lines(self) -> int:
        """How many equation lines show: for Nth, one more than are filled."""
        texts = self.equations[self.kind]
        if self.kind != NTH:
            return len(texts)
        filled = max((at + 1 for at, text in enumerate(texts) if text.strip()), default=0)
        return min(filled + 1, len(texts))

    def order(self) -> int:
        """How many equations are in use: those before the first empty one."""
        texts = self.equations[self.kind]
        return next((at for at, text in enumerate(texts) if not text.strip()), len(texts))

    def start_names(self) -> tuple[str, ...]:
        """The boxes of a condition; an Nth-order one has a y for each equation."""
        names = STARTS[self.kind]
        return names[: 1 + max(1, self.order())] if self.kind == NTH else names

    def add(self, values: Sequence[str]) -> Condition:
        """A new condition, in use. The oldest goes when there are too many."""
        found = Condition([*values, *["0"] * (len(STARTS[self.kind]) - len(values))])
        rows = self.conditions[self.kind]
        rows.append(found)
        del rows[:-MOST_CONDITIONS]
        return found

    def to_dict(self) -> dict[str, object]:
        if self == Editor():
            return {}
        return {
            "kind": self.kind,
            "equations": {kind: list(texts) for kind, texts in self.equations.items()},
            "conditions": {
                kind: [{"values": list(c.values), "ticked": c.ticked} for c in rows]
                for kind, rows in self.conditions.items()
            },
            "functions": list(self.functions),
            "shown": list(self.shown),
            "window": list(self.window),
            "field": self.field,
            "unit": self.unit,
            "steps": self.steps,
            "direction": self.direction,
            "times": list(self.times),
        }

    @classmethod
    def from_dict(cls, raw: object) -> Editor:
        """A document's editor; anything that will not do is left as at the start."""
        found = cls()
        if not isinstance(raw, dict):
            return found
        if raw.get("kind") in TYPES:
            found.kind = str(raw["kind"])
        equations, conditions = raw.get("equations"), raw.get("conditions")
        for kind in TYPES:
            texts = equations.get(kind) if isinstance(equations, dict) else None
            _fill(found.equations[kind], texts)
            rows = conditions.get(kind) if isinstance(conditions, dict) else None
            for row in rows[:MOST_CONDITIONS] if isinstance(rows, list) else ():
                if isinstance(row, dict):
                    condition = Condition(["0"] * len(STARTS[kind]), row.get("ticked") is True)
                    _fill(condition.values, row.get("values"))
                    found.conditions[kind].append(condition)
        _fill(found.functions, raw.get("functions"))
        shown = raw.get("shown")
        if isinstance(shown, list):
            found.shown = [at < len(shown) and shown[at] is True for at in range(len(FUNCTIONS))]
        window, times = _floats(raw.get("window"), 4), _floats(raw.get("times"), 3)
        if window is not None and not window_error(*window):
            found.window = (window[0], window[1], window[2], window[3])
        if times is not None and times[1] <= times[0] <= times[2]:
            found.times = (times[0], times[1], times[2])
        if raw.get("field") in FIELDS:
            found.field = str(raw["field"])
        found.unit = raw.get("unit") is True
        if raw.get("direction") in DIRECTIONS:
            found.direction = str(raw["direction"])
        steps = raw.get("steps")
        if isinstance(steps, int) and 1 <= steps <= MOST_STEPS:
            found.steps = steps
        return found


def _fill(texts: list[str], kept: object) -> None:
    if isinstance(kept, list):
        for at, text in enumerate(kept[: len(texts)]):
            texts[at] = str(text)


def _floats(raw: object, count: int) -> list[float] | None:
    if not isinstance(raw, list) or len(raw) != count:
        return None
    if any(isinstance(v, bool) or not isinstance(v, int | float) for v in raw):
        return None
    return [float(v) for v in raw] if all(math.isfinite(v) for v in raw) else None


def window_error(x_min: float, x_max: float, y_min: float, y_max: float) -> str:
    """Why a window will not do, or ""."""
    if not all(math.isfinite(v) for v in (x_min, x_max, y_min, y_max)):
        return "Invalid data"
    return "" if x_min < x_max and y_min < y_max else "Each max must be more than its min."


def right_side(text: str, heads: Sequence[str]) -> str:
    """An equation's formula: `y'=x+y` may be typed whole."""
    left, mark, right = text.partition("=")
    typed = left.strip().replace("\u2032", "'")
    return right.strip() if mark and typed in heads else text.strip()


# ---- solutions --------------------------------------------------------------------------------

_ACROSS = 300  # steps across the whole range
_DEPTH = 12  # how many times a step is halved before the curve stops
_CLOSE = 1e-6  # how well a step must agree with its two halves
_TOO_BIG = 1e12
_MOST_WORK = 60_000  # slopes worked out each way before a curve stops, so none can hang the page


def _rk4(f: System, t: float, state: State, h: float) -> State | None:
    def shifted(slopes: State, by: float) -> State:
        return tuple(value + by * slope for value, slope in zip(state, slopes, strict=True))

    first = f(t, state)
    second = None if first is None else f(t + h / 2, shifted(first, h / 2))
    third = None if second is None else f(t + h / 2, shifted(second, h / 2))
    fourth = None if third is None else f(t + h, shifted(third, h))
    if first is None or second is None or third is None or fourth is None:
        return None
    found = tuple(
        value + h * (a + 2 * b + 2 * c + d) / 6
        for value, a, b, c, d in zip(state, first, second, third, fourth, strict=True)
    )
    return found if all(abs(value) < _TOO_BIG for value in found) else None


def _advance(f: System, t: float, state: State, h: float, depth: int = _DEPTH) -> State | None:
    """The state `h` on, or None where the solution cannot be followed."""
    whole = _rk4(f, t, state, h)
    middle = _rk4(f, t, state, h / 2)
    halves = None if middle is None else _rk4(f, t + h / 2, middle, h / 2)
    if whole is not None and halves is not None:
        apart = max(abs(a - b) / (1 + abs(b)) for a, b in zip(whole, halves, strict=True))
        if apart <= _CLOSE:
            return halves
    if depth == 0:
        return None
    near = _advance(f, t, state, h / 2, depth - 1)
    return None if near is None else _advance(f, t + h / 2, near, h / 2, depth - 1)


def solution(
    f: System, t0: float, state: State, span: tuple[float, float], direction: str = BOTH
) -> list[tuple[float, State]]:
    """The solution through `state` at `t0`, across `span`, in order of t."""
    low, high = span
    work = 0

    def counted(t: float, at: State) -> State | None:
        nonlocal work
        work += 1
        return f(t, at) if work <= _MOST_WORK else None

    size = (high - low) / _ACROSS

    def one_way(end: float) -> list[tuple[float, State]]:
        nonlocal work
        work = 0
        found: list[tuple[float, State]] = []
        count = math.ceil(abs(end - t0) / size - 1e-9)
        h, now = (end - t0) / max(count, 1), state
        for at in range(count):
            after = _advance(counted, t0 + at * h, now, h)
            if after is None:
                break
            now = after
            found.append((t0 + (at + 1) * h, now))
        return found

    before = one_way(low) if direction != FORWARD and low < t0 else []
    after = one_way(high) if direction != BACKWARD and high > t0 else []
    return [*reversed(before), (t0, state), *after]


# ---- drawing ----------------------------------------------------------------------------------

_LENGTH = 0.7  # a field arrow's length, as a share of the space between them
_HEAD = 0.3  # its head's, as a share of the arrow
_LONGEST = 1.05  # by speed, the length of the fastest, as a share of the space (check 8, CO8)
_USUAL = 0.9  # the share of the arrows that are not among the fastest
_RUNAWAY = 3.0  # beside `x'=1/x`'s pole: how many times the usual ones' speed is drawn longer
_BEYOND = 1.0  # how many windows past the edge a curve is still drawn


def vectors(  # noqa: PLR0913 (the field, the graph, and how its arrows look)
    direction: Callable[[float, float], Point | None],
    viewport: Viewport,
    steps: int,
    stroke: Stroke,
    *,
    heads: bool,
    unit: bool = True,
) -> list[Segments]:
    """The field: `steps` arrows (or plain lines) across and as far apart down, each centred on
    its place; none where the direction is undefined or zero. All are one length on the screen,
    or without `unit` in step with how fast the point there moves (check 7, BF1; check 8, CO8)."""
    window, width, height = viewport.window, viewport.width, viewport.height
    space = width / steps
    x_scale = width / (window.x_max - window.x_min)
    y_scale = height / (window.y_max - window.y_min)
    found_at: list[tuple[Point, Point, float]] = []  # the place, the way on the screen, the speed
    rows = max(1, round(height / space))
    for row in range(rows):
        for column in range(steps):
            px, py = (column + 0.5) * space, (row + 0.5) * height / rows
            found = direction(window.x_min + px / x_scale, window.y_max - py / y_scale)
            if found is None:
                continue
            across, down = found[0] * x_scale, -found[1] * y_scale
            length = math.hypot(across, down)
            if length == 0 or not math.isfinite(length):
                continue
            found_at.append(((px, py), (across / length, down / length), math.hypot(*found)))
    speeds = sorted(speed for _, _, speed in found_at)
    usual = speeds[int(_USUAL * (len(speeds) - 1))] if speeds else 1.0
    fast = min(speeds[-1], _RUNAWAY * usual) if speeds else 1.0
    points: list[Point] = []
    for (px, py), (ux, uy), speed in found_at:
        share = _LENGTH if unit else _LONGEST * min(speed / fast, 1.0)
        half = share * space / 2
        tip = (px + ux * half, py + uy * half)
        points += [(px - ux * half, py - uy * half), tip]
        if heads:
            back = 2 * half * _HEAD
            for side in (0.5, -0.5):
                corner = (tip[0] - back * (ux + side * uy), tip[1] - back * (uy - side * ux))
                points += [tip, corner]
    return [Segments(tuple(points), stroke)] if points else []


def curve(points: Sequence[Point], viewport: Viewport, stroke: Stroke) -> list[Polyline]:
    """A solution's points joined, in pieces where it goes well out of the window and back."""
    window, width, height = viewport.window, viewport.width, viewport.height

    def inside(x: float, y: float) -> bool:
        return (
            -_BEYOND * width <= x <= (1 + _BEYOND) * width
            and -_BEYOND * height <= y <= (1 + _BEYOND) * height
        )

    pieces: list[list[Point]] = [[]]
    previous: Point | None = None
    for x, y in points:
        here = window.to_screen(x, y, width, height)
        if inside(*here):
            if not pieces[-1] and previous is not None:  # coming back in
                pieces[-1].append(_towards(here, previous, inside))
            pieces[-1].append(here)
        elif pieces[-1]:
            pieces[-1].append(_towards(pieces[-1][-1], here, inside))
            pieces.append([])
        previous = here
    return [Polyline(tuple(piece), stroke) for piece in pieces if len(piece) > 1]


def _towards(near: Point, far: Point, inside: Callable[[float, float], bool]) -> Point:
    """The last point still inside on the way from `near` to `far`."""
    low, high = 0.0, 1.0
    for _ in range(24):
        middle = (low + high) / 2
        x, y = (n + middle * (f - n) for n, f in zip(near, far, strict=True))
        low, high = (middle, high) if inside(x, y) else (low, middle)
    return near[0] + low * (far[0] - near[0]), near[1] + low * (far[1] - near[1])


def window_of(editor: Editor) -> Window:
    return Window(*editor.window)
