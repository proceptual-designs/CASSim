"""Analysis ▸ Trace and the Zoom menu on the Statistics application's graphs (no Flet; SDD-16;
FR-STAT-004).

Trace starts on the regression's curve, at the window's middle, and ◀ and ▶ move it a dot at a
time; ▲ and ▼ go to the StatGraphs, whose points ◀ and ▶ go through in the list's order. The
foot reads `xc=` and `yc=`, and the top the curve's equation or `StatGraph1` (ClassPad check 6,
AW5). What a histogram's bars and a box plot read is a guess (simulator-todo BA).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace

from cassim.devices.classpad import statgraph, zooms
from cassim.devices.classpad.graph_table import DEFAULT_SCALES, DEFAULT_WINDOW, Scales
from cassim.devices.classpad.menus import QUICK_MENU, ZOOM, Choice
from cassim.devices.classpad.statistics import shown
from cassim.graph.sampling import Window
from cassim.graph.scene import Align, Label, Layer, Scene, Segments, Stroke

_DOTS = 154  # a step is this part of the window (AW5: 4.8 across, 0.0311688 a step)
_ARM = 9.0  # the pointer's cross, in pixels: clear of the gridlines
_FIVE = ("minX", "Q₁", "Med", "Q₃", "maxX")
_UNBUILT = ("box", "auto")  # Auto is greyed on the device (AW5); Box is not built

ZOOM_MENU = (
    *(
        replace(item, action="" if item.action in _UNBUILT else f"zoom:{item.action}")
        for item in ZOOM
        if not item.action.startswith("quick_")
    ),
    Choice(
        QUICK_MENU,
        items=tuple(
            replace(item, action=f"zoom:{item.action}")
            for item in ZOOM
            if item.action.startswith("quick_")
        ),
    ),
)
ANALYSIS_MENU = (Choice("Trace", "trace"), Choice("Sketch"), Choice("Modify"))
MENUS = (("Zoom", ZOOM_MENU), ("Analysis", ANALYSIS_MENU))


@dataclass(frozen=True)
class Stop:
    """A place Trace stops at: the point, and what is read there."""

    x: float
    y: float
    left: str
    right: str


@dataclass(frozen=True)
class Path:
    """What Trace follows: a curve, or a StatGraph's stops; and its name."""

    name: str
    curve: Callable[[float], float] | None = None
    stops: tuple[Stop, ...] = ()


def paths(plot: statgraph.Plot) -> list[Path]:
    """The regression's curve, then each StatGraph drawn."""
    found = [Path(plot.equation, plot.curve)] if plot.curve is not None else []
    boxes = [item for item in plot.drawn if item.graph.kind == statgraph.MED_BOX]
    for item in plot.drawn:
        name, kind = f"StatGraph{item.number}", item.graph.kind
        if kind == statgraph.N_DIST:
            curve = statgraph.normal_curve(item.xs)
            if curve is not None:
                found.append(Path(name, curve))
        elif kind == statgraph.MED_BOX:
            assert plot.window is not None
            bottom, top = statgraph.box_band(
                boxes.index(item), len(boxes), plot.window, only=len(boxes) == len(plot.drawn)
            )
            middle = (bottom + top) / 2
            five = zip(_FIVE, statgraph.five_numbers(item.xs), strict=True)
            stops = (Stop(x, middle, f"{label}={shown(x)}", "") for label, x in five)
            found.append(Path(name, stops=tuple(stops)))
        elif kind in statgraph.BINNED:
            bars = statgraph.bar_bins(item.xs, plot.intervals[item.number])
            stops = (
                Stop((low + high) / 2, count, f"xc={shown(low)}", f"Fc={count}")
                for low, high, count in bars
            )
            found.append(Path(name, stops=tuple(stops)))
        else:
            points = statgraph.points(item)
            found.append(Path(name, stops=tuple(_point(x, y) for x, y in points)))
    return [path for path in found if path.curve is not None or path.stops]


def _point(x: float, y: float) -> Stop:
    return Stop(x, y, f"xc={shown(x)}", f"yc={shown(y)}")


@dataclass
class Trace:
    """The pointer: which path it is on, where along a curve, and which stop."""

    plot: statgraph.Plot
    path: int = 0
    x: float = 0.0
    stop: int = 0

    def __post_init__(self) -> None:
        window = self.plot.window
        assert window is not None
        self.x = float(f"{(window.x_min + window.x_max) / 2:.12g}")

    def here(self) -> tuple[str, Stop] | None:
        """The path's name and the place on it; None where a curve has no value."""
        found = paths(self.plot)
        if not found:
            return None
        path = found[self.path % len(found)]
        if path.curve is None:
            return path.name, path.stops[min(self.stop, len(path.stops) - 1)]
        try:
            y = float(path.curve(self.x))
        except ArithmeticError, TypeError, ValueError:  # Power's curve is not real for x<0
            return path.name, Stop(self.x, float("nan"), f"xc={shown(self.x)}", "yc=Undefined")
        return path.name, _point(self.x, y)

    def along(self, step: int) -> None:
        """◀ or ▶: a dot along the curve, or the next stop; the window follows the pointer."""
        found, window = paths(self.plot), self.plot.window
        if not found or window is None:
            return
        path = found[self.path % len(found)]
        if path.curve is not None:
            self.x += step * (window.x_max - window.x_min) / _DOTS
        else:
            self.stop = max(0, min(self.stop + step, len(path.stops) - 1))
        self._follow()

    def across(self, step: int) -> None:
        """▲ or ▼: the next graph, from its first point (AW5)."""
        count = len(paths(self.plot))
        if count:
            self.path = (self.path + step) % count
            self.stop = 0
            self._follow()

    def _follow(self) -> None:
        """The window moved, if the pointer has left it."""
        here, window = self.here(), self.plot.window
        if here is None or window is None:
            return
        x, y = here[1].x, here[1].y
        right = min(0.0, x - window.x_min) or max(0.0, x - window.x_max)
        up = (min(0.0, y - window.y_min) or max(0.0, y - window.y_max)) if y == y else 0.0  # noqa: PLR0124 (not NaN)
        if right or up:
            self.plot.window = Window(
                window.x_min + right, window.x_max + right, window.y_min + up, window.y_max + up
            )

    def drawn(self, scene: Scene, size: float) -> Scene:
        """The scene with the pointer, the graph's name and the readout at the foot."""
        here, window = self.here(), self.plot.window
        if here is None or window is None:
            return scene
        name, stop = here
        foot = scene.height - size * 1.4
        shapes: list[Label | Segments] = [
            Label(4 + size * 1.4, 2, name, size, "ink"),
            Label(4, foot, stop.left, size, "ink"),
            Label(scene.width - 4, foot, stop.right, size, "ink", Align.RIGHT),
        ]
        if stop.y == stop.y:
            x, y = window.to_screen(stop.x, stop.y, scene.width, scene.height)
            cross = ((x - _ARM, y), (x + _ARM, y), (x, y - _ARM), (x, y + _ARM))
            shapes.append(Segments(cross, Stroke("curve2", 3)))
        return Scene(scene.width, scene.height, (*scene.layers, Layer("trace", tuple(shapes))))


def zoomed(
    action: str, window: Window, factors: tuple[float, float], angle: str
) -> tuple[Window, Scales | None] | None:
    """The window a Zoom item gives, and its scales if it sets them; None for one that is the
    view's to do (Factor, Original and Previous). Raises ValueError past what can be drawn."""
    if action.startswith("quick_"):
        return zooms.quick(action, angle)
    if action in {"zoom_in", "zoom_out"}:
        return zooms.by_factor(window, *factors, zoom_in=action == "zoom_in"), None
    if action == "integer":
        return zooms.integer(window), Scales(zooms.INTEGER_SCALE, zooms.INTEGER_SCALE)
    if action == "initialize":
        return DEFAULT_WINDOW, DEFAULT_SCALES
    if action == "square":
        return zooms.square(window), None
    return (zooms.rounded(window), None) if action == "round" else None
