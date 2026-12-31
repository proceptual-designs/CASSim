"""The Statistics application's screen: the Stat Editor and Calc's dialogs (slice 8f).

The editor's columns are drawn as a grid of cells, the name row at the top and `Cal▶` at the
foot, with the edit line under them (user's guide pp. 128-130). A cell's text is sent to the
engine with its column, `{…}⇒list1`, leaving Main's `ans` alone; what the engine gives back is
what the column shows. Calc's commands open `Set Calculation` (a dialog on the screen, or
Computer view's own) and show `Stat Calculation` with the results (`statistics.Report`).

SetGraph ▸ Setting... and the toolbar's Set StatGraphs open `Set StatGraphs`; the draw button
draws the StatGraphs set to Draw under the editor (`statgraph.Plot`), asking a Histogram's
`Set Interval` first. The menu bar's ✕ (or Computer view's Esc and Close graph) closes the
graph.

On the screen Calc's Test, Interval, Distribution and Inv. Distribution are one wizard, as on
the device: a first page with Type, the command and List or Variable, then the command's
boxes, then the results, each with Next >> and << Back (check 5 AI1). Computer view keeps its
own dialogs.
"""

from __future__ import annotations

import contextlib
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import flet as ft

from cassim.app.follow import Follow
from cassim.app.kept import Kept
from cassim.app.scene_canvas import KeptScene
from cassim.device.screen_form import OK
from cassim.devices.classpad import anova, gsolve, stat_trace
from cassim.devices.classpad import distribution as dist
from cassim.devices.classpad import inference as infer
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad import statgraph as graphs
from cassim.devices.classpad import statistics as model
from cassim.devices.classpad.menus import Choice, MenuBar
from cassim.devices.classpad.statistics import CAL, NAME, SHOWN

if TYPE_CHECKING:
    from collections.abc import Callable

    from cassim.device.screen_form import ScreenForm
    from cassim.device.wizard import Field
    from cassim.devices.classpad.graph_table import Scales
    from cassim.devices.classpad.ui.app import ClassPadApp, Tool
    from cassim.graph.sampling import Window

ROWS = 8  # data rows drawn at least: the rest scroll
NEXT, BACK = "Next >>", "<< Back"  # the wizard's buttons (check 5 AI1)
_DISTRIBUTIONS = (dist.DISTRIBUTION, dist.INVERSE)
NUMBER_WIDTH = 26  # px: the row numbers' column


@dataclass(frozen=True)
class Borrowed:
    """Another application's data for the Test, Interval and Distribution wizards (the
    Spreadsheet's selected columns: check 6 AX6), and what takes the results."""

    columns: graphs.Columns
    matrix: str  # χ² Test's box to start with
    take: Callable[[dist.Result], object]


class StatisticsView:
    """The Statistics application in a `ClassPadApp`: its part of the screen, its menus and
    toolbar, and what its keys do."""

    def __init__(self, host: ClassPadApp) -> None:
        self.host = host
        self.editor = model.StatEditor()
        self.report: model.Report | None = None  # Stat Calculation, open on the screen
        self.graphs = graphs.default_graphs()  # Set StatGraphs' nine
        self.plot: graphs.Plot | dist.Graph | None = None  # the graph under the editor
        self.region: dist.Region | graphs.Plot | None = (
            None  # the open result's graph, for its Draw button
        )
        self.regression = False  # a regression's report is open: its OK draws the graphs
        # SetGraph ▸ Previous Reg: the last regression's curve, drawn with the StatGraphs while
        # ticked; a regression ticks it (UG p. 134; check 5 AH5, AH6, AH10)
        self.previous_reg = False
        self.previous_curve: Callable[[float], float] | None = None
        self.previous_equation = ""  # `y=0.6·x+2.2`, for Trace
        self.last_view: tuple[Window, Scales] | None = None  # the last StatGraphs' window
        self.linear_form = model.LINEAR_FORMS[0]  # Linear Reg's form, remembered
        self.calc_values: dict[str, str] = {}  # Set Calculation's, for a new form
        # The wizard's command and what was typed in its boxes, which << Back then Next >>
        # keep (check 5 AI2); its results' << Back
        self.wizard_typed: tuple[tuple[str, str, str], dict[str, str]] | None = None
        self.wizard_back: Callable[[], object] | None = None
        self.borrowed: Borrowed | None = None
        self.graph_drawing = KeptScene()
        self.graph_stack = self.graph_drawing.stack
        self.graph_box = ft.Container(
            self.graph_stack, visible=False, on_click=lambda _: self._activate(graph=True)
        )
        self.graph_active = False  # the graph is the active window: the menu bar is its own
        self.trace: stat_trace.Trace | None = None  # Analysis ▸ Trace
        self.previous_view: tuple[Window, Scales] | None = None  # Zoom ▸ Previous
        self._ticks: tuple[bool, ...] = ()  # SetGraph's ticks as last drawn
        self.kept_cells: Kept[ft.Control] = Kept()  # made again only when a cell changes
        self.kept_rows: Kept[ft.Row] = Kept()
        self.kept_tools: Kept[ft.Control] = Kept()
        self.names = ft.Row(spacing=0)  # above the rows, which scroll under it
        self.grid = ft.Column(spacing=0, scroll=ft.ScrollMode.AUTO, expand=True)
        self.follow = Follow(self.grid)
        self._followed: tuple[int, int, float] | None = None  # the cell last brought into view
        self.cal_row = ft.Row(spacing=0)
        self.prompt = ft.Text("", width=56, no_wrap=True)
        self.line = ft.TextField(
            dense=True,
            expand=True,
            content_padding=ft.Padding.symmetric(horizontal=6, vertical=4),
            on_submit=lambda _: self.exe(),
            on_change=lambda _: self._changed(),
            on_click=lambda _: (self._activate(graph=False), self._edit_value()),
        )
        # The selected cell's entry, shown faintly in the empty edit line: typing replaces it
        # (check 5 AG11), EXE keeps it, and Backspace or a tap on the line edits it
        self.fresh = False
        self.report_box = ft.Container(visible=False, expand=True)
        self.toolbar = ft.Row(spacing=6, wrap=True)  # Computer view's buttons
        self.edit_row = ft.Row([self.prompt, self.line], spacing=4)
        self.part = ft.Column(
            [
                self.toolbar,
                ft.Stack(
                    [
                        ft.Column(
                            [self.names, self.grid, self.cal_row, self.edit_row, self.graph_box],
                            spacing=2,
                            expand=True,
                        ),
                        self.report_box,
                    ],
                    expand=True,
                ),
            ],
            spacing=4,
            expand=True,
        )
        self.editor_menus: list[ft.SubmenuButton] = []
        self.graph_menus: list[ft.SubmenuButton] = []
        for label, choices in (*model.MENUS, *stat_trace.MENUS):
            menu = ft.SubmenuButton(content=label, controls=host.menu_choices(choices, self.menu))
            if label == "SetGraph":
                self.setgraph_menu = menu
            menu.on_open = lambda _: host.menu_shown(1)
            menu.on_close = lambda _: host.menu_shown(-1)
            host.device_menus[menu] = label  # styled for the screen with the others
            own = label in dict(stat_trace.MENUS)
            (self.graph_menus if own else self.editor_menus).append(menu)
        self._load_line()

    @property
    def menus(self) -> list[ft.SubmenuButton]:
        """The menu bar's: the Stat Editor's, or on the device's screen the stat graph's while it
        is the active window (check 6 AW5); a lesson's steps use the editor's. Computer view has
        room for both."""
        edit, calc, setgraph, more = self.editor_menus
        if not isinstance(self.plot, graphs.Plot):
            return self.editor_menus
        if not self.host.device:
            return [edit, calc, setgraph, *self.graph_menus, more]
        if self.graph_active and self.host.gate is None:
            return [*self.graph_menus, calc, more]
        return self.editor_menus

    # ---- drawing ------------------------------------------------------------------------------

    def tools(self) -> list[Tool]:
        """The Stat Editor's toolbar, in the device's order (UG p. 128); Computer view adds
        Close graph while a graph is shown."""
        from cassim.devices.classpad.ui.app import Tool  # noqa: PLC0415 (the app imports this)

        found = [
            Tool("Draw stat graph", self.draw_graphs, ft.Icons.SCATTER_PLOT),
            Tool("Graph Editor", lambda: self.host.show_app("graph"), ft.Icons.LIST_ALT),
            Tool("Main", lambda: self.host.show_app("main"), text="√α"),
            Tool("Set StatGraphs", self.open_setting, ft.Icons.TUNE),
        ]
        if self.plot is not None and not self.host.device:
            found.append(Tool("Close graph", self.close_graph, ft.Icons.CLOSE))
        return found

    def draw(self) -> None:
        """The grid, the Cal row and the edit line, for the columns shown."""
        host, editor = self.host, self.editor
        theme = host.theme
        px = host.plan.px if host.device else (lambda size: size)
        width, height, size = px(74), px(22), px(13)
        self.line.keyboard_type = host.keyboard_type()  # none on a touch screen
        shown = range(editor.first, min(editor.first + SHOWN, len(editor.names)))
        longest = max((len(editor.column_items(editor.names[c])) for c in shown), default=0)

        look = (theme, width, height, size)
        kept, places = self.kept_cells, set()

        def cell(text: str, column: int, row: int, *, head: bool = False) -> ft.Control:
            chosen = column == editor.column and row == editor.row
            places.add((column, row))
            return kept.get(
                (column, row),
                (text, chosen, look),
                lambda: draw_cell(text, column, row, chosen=chosen, head=head),
            )

        def draw_cell(text: str, column: int, row: int, *, chosen: bool, head: bool) -> ft.Control:
            return ft.Container(
                ft.Text(
                    text,
                    size=size,
                    no_wrap=True,
                    color=theme.ctrl_on_text if chosen else theme.screen_text,
                    weight=ft.FontWeight.W_600 if head else None,
                ),
                width=width,
                height=height,
                alignment=ft.Alignment.CENTER if head else ft.Alignment.CENTER_RIGHT,
                padding=ft.Padding.symmetric(horizontal=3),
                bgcolor=theme.ctrl_on if chosen else (theme.sheet_header if head else None),
                border=ft.Border.all(0.5, theme.chip_edge),
                on_click=lambda _: self.tap(column, row),
            )

        def number(text: str) -> ft.Control:
            places.add(("number", text))
            return kept.get(("number", text), look, lambda: draw_number(text))

        def draw_number(text: str) -> ft.Control:
            return ft.Container(
                ft.Text(text, size=px(11), color=theme.screen_text),
                width=px(NUMBER_WIDTH),
                height=height,
                alignment=ft.Alignment.CENTER_RIGHT,
                padding=ft.Padding.only(right=3),
            )

        self.names.controls = [
            number(""),
            *(cell(editor.names[c], c, NAME, head=True) for c in shown),
        ]
        rows: list[ft.Control] = []
        across = tuple(shown)
        for row in range(max(ROWS, longest + 1)):
            items = [cell(_short(_item(editor, editor.names[c], row)), c, row) for c in shown]
            line = self.kept_rows.get(row, across, lambda: ft.Row(spacing=0))
            line.controls = [number(str(row + 1)), *items]
            rows.append(line)
        self.grid.controls = rows
        self._follow_cell(height)
        self.cal_row.controls = [
            number(""),
            *(cell(_cal_text(editor, editor.names[c]), c, CAL) for c in shown),
        ]
        kept.keep_only(places)
        self.kept_rows.keep_only(set(range(len(rows))))
        self.prompt.value = editor.prompt()
        self.prompt.size = size
        self.prompt.color = theme.screen_text if host.device else theme.panel_text
        self.line.text_size = size
        ink = theme.screen_text if host.device else theme.panel_text
        self.line.hint_style = ft.TextStyle(size=size, color=ft.Colors.with_opacity(0.6, ink))
        self.toolbar.visible = not host.device
        if not host.device:
            self.toolbar.controls = tool_buttons(self.tools(), self.kept_tools)
        self._draw_report()
        self._draw_graph()
        self._draw_setgraph_menu()

    def _follow_cell(self, height: float) -> None:
        """Scroll to the selected cell when it is another one than before: after EXE down a long
        list the next row was out of sight (Pixel 6, 2026-12-31)."""
        at = (self.editor.column, self.editor.row, height)
        if at == self._followed:
            return  # the user may have scrolled away to read
        self._followed = at
        if at[1] < 0:
            self.follow.wanted = None  # the names, always in view
        else:
            self.host.page.run_task(self.follow.show, at[1] * height, (at[1] + 1) * height)

    def _draw_setgraph_menu(self) -> None:
        """SetGraph's StatGraph items, each ticked while its Draw is On (How Do I p. 146);
        built again only when a tick changes."""
        ticks = (*(graph.draw for graph in self.graphs), self.previous_reg)
        if ticks == self._ticks:
            return
        self._ticks = ticks
        choices = tuple(
            Choice(f"{'☑' if ticks[n - 1] else '☐'} {choice.label}", choice.action, choice.rule)
            if (n := _toggled(choice.action) or (len(ticks) if choice.action == PREVIOUS else 0))
            else choice
            for choice in model.SETGRAPH_MENU
        )
        self.setgraph_menu.controls = self.host.menu_choices(choices, self.menu)
        self.host.menus_changed = True

    def _draw_graph(self) -> None:
        """The stat graph under the editor, in its own window, when one is drawn."""
        host, plot, box = self.host, self.plot, self.graph_box
        box.visible = plot is not None
        if plot is None:
            self.graph_stack.controls = []
            return
        width, height = host.graph_size()
        size = host.plan.px(12) if host.device else 13
        scene = plot.scene(width, height, label_size=size, look=host.graph_format)
        if self.trace is not None:
            scene = self.trace.drawn(scene, size)
        colours = host.graph_colours()
        self.graph_drawing.draw(scene, width, height, colours)
        box.height = height
        box.bgcolor = host.theme.screen
        box.border = ft.Border.all(1, host.theme.chip_edge)
        box.border_radius = 0 if host.device else 6

    def _draw_report(self) -> None:
        """Stat Calculation on the device's screen: the command, a model's formula, the rows,
        and OK (UG p. 134)."""
        report = self.report
        box = self.report_box
        box.visible = report is not None and self.host.device
        if report is None or not self.host.device:
            return
        buttons: list[tuple[str, Callable[[], object]]] = [("OK", self.close_report)]
        if self.region is not None:
            buttons.insert(0, ("Draw", self.draw_region))
        if self.wizard_back is not None:
            buttons.insert(0, (BACK, self._back_from_results))
        box.content = report_card(self.host, report, buttons, self.change_form)

    # ---- the cursor and the edit line ------------------------------------------------------------

    def tap(self, column: int, row: int) -> None:
        self.graph_active, self.trace = False, None
        if row >= 0 and not self.editor.names[column]:
            row = NAME  # a closed column has no cells: its name box (check 6 AP12)
        self.editor.select(column, row)
        self._load_line()
        self.host.refresh()
        self.host.page.run_task(self._focus)

    def move(self, *, down: int = 0, across: int = 0) -> None:
        self.editor.move(down=down, across=across)
        self._load_line()
        self.host.refresh()

    def _load_line(self) -> None:
        """The selected cell's entry, as a hint in the empty line: what is typed replaces it."""
        text = self.editor.current_text()
        self.line.value = ""
        self.line.hint_text = text or None
        self.fresh = bool(text)

    def _edit_value(self) -> str:
        """The entry shown as a hint put in the line to be edited; the line's text."""
        if self.fresh:
            self.line.value = self.line.hint_text or ""
            self._edited()
        return self.line.value or ""

    def _edited(self) -> None:
        """The line typed in: the hint has gone for good."""
        if self.fresh or self.line.hint_text:
            self.fresh = False
            self.line.hint_text = None
            _update(self.line)

    async def _focus(self) -> None:
        with contextlib.suppress(RuntimeError, AssertionError):  # not on the page (a test)
            await self.line.focus()

    def press(self, key: kb.Key) -> bool:
        """A device key in the Stat Editor; False for one it leaves to the app (the icon
        panel's, the keyboard's own)."""
        if self.report is not None:
            if key.action in (kb.EXE, kb.ESC, kb.CLEAR):
                self.close_report()
            return True
        if key.action == kb.ESC and self.plot is not None and self.trace is None:
            if not self.host.device:  # on the screen Esc leaves the graph: its ✕ closes it
                self.close_graph()  # (check 5 AH9)
            return True
        if self._trace_key(key.action):
            return True
        steps = {kb.UP: (-1, 0), kb.DOWN: (1, 0), kb.LEFT: (0, -1), kb.RIGHT: (0, 1)}
        action = key.action
        if action in steps:
            down, across = steps[action]
            self.move(down=down, across=across)
        elif action == kb.EXE:
            self.exe()
        elif action == kb.BACKSPACE:
            text = self._edit_value()
            self.line.value = text[:-1]
            self.host.refresh()
        elif action == kb.CLEAR:
            self.line.value = ""
            self._edited()
            self.host.refresh()
        elif action and action not in (kb.COPY, kb.PASTE, kb.CAPS):
            return False
        elif not action:
            text = "" if self.fresh else self.line.value or ""  # typing replaces the entry
            self._edited()
            typed, _ = kb.typed(text, len(text), len(text), key, ans=False)
            self.line.value = typed
            self.host.refresh()
        else:
            return False
        return True

    def computer_key(self, name: str) -> bool:
        """A computer's arrows and Esc (its typing goes into the edit line, a text field)."""
        if self.report is not None:
            if name in ("Escape", "Enter"):
                self.close_report()
                return True
            return False
        if name in _KEYS and self._trace_key(_KEYS[name]):
            return True
        if name == "Escape" and self.plot is not None:
            if not self.host.device:  # on the screen Esc leaves the graph (check 5 AH9)
                self.close_graph()
            return True
        steps = {"Arrow Up": (-1, 0), "Arrow Down": (1, 0)}
        if name in steps:
            self.move(down=steps[name][0])
            return True
        return False

    # ---- the graph's Zoom and Analysis (`stat_trace`) --------------------------------------------

    def _activate(self, *, graph: bool) -> None:
        """A tap on the graph or the editor makes it the active window."""
        if self.graph_active != graph:
            self.graph_active = graph
            self.trace = None
            self.host.refresh()

    def start_trace(self) -> None:
        plot = self.plot
        if isinstance(plot, graphs.Plot) and plot.window is not None:
            self.trace = stat_trace.Trace(plot)
            self.graph_active = True
            self.host.refresh()

    def _trace_key(self, action: str) -> bool:
        """An arrow or Esc while tracing; any other key ends Trace and does its own work."""
        if self.trace is None or not action:
            self.trace = None
            return False
        if action in (kb.LEFT, kb.RIGHT):
            self.trace.along(1 if action == kb.RIGHT else -1)
        elif action in (kb.UP, kb.DOWN):
            self.trace.across(1 if action == kb.DOWN else -1)
        else:
            self.trace = None
            self.host.refresh()
            return action == kb.ESC
        self._draw_graph()
        _update(self.graph_box)
        return True

    def zoom(self, action: str) -> None:
        """A Zoom item on the stat graph. Original is the window that fits the data (a guess:
        View Window's is Graph & Table's own)."""
        plot = self.plot
        if action == "factor":
            self.host.open_zoom_factor()
            return
        if not isinstance(plot, graphs.Plot) or plot.window is None or plot.scales is None:
            return
        before = (plot.window, plot.scales)
        if action == "original":
            plot.fit()
        elif action == "previous":
            plot.window, plot.scales = self.previous_view or before
        else:
            angle = str(self.host.main_calculator.settings.angle)
            try:
                new = stat_trace.zoomed(action, plot.window, self.host.zoom_factors, angle)
            except ValueError:  # too far in or out to be a window
                return
            if new is None:
                return
            plot.window, plot.scales = new[0], new[1] or plot.scales
        self.previous_view = before
        self.host.refresh()

    # ---- EXE: a cell, a list's name, or the Cal row --------------------------------------------

    def exe(self) -> None:
        if self.report is not None:
            self.close_report()
            return
        if self.host.main_calculator.busy:
            return
        text = (self.line.value or "").strip()
        if not text and self.fresh:  # the entry left as it was
            text = (self.line.hint_text or "").strip()
        self.host.page.run_task(self._exe, text)

    async def _exe(self, text: str) -> None:
        editor = self.editor
        if editor.row == NAME:
            await self.open_list(text)
        elif editor.row == CAL:
            if editor.name:
                await self._cal(text)
        elif text and editor.name:  # a closed column has no list to type into
            items = list(editor.column_items(editor.name))
            if editor.row >= len(items):
                items.append(text)
            else:
                items[editor.row] = text
            if await self._store(editor.name, items):
                editor.row += 1
        else:
            editor.move(down=1)
        self._load_line()
        self.host.refresh()

    async def _store(self, name: str, items: list[str]) -> bool:
        """`items` stored as list `name`, the column showing what the engine made of them;
        False (an error shown) if it could not."""
        result = await self.host.main_calculator.evaluate(
            f"{model.list_text(items)}⇒{name}", keep_ans=True
        )
        kept = None if result.error else self.editor.keep(name, result.text, result.full)
        if kept is None:
            self.host.shell.notice(gsolve.ERROR_TITLE, result.error or "Invalid data type")
            return False
        return True

    async def open_list(self, name: str) -> None:
        """A name typed in a name cell: that list in the column, its items if it has any."""
        problem = self.editor.rename(name)
        if problem is not None:
            self.host.shell.notice(gsolve.ERROR_TITLE, problem)
            return
        await self._read(name)

    async def _read(self, name: str) -> None:
        result = await self.host.main_calculator.evaluate(name, keep_ans=True)
        if result.error or self.editor.keep(name, result.text, result.full) is None:
            self.editor.items[name] = self.editor.shown[name] = []

    async def _cal(self, formula: str) -> None:
        """`Cal=`: the column becomes the formula's list, its old items lost (p. 129)."""
        editor = self.editor
        if not formula:
            editor.formulas.pop(editor.name, None)
            return
        result = await self.host.main_calculator.evaluate(formula, keep_ans=True)
        items = None if result.error else model.items_of(result.full or result.text)
        if items is None:
            self.host.shell.notice(gsolve.ERROR_TITLE, result.error or "Invalid data type")
            return
        if await self._store(editor.name, items):
            editor.formulas[editor.name] = formula

    async def reload(self) -> None:
        """Every column read again from the engine (the app shown, a document opened)."""
        for name in dict.fromkeys(self.editor.names):
            if name:
                await self._read(name)
        self._load_line()
        self.host.refresh()

    # ---- the menus ------------------------------------------------------------------------------

    def own_lists(self) -> None:
        """Back to the Stat Editor's lists from the columns a Spreadsheet wizard used."""
        if self.borrowed is not None:
            self.borrowed = self.wizard_typed = None

    def menu(self, action: str) -> None:
        """An Edit, Calc or SetGraph item, or one of the graph's Zoom and Analysis."""
        self.own_lists()
        if action.startswith("zoom:"):
            self.zoom(action.removeprefix("zoom:"))
            return
        if action == "trace":
            self.start_trace()
            return
        if action.startswith("calc:"):
            self.open_calc(action.removeprefix("calc:"))
        elif action.startswith("dist:"):
            self.open_distribution(action.removeprefix("dist:"))
        elif action.startswith("infer:"):
            self.open_inference(action.removeprefix("infer:"))
        elif action == "graph_setting":
            self.open_setting()
        elif number := _toggled(action):
            graph = self.graphs[number - 1]
            graph.draw = not graph.draw
            self.host.refresh()
        elif action == PREVIOUS:
            self.previous_reg = not self.previous_reg
            self.host.refresh()
        elif action == "disp_stat":
            if self.editor.last is not None:
                self.show_report(self.editor.last)
        elif not self.host.main_calculator.busy:
            self.host.page.run_task(self._edit, action)

    async def _edit(self, action: str) -> None:
        editor = self.editor
        if action == "jump_top":
            editor.row = 0
        elif action == "jump_bottom":
            editor.row = len(editor.column_items(editor.name))
        elif action == "close_list":
            self._close_list()
        elif action == "clear_all":
            await self.host.main_calculator.evaluate(
                f"DelVar {','.join(model.LISTS)}", keep_ans=True
            )
            self.editor = model.StatEditor(last=editor.last)
        else:
            await self._change_column(action)
        self._load_line()
        self.host.refresh()

    async def _change_column(self, action: str) -> None:
        """Sort, Delete and Insert Cell: the selected column changed and stored."""
        editor = self.editor
        name = editor.name
        if not name:  # a closed column
            return
        items = list(editor.column_items(name))
        if action in ("sort_up", "sort_down"):
            ordered = model.sorted_items(items, descending=action == "sort_down")
            if ordered is None:
                self.host.shell.notice(gsolve.ERROR_TITLE, "Invalid data type")
            else:
                await self._store(name, ordered)
        elif action == "delete_cell":
            changed = editor.delete_cell()
            if changed is not None:
                await self._store(name, changed)
        elif action == "insert_cell":
            changed = editor.insert_cell()
            if changed is not None:
                await self._store(name, changed)
        elif action == "delete_column":  # the column empties; its name stays (AG4)
            await self._store(name, [])
        elif action == "delete_list":
            await self.host.main_calculator.evaluate(f"DelVar {name}", keep_ans=True)
            editor.items[name] = []

    def _close_list(self) -> None:
        """Edit ▸ Close List: the column is left empty with an empty name cell; the list is
        kept, and typing its name in a name cell shows it again (p. 129; check 5 AG4)."""
        editor = self.editor
        editor.names[editor.column] = ""
        editor.row = NAME

    # ---- Calc -----------------------------------------------------------------------------------

    def open_calc(self, command: str) -> object:
        """Set Calculation for `command` (p. 134): OK works it out and shows the results."""
        fields = model.calc_fields(self.editor, command)

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            if command == "Linear Reg":
                values = {**values, "form": self.linear_form}
            try:
                report = model.calculate(self.editor, command, values)
            except ValueError as error:
                return str(error)
            return lambda: self._calculated(report, values)

        if self.host.device:
            form = self.host.open_screen(
                model.SET_TITLE,
                fields,
                check,
                elsewhere=lambda _: self.open_calc(command),
                hint=command,
            )
            return form
        return self._computer_dialog(f"{model.SET_TITLE}: {command}", fields, check)

    def _computer_dialog(
        self,
        title: str,
        fields: tuple[Field, ...],
        check: Callable[[dict[str, str]], str | Callable[[], object]],
        on_change: Callable[[dict[str, str]], dict[str, str]] | None = None,
    ) -> ft.AlertDialog:
        return computer_dialog(self.host, title, fields, check, on_change=on_change)

    def _calculated(self, report: model.Report, values: dict[str, str]) -> None:
        line = values.get("copy", "Off")
        if report.equation and line != "Off":
            self.host.copy_formula(line, report.equation)
        if report.curve is not None:
            self.regression = True
            self.previous_reg, self.previous_curve = True, report.curve
            self.previous_equation = model.fitted(report)
        self.calc_values = values
        left = model.residuals(self.editor, report, values)
        if left is not None:
            self.host.page.run_task(self._keep_residuals, *left)
        self.show_report(report)

    async def _keep_residuals(self, name: str, items: list[str]) -> None:
        """Copy Residual: the list stored, and shown if a column has it."""
        self.editor.formulas.pop(name, None)  # its Cal▶ formula made the old items
        if await self._store(name, items):
            self.host.refresh()

    def change_form(self, form: str) -> model.Report | None:
        """Linear Reg's form chosen on its results: worked out again in that form, which is
        remembered for the next time (check 5 AG3). The new results, or None."""
        report = self.report
        if report is None or report.command != "Linear Reg" or form not in model.LINEAR_FORMS:
            return None
        self.linear_form = form
        values = {**self.calc_values, "form": form}
        try:
            report = model.calculate(self.editor, "Linear Reg", values)
        except ValueError:
            return None
        self.calc_values = values
        if report.curve is not None and self.previous_curve is not None:
            self.previous_curve = report.curve
            self.previous_equation = model.fitted(report)
        self.report = report
        if self.host.device:
            self.host.refresh()
        return report

    def show_report(self, report: model.Report) -> None:
        """Stat Calculation: on the device's screen, or Computer view's dialog."""
        self.report = report
        if self.host.device:
            self.host.refresh()
            return
        buttons: list[tuple[str, Callable[[], object]]] = [("OK", self.close_report)]
        if self.region is not None:
            buttons.insert(0, ("Draw graph", self.draw_region))
        report_dialog(self.host, report, buttons, self._forget_report, self.change_form)

    def close_window(self) -> bool:
        """Back (SDD-15 section 8.5): the window on the screen closes, as on the device: Stat
        Calculation's results (as Esc or OK), else the stat graph under the editor (as its ✕,
        or Esc in Computer view). In Computer view the results are a dialog, the shell's to
        close. False when neither is open."""
        if self.report is not None and self.host.device:
            self.close_report()
            return True
        if self.plot is not None:
            self.close_graph()
            return True
        return False

    def close_report(self) -> None:
        if self.report is not None and not self.host.device:
            self.host.page.pop_dialog()
        self._forget_report()
        self.host.refresh()

    def _forget_report(self) -> None:
        """The report closes; a regression's OK draws the StatGraphs set to Draw, with its
        curve (p. 138): the StatGraphs' lists, not the calculation's (check 5 AH7)."""
        self.report = None
        self.region = None
        self.wizard_back = None
        if self.regression:
            self.regression = False
            self.draw_graphs()

    # ---- Distribution and Inv. Distribution ------------------------------------------------------

    def open_wizard(self, kind: str, command: str = "", data: str = infer.LIST) -> ScreenForm:
        """The wizard's first page on the screen: Type, whose choice swaps the command list in
        place, the command, and List or Variable for a command that takes a list; Next >>
        (pp. 139-140; check 5 AI1, AJ1)."""
        fields = self._first_page(infer.wizard_fields(kind, command, data))

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            chosen, name = values.get(infer.TYPE, kind), values.get(infer.COMMAND, "")
            if name not in (dist.COMMANDS if chosen in _DISTRIBUTIONS else infer.COMMANDS):
                return "Choose a command"
            return lambda: self._wizard_boxes(chosen, name, infer.data_of(name, values))

        def other(button: str, form: ScreenForm) -> None:
            if button == NEXT:
                form.on_press(OK)

        def elsewhere(_: dict[str, str]) -> object:
            chosen = before[0].get(infer.TYPE, kind)
            if chosen in _DISTRIBUTIONS:
                return self.open_distribution(chosen)
            return self.open_inference(chosen)

        form = self.host.open_screen(
            kind, fields, check, elsewhere=elsewhere, buttons=(NEXT,), other=other
        )
        before = [dict(form.values)]
        told = form.on_change  # a lesson open: it sees each change (`ClassPadApp`)

        def on_change(values: dict[str, str]) -> None:
            now = infer.wizard_changed(before[0], values)
            old = (before[0].get(infer.TYPE), before[0].get(infer.COMMAND))
            if (now[infer.TYPE], now[infer.COMMAND]) != old:
                shown = self._first_page(infer.wizard_fields(now[infer.TYPE], now[infer.COMMAND]))
                form.fields, form.title = shown, now[infer.TYPE]
                form.values.clear()
                form.values.update({box.name: box.default for box in shown})
            before[0] = dict(form.values)
            if told is not None:
                told(dict(form.values))

        form.on_change = on_change
        return form

    def _first_page(self, fields: tuple[Field, ...]) -> tuple[Field, ...]:
        """The first page's boxes; with borrowed columns no List or Variable (check 6 AX6)."""
        if self.borrowed is None:
            return fields
        return tuple(box for box in fields if box.name != infer.DATA)

    def _inference_boxes(self, name: str, data: str) -> tuple[Field, ...]:
        """A Test or Interval command's boxes, for the lists shown or the borrowed columns."""
        if self.borrowed is None:
            return infer.fields(name, data, [n for n, _ in model.list_choices(self.editor)])
        boxes = infer.fields(name, data, list(self.borrowed.columns))
        matrix = self.borrowed.matrix
        return tuple(replace(b, default=matrix) if b.name == "matrix" else b for b in boxes)

    def _wizard_boxes(
        self, kind: str, name: str, data: str, values: dict[str, str] | None = None
    ) -> ScreenForm:
        """The wizard's second page: the command's boxes, with what was typed for it last
        (<< Back then Next >> keeps it), << Back and Next >> (check 5 AI1, AI2)."""
        key = (kind, name, data)
        if values is None and self.wizard_typed is not None and self.wizard_typed[0] == key:
            values = self.wizard_typed[1]
        if kind in _DISTRIBUTIONS:
            boxes = dist.fields(name, values)
        else:
            kept = values or {}
            boxes = tuple(
                replace(box, default=kept.get(box.name, box.default))
                for box in self._inference_boxes(name, data)
            )

        def check(typed: dict[str, str]) -> str | Callable[[], object]:
            self.wizard_typed = (key, dict(typed))
            try:
                if kind in _DISTRIBUTIONS:
                    result = dist.calculate(name, typed)
                else:
                    result = self._inferred(name, data, typed)
            except ValueError as error:
                return str(error)
            return lambda: self._wizard_result(result, key, dict(typed))

        def other(button: str, form: ScreenForm) -> None:
            if button == NEXT:
                form.on_press(OK)
            elif button == BACK:
                self.wizard_typed = (key, dict(form.values))
                self.open_wizard(kind, name, data)

        def elsewhere(typed: dict[str, str]) -> object:
            if kind in _DISTRIBUTIONS:
                return self.open_distribution_boxes(kind, name, typed)
            return self.open_inference_boxes(kind, name, data)

        return self.host.open_screen(
            kind,
            boxes,
            check,
            elsewhere=elsewhere,
            hint=name,
            buttons=(BACK, NEXT),
            other=other,
        )

    def _wizard_result(
        self, result: dist.Result, key: tuple[str, str, str], typed: dict[str, str]
    ) -> None:
        """The wizard's results, whose << Back goes to the boxes as they were typed."""
        self._distributed(result)
        kind, name, data = key
        self.wizard_back = lambda: self._wizard_boxes(kind, name, data, typed)
        self.host.refresh()

    def _back_from_results(self) -> None:
        back = self.wizard_back
        self.close_report()
        if back is not None:
            back()

    def open_distribution(self, kind: str) -> object:
        """The wizard's first page: the command (pp. 139-140); on the screen, the whole
        wizard (`open_wizard`)."""
        if self.host.device:
            return self.open_wizard(kind)
        first = (dist.command_field(kind),)

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            name = values.get(dist.COMMAND, "")
            if name not in dist.COMMANDS:
                return "Choose a command"
            return lambda: self.open_distribution_boxes(kind, name)

        return self._computer_dialog(kind, first, check)

    def open_distribution_boxes(
        self, kind: str, name: str, values: dict[str, str] | None = None
    ) -> object:
        """The command's boxes; OK works it out and shows the results, then the boxes' values
        (p. 140)."""
        boxes = dist.fields(name, values)

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            try:
                result = dist.calculate(name, values)
            except ValueError as error:
                return str(error)
            return lambda: self._distributed(result)

        if self.host.device:
            return self.host.open_screen(
                kind,
                boxes,
                check,
                elsewhere=lambda typed: self.open_distribution_boxes(kind, name, typed),
                hint=name,
            )
        return self._computer_dialog(f"{kind}: {name}", boxes, check)

    # ---- Test and Interval -----------------------------------------------------------------------

    def open_inference(self, kind: str) -> object:
        """Test's or Interval's first page: the command, and List or Variable, hidden for a
        command that takes no list and set to List again when the command changes (p. 140;
        check 5 AJ1); on the screen, the whole wizard (`open_wizard`)."""
        if self.host.device:
            return self.open_wizard(kind)
        first = (*infer.first_fields(kind), *((anova.SIZE_BOX,) if kind == infer.TEST else ()))
        chosen = [first[0].default]

        def on_change(values: dict[str, str]) -> dict[str, str]:
            name = values.get(infer.COMMAND, "")
            if name != chosen[0]:
                chosen[0] = name
                return {**values, infer.DATA: infer.LIST}
            return values

        def hidden(values: dict[str, str]) -> set[str]:
            name = values.get(infer.COMMAND, "")
            shown = infer.takes_list(name) and self.borrowed is None
            found = set() if shown else {infer.DATA}
            return found if name == anova.TWO_WAY else {*found, anova.SIZE}

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            name = values.get(infer.COMMAND, "")
            if name not in infer.COMMANDS:
                return "Choose a command"
            return lambda: self.open_inference_boxes(kind, name, infer.data_of(name, values))

        return computer_dialog(self.host, kind, first, check, on_change=on_change, hidden=hidden)

    def open_inference_boxes(self, kind: str, name: str, data: str) -> object:
        """The command's boxes; OK works it out and shows the results (pp. 140-144)."""
        boxes = self._inference_boxes(name, data)

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            try:
                result = self._inferred(name, data, values)
            except ValueError as error:
                return str(error)
            return lambda: self._distributed(result)

        if self.host.device:
            return self.host.open_screen(
                kind,
                boxes,
                check,
                elsewhere=lambda _: self.open_inference_boxes(kind, name, data),
                hint=name,
            )
        return self._computer_dialog(f"{kind}: {name}", boxes, check)

    def _inferred(self, name: str, data: str, values: dict[str, str]) -> dist.Result:
        """The command worked out; χ² Test's Matrix may be the name of a stored one."""
        typed = values.get("matrix", "").strip()
        if typed.isidentifier():
            stored = {row.name: row.text for row in self.host.main_calculator.session.variables()}
            values = {**values, "matrix": stored.get(typed, typed)}
        return infer.calculate(name, data, values, self._columns())

    def _distributed(self, result: dist.Result) -> None:
        if self.borrowed is not None:
            self.borrowed.take(result)
            return
        self.editor.last = result.report  # DispStat shows it again
        self.region = result.region or result.boxes  # the results' Draw button
        self.show_report(result.report)

    def draw_region(self) -> None:
        """A result's Draw: the distribution with the region shaded, or One-Way ANOVA's box
        plots, under the editor."""
        region = self.region
        if region is None:
            return
        self.close_report()
        self.plot = region if isinstance(region, graphs.Plot) else dist.Graph(region)
        self.trace, self.graph_active = None, True
        self.host.refresh()

    # ---- the stat graphs ------------------------------------------------------------------------

    def _columns(self) -> graphs.Columns:
        """Every list the editor holds whose items are all numbers, or the borrowed columns."""
        if self.borrowed is not None:
            return self.borrowed.columns
        found: graphs.Columns = {}
        for name, items in self.editor.items.items():
            values = model.numbers(items)
            if values is not None:
                found[name] = values
        return found

    def draw_graphs(self) -> object:
        """The draw button: the StatGraphs set to Draw, after Set Interval for a Histogram or
        Broken graph (p. 132), and the last regression's curve while Previous Reg is ticked;
        that alone is drawn with no error when every StatGraph is off (check 5 AH5, AH6)."""
        curve = self.previous_curve if self.previous_reg else None
        try:
            drawn = graphs.gather(self.graphs, self._columns())
        except ValueError as error:
            if curve is not None and str(error) == graphs.NO_GRAPHS:
                self._show_plot(graphs.Plot([], curve=curve, equation=self.previous_equation))
                return None
            self.host.shell.notice(gsolve.ERROR_TITLE, str(error))
            return None
        binned = [item for item in drawn if item.graph.kind in graphs.BINNED]
        if not binned:
            self._show_plot(graphs.Plot(drawn, curve=curve, equation=self.previous_equation))
            return None
        interval = graphs.default_interval(binned[0].xs)
        fields = graphs.interval_fields(interval)

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            start, step = model.number(values["start"]), model.number(values["step"])
            if start is None or step is None or not step > 0:
                return "Invalid data"
            chosen = graphs.Interval(float(start), float(step))
            intervals = {item.number: chosen for item in binned}
            plot = graphs.Plot(drawn, intervals, curve=curve, equation=self.previous_equation)
            return lambda: self._show_plot(plot)

        if self.host.device:
            return self.host.open_screen(
                graphs.INTERVAL_TITLE, fields, check, elsewhere=lambda _: self.draw_graphs()
            )
        return self._computer_dialog(graphs.INTERVAL_TITLE, fields, check)

    def _show_plot(self, plot: graphs.Plot) -> None:
        """A curve on its own has no data to fit, so the window stays as it was (check 6
        AP19)."""
        self._keep_view()
        if not plot.drawn and self.last_view is not None:
            plot.window, plot.scales = self.last_view
        self.plot, self.trace, self.graph_active = plot, None, True
        self.previous_view = None
        self.host.refresh()

    def _keep_view(self) -> None:
        plot = self.plot
        if isinstance(plot, graphs.Plot) and plot.window is not None and plot.scales is not None:
            self.last_view = (plot.window, plot.scales)

    def close_graph(self) -> None:
        self._keep_view()
        self.plot = self.trace = None
        self.graph_active = False
        self.host.refresh()

    def open_setting(self, number: int = 1) -> object:
        """Set StatGraphs: a tab for each StatGraph, here a StatGraph box whose choice shows
        that one's settings; what is changed on each is kept until OK (pp. 130-131)."""
        lists = [n for n, _ in model.list_choices(self.editor)]
        edited = {n: graphs.setting_values(g, n, lists) for n, g in enumerate(self.graphs, 1)}
        shown = [number]

        def switch(values: dict[str, str]) -> dict[str, str]:
            """A box changed: on a new tab, the old one's values are kept and the new one's
            come back."""
            chosen = int(values.get("graph", shown[0]))
            edited[shown[0]] = {**values, "graph": str(shown[0])}
            if chosen != shown[0]:
                shown[0] = chosen
                return {**edited[chosen], "graph": str(chosen)}
            return values

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            switch(values)
            return lambda: self._set_graphs(edited)

        fields = graphs.setting_fields(self.graphs[number - 1], number, lists)
        if self.host.device:
            form = self.host.open_screen(
                graphs.SET_TITLE, fields, check, elsewhere=lambda _: self.open_setting(shown[0])
            )

            told = form.on_change  # a lesson open: it sees each change (`ClassPadApp`)

            def on_change(values: dict[str, str]) -> None:
                form.values.update(switch(values))
                if told is not None:
                    told(dict(form.values))

            form.on_change = on_change
            return form
        return self._computer_dialog(graphs.SET_TITLE, fields, check, on_change=switch)

    def _set_graphs(self, edited: dict[int, dict[str, str]]) -> None:
        self.graphs = [
            graphs.apply_setting(graph, edited[number])
            for number, graph in enumerate(self.graphs, 1)
        ]
        self.host.refresh()

    # ---- a lesson open (`ui.tutorials`) --------------------------------------------------------

    def menu_model(self) -> MenuBar:
        return (*model.MENUS, *stat_trace.MENUS)

    def lesson_entry(self) -> str:
        """What the edit line holds, as a typing step reads it ("" while it shows a hint)."""
        return "" if self.fresh else self.line.value or ""

    def lesson_type(self, text: str) -> None:
        """The edit line made to read `text` (Show me)."""
        self._edited()
        self.line.value = text
        self.host.refresh()

    def fill(self, name: str, text: str) -> None:
        del name, text  # the Stat Editor has no named boxes

    def lesson_taps(self) -> dict[str, Callable[[], object]]:
        return {}

    def _changed(self) -> None:
        """A computer's typing in the edit line."""
        self._edited()
        self.host.lesson_moved()

    # ---- the document ---------------------------------------------------------------------------

    def dump(self) -> dict[str, object]:
        """What the document keeps: the columns' names, each list's items, the Cal formulas.
        The items are the engine's: they are read again on the way into Statistics and after
        each Main entry (`ClassPadApp._execute`), so a list Main changed is kept as it is."""
        editor = self.editor
        lists = {name: items for name, items in editor.items.items() if items}
        kept: dict[str, object] = {}
        if editor.names != list(model.LISTS):
            kept["columns"] = list(editor.names)
        if lists:
            kept["lists"] = lists
        if editor.formulas:
            kept["formulas"] = dict(editor.formulas)
        settings = [graph.to_dict() for graph in self.graphs]
        if settings != [graph.to_dict() for graph in graphs.default_graphs()]:
            kept["graphs"] = settings
        return kept

    async def load(self, kept: dict[str, object]) -> None:
        """A document's lists stored on the engine again, and its columns shown."""
        self.editor = editor = model.StatEditor()
        self.plot = None
        self.graphs = graphs.default_graphs()
        settings = kept.get("graphs")
        if isinstance(settings, list) and len(settings) == graphs.GRAPHS:
            self.graphs = [
                graphs.StatGraph.from_dict(item) if isinstance(item, dict) else graphs.StatGraph()
                for item in settings
            ]
        columns = kept.get("columns")
        if isinstance(columns, list) and all(isinstance(n, str) for n in columns) and columns:
            editor.names = list(columns)
        formulas = kept.get("formulas")
        if isinstance(formulas, dict):
            editor.formulas = {k: v for k, v in formulas.items() if isinstance(v, str)}
        await self.store_lists(kept)
        await self.reload()

    async def store_lists(self, kept: dict[str, object]) -> None:
        """A document's lists stored on the engine. Opening a document does it before Main's
        entries run (they may use the lists) and again after (they may have changed them: the
        lists kept are the engine's as they were when the document was saved)."""
        lists = kept.get("lists")
        if isinstance(lists, dict):
            for name, items in lists.items():
                if isinstance(items, list) and all(isinstance(i, str) for i in items):
                    await self._store(name, items)


def computer_dialog(  # noqa: PLR0913 (the dialog, then what a change does)
    host: ClassPadApp,
    title: str,
    fields: tuple[Field, ...],
    check: Callable[[dict[str, str]], str | Callable[[], object]],
    *,
    on_change: Callable[[dict[str, str]], dict[str, str]] | None = None,
    hidden: Callable[[dict[str, str]], set[str]] | None = None,
) -> ft.AlertDialog:
    """Computer view's own dialog for `fields`: a drop-down for a choice, a checkbox for a
    toggle, a text box for the rest. `on_change` gives the boxes' new values after a box
    changes (Set StatGraphs' tab); `hidden` names the boxes not shown for those values (Test's
    List or Variable, check 5 AJ1)."""
    boxes: dict[str, ft.Dropdown | ft.Checkbox | ft.TextField] = {}

    def values() -> dict[str, str]:
        found: dict[str, str] = {}
        for name, box in boxes.items():
            if isinstance(box, ft.Checkbox):
                found[name] = "1" if box.value else "0"
            else:
                found[name] = box.value or ""
        return found

    def hide() -> None:
        gone = hidden(values()) if hidden is not None else set()
        for name, box in boxes.items():
            box.visible = name not in gone

    def changed(_: object) -> None:
        if on_change is None:
            return
        for name, value in on_change(values()).items():
            box = boxes[name]
            if isinstance(box, ft.Checkbox):
                box.value = value == "1"
            else:
                box.value = value
        hide()
        _update(dialog)

    for f in fields:
        if f.choices:
            boxes[f.name] = ft.Dropdown(
                label=f.label,
                value=f.default,
                options=[
                    ft.DropdownOption(key=k, text=t, disabled=k in f.greyed) for k, t in f.choices
                ],
                dense=True,
                on_select=changed,
            )
        elif f.toggle:
            boxes[f.name] = ft.Checkbox(label=f.label, value=f.default == "1")
        else:
            boxes[f.name] = ft.TextField(label=f.label, value=f.default, dense=True)
    problem = ft.Text("", color=host.theme.error)
    hide()

    def ok(_: object) -> None:
        done = check(values())
        if isinstance(done, str):
            problem.value = done
            _update(problem)
            return
        host.page.pop_dialog()
        done()

    dialog = ft.AlertDialog(
        modal=True,
        title=ft.Text(title),
        content=ft.Column([*boxes.values(), problem], tight=True, spacing=8),
        actions=[
            ft.TextButton("Cancel", on_click=lambda _: host.page.pop_dialog()),
            ft.TextButton("OK", on_click=ok),
        ],
    )
    host.page.show_dialog(dialog)
    return dialog


def _update(control: ft.Control) -> None:
    with contextlib.suppress(RuntimeError):  # not on a page (a test)
        control.update()


_KEYS = {
    "Arrow Left": kb.LEFT,
    "Arrow Right": kb.RIGHT,
    "Arrow Up": kb.UP,
    "Arrow Down": kb.DOWN,
    "Escape": kb.ESC,
}
PREVIOUS = "previous_reg"  # SetGraph ▸ Previous Reg


def _toggled(action: str) -> int:
    """The StatGraph a SetGraph item turns on or off (1 to 9), or 0 for another item."""
    prefix, _, number = action.partition(":")
    return int(number) if prefix == "graph_toggle" else 0


def tool_buttons(tools: list[Tool], kept: Kept[ft.Control]) -> list[ft.Control]:
    """Computer view's buttons for an application's tools, kept while they stay the same: a
    label always does the same thing."""
    return [
        kept.get(
            tool.label,
            tool.act is None,
            lambda tool=tool: ft.OutlinedButton(
                tool.label,
                on_click=lambda _: tool.act and tool.act(),
                disabled=tool.act is None,
            ),
        )
        for tool in tools
    ]


def _item(editor: model.StatEditor, name: str, row: int) -> str:
    return editor.shown_item(name, row)


def _short(text: str, room: int = 6) -> str:
    """A cell shows about six characters (How Do I p. 145)."""
    return text if len(text) <= room else text[: room - 1] + "…"


def _cal_text(editor: model.StatEditor, name: str) -> str:
    """The Cal row: `Cal▶`, or the formula in quotes cut short (How Do I p. 141)."""
    formula = editor.formulas.get(name)
    return "Cal▶" if formula is None else _short(f'"{formula}', 6)


def _forms(
    report: model.Report,
    on_form: Callable[[str], object] | None,
    size: float | None = None,
    color: str | None = None,
) -> ft.Control | None:
    """Linear Reg's form drop-down in place of its formula line (check 5 AG3); None for the
    other results."""
    if on_form is None or report.command != "Linear Reg":
        return None
    return ft.Dropdown(
        value=report.formula,
        options=[ft.DropdownOption(key=form, text=form) for form in model.LINEAR_FORMS],
        dense=True,
        text_size=size,
        color=color,
        on_select=lambda event: on_form(event.control.value or ""),
    )


def _row(label: str, value: str) -> str:
    """A result's line: `xInv =4`; a line with no value is its label alone (`prob−0.1`, the
    heading of a second answer, ClassPad check 5 AI5)."""
    return f"{label} ={value}" if value else label


def report_card(
    host: ClassPadApp,
    report: model.Report,
    buttons: list[tuple[str, Callable[[], object]]],
    on_form: Callable[[str], object] | None = None,
) -> ft.Container:
    """Stat Calculation on the device's screen: the command, a model's formula (Linear Reg's a
    drop-down), the rows and the buttons (UG p. 134)."""
    theme, px = host.theme, host.plan.px
    lines: list[ft.Control] = [ft.Text(report.command, size=px(13), color=theme.screen_text)]
    forms = _forms(report, on_form, px(13), theme.screen_text)
    if forms is not None:
        lines.append(forms)
    elif report.formula:
        lines.append(ft.Text(report.formula, size=px(13), color=theme.screen_text))
    lines += [
        ft.Text(_row(label, value), size=px(13), color=theme.screen_text)
        for label, value in report.rows
    ]
    return ft.Container(
        ft.Column(
            [
                ft.Container(
                    ft.Text(model.TITLE, size=px(13), color=theme.ctrl_on_text),
                    bgcolor=theme.ctrl_on,
                    padding=ft.Padding.symmetric(horizontal=6, vertical=2),
                ),
                ft.Column(lines, spacing=2, scroll=ft.ScrollMode.AUTO, expand=True),
                ft.Row(
                    [
                        ft.OutlinedButton(
                            label,
                            on_click=lambda _, act=act: act(),
                            style=ft.ButtonStyle(
                                color=theme.screen_text,
                                padding=ft.Padding.symmetric(horizontal=px(9)),
                            ),
                        )
                        for label, act in buttons
                    ],
                    alignment=ft.MainAxisAlignment.CENTER,
                    spacing=6,
                    run_spacing=4,
                    wrap=True,  # the Spreadsheet's results have four: none may be cut off
                ),
            ],
            spacing=4,
        ),
        bgcolor=theme.screen,
        border=ft.Border.all(1, theme.screen_text),
        padding=px(4),
        margin=ft.Margin.symmetric(horizontal=px(12), vertical=px(8)),
    )


def report_dialog(
    host: ClassPadApp,
    report: model.Report,
    buttons: list[tuple[str, Callable[[], object]]],
    on_dismiss: Callable[[], object],
    on_form: Callable[[str], model.Report | None] | None = None,
) -> None:
    """Stat Calculation as Computer view's dialog; Linear Reg's form drop-down works it out
    again in the form chosen."""
    content = ft.Column(tight=True, spacing=4, scroll=ft.ScrollMode.AUTO)

    def fill(shown: model.Report) -> None:
        lines: list[ft.Control] = [ft.Text(shown.command, weight=ft.FontWeight.W_600)]
        forms = _forms(shown, on_form and changed)
        if forms is not None:
            lines.append(forms)
        elif shown.formula:
            lines.append(ft.Text(shown.formula))
        lines += [ft.Text(_row(label, value), selectable=True) for label, value in shown.rows]
        content.controls = lines

    def changed(form: str) -> None:
        again = on_form(form) if on_form is not None else None
        if again is not None:
            fill(again)
            _update(content)

    fill(report)
    dialog = ft.AlertDialog(
        title=ft.Text(model.TITLE),
        content=content,
        actions=[ft.TextButton(label, on_click=lambda _, act=act: act()) for label, act in buttons],
        on_dismiss=lambda _: on_dismiss(),
    )
    host.page.show_dialog(dialog)
