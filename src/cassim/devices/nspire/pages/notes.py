"""The Notes page: text, with Math Boxes in its lines worked out in the Problem (FR-NOTE-001).

As the emulator showed it (`docs/testing/emulator-notes-results.md`; check 6 run 14, CD1 to CD10):
ctrl+M puts a Math Box in the line at the cursor, and Enter in it shows `2+3 ▶ 5`, both sides as
2D maths. A new empty box opens on the line below, unless text follows. Esc takes an empty box and
its line away. The arrows go into a box, through its input and its answer, and out again. Changing
the input takes the answer away, as does Backspace just after it, or Del in it. The other boxes
that use a variable follow at once when Enter in a box changes it (`box_links.py`).

The page is a list of blocks: words, box, words, ..., box, words. There are always words (perhaps
none) before, between and after the boxes, so the cursor has a place there, and new lines are in the
words. A box's input is an entry line of its own (`EntrySession`), as on the Calculator page. Where
everything goes on the screen is `device/text_flow.py`'s to say: `flow` lays the page out, and the
view paints that. Not built: text formatting, colours, Chem Boxes, shapes, comments and sliders
(their menu items are greyed), and a selection that goes across a box.
"""

from __future__ import annotations

import copy
import re
from dataclasses import asdict, dataclass, field
from typing import TYPE_CHECKING, Any

from cassim.core.settings import Angle
from cassim.device.clipboard import Clipboard
from cassim.device.editor import MARK, Editor, Kind, Row, Template, linear_text
from cassim.device.editor_ast import result_row, row_from_text
from cassim.device.entry_session import EntryRules, EntrySession
from cassim.device.keys import Binding
from cassim.device.text_flow import ARROW, Flow, Piece, Place, flow
from cassim.devices.nspire.pages.written import MAX_LENGTH, WrittenPage, take_id

if TYPE_CHECKING:
    from collections.abc import Generator

    from cassim.doc.document import PageType, Problem

AUTO = "auto"  # as the document has it
_DIGITS = re.compile(r"float(?:[1-9]|1[0-2])?|fix(?:[0-9]|1[0-2])")
SHOWN = (
    ("both", "Show input & output"),
    ("output", "Hide input"),
    ("input", "Hide output"),
    ("none", "No calculation"),
)
SIGNS = (("", "None"), *((sign, sign) for sign in (ARROW, "=", "≠", "≈", "≡", "⇒")))
UNDO_STEPS = 200
_WORD = re.compile(r"\w+|[^\w\s]+")
_ENDS = {"home": False, "home_key": False, "end": True}
_WORD_MOVES = {"word_left": -1, "word_right": 1, "select_word_left": -1, "select_word_right": 1}
_STEPS = {"left": -1, "right": 1, "select_left": -1, "select_right": 1}


@dataclass
class Words:
    text: str = ""


@dataclass(frozen=True)
class Attributes:
    """A Math Box's own settings (Math box attributes, CD13)."""

    show: str = "both"  # one of SHOWN
    symbol: str = ARROW  # before the answer: one of SIGNS
    digits: str = AUTO  # Display digits and Angle, or the document's
    angle: str = AUTO

    @property
    def settings(self) -> dict[str, str]:
        """What the box is worked out with in place of the document's settings."""
        own = {"digits": self.digits, "angle": self.angle}
        return {name: value for name, value in own.items() if value != AUTO}

    def changed(self) -> dict[str, str]:
        """Those that are not as in a new box, to be saved."""
        plain = asdict(Attributes())
        return {name: value for name, value in asdict(self).items() if value != plain[name]}


def attributes_from(values: object) -> Attributes:
    """From a dialog or a file: anything that will not do is as in a new box."""
    if not isinstance(values, dict):
        return Attributes()
    allowed = {
        "show": {name for name, _ in SHOWN},
        "symbol": {name for name, _ in SIGNS},
        "angle": {angle.value for angle in Angle},
    }
    good = {name: values[name] for name in allowed if values.get(name) in allowed[name]}
    digits = values.get("digits")
    if isinstance(digits, str) and _DIGITS.fullmatch(digits):
        good["digits"] = digits
    return Attributes(**good)


@dataclass
class MathBox:
    entry: EntrySession
    id: int = field(default_factory=take_id)
    result: str = ""  # the answer, or the error
    failed: bool = False  # `result` is an error
    replacing: bool = False  # Evaluate & Replace is waiting for the engine's answer
    entered: str | None = None  # the input when Enter was last pressed in it
    typed: str = ""  # and as it was typed: 1/2, where the stacked fraction is ((1)/(2))
    approximate: bool = False  # it was ctrl+Enter: a decimal, each time it is worked out
    attributes: Attributes = Attributes()
    shown: Editor = field(default_factory=Editor)  # the answer's maths, with a cursor to copy by

    @property
    def text(self) -> str:
        return self.entry.editor.linear()

    @property
    def line(self) -> str:
        """The input as one would type it."""
        return self.typed if self.settled else self.text

    @property
    def output(self) -> str:
        """The answer, unless its attributes hide it."""
        return self.result if self.attributes.show in ("both", "output") else ""

    @property
    def settled(self) -> bool:
        """Whether the input has not been changed since Enter. If it has, there is no answer, and
        none comes until Enter is pressed in it again (CD10)."""
        return self.entered == self.text

    def drop_answer(self) -> None:
        self.result, self.failed, self.entered, self.replacing = "", False, None, False

    def answer(self, result: str, *, failed: bool) -> None:
        self.result, self.failed = result, failed
        self.shown = Editor()
        self.shown.root = _answer_row(result, failed=failed)


type Block = Words | MathBox
type _State = tuple[list[tuple[str, Row] | tuple[MathBox, Row]], int, str, int, int | None]


def _answer_row(result: str, *, failed: bool) -> Row:
    """The answer's maths; its characters when it is a message. A list is set as its brackets and
    values, so that a long one can go on to the next line."""
    row = None if failed else result_row(result)
    if row is None:
        return list(result)
    out: Row = []
    for node in copy.deepcopy(list(row)):
        if isinstance(node, Template) and node.kind is Kind.LIST:
            for index, slot in enumerate(node.slots):
                out += [",", *slot] if index else ["{", *slot]
            out.append("}")
        else:
            out.append(node)
    return out


@dataclass
class Notes(WrittenPage):
    clipboard: Clipboard = field(default_factory=Clipboard, repr=False, compare=False)
    blocks: list[Block] = field(default_factory=lambda: [Words()])
    current: int = 0  # the block with the cursor
    pos: int = 0  # the cursor, in words
    anchor: int | None = None  # the other end of what is selected in words
    answering: bool = False  # the cursor is in the box's answer, not its input
    width: float = 60.0  # of the page, in ems: the view sets it

    def __post_init__(self) -> None:
        self._undo: list[_State] = []
        self._redo: list[_State] = []
        self._group: tuple[int, str] | None = None

    def _box(self, line: str = "") -> MathBox:
        box = MathBox(EntrySession(self.clipboard, EntryRules(undo=False, nspire=True)))
        if line:
            editor = box.entry.editor
            editor.root = row_from_text(line)
            editor.pos = len(editor.root)
        return box

    # ---- the page as a whole ----------------------------------------------------------------

    @property
    def text(self) -> str:
        """The page as plain text: each Math Box with its result."""
        return "".join(
            block.text if isinstance(block, Words) else self._box_text(index, block)
            for index, block in enumerate(self.blocks)
        )

    @property
    def block(self) -> Block:
        self.current = min(max(self.current, 0), len(self.blocks) - 1)
        return self.blocks[self.current]

    @property
    def box(self) -> MathBox | None:
        """The Math Box the cursor is in, if it is in one."""
        block = self.block
        return block if isinstance(block, MathBox) else None

    @property
    def in_box(self) -> bool:
        return self.box is not None

    @property
    def editor(self) -> Editor | None:
        """The maths row the cursor is in: a box's input or its answer."""
        box = self.box
        if box is None:
            return None
        return box.shown if self.answering else box.entry.editor

    def _words(self, index: int) -> Words:
        block = self.blocks[index]
        assert isinstance(block, Words)  # words come before, between and after the boxes
        return block

    @property
    def place(self) -> Place:
        """Where the cursor is, for the page's layout."""
        editor = self.editor
        if editor is None:
            return Place(self.current, "text", self.pos)
        part = "answer" if self.answering else "input"
        return Place(self.current, part, editor.pos, tuple(editor.path))

    @property
    def span(self) -> tuple[int, int]:
        """What is selected in the text or the row the cursor is in, as positions there."""
        editor = self.editor
        if editor is not None:
            return editor.span
        other = self.pos if self.anchor is None else self.anchor
        return min(self.pos, other), max(self.pos, other)

    def _input_hidden(self, index: int, box: MathBox) -> bool:
        """Hide input: seen again while the cursor is in the box, so that it can be changed."""
        return box.attributes.show == "output" and bool(box.output) and index != self.current

    def _box_text(self, index: int, box: MathBox) -> str:
        if self._input_hidden(index, box):
            return box.output
        parts = [box.line, box.attributes.symbol, box.output] if box.output else [box.line]
        return " ".join(part for part in parts if part)

    def flow(self) -> Flow:
        """The page laid out."""
        pieces: list[Piece] = []
        for index, block in enumerate(self.blocks):
            if isinstance(block, Words):
                pieces.append(Piece(index, text=block.text))
                continue
            editor = block.entry.editor
            here = index == self.current and not self.answering
            closers = editor.missing_closers() if here else ""
            mark = None if self._input_hidden(index, block) else block.attributes.symbol
            if mark is not None:
                pieces.append(Piece(index, "input", row=editor.root, closers=closers))
            if not block.output:
                continue
            letters = all(isinstance(node, str) for node in block.shown.root)
            if letters and (block.failed or result_row(block.result) is None):
                pieces.append(Piece(index, "answer", block.result, mark=mark))
            else:
                pieces.append(Piece(index, "answer", row=block.shown.root, mark=mark))
        defined = self.session.is_defined if self.session is not None else lambda _: False
        return flow(pieces, self.width, defined)

    # ---- moving -----------------------------------------------------------------------------

    def put(self, place: Place, *, extend: bool = False) -> None:
        """The cursor at `place`; `extend` selects up to there, or to the end of the words or row
        the cursor is in when that is further on."""
        here = self.place
        same = (place.block, place.part) == (here.block, here.part)
        if extend and not same:
            order = {"text": 0, "input": 0, "answer": 1}
            on = (place.block, order[place.part]) > (here.block, order[here.part])
            editor = self.editor
            length = len(self._words(here.block).text if editor is None else editor.root)
            place, same = Place(here.block, here.part, length if on else 0), True
        if not same:
            self._let_go()
        self.current, self.answering = place.block, place.part == "answer"
        editor = self.editor
        if editor is not None:
            editor.place(place.path, place.pos, extend=extend)
            return
        if extend:
            self.anchor = self.pos if self.anchor is None else self.anchor
        else:
            self.anchor = None
        self.pos = min(max(place.pos, 0), len(self._words(self.current).text))

    def _let_go(self) -> None:
        """Nothing is selected in what the cursor leaves."""
        self.anchor = None
        editor = self.editor
        if editor is not None:
            editor.anchor, editor.selected, editor.cell_sel = None, False, None

    def click(self, argument: str, *, extend: bool = False) -> None:
        """`x,y`, in ems from the page's top left corner."""
        self._group = None
        place = self._clicked(argument)
        if place is not None:
            self.put(place, extend=extend)

    def _clicked(self, argument: str) -> Place | None:
        x, _, y = argument.partition(",")
        try:
            return self.flow().hit(float(x), float(y))
        except ValueError:
            return None

    def select_word(self, argument: str) -> None:
        """A double click selects the word there, or the token in maths."""
        place = self._clicked(argument)
        if place is None:
            return
        self.put(place)
        editor = self.editor
        if editor is not None:
            editor.select_token(place.path, place.pos)
            return
        text = self._words(self.current).text
        for found in _WORD.finditer(text):
            if found.start() <= place.pos <= found.end():
                self.anchor, self.pos = found.span()
                if place.pos < found.end():
                    return

    def point(self, argument: str) -> None:
        """A right click: the cursor goes there, unless that is in what is selected."""
        place = self._clicked(argument)
        if place is None:
            return
        low, high = self.span
        here = self.place
        same = (place.block, place.part, place.path) == (here.block, here.part, here.path)
        if not (same and low < high and low <= place.pos <= high):
            self.put(place)

    def _step(self, step: int) -> None:
        """Left or Right out of the block, or out of a box's input into its answer (CD7)."""
        box = self.box
        self._let_go()
        if box is not None and (step > 0) != self.answering and box.output:
            self.answering = not self.answering
        elif 0 <= self.current + step < len(self.blocks):
            self.current += step
            into = self.box
            self.answering = into is not None and step < 0 and bool(into.output)
        else:
            return
        editor = self.editor
        if editor is None:
            self.pos = 0 if step > 0 else len(self._words(self.current).text)
            return
        editor.path, editor.anchor = [], None
        editor.pos = 0 if step > 0 else len(editor.root)

    def _move(self, action: str) -> bool:
        """A key that moves the cursor or selects. False if this is not one."""
        if action in ("up", "down"):
            self._vertical(-1 if action == "up" else 1)
        elif self.editor is not None:
            return self._move_in_maths(action)
        elif action in _STEPS or action in _WORD_MOVES:
            self._move_in_words(action)
        elif action in _ENDS:
            self.put(self.flow().edge(self.place, end=_ENDS[action]))
        elif action in ("select_to_start", "select_to_end", "select_all"):
            length = len(self._words(self.current).text)
            fixed = self.pos if self.anchor is None else self.anchor
            self.anchor = 0 if action == "select_all" else fixed
            self.pos = 0 if action == "select_to_start" else length
        else:
            return False
        return True

    def _move_in_words(self, action: str) -> None:
        text, selecting = self._words(self.current).text, action.startswith("select")
        step = _STEPS.get(action) or _WORD_MOVES[action]
        low, high = self.span
        if not selecting and low < high and action in _STEPS:  # to that end of the selection
            self.pos, self.anchor = (low if step < 0 else high), None
            return
        at = self.pos + step
        if action in _WORD_MOVES:
            at = self._word_edge(text, step)
        if selecting:
            self.anchor = self.pos if self.anchor is None else self.anchor
            self.pos = min(max(at, 0), len(text))
        elif 0 <= at <= len(text) and at != self.pos:
            self.pos, self.anchor = at, None
        else:
            self._step(step)

    def _word_edge(self, text: str, step: int) -> int:
        if step < 0:
            return max((m.start() for m in _WORD.finditer(text) if m.start() < self.pos), default=0)
        ends = (m.end() for m in _WORD.finditer(text) if m.end() > self.pos)
        return min(ends, default=len(text))

    def _move_in_maths(self, action: str) -> bool:
        editor, box = self.editor, self.box
        assert editor is not None
        assert box is not None
        step = {"left": -1, "right": 1}.get(action)
        if step is not None and not editor.path and editor.span[0] == editor.span[1]:
            at_edge = editor.pos == (0 if step < 0 else len(editor.root))
            if at_edge and not editor.selected:
                self._step(step)
                return True
        if self.answering:
            name = "home" if action == "home_key" else action
            if name in _STEPS or name in _WORD_MOVES or name in _ENDS or name == "select_all":
                getattr(editor, name)()
                return True
            return False
        return False  # the entry line's own (`_maths_key`)

    def _vertical(self, step: int) -> None:
        editor = self.editor
        if editor is not None:  # between the parts of a fraction first
            before = (tuple(editor.path), editor.pos)
            if editor.path:
                (editor.up if step < 0 else editor.down)()
            if (tuple(editor.path), editor.pos) != before:
                return
        place = self.flow().beside(self.place, step)
        if place is not None:
            self.put(place)

    # ---- editing ----------------------------------------------------------------------------

    def _put_in(self, new: str) -> None:
        """Put `new` in place of what is selected in the words, the cursor after it."""
        low, high = self.span
        words = self._words(self.current)
        words.text = (words.text[:low] + new + words.text[high:])[:MAX_LENGTH]
        self.pos, self.anchor = min(low + len(new), len(words.text)), None

    def insert_math_box(self) -> None:
        """ctrl+M: a new empty Math Box at the cursor, which it then has; words that were selected
        go in it. In a box with an answer, that goes and the input is selected, so that typing
        replaces it (CH5); from another box, the new one goes on a line below."""
        self._remember("box")
        inside = self.box
        if inside is not None and inside.output:
            self._back_into(inside)
            inside.entry.editor.select_all()
            return
        box = self._box()
        if self.in_box:
            self._let_go()
            self.blocks[self.current + 1 : self.current + 1] = [Words("\n"), box]
            self.current += 2
        else:
            low, high = self.span
            text = self._words(self.current).text
            box.entry.editor.insert_linear(text[low:high].replace("\n", ":"))
            self.blocks[self.current : self.current + 1] = [
                Words(text[:low]),
                box,
                Words(text[high:]),
            ]
            self.current += 1
        self.anchor, self.answering = None, False

    def _take_box_away(self) -> int:
        """Remove the box with the cursor, which goes where it was: that place in the words."""
        before, after = self._words(self.current - 1), self._words(self.current + 1)
        at = len(before.text)
        self.blocks[self.current - 1 : self.current + 2] = [Words(before.text + after.text)]
        self.current, self.pos = self.current - 1, at
        self.anchor, self.answering = None, False
        return at

    def escape(self) -> bool:
        """Esc on an empty Math Box takes it away, and the line it was alone on, so the cursor is
        straight after the answer above (CD2)."""
        box = self.box
        if box is None or box.text:
            return False
        self._remember("box")
        self._take_box_away()
        words = self._words(self.current)
        if words.text == "\n" and self.current:  # the line Enter opened for it
            words.text, self.pos = "", 0
        return True

    def _backspace_in_maths(self) -> bool:
        """What Backspace does in a box that is not the entry line's own (CD8)."""
        box = self.box
        if box is not None and self.answering:
            self._back_into(box)
            return True
        if box is not None and not box.entry.editor.root:
            self._take_box_away()
            return True
        return False

    def _back_into(self, box: MathBox) -> None:
        """The answer goes, and the cursor is at the end of the input."""
        self._let_go()
        box.drop_answer()
        self.answering = False
        editor = box.entry.editor
        editor.path, editor.pos, editor.anchor = [], len(editor.root), None

    def _erase(self, *, back: bool) -> None:
        low, high = self.span
        length = len(self._words(self.current).text)
        if low < high:
            self._put_in("")
        elif back and not self.pos and self.current:
            self.current -= 1
            box = self.box
            assert box is not None
            answered = bool(box.output)
            self._back_into(box)
            if not answered and not self._backspace_in_maths():
                box.entry.backspace()
        elif back or self.pos < length:
            self.anchor = max(self.pos - 1, 0) if back else self.pos + 1
            self._put_in("")

    def evaluate(self, *, approximate: bool = False, replace: bool = False) -> bool:
        """Enter in a Math Box: it is worked out in the Problem, and a new empty box opens on the
        line below, unless text follows it (CD1, CD3). With `replace`, the answer takes the box's
        place as text. False if the cursor is not in a Math Box."""
        box = self.box
        if box is None:
            return False
        self._remember("evaluate")
        editor = box.entry.editor
        if box.text.strip():
            editor.complete_brackets()
            typed = box.line
            editor.root = row_from_text(typed)  # a typed 1/2 is drawn stacked (CD6)
            editor.path, editor.pos, editor.anchor = [], len(editor.root), None
            editor.selected, editor.cell_sel = False, None
            box.drop_answer()
            box.entered, box.typed = box.text, typed
            box.replacing, box.approximate = replace, approximate
        elif replace:
            return True  # nothing to replace
        if not replace:
            self._go_on()
        self._answer(box, wakes=True)
        self._follow(box)
        return True

    def _follow(self, changed: MathBox) -> None:
        """The other boxes that use what this one stored, worked out again at once (CH1)."""
        boxes = [b for b in self.blocks if isinstance(b, MathBox) and b is not changed]
        boxes = [box for box in boxes if box.settled and box.entered]
        if self.session is None or not boxes or not changed.typed:
            return
        from cassim.devices.nspire.pages.box_links import followers  # noqa: PLC0415

        lines = [box.typed for box in boxes]
        for number in followers(changed.typed, lines, self.session.variables()):
            self._answer(boxes[number])

    def _answer(self, box: MathBox, *, wakes: bool = False) -> None:
        """Have a box worked out, if Enter has been pressed in it and it is to be. `wakes`: it has
        been pressed now, so functions in pseudocode and Python may run."""
        if box.settled and box.entered and box.attributes.show != "none":
            own, decimal = box.attributes.settings, box.approximate
            self._work_out(box.id, box.typed, approximate=decimal, settings=own, wakes=wakes)

    def set_attributes(self, values: object) -> None:
        """Math box attributes' OK, for the box with the cursor."""
        box = self.box
        if box is None:
            return
        self._remember("attributes")
        if box.attributes.show == "none":  # an answer comes back with Enter only (CH12)
            box.drop_answer()
        box.attributes = attributes_from(values)
        self._let_go()
        self.answering = False
        box.result, box.failed = "", False
        self._answer(box)

    def _go_on(self) -> None:
        """After Enter: to the text that follows, or to a new box below."""
        after = self._words(self.current + 1)
        self._let_go()
        self.current, self.pos, self.answering = self.current + 1, 0, False
        if after.text or self.current + 1 < len(self.blocks):
            return
        self.blocks[self.current :] = [Words("\n"), self._box(), Words()]
        self.current += 1

    def _keys(self) -> set[int]:
        return {block.id for block in self.blocks if isinstance(block, MathBox)}

    def _placed(self, key: int, result: str, *, failed: bool) -> None:
        found = [n for n, b in enumerate(self.blocks) if isinstance(b, MathBox) and b.id == key]
        if not found:
            return
        (index,) = found
        box = self.blocks[index]
        assert isinstance(box, MathBox)
        if not box.settled:  # it was changed meanwhile: this answers what it was
            return
        if not box.replacing:
            box.answer(result, failed=failed)
            if self.current == index and self.answering:
                self.shown_end(box)
            return
        # Evaluate & Replace: the answer, as text, in the box's place
        before, after = self._words(index - 1).text, self._words(index + 1).text
        self.blocks[index - 1 : index + 2] = [Words(before + result + after)]
        if self.current > index + 1:
            self.current -= 2
        elif self.current >= index:
            offset = self.pos if self.current == index + 1 else 0
            self.current, self.pos = index - 1, len(before + result) + offset
            self.anchor, self.answering = None, False

    @staticmethod
    def shown_end(box: MathBox) -> None:
        box.shown.pos = len(box.shown.root)

    def recalculate(self) -> None:
        """Every Math Box again (N5: `xs` shows its new value)."""
        for block in list(self.blocks):
            if isinstance(block, MathBox):
                self._answer(block)

    def written(self) -> str:
        return self.text

    # ---- the clipboard ----------------------------------------------------------------------

    def selection(self) -> str:
        editor = self.editor
        if editor is not None:
            return linear_text(editor.selection())
        low, high = self.span
        return self._words(self.current).text[low:high]

    def selected_nodes(self) -> Row:
        """What copy takes: maths keeps its fractions."""
        editor = self.editor
        return list(self.selection()) if editor is None else editor.selection()

    # ---- undo -------------------------------------------------------------------------------

    def _state(self) -> _State:
        blocks: list[tuple[str, Row] | tuple[MathBox, Row]] = [
            (block.text, [])
            if isinstance(block, Words)
            else (copy.copy(block), copy.deepcopy(block.entry.editor.root))
            for block in self.blocks
        ]
        editor = self.editor
        pos = self.pos if editor is None or editor.path else editor.pos
        return blocks, self.current, "answer" if self.answering else "", pos, self.anchor

    def _remember(self, kind: str) -> None:
        """An undo step before a change. Typing in one block is one step, up to a space."""
        group = (self.current, kind)
        if kind == "typing" and group == self._group:
            return
        self._undo.append(self._state())
        del self._undo[:-UNDO_STEPS]
        self._redo.clear()
        self._group = group

    def step(self, *, undo: bool) -> bool:
        """Undo or redo. False if there was nothing to."""
        source, target = (self._undo, self._redo) if undo else (self._redo, self._undo)
        if not source:
            return False
        target.append(self._state())
        blocks, self.current, part, pos, self.anchor = source.pop()
        self.blocks = []
        for held, root in blocks:
            if isinstance(held, str):
                self.blocks.append(Words(held))
                continue
            editor = held.entry.editor
            editor.root, editor.path = copy.deepcopy(root), []
            editor.pos, editor.anchor = len(root), None
            editor.selected, editor.cell_sel = False, None
            self.blocks.append(held)
        self.answering, self.pos, self._group = bool(part), pos, None
        here = self.editor
        if here is not None:
            here.pos = min(pos, len(here.root))
        return True

    # ---- keys -------------------------------------------------------------------------------

    def perform(self, binding: Binding) -> bool:
        action, arg = binding.action, binding.arg
        if action in ("undo", "redo"):
            return self.step(undo=action == "undo")
        if self._move(action):
            self._group = None
            return True
        if action == "escape":
            return self.escape()
        if self.in_box or action == "approximate":
            return self._maths_key(binding)
        return self._words_key(action, arg)

    def _words_key(self, action: str, arg: str) -> bool:
        if action in ("insert", "insert_linear", "paste", "enter"):
            new = "\n" if action == "enter" else arg.replace(MARK, "")
            self._remember("typing")
            self._put_in(new)
            if new.isspace():
                self._group = None  # the next word is a step of its own
        elif action == "power":
            self._remember("typing")
            self._put_in("^" + arg)
        elif action in ("backspace", "delete"):
            self._remember(action)
            self._erase(back=action == "backspace")
        elif action in ("delete_word_left", "delete_word_right"):
            self._remember(action)
            self._move("select_word_left" if action.endswith("left") else "select_word_right")
            self._put_in("")
        elif action == "clear":  # the words with the cursor only, not the whole page
            self._remember(action)
            self._words(self.current).text, self.pos, self.anchor = "", 0, None
        elif action == "template":  # maths among words needs a box (a guess: CH3)
            self.insert_math_box()
            return self._maths_key(Binding("template", arg))
        else:
            return False
        return True

    def _maths_key(self, binding: Binding) -> bool:
        box = self.box
        action, arg = binding.action, binding.arg
        if action in ("approximate", "enter"):
            return self.evaluate(approximate=action == "approximate")
        if box is None or not box.entry.handles(action):
            return False
        moves = action in _STEPS or action in _WORD_MOVES or action in _ENDS
        moves = moves or action in ("tab", "shift_tab", "select_all", "select_cells", "copy")
        moves = moves or action in ("select_to_start", "select_to_end")
        if self.answering and action == "delete":  # it takes the whole answer (CH6)
            action = "backspace"
        if self.answering and action not in ("backspace", "clear"):
            return True  # an answer is not typed in
        if not moves:
            self._remember("typing" if action == "insert" else action)
        if action in ("backspace", "clear") and self._backspace_in_maths():
            return True
        was = box.text
        if action in ("insert", "paste") and len(arg) > 1:
            box.entry.insert_linear(arg.strip("\n").replace("\n", ":"))  # one line: `:` ends it
        else:
            box.entry.perform(binding)
        if box.text != was:
            box.drop_answer()
        return True


# ---- the page type -------------------------------------------------------------------------------


def new_notes(problem: Problem) -> Notes:
    return Notes(problem.session, clipboard=problem.clipboard)


def dump_notes(notes: Notes) -> dict[str, Any]:
    """`inline`: the new lines are in the words. Pages saved before 2026-12-27 had a box start a
    line of its own, and no such mark."""
    blocks: list[dict[str, Any]] = []
    for block in notes.blocks:
        if isinstance(block, Words):
            blocks.append({"text": block.text})
            continue
        changed = {"changed": True} if block.text.strip() and not block.settled else {}
        own = block.attributes.changed()
        held: dict[str, Any] = {"attributes": own} if own else {}
        if block.approximate and block.settled:
            held["approximate"] = True
        blocks.append({"text": block.line, "math": True, **changed, **held})
    return {"text": notes.text, "blocks": blocks, "inline": True}


def _saved_blocks(notes: Notes, data: dict[str, Any]) -> list[Block]:
    """The blocks with words before, between and after the boxes, whatever the file holds."""
    saved = data.get("blocks")
    items = [item for item in saved if isinstance(item, dict)] if isinstance(saved, list) else []
    if not items:
        text = data.get("text")  # a page saved before Math Boxes: one run of text
        return [Words(text[:MAX_LENGTH] if isinstance(text, str) else "")]
    inline = data.get("inline") is True
    blocks: list[Block] = [Words()]
    after_box = False
    for number, item in enumerate(items):
        text = str(item.get("text", ""))[:MAX_LENGTH]
        words = blocks[-1]
        assert isinstance(words, Words)
        # An older page: a line for each block, but one line of text after a box was beside it
        beside = item.get("math") is not True and after_box and "\n" not in text
        if number and not inline and not beside and (after_box or words.text or number > 1):
            words.text += "\n"
        after_box = item.get("math") is True
        if not after_box:
            words.text += text
            continue
        box = notes._box(text)
        box.attributes = attributes_from(item.get("attributes"))
        box.approximate = item.get("approximate") is True
        if item.get("changed") is not True:
            box.entered, box.typed = box.text, text
        blocks += [box, Words()]
    return blocks


def load_notes(
    _page_type: PageType, problem: Problem, data: dict[str, Any]
) -> Generator[Notes, None, Notes]:
    yield from ()
    notes = Notes(problem.session, clipboard=problem.clipboard)
    notes.blocks = _saved_blocks(notes, data)
    notes.recalculate()
    return notes
