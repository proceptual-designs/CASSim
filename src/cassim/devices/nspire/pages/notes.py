"""The Notes page: text, and Math Boxes worked out in the Problem (PLAN.md M4 slice 4f,
FR-NOTE-001).

As the emulator showed it (`docs/testing/emulator-notes-results.md`, check 6 run 5): a page of
text with the cursor at the top; ctrl+M (Menu > 3 Insert > 1 Math Box) puts in a Math Box, and
Enter in one shows `2+3 ▶ 5` and opens a new empty box below it; Esc on an empty box removes it.
A box uses the Problem's variables, and shows their present values when the page is shown again.

The page is a list of blocks, each typed in a text box of the view, which reports its text and
cursor (`notes_text`, `notes_caret`); keys from the on-screen keypad come here instead, and go
in at the cursor of the block that has it. Not built: text formatting, colours, templates, Chem
Boxes, shapes, comments and sliders (their menu items are greyed).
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

    def dump(self) -> dict[str, Any]:
        return {"text": self.text, "math": True} if self.math else {"text": self.text}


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
        return "".join(
            f"{block.text} {ARROW} {block.result}\n" if block.math else block.text
            for block in self.blocks
        )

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
        self.block.text = text[:MAX_LENGTH]
        self._clamp()

    def caret(self, argument: str) -> None:
        """`index:start,end`: block `index`'s cursor or selection."""
        index, _, span = argument.partition(":")
        start, _, end = span.partition(",")
        try:
            self.current = int(index)
            self.start, self.end = sorted((int(start), int(end or start)))
        except ValueError:
            return
        self._clamp()

    def focus(self, argument: str) -> None:
        """`index` when block `index`'s box takes the keyboard, `-1` when it lets it go."""
        if argument.lstrip("-").isdigit() and int(argument) >= 0:
            self.current, self.focused = int(argument), True
        else:
            self.focused = False

    # ---- the keypad and the menu ---------------------------------------------------------

    def _replace(self, new: str) -> None:
        """Put `new` in place of the selection, the cursor after it."""
        self._clamp()
        block = self.block
        block.text = (block.text[: self.start] + new + block.text[self.end :])[:MAX_LENGTH]
        self.start = self.end = min(self.start + len(new), len(block.text))
        self.pushed = True

    def insert_math_box(self) -> None:
        """ctrl+M: a new empty Math Box after the block with the cursor, which then has it."""
        box = Block(math=True, id=self._take_id())
        self.blocks.insert(self.current + 1, box)
        self.current, self.start, self.end, self.pushed = self.current + 1, 0, 0, True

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
        if not replace:
            self.insert_math_box()
        return True

    def _placed(self, block: Block, result: str) -> None:
        block.result = result
        if block.replacing:  # Evaluate & Replace: the answer, as text, in the box's place
            block.math, block.text, block.result, block.replacing = False, result, "", False
        self.pushed = True

    def _work_out(self, block: Block, *, approximate: bool = False) -> None:
        from cassim.device.engine import RemoteSession, graph_calc_op  # noqa: PLC0415

        line = block.text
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
            if block.math and block.text.strip():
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
            text = reply["text"]
            self._placed(
                boxes[reply["index"]], text if text is not None else reply.get("error", "Error")
            )

    def escape(self) -> bool:
        """Esc on an empty Math Box takes it away (N2); the cursor goes to the block before."""
        block = self.block
        if not block.math or block.text or len(self.blocks) == 1:
            return False
        del self.blocks[self.current]
        self.current = max(self.current - 1, 0)
        self.start = self.end = len(self.block.text)
        self.pushed = True
        return True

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
            if self.start == self.end:
                if action == "backspace":
                    self.start = max(self.start - 1, 0)
                else:
                    self.end = min(self.end + 1, len(self.block.text))
            self._replace("")
        elif action in ("left", "right"):
            step = -1 if action == "left" else 1
            at = (self.start if step < 0 else self.end) + (step if self.start == self.end else 0)
            self.start = self.end = at
            self._clamp()
            self.pushed = True
        elif action == "clear":  # the block with the cursor only, not the whole page
            self.block.text, self.block.result, self.start, self.end = "", "", 0, 0
            self.pushed = True
        else:
            return False
        return True


def new_notes(problem: Problem) -> Notes:
    return Notes(problem.session)


def dump_notes(notes: Notes) -> dict[str, Any]:
    return {"text": notes.text, "blocks": [block.dump() for block in notes.blocks]}


def _saved_blocks(data: dict[str, Any]) -> list[Block]:
    saved = data.get("blocks")
    if isinstance(saved, list):
        blocks = [
            Block(str(item.get("text", ""))[:MAX_LENGTH], item.get("math") is True)
            for item in saved
            if isinstance(item, dict)
        ]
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
