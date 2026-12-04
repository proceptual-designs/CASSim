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

from cassim.device.editor import Template, format_target, linear_text
from cassim.device.editor_ast import row_from_text
from cassim.device.entry_session import EntryRules, EntrySession
from cassim.device.keys import Binding
from cassim.device.templates import Kind, using
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad.dialect.syntax import SYNTAX
from cassim.devices.classpad.dialect.templates import NAME

if TYPE_CHECKING:
    from collections.abc import Sequence

    from cassim.device.editor import Editor, Row

# The template each soft key puts in (an `EntrySession.template` spec), by the key's label.
# `power:2` is a power already holding 2, with the cursor after it; `exp` is ⅇ to a power.
TEMPLATES: dict[str, str] = {
    "■/■": "fraction",
    "■°■'■\"": "dms",
    "√■": "root",
    "■^■": "power",
    "e^■": "exp",
    "x²": "power:2",
    "x⁻¹": "power:-1",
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
    "Tab": Binding("tab"),
    "shift+Tab": Binding("shift_tab"),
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
_MARK = chr(0xFFFF)  # stands for the selection while the line round it is written


class Entry2D:
    """The 2D entry line: an editor with undo and a clipboard, in the ClassPad's line forms."""

    def __init__(self) -> None:
        # An operator first on an empty line works on the last answer: the device writes `ans`
        # in front of it (ClassPad Manager, Simon 2026-12-04), for the operators the dialect
        # reads that way
        rules = EntryRules(ans_prefix=True, ans_text="ans", ans_operators=SYNTAX.ans_before)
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

    def load(self, text: str) -> None:
        """Replace the entry with line-form `text`, drawn with templates where it has them;
        the cursor goes to its end and undo starts again."""
        editor = self.session.reset()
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
        if spec.startswith("power:"):
            session.power(spec.partition(":")[2])
            session.move("right")  # out of the exponent: x² is finished
        elif spec == "exp":
            session.insert("ⅇ")
            session.insert("^")
        elif spec == "power" and self.empty:
            session.insert("^")  # on an empty line it is the last answer that is raised: ans^□
        elif spec == "power":
            session.template("power")
            if not self._base_before():
                session.move("left")  # nothing to raise yet: the base is typed first, then ▶
        elif spec.startswith("matrix:") and self._grow_matrix(spec):
            pass  # in a matrix already: the key made it bigger
        elif spec:
            session.template(spec)
        else:
            session.insert(key.text)
            for _ in range(key.back):
                session.move("left")

    def move(self, name: str) -> None:
        """The keypad's cursor keys. The arrows walk the boxes the ClassPad's own templates say
        they do (degrees, minutes and seconds), as the computer's arrows do in `key`."""
        with using(NAME):
            self.session.move(name)

    def _grow_matrix(self, spec: str) -> bool:
        """A matrix key pressed with the cursor in a matrix's cell makes that matrix bigger, as
        on the device: the row matrix key adds a column, the column matrix key a row, and the
        2 by 2 key one of each. The cursor stays in its cell. False when not in a matrix."""
        editor = self.editor
        # The nearest matrix the cursor is inside, however deep in a cell's own templates
        row, found = editor.root, None
        for depth, (at, into) in enumerate(editor.path):
            node = row[at]
            assert isinstance(node, Template)
            if node.kind is Kind.MATRIX:
                found = (depth, node)
            row = node.slots[into]
        if found is None:
            return False
        depth, grid = found
        more_rows, more_cols = {"1,2": (0, 1), "2,1": (1, 0)}.get(spec.partition(":")[2], (1, 1))

        def grow() -> None:
            cols = grid.cols
            wide = cols + more_cols
            cells: list[Row] = []
            for start in range(0, len(grid.slots), cols):
                cells += grid.slots[start : start + cols] + [[] for _ in range(more_cols)]
            cells += [[] for _ in range(more_rows * wide)]
            index, slot = editor.path[depth]
            row, col = divmod(slot, cols)
            grid.slots[:] = cells
            grid.cols = wide
            editor.cell_sel = None
            editor.path[depth] = (index, row * wide + col)

        self.session.edit("other", grow)
        return True

    def _base_before(self) -> bool:
        """Whether what is before the cursor's new power can be its base. The cursor is in the
        exponent, so the base would be the node before the power."""
        editor = self.editor
        index = editor.path[-1][0]
        row = editor.root
        for at, slot in editor.path[:-1]:
            node = row[at]
            assert isinstance(node, Template)
            row = node.slots[slot]
        before = row[index - 1] if index else None
        if isinstance(before, str):
            return before == ")" or before.isalnum() or before in "πⅇⅈ∞θ"
        return before is not None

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
