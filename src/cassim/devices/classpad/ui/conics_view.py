"""The Conics application's screen (UG ch. 4): an equation in x and y, a box for each of its
other letters, and the curve under them.

Form puts one of the ten Conics Forms in the equation, and Fit writes the equation typed in one.
G-Solve finds the features this conic has (the others are greyed); where there is more than one
answer ◀ and ▶ go through them. The maths is in `cassim.devices.classpad.conics`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import flet as ft
import flet.canvas as cv

from cassim.app.scene_canvas import layer_shapes
from cassim.core.compat.math_source import ARGUMENTS, compile_many_source
from cassim.device.wizard import Field
from cassim.devices.classpad import conics as model
from cassim.devices.classpad import gsolve
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad import statistics as stats
from cassim.devices.classpad.diffeq_graph import curve, window_error
from cassim.devices.classpad.dynamic import letters
from cassim.devices.classpad.graph_table import Scales, axes
from cassim.devices.classpad.menus import Choice
from cassim.devices.classpad.ui.box_view import INVALID, BoxView
from cassim.devices.classpad.ui.statistics_view import computer_dialog
from cassim.graph import conics as shapes
from cassim.graph import implicit
from cassim.graph.sampling import Viewport, Window, automatic_tick_step
from cassim.graph.scene import Align, Dots, Label, Layer, Scene, Segments, Shape, Stroke

if TYPE_CHECKING:
    from collections.abc import Callable

    from cassim.devices.classpad.ui.app import ClassPadApp, Tool

EQUATION = "equation"
VIEW_WINDOW, FORM_TITLE, FIT_TITLE = "View Window", "Select Conics Form", "Fit into Conics Form"
TRACE = "trace"
_NAME = "seq96"  # the engine's name while the equation is compiled; nothing stays defined
_ARM = 9.0  # px: the pointer's cross
_TRACE_STEP = 2  # points of the curve ◀ and ▶ move over
_ZOOMS = {"zoom_in": 0.5, "zoom_out": 2.0}
_FEATURES = (
    ("Focus", model.FOCUS),
    ("Vertex", model.VERTEX),
    ("Directrix", model.DIRECTRIX),
    ("Symmetry", model.SYMMETRY),
    ("Latus Rectum Length", model.LATUS),
    ("Center", model.CENTER),
    ("Radius", model.RADIUS),
    ("Asymptotes", model.ASYMPTOTES),
    ("Eccentricity", model.ECCENTRICITY),
    ("x-Intercept", model.X_INTERCEPT),
    ("y-Intercept", model.Y_INTERCEPT),
)
_CALS = {model.X_CAL: ("x-Cal", "y"), model.Y_CAL: ("y-Cal", "x")}  # what each asks for


def menu_bar() -> tuple[tuple[str, tuple[Choice, ...]], ...]:
    """The menus after ⚙ (UG pp. 114-116)."""
    cals = tuple(Choice(label, action) for action, (label, _) in _CALS.items())
    solve = (Choice("x-Cal/y-Cal", items=cals), *(Choice(*each) for each in _FEATURES))
    return (
        (
            "Edit",
            (
                Choice("Cut", "cut"),
                Choice("Copy", "copy"),
                Choice("Paste", "paste"),
                Choice("Clear All", "clear_all", rule=True),
            ),
        ),
        ("Form", (Choice("Insert Conics Form", "form"),)),
        ("Fit", (Choice("Fit into Conics Form", "fit"),)),
        (
            "Zoom",
            (
                Choice("Zoom In", "zoom_in"),
                Choice("Zoom Out", "zoom_out"),
                Choice("Original", "original"),
                Choice("Square", "square"),
            ),
        ),
        ("Analysis", (Choice("Trace", TRACE), Choice("G-Solve", items=solve))),
    )


@dataclass
class Drawn:
    """The curve under the editor, and the answers or the trace pointer on it."""

    relation: implicit.Relation
    found: tuple[model.Number, ...]
    shape: model.Conic
    answers: list[model.Answer] = field(default_factory=list)
    both: str = ""  # the asymptotes' equations, shown together
    at: int = 0  # the answer shown
    trace: tuple[int, int] | None = None  # the piece of the curve, and the point along it


class ConicsView(BoxView):
    """Conics in a `ClassPadApp`: its part of the screen, its menus and toolbar, and what its
    keys do."""

    def __init__(self, host: ClassPadApp) -> None:
        super().__init__(host, menu_bar())
        self.editor = model.Editor()
        self.focus = EQUATION
        self.drawn: Drawn | None = None
        self.finger: tuple[float, float] | None = None
        self.stack = ft.Stack()
        self.graph_box = ft.Container(
            ft.GestureDetector(
                content=self.stack,
                on_pan_start=self._drag_start,
                on_pan_update=self._dragged,
            )
        )
        self.part = ft.Column([self.toolbar, self.body, self.graph_box], spacing=4, expand=True)
        labels = {label: action for label, action in _FEATURES if action in model.FEATURES}
        self.feature_items = {
            labels[str(item.content)]: item
            for item in _items(self.menus)
            if str(item.content) in labels
        }
        self._make_boxes()

    # ---- the boxes ----------------------------------------------------------------------------

    def letters(self) -> list[str]:
        """The equation's letters besides x and y."""
        left, _, right = self.editor.equation.partition("=")
        found = [name for side in (left, right) for name in letters(side, every=True)]
        return [name for name in dict.fromkeys(found) if name not in {"x", "y"}]

    def names(self) -> list[str]:
        return [EQUATION, *(f"={name}" for name in self.letters())]

    def label(self, name: str) -> str:
        return name[1:] if name.startswith("=") else name.capitalize()

    def _make_boxes(self) -> None:
        """A box for each letter; a new one starts at Main's value, else 1."""
        rows = self.calculator.session.variables()
        known = {row.name: row.text for row in rows if stats.number(row.text) is not None}
        for name in self.letters():
            self.editor.values.setdefault(name, known.get(name, "1"))
        self.boxes = {
            name: self.box(
                name,
                self.editor.equation if name == EQUATION else self.editor.values[name[1:]],
            )
            for name in self.names()
        }
        if self.focus not in self.boxes:
            self.focus = EQUATION

    def _typed(self, name: str, text: str | None) -> None:
        if name == EQUATION:
            self.editor.equation = text or ""  # its letters get boxes at EXE or Draw
        else:
            self.editor.values[name[1:]] = text or ""
        self.host.lesson_moved()

    def _step_focus(self, step: int) -> None:
        if self.names() != list(self.boxes):
            self._make_boxes()
        super()._step_focus(step)

    def exe(self) -> None:
        """EXE: the cursor to the next box; after the last, the curve is drawn."""
        if self.names() != list(self.boxes):
            self._make_boxes()
        last = self.focus == self.names()[-1]
        self._step_focus(1)
        if last or self.drawn is not None:
            self.draw_graph()

    # ---- drawing ------------------------------------------------------------------------------

    def tools(self) -> list[Tool]:
        from cassim.devices.classpad.ui.app import Tool  # noqa: PLC0415 (the app imports this)

        found = [
            Tool("Draw", self.draw_graph, ft.Icons.SHOW_CHART),
            Tool("Conics Form", self.open_form, text="Form"),
            Tool("Fit into form", self.open_fit, text="Fit"),
            Tool(VIEW_WINDOW, self.open_view_window, ft.Icons.CROP_FREE),
        ]
        if self.drawn is not None:
            found += [
                Tool("Zoom in", lambda: self.menu("zoom_in"), ft.Icons.ZOOM_IN),
                Tool("Zoom out", lambda: self.menu("zoom_out"), ft.Icons.ZOOM_OUT),
                Tool("Trace", lambda: self.menu(TRACE), ft.Icons.TIMELINE),
                Tool("Close graph", self.close_graph, ft.Icons.CLOSE),
            ]
        found.append(Tool("Main", lambda: self.host.show_app("main"), text="√α"))
        return found

    def draw(self) -> None:
        host, drawn = self.host, self.drawn
        self.toolbar.visible = not host.device  # on the device, the toolbar shows tools()
        if not host.device:
            self.toolbar.controls = [
                ft.OutlinedButton(
                    content=t.label, icon=t.icon, on_click=lambda _, act=t.act: act and act()
                )
                for t in self.tools()
            ]
        has = frozenset() if drawn is None else model.COMMANDS[drawn.shape.kind]
        for command, item in self.feature_items.items():
            host.menus_changed |= item.disabled == (command in has)
            item.disabled = command not in has
        self.draw_boxes()
        rows: list[ft.Control] = [ft.Row([self.boxes[EQUATION]])]
        others = [name for name in self.boxes if name != EQUATION]
        for at in range(0, len(others), 2):  # two letters to a row
            pair = others[at : at + 2]
            row = ft.Row(spacing=4)
            for name in pair:
                row.controls += [self.words(f"{name[1:]}="), self.boxes[name]]
            rows.append(row)
        self.body.controls = rows
        self.graph_box.visible = drawn is not None
        if drawn is not None:
            width, height = self._size()
            scene = self.scene(drawn, host.plan.px(12) if host.device else 13)
            colours = host.graph_colours()
            self.stack.controls = [
                cv.Canvas(shapes=layer_shapes(layer, colours), width=width, height=height)
                for layer in scene.layers
            ]
            self.stack.width, self.stack.height = width, height

    def _size(self) -> tuple[float, float]:
        return self.host.graph_size()

    def window(self) -> tuple[float, float, float, float]:
        """The window set, or one that shows the whole conic."""
        if self.editor.window is not None or self.drawn is None:
            return self.editor.window or (-1.0, 1.0, -1.0, 1.0)
        width, height = self._size()
        return model.first_window(self.drawn.shape, width / height)

    def scene(self, drawn: Drawn, size: float) -> Scene:
        """The axes, the curve, and the answer or the trace pointer."""
        width, height = self._size()
        window = Window(*self.window())
        viewport = Viewport(window, width, height)
        pen = Stroke("curve1", 2)
        shapes: list[Shape] = []
        reach = 5 * (window.x_max - window.x_min)
        # A point or two lines have no features to draw from; nor would a curve so large that
        # its points are far apart look smooth
        if drawn.shape.kind == model.OTHER or max(drawn.shape.a, drawn.shape.b) > reach:
            shapes += implicit.curve(drawn.relation, viewport, pen)
        else:
            for piece in model.pieces(drawn.shape, self.window()):
                shapes += curve(piece, viewport, pen)
        if drawn.trace is not None:
            shapes += self._pointer(self._traced(drawn), viewport, size)
        elif drawn.answers and drawn.both:
            for answer in drawn.answers:
                shapes += self._answer(answer, viewport, size)
            foot = viewport.height - size * 1.4
            shapes.append(Label(4, foot, drawn.both, size, "ink"))
        elif drawn.answers:
            shapes += self._answer(drawn.answers[drawn.at], viewport, size)
        layers = (
            axes(viewport, _ticks(window, width, height), label_size=size),
            Layer("curves", tuple(shapes)),
        )
        return Scene(width, height, layers)

    def _pointer(self, point: model.Point, viewport: Viewport, size: float) -> list[Shape]:
        px, py = viewport.window.to_screen(*point, viewport.width, viewport.height)
        cross = ((px - _ARM, py), (px + _ARM, py), (px, py - _ARM), (px, py + _ARM))
        foot = viewport.height - size * 1.4
        x, y = (stats.shown(value) for value in point)
        return [
            Segments(cross, Stroke("curve2", 3)),
            Dots(((px, py),), "curve4", 4),
            Label(4, foot, f"xc={x}", size, "ink"),
            Label(viewport.width - 4, foot, f"yc={y}", size, "ink", Align.RIGHT),
        ]

    def _answer(self, answer: model.Answer, viewport: Viewport, size: float) -> list[Shape]:
        if answer.point is not None:
            return self._pointer(answer.point, viewport, size)
        shapes: list[Shape] = []
        if (line := answer.line) is not None:
            window = viewport.window
            middle = ((window.x_min + window.x_max) / 2, (window.y_min + window.y_max) / 2)
            away = line.c - line.a * middle[0] - line.b * middle[1]
            x, y = middle[0] + away * line.a, middle[1] + away * line.b
            reach = window.x_max - window.x_min + window.y_max - window.y_min
            ends = [(x - s * reach * line.b, y + s * reach * line.a) for s in (-1, 1)]
            size_ = viewport.width, viewport.height
            shapes.append(
                Segments(tuple(window.to_screen(*end, *size_) for end in ends), Stroke("curve2", 2))
            )
        foot = viewport.height - size * 1.4
        return [*shapes, Label(4, foot, self.answer_text(answer), size, "ink")]

    @staticmethod
    def answer_text(answer: model.Answer) -> str:
        """An answer in words, as the foot of the graph shows it."""
        if answer.point is not None:
            x, y = (stats.shown(value) for value in answer.point)
            return f"xc={x} yc={y}"
        if answer.line is not None:
            return shapes.equation_of(answer.line, stats.shown)
        return f"{answer.name}={stats.shown(answer.value)}"

    # ---- making the graph -----------------------------------------------------------------------

    def draw_graph(self) -> None:
        if not self.calculator.busy:
            self.host.page.run_task(self.make_graph)

    async def make_graph(self) -> bool:
        """The equation read and its curve drawn; False (a message shown) if it will not do."""
        if self.names() != list(self.boxes):
            self._make_boxes()
        try:
            relation = await self._relation()
            found = shapes.coefficients(relation)
        except ValueError as error:
            self.host.shell.notice(gsolve.ERROR_TITLE, str(error))
            self.host.refresh()
            return False
        self.drawn = Drawn(relation, found, shapes.conic(found))
        self.host.refresh()
        return True

    async def _relation(self) -> implicit.Relation:
        """Left - right, with the letters at their boxes' values."""
        left, equals, right = self.editor.equation.partition("=")
        if not (equals and left.strip() and right.strip()) or "=" in right:
            raise ValueError(model.NO_EQUATION)
        names = self.letters()
        if len(names) + 2 > len(ARGUMENTS):
            raise ValueError(shapes.NOT_CONIC)
        given = []
        for name in names:
            value = await self.number(self.editor.values[name])
            if value is None:
                raise ValueError(INVALID)
            given.append(value)
        source, error = await self.calculator.define_graph(
            _NAME, f"({left})-({right})", "x", ",".join(["y", *names])
        )
        if source is None:
            raise ValueError(error or INVALID)
        compiled = compile_many_source(source, 2 + len(names))
        return lambda x, y: compiled(x, y, *given)

    def lesson_plot(self) -> str:
        return "" if self.drawn is None else self.drawn.shape.kind

    def lesson_readout(self) -> str:
        drawn = self.drawn
        if drawn is None:
            return ""
        if drawn.trace is not None:
            return self.answer_text(model.Answer(point=self._traced(drawn)))
        if drawn.both:
            return drawn.both
        return self.answer_text(drawn.answers[drawn.at]) if drawn.answers else ""

    def close_graph(self) -> None:
        self.drawn = None
        self.host.refresh()

    def close_window(self) -> bool:
        """Back (SDD-15 section 8.5): the graph under the editor closes, as Esc does."""
        if self.drawn is None:
            return False
        self.close_graph()
        return True

    # ---- the graph under a finger, and the keys --------------------------------------------------

    def _drag_start(self, event: ft.DragStartEvent) -> None:
        if event.local_position is not None:
            self.finger = (event.local_position.x, event.local_position.y)

    def _dragged(self, event: ft.DragUpdateEvent) -> None:
        if event.local_position is not None:
            self.drag(event.local_position.x, event.local_position.y)

    def drag(self, x: float, y: float) -> None:
        """A finger pans the window."""
        if self.drawn is None or self.finger is None:
            return
        low_x, high_x, low_y, high_y = self.window()
        width, height = self._size()
        across = (self.finger[0] - x) / width * (high_x - low_x)
        up = (y - self.finger[1]) / height * (high_y - low_y)
        self.editor.window = (low_x + across, high_x + across, low_y + up, high_y + up)
        self.finger = (x, y)
        self.host.refresh()

    def press(self, key: kb.Key) -> bool:
        if key.action == kb.ESC and self.drawn is not None:
            self.close_graph()
            return True
        if key.action in (kb.LEFT, kb.RIGHT) and self._move(-1 if key.action == kb.LEFT else 1):
            return True
        return super().press(key)

    def computer_key(self, name: str) -> bool:
        if name == "Escape" and self.drawn is not None:
            self.close_graph()
            return True
        step = {"Arrow Left": -1, "Arrow Right": 1}.get(name)
        return step is not None and self._move(step)

    def _move(self, step: int) -> bool:
        """◀ and ▶: to the next answer, or along the curve; False with neither shown."""
        drawn = self.drawn
        if drawn is None or (drawn.trace is None and not drawn.answers):
            return False
        if drawn.both:
            return True  # both are shown: there is no next one
        if drawn.trace is None:
            drawn.at = (drawn.at + step) % len(drawn.answers)
        else:
            curves = model.pieces(drawn.shape, self.window())
            piece, at = drawn.trace
            at += step * _TRACE_STEP
            if not 0 <= at < len(curves[piece]):  # on to the other branch, or round again
                piece, at = (piece + 1) % len(curves), 0 if step > 0 else len(curves[0]) - 1
            drawn.trace = (piece, at)
        self.host.refresh()
        return True

    def _traced(self, drawn: Drawn) -> model.Point:
        assert drawn.trace is not None
        piece, at = drawn.trace
        return model.pieces(drawn.shape, self.window())[piece][at]

    # ---- the menus ------------------------------------------------------------------------------

    def menu(self, action: str) -> None:
        dialogs = {"form": self.open_form, "fit": self.open_fit}
        if action in dialogs:
            dialogs[action]()
            return
        if action == "clear_all":
            self.editor, self.drawn = model.Editor(), None
            self._make_boxes()
        elif action in _ZOOMS or action in {"original", "square"}:
            self.zoom(action)
        elif action in _CALS:
            self._with_graph(lambda _: self.open_cal(action))
        elif action == TRACE or action in dict(_FEATURES).values():
            self._with_graph(lambda drawn: self._solve(drawn, action))
        else:
            self.edit(action)
        self.host.refresh()

    def _with_graph(self, act: Callable[[Drawn], object]) -> None:
        if self.drawn is None:
            self.host.shell.notice(model.TITLE, "Draw the graph first.")
        else:
            act(self.drawn)

    def _solve(self, drawn: Drawn, action: str) -> None:
        """Trace, or a G-Solve command with nothing to ask."""
        drawn.trace, drawn.answers, drawn.at, drawn.both = None, [], 0, ""
        if action == TRACE:
            if drawn.shape.kind != model.OTHER:
                drawn.trace = (0, 0)
            return
        if action in model.FEATURES:
            self._show(drawn, model.answers(drawn.shape, action))
            if action == model.ASYMPTOTES and drawn.answers:
                drawn.both = model.asymptotes_text(drawn.found, drawn.shape)
        else:
            self._show(drawn, model.crossings(drawn.found, action))

    def _show(self, drawn: Drawn, answers: list[model.Answer]) -> None:
        drawn.trace, drawn.answers, drawn.at, drawn.both = None, answers, 0, ""
        if not answers:
            self.host.shell.notice(gsolve.ERROR_TITLE, gsolve.NOT_FOUND)

    def zoom(self, action: str) -> None:
        if action == "original":  # as first drawn
            self.editor.window = None
            return
        low_x, high_x, low_y, high_y = self.window()
        x, y = (low_x + high_x) / 2, (low_y + high_y) / 2
        across, up = (high_x - low_x) / 2, (high_y - low_y) / 2
        if action == "square":
            width, height = self._size()
            up = across * height / width
        by = _ZOOMS.get(action, 1.0)
        window = (x - across * by, x + across * by, y - up * by, y + up * by)
        if not window_error(*window):
            self.editor.window = window

    # ---- the dialogs -----------------------------------------------------------------------------

    def _open(
        self,
        title: str,
        fields: tuple[Field, ...],
        check: Callable[[dict[str, str]], str | Callable[[], object]],
        again: Callable[[], object],
    ) -> object:
        if self.host.device:
            return self.host.open_screen(title, fields, check, elsewhere=lambda _: again())
        return computer_dialog(self.host, title, fields, check)

    def open_form(self) -> object:
        """Form ▸ Insert Conics Form: the form chosen is the equation, with a box a letter."""

        def use(form: str) -> None:
            self.editor.equation = form
            self.editor.values, self.editor.window, self.drawn = {}, None, None
            self._make_boxes()
            self.focus = self.names()[1]
            self._focus()
            self.host.refresh()

        return self._open(
            FORM_TITLE, (_form_field(),), lambda values: lambda: use(values["form"]), self.open_form
        )

    def open_fit(self) -> object:
        """Fit ▸ Fit into Conics Form: the equation written in the form chosen."""
        keys = {equation: key for key, equation in model.FORMS}

        def check(values: dict[str, str]) -> Callable[[], object]:
            return lambda: self.host.page.run_task(self.fit, keys[values["form"]])

        return self._open(FIT_TITLE, (_form_field(),), check, self.open_fit)

    async def fit(self, form: str) -> bool:
        if not await self.make_graph() or self.drawn is None:
            return False
        try:
            self.editor.equation = model.fit(self.drawn.found, form)
        except ValueError as error:
            self.host.shell.notice(FIT_TITLE, str(error))
            return False
        self.editor.values = {}
        self._make_boxes()
        self.host.refresh()
        return True

    def open_cal(self, action: str) -> object:
        """x-Cal and y-Cal: the curve's points at a y, or at an x."""
        title, asked = _CALS[action]

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            value = stats.number(values["value"])
            if value is None:
                return INVALID

            def use() -> None:
                if self.drawn is not None:
                    self._show(self.drawn, model.crossings(self.drawn.found, action, float(value)))
                self.host.refresh()

            return use

        return self._open(
            title, (Field("value", asked, "0"),), check, lambda: self.open_cal(action)
        )

    def open_view_window(self) -> object:
        names = ("xmin", "xmax", "ymin", "ymax")
        fields = tuple(
            Field(name, name, stats.box_text(value))
            for name, value in zip(names, self.window(), strict=True)
        )

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            found = [stats.number(values[name]) for name in names]
            if any(value is None for value in found):
                return INVALID
            low_x, high_x, low_y, high_y = (float(value or 0) for value in found)
            if problem := window_error(low_x, high_x, low_y, high_y):
                return problem

            def use() -> None:
                self.editor.window = (low_x, high_x, low_y, high_y)
                self.host.refresh()

            return use

        return self._open(VIEW_WINDOW, fields, check, self.open_view_window)

    # ---- the document ---------------------------------------------------------------------------

    def dump(self) -> dict[str, object]:
        return self.editor.to_dict()

    async def load(self, raw: object) -> None:
        self.editor, self.drawn = model.Editor.from_dict(raw), None
        self.focus = EQUATION
        self._make_boxes()
        self.host.refresh()


def _form_field() -> Field:
    """The forms, each chosen (and named in a lesson) by its equation."""
    equations = tuple((equation, equation) for _, equation in model.FORMS)
    return Field("form", "Form", equations[0][0], choices=equations)


def _ticks(window: Window, width: float, height: float) -> Scales:
    """The axes' marks: as far apart up as across where the scales are equal, so that a circle's
    marks look right."""
    across, up = window.x_max - window.x_min, window.y_max - window.y_min
    x = automatic_tick_step(window.x_min, window.x_max)
    if math.isclose(across / width, up / height, rel_tol=0.01):
        return Scales(x, x)
    return Scales(x, automatic_tick_step(window.y_min, window.y_max))


def _items(controls: list[ft.SubmenuButton] | list[ft.Control]) -> list[ft.MenuItemButton]:
    """Every item of these menus, inside their submenus too."""
    found: list[ft.MenuItemButton] = []
    for control in controls:
        if isinstance(control, ft.MenuItemButton):
            found.append(control)
        elif isinstance(control, ft.SubmenuButton):
            found += _items(control.controls)
    return found
