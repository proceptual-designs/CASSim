"""The Sequence application's cobweb diagram (UG 6-2): `y = f(x)` for the recursion
`aₙ₊₁ = f(aₙ)`, the line y = x, and the steps between them from the first term.

From the emulator (check 6 AX8): there is no dialog, the View Window is used as it stands, the
pointer starts on the x-axis at the first term, and each EXE draws one stroke, up or down to the
curve and then across to y = x. For `aₙ₊₁=0.5aₙ+2` with a₀=1: (1, 0), (1, 2.5), (2.5, 2.5),
(2.5, 3.25)… Every ticked line is drawn, each from its own first term, and ▲ ▼ take the pointer
to another; a formula that uses n or another sequence is refused, and the window does not follow
the pointer (check 7, BD1). Nothing here imports Flet or SymPy.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from cassim.devices.classpad.graph_table import Scales, axes
from cassim.devices.classpad.sequence_editor import (
    BAD_TERM,
    COUNT,
    NAMES,
    NO_SEQUENCES,
    RECURSIVE,
    Line,
    SequenceEditor,
)
from cassim.devices.classpad.statistics import box_text
from cassim.graph.sampling import Viewport, Window, sample_function
from cassim.graph.scene import Align, Label, Layer, Polyline, Scene, Segments, Shape, Stroke
from cassim.graph.sequences import web

ONLY_ONE_BACK = "A cobweb diagram needs a recursion from one term: Type ▸ aₙ₊₁"
MOST_STROKES = 500
_ARM = 9.0  # the pointer's cross, in pixels
_FIRST_LOOK = 6  # Zoom Auto shows at least this many strokes


@dataclass
class Cobweb:
    """A diagram and how many of its strokes are drawn."""

    line: Line
    start: float
    strokes: int = 0

    def step(self, value: float) -> float:
        """The term after `value`; raises ValueError where there is none."""
        if self.line.compiled is None:
            raise ValueError(BAD_TERM)
        given = [math.nan] * COUNT  # n and the terms it may not use
        given[1 + 2 * NAMES.index(self.line.name)] = value
        found = float(self.line.compiled(*given))
        if not math.isfinite(found):
            raise ValueError(BAD_TERM)
        return found

    def path(self, strokes: int | None = None) -> list[tuple[float, float]]:
        """The corners from the first term on the x-axis, one more for each stroke; it stops
        early at a term that has none after it."""
        return web(self.step, self.start, self.strokes if strokes is None else strokes)

    def advance(self) -> None:
        """EXE: one more stroke, if there is one."""
        more = min(self.strokes + 1, MOST_STROKES)
        self.strokes = len(self.path(more)) - 1

    def to_fit(self) -> list[tuple[float, float]]:
        """The points Zoom Auto shows."""
        return self.path(max(self.strokes, _FIRST_LOOK))

    def _drawn(self, viewport: Viewport) -> list[Shape]:
        """The curve in the line's colour, and the strokes."""
        paint = f"curve{NAMES.index(self.line.name) + 1}"
        shapes: list[Shape] = [*sample_function(self.step, viewport, stroke=Stroke(paint, 1.5))]
        window, width, height = viewport.window, viewport.width, viewport.height
        screen = tuple(window.to_screen(x, y, width, height) for x, y in self.path())
        if len(screen) > 1:
            shapes.append(Polyline(screen, Stroke("curve4", 1.5)))
        return shapes

    def scene(  # noqa: PLR0913, PLR0917 (the window and its scales, the size, and the other lines)
        self,
        window: Window,
        scales: Scales,
        width: float,
        height: float,
        size: float,
        others: Sequence[Cobweb] = (),
    ) -> Scene:
        """The axes, the other lines' curves and strokes, this one's, y = x, and the pointer,
        whose place is read in a line under the graph."""
        foot = height - size * 1.6
        viewport = Viewport(window, width, foot)
        shapes: list[Shape] = [
            *(shape for each in (*others, self) for shape in each._drawn(viewport)),
            *sample_function(lambda x: x, viewport, stroke=Stroke("ink", 1)),
        ]
        corners = self.path()
        x, y = window.to_screen(*corners[-1], width, foot)
        cross = ((x - _ARM, y), (x + _ARM, y), (x, y - _ARM), (x, y + _ARM))
        shapes += [
            Segments(cross, Stroke("curve2", 3)),
            Label(4, foot, f"xc={box_text(corners[-1][0])}", size, "ink"),
            Label(width - 4, foot, f"yc={box_text(corners[-1][1])}", size, "ink", Align.RIGHT),
        ]
        layers = (axes(viewport, scales, label_size=size), Layer("curves", tuple(shapes)))
        return Scene(width, height, layers)


def cobwebs_of(editor: SequenceEditor) -> list[Cobweb]:
    """A diagram for each ticked line. Raises ValueError with the message to show."""
    ticked = editor.ticked()
    if not ticked:
        raise ValueError(NO_SEQUENCES)
    if editor.tab != RECURSIVE or editor.kind.ahead != 1:
        raise ValueError(ONLY_ONE_BACK)
    return [_cobweb(line) for line in ticked]


def _cobweb(line: Line) -> Cobweb:
    start = line.values[0]
    if start is None or line.compiled is None:
        raise ValueError(BAD_TERM)
    found = Cobweb(line, start)
    if len(found.path(1)) == 1:  # no term after the first: n or another line in the formula
        raise ValueError(BAD_TERM)
    return found
