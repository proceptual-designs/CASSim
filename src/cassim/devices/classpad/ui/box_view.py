"""What the applications made of text boxes share (NumSolve, DiffEq-Graph, Conics): the boxes by
name, the device's keys typed into the one with the cursor, the Edit menu and a lesson's typing.
"""

from __future__ import annotations

import contextlib
import math
from typing import TYPE_CHECKING

import flet as ft

from cassim.app.code_text import keep_cursor
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad import statistics as stats

if TYPE_CHECKING:
    from collections.abc import Callable

    from cassim.devices.classpad.menus import MenuBar
    from cassim.devices.classpad.ui.app import ClassPadApp

INVALID = "Invalid Data Type"


class BoxView:
    """An application of boxes in a `ClassPadApp`. A subclass gives its boxes' `names` in order,
    keeps what is typed (`_typed`), and says what EXE and its menus do."""

    def __init__(self, host: ClassPadApp, bar: MenuBar) -> None:
        self.host = host
        self.calculator = host.calculator  # Main's, or in a strip the page's
        self.bar = bar
        self.focus = ""  # the box the cursor is in
        self.clip = ""  # what Edit ▸ Cut or Copy took last
        self.boxes: dict[str, ft.TextField] = {}
        self.toolbar = ft.Row(spacing=6, wrap=True)  # Computer view's buttons
        self.body = ft.Column(spacing=2, scroll=ft.ScrollMode.AUTO, expand=True)
        self.menus: list[ft.SubmenuButton] = []
        self._make_menus(bar)

    def _make_menus(self, bar: MenuBar) -> None:
        host = self.host
        for label, choices in bar:
            menu = ft.SubmenuButton(content=label, controls=host.menu_choices(choices, self.menu))
            menu.on_open = lambda _: host.menu_shown(1)
            menu.on_close = lambda _: host.menu_shown(-1)
            host.device_menus[menu] = label  # styled for the screen with the others
            self.menus.append(menu)

    # ---- the application's own ------------------------------------------------------------------

    def names(self) -> list[str]:
        """The boxes shown, in order."""
        raise NotImplementedError

    def exe(self) -> None:
        """EXE in a box."""
        raise NotImplementedError

    def menu(self, action: str) -> None:
        """A menu item chosen."""
        raise NotImplementedError

    def _typed(self, name: str, text: str | None) -> None:
        """A box's text changed."""
        raise NotImplementedError

    def label(self, name: str) -> str:
        """What a lesson calls a box: the letter in front of it on the screen."""
        return name.removeprefix("=")

    # ---- the boxes ------------------------------------------------------------------------------

    def box(self, name: str, text: str) -> ft.TextField:
        return ft.TextField(
            value=text,
            dense=True,
            expand=True,
            content_padding=ft.Padding.symmetric(horizontal=4, vertical=2),
            on_focus=lambda _: self._focused(name),
            on_change=lambda event: self._changed(name, event.control.value),
            on_submit=lambda _: self.exe(),
            on_selection_change=keep_cursor,
        )

    def text_size(self) -> float:
        return self.host.plan.px(13) if self.host.device else 13

    def draw_boxes(self) -> None:
        """The boxes in the theme's colour, with the on-screen keyboard the view needs."""
        keyboard = self.host.keyboard_type()
        for box in self.boxes.values():
            box.keyboard_type = keyboard
            box.text_size, box.color = self.text_size(), self.host.theme.screen_text

    def words(self, text: str) -> ft.Text:
        return ft.Text(text, size=self.text_size(), color=self.host.theme.screen_text)

    def _focused(self, name: str) -> None:
        self.focus = name

    def _put(self, name: str, text: str) -> None:
        self.boxes[name].value = text
        self._changed(name, text)

    def _changed(self, name: str, text: str | None) -> None:
        """A box typed in: a lesson open sees whether a box it wants filled is done."""
        self._typed(name, text)
        gate = self.host.gate
        if gate is not None:
            gate.filled({self.label(each): box.value or "" for each, box in self.boxes.items()})
            self.host.lesson_moved()

    def _step_focus(self, step: int) -> None:
        names = self.names()
        at = names.index(self.focus) if self.focus in names else 0
        self.focus = names[(at + step) % len(names)]
        self._focus()
        self.host.refresh()

    def _focus(self) -> None:
        self.host.page.run_task(focus_box, self.boxes[self.focus])

    def press(self, key: kb.Key) -> bool:
        """A device key typed into the box; False for one it leaves to the app."""
        action = key.action
        text = self.boxes[self.focus].value or ""
        if action in (kb.UP, kb.DOWN):
            self._step_focus(-1 if action == kb.UP else 1)
        elif action == kb.EXE:
            self.exe()
        elif action in (kb.BACKSPACE, kb.CLEAR):
            self._put(self.focus, "" if action == kb.CLEAR else text[:-1])
            self.host.refresh()
        elif not action:
            if text == "0" and key.label.isdecimal():
                text = ""  # a number typed over the 0 a box starts with
            typed, _ = kb.typed(text, len(text), len(text), key, ans=False)
            self._put(self.focus, typed)
            self.host.refresh()
            self._focus()
        else:
            return False
        return True

    def edit(self, action: str) -> None:
        """Edit ▸ Cut, Copy and Paste, on the box with the cursor."""
        if self.focus not in self.boxes:
            return
        text = self.boxes[self.focus].value or ""
        if action in {"cut", "copy"}:
            self.clip = text
            self.host.shell.copy(text)
        if action in {"cut", "paste"}:
            self._put(self.focus, "" if action == "cut" else text + self.clip)

    async def number(self, text: str) -> float | None:
        """A box's number: typed (`2.5`, `1/3`) or an expression the engine works out; None for
        anything else, or one that is not finite."""
        text = text.strip()
        value = stats.number(text) if text else None
        if value is None and text:
            result = await self.calculator.evaluate(f"approx({text})", keep_ans=True)
            value = None if result.error else stats.number(result.full or result.text)
        with contextlib.suppress(OverflowError):
            if value is not None and math.isfinite(value):
                return float(value)
        return None

    # ---- a computer's keys, Back, and a lesson open (`ui.tutorials`) --------------------------

    def computer_key(self, name: str) -> bool:
        """A computer's typing goes into the boxes."""
        del name
        return False

    def close_window(self) -> bool:
        """Back (SDD-15 section 8.5): False when no window is open over this one."""
        return False

    def menu_model(self) -> MenuBar:
        return self.bar

    def lesson_entry(self) -> str:
        return self.boxes[self.focus].value or "" if self.focus in self.boxes else ""

    def lesson_type(self, text: str) -> None:
        if self.focus in self.boxes:
            self._put(self.focus, text)
            self.host.refresh()

    def fill(self, name: str, text: str) -> None:
        found = next((each for each in self.boxes if name in (each, self.label(each))), None)
        if found is not None:
            self.focus = found
            self.lesson_type(text)

    def lesson_plot(self) -> str:
        """The kind of graph drawn, for a lesson's check ("" with none)."""
        return ""

    def lesson_readout(self) -> str:
        """The line at the foot of the graph ("" with none)."""
        return ""

    def lesson_taps(self) -> dict[str, Callable[[], object]]:
        """The buttons on the screen besides the toolbar's."""
        return {}


async def focus_box(box: ft.TextField) -> None:
    """The cursor into `box`, at the end of its text."""
    with contextlib.suppress(RuntimeError, AssertionError):  # not on a page (a test)
        await box.focus()
        end = len(box.value or "")
        start = 0 if box.value == "0" else end  # typing replaces the 0 a box starts with
        box.selection = ft.TextSelection(base_offset=start, extent_offset=end)
        box.update()
