"""The Program Editor page drawn: a text box, the same lines in colour over it, and brackets beside
the blocks (`pages/program`, SDD-09 section 8). In Handheld and Tablet view on a touch screen the
box is read-only, so the device's keys type and the phone's keyboard stays down."""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Callable
from dataclasses import replace

import flet as ft

from cassim.app.code_text import ProgramLines, code_style
from cassim.app.theme import Theme
from cassim.device.keys import Action
from cassim.devices.nspire.pages.program import ProgramPage, after_enter

HINTS = {
    "": "Define name()=",
    "python": "print(1 + 1)",
    "pseudocode": "print 1 + 1",
}  # an empty page's


class ProgramView:
    def __init__(
        self,
        theme: Theme,
        on_action: Callable[[Action, str], None],
        scale: Callable[[], float],
        device_keys: Callable[[], bool] = lambda: False,
    ) -> None:
        self.theme = theme
        self.on_action = on_action
        self.scale = scale
        self.device_keys = device_keys
        self.column = ft.Column(spacing=0, scroll=ft.ScrollMode.AUTO, expand=True)
        # The program's name, and what its last check said
        self.heading = ft.Text(weight=ft.FontWeight.W_500, color=theme.screen_text, no_wrap=True)
        self.message = ft.Text(color=theme.screen_text, expand=True)
        self.control = ft.Container(self.column, expand=True)
        self.box = ft.TextField()
        self.lines = ProgramLines()  # the program's text in colour, over its box
        self.over = ft.Column([], spacing=0)
        self._shown: tuple[int, float, bool, str] | None = None  # the page and how it was drawn
        self._language = self._text = ""  # the page's
        # The cursor a box drawn again is to have. A new box puts it at the end of its text and
        # reports that, which is not the user's doing: it is put back.
        self._cursor: tuple[int, int] | None = None

    def _new_box(self) -> ft.TextField:
        style = code_style(13 * self.scale())
        return ft.TextField(
            multiline=True,
            min_lines=1,
            border=ft.NoInputBorder(),
            hint_text=HINTS[self._language],
            autocorrect=False,
            keyboard_type=ft.KeyboardType.MULTILINE,
            # Flet ignores `keyboard_type` on a multiline box, so with the device's keys the box
            # is read-only: it takes taps and shows the cursor
            read_only=self.device_keys(),
            show_cursor=True,
            # dim and not clear, so that a letter shows at once however late its colour is
            text_style=replace(style, color=self.theme.menu_disabled),
            hint_style=replace(style, color=self.theme.screen_text),
            cursor_color=self.theme.screen_accent,
            on_change=lambda event: self._typed(event.control.value or ""),
            on_selection_change=self._selected,
            on_focus=lambda _: self._focused(),
            on_blur=lambda _: self.on_action("box_focus", "0"),
            # the web page leaves a right-click here to CASSim (`cassim.app.context_menu`)
            mouse_cursor=ft.MouseCursor.CONTEXT_MENU,
        )

    def _layers(self) -> ft.Control:
        """The box, with the same lines in colour drawn over it in the same font, padding and
        width, and brackets beside the blocks."""
        # the box's text stops 4 px short of its padding on the right (the Code view's)
        over = ft.Container(self.over, left=0, right=0, top=0)
        over.padding = ft.Padding.only(right=12, top=6)
        seen = ft.Semantics(content=ft.Stack([over]), exclude_semantics=True)
        cover = ft.Container(seen, left=0, right=0, top=0, bottom=0, ignore_interactions=True)
        # A computer's browser draws a box tighter than a phone's does, 4 px up from its colours
        even = ft.Theme(visual_density=ft.VisualDensity.STANDARD)
        typed = ft.Container(self.box, theme=even, dark_theme=even)
        both = ft.Stack([typed, cover], fit=ft.StackFit.PASS_THROUGH)  # as wide as the page
        # The box takes every click a `GestureDetector` round it would. Flet's own menu hears a
        # right-click all the same, and with no items only says so: the menu is the device's.
        clicks = ft.ContextMenu(both, on_dismiss=lambda _: self.on_action("context_menu", ""))
        return ft.Row([ft.Container(clicks, expand=True)])

    def _recolour(self, text: str) -> None:
        self.lines.draw(text, self.theme, 13 * self.scale(), language=self._language)
        self.over.controls = list(self.lines.controls) if text else []  # empty: the hint
        self.box.content_padding = ft.Padding.only(left=self.lines.left, right=8, top=6, bottom=8)

    def _typed(self, text: str) -> None:
        further_in = after_enter(self._text, text, self._language)
        if further_in is not None:
            text, at = further_in
            self.box.value = text
            self.box.selection = ft.TextSelection(base_offset=at, extent_offset=at)
        self._text = text
        self._recolour(text)
        self.on_action("box_text", text)

    def _focused(self) -> None:
        """With the device's keys the box does not type itself, so the page keeps every key
        (Enter's new line too)."""
        self.on_action("box_focus", "0" if self.device_keys() else "1")

    def _selected(self, event: ft.TextSelectionChangeEvent) -> None:
        start, end = event.selection.start, event.selection.end
        wanted, self._cursor = self._cursor, None
        if wanted is not None and start == end == len(self.box.value or ""):
            self.box.selection = ft.TextSelection(base_offset=wanted[0], extent_offset=wanted[1])
            return
        if start is not None and end is not None:
            self.on_action("box_caret", f"{start},{end}")

    def refresh(self, page: ProgramPage, *, covered: bool = False) -> None:
        """Show the page. While a dialog or a menu is over it (`covered`) its box is read-only:
        it keeps the keyboard, but what is typed is not for it."""
        self._draw(page)
        self.box.read_only = covered or self.device_keys()

    def _draw(self, page: ProgramPage) -> None:
        scale = self.scale()
        self.control.padding = ft.Padding.symmetric(horizontal=8 * scale, vertical=4 * scale)
        self.heading.value, self.message.value = page.title, page.message
        self.heading.size = self.message.size = 13 * scale
        # A new page, or text the page changed itself: draw the box again. Its own typing is in it
        # already, and writing it back would move its cursor under the user.
        shown = (id(page), scale, self.device_keys(), page.language)
        if shown == self._shown and not page.pushed:
            return
        self._language, self._text = page.language, page.text
        self.box = self._new_box()
        top = ft.Row([self.heading, self.message], spacing=12 * scale)
        self.column.controls = [top, self._layers()]
        self._recolour(page.text)
        self.box.value = page.text
        self.box.selection = ft.TextSelection(base_offset=page.start, extent_offset=page.end)
        self.box.autofocus = True
        if page.start < len(page.text):
            self._cursor = page.start, page.end
        page.pushed = False
        self._shown = shown
        self._take_keyboard()

    def _take_keyboard(self) -> None:
        """Give the box the focus once it is on the page: `autofocus` does nothing while
        something else has it, as the box it replaces may."""
        try:
            page = self.control.page
        except RuntimeError:  # not on a page yet, as in the tests
            return
        if isinstance(page, ft.Page):
            page.run_task(self._focus, self.box, self._cursor)

    async def _focus(self, box: ft.TextField, cursor: tuple[int, int] | None) -> None:
        """Taking the focus puts the cursor at the end again, and may say so: see `_cursor`."""
        with contextlib.suppress(RuntimeError, TimeoutError):  # drawn again meanwhile
            await box.focus()
            if cursor is None or box is not self.box:
                return
            self._cursor = cursor
            box.selection = ft.TextSelection(base_offset=cursor[0], extent_offset=cursor[1])
            box.update()
            await asyncio.sleep(0.2)
            if self._cursor == cursor:  # nothing was said: what comes now is the user's
                self._cursor = None
