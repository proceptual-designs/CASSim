"""Main's entry line as 2D (template) input: the shared maths editor with the ClassPad's keys
and line forms (SDD-16 section 4.3; guide digest section 2.4).

The soft keyboard's Line key chooses between this and line input. Here a key with a template
(the fraction, root, power, logarithm, derivative, integral, limit, sum, product and matrix
keys) puts its template at the cursor with empty boxes, and every other key types its text.
What is calculated, kept in the history and saved is the entry's line form in the ClassPad's
syntax (`text`), so the engine, the documents and line input all read the same thing.

Pure Python: no Flet.
"""

from __future__ import annotations

import copy
from typing import TYPE_CHECKING

from cassim.device.editor import Editor, Template, format_target, linear_text
from cassim.device.editor_ast import row_from_text
from cassim.device.entry_session import EntryRules, EntrySession
from cassim.device.keys import Binding
from cassim.device.templates import GRIDS, Kind, spec_of, using
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad.dialect.syntax import SYNTAX
from cassim.devices.classpad.dialect.templates import NAME

if TYPE_CHECKING:
    from collections.abc import Sequence

    from cassim.device.editor import Row

# The template each soft key puts in (an `EntrySession.template` spec), by the key's label.
# `exp` is ⅇ to a power. x² and x⁻¹ are not templates: they type `^2` and `^(-1)` (check 2, K3).
TEMPLATES: dict[str, str] = {
    "■/■": "fraction",
    "■°■'■\"": "dms",
    "√■": "root",
    "■^■": "power",
    "e^■": "exp",
    "log■(■)": "log",
    "ⁿ√■": "nth_root",
    "|■|": "abs",
    "d/d■": "derivative",
    "d²/d■²": "derivative2",
    "∫": "integral",
    "lim": "limit",
    "Σ": "sum",
    "Π": "product",
    "[■ ■]": "matrix:1,2",
    "[■;■]": "matrix:2,1",
    "[■■;■■]": "matrix:2,2",
    "{■■": "piecewise:2",
    "{■": "solve_system",
    "ℱ": "fourier",  # noqa: RUF001 (the key's own label) F□(□)[□] (check 3, N14)
    "Γ": "gamma",  # two equations and a box for the variables (tutorials check, CT14)
}
# The boxes ▶ goes through, in order, where they are not simply the template's slots in turn:
# an integral's integrand then its variable, its bounds only by a tap (check 2, K4); a sum's and
# a product's variable, lower bound and expression, the upper bound only by a tap; a limit's
# variable, point and expression (the ClassPad's limit template has no direction, K5).
WALKS: dict[Kind, tuple[int, ...]] = {
    Kind.INTEGRAL: (2, 3),
    Kind.SUM: (0, 1, 3),
    Kind.PRODUCT: (0, 1, 3),
    Kind.LIMIT: (0, 1, 3),
    # ▶ from either row goes to the variables (CT14; check 5 P21: row 2 only by ▼ or a tap);
    # ◀ from the variables to row 1 is a guess
    Kind.SOLVE_SYSTEM: (0, 2),
}
# The boxes ▲ and ▼ go between (`Editor2D.up`): lower bound, upper bound, and the body that a
# bound goes back to
BOUNDS: dict[Kind, tuple[int, int, int]] = {
    Kind.INTEGRAL: (0, 1, 2),
    Kind.SUM: (1, 2, 3),
    Kind.PRODUCT: (1, 2, 3),
}

# A computer's keys (`cassim.app.keyboard.key_name`) and what each does to the entry line
KEYMAP: dict[str, Binding] = {
    "Backspace": Binding("backspace"),
    "Delete": Binding("delete"),
    "ArrowLeft": Binding("left"),
    "ArrowRight": Binding("right"),
    "ArrowUp": Binding("up"),
    "ArrowDown": Binding("down"),
    "Home": Binding("home"),
    "End": Binding("end"),
    # Tab and Shift+Tab do nothing in the entry line (check 2, K21), but stay the page's, so
    # the browser does not move the focus with them
    "Tab": Binding("escape"),
    "shift+Tab": Binding("escape"),
    "shift+ArrowLeft": Binding("select_left"),
    "shift+ArrowRight": Binding("select_right"),
    "shift+Home": Binding("select_to_start"),
    "shift+End": Binding("select_to_end"),
    "ctrl+ArrowLeft": Binding("word_left"),
    "ctrl+ArrowRight": Binding("word_right"),
    "ctrl+a": Binding("select_all"),
    "ctrl+z": Binding("undo"),
    "ctrl+y": Binding("redo"),  # Ctrl+Shift+Z too: the app names it so
}
_VARIABLES = 2  # the simultaneous equations template's box after the bar
_MARK = chr(0xFFFF)  # stands for the selection while the line round it is written


class ClassPadEditor(Editor):
    """The shared 2D editor with the ClassPad's ways (ClassPad check 2, part K): a typed `^` is
    text, the fraction key never takes the term before it, ▶ and ◀ go through a template's
    boxes in the device's order (`WALKS`; a matrix's along its row), and Backspace at the start
    of a box steps out of it, leaving the template."""

    def insert(self, char: str) -> None:
        if char != "^" or self.in_string:
            super().insert(char)
            return
        self._unselect(replace=True)  # a typed ^ stays text: `3^4`, `ans^` (K15, K21)
        if self.ans_prefix and char in self.ans_operators and not self.root:
            self.root.extend(self.ans_text)
            self.pos = len(self.ans_text)
        self.row().insert(self.pos, char)
        self.pos += 1

    def insert_template(self, kind: Kind, shape: tuple[int, int] = (2, 2)) -> None:
        if kind is Kind.FRACTION and self.anchor is None:
            self._unselect(replace=True)  # a new empty fraction, the cursor in its top (K2)
            self.row().insert(self.pos, Template.empty(kind))
            self._enter(self.pos, 0)
            return
        super().insert_template(kind, shape)
        if kind in WALKS:
            self.path[-1] = (self.path[-1][0], WALKS[kind][0])

    def backspace(self) -> None:
        plain = self.cell_sel is None and self.anchor is None and not self.selected
        if plain and self.pos == 0 and self.path:
            kind = self._parent().kind
            if kind is not Kind.LIST and kind not in GRIDS:
                index, _ = self.path.pop()  # out of the box; the template stays (K7)
                self.pos = index
                return
        super().backspace()

    def right(self) -> None:
        if self.cell_sel is not None or self.anchor is not None:
            super().right()
            return
        row = self.row()
        if self.pos < len(row) and isinstance(row[self.pos], Template):
            node = row[self.pos]
            assert isinstance(node, Template)
            self._unselect()
            self._enter(self.pos, _first_box(node))
            return
        if self.pos < len(row) or not self.path:
            super().right()
            return
        self._unselect()
        index, slot = self.path[-1]
        after = _box_after(self._parent(), slot)
        if after is None:
            self.path.pop()
            self.pos = index + 1
        else:
            self.path[-1] = (index, after)
            self.pos = 0

    def up(self) -> None:
        if not (self._to_row(up=True) or self._to_bound(up=True)):
            super().up()

    def down(self) -> None:
        if not (self._to_row(up=False) or self._to_bound(up=False)):
            super().down()

    def _to_row(self, *, up: bool) -> bool:
        """▲ and ▼ between the simultaneous equations' two rows (▼ from row 1 goes to row 2:
        CT14); in the variables' box they do nothing (a guess)."""
        if not self.path or self.cell_sel is not None:
            return False
        if self._parent().kind is not Kind.SOLVE_SYSTEM:
            return False
        index, slot = self.path[-1]
        target = slot if slot == _VARIABLES else (0 if up else 1)
        if target != slot:
            self._unselect()
            self.path[-1] = (index, target)
            self.pos = min(self.pos, len(self.row()))
        return True

    def _to_bound(self, *, up: bool) -> bool:
        """▲ and ▼ in an integral, a sum or a product: from its body ▲ goes to the upper bound
        and ▼ to the lower, and from a bound the other way goes back to the body, at its end.
        ▶ passes the bounds on the device (check 2, K4), so they were reached only by a tap
        (Simon, 2026-12-05, CCP6: "had to use the mouse to get into the integral's limits").
        A guess: how the device's own ▲ and ▼ move here is to be checked on the emulator."""
        if not self.path or self.cell_sel is not None:
            return False
        index, slot = self.path[-1]
        bounds = BOUNDS.get(self._parent().kind)
        if bounds is None:
            return False
        lower, upper, body = bounds
        if slot == (lower if up else upper):
            target = body
        elif slot in (lower, upper):
            return True  # already as far as it goes
        else:
            target = upper if up else lower
        self._unselect()
        self.path[-1] = (index, target)
        self.pos = len(self.row())
        return True

    def left(self) -> None:
        if self.cell_sel is not None or self.anchor is not None:
            super().left()
            return
        row = self.row()
        if self.pos and isinstance(row[self.pos - 1], Template):
            node = row[self.pos - 1]
            assert isinstance(node, Template)
            self._unselect()
            self._enter(self.pos - 1, _last_box(node), at_end=True)
            return
        if self.pos or not self.path:
            super().left()
            return
        self._unselect()
        index, slot = self.path[-1]
        before = _box_before(self._parent(), slot)
        if before is None:
            self.path.pop()
            self.pos = index
        else:
            self.path[-1] = (index, before)
            self.pos = len(self.row())


def _first_box(node: Template) -> int:
    return WALKS[node.kind][0] if node.kind in WALKS else 0


def _last_box(node: Template) -> int:
    if node.kind in WALKS:
        return WALKS[node.kind][-1]
    if node.kind in GRIDS:
        return node.cols - 1 if node.cols else 0  # the end of the first row
    return len(node.slots) - 1


def _box_after(node: Template, slot: int) -> int | None:
    """The box ▶ goes to from the end of `slot`, or None when it leaves the template."""
    if node.kind in WALKS:  # a box off the walk (a bound reached by a tap) joins it
        return next((box for box in WALKS[node.kind] if box > slot), None)
    if node.kind in GRIDS:  # along the row, then out (K4, G9a)
        return slot + 1 if node.cols and (slot + 1) % node.cols else None
    if spec_of(node.kind).walked and slot + 1 < len(node.slots):
        return slot + 1
    return None


def _box_before(node: Template, slot: int) -> int | None:
    """The box ◀ goes to from the start of `slot`, or None when it leaves the template."""
    if node.kind in WALKS:
        return next((box for box in reversed(WALKS[node.kind]) if box < slot), None)
    if node.kind in GRIDS:
        return slot - 1 if node.cols and slot % node.cols else None
    if spec_of(node.kind).walked and slot:
        return slot - 1
    return None


class Entry2D:
    """The 2D entry line: an editor with undo and a clipboard, in the ClassPad's line forms.
    Main's writes `ans` before an operator on an empty line; a Graph Editor line (`ans`
    false) does not, as the device's does not (its keys type no `ans` there)."""

    def __init__(self, *, ans: bool = True) -> None:
        # An operator first on an empty line works on the last answer: the device writes `ans`
        # in front of it (ClassPad Manager, Simon 2026-12-04), for the operators the dialect
        # reads that way
        self.ans = ans
        rules = EntryRules(
            ans_prefix=ans,
            ans_text="ans",
            ans_operators=SYNTAX.ans_before,
            editor_type=ClassPadEditor,
        )
        self.session: EntrySession = EntrySession(rules=rules)

    @property
    def editor(self) -> Editor:
        return self.session.editor

    @property
    def empty(self) -> bool:
        return self.editor.is_empty

    def text(self) -> str:
        """The entry in line form, as the ClassPad's syntax reads it."""
        return _line(self.editor.root)

    def selected_text(self) -> str:
        """The selection in line form ("" when nothing is selected)."""
        return _line(self.editor.selection())

    def load(self, text: str, *, as_text: bool = False) -> None:
        """Replace the entry with line-form `text`, drawn with templates where it has them, or
        `as_text`, character by character, as Line off leaves what was typed with Line on
        (check 2, K9); the cursor goes to its end and undo starts again."""
        editor = self.session.reset()
        if as_text:
            editor.root = list(text)
        else:
            editor.root = row_from_text(text, NAME) if text else []
        editor.end()

    def clear(self) -> None:
        """An empty entry line; Undo brings the old one back."""
        if not self.empty:
            self.session.clear()

    # ---- keys -------------------------------------------------------------------------------

    def press(self, key: kb.Key) -> None:
        """A soft or keypad key that types: its template, or its text."""
        session = self.session
        spec = TEMPLATES.get(key.label, "")
        if spec == "exp":
            session.insert("ⅇ")
            session.template("power")
        elif spec == "power":
            # The power key draws an empty base and starts in the exponent, with no ans even on
            # an empty line; ◀ from the exponent's start goes to where the base is typed
            # (check 2, K3, K15, K18 and follow-up 7)
            session.template("power")
        elif spec.startswith(("matrix:", "piecewise:")) and self._grow(spec):
            pass  # in a matrix (or piecewise) already: the key made it bigger
        elif spec:
            session.template(spec)
        else:
            if key.label == "−" and self.empty and self.ans:
                session.insert("ans")  # the minus key too writes ans (CT "also seen", K16)
            session.insert(key.text)
            for _ in range(key.back):
                session.move("left")

    def move(self, name: str) -> None:
        """The keypad's cursor keys. The arrows walk the boxes the ClassPad's own templates say
        they do (degrees, minutes and seconds), as the computer's arrows do in `key`."""
        with using(NAME):
            self.session.move(name)

    def _grow(self, spec: str) -> bool:
        """A matrix key pressed with the cursor in a matrix's cell makes that matrix bigger, as
        on the device: the row matrix key adds a column, the column matrix key a row, and the
        2 by 2 key one of each; the cursor goes to the new column's cell in its row, or the new
        row's first cell (check 2, K6, K22). The piecewise key in a piecewise adds a row (K14).
        False when not in one."""
        editor = self.editor
        kind = Kind.PIECEWISE if spec.startswith("piecewise") else Kind.MATRIX
        # The nearest one the cursor is inside, however deep in a cell's own templates
        row, found = editor.root, None
        for depth, (at, into) in enumerate(editor.path):
            node = row[at]
            assert isinstance(node, Template)
            if node.kind is kind:
                found = (depth, node)
            row = node.slots[into]
        if found is None:
            return False
        depth, grid = found
        shape = spec.partition(":")[2]
        more_rows, more_cols = {"1,2": (0, 1), "2,1": (1, 0)}.get(shape, (1, 1))
        if kind is Kind.PIECEWISE:
            more_rows, more_cols = 1, 0

        def grow() -> None:
            cols = grid.cols
            wide = cols + more_cols
            cells: list[Row] = []
            for start in range(0, len(grid.slots), cols):
                cells += grid.slots[start : start + cols] + [[] for _ in range(more_cols)]
            cells += [[] for _ in range(more_rows * wide)]
            index, slot = editor.path[depth]
            row = slot // cols
            old_rows = len(grid.slots) // cols
            grid.slots[:] = cells
            grid.cols = wide
            editor.cell_sel = None
            moved = old_rows * wide if more_rows else row * wide + cols
            del editor.path[depth:]
            editor.path.append((index, moved))
            editor.pos = 0

        self.session.edit("other", grow)
        return True

    def type_text(self, text: str) -> None:
        """Text typed or pasted as it is (a `^` opens an exponent)."""
        if len(text) > 1:
            self.session.insert_linear(text)
        else:
            self.session.insert(text)

    def place(self, path: Sequence[tuple[int, int]], pos: int, *, extend: bool = False) -> None:
        """A tap in the drawn line puts the cursor there; `extend` selects up to it."""
        self.session.place(format_target(path, pos), extend=extend)

    def around_selection(self) -> tuple[str, str, str]:
        """The line form before the selection, of it, and after it; with nothing selected the
        middle is empty and the line is split at the cursor."""
        marked = copy.deepcopy(self.editor)
        marked.paste([_MARK])
        before, _, after = _line(marked.root).partition(_MARK)
        chosen, whole = self.selected_text(), self.text()
        # The mark is not a term, so a `*` the line form puts between a term and a template
        # beside it (`x*abs(y)`) is missing from the marked text: put it back
        for left in ("", "*"):
            for right in ("", "*"):
                if before + left + chosen + right + after == whole:
                    return before + left, chosen, right + after
        return before, chosen, after

    def key(self, name: str) -> bool:
        """A computer's key. False when it is not the entry line's (the app has others)."""
        binding = KEYMAP.get(name)
        if binding is not None:
            with using(NAME):  # the arrows walk the boxes the ClassPad's templates say they do
                return self.session.perform(binding)
        if len(name) == 1:
            self.session.insert(name)
            return True
        return False


def _line(row: Row) -> str:
    with using(NAME):
        return linear_text(row)
