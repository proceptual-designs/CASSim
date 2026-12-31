"""The ClassPad's Graph & Table application, as a model (SDD-16 section 5; slice 8e).

The Graph Editor's first sheet: `y1` to `y20`, each a `y=` expression in x that is drawn when
ticked. An entry is defined on the engine (`graph_compile`), so `y1(2.5)` works in Main as on
the device. The engine sends back a checked math source for each, which is compiled here for
drawing (`cassim.graph`). The View Window starts at x from -7.7 to 7.7 and y from -4.6 to 4.6,
both with scale 1 and a dot of 0.05, and tθ from 0 to 2π in steps of π/60 (emulator check 2,
row I0). The axes have a mark at every scale step, and Graph Format's Labels (on by default,
user's guide p. 36) puts `x` and `y` at their ends and `O` by the origin.

Each entry has a line style and a colour, set from its style area in the Graph Editor (Style
Settings: Graph Plot and Line Color, user's guide p. 98); the colour is its place's until one is
chosen. The line types and colours are in the device's order (check 3, O2).

A line's type (the ▼ beside `y=`; check 4, P12) changes its label and what it draws: `r=` a
polar graph in θ from tθ min to tθ max, `xt=` a parametric one (with its `yt` in `expression2`)
over the same range, `x=` x as a function of y, and `y>` `y<` `y≥` `y≤` the region above or below
y = f(x), shaded pale in the line's colour with the boundary dotted for a strict one. Still to
come: the other sheets. `y◆` shades between two functions (`shade`).
The x inequalities shade right or left of x = f(y).
Nothing here imports Flet.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from cassim.core.compat.math_source import compile_math_source
from cassim.core.settings import Angle
from cassim.graph.implicit import traced_fills
from cassim.graph.sampling import (
    CompiledFunction,
    Viewport,
    Window,
    sample_function,
    sample_traced,
    tick_values,
)
from cassim.graph.scene import (
    Align,
    Dots,
    Fill,
    Label,
    Layer,
    Marker,
    Polyline,
    Scene,
    Segments,
    Shape,
    Stroke,
)

SHEET_SIZE = 20
SHEET_NAMES = tuple(f"Sheet{n}" for n in range(1, 6))  # the Graph Editor's (check 6 AV13)
SHEET_NAME_LENGTH = 20  # [TBC: the device's longest]
DEFAULT_WINDOW = Window(-7.7, 7.7, -4.6, 4.6)  # the half-screen window (check 2, row I0)
DEFAULT_THETA = (0.0, 2 * math.pi, math.pi / 60)  # tθ min, max and step (check 2, row I0)


def theta_in(theta: tuple[float, float, float], angle: Angle) -> tuple[float, float, float]:
    """tθ's range, a default one put in the angle unit now used: one turn, 0 to 360 by 3 in
    Degree [TBC: the device's own defaults there]."""
    usual = {each: (0.0, 2 * each.half_turn, each.half_turn / 60) for each in Angle}
    return usual[angle] if theta in usual.values() else theta


_CURVE_COLOURS = 5  # y1 to y5 blue, red, green, magenta, black; y6 is blue again
# Style Settings' Graph Plot Type and Color Settings, in the device's order (check 3, O2). The
# device's Color Settings also lists White, Auto and Clear, greyed for a y= line (`GREY_COLOURS`).
# A colour's scene name is `curveN`: the five a place gives first, in its order, then cyan and
# yellow.
NORMAL = "Normal"
DOT = "Dot Plot Type"
STYLES = (NORMAL, "Thick", "Broken Thick", DOT, "Thin")
OLD_STYLES = {"Dot": DOT}  # a document saved before check 3 named it so
COLOURS = ("Black", "Blue", "Red", "Magenta", "Green", "Cyan", "Yellow")
GREY_COLOURS = ("White", "Auto", "Clear")
_COLOUR_KEYS = {
    "Blue": "curve1",
    "Red": "curve2",
    "Green": "curve3",
    "Magenta": "curve4",
    "Black": "curve5",
    "Cyan": "curve6",
    "Yellow": "curve7",
}
# Each style's width and its dashes (on, off) in pixels, about a screen dot each: Broken Thick
# repeats every 9 dots, 6 drawn and 3 not; Dot Plot Type is 3×3 squares every 6 dots (check 4,
# P4, measured on y = x)
_STROKES: dict[str, tuple[float, tuple[float, ...]]] = {
    NORMAL: (2.0, ()),
    "Thick": (4.0, ()),
    "Thin": (1.0, ()),
    "Broken Thick": (4.0, (6.0, 3.0)),
    DOT: (3.0, (3.0, 3.0)),
}
_TICK = 3.0  # px: half a scale mark's length
_MOST_UNITS = 60  # a mark at every unit up to this many across; beyond, automatic ticks
# no grid at all with more scale steps than this across or up: none at x −20…20 (40 steps),
# one at the default's 15.4 (check 5 P26) [TBC] the limit between them
_MOST_GRID_UNITS = 30
# Graph Format's Axes (On, Off, Number) and Grid (Off, On: dots, Line); the device starts with
# numbers on the axes and grid lines (check 3, O14)
AXES_ON, AXES_OFF, AXES_NUMBER = "on", "off", "number"
GRID_OFF, GRID_DOTS, GRID_LINE = "off", "on", "line"
# Graph Format's Inequality Plot: Union shades each inequality's region (the device's start,
# check 3, O13); Intersection shades only where every drawn inequality holds (user's guide p. 99)
UNION, INTERSECTION = "union", "intersection"
# Numbers on an axis before only the end ones are written, at x −10…10 for one (check 6 AP39;
# the limit between that and the default window's 14 is a guess)
_MOST_NUMBERS = 16
# The end ones are the outermost with room on the screen: how far in from the axis's low and
# high ends they must be, as parts of its length. They fit every window seen: x ±10 writes −9
# and 9, ±20 −18 and 18, ±30 −27 and 28, and y ±20 −18 and 19 (check 5 P26, check 6 AP39)
_ROOM_ACROSS = (0.04, 0.03)
_ROOM_UP = (0.04, 0.02)
_GRID_WIDTH = 1.0  # px: a grid line's; the device's is about 2 dots (Simon, 2026-12-31)
_GRID_DOT = 2.0  # px: a grid dot's side (check 4, P13)
GRID_COLOUR = "graph_grid"  # the scene colour of the grid's lines: cyan (P13), but faint
GRID_DOT_COLOUR = "graph_grid_dots"  # and of its dots: small, so in full colour


@dataclass(frozen=True)
class GraphFormat:
    """Graph Format's settings that change the drawing: Labels (the axes' names), Axes and
    Grid, as the device starts (check 3, O14)."""

    labels: bool = True
    axes: str = AXES_NUMBER
    grid: str = GRID_LINE
    inequality: str = UNION


START_FORMAT = GraphFormat()  # as the device starts
PLAIN_FORMAT = GraphFormat(labels=False, axes=AXES_ON, grid=GRID_OFF)  # axes and their marks only


@dataclass(frozen=True)
class Scales:
    """View Window's x and y scales: the distance between the axes' marks."""

    x: float = 1.0
    y: float = 1.0

    def __post_init__(self) -> None:
        if not (self.x > 0 and self.y > 0 and math.isfinite(self.x) and math.isfinite(self.y)):
            msg = "the scales must be more than 0"
            raise ValueError(msg)


DEFAULT_SCALES = Scales()

# The line types CASSim draws (the palette's others are greyed), with each one's label (the
# name's letters before the number), its expression's variable, and its relation if it is an
# inequality (check 4, P12)
Y_TYPE, POLAR, PARAMETRIC, X_TYPE = "y=", "r=", "xt=", "x="
INEQUALITIES = ("y>", "y<", "y≥", "y≤", "x>", "x<", "x≥", "x≤")
SHADE = "y◆"  # the region between two functions (`shade`)
_STRICT = ("y>", "y<", "x>", "x<")
_TYPES: dict[str, tuple[str, str]] = {
    Y_TYPE: ("y", "x"),
    POLAR: ("r", "θ"),
    PARAMETRIC: ("xt", "t"),
    X_TYPE: ("x", "y"),
    SHADE: ("y", "x"),
    **{kind: (kind[0], "x" if kind[0] == "y" else "y") for kind in INEQUALITIES},
}
TYPES = tuple(_TYPES)
_SHADE = 0.25  # an inequality's shading: the line's colour, pale


type Bounds = tuple[float, float]
EVERYWHERE: Bounds = (-math.inf, math.inf)


@dataclass
class GraphFunction:
    """One line of the Graph Editor: `name` (y1…), its expression, and whether it is drawn.
    `source` is the engine's checked math source once defined; `error` says why it is not."""

    name: str
    expression: str = ""
    checked: bool = True
    style: str = NORMAL  # Style Settings' Graph Plot (`STYLES`)
    colour: str = ""  # its Line Color (`COLOURS`); "" is the colour of its place
    source: str | None = None
    error: str = ""
    compiled: CompiledFunction | None = field(default=None, repr=False, compare=False)
    kind: str = Y_TYPE  # its line type (`TYPES`)
    expression2: str = ""  # a parametric line's yt
    source2: str | None = None
    compiled2: CompiledFunction | None = field(default=None, repr=False, compare=False)
    bounds: Bounds = EVERYWHERE  # a `y◆` line's x from and to

    @property
    def second_needed(self) -> bool:
        """A line of two functions: xt and yt, or a shaded region's lower and upper."""
        return self.kind in (PARAMETRIC, SHADE)

    @property
    def number(self) -> str:
        return self.name.lstrip("y")

    @property
    def label(self) -> str:
        """The name the editor shows and the engine knows: `y6`, `r6`, `xt7`, `x8`."""
        return _TYPES.get(self.kind, _TYPES[Y_TYPE])[0] + self.number

    @property
    def label2(self) -> str:
        """A parametric line's second name: `yt7`."""
        return f"yt{self.number}"

    @property
    def variable(self) -> str:
        """The variable its expression is in: x, θ, t or y."""
        return _TYPES.get(self.kind, _TYPES[Y_TYPE])[1]

    @property
    def of_x(self) -> bool:
        """A `y=` line: most of G-Solve and Sketch work on these only (`traced`)."""
        return self.kind == Y_TYPE

    def define(self, source: str | None, error: str | None) -> None:
        """Take the engine's reply for this entry."""
        self.source, self.error = source, error or ""
        self.compiled = (
            None if source is None else CompiledFunction(source, compile_math_source(source))
        )

    def define2(self, source: str | None, error: str | None) -> None:
        """Take the engine's reply for a parametric line's yt."""
        self.source2 = source
        if error:
            self.error = error
        self.compiled2 = (
            None if source is None else CompiledFunction(source, compile_math_source(source))
        )

    @property
    def ready(self) -> bool:
        """Defined well enough to draw: a parametric line needs both its parts."""
        return self.compiled is not None and (not self.second_needed or self.compiled2 is not None)

    def clear(self) -> None:
        self.expression, self.source, self.error, self.compiled = "", None, "", None
        self.expression2, self.source2, self.compiled2 = "", None, None
        self.bounds = EVERYWHERE

    def stroke(self, colour: str) -> Stroke:
        """How the line is drawn in its style, in the scene colour `colour`; a strict
        inequality's boundary is dotted (check 4, P12)."""
        if self.kind in _STRICT:
            return Stroke(colour, _STROKES[NORMAL][0], dotted=True, pattern=(2.0, 2.0))
        width, pattern = _STROKES.get(self.style, _STROKES[NORMAL])
        return Stroke(colour, width, dashed=self.style == "Broken Thick", pattern=pattern)


@dataclass
class GraphTable:
    """The Graph Editor's entries, on five sheets, and the View Window."""

    functions: list[GraphFunction] = field(
        default_factory=lambda: [
            GraphFunction(f"y{n}") for n in range(1, SHEET_SIZE * len(SHEET_NAMES) + 1)
        ]
    )
    sheet: int = 0  # the sheet in front: the one shown, and the only one drawn
    sheet_names: list[str] = field(default_factory=lambda: list(SHEET_NAMES))
    window: Window = DEFAULT_WINDOW
    scales: Scales = DEFAULT_SCALES
    theta: tuple[float, float, float] = DEFAULT_THETA
    # The graphs as last drawn, by name: EXE in the Graph Editor stores a line without drawing
    # it, and View Window's OK draws the axes again but not a new line; the draw button does
    # (check 3, O16; tutorials check CT17). None: every drawn() entry, as it is now.
    picture: dict[str, CompiledFunction] | None = field(default=None, repr=False, compare=False)
    picture2: dict[str, tuple[str, CompiledFunction | None]] = field(
        default_factory=dict, repr=False, compare=False
    )  # each graph's type and a parametric one's yt, as last drawn
    picture_bounds: dict[str, Bounds] = field(default_factory=dict, repr=False, compare=False)
    # The entries the engine has not answered for yet, with how many times each was sent, and
    # those that were so when the graphs were last drawn
    waiting: dict[str, int] = field(default_factory=dict, repr=False, compare=False)
    due: dict[str, int] = field(default_factory=dict, repr=False, compare=False)
    # G-Plot's: a table's rows as points for each graph, shown till the graphs are drawn again
    points: dict[str, list[tuple[float, float]]] | None = field(
        default=None, repr=False, compare=False
    )

    @property
    def front(self) -> list[GraphFunction]:
        """The entries of the sheet in front."""
        return self.functions[self.sheet * SHEET_SIZE : (self.sheet + 1) * SHEET_SIZE]

    def sheet_of(self, name: str) -> int:
        """The sheet entry `name` is on."""
        return self.functions.index(self.named(name)) // SHEET_SIZE

    def named(self, name: str) -> GraphFunction:
        found = next((f for f in self.functions if f.name == name), None)
        if found is None:
            msg = f"no Graph Editor entry named {name!r}"
            raise KeyError(msg)
        return found

    def drawn(self) -> list[tuple[int, GraphFunction]]:
        """The `y=` entries drawn, with their place in the editor (which picks the colour):
        those most of G-Solve and Sketch work on."""
        return [(index, f) for index, f in self.plotted() if f.of_x]

    def plotted(self) -> list[tuple[int, GraphFunction]]:
        """Every entry drawn, of any type: the front sheet's."""
        return [(index, f) for index, f in enumerate(self.front) if f.checked and f.ready]

    def draw(self) -> None:
        """Draw the graphs as the Graph Editor has them now (the draw button)."""
        self.points = None
        self.picture = {f.name: f.compiled for _, f in self.plotted() if f.compiled is not None}
        self.picture2 = {f.name: (f.kind, f.compiled2) for _, f in self.plotted()}
        self.picture_bounds = {f.name: f.bounds for _, f in self.plotted()}
        self.due = dict(self.waiting)  # an entry sent after this waits for the next draw

    def blank(self) -> None:
        """Nothing drawn until the next draw, whatever the engine still has to answer."""
        self.picture, self.points = {}, None
        self.due.clear()

    def expect(self, name: str) -> None:
        """Entry `name` has gone to the engine."""
        self.waiting[name] = self.waiting.get(name, 0) + 1

    def arrived(self, name: str) -> None:
        """The engine has answered for `name`. Graphs drawn meanwhile have it as it was before:
        it is put in them now (drawn straight after EXE, a line never appeared, 2026-12-31)."""
        left = self.waiting.pop(name, 0) - 1
        if left > 0:  # entered again since
            self.waiting[name] = left
        if name not in self.due:
            return
        self.due[name] -= 1
        if self.due[name] <= 0:  # the last of those sent before the graphs were drawn
            del self.due[name]
            if self.picture is not None:
                self._draw_again(self.picture, self.named(name))

    def _draw_again(self, picture: dict[str, CompiledFunction], function: GraphFunction) -> None:
        name = function.name
        if function.compiled is None or all(f is not function for _, f in self.plotted()):
            for drawn in (picture, self.picture2, self.picture_bounds):
                drawn.pop(name, None)
            return
        picture[name] = function.compiled
        self.picture2[name] = (function.kind, function.compiled2)
        self.picture_bounds[name] = function.bounds

    def shown(self) -> list[tuple[str, CompiledFunction]]:
        """The graphs on the screen, in the editor's order: the picture last drawn."""
        if self.picture is None:
            return [(f.name, f.compiled) for _, f in self.plotted() if f.compiled is not None]
        picture = self.picture
        return [(f.name, picture[f.name]) for f in self.functions if f.name in picture]

    def _shown_as(self, name: str) -> tuple[str, CompiledFunction | None]:
        """A graph's type and second part as last drawn."""
        if self.picture is None:
            function = self.named(name)
            return function.kind, function.compiled2
        return self.picture2.get(name, (Y_TYPE, None))

    def colour(self, name: str) -> str:
        """The scene colour of entry `name`: its own Line Color, or its place's."""
        index = next(i for i, f in enumerate(self.functions) if f.name == name)
        function = self.functions[index]
        return _COLOUR_KEYS.get(function.colour) or curve_colour(index)

    def colour_name(self, name: str) -> str:
        """Entry `name`'s Line Color as Style Settings names it (`Blue`)."""
        key = self.colour(name)
        return next(colour for colour, k in _COLOUR_KEYS.items() if k == key)

    def entries(self) -> list[dict[str, object]]:
        """The entries that hold an expression, for a document."""
        return [
            {"name": f.name, "expression": f.expression, "checked": f.checked}
            for f in self.functions
            if f.expression
        ]

    def scene(  # noqa: PLR0913
        self,
        width: float,
        height: float,
        chosen: str | None = None,
        *,
        look: GraphFormat = START_FORMAT,
        label_size: float = 12.0,
        angle: Angle = Angle.RADIAN,
    ) -> Scene:
        """The graph screen: the grid and the axes with a mark at each scale step, drawn as
        Graph Format (`look`) says, then the curves in their styles and colours. `chosen` is a
        graph G-Solve offers to pick: it is drawn in the pick colour, yellow, in its own style
        (check 3, N4; the device also makes it flash, which CASSim does not)."""
        viewport = Viewport(self.window, width, height)
        curves: list[Shape] = []
        regions = [
            (kind, compiled, self.colour(name))
            for name, compiled in self.shown()
            if (kind := self._shown_as(name)[0]) in INEQUALITIES
        ]
        overlap = look.inequality == INTERSECTION and len(regions) > 1
        if overlap:  # only where every inequality holds, in the last one's colour
            curves.extend(_intersection(regions, viewport))
        for name, compiled in self.shown():
            function = self.named(name)
            colour = "chosen" if function.name == chosen else self.colour(function.name)
            stroke = function.stroke(colour)
            kind, second = self._shown_as(name)
            if kind == POLAR:
                curves.extend(_polar(compiled, viewport, self.theta, stroke, angle))
            elif kind == PARAMETRIC and second is not None:
                curves.extend(_parametric(compiled, second, viewport, self.theta, stroke))
            elif kind == SHADE and second is not None:
                kept = self.picture_bounds if self.picture is not None else {}
                bounds = kept.get(name, function.bounds)
                curves.extend(_between(compiled, second, bounds, viewport, colour))
            elif kind == X_TYPE:
                curves.extend(_of_y(compiled, viewport, stroke))
            elif kind in INEQUALITIES and kind[0] == "x":
                lines = tuple(_of_y(compiled, viewport, stroke))
                if not overlap:
                    curves.extend(_shaded_across(compiled, viewport, kind, colour))
                curves.extend(lines)
            elif kind in INEQUALITIES:
                lines = sample_function(compiled, viewport, stroke=stroke)
                if not overlap:
                    curves.extend(_shaded(compiled, viewport, kind, colour))
                curves.extend(lines)
            else:
                curves.extend(sample_function(compiled, viewport, stroke=stroke))
        if self.points is not None:
            curves = [
                Dots(tuple(self.window.to_screen(x, y, width, height) for x, y in points),
                     self.colour(name), 7.0, Marker.SQUARE)
                for name, points in self.points.items()
            ]  # fmt: skip
        axes_layer = axes(viewport, self.scales, look=look, label_size=label_size)
        layers = (axes_layer, Layer("curves", tuple(curves)))
        return Scene(width, height, layers)


def _polar(
    r: CompiledFunction,
    viewport: Viewport,
    theta: tuple[float, float, float],
    stroke: Stroke,
    angle: Angle,
) -> list[Polyline]:
    unit = math.pi / angle.half_turn

    def point(t: float) -> tuple[float, float]:
        radius = float(r(t))
        return radius * math.cos(t * unit), radius * math.sin(t * unit)

    return sample_traced(point, viewport, theta, stroke)


def _parametric(
    xt: CompiledFunction,
    yt: CompiledFunction,
    viewport: Viewport,
    theta: tuple[float, float, float],
    stroke: Stroke,
) -> list[Polyline]:
    return sample_traced(lambda t: (float(xt(t)), float(yt(t))), viewport, theta, stroke)


def _of_y(function: CompiledFunction, viewport: Viewport, stroke: Stroke) -> list[Polyline]:
    """x = f(y): sampled as y = f(x) with the axes swapped, then turned back."""
    window, width, height = viewport.window, viewport.width, viewport.height
    swapped = Viewport(
        Window(window.y_min, window.y_max, window.x_min, window.x_max), height, width
    )
    lines = sample_function(function, swapped, stroke=stroke)
    return [
        Polyline(tuple((width - sy, height - sx) for sx, sy in line.points), line.stroke)
        for line in lines
    ]


def _shaded(function: CompiledFunction, viewport: Viewport, kind: str, colour: str) -> list[Fill]:
    """An inequality's region: from its boundary up to the screen's top (y> y≥) or down to its
    bottom (y< y≤), pale in the line's colour. Filled column by column with the boundary held
    to the screen, so a column whose boundary is far off screen is all shaded or not at all:
    y1<x² is shaded right across the default window (batch review)."""
    return _column_fills(function, viewport, above=kind in ("y>", "y≥"), colour=colour)


def _between(
    lower: CompiledFunction,
    upper: CompiledFunction,
    bounds: Bounds,
    viewport: Viewport,
    colour: str,
) -> list[Fill]:
    """A `y◆` line: the region between two functions over its bounds, pale and with no outline
    (check 6, AV8); where either is undefined it breaks."""
    window, width, height = viewport.window, viewport.width, viewport.height
    low, high = max(bounds[0], window.x_min), min(bounds[1], window.x_max)
    if low >= high:
        return []
    fills: list[Fill] = []
    run: list[tuple[tuple[float, float], tuple[float, float]]] = []

    def close() -> None:
        if len(run) >= 2:  # noqa: PLR2004 (a region needs two columns)
            edge = [first for first, _ in run] + [last for _, last in reversed(run)]
            fills.append(Fill(tuple(edge), colour, _SHADE))
        run.clear()

    columns = max(2, math.ceil(width * (high - low) / (window.x_max - window.x_min)))
    for column in range(columns + 1):
        x = low + (high - low) * column / columns
        ends = _value(lower, x), _value(upper, x)
        if not all(math.isfinite(y) for y in ends):
            close()
            continue
        first, last = (
            window.to_screen(x, min(max(y, window.y_min), window.y_max), width, height)
            for y in ends
        )
        run.append((first, last))
    close()
    return fills


def _shaded_across(
    function: CompiledFunction, viewport: Viewport, kind: str, colour: str
) -> list[Fill]:
    """An x inequality's region: right of x = f(y) to the screen's edge (x> x≥) or left of it
    (x< x≤), pale in the line's colour: shaded as a y inequality with the axes swapped."""
    window, width, height = viewport.window, viewport.width, viewport.height
    swapped = Viewport(
        Window(window.y_min, window.y_max, window.x_min, window.x_max), height, width
    )
    fills = _column_fills(function, swapped, above=kind in ("x>", "x≥"), colour=colour)
    return [
        Fill(tuple((width - sy, height - sx) for sx, sy in fill.points), fill.colour, fill.opacity)
        for fill in fills
    ]


Span = tuple[float, float]  # a stretch of a screen column, top to bottom


def _value(function: CompiledFunction, at: float) -> float:
    try:
        return float(function(at))
    except ArithmeticError, ValueError, TypeError:
        return math.nan


def _meet(spans: list[Span], others: list[Span]) -> list[Span]:
    """Where two sets of stretches of a column overlap."""
    return [
        (max(top, other_top), min(bottom, other_bottom))
        for top, bottom in spans
        for other_top, other_bottom in others
        if max(top, other_top) < min(bottom, other_bottom)
    ]


def _rows_where(holds: list[bool], row_height: float) -> list[Span]:
    """The stretches of a column made of the rows where `holds`."""
    spans: list[Span] = []
    start: int | None = None
    for row, flag in enumerate([*holds, False]):
        if flag and start is None:
            start = row
        elif not flag and start is not None:
            spans.append((start * row_height, row * row_height))
            start = None
    return spans


def _intersection(
    regions: list[tuple[str, CompiledFunction, str]], viewport: Viewport
) -> list[Fill]:
    """Inequality Plot ▸ Intersection: the part of the screen where every inequality holds,
    found column by column, pale in the last inequality's colour (the colour is a guess)."""
    window, width, height = viewport.window, viewport.width, viewport.height
    rows = max(1, math.ceil(height))
    row_height = height / rows
    row_ys = [window.y_max - (window.y_max - window.y_min) * (r + 0.5) / rows for r in range(rows)]
    across = [  # each x inequality's boundary, as a screen x for every row
        (kind, [window.to_screen(_value(f, y), y, width, height)[0] for y in row_ys])
        for kind, f, _ in regions
        if kind[0] == "x"
    ]
    columns = max(1, math.ceil(width))
    found: list[tuple[float, list[Span]]] = []
    for column in range(columns + 1):
        sx = width * column / columns
        x = window.x_min + (window.x_max - window.x_min) * column / columns
        spans: list[Span] = [(0.0, height)]
        for kind, f, _ in regions:
            if kind[0] != "y":
                continue
            y = _value(f, x)
            if not math.isfinite(y):
                spans = []
                break
            sy = min(max(window.to_screen(x, y, width, height)[1], 0.0), height)
            spans = _meet(spans, [(0.0, sy)] if kind in ("y>", "y≥") else [(sy, height)])
        for kind, edges in across:
            right = kind in ("x>", "x≥")
            holds = [math.isfinite(e) and (sx > e if right else sx < e) for e in edges]
            spans = _meet(spans, _rows_where(holds, row_height))
        found.append((sx, spans))
    return _traced_fills(found, regions[-1][2])


def _traced_fills(found: list[tuple[float, list[Span]]], colour: str) -> list[Fill]:
    """Each column's stretches joined into regions (`cassim.graph.implicit.traced_fills`)."""
    return traced_fills(found, colour, _SHADE)


def _column_fills(
    function: CompiledFunction, viewport: Viewport, *, above: bool, colour: str
) -> list[Fill]:
    """The region above (or below) y = f(x), one point a pixel across; an undefined column
    breaks it."""
    window, width, height = viewport.window, viewport.width, viewport.height
    edge = 0.0 if above else height
    fills: list[Fill] = []
    run: list[tuple[float, float]] = []

    def close() -> None:
        if len(run) >= 2:  # noqa: PLR2004 (a region needs two columns)
            fills.append(Fill((*run, (run[-1][0], edge), (run[0][0], edge)), colour, _SHADE))
        run.clear()

    columns = max(1, math.ceil(width))
    for column in range(columns + 1):
        sx = width * column / columns
        x = window.x_min + (window.x_max - window.x_min) * column / columns
        try:
            y = float(function(x))
        except ArithmeticError, ValueError, TypeError:
            y = math.nan
        if not math.isfinite(y):
            close()
            continue
        sy = window.to_screen(x, y, width, height)[1]
        run.append((sx, min(max(sy, 0.0), height)))
    close()
    return fills


def curve_colour(index: int) -> str:
    """The scene colour of the editor's line `index` (y1 is 0)."""
    return f"curve{index % _CURVE_COLOURS + 1}"


def axes(
    viewport: Viewport,
    scales: Scales = DEFAULT_SCALES,
    *,
    look: GraphFormat = PLAIN_FORMAT,
    label_size: float = 12.0,
) -> Layer:
    """The x and y axes where they are in the window, each with a mark at every scale step;
    with Labels, `x` at the right end of the x axis, `y` at the top of the y axis and `O`
    below the origin to its left, as the device draws them (check 2, I0-y1-drawn-default).
    Graph Format's Axes: On, Off, or Number (each mark's value beside it), and its Grid: lines
    or dots at every scale step (check 3, O14)."""
    window, width, height = viewport.window, viewport.width, viewport.height
    labels = look.labels
    shapes: list[Shape] = _grid(viewport, scales, look.grid)
    if look.axes == AXES_OFF:
        if labels:
            shapes.extend(_axis_labels(viewport, label_size))
        return Layer("axes", tuple(shapes))
    stroke = Stroke("axis", 1)
    origin_x, origin_y = window.to_screen(0, 0, width, height)
    if look.axes == AXES_NUMBER:
        shapes.extend(_axis_numbers(viewport, scales, label_size * 0.8))
    if window.y_min <= 0 <= window.y_max:
        shapes.append(Polyline(((0, origin_y), (width, origin_y)), stroke))
        across = [
            window.to_screen(t, 0, width, height)[0]
            for t in _units(window.x_min, window.x_max, scales.x)
        ]
        marks = [p for x in across for p in ((x, origin_y - _TICK), (x, origin_y + _TICK))]
        shapes.append(Segments(tuple(marks), stroke))
    if window.x_min <= 0 <= window.x_max:
        shapes.append(Polyline(((origin_x, 0), (origin_x, height)), stroke))
        up = [
            window.to_screen(0, t, width, height)[1]
            for t in _units(window.y_min, window.y_max, scales.y)
        ]
        marks = [p for y in up for p in ((origin_x - _TICK, y), (origin_x + _TICK, y))]
        shapes.append(Segments(tuple(marks), stroke))
    if labels:
        shapes.extend(_axis_labels(viewport, label_size))
    return Layer("axes", tuple(shapes))


def _grid(viewport: Viewport, scales: Scales, grid: str) -> list[Shape]:
    """Graph Format's Grid: a thin cyan line (Line) or a 2×2 square dot (On) at
    every scale step (check 4, P13), none when the steps are too close (check 5 P26)."""
    if grid not in (GRID_LINE, GRID_DOTS):
        return []
    window, width, height = viewport.window, viewport.width, viewport.height
    if (window.x_max - window.x_min) / scales.x > _MOST_GRID_UNITS or (
        window.y_max - window.y_min
    ) / scales.y > _MOST_GRID_UNITS:
        return []  # too close together: the device draws none (check 5 P26)
    across = [
        window.to_screen(t, 0, width, height)[0]
        for t in _steps(window.x_min, window.x_max, scales.x)
    ]
    up = [
        window.to_screen(0, t, width, height)[1]
        for t in _steps(window.y_min, window.y_max, scales.y)
    ]
    if grid == GRID_LINE:
        lines = [p for x in across for p in ((x, 0.0), (x, height))]
        lines += [p for y in up for p in ((0.0, y), (width, y))]
        return [Segments(tuple(lines), Stroke(GRID_COLOUR, _GRID_WIDTH))] if lines else []
    dots = tuple((x, y) for x in across for y in up)
    return [Dots(dots, GRID_DOT_COLOUR, _GRID_DOT, Marker.SQUARE)] if dots else []


def _axis_numbers(viewport: Viewport, scales: Scales, size: float) -> list[Shape]:
    """Axes Number: each scale mark's value, under the x axis and left of the y axis, where
    the axis is in the window (check 3, O14-labels-on-closeup); with many, only the end
    ones (check 5 P26).
    The first mark below 0 (−1 in the default window) is left out on both axes, where the
    origin's bold `O` sits (check 4, P13)."""
    window, width, height = viewport.window, viewport.width, viewport.height
    origin_x, origin_y = window.to_screen(0, 0, width, height)
    shapes: list[Shape] = []
    if window.y_min <= 0 <= window.y_max:
        marks = _units(window.x_min, window.x_max, scales.x)
        for t in _numbered(marks, scales.x, (window.x_min, window.x_max), _ROOM_ACROSS):
            x = window.to_screen(t, 0, width, height)[0]
            shapes.append(Label(x, origin_y + _TICK + 1, _number(t), size, "axis", Align.CENTRE))
    if window.x_min <= 0 <= window.x_max:
        marks = _units(window.y_min, window.y_max, scales.y)
        for t in _numbered(marks, scales.y, (window.y_min, window.y_max), _ROOM_UP):
            y = window.to_screen(0, t, width, height)[1]
            label = Label(
                origin_x - _TICK - 1, y - size * 0.6, _number(t), size, "axis", Align.RIGHT
            )
            shapes.append(label)
    return shapes


def _numbered(
    marks: list[float], scale: float, ends: tuple[float, float], room: tuple[float, float]
) -> list[float]:
    """The marks that get a number: all but the one a scale step below 0; with more than
    `_MOST_NUMBERS`, only the first and last with `room` before the axis's `ends`."""
    values = [t for t in marks if not math.isclose(t, -scale)]
    if len(values) <= _MOST_NUMBERS:
        return values
    low, high = ends
    first, last = low + room[0] * (high - low), high - room[1] * (high - low)
    inside = [t for t in values if first <= t <= last]
    return [inside[0], inside[-1]] if len(inside) > 1 else inside


def _number(value: float) -> str:
    """A scale mark's value as the device writes it: `−7`, `0.5`."""
    text = f"{value:.10g}"
    return text.replace("-", "−")


def _steps(low: float, high: float, scale: float) -> list[float]:
    """The grid's places: every scale step in the window, 0 too."""
    if (high - low) / scale > _MOST_UNITS:
        return []
    first, last = math.ceil(low / scale - 1e-9), math.floor(high / scale + 1e-9)
    return [n * scale for n in range(first, last + 1)]


def _axis_labels(viewport: Viewport, size: float) -> list[Shape]:
    """The axes' names where their axes show: `x` above the x axis at its right end, `y` right
    of the y axis at its top, `O` below and left of the origin when it is in the window. With
    the y axis off screen `y` stays at the top, at the edge nearer the axis (check 3, O15)."""
    window, width, height = viewport.window, viewport.width, viewport.height
    origin_x, origin_y = window.to_screen(0, 0, width, height)
    across = window.y_min <= 0 <= window.y_max
    up = window.x_min <= 0 <= window.x_max
    gap = size * 0.25
    shapes: list[Shape] = []
    if across:
        shapes.append(Label(width - gap, origin_y - size * 1.2, "x", size, "axis", Align.RIGHT))
    if up:
        shapes.append(Label(origin_x + gap * 2, gap * 0.5, "y", size, "axis"))
    elif window.x_min > 0:  # the y axis is off to the left
        shapes.append(Label(gap * 2, gap * 0.5, "y", size, "axis"))
    else:  # off to the right
        shapes.append(Label(width - gap * 2, gap * 0.5, "y", size, "axis", Align.RIGHT))
    if across and up:
        shapes.append(
            Label(origin_x - gap, origin_y + gap * 0.5, "O", size, "axis", Align.RIGHT, bold=True)
        )
    return shapes


def _units(low: float, high: float, scale: float = 1.0) -> list[float]:
    """The multiples of `scale` between `low` and `high`, or the automatic ticks when there
    would be too many to see."""
    if (high - low) / scale > _MOST_UNITS:
        return [t for t in tick_values(low, high) if t != 0]
    first, last = math.ceil(low / scale - 1e-9), math.floor(high / scale + 1e-9)
    return [n * scale for n in range(first, last + 1) if n != 0]
