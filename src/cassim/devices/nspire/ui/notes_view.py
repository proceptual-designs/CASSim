"""The Notes page's view: its blocks of text and its Math Boxes (`pages/notes`, PLAN.md M4 4f).

Each block is a text box that reports its text, its cursor and its focus to the page. While a
box has the focus the app leaves typing to it (`app._NOTE_KEYS`); Enter in a Math Box, Esc and
ctrl+Enter still reach the page. Keys from the on-screen keypad go to the page, which puts them
in at the cursor and has the view write the text back. A Math Box shows its answer after `▶`,
in green as on the device (N2).
"""

from __future__ import annotations

from collections.abc import Callable

import flet as ft

from cassim.app.theme import Theme
from cassim.device.keys import Action
from cassim.devices.nspire.pages.notes import ARROW, Block, Notes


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
        self.control = ft.Container(self.column, expand=True)
        self.boxes: list[ft.TextField] = []
        self._shown: Notes | None = None
        self._ids: list[int] = []
        self._scale = 0.0
        # Handheld and Tablet view on a touch screen: the device's keys type, as on the device,
        # and the phone's keyboard stays down (the App sets this)
        self.device_keys = device_keys
        self._keys = False

    def _box(self, index: int, block: Block) -> ft.TextField:
        scale = self.scale()
        return ft.TextField(
            multiline=not block.math,
            min_lines=1,
            border=ft.InputBorder.UNDERLINE if block.math else ft.InputBorder.NONE,
            border_color=self.theme.graph_red,
            hint_text="Math box" if block.math else ("Type a note" if index == 0 else None),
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
            on_change=lambda event, i=index: self.on_action(
                "notes_text", f"{i}:{event.control.value or ''}"
            ),
            on_selection_change=lambda event, i=index: self._selected(i, event),
            on_focus=lambda _, i=index: self._focused(i),
            on_blur=lambda _: self.on_action("notes_focus", "-1"),
        )  # Enter in a Math Box reaches the page as a key, so the box sends nothing itself

    def _focused(self, index: int) -> None:
        """The box tapped has the cursor. With the device's keys it does not type itself, so the
        page keeps every key (Enter's new line too)."""
        self.on_action("notes_focus", str(index))
        if self.device_keys():
            self.on_action("notes_focus", "-1")

    def _selected(self, index: int, event: ft.TextSelectionChangeEvent) -> None:
        start, end = event.selection.start, event.selection.end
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

    def refresh(self, notes: Notes) -> None:
        scale = self.scale()
        self.control.padding = ft.Padding.symmetric(horizontal=8 * scale, vertical=4 * scale)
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
        for index, (box, block) in enumerate(zip(self.boxes, notes.blocks, strict=True)):
            box.value = block.text
            if index == notes.current:
                box.selection = ft.TextSelection(base_offset=notes.start, extent_offset=notes.end)
                box.autofocus = notes.focused or block.math or keys
        notes.pushed = False
        self._shown, self._ids, self._scale, self._keys = notes, ids, scale, keys
