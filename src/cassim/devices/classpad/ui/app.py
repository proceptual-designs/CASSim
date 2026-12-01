"""The ClassPad's Main application in Flet (SDD-16 section 4.3; slice 8e, first step).

The work area shows the history: each entry on the left and its result on the right, drawn as
maths. Clicking an entry brings it into the entry line to edit; EXE then calculates it and every
entry below it again. The status bar shows the Basic Format, `Alg Standard Real Rad`, and
tapping a word changes it. The CASSim and Doc menus are the shared ones (SDD-15).

Still to come in slice 8e: the soft keyboard, 2D input, the Action and Interactive menus, Save and
Open, the Computer, Tablet and Handheld views and the skin.
"""

from __future__ import annotations

import asyncio
import contextlib
from typing import TYPE_CHECKING

import flet as ft

from cassim.app import about
from cassim.app.appearance import Appearance, AppearanceDialog, appearance_dialog
from cassim.app.cassim_menu import AppMenu, fill_cassim_menu
from cassim.app.math_canvas import draw
from cassim.app.shell import BrowserOffers
from cassim.device.editor_ast import result_row
from cassim.device.engine import LocalEngine
from cassim.devices.classpad import HELP_PAGE
from cassim.devices.classpad.dialect import CLASSPAD
from cassim.devices.classpad.dialect import settings as basic_format
from cassim.devices.classpad.main import Calculator, MainArea, Pair

if TYPE_CHECKING:
    from collections.abc import Callable

    from cassim.app.shell import Shell
    from cassim.app.theme import Theme

MATHS_SIZE = 18  # the history's maths, in pixels per em
_STATUS_ITEMS = ("assistant", "format", "domain", "angle")  # the status bar's words, in order
_STATUS_TIPS = {
    "assistant": "Algebra mode (Assistant is not built yet)",
    "format": "Standard or Decimal: click to change",
    "domain": "Real or Complex: click to change",
    "angle": "Radian, Degree or Grad: click to change",
}


def _safe_update(control: ft.Control) -> None:
    with contextlib.suppress(RuntimeError, AssertionError):
        control.update()


class ClassPadApp:
    """The mounted ClassPad app: Main only, for now."""

    def __init__(self, shell: Shell) -> None:
        self.shell = shell
        self.page = shell.page
        self.appearance: Appearance = getattr(shell, "appearance", None) or Appearance()
        engine = shell.engine() if hasattr(shell, "engine") else None
        self.calculator = Calculator(engine or LocalEngine(CLASSPAD))
        self.area = MainArea()
        self.editing: int | None = None  # the history entry the entry line is changing
        self.busy = False  # an entry is on the engine
        self._build()

    @property
    def theme(self) -> Theme:
        return self.appearance.theme

    # ---- building ---------------------------------------------------------------------------

    def _build(self) -> None:
        self.cassim_menu = ft.SubmenuButton(content="CASSim")
        self.refresh_cassim_menu()
        later = "Saving ClassPad documents comes in a later step"
        self.doc_menu = ft.SubmenuButton(
            content="Doc",
            controls=[  # the shared sections (SDD-15 section 9.4); greyed until built
                ft.MenuItemButton(content="New", on_click=lambda _: self.new_document()),
                ft.MenuItemButton(content="Open…", disabled=True, tooltip=later),
                ft.MenuItemButton(content="Save", disabled=True, tooltip=later),
                ft.MenuItemButton(content="Save as…", disabled=True, tooltip=later),
                ft.Divider(height=1, thickness=1),
                ft.MenuItemButton(content="Import file…", disabled=True, tooltip=later),
                ft.MenuItemButton(content="Export file…", disabled=True, tooltip=later),
                ft.MenuItemButton(content="Share link…", disabled=True, tooltip=later),
            ],
        )
        self.status_words: dict[str, ft.Text] = {}
        self.status_bar = ft.Row(
            [self._status_item(item) for item in _STATUS_ITEMS], spacing=4, tight=True
        )
        self.history = ft.ListView(expand=True, spacing=6, padding=12, auto_scroll=True)
        self.entry = ft.TextField(
            hint_text="Type an entry, then EXE (Enter)",
            expand=True,
            dense=True,
            autofocus=True,
            on_submit=lambda _: self.execute(),
        )
        self.editing_label = ft.Text("", size=12, visible=False)
        self.stop_editing_button = ft.TextButton(
            "New entry", visible=False, on_click=lambda _: self.stop_editing()
        )
        self.exe_button = ft.FilledButton("EXE", on_click=lambda _: self.execute())
        self.cancel_button = ft.OutlinedButton(
            "Cancel", visible=False, on_click=lambda _: self.cancel()
        )
        self.screen = ft.Container(self.history, expand=True, border_radius=6)
        self.root = ft.Container(
            ft.Column(
                [
                    ft.Row([ft.MenuBar(controls=[self.cassim_menu, self.doc_menu])]),
                    self.screen,
                    ft.Row([self.editing_label, self.stop_editing_button], spacing=8),
                    ft.Row([self.entry, self.exe_button, self.cancel_button], spacing=8),
                    self.status_bar,
                ],
                spacing=6,
                expand=True,
            ),
            padding=8,
            expand=True,
        )

    def _status_item(self, item: str) -> ft.Control:
        word = ft.Text("", size=13, weight=ft.FontWeight.W_600)
        self.status_words[item] = word
        return ft.Container(
            word,
            padding=ft.Padding.symmetric(horizontal=8, vertical=3),
            border_radius=4,
            tooltip=_STATUS_TIPS[item],
            on_click=None if item == "assistant" else lambda _, item=item: self.toggle(item),
            ink=False,
        )

    # ---- the shell --------------------------------------------------------------------------

    async def start(self, **_options: object) -> None:
        self.page.title = f"{about.product_name()} ClassPad"
        self.page.padding = 0
        self.page.on_keyboard_event = None
        self.page.on_resize = None
        error = await self.shell.load_appearance()
        self.page.controls.clear()
        self.page.add(self.root)
        self.apply_theme()
        if error:
            self.shell.notice("Appearance", error)

    def unmount(self) -> None:
        self.page.controls.clear()

    @property
    def offers(self) -> BrowserOffers:
        return getattr(self.shell, "offers", None) or BrowserOffers()

    def refresh_cassim_menu(self) -> None:
        """The CASSim menu shared by every app (SDD-15 section 4). The views come with the skin."""
        facts = AppMenu(home=getattr(self.shell, "home", None) is not None, settings=False)
        fill_cassim_menu(self.cassim_menu, self.offers, facts, self.cassim_action, self.theme)

    def cassim_action(self, action: str) -> None:
        own: dict[str, Callable[[], object]] = {
            "home": self._home,
            "appearance": self.open_appearance,
        }
        if action in own:
            own[action]()
        else:
            self.shell.menu_action(action, HELP_PAGE)

    def _home(self) -> None:
        home = self.shell.home
        if home is not None:
            home()

    def open_appearance(self) -> AppearanceDialog:
        def save(appearance: Appearance) -> None:
            self.shell.save_appearance(appearance)
            self.apply_theme()

        return appearance_dialog(
            self.page, self.shell.appearance, save, on_preview=self.apply_theme
        )

    def apply_theme(self, appearance: Appearance | None = None) -> None:
        """Draw in the shared theme, or in `appearance` while the dialog previews it."""
        self.appearance = appearance or getattr(self.shell, "appearance", None) or self.appearance
        theme = self.theme
        self.page.bgcolor = theme.background
        self.page.theme_mode = self.appearance.mode
        self.screen.bgcolor = theme.screen
        self.editing_label.color = theme.panel_accent
        self.refresh_cassim_menu()
        self.refresh()
        _safe_update(self.page)

    # ---- drawing ------------------------------------------------------------------------------

    def refresh(self) -> None:
        """The history and the status bar, from the model."""
        theme = self.theme
        for item, word in zip(
            _STATUS_ITEMS, basic_format.status_words(self.calculator.settings), strict=True
        ):
            self.status_words[item].value = word
            self.status_words[item].color = theme.panel_text
        self.history.controls = [
            self._pair_row(index, pair) for index, pair in enumerate(self.area.pairs)
        ]
        busy = self.busy
        self.exe_button.disabled = busy
        self.cancel_button.visible = busy
        editing = self.editing is not None
        self.editing_label.visible = self.stop_editing_button.visible = editing
        if editing:
            self.editing_label.value = (
                f"Changing entry {(self.editing or 0) + 1}: EXE calculates it and those below"
            )
        _safe_update(self.root)

    def _pair_row(self, index: int, pair: Pair) -> ft.Control:
        theme = self.theme
        entry = ft.Container(
            ft.Text(pair.entry, size=15, color=theme.screen_text, selectable=False),
            on_click=lambda _, index=index: self.start_editing(index),
            tooltip="Click to change this entry",
            padding=ft.Padding.symmetric(vertical=2),
            bgcolor=theme.selection if index == self.editing else None,
            ink=False,
        )
        return ft.Column(
            [
                ft.Row([entry]),
                ft.Row([self._result(pair)], alignment=ft.MainAxisAlignment.END),
                ft.Divider(height=1, thickness=1, color=theme.chip_edge),
            ],
            spacing=2,
        )

    def _result(self, pair: Pair) -> ft.Control:
        theme = self.theme
        if pair.error is not None:
            return ft.Text(pair.error, size=15, color=theme.error, selectable=True)
        row = result_row(pair.text) if pair.text else None
        if row is None:  # text the shared tree does not read: shown as it is
            return ft.Text(pair.text, size=15, color=theme.screen_text, selectable=True)
        return ft.Container(draw(list(row), theme, MATHS_SIZE), tooltip=pair.text)

    # ---- actions ------------------------------------------------------------------------------

    def toggle(self, item: str) -> None:
        """A status bar word: the setting changes for the entries that follow."""
        self.calculator.settings = basic_format.toggled(self.calculator.settings, item)
        self.refresh()

    def start_editing(self, index: int) -> None:
        if self.busy:
            return
        self.editing = index
        self.entry.value = self.area.pairs[index].entry
        self.refresh()
        _safe_update(self.entry)

    def stop_editing(self) -> None:
        self.editing = None
        self.entry.value = ""
        self.refresh()
        _safe_update(self.entry)

    def execute(self) -> None:
        """EXE: calculate the entry line, or the entry being changed and those below it."""
        text = (self.entry.value or "").strip()
        if not text or self.busy:
            return
        self.busy = True
        self.refresh()
        self.page.run_task(self._execute, text, self.editing)

    async def _execute(self, text: str, editing: int | None) -> None:
        try:
            if editing is None:
                await self.area.submit(text, self.calculator)
            else:
                await self.area.edit(editing, text, self.calculator, lambda _at: self.refresh())
            self.entry.value = ""
            self.editing = None
        except asyncio.CancelledError:
            pass  # the entry stays in the entry line, as typed
        finally:
            self.busy = False
            self.refresh()
            _safe_update(self.entry)
            with contextlib.suppress(RuntimeError, AssertionError):
                await self.entry.focus()

    def cancel(self) -> None:
        async def stop() -> None:
            if not await self.calculator.cancel() and self.busy:
                self.shell.notice("Cancel", "This calculation cannot be stopped here.")

        self.page.run_task(stop)

    def new_document(self) -> None:
        """Doc > New: an empty history (the variables stay, as on the device's Clear All)."""
        if self.busy:
            return
        self.area.clear()
        self.editing = None
        self.entry.value = ""
        self.refresh()


def mount(shell: Shell) -> ClassPadApp:
    return ClassPadApp(shell)
