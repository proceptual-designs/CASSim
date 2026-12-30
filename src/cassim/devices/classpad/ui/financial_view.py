"""The Financial application's screen (UG ch. 11): a page per calculation, chosen from Calc(1)
or Calc(2) (or the Financial menu window shown while there are none), with ◀ and ▶ on the
toolbar to go between pages.

A page has three tabs: the calculation's boxes, Format (the page's own settings) and Help (a
line about the box the cursor is in, in CASSim's words). A box with a button is an
input/calculation box: the button works out its value from the others, and so does Solve
under the boxes while the cursor is in one (the device puts Solve on the status bar). EXE
moves to the next box. Edit has Delete Page, Clear Page and Clear All; ⚙ ▸ Financial Format
sets what a new page starts with.
"""

from __future__ import annotations

import contextlib
import datetime
from typing import TYPE_CHECKING

import flet as ft

from cassim.app.code_text import keep_cursor
from cassim.device.wizard import Field
from cassim.devices.classpad import financial as model
from cassim.devices.classpad import gsolve
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad.menus import CLEAR_ALL, Choice, MenuBar
from cassim.devices.classpad.statistics import number as typed_number
from cassim.devices.classpad.ui.statistics_view import computer_dialog

if TYPE_CHECKING:
    from collections.abc import Callable

    from cassim.devices.classpad.ui.app import ClassPadApp, Tool

TITLE = "Financial Format"
CALCULATION, FORMAT, HELP = "calc", "format", "help"
SOLVE = "Solve"  # under the boxes: works out the box the cursor is in


def menu_bar() -> tuple[tuple[str, tuple[Choice, ...]], ...]:
    """Edit, Calc(1) and Calc(2), after ⚙ (UG pp. 179-182); Edit's items as on the emulator
    (ClassPad check 5 AO1), none greyed. Cut, Copy, Paste and Delete act on the box the cursor
    is in: CASSim keeps no selection in a box, so they take its whole value [TBC]."""
    return (
        (
            "Edit",
            (
                Choice("Cut", "cut"),
                Choice("Copy", "copy"),
                Choice("Paste", "paste"),
                Choice("Delete", "erase"),
                Choice("Delete Page", "delete"),
                Choice("Clear Page", "clear"),
                Choice(CLEAR_ALL, "clear_all"),
            ),
        ),
        ("Calc(1)", tuple(_choice(kind) for kind in model.CALC_1)),
        ("Calc(2)", tuple(_choice(kind) for kind in model.CALC_2)),
    )


def _choice(kind: model.Kind) -> Choice:
    return Choice(kind.label, f"add:{kind.key}")


class FinancialView:
    """The Financial application in a `ClassPadApp`: its part of the screen, its menus and
    toolbar, and what its keys do."""

    def __init__(self, host: ClassPadApp) -> None:
        self.host = host
        self.calculator = host.calculator  # Main's, or in a strip the page's
        self.book = model.Book()
        self.tab = CALCULATION
        self.focus = ""  # the box the cursor is in
        self.message = ""  # the Help pane's message after a box needed was found empty
        self.helped = ""  # the Help line kept from the page before, until a box is selected
        self.clip = ""  # what Edit ▸ Cut or Copy took last
        self.last_help = ""  # the Help line of the box selected last
        self.boxes: dict[str, ft.TextField] = {}
        self.boxes_for: model.Page | None = None  # the page the boxes were made for
        self.body = ft.Column(spacing=2, scroll=ft.ScrollMode.AUTO, expand=True)
        self.toolbar = ft.Row(spacing=6, wrap=True)  # Computer view's buttons
        self.part = ft.Column([self.toolbar, self.body], spacing=4, expand=True)
        self.menus: list[ft.SubmenuButton] = []
        for label, choices in menu_bar():
            menu = ft.SubmenuButton(content=label, controls=host.menu_choices(choices, self.menu))
            menu.on_open = lambda _: host.menu_shown(1)
            menu.on_close = lambda _: host.menu_shown(-1)
            host.device_menus[menu] = label  # styled for the screen with the others
            self.menus.append(menu)

    # ---- drawing ------------------------------------------------------------------------------

    def tools(self) -> list[Tool]:
        """◀ and ▶ (greyed with no page that way), and Main."""
        from cassim.devices.classpad.ui.app import Tool  # noqa: PLC0415 (the app imports this)

        book = self.book
        before = book.pages and book.at > 0
        after = book.pages and book.at < len(book.pages) - 1
        return [
            Tool("Previous page", (lambda: self.step(-1)) if before else None, ft.Icons.ARROW_LEFT),
            Tool("Next page", (lambda: self.step(1)) if after else None, ft.Icons.ARROW_RIGHT),
            Tool("Main", lambda: self.host.show_app("main"), text="√α"),
        ]

    def draw(self) -> None:
        host = self.host
        theme = host.theme
        px = host.plan.px if host.device else (lambda size: size)
        size = px(13)
        page = self.book.page
        self.toolbar.visible = not host.device  # on the device, the toolbar shows tools()
        if not host.device:
            self.toolbar.controls = [
                ft.OutlinedButton(
                    content=tool.label,
                    icon=tool.icon,
                    disabled=tool.act is None,
                    on_click=lambda _, act=tool.act: act and act(),
                )
                for tool in self.tools()
            ]
        if page is None:
            self.body.controls = self._menu_window(size)
            return
        if self.boxes_for is not page:
            self._make_boxes(page)
        keyboard = host.keyboard_type()
        for box in self.boxes.values():
            box.keyboard_type = keyboard
            box.text_size, box.color = size, theme.screen_text
        tabs = ft.Row(
            [
                self._tab(page.calculation.label, CALCULATION, size),
                self._tab("Format", FORMAT, size),
                self._tab("Help", HELP, size),
            ],
            spacing=0,
        )
        where = ft.Text(
            f"{self.book.at + 1}/{len(self.book.pages)}", size=size, color=theme.screen_text
        )
        rows: list[ft.Control] = [
            ft.Row([tabs, where], alignment=ft.MainAxisAlignment.SPACE_BETWEEN)
        ]
        if self.tab == CALCULATION:
            rows += [self._row(box, size) for box in page.calculation.boxes]
            if self.focus and page.calculation.box(self.focus).solves:
                rows.append(
                    ft.TextButton(
                        "Solve",
                        on_click=lambda _: self.host.tap_tool(SOLVE),
                        style=ft.ButtonStyle(color=theme.screen_text),
                    )
                )
            if self.message:  # the device shows it in the Help pane, under the boxes
                rows.append(ft.Text(self.message, size=size, color=theme.screen_text))
        elif self.tab == FORMAT:
            rows += self._settings(page, size)
        else:
            rows.append(ft.Text(self.help_line(page), size=size, color=theme.screen_text))
        self.body.controls = rows

    def help_line(self, page: model.Page) -> str:
        """The Help tab: one line, for the box the cursor is in (ClassPad check 5 AO10), or
        the message after a box needed was found empty."""
        if self.message:
            return self.message
        if self.helped:  # another page's line, until a box here is selected (check 5 AO10)
            return self.helped
        names = [box.name for box in page.calculation.boxes]
        return _help(page.calculation.box(self.focus if self.focus in names else names[0]))

    def _menu_window(self, size: float) -> list[ft.Control]:
        """The Financial menu window, while there is no page: each calculation, to tap, then
        the Help and Format tabs, with nothing in them (ClassPad check 5 AO1)."""
        theme = self.host.theme
        found: list[ft.Control] = [ft.Text("Financial", size=size, color=theme.screen_text)]
        for kind in (*model.CALC_1, *model.CALC_2):
            found.append(
                ft.TextButton(
                    kind.label,
                    on_click=(
                        lambda _, key=kind.key: self.host.other_choice(f"add:{key}", self.menu)
                    ),
                    style=ft.ButtonStyle(color=theme.screen_text),
                )
            )
        found.append(
            ft.Row([self._tab("Help", HELP, size), self._tab("Format", FORMAT, size)], spacing=0)
        )
        return found

    def _tab(self, label: str, tab: str, size: float) -> ft.Control:
        theme = self.host.theme
        px = self.host.plan.px if self.host.device else (lambda value: value)
        return ft.Container(
            ft.Text(label, size=size, color=theme.screen_text),
            padding=ft.Padding.symmetric(horizontal=px(6), vertical=px(2)),
            border=ft.Border.all(1, theme.chip_edge),
            bgcolor=theme.screen if tab == self.tab else theme.chip_edge,
            on_click=lambda _: self.show_tab(tab),
        )

    def _row(self, box: model.Box, size: float) -> ft.Control:
        theme = self.host.theme
        width = size * 4.5
        if box.solves:
            label: ft.Control = ft.OutlinedButton(
                box.shown_label,
                on_click=lambda _, name=box.name: self.host.tap_tool(name),
                width=width,
                style=ft.ButtonStyle(
                    color=theme.screen_text, padding=ft.Padding.symmetric(horizontal=2)
                ),
            )
        else:
            label = ft.Container(
                ft.Text(box.shown_label, size=size, color=theme.screen_text),
                width=width,
                alignment=ft.Alignment.CENTER,
            )
        return ft.Row([label, self.boxes[box.name]], spacing=4)

    def _settings(self, page: model.Page, size: float) -> list[ft.Control]:
        theme = self.host.theme
        own = page.calculation.settings
        if not own:  # the device's pane is empty (ClassPad check 5 AO10)
            return []
        found: list[ft.Control] = []
        for name in own:  # each setting's choices, ● the one chosen (the device: a drop-down)
            found.append(ft.Text(model.SETTING_LABELS[name], size=size, color=theme.screen_text))
            found += [
                ft.TextButton(
                    f"{'●' if key == page.setting(name) else '○'} {text}",
                    on_click=lambda _, name=name, key=key: self._set(page, name, key),
                    style=ft.ButtonStyle(color=theme.screen_text),
                )
                for key, text in model.CHOICES[name]
            ]
        return found

    def _set(self, page: model.Page, name: str, value: str | None) -> None:
        if value:
            page.settings[name] = value
        self.host.refresh()

    def _make_boxes(self, page: model.Page) -> None:
        self.boxes = {}
        for box in page.calculation.boxes:
            field = ft.TextField(
                value=page.values.get(box.name, ""),
                dense=True,
                expand=True,
                content_padding=ft.Padding.symmetric(horizontal=4, vertical=2),
                on_focus=lambda _, name=box.name: self._focused(name),
                on_change=lambda event, name=box.name: self._typed(name, event.control.value),
                on_submit=lambda _: self.exe(),
                on_selection_change=keep_cursor,
            )
            self.boxes[box.name] = field
        self.boxes_for = page
        self.focus = page.calculation.boxes[0].name
        self.message = ""
        self.helped, self.last_help = self.last_help, _help(page.calculation.boxes[0])

    # ---- typing -------------------------------------------------------------------------------

    def _focused(self, name: str) -> None:
        if name != self.focus:
            self.focus = name
            self.message = self.helped = ""
            page = self.book.page
            if page is not None:
                self.last_help = _help(page.calculation.box(name))
            self.host.refresh()

    def _typed(self, name: str, text: str | None) -> None:
        page = self.book.page
        if page is not None:
            page.values[name] = text or ""
        self.message = ""
        self._told()

    def _put(self, name: str, text: str) -> None:
        page = self.book.page
        if page is None:
            return
        page.values[name] = text
        if name in self.boxes:
            self.boxes[name].value = text
        self._told()

    # ---- a lesson open (`ui.tutorials`) --------------------------------------------------------

    def _told(self) -> None:
        """A box changed: a lesson open sees whether a box it wants filled is done."""
        gate, page = self.host.gate, self.book.page
        if gate is not None and page is not None:
            gate.filled(dict(page.values))
            self.host.lesson_moved()

    def menu_model(self) -> MenuBar:
        return menu_bar()

    def lesson_entry(self) -> str:
        page = self.book.page
        return "" if page is None else page.values.get(self.focus, "")

    def lesson_type(self, text: str) -> None:
        self._put(self.focus, text)
        self.host.refresh()

    def fill(self, name: str, text: str) -> None:
        """A box given `text`, with the cursor in it (Show me, and Back's replay)."""
        page = self.book.page
        if page is None or name not in self.boxes:
            return
        self.tab = CALCULATION
        self._focused(name)
        self._put(name, text)
        self.host.refresh()

    def lesson_taps(self) -> dict[str, Callable[[], object]]:
        """The page's buttons: each box that works out its value, and Solve."""
        page = self.book.page
        if page is None:
            return {}
        found: dict[str, Callable[[], object]] = {
            box.name: lambda name=box.name: self.solve(name)
            for box in page.calculation.boxes
            if box.solves
        }
        found[SOLVE] = lambda: self.solve(self.focus)
        return found

    def close_window(self) -> bool:
        """Back (SDD-15 section 8.5): the Financial app opens no window over its page."""
        return False

    def press(self, key: kb.Key) -> bool:
        """A device key in the Financial app; False for one it leaves to the app."""
        page = self.book.page
        action = key.action
        if page is None or self.tab != CALCULATION or self.focus not in self.boxes:
            return action != kb.ESC  # nothing to type into: the keys do nothing (Esc: the app)
        if action in (kb.UP, kb.DOWN):
            self._step_focus(-1 if action == kb.UP else 1)
        elif action == kb.EXE:
            self.exe()
        elif action in (kb.BACKSPACE, kb.CLEAR):
            text = "" if action == kb.CLEAR else (page.values.get(self.focus, ""))[:-1]
            self._put(self.focus, text)
            self.host.refresh()
        elif not action:
            text = page.values.get(self.focus, "")
            typed, _ = kb.typed(text, len(text), len(text), key, ans=False)
            self._put(self.focus, typed)
            self.host.refresh()
            self._focus()
        else:
            return False
        return True

    def exe(self) -> None:
        """EXE: the cursor to the next box."""
        self._step_focus(1)

    def _step_focus(self, step: int) -> None:
        page = self.book.page
        if page is None:
            return
        names = [box.name for box in page.calculation.boxes]
        at = names.index(self.focus) if self.focus in names else 0
        self.focus = names[(at + step) % len(names)]
        self._focus()
        self.host.refresh()

    def _focus(self) -> None:
        box = self.boxes.get(self.focus)
        if box is not None:
            self.host.page.run_task(_focus, box)

    def computer_key(self, name: str) -> bool:
        """A computer's typing goes into the boxes."""
        del name
        return False

    # ---- menus and pages ----------------------------------------------------------------------

    def menu(self, action: str) -> None:
        verb, _, rest = action.partition(":")
        book = self.book
        if verb == "add":
            self.add(rest)
            return
        if verb in {"cut", "copy", "paste", "erase"}:
            self._edit(verb)
            return
        if verb == "clear_all":  # asks first, then the menu window (ClassPad check 5 AO11)
            self.host.confirm(CLEAR_ALL, "Are you sure?", self.clear_all)
            return
        if verb == "delete":  # the next page shows, or the menu window after the only one
            book.delete()
        elif verb == "clear" and book.page is not None:
            book.page.clear()
        self.boxes_for = None
        self.host.refresh()

    def _edit(self, verb: str) -> None:
        """Edit ▸ Cut, Copy, Paste or Delete, on the box the cursor is in."""
        page = self.book.page
        if page is None or self.tab != CALCULATION or self.focus not in self.boxes:
            return
        text = page.values.get(self.focus, "")
        if verb in {"cut", "copy"}:
            self.clip = text
            self.host.shell.copy(text)
        if verb == "paste":
            text += self.clip
        elif verb == "erase":
            text = text[:-1]
        elif verb == "cut":
            text = ""
        self._put(self.focus, text)
        self.host.refresh()

    def clear_all(self) -> None:
        """Edit ▸ Clear All, once asked: every page goes and the menu window shows."""
        self.book.clear_all()
        self.boxes_for = None
        self.host.refresh()

    def add(self, kind: str) -> None:
        """A calculation's new page, after the one shown."""
        self.book.add(kind)
        self.tab = CALCULATION
        self.boxes_for = None
        self.host.refresh()

    def step(self, by: int) -> None:
        if self.book.step(by):
            self.boxes_for = None
            self.host.refresh()

    def show_tab(self, tab: str) -> None:
        self.tab = tab
        self.host.refresh()

    # ---- working out ----------------------------------------------------------------------------

    def solve(self, name: str) -> None:
        """A box's button (or Solve): its value worked out from the others."""
        if self.calculator.busy:
            return
        self.host.page.run_task(self.work_out, name)

    async def work_out(self, name: str) -> bool:
        """`name` worked out and put in its box; False if it cannot be. A box it needs left
        empty is said in the Help pane, `Undefined` or `Error` goes in the box, and any other
        error is a dialog (ClassPad check 5 AO5, AO9)."""
        page = self.book.page
        if page is None:
            return False
        self.focus, self.message = name, ""
        values: dict[str, model.Value] = {}
        try:
            for box in page.calculation.boxes:
                if box.name != name:
                    values[box.name] = await self._value(page, box)
            answer = model.solve(page, name, values)
            text = self._shown(answer)
            others = model.with_answer(page, name, answer, values)
        except model.FinanceError as error:
            message = str(error)
            if message in model.IN_BOX:
                self._put(name, message)
            elif message == model.REQUIRED:
                self.message = message
            else:
                self.host.shell.notice(gsolve.ERROR_TITLE, message)
            self.host.refresh()
            return False
        self._put(name, text)
        for other, value in others.items():
            self._put(other, model.shown(value))
        self.host.refresh()
        return True

    def _shown(self, answer: model.Answer) -> str:
        if isinstance(answer, datetime.date):
            return model.show_date(answer, self.book.defaults[model.DATE_FORMAT])
        return model.shown(answer)

    async def _value(self, page: model.Page, box: model.Box) -> model.Value:
        """A box's value, INVALID if it holds something that is not one: an error only if the
        calculation needs that box."""
        try:
            return await self._read(page, box)
        except model.FinanceError:
            return model.INVALID

    async def _read(self, page: model.Page, box: model.Box) -> model.Value:
        """A box's value: a number, a list of flows or a date; None if it is empty."""
        text = page.values.get(box.name, "").strip()
        if not text:
            return None
        if box.holds == "date":
            return model.parse_date(text, self.book.defaults[model.DATE_FORMAT])
        if box.holds == "list":
            return await self._flows(text)
        value = typed_number(text)
        if value is not None:
            return float(value)
        result = await self.calculator.evaluate(f"approx({text})", keep_ans=True)
        found = None if result.error else typed_number(result.full or result.text)
        if found is None:
            raise model.FinanceError(model.ERROR)
        return float(found)

    async def _flows(self, text: str) -> list[float]:
        """Cash: a list typed (`{-1000,500,600}`) or a list's name (`list1`)."""
        result = await self.calculator.evaluate(f"approx({text})", keep_ans=True)
        shown = (result.full or result.text or "").strip()
        if result.error or not (shown.startswith("{") and shown.endswith("}")):
            raise model.FinanceError(model.ERROR)
        found: list[float] = []
        for item in shown[1:-1].split(","):
            value = typed_number(item.strip())
            if value is None:
                raise model.FinanceError(model.ERROR)
            found.append(float(value))
        if not found:
            raise model.FinanceError(model.ERROR)
        return found

    # ---- Financial Format -----------------------------------------------------------------------

    def open_format(self) -> object:
        """⚙ ▸ Financial Format: what a new page starts with (UG p. 39)."""
        defaults = self.book.defaults
        fields = tuple(
            Field(name, model.SETTING_LABELS[name], defaults[name], model.CHOICES[name])
            for name in model.DEFAULTS
        )

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            def use() -> None:
                for name in model.DEFAULTS:
                    if values.get(name) in {k for k, _ in model.CHOICES[name]}:
                        defaults[name] = values[name]
                self.host.refresh()

            return use

        if self.host.device:
            return self.host.open_screen(
                TITLE, fields, check, elsewhere=lambda _: self.open_format()
            )
        return computer_dialog(self.host, TITLE, fields, check)

    # ---- the document ---------------------------------------------------------------------------

    def dump(self) -> dict[str, object]:
        return self.book.to_dict() if self.book.pages or self._changed_defaults() else {}

    def _changed_defaults(self) -> bool:
        return self.book.defaults != model.DEFAULTS

    async def load(self, raw: object) -> None:
        self.book = model.Book.from_dict(raw)
        self.boxes_for = None
        self.tab = CALCULATION
        self.host.refresh()


def _help(box: model.Box) -> str:
    return f"{box.shown_label}: {box.help}"


async def _focus(box: ft.TextField) -> None:
    """The cursor into `box`, at the end of its text."""
    with contextlib.suppress(RuntimeError, AssertionError):  # not on a page (a test)
        await box.focus()
        end = len(box.value or "")
        box.selection = ft.TextSelection(base_offset=end, extent_offset=end)
        box.update()
