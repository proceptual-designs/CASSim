"""The Differential Equation Graph application's screen, DiffEq-Graph on the menu (UG ch. 5).

The editor's three tabs hold the equations, the initial conditions and functions to draw over
them (such as the exact solution); the graph is drawn under the editor. A finger pans the graph;
with Analysis ▸ Modify a tap adds a start point, and with Select a start point can be dragged,
its curve following. The device changes its menus between the editor's and the graph's (check 7,
BF4); here both are on the screen, and one set of menus has the items of both. The maths is in
`cassim.devices.classpad.diffeq_graph`.
"""

from __future__ import annotations

import asyncio
import math
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

import flet as ft
import flet.canvas as cv

from cassim.app.scene_canvas import layer_shapes
from cassim.core.compat.math_source import compile_many_source
from cassim.device.wizard import Field
from cassim.devices.classpad import diffeq_graph as model
from cassim.devices.classpad import gsolve, zooms
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad import statistics as stats
from cassim.devices.classpad.graph_table import Scales, axes
from cassim.devices.classpad.menus import Choice
from cassim.devices.classpad.ui.box_view import INVALID, BoxView
from cassim.devices.classpad.ui.statistics_view import computer_dialog
from cassim.graph.sampling import Viewport, automatic_tick_step, sample_function
from cassim.graph.scene import Align, Dots, Label, Layer, Polyline, Scene, Segments, Shape, Stroke

if TYPE_CHECKING:
    from cassim.devices.classpad.ui.app import ClassPadApp, Tool

VIEW_WINDOW = "View Window"
PAN, SELECT, MODIFY, TRACE, BOX = "pan", "select", "modify", "trace", "box"
_UNIT = "unit"
_ZOOM_FACTOR = 2.0
_LEAST_BOX = 8.0  # px: a drag shorter than this across or down is not a box
_NOTHING = "Type an equation on the DiffEq tab first, such as y'=0.5y."
_REACH = 28.0  # px: how near a start point a finger must be to pick it up
_WAIT = 0.05  # s: how often a graph wanted looks whether the engine is free
_ARM = 9.0  # px: the trace pointer's cross
_TRACE_STEP = 3  # points of a curve ◀ and ▶ move over

type Compiled = Callable[..., float]


def menu_bar() -> tuple[tuple[str, tuple[Choice, ...]], ...]:
    """The menus after ⚙ (UG pp. 118-119; check 7, BF4)."""
    return (
        (
            "Edit",
            (
                Choice("Cut", "cut"),
                Choice("Copy", "copy"),
                Choice("Paste", "paste"),
                Choice("Delete Line", "delete_condition"),
                Choice("Clear All", "clear_all"),
                Choice("Arrows", model.ARROWS, rule=True),
                Choice("Unit Vectors", _UNIT),
                Choice("ReDraw", "redraw"),
            ),
        ),
        ("Type", tuple(Choice(label, f"type:{kind}") for kind, label in model.TYPES.items())),
        (
            "Zoom",
            (
                Choice("Box", BOX),
                Choice("Zoom In", "zoom_in"),
                Choice("Zoom Out", "zoom_out"),
                Choice("Original", "original"),
                Choice("Square", "square"),
                Choice("Previous", "previous"),
                Choice("Quick Initialize", "quick"),
            ),
        ),
        (
            "Analysis",
            (
                Choice("Pan", PAN),
                Choice("Select", SELECT),
                Choice("Trace", TRACE),
                Choice("Modify", MODIFY),
            ),
        ),
    )


@dataclass
class Drawn:
    """What was last drawn: the equations and functions compiled, and each ticked condition's
    start as numbers. A drag or a pan works its curves out again from these."""

    kind: str
    system: model.System
    starts: list[tuple[int, tuple[float, ...]]] = field(default_factory=list)
    functions: list[tuple[int, Callable[[float], float]]] = field(default_factory=list)
    curves: list[list[model.Point]] = field(default_factory=list)


class DiffEqView(BoxView):
    """DiffEq-Graph in a `ClassPadApp`: its part of the screen, its menus and toolbar, and what
    its keys do."""

    def __init__(self, host: ClassPadApp) -> None:
        super().__init__(host, menu_bar())
        self.editor = model.Editor()
        self.focus = "eq:0"
        self.mode = PAN
        self.drawn: Drawn | None = None  # the graph under the editor
        self.drawing = self.redraw = False  # a graph being made, and one wanted after it
        self.trace: tuple[int, int] | None = None  # the curve, and the point along it
        self.dragging: int | None = None  # the start point under the finger
        self.finger: tuple[float, float] | None = None
        self.corner: tuple[float, float] | None = None  # Zoom ▸ Box: where the drag has got to
        self.original = self.editor.window  # as last set in View Window
        self.previous: tuple[float, float, float, float] | None = None  # before the last zoom
        self.ticks: tuple[bool, bool] | None = None  # Edit's, as last drawn
        self.stack = ft.Stack()
        self.graph_box = ft.Container(
            ft.GestureDetector(
                content=self.stack,
                on_tap_down=self._tapped,
                on_pan_start=self._drag_start,
                on_pan_update=self._dragged,
                on_pan_end=self._drag_end,
            )
        )
        self.part = ft.Column([self.toolbar, self.body, self.graph_box], spacing=4, expand=True)
        self._make_boxes()

    # ---- the boxes ----------------------------------------------------------------------------

    def names(self) -> list[str]:
        """The boxes of the tab shown, in order: `eq:0`, `ic:0:1` or `fn:0`."""
        editor = self.editor
        if editor.tab == model.DIFFEQ:
            return [f"eq:{at}" for at in range(editor.lines())]
        if editor.tab == model.GRAPHS:
            return [f"fn:{at}" for at in range(len(model.FUNCTIONS))]
        rows = len(editor.conditions[editor.kind])
        columns = len(editor.start_names())
        return [f"ic:{row}:{column}" for row in range(rows) for column in range(columns)]

    def label(self, name: str) -> str:
        """`y'`, `y1`, or `yi` for the first condition and `yi 2` for the second."""
        part, *at = name.split(":")
        if part == "eq":
            return model.HEADS[self.editor.kind][int(at[0])]
        if part == "fn":
            return model.FUNCTIONS[int(at[0])]
        start = self.editor.start_names()[int(at[1])]
        return start if at[0] == "0" else f"{start} {int(at[0]) + 1}"

    def _where(self, name: str) -> tuple[list[str], int]:
        """The list of the editor a box's text is in, and its place there."""
        part, *at = name.split(":")
        editor = self.editor
        if part == "eq":
            return editor.equations[editor.kind], int(at[0])
        if part == "fn":
            return editor.functions, int(at[0])
        return editor.conditions[editor.kind][int(at[0])].values, int(at[1])

    def _make_boxes(self) -> None:
        self.boxes = {}
        for name in self.names():
            texts, at = self._where(name)
            self.boxes[name] = self.box(name, texts[at])
        if self.focus not in self.boxes:
            self.focus = next(iter(self.boxes), "")

    def _typed(self, name: str, text: str | None) -> None:
        texts, at = self._where(name)
        texts[at] = text or ""
        shown = [each for each in self.names() if each.startswith("eq:")]
        if name.startswith("eq:") and len(shown) != sum(e.startswith("eq:") for e in self.boxes):
            for each in shown:  # Nth: a line filled brings another; the box typed in is kept
                if each not in self.boxes:
                    self.boxes[each] = self.box(each, "")
            self.boxes = {each: self.boxes[each] for each in shown}
            self.host.refresh()
        self.host.lesson_moved()

    # ---- drawing ------------------------------------------------------------------------------

    def tools(self) -> list[Tool]:
        from cassim.devices.classpad.ui.app import Tool  # noqa: PLC0415 (the app imports this)

        found = [
            Tool("Draw", self.draw_graph, ft.Icons.SHOW_CHART),
            Tool(VIEW_WINDOW, self.open_view_window, ft.Icons.CROP_FREE),
        ]
        if self.drawn is not None:
            found += [
                Tool("Add start point", lambda: self.menu(MODIFY), ft.Icons.ADD_LOCATION_ALT),
                Tool("Move start point", lambda: self.menu(SELECT), ft.Icons.OPEN_WITH),
                Tool("Pan", lambda: self.menu(PAN), ft.Icons.PAN_TOOL),
                Tool("Trace", lambda: self.menu(TRACE), ft.Icons.TIMELINE),
                Tool("Close graph", self.close_graph, ft.Icons.CLOSE),
            ]
        found.append(Tool("Main", lambda: self.host.show_app("main"), text="√α"))
        return found

    def draw(self) -> None:
        host, theme, editor = self.host, self.host.theme, self.editor
        px = host.plan.px if host.device else (lambda value: value)
        size = px(13)
        self.toolbar.visible = not host.device  # on the device, the toolbar shows tools()
        if not host.device:
            self.toolbar.controls = [
                ft.OutlinedButton(
                    content=t.label, icon=t.icon, on_click=lambda _, act=t.act: act and act()
                )
                for t in self.tools()
            ]
        keyboard = host.keyboard_type()
        for box in self.boxes.values():
            box.keyboard_type = keyboard
            box.text_size, box.color = size, theme.screen_text

        def words(text: str) -> ft.Text:
            return ft.Text(text, size=size, color=theme.screen_text)

        tabs = ft.Row(
            [
                ft.Container(
                    words(tab),
                    padding=ft.Padding.symmetric(horizontal=px(6), vertical=px(2)),
                    border=ft.Border.all(1, theme.chip_edge),
                    bgcolor=theme.screen if tab == editor.tab else theme.chip_edge,
                    on_click=lambda _, tab=tab: host.tap_tool(tab),
                )
                for tab in model.TABS
            ],
            spacing=0,
        )
        rows: list[ft.Control] = [tabs]
        if editor.tab == model.DIFFEQ:
            rows.append(words(model.TYPES[editor.kind]))
            for at, head in enumerate(model.HEADS[editor.kind][: editor.lines()]):
                rows.append(ft.Row([words(f"{head}="), self.boxes[f"eq:{at}"]], spacing=4))
        elif editor.tab == model.IC:
            rows += self._condition_rows(words)
        else:
            for at, name in enumerate(model.FUNCTIONS):
                tick = ft.Checkbox(
                    value=editor.shown[at],
                    on_change=lambda event, at=at: self._tick(at, bool(event.control.value)),
                )
                rows.append(ft.Row([tick, words(f"{name}="), self.boxes[f"fn:{at}"]], spacing=4))
        self.body.controls = rows
        self._draw_ticks()
        self.graph_box.visible = self.drawn is not None
        if self.drawn is not None:
            self._draw_graph(self.drawn)

    def _draw_ticks(self) -> None:
        """Edit's Arrows and Unit Vectors with their ticks, built again when one changes."""
        ticks = (self.editor.field == model.ARROWS, self.editor.unit)
        if ticks == self.ticks:
            return
        self.ticks = ticks
        marked = dict(zip((model.ARROWS, _UNIT), ticks, strict=True))
        choices = tuple(
            replace(choice, label=f"{'☑' if marked[choice.action] else '☐'} {choice.label}")
            if choice.action in marked
            else choice
            for choice in dict(self.bar)["Edit"]
        )
        self.menus[0].controls = self.host.menu_choices(choices, self.menu)
        self.host.menus_changed = True

    def _condition_rows(self, words: Callable[[str], ft.Text]) -> list[ft.Control]:
        editor = self.editor
        rows: list[ft.Control] = []
        for at, condition in enumerate(editor.conditions[editor.kind]):
            tick = ft.Checkbox(
                value=condition.ticked,
                on_change=lambda event, at=at: self._tick(at, bool(event.control.value)),
            )
            boxes: list[ft.Control] = [tick]
            for column, name in enumerate(editor.start_names()):
                boxes += [words(f"{name}="), self.boxes[f"ic:{at}:{column}"]]
            rows.append(ft.Row(boxes, spacing=4))
        rows.append(
            ft.TextButton(
                "Add condition",
                on_click=lambda _: self.host.tap_tool("Add condition"),
                style=ft.ButtonStyle(color=self.host.theme.screen_text),
            )
        )
        return rows

    def _size(self) -> tuple[float, float]:
        return self.host.graph_size()

    def _viewport(self) -> Viewport:
        return Viewport(model.window_of(self.editor), *self._size())

    def _draw_graph(self, drawn: Drawn) -> None:
        width, height = self._size()
        scene = self.scene(drawn, self.host.plan.px(12) if self.host.device else 13)
        colours = self.host.graph_colours()
        self.stack.controls = [
            cv.Canvas(shapes=layer_shapes(layer, colours), width=width, height=height)
            for layer in scene.layers
        ]
        self.stack.width, self.stack.height = width, height

    def scene(self, drawn: Drawn, size: float) -> Scene:
        """The field, the axes, the functions, the curves and their start points."""
        editor, viewport = self.editor, self._viewport()
        window, width, height = viewport.window, viewport.width, viewport.height
        shapes: list[Shape] = []
        if drawn.kind != model.NTH and editor.field != model.NO_FIELD:
            shapes += model.vectors(
                lambda x, y: self._direction(drawn, x, y),
                viewport,
                editor.steps,
                Stroke("curve3", 1),
                heads=editor.field == model.ARROWS,
                unit=editor.unit or drawn.kind == model.FIRST,
            )
        for at, function in drawn.functions:
            shapes += sample_function(function, viewport, stroke=Stroke(f"curve{at + 1}", 1.5))
        for points in drawn.curves:
            shapes += model.curve(points, viewport, Stroke("ink", 2))
        starts = tuple(window.to_screen(*_plotted(s), width, height) for _, s in drawn.starts)
        if starts:
            shapes.append(Dots(starts, "curve4", 5))
        if self.trace is not None:
            shapes += self._pointer(drawn, viewport, size)
        if self.finger is not None and self.corner is not None:
            (x0, y0), (x1, y1) = self.finger, self.corner
            box = ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0))
            shapes.append(Polyline(box, Stroke("ink", 1)))
        ticks = Scales(
            automatic_tick_step(window.x_min, window.x_max),
            automatic_tick_step(window.y_min, window.y_max),
        )
        layers = (axes(viewport, ticks, label_size=size), Layer("curves", tuple(shapes)))
        return Scene(width, height, layers)

    def _pointer(self, drawn: Drawn, viewport: Viewport, size: float) -> list[Shape]:
        assert self.trace is not None
        x, y = drawn.curves[self.trace[0]][self.trace[1]]
        px, py = viewport.window.to_screen(x, y, viewport.width, viewport.height)
        cross = ((px - _ARM, py), (px + _ARM, py), (px, py - _ARM), (px, py + _ARM))
        foot = viewport.height - size * 1.4
        return [
            Segments(cross, Stroke("curve2", 3)),
            Label(4, foot, f"xc={stats.shown(x)}", size, "ink"),
            Label(viewport.width - 4, foot, f"yc={stats.shown(y)}", size, "ink", Align.RIGHT),
        ]

    def _direction(self, drawn: Drawn, x: float, y: float) -> model.Point | None:
        if drawn.kind == model.FIRST:
            slope = drawn.system(x, (y,))
            return None if slope is None else (1.0, slope[0])
        found = drawn.system(self.editor.times[0], (x, y))
        return None if found is None else (found[0], found[1])

    def _follow(self, drawn: Drawn) -> None:
        """Every curve worked out from its start point, over the window's x (or tmin to tmax)."""
        editor = self.editor
        drawn.curves = []
        for _, start in drawn.starts:
            if drawn.kind == model.SECOND:
                t0, low, high = editor.times
                found = model.solution(drawn.system, t0, start, (low, high), editor.direction)
                drawn.curves.append([(state[0], state[1]) for _, state in found])
            else:
                span = (editor.window[0], editor.window[1])
                x0, *state = start
                found = model.solution(drawn.system, x0, tuple(state), span, editor.direction)
                drawn.curves.append([(x, state[0]) for x, state in found])
        self.trace = None

    # ---- making the graph -----------------------------------------------------------------------

    def draw_graph(self) -> None:
        """Draw what is typed; asked for while a graph is being made, it is made once more."""
        self.redraw = True
        if not self.drawing:
            self.drawing = True
            self.host.page.run_task(self._draw_wanted)

    async def _draw_wanted(self) -> None:
        try:
            while self.redraw:
                while self.calculator.busy:
                    await asyncio.sleep(_WAIT)
                self.redraw = False
                await self.make_graph()
        finally:
            self.drawing = self.redraw = False

    async def make_graph(self) -> bool:
        """Everything typed compiled or worked out, then drawn; False (a message shown) if
        something will not do."""
        editor = self.editor
        try:
            system = await self._system()
            drawn = Drawn(editor.kind, system)
            for at, condition in enumerate(editor.conditions[editor.kind]):
                if condition.ticked:
                    texts = condition.values[: len(editor.start_names())]
                    drawn.starts.append((at, tuple([await self._number(t) for t in texts])))
            for at, text in enumerate(editor.functions):
                if editor.shown[at] and text.strip():
                    names = (model.FUNCTIONS[at], f"y{at + 1}(x)")
                    compiled = await self._compiled(model.right_side(text, names), "x", "y")
                    drawn.functions.append((at, _of_x(compiled)))
        except ValueError as error:
            self.host.shell.notice(gsolve.ERROR_TITLE, str(error))
            return False
        self._follow(drawn)
        self.drawn = drawn
        self.host.refresh()
        return True

    async def _system(self) -> model.System:
        """The equations as one function: the slopes at the independent variable and state."""
        editor = self.editor
        heads = model.HEADS[editor.kind]
        count = editor.order() if editor.kind == model.NTH else len(heads)
        texts = [model.right_side(t, heads) for t in editor.equations[editor.kind][:count]]
        if not texts or not all(texts):
            raise ValueError(_NOTHING)
        variable, others = model.VARIABLES[editor.kind]
        parts = [await self._compiled(text, variable, others) for text in texts]
        spare = (0.0,) * (len(others.split(",")) - count)

        def slopes(t: float, state: model.State) -> model.State | None:
            try:
                found = tuple(float(part(t, *state, *spare)) for part in parts)
            except ArithmeticError, TypeError, ValueError:
                return None
            return found if all(math.isfinite(value) for value in found) else None

        return slopes

    async def _compiled(self, text: str, variable: str, others: str) -> Compiled:
        source, error = await self.calculator.define_graph("seq98", text, variable, others)
        if source is None:
            raise ValueError(error or INVALID)
        return compile_many_source(source, 1 + len(others.split(",")))

    async def _number(self, text: str) -> float:
        """A box's number: typed (`2.5`, `1/3`) or an expression the engine works out."""
        value = await self.number(text)
        if value is None:
            raise ValueError(INVALID)
        return value

    def close_graph(self) -> None:
        self.drawn = self.trace = None
        self.mode = PAN
        self.host.refresh()

    def close_window(self) -> bool:
        """Back (SDD-15 section 8.5): the graph under the editor closes, as Esc does."""
        if self.drawn is None:
            return False
        self.close_graph()
        return True

    # ---- the graph under a finger ---------------------------------------------------------------

    def _at(self, position: tuple[float, float]) -> model.Point:
        window = model.window_of(self.editor)
        width, height = self._size()
        return (
            window.x_min + position[0] / width * (window.x_max - window.x_min),
            window.y_max - position[1] / height * (window.y_max - window.y_min),
        )

    def _tapped(self, event: ft.TapEvent) -> None:
        if event.local_position is not None:
            self.tap(event.local_position.x, event.local_position.y)

    def tap(self, x: float, y: float) -> None:
        """Modify: a new start point where the graph is tapped (UG p. 121)."""
        drawn, editor = self.drawn, self.editor
        if drawn is None or self.mode != MODIFY or drawn.kind != editor.kind:
            return
        place = self._at((x, y))
        shown = [_rounded(value) for value in place]
        editor.add(shown)
        self._make_boxes()
        self.draw_graph()

    def _drag_start(self, event: ft.DragStartEvent) -> None:
        if event.local_position is not None:
            self.drag_start(event.local_position.x, event.local_position.y)

    def drag_start(self, x: float, y: float) -> None:
        """A finger down: on a start point with Select, else it pans."""
        self.finger, self.dragging = (x, y), None
        if self.drawn is None or self.mode != SELECT:
            return
        window, (width, height) = model.window_of(self.editor), self._size()
        near = [
            (math.dist(window.to_screen(*_plotted(start), width, height), (x, y)), at)
            for at, (_, start) in enumerate(self.drawn.starts)
        ]
        if near and min(near)[0] <= _REACH:
            self.dragging = min(near)[1]

    def _dragged(self, event: ft.DragUpdateEvent) -> None:
        if event.local_position is not None:
            self.drag(event.local_position.x, event.local_position.y)

    def drag(self, x: float, y: float) -> None:
        if self.drawn is None or self.finger is None:
            return
        if self.mode == BOX:
            self.corner = (x, y)
            self.host.refresh()
            return
        if self.dragging is not None:
            row, start = self.drawn.starts[self.dragging]
            place = self._at((x, y))
            self.drawn.starts[self.dragging] = (row, (*place, *start[2:]))
        elif self.mode != SELECT:
            (x0, y0), (x1, y1) = self._at(self.finger), self._at((x, y))
            low_x, high_x, low_y, high_y = self.editor.window
            self.editor.window = (
                low_x + x0 - x1,
                high_x + x0 - x1,
                low_y + y0 - y1,
                high_y + y0 - y1,
            )
            self.finger = (x, y)
        else:
            return
        self._follow(self.drawn)
        self.host.refresh()

    def _drag_end(self, _: object) -> None:
        self.drag_end()

    def drag_end(self) -> None:
        """A start point let go: its condition's boxes take the place. Or a box drawn: the
        window is what was in it."""
        if self.finger is not None and self.corner is not None:
            finger, corner = self.finger, self.corner
            self.finger = self.corner = None
            self.mode = PAN
            if min(abs(a - b) for a, b in zip(finger, corner, strict=True)) >= _LEAST_BOX:
                (x0, y0), (x1, y1) = self._at(finger), self._at(corner)
                self._zoom_to((min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)))
            self.host.refresh()
        if self.drawn is not None and self.dragging is not None:
            row, start = self.drawn.starts[self.dragging]
            values = self.editor.conditions[self.drawn.kind][row].values
            values[0], values[1] = _rounded(start[0]), _rounded(start[1])
            self._make_boxes()
            self.host.refresh()
        self.dragging = self.finger = None

    # ---- keys ---------------------------------------------------------------------------------

    def exe(self) -> None:
        """EXE: the cursor to the next box, the graph drawn again if there is one."""
        names = self.names()
        if self.focus in names:
            self._step_focus(1)
        if self.drawn is not None:
            self.draw_graph()

    def press(self, key: kb.Key) -> bool:
        """A device key in the application; False for one it leaves to the app."""
        action = key.action
        if action == kb.ESC and self.drawn is not None:
            self.close_graph()
            return True
        steps = {kb.LEFT: (0, -1), kb.RIGHT: (0, 1), kb.UP: (-1, 0), kb.DOWN: (1, 0)}
        if self.trace is not None and action in steps:
            self.move_trace(*steps[action])
            return True
        if self.focus not in self.boxes:
            return action not in {kb.ESC, kb.MENU, kb.MAIN, kb.SETTINGS}
        return super().press(key)

    def computer_key(self, name: str) -> bool:
        """Esc and, in Trace, the arrows; a computer's typing goes into the boxes."""
        if name == "Escape" and self.drawn is not None:
            self.close_graph()
            return True
        steps = {
            "Arrow Left": (0, -1),
            "Arrow Right": (0, 1),
            "Arrow Up": (-1, 0),
            "Arrow Down": (1, 0),
        }
        if self.trace is not None and name in steps:
            self.move_trace(*steps[name])
            return True
        return False

    def move_trace(self, down: int, across: int) -> None:
        """Trace: ◀ and ▶ along a curve, ▲ and ▼ to another."""
        if self.drawn is None or self.trace is None:
            return
        curves, (curve, at) = self.drawn.curves, self.trace
        if down:
            curve = (curve + down) % len(curves)
            at = self._start_of(self.drawn, curve)
        self.trace = (curve, min(max(at + across * _TRACE_STEP, 0), len(curves[curve]) - 1))
        self.host.refresh()

    @staticmethod
    def _start_of(drawn: Drawn, curve: int) -> int:
        """The point of a curve that is its start point."""
        start = _plotted(drawn.starts[curve][1])
        points = drawn.curves[curve]
        return min(range(len(points)), key=lambda at: math.dist(points[at], start))

    # ---- a lesson open (`ui.tutorials`) --------------------------------------------------------

    def lesson_plot(self) -> str:
        """`field`, `lines` with no field, and how many curves: `field 2`."""
        drawn = self.drawn
        if drawn is None:
            return ""
        field_drawn = drawn.kind != model.NTH and self.editor.field != model.NO_FIELD
        return f"{'field' if field_drawn else 'lines'} {len(drawn.curves)}"

    def lesson_readout(self) -> str:
        if self.drawn is None or self.trace is None:
            return ""
        x, y = self.drawn.curves[self.trace[0]][self.trace[1]]
        return f"xc={stats.shown(x)} yc={stats.shown(y)}"

    def lesson_taps(self) -> dict[str, Callable[[], object]]:
        """The tabs, and IC's button."""
        found: dict[str, Callable[[], object]] = {
            tab: lambda tab=tab: self.show_tab(tab) for tab in model.TABS
        }
        found["Add condition"] = self.add_condition
        return found

    # ---- the menus ------------------------------------------------------------------------------

    def show_tab(self, tab: str) -> None:
        self.editor.tab = tab
        if tab == model.IC and not self.editor.conditions[self.editor.kind]:
            self.editor.add(["0"])
        self._make_boxes()
        self.host.refresh()

    def add_condition(self) -> None:
        self.editor.add(["0"])
        self._make_boxes()
        self.host.refresh()

    def _tick(self, at: int, on: bool) -> None:
        if self.editor.tab == model.GRAPHS:
            self.editor.shown[at] = on
        else:
            self.editor.conditions[self.editor.kind][at].ticked = on
        if self.drawn is not None:
            self.draw_graph()

    def menu(self, action: str) -> None:
        editor = self.editor
        if action.startswith("type:"):
            editor.kind, editor.tab = action.removeprefix("type:"), model.DIFFEQ
            self.drawn = self.trace = None
            self._make_boxes()
        elif action == "clear_all":  # the conditions, and so the curves (UG p. 119)
            editor.conditions[editor.kind].clear()
            self._make_boxes()
            if self.drawn is not None:
                self.draw_graph()
        elif action == "delete_condition":
            self._delete()
        elif action == TRACE:
            self._start_trace()
        elif action in {PAN, SELECT, MODIFY, BOX}:
            self.mode, self.trace = action, None
        elif action == model.ARROWS:  # off, plain lines
            arrows = editor.field == model.ARROWS
            editor.field = model.LINE if arrows else model.ARROWS
        elif action == _UNIT:
            editor.unit = not editor.unit
        elif action == "redraw":
            self.draw_graph()
        elif action in {"zoom_in", "zoom_out", "original", "square", "previous", "quick"}:
            self.zoom(action)
        else:
            self.edit(action)
        self.host.refresh()

    def zoom(self, action: str) -> None:
        """An item of Zoom: In and Out by 2 about the middle; Original, the window last set in
        View Window; Square keeps x; Previous, the window before the last zoom; Quick
        Initialize, the one there was at first."""
        window = model.window_of(self.editor)
        if action == "original":
            found = self.original
        elif action == "quick":
            found = model.DEFAULT_WINDOW
        elif action == "previous":
            found = self.previous
        elif action == "square":
            width, height = self._size()
            middle = (window.y_min + window.y_max) / 2
            half = (window.x_max - window.x_min) / 2 * height / width
            found = (window.x_min, window.x_max, middle - half, middle + half)
        else:
            to = zooms.by_factor(window, _ZOOM_FACTOR, _ZOOM_FACTOR, zoom_in=action == "zoom_in")
            found = (to.x_min, to.x_max, to.y_min, to.y_max)
        if found is not None:
            self._zoom_to(found)

    def _zoom_to(self, window: tuple[float, float, float, float]) -> None:
        if model.window_error(*window):
            return
        self.previous, self.editor.window = self.editor.window, window
        if self.drawn is not None:
            self._follow(self.drawn)

    def _delete(self) -> None:
        """Edit ▸ Delete: the condition the cursor is in, or the box's text."""
        if self.focus.startswith("ic:"):
            del self.editor.conditions[self.editor.kind][int(self.focus.split(":")[1])]
            self._make_boxes()
        elif self.focus in self.boxes:
            self._put(self.focus, "")
        if self.drawn is not None:
            self.draw_graph()

    def _start_trace(self) -> None:
        if self.drawn is not None and self.drawn.curves:
            self.trace = (0, self._start_of(self.drawn, 0))
        else:
            self.host.shell.notice("Trace", "Draw a solution curve first.")

    def open_view_window(self) -> object:
        """View Window: its Window and Solutions tabs' settings in one dialog."""
        editor = self.editor
        low_x, high_x, low_y, high_y = editor.window
        fields = [
            Field("xmin", "xmin", stats.box_text(low_x)),
            Field("xmax", "xmax", stats.box_text(high_x)),
            Field("ymin", "ymin", stats.box_text(low_y)),
            Field("ymax", "ymax", stats.box_text(high_y)),
            Field("field", "Field", editor.field, choices=tuple(model.FIELDS.items())),
            Field("steps", "Steps", str(editor.steps)),
            Field(
                "direction",
                "Solution Dir.",
                editor.direction,
                choices=tuple(model.DIRECTIONS.items()),
            ),
        ]
        if editor.kind == model.SECOND:
            fields += [
                Field(name, name, stats.box_text(value))
                for name, value in zip(("t0", "tmin", "tmax"), editor.times, strict=True)
            ]

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            numbers = {
                name: stats.number(text)
                for name, text in values.items()
                if name not in {"field", "direction"}
            }
            if any(value is None for value in numbers.values()):
                return INVALID
            found = {name: float(value or 0) for name, value in numbers.items()}
            window = (found["xmin"], found["xmax"], found["ymin"], found["ymax"])
            if problem := model.window_error(*window):
                return problem
            steps = found["steps"]
            if steps != int(steps) or not 1 <= steps <= model.MOST_STEPS:
                return f"Steps: a whole number from 1 to {model.MOST_STEPS}"
            times = editor.times
            if "t0" in found:
                times = (found["t0"], found["tmin"], found["tmax"])
                if not times[1] <= times[0] <= times[2] or times[1] == times[2]:
                    return "t0 must be between tmin and tmax."

            def use() -> None:
                editor.window, editor.steps, editor.times = window, int(steps), times
                self.original = window
                editor.field, editor.direction = values["field"], values["direction"]
                if self.drawn is not None:
                    self._follow(self.drawn)
                self.host.refresh()

            return use

        if self.host.device:
            return self.host.open_screen(
                VIEW_WINDOW, tuple(fields), check, elsewhere=lambda _: self.open_view_window()
            )
        return computer_dialog(self.host, VIEW_WINDOW, tuple(fields), check)

    # ---- the document ---------------------------------------------------------------------------

    def dump(self) -> dict[str, object]:
        return self.editor.to_dict()

    async def load(self, raw: object) -> None:
        self.editor = model.Editor.from_dict(raw)
        self.drawn = self.trace = self.previous = None
        self.original = self.editor.window
        self.mode = PAN
        self._make_boxes()
        self.host.refresh()


def _of_x(compiled: Compiled) -> Callable[[float], float]:
    return lambda x: float(compiled(x, 0.0))


def _plotted(start: tuple[float, ...]) -> model.Point:
    return start[0], start[1]


def _rounded(value: float) -> str:
    """A tapped or dragged place, to ten figures as on the device (check 7, BF3)."""
    return stats.box_text(float(f"{value:.10g}"))
