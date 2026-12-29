"""The Graphs page's Window / Zoom and Trace tools (FR-GRAPH-002), without Flet.

Zoom - Box, In and Out and the two traces are *tools*: once chosen they take the arrows, Enter,
taps and Esc until Esc leaves them, as on the device (graphs2 D8, graphs4 D8 and D11, graphs5
R5-D11). Box asks `1st corner?` then `2nd corner?` and starts again; In and Out ask `Center?`.
A trace shows `f2: (4.71, -2)` at the lower right in the graph's colour (Float 3 digits, as the
Graphs settings' Display Digits), steps with Left and Right, pans the window at either edge,
moves between graphs with Up and Down, and goes to a typed x on Enter.

Choices made without a capture are marked in the code: the arrow step of the zoom pointer, Up
going to the previous graph (G-D11d: Up from f1 went to f3; an earlier note said f2) and the
automatic trace step, 1% of the window width (0.2 on the Standard window; Simon's choice, decision
0034 item 7, where the device stepped about 0.26 to 0.3, D27 and R5-D11).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import TYPE_CHECKING

from cassim.device.keys import Binding
from cassim.device.menu import MenuItem
from cassim.device.wizard import Field, Wizard
from cassim.devices.nspire.pages import graph_axis
from cassim.graph.sampling import Viewport, Window
from cassim.graph.scene import Align, Box, Dots, Label, Segments, Shape, Stroke
from cassim.graph.zoom import (
    DECIMAL,
    QUADRANT_1,
    STANDARD,
    TRIG,
    parse_window_value,
    window_text,
    zoom_about,
    zoom_box,
    zoom_data,
    zoom_fit,
    zoom_square,
)

if TYPE_CHECKING:
    from cassim.devices.nspire.pages.graphs import FunctionEntry, Graphs


class Tool(StrEnum):
    ZOOM_BOX = "box"
    ZOOM_IN = "in"
    ZOOM_OUT = "out"
    TRACE = "trace"
    TRACE_ALL = "trace_all"
    ANALYZE = "analyze"  # Analyze Graph; its keys and marks are in `graph_analyze`
    # Actions (emulator run 7, R7-B8, R7-B10); their work is in `graph_actions`
    ATTRIBUTES = "attributes"
    TEXT = "text"
    COORDINATES = "coordinates"
    CALCULATE = "calculate"
    HIDE_SHOW = "hide_show"  # run 8, R8-B5
    CONDITIONS = "conditions"  # Set conditions (R8-FU-3)
    REDEFINE = "redefine"  # a point to another graph or a crossing (R8-FU-3)
    REGION = "region"  # Select > Region (R8-FU-3)


ZOOM_TOOLS = (Tool.ZOOM_BOX, Tool.ZOOM_IN, Tool.ZOOM_OUT)
ACTION_TOOLS = {
    Tool.ATTRIBUTES: "Attributes: click a graph",
    Tool.TEXT: "Text: click where it goes",
    Tool.COORDINATES: "Coordinates and Equations: click a point",
    Tool.CALCULATE: "Calculate: click an expression",
    Tool.HIDE_SHOW: "Hide/Show: click a graph",
    Tool.CONDITIONS: "Set conditions: click a graph",
    Tool.REDEFINE: "Redefine: click a point",
    Tool.REGION: "Select: click two corners",
}
TRACE_TOOLS = (Tool.TRACE, Tool.TRACE_ALL)
# Window / Zoom items that set the window at once, by their menu argument
_PRESETS = {"standard": STANDARD, "quadrant1": QUADRANT_1, "trig": TRIG, "decimal": DECIMAL}
_POINTER_STEPS = 160  # an arrow moves the zoom pointer 1/160 of the plot, 2 handheld px (R6-A6)
_TRACE_SPEEDS = ((2.5, 5), (1.2, 2))  # an arrow held this many seconds: steps a repeat
_TRACE_STEP = 0.01  # automatic trace step: 1% of the width (decision 0034, item 7)
_TRACE_MARGIN = 0.1  # a traced point off the top or bottom is brought 10% inside (R5-D11)
_TYPED = frozenset("0123456789.-−")
_WINDOW_NAMES = ("xmin", "xmax", "ymin", "ymax")


@dataclass
class Grab:
    """What a pointer took hold of (`graph_drag.press`): the mouse or a finger while it drags,
    the keypad's pointer from one click to the next. A curve: which function, where on the
    plot it was taken, and where that point is now. Another thing: where its anchor was and
    is now. The plane: where the pointer was and is now."""

    index: int
    start: tuple[float, float]
    at: tuple[float, float]
    # Not a curve: a point, a point's label, text or a curve's label (`graph_pick` kind,
    # which), or the plane (`graph_drag.PLANE`); `index` is then -1. `moved` once it has.
    target: tuple[str, str] | None = None
    moved: bool = False
    # Where the held point is from the pointer: it keeps that offset as the pointer moves
    # (the arrows add their steps to it)
    offset: tuple[float, float] = (0.0, 0.0)
    window: Window | None = None  # the plane: the window when it was taken (Esc puts it back)
    by: str = "keypad"  # the pointer that holds it: "keypad", "mouse", "touch" or "hold"


@dataclass
class ToolState:
    """What the page's current tool is doing. None of it is saved with the document."""

    tool: Tool | None = None
    pointer: tuple[float, float] | None = None  # the zoom pointer, in screen pixels
    corner: tuple[float, float] | None = None  # Zoom - Box's first corner, in graph units
    redefined: int | None = None  # the point Redefine has taken: its index in `graphs.objects`
    trace_index: int = 0  # which function the trace is on
    # a trace, or Analyze Graph's item, chosen before its graph was plotted (`start_waiting`)
    waiting: Tool | None = None
    waiting_analysis: str = ""
    trace_at: tuple[float, float] | None = None  # where the last traced point was
    trace_x: float | None = None  # the traced x; a new trace starts where the last one left
    trace_step: float | None = None  # None is Automatic
    typed: str = ""  # an x being typed during a trace
    user_window: Window | None = None  # Zoom - User returns here
    analysis: str = ""  # the Analyze Graph item being used (`zero`, `integral`...)
    picked: list[str] = field(default_factory=list)  # its graphs, by name
    hovered: str = ""  # the graph under the pointer while `graph?` is asked, drawn thick
    bounds: list[float] = field(default_factory=list)  # its bounds so far
    message: str = ""  # why the last analysis found nothing
    # A dialog an Actions tool wants opened: ("attributes", name) or ("text", "x,y")
    request: tuple[str, str] | None = None
    grab: Grab | None = None  # what a pointer holds (`graph_drag`)
    # A tip by the pointer (an arrow with a curve selected, R10-N7), and where the pointer is:
    # where it last clicked, since the arrows do not move it then
    tip: str = ""
    clicked: tuple[float, float] | None = None


def coordinate_text(value: float | None, digits: str = graph_axis.DEFAULT_DIGITS) -> str:
    """A coordinate under the page's Display digits, Float 3 unless changed: three significant
    digits from 1 up, three decimal places below 1 (`4.71`, `0.027`, `-4.35`, `169`)."""
    if value is None or not math.isfinite(value):
        return "undef"
    return graph_axis.number_text(value, digits)


def _value(graphs: Graphs, entry: FunctionEntry, x: float) -> float | None:
    if entry.compiled is None:
        return None
    try:
        value = graphs.exact(entry, x)
    except ArithmeticError, TypeError, ValueError:
        return None
    return value if math.isfinite(value) else None


def plotted(graphs: Graphs) -> list[int]:
    """The functions a trace can visit: shown and plotted."""
    return [
        index
        for index, entry in enumerate(graphs.functions)
        if graphs.shown(entry) and entry.compiled is not None
    ]


def trace_points(graphs: Graphs, index: int) -> list[tuple[float, float, float]]:
    """The points a trace steps through on graph `index` if it is not a function."""
    from cassim.devices.nspire.pages import graph_curves  # noqa: PLC0415

    entry = graphs.functions[index]
    return [] if entry.compiled is not None else graph_curves.trace_points(graphs, entry)


def traceable(graphs: Graphs) -> list[int]:
    """The graphs a trace can visit: the functions plotted, and the shown graphs with points."""
    functions = set(plotted(graphs))
    return [
        index
        for index, entry in enumerate(graphs.functions)
        if index in functions or (graphs.shown(entry) and trace_points(graphs, index))
    ]


def _nearest(points: list[tuple[float, float, float]], at: float) -> int:
    return min(range(len(points)), key=lambda n: abs(points[n][0] - at))


def _here(graphs: Graphs, index: int, points: list[tuple[float, float, float]]) -> int:
    """Which of a graph's points the trace is on: by its parameter, but on a relation, whose
    points are numbered afresh when the window changes, the one nearest where it was. A trace
    that comes to a scatter plot goes to the dot nearest in x (`_trace_on`)."""
    state = graphs.tools
    if graphs.functions[index].kind != "relation":
        return _nearest(points, state.trace_x or 0.0)
    x, y = state.trace_at or (state.trace_x or 0.0, 0.0)
    return min(range(len(points)), key=lambda n: math.hypot(points[n][1] - x, points[n][2] - y))


def _own_parameter(graphs: Graphs, index: int) -> bool:
    """Whether a graph is traced by something other than x: t, θ, n or a point's number."""
    from cassim.devices.nspire.pages import graph_curves  # noqa: PLC0415

    entry = graphs.functions[index]
    kinds = ("parametric", "polar", "relation", "scatter", "custom")
    return entry.kind in kinds or graph_curves.as_web(graphs, entry)


def _on_curve(graphs: Graphs, index: int, t: float) -> tuple[float, float, float] | None:
    """A parametric or polar graph at t or θ itself, for one typed between two steps of the
    trace; None outside its range, where it is undefined, and on any other graph."""
    entry = graphs.functions[index]
    low, high, _ = entry.span
    if entry.kind not in ("parametric", "polar") or not low <= t <= high:
        return None
    place = graphs.curve_point(entry, t)
    return None if place is None else (t, *place)


def trace_place(graphs: Graphs, index: int) -> tuple[float, float, float] | None:
    """Where the trace is on graph `index`: its parameter (x on a function), x and y."""
    state = graphs.tools
    at = state.trace_x
    if at is None:
        return None
    if index != state.trace_index and graphs.functions[index].kind == "scatter":
        across = at if state.trace_at is None else state.trace_at[0]  # Trace All
        dots = trace_points(graphs, index)
        return min(dots, key=lambda dot: abs(dot[1] - across)) if dots else None
    if (
        state.trace_at is not None
        and _own_parameter(graphs, state.trace_index)
        and not _own_parameter(graphs, index)
    ):
        at = state.trace_at[0]  # Trace All: the others are at the traced point's x
        points = trace_points(graphs, index)
        if points:
            return points[_nearest(points, at)]
    points = trace_points(graphs, index)
    if points:
        return _on_curve(graphs, index, at) or points[_here(graphs, index, points)]
    y = _value(graphs, graphs.functions[index], at)
    return None if y is None else (at, at, y)


def set_window(graphs: Graphs, window: Window, *, user: bool = False) -> None:
    """Change the window; Window Settings, Box, In and Out also set the window Zoom - User
    returns to (graphs2 D8: User went back to the window after Zoom - In)."""
    graphs.window = window
    if user:
        graphs.tools.user_window = window


def zoom(graphs: Graphs, kind: str) -> None:
    """A Window / Zoom item by its menu argument."""
    state = graphs.tools
    if kind in _PRESETS:
        window = _PRESETS[kind]
        if kind == "trig":  # two turns each way, in the document's angle unit
            turn = 2 * graphs.session.settings.angle.half_turn
            window = replace(window, x_min=-turn, x_max=turn)
        set_window(graphs, window)
    elif kind == "user":
        if state.user_window is not None:
            graphs.window = state.user_window
    elif kind == "fit":
        functions = [graphs.functions[index].compiled for index in plotted(graphs)]
        width = max(round(graphs.viewport_size[0]), 1)
        graphs.window = zoom_fit(
            graphs.window,
            [f for f in functions if f is not None],
            width,
            graphs.scatter_points() + graphs.sequence_points(),
        )
    elif kind == "square":
        graphs.window = zoom_square(graphs.window, *graphs.viewport_size)
    elif kind == "data":
        from cassim.devices.nspire.pages.graph_curves import CUSTOM  # noqa: PLC0415

        points = graphs.scatter_points() + graphs.sequence_points(CUSTOM)  # R14-CA4
        graphs.window = zoom_data(graphs.window, points)
    else:
        start(graphs, Tool(kind))


def plotting(graphs: Graphs) -> bool:
    from cassim.devices.nspire.pages.graphs import PLOTTING  # noqa: PLC0415

    return any(graphs.shown(entry) and entry.error == PLOTTING for entry in graphs.functions)


def start_waiting(graphs: Graphs) -> None:
    """The engine has answered: a trace chosen while the first graph was being plotted starts
    now (Simon, 2026-12-25; it used to do nothing), or is dropped if there is nothing to trace."""
    tool = graphs.tools.waiting
    if tool in TRACE_TOOLS and (traceable(graphs) or not plotting(graphs)):
        start(graphs, tool)


def start(graphs: Graphs, tool: Tool) -> None:
    state = graphs.tools
    state.waiting = None
    state.typed = ""
    state.corner = None
    state.redefined = None
    state.message = ""
    state.grab = None  # a held curve is let go, unchanged
    graphs.selected.clear()  # choosing a tool drops a Region selection (R8-FU-3)
    if tool in TRACE_TOOLS:
        indices = traceable(graphs)
        if not indices:
            state.tool = None
            state.waiting = tool if plotting(graphs) else None
            return
        if state.tool not in TRACE_TOOLS:
            state.trace_index = (
                graphs.active_index if graphs.active_index in indices else indices[0]
            )
        if state.trace_index not in indices:
            state.trace_index = indices[0]
        window = graphs.window
        if state.trace_x is None:
            state.trace_x = (
                0.0 if window.x_min <= 0 <= window.x_max else (window.x_min + window.x_max) / 2
            )
        state.tool = tool
        _trace_on(graphs)
        return
    width, height = graphs.viewport_size
    state.pointer = state.pointer or (width / 2, height / 2)
    state.tool = tool


def leave(graphs: Graphs) -> None:
    state = graphs.tools
    state.tool = state.waiting = None
    state.corner = None
    state.redefined = None
    state.typed = ""
    state.analysis = ""
    state.picked = []
    state.bounds = []
    state.message = ""
    state.hovered = ""
    state.grab = None


def trace_step(graphs: Graphs) -> float:
    state = graphs.tools
    if state.trace_step is not None:
        return state.trace_step
    return (graphs.window.x_max - graphs.window.x_min) * _TRACE_STEP


def _trace_to(graphs: Graphs, x: float) -> None:
    """Move the trace to x, panning the window to keep the point in view (R5-D11: the window
    follows at either edge, and up or down when the point leaves the top or the bottom)."""
    state = graphs.tools
    points = trace_points(graphs, state.trace_index)
    y: float | None
    if points:  # x is the parameter: the nearest point's t, θ or n, or a relation's number
        place = _on_curve(graphs, state.trace_index, x) or points[_nearest(points, x)]
        state.trace_x, x, y = place
        state.trace_at = x, y
    else:
        state.trace_x = x
        y = _value(graphs, graphs.functions[state.trace_index], x)
        state.trace_at = None if y is None else (x, y)
    window = graphs.window
    shift = x - window.x_max if x > window.x_max else x - window.x_min if x < window.x_min else 0
    if shift:
        window = Window(window.x_min + shift, window.x_max + shift, window.y_min, window.y_max)
    if y is not None:
        height = window.y_max - window.y_min
        margin = height * _TRACE_MARGIN
        if y > window.y_max:
            window = Window(window.x_min, window.x_max, y + margin - height, y + margin)
        elif y < window.y_min:
            window = Window(window.x_min, window.x_max, y - margin, y - margin + height)
    graphs.window = window


def _switch_graph(graphs: Graphs, step: int) -> None:
    state = graphs.tools
    indices = traceable(graphs)
    if not indices:
        leave(graphs)
        return
    position = indices.index(state.trace_index) if state.trace_index in indices else 0
    state.trace_index = indices[(position + step) % len(indices)]
    if state.trace_x is not None:
        _trace_on(graphs)


def _trace_on(graphs: Graphs) -> None:
    """The trace has come to a graph: go to its point nearest where the trace was."""
    state = graphs.tools
    points = trace_points(graphs, state.trace_index)
    kind = graphs.functions[state.trace_index].kind
    if points and kind == "relation":
        _trace_to(graphs, points[_here(graphs, state.trace_index, points)][0])
        return
    if points and kind == "scatter":
        x, y = state.trace_at or points[0][1:]
        _trace_to(graphs, min(points, key=lambda dot: (abs(dot[1] - x), abs(dot[2] - y)))[0])
        return
    if not points and state.trace_at is not None:
        state.trace_x = state.trace_at[0]  # to a function: the same x, not a t, θ or n
    _trace_to(graphs, state.trace_x or 0.0)


def trace_speed(held: float) -> int:
    """How many steps a held arrow's repeat moves the trace: one at first, then more, so that a
    long way does not take long (Simon, 2026-12-25). A tap is always one step."""
    return next((steps for after, steps in _TRACE_SPEEDS if held >= after), 1)


def key(graphs: Graphs, binding: Binding, held: float = 0.0) -> bool:
    """A key while a tool is on; `held` is how long an arrow has been down, in seconds. False
    leaves it to the page (the entry line, menus)."""
    state = graphs.tools
    if state.waiting is not None:
        if binding.action in ("left", "right", "up", "down"):
            return True  # meant for the trace that is about to start
        state.waiting = None  # Esc, or something else is being done
        return binding.action == "escape"
    if state.tool is None or state.tool is Tool.ANALYZE:
        return False
    if state.tool in TRACE_TOOLS:
        return _trace_key(graphs, binding, held)
    return _zoom_key(graphs, binding)


def _trace_key(graphs: Graphs, binding: Binding, held: float) -> bool:
    state = graphs.tools
    action = binding.action
    if state.trace_index not in traceable(graphs):  # deleted or hidden meanwhile
        leave(graphs)
        return False
    if action in ("left", "right"):
        state.typed = ""
        points = trace_points(graphs, state.trace_index)
        # a sequence's terms and a plot's dots are few: none is passed over
        dots = graphs.functions[state.trace_index].kind in ("sequence", "scatter", "custom")
        move = (1 if action == "right" else -1) * (1 if dots else trace_speed(held))
        if points:
            at = _here(graphs, state.trace_index, points) + move
            _trace_to(graphs, points[min(max(at, 0), len(points) - 1)][0])
        else:
            _trace_to(graphs, (state.trace_x or 0.0) + move * trace_step(graphs))
    elif action in ("up", "down"):
        # Up goes to the previous graph, wrapping (G-D11d: Up from f1 went to f3)
        _switch_graph(graphs, -1 if action == "up" else 1)
    elif action == "escape":
        if state.typed:
            state.typed = ""
        else:
            leave(graphs)
    else:
        return _typed_key(graphs, binding)
    return True


def _typed_key(graphs: Graphs, binding: Binding) -> bool:
    """Typing an x during a trace, then Enter to go there (graphs4 D11)."""
    state = graphs.tools
    action = binding.action
    if action == "insert" and graphs.functions[state.trace_index].kind == "scatter":
        return True  # a typed number does nothing there (emulator run 13, AB15)
    if action == "insert":
        if all(character in _TYPED for character in binding.arg):
            state.typed += binding.arg.replace("−", "-")
    elif action == "backspace":
        state.typed = state.typed[:-1]
    elif action == "enter":
        typed, state.typed = state.typed, ""
        try:
            x = parse_window_value(typed) if typed else None
        except ValueError:
            x = None
        if x is not None:
            if graphs.functions[state.trace_index].kind == "relation":  # the nearest at that x
                _, old = state.trace_at or (0.0, 0.0)
                points = trace_points(graphs, state.trace_index)
                x = min(points, key=lambda p: (abs(p[1] - x), abs(p[2] - old)))[0]
            _trace_to(graphs, x)
        elif not typed:
            # Enter with nothing typed leaves a point with its coordinates (R6-A3)
            graphs.keep_trace_point()
    else:
        return action in ("insert_linear", "delete")
    return True


def _zoom_key(graphs: Graphs, binding: Binding) -> bool:
    state = graphs.tools
    width, height = graphs.viewport_size
    x, y = state.pointer or (width / 2, height / 2)
    step = width / _POINTER_STEPS
    moves = {"left": (-step, 0), "right": (step, 0), "up": (0, -step), "down": (0, step)}
    if binding.action in moves:
        dx, dy = moves[binding.action]
        state.pointer = (min(max(x + dx, 0), width), min(max(y + dy, 0), height))
    elif binding.action == "enter":
        click(graphs, x, y)
    elif binding.action == "escape":
        leave(graphs)
    else:
        return False
    return True


def to_graph(graphs: Graphs, x: float, y: float) -> tuple[float, float]:
    """A screen point of the plot in graph units."""
    window = graphs.window
    width, height = graphs.viewport_size
    return (
        window.x_min + x * (window.x_max - window.x_min) / width,
        window.y_max - y * (window.y_max - window.y_min) / height,
    )


def click(graphs: Graphs, x: float, y: float) -> None:
    """A tap or Enter at screen point (x, y) while a tool is on."""
    state = graphs.tools
    state.pointer = (x, y)
    point = to_graph(graphs, x, y)
    if state.tool is Tool.ZOOM_BOX:
        if state.corner is None:
            state.corner = point
            return
        corner, state.corner = state.corner, None
        try:
            set_window(graphs, zoom_box(corner, point), user=True)
        except ValueError:
            return  # a box with no width or height does nothing; the tool asks again
        width, height = graphs.viewport_size
        state.pointer = (width / 2, height / 2)
    elif state.tool in (Tool.ZOOM_IN, Tool.ZOOM_OUT):
        factor = 0.5 if state.tool is Tool.ZOOM_IN else 2.0
        set_window(graphs, zoom_about(graphs.window, *point, factor), user=True)
        width, height = graphs.viewport_size
        state.pointer = (width / 2, height / 2)
    elif state.tool in TRACE_TOOLS:
        state.typed = ""
        points = trace_points(graphs, state.trace_index)
        if points:
            width, height = graphs.viewport_size
            shown = [graphs.window.to_screen(px, py, width, height) for _, px, py in points]
            nearest = min(range(len(points)), key=lambda n: math.dist(shown[n], (x, y)))
            _trace_to(graphs, points[nearest][0])
        else:
            _trace_to(graphs, point[0])
    else:
        _action_click(graphs, x, y, point)


def _action_click(graphs: Graphs, x: float, y: float, point: tuple[float, float]) -> None:
    """A tap with an Actions tool on: Attributes takes the curve under it, Text a place for
    text, Coordinates and Equations a point or a curve to label, Calculate a text to work out
    (emulator run 7, R7-B8, R7-B10)."""
    from cassim.devices.nspire.pages import graph_actions  # noqa: PLC0415

    state = graphs.tools
    if state.tool in (Tool.ATTRIBUTES, Tool.CONDITIONS):
        index = graph_actions.curve_at(graphs, x, y, hidden=state.tool is Tool.CONDITIONS)
        if index is not None:
            state.request = (state.tool.value, graphs.functions[index].name)
    elif state.tool is Tool.TEXT:
        state.request = ("text", f"{point[0]!r},{point[1]!r}")
    elif state.tool is Tool.COORDINATES:
        text = graph_actions.coordinates_text(graphs, x, y)
        if text is not None:
            graphs.texts.append(graph_actions.TextObject(point[0], point[1], text))
    elif state.tool is Tool.CALCULATE:
        index = graph_actions.text_at(graphs, x, y)
        if index is not None:
            graph_actions.calculate(graphs, index)
    elif state.tool is Tool.HIDE_SHOW:
        index = graph_actions.curve_at(graphs, x, y, hidden=True)
        if index is not None:
            entry = graphs.functions[index]
            entry.visible = not entry.visible
    elif state.tool is Tool.REDEFINE:
        graph_actions.redefine_click(graphs, x, y)
    elif state.tool is Tool.REGION:
        _region_click(graphs, point)


def _region_click(graphs: Graphs, point: tuple[float, float]) -> None:
    """Select > Region: one corner, then the other."""
    from cassim.devices.nspire.pages import graph_actions  # noqa: PLC0415

    state = graphs.tools
    if state.corner is None:
        if graphs.selected:
            graphs.selected.clear()  # the click after a selection only drops it (R9-B5)
            return
        state.corner = point
        return
    corner, state.corner = state.corner, None
    # the selection waits for del; the tool stays on (R9-B5)
    graphs.selected = graph_actions.region_objects(graphs, corner, point)


def drawing_region(graphs: Graphs) -> bool:
    """Select > Region has its first corner: the rectangle follows the pointer to the second."""
    state = graphs.tools
    return state.tool is Tool.REGION and state.corner is not None


def region_to(graphs: Graphs, x: float, y: float) -> None:
    """The mouse, or a finger that is down, at screen point (x, y) while a region is drawn: the
    dashed rectangle goes from the first corner to there (Simon, 2026-12-05)."""
    if drawing_region(graphs):
        graphs.tools.pointer = (x, y)


def prompt(graphs: Graphs) -> str:
    state = graphs.tools
    if state.tool is Tool.ZOOM_BOX:
        return "2nd corner?" if state.corner is not None else "1st corner?"
    if state.tool in (Tool.ZOOM_IN, Tool.ZOOM_OUT):
        return "Center?"
    return ""


def readout(graphs: Graphs) -> str:
    """The trace's coordinate label: `f2: (4.71, -2)`, or the x being typed."""
    state = graphs.tools
    if state.tool not in TRACE_TOOLS or state.trace_x is None:
        return ""
    from cassim.devices.nspire.pages import graph_curves  # noqa: PLC0415

    entry = graphs.functions[state.trace_index]
    name = graph_curves.trace_name(entry)
    if state.typed:
        return f"{name}: {entry.variable} = {state.typed}"
    digits = graphs.label_digits
    place = trace_place(graphs, state.trace_index)
    at, x, y = place or (state.trace_x, state.trace_x, None)
    if entry.kind == "polar" and (radius := graphs.radius(entry, at)) is not None:
        # r and θ, not x and y: `r1: ( 4 , 0 rad )` (emulator run 13, AB15)
        unit = " rad" if graphs.session.settings.angle.half_turn == math.pi else "°"
        return f"{name}: ({coordinate_text(radius, digits)}, {coordinate_text(at, digits)}{unit})"
    text = f"{name}: ({coordinate_text(x, digits)}, {coordinate_text(y, digits)})"
    if entry.variable in ("x", ""):  # a function, or a scatter plot's dot
        return text
    if graph_curves.as_web(graphs, entry):
        at = math.floor(at)  # a corner on the rule's line is at n + 1/2
    # `u1: ( 3 , 3.08 ), n= 3` (emulator run 12, R12-AF5)
    return f"{text}, {entry.variable}={coordinate_text(at, digits)}"


def shapes(graphs: Graphs, viewport: Viewport, colour: Callable[[str], str]) -> tuple[Shape, ...]:
    """The tool's marks: the zoom pointer and its prompt, the box being drawn, the trace points
    and the readout."""
    state = graphs.tools
    if state.tool is None:
        return ()
    window, width, height = viewport.window, viewport.width, viewport.height
    found: list[Shape] = []
    if state.tool in ACTION_TOOLS:
        # the device shows the tool's icon at the top left until Esc (R7-B10); CASSim, its name
        words = ACTION_TOOLS[state.tool]
        if state.tool is Tool.REDEFINE and state.redefined is not None:
            from cassim.devices.nspire.pages import graph_actions  # noqa: PLC0415

            words = "Redefine: click a graph, or an empty place"
            place = graph_actions.object_place(graphs, state.redefined)
            if place is not None:
                found.append(Dots((place,), "cursor", 13))
        found.append(Label(8, 4, words, 12))
        if state.tool is Tool.REGION and state.corner is not None and state.pointer is not None:
            x, y = state.pointer
            cx, cy = window.to_screen(*state.corner, width, height)
            # finely dotted, as the device draws it (R9-G10)
            found.append(
                Box(min(x, cx), min(y, cy), abs(x - cx), abs(y - cy), Stroke("ink", 1, dotted=True))
            )
        return tuple(found)
    if state.tool in ZOOM_TOOLS:
        x, y = state.pointer or (width / 2, height / 2)
        size = 6.0
        found.append(
            Segments(((x - size, y), (x + size, y), (x, y - size), (x, y + size)), Stroke("ink"))
        )
        if state.corner is not None:
            cx, cy = window.to_screen(*state.corner, width, height)
            found.append(
                Box(min(x, cx), min(y, cy), abs(x - cx), abs(y - cy), Stroke("ink", 1, dashed=True))
            )
        scale = graphs.text_scale  # the view draws text this much larger: it stays on the plot
        found.append(
            Label(
                min(x + 8, width - 70 * scale), min(y + 8, height - 16 * scale), prompt(graphs), 11
            )
        )
        return tuple(found)
    if state.tool not in TRACE_TOOLS or state.trace_x is None:
        return ()
    here = trace_place(graphs, state.trace_index)
    x_screen = window.to_screen(here[1] if here else state.trace_x, 0, width, height)[0]
    indices = traceable(graphs) if state.tool is Tool.TRACE_ALL else [state.trace_index]
    if state.tool is Tool.TRACE_ALL:
        found.append(Segments(((x_screen, 0), (x_screen, height)), Stroke("ink", 2)))
    for index in indices:
        entry = graphs.functions[index]
        place = trace_place(graphs, index)
        if place is not None:
            point = window.to_screen(place[1], place[2], width, height)
            found.append(Dots((point,), colour(entry.name), 9))
    current = graphs.functions[state.trace_index]
    found.append(
        Label(
            width - 4,
            height - 18 * graphs.text_scale,  # drawn larger on a touch screen: kept on the plot
            readout(graphs),
            13,
            colour(current.name),
            Align.RIGHT,
        )
    )
    return tuple(found)


def window_wizard(graphs: Graphs) -> Wizard:
    """Window Settings (D7): XMin, XMax, XScale, YMin, YMax, YScale, the values in full digits.
    The bounds have no ▸; the scales' ▸ offers `Auto` and `1`, not the variables (emulator run
    10, R10-B3). CASSim does not use the scales yet."""
    window = graphs.window
    scales = ("Auto", "1")
    fields = (
        Field("xmin", "XMin", window_text(window.x_min)),
        Field("xmax", "XMax", window_text(window.x_max)),
        Field("xscale", "XScale", "Auto", suggestions=scales),
        Field("ymin", "YMin", window_text(window.y_min)),
        Field("ymax", "YMax", window_text(window.y_max)),
        Field("yscale", "YScale", "Auto", suggestions=scales),
    )
    return Wizard(
        "Window settings",
        fields,
        steps=lambda values: [Binding("graphs", f"window:{_window_argument(values)}")],
        check=_window_problems,
        variables=False,
    )


def _window_values(values: Mapping[str, str]) -> list[float]:
    return [parse_window_value(values.get(name, "")) for name in _WINDOW_NAMES]


def _window_argument(values: Mapping[str, str]) -> str:
    return ",".join(repr(value) for value in _window_values(values))


def _window_problems(values: Mapping[str, str]) -> list[str]:
    problems = []
    for name, label in zip(_WINDOW_NAMES, ("XMin", "XMax", "YMin", "YMax"), strict=True):
        try:
            parse_window_value(values.get(name, ""))
        except ValueError:
            problems.append(f"{label}: enter a number")
    if problems:
        return problems
    x_min, x_max, y_min, y_max = _window_values(values)
    if x_min >= x_max:
        problems.append("XMin must be less than XMax")
    if y_min >= y_max:
        problems.append("YMin must be less than YMax")
    return problems


def apply_window(graphs: Graphs, argument: str) -> None:
    bounds = [float(value) for value in argument.split(",")]
    if len(bounds) != len(_WINDOW_NAMES):
        msg = "a window needs four values"
        raise ValueError(msg)
    set_window(graphs, Window(*bounds), user=True)


def trace_step_wizard(graphs: Graphs) -> Wizard:
    """Trace Step… (R5-D11): Automatic, or Enter Value… with the value."""
    step = graphs.tools.trace_step
    fields = (
        Field(
            "mode",
            "Trace Step",
            "auto" if step is None else "value",
            choices=(("auto", "Automatic"), ("value", "Enter Value…")),
        ),
        # needed only for Enter Value…, which `_trace_step_problems` checks
        Field("value", "Value", "" if step is None else window_text(step), optional=True),
    )
    return Wizard(
        "Trace step",
        fields,
        steps=lambda values: [
            Binding(
                "graphs",
                "trace_step:auto"
                if values["mode"] == "auto"
                else f"trace_step:{parse_window_value(values['value'])!r}",
            )
        ],
        check=_trace_step_problems,
    )


def _trace_step_problems(values: Mapping[str, str]) -> list[str]:
    if values.get("mode") != "value":
        return []
    try:
        step = parse_window_value(values.get("value", ""))
    except ValueError:
        return ["Value: enter a number"]
    return [] if step > 0 else ["Value: the step must be more than 0"]


def set_trace_step(graphs: Graphs, argument: str) -> None:
    if argument == "auto":
        graphs.tools.trace_step = None
        return
    step = float(argument)
    if not math.isfinite(step) or step <= 0:
        msg = "a trace step must be a positive number"
        raise ValueError(msg)
    graphs.tools.trace_step = step


def _action_result(graphs: Graphs, verb: str, rest: str) -> None:
    """What an Actions dialog or a drag sends back: `attributes:f1:{json}`, `text:x,y:words`,
    and a moved point, text or label: `drag_point:index,x,y`, `drag_text:index,x,y`,
    `drag_label:f1,x,y`, `drag_pointlabel:index,x,y` (where it now is, in screen pixels)."""
    import json  # noqa: PLC0415

    from cassim.devices.nspire.pages import graph_actions  # noqa: PLC0415

    if verb == "drag_begin":
        graphs.remember()
    elif verb == "delete_all":
        graphs.delete_all()
    elif verb == "attributes":
        name, _, values = rest.partition(":")
        graph_actions.apply_attributes(graphs, name, json.loads(values))
    elif verb == "redefine":  # a point's own menu: it is the one taken
        start(graphs, Tool.REDEFINE)
        graphs.tools.redefined = int(rest)
    elif verb == "conditions":
        name, _, values = rest.partition(":")
        graph_actions.apply_conditions(graphs, name, json.loads(values))
    elif verb == "text":
        place, _, words = rest.partition(":")
        x, y = (float(value) for value in place.split(","))
        if words.strip():
            graphs.texts.append(graph_actions.TextObject(x, y, words))
    else:
        which, x, y = rest.split(",")
        if verb == "drag_point":
            graph_actions.move_point(graphs, int(which), float(x), float(y))
        elif verb == "drag_text":
            graph_actions.move_text(graphs, int(which), float(x), float(y))
        elif verb == "drag_pointlabel":
            graph_actions.move_point_label(graphs, int(which), float(x), float(y))
        else:
            graph_actions.place_label(graphs, which, float(x), float(y))


def _pointer(graphs: Graphs, verb: str, rest: str) -> None:
    """A pointer on the plot (`graph_drag`): `grab:x,y` (the keypad's click with no tool on),
    `press:mouse,x,y` (a drag starts; `mouse`, `touch` or `hold`, a finger held still first),
    `move:x,y`, `release:`, `cancel:` and `select:mouse,x,y` (a plain click with no tool on:
    it only selects, R9-G1)."""
    from cassim.devices.nspire.pages import graph_drag  # noqa: PLC0415

    if verb == "select":
        by, x, y = rest.split(",")
        graph_drag.select(graphs, float(x), float(y), by)
    elif verb == "release":
        graph_drag.release(graphs)
    elif verb == "cancel":
        graph_drag.cancel(graphs)
    elif verb == "press":
        by, x, y = rest.split(",")
        graph_drag.press(graphs, float(x), float(y), by)
    else:
        x, y = (float(value) for value in rest.split(","))
        (graph_drag.grab if verb == "grab" else graph_drag.move)(graphs, x, y)


def perform(graphs: Graphs, argument: str) -> None:
    """A `graphs` action that is not a dialog: `zoom:fit`, `tool:trace`, `tap:x,y`,
    `window:a,b,c,d`, `trace_step:0.5` or `escape`."""
    verb, _, rest = argument.partition(":")
    if verb == "zoom":
        zoom(graphs, rest)
    elif verb == "tool":
        start(graphs, Tool(rest))
    elif verb == "tap":
        if graphs.tools.tool is not None:
            x, y = (float(value) for value in rest.split(","))
            click(graphs, x, y)
    elif verb == "window":
        apply_window(graphs, rest)
    elif verb == "trace_step":
        set_trace_step(graphs, rest)
    elif verb == "drag_curve":
        from cassim.devices.nspire.pages import graph_drag  # noqa: PLC0415

        which, x0, y0, x1, y1 = rest.split(",")
        graph_drag.drag_curve(graphs, int(which), (float(x0), float(y0)), (float(x1), float(y1)))
    elif verb in ("grab", "press", "move", "release", "cancel", "select"):
        _pointer(graphs, verb, rest)
    elif verb in (
        "drag_begin",  # a point, text or label starts moving: one undo step
        "delete_all",
        "attributes",
        "conditions",
        "redefine",
        "text",
        "drag_point",
        "drag_text",
        "drag_label",
        "drag_pointlabel",
    ):
        _action_result(graphs, verb, rest)
    elif verb == "escape":
        leave(graphs)
        graphs.selected.clear()
    else:
        msg = f"unknown graphs action {argument!r}"
        raise ValueError(msg)


def window_zoom_menu() -> MenuItem:
    """Menu > 4 Window / Zoom, numbered as on the device (graphs4 D1)."""
    items = (
        ("1", "Window Settings…", "dialog:window"),
        ("2", "Zoom – Box", "zoom:box"),
        ("3", "Zoom – In", "zoom:in"),
        ("4", "Zoom – Out", "zoom:out"),
        ("5", "Zoom – Standard", "zoom:standard"),
        ("6", "Zoom – Quadrant 1", "zoom:quadrant1"),
        ("7", "Zoom – User", "zoom:user"),
        ("8", "Zoom – Trig", "zoom:trig"),
        ("9", "Zoom – Data", "zoom:data"),
        ("A", "Zoom – Fit", "zoom:fit"),
        ("B", "Zoom – Square", "zoom:square"),
        ("C", "Zoom – Decimal", "zoom:decimal"),
    )
    return MenuItem(
        "Window / zoom",
        key="4",
        items=tuple(MenuItem(label, "graphs", argument, key=k) for k, label, argument in items),
    )


def trace_menu() -> MenuItem:
    """Menu > 5 Trace (graphs4 D1); Path Plot and the geometry traces are not built."""
    return MenuItem(
        "Trace",
        key="5",
        items=(
            MenuItem("Graph trace", "graphs", "tool:trace", key="1"),
            MenuItem("Trace all", "graphs", "tool:trace_all", key="2"),
            MenuItem("Trace step…", "graphs", "dialog:trace_step", key="3"),
            MenuItem("Path plot", key="4", enabled=False),
            MenuItem("Geometry trace", key="5", enabled=False),
            MenuItem("Erase geometry trace", key="6", enabled=False),
        ),
    )
