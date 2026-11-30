"""Function Graphs page data and scenes (FR-GRAPH-003, FR-GRAPH-004, FR-GRAPH-006)."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from cassim.core.compat.math_source import compile_math_source
from cassim.core.values import Expr
from cassim.device.clipboard import Clipboard
from cassim.device.editor import EMPTY_SLOT, Row, row_latex
from cassim.device.editor_ast import row_from_text
from cassim.device.engine import RemoteSession, graph_compile_op
from cassim.device.entry_session import EntrySession
from cassim.device.keys import Binding
from cassim.devices.nspire.pages import graph_actions, graph_analyze, graph_tools
from cassim.doc.document import PageType
from cassim.graph.sampling import (
    FINE,
    ROUGH,
    CompiledFunction,
    Viewport,
    Window,
    sample_function,
    tick_values,
)
from cassim.graph.scene import Align, Dots, Label, Layer, Scene, Segments, Stroke

if TYPE_CHECKING:
    from collections.abc import Callable, Generator

    from cassim.core.session import Session
    from cassim.doc.document import Page, Problem
    from cassim.graph.scene import Shape

_FUNCTION_RE = re.compile(r"f([1-9]\d?)$")
_MAX_FUNCTION_NUMBER = 99
_WINDOW_FIELDS = 4
# The device's default colours in order (emulator run 5, R5-D36; f8 is blue again, G-D12h).
# Names are theme tokens; `ink` is TI's black, the screen's foreground colour.
FUNCTION_COLOURS = (
    "graph_blue",
    "graph_red",
    "ink",
    "graph_magenta",
    "graph_green",
    "graph_orange",
    "graph_brown",
)


def function_colour(name: str) -> str:
    """A function's colour follows its number, so it is the same on every page of a Problem."""
    match = _FUNCTION_RE.fullmatch(name)
    number = int(match[1]) if match is not None else 1
    return FUNCTION_COLOURS[(number - 1) % len(FUNCTION_COLOURS)]


_RELATIONS = frozenset("<>≤≥≠")


def graph_definition(expression: str) -> str:
    """The definition a graph entry stores. A restriction typed with `|` and an inequality
    (`x^2|x>0`, `x^2|-1<x<2`) is kept as a one-piece piecewise, as on the device (graphs4 D13),
    so the graph and the function are undefined outside it; a `|` substitution is left alone."""
    depth = 0
    bar = -1
    for index, character in enumerate(expression):
        if character in "([{":
            depth += 1
        elif character in ")]}":
            depth -= 1
        elif character == "|" and depth == 0:
            bar = index
    if bar <= 0:
        return expression
    value, condition = expression[:bar].strip(), expression[bar + 1 :].strip()
    if not value or not _RELATIONS & set(condition):
        return expression
    return f"when({condition},{value})"


def label_latex(root: Row, is_defined: Callable[[str], bool]) -> str:
    """A function's label as the device draws it (emulator run 6, R6-A9): a restriction as a
    one-row brace, `f9(x)={x², x>0`, and a piecewise template's empty last condition as
    `Else`, `f10(x)={x+1, x<0 ; x², Else`."""
    if "|" in root:
        bar = len(root) - 1 - root[::-1].index("|")
        condition = _trimmed(root[bar + 1 :])
        if bar > 0 and any(node in _RELATIONS for node in condition):
            value = row_latex(_trimmed(root[:bar]), is_defined)
            return rf"\begin{{cases}}{value}, & {row_latex(condition, is_defined)}\end{{cases}}"
    shown = row_latex(root, is_defined)
    return shown.replace(rf", & {EMPTY_SLOT}\end{{cases}}", r", & \mathrm{Else}\end{cases}")


PLOTTING = "Plotting…"  # in place of an error while the engine compiles a function
AXIS_REACH = 6.0  # pixels from an axis at which a drag takes the axis, not the plane
AXIS_ORIGIN_GAP = 10.0  # pixels round the origin where a drag stays a pan


def axis_grabbed(origin: tuple[float, float], start: tuple[float, float]) -> str | None:
    """Which axis a drag starting at `start` takes: "x" on the x axis, "y" on the y axis,
    None for the plane (a pan). Near the origin the distance to it means nothing, so a pan."""
    dx, dy = start[0] - origin[0], start[1] - origin[1]
    if abs(dy) <= AXIS_REACH and abs(dx) > AXIS_ORIGIN_GAP:
        return "x"
    if abs(dx) <= AXIS_REACH and abs(dy) > AXIS_ORIGIN_GAP:
        return "y"
    return None


def axis_drag_factor(
    axis: str, origin: tuple[float, float], before: tuple[float, float], after: tuple[float, float]
) -> float:
    """The zoom an axis drag makes about the origin: the distance from the origin before over
    the distance after. Dragging a tick away from the origin zooms in, toward it zooms out. A
    drag across the origin does nothing.

    CASSim applies it to the dragged axis alone (Simon, 2026-11-30): a pinch or the menu zooms
    both. On the device a plain drag takes the other axis with it (emulator run 6, R6-A1,
    Handheld view: x 50 px out took -10..10 to -4.18..4.18 and y with it)."""
    index = 0 if axis == "x" else 1
    old, new = before[index] - origin[index], after[index] - origin[index]
    if old == 0 or new == 0 or (old > 0) != (new > 0):
        return 1.0
    return old / new


def _trimmed(row: Row) -> Row:
    """A row without spaces at its ends."""
    start, end = 0, len(row)
    while start < end and row[start] == " ":
        start += 1
    while end > start and row[end - 1] == " ":
        end -= 1
    return row[start:end]


class GridStyle(StrEnum):
    NONE = "none"
    DOT = "dot"
    LINED = "lined"


_ANS = re.compile(r"\bans\b", re.IGNORECASE)
GRAPH_ANS = "Ans cannot be used in a graph: type the value or expression instead."


@dataclass
class FunctionEntry:
    name: str
    editing: EntrySession = field(repr=False)  # no `Ans` in front of an operator typed first
    expression: str = ""
    latex: str = ""
    visible: bool = True
    source: str | None = field(default=None, repr=False)
    compiled: CompiledFunction | None = field(default=None, repr=False)
    error: str = ""


class Graphs:
    """A Graphs page's function definitions and view settings."""

    def __init__(
        self,
        session: Session | RemoteSession,
        reserved: tuple[str, ...] = (),
        clipboard: Clipboard | None = None,
    ) -> None:
        self.session = session
        self.clipboard = clipboard if clipboard is not None else Clipboard()
        self.window = Window()
        self.show_axes = True
        self.show_end_values = True
        # The entry line shows on a new page, and goes after Enter or Esc so the plot has the
        # room, as on the device; Tab, ctrl+G, Menu > Graph entry/edit or typing bring it back
        # (Simon, 2026-11-30)
        self.entry_shown = True
        self.grid_style = GridStyle.NONE
        self._reserved_names = set(reserved)
        first = self._next_function_name(reserved)
        self.functions = [self._entry(first)] if int(first[1:]) <= _MAX_FUNCTION_NUMBER else []
        self.active_index = 0
        self._next_name = int(first[1:]) + 1
        self._viewport_width = 1.0
        self._viewport_height = 1.0
        self.tools = graph_tools.ToolState()
        # Analyze Graph results kept on the page, worked out again at each draw (R5-D32)
        self.objects: list[graph_analyze.AnalysisObject] = []
        # Actions (emulator run 7, R7-B8, R7-B10): each graph's attributes by name, and text
        self.attributes: dict[str, graph_actions.Attributes] = {}
        self.texts: list[graph_actions.TextObject] = []
        # where a curve's label was dragged to, in graph units, by function name
        self.label_places: dict[str, tuple[float, float]] = {}

    @property
    def viewport_size(self) -> tuple[float, float]:
        """The plot's size in pixels when the scene was last built."""
        return self._viewport_width, self._viewport_height

    def _entry(self, name: str) -> FunctionEntry:
        return FunctionEntry(name, EntrySession(self.clipboard))

    def _next_function_name(self, reserved: tuple[str, ...]) -> str:
        numbers = [
            int(match[1])
            for name in (
                *(variable.name for variable in self.session.variables()),
                *reserved,
            )
            if (match := _FUNCTION_RE.fullmatch(name)) is not None
        ]
        return f"f{max(numbers, default=0) + 1}"

    def add_function(self) -> FunctionEntry:
        if self._next_name > _MAX_FUNCTION_NUMBER:
            msg = "all graph function slots are in use"
            raise ValueError(msg)
        name = f"f{self._next_name}"
        while self.session.is_defined(name) or name in self._reserved_names:
            self._next_name += 1
            if self._next_name > _MAX_FUNCTION_NUMBER:
                msg = "all graph function slots are in use"
                raise ValueError(msg)
            name = f"f{self._next_name}"
        entry = self._entry(name)
        self._next_name += 1
        self.functions.append(entry)
        return entry

    def reserve_function_name(self, name: str) -> None:
        self._reserved_names.add(name)

    @property
    def entry_visible(self) -> bool:
        """The entry line is on the screen: asked for, or it has an error to show."""
        if self.entry_shown or not self.functions:
            return self.entry_shown
        error = self.functions[self.active_index].error
        return bool(error) and error != PLOTTING

    def edit(self, binding: Binding) -> None:
        if self.functions:
            self.functions[self.active_index].editing.perform(binding)

    def submit_editor(self, index: int) -> None:
        if not 0 <= index < len(self.functions):
            msg = f"no graph function at index {index}"
            raise IndexError(msg)
        self.active_index = index
        editor = self.functions[index].editing.editor
        editor.complete_brackets()
        self.submit(index, editor.linear())

    def submit(self, index: int, expression: str) -> None:
        if not 0 <= index < len(self.functions):
            msg = f"no graph function at index {index}"
            raise IndexError(msg)
        entry = self.functions[index]
        expression = expression.strip()
        editor = entry.editing.editor
        if editor.linear() != expression:
            # Parsed, so a saved fraction or power comes back as its template (decision 0035)
            editor.clear()
            editor.root = row_from_text(expression)
            editor.pos = len(editor.root)
            entry.editing.forget_undo()
        if not expression:
            entry.error = "Enter an expression for the function."
            return
        if _ANS.search(expression):
            # offered by the Catalog and the ans key, but refused on Enter (emulator run 7,
            # R7-B11); the text stays to be edited. CASSim's own wording.
            entry.error = GRAPH_ANS
            return
        if entry.expression != expression:
            self.label_places.pop(entry.name, None)  # where the old curve's label was put
        entry.expression = expression
        entry.latex = label_latex(editor.root, self.session.is_defined)
        entry.error = ""
        entry.compiled = None
        entry.source = None
        if isinstance(self.session, RemoteSession):
            self.session.outbox.append(graph_compile_op(entry.name, graph_definition(expression)))
            entry.error = PLOTTING
        else:
            self._compile_local(self.session, entry)
        next_name = f"f{self._next_name}"
        if (
            index == len(self.functions) - 1
            and self._next_name <= _MAX_FUNCTION_NUMBER
            and not self.session.is_defined(next_name)
            and next_name not in self._reserved_names
        ):
            self.add_function()

    def _compile_local(self, session: Session, entry: FunctionEntry) -> None:
        from cassim.core.compat.sympy_adapter import compile_math  # noqa: PLC0415 (lazy SymPy import)

        definition = session.eval(f"{entry.name}(x):={graph_definition(entry.expression)}")
        if definition.error is not None:
            entry.error = definition.error
            return
        parameter = "_cassim_graph_parameter"
        while session.is_defined(parameter):
            parameter += "_"
        expanded = session.preview(f"{entry.name}({parameter})")
        variable = session.preview(parameter)
        if expanded.error is not None or not isinstance(expanded.value, Expr):
            entry.error = expanded.error or "Graph function must be real-valued."
            return
        if variable.error is not None or not isinstance(variable.value, Expr):
            entry.error = "Could not create graph parameter."
            return
        try:
            source, _ = compile_math(expanded.value.raw, variable.value.raw)
            entry.source = source
            entry.compiled = CompiledFunction(source, compile_math_source(source))
        except ValueError as error:
            entry.error = str(error)

    def update(self) -> None:
        if not isinstance(self.session, RemoteSession):
            return
        calculated, self.session.graph_calc_inbox[:] = list(self.session.graph_calc_inbox), []
        for reply in calculated:
            graph_actions.place_calculation(self, reply["index"], reply["text"])
        for entry in self.functions:
            replies = self.session.graph_inbox.pop(entry.name, [])
            if not replies:
                continue
            reply = replies[-1]
            entry.source = reply["source"]
            entry.error = reply["error"] or ""
            entry.compiled = (
                None
                if entry.source is None
                else CompiledFunction(entry.source, compile_math_source(entry.source))
            )

    def set_window(self, window: Window) -> None:
        self.window = window

    def set_view(self, option: str) -> None:
        if option == "axes":
            self.show_axes = not self.show_axes
        elif option == "end-values":
            if self.show_axes:
                self.show_end_values = not self.show_end_values
        else:
            self.grid_style = GridStyle(option)

    def toggle(self, name: str) -> None:
        entry = next((item for item in self.functions if item.name == name), None)
        if entry is None:
            msg = f"no graph function named {name!r}"
            raise ValueError(msg)
        entry.visible = not entry.visible

    def select_function(self, index: int) -> FunctionEntry:
        if not 0 <= index < len(self.functions):
            raise IndexError(f"no graph function at index {index}")
        self.active_index = index
        return self.functions[index]

    def move_function(self, step: int) -> FunctionEntry:
        if not self.functions:
            raise ValueError("no graph functions to select")
        self.active_index = (self.active_index + step) % len(self.functions)
        return self.functions[self.active_index]

    def select_empty_function(self) -> FunctionEntry:
        index = next(
            (
                item
                for item, entry in enumerate(self.functions)
                if not entry.expression and entry.editing.editor.is_empty
            ),
            len(self.functions) - 1,
        )
        return self.select_function(index)

    def zoom(self, factor: float) -> None:
        self.gesture(0, 0, factor, self._viewport_width / 2, self._viewport_height / 2)

    def keep_trace_point(self) -> None:
        """Enter during a trace leaves the traced point on the page with its coordinates; it
        stays after Esc and moves with the function (emulator run 6, R6-A3)."""
        state = self.tools
        if state.trace_x is None or not 0 <= state.trace_index < len(self.functions):
            return
        name = self.functions[state.trace_index].name
        self.objects.append(graph_analyze.AnalysisObject("point", (name,), (state.trace_x,)))

    def gesture(  # noqa: PLR0913, PLR0917
        self, dx: float, dy: float, factor: float, x: float, y: float, axis: str = ""
    ) -> None:
        """Pan in screen pixels and zoom around a screen-space focal point. With `axis` "x" or
        "y" the zoom changes that axis alone (a drag along it)."""
        values = (dx, dy, factor, x, y)
        if not all(math.isfinite(value) for value in values) or factor <= 0:
            msg = "graph gesture values must be finite and zoom must be positive"
            raise ValueError(msg)
        width, height = self._viewport_width, self._viewport_height
        window = self.window
        x_shift = dx * (window.x_max - window.x_min) / width
        y_shift = dy * (window.y_max - window.y_min) / height
        window = Window(
            window.x_min - x_shift,
            window.x_max - x_shift,
            window.y_min + y_shift,
            window.y_max + y_shift,
        )
        if factor != 1:
            x_anchor = window.x_min + x * (window.x_max - window.x_min) / width
            y_anchor = window.y_max - y * (window.y_max - window.y_min) / height
            x_span = (window.x_max - window.x_min) * (1 if axis == "y" else factor)
            y_span = (window.y_max - window.y_min) * (1 if axis == "x" else factor)
            x_min = x_anchor - x * x_span / width
            y_max = y_anchor + y * y_span / height
            window = Window(x_min, x_min + x_span, y_max - y_span, y_max)
        self.window = window

    def scene(self, width: float, height: float, *, rough: bool = False) -> Scene:
        """The page drawn at `width` by `height`. `rough` samples the curves from a coarse mesh,
        for the redraws while a pinch, drag or resize is still going (a full one follows)."""
        viewport = Viewport(self.window, max(width, 120), max(height, 100))
        self._viewport_width, self._viewport_height = viewport.width, viewport.height
        scene = Scene(
            viewport.width,
            viewport.height,
            (
                Layer(
                    "grid",
                    (
                        *_grid_shapes(viewport, self.grid_style),
                        *(_axis_shapes(viewport, self.show_end_values) if self.show_axes else ()),
                    ),
                ),
                Layer(
                    "curves",
                    tuple(
                        shape
                        for entry in self.functions
                        if entry.visible and entry.compiled is not None
                        for shape in self._curve_shapes(entry, viewport, rough=rough)
                    ),
                ),
                Layer("text", self._text_shapes(viewport)),
                Layer("analysis", graph_analyze.object_shapes(self, viewport)),
                Layer(
                    "tool",
                    (
                        *graph_tools.shapes(self, viewport, function_colour),
                        *graph_analyze.tool_shapes(self, viewport),
                    ),
                ),
            ),
        )
        return scene

    def _curve_shapes(
        self, entry: FunctionEntry, viewport: Viewport, *, rough: bool = False
    ) -> tuple[Shape, ...]:
        """A graph drawn with its attributes: weight, style, discrete points, and its label once
        a label style has been chosen for it (emulator run 7, R7-B8)."""
        compiled = entry.compiled
        if compiled is None:
            return ()
        found = self.attributes.get(entry.name)
        colour = function_colour(entry.name)
        mesh = ROUGH if rough else FINE
        if found is None:
            return sample_function(compiled, viewport, stroke=Stroke(colour, 2), mesh=mesh)
        window = viewport.window
        shapes: list[Shape] = []
        if found.discrete:
            step = found.step or (window.x_max - window.x_min) / (found.points + 1)
            dots = []
            for n in range(1, found.points + 1):
                x = window.x_min + n * step
                try:
                    y = float(compiled(x))
                except ArithmeticError, TypeError, ValueError:
                    continue
                if math.isfinite(y):
                    dots.append(window.to_screen(x, y, viewport.width, viewport.height))
            shapes.append(Dots(tuple(dots), colour, 2 + 2 * found.weight))
        else:
            stroke = Stroke(
                colour,
                graph_actions.WEIGHT_PIXELS[found.weight],
                dashed=found.style == 2,  # noqa: PLR2004 (Dashed)
                dotted=found.style == 1,
            )
            shapes.extend(sample_function(compiled, viewport, stroke=stroke, mesh=mesh))
        label = self._label(entry, found, viewport)
        if label is not None:
            shapes.append(label)
        return tuple(shapes)

    def _label(
        self, entry: FunctionEntry, found: graph_actions.Attributes, viewport: Viewport
    ) -> Label | None:
        """The graph's label near the right of the window, in its label style."""
        compiled = entry.compiled
        window = viewport.window
        x = window.x_min + 0.8 * (window.x_max - window.x_min)
        try:
            y = float(compiled(x)) if compiled is not None else math.nan
        except ArithmeticError, TypeError, ValueError:
            return None
        if not math.isfinite(y):
            return None
        sx, sy = window.to_screen(x, y, viewport.width, viewport.height)
        if not 0 <= sy <= viewport.height:
            return None
        text = graph_actions.label_text(entry, found.label)
        return Label(sx, max(sy - 20, 0), text, 12, function_colour(entry.name), Align.RIGHT)

    def _text_shapes(self, viewport: Viewport) -> tuple[Shape, ...]:
        window = viewport.window
        return tuple(
            Label(*window.to_screen(item.x, item.y, viewport.width, viewport.height), item.text, 13)
            for item in self.texts
        )


def _grid_shapes(viewport: Viewport, style: GridStyle) -> list[Shape]:
    if style is GridStyle.NONE:
        return []
    window, width, height = viewport.window, viewport.width, viewport.height
    xs = [
        window.to_screen(value, 0, width, height)[0]
        for value in tick_values(window.x_min, window.x_max)
    ]
    ys = [
        window.to_screen(0, value, width, height)[1]
        for value in tick_values(window.y_min, window.y_max)
    ]
    if style is GridStyle.DOT:
        return [Dots(tuple((x, y) for x in xs for y in ys), "grid", 2)]
    points = [(point) for x in xs for point in ((x, 0), (x, height))]
    points.extend(point for y in ys for point in ((0, y), (width, y)))
    return [Segments(tuple(points), Stroke("grid", 0.6))]


def _axis_shapes(viewport: Viewport, show_end_values: bool) -> list[Shape]:
    window, width, height = viewport.window, viewport.width, viewport.height
    origin_x, origin_y = window.to_screen(0, 0, width, height)
    segments: list[tuple[float, float]] = []
    labels: list[Shape] = []
    tick_size = 3.0
    if window.y_min <= 0 <= window.y_max:
        segments.extend(((0, origin_y), (width, origin_y)))
        segments.extend(((width - 5, origin_y - 4), (width, origin_y)))
        segments.extend(((width - 5, origin_y + 4), (width, origin_y)))
        ticks = tick_values(window.x_min, window.x_max)
        for value in ticks:
            x, _ = window.to_screen(value, 0, width, height)
            segments.extend(((x, origin_y - tick_size), (x, origin_y + tick_size)))
        label_y = min(max(origin_y + 4, 0), height - 12)
        minimum, maximum = _format_end_values(window.x_min, window.x_max)
        if show_end_values:
            labels.extend(
                (
                    Label(2, label_y, minimum, 10, "axis"),
                    Label(width - 2, label_y, maximum, 10, "axis", Align.RIGHT),
                )
            )
        labels.append(Label(width - 4, max(origin_y - 15, 0), "x", 11, "axis", Align.RIGHT))
        positive = (
            next((value for value in ticks if 0 < value < window.x_max), None)
            if window.x_min <= 0
            else None
        )
        if positive is not None:
            x, _ = window.to_screen(positive, 0, width, height)
            labels.append(Label(x + 3, label_y, _format_tick(positive), 10, "axis"))
    if window.x_min <= 0 <= window.x_max:
        segments.extend(((origin_x, 0), (origin_x, height)))
        segments.extend(((origin_x - 4, 5), (origin_x, 0)))
        segments.extend(((origin_x + 4, 5), (origin_x, 0)))
        ticks = tick_values(window.y_min, window.y_max)
        for value in ticks:
            _, y = window.to_screen(0, value, width, height)
            segments.extend(((origin_x - tick_size, y), (origin_x + tick_size, y)))
        label_x = max(origin_x - 6, 0)
        minimum, maximum = _format_end_values(window.y_min, window.y_max)
        if show_end_values:
            labels.extend(
                (
                    Label(label_x, 1, maximum, 10, "axis", Align.RIGHT),
                    Label(label_x, height - 12, minimum, 10, "axis", Align.RIGHT),
                )
            )
        labels.append(Label(min(origin_x + 5, width - 11), 1, "y", 11, "axis"))
        positive = (
            next((value for value in ticks if 0 < value < window.y_max), None)
            if window.y_min <= 0
            else None
        )
        if positive is not None:
            _, y = window.to_screen(0, positive, width, height)
            labels.append(
                Label(label_x, max(y - 12, 0), _format_tick(positive), 10, "axis", Align.RIGHT)
            )
    return [Segments(tuple(segments), Stroke("axis", 1.2)), *labels] if segments else []


def _format_end_values(minimum: float, maximum: float) -> tuple[str, str]:
    for precision in range(3, 18):
        labels = (f"{minimum:.{precision}g}", f"{maximum:.{precision}g}")
        if labels[0] != labels[1]:
            return labels
    return (repr(minimum), repr(maximum))


def _format_tick(value: float) -> str:
    return f"{value:.3g}" if math.isfinite(value) else ""


def new_graphs(problem: Problem) -> Graphs:
    reserved = tuple(
        entry.name
        for page in problem.pages
        if (graphs := graphs_of(page)) is not None
        for entry in graphs.functions
        if entry.expression
    )
    return Graphs(problem.session, reserved, problem.clipboard)


def dump_graphs(graphs: Graphs) -> dict[str, Any]:
    from cassim.devices.nspire.pages import dump_nodes  # noqa: PLC0415

    return {
        "window": [
            graphs.window.x_min,
            graphs.window.x_max,
            graphs.window.y_min,
            graphs.window.y_max,
        ],
        "show_axes": graphs.show_axes,
        "show_end_values": graphs.show_end_values,
        "entry_shown": graphs.entry_shown,
        "grid_style": graphs.grid_style.value,
        "objects": [item.dump() for item in graphs.objects],
        "attributes": {name: found.dump() for name, found in graphs.attributes.items()},
        "texts": [item.dump() for item in graphs.texts],
        "label_places": {name: list(place) for name, place in graphs.label_places.items()},
        "active": graphs.active_index,
        "functions": [
            {
                "name": item.name,
                "expression": item.expression,
                "visible": item.visible,
                "nodes": dump_nodes(item.editing.editor.root),
            }
            for item in graphs.functions
            if item.expression or not item.editing.editor.is_empty
        ],
    }


def _load_objects(graphs: Graphs, data: dict[str, Any]) -> None:
    objects = data.get("objects")
    if isinstance(objects, list):
        loaded = (graph_analyze.AnalysisObject.load(item) for item in objects)
        graphs.objects = [item for item in loaded if item is not None]
    attributes = data.get("attributes")
    if isinstance(attributes, dict):
        graphs.attributes = {
            str(name): graph_actions.Attributes.load(found) for name, found in attributes.items()
        }
    texts = data.get("texts")
    if isinstance(texts, list):
        kept = (graph_actions.TextObject.load(item) for item in texts)
        graphs.texts = [item for item in kept if item is not None]
    places = data.get("label_places")
    if isinstance(places, dict):
        graphs.label_places = {
            str(name): (float(place[0]), float(place[1]))
            for name, place in places.items()
            if _is_place(place)
        }


def _is_place(place: object) -> bool:
    """Two finite numbers, as a saved label place is."""
    pair = 2
    return (
        isinstance(place, list)
        and len(place) == pair
        and all(
            isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v)
            for v in place
        )
    )


def _load_active(graphs: Graphs, data: dict[str, Any]) -> None:
    active = data.get("active")
    if (
        isinstance(active, int)
        and not isinstance(active, bool)
        and 0 <= active < len(graphs.functions)
    ):
        graphs.active_index = active


def load_graphs(
    page_type: PageType, problem: Problem, data: dict[str, Any]
) -> Generator[Any, None, Graphs]:
    from cassim.devices.nspire.pages import load_nodes  # noqa: PLC0415

    graphs = new_graphs(problem)
    graphs.show_axes = data.get("show_axes") is not False
    graphs.show_end_values = data.get("show_end_values") is not False
    graphs.entry_shown = data.get("entry_shown") is not False
    grid_style = data.get("grid_style")
    if isinstance(grid_style, str) and grid_style in {style.value for style in GridStyle}:
        graphs.grid_style = GridStyle(grid_style)
    window = data.get("window")
    if (
        isinstance(window, list)
        and len(window) == _WINDOW_FIELDS
        and all(isinstance(value, int | float) and not isinstance(value, bool) for value in window)
    ):
        bounds = tuple(float(value) for value in window)
        if (
            all(math.isfinite(value) for value in bounds)
            and bounds[0] < bounds[1]
            and bounds[2] < bounds[3]
        ):
            graphs.window = Window(*bounds)
    entries = data.get("functions")
    if isinstance(entries, list):
        saved_entries: list[tuple[str, str, dict[str, Any]]] = []
        for saved in entries:
            if not isinstance(saved, dict):
                continue
            name, expression = saved.get("name"), saved.get("expression")
            if not isinstance(name, str) or not _FUNCTION_RE.fullmatch(name):
                continue
            if not isinstance(expression, str):
                continue
            saved_entries.append((name, expression, saved))
        if saved_entries:
            graphs.functions = [graphs._entry(name) for name, _, _ in saved_entries]
            graphs._next_name = max(
                graphs._next_name, max(int(name[1:]) for name, _, _ in saved_entries) + 1
            )
        for index, (name, expression, saved) in enumerate(saved_entries):
            entry = graphs.functions[index]
            graphs.reserve_function_name(name)
            entry.visible = saved.get("visible") is not False
            if expression.strip():
                graphs.submit(index, expression)
            nodes = saved.get("nodes")
            if isinstance(nodes, str | list):
                editor = entry.editing.editor
                editor.clear()
                editor.root = load_nodes(nodes)
                editor.pos = len(editor.root)
                entry.editing.forget_undo()
    _load_objects(graphs, data)
    _load_active(graphs, data)
    yield from ()
    return graphs


def graphs_of(page: Page | None) -> Graphs | None:
    return page.model if page is not None and isinstance(page.model, Graphs) else None
