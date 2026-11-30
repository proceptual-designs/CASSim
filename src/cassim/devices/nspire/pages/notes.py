"""The Notes page, text only (PLAN.md M4 slice 4f, FR-NOTE-001).

A page of plain text, saved with the document. It is typed into a text box in the view, which
reports what it holds and where its cursor is (`notes_text`, `notes_caret`); keys from the
on-screen keypad come here instead, and go in at the cursor. The device's Notes has maths boxes,
templates and formatting: maths boxes are a later Could, and the rest is not planned.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Generator

    from cassim.device.keys import Binding
    from cassim.doc.document import Page, PageType, Problem

MAX_LENGTH = 100_000  # characters a note keeps: a guard against a pasted book, not a design


@dataclass
class Notes:
    text: str = ""
    start: int = 0  # the cursor, or a selection from `start` to `end`
    end: int = 0
    focused: bool = False  # the text box has the keyboard: it, not the app, takes typing
    # Set when the keypad changed the text, so the view writes it back into its box; the box's
    # own typing is already there, and writing it back would move its cursor under the user.
    pushed: bool = False

    def _clamp(self) -> None:
        self.start = min(max(self.start, 0), len(self.text))
        self.end = min(max(self.end, self.start), len(self.text))

    def typed(self, text: str) -> None:
        """The text box's text, as the user typed it there."""
        self.text = text[:MAX_LENGTH]
        self._clamp()
        self.pushed = False

    def caret(self, argument: str) -> None:
        """The text box's cursor or selection: `start,end`."""
        start, _, end = argument.partition(",")
        try:
            self.start, self.end = sorted((int(start), int(end or start)))
        except ValueError:
            return
        self._clamp()

    def _replace(self, new: str) -> None:
        """Put `new` in place of the selection, the cursor after it."""
        self._clamp()
        self.text = (self.text[: self.start] + new + self.text[self.end :])[:MAX_LENGTH]
        self.start = self.end = min(self.start + len(new), len(self.text))
        self.pushed = True

    def perform(self, binding: Binding) -> bool:
        """A key from the on-screen keypad. False if the page has nothing to do with it."""
        action, arg = binding.action, binding.arg
        if action in ("insert", "insert_linear"):
            self._replace(arg)
        elif action == "enter":
            self._replace("\n")
        elif action == "backspace":
            if self.start == self.end and self.start > 0:
                self.start -= 1
            self._replace("")
        elif action == "delete":
            if self.start == self.end:
                self.end = min(self.end + 1, len(self.text))
            self._replace("")
        elif action in ("left", "right"):
            step = -1 if action == "left" else 1
            self.start = self.end = (self.start if step < 0 else self.end) + (
                step if self.start == self.end else 0
            )
            self._clamp()
            self.pushed = True
        elif action == "clear":
            self.text, self.start, self.end, self.pushed = "", 0, 0, True
        else:
            return False
        return True


def new_notes(_problem: Problem) -> Notes:
    return Notes()


def dump_notes(notes: Notes) -> dict[str, Any]:
    return {"text": notes.text}


def load_notes(
    _page_type: PageType, _problem: Problem, data: dict[str, Any]
) -> Generator[Notes, None, Notes]:
    yield from ()
    text = data.get("text")
    return Notes(text[:MAX_LENGTH] if isinstance(text, str) else "")


def notes_of(page: Page | None) -> Notes | None:
    return page.model if page is not None and isinstance(page.model, Notes) else None
