"""The Sequence application's screen: the Sequence Editor, its table and its graph (UG ch. 6).

The editor's tabs, Recursive and Explicit, each have three lines: a tick box, the line's term
(`aₙ₊₁:` while empty, `aₙ₊₁=` once stored: check 4, P10) and its formula, and on Recursive
the first terms under it (`a₀=0`). EXE stores the line the cursor is in and moves to the
next box; a stored formula is ticked. The toolbar makes the table under the editor (the kind
chosen from the ▼ beside its button; check 6 AP43), opens Sequence Table Input, and
draws the ticked lines' terms joined (Connect) or as points (G-Plot) where the editor was,
in the View Window as it stands;
Esc (or Computer view's Close graph) brings the editor back. The RUN window is Main, where
rSolve and Σ work with the same terms.
"""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING

import flet as ft
import flet.canvas as cv

from cassim.app.code_text import keep_cursor
from cassim.app.scene_canvas import layer_shapes
from cassim.core.compat.math_source import compile_many_source
from cassim.device import engine
from cassim.device.wizard import Field
from cassim.devices.classpad import cobweb, gsolve, number_table
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad import sequence_editor as model
from cassim.devices.classpad.graph_table import Scales
from cassim.devices.classpad.menus import Choice, MenuBar
from cassim.devices.classpad.statistics import box_text
from cassim.devices.classpad.statistics import number as typed_number
from cassim.devices.classpad.ui.statistics_view import computer_dialog
from cassim.graph.sampling import Window

if TYPE_CHECKING:
    from collections.abc import Callable

    from cassim.devices.classpad.ui.app import ClassPadApp, Tool

FORMULA = -1  # a line's formula box; 0 and 1 are its first terms
VIEW_WINDOW = "View Window"
TABLE_TYPES = "Table types"  # the ▼ beside the table button: the table kinds (check 5 AK3)
GRAPH_TYPE = "Type"  # the graph's terms or sums, asked with Σdisplay On (check 5 AK6)


def menu_bar(kind: model.Kind) -> tuple[tuple[str, tuple[Choice, ...]], ...]:
    """The Sequence Editor's menus, after ⚙: Edit, Type, n,aₙ and ◆ (UG p. 125; check 4,
    P10). In n,aₙ the terms ahead of the type's are greyed, as the device has them."""
    terms = [Choice("n", "insert:n")]
    terms += [Choice(f"{name}ₙ", f"insert:{name}ₙ") for name in model.NAMES]
    for ahead in (1, 2):
        usable = ahead < kind.ahead
        for name in model.NAMES:
            term = f"{name}ₙ₊{'₁' if ahead == 1 else '₂'}"
            terms.append(Choice(term, f"insert:{term}" if usable else "", rule=name == "a"))
    terms.append(Choice("Explicit", items=tuple(Choice(f"{n}ₙE") for n in model.NAMES)))
    return (
        ("Edit", (Choice("Clear All", "clear_all"),)),
        ("Type", tuple(Choice(k.label, f"kind:{at}") for at, k in enumerate(model.KINDS))),
        ("n,aₙ", tuple(terms)),
        (
            "◆",
            (
                Choice(
                    "Σdisplay",
                    items=(Choice("On", "sigma:on"), Choice("Off", "sigma:off")),
                ),
                Choice("Set Sequence"),
                Choice("Clear Sheet", "clear_sheet"),
                Choice("Table to List", "table_to_list", rule=True),
                Choice("ReTable", "retable"),
                Choice("Delete Table", "delete_table"),
                Choice("Link"),
            ),
        ),
    )


class SequenceView:
    """The Sequence application in a `ClassPadApp`: its part of the screen, its menus and
    toolbar, and what its keys do."""

    def __init__(self, host: ClassPadApp) -> None:
        self.host = host
        self.calculator = host.calculator  # Main's, or in a strip the page's
        self.editor = model.SequenceEditor()
        self.graph = model.SequenceGraph()
        self.graph_on = False  # the graph in place of the editor
        self.cobweb: cobweb.Cobweb | None = None  # the graph is a cobweb diagram, this line's
        self.cobwebs: list[cobweb.Cobweb] = []  # every ticked line's
        self.table_on = False  # the table made, under the editor
        self.table_active = False  # the table has the cursor keys (a tap on it)
        self.cursor = number_table.TableCursor()
        self.focus: tuple[int, int] = (0, FORMULA)  # the line, and its box
        self.fresh = False  # the box EXE moved to is highlighted: a key types over it (P10)
        self.graph_sigma = False  # the graph draws the Σ column (the Type dialog's Σaₙ)
        self.boxes: dict[tuple[str, int, int], ft.TextField] = {}
        for tab in model.TABS:
            for at in range(len(model.NAMES)):
                for part in (FORMULA, 0, 1):
                    self.boxes[tab, at, part] = box = self._box(at, part)
                    box.value = "" if part == FORMULA else "0"
        self.tabs = ft.Row(spacing=0)
        self.lines = ft.Column(spacing=0, scroll=ft.ScrollMode.AUTO, expand=True)
        self.graph_stack = ft.Stack()
        self.table_stack = ft.Stack()
        self.table_box = ft.Container(
            ft.GestureDetector(content=self.table_stack, on_tap_down=self._table_tap)
        )
        self.upper = ft.Container(expand=True)
        self.toolbar = ft.Row(spacing=6, wrap=True)  # Computer view's buttons
        self.table_types_open = False  # the ▼ beside the table button (ClassPad check 5 AK3)
        self.table_types = ft.Column(spacing=0, visible=False)
        self.part = ft.Column(
            [self.toolbar, self.table_types, self.upper, self.table_box], spacing=4, expand=True
        )
        self.menus: list[ft.SubmenuButton] = []
        for label, choices in menu_bar(self.editor.kind):
            menu = ft.SubmenuButton(content=label, controls=host.menu_choices(choices, self.menu))
            menu.on_open = lambda _: host.menu_shown(1)
            menu.on_close = lambda _: host.menu_shown(-1)
            host.device_menus[menu] = label  # styled for the screen with the others
            self.menus.append(menu)

    def _box(self, at: int, part: int) -> ft.TextField:
        return ft.TextField(
            dense=True,
            expand=True,
            border=ft.NoInputBorder(),
            content_padding=ft.Padding.symmetric(horizontal=4, vertical=2),
            on_focus=lambda _: self._focused(at, part),
            on_change=lambda _: self.host.lesson_moved(),
            on_submit=lambda _: self.exe(),
            on_selection_change=keep_cursor,
        )

    # ---- a lesson open (`ui.tutorials`) --------------------------------------------------------

    def menu_model(self) -> MenuBar:
        return menu_bar(self.editor.kind)

    def lesson_entry(self) -> str:
        """The box the cursor is in, as a typing step reads it ("" while EXE's highlight
        waits to be typed over)."""
        return "" if self.fresh else self._focused_box().value or ""

    def lesson_type(self, text: str) -> None:
        self.fresh = False
        self._focused_box().value = text
        self.host.refresh()

    def fill(self, name: str, text: str) -> None:
        del name, text  # the boxes are typed in: `lesson_type`

    def lesson_taps(self) -> dict[str, Callable[[], object]]:
        """The editor's tabs, Recursive and Explicit."""
        return {tab: lambda tab=tab: self.show_tab(tab) for tab in model.TABS}

    # ---- drawing ------------------------------------------------------------------------------

    def tools(self) -> list[Tool]:
        """The toolbar: the table, the ▼ of table kinds beside it, Sequence Table Input, the two
        graphs, View Window and Main (the RUN window's place); Zoom Auto with a graph, and
        Computer view's Close graph."""
        from cassim.devices.classpad.ui.app import Tool  # noqa: PLC0415 (the app imports this)

        found = [
            Tool(model.TABLE_KINDS[self.editor.table], self.make_table, ft.Icons.TABLE_ROWS),
            Tool(TABLE_TYPES, self.toggle_table_types, text="▼"),
            Tool(model.TABLE_INPUT, self.open_table_input, ft.Icons.TABLE_CHART),
            Tool("Connect graph", lambda: self.draw_graph(model.CONNECT), ft.Icons.SHOW_CHART),
            Tool("Plot graph", lambda: self.draw_graph(model.PLOT), ft.Icons.SCATTER_PLOT),
            Tool("Cobweb diagram", self.draw_cobweb, ft.Icons.STAIRS),
            Tool(VIEW_WINDOW, self.open_view_window, ft.Icons.CROP_FREE),
            Tool("Main", lambda: self.host.show_app("main"), text="√α"),
        ]
        if self.graph_on:
            found.insert(5, Tool("Zoom Auto", self.zoom_auto, ft.Icons.FIT_SCREEN))
            if self.cobweb is not None:  # as EXE, for a computer or a finger
                found.insert(0, Tool("Next step", self.next_stroke, text="Step"))
                if len(self.cobwebs) > 1:  # as ▼
                    found.insert(1, Tool("Next sequence", self.next_cobweb, text="▼"))
            if not self.host.device:
                found.append(Tool("Close graph", self.close_graph, ft.Icons.CLOSE))
        return found

    def toggle_table_types(self) -> None:
        """The ▼ beside the table button: the list of table kinds opens, or closes."""
        self.table_types_open = not self.table_types_open
        self.host.refresh()

    def choose_table(self, kind: str) -> None:
        """A table kind from the ▼'s list: the list closes and that table is made at once;
        the table button keeps its picture (ClassPad check 5 AK3)."""
        self.table_types_open = False
        self.menu(f"table:{kind}")

    def draw(self) -> None:
        host, editor = self.host, self.editor
        theme = host.theme
        px = host.plan.px if host.device else (lambda size: size)
        size = px(13)
        self.table_types.visible = self.table_types_open
        self.table_types.controls = [
            ft.TextButton(
                f"{'●' if key == editor.table else '○'} {label}",
                on_click=lambda _, key=key: self.choose_table(key),
                style=ft.ButtonStyle(color=theme.screen_text),
            )
            for key, label in model.TABLE_KINDS.items()
        ]
        colours = host.graph_colours()
        keyboard = host.keyboard_type()  # none on a touch screen: the device's keys type
        for field in self.boxes.values():
            field.keyboard_type = keyboard
        self.tabs.controls = [
            ft.Container(
                ft.Text(tab, size=size, color=theme.screen_text),
                padding=ft.Padding.symmetric(horizontal=px(6), vertical=px(2)),
                border=ft.Border.all(1, theme.chip_edge),
                bgcolor=theme.screen if tab == editor.tab else theme.chip_edge,
                on_click=lambda _, tab=tab: self.host.tap_tool(tab),
            )
            for tab in model.TABS
        ]
        rows: list[ft.Control] = []
        for at, line in enumerate(editor.lines()):
            head = editor.head(line) + ("=" if line.formula.strip() else ":")
            box = self.boxes[editor.tab, at, FORMULA]
            box.text_size = size
            box.color = colours[f"curve{at + 1}"]
            rows.append(
                ft.Row(
                    [
                        ft.Checkbox(
                            value=line.ticked,
                            on_change=lambda event, line=line: self._tick(line, event),
                            visual_density=ft.VisualDensity.COMPACT if host.device else None,
                            scale=0.8 * host.plan.scale if host.device else None,
                        ),
                        ft.Text(head, size=size, color=colours[f"curve{at + 1}"]),
                        box,
                    ],
                    spacing=2,
                )
            )
            if editor.tab != model.RECURSIVE:
                continue
            for k, name in enumerate(editor.kind.starts(line.name)):
                start = self.boxes[editor.tab, at, k]
                start.text_size, start.color = size, theme.screen_text
                rows.append(
                    ft.Row(
                        [ft.Text(f"{name}=", size=size, color=theme.screen_text), start],
                        spacing=2,
                    )
                )
                rows[-1] = ft.Container(rows[-1], padding=ft.Padding.only(left=px(44)))
        self.lines.controls = rows
        self.toolbar.visible = not host.device
        if not host.device:
            self.toolbar.controls = [
                ft.OutlinedButton(
                    content=t.label, icon=t.icon, on_click=lambda _, act=t.act: act and act()
                )
                for t in self.tools()
            ]
        width, height = host.graph_size()
        if self.graph_on:
            # with no table under it, a graph on the device has the table's half too
            alone = host.device and not self.table_on
            self._draw_graph(width, height * (1.9 if alone else 1.0))
            self.upper.content = self.graph_stack
        else:
            self.upper.content = ft.Column([self.tabs, self.lines], spacing=0, expand=True)
        self.table_box.visible = self.table_on
        if self.table_on:
            self._draw_table(width, height)
        for box in (self.table_box,):
            box.bgcolor = theme.screen
            box.border = ft.Border.all(
                1, theme.panel_accent if self.table_active else theme.chip_edge
            )

    def _draw_table(self, width: float, height: float) -> None:
        table = self.editor.columns()
        scale = self.host.plan.scale if self.host.device else 1.0
        function = ("", "ink")
        ticked = self.editor.ticked()
        column = self.cursor.column
        if 0 < column < len(table):  # a term's cell: its line's formula over the heads (UG p. 125)
            name = table[column].name.lstrip("Σ")[0]
            line = next((line for line in ticked if line.name == name), None)
            if line is not None:
                function = (
                    f"{self.editor.head(line)}={line.formula}",
                    f"curve{model.NAMES.index(name) + 1}",
                )
        scene = number_table.table_scene(
            table, self.cursor, width, height, scale, function=function
        )
        colours = self.host.graph_colours()
        self.table_stack.controls = [
            cv.Canvas(shapes=layer_shapes(layer, colours), width=width, height=height)
            for layer in scene.layers
        ]
        self.table_stack.width, self.table_stack.height = width, height

    def _draw_graph(self, width: float, height: float) -> None:
        size = self.host.plan.px(12) if self.host.device else 13
        if self.cobweb is not None:
            window, scales = self.graph.window, self.graph.scales
            others = [each for each in self.cobwebs if each is not self.cobweb]
            scene = self.cobweb.scene(window, scales, width, height, size, others)
        else:
            points = self.editor.points(sigma=self.graph_sigma)
            scene = self.graph.scene(points, width, height, label_size=size)
        colours = self.host.graph_colours()
        self.graph_stack.controls = [
            cv.Canvas(shapes=layer_shapes(layer, colours), width=width, height=height)
            for layer in scene.layers
        ]
        self.graph_stack.width, self.graph_stack.height = width, height

    # ---- the editor -----------------------------------------------------------------------------

    def show_tab(self, tab: str) -> None:
        self.editor.tab = tab
        self.focus = (0, FORMULA)
        self.cursor = number_table.TableCursor()
        self.host.refresh()

    def _focused(self, at: int, part: int) -> None:
        if self.focus != (at, part):  # a tap in another box: the cursor, not a highlight
            self.fresh = False
        self.focus = (at, part)
        self.table_active = False

    def _tick(self, line: model.Line, event: ft.Event[ft.Checkbox]) -> None:
        line.ticked = bool(event.control.value)
        self.host.refresh()

    def _focused_box(self) -> ft.TextField:
        at, part = self.focus
        return self.boxes[self.editor.tab, at, part]

    def _next_focus(self) -> None:
        """EXE's move: a formula to its first term, a term to the next, the last to the next
        line's formula (check 4, P10)."""
        at, part = self.focus
        last = self.editor.kind.ahead - 1 if self.editor.tab == model.RECURSIVE else -1
        if part < last:
            self.focus = (at, part + 1)
        else:
            self.focus = ((at + 1) % len(model.NAMES), FORMULA)
        self.fresh = True
        self._focus(select=True)

    def _focus(self, *, select: bool = False) -> None:
        """The cursor into the box `focus` names (Computer view: a computer's typing), at its
        end, or with `select` all its text highlighted."""
        self.host.page.run_task(_focus, self._focused_box(), select)

    def exe(self) -> None:
        if self.calculator.busy:
            return
        at, part = self.focus
        text = (self._focused_box().value or "").strip()
        self.host.page.run_task(self.store, self.editor.tab, at, part, text)

    async def store(self, tab: str, at: int, part: int, text: str) -> bool:
        """EXE in a box: a formula compiled and ticked, or a first term worked out; then the
        next box. False (an error shown) if the engine refused it."""
        line = self.editor.lines(tab)[at]
        if part == FORMULA:
            done = await self._compile(tab, at, text)
            if done:
                line.ticked = bool(text)
        else:
            value = model.number(text) if text else None
            if value is None and text:
                # one the engine works out shows its decimal (check 5 AK9: √2 is 1.414213562)
                value, shown = await self._worked_out_shown(text)
                if value is not None:
                    text = self.boxes[tab, at, part].value = shown
            done = value is not None
            if done:
                line.starts[part], line.values[part] = text, value
            else:
                self.host.shell.notice(gsolve.ERROR_TITLE, "Invalid data type")
        if done:
            self._next_focus()
        self.host.refresh()
        return done

    async def _compile(self, tab: str, at: int, text: str) -> bool:
        line = self.editor.lines(tab)[at]
        name = f"seq{at + 1 + (3 if tab == model.EXPLICIT else 0)}"
        if not text:
            line.formula, line.compiled, line.error = "", None, None
            return True
        source, error = await self.calculator.define_graph(
            name, model.engine_formula(text), "n", model.PARAMETERS
        )
        if source is None:
            # A variable the formula does not have (`x`): the device stores the line, ticked,
            # and the table gives Invalid Data Type (ClassPad check 5 AK9)
            if not error or "cassim_" in error or error == engine.UNDEFINED_NAME:
                line.formula, line.compiled, line.error = text, None, model.BAD_TERM
                return True
            self.host.shell.notice(gsolve.ERROR_TITLE, error)
            return False
        line.formula, line.compiled, line.error = text, _compiled(source), None
        return True

    async def _worked_out(self, text: str) -> float | None:
        return (await self._worked_out_shown(text))[0]

    async def _worked_out_shown(self, text: str) -> tuple[float | None, str]:
        """A first term the engine works out: its value, and its decimal as the device shows
        it (`1.414213562`)."""
        result = await self.calculator.evaluate(f"approx({text})", keep_ans=True)
        value = None if result.error else _float(result.full or result.text)
        return value, result.text

    def press(self, key: kb.Key) -> bool:
        """A device key in the Sequence app; False for one it leaves to the app."""
        action = key.action
        if action == kb.ESC and self.graph_on:
            self.close_graph()
            return True
        if action == kb.EXE and self.graph_on and self.cobweb is not None:
            self.next_stroke()
            return True
        if action in (kb.UP, kb.DOWN) and self.graph_on and self.cobweb is not None:
            self.next_cobweb(-1 if action == kb.UP else 1)
            return True
        steps = {kb.UP: (-1, 0), kb.DOWN: (1, 0), kb.LEFT: (0, -1), kb.RIGHT: (0, 1)}
        if action in steps and self.table_on and self.table_active:
            down, across = steps[action]
            self.move_cursor(down=down, across=across)
            return True
        if action in (kb.UP, kb.DOWN):
            self._step_focus(-1 if action == kb.UP else 1)
        elif action == kb.EXE:
            self.exe()
        elif action in (kb.BACKSPACE, kb.CLEAR):
            self.fresh = False
            box = self._focused_box()
            box.value = "" if action == kb.CLEAR else (box.value or "")[:-1]
            self.host.refresh()
        elif not action:
            self.insert(key)
        else:
            return False
        return True

    def insert(self, key: kb.Key) -> None:
        box = self._focused_box()
        text = "" if self.fresh else box.value or ""
        self.fresh = False
        box.value, _ = kb.typed(text, len(text), len(text), key, ans=False)
        self.host.refresh()
        self._focus()

    def _step_focus(self, step: int) -> None:
        """↑ and ↓ among the boxes shown, in order."""
        order = []
        for at in range(len(model.NAMES)):
            order.append((at, FORMULA))
            if self.editor.tab == model.RECURSIVE:
                order.extend((at, k) for k in range(self.editor.kind.ahead))
        index = order.index(self.focus) if self.focus in order else 0
        self.focus = order[(index + step) % len(order)]
        self.fresh = False
        self._focus()
        self.host.refresh()

    def computer_key(self, name: str) -> bool:
        """A computer's arrows with the table active, and Esc (typing goes into the boxes)."""
        if name == "Escape" and self.graph_on:
            self.close_graph()
            return True
        if name in {"Enter", "Numpad Enter"} and self.graph_on and self.cobweb is not None:
            self.next_stroke()
            return True
        if name in {"Arrow Up", "Arrow Down"} and self.graph_on and self.cobweb is not None:
            self.next_cobweb(-1 if name == "Arrow Up" else 1)
            return True
        steps = {
            "Arrow Up": (-1, 0),
            "Arrow Down": (1, 0),
            "Arrow Left": (0, -1),
            "Arrow Right": (0, 1),
        }
        if name in steps and self.table_on and self.table_active:
            self.move_cursor(down=steps[name][0], across=steps[name][1])
            return True
        return False

    def menu(self, action: str) -> None:
        """An Edit, Type, n,aₙ or ◆ item."""
        verb, _, rest = action.partition(":")
        editor = self.editor
        if verb == "insert":
            box = self._focused_box()
            box.value = ("" if self.fresh else box.value or "") + rest
            self.fresh = False
            self._focus()
        elif verb == "kind":
            editor.kind = model.KINDS[int(rest)]
            editor.tab = model.RECURSIVE
            self._remake_menus()
        elif action == "table_to_list":
            self.table_to_list()
            return
        elif verb == "table":
            editor.table = rest
            self.make_table()
            return
        elif verb == "sigma":  # Σdisplay: each line's running sums beside it (check 5 AK4)
            editor.sigma = rest == "on"
        elif action == "clear_all":
            self._clear(model.TABS)
        elif action == "clear_sheet":
            self._clear((editor.tab,))
        elif action == "delete_table":
            self.table_on = self.table_active = False
        elif action == "retable" and self.table_on:
            self.cursor = number_table.TableCursor()
        self.host.refresh()

    def _clear(self, tabs: tuple[str, ...]) -> None:
        """Clear All (both tabs) or Clear Sheet (the tab shown): empty lines, first terms 0,
        nothing ticked (check 2, S0d; check 4)."""
        for tab in tabs:
            self.editor.lines(tab)[:] = [model.Line(name) for name in model.NAMES]
            for (box_tab, _, part), box in self.boxes.items():
                if box_tab == tab:
                    box.value = "" if part == FORMULA else "0"
        self.table_on = self.graph_on = False
        self.cobweb = None

    def _remake_menus(self) -> None:
        for menu, (_, choices) in zip(self.menus, menu_bar(self.editor.kind), strict=True):
            menu.controls = self.host.menu_choices(choices, self.menu)
            self.host.menus_changed = True

    # ---- the table -----------------------------------------------------------------------------

    def _cannot_tabulate(self) -> bool:
        """Show why the table cannot be made, if it cannot: nothing ticked, or Sequence Table
        Input's Start and End (ClassPad check 5 AK5)."""
        ticked = self.editor.ticked()
        problem = "" if ticked else model.NO_SEQUENCES
        problem = problem or model.table_input_error(self.editor.start, self.editor.end)
        problem = problem or next((line.error for line in ticked if line.error), "")
        if problem:
            self.host.shell.notice(gsolve.ERROR_TITLE, problem)
        return bool(problem)

    def make_table(self) -> None:
        if self._cannot_tabulate():
            return
        self.table_on, self.table_active = True, True
        self.cursor = number_table.TableCursor()
        self.host.refresh()

    def table_to_list(self) -> object:
        """◆ ▸ Table to List: the column the cursor is in, stored as a list (check 6 AX9)."""
        table = self.editor.columns() if self.table_on else []
        if self.cursor.column >= len(table):
            return None
        return self.host.open_save_list(table[self.cursor.column].values)

    def move_cursor(self, *, down: int = 0, across: int = 0) -> None:
        table = self.editor.columns()
        rows = len(table[0].values) if table else 0
        if not rows:
            return
        self.cursor.move(rows, len(table), down=down, across=across)
        height = self.table_stack.height or self.host.graph_size()[1]
        scale = self.host.plan.scale if self.host.device else 1.0
        self.cursor.keep_in_view(number_table.shown_rows(height, scale))
        self.host.refresh()

    def _table_tap(self, event: ft.TapEvent) -> None:
        if event.local_position is None:
            return
        table = self.editor.columns()
        scale = self.host.plan.scale if self.host.device else 1.0
        width = self.table_stack.width or self.host.graph_size()[0]
        line = int(event.local_position.y // (number_table.ROW_H * scale)) - 1
        row = line + self.cursor.top
        column = int(event.local_position.x // (width / max(1, len(table))))
        self.table_active = True
        if line >= 0 and 0 <= row < len(table[0].values) and 0 <= column < len(table):
            self.cursor.row, self.cursor.column = row, column
        self.host.refresh()

    def open_table_input(self) -> object:
        """Sequence Table Input: Start and End, the n of the table's first and last rows. Any
        numbers are taken; the table checks them (ClassPad check 5 AK5: Start 3, End 1 is
        stored, and making the table gives Invalid Table Input Value)."""
        editor = self.editor
        fields = (
            Field("start", "Start", str(editor.start)),
            Field("end", "End", str(editor.end)),
        )

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            start, end = _float(values["start"]), _float(values["end"])
            if start is None or end is None:
                return "Invalid data type"  # [TBC] a box that is not a number

            def use() -> None:
                editor.start, editor.end = _whole_or(start), _whole_or(end)
                self.cursor = number_table.TableCursor()
                if self.table_on and self._cannot_tabulate():
                    self.table_on = self.table_active = self.graph_on = False
                self.host.refresh()

            return use

        if self.host.device:
            return self.host.open_screen(
                model.TABLE_INPUT, fields, check, elsewhere=lambda _: self.open_table_input()
            )
        return computer_dialog(self.host, model.TABLE_INPUT, fields, check)

    # ---- the graph -----------------------------------------------------------------------------

    def draw_graph(self, style: str) -> object:
        """The ticked lines' terms in the View Window as it stands, not fitted to them; with
        Σdisplay On the Type dialog asks first for the terms or their sums (ClassPad check 5
        AK6)."""
        if self._cannot_tabulate():
            return None
        if not self.editor.sigma:
            self._show_graph(style, sigma=False)
            return None
        fields = (Field("type", "Type", "a", choices=(("a", "aₙ"), ("sigma", "Σaₙ"))),)

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            return lambda: self._show_graph(style, sigma=values["type"] == "sigma")

        if self.host.device:
            return self.host.open_screen(
                GRAPH_TYPE, fields, check, elsewhere=lambda _: self.draw_graph(style)
            )
        return computer_dialog(self.host, GRAPH_TYPE, fields, check)

    def _show_graph(self, style: str, *, sigma: bool) -> None:
        self.graph.style, self.graph_sigma, self.cobweb = style, sigma, None
        self.graph_on = True
        self.table_on = True  # the graph is drawn from the table, which stays under it
        self.host.refresh()

    def draw_cobweb(self) -> None:
        """The cobweb diagram of the ticked lines, the pointer at the first one's first term:
        each EXE draws a stroke (check 6 AX8; check 7, BD1)."""
        try:
            self.cobwebs = cobweb.cobwebs_of(self.editor)
        except ValueError as error:
            self.host.shell.notice(gsolve.ERROR_TITLE, str(error))
            return
        self.graph_on, self.cobweb = True, self.cobwebs[0]
        self.host.refresh()

    def next_cobweb(self, step: int = 1) -> None:
        """▼ ▲: the pointer to another ticked line's diagram."""
        if self.cobweb is not None:
            at = self.cobwebs.index(self.cobweb) + step
            self.cobweb = self.cobwebs[at % len(self.cobwebs)]
            self.host.refresh()

    def next_stroke(self) -> None:
        if self.cobweb is not None:
            self.cobweb.advance()
            self.host.refresh()

    def close_graph(self) -> None:
        self.graph_on, self.cobweb = False, None
        self.host.refresh()

    def close_window(self) -> bool:
        """Back (SDD-15 section 8.5): the graph drawn where the editor was closes, as Esc does,
        and the editor comes back. False when no graph is drawn."""
        if not self.graph_on:
            return False
        self.close_graph()
        return True

    def zoom_auto(self) -> None:
        if self.cobweb is not None:
            self.graph.fit([(1, each.to_fit()) for each in self.cobwebs])
        else:
            self.graph.fit(self.editor.points(sigma=self.graph_sigma))
        self.host.refresh()

    def open_view_window(self) -> object:
        """View Window: the graph's x and y ranges and scales."""
        window, scales = self.graph.window, self.graph.scales
        fields = (
            Field("xmin", "xmin", _shown(window.x_min)),
            Field("xmax", "xmax", _shown(window.x_max)),
            Field("xscale", "xscale", _shown(scales.x)),
            Field("ymin", "ymin", _shown(window.y_min)),
            Field("ymax", "ymax", _shown(window.y_max)),
            Field("yscale", "yscale", _shown(scales.y)),
        )

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            found = {name: _float(value) for name, value in values.items()}
            if any(value is None for value in found.values()):
                return "Invalid data type"
            x_min, x_max = float(found["xmin"] or 0), float(found["xmax"] or 0)
            y_min, y_max = float(found["ymin"] or 0), float(found["ymax"] or 0)
            try:
                window = Window(x_min, x_max, y_min, y_max)
                scales = Scales(float(found["xscale"] or 0), float(found["yscale"] or 0))
            except ValueError:
                return "Invalid data"

            def use() -> None:
                self.graph.window, self.graph.scales = window, scales
                self.host.refresh()

            return use

        if self.host.device:
            return self.host.open_screen(
                VIEW_WINDOW, fields, check, elsewhere=lambda _: self.open_view_window()
            )
        return computer_dialog(self.host, VIEW_WINDOW, fields, check)

    # ---- the document --------------------------------------------------------------------------

    def dump(self) -> dict[str, object]:
        return self.editor.to_dict()

    async def compile_again(self) -> None:
        """Every formula compiled again, in the angle unit now used."""
        for tab in model.TABS:
            for at, line in enumerate(self.editor.lines(tab)):
                if line.formula:
                    ticked = line.ticked
                    await self._compile(tab, at, line.formula)
                    line.ticked = ticked

    async def load(self, raw: object) -> None:
        """A document's sequences: each formula compiled again, each first term worked out."""
        self.editor = editor = model.SequenceEditor.from_dict(raw)
        self.table_on = self.graph_on = self.table_active = False
        self.cobweb = None
        self.focus, self.fresh = (0, FORMULA), False  # Back in a lesson starts it here again
        self._remake_menus()
        for tab in model.TABS:
            for at, line in enumerate(editor.lines(tab)):
                self.boxes[tab, at, FORMULA].value = line.formula
                for k in (0, 1):
                    self.boxes[tab, at, k].value = line.starts[k]
                    if line.values[k] is None:
                        line.values[k] = await self._worked_out(line.starts[k])
                if line.formula:
                    ticked = line.ticked
                    await self._compile(tab, at, line.formula)
                    line.ticked = ticked
        self.host.refresh()


def _compiled(source: str) -> Callable[..., float]:
    return compile_many_source(source, model.COUNT)


async def _focus(box: ft.TextField, select: bool) -> None:
    """The cursor into `box`, at the end of its text or (`select`) with all of it selected:
    focusing a field in the browser selects it all, so a key types over it."""
    with contextlib.suppress(RuntimeError, AssertionError):  # not on a page (a test)
        await box.focus()
        end = len(box.value or "")
        box.selection = ft.TextSelection(base_offset=0 if select else end, extent_offset=end)
        box.update()


def _float(text: str) -> float | None:
    """A box's number (`1/2`, `√2`), or None."""
    value = typed_number(text)
    return None if value is None else float(value)


def _whole_or(value: float) -> float:
    """A whole number as an int (`5`, not `5.0`, in the dialog and the document)."""
    return int(value) if value == int(value) else value


def _shown(value: float) -> str:
    return box_text(value)
