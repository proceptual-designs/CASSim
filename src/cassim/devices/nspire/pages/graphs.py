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
from cassim.device.engine import RemoteSession, graph_calc_op, graph_compile_op
from cassim.device.entry_session import EntryRules, EntrySession
from cassim.device.keys import Binding
from cassim.devices.nspire.pages import (
    graph_actions,
    graph_analyze,
    graph_axis,
    graph_drag,
    graph_table,
    graph_tools,
    notes,
)
from cassim.doc.document import PageType
from cassim.graph.sampling import (
    FINE,
    ROUGH,
    CompiledFunction,
    Viewport,
    Window,
    sample_function,
)
from cassim.graph.scene import Box, Dots, Label, Layer, Scene, Segments, Stroke

if TYPE_CHECKING:
    from collections.abc import Callable, Generator

    from cassim.core.session import Session
    from cassim.doc.document import Page, Problem
    from cassim.graph.scene import Shape

_FUNCTION_RE = re.compile(r"f([1-9]\d?)$")
_PAGE_UNDO_DEPTH = 30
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
        self.label_digits = graph_axis.DEFAULT_DIGITS  # Menu > 9 Settings: Display Digits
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
        # curves whose label is not drawn: its Delete, or the graph's Label item (context menus)
        self.hidden_labels: set[str] = set()
        # the spacing of each axis's ticks, once set (by typing over the first tick's value)
        self.x_scale: float | None = None
        self.y_scale: float | None = None
        self.axis_edit: graph_axis.AxisEdit | None = None  # the axis label picked; not saved
        self.table: graph_table.GraphTable | None = None  # the split-screen table, if shown
        self.text_scale = 1.0  # how much larger the view draws a plot's text
        # Where the view drew each curve's label (left, top, width, height), for `graph_pick`
        self.label_boxes: dict[str, tuple[float, float, float, float]] = {}
        # Whether a drag (or the keypad's grab) on a curve rewrites its function: CASSim's
        # Settings, "Drag graphs to change them" (Simon, 2026-12-05); set by the view
        self.drag_curves = True
        # The page's own undo steps (a curve drag, Delete all, deleting a selection: emulator
        # run 8, R8-B3 and R8-B5), as saved page data; not saved with the document
        self._history: list[dict[str, Any]] = []
        self._future: list[dict[str, Any]] = []
        # What Select > Region took (R8-FU-3): ("graph", "f1"), ("text", "0"), ("point", "0")
        self.selected: set[tuple[str, str]] = set()

    @property
    def viewport_size(self) -> tuple[float, float]:
        """The plot's size in pixels when the scene was last built."""
        return self._viewport_width, self._viewport_height

    def _entry(self, name: str) -> FunctionEntry:
        return FunctionEntry(name, EntrySession(self.clipboard, EntryRules(nspire=True)))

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

    def add_function(self, free: frozenset[str] = frozenset()) -> FunctionEntry:
        """A new empty entry with the next free name; `free`: names just deleted, free though
        the engine may not have said so yet."""
        if self._next_name > _MAX_FUNCTION_NUMBER:
            msg = "all graph function slots are in use"
            raise ValueError(msg)
        name = f"f{self._next_name}"
        while name not in free and (self.session.is_defined(name) or name in self._reserved_names):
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
        entry = self.functions[index]
        editor = entry.editing.editor
        editor.complete_brackets()
        if editor.linear().strip() != entry.expression:
            # A function entered is a page step too, so ctrl+Z takes back the latest change:
            # undoing an earlier curve drag took the functions entered after it off the page.
            self.remember(entering=index)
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
        # a Notes page's Math Box answers are left for it (`notes.REPLY_BASE`)
        inbox = self.session.graph_calc_inbox
        calculated = [reply for reply in inbox if reply["index"] < notes.REPLY_BASE]
        inbox[:] = [reply for reply in inbox if reply["index"] >= notes.REPLY_BASE]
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
        scales = (self.x_scale, self.y_scale)
        picked = self.axis_edit
        typed = picked.name if picked is not None and picked.editing else ""
        scene = Scene(
            viewport.width,
            viewport.height,
            (
                Layer(
                    "grid",
                    (
                        *_grid_shapes(viewport, self.grid_style, scales),
                        *(
                            graph_axis.axis_shapes(
                                viewport,
                                self.show_end_values,
                                scales,
                                typed,
                                graph_axis.digits(self),
                                text_scale=self.text_scale,
                            )
                            if self.show_axes
                            else ()
                        ),
                    ),
                ),
                Layer(
                    "curves",
                    tuple(
                        shape
                        for entry in self.functions
                        if (entry.visible or self.tools.tool is graph_tools.Tool.HIDE_SHOW)
                        and entry.compiled is not None
                        for shape in self._curve_shapes(entry, viewport, rough=rough)
                    ),
                ),
                Layer("text", self._text_shapes(viewport)),
                Layer("analysis", graph_analyze.object_shapes(self, viewport)),
                Layer("tool", self.tool_shapes(viewport)),
            ),
        )
        return scene

    def held_label(self, index: int) -> tuple[str, Callable[[float], float] | None] | None:
        """While curve `index` is held and would change: the typeset function its label shows
        live, and the moved curve (the label goes with it), as on the device (R9-G2)."""
        text = graph_drag.held_text(self, index)
        if text is None:
            return None
        latex = label_latex(row_from_text(text), self.session.is_defined)
        return latex, graph_drag.held_function(self, index)

    def tool_shapes(self, viewport: Viewport) -> tuple[Shape, ...]:
        """The scene's top layer: what a tool, a held curve or an axis value being typed shows.
        The view redraws it alone while the mouse moves an Analyze Graph line."""
        return (
            *graph_tools.shapes(self, viewport, function_colour),
            *graph_analyze.tool_shapes(self, viewport, function_colour),
            *graph_drag.grab_shapes(self, viewport, function_colour),
            *graph_axis.edit_shapes(self, viewport),
            *graph_drag.tip_shapes(self, viewport),
        )

    def _curve_shapes(
        self, entry: FunctionEntry, viewport: Viewport, *, rough: bool = False
    ) -> tuple[Shape, ...]:
        """A graph drawn with its attributes: weight, style and discrete points (emulator run 7,
        R7-B8). A hidden graph is grey while Hide/Show is on, and a selected one pale (R8-B5,
        R8-FU-3). Its label is drawn by the view, typeset, in the label style."""
        compiled = entry.compiled
        if compiled is None:
            return ()
        found = self.attributes.get(entry.name) or graph_actions.Attributes()
        colour = function_colour(entry.name)
        held = graph_drag.held_index(self)
        if held is not None and self.functions[held] is entry:
            return ()  # held: the curve itself moves, drawn by the tool layer (R9-G2)
        if not entry.visible:
            colour = "axis"  # hidden: grey while Hide/Show is on
        elif ("graph", entry.name) in self.selected:
            colour = "grid"
        mesh = ROUGH if rough else FINE
        window = viewport.window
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
            return (Dots(tuple(dots), colour, 2 + 2 * found.weight),)
        stroke = Stroke(
            colour,
            graph_actions.WEIGHT_PIXELS[found.weight],
            dashed=found.style == 2,  # noqa: PLR2004 (Dashed)
            dotted=found.style == 1,
        )
        return tuple(sample_function(compiled, viewport, stroke=stroke, mesh=mesh))

    # ---- the page's own undo steps --------------------------------------------------------

    def remember(self, *, entering: int | None = None) -> None:
        """Keep the graphs and what is on the plot before a change that ctrl+Z takes back.
        `entering`: the function about to be entered, kept as it was before it was typed in."""
        step = self._snapshot()
        if entering is not None:
            name, before = self.functions[entering].name, self.functions[entering].expression
            kept = []
            for saved in step["functions"]:
                if saved["name"] != name:
                    kept.append(saved)
                elif before:  # the old text, not the typed one; a new function is left out
                    kept.append({**saved, "nodes": None})  # (an empty entry again)
            step["functions"] = kept
            step["entering"] = name
        self._history.append(step)
        del self._history[:-_PAGE_UNDO_DEPTH]
        self._future.clear()

    def _snapshot(self) -> dict[str, Any]:
        """The page as saved, with every entry's name in order (empty ones too) and the next
        name: an undo step puts back the same entries, so an empty f4 does not come back as f5
        and the next function entered is named as before (Simon, 2026-12-05)."""
        return {
            **dump_graphs(self),
            "entries": [entry.name for entry in self.functions],
            "next_name": self._next_name,
        }

    @property
    def can_undo(self) -> bool:
        return bool(self._history)

    @property
    def can_redo(self) -> bool:
        return bool(self._future)

    def undo(self) -> bool:
        """Take back the page's last own change; False when there is none."""
        return self._step(self._history, self._future)

    def redo(self) -> bool:
        return self._step(self._future, self._history)

    def take_back(self) -> None:
        """Undo the last step and forget it, as if it had not happened (Esc on a held thing)."""
        if self._step(self._history, self._future):
            self._future.pop()

    def _step(self, source: list[dict[str, Any]], target: list[dict[str, Any]]) -> bool:
        if not source:
            return False
        target.append(self._snapshot())
        data = source.pop()
        self.selected.clear()
        kept = data.get("functions")
        if isinstance(kept, list):
            # a function the step takes away is deleted from the Problem too: a redo of
            # Delete all deletes them again, as Delete all did (review)
            staying = {
                saved.get("name")
                for saved in kept
                if isinstance(saved, dict) and str(saved.get("expression") or "").strip()
            }
            self._delete_functions(
                [
                    entry.name
                    for entry in self.functions
                    if entry.expression and entry.name not in staying
                ]
            )
        _restore_functions(self, data.get("functions"))
        self._restore_entries(data)
        _load_objects(self, data)
        self.active_index = min(self.active_index, len(self.functions) - 1)
        entered = data.get("entering")
        names = [entry.name for entry in self.functions]
        if entered in names:  # a function's entry taken back: the line shows it as it was
            self.active_index = names.index(entered)
            self.entry_shown = True
        return True

    def _restore_entries(self, data: dict[str, Any]) -> None:
        """The entries an undo step kept, in order, with their names: the functions just put
        back, and empty entries for the rest (not the next free name, which skipped ahead)."""
        names, next_name = data.get("entries"), data.get("next_name")
        if not isinstance(names, list) or not names:
            return
        restored = {entry.name: entry for entry in self.functions}
        self.functions = [
            restored.get(name) or self._entry(name)
            for name in names
            if isinstance(name, str) and _FUNCTION_RE.fullmatch(name)
        ]
        if isinstance(next_name, int) and not isinstance(next_name, bool):
            self._next_name = next_name
        if not self.functions:
            self._new_empty_entry()

    def delete_all(self) -> None:
        """Actions > Delete all, once confirmed (R8-B5): every graph, its label and everything
        put on the plot go; the window and the axes stay. The functions are deleted from the
        Problem too, so the next one entered is f1 again (R9-B4: the var list shows `<none>`);
        ctrl+Z defines them again."""
        self.remember()
        names = [entry.name for entry in self.functions if entry.expression]
        self._delete_functions(names)
        self._next_name = 1
        self.functions = []
        self.attributes.clear()
        self.label_places.clear()
        self.hidden_labels.clear()
        self.texts.clear()
        self.objects.clear()
        self.selected.clear()
        self.tools.tool = None
        self._new_empty_entry(frozenset(names))

    def delete_selected(self) -> bool:
        """The keypad's del with a Region selection (R8-FU-3): the selected graphs with their
        labels, texts and kept points go. False when nothing was selected."""
        if not self.selected:
            return False
        self.remember()
        names = {which for kind, which in self.selected if kind == "graph"}
        # a curve's label selected alone: del takes only the label (R9-B5)
        self.hidden_labels |= {which for kind, which in self.selected if kind == "label"}
        texts = {int(which) for kind, which in self.selected if kind == "text"}
        points = {int(which) for kind, which in self.selected if kind == "point"}
        self.functions = [entry for entry in self.functions if entry.name not in names]
        for name in names:
            self.attributes.pop(name, None)
            self.label_places.pop(name, None)
            self.hidden_labels.discard(name)
        self.texts = [item for n, item in enumerate(self.texts) if n not in texts]
        self.objects = [
            item
            for n, item in enumerate(self.objects)
            if n not in points and not names & set(item.names)
        ]
        self.selected.clear()
        if self.tools.tool is graph_tools.Tool.REGION:
            self.tools.tool = None  # del ends Select > Region (R9-B5)
        if not any(not entry.expression for entry in self.functions):
            self._new_empty_entry()
        self.active_index = min(self.active_index, len(self.functions) - 1)
        return True

    def _delete_functions(self, names: list[str]) -> None:
        """Delete functions from the Problem (R9-B4), here or in the engine."""
        if not names:
            return
        command = f"DelVar {','.join(names)}"
        if isinstance(self.session, RemoteSession):
            # answered as a Calculate with no text to put it by (`place_calculation`)
            self.session.outbox.append(graph_calc_op(-1, command))
        else:
            self.session.eval(command)
        self._reserved_names -= set(names)

    def _new_empty_entry(self, free: frozenset[str] = frozenset()) -> None:
        """An empty entry row with the next free name, at the end."""
        try:
            self.add_function(free)
        except ValueError:
            return
        self.active_index = len(self.functions) - 1

    def _text_shapes(self, viewport: Viewport) -> tuple[Shape, ...]:
        window = viewport.window
        texts = tuple(
            Label(*window.to_screen(item.x, item.y, viewport.width, viewport.height), item.text, 13)
            for item in self.texts
        )
        return (*texts, *self._selection_shapes())

    def _selection_shapes(self) -> tuple[Shape, ...]:
        """A box round each selected text, curve label or point's label (a selected curve is
        drawn pale instead): R8-B5, R9-B5, R9-G1."""
        from cassim.devices.nspire.pages import graph_pick  # noqa: PLC0415

        boxes: list[Shape] = []
        drawn = {(kind, which): box for kind, which, box, _ in graph_pick.boxes(self)}
        for kind, which in self.selected:
            box = drawn.get((graph_pick.POINT_LABEL if kind == "point" else kind, which))
            if box is not None and kind != "graph":
                boxes.append(Box(*box, Stroke("grid", 2)))
        return tuple(boxes)


def _grid_shapes(
    viewport: Viewport, style: GridStyle, scales: tuple[float | None, float | None] = (None, None)
) -> list[Shape]:
    if style is GridStyle.NONE:
        return []
    window, width, height = viewport.window, viewport.width, viewport.height
    xs = [
        window.to_screen(value, 0, width, height)[0]
        for value in graph_axis.ticks(scales[0], window.x_min, window.x_max)
    ]
    ys = [
        window.to_screen(0, value, width, height)[1]
        for value in graph_axis.ticks(scales[1], window.y_min, window.y_max)
    ]
    if style is GridStyle.DOT:
        return [Dots(tuple((x, y) for x in xs for y in ys), "grid", 2)]
    points = [(point) for x in xs for point in ((x, 0), (x, height))]
    points.extend(point for y in ys for point in ((0, y), (width, y)))
    return [Segments(tuple(points), Stroke("grid", 0.6))]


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
        "label_digits": graphs.label_digits,
        "entry_shown": graphs.entry_shown,
        "grid_style": graphs.grid_style.value,
        "scales": [graphs.x_scale, graphs.y_scale],
        "objects": [item.dump() for item in graphs.objects],
        "attributes": {name: found.dump() for name, found in graphs.attributes.items()},
        "texts": [item.dump() for item in graphs.texts],
        "label_places": {name: list(place) for name, place in graphs.label_places.items()},
        "hidden_labels": sorted(graphs.hidden_labels),
        "table": None if graphs.table is None else graphs.table.dump(),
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
    hidden = data.get("hidden_labels")
    graphs.hidden_labels = (
        {name for name in hidden if isinstance(name, str)} if isinstance(hidden, list) else set()
    )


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


def _saved_scales(saved: object) -> tuple[float | None, float | None]:
    """The tick spacings a document kept: a positive number, or None for automatic."""

    def one(value: object) -> float | None:
        if isinstance(value, bool) or not isinstance(value, int | float):
            return None
        return float(value) if math.isfinite(value) and value > 0 else None

    if not isinstance(saved, list) or len(saved) != 2:  # noqa: PLR2004
        return None, None
    return one(saved[0]), one(saved[1])


def _saved_digits(saved: object) -> str:
    """The page's Display digits as saved; Float 3 when absent (before 2026-12-02) or unknown."""
    return (
        saved
        if isinstance(saved, str) and saved in graph_axis.DIGITS
        else graph_axis.DEFAULT_DIGITS
    )


def _restore_functions(graphs: Graphs, entries: object, *, loading: bool = False) -> None:
    """Put back the function entries saved as `dump_graphs` keeps them: from a document, or
    for an undo step (then an empty list leaves one empty entry)."""
    from cassim.devices.nspire.pages import load_nodes  # noqa: PLC0415

    if not isinstance(entries, list):
        return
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
    elif not loading:
        graphs.functions = []
        graphs._new_empty_entry()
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


def load_graphs(
    page_type: PageType, problem: Problem, data: dict[str, Any]
) -> Generator[Any, None, Graphs]:
    graphs = new_graphs(problem)
    graphs.show_axes = data.get("show_axes") is not False
    graphs.show_end_values = data.get("show_end_values") is not False
    graphs.label_digits = _saved_digits(data.get("label_digits"))
    graphs.entry_shown = data.get("entry_shown") is not False
    graphs.x_scale, graphs.y_scale = _saved_scales(data.get("scales"))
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
    _restore_functions(graphs, data.get("functions"), loading=True)
    _load_objects(graphs, data)
    _load_active(graphs, data)
    graphs.table = graph_table.GraphTable.load(data.get("table"))
    yield from ()
    return graphs


def graphs_of(page: Page | None) -> Graphs | None:
    return page.model if page is not None and isinstance(page.model, Graphs) else None
