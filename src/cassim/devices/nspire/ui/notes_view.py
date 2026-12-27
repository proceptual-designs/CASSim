"""The Notes page's view: its blocks of text and its Math Boxes (`pages/notes`, PLAN.md M4 4f).

Each block is a text box that reports its text, its cursor and its focus to the page. While a
box has the focus the app leaves typing to it (`app._NOTE_KEYS`); Enter in a Math Box, Esc and
ctrl+Enter still reach the page. Keys from the on-screen keypad go to the page, which puts them
in at the cursor and has the view write the text back. A Math Box is as wide as its maths, with
its answer after `▶`, in green, and then the text beside it, as on the device (N2).
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Callable
from dataclasses import replace

import flet as ft

from cassim.app.code_text import ProgramLines, code_style
from cassim.app.theme import Theme
from cassim.device.keys import Action
from cassim.devices.nspire.pages.notes import ARROW, Block, Notes
from cassim.devices.nspire.pages.program import ProgramPage

OUTLINE_GAP = 4  # px Flutter keeps clear inside each end of an outlined box, over its padding


def _even(box: ft.TextField) -> ft.Container:
    """`box` with its text at the same height everywhere: a computer's browser draws a box
    tighter than a phone's does, with its text 4 px up."""
    even = ft.Theme(visual_density=ft.VisualDensity.STANDARD)
    return ft.Container(box, theme=even, dark_theme=even)


class NotesView:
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
        self.column = ft.Column(spacing=0, scroll=ft.ScrollMode.AUTO, expand=True)
        # A Program Editor page's name, and what its last check said
        self.heading = ft.Text(weight=ft.FontWeight.W_500, color=theme.screen_text, no_wrap=True)
        self.message = ft.Text(color=theme.screen_text, expand=True)
        self._on_block = False  # a right-click was on a block, and not on the page below
        self.pointer = ft.GestureDetector(
            self.column, on_right_pan_start=lambda _: self._context(-1), expand=True
        )
        self.control = ft.Container(self.pointer, expand=True)
        self.unseen: dict[int, ft.Text] = {}  # the text that gives a box its width
        self.answers: dict[int, ft.Text] = {}  # by Math Box, kept up to date by `_answer`
        self.boxes: list[ft.TextField] = []
        self.lines = ProgramLines()  # a program's text in colour, over its box
        self.over = ft.Column([], spacing=0)
        self._shown: Notes | None = None
        self._ids: list[int] = []
        self._scale = 0.0
        # Handheld and Tablet view on a touch screen: the device's keys type, as on the device,
        # and the phone's keyboard stays down (the App sets this)
        self.device_keys = device_keys
        self._keys = False
        self._program = False
        # Where a box drawn again is to have its cursor (block, start, end). A new box puts it at
        # the end of its text and reports that, which is not the user's doing: it is put back.
        self._cursor: tuple[int, int, int] | None = None

    def _program_box(self) -> ft.Control:
        """A Program Editor's text: the box, with the same lines in colour drawn over it in the
        same font, padding and width, and brackets beside the blocks. The box's own text is
        dim and not clear, so that a letter shows at once however late its colour is."""
        box = self.boxes[0]
        style = code_style(13 * self.scale())
        box.text_style = replace(style, color=self.theme.menu_disabled)
        box.hint_style = replace(style, color=self.theme.screen_text)
        box.text_size = box.color = None
        box.dense = False
        box.border = ft.NoInputBorder()
        # the box's text stops 4 px short of its padding on the right (the Code view's)
        over = ft.Container(self.over, left=0, right=0, top=0)
        over.padding = ft.Padding.only(right=12, top=6)
        seen = ft.Semantics(content=ft.Stack([over]), exclude_semantics=True)
        cover = ft.Container(seen, left=0, right=0, top=0, bottom=0, ignore_interactions=True)
        both = ft.Stack([_even(box), cover], fit=ft.StackFit.PASS_THROUGH)  # as wide as the page
        return ft.Row([ft.Container(both, expand=True)])

    def _recolour(self, text: str) -> None:
        self.lines.draw(text, self.theme, 13 * self.scale())
        self.over.controls = list(self.lines.controls) if text else []  # empty: the hint
        self.boxes[0].content_padding = ft.Padding.only(
            left=self.lines.left, right=8, top=6, bottom=8
        )

    def _typed(self, index: int, text: str) -> None:
        if self._program:
            self._recolour(text)
        elif index in self.unseen:
            self._fit(index, text)
        self.on_action("notes_text", f"{index}:{text}")

    def _box(self, index: int, block: Block) -> ft.TextField:
        scale = self.scale()
        return ft.TextField(
            multiline=not block.math,
            min_lines=1,
            border=ft.InputBorder.NONE,
            focused_border_color=self.theme.graph_red if block.math else None,
            # the web page leaves a right-click here to CASSim's menu (`cassim.app.context_menu`)
            mouse_cursor=None if self._program else ft.MouseCursor.CONTEXT_MENU,
            hint_text=self._hint(index, block),
            autocorrect=False,
            keyboard_type=ft.KeyboardType.TEXT if block.math else ft.KeyboardType.MULTILINE,
            # Flet ignores `keyboard_type` on a multiline box, so with the device's keys the box
            # is read-only: it takes taps and shows the cursor, and the phone's keyboard stays
            # down. The page's own text changes with each key.
            read_only=self.device_keys(),
            show_cursor=True,
            text_size=14 * scale,
            color=self.theme.graph_blue if block.math else self.theme.screen_text,
            cursor_color=self.theme.screen_accent,
            dense=True,
            on_change=lambda event, i=index: self._typed(i, event.control.value or ""),
            on_selection_change=lambda event, i=index: self._selected(i, event),
            on_focus=lambda _, i=index: self._focused(i),
            on_blur=lambda _: self.on_action("notes_focus", "-1"),
        )  # Enter in a Math Box reaches the page as a key, so the box sends nothing itself

    def _hint(self, index: int, block: Block) -> str | None:
        if block.math:
            return "Math box"
        if self._program:
            return "Define name()="
        return "Type a note" if index == 0 else None

    def _focused(self, index: int) -> None:
        """The box tapped has the cursor. With the device's keys it does not type itself, so the
        page keeps every key (Enter's new line too)."""
        if self._cursor is not None and self._cursor[0] != index:
            self._cursor = None  # the user has gone elsewhere
        self.on_action("notes_focus", str(index))
        if self.device_keys():
            self.on_action("notes_focus", "-1")

    def _selected(self, index: int, event: ft.TextSelectionChangeEvent) -> None:
        start, end = event.selection.start, event.selection.end
        wanted = self._cursor
        if wanted is not None and wanted[0] == index and index < len(self.boxes):
            self._cursor = None
            box = self.boxes[index]
            if start == end == len(box.value or ""):
                box.selection = ft.TextSelection(base_offset=wanted[1], extent_offset=wanted[2])
                return
        if start is not None and end is not None:
            self.on_action("notes_caret", f"{index}:{start},{end}")

    def _fitted(self, index: int, block: Block) -> ft.Control:
        """A box as wide as its text and no wider than the page: the same text, unseen, gives
        the size. A Math Box has a frame while it is empty or has the cursor (N2)."""
        box, scale = self.boxes[index], self.scale()
        pad = ft.Padding.symmetric(horizontal=4 * scale, vertical=4 * scale)
        style = ft.TextStyle(size=14 * scale, height=1.3)
        box.text_style, box.text_size = replace(style, color=box.color), None
        box.hint_style = replace(style, color=self.theme.menu_disabled)
        box.content_padding = pad
        box.border = ft.InputBorder.OUTLINE if block.math else ft.InputBorder.NONE
        unseen = ft.Text(style=style, no_wrap=block.math)
        self.unseen[index] = unseen
        self._fit(index, block.text)
        gap = 2 * OUTLINE_GAP if block.math else 0
        room = ft.Padding.only(
            left=4 * scale, right=8 * scale + gap, top=4 * scale, bottom=4 * scale
        )
        least = 0 if block.math else 160 * scale  # somewhere to tap
        size = ft.Container(unseen, padding=room, opacity=0)
        hidden = ft.Semantics(content=size, exclude_semantics=True)
        rest = [ft.Container(width=least)] if least else []
        over = _even(box)
        over.left = over.right = over.top = over.bottom = 0
        return ft.Stack([*rest, hidden, over])

    def _answer(self, index: int, block: Block) -> None:
        answer = self.answers[index]
        answer.value, answer.visible = f"{ARROW} {block.result}", bool(block.result)

    def _fit(self, index: int, text: str) -> None:
        box, math = self.boxes[index], not self.boxes[index].multiline
        # the hint needs a little more than its own width, or it ends in an ellipsis
        self.unseen[index].value = text or (f"{box.hint_text}xx" if math else " ")
        if math:
            box.border_color = ft.Colors.TRANSPARENT if text else self.theme.graph_red

    def _line(self, notes: Notes, index: int) -> ft.Control:
        """A block's line: text the width of the page, or a Math Box with its answer straight
        after it and then any text beside it, going on to the next line where they must."""
        block = notes.blocks[index]
        if not block.math:
            return self._pointed(index, ft.Row([ft.Container(self.boxes[index], expand=True)]))
        size = 14 * self.scale()
        parts = [self._fitted(index, block)]
        self.answers[index] = ft.Text(size=size, color=self.theme.graph_green)
        self._answer(index, block)
        parts.append(self.answers[index])
        shown: list[ft.Control] = [self._pointed(index, part) for part in parts]
        if notes.beside(index + 1):
            beside = self._fitted(index + 1, notes.blocks[index + 1])
            shown.append(self._pointed(index + 1, beside))
        return ft.Row(
            shown,
            wrap=True,
            spacing=2 * self.scale(),
            run_spacing=0,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

    def _pointed(self, index: int, control: ft.Control) -> ft.Control:
        """A right-click opens the context menu for this block. The press itself is listened to
        (`on_right_pan_start`): a text box takes a right-button tap for its own."""
        return ft.GestureDetector(control, on_right_pan_start=lambda _: self._context(index))

    def _context(self, index: int) -> None:
        """The page reports the same press after the block on it, and only the first counts."""
        if index >= 0:
            self._on_block = True
        elif self._on_block or self._program:
            self._on_block = False
            return
        self.on_action("context_menu", str(index))

    def refresh(self, notes: Notes, *, covered: bool = False) -> None:
        """Show the page. While a dialog or a menu is over it (`covered`) its boxes are
        read-only: the one with the keyboard keeps it, but what is typed is not for it."""
        self._draw(notes)
        for box in self.boxes:
            box.read_only = covered or self._keys

    def _draw(self, notes: Notes) -> None:
        scale = self.scale()
        self.control.padding = ft.Padding.symmetric(horizontal=8 * scale, vertical=4 * scale)
        self._program = isinstance(notes, ProgramPage)
        if isinstance(notes, ProgramPage):
            self.heading.value, self.message.value = notes.title, notes.message
            self.heading.size = self.message.size = 13 * scale
        ids = [block.id for block in notes.blocks]
        # A new page, a block added or taken away, or text the page changed itself: draw the
        # boxes again. A box's own typing is in it already, and writing it back would move its
        # cursor under the user.
        keys = self.device_keys()
        if (
            notes is self._shown
            and ids == self._ids
            and not notes.pushed
            and scale == self._scale
            and keys == self._keys
        ):
            for index in self.answers:
                self._answer(index, notes.blocks[index])
            return
        self.boxes = [self._box(index, block) for index, block in enumerate(notes.blocks)]
        self.unseen, self.answers = {}, {}
        self.pointer.mouse_cursor = None if self._program else ft.MouseCursor.CONTEXT_MENU
        if not self._program:
            self.column.controls = [
                self._line(notes, index)
                for index in range(len(self.boxes))
                if not notes.beside(index)
            ]
        else:
            top = ft.Row([self.heading, self.message], spacing=12 * scale)
            self.column.controls = [top, self._program_box()]
            self._recolour(notes.blocks[0].text)
        for index, (box, block) in enumerate(zip(self.boxes, notes.blocks, strict=True)):
            box.value = block.text
            if index == notes.current:
                box.selection = ft.TextSelection(base_offset=notes.start, extent_offset=notes.end)
                box.autofocus = notes.focused or block.math or keys or self._program
                if notes.start < len(block.text):
                    self._cursor = index, notes.start, notes.end
        notes.pushed = False
        self._shown, self._ids, self._scale, self._keys = notes, ids, scale, keys
        typing = self.boxes[min(notes.current, len(self.boxes) - 1)]
        if self._program or (typing.autofocus and not keys):
            self._take_keyboard(typing)

    def _take_keyboard(self, box: ft.TextField) -> None:
        """Give the box with the cursor the focus, once it is on the page: `autofocus` does
        nothing while something else has it, as the box it replaces may."""
        try:
            page = self.control.page
        except RuntimeError:  # not on a page yet, as in the tests
            return
        if isinstance(page, ft.Page):
            page.run_task(self._focus, box, self._cursor)

    async def _focus(self, box: ft.TextField, cursor: tuple[int, int, int] | None) -> None:
        """Taking the focus puts the cursor at the end again, and may say so: see `_cursor`."""
        with contextlib.suppress(RuntimeError, TimeoutError):  # drawn again meanwhile
            await box.focus()
            if cursor is None or box not in self.boxes:
                return
            self._cursor = cursor
            box.selection = ft.TextSelection(base_offset=cursor[1], extent_offset=cursor[2])
            box.update()
            await asyncio.sleep(0.2)
            if self._cursor == cursor:  # nothing was said: what comes now is the user's
                self._cursor = None
