"""The ClassPad's Graph & Table application, as a model (SDD-16 section 5; slice 8e).

The Graph Editor's first sheet: `y1` to `y20`, each a `y=` expression in x that is drawn when
ticked. An entry is defined on the engine (`graph_compile`), so `y1(2.5)` works in Main as on
the device. The engine sends back a checked math source for each, which is compiled here for
drawing (`cassim.graph`). The View Window starts at x from -7.7 to 7.7 and y from -4.6 to 4.6,
both with scale 1 and a dot of 0.05, and tθ from 0 to 2π in steps of π/60 (emulator check 2,
row I0). The axes have a mark at every scale step.

Still to come: the other sheets and types (r=, parametric, x=, inequalities), which will use tθ.
Nothing here imports Flet.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from cassim.core.compat.math_source import compile_math_source
from cassim.graph.sampling import (
    CompiledFunction,
    Viewport,
    Window,
    sample_function,
    tick_values,
)
from cassim.graph.scene import Layer, Polyline, Scene, Segments, Shape, Stroke

SHEET_SIZE = 20
DEFAULT_WINDOW = Window(-7.7, 7.7, -4.6, 4.6)  # the half-screen window (check 2, row I0)
DEFAULT_THETA = (0.0, 2 * math.pi, math.pi / 60)  # tθ min, max and step (check 2, row I0)
_CURVE_COLOURS = 5  # y1 to y5 blue, red, green, magenta, black; y6 is blue again
_TICK = 3.0  # px: half a scale mark's length
_MOST_UNITS = 60  # a mark at every unit up to this many across; beyond, automatic ticks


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


@dataclass
class GraphFunction:
    """One line of the Graph Editor: `name` (y1…), its expression, and whether it is drawn.
    `source` is the engine's checked math source once defined; `error` says why it is not."""

    name: str
    expression: str = ""
    checked: bool = True
    source: str | None = None
    error: str = ""
    compiled: CompiledFunction | None = field(default=None, repr=False, compare=False)

    def define(self, source: str | None, error: str | None) -> None:
        """Take the engine's reply for this entry."""
        self.source, self.error = source, error or ""
        self.compiled = (
            None if source is None else CompiledFunction(source, compile_math_source(source))
        )

    def clear(self) -> None:
        self.expression, self.source, self.error, self.compiled = "", None, "", None


@dataclass
class GraphTable:
    """The Graph Editor's entries and the View Window."""

    functions: list[GraphFunction] = field(
        default_factory=lambda: [GraphFunction(f"y{n}") for n in range(1, SHEET_SIZE + 1)]
    )
    window: Window = DEFAULT_WINDOW
    scales: Scales = DEFAULT_SCALES
    theta: tuple[float, float, float] = DEFAULT_THETA

    def named(self, name: str) -> GraphFunction:
        found = next((f for f in self.functions if f.name == name), None)
        if found is None:
            msg = f"no Graph Editor entry named {name!r}"
            raise KeyError(msg)
        return found

    def drawn(self) -> list[tuple[int, GraphFunction]]:
        """The entries drawn, with their place in the editor (which picks the colour)."""
        return [
            (index, f)
            for index, f in enumerate(self.functions)
            if f.checked and f.compiled is not None
        ]

    def entries(self) -> list[dict[str, object]]:
        """The entries that hold an expression, for a document."""
        return [
            {"name": f.name, "expression": f.expression, "checked": f.checked}
            for f in self.functions
            if f.expression
        ]

    def scene(self, width: float, height: float, chosen: str | None = None) -> Scene:
        """The graph screen: the axes with a mark at each scale step, then the curves. `chosen`
        is a graph G-Solve offers to pick: it is drawn in the pick colour [TBC: the device
        recolours it; which colour is our choice]."""
        viewport = Viewport(self.window, width, height)
        curves: list[Shape] = []
        for index, function in self.drawn():
            compiled = function.compiled
            assert compiled is not None  # drawn() keeps only compiled entries
            colour = "chosen" if function.name == chosen else curve_colour(index)
            stroke = Stroke(colour, 3 if function.name == chosen else 2)
            curves.extend(sample_function(compiled, viewport, stroke=stroke))
        layers = (axes(viewport, self.scales), Layer("curves", tuple(curves)))
        return Scene(width, height, layers)


def curve_colour(index: int) -> str:
    """The scene colour of the editor's line `index` (y1 is 0)."""
    return f"curve{index % _CURVE_COLOURS + 1}"


def axes(viewport: Viewport, scales: Scales = DEFAULT_SCALES) -> Layer:
    """The x and y axes where they are in the window, each with a mark at every scale step."""
    window, width, height = viewport.window, viewport.width, viewport.height
    shapes: list[Shape] = []
    stroke = Stroke("axis", 1)
    origin_x, origin_y = window.to_screen(0, 0, width, height)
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
    return Layer("axes", tuple(shapes))


def _units(low: float, high: float, scale: float = 1.0) -> list[float]:
    """The multiples of `scale` between `low` and `high`, or the automatic ticks when there
    would be too many to see."""
    if (high - low) / scale > _MOST_UNITS:
        return [t for t in tick_values(low, high) if t != 0]
    first, last = math.ceil(low / scale - 1e-9), math.floor(high / scale + 1e-9)
    return [n * scale for n in range(first, last + 1) if n != 0]
