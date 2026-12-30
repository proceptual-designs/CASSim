"""What the pointer is on, on a Graphs page: one rule for the mouse, a finger and the keypad's
pointer (FR-GRAPH-002, FR-GRAPH-008), without Flet.

Simon (2026-12-05): "Sometimes selecting the label / point / graph can be tricky and the wrong
element gets selected for moving." Before this, each place that asked had its own test (a
curve only by how far above or below it the pointer was, a text by a box from its start, a
handle by which control happened to be on top). Now everything asks `pick`, and the rule is:

1. Every thing whose reach holds the pointer is a candidate. A thing's reach is its own shape
   grown by a margin: a few pixels for a mouse or the keypad's pointer, a fingertip for touch
   (`MOUSE`, `TOUCH`, `KEYPAD`).
2. A point, a label or a piece of text that the pointer is on (inside its box, or on the dot)
   wins: it is drawn over the curves and axes.
3. Otherwise the nearest candidate wins, the distance measured to the thing itself (to a
   curve, the shortest distance to its line, so a steep curve is as easy to take as a flat
   one); an axis only when nothing else is in reach.
4. Ties go to the smaller thing (a point, a point's label, text, a curve's label, an axis
   value, a curve, an axis), then to the one drawn later (on top).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from cassim.graph.sampling import Viewport

if TYPE_CHECKING:
    from cassim.devices.nspire.pages.graphs import Graphs

type Box = tuple[float, float, float, float]  # left, top, width, height on the plot

# The kinds, in the order ties go
POINT, POINT_LABEL, TEXT, LABEL, AXIS_VALUE, CURVE, AXIS = (
    "point",
    "pointlabel",
    "text",
    "label",
    "axis_value",
    "curve",
    "axis",
)
KINDS = (POINT, POINT_LABEL, TEXT, LABEL, AXIS_VALUE, CURVE, AXIS)
OBJECTS = frozenset((POINT, POINT_LABEL, TEXT, LABEL, AXIS_VALUE))  # drawn over curves and axes
DRAGGED = frozenset((POINT, POINT_LABEL, TEXT, LABEL, CURVE))  # what a drag can move
DOT = 3.5  # a point's dot is 7 px across
FINGER = 44.0  # a fingertip, in px: a thing is at least this tall and wide to a finger
TEXT_SIZE = 13  # text objects on the plot, as the scene draws them
POINT_LABEL_SIZE = 13


@dataclass(frozen=True)
class Reach:
    """How far from a thing the pointer still takes it, in pixels."""

    curve: float
    point: float
    box: float  # round a label's or text's box
    axis: float
    least: float = 16.0  # a box is at least this wide and tall (a fingertip by touch)


# The device takes a graph within about 5 px of the pointer, the mouse's and the touchpad's
# alike (emulator check 6, run 9, R9-FU-G1; a steep line within 5 to 6 px, R9-J3)
MOUSE = Reach(curve=5.0, point=5.0, box=3.0, axis=6.0)
TOUCH = Reach(curve=FINGER / 2, point=FINGER / 2, box=4.0, axis=22.0, least=FINGER)
KEYPAD = MOUSE
# A point's dot is tiny and always on a curve: within this many pixels of the dot the pointer
# counts as on it, as on a label or text, so the curve under it does not take it instead
POINT_SNAP = 5.0


@dataclass(frozen=True)
class Target:
    """A thing the pointer is on: what kind, which one (an index or a function's name), how far
    the pointer is from it, and where the thing is (a drag moves it from there)."""

    kind: str
    which: str
    distance: float
    anchor: tuple[float, float]
    order: int = 0  # drawn later: on top

    @property
    def on(self) -> bool:
        if self.kind == POINT:
            return self.distance <= POINT_SNAP
        return self.kind in OBJECTS and self.distance == 0

    def key(self) -> tuple[int, float, int, int]:
        tier = 0 if self.on else 2 if self.kind == AXIS else 1
        return (tier, self.distance, KINDS.index(self.kind), -self.order)


def _box_distance(box: Box, x: float, y: float) -> float:
    left, top, width, height = box
    dx = max(left - x, 0.0, x - (left + width))
    dy = max(top - y, 0.0, y - (top + height))
    return math.hypot(dx, dy)


def finger_sized(box: Box, least: float = FINGER) -> Box:
    """The box grown about its middle to a fingertip's height, and width if it is narrower."""
    left, top, width, height = box
    wide, tall = max(width, least), max(height, least)
    return left - (wide - width) / 2, top - (tall - height) / 2, wide, tall


def hit_box(box: Box, reach: Reach) -> Box:
    """Where the pointer takes a thing drawn in `box`: the box grown to the reach's least size
    (a fingertip by touch), then by its margin."""
    left, top, width, height = finger_sized(box, reach.least)
    margin = reach.box
    return left - margin, top - margin, width + 2 * margin, height + 2 * margin


def _inside(box: Box, x: float, y: float) -> bool:
    left, top, width, height = box
    return left <= x <= left + width and top <= y <= top + height


# ---- the things on the plot -----------------------------------------------------------------


def viewport(graphs: Graphs) -> Viewport:
    width, height = graphs.viewport_size
    return Viewport(graphs.window, width, height)


def text_box(graphs: Graphs, index: int) -> tuple[Box, tuple[float, float]]:
    """Where text `index` is drawn, and where it starts."""
    view = viewport(graphs)
    item = graphs.texts[index]
    sx, sy = view.window.to_screen(item.x, item.y, view.width, view.height)
    size = TEXT_SIZE * graphs.text_scale
    return (sx, sy, max(0.6 * size * len(item.text), 0.6 * size), 1.4 * size), (sx, sy)


def boxes(graphs: Graphs) -> list[tuple[str, str, Box, tuple[float, float]]]:
    """The labels, texts and axis values on the plot, in the order they are drawn: kind,
    which, where it is drawn, and its anchor (the corner a drag moves)."""
    from cassim.devices.nspire.pages import graph_analyze, graph_axis  # noqa: PLC0415

    view = viewport(graphs)
    found: list[tuple[str, str, Box, tuple[float, float]]] = []
    if graphs.show_axes:
        named = graph_axis.labels(
            view,
            graphs.show_end_values,
            (graphs.x_scale, graphs.y_scale),
            graph_axis.digits(graphs),
            text_scale=graphs.text_scale,
        )
        for name, label in named.items():
            box = graph_axis.box(label, graphs.text_scale)
            found.append((AXIS_VALUE, name, box, box[:2]))
    for name, box in graphs.label_boxes.items():
        found.append((LABEL, name, box, box[:2]))
    for index in range(len(graphs.texts)):
        box, start = text_box(graphs, index)
        found.append((TEXT, str(index), box, start))
    size = POINT_LABEL_SIZE * graphs.text_scale
    for index, _, (lx, ly), text in graph_analyze.point_labels(graphs, view):
        found.append(
            (POINT_LABEL, str(index), (lx, ly, 0.6 * size * len(text), 1.4 * size), (lx, ly))
        )
    return found


def points(graphs: Graphs) -> list[tuple[int, float, float, bool]]:
    """Every kept point on the screen: its index in `graphs.objects`, where it is, and whether
    a drag moves it (a traced point, a dy/dx or a free point; a zero or a maximum is worked out,
    and stays)."""
    from cassim.devices.nspire.pages import graph_analyze  # noqa: PLC0415

    view = viewport(graphs)
    found = []
    for index, item in enumerate(graphs.objects):
        outcome = graph_analyze.result(graphs, item)
        if outcome is None or outcome.point is None:
            continue
        sx, sy = view.window.to_screen(*outcome.point, view.width, view.height)
        movable = len(item.bounds) == 1 or graph_analyze.is_free(graphs, item)
        found.append((index, sx, sy, movable))
    return found


def _segment_distance(
    point: tuple[float, float], start: tuple[float, float], end: tuple[float, float]
) -> tuple[float, tuple[float, float]]:
    (px, py), (ax, ay), (bx, by) = point, start, end
    dx, dy = bx - ax, by - ay
    length = dx * dx + dy * dy
    t = 0.0 if length == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length))
    nearest = (ax + t * dx, ay + t * dy)
    return math.hypot(px - nearest[0], py - nearest[1]), nearest


def curve_distance(
    function: Callable[[float], float], view: Viewport, x: float, y: float, reach: float
) -> tuple[float, tuple[float, float]] | None:
    """How far screen point (x, y) is from the curve, measured to its line (not straight up or
    down, so a steep curve is as near as it looks), and the nearest point on it; None if the
    curve does not come within `reach`. A pole is not a line: a piece where the curve jumps
    is left out."""
    window, width, height = view.window, view.width, view.height
    per_pixel = (window.x_max - window.x_min) / width

    def screen(sx: float) -> tuple[float, float] | None:
        gx = window.x_min + sx * per_pixel
        try:
            value = float(function(gx))
        except ArithmeticError, TypeError, ValueError:
            return None
        if not math.isfinite(value):
            return None
        return window.to_screen(gx, value, width, height)

    best: tuple[float, tuple[float, float]] | None = None

    def visit(
        a: tuple[float, float], b: tuple[float, float], sa: float, sb: float, depth: int
    ) -> None:
        nonlocal best
        low, high = sorted((a[1], b[1]))
        if high < y - reach - height or low > y + reach + height:
            return
        if high - low > reach and depth > 0:  # steep: look closer, and see if it is a jump
            middle_x = (sa + sb) / 2
            middle = screen(middle_x)
            if middle is None or not low - reach <= middle[1] <= high + reach:
                return  # off between them: a pole or a jump, not a line
            visit(a, middle, sa, middle_x, depth - 1)
            visit(middle, b, middle_x, sb, depth - 1)
            return
        if high - low > 4 * height:
            return  # still a jump after looking closer
        found = _segment_distance((x, y), a, b)
        if best is None or found[0] < best[0]:
            best = found

    steps = math.ceil(reach) + 1
    previous: tuple[float, tuple[float, float]] | None = None
    for step in range(-steps, steps + 1):
        sx = x + step
        here = screen(sx)
        if here is not None and previous is not None:
            visit(previous[1], here, previous[0], sx, 10)
        previous = None if here is None else (sx, here)
    if best is None or best[0] > reach:
        return None
    return best


def _drawn_distance(
    graphs: Graphs, index: int, x: float, y: float, reach: float
) -> tuple[float, tuple[float, float]] | None:
    """How far screen point (x, y) is from graph `index`, which is not a function, by the line
    drawn (a sequence's and a scatter plot's dots, each alone), and its nearest point."""
    from cassim.devices.nspire.pages import graph_curves  # noqa: PLC0415

    entry = graphs.functions[index]
    view = viewport(graphs)
    if entry.kind == "scatter":
        dots = graphs.pairs(entry) if entry.drawn else []
        found = [[dot] for dot in dots]
    else:
        found = graph_curves.lines(graphs, entry)
        if entry.kind in ("sequence", "custom"):
            found = [[dot] for line in found for dot in line]
    best: tuple[float, tuple[float, float]] | None = None
    for line in found:
        screen = [view.window.to_screen(px, py, view.width, view.height) for px, py in line]
        for a, b in zip(screen, screen[1:] or screen, strict=False):
            if min(a[0], b[0]) - reach > x or max(a[0], b[0]) + reach < x:
                continue
            near = _segment_distance((x, y), a, b)
            if best is None or near[0] < best[0]:
                best = near
    return None if best is None or best[0] > reach else best


def pinned(graphs: Graphs, kind: str, which: str) -> bool:
    """Whether a thing is pinned (its menu's Pin): a drag does not take it."""
    if kind == TEXT:
        return graphs.texts[int(which)].pinned
    name = graphs.functions[int(which)].name if kind == CURVE else which if kind == LABEL else ""
    found = graphs.attributes.get(name)
    return found is not None and found.pinned


# ---- the rule -------------------------------------------------------------------------------


@dataclass(frozen=True)
class Want:
    """What is asked for: which kinds; hidden curves too (Hide/Show shows them); points a drag
    cannot slide too."""

    kinds: frozenset[str] = frozenset(KINDS)
    hidden: bool = False
    fixed_points: bool = True
    functions: bool = False  # of the graphs, only functions: the others cannot be dragged


ANYTHING = Want()


def candidates(  # noqa: PLR0912
    graphs: Graphs, x: float, y: float, reach: Reach = MOUSE, want: Want = ANYTHING
) -> list[Target]:
    """Every thing whose reach holds screen point (x, y)."""
    from cassim.devices.nspire.pages.graphs import AXIS_ORIGIN_GAP  # noqa: PLC0415

    view = viewport(graphs)
    kinds = want.kinds
    found: list[Target] = []
    order = 0
    if kinds & OBJECTS:
        for kind, which, box, anchor in boxes(graphs):
            order += 1
            if kind in kinds and _inside(hit_box(box, reach), x, y):
                found.append(Target(kind, which, _box_distance(box, x, y), anchor, order))
    if POINT in kinds:
        for index, sx, sy, movable in points(graphs):
            order += 1
            if not (movable or want.fixed_points):
                continue
            distance = max(0.0, math.hypot(sx - x, sy - y) - DOT)
            if distance <= reach.point:
                found.append(Target(POINT, str(index), distance, (sx, sy), order))
    if CURVE in kinds:
        for index, entry in enumerate(graphs.functions):
            if not (graphs.on_plot(entry) if want.hidden else graphs.shown(entry)):
                continue
            if entry.compiled is not None:
                near = curve_distance(entry.compiled, view, x, y, reach.curve)
            else:
                near = None if want.functions else _drawn_distance(graphs, index, x, y, reach.curve)
            if near is not None:
                found.append(Target(CURVE, str(index), near[0], near[1], index))
    if AXIS in kinds and graphs.show_axes:
        ox, oy = view.window.to_screen(0, 0, view.width, view.height)
        gap = max(AXIS_ORIGIN_GAP, reach.axis)
        if 0 <= oy <= view.height and abs(y - oy) <= reach.axis and abs(x - ox) > gap:
            found.append(Target(AXIS, "x", abs(y - oy), (x, oy)))
        if 0 <= ox <= view.width and abs(x - ox) <= reach.axis and abs(y - oy) > gap:
            found.append(Target(AXIS, "y", abs(x - ox), (ox, y)))
    return found


def pick(
    graphs: Graphs, x: float, y: float, reach: Reach = MOUSE, want: Want = ANYTHING
) -> Target | None:
    """The thing at screen point (x, y) by the rule above, or None if nothing is in reach."""
    found = candidates(graphs, x, y, reach, want)
    return min(found, key=Target.key) if found else None


def drag_target(
    graphs: Graphs, x: float, y: float, reach: Reach, kinds: frozenset[str]
) -> Target | None:
    """What a drag from screen point (x, y) takes, of `kinds`. A worked-out point (a zero, a
    maximum) does not move, and a drag that starts on one takes nothing, not the curve under
    it, so it pans the plane (Simon, 2026-12-05: "I think move (pan) the graph - although that
    doesn't match the TI nspire").

    But a worked-out point on a curve's own handle (a minimum at a parabola's vertex, a
    maximum at a sine's crest) does not keep the curve from being taken there (Simon,
    2026-12-07: "if the min value is found, then that point prevents the vertex from being
    dragged"): the drag takes the curve, and the point is worked out again where it goes.

    A pinned thing is not taken, nor what is under it."""
    found = _taken(graphs, x, y, reach, kinds)
    return None if found is not None and pinned(graphs, found.kind, found.which) else found


def _taken(
    graphs: Graphs, x: float, y: float, reach: Reach, kinds: frozenset[str]
) -> Target | None:
    found = pick(graphs, x, y, reach, Want(kinds | {POINT}, functions=True))
    if found is not None and pinned(graphs, found.kind, found.which):
        return None
    if found is not None and found.kind == POINT:
        fixed = {str(index) for index, _, _, movable in points(graphs) if not movable}
        if found.which in fixed:
            return _handle_under(graphs, int(found.which), found) if CURVE in kinds else None
        if POINT not in kinds:
            found = pick(graphs, x, y, reach, Want(kinds, fixed_points=False, functions=True))
    return found


HANDLE_SNAP = DOT  # a worked-out point this near a curve's handle (in px) is on it


def _handle_under(graphs: Graphs, number: int, point: Target) -> Target | None:
    """The curve whose handle worked-out point `number` is on (one of the curves it was
    worked out on, shown), as a target; None if it is on no handle (a drag from it pans)."""
    from cassim.devices.nspire.pages import graph_drag  # noqa: PLC0415

    px, py = point.anchor
    for name in graphs.objects[number].names:
        for index, entry in enumerate(graphs.functions):
            if entry.name != name or not graphs.shown(entry) or entry.compiled is None:
                continue
            for hx, hy in graph_drag.handles(graphs, index):
                if math.hypot(hx - px, hy - py) <= HANDLE_SNAP:
                    return Target(CURVE, str(index), point.distance, (hx, hy), index)
    return None


def drag_kinds(graphs: Graphs, *, touch: bool) -> frozenset[str]:
    """What a drag can take: a curve only with a mouse or the keypad's pointer, with no tool
    on, and while dragging graphs is on (CASSim's Settings)."""
    if touch or not graphs.drag_curves or graphs.tools.tool is not None:
        return DRAGGED - {CURVE}
    return DRAGGED
