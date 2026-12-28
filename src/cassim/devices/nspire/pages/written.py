"""What the pages that are written on share: Notes (`pages/notes`) and the Program Editor
(`pages/program`).

Both send lines to the Problem to be worked out, which in the browser are answered later, and take
the keypad's keys. `TextPage` is a page of plain text typed in a text box of the view, which
reports its text and cursor (`notes_text`, `notes_caret`, `notes_focus`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import count
from typing import TYPE_CHECKING

from cassim.device.engine import RemoteSession, graph_calc_op, wake_code

if TYPE_CHECKING:
    from cassim.core.session import Session
    from cassim.device.engine import GraphCalcReply
    from cassim.device.keys import Binding
    from cassim.doc.document import Page

MAX_LENGTH = 100_000  # characters a page keeps: a guard against a pasted book, not a design
# A line's reply from the engine carries its id from here up, so the Graphs page, which shares
# the Problem's replies, leaves it alone (`Graphs.update`).
REPLY_BASE = 1_000_000
# The ids are unique in the whole app, not just on a page: two pages in a Problem share its
# engine replies, and each takes only the answers to its own lines.
_IDS = count(1)


def take_id() -> int:
    return next(_IDS)


@dataclass
class WrittenPage:
    session: Session | RemoteSession | None = field(default=None, repr=False, compare=False)
    focused: bool = field(default=False, compare=False)  # a text box of the view has the keyboard

    # ---- lines for the Problem ------------------------------------------------------------

    def _work_out(
        self,
        key: int,
        line: str,
        *,
        approximate: bool = False,
        settings: dict[str, str] | None = None,
        wakes: bool = False,
    ) -> None:
        """Have the Problem work `line` out: `_placed` is told the answer, now or later.
        `settings` hold for this line alone. `wakes`: the person asked for it now, so functions in
        pseudocode and Python may run from now on."""
        session = self.session
        if session is None:
            return
        if isinstance(session, RemoteSession):
            session.outbox.append(
                graph_calc_op(
                    REPLY_BASE + key, line, approximate=approximate, settings=settings, wakes=wakes
                )
            )
            return
        if wakes:
            wake_code(session)
        done = session.preview(line, approximate=approximate, based=True, changes=settings)
        failed = done.error is not None
        self._placed(key, done.error if done.error is not None else done.text, failed=failed)

    def _placed(self, key: int, result: str, *, failed: bool) -> None:
        raise NotImplementedError

    def _keys(self) -> set[int]:
        """The ids of the lines whose answers this page wants."""
        raise NotImplementedError

    def take_replies(self) -> None:
        """Place the engine's answers to this page's lines."""
        session = self.session
        if not isinstance(session, RemoteSession):
            return
        inbox: list[GraphCalcReply] = session.graph_calc_inbox
        keys = self._keys()
        mine = [reply for reply in inbox if reply["index"] - REPLY_BASE in keys]
        if not mine:
            return
        inbox[:] = [reply for reply in inbox if reply not in mine]
        for reply in mine:
            text = reply["text"]
            said = reply.get("error", "Error") if text is None else text
            self._placed(reply["index"] - REPLY_BASE, said, failed=text is None)

    def focus(self, argument: str) -> None:
        """`1` when the view's text box takes the keyboard, `0` when it lets it go."""
        self.focused = argument == "1"

    def recalculate(self) -> None:
        """The page is shown, and the Problem's variables may have changed meanwhile."""

    # ---- what the menus and keys need -----------------------------------------------------

    @property
    def in_box(self) -> bool:
        """Whether the cursor is in a Math Box."""
        return False

    def written(self) -> str:
        """The page as plain text (its picture in the page sorter)."""
        raise NotImplementedError

    def selection(self) -> str:
        raise NotImplementedError

    def perform(self, binding: Binding) -> bool:
        """A key. False if the page has nothing to do with it."""
        raise NotImplementedError


@dataclass
class TextPage(WrittenPage):
    text: str = ""
    start: int = 0  # the cursor, or a selection from `start` to `end`
    end: int = 0
    # Set when the page changed the text itself (the keypad, a mistake's place), so the view
    # writes it back; the box's own typing is in it already, and writing it back would move its
    # cursor under the user.
    pushed: bool = False
    id: int = field(default_factory=take_id, compare=False)

    def _keys(self) -> set[int]:
        return {self.id}

    def _clamp(self) -> None:
        length = len(self.text)
        self.start = min(max(self.start, 0), length)
        self.end = min(max(self.end, self.start), length)

    # ---- what the view's text box reports ---------------------------------------------------

    def typed(self, text: str) -> None:
        """What the box holds, as the user typed it there."""
        self.text = text[:MAX_LENGTH]
        self._clamp()

    def caret(self, span: str) -> None:
        """`start,end`: the box's cursor or selection."""
        start, _, end = span.partition(",")
        try:
            self.start, self.end = sorted((int(start), int(end or start)))
        except ValueError:
            return
        self._clamp()

    # ---- the keypad -------------------------------------------------------------------------

    def written(self) -> str:
        return self.text

    def selection(self) -> str:
        self._clamp()
        return self.text[self.start : self.end]

    def replace(self, new: str) -> None:
        """Put `new` in place of the selection, the cursor after it."""
        self._clamp()
        self.text = (self.text[: self.start] + new + self.text[self.end :])[:MAX_LENGTH]
        self.start = self.end = min(self.start + len(new), len(self.text))
        self.pushed = True

    def _erase(self, *, back: bool) -> None:
        if self.start == self.end:
            if back:
                self.start = max(self.start - 1, 0)
            else:
                self.end = min(self.end + 1, len(self.text))
        self.replace("")

    def perform(self, binding: Binding) -> bool:
        action, arg = binding.action, binding.arg
        if action in ("insert", "insert_linear"):
            self.replace(arg)
        elif action == "enter":
            if not self.focused:  # the box with the keyboard has put in its own new line
                self.replace("\n")
        elif action in ("backspace", "delete"):
            self._erase(back=action == "backspace")
        elif action in ("left", "right"):
            step = -1 if action == "left" else 1
            at = (self.start if step < 0 else self.end) + (step if self.start == self.end else 0)
            self.start = self.end = at
            self._clamp()
            self.pushed = True
        elif action in ("up", "down"):
            at = self.start if action == "up" else self.end
            self.start = self.end = line_away(self.text, at, -1 if action == "up" else 1)
            self.pushed = True
        elif action == "clear":
            self.text, self.start, self.end, self.pushed = "", 0, 0, True
        else:
            return False
        return True


def line_away(text: str, at: int, step: int) -> int:
    """The place in the line `step` below that of `at`, as far along it; where there is no such
    line, the start or the end of the text."""
    lines = text.split("\n")
    before = text[:at].split("\n")
    number = len(before) - 1 + step
    if number < 0:
        return 0
    if number >= len(lines):
        return len(text)
    return sum(len(line) + 1 for line in lines[:number]) + min(len(before[-1]), len(lines[number]))


def written_of(page: Page | None) -> WrittenPage | None:
    return page.model if page is not None and isinstance(page.model, WrittenPage) else None
