"""The Notes page's view: one text box that fills the screen (`pages/notes`, PLAN.md M4 4f).

The box keeps what is typed into it, and reports its text and its cursor to the page. While it
has the focus the app leaves typing to it (`app._NOTE_KEYS`); keys from the on-screen keypad go
to the page, which puts them in at the cursor and has the view write the text back.
"""

from __future__ import annotations

from collections.abc import Callable

import flet as ft

from cassim.app.theme import Theme
from cassim.device.keys import Action
from cassim.devices.nspire.pages.notes import Notes


class NotesView:
    def __init__(
        self, theme: Theme, on_action: Callable[[Action, str], None], scale: Callable[[], float]
    ) -> None:
        self.theme = theme
        self.on_action = on_action
        self.scale = scale
        self.box = ft.TextField(
            multiline=True,
            min_lines=8,
            expand=True,
            border=ft.InputBorder.NONE,
            hint_text="Type a note",
            autocorrect=False,
            on_change=lambda event: self.on_action("notes_text", event.control.value or ""),
            on_selection_change=self._selected,
            on_focus=lambda _: self.on_action("notes_focus", "1"),
            on_blur=lambda _: self.on_action("notes_focus", "0"),
        )
        self.control = ft.Container(self.box, expand=True)
        self._shown: Notes | None = None

    def _selected(self, event: ft.TextSelectionChangeEvent) -> None:
        selection = event.selection
        start, end = selection.start, selection.end
        if start is not None and end is not None:
            self.on_action("notes_caret", f"{start},{end}")

    def refresh(self, notes: Notes) -> None:
        scale = self.scale()
        self.box.text_size = 14 * scale
        self.box.color = self.theme.screen_text
        self.box.cursor_color = self.theme.accent
        self.control.padding = ft.Padding.symmetric(horizontal=8 * scale, vertical=4 * scale)
        # A new page, or the keypad changed the text: write it into the box. The box's own
        # typing is in it already, and writing it back would move its cursor.
        if notes is not self._shown or notes.pushed:
            self.box.value = notes.text
            self.box.selection = ft.TextSelection(base_offset=notes.start, extent_offset=notes.end)
            notes.pushed = False
            self._shown = notes
