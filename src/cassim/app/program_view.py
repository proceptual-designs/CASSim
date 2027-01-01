"""A page of a program drawn: a text box, the same lines in colour over it, and brackets beside
the blocks (SDD-09 section 8; the Program Editors of Noether and Cauchy). In
Handheld and Tablet view on a touch screen the box is read-only, so the device's keys type and the
phone's keyboard stays down."""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import Callable
from dataclasses import replace
from math import ceil
from typing import Protocol

import flet as ft

from cassim.app.code_text import (
    CHARACTER,
    LINE_HEIGHT,
    ProgramLines,
    caret_after_text,
    caret_over,
    code_style,
)
from cassim.app.follow import Follow
from cassim.app.theme import Theme
from cassim.device.code_typing import INDENT, indented, new_line
from cassim.device.keys import Action
from cassim.device.program_text import Words

PAUSE = 0.25  # seconds without a letter: typing has stopped
CARET_SAID = 0.2  # and for a box to say where it put its cursor by itself
CARET_SETTLES = 1.0  # after a box's first word on its cursor, a slow browser may move it again

HINT = "Type your program here"  # an empty page's: words, as code there looked like a line of it


class ProgramText(Protocol):
    """The page a `ProgramView` draws."""

    text: str
    start: int  # the cursor, or a selection from `start` to `end`
    end: int
    pushed: bool  # the page changed its text itself, so the box is to have it
    language: str  # "python" or "pseudocode"; empty for the calculator's own
    message: str

    @property
    def title(self) -> str: ...


def _without_spaces(text: str, numbers: set[int]) -> set[int]:
    if not numbers:
        return numbers
    lines = text.split("\n")
    return {n for n in numbers if n < len(lines) and not lines[n].startswith(" ")}


class ProgramView:
    def __init__(  # noqa: PLR0913 (what the view is given, by keyword past the usual)
        self,
        theme: Theme,
        on_action: Callable[[Action, str], None],
        scale: Callable[[], float],
        device_keys: Callable[[], bool] = lambda: False,
        *,
        hint: str = "",
        indent: Callable[[], int] = lambda: INDENT,
        words: Words | None = None,
        titled: bool = True,
    ) -> None:
        self.theme = theme
        self.on_action = on_action
        self.scale = scale
        self.device_keys = device_keys
        self.titled = titled  # the name and message are drawn here, over the text
        self.hint = hint  # an empty page's, in the calculator's own language
        self.indent = indent  # the spaces a block of pseudocode or Python goes in by
        self.column = ft.Column(spacing=0, scroll=ft.ScrollMode.AUTO, expand=True)
        # The program's name, and what its last check said
        self.heading = ft.Text(weight=ft.FontWeight.W_500, color=theme.screen_text, no_wrap=True)
        self.message = ft.Text(color=theme.screen_text, expand=True)
        self.follow = Follow(self.column)
        self.control = ft.Container(
            self.column, expand=True, on_size_change=lambda event: self._sized(event.width)
        )
        self._width = 0.0  # px, once the browser has said
        self._followed: tuple[int, int, float] | None = None  # the cursor's line last shown
        self.box = ft.TextField()
        self.lines = ProgramLines(words)  # the program's text in colour, over its box
        self.over = ft.Column([], spacing=0)
        # The box's place among its layers, which stay: made again they would send every line again
        self.typed = ft.Container()
        self.layers = self._layers()
        self._shown: tuple[int, float, bool, str] | None = None  # the page and how it was drawn
        self._language = self._text = ""  # the page's
        self._at = 0  # the cursor, as the box last said
        self._new_lines: set[int] = set()  # started by Enter, to be given their spaces
        self._given: set[int] = set()  # given them, and the box has not said so yet
        # The cursor a box drawn again is to have. A new box puts it at the end of its text and
        # reports that, which is not the user's doing: it is put back.
        self._cursor: tuple[int, int] | None = None
        self._was = -1  # where it was before: a report of that is an old one, not the user's
        self._first_said = 0.0  # when the box first said where that cursor was; 0 for not yet

    def _want_cursor(self, start: int, end: int, was: int = -1) -> None:
        self._cursor, self._was, self._first_said = (start, end), was, 0.0

    def _new_box(self) -> ft.TextField:
        style = code_style(13 * self.scale())
        return ft.TextField(
            multiline=True,
            min_lines=1,
            dense=True,  # else a box of one line is 48 px high on a phone, its text half way down
            border=ft.NoInputBorder(),
            hint_text=HINT if self._language else self.hint,
            autocorrect=False,
            keyboard_type=ft.KeyboardType.MULTILINE,
            # Flet ignores `keyboard_type` on a multiline box, so with the device's keys the box
            # is read-only: it takes taps
            read_only=self.device_keys(),
            show_cursor=not self.device_keys(),  # none is seen then: `_draw_caret`
            # dim and not clear, so that a letter shows at once however late its colour is
            text_style=replace(style, color=self.theme.menu_disabled),
            hint_style=replace(style, color=self.theme.screen_text, italic=True),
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
        self.typed.theme = self.typed.dark_theme = even
        both = ft.Stack([self.typed, cover], fit=ft.StackFit.PASS_THROUGH)  # as wide as the page
        # The box takes every click a `GestureDetector` round it would. Flet's own menu hears a
        # right-click all the same, and with no items only says so: the menu is the device's.
        clicks = ft.ContextMenu(both, on_dismiss=lambda _: self.on_action("context_menu", ""))
        return ft.Row([ft.Container(clicks, expand=True)])

    def _recolour(self, text: str) -> None:
        self.lines.draw(text, self.theme, 13 * self.scale(), language=self._language)
        self.over.controls = list(self.lines.controls) if text else []  # empty: the hint
        self._draw_caret(text)
        self.box.content_padding = ft.Padding.only(left=self.lines.left, right=8, top=6, bottom=8)

    def _draw_caret(self, text: str) -> None:
        if not self.device_keys():
            return
        before = text[: self._at]
        number, line = before.count("\n"), before.rpartition("\n")[2]
        whole = text.split("\n")[number]
        caret = caret_over(whole, len(line), self.theme, 13 * self.scale(), self.lines.left)
        if self.over.controls:
            self.over.controls[number] = ft.Stack([self.over.controls[number], caret])
        else:
            self.over.controls = [caret]

    def _typed(self, text: str) -> None:
        started = new_line(self._text, text) if self._language else None
        if started is not None:
            self._new_lines.add(started)
        if text != self._text:
            self._cursor = None  # the user is typing: the cursor goes with that
        self._new_lines = _without_spaces(text, self._new_lines)
        self._given = _without_spaces(text, self._given)
        if self._given:  # typed before the spaces came, which then took its place: both, now
            text, at = indented(text, self._given, self._at, self._language, self.indent())
            self._put(text, at)
        elif self._new_lines:
            self._when_typing_stops(text)
        self._text = text
        self._recolour(text)
        self._tell(text)

    def _tell(self, text: str) -> None:
        """The page has the text, and the cursor where the box was told to put it."""
        self.on_action("box_text", text)
        if self._cursor is not None:
            self.on_action("box_caret", f"{self._cursor[0]},{self._cursor[1]}")

    def _put(self, text: str, at: int) -> None:
        """Text for the box to have in place of its own, then its cursor."""
        self.box.value, self.box.selection = text, None
        self._want_cursor(at, at, was=self._at)
        self._at = at
        page = self._page()
        if page is not None:
            page.run_task(self._put_cursor, self.box, text, at)

    async def _put_cursor(self, box: ft.TextField, text: str, at: int) -> None:
        await caret_after_text(
            box,
            at,  # and the user has not moved it since
            lambda: box is self.box and self._text == text and self._cursor == (at, at),
        )
        await asyncio.sleep(CARET_SAID)
        if self._cursor == (at, at):  # nothing was said: what comes now is the user's
            self._cursor = None

    def _when_typing_stops(self, text: str) -> None:
        """Put in the spaces then: writing to a box that is being typed in could lose a letter."""
        page = self._page()
        if page is not None:
            page.run_task(self._settle, self.box, text)

    async def _settle(self, box: ft.TextField, text: str) -> None:
        await asyncio.sleep(PAUSE)
        if box is not self.box or text != self._text or not self._new_lines:
            return  # typed in since, and so asked for again
        given = indented(text, self._new_lines, self._at, self._language, self.indent())
        self._given, self._new_lines = _without_spaces(text, self._new_lines), set()
        if given[0] == text:
            self._given = set()
            return
        text = given[0]
        self._put(*given)
        self._text = text
        self._recolour(text)
        self._tell(text)
        with contextlib.suppress(RuntimeError):  # drawn again meanwhile
            self.control.update()

    def _focused(self) -> None:
        """With the device's keys the box does not type itself, so the page keeps every key
        (Enter's new line too)."""
        self.on_action("box_focus", "0" if self.device_keys() else "1")

    def _selected(self, event: ft.TextSelectionChangeEvent) -> None:
        start, end = event.selection.start, event.selection.end
        wanted = self._cursor
        if wanted is not None and (start, end) == (self._was, self._was) != wanted:
            return
        if self._boxs_own(wanted, start, end):
            assert wanted is not None
            self.box.selection = ft.TextSelection(base_offset=wanted[0], extent_offset=wanted[1])
            page = self._page()
            if wanted[1] == 0 and page is not None:
                page.run_task(self._show_top)
            return
        if (start, end) != wanted or end == len(self.box.value or ""):
            self._cursor = None  # the user has moved it, or it is where the box puts it anyway
        if start is not None and end is not None:
            moved, self._at = self._at != end, end
            self.on_action("box_caret", f"{start},{end}")
            if moved and self.device_keys():
                self._recolour(self._text)
                with contextlib.suppress(RuntimeError):  # not on a page
                    self.over.update()

    def _boxs_own(self, wanted: tuple[int, int] | None, start: int, end: int) -> bool:
        """Whether the box says that it put the cursor at the end of the text it was given: its
        first word on it, or soon after, as a slow browser may do so more than once."""
        if wanted is None or wanted == (start, end):
            return False
        now = time.monotonic()
        self._first_said = self._first_said or now
        at_end = start == end == len(self.box.value or "")
        return at_end and now - self._first_said < CARET_SETTLES

    async def _show_top(self) -> None:
        """The end of the text was brought into view with the cursor that the box put there."""
        await asyncio.sleep(CARET_SAID)
        with contextlib.suppress(RuntimeError, TimeoutError):  # drawn again meanwhile
            await self.column.scroll_to(offset=0, duration=0)

    def refresh(self, page: ProgramText, *, covered: bool = False) -> None:
        """Show the page. While a dialog or a menu is over it (`covered`) its box is read-only:
        it keeps the keyboard, but what is typed is not for it."""
        self._draw(page)
        self.box.read_only = covered or self.device_keys()

    def refresh_typed(self, page: ProgramText) -> None:
        """Send what a letter typed in the box changed, and no more: the colours and the title.
        The whole app drawn again for each letter fell behind one's typing (2026-12-29)."""
        self.heading.value, self.message.value = page.title, page.message
        with contextlib.suppress(RuntimeError):  # not on a page
            self.control.update()

    def _draw(self, page: ProgramText) -> None:
        scale = self.scale()
        self.control.padding = ft.Padding.symmetric(horizontal=8 * scale, vertical=4 * scale)
        self.heading.value, self.message.value = page.title, page.message
        self.heading.size = self.message.size = 13 * scale
        # A new page, or text the page changed itself: draw the box again. Its own typing is in it
        # already, and writing it back would move its cursor under the user.
        shown = (id(page), scale, self.device_keys(), page.language)
        if shown == self._shown and not page.pushed:
            return
        resized = self._shown is not None and self._shown[1:3] != shown[1:3]
        self._language, self._text, self._at = page.language, page.text, page.end
        self._new_lines, self._given = set(), set()
        self.box = self.typed.content = self._new_box()
        top = ft.Row([self.heading, self.message], spacing=12 * scale)
        self.column.controls = [*([top] if self.titled else []), self.layers]
        self._recolour(page.text)
        self.box.value = page.text
        self.box.selection = ft.TextSelection(base_offset=page.start, extent_offset=page.end)
        self.box.autofocus = True
        if page.start < len(page.text):
            self._want_cursor(page.start, page.end)
        page.pushed = False
        self._shown = shown
        self._follow_cursor(page)
        if resized:  # not for a key typed: the user may scroll away after it
            self.follow.redrawn()
        self._take_keyboard()

    def _sized(self, width: float) -> None:
        ft.context.disable_auto_update()  # kept for later: nothing shown changes
        self._width = width

    def _follow_cursor(self, page: ProgramText) -> None:
        """With the device's keys nothing else brings the line being typed into view: a box with
        the keyboard does that itself."""
        shown = self._page()
        size = 13 * self.scale()
        across = (self._width - self.lines.left - 28 * self.scale()) / (size * CHARACTER)
        if shown is None or not self.device_keys() or across < 1:
            self.follow.wanted = None
            return
        *above, line = page.text[: page.end].split("\n")
        rows = sum(max(1, ceil(len(other) / across)) for other in above)
        rows += int(len(line) / across)
        at = (id(page), rows, size)
        if at == self._followed:
            return
        self._followed = at
        tall = size * LINE_HEIGHT
        top = (rows + self.titled) * tall  # the name and the message are the first line
        # with a line to spare: words that wrap whole can take a row more than counted here
        shown.run_task(self.follow.show, max(0.0, top - tall), top + 2.5 * tall)

    def _take_keyboard(self) -> None:
        """Give the box the focus once it is on the page: `autofocus` does nothing while
        something else has it, as the box it replaces may."""
        page = self._page()
        if page is not None:
            page.run_task(self._focus, self.box, self._cursor)

    def _page(self) -> ft.Page | None:
        try:
            page = self.control.page
        except RuntimeError:  # not on a page yet, as in the tests
            return None
        return page if isinstance(page, ft.Page) else None

    async def _focus(self, box: ft.TextField, cursor: tuple[int, int] | None) -> None:
        """Taking the focus puts the cursor at the end again, and may say so: see `_cursor`."""
        with contextlib.suppress(RuntimeError, TimeoutError):  # drawn again meanwhile
            await box.focus()
            if cursor is None or box is not self.box:
                return
            self._want_cursor(*cursor)
            box.selection = ft.TextSelection(base_offset=cursor[0], extent_offset=cursor[1])
            box.update()
            await asyncio.sleep(CARET_SAID)
            if self._cursor == cursor:  # nothing was said: what comes now is the user's
                self._cursor = None
