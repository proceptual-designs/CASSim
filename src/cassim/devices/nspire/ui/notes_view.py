"""The Notes page's view: its blocks of text and its Math Boxes (`pages/notes`, PLAN.md M4 4f).

Each block is a text box that reports its text, its cursor and its focus to the page. While a
box has the focus the app leaves typing to it (`app._NOTE_KEYS`); Enter in a Math Box, Esc and
ctrl+Enter still reach the page. Keys from the on-screen keypad go to the page, which puts them
in at the cursor and has the view write the text back. A Math Box shows its answer after `▶`,
in green as on the device (N2).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

import flet as ft

from cassim.app.code_text import ProgramLines, code_style
from cassim.app.theme import Theme
from cassim.device.keys import Action
from cassim.devices.nspire.pages.notes import ARROW, Block, Notes
from cassim.devices.nspire.pages.program import ProgramPage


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
        self.control = ft.Container(self.column, expand=True)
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
        # A computer's browser draws a box tighter than a phone's does, 4 px up from its colours
        even = ft.Theme(visual_density=ft.VisualDensity.STANDARD)
        typed = ft.Container(box, theme=even, dark_theme=even)
        both = ft.Stack([typed, cover], fit=ft.StackFit.PASS_THROUGH)  # as wide as the page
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
        self.on_action("notes_text", f"{index}:{text}")

    def _box(self, index: int, block: Block) -> ft.TextField:
        scale = self.scale()
        return ft.TextField(
            multiline=not block.math,
            min_lines=1,
            border=ft.InputBorder.UNDERLINE if block.math else ft.InputBorder.NONE,
            border_color=self.theme.graph_red,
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
        self.on_action("notes_focus", str(index))
        if self.device_keys():
            self.on_action("notes_focus", "-1")

    def _selected(self, index: int, event: ft.TextSelectionChangeEvent) -> None:
        start, end = event.selection.start, event.selection.end
        wanted, self._cursor = self._cursor, None
        if wanted is not None and wanted[0] == index and index < len(self.boxes):
            box = self.boxes[index]
            if start == end == len(box.value or ""):
                box.selection = ft.TextSelection(base_offset=wanted[1], extent_offset=wanted[2])
                return
        if start is not None and end is not None:
            self.on_action("notes_caret", f"{index}:{start},{end}")

    def _row(self, box: ft.TextField, block: Block) -> ft.Control:
        if not block.math:
            return box
        answer = ft.Text(
            f"{ARROW} {block.result}" if block.result else "",
            size=14 * self.scale(),
            color=self.theme.graph_green,
            no_wrap=True,
        )
        return ft.Row([ft.Container(box, expand=True), answer], spacing=6 * self.scale())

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
            return
        self.boxes = [self._box(index, block) for index, block in enumerate(notes.blocks)]
        self.column.controls = [
            self._row(box, block) for box, block in zip(self.boxes, notes.blocks, strict=True)
        ]
        if self._program:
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
        if self._program:
            self._take_keyboard(self.boxes[0])

    def _take_keyboard(self, box: ft.TextField) -> None:
        """Give a program's text the focus, once it is on the page: `autofocus` does nothing
        while something else has it."""
        try:
            page = self.control.page
        except RuntimeError:  # not on a page yet, as in the tests
            return
        if isinstance(page, ft.Page):
            page.run_task(box.focus)
