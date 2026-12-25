"""Graph & Table's lines as Trace, x-Cal, y-Cal and the table use them: `y=`, `r=`, `xt=` and
`x=` (FR-CPD-003, FR-GRAPH-002).

Each is followed by its own variable: x, θ, t or y (ClassPad check 6, AV2 to AV5). Trace on a
polar or parametric line starts at tθ min and moves by tθ step (π/60); on an `x=` line it starts
at the middle of the window and moves two dots up or down. The readout is `rc=… θc=…`, `tc=…
xc=… yc=…` or `xc=… yc=…`, with the point's (x,y) beside the cross. Nothing here imports Flet or
SymPy.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from cassim.core.settings import Angle
from cassim.devices.classpad import gsolve, zooms
from cassim.devices.classpad.graph_table import (
    PARAMETRIC,
    POLAR,
    X_TYPE,
    Y_TYPE,
    GraphFunction,
    GraphTable,
)
from cassim.devices.classpad.gsolve import Found, Function, number
from cassim.graph.sampling import Window

TRACED = (Y_TYPE, POLAR, PARAMETRIC, X_TYPE)
# The line types a G-Solve item works on, beside `y=` (AV4)
_ALSO = {"trace": (POLAR, PARAMETRIC, X_TYPE), "y_cal": (POLAR, PARAMETRIC), "x_cal": (POLAR,)}
THETA_VALUE, T_VALUE, R_VALUE = "θ-value", "t-value", "r-value"  # Enter Value's boxes


def kinds(action: str) -> tuple[str, ...]:
    """The line types Trace or a G-Solve item works on."""
    return (Y_TYPE, *_ALSO.get(action, ()))


@dataclass(frozen=True)
class Curve:
    """A line to follow: its type, its function (a parametric line's two), tθ's range and the
    size of the angle unit in radians."""

    kind: str
    first: Function
    second: Function | None
    theta: tuple[float, float, float]
    unit: float

    @property
    def turns(self) -> bool:
        """Followed by θ or t, over tθ's range."""
        return self.kind in (POLAR, PARAMETRIC)

    @property
    def value_label(self) -> str:
        """The box a typed number goes in: the line's own variable."""
        labels = {POLAR: THETA_VALUE, PARAMETRIC: T_VALUE, X_TYPE: gsolve.Y_VALUE}
        return labels.get(self.kind, gsolve.X_VALUE)

    def start(self, window: Window) -> float:
        if self.turns:
            return self.theta[0]
        if self.kind == X_TYPE:
            return (window.y_min + window.y_max) / 2
        return (window.x_min + window.x_max) / 2

    def moved(self, at: float, steps: int, window: Window) -> float:
        """`at` a number of presses along; it stops at the ends of tθ's range [TBC]."""
        if self.turns:
            low, high, step = self.theta
            return max(min(low, high), min(max(low, high), at + steps * step))
        if self.kind == X_TYPE:
            height = window.y_max - window.y_min
            return at + steps * gsolve.TRACE_DOTS * height / zooms.DOTS_DOWN
        return at + steps * gsolve.trace_step(window, zooms.DOTS_ACROSS)

    def point(self, at: float) -> Found | None:
        """The point there with its readout, or None where the line is not defined."""
        if self.kind == Y_TYPE:
            return gsolve.trace_point(self.first, at)
        try:
            value = float(self.first(at))
            if self.kind == X_TYPE:
                x, y, text = value, at, ""
            elif self.kind == POLAR:
                turn = at * self.unit
                x, y = value * math.cos(turn), value * math.sin(turn)
                text = f"rc={number(value)}   θc={number(at)}"
            elif self.second is not None:
                x, y = value, float(self.second(at))
                text = f"tc={number(at)}\nxc={number(x)}   yc={number(y)}"
            else:
                return None
        except ArithmeticError, ValueError, TypeError:
            return None
        return Found(x, y, text=text) if math.isfinite(x) and math.isfinite(y) else None

    def undefined(self, at: float) -> str:
        """The readout where there is no point."""
        if self.kind == POLAR:
            return f"rc=Undefined   θc={number(at)}"
        if self.kind == PARAMETRIC:
            return f"tc={number(at)}\nxc=Undefined   yc=Undefined"
        if self.kind == X_TYPE:
            return f"xc=Undefined   yc={number(at)}"
        return f"xc={number(at)}   yc=Undefined"

    def solve(self, action: str, given: float) -> list[Found]:
        """y-Cal: the point at a θ or t. x-Cal, on a polar line: each point with that r, over
        tθ's range (check 6, AV4: r=θ and 2 give rc=2, θc=2)."""
        if action == "y_cal":
            point = self.point(given)
            return [] if point is None else [point]
        low, high = sorted(self.theta[:2])
        places = self._places_of(given, low, high)
        return [point for at in places if (point := self.point(at)) is not None]

    def _places_of(self, given: float, low: float, high: float) -> list[float]:
        try:
            steady = all(
                abs(float(self.first(low + (high - low) * k / 7)) - given) < _SAME for k in range(8)
            )
        except ArithmeticError, ValueError, TypeError:
            steady = False
        if steady:  # r=2 and 2: every θ has it, and the device gives the first
            return [low]
        across = Window(low, high, -1.0, 1.0)
        return [f.x for f in gsolve.solve("x_cal", self.first, across, given=(given,))]


_SAME = 1e-9


def curve(graph: GraphTable, function: GraphFunction, angle: Angle) -> Curve | None:
    """`function` to follow; None for an inequality, or a line not ready to draw."""
    if function.compiled is None or function.kind not in TRACED or not function.ready:
        return None
    return Curve(
        function.kind,
        function.compiled,
        function.compiled2,
        graph.theta,
        math.pi / angle.half_turn,
    )


def table_groups(functions: Sequence[GraphFunction]) -> list[tuple[str, list[GraphFunction]]]:
    """The table's lines by their variable, in the editor's order: a table has a column of x, θ,
    t or y before the lines in it (check 6 AV5; with lines of more than one type a guess
    [TBC]: a group after another)."""
    groups: dict[str, list[GraphFunction]] = {}
    for function in functions:
        if function.kind in TRACED and function.ready:
            groups.setdefault(function.variable, []).append(function)
    return list(groups.items())
