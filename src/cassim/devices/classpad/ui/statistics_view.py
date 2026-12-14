"""The Statistics application's screen: the Stat Editor and Calc's dialogs (slice 8f).

The editor's columns are drawn as a grid of cells, the name row at the top and `Cal▶` at the
foot, with the edit line under them (user's guide pp. 128-130). A cell's text is sent to the
engine with its column, `{…}⇒list1`, leaving Main's `ans` alone; what the engine gives back is
what the column shows. Calc's commands open `Set Calculation` (a dialog on the screen, or
Computer view's own) and show `Stat Calculation` with the results (`statistics.Report`).

Graphs (SetGraph, the draw button) are the next slice: their items are greyed.
"""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING

import flet as ft

from cassim.devices.classpad import gsolve
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad import statistics as model
from cassim.devices.classpad.statistics import CAL, NAME, SHOWN

if TYPE_CHECKING:
    from collections.abc import Callable

    from cassim.devices.classpad.ui.app import ClassPadApp, Tool

ROWS = 8  # data rows drawn at least: the rest scroll
NUMBER_WIDTH = 26  # px: the row numbers' column


class StatisticsView:
    """The Statistics application in a `ClassPadApp`: its part of the screen, its menus and
    toolbar, and what its keys do."""

    def __init__(self, host: ClassPadApp) -> None:
        self.host = host
        self.editor = model.StatEditor()
        self.report: model.Report | None = None  # Stat Calculation, open on the screen
        self.grid = ft.Column(spacing=0, scroll=ft.ScrollMode.AUTO, expand=True)
        self.cal_row = ft.Row(spacing=0)
        self.prompt = ft.Text("", width=56, no_wrap=True)
        self.line = ft.TextField(
            dense=True,
            expand=True,
            content_padding=ft.Padding.symmetric(horizontal=6, vertical=4),
            on_submit=lambda _: self.exe(),
        )
        self.report_box = ft.Container(visible=False, expand=True)
        self.toolbar = ft.Row(spacing=6, wrap=True)  # Computer view's buttons
        self.edit_row = ft.Row([self.prompt, self.line], spacing=4)
        self.part = ft.Column(
            [
                self.toolbar,
                ft.Stack(
                    [
                        ft.Column([self.grid, self.cal_row, self.edit_row], spacing=2, expand=True),
                        self.report_box,
                    ],
                    expand=True,
                ),
            ],
            spacing=4,
            expand=True,
        )
        self.menus: list[ft.SubmenuButton] = []
        for label, choices in model.MENUS:
            menu = ft.SubmenuButton(content=label, controls=host.menu_choices(choices, self.menu))
            menu.on_open = lambda _: host.menu_shown(1)
            menu.on_close = lambda _: host.menu_shown(-1)
            host.device_menus[menu] = label  # styled for the screen with the others
            self.menus.append(menu)
        self._load_line()

    # ---- drawing ------------------------------------------------------------------------------

    def tools(self) -> list[Tool]:
        """The Stat Editor's toolbar, in the device's order (UG p. 128): the graph buttons are
        the next slice, greyed."""
        from cassim.devices.classpad.ui.app import Tool  # noqa: PLC0415 (the app imports this)

        return [
            Tool("Draw stat graph (not built yet)", None, ft.Icons.SCATTER_PLOT),
            Tool("Graph Editor", lambda: self.host.show_app("graph"), ft.Icons.LIST_ALT),
            Tool("Main", lambda: self.host.show_app("main"), text="√α"),
            Tool("Set StatGraphs (not built yet)", None, ft.Icons.TUNE),
        ]

    def draw(self) -> None:
        """The grid, the Cal row and the edit line, for the columns shown."""
        host, editor = self.host, self.editor
        theme = host.theme
        px = host.plan.px if host.device else (lambda size: size)
        width, height, size = px(74), px(22), px(13)
        shown = range(editor.first, min(editor.first + SHOWN, len(editor.names)))
        longest = max((len(editor.column_items(editor.names[c])) for c in shown), default=0)

        def cell(text: str, column: int, row: int, *, head: bool = False) -> ft.Control:
            chosen = column == editor.column and row == editor.row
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
                on_click=lambda _, c=column, r=row: self.tap(c, r),
            )

        def number(text: str) -> ft.Control:
            return ft.Container(
                ft.Text(text, size=px(11), color=theme.screen_text),
                width=px(NUMBER_WIDTH),
                height=height,
                alignment=ft.Alignment.CENTER_RIGHT,
                padding=ft.Padding.only(right=3),
            )

        rows: list[ft.Control] = [
            ft.Row(
                [number(""), *(cell(editor.names[c], c, NAME, head=True) for c in shown)],
                spacing=0,
            )
        ]
        for row in range(max(ROWS, longest + 1)):
            items = [cell(_short(_item(editor, editor.names[c], row)), c, row) for c in shown]
            rows.append(ft.Row([number(str(row + 1)), *items], spacing=0))
        self.grid.controls = rows
        self.cal_row.controls = [
            number(""),
            *(cell(_cal_text(editor, editor.names[c]), c, CAL) for c in shown),
        ]
        self.prompt.value = editor.prompt()
        self.prompt.size = size
        self.prompt.color = theme.screen_text if host.device else theme.panel_text
        self.line.text_size = size
        self.toolbar.visible = not host.device
        if not host.device:
            self.toolbar.controls = [
                ft.OutlinedButton(
                    tool.label,
                    on_click=lambda _, t=tool: t.act and t.act(),
                    disabled=tool.act is None,
                )
                for tool in self.tools()
            ]
        self._draw_report()

    def _draw_report(self) -> None:
        """Stat Calculation on the device's screen: the command, a model's formula, the rows,
        and OK (UG p. 134)."""
        report = self.report
        box = self.report_box
        box.visible = report is not None and self.host.device
        if report is None or not self.host.device:
            return
        theme, px = self.host.theme, self.host.plan.px
        lines: list[ft.Control] = [ft.Text(report.command, size=px(13), color=theme.screen_text)]
        if report.formula:
            lines.append(ft.Text(report.formula, size=px(13), color=theme.screen_text))
        lines += [
            ft.Text(f"{label} ={value}", size=px(13), color=theme.screen_text)
            for label, value in report.rows
        ]
        box.content = ft.Container(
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
                                "OK",
                                on_click=lambda _: self.close_report(),
                                style=ft.ButtonStyle(color=theme.screen_text),
                            )
                        ],
                        alignment=ft.MainAxisAlignment.CENTER,
                    ),
                ],
                spacing=4,
            ),
            bgcolor=theme.screen,
            border=ft.Border.all(1, theme.screen_text),
            padding=px(4),
            margin=ft.Margin.symmetric(horizontal=px(12), vertical=px(8)),
        )

    # ---- the cursor and the edit line ------------------------------------------------------------

    def tap(self, column: int, row: int) -> None:
        self.editor.select(column, row)
        self._load_line()
        self.host.refresh()
        self.host.page.run_task(self._focus)

    def move(self, *, down: int = 0, across: int = 0) -> None:
        self.editor.move(down=down, across=across)
        self._load_line()
        self.host.refresh()

    def _load_line(self) -> None:
        self.line.value = self.editor.current_text()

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
        steps = {kb.UP: (-1, 0), kb.DOWN: (1, 0), kb.LEFT: (0, -1), kb.RIGHT: (0, 1)}
        action = key.action
        if action in steps:
            down, across = steps[action]
            self.move(down=down, across=across)
        elif action == kb.EXE:
            self.exe()
        elif action == kb.BACKSPACE:
            text = self.line.value or ""
            self.line.value = text[:-1]
            self.host.refresh()
        elif action == kb.CLEAR:
            self.line.value = ""
            self.host.refresh()
        elif action and action not in (kb.COPY, kb.PASTE, kb.CAPS):
            return False
        elif not action:
            text = self.line.value or ""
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
        steps = {"Arrow Up": (-1, 0), "Arrow Down": (1, 0)}
        if name in steps:
            self.move(down=steps[name][0])
            return True
        return False

    # ---- EXE: a cell, a list's name, or the Cal row --------------------------------------------

    def exe(self) -> None:
        if self.report is not None:
            self.close_report()
            return
        if self.host.calculator.busy:
            return
        self.host.page.run_task(self._exe, (self.line.value or "").strip())

    async def _exe(self, text: str) -> None:
        editor = self.editor
        if editor.row == NAME:
            await self.open_list(text)
        elif editor.row == CAL:
            await self._cal(text)
        elif text:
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
        result = await self.host.calculator.evaluate(
            f"{model.list_text(items)}⇒{name}", keep_ans=True
        )
        stored = None if result.error else model.items_of(result.text)
        if stored is None:
            self.host.shell.notice(gsolve.ERROR_TITLE, result.error or "Invalid data type")
            return False
        self.editor.items[name] = stored
        return True

    async def open_list(self, name: str) -> None:
        """A name typed in a name cell: that list in the column, its items if it has any."""
        problem = self.editor.rename(name)
        if problem is not None:
            self.host.shell.notice(gsolve.ERROR_TITLE, problem)
            return
        await self._read(name)

    async def _read(self, name: str) -> None:
        result = await self.host.calculator.evaluate(name, keep_ans=True)
        found = None if result.error else model.items_of(result.text)
        self.editor.items[name] = found or []

    async def _cal(self, formula: str) -> None:
        """`Cal=`: the column becomes the formula's list, its old items lost (p. 129)."""
        editor = self.editor
        if not formula:
            editor.formulas.pop(editor.name, None)
            return
        result = await self.host.calculator.evaluate(formula, keep_ans=True)
        items = None if result.error else model.items_of(result.text)
        if items is None:
            self.host.shell.notice(gsolve.ERROR_TITLE, result.error or "Invalid data type")
            return
        if await self._store(editor.name, items):
            editor.formulas[editor.name] = formula

    async def reload(self) -> None:
        """Every column read again from the engine (the app shown, a document opened)."""
        for name in self.editor.names:
            await self._read(name)
        self._load_line()
        self.host.refresh()

    # ---- the menus ------------------------------------------------------------------------------

    def menu(self, action: str) -> None:
        """An Edit, Calc or SetGraph item."""
        if action.startswith("calc:"):
            self.open_calc(action.removeprefix("calc:"))
        elif action == "disp_stat":
            if self.editor.last is not None:
                self.show_report(self.editor.last)
        elif not self.host.calculator.busy:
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
            await self.host.calculator.evaluate(f"DelVar {','.join(model.LISTS)}", keep_ans=True)
            self.editor = model.StatEditor(last=editor.last)
        else:
            await self._change_column(action)
        self._load_line()
        self.host.refresh()

    async def _change_column(self, action: str) -> None:
        """Sort, Delete and Insert Cell: the selected column changed and stored."""
        editor = self.editor
        name = editor.name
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
        elif action == "delete_column":
            await self._store(name, [])
        elif action == "delete_list":
            await self.host.calculator.evaluate(f"DelVar {name}", keep_ans=True)
            editor.items[name] = []

    def _close_list(self) -> None:
        """Edit ▸ Close List: the column goes from view; the list is kept (p. 129). The device
        leaves an empty column for a name (to check, AG5): here a default name comes back."""
        editor = self.editor
        spare = next((n for n in model.LISTS if n not in editor.names), None)
        if spare is None:
            return
        editor.names[editor.column] = spare
        editor.row = NAME
        self.host.page.run_task(self._read, spare)

    # ---- Calc -----------------------------------------------------------------------------------

    def open_calc(self, command: str) -> object:
        """Set Calculation for `command` (p. 134): OK works it out and shows the results."""
        fields = model.calc_fields(self.editor, command)

        def check(values: dict[str, str]) -> str | Callable[[], object]:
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
        boxes = {
            f.name: ft.Dropdown(
                label=f.label,
                value=f.default,
                options=[ft.DropdownOption(key=k, text=t) for k, t in f.choices],
                dense=True,
            )
            for f in fields
        }
        problem = ft.Text("", color=self.host.theme.error)

        def ok(_: object) -> None:
            done = check({name: box.value or "" for name, box in boxes.items()})
            if isinstance(done, str):
                problem.value = done
                problem.update()
                return
            self.host.page.pop_dialog()
            done()

        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(f"{model.SET_TITLE}: {command}"),
            content=ft.Column([*boxes.values(), problem], tight=True, spacing=8),
            actions=[
                ft.TextButton("Cancel", on_click=lambda _: self.host.page.pop_dialog()),
                ft.TextButton("OK", on_click=ok),
            ],
        )
        self.host.page.show_dialog(dialog)
        return dialog

    def _calculated(self, report: model.Report, values: dict[str, str]) -> None:
        line = values.get("copy", "Off")
        if report.equation and line != "Off":
            self.host.copy_formula(line, report.equation)
        self.show_report(report)

    def show_report(self, report: model.Report) -> None:
        """Stat Calculation: on the device's screen, or Computer view's dialog."""
        self.report = report
        if self.host.device:
            self.host.refresh()
            return
        lines: list[ft.Control] = [ft.Text(report.command, weight=ft.FontWeight.W_600)]
        if report.formula:
            lines.append(ft.Text(report.formula))
        lines += [ft.Text(f"{label} ={value}", selectable=True) for label, value in report.rows]
        dialog = ft.AlertDialog(
            title=ft.Text(model.TITLE),
            content=ft.Column(lines, tight=True, spacing=4, scroll=ft.ScrollMode.AUTO),
            actions=[ft.TextButton("OK", on_click=lambda _: self.close_report())],
            on_dismiss=lambda _: self._forget_report(),
        )
        self.host.page.show_dialog(dialog)

    def close_report(self) -> None:
        if self.report is not None and not self.host.device:
            self.host.page.pop_dialog()
        self._forget_report()
        self.host.refresh()

    def _forget_report(self) -> None:
        self.report = None

    # ---- the document ---------------------------------------------------------------------------

    def dump(self) -> dict[str, object]:
        """What the document keeps: the columns' names, each list's items, the Cal formulas."""
        editor = self.editor
        lists = {name: items for name, items in editor.items.items() if items}
        kept: dict[str, object] = {}
        if editor.names != list(model.LISTS):
            kept["columns"] = list(editor.names)
        if lists:
            kept["lists"] = lists
        if editor.formulas:
            kept["formulas"] = dict(editor.formulas)
        return kept

    async def load(self, kept: dict[str, object]) -> None:
        """A document's lists stored on the engine again, and its columns shown."""
        self.editor = editor = model.StatEditor()
        columns = kept.get("columns")
        if isinstance(columns, list) and all(isinstance(n, str) for n in columns) and columns:
            editor.names = list(columns)
        formulas = kept.get("formulas")
        if isinstance(formulas, dict):
            editor.formulas = {k: v for k, v in formulas.items() if isinstance(v, str)}
        lists = kept.get("lists")
        if isinstance(lists, dict):
            for name, items in lists.items():
                if isinstance(items, list) and all(isinstance(i, str) for i in items):
                    await self._store(name, items)
        await self.reload()


def _item(editor: model.StatEditor, name: str, row: int) -> str:
    items = editor.column_items(name)
    return items[row] if row < len(items) else ""


def _short(text: str, room: int = 6) -> str:
    """A cell shows about six characters (How Do I p. 145)."""
    return text if len(text) <= room else text[: room - 1] + "…"


def _cal_text(editor: model.StatEditor, name: str) -> str:
    """The Cal row: `Cal▶`, or the formula in quotes cut short (How Do I p. 141)."""
    formula = editor.formulas.get(name)
    return "Cal▶" if formula is None else _short(f'"{formula}', 6)
