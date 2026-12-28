"""The 2D input editor (FR-CALC-004): template editing as on the handheld.

A document is a `Row`, a list of nodes. A node is a one-character string or a `Template` whose
slots are Rows (a fraction has two, a power or a root has one). The cursor is a path of
(node index, slot index) steps from the root row, plus a position in the row where the path ends.

The editor has no Flet or Nspire knowledge. `linear()` writes the text the TI parser reads, so the
engine is unchanged, and `latex()` draws the tree with the cursor as a glyph for any LaTeX
renderer (decision 0015).
"""

from __future__ import annotations

import copy
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from cassim.core.builtin_names import is_builtin, spelling
from cassim.core.dialect import default_dialect
from cassim.core.syntax import PROGRAM_WORDS
from cassim.device.accents import next_accent
from cassim.device.templates import GRIDS, SPECS, WALKED, Kind, spec_of

__all__ = [
    "EMPTY_SLOT",
    "GRIDS",
    "MARK",
    "WALKED",
    "Editor",
    "Kind",
    "Node",
    "Row",
    "Template",
    "row_latex",
]

MARK = "▮"  # in text for `insert_linear`: where to leave the cursor

type Row = list[Node]
type Node = str | Template


_TERM_CHARS = frozenset("0123456789.abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZπⅇⅈ_")
# What the fraction template takes as its numerator: terms and products, not sums (0017).
_NUMERATOR_CHARS = _TERM_CHARS | {"*"}
# An operator typed first on an empty line is applied to the last answer, as on the handheld
# (when the editor's `ans_prefix` is on).
_ANS_OPERATORS = frozenset("+-*/^")


@dataclass
class Template:
    kind: Kind
    slots: list[Row] = field(default_factory=list)
    cols: int = 0  # a grid's columns (matrix, piecewise, system); its rows are len(slots) // cols

    @classmethod
    def empty(cls, kind: Kind, shape: tuple[int, int] = (1, 1)) -> Template:
        """Empty slots. `shape` is (rows, columns) for a grid; piecewise and system templates
        have fixed columns, so only the rows count."""
        if kind is Kind.LIST:  # {a, b, c} is one row, and a comma adds a column to it
            count = max(shape[0] * shape[1], 1)
            return cls(kind, [[] for _ in range(count)], count)
        if kind in GRIDS:
            rows, cols = shape
            cols = GRIDS[kind] or cols
            return cls(kind, [[] for _ in range(rows * cols)], cols)
        return cls(kind, [[] for _ in range(SPECS[kind].slots)])


class Editor:
    """One entry line being edited."""

    def __init__(self, text: str = "", *, ans_prefix: bool = False) -> None:
        # An operator typed first on an empty line gets `Ans` in front (the Calculator's entry
        # line only: a graph or a cell entry line does not do it). See `device.entry_session`.
        self.ans_prefix = ans_prefix
        # What is put in front, and for which operators: a device's own (`ans` on the ClassPad)
        self.ans_text = "Ans"
        self.ans_operators: frozenset[str] = _ANS_OPERATORS
        # The Nspire's rules (`EntryRules.nspire`): a typed closing bracket steps over one that
        # is already there when the line is balanced (a menu pastes `solve()`), and Left from
        # after a fraction goes into its numerator, not its denominator (emulator run 8).
        self.step_over_closers = False
        self.left_into_numerator = False
        # Also the Nspire's (emulator run 9, R9-D2 and R9-D4): a typed `(` comes with its `)`,
        # a `)` with no `(` to close puts one at the start of the line, and in a matrix shift
        # with Left or Right selects cell by cell along the row.
        self.pair_brackets = False
        self.cell_arrows = False
        self.multiline = False  # an entry can have several lines (`add_line`: the Calculator)
        self.root: Row = []
        self.path: list[tuple[int, int]] = []
        self.pos = 0
        self.selected = False  # the template just before the cursor is highlighted
        self.anchor: int | None = None  # the far end of a shift-arrow selection in this row
        # A block of cells of the matrix the cursor is in: (anchor row, anchor column, free row,
        # free column), the corners of the block; the cursor's own cell is the anchor.
        self.cell_sel: tuple[int, int, int, int] | None = None
        self.insert_text(text)

    # ---- state ------------------------------------------------------------------------------

    @property
    def is_empty(self) -> bool:
        return not self.root

    def clear(self) -> None:
        self.root = []
        self.path = []
        self.pos = 0
        self.selected = False
        self.anchor = None
        self.cell_sel = None

    def row(self) -> Row:
        """The row the cursor is in."""
        row = self.root
        for index, slot in self.path:
            row = _template(row[index]).slots[slot]
        return row

    @property
    def in_grid(self) -> bool:
        """Whether the cursor is in a matrix-like template."""
        return bool(self.path and self._parent().kind in GRIDS)

    @property
    def can_add_line(self) -> bool:
        """Whether `add_line` would start a new line: not on an empty entry, nor in a matrix."""
        return self.multiline and bool(self.root) and not self.in_grid

    def add_line(self) -> None:
        """alt+Enter: a new line under this one, for the next statement of a function or program.
        From inside a template (`x^2|`) it goes after the template."""
        if not self.can_add_line:
            return
        self._unselect(replace=True)
        if self.path:
            self.pos = self.path[0][0] + 1
            self.path = []
        self.root.insert(self.pos, NEW_LINE)
        self.pos += 1

    def _line(self) -> tuple[int, int]:
        """Where the cursor's line of the entry starts and ends."""
        at = self.path[0][0] if self.path else self.pos
        return line_span(self.root, at)

    @property
    def in_string(self) -> bool:
        """Whether the cursor is inside quoted text, or a comment."""
        row = self.root
        prefix = ""
        for index, slot in self.path:
            prefix += linear_text(row[:index])
            row = _template(row[index]).slots[slot]
        prefix += linear_text(row[: self.pos])
        return quoted_at_end(prefix)

    def _parent(self) -> Template:
        row = self.root
        for index, slot in self.path[:-1]:
            row = _template(row[index]).slots[slot]
        return _template(row[self.path[-1][0]])

    def _enter(self, index: int, slot: int, *, at_end: bool = False) -> None:
        self.path.append((index, slot))
        self.pos = len(self.row()) if at_end else 0

    # ---- typing -----------------------------------------------------------------------------

    def insert_text(self, text: str) -> None:
        """Type `text` key by key: a `^` opens an exponent that the rest is typed into."""
        for char in text:
            self.insert(char)

    def insert_linear(self, text: str, mark: str = "") -> None:
        """Paste linear text as the parser reads it: `^` takes only its operand (a bracketed group
        or a run of term characters) and `√(…)` is a root, so `x^2+1` is x² + 1, not x^(2+1).
        `mark`, if given, is a character in `text` where the cursor is left."""
        self._unselect(replace=True)
        if self.path or not self.multiline:  # one line only: `:` ends a statement there
            text = text.replace(NEW_LINE, ":")
        if not mark and not self.in_string and any(char in text for char in "^√"):
            from cassim.device.editor_ast import pasted_row  # noqa: PLC0415 (it imports this module)

            nodes = pasted_row(text)
            if nodes is not None:
                row = self.row()
                row[self.pos : self.pos] = nodes
                self.pos += len(nodes)
                return
        spot = self._paste_linear(text, mark)
        if spot is not None:
            self.path, self.pos = spot

    def _paste_linear(self, text: str, mark: str) -> tuple[list[tuple[int, int]], int] | None:
        spot: tuple[list[tuple[int, int]], int] | None = None
        index = 0
        quoted = self.in_string
        while index < len(text):
            char = text[index]
            if mark and char == mark:
                spot = (list(self.path), self.pos)
                index += 1
            elif char in "^√" and not quoted:
                operand, index = _operand(text, index + 1, root=char == "√")
                self.insert_template(Kind.POWER if char == "^" else Kind.ROOT)
                spot = self._paste_linear(operand, mark) or spot
                self.right()  # out of the template
            else:
                self.row().insert(self.pos, char)
                self.pos += 1
                index += 1
                if char == '"':
                    quoted = not quoted
        return spot

    def insert(self, char: str) -> None:
        """Type one character. `^` and `√` build templates; `/` stays linear, as on the handheld.

        The fraction is stacked only after Return or from the palette (`insert_template`).
        """
        self._unselect(replace=True)
        quoted = self.in_string
        if char == "," and not quoted and self.path and self._parent().kind is Kind.LIST:
            self._split_list_cell()
            return
        if self.step_over_closers and not quoted and self._steps_over(char):
            self.pos += 1
            return
        if self.ans_prefix and char in self.ans_operators and not self.root:
            self.root.extend(self.ans_text)
            self.pos = len(self.ans_text)
        if char == "^" and not quoted:
            self.insert_template(Kind.POWER)
        elif char == "√" and not quoted:
            self.insert_template(Kind.ROOT)
        elif self.pair_brackets and not quoted and char == "(":
            row = self.row()
            if any(index >= self.pos for index in _unmatched_closer_indices(row)):
                row.insert(self.pos, _Typed(char))  # it closes a lone `)`: `f|x+1)` is `f(x+1)`
            else:
                row[self.pos : self.pos] = [_Paired("("), _Paired(")")]
            self.pos += 1
        elif self.pair_brackets and not quoted and char == ")":
            row = self.row()
            row.insert(self.pos, _Typed(char))
            self.pos += 1
            if _unmatched_closers(row):  # the line is kept balanced: `abc)` is `(abc)`
                row[self.pos - 1] = _TypedPaired(char)
                row.insert(line_span(row, self.pos - 1)[0], _Paired("("))
                self.pos += 1
        else:
            self.row().insert(self.pos, char)
            self.pos += 1

    def _steps_over(self, char: str) -> bool:
        """Whether a typed closing bracket moves past the same bracket just after the cursor
        instead of adding one: only when the row's brackets of that kind already balance, so
        `solve(|)` and `x)` give `solve(x)` but `solve((x+1|)` and `)` close the inner one.
        A bracket the user typed is not stepped over (run 9, R9-D2: Left in `(abc)`, then `)`
        gives `((abc))`); one a menu pasted, or the pair of a typed `(`, is."""
        row = self.row()
        opener = {")": "(", "]": "[", "}": "{"}.get(char)
        if opener is None or self.pos >= len(row) or row[self.pos] != char:
            return False
        if isinstance(row[self.pos], _Typed):
            return False
        return row.count(opener) <= row.count(char)

    def can_add_grid_line(self, axis: str) -> bool:
        """Whether `add_grid_line(axis)` would change anything: a row in a matrix, piecewise or
        system template, a column in a matrix only."""
        if not self.path or self._parent().kind not in GRIDS:
            return False
        return axis == "row" or (axis == "col" and self._parent().kind is Kind.MATRIX)

    def add_grid_line(self, axis: str) -> None:
        """alt+Return (`row`) or shift+Return (`col`) in a matrix: an empty row below the
        cursor's row, or an empty column to the right of its column; the cursor stays in its
        cell (emulator run 8, R8-D1 F5 T8 c). In a piecewise or system template `row` adds a
        row below and the cursor goes to its first box (R8-D2 T7). The handheld's shift, then
        enter adds a column too (Simon, on a CX II, 2026-12-05)."""
        if not self.can_add_grid_line(axis):
            return
        grid = self._parent()
        index, slot = self.path[-1]
        row, col = divmod(slot, grid.cols)
        if axis == "row":
            at = (row + 1) * grid.cols
            grid.slots[at:at] = [[] for _ in range(grid.cols)]
            if grid.kind is not Kind.MATRIX:
                self.path[-1] = (index, at)
                self.pos = 0
            return
        rows = len(grid.slots) // grid.cols
        for line in reversed(range(rows)):
            at = line * grid.cols + col + 1
            grid.slots[at:at] = [[]]
        grid.cols += 1
        self.path[-1] = (index, row * grid.cols + col)

    def cycle_accent(self) -> None:
        """The accent key: the letter just before the cursor becomes its next accented form
        (`e`, `è`, `é`, ...). Anything else before the cursor, or a selection, is left alone."""
        row = self.row()
        if self.anchor is not None or self.pos == 0:
            return
        before = row[self.pos - 1]
        changed = next_accent(before) if isinstance(before, str) else None
        if changed is not None:
            row[self.pos - 1] = changed

    def insert_template(self, kind: Kind, shape: tuple[int, int] = (2, 2)) -> None:
        """A template from the palette: empty slots, cursor in the first.

        A fraction takes the term before the cursor as its numerator and starts in the denominator,
        or takes the selection (S1 h).
        """
        if kind is Kind.FRACTION and self.anchor is not None:
            self._fraction(self.span)
            return
        self._unselect(replace=True)
        if kind is Kind.FRACTION:
            self._fraction()
        else:
            self.row().insert(self.pos, Template.empty(kind, shape))
            self._enter(self.pos, 0)

    def _split_list_cell(self) -> None:
        """A comma in a list element ends it: what follows the cursor starts the next element."""
        index, slot = self.path[-1]
        template = self._parent()
        row = self.row()
        tail = row[self.pos :]
        del row[self.pos :]
        template.slots.insert(slot + 1, tail)
        template.cols += 1
        self.path[-1] = (index, slot + 1)
        self.pos = 0

    def _fraction(self, selection: tuple[int, int] | None = None) -> None:
        row = self.row()
        if selection is not None:
            start, end = selection
            self.anchor = None
        else:
            start = end = self.pos
            while start and (row[start - 1] == ")" or _takes_numerator(row[start - 1])):
                start = _matching_open(row, start - 1) if row[start - 1] == ")" else start - 1
        numerator = row[start:end]
        if selection is None and _is_bracketed(numerator):
            numerator = numerator[1:-1]  # a plain bracketed sum loses its brackets
        fraction = Template.empty(Kind.FRACTION)
        fraction.slots[0] = numerator
        row[start:end] = [fraction]
        self.pos = start
        self._enter(start, 1 if numerator else 0)  # an empty numerator is filled first

    def _unselect(self, *, replace: bool = False) -> None:
        """Drop the highlight; typing over it deletes the highlighted template or selection."""
        if self.cell_sel is not None:
            if replace:
                self._clear_cells()
            self.cell_sel = None
        if self.anchor is not None:
            low, high = self.span
            if replace:
                del self.row()[low:high]
            self.pos = low
            self.anchor = None
        if self.selected and replace:
            del self.row()[self.pos - 1]
            self.pos -= 1
        self.selected = False

    # ---- selecting --------------------------------------------------------------------------

    @property
    def span(self) -> tuple[int, int]:
        """The selected nodes of the current row, as `[low, high)`; empty when nothing is."""
        if self.anchor is None:
            return (self.pos, self.pos)
        return (min(self.anchor, self.pos), max(self.anchor, self.pos))

    def select_left(self) -> None:
        """Shift+Left: extend the selection by one node. A template counts as one unit (S5).
        In a matrix's cell on the Nspire, cell by cell (`_select_cell_arrow`)."""
        if not self._select_cell_arrow(-1):
            self._extend(-1)

    def select_right(self) -> None:
        if not self._select_cell_arrow(1):
            self._extend(1)

    def select_word_left(self) -> None:
        """Ctrl+Shift+Left: extend to the start of the word, or past one template."""
        self._extend_to(self._word_edge(-1))

    def select_word_right(self) -> None:
        self._extend_to(self._word_edge(1))

    def select_to_start(self) -> None:
        """Shift+Home: extend to the start of the row the cursor is in, or of its line."""
        self._extend_to(line_span(self.row(), self.pos)[0])

    def select_to_end(self) -> None:
        self._extend_to(line_span(self.row(), self.pos)[1])

    def _extend(self, step: int) -> None:
        self._extend_to(self.pos + step)

    def _extend_to(self, pos: int) -> None:
        """Move the free end of the selection. Running off the end of a slot selects the whole
        template in the row outside it, and the selection carries on from there."""
        self.selected = False
        self.cell_sel = None
        if self.anchor is None:
            self.anchor = self.pos
        if (pos < 0 or pos > len(self.row())) and self.path:
            index, _ = self.path.pop()
            self.anchor, self.pos = (index + 1, index) if pos < 0 else (index, index + 1)
            return
        self.pos = max(0, min(pos, len(self.row())))
        if self.pos == self.anchor:
            self.anchor = None

    def word_left(self) -> None:
        """Ctrl+Left: collapse any selection, then move to the start of the word."""
        self._unselect()
        self.pos = self._word_edge(-1)

    def word_right(self) -> None:
        self.cell_sel = None
        if self.anchor is not None:
            self.pos = self.span[1]
            self.anchor = None
        self._unselect()
        self.pos = self._word_edge(1)

    def _word_edge(self, step: int) -> int:
        """Where a word move from the cursor lands: over a run of letters and digits, a run of
        other characters, or one template; trailing spaces are skipped going right."""
        row = self.row()

        def kind(index: int) -> str:
            node = row[index]
            if isinstance(node, Template):
                return "template"
            if node == " ":
                return "space"
            return "word" if node in _TERM_CHARS else "other"

        pos = self.pos
        if step > 0:
            if pos >= len(row):
                return pos
            first = kind(pos)
            pos += 1
            while first not in ("template", "space") and pos < len(row) and kind(pos) == first:
                pos += 1
            while pos < len(row) and kind(pos) == "space":
                pos += 1
            return pos
        while pos and kind(pos - 1) == "space":
            pos -= 1
        if not pos:
            return 0
        first = kind(pos - 1)
        pos -= 1
        while first != "template" and pos and kind(pos - 1) == first:
            pos -= 1
        return pos

    # ---- selecting rows and columns of a matrix ----------------------------------------------

    def select_cells(self, axis: str, step: int = 0) -> None:
        """Shift+Up/Down (`axis` "row": down or up a column) or Alt+Shift+Left/Right ("col":
        along a row) in a matrix: a block of cells from the cursor's cell, its free corner moved
        a cell by `step` each press, so it grows (or shrinks back) a cell at a time. The first
        press takes the cursor's cell and the next one (emulator run 9, R9-D4: shift, then down
        from the first cell of `[4,5,6;7,8,9]` selects 4 and 7)."""
        grid = self._grid()
        if grid is None:
            return
        self.anchor = None
        self.selected = False
        rows = len(grid.slots) // grid.cols
        if self.cell_sel is None:
            here_row, here_col = divmod(self.path[-1][1], grid.cols)
            self.cell_sel = (here_row, here_col, here_row, here_col)
        top, left, free_row, free_col = self.cell_sel
        if axis == "row":
            free_row = max(0, min(rows - 1, free_row + step))
        else:
            free_col = max(0, min(grid.cols - 1, free_col + step))
        self.cell_sel = (top, left, free_row, free_col)

    def _select_cell_arrow(self, step: int) -> bool:
        """The Nspire's shift with Left (`step` -1) or Right (1) in a matrix's cell (run 9,
        R9-D4). With no selection the first press takes the cell's text on that side of the
        cursor; once there is none (the cursor at that end, or the text taken) the selection
        becomes whole cells, the cursor's and the next along the row, and grows a cell a press
        to the row's end. From the row's first cell Left takes the whole matrix (and Right from
        its last, guessed by symmetry). False when this is not a matrix cell."""
        grid = self._grid()
        if not self.cell_arrows or grid is None:
            return False
        if self.cell_sel is not None:
            self.select_cells("col", step)
            return True
        row = self.row()
        end = 0 if step < 0 else len(row)
        if self.anchor is None and not self.selected and self.pos != end:
            self.anchor = self.pos
            self.pos = end
            return True
        here_col = self.path[-1][1] % grid.cols
        if not 0 <= here_col + step < grid.cols:
            self.anchor = None
            self.selected = False
            rows = len(grid.slots) // grid.cols
            self.cell_sel = (0, 0, rows - 1, grid.cols - 1)
            return True
        self.select_cells("col", step)
        return True

    def selected_cells(self) -> list[int]:
        """Slot numbers of the selected cells, in reading order (empty if none)."""
        grid = self._grid()
        if self.cell_sel is None or grid is None:
            return []
        top, bottom, left, right = self._block()
        return [
            i
            for i in range(len(grid.slots))
            if top <= i // grid.cols <= bottom and left <= i % grid.cols <= right
        ]

    def _block(self) -> tuple[int, int, int, int]:
        """The selected block as (top, bottom, left, right), inclusive."""
        assert self.cell_sel is not None
        anchor_row, anchor_col, free_row, free_col = self.cell_sel
        return (
            min(anchor_row, free_row),
            max(anchor_row, free_row),
            min(anchor_col, free_col),
            max(anchor_col, free_col),
        )

    def _grid(self) -> Template | None:
        """The matrix whose cell the cursor is in, if it is in one."""
        if not self.path:
            return None
        parent = self._parent()
        return parent if parent.kind is Kind.MATRIX else None

    def _clear_cells(self) -> None:
        """Empty the selected cells and put the cursor in the first of them."""
        grid = self._grid()
        cells = self.selected_cells()
        if grid is None or not cells:
            return
        for i in cells:
            grid.slots[i] = []
        self.path[-1] = (self.path[-1][0], cells[0])
        self.pos = 0

    def _remove_cells(self) -> None:
        """Backspace or Delete on selected cells (emulator run 9, R9-D4). A block that covers
        whole rows or whole columns takes them out of the matrix; any other block, or one that
        would leave nothing, has its cells emptied and stays selected."""
        grid = self._grid()
        assert grid is not None
        assert self.cell_sel is not None
        rows = len(grid.slots) // grid.cols
        top, bottom, left, right = self._block()
        whole_rows = left == 0 and right == grid.cols - 1
        whole_cols = top == 0 and bottom == rows - 1
        if whole_rows == whole_cols:  # part of a row and column, or all of the matrix
            for i in self.selected_cells():
                grid.slots[i] = []
            self.pos = 0
            return
        here_row, here_col = divmod(self.path[-1][1], grid.cols)
        gone = set(self.selected_cells())
        self.cell_sel = None
        grid.slots = [slot for i, slot in enumerate(grid.slots) if i not in gone]
        if whole_rows:
            here_row = min(top, len(grid.slots) // grid.cols - 1)
        else:
            grid.cols -= right - left + 1
            here_col = min(left, grid.cols - 1)
        self.path[-1] = (self.path[-1][0], here_row * grid.cols + here_col)
        self.pos = 0

    # ---- clipboard --------------------------------------------------------------------------

    def selection(self) -> Row:
        """A copy of the selected nodes (templates intact), or the highlighted template."""
        part = self._cells_as_matrix()
        if part is not None:
            return [part]
        if self.anchor is not None:
            low, high = self.span
            return copy.deepcopy(self.row()[low:high])
        if self.selected:
            return copy.deepcopy([self.row()[self.pos - 1]])
        return []

    def _cells_as_matrix(self) -> Template | None:
        """The selected cells as a matrix of their own (a copy)."""
        grid = self._grid()
        if self.cell_sel is None or grid is None:
            return None
        cells = self.selected_cells()
        _, _, left, right = self._block()
        width = right - left + 1
        return copy.deepcopy(Template(Kind.MATRIX, [grid.slots[i] for i in cells], width))

    def cut(self) -> Row:
        nodes = self.selection()
        self._unselect(replace=True)
        return nodes

    def paste(self, nodes: Row) -> None:
        """Insert copies of `nodes` at the cursor, replacing any selection. A matrix of the shape
        of the selected rows or columns fills those cells instead of nesting."""
        grid = self._grid()
        shape = self._cells_as_matrix()
        if grid is not None and shape is not None and len(nodes) == 1:
            part = nodes[0]
            if (
                isinstance(part, Template)
                and part.kind is Kind.MATRIX
                and (part.cols, len(part.slots)) == (shape.cols, len(shape.slots))
            ):
                cells = self.selected_cells()
                for i, slot in zip(cells, copy.deepcopy(part.slots), strict=True):
                    grid.slots[i] = slot
                self.cell_sel = None
                self.path[-1] = (self.path[-1][0], cells[0])
                self.pos = 0
                return
        self._unselect(replace=True)
        if self.path or not self.multiline:
            nodes = [":" if node == NEW_LINE else node for node in nodes]
        row = self.row()
        row[self.pos : self.pos] = copy.deepcopy(nodes)
        self.pos += len(nodes)

    def select_all(self) -> None:
        """Ctrl+A: the whole entry line."""
        self.selected = False
        self.cell_sel = None
        self.path = []
        self.anchor = 0 if self.root else None
        self.pos = len(self.root)

    # ---- deleting ---------------------------------------------------------------------------

    def backspace(self) -> None:
        """Just after a template the first press highlights it and the second deletes it (0017)."""
        row = self.row()
        if self.cell_sel is not None and self._grid() is not None:
            self._remove_cells()
        elif self.anchor is not None or self.selected:
            self._unselect(replace=True)
        elif self.pos:
            previous = row[self.pos - 1]
            if isinstance(previous, Template):
                self.selected = True
            elif _typed_partner(row, self.pos - 1) == self.pos:
                # an empty typed pair goes together: `(|)` is nothing. Any other bracket goes
                # alone, so `f(x+1)|` leaves `f(x+1`: easier to edit than the emulator, which
                # deletes both (run 10, R10-B5; Simon, 2026-12-16).
                del row[self.pos - 1 : self.pos + 1]
                self.pos -= 1
            else:
                del row[self.pos - 1]
                self.pos -= 1
        elif self.path:
            self._dissolve()

    def delete(self) -> None:
        """Forward delete. In front of a template the first press highlights it; a second leaves
        only what was in its first slot, selected (emulator run S8 a: `3/4` becomes `3`)."""
        if self.cell_sel is not None and self._grid() is not None:
            self._remove_cells()
            return
        row = self.row()
        if self.selected and self.anchor is None:
            index = self.pos - 1
            kept = _template(row[index]).slots[0]
            row[index : index + 1] = kept
            self.selected = False
            self.anchor = index if kept else None
            self.pos = index + len(kept)
            return
        if self.anchor is not None:
            self._unselect(replace=True)
            return
        if self.pos < len(row):
            node = row[self.pos]
            if isinstance(node, Template):
                self.pos += 1  # forward delete highlights the template first
                self.selected = True
            else:
                del row[self.pos]

    def _dissolve(self) -> None:
        """Backspace at the start of a slot removes the template and keeps what was in it.

        At the start of a template's first slot it highlights the whole template instead, or deletes
        it when it is empty.
        """
        template = self._parent()
        if template.kind is Kind.LIST and self.path[-1][1] > 0:  # undo the comma
            index, slot = self.path[-1]
            previous = template.slots[slot - 1]
            joint = len(previous)
            previous.extend(template.slots.pop(slot))
            template.cols -= 1
            self.path[-1] = (index, slot - 1)
            self.pos = joint
            return
        if template.kind in GRIDS and self.path[-1][1] > 0:  # cells do not merge: step back
            index, slot = self.path[-1]
            self.path[-1] = (index, slot - 1)
            self.pos = len(self.row())
            return
        index, slot = self.path.pop()
        if slot == 0:
            if any(template.slots):
                self.pos = index + 1
                self.selected = True
            else:
                del self.row()[index]
                self.pos = index
            return
        before = sum(len(s) for s in template.slots[:slot])
        self.row()[index : index + 1] = [item for s in template.slots for item in s]
        self.pos = index + before

    # ---- moving -----------------------------------------------------------------------------

    def left(self) -> None:
        if self.anchor is not None or self.cell_sel is not None:  # collapses to its left edge
            self._unselect()
            return
        self._unselect()
        row = self.row()
        if self.pos:
            previous = row[self.pos - 1]
            if isinstance(previous, Template):
                numerator = self.left_into_numerator and previous.kind is Kind.FRACTION
                slot = 0 if numerator else len(previous.slots) - 1
                self._enter(self.pos - 1, slot, at_end=True)
            else:
                self.pos -= 1
        elif self.path:
            index, slot = self.path[-1]
            if slot and spec_of(self._parent().kind).walked:
                self.path[-1] = (index, slot - 1)
                self.pos = len(self.row())
                return
            self.path.pop()  # Left from the start of any other slot leaves on the left
            self.pos = index

    def shift_tab(self) -> None:
        """The reverse of Tab: the previous slot, then out to the left of the template."""
        self._unselect()
        if not self.path:
            self.left()
            return
        index, slot = self.path[-1]
        if slot:
            self.path[-1] = (index, slot - 1)
            self.pos = len(self.row())
        else:
            self.path.pop()
            self.pos = index

    def right(self) -> None:
        """Right leaves the slot it is in, even the numerator of a fraction (0017). In an
        integral, sum, product, limit or derivative it walks the slots in Tab order instead
        (`WALKED`, and whatever the dialect in use adds), then leaves."""
        if self.cell_sel is not None:
            self.cell_sel = None
            return
        if self.anchor is not None:  # a selection collapses to its right edge
            self.pos = self.span[1]
            self.anchor = None
            return
        self._unselect()
        row = self.row()
        if self.pos < len(row):
            node = row[self.pos]
            if isinstance(node, Template):
                self._enter(self.pos, 0)
            else:
                self.pos += 1
        elif self.path:
            index, slot = self.path[-1]
            parent = self._parent()
            if spec_of(parent.kind).walked and slot + 1 < len(parent.slots):
                self.path[-1] = (index, slot + 1)
                self.pos = 0
                return
            self.path.pop()
            self.pos = index + 1

    def tab(self) -> None:
        """Tab visits the slots in order, then leaves the template."""
        self._unselect()
        if not self.path:
            return
        index, slot = self.path[-1]
        if slot + 1 < len(self._parent().slots):
            self.path[-1] = (index, slot + 1)
            self.pos = 0
        else:
            self.path.pop()
            self.pos = index + 1

    def up(self) -> None:
        self._between_rows(from_slot=1, step=-1)

    def down(self) -> None:
        self._between_rows(from_slot=0, step=1)

    def _between_rows(self, *, from_slot: int, step: int) -> None:
        """Up and Down: between the two slots of a fraction, between a matrix's rows, or between
        the lines of an entry, to the place nearest above or below."""
        self._unselect()
        if not self.path:
            start, end = self._line()
            other = start - 1 if step < 0 else end + 1
            if 0 <= other <= len(self.root):
                low, high = line_span(self.root, other)
                across = estimated_width(self.root[start : self.pos])
                self.pos = low + position_near(self.root[low:high], across)
            return
        index, slot = self.path[-1]
        parent = self._parent()
        target = slot
        if parent.kind is Kind.FRACTION and slot == from_slot:
            target = 1 - from_slot
        elif parent.kind in GRIDS and 0 <= slot + step * parent.cols < len(parent.slots):
            target = slot + step * parent.cols
        if target != slot:
            self.path[-1] = (index, target)
            self.pos = min(self.pos, len(self.row()))

    def home(self) -> None:
        """The start of the line: of the cursor's own, in an entry of several."""
        self._unselect()
        start, _ = self._line()
        self.path = []
        self.pos = start

    def end(self) -> None:
        self._unselect()
        _, end = self._line()
        self.path = []
        self.pos = end

    # ---- placing the cursor by target (a click) ---------------------------------------------

    def select_token(self, path: Sequence[tuple[int, int]], pos: int) -> None:
        """A double-click: select the token at `pos` (the node after it, else the one before) in
        the row at `path`: a run of letters and digits, a run of operator signs (`:=`), or one
        template or other sign (run 5, H3 b)."""
        self.place(path, pos)
        row = self.row()
        if not row:
            return
        at = min(self.pos, len(row) - 1)
        if self.pos == len(row) or (
            at > 0 and _token_class(row[at]) == "space" and _token_class(row[at - 1]) != "space"
        ):
            at = max(self.pos - 1, 0)
        kind = _token_class(row[at])
        low = high = at
        if kind in ("word", "sign"):
            while low > 0 and _token_class(row[low - 1]) == kind:
                low -= 1
            while high + 1 < len(row) and _token_class(row[high + 1]) == kind:
                high += 1
        self.anchor, self.pos = low, high + 1

    def move_selection(self, path: Sequence[tuple[int, int]], pos: int) -> None:
        """Drag and drop: the selected nodes move to `pos` in the row at `path` and stay
        selected (run 5, H3 k). A drop inside the selection, or in another row, changes nothing."""
        if self.anchor is None or list(path) != self.path:
            return
        row = self.row()
        pos = max(0, min(pos, len(row)))  # a stale drop target never leaves the row
        low, high = self.span
        if low <= pos <= high:
            return
        moved = row[low:high]
        del row[low:high]
        at = pos - len(moved) if pos > high else pos
        row[at:at] = moved
        self.anchor, self.pos = at, at + len(moved)

    def place(self, path: Sequence[tuple[int, int]], pos: int, *, extend: bool = False) -> None:
        """Put the cursor at `pos` in the row reached by `path`, as a click does.

        A path that leaves the tree is cut where it stops being valid and `pos` is clamped to the
        row, so a stale click never raises. With `extend` (shift+click) the selection grows from
        where the cursor or selection started; when the two ends are in different rows it takes
        the whole templates that hold them, in their nearest common row.
        """
        target_path = self._valid_path(path)
        target_pos = max(0, min(pos, len(self._row_at(target_path))))
        self.cell_sel = None
        if not extend:
            self.selected = False
            self.anchor = None
            self.path = target_path
            self.pos = target_pos
            return
        self.selected = False
        start_path = list(self.path)
        start_pos = self.pos if self.anchor is None else self.anchor
        shared = 0
        while (
            shared < min(len(start_path), len(target_path))
            and start_path[shared] == target_path[shared]
        ):
            shared += 1
        if shared == len(start_path) == len(target_path):
            self.path = target_path
            self.pos = target_pos
            self.anchor = start_pos if start_pos != target_pos else None
            return
        # Different rows: work in the nearest common row, a template counting as one unit.
        first = _unit(start_path, start_pos, shared)
        second = _unit(target_path, target_pos, shared)
        low, high = min(first[0], second[0]), max(first[1], second[1])
        self.path = start_path[:shared]
        forward = second[0] >= first[0]
        self.anchor, self.pos = (low, high) if forward else (high, low)
        if low == high:
            self.anchor = None

    def _valid_path(self, path: Sequence[tuple[int, int]]) -> list[tuple[int, int]]:
        row = self.root
        valid: list[tuple[int, int]] = []
        for index, slot in path:
            if not 0 <= index < len(row) or not isinstance(row[index], Template):
                break
            template = _template(row[index])
            if not 0 <= slot < len(template.slots):
                break
            valid.append((index, slot))
            row = template.slots[slot]
        return valid

    def _row_at(self, path: Sequence[tuple[int, int]]) -> Row:
        row = self.root
        for index, slot in path:
            row = _template(row[index]).slots[slot]
        return row

    # ---- output -----------------------------------------------------------------------------

    def linear(self) -> str:
        """The TI text for the parser."""
        return _linear(self.root)

    def missing_closers(self) -> str:
        """The brackets Enter would add at the end of the line."""
        return missing_closers(self.root)

    def complete_brackets(self) -> None:
        """Close the brackets left open at the end of the line (what Enter does), before any
        comment there."""
        maths, remark = split_comment(self.root)
        self.root[:] = [*maths, *self.missing_closers(), *remark]

    def latex(
        self, *, cursor: bool = True, is_defined: Callable[[str], bool] = lambda _: False
    ) -> str:
        """LaTeX for the entry, with the cursor drawn as a bar and empty slots as boxes. Catalog
        names are upright and names `is_defined` accepts are bold (`name_styles`)."""
        place = (self.path, self.pos, self.span) if cursor else None
        return _latex(self.root, place, [], is_defined)


def row_latex(row: Row, is_defined: Callable[[str], bool] = lambda _: False) -> str:
    """LaTeX for a row with no cursor; an empty slot is `EMPTY_SLOT`."""
    return _latex(row, None, [], is_defined)


_CLOSERS = {"(": ")", "[": "]", "{": "}"}
NEW_LINE = "\n"  # alt+Enter in a Calculator entry: the next statement, on a line of its own


def line_span(row: Sequence[Node], at: int) -> tuple[int, int]:
    """Where the line of `row` that gap `at` is on starts and ends (the end is before its
    `NEW_LINE`). A row of one line is all of it."""
    start = next((n for n in range(at, 0, -1) if row[n - 1] == NEW_LINE), 0)
    end = next((n for n in range(at, len(row)) if row[n] == NEW_LINE), len(row))
    return start, end


COMMENT = "©"  # the rest of the line is a remark, not maths (Actions ▸ Insert comment)


def text_places(row: Sequence[Node]) -> set[int]:
    """The places in `row` that are text, not maths: between quotes, and after a `©`, each as
    far as the end of its line at most."""
    found: set[int] = set()
    in_text = in_comment = False
    for index, node in enumerate(row):
        if node == NEW_LINE:
            in_text = in_comment = False
        elif in_comment:
            found.add(index)
        elif node == COMMENT and not in_text:
            in_comment = True
        elif node == '"':
            in_text = not in_text
        elif in_text:
            found.add(index)
    return found


def quoted_at_end(text: str) -> bool:
    """Whether something typed after `text` is inside its quotes or its comment."""
    quotes = 0
    for char in text.rpartition(NEW_LINE)[2]:
        if char == COMMENT and quotes % 2 == 0:
            return True
        quotes += char == '"'
    return quotes % 2 == 1


def split_comment(row: Sequence[Node]) -> tuple[Row, Row]:
    """`row` as its maths and its comment, which starts at the `©`. A remark with a line under it
    belongs to the program it is in, and stays there: the parser leaves it out."""
    inside = text_places(row)
    at = next((n for n, x in enumerate(row) if x == COMMENT and n not in inside), len(row))
    if "\n" in row[at:]:
        return list(row), []
    return list(row[:at]), list(row[at:])


def missing_closers(row: Row) -> str:
    """The closing brackets the line lacks at its end, innermost first (`sin(2*(3+4` needs `))`).
    Brackets inside a text string do not count."""
    wanted: list[str] = []
    text = text_places(row)
    for index, node in enumerate(row):
        if not isinstance(node, str) or index in text:
            continue
        if node in _CLOSERS:
            wanted.append(_CLOSERS[node])
        elif wanted and node == wanted[-1]:
            wanted.pop()
    return "".join(reversed(wanted))


def _is_name_char(node: Node | str) -> bool:
    return isinstance(node, str) and (node.isalnum() or node in "_.@")


def _closing(row: Row, start: int) -> int | None:
    """The index of the `)` that closes the `(` at `start`, among the characters of `row`."""
    depth = 0
    for index in range(start, len(row)):
        if row[index] == "(":
            depth += 1
        elif row[index] == ")":
            depth -= 1
            if depth == 0:
                return index
    return None


# The ASCII spellings of a symbol, longest first, and the letters after `@` that are one
_TYPED_SIGNS = (("<=>", "⇔"), ("@>", "▶"), ("@<", "∠"), ("<=", "≤"), (">=", "≥"), ("/=", "≠"),
    ("=>", "⇒"), ("->", "→"), ("=:", "→"))  # fmt: skip
_TYPED_LETTERS = {"d": "°", "r": "ʳ", "g": "ᵍ", "t": "ᵀ"}


def _typed_symbol(row: Row, index: int) -> tuple[str, int] | None:
    """The symbol typed in ASCII at `index` and how many characters it took, or None."""
    after = [node if isinstance(node, str) else "" for node in row[index : index + 4]]
    after += [""] * (4 - len(after))
    text = "".join(after)
    for typed, symbol in _TYPED_SIGNS:
        if after[: len(typed)] == list(typed):
            return symbol, len(typed)
    if after[0] != "@" or not after[1]:
        return None
    before = row[index - 1] if index else ""
    if after[1] == "E" and isinstance(before, str) and (before.isdigit() or before == "."):
        return ("ᴇ", 2) if after[2].isdigit() or after[2] in ("+", "-") else None
    if (symbol := _TYPED_LETTERS.get(after[1])) is None:
        return None
    degrees = after[1] == "d" and (before == "_" or (after[2].isdigit() and "'" in row[index:]))
    return (symbol, 2) if degrees or not text[2:3].isalnum() else None


def _symbol_or_text(row: Row, index: int) -> tuple[Row, int] | None:
    """What stands at `index` in place of a symbol typed in ASCII, or text in quote marks as it
    is; with how many characters of the row it takes. None for anything else."""
    if row[index] == '"':
        end = next((i for i in range(index + 1, len(row)) if row[i] == '"'), len(row) - 1)
        return row[index : end + 1], end + 1 - index
    symbol = _typed_symbol(row, index)
    return None if symbol is None else ([symbol[0]], symbol[1])


def modernised(row: Row) -> Row:
    """The line as a student would write it on paper: `pi` is π, `infinity` is ∞, `sqrt(x)` is a
    root template, `exp(x)` is ⅇ with a power, and a Catalog name typed in the wrong case is
    spelled as the Catalog spells it (`SOLVE` is `solve`, `define` is `Define`). A symbol typed
    in ASCII is the symbol (`30@d` is 30°, `a<=>b` is a⇔b, `theta` is θ; emulator run 8, D1 F2),
    and text between quote marks stays as it is. Used on a line
    once it has been entered; the typing is untouched until then, as on the device."""
    out: Row = []
    index = 0
    program_words = _program_words(row)
    while index < len(row):
        node = row[index]
        if isinstance(node, Template):
            out.append(Template(node.kind, [modernised(slot) for slot in node.slots], node.cols))
            index += 1
            continue
        if (kept := _symbol_or_text(row, index)) is not None:
            out.extend(kept[0])
            index += kept[1]
            continue
        if not (node.isascii() and node.isalpha()) or (out and _is_name_char(out[-1])):
            out.append(node)
            index += 1
            continue
        end = index
        while end < len(row) and _is_name_char(row[end]) and row[end] not in (".", "@"):
            end += 1
        word = "".join(str(n) for n in row[index:end]).casefold()
        close = _closing(row, end) if end < len(row) and row[end] == "(" else None
        if word in ("pi", "infinity"):
            out.append("π" if word == "pi" else "∞")
        elif word == "theta":
            out.append("θ")
        elif word == "sqrt" and close is not None:
            out.append(Template(Kind.ROOT, [modernised(row[end + 1 : close])]))
            end = close + 1
        elif word == "exp" and close is not None:
            out.extend(["ⅇ", Template(Kind.POWER, [modernised(row[end + 1 : close])])])
            end = close + 1
        elif (name := program_words.get(word) or catalog_spelling(word)) is not None:
            out.extend(name)
        else:
            out.extend(row[index:end])
        index = end
    return out


def _program_words(row: Row) -> Mapping[str, str]:
    """The words of `Func…EndFunc` and `Prgm…EndPrgm`, for a line that has such a block: on any
    other line `if` and `then` are names like the rest (FR-PROG-001)."""
    typed = {word.casefold() for word in re.findall(r"[A-Za-z]+", _characters(row))}
    return PROGRAM_WORDS if typed & {"func", "prgm"} else {}


def _characters(row: Row) -> str:
    return "".join(node if isinstance(node, str) else " " for node in row)


def catalog_spelling(word: str) -> str | None:
    """How the Catalog spells `word` (any case), or None for a name it does not own."""
    if word in _WORDS:
        return word
    if word == "define":
        return "Define"
    return _commands().get(word) or spelling(word)


def substitute_ans(row: Row, value: str) -> Row:
    """The line with each `ans` replaced by `value`, as the Teacher Software shows an entry in the
    history (emulator check 3, H1 g and H6 a). A value that is not a plain number is bracketed."""
    plain = re.fullmatch(r"[\d.]+(ᴇ-?\d+)?|[A-Za-zπⅇⅈ_][\w]*", value) is not None
    inserted: Row = list(value if plain else f"({value})")
    out: Row = []
    index = 0
    while index < len(row):
        node = row[index]
        if isinstance(node, Template):
            out.append(
                Template(node.kind, [substitute_ans(slot, value) for slot in node.slots], node.cols)
            )
            index += 1
            continue
        word = "".join(str(n) for n in row[index : index + 3]).casefold()
        before = bool(out) and _is_name_char(out[-1])
        after = index + 3 < len(row) and _is_name_char(row[index + 3])
        if word == "ans" and not before and not after:
            out.extend(inserted)
            index += 3
        else:
            out.append(node)
            index += 1
    return out


_SIGNS = frozenset(":=<>≤≥≠+-*/^|→!")


def _token_class(node: Node) -> str:
    """What a double-click groups a node with: `word` (names and numbers), `sign` (operators),
    `space`, or `one` (a template or bracket, on its own)."""
    if isinstance(node, Template):
        return "one"
    if node.isalnum() or node in "._πⅇⅈ":
        return "word"
    if node in _SIGNS:
        return "sign"
    return "space" if node.isspace() else "one"


def position_near(row: Row, em: float) -> int:
    """The gap in `row` nearest a click `em` ems from the left of its drawing. The history is
    drawn on the Flutter canvas, which gives Python no layout, so the widths are estimates
    (`estimated_width`): the cursor lands near the click, at the top level of the row."""
    left = 0.0
    for index, node in enumerate(row):
        if node == NEW_LINE:  # past the end of the first line
            return index
        width = _node_width(node)
        if em < left + width / 2:
            return index
        left += width
    return len(row)


def estimated_width(row: Row) -> float:
    """A row's width in ems as KaTeX sets it inline (`$...$`): fraction parts and exponents are
    at 70 per cent, binary operators and relations carry their spacing."""
    widest = across = 0.0
    for node in row:
        across = 0.0 if node == NEW_LINE else across + _node_width(node)
        widest = max(widest, across)
    return widest


def cursor_offset(editor: Editor) -> float:
    """How far the cursor is from the left of the line's drawing, in ems (an estimate, as
    `estimated_width` is): what a long line scrolls by to keep its cursor in view."""
    return _offset(editor.root, editor.path, editor.pos)


def _offset(row: Row, path: Sequence[tuple[int, int]], pos: int) -> float:
    if not path:
        return estimated_width(row[line_span(row, pos)[0] : pos])
    index, slot = path[0]
    node = _template(row[index])
    inner = _offset(node.slots[slot], path[1:], pos)
    if node.kind in (Kind.FRACTION, Kind.POWER):
        lead = _SCRIPT * inner
    elif node.kind is Kind.ROOT:
        lead = 0.83 + inner
    else:  # about: the slots before this one, then the place in it
        lead = 0.5 + sum(estimated_width(s) or 0.6 for s in node.slots[:slot]) + inner
    start = line_span(row, index)[0]
    return estimated_width(row[start:index]) + min(lead, _node_width(node))


_WIDE = {**dict.fromkeys("+-−", 1.22), **dict.fromkeys("=<>≤≥≠", 1.33), "*": 0.72, " ": 0.25}
_NARROW = {**dict.fromkeys(".,:;'!|", 0.28), **dict.fromkeys("()[]{}", 0.39)}
_SCRIPT = 0.7  # a fraction's parts and an exponent, set at script size


def _node_width(node: Node) -> float:
    if isinstance(node, str):
        return _WIDE.get(node) or _NARROW.get(node) or (0.72 if node.isupper() else 0.5)
    slots = [estimated_width(slot) or 0.6 for slot in node.slots]  # an empty slot is a box
    if node.kind is Kind.FRACTION:
        return _SCRIPT * max(slots) + 0.24
    if node.kind is Kind.POWER:
        return _SCRIPT * slots[0]
    if node.kind is Kind.ROOT:
        return 0.83 + slots[0]
    if node.kind is Kind.MATRIX and node.cols:
        columns = [max(slots[c :: node.cols]) for c in range(node.cols)]
        return sum(columns) + node.cols + 0.5
    return sum(slots) + 1.0


def linear_text(nodes: Row) -> str:
    """The TI text of some nodes, as for the system clipboard."""
    return _linear(nodes)


def format_target(path: Sequence[tuple[int, int]], pos: int) -> str:
    """A cursor target as GUI event text, `INDEX.SLOT/INDEX.SLOT:POS` (the path may be empty)."""
    return "/".join(f"{i}.{s}" for i, s in path) + f":{pos}"


def parse_target(text: str) -> tuple[list[tuple[int, int]], int]:
    """The inverse of `format_target`; a malformed text raises `ValueError`."""
    steps, _, pos = text.rpartition(":")
    path: list[tuple[int, int]] = []
    for step in filter(None, steps.split("/")):
        index, _, slot = step.partition(".")
        path.append((int(index), int(slot)))
    return path, int(pos)


def _unit(path: list[tuple[int, int]], pos: int, shared: int) -> tuple[int, int]:
    """The nodes of the common row that a cursor stands for: the template holding it, or the gap."""
    if len(path) > shared:
        return (path[shared][0], path[shared][0] + 1)
    return (pos, pos)


def _operand(text: str, start: int, *, root: bool) -> tuple[str, int]:
    """The operand of a `^` or `√` at `start`, and the index after it, as the parser reads it. A
    bracketed group loses its brackets. Otherwise an exponent is a sign, then one number (`x^2x`
    is x²·x) or one name, then any postfix signs (`!`) and a further `^` with its own operand
    (`2^-x^2` is 2 to the −x², not (2^−x)²). A root without brackets takes a run of term
    characters."""
    if start < len(text) and text[start] == "(":
        depth = 0
        for end in range(start, len(text)):
            depth += {"(": 1, ")": -1}.get(text[end], 0)
            if depth == 0:
                return text[start + 1 : end], end + 1
        return text[start + 1 :], len(text)  # unbalanced: the rest
    if root:
        end = start
        while end < len(text) and text[end] in _TERM_CHARS:
            end += 1
        return text[start:end], end
    end = start + (start < len(text) and text[start] == "-")
    number = _NUMBER.match(text, end)
    if number is not None:
        end = number.end()
    else:
        while end < len(text) and text[end] in _TERM_CHARS:
            end += 1
    while end < len(text) and text[end] in _POSTFIX_SIGNS:
        end += 1
    if end > start and end < len(text) and text[end] == "^":
        _, end = _operand(text, end + 1, root=False)  # right-associative: it is in this exponent
    return text[start:end], end


_NUMBER = re.compile(r"(\d+\.?\d*|\.\d+)(ᴇ-?\d+)?")
_POSTFIX_SIGNS = frozenset("!°ʳᵍᵀ'")


def _template(node: Node) -> Template:
    assert isinstance(node, Template)
    return node


def _takes_numerator(node: Node) -> bool:
    return node in _NUMERATOR_CHARS if isinstance(node, str) else True  # any template is a term


def _is_bracketed(run: Row) -> bool:
    if not run or run[0] != "(" or run[-1] != ")":
        return False
    return _matching_open(run, len(run) - 1) == 0 and len(run) > len("()")


class _Typed(str):
    """A closing bracket the user typed, as opposed to one a menu pasted or a typed `(` brought
    with it: a later typed `)` does not step over it (`Editor._steps_over`)."""

    __slots__ = ()


class _Paired(str):
    """A bracket of a pair made by typing: a typed `(` and the `)` it brought, or a typed `)`
    with no `(` to close and the `(` put at the start of the line for it. Backspace between
    an empty pair deletes both; otherwise a bracket is deleted alone (`Editor.backspace`)."""

    __slots__ = ()


class _TypedPaired(_Typed, _Paired):
    """A typed `)` that made its own pair: not stepped over."""

    __slots__ = ()


def _typed_partner(row: Row, index: int) -> int | None:
    """The other bracket of the typed pair whose bracket is at `index`, if it is one."""
    node = row[index]
    if not isinstance(node, _Paired):
        return None
    partner = _matching_open(row, index) if node == ")" else _matching_close(row, index)
    if partner is None or partner == index or not isinstance(row[partner], _Paired):
        return None
    return partner


def _matching_close(row: Row, open_: int) -> int | None:
    """Index of the `)` that matches the `(` at `open_`; None if there is none."""
    depth = 0
    for index in range(open_, len(row)):
        if row[index] == "(":
            depth += 1
        elif row[index] == ")":
            depth -= 1
            if depth == 0:
                return index
    return None


def _unmatched_closers(row: Row) -> int:
    """How many `)` in the row have no `(` before them to close."""
    return len(_unmatched_closer_indices(row))


def _unmatched_closer_indices(row: Row) -> list[int]:
    """Where the `)` in the row are that have no `(` before them to close."""
    depth = 0
    unmatched: list[int] = []
    for index, node in enumerate(row):
        if node == "(":
            depth += 1
        elif node == ")":
            if depth:
                depth -= 1
            else:
                unmatched.append(index)
    return unmatched


def _matching_open(row: Row, close: int) -> int:
    """Index of the `(` that matches the `)` at `close`; 0 if the brackets are unbalanced."""
    depth = 0
    for index in range(close, -1, -1):
        if row[index] == ")":
            depth += 1
        elif row[index] == "(":
            depth -= 1
            if depth == 0:
                return index
    return 0


# After one of these a function-like template needs an explicit `*`: `x` then |□| would
# otherwise read as `xabs(`, and `2` then a system as `2{`.
_JOINS = _TERM_CHARS | {")", "]", "}"}


def _linear(row: Row) -> str:
    out: list[str] = []
    for node in row:
        if isinstance(node, str):
            out.append(node)
            continue
        spec = spec_of(node.kind)  # the line form of the dialect in use (`templates.using`)
        text = spec.linear([_linear(slot) for slot in node.slots], node.cols)
        out.append(("*" if spec.joins and out and out[-1][-1:] in _JOINS else "") + text)
    return "".join(out)


# The cursor's bar. Anything in the LaTeX takes part in its layout, and the renderer has no
# `\smash`: a bar taller than the digits beside it makes a small fraction, a radical and the
# brackets round them grow as the cursor passes. So the bar is as tall as a digit at the size
# its row is set at (full, script, script of a script), with no depth, and sits between two
# kerns that take its width back: nothing moves, whatever the cursor is in.
_BAR_HEIGHTS = (0.64, 0.45, 0.31)  # ems of the line's own size, by how small the row is set
_BAR_COLOUR, _BAR_COLOUR_IN_SELECTION = (
    "#4da3ff",
    "#0b3d78",
)  # the second is darker, on the highlight
# How much smaller than its template each slot is set (in Tab order); a slot not listed is not
_SMALLER: dict[Kind, tuple[int, ...]] = {
    Kind.FRACTION: (1, 1),
    Kind.POWER: (1,),
    Kind.NTH_ROOT: (2, 0),
    Kind.LOG: (1, 0),
    Kind.DERIVATIVE: (1, 0),
    Kind.DERIVATIVE2: (1, 0),
    Kind.DERIVATIVE_N: (2, 1, 0),
    Kind.INTEGRAL: (1, 1, 0, 0),
    Kind.SUM: (1, 1, 1, 0),
    Kind.PRODUCT: (1, 1, 1, 0),
    Kind.LIMIT: (1, 1, 2, 0),
}


def _bar(level: int, *, selected: bool = False) -> str:
    height = _BAR_HEIGHTS[min(level, len(_BAR_HEIGHTS) - 1)]
    colour = _BAR_COLOUR_IN_SELECTION if selected else _BAR_COLOUR
    bar = rf"{{\color{{{colour}}}\rule{{0.06em}}{{{height}em}}}}"
    return bar if selected else rf"\kern-0.03em{bar}\kern-0.03em "


# A `+` or `-` at the cursor that is a sign, not an operator: first in its row, or after these
_SIGNS_AT_START = ("+", "-")
_BEFORE_A_SIGN = frozenset("([{,;=<>≤≥≠+-*/|→")
_EMPTY_SLOT = r"\square"
EMPTY_SLOT = _EMPTY_SLOT  # public: how `row_latex` draws an empty slot
_SELECTION = "#7fb2e8"
_SYMBOLS = {
    "*": r"\cdot ",
    "\\": r"\backslash ",
    "~": r"\sim ",
    "|": r"\vert ",
    "<": r"\lt ",
    ">": r"\gt ",
    "≤": r"\le ",
    "≥": r"\ge ",
    "≠": r"\ne ",
    "{": r"\{",
    "}": r"\}",
    "π": r"\pi ",
    "∞": r"\infty ",
    "ⅇ": r"\mathbf{e}",  # bold upright, so the constants stand out from the variables e and i
    "ⅈ": r"\boldsymbol{i}",  # bold italic, as the device draws it
    " ": r"\ ",  # TeX drops a plain space, which would run `and` into its equations
    "%": r"\%",
    '"': r'\mathtt{"}',  # straight, as the device draws it: KaTeX_Main's quote is curly
    "_": r"\_",
    "#": r"\#",
    "&": r"\&",
    "$": r"\$",
    "∠": r"\angle ",
    "°": r"^\circ ",
    "→": r"\to ",
    "▶": r"\triangleright ",
    "⇒": r"\Rightarrow ",
    "⇔": r"\Leftrightarrow ",
    "ᵀ": r"^{\mathsf{T}}",
    "ʳ": r"^{\mathrm{r}}",
    "ᵍ": r"^{\mathrm{g}}",
    "ᴇ": r"\mathrm{E}",
}


class Style(StrEnum):
    """How a name's letters are drawn. A name with neither style stays italic, as a variable."""

    ROMAN = "roman"  # upright: a Catalog name (function, command, `Define`) or a word operator
    BOLD = "bold"  # a name the Problem defines: a variable, an expression, a function...
    BOLD_ITALIC = "bold italic"  # the imaginary unit ⅈ


# Names that are never a plain variable: `ans`, the words that join conditions, and the values
# `true`, `false` and `undef` (upright on the device, emulator calc2 results)
_WORDS = frozenset({"ans", "and", "or", "xor", "not", "true", "false", "undef"})
# The calculator's own result variables (`tvm.pmt`, `stat.sx`) are one name each, bold once set.
_SYSTEM_PREFIXES = ("tvm.", "stat.")


_PROGRAM_SPELLINGS = frozenset(PROGRAM_WORDS.values())


def is_catalog_name(name: str) -> bool:
    """Whether `name` is in the Catalog: a function, a command such as `DelVar`, `Define`, or a
    program's word spelled as the Catalog does, such as `EndIf` (`endif` is a variable)."""
    word = name.casefold()
    if name in _PROGRAM_SPELLINGS:
        return True
    return word in _WORDS or word in _commands() or word == "define" or is_builtin(word)


def _commands() -> Mapping[str, str]:
    """The default dialect's statements written without parentheses (`SortA`), casefolded to
    their spelling; none in an app with no calculator dialect (Pseudocode alone)."""
    try:
        return default_dialect().syntax.commands
    except LookupError:
        return {}


def name_styles(
    row: Row,
    is_defined: Callable[[str], bool],
    is_command: Callable[[str], bool] = is_catalog_name,
) -> dict[int, Style]:
    """The style of each letter that belongs to a name which is not a plain variable: Catalog
    names (`Define`, `solve`, `sin`, `ans`, `and`) upright, and names the Problem defines (any
    value or function, and `tvm.pmt` style system variables once something has set them) bold.
    Any other name is italic. The device draws bold only on the entry line: a history row is
    drawn with `is_defined` false for every name (emulator check 4, A4). Letters inside a string
    (between quotes) are text, so they are upright too. `is_command` says which names are the
    calculator's own: the Catalog's, unless the app has others."""
    styles: dict[int, Style] = {}
    run: list[int] = []
    text = text_places(row)
    for index, node in enumerate([*row, ""]):
        if index in text:
            if isinstance(node, str) and node.isalpha():
                styles[index] = Style.ROMAN
            continue
        in_unit = bool(run) and row[run[0]] == "_" and isinstance(node, str)
        if in_unit and (node.isalnum() or (node == "°" and len(run) == 1)):
            run.append(index)  # `_μm`, `_inH2O`, `_°C`
            continue
        if isinstance(node, str) and node.isascii() and (node.isalpha() or node == "_"):
            run.append(index)
            continue
        if run and isinstance(node, str) and node == "." and _dotted(row, run, index):
            run.append(index)  # `tvm.` goes on into `tvm.pmt`
            continue
        if run:
            name = "".join(str(row[i]) for i in run)
            before = "".join(str(node) for node in row[max(run[0] - 2, 0) : run[0]])
            converts = before.endswith(("▶", "@>")) and name[0] != "_"  # `▶Polar`, `▶Decimal`
            style = (
                Style.ROMAN
                if converts
                else Style.BOLD
                if is_defined(name)
                else Style.ROMAN
                if is_command(name) or (name[0] == "_" and len(name) > 1)
                else None
            )
            if style is not None:
                styles.update({i: style for i in run if name[0] != "_" or str(row[i]).isalnum()})
        run = []
    return styles


def _dotted(row: Row, run: list[int], index: int) -> bool:
    """Whether the `.` at `index` continues the name in `run` as a system name (`tvm.`)."""
    word = "".join(str(row[i]) for i in run).casefold()
    return f"{word}.".startswith(_SYSTEM_PREFIXES) and word in ("tvm", "stat")


def at_constants(row: Row) -> dict[int, str]:
    """TI's `@` names: the index of the `@` (shown as nothing) and of each character after it, as
    shown. `@e` and `@i` are the constants the palette's ⅇ and ⅈ give; `@n1` and `@c1` are the
    arbitrary integers and constants `solve` names (shown `n1`, `c1`; emulator calc4 results)."""
    shown: dict[int, str] = {}
    for index in range(len(row) - 1):
        if row[index] != "@" or not isinstance(letter := row[index + 1], str):
            continue
        end = index + 2
        if letter in ("n", "c"):
            while end < len(row) and isinstance(row[end], str) and str(row[end]).isdigit():
                end += 1
            if end == index + 2:
                continue  # `@n` alone is not one of them
        elif letter not in ("e", "i"):
            continue
        after = row[end] if end < len(row) else ""
        if not (isinstance(after, str) and after.isalnum()):
            shown[index] = ""
            shown.update({i: str(row[i]) for i in range(index + 1, end)})
    return shown


_FONTS = {Style.ROMAN: "mathrm", Style.BOLD: "mathbf", Style.BOLD_ITALIC: "boldsymbol"}


def constant_style(letter: str) -> Style:
    """ⅇ is drawn bold upright, ⅈ and the `solve` constants (`n1`) bold italic (emulator check 4,
    A13; calc4 results)."""
    return Style.BOLD if letter == "e" else Style.BOLD_ITALIC


type Place = tuple[list[tuple[int, int]], int, tuple[int, int]]


def _stretch_brackets(row: Row, pieces: list[str], span: tuple[int, int]) -> None:
    """Round brackets around something taller than a line (a fraction, a root, a matrix) grow
    with it, as `\\left( \\right)`. A pair split by the selection's edge stays plain, since the
    highlight box cannot hold one half of a `\\left \\right` pair."""
    low, high = span
    opened: list[int] = []
    text = text_places(row)
    for index, node in enumerate(row):
        if index in text:
            continue
        if node == "(":
            opened.append(index)
        elif node == ")" and opened:
            start = opened.pop()
            tall = any(
                isinstance(n, Template) and n.kind is not Kind.POWER for n in row[start + 1 : index]
            )
            # a bare cursor splits nothing: only a selection's edge inside the pair does
            whole = low == high or (low <= start and index < high) or index < low or start >= high
            if tall and whole:
                pieces[start], pieces[index] = r"\left(", r"\right)"


def _latex(
    row: Row,
    place: Place | None,
    here: list[tuple[int, int]],
    is_defined: Callable[[str], bool],
    level: int = 0,
) -> str:
    """The row as LaTeX. `place` is the cursor's path, its position and the selected span;
    `level` is how small the row is set (0 full size, 1 a script, 2 a script's script). An
    entry of several lines is an array with no cursor: the entry line is drawn by
    `math_layout`."""
    if not here and NEW_LINE in row:
        lines = [""]
        start = 0
        while start <= len(row):
            end = line_span(row, start)[1]
            lines.append(_latex(row[start:end], None, [], is_defined) if end > start else "")
            start = end + 1
        return rf"\begin{{array}}{{l}}{r' \\ '.join(lines[1:])}\end{{array}}"
    here_cursor = place is not None and place[0] == here
    at = place[1] if place is not None else -1
    low, high = place[2] if here_cursor and place is not None else (0, 0)
    styles = name_styles(row, is_defined)
    constants = at_constants(row)
    if not row:  # an empty slot keeps its box under the cursor; an empty line is only the cursor
        return (_bar(level) if here_cursor else "") + (
            "" if here_cursor and not here else _EMPTY_SLOT
        )
    pieces: list[str] = []
    for i, node in enumerate(row):
        if i in constants:
            letter = constants[i]
            pieces.append(rf"\{_FONTS[constant_style(letter)]}{{{letter}}}" if letter else "")
            continue
        if isinstance(node, str):
            style = styles.get(i)
            pieces.append(rf"\{_FONTS[style]}{{{node}}}" if style else _SYMBOLS.get(node, node))
            continue
        smaller = _SMALLER.get(node.kind, ())
        slots = [
            _latex(
                slot,
                place,
                [*here, (i, s)],
                is_defined,
                level + (smaller[s] if s < len(smaller) else 0),
            )
            for s, slot in enumerate(node.slots)
        ]
        pieces.append(SPECS[node.kind].latex(slots, node.cols))
    _stretch_brackets(row, pieces, (low, high))
    cursor = _bar(level) if here_cursor else ""
    if high > low:
        chosen = "".join(pieces[low:high])
        if here_cursor:  # the cursor sits inside the highlight at its edge, so no gap opens
            bar = _bar(level, selected=True)
            chosen = bar + chosen if at == low else chosen + bar
        # \colorbox draws no fill; \fcolorbox pads by 0.34em, so pull the contents back to its edges
        box = (
            rf"\fcolorbox{{{_SELECTION}}}{{{_SELECTION}}}"
            rf"{{$\kern-0.34em {chosen}\kern-0.34em$}}"
        )
        return "".join(pieces[:low]) + box + "".join(pieces[high:])
    if not here_cursor:
        return "".join(pieces)
    sign = at < len(row) and row[at] in _SIGNS_AT_START
    before = row[at - 1] if at else ""
    if sign and (at == 0 or (isinstance(before, str) and before in _BEFORE_A_SIGN)):
        # the cursor is an atom of its own to TeX, and a sign after an atom is spaced as an
        # operator: in braces the sign stays a sign, so it does not move as the cursor comes
        pieces[at] = "{" + pieces[at] + "}"
    return "".join(pieces[:at]) + cursor + "".join(pieces[at:])
