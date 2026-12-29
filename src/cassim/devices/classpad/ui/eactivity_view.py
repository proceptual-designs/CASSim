"""The eActivity application's screen (UG ch. 10): a page of text rows, calculation rows and
strips, for a worksheet that works.

EXE in a calculation row works it out again with those below it, down to the next text row; in
a text row it makes another. A strip's button opens its application in the page's place, with the
strip's own work in it, until ✕ or Esc: this application then passes it the keys, the menus and
the toolbar.
The page is `cassim.devices.classpad.eactivity`.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

import flet as ft

from cassim.devices.classpad import document, gsolve
from cassim.devices.classpad import eactivity as model
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad.graph_table import SHADE, GraphFunction
from cassim.devices.classpad.main import Calculator
from cassim.devices.classpad.menus import Choice, MenuBar
from cassim.devices.classpad.ui.box_view import BoxView
from cassim.devices.classpad.ui.conics_view import ConicsView
from cassim.devices.classpad.ui.diffeq_view import DiffEqView
from cassim.devices.classpad.ui.financial_view import FinancialView
from cassim.devices.classpad.ui.graph_strip import GRAPH, GRAPH_EDITOR
from cassim.devices.classpad.ui.numsolve_view import NumSolveView
from cassim.devices.classpad.ui.sequence_view import SequenceView
from cassim.devices.classpad.ui.spreadsheet_view import SpreadsheetView
from cassim.devices.classpad.ui.verify_view import VerifyView
from cassim.doc.serialize import DocumentFileError

if TYPE_CHECKING:
    from collections.abc import Callable

    from cassim.devices.classpad.ui.app import ClassPadApp, Tool

CLOSE_STRIP = "Close the strip"
NOTE = "note"  # the Notes strip's one box


def menu_bar() -> MenuBar:
    """The menus after ⚙, the strips in the emulator's order (AY2); greyed: not built."""
    built = {title: f"strip:{app}" for app, title in model.STRIPS.items()}

    def strips(*titles: str) -> tuple[Choice, ...]:
        return tuple(Choice(title, built.get(title, "")) for title in titles)

    return (
        (
            "File",
            (Choice("New", "new"), Choice("Open"), Choice("Save"), Choice("Reload", "reload")),
        ),
        (
            "Edit",
            (
                Choice("Undo/Redo"),
                Choice("Cut", "cut", rule=True),
                Choice("Copy", "copy"),
                Choice("Paste", "paste"),
                Choice("Select All", "select_all"),
                Choice("Delete Line", "delete"),
                Choice("Clear All Variables", "clear_variables", rule=True),
                Choice("Clear All", "new"),
            ),
        ),
        (
            "Insert",
            (
                Choice("Calculation Row", "row:calc"),
                Choice("Text Row", "row:text"),
                Choice("Geometry Link"),
                Choice(
                    "Strip(1)",
                    items=strips(
                        "Graph",
                        "Graph Editor",
                        "3D Graph",
                        "3D Graph Editor",
                        "Geometry",
                        "Spreadsheet",
                        "Stat Graph",
                        "Stat Editor",
                        "Notes",
                        "Main",
                    ),
                ),
                Choice(
                    "Strip(2)",
                    items=strips(
                        "Conics Graph",
                        "Conics Editor",
                        "DiffEqGraph",
                        "DiffEqGraph Editor",
                        "Financial",
                        "Probability",
                        "NumSolve",
                        "Sequence Editor",
                        "Verify",
                        "Picture Plot",
                    ),
                ),
                Choice("Add Strip Help"),
            ),
        ),
    )


class NotesView(BoxView):
    """The Notes window, which only a strip opens (UG p. 176): text of any length."""

    def __init__(self, host: ClassPadApp) -> None:
        edit = (Choice("Cut", "cut"), Choice("Copy", "copy"), Choice("Paste", "paste"))
        super().__init__(host, (("Edit", edit),))
        self.text = ""
        self.focus = NOTE
        self.part = ft.Column([self.body], expand=True)
        self._make_box()

    def _make_box(self) -> None:
        box = self.box(NOTE, self.text)
        box.multiline, box.min_lines, box.on_submit = True, 6, None  # Enter is a new line
        self.boxes = {NOTE: box}
        self.body.controls = [ft.Row([box])]

    def names(self) -> list[str]:
        return [NOTE]

    def tools(self) -> list[Tool]:
        return []

    def draw(self) -> None:
        self.draw_boxes()

    def exe(self) -> None:
        self._put(NOTE, self.text + "\n")
        self._focus()
        self.host.refresh()

    def menu(self, action: str) -> None:
        self.edit(action)
        self.host.refresh()

    def _typed(self, name: str, text: str | None) -> None:
        del name
        self.text = text or ""
        self.host.lesson_moved()

    def dump(self) -> dict[str, object]:
        return {"text": self.text} if self.text else {}

    async def load(self, raw: object) -> None:
        self.text = str(raw.get("text") or "") if isinstance(raw, dict) else ""
        self._make_box()
        self.host.refresh()


type StripView = (
    NotesView
    | NumSolveView
    | DiffEqView
    | VerifyView
    | ConicsView
    | SpreadsheetView
    | FinancialView
    | SequenceView
)
VIEWS: dict[str, Callable[[ClassPadApp], StripView]] = {
    model.NOTES: NotesView,
    "conics": ConicsView,
    "diffeq": DiffEqView,
    "financial": FinancialView,
    "numsolve": NumSolveView,
    "sequence": SequenceView,
    "spreadsheet": SpreadsheetView,
    "verify": VerifyView,
}


class EActivityView(BoxView):
    """eActivity in a `ClassPadApp`: its part of the screen, its menus and toolbar, and what its
    keys do; while a strip is open, all of these are the strip's application's."""

    def __init__(self, host: ClassPadApp) -> None:
        super().__init__(host, menu_bar())
        self.calculator = Calculator(host.main_calculator.engine, beside=host.main_calculator)
        self.own_menus = self.menus
        self.page = model.Page()
        self.focus = "0"
        self.working = False
        self.strip: StripView | None = None  # the application open
        self.strip_row: model.Row | None = None  # and the row it was opened from
        self.sheet = ft.Column([self.toolbar, self.body], spacing=4, expand=True)
        self.part = ft.Container(self.sheet, expand=True)
        self._make_boxes()

    # ---- the rows -------------------------------------------------------------------------------

    def names(self) -> list[str]:
        return [str(at) for at in range(len(self.page.rows))]

    def _make_boxes(self) -> None:
        self.boxes = {str(at): self._box(str(at), row) for at, row in enumerate(self.page.rows)}
        if self.focus not in self.boxes:
            self.focus = str(len(self.boxes) - 1)

    def _box(self, name: str, row: model.Row) -> ft.TextField:
        box = self.box(name, row.text)
        if row.kind == model.TEXT:  # wraps, with no outline: Enter still goes to the next row
            box.multiline, box.shift_enter = True, True
            box.border = ft.InputBorder.NONE
        elif row.kind == model.STRIP:
            box.hint_text = "Title"
        return box

    def label(self, name: str) -> str:
        return f"Row {int(name) + 1}"

    def strip_button(self, at: int) -> str:
        """A strip's button: `▶ Verify`, and `▶ Verify 2` for the page's second."""
        app = self.page.rows[at].app
        nth = sum(row.kind == model.STRIP and row.app == app for row in self.page.rows[: at + 1])
        return f"▶ {model.STRIPS[app]}" + (f" {nth}" if nth > 1 else "")

    @property
    def at(self) -> int:
        """The row the cursor is in."""
        return int(self.focus)

    @property
    def row(self) -> model.Row:
        return self.page.rows[self.at]

    def _focused(self, name: str) -> None:
        before = self.row.kind if self.at < len(self.page.rows) else ""
        super()._focused(name)
        if self.strip is None and self.row.kind != before:  # the toolbar says which kind it is
            self.host.refresh()

    def _typed(self, name: str, text: str | None) -> None:
        row = self.page.rows[int(name)]
        row.text, row.failed = text or "", False
        if row.result is not None:  # not this entry's any more
            row.result = None
            self.host.refresh()
        self.host.lesson_moved()

    def _go(self, at: int) -> None:
        self.focus = str(at)
        self._make_boxes()
        self._focus()
        self.host.refresh()

    # ---- drawing ------------------------------------------------------------------------------

    def tools(self) -> list[Tool]:
        from cassim.devices.classpad.ui.app import Tool  # noqa: PLC0415 (the app imports this)

        if self.strip is not None:
            # Its own way to Main would leave the strip open behind it
            found = [tool for tool in self.strip.tools() if tool.label != "Main"]
            return [*found, Tool(CLOSE_STRIP, self.close_strip, ft.Icons.CLOSE)]
        calc = self.row.kind == model.CALC
        return [
            Tool(
                "Change to a text row" if calc else "Change to a calculation row",
                self.convert,
                text="1+2" if calc else "Abc",
            ),
            Tool("Bold", self.bold, text="B"),
            Tool("Work out all", lambda: self.menu("reload"), ft.Icons.REFRESH),
            Tool("Main", lambda: self.host.show_app("main"), text="√α"),
        ]

    def draw(self) -> None:
        if self.strip is not None:
            self.strip.draw()
            self.strip.toolbar.visible = False  # its buttons are with ✕ in the strip's heading
            self._draw_strip()
            return
        self.part.content = self.sheet
        self.toolbar.visible = not self.host.device  # on the device, the toolbar shows tools()
        if not self.host.device:
            self.toolbar.controls = self._buttons()
        self.draw_boxes()
        rows: list[ft.Control] = []
        for name, row in zip(self.boxes, self.page.rows, strict=True):
            box = self.boxes[name]
            box.text_style = ft.TextStyle(weight=ft.FontWeight.BOLD if row.bold else None)
            line: list[ft.Control] = [box]
            if row.kind == model.STRIP:
                line.append(
                    ft.TextButton(
                        f"▶ {model.STRIPS[row.app]}",
                        tooltip="Open this strip",
                        on_click=lambda _, name=name: self.host.tap_tool(
                            self.strip_button(int(name))
                        ),
                        style=ft.ButtonStyle(
                            color=self.host.theme.screen_text,
                            side=ft.BorderSide(1, self.host.theme.chip_edge),
                            padding=ft.Padding.symmetric(horizontal=6),
                        ),
                    )
                )
            rows.append(ft.Row(line, spacing=4))
            if row.kind == model.CALC and row.result is not None:
                result = self.host.drawn_result(row.result)
                rows.append(ft.Row([result], alignment=ft.MainAxisAlignment.END))
        self.body.controls = rows

    def _buttons(self) -> list[ft.Control]:
        return [
            ft.OutlinedButton(
                content=t.label, icon=t.icon, on_click=lambda _, act=t.act: act and act()
            )
            for t in self.tools()
        ]

    def _draw_strip(self) -> None:
        assert self.strip is not None
        assert self.strip_row is not None
        title = self.strip_row.text.strip() or model.STRIPS[self.strip_row.app]
        heading: list[ft.Control] = [ft.Row([self.words(title)])]
        if not self.host.device:
            heading = [self.words(title), ft.Row(self._buttons(), spacing=6, wrap=True)]
        self.part.content = ft.Column([*heading, self.strip.part], spacing=2, expand=True)

    # ---- the strip open -------------------------------------------------------------------------

    async def open_strip(self, at: int) -> None:
        """A strip's button: its application opens with the strip's work."""
        self.close_strip()
        row = self.page.rows[at]
        if row.app in {GRAPH, GRAPH_EDITOR}:  # on the Graph & Table screen, not in this page
            self.focus = str(at)
            await self.host.graph_strip.open(row)
            return
        view = VIEWS[row.app](self.host)  # a new one: nothing of the last strip's shows in it
        view.calculator = self.calculator
        await view.load(row.data)
        self.focus = str(at)
        self.strip, self.strip_row = view, row
        self.menus, self.bar = view.menus, view.menu_model()
        self.host.refresh()

    def close_strip(self) -> None:
        """✕: the strip keeps its work, and the page is back."""
        if self.strip is None:
            return
        self._keep_strip()
        self.strip = self.strip_row = None
        self.menus, self.bar = self.own_menus, menu_bar()
        self.host.refresh()

    def _keep_strip(self) -> None:
        if self.strip is not None and self.strip_row is not None:
            self.strip_row.data = dict(self.strip.dump())

    # ---- keys ---------------------------------------------------------------------------------

    def press(self, key: kb.Key) -> bool:
        if self.strip is not None:
            if self.strip.press(key):
                return True
            if key.action == kb.ESC:
                self.close_strip()
                return True
            return False
        if key.action == kb.BACKSPACE and not self.row.text and len(self.page.rows) > 1:
            if self.row.kind != model.STRIP:  # an empty row goes; a strip by Delete Line
                self._go(self.page.delete(self.at))
            return True
        return super().press(key)

    def computer_key(self, name: str) -> bool:
        if self.strip is None:
            return False
        if self.strip.computer_key(name):
            return True
        if name == "Escape":
            self.close_strip()
            return True
        return False

    def close_window(self) -> bool:
        """Back: what is open over the strip, then the strip."""
        if self.strip is None:
            return False
        # Verify goes to Main from its own screen; here Back closes the strip
        if isinstance(self.strip, VerifyView) or not self.strip.close_window():
            self.close_strip()
        return True

    def exe(self) -> None:
        """EXE: a calculation worked out, and those below it down to the next text row; the
        cursor goes to the row after them. In a text row, a new one below it (check 7, BI3)."""
        if self.calculator.busy or self.working:
            return
        at, row = self.at, self.row
        if row.kind == model.TEXT:
            self._go(self.page.below(at, model.Row(model.TEXT)))
        elif row.kind == model.CALC and row.text.strip():
            self.host.page.run_task(self._work_out_boxed, at, self.page.block_end(at))
            self._go(self.page.after_block(at))
        else:
            if row.kind == model.STRIP and at == len(self.page.rows) - 1:
                self.page.below(at, model.Row())
            self._go(min(at + 1, len(self.page.rows) - 1))

    # ---- working out ----------------------------------------------------------------------------

    async def work_out(
        self,
        first: int = 0,
        end: int | None = None,
        *,
        boxed: bool = False,
        opening: bool = False,
    ) -> None:
        """The calculations from row `first` down to `end`. `boxed`, the first error opens a
        box and has the cursor (check 7, BI3); a page being opened leaves its row without a
        result."""
        if self.working:
            return
        host, self.working = self.host, True
        failure = None
        try:
            failure = await self.page.work_out(
                first, self.calculator, host.refresh, end, opening=opening
            )
        except asyncio.CancelledError:
            pass  # the rows not reached have no result
        finally:
            self.working = False
            host.refresh()
        if failure is None or not boxed:
            return
        row, error = failure
        host.shell.notice(gsolve.ERROR_TITLE, error)
        at = next((n for n, each in enumerate(self.page.rows) if each is row), None)
        if at is not None and self.strip is None:
            self._go(at)

    async def _work_out_boxed(self, first: int = 0, end: int | None = None) -> None:
        await self.work_out(first, end, boxed=True)

    async def reload(self) -> None:
        """On the way in: a document's calculations are worked out once, with what its strips
        stored and the lines of the Graph strip it had open last."""
        if self.calculator.busy:
            return
        if not self.page.defined:
            self.page.defined = True
            await self._define_kept(self.page)
        if self.page.unworked():
            await self.work_out(opening=True)

    async def _define_kept(self, page: model.Page) -> None:
        for name, text in page.stored.items():
            await self.calculator.evaluate(f"{text}⇒{name}", keep_ans=True)
        if page.graph is None:
            return
        try:
            kept = document.saved_graphs(page.graph.data, self.calculator.settings)
        except DocumentFileError:  # a strip that cannot be read
            return
        if kept.sliders:  # Dynamic Graph's letters
            self.calculator.session.store_numbers(dict(kept.sliders))
        for line in kept.graphs:
            if line.kind == SHADE:  # it defines nothing
                continue
            function = GraphFunction(line.name, kind=line.kind)
            for label, text in (
                (function.label, line.expression),
                (function.label2, line.expression2),
            ):
                if text:
                    await self.calculator.define_graph(label, text, function.variable)

    # ---- the menus ------------------------------------------------------------------------------

    def menu(self, action: str) -> None:
        if self.strip is not None:
            self.strip.menu(action)
            return
        name, _, what = action.partition(":")
        if name == "row":
            self._go(self.page.insert(self.at, model.Row(what)))
        elif name == "strip":
            at = self.page.insert(self.at, model.Row(model.STRIP, app=what))
            self._go(at)
            if self.row.kind == model.STRIP:  # not when the page is full
                self.host.page.run_task(self.open_strip, at)
        elif action == "new":
            self.host.shell.confirm(
                "New eActivity", "Clear every row of this page?", "Clear", self._new
            )
        elif action == "reload":
            if not self.calculator.busy:
                self.host.page.run_task(self._work_out_boxed)
        elif action == "clear_variables":
            self.host.edit_action(action)
        elif action == "select_all":
            box = self.boxes[self.focus]
            box.selection = ft.TextSelection(base_offset=0, extent_offset=len(box.value or ""))
            self._focus()
        elif action == "delete":
            self._go(self.page.delete(self.at))
        else:
            self.edit(action)
            self.host.refresh()

    async def _new(self) -> None:
        # the page's variables stay, as they do in the calculator
        self.page = model.Page(stored=self.page.stored, defined=True)
        self._go(0)

    def convert(self) -> None:
        self.page.convert(self.at)
        self._go(self.at)

    def bold(self) -> None:
        """B: a text row in bold, or not."""
        if self.row.kind == model.TEXT:
            self.row.bold = not self.row.bold
            self.host.refresh()

    # ---- a lesson open (`ui.tutorials`) --------------------------------------------------------

    def lesson_entry(self) -> str:
        return super().lesson_entry() if self.strip is None else self.strip.lesson_entry()

    def lesson_type(self, text: str) -> None:
        if self.strip is None:
            super().lesson_type(text)
        else:
            self.strip.lesson_type(text)

    def fill(self, name: str, text: str) -> None:
        if self.strip is None:
            super().fill(name, text)
        else:
            self.strip.fill(name, text)

    def lesson_taps(self) -> dict[str, Callable[[], object]]:
        """The strips' buttons, or those of the application open in one."""
        if self.strip is not None:
            return self.strip.lesson_taps()
        return {
            self.strip_button(at): lambda at=at: self.host.page.run_task(self.open_strip, at)
            for at, row in enumerate(self.page.rows)
            if row.kind == model.STRIP
        }

    # ---- the document ---------------------------------------------------------------------------

    def dump(self) -> dict[str, Any]:
        self._keep_strip()
        self.host.graph_strip.keep()
        return self.page.to_dict()

    async def load(self, raw: object) -> None:
        self.strip = self.strip_row = None
        self.menus, self.bar = self.own_menus, menu_bar()
        self.page = model.Page.from_dict(raw)
        self.focus = "0"
        self._make_boxes()
        self.host.refresh()
