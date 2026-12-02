"""The ClassPad's Graph & Table application, as a model (SDD-16 section 5; slice 8e).

The Graph Editor's first sheet: `y1` to `y20`, each a `y=` expression in x that is drawn when
ticked. An entry is defined on the engine (`graph_compile`), so `y1(2.5)` works in Main as on
the device. The engine sends back a checked math source for each, which is compiled here for
drawing (`cassim.graph`). The View Window starts at x from -7.7 to 7.7 and y from -4.6 to 4.6,
both with scale 1 ([TBC]: the guide's values for a half screen, to check on the emulator).

Still to come: the other sheets and types (r=, parametric, x=, inequalities), the Table, Trace
and G-Solve. Nothing here imports Flet.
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
DEFAULT_WINDOW = Window(-7.7, 7.7, -4.6, 4.6)  # [TBC] the guide's half-screen window
_CURVE_COLOURS = 5  # y1 to y5 blue, red, green, magenta, black; y6 is blue again
_TICK = 3.0  # px: half a scale mark's length
_MOST_UNITS = 60  # a mark at every unit up to this many across; beyond, automatic ticks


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

    def scene(self, width: float, height: float) -> Scene:
        """The graph screen: the axes with a mark at each scale step, then the curves."""
        viewport = Viewport(self.window, width, height)
        curves: list[Shape] = []
        for index, function in self.drawn():
            compiled = function.compiled
            assert compiled is not None  # drawn() keeps only compiled entries
            stroke = Stroke(f"curve{index % _CURVE_COLOURS + 1}", 2)
            curves.extend(sample_function(compiled, viewport, stroke=stroke))
        return Scene(width, height, (axes(viewport), Layer("curves", tuple(curves))))


def axes(viewport: Viewport) -> Layer:
    """The x and y axes where they are in the window, each with a mark at every whole unit."""
    window, width, height = viewport.window, viewport.width, viewport.height
    shapes: list[Shape] = []
    stroke = Stroke("axis", 1)
    origin_x, origin_y = window.to_screen(0, 0, width, height)
    if window.y_min <= 0 <= window.y_max:
        shapes.append(Polyline(((0, origin_y), (width, origin_y)), stroke))
        across = [
            window.to_screen(t, 0, width, height)[0] for t in _units(window.x_min, window.x_max)
        ]
        marks = [p for x in across for p in ((x, origin_y - _TICK), (x, origin_y + _TICK))]
        shapes.append(Segments(tuple(marks), stroke))
    if window.x_min <= 0 <= window.x_max:
        shapes.append(Polyline(((origin_x, 0), (origin_x, height)), stroke))
        up = [window.to_screen(0, t, width, height)[1] for t in _units(window.y_min, window.y_max)]
        marks = [p for y in up for p in ((origin_x - _TICK, y), (origin_x + _TICK, y))]
        shapes.append(Segments(tuple(marks), stroke))
    return Layer("axes", tuple(shapes))


def _units(low: float, high: float) -> list[float]:
    """The whole units between `low` and `high` (scale 1), or the automatic ticks when there
    would be too many to see."""
    if high - low > _MOST_UNITS:
        return [t for t in tick_values(low, high) if t != 0]
    return [float(n) for n in range(math.ceil(low), math.floor(high) + 1) if n != 0]
