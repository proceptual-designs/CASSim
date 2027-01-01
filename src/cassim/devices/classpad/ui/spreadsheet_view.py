"""The Spreadsheet application's screen: the edit box, the grid and its status line (UG 13-1).

Tap a cell (or move to it with the cursor keys) and type in the edit box; EXE (or the ✓ beside
the box) stores it and the sheet is worked out again, and ✗ puts the cell's entry back. While
the box holds a formula (`=` first), a tap on a cell types its name and a drag a range (p.
223). A drag elsewhere selects a range; one that starts inside a selected range copies its
cells to where the finger lifts (ClassPad check 5 AL5). The toolbar switches the selected
cells between text and calculation, and fills a range or a sequence; File ▸ Recalculate
works the sheet out again, as switching to the app does (p. 227).
"""

from __future__ import annotations

import codecs
import contextlib
from dataclasses import replace
from typing import TYPE_CHECKING

import flet as ft

from cassim.app.code_text import keep_cursor
from cassim.app.kept import Kept
from cassim.app.scene_canvas import KeptScene
from cassim.core.errors import SYNTAX as SYNTAX_CODE
from cassim.device.wizard import Field
from cassim.devices.classpad import distribution as dist
from cassim.devices.classpad import gsolve, sheet_edit
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad import sheet_graph as charts
from cassim.devices.classpad import spreadsheet as model
from cassim.devices.classpad import statistics as stats
from cassim.devices.classpad.dialect.errors import MESSAGES
from cassim.devices.classpad.menus import READY, Choice, MenuBar
from cassim.devices.classpad.statgraph import Plot
from cassim.devices.classpad.ui.statistics_view import (
    BACK,
    Borrowed,
    computer_dialog,
    report_card,
    report_dialog,
    tool_buttons,
)
from cassim.sheet.fileio import write_csv

if TYPE_CHECKING:
    from collections.abc import Callable
    from fractions import Fraction

    from cassim.devices.classpad.ui.app import ClassPadApp, Tool

SYNTAX = MESSAGES[SYNTAX_CODE]  # Invalid Syntax
_FULL = 16  # the characters the line under the grid has for a value
FILL_RANGE, FILL_SEQUENCE = "Fill Range", "Fill Sequence"
GOTO, SELECT_RANGE = "Goto Cell", "Select Range"
ROW_SERIES, COLUMN_SERIES = "Row Series", "Column Series"
_CELL_CALCULATION = ("row", "col", "count", "cellif")  # the sheet's own (`spreadsheet`)
_LIST_STATISTICS = ("min", "max", "mean", "median", "mode", "Q₁", "Q₃", "percentile",
                    "stdDev", "variance")  # fmt: skip
_LIST_CALCULATION = ("sum", "prod", "cuml", "⊿list", "percent", "polyEval", "sequence",
                     "sumSeq")  # fmt: skip


_BUILT = READY | set(_CELL_CALCULATION) | {"⊿list"}  # Main's menu calls it ΔList


def _inserts(names: tuple[str, ...]) -> tuple[Choice, ...]:
    """Items that type `name(`; one the ClassPad dialect does not have yet is greyed (SDD-15),
    as in Main's Action menu."""
    return tuple(Choice(name, f"insert:{name}(" if name in _BUILT else "") for name in names)


# The menus after ⚙, in the device's order (UG pp. 219-220); greyed: not built yet
MENUS = (
    (
        "File",
        (
            Choice("Import", "import"),
            Choice("Export", "export"),
            Choice("Recalculate", "recalculate"),
            Choice("Import CSV…", "import_csv", extra=True),  # as in Noether's sheet
            Choice("Export CSV…", "export_csv", extra=True),
        ),
    ),
    (
        "Edit",
        (
            Choice("Cut", "cut"),
            Choice("Copy", "copy"),
            Choice("Paste", "paste"),
            Choice("Style", rule=True),
            Choice(
                "Format",
                items=(
                    Choice("Color Link"),
                    Choice("Options"),
                    Choice("AutoFit Selection", "autofit"),
                    Choice("Column Width", "column_width"),
                    Choice("Number Format", "number_format"),
                    Choice("Cell Viewer"),
                ),
            ),
            Choice("Select", items=(Choice(GOTO, "goto"), Choice(SELECT_RANGE, "select"))),
            Choice(
                "Insert",
                items=(Choice("Rows", "put_in:rows"), Choice("Columns", "put_in:columns")),
            ),
            Choice(
                "Delete",
                items=(
                    Choice("Rows", "take_out:rows"),
                    Choice("Columns", "take_out:columns"),
                    Choice("Cells", "delete_cells"),
                ),
            ),
            Choice(
                "Fill",
                items=(Choice(FILL_RANGE, "fill_range"), Choice(FILL_SEQUENCE, "fill_sequence")),
            ),
            Choice(
                "Sort/Search",
                items=(
                    Choice("Sort", "sort"),
                    Choice("Search", "search"),
                    Choice("Search Again", "search_again"),
                ),
            ),
        ),
    ),
    (
        "Graph",
        (
            # in the order of pp. 232-234
            *(
                Choice(
                    kind,
                    items=(
                        Choice(charts.CLUSTERED, "graph:" + kind),
                        Choice(charts.STACKED, f"graph:{kind}:{charts.STACKED}"),
                        Choice(charts.PERCENT, f"graph:{kind}:{charts.PERCENT}"),
                    ),
                )
                for kind in (charts.LINE, charts.COLUMN, charts.BAR)
            ),
            Choice(charts.PIE, "graph:" + charts.PIE),
            Choice(charts.SCATTER, "graph:" + charts.SCATTER),
            Choice(charts.HISTOGRAM, "graph:" + charts.HISTOGRAM),
            Choice(charts.BOX, "graph:" + charts.BOX),
            Choice(ROW_SERIES, "series:row", rule=True),
            Choice(COLUMN_SERIES, "series:column"),
        ),
    ),
    (
        "Calc",
        (
            Choice(stats.ONE_VARIABLE, "calc:" + stats.ONE_VARIABLE),
            Choice(stats.TWO_VARIABLE, "calc:" + stats.TWO_VARIABLE),
            Choice(
                "Regression",
                items=tuple(Choice(name, "calc:" + name) for name in stats.REGRESSIONS),
            ),
            Choice("Test", "infer:Test"),
            Choice("Interval", "infer:Interval"),
            Choice("Distribution", "dist:Distribution"),
            Choice("Inv. Distribution", "dist:Inv. Distribution"),
            Choice("DispStat", "disp_stat"),
            Choice(
                "Cell-Calculation",
                rule=True,
                items=_inserts(_CELL_CALCULATION),
            ),
            Choice("List-Statistics", items=_inserts(_LIST_STATISTICS)),
            Choice("List-Calculation", items=_inserts(_LIST_CALCULATION)),
        ),
    ),
)


class SpreadsheetView:
    """The Spreadsheet application in a `ClassPadApp`."""

    def __init__(self, host: ClassPadApp) -> None:
        self.host = host
        self.calculator = host.calculator  # Main's, or in a strip the page's
        self.sheet = model.Spreadsheet()
        self.cursor = model.SheetCursor()
        self.clipboard: tuple[model.Key, dict[model.Key, model.Cell]] | None = None
        self.dragging_reference: tuple[int, int] | None = None  # the box's text and caret
        self.reference_start: model.Key = (0, 0)  # where a dragged reference began
        self.touched: tuple[float, float] | None = None  # where the finger went down
        self.held_range: tuple[model.Key, model.Key | None] | None = None  # the finger is in it
        # a drag from inside a selected range: the cell it began on, and the one it is over
        self.carrying: tuple[model.Key, model.Key] | None = None
        self.dragged: model.Key | None = None  # the cell a drag last drew the selection to
        # where in the box a tap typed a cell's name, and the cell: a drag from that cell then
        # makes it a range rather than typing the name again
        self.tapped_reference: tuple[int, model.Key] | None = None
        # the box holds the selected cell's entry, untouched: a key typed replaces it (ClassPad
        # check 5 AL10: 3, then 1, gives 1)
        self.fresh = True
        self.plot: Plot | dist.Graph | charts.Chart | None = (
            None  # the Graph window, under the sheet
        )
        self.by_row = False  # Graph ▸ Row Series (Column Series is the default, p. 229)
        self.report: stats.Report | None = None  # Calc's results, open on the screen
        self.report_data: list[list[Fraction]] = []  # the columns they came from
        self.graph_drawing = KeptScene()
        self.graph_stack = self.graph_drawing.stack
        self.graph_box = ft.Container(self.graph_stack, visible=False)
        self.report_box = ft.Container(visible=False, expand=True)
        self.line = ft.TextField(
            dense=True,
            expand=True,
            content_padding=ft.Padding.symmetric(horizontal=6, vertical=4),
            on_submit=lambda _: self.exe(),
            on_change=lambda _: self._touched(),
            on_selection_change=keep_cursor,
        )
        self.ok = ft.IconButton(ft.Icons.CHECK, on_click=lambda _: self.exe(), tooltip="Store")
        self.cancel = ft.IconButton(ft.Icons.CLOSE, on_click=lambda _: self.undo_line(),
                                    tooltip="Put the cell's entry back")  # fmt: skip
        self.status = ft.Text("", no_wrap=True)
        self.grid_drawing = KeptScene()
        self.grid = self.grid_drawing.stack
        self.grid_box = ft.Container(
            ft.GestureDetector(
                content=self.grid,
                on_tap_down=self._tap,
                on_pan_down=self._pan_down,
                on_pan_start=self._drag_start,
                on_pan_update=self._drag,
                on_pan_end=lambda _: self.drop(),
                on_scroll=self._wheel,
            ),
            expand=True,
        )
        self.toolbar = ft.Row(spacing=6, wrap=True)  # Computer view's buttons
        self.kept_tools: Kept[ft.Control] = Kept()
        self.part = ft.Column(
            [
                self.toolbar,
                ft.Stack(
                    [
                        ft.Column(
                            [
                                ft.Row([self.line, self.ok, self.cancel], spacing=0),
                                self.grid_box,
                                self.status,
                                self.graph_box,
                            ],
                            spacing=2,
                            expand=True,
                        ),
                        self.report_box,
                    ],
                    expand=True,
                ),
            ],
            spacing=2,
            expand=True,
        )
        self.menus: list[ft.SubmenuButton] = []
        for label, choices in MENUS:
            menu = ft.SubmenuButton(content=label, controls=host.menu_choices(choices, self.menu))
            menu.on_open = lambda _: host.menu_shown(1)
            menu.on_close = lambda _: host.menu_shown(-1)
            host.device_menus[menu] = label
            self.menus.append(menu)
        self._load_line()

    # ---- drawing ------------------------------------------------------------------------------

    def tools(self) -> list[Tool]:
        """The toolbar: the data type, the fills, Recalculate and Main."""
        from cassim.devices.classpad.ui.app import Tool  # noqa: PLC0415 (the app imports this)

        calc = self.sheet.cell(self.cursor.key).calc
        return [
            Tool(
                "Calculation cell" if calc else "Text cell",
                self.toggle_type,
                text="=" if calc else "A",
            ),
            Tool(
                "Show as decimals"
                if self.sheet.cell(self.cursor.key).fraction
                else "Show as fractions",
                self.toggle_fraction,
                text="0.5" if self.sheet.cell(self.cursor.key).fraction else "½",
            ),
            Tool(FILL_RANGE, self.open_fill_range, ft.Icons.FORMAT_COLOR_FILL),
            Tool(FILL_SEQUENCE, self.open_fill_sequence, ft.Icons.FORMAT_LIST_NUMBERED),
            Tool("Recalculate", self.recalculate, ft.Icons.REFRESH),
            *([Tool("Close graph", self.close_graph, ft.Icons.CLOSE)] if self.plot else []),
            Tool("Main", lambda: self.host.show_app("main"), text="√α"),
        ]

    def _size(self) -> tuple[float, float, float]:
        host = self.host
        width, height = host.graph_size()
        scale = host.plan.scale if host.device else 1.0
        share = (1.6 if host.device else 1.4) * (0.5 if self.plot is not None else 1.0)
        return width, height * share, scale

    def draw(self) -> None:
        host = self.host
        theme = host.theme
        px = host.plan.px if host.device else (lambda size: size)
        width, height, scale = self._size()
        self.line.keyboard_type = host.keyboard_type()  # none on a touch screen
        scene = model.sheet_scene(self.sheet, self.cursor, width, height, scale)
        colours = host.graph_colours()
        self.grid_drawing.draw(scene, width, height, colours)
        self.grid_box.bgcolor = theme.screen
        self.grid_box.border = ft.Border.all(1, theme.chip_edge)
        self.line.text_size, self.line.color = px(13), theme.screen_text
        cell = self.sheet.cell(self.cursor.key)
        start, end = self.cursor.selection()
        full = cell.text if cell.value is None else model.styled(cell.text, _FULL)
        shown = f"  {full}" if start == end and full else ""
        self.status.value = self.cursor.selection_name() + shown
        self.status.size, self.status.color = px(12), theme.screen_text
        self.toolbar.visible = not host.device
        if not host.device:
            self.toolbar.controls = tool_buttons(self.tools(), self.kept_tools)
        self._draw_graph(width, height)
        self.report_box.visible = self.report is not None and host.device
        if self.report is not None and host.device:
            self.report_box.content = report_card(
                host, self.report, self._report_buttons(), self.change_form
            )

    def _draw_graph(self, width: float, height: float) -> None:
        """The Graph window in the lower half, when a graph is drawn (p. 228)."""
        host, plot, box = self.host, self.plot, self.graph_box
        box.visible = plot is not None
        if plot is None:
            self.graph_stack.controls = []
            return
        size = host.plan.px(12) if host.device else 13
        if isinstance(plot, dist.Graph):
            scene = plot.scene(width, height, label_size=size, look=host.graph_format)
        else:
            scene = charts.numbered(plot, width, height, label_size=size)
        colours = host.graph_colours()
        self.graph_drawing.draw(scene, width, height, colours)
        box.height = height
        box.bgcolor = host.theme.screen
        box.border = ft.Border.all(1, host.theme.chip_edge)

    # ---- the edit box --------------------------------------------------------------------------

    def _load_line(self) -> None:
        self.line.value = self.sheet.cell(self.cursor.key).entry
        self.fresh = True
        self.host.page.run_task(self._focus)

    def _touched(self) -> None:
        """The box has been typed in, so the next key adds to it."""
        self.fresh = False
        self.host.lesson_moved()

    # ---- a lesson open (`ui.tutorials`) --------------------------------------------------------

    def menu_model(self) -> MenuBar:
        return MENUS

    def lesson_entry(self) -> str:
        """The edit box, as a typing step reads it ("" while it holds the cell's entry
        untouched, which a key types over)."""
        return "" if self.fresh else self.line.value or ""

    def lesson_type(self, text: str) -> None:
        self.line.value = text
        self.fresh = False
        self.host.refresh()

    def fill(self, name: str, text: str) -> None:
        del name, text  # the edit box is typed in: `lesson_type`

    def lesson_taps(self) -> dict[str, Callable[[], object]]:
        return {}

    async def _focus(self) -> None:
        """The edit box takes a computer's typing, the caret at its end (focusing a field in
        the browser selects all its text)."""
        with contextlib.suppress(RuntimeError, AssertionError):  # not on a page (a test)
            await self.line.focus()
            end = len(self.line.value or "")
            self.line.selection = ft.TextSelection(base_offset=end, extent_offset=end)
            self.line.update()

    def _editing(self) -> bool:
        """The box holds something not yet stored."""
        return (self.line.value or "") != self.sheet.cell(self.cursor.key).entry

    def undo_line(self) -> None:
        self._load_line()
        self.host.refresh()

    def exe(self) -> None:
        """EXE or ✓: the box into the selected cell, the sheet worked out, the cursor down
        (Options' Cursor Movement, Down: ClassPad check 5 AL6)."""
        if self.calculator.busy:
            return
        key = self.cursor.key
        self.host.page.run_task(self.store, key, model.closed((self.line.value or "").strip()))

    async def store(self, key: model.Key, entry: str) -> None:
        """`entry` into the cell at `key`, unless it has a syntax error: then an Invalid Syntax
        dialog, and the box keeps it (ClassPad check 5 AL7)."""
        if entry.startswith("=") or (entry and self.sheet.cell(key).calc):
            probe = await self.calculator.evaluate(model.syntax_probe(entry), keep_ans=True)
            if probe.error == SYNTAX:
                self.host.shell.notice(gsolve.ERROR_TITLE, probe.error)
                return
        self.sheet.put(key, entry)
        self.cursor.go((key[0], key[1] + 1))
        self._load_line()
        await self.recalculate_now()

    def press(self, key: kb.Key) -> bool:
        """A device key; False for one left to the app."""
        action = key.action
        if self.report is not None and action in (kb.EXE, kb.ESC, kb.CLEAR):
            self.close_report()
            return True
        steps = {kb.UP: (0, -1), kb.DOWN: (0, 1), kb.LEFT: (-1, 0), kb.RIGHT: (1, 0)}
        if action in steps:
            self.move(*steps[action])
        elif action == kb.EXE:
            self.exe()
        elif action == kb.BACKSPACE:
            self.line.value = (self.line.value or "")[:-1]
            self._touched()
            self.host.refresh()
        elif action == kb.CLEAR:
            self.line.value = ""
            self._touched()
            self.host.refresh()
        elif not action:
            text = "" if self.fresh else self.line.value or ""
            self.line.value, _ = kb.typed(text, len(text), len(text), key, ans=False)
            self._touched()
            self.host.refresh()
        else:
            return False
        return True

    def computer_key(self, name: str) -> bool:
        """A computer's arrows move the cell cursor while the box is not being edited. Shift
        does not make a range, with an arrow or a click: only a drag does (ClassPad check 5
        AL5)."""
        steps = {"Arrow Up": (0, -1), "Arrow Down": (0, 1), "Arrow Left": (-1, 0),
                 "Arrow Right": (1, 0)}  # fmt: skip
        if name in steps and not self._editing():
            self.move(*steps[name])
            return True
        if name == "Escape":
            self.undo_line()
            return True
        return False

    def move(self, columns: int, rows: int, *, extend: bool = False) -> None:
        key = self.cursor.key
        self.cursor.go((key[0] + columns, key[1] + rows), extend=extend)
        self._load_line()
        self.host.refresh()

    # ---- taps and drags ------------------------------------------------------------------------

    def _key_at(self, x: float, y: float) -> model.Key | None:
        _, _, scale = self._size()
        return model.cell_at(self.sheet, self.cursor, x, y, scale)

    def _referring(self) -> bool:
        """The box holds a formula being typed: a tap types a cell's name (p. 223)."""
        return (self.line.value or "").startswith("=") and self._editing()

    def _tap(self, event: ft.TapEvent) -> None:
        if event.local_position is not None:
            self.tap_at(event.local_position.x, event.local_position.y)

    def tap_at(self, x: float, y: float) -> None:
        """A tap on the grid: select the cell, or type its name into a formula."""
        key = self._key_at(x, y)
        if key is None:
            return
        if self._referring():
            text = self.line.value or ""
            self.tapped_reference = (len(text), key)
            self.line.value = text + model.cell_name(key)
            self.host.refresh()
            self.host.page.run_task(self._focus)
            return
        self.cursor.go(key)
        self._load_line()
        self.host.refresh()

    def _pan_down(self, event: ft.DragDownEvent) -> None:
        at = event.local_position
        self.touched = None if at is None else (at.x, at.y)
        key = None if at is None else self._key_at(at.x, at.y)
        held = key is not None and not self._referring() and self._inside_range(key)
        self.held_range = (self.cursor.key, self.cursor.anchor) if held else None

    def _drag_start(self, event: ft.DragStartEvent) -> None:
        """A drag selects from the cell the finger went down on: the start event comes only
        once the finger has moved past the touch slop, a row further on a phone (Pixel 6,
        2026-12-15)."""
        at = event.local_position
        start = self.touched or (None if at is None else (at.x, at.y))
        self.touched = None
        held, self.held_range = self.held_range, None
        if held is not None and held != (self.cursor.key, self.cursor.anchor):
            # a finger that rested before it moved was a tap first, on one cell. With no tap the
            # box is left as it is: something may be typed in it
            (self.cursor.column, self.cursor.row), self.cursor.anchor = held
            self._load_line()
        if start is not None:
            self.drag_from(*start)

    def drag_from(self, x: float, y: float) -> None:
        """A drag began at (x, y) on the grid: select from that cell, or start a reference
        in a formula."""
        self.dragged = None
        key = self._key_at(x, y)
        if key is None:
            return
        if self._referring():
            text = self.line.value or ""
            tapped, self.tapped_reference = self.tapped_reference, None
            if (
                tapped is not None
                and tapped[1] == key
                and text[tapped[0] :] == model.cell_name(key)
            ):
                text = text[: tapped[0]]  # the tap's name becomes the range's start
            self.dragging_reference = (len(text), len(text))
            self.line.value = text + model.cell_name(key)
            self.reference_start = key
        elif self._inside_range(key):  # the range's cells go where the finger lifts (AL5)
            self.dragging_reference = None
            self.carrying = (key, key)
        else:
            self.dragging_reference = None
            self.cursor.go(key)
            self._load_line()
        self.host.refresh()

    def _inside_range(self, key: model.Key) -> bool:
        start, end = self.cursor.selection()
        inside = start[0] <= key[0] <= end[0] and start[1] <= key[1] <= end[1]
        return start != end and inside

    def drop(self) -> None:
        """The end of a drag that began inside a selected range: the range's cells copied so
        the cell the drag began on lands where it ended, references moved as in a paste (check
        5 AL5), and the copy selected."""
        carrying, self.carrying = self.carrying, None
        if self.dragged is not None:  # the rest of the page, which the drag left as it was
            self.dragged = None
            self.host.refresh()
        if carrying is None or carrying[0] == carrying[1]:
            return
        (from_c, from_r), (to_c, to_r) = carrying
        columns, rows = to_c - from_c, to_r - from_r
        start, end = self.cursor.selection()
        copies = []  # kept first: the copy may land on the range itself
        for key in model.cells_in(start, end):
            cell = self.sheet.cells.get(key)
            copies.append((key, None if cell is None else (cell.entry, cell.calc)))
        for (column, row), kept in copies:
            key = (column + columns, row + rows)
            if not (0 <= key[0] < model.COLUMNS and 0 <= key[1] < model.ROWS):
                continue
            if kept is None:
                self.sheet.cells.pop(key, None)
            else:
                self.sheet.put(key, model.moved(kept[0], columns, rows), calc=kept[1])
        moved_start = (start[0] + columns, start[1] + rows)
        moved_end = (end[0] + columns, end[1] + rows)
        self._select(moved_start, moved_end)
        self.recalculate()

    def _redraw(self) -> None:
        """This application's part alone, during a drag or a scroll: the whole app drawn for each
        of its reports fell behind the finger (NFR-PERF-006)."""
        tools_shown = self.toolbar.visible  # hidden in a strip: its heading has them
        self.draw()
        self.toolbar.visible = tools_shown
        with contextlib.suppress(RuntimeError, AssertionError):  # not on a page (a test)
            self.part.update()

    def _drag(self, event: ft.DragUpdateEvent) -> None:
        ft.context.disable_auto_update()  # `_redraw` sends what changes
        if event.local_position is None:
            return
        key = self._key_at(event.local_position.x, event.local_position.y)
        if key is None:
            return
        if self.carrying is not None:
            self.carrying = (self.carrying[0], key)
            return
        if key == self.dragged:
            return  # still over the same cell
        self.dragged = key
        if self.dragging_reference is not None:
            at = self.dragging_reference[0]
            text = (self.line.value or "")[:at]
            first = model.cell_name(self.reference_start)
            name = model.cell_name(key)
            self.line.value = text + (first if name == first else f"{first}:{name}")
        else:  # the selected cell stays where the drag began, as `_select` leaves it, so the
            # box (that cell's entry) and EXE stay with it; the range reaches the finger
            self.cursor.anchor = None if key == self.cursor.key else key
        self._redraw()

    def _wheel(self, event: ft.ScrollEvent) -> None:
        rows = 1 if event.scroll_delta.y > 0 else -1
        self.cursor.top = max(0, min(model.ROWS - 1, self.cursor.top + rows))
        self._redraw()

    # ---- working the sheet out -----------------------------------------------------------------

    def recalculate(self) -> None:
        if not self.calculator.busy:
            self.host.page.run_task(self.recalculate_now)

    async def reload(self) -> None:
        """Switching to the app works the sheet out (p. 227)."""
        await self.recalculate_now()

    async def recalculate_now(self) -> None:
        sheet = self.sheet
        for cell in sheet.cells.values():
            if not cell.worked_out:
                cell.settle()
        order, looped = sheet.order()
        for key in order:
            cell = sheet.cells[key]
            text, failed = (None, model.REF) if key in looped else sheet.formula(key)
            if text is None or not text.strip():
                cell.give(failed if text is None else "", None)
                continue
            result = await self.calculator.evaluate(text, keep_ans=True)
            if result.error:
                cell.give(model.ERROR, None)
            elif len(result.text) > 1 and result.text[0] == result.text[-1] == '"':
                cell.give(result.text[1:-1], None)  # a string shows as text
            else:
                cell.give(result.text, result.full or result.text)
        sheet.present()
        self.host.refresh()

    # ---- the menus -----------------------------------------------------------------------------

    def menu(self, action: str) -> None:
        verb, _, rest = action.partition(":")
        if verb == "insert":
            text = self.line.value or ""
            self.line.value = (text or "=") + rest if not text else text + rest
            self._touched()
            self.host.refresh()
            self.host.page.run_task(self._focus)
            return
        if verb == "graph":
            self.draw_graph(rest)
            return
        if verb in ("put_in", "take_out"):
            self.shift(rest, put_in=verb == "put_in")
            return
        if verb == "series":
            self.by_row = rest == "row"
            if self.plot is not None and self.kind:
                self.draw_graph(self.kind)
            return
        if verb in ("infer", "dist"):
            self.open_wizard(verb, rest)
            return
        if verb == "calc":
            self.calculate(rest)
            return
        actions: dict[str, Callable[[], object]] = {
            "recalculate": self.recalculate,
            "cut": lambda: self._copy(cut=True),
            "copy": self._copy,
            "paste": self._paste,
            "delete_cells": self._delete,
            "fill_range": self.open_fill_range,
            "fill_sequence": self.open_fill_sequence,
            "goto": self.open_goto,
            "select": self.open_select_range,
            "disp_stat": self.show_last,
            "autofit": self.autofit,
            "column_width": self.open_column_width,
            "number_format": self.open_number_format,
            "sort": self.open_sort,
            "search": self.open_search,
            "search_again": self.search_again,
            "import": self.open_import,
            "export": self.open_export,
            "import_csv": lambda: self.host.page.run_task(self.import_csv),
            "export_csv": lambda: self.host.page.run_task(self.export_csv),
        }
        act = actions.get(action)
        if act is not None:
            act()

    # ---- Graph and Calc ---------------------------------------------------------------------

    kind = ""  # the graph drawn last

    def draw_graph(self, kind: str) -> None:
        """Graph ▸ `kind` (`Column`, or `Column:Stacked`): the selected range drawn in the
        Graph window (pp. 232-234)."""
        start, end = self.cursor.selection()
        data = charts.series(self.sheet, start, end, by_row=self.by_row)
        try:
            name, _, form = kind.partition(":")
            self.plot = charts.plot(name, data, form or charts.CLUSTERED)
        except ValueError as error:
            self.host.shell.notice(gsolve.ERROR_TITLE, str(error))
            return
        self.kind = kind
        self.host.refresh()

    def close_graph(self) -> None:
        self.plot, self.kind = None, ""
        self.host.refresh()

    def calculate(self, command: str) -> None:
        """Calc ▸ One-Variable, Two-Variable or a regression on the selected range's columns
        (p. 237): the results only, with no wizard first (ClassPad check 5 AM4) and no graph
        drawn for a regression (AM5)."""
        start, end = self.cursor.selection()
        try:
            data = charts.columns_of(self.sheet, start, end)
            report = charts.calculate(command, data, self.host.stat.linear_form)
        except ValueError as error:
            self.host.shell.notice(gsolve.ERROR_TITLE, str(error))
            return
        self.report_data, self.region, self.from_wizard = data, None, False
        self._show_report(report)

    region: dist.Region | Plot | None = None  # the open results' graph, for Draw
    from_wizard = False  # the open results are a wizard's: << Back goes to its boxes
    last_report: stats.Report | None = None  # DispStat's

    def _show_report(self, report: stats.Report) -> None:
        self.report = self.last_report = report
        if not self.host.device:
            report_dialog(
                self.host,
                report,
                self._report_buttons(),
                self._forget_report,
                self.change_form,
            )
        self.host.refresh()

    def show_last(self) -> None:
        """DispStat: the last results again."""
        if self.last_report is not None:
            self._show_report(self.last_report)

    def _report_buttons(self) -> list[tuple[str, Callable[[], object]]]:
        found: list[tuple[str, Callable[[], object]]] = [
            ("Output >>", self.open_output),
            ("OK", self.close_report),
        ]
        if self.region is not None:
            found.insert(0, ("Draw", self.draw_region))
        if self.from_wizard and self.host.stat.wizard_back is not None:
            found.insert(0, (BACK, self._back_from_results))
        return found

    def _back_from_results(self) -> None:
        back = self.host.stat.wizard_back
        self.close_report()
        if back is not None:
            back()

    def open_wizard(self, verb: str, kind: str) -> None:
        """Calc ▸ Test, Interval, Distribution or Inv. Distribution: Statistics' own wizard,
        whose lists are the selected range's columns, or with one cell selected every column
        used (check 6 AX6)."""
        start, end = self.cursor.selection()
        if start == end:
            start, end = (0, 0), self.sheet.last()
        columns: dict[str, list[Fraction]] = {}
        for column in range(start[0], end[0] + 1):
            values = charts.numbers_in(self.sheet, column, start[1], end[1])
            if values:
                columns[model.column_name(column)] = values
        matrix = ""
        with contextlib.suppress(ValueError):
            matrix = sheet_edit.exported(self.sheet, start, end, sheet_edit.MATRIX)
        stat = self.host.stat
        stat.wizard_typed = None
        stat.borrowed = Borrowed(columns, matrix if self.sheet.cells else "", self._worked_out)
        if verb == "infer":
            stat.open_inference(kind)
        else:
            stat.open_distribution(kind)

    def _worked_out(self, result: dist.Result) -> None:
        self.region, self.from_wizard = result.region or result.boxes, True
        self.host.stat.wizard_back = None  # the wizard on the screen sets its own next
        self._show_report(result.report)

    def draw_region(self) -> None:
        """The results' Draw: the distribution shaded, or a box plot for each group."""
        region = self.region
        if region is None:
            return
        self.close_report()
        self.plot = region if isinstance(region, Plot) else dist.Graph(region)
        self.kind = ""
        self.host.refresh()

    def open_output(self) -> object:
        """The results' Output >>: the labels down one column and the values down another, each
        if ticked (check 6 AX6): at first the two first empty columns after the data (check 7,
        BB11)."""
        report = self.report
        if report is None:
            return None
        start, end = self.cursor.selection()
        used = {column for column, _ in self.sheet.cells}
        free = [n for n in range(end[0] + 1, model.COLUMNS) if n not in used]
        first, second = (*free, model.COLUMNS - 2, model.COLUMNS - 1)[:2]
        fields = (
            Field("labels", "Labels", "1", toggle=True),
            Field("labels_at", "Labels from", model.cell_name((first, start[1]))),
            Field("results", "Results", "1", toggle=True),
            Field("results_at", "Results from", model.cell_name((second, start[1]))),
        )

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            places: list[tuple[model.Key, int]] = []
            for part, name in enumerate(("labels", "results")):
                if values[name] == "1":
                    key = model.parse_cell(values[f"{name}_at"])
                    if key is None:
                        return "Invalid data"
                    places.append((key, part))

            def paste() -> None:
                for (column, row), part in places:
                    for down, line in enumerate(report.rows):
                        if row + down < model.ROWS:
                            self.sheet.put((column, row + down), line[part], calc=False)
                self._load_line()
                self.recalculate()

            return paste

        if not self.host.device:
            self.close_report()
        else:
            self._forget_report()
        return self._dialog("Output", fields, check, self.open_output)

    def change_form(self, form: str) -> stats.Report | None:
        """Linear Reg's form chosen on its results: worked out again in it, and remembered for
        the Statistics application's Linear Reg too (ClassPad check 5 AG3)."""
        report = self.report
        if report is None or report.command != "Linear Reg" or form not in stats.LINEAR_FORMS:
            return None
        self.host.stat.linear_form = form
        try:
            report = charts.calculate("Linear Reg", self.report_data, form)
        except ValueError:
            return None
        self.report = report
        if self.host.device:
            self.host.refresh()
        return report

    def close_window(self) -> bool:
        """Back (SDD-15 section 8.5): the window on the screen closes, as on the device: Calc's
        results (as Esc or OK), else the Graph window under the sheet (as Close graph). In
        Computer view the results are a dialog, the shell's to close. False when neither is
        open."""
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

    def _forget_report(self) -> None:
        self.report = None
        self.host.refresh()

    def toggle_type(self) -> None:
        """The toolbar's third button: the selected cells between text and calculation; a
        calculation cell's entry is worked out (p. 224)."""
        start, end = self.cursor.selection()
        keys = model.cells_in(start, end)
        calc = not self.sheet.cell(self.cursor.key).calc
        for key in keys:
            cell = self.sheet.cell(key)
            self.sheet.put(key, cell.entry, calc=calc)
        self.recalculate()

    def _copy(self, *, cut: bool = False) -> None:
        start, end = self.cursor.selection()
        kept = {}
        for key in model.cells_in(start, end):
            cell = self.sheet.cells.get(key)
            if cell is not None:
                kept[key[0] - start[0], key[1] - start[1]] = replace(cell)
                if cut:
                    del self.sheet.cells[key]
        self.clipboard = (start, kept)
        if cut:
            self._load_line()
            self.recalculate()

    def _paste(self) -> None:
        """The cells copied, from the selected cell; one cell copied fills a selected range.
        A formula's relative references move with it (p. 227)."""
        if self.clipboard is None:
            return
        origin, kept = self.clipboard
        start, end = self.cursor.selection()
        if list(kept) == [(0, 0)] and start != end:  # one cell into each cell of a range
            targets = [(key, kept[0, 0]) for key in model.cells_in(start, end)]
        else:
            targets = [((start[0] + dc, start[1] + dr), cell) for (dc, dr), cell in kept.items()]
        for key, cell in targets:
            if key[0] >= model.COLUMNS or key[1] >= model.ROWS:
                continue
            source = (origin[0] + key[0] - start[0], origin[1] + key[1] - start[1])
            if list(kept) == [(0, 0)]:
                source = origin
            entry = model.moved(cell.entry, key[0] - source[0], key[1] - source[1])
            self.sheet.cells[key] = replace(cell, entry=entry)
        self._load_line()
        self.recalculate()

    def _delete(self) -> None:
        start, end = self.cursor.selection()
        for key in model.cells_in(start, end):
            self.sheet.cells.pop(key, None)
        self._load_line()
        self.recalculate()

    # ---- Edit ▸ Format --------------------------------------------------------------------------

    def _present(self) -> None:
        self.sheet.present()
        self.host.refresh()

    def toggle_fraction(self) -> None:
        """The toolbar's switch: the selected cells' fractions as `1/3` or 0.33333 (check 6
        AX3)."""
        fraction = not self.sheet.cell(self.cursor.key).fraction
        for key in model.cells_in(*self.cursor.selection()):
            if key in self.sheet.cells:
                self.sheet.cells[key].fraction = fraction
        self._present()

    def autofit(self) -> None:
        """AutoFit Selection: each selected column as wide as its selected cells need (check 6
        AX3)."""
        start, end = self.cursor.selection()
        for column in range(start[0], end[0] + 1):
            cells = [self.sheet.cell((column, row)) for row in range(start[1], end[1] + 1)]
            needs = [model.needed(cell) for cell in cells if cell.text]
            if needs:
                self.sheet.widths[column] = min(max(needs), model.MOST_W)
        self._present()

    def open_column_width(self) -> object:
        """Column Width: a whole column's, for each in the range (check 6 AX3)."""
        fields = (
            Field("width", "Width", f"{self.sheet.width(self.cursor.selection()[0][0]):g}"),
            Field("range", "Range", self.cursor.selection_name()),
        )

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            found, width = model.parse_range(values["range"]), stats.number(values["width"])
            if found is None or width is None:
                return "Invalid data"
            if not model.wide_enough(float(width)):
                return f"Width: from {model.LEAST_W:g} to {model.MOST_W:g}"

            def act() -> None:
                for column in range(found[0][0], found[1][0] + 1):
                    self.sheet.widths[column] = float(width)
                self._present()

            return act

        return self._dialog("Column Width", fields, check, self.open_column_width)

    def open_number_format(self) -> object:
        """Number Format, for the selected cells (check 6 AX3)."""
        now = self.sheet.cell(self.cursor.key).style or model.SYSTEM
        choices = tuple((name, name) for name in model.NUMBER_FORMATS)
        fields = (Field("format", "Number Format", now, choices=choices),)

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            def act() -> None:
                style = "" if values["format"] == model.SYSTEM else values["format"]
                for key in model.cells_in(*self.cursor.selection()):
                    if style or key in self.sheet.cells:
                        self.sheet.cells.setdefault(key, model.Cell()).style = style
                self._present()

            return act

        return self._dialog("Number Format", fields, check, self.open_number_format)

    # ---- Insert, Delete, Sort and Search, Import and Export (`sheet_edit`) ----------------------

    last_search: sheet_edit.Search | None = None

    def shift(self, what: str, *, put_in: bool) -> None:
        """Insert or Delete ▸ Rows or Columns: as many as the selection has, before its first
        or from it."""
        start, end = self.cursor.selection()
        axis = 0 if what == "columns" else 1
        act = sheet_edit.insert if put_in else sheet_edit.delete
        act(self.sheet, start[axis], end[axis] - start[axis] + 1, columns=axis == 0)
        self.cursor.go(start)
        self._load_line()
        self.recalculate()

    def _range_text(self) -> str:
        """The range a dialog starts with: the selection, or with one cell every cell used."""
        start, end = self.cursor.selection()
        if start == end:
            return f"A1:{model.cell_name(self.sheet.last())}"
        return self.cursor.selection_name()

    def open_sort(self) -> object:
        """Sort: the range's rows in the order of the Key Column (check 6 AX2)."""
        up, down = "Ascending", "Descending"
        fields = (
            Field("range", "Range", self._range_text()),
            Field("key", "Key Column", model.column_name(self.cursor.selection()[0][0])),
            Field("order", "Order", up, choices=((up, up), (down, down))),
        )

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            found = model.parse_range(values["range"])
            key = model.column_index(values["key"].strip().upper())
            if found is None or key is None or not found[0][0] <= key <= found[1][0]:
                return "Invalid data"

            def act() -> None:
                sheet_edit.sort(self.sheet, *found, key, descending=values["order"] == down)
                self._load_line()
                self.recalculate()

            return act

        return self._dialog("Sort", fields, check, self.open_sort)

    def open_search(self) -> object:
        """Search: the first cell with the text is selected (check 6 AX2)."""
        by = tuple((name, name) for name in (sheet_edit.BY_ROWS, sheet_edit.BY_COLUMNS))
        look_in = tuple((name, name) for name in (sheet_edit.VALUES, sheet_edit.FORMULAS))
        fields = (
            Field("text", "Search", self.last_search.text if self.last_search else ""),
            Field("range", "Range", self._range_text()),
            Field("by", "Search by", sheet_edit.BY_COLUMNS, choices=by),
            Field("look_in", "Look in", sheet_edit.VALUES, choices=look_in),
            Field("case", "Match Case", "0", toggle=True),
            Field("entire", "Match Entire Cell", "0", toggle=True),
        )

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            found = model.parse_range(values["range"])
            if found is None or not values["text"]:
                return "Invalid data"
            self.last_search = sheet_edit.Search(
                values["text"],
                *found,
                values["by"],
                values["look_in"],
                case=values["case"] == "1",
                entire=values["entire"] == "1",
            )
            return lambda: self._found(None)

        return self._dialog("Search", fields, check, self.open_search)

    def search_again(self) -> None:
        """Search Again: the next cell with the same text, with no dialog (check 6 AX2)."""
        if self.last_search is None:
            self.open_search()
        else:
            self._found(self.cursor.key)

    def _found(self, after: model.Key | None) -> None:
        search = self.last_search
        key = search.find(self.sheet, after) if search is not None else None
        if key is None:
            self.host.shell.notice("Search", "No cell has that text.")
            return
        self._select(key, key)

    def open_import(self) -> object:
        """Import: a list down from the cell, or a matrix as a block (check 6 AX4)."""
        fields = (
            Field("variable", "Variable", ""),
            Field("cell", "Cell", model.cell_name(self.cursor.key)),
        )

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            key, name = model.parse_cell(values["cell"]), values["variable"].strip()
            if key is None or not name:
                return "Invalid data"
            return lambda: self.host.page.run_task(self._import, name, key)

        return self._dialog("Import", fields, check, self.open_import)

    async def _import(self, name: str, start: model.Key) -> None:
        result = await self.calculator.evaluate(name, keep_ans=True)
        rows = None if result.error else sheet_edit.imported(result.full or result.text)
        missing = name.isidentifier() and not self.calculator.session.is_defined(name)
        if rows is None or missing:
            self.host.shell.notice(gsolve.ERROR_TITLE, result.error or "Undefined Variable")
            return
        for down, row in enumerate(rows):
            for across, item in enumerate(row):
                key = start[0] + across, start[1] + down
                if key[0] < model.COLUMNS and key[1] < model.ROWS:
                    cell = model.Cell(item)
                    cell.settle()
                    self.sheet.put(key, item, calc=cell.value is None)  # `1/3` is worked out
        self._load_line()
        await self.recalculate_now()

    async def import_csv(self) -> None:
        """Import CSV…: a file's cells from the selected cell (FR-SHEET-003)."""
        start = self.cursor.key
        try:
            data = await self.host.shell.pick_file_bytes(("csv",), "Import CSV data")
            if data is None:
                return
            sheet_edit.place_csv(self.sheet, start, data)
        except (OSError, ValueError) as error:
            self.host.shell.notice("Cannot import CSV data", str(error))
            return
        self._load_line()
        await self.recalculate_now()

    async def export_csv(self) -> None:
        """Export CSV…: the whole sheet's values (FR-SHEET-003)."""
        await self.recalculate_now()
        # the mark at the start tells Excel the file is UTF-8, for Output's `x̄` and `μ≠`
        data = codecs.BOM_UTF8 + write_csv(sheet_edit.csv_rows(self.sheet))
        try:
            await self.host.shell.save_bytes_file("spreadsheet.csv", data, "Export CSV data")
        except OSError as error:
            self.host.shell.notice("Cannot export CSV data", str(error))

    def open_export(self) -> object:
        """Export: a range stored as a list, a matrix or an expression (check 6 AX4)."""
        kinds = (sheet_edit.LIST, sheet_edit.MATRIX, sheet_edit.EXPR)
        fields = (
            Field("variable", "Variable", ""),
            Field("type", "Type", kinds[0], choices=tuple((kind, kind) for kind in kinds)),
            Field("range", "Range", self.cursor.selection_name()),
        )

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            found, name = model.parse_range(values["range"]), values["variable"].strip()
            if found is None or not name.isidentifier():
                return "Invalid data"
            try:
                text = sheet_edit.exported(self.sheet, *found, values["type"])
            except ValueError as error:
                return str(error)
            return lambda: self.host.page.run_task(
                self.host.store_variable, name, text, self.calculator
            )

        return self._dialog("Export", fields, check, self.open_export)

    # ---- dialogs -------------------------------------------------------------------------------

    def _dialog(
        self, title: str, fields: tuple[Field, ...],
        check: Callable[[dict[str, str]], str | Callable[[], object]],
        again: Callable[[], object],
    ) -> object:  # fmt: skip
        if self.host.device:
            return self.host.open_screen(title, fields, check, elsewhere=lambda _: again())
        return computer_dialog(self.host, title, fields, check)

    def open_fill_range(self) -> object:
        """Fill Range: a formula or value into every cell of a range, which become
        calculation cells; a relative reference moves as in a paste (p. 225; ClassPad check 5
        AL8: `=B1*2` over A6:A9 puts `=B1*2` in A6 and `=B4*2` in A9). A range that is not one
        (`A9A6:A9`) is an Invalid Syntax."""
        fields = (
            Field("formula", "Formula", ""),
            Field("range", "Range", self.cursor.selection_name()),
        )

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            found = model.parse_range(values["range"])
            formula = values["formula"].strip()
            if found is None:
                return SYNTAX
            if not formula:
                return "Invalid data"
            start, end = found

            def fill() -> None:
                for key in model.cells_in(start, end):
                    entry = model.moved(formula, key[0] - start[0], key[1] - start[1])
                    self.sheet.put(key, entry, calc=True)
                self._load_line()
                self.recalculate()

            return fill

        return self._dialog(FILL_RANGE, fields, check, self.open_fill_range)

    def open_fill_sequence(self) -> object:
        """Fill Sequence: `seq(Expr, Var, Low, High, Step)` down a column from Start, as values,
        not formulas (p. 225; ClassPad check 5 AL8: `x^2`, 1 to 4 from B6 puts 1, 4, 9, 16)."""
        fields = (
            Field("expr", "Expr.", ""),
            Field("var", "Var.", "x"),
            Field("low", "Low", "1"),
            Field("high", "High", "10"),
            Field("step", "Step", "1"),
            Field("start", "Start", model.cell_name(self.cursor.key)),
        )

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            start = model.parse_cell(values["start"])
            if start is None or not values["expr"].strip() or not values["var"].strip():
                return "Invalid data"
            line = (f"seq({values['expr']},{values['var']},{values['low']},"
                    f"{values['high']},{values['step']})")  # fmt: skip
            return lambda: self.host.page.run_task(self._fill_sequence, line, start)

        return self._dialog(FILL_SEQUENCE, fields, check, self.open_fill_sequence)

    async def _fill_sequence(self, line: str, start: model.Key) -> None:
        result = await self.calculator.evaluate(line, keep_ans=True)
        items = _items(result.full or result.text) if not result.error else None
        if items is None:
            self.host.shell.notice(gsolve.ERROR_TITLE, result.error or "Invalid data")
            return
        for at, item in enumerate(items):
            if start[1] + at < model.ROWS:
                self.sheet.put((start[0], start[1] + at), item, calc=True)
        self._load_line()
        await self.recalculate_now()

    def open_goto(self) -> object:
        fields = (Field("cell", "Cell", model.cell_name(self.cursor.key)),)

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            key = model.parse_cell(values["cell"])
            if key is None:
                return "Invalid data"
            return lambda: self._select(key, key)

        return self._dialog(GOTO, fields, check, self.open_goto)

    def open_select_range(self) -> object:
        fields = (Field("range", "Range", self.cursor.selection_name()),)

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            found = model.parse_range(values["range"])
            if found is None:
                return "Invalid data"
            return lambda: self._select(*found)

        return self._dialog(SELECT_RANGE, fields, check, self.open_select_range)

    def _select(self, start: model.Key, end: model.Key) -> None:
        self.cursor.go(start)
        if end != start:
            self.cursor.go(end, extend=True)
            self.cursor.anchor, self.cursor.column, self.cursor.row = end, *start
        self._load_line()
        self.host.refresh()

    # ---- the document --------------------------------------------------------------------------

    def dump(self) -> dict[str, object]:
        return self.sheet.to_dict() if self.sheet.cells else {}

    async def load(self, raw: object) -> None:
        self.sheet = model.Spreadsheet.from_dict(raw)
        self.cursor = model.SheetCursor()
        self._load_line()
        await self.recalculate_now()


def _items(text: str) -> list[str] | None:
    """A list's items, `{1,4,9}` as ["1", "4", "9"]; None for anything else."""
    text = text.strip()
    if not (text.startswith("{") and text.endswith("}")):
        return None
    with contextlib.suppress(ValueError):
        from cassim.devices.classpad.statistics import items_of  # noqa: PLC0415

        found = items_of(text)
        return None if found is None else list(found)
    return None
