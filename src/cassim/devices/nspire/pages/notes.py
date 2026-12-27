"""The Notes page: text, and Math Boxes worked out in the Problem (PLAN.md M4 slice 4f,
FR-NOTE-001).

As the emulator showed it (`docs/testing/emulator-notes-results.md`, check 6 run 5): a page of
text with the cursor at the top; ctrl+M (Menu > 3 Insert > 1 Math Box) puts in a Math Box, and
Enter in one shows `2+3 ▶ 5` and opens a new empty box below it; Esc on an empty box removes it,
and what is typed next is text on the same line, after the answer (`beside`).
A box uses the Problem's variables, and shows their present values when the page is shown again.

The page is a list of blocks, each typed in a text box of the view, which reports its text and
cursor (`notes_text`, `notes_caret`); keys from the on-screen keypad come here instead, and go
in at the cursor of the block that has it. Not built: maths drawn in 2D and its
templates, text formatting, colours, Chem Boxes, shapes, comments and sliders (their menu items
are greyed).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import count
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Generator

    from cassim.core.session import Session
    from cassim.device.engine import RemoteSession
    from cassim.device.keys import Binding
    from cassim.doc.document import Page, PageType, Problem

MAX_LENGTH = 100_000  # characters a note keeps: a guard against a pasted book, not a design
ARROW = "▶"  # between a Math Box and its result
# A Math Box's reply from the engine carries its block's id from here up, so the Graphs page,
# which shares the Problem's replies, leaves it alone (`Graphs.update`).
REPLY_BASE = 1_000_000
# Block ids are unique in the whole app, not just on a page: two Notes pages in a Problem share
# its engine replies, and each takes only the answers to its own boxes.
_IDS = count(1)


@dataclass
class Block:
    """A run of text, or a Math Box with what it worked out to."""

    text: str = ""
    math: bool = False
    result: str = ""  # a Math Box's answer, or its error
    id: int = 0  # stable while the page is open: an engine reply finds its box by it
    replacing: bool = False  # Evaluate & Replace is waiting for the engine's answer
    seen: tuple[int, int] | None = None  # the cursor its box reported without the keyboard
    entered: str | None = None  # a Math Box's text when Enter was last pressed in it

    def dump(self) -> dict[str, Any]:
        if not self.math:
            return {"text": self.text}
        changed = {"changed": True} if self.text.strip() and not self.settled else {}
        return {"text": self.text, "math": True, **changed}

    @property
    def settled(self) -> bool:
        """Whether the Math Box has not been changed since Enter. If it has, it has no answer,
        and gets none until Enter is pressed in it again (emulator check 6 run 14, CD10)."""
        return self.entered == self.text

    def drop_answer(self) -> None:
        self.result, self.entered, self.replacing = "", None, False


@dataclass
class Notes:
    session: Session | RemoteSession | None = field(default=None, repr=False, compare=False)
    blocks: list[Block] = field(default_factory=lambda: [Block()])
    current: int = 0  # the block with the cursor
    start: int = 0  # the cursor, or a selection from `start` to `end`, in that block
    end: int = 0
    focused: bool = False  # a text box has the keyboard: it, not the app, takes typing
    # Set when the page changed a block's text itself (the keypad, a Math Box's result), so the
    # view writes it back; a box's own typing is in it already, and writing it back would move
    # its cursor under the user.
    pushed: bool = False

    def __post_init__(self) -> None:
        for block in self.blocks:
            block.id = self._take_id()

    @staticmethod
    def _take_id() -> int:
        return next(_IDS)

    @property
    def text(self) -> str:
        """The page as plain text: each Math Box with its result."""
        parts: list[str] = []
        for index, block in enumerate(self.blocks):
            if block.math:
                end = " " if self.beside(index + 1) and self.blocks[index + 1].text else "\n"
                answer = f" {ARROW} {block.result}" if block.result else ""
                parts.append(f"{block.text}{answer}{end}")
            else:
                more = index + 1 < len(self.blocks) and (
                    not self.blocks[index + 1].math or self.beside(index)
                )
                parts.append(block.text + ("\n" if more and block.text else ""))
        return "".join(parts)

    def beside(self, index: int) -> bool:
        """Whether block `index` is text on the same line as the Math Box before it (N2)."""
        if not 0 < index < len(self.blocks):
            return False
        block = self.blocks[index]
        return self.blocks[index - 1].math and not block.math and "\n" not in block.text

    @property
    def block(self) -> Block:
        self.current = min(max(self.current, 0), len(self.blocks) - 1)
        return self.blocks[self.current]

    def _clamp(self) -> None:
        length = len(self.block.text)
        self.start = min(max(self.start, 0), length)
        self.end = min(max(self.end, self.start), length)

    # ---- what the view's text boxes report ----------------------------------------------

    def typed(self, argument: str) -> None:
        """`index:text`: what block `index`'s box holds, as the user typed it there."""
        index, _, text = argument.partition(":")
        if not index.isdigit() or int(index) >= len(self.blocks):
            return
        self.current = int(index)
        was, beside = self.block.text, self.beside(self.current)
        self.block.text = text[:MAX_LENGTH]
        if self.block.text != was:
            self.block.drop_answer()
            # where the typing ended; the box reports its cursor too, but perhaps not yet
            self.start = self.end = len(self.block.text) - _same_end(was, self.block.text)
        self._clamp()
        if beside and "\n" in self.block.text:
            self._new_line(was)

    def _new_line(self, was: str) -> None:
        """Enter in the text beside a Math Box: what follows goes below, at the page's edge. The
        cursor is found from what `was` there, for the box may not have reported it yet."""
        text = self.block.text
        same = _same_end(was, text)
        self.block.text, _, below = text.partition("\n")
        self.current += 1
        self.blocks.insert(self.current, Block(below, id=self._take_id()))
        self.start = self.end = max(len(below) - same, 0)
        self.pushed = True

    def caret(self, argument: str) -> None:
        """`index:start,end`: block `index`'s cursor or selection. Every box reports one when it
        is drawn, so only the block with the cursor moves it. A click elsewhere may say where
        before it says that its box has the keyboard: that is kept for `focus`."""
        index, _, span = argument.partition(":")
        start, _, end = span.partition(",")
        try:
            at = int(index)
            low, high = sorted((int(start), int(end or start)))
        except ValueError:
            return
        if at == self.current:
            self.start, self.end = low, high
            self._clamp()
        elif 0 <= at < len(self.blocks):
            self.blocks[at].seen = low, high

    def focus(self, argument: str) -> None:
        """`index` when block `index`'s box takes the keyboard, `-1` when it lets it go."""
        if argument.isdigit() and int(argument) < len(self.blocks):
            index = int(argument)
            seen = self.blocks[index].seen
            if index != self.current:
                end = len(self.blocks[index].text)
                self.start, self.end = seen or (end, end)
            self.blocks[index].seen = None
            self.current, self.focused = index, True
            self._clamp()
        else:
            self.focused = False

    # ---- the keypad and the menu ---------------------------------------------------------

    def _replace(self, new: str) -> None:
        """Put `new` in place of the selection, the cursor after it."""
        self._clamp()
        block, beside = self.block, self.beside(self.current)
        if block.math:
            new = new.strip("\n").replace("\n", ":")  # one line: `:` ends a statement there
        was = block.text
        block.text = (was[: self.start] + new + was[self.end :])[:MAX_LENGTH]
        if block.text != was:
            block.drop_answer()
        self.start = self.end = min(self.start + len(new), len(block.text))
        self.pushed = True
        if beside and "\n" in block.text:
            self._new_line(was)

    def selection(self) -> str:
        self._clamp()
        return self.block.text[self.start : self.end]

    def _join(self) -> bool:
        """Backspace at the start of text below other text: one block again. Beside a Math Box
        there is one line, so only the first line goes up there."""
        before = self.blocks[self.current - 1] if self.current else None
        if before is None or before.math or self.block.math or self.start or self.end:
            return False
        at = len(before.text)
        going, more, rest = self.block.text, "", ""
        if self.beside(self.current - 1):
            going, more, rest = going.partition("\n")
        before.text = (before.text + going)[:MAX_LENGTH]
        if more:
            self.block.text = rest
        else:
            del self.blocks[self.current]
        self.current, self.start, self.end, self.pushed = self.current - 1, at, at, True
        return True

    def _back_to_box(self) -> bool:
        """Backspace straight after a worked-out Math Box takes its answer away and goes into
        it; Backspace in an empty one takes the box away, leaving its line (CD8)."""
        block, before = self.block, self.blocks[self.current - 1] if self.current else None
        if block.math and not block.text:
            block.math = False
            self.pushed = True
            return True
        after = self.beside(self.current) and not self.start and not self.end
        if before is None or not after:
            return False
        before.drop_answer()
        if not block.text:
            del self.blocks[self.current]
        self.current -= 1
        self.start = self.end = len(before.text)
        self.pushed = True
        return True

    def _erase(self, *, back: bool) -> None:
        if back and (self._join() or self._back_to_box()):
            return
        if self.start == self.end:
            if back:
                self.start = max(self.start - 1, 0)
            else:
                self.end = min(self.end + 1, len(self.block.text))
        self._replace("")

    def takes(self, binding: Binding) -> bool:
        """A key the page must do itself although a text box has the keyboard: the box knows
        nothing of the block before it."""
        return binding.action == "backspace" and (self._join() or self._back_to_box())

    def insert_math_box(self) -> None:
        """ctrl+M: a new empty Math Box at the cursor, which it then has. Text after the cursor
        goes on after the box (CD3); from another box, it goes below the line."""
        self._clamp()
        if not self.block.math and self.end < len(self.block.text):
            self._split_round_box()
            return
        at = self.current + (2 if self.beside(self.current + 1) else 1)
        self.blocks.insert(at, Block(math=True, id=self._take_id()))
        self.current, self.start, self.end, self.pushed = at, 0, 0, True

    def _split_round_box(self) -> None:
        block = self.block
        after, more, below = block.text[self.end :].partition("\n")
        block.text = block.text[: self.start]
        new = [Block(math=True, id=self._take_id())]
        if after or more:
            new.append(Block(after, id=self._take_id()))
        if more:
            new.append(Block(below, id=self._take_id()))
        # A line's end before the box is the box's own; with no text left there it has the place
        at = self.current + bool(block.text)
        block.text = block.text.removesuffix("\n")
        self.blocks[at : self.current + 1] = new
        self.current, self.start, self.end, self.pushed = at, 0, 0, True

    def evaluate(self, *, approximate: bool = False, replace: bool = False) -> bool:
        """Enter in a Math Box: its text worked out in the Problem, and a new empty box after
        it (graphs N2). With `replace`, the answer takes the box's place as text. False if the
        cursor is not in a Math Box."""
        block = self.block
        if not block.math:
            return False
        if block.text.strip():
            # in the browser the answer comes back later; an empty box has nothing to replace
            block.replacing = replace
            self._work_out(block, approximate=approximate)
        if replace:
            return True
        if self.beside(self.current + 1) and self.blocks[self.current + 1].text:
            # text goes on after the box: no new one, and the cursor is between them (CD3)
            self.current, self.start, self.end, self.pushed = self.current + 1, 0, 0, True
        else:
            self.insert_math_box()
        return True

    def _placed(self, block: Block, result: str) -> None:
        """An answer beside its box, which the view shows without drawing the boxes again: it may
        come while the user types in the next one, and a box drawn again loses what is typed."""
        block.result = result
        if block.replacing:  # Evaluate & Replace: the answer, as text, in the box's place
            block.math, block.text, block.result, block.replacing = False, result, "", False
            self.pushed = True

    def _work_out(self, block: Block, *, approximate: bool = False) -> None:
        from cassim.device.engine import RemoteSession, graph_calc_op  # noqa: PLC0415

        line = block.entered = block.text
        session = self.session
        if session is None:
            return
        if isinstance(session, RemoteSession):
            op = graph_calc_op(REPLY_BASE + block.id, line, approximate=approximate)
            session.outbox.append(op)
            return
        done = session.preview(line, approximate=approximate, based=True)
        self._placed(block, done.text if done.error is None else done.error)

    def recalculate(self) -> None:
        """Every Math Box again: the page is shown, and the Problem's variables may have
        changed meanwhile (N5: `xs` shows its new value)."""
        for block in self.blocks:
            if block.math and block.text.strip() and block.settled:
                self._work_out(block)

    def take_replies(self) -> None:
        """Place the engine's answers to this page's Math Boxes."""
        from cassim.device.engine import RemoteSession  # noqa: PLC0415

        session = self.session
        if not isinstance(session, RemoteSession):
            return
        inbox = session.graph_calc_inbox
        boxes = {REPLY_BASE + block.id: block for block in self.blocks}
        mine = [reply for reply in inbox if reply["index"] in boxes]
        if not mine:
            return
        inbox[:] = [reply for reply in inbox if reply["index"] not in boxes]
        for reply in mine:
            block, text = boxes[reply["index"]], reply["text"]
            if (
                block.settled or not block.math
            ):  # else it was changed meanwhile: this answers what it was
                self._placed(block, text if text is not None else reply.get("error", "Error"))

    def escape(self) -> bool:
        """Esc on an empty Math Box takes it away (N2). The cursor goes to the text before it, or
        after the answer of the Math Box before it, for text on the same line."""
        block = self.block
        if not block.math or block.text or len(self.blocks) == 1:
            return False
        del self.blocks[self.current]
        self.pushed = True
        if self.current and self.blocks[self.current - 1].math:
            if not self.beside(self.current):
                self.blocks.insert(self.current, Block(id=self._take_id()))
            self.start = self.end = 0
        else:
            self.current = max(self.current - 1, 0)
            self.start = self.end = len(self.block.text)
        return True

    def point(self, argument: str) -> None:
        """A right-click on block `index`, which then has the cursor (at its end if it did not
        have it), or below the last one (`-1`)."""
        index = int(argument) if argument.isdigit() else len(self.blocks) - 1
        if argument and index != self.current and index < len(self.blocks):
            self.current = index
            self.start = self.end = len(self.block.text)

    def perform(self, binding: Binding) -> bool:
        """A key from the on-screen keypad. False if the page has nothing to do with it."""
        action, arg = binding.action, binding.arg
        if action in ("insert", "insert_linear"):
            self._replace(arg)
        elif action == "enter":
            # a text box with the keyboard has put in its own new line
            if not self.evaluate() and not self.focused:
                self._replace("\n")
        elif action == "approximate":
            self.evaluate(approximate=True)
        elif action == "escape":
            self.escape()
        elif action in ("backspace", "delete"):
            self._erase(back=action == "backspace")
        elif action in ("left", "right"):
            step = -1 if action == "left" else 1
            at = (self.start if step < 0 else self.end) + (step if self.start == self.end else 0)
            self.start = self.end = at
            self._clamp()
            self.pushed = True
        elif action == "clear":  # the block with the cursor only, not the whole page
            self.block.drop_answer()
            self.block.text, self.start, self.end = "", 0, 0
            self.pushed = True
        else:
            return False
        return True


def _same_end(was: str, now: str) -> int:
    """How many characters at the end of a text its last change left alone."""
    same = 0
    while same < min(len(was), len(now)) and was[-1 - same] == now[-1 - same]:
        same += 1
    return same


def new_notes(problem: Problem) -> Notes:
    return Notes(problem.session)


def dump_notes(notes: Notes) -> dict[str, Any]:
    return {"text": notes.text, "blocks": [block.dump() for block in notes.blocks]}


def _saved_blocks(data: dict[str, Any]) -> list[Block]:
    saved = data.get("blocks")
    if isinstance(saved, list):
        items = [item for item in saved if isinstance(item, dict)]
        blocks = [
            Block(str(item.get("text", ""))[:MAX_LENGTH], item.get("math") is True)
            for item in items
        ]
        for item, block in zip(items, blocks, strict=True):
            if block.math and item.get("changed") is not True:
                block.entered = block.text
        if blocks:
            return blocks
    text = data.get("text")  # a page saved before Math Boxes: one run of text
    return [Block(text[:MAX_LENGTH] if isinstance(text, str) else "")]


def load_notes(
    _page_type: PageType, problem: Problem, data: dict[str, Any]
) -> Generator[Notes, None, Notes]:
    yield from ()
    notes = Notes(problem.session, _saved_blocks(data))
    notes.recalculate()
    return notes


def notes_of(page: Page | None) -> Notes | None:
    return page.model if page is not None and isinstance(page.model, Notes) else None
