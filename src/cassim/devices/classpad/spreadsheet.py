"""The Spreadsheet application's model: cells, references and what a recalculation works out
(UG ch. 13, 13-1).

A sheet has 64 columns (A to BL) and 999 rows. A cell holds what was typed and its data type:
a new cell is text, where a single number is a constant and anything else is text; a
calculation cell works its entry out (`2^3` shows 8). An entry that starts with `=` is a
formula in either type. A formula's references are relative (`A1`), absolute (`$A$1`) or
mixed (`$A1`, `A$1`), and a range (`A1:B3`) is a list read down each column in turn
(`{A1,A2,A3,B1,B2,B3}`: UG p. 242). Copy and paste moves a relative reference with the cell
(p. 223), as in Excel; one moved off the sheet has `?` for its column (or row) and the cell
shows `#REF` (ClassPad check 5 AL5: `=A8` pasted a column left is `=?8`). The cell
functions `row`, `col` and `count` are worked out here and `cellif` is the engine's `when`
(p. 241); everything else is the engine's, so a formula's cell references are replaced by
their values before the engine sees it.

A recalculation goes through the formula and calculation cells in an order where every cell
comes after the cells it uses; a cell that refers to itself (or is in a loop), and one that
uses it, shows `#REF` (ClassPad check 5 AL7), and a cell whose formula cannot be worked out,
or that uses one, shows `#ERR` (p. 224). A formula with a syntax error (`=1+`) is refused
before it is stored (AL7: `syntax_probe`). An empty cell in a range is left out and one
referenced alone is 0 (AL9); a text cell referenced is its text in quotes. Nothing here
imports Flet or SymPy.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction

from cassim.devices.classpad import statistics as stats
from cassim.graph.scene import Align, Box, Fill, Label, Layer, Point, Scene, Segments, Shape, Stroke

COLUMNS = 64  # A to BL (UG p. 219)
ROWS = 999
ERROR = "#ERR"
REF = "#REF"  # a cell that refers to itself, or uses one that does (ClassPad check 5 AL7)
type Key = tuple[int, int]  # (column, row), both from 0

_REF = r"(\$?)([A-Z]{1,2})(\$?)([1-9][0-9]{0,2})"
REFERENCE = re.compile(rf"(?<![A-Za-z0-9_]){_REF}(?![A-Za-z0-9_(])")
RANGE = re.compile(rf"(?<![A-Za-z0-9_]){_REF}:{_REF}(?![A-Za-z0-9_(])")
_NUMBER = re.compile(r"[+\-−]?(?:\d+\.?\d*|\.\d+)(?:ᴇ[+\-−]?\d+)?")
# A reference pasted off the sheet: its column or row is `?` (check 5 AL5: `=?8`, `=?$1`);
# one to a cell taken out is `??` (check 6 AX1)
LOST = re.compile(r"(?<![A-Za-z0-9_\"])(?:\$?\?\$?[1-9][0-9]{0,2}|\$?[A-Z]{1,2}\$?\?|\?\?)")
_STRING = re.compile(r'"[^"]*"')  # a quoted string: its `?` is text, not a lost reference


def column_name(column: int) -> str:
    """`A` for 0, `Z` for 25, `AA` for 26, `BL` for 63."""
    if column < 26:  # noqa: PLR2004
        return chr(65 + column)
    return chr(64 + column // 26) + chr(65 + column % 26)


def column_index(name: str) -> int | None:
    """The column a name stands for, or None past BL."""
    if not name.isalpha() or not name.isupper() or not 1 <= len(name) <= 2:  # noqa: PLR2004
        return None
    index = ord(name[-1]) - 65 + (26 * (ord(name[0]) - 64) if len(name) == 2 else 0)  # noqa: PLR2004
    return index if index < COLUMNS else None


def cell_name(key: Key) -> str:
    return f"{column_name(key[0])}{key[1] + 1}"


def parse_cell(text: str) -> Key | None:
    """`B3` as (1, 2); `$B$3` too; None for anything else."""
    found = re.fullmatch(_REF, text.strip().upper())
    if found is None:
        return None
    column = column_index(found.group(2))
    row = int(found.group(4)) - 1
    if column is None or row >= ROWS:
        return None
    return column, row


def parse_range(text: str) -> tuple[Key, Key] | None:
    """`A1:B3` (or one cell) as its top left and bottom right cells."""
    first, _, last = text.partition(":")
    start, end = parse_cell(first), parse_cell(last or first)
    if start is None or end is None:
        return None
    return (
        (min(start[0], end[0]), min(start[1], end[1])),
        (max(start[0], end[0]), max(start[1], end[1])),
    )


def cells_in(start: Key, end: Key) -> list[Key]:
    """The cells of a range, down each column in turn (UG p. 242)."""
    return [(c, r) for c in range(start[0], end[0] + 1) for r in range(start[1], end[1] + 1)]


@dataclass
class Cell:
    """What was typed into a cell and its data type (`calc`: calculation, else text); `shown`
    and `value` are what the last recalculation made of it: the text drawn and the engine's
    form for a formula that uses the cell (None for an empty or text cell). `text` is what was
    worked out, before it is shown in the column's width and the cell's Number Format (`style`)
    or as a `fraction`."""

    entry: str = ""
    calc: bool = False
    shown: str = ""
    value: str | None = None
    text: str = ""
    style: str = ""  # Format ▸ Number Format, "" for System
    fraction: bool = False  # the toolbar's fraction and decimal switch (check 6 AX3)

    @property
    def worked_out(self) -> bool:
        """Whether the engine works the entry out: a formula, or a calculation cell's entry."""
        return self.entry.startswith("=") or (self.calc and bool(self.entry.strip()))

    def settle(self) -> None:
        """A cell the engine does not work out: a number is a constant, the rest text."""
        entry = self.entry.strip()
        self.give(entry, entry.replace("−", "-") if _NUMBER.fullmatch(entry) else None)

    def give(self, text: str, value: str | None, width: float | None = None) -> None:
        """What the cell came to, shown in a column `width` wide (the default if None)."""
        self.text, self.value = text, value
        self.present(COLUMN_W if width is None else width)

    def present(self, width: float) -> None:
        room = number_room(width)
        text = self.text
        self.shown = (
            text if self.value is None else styled(text, room, self.style, fraction=self.fraction)
        )

    def to_dict(self) -> dict[str, object]:
        found: dict[str, object] = {"entry": self.entry}
        if self.calc:
            found["calc"] = True
        if self.style:
            found["format"] = self.style
        if self.fraction:
            found["fraction"] = True
        return found


@dataclass
class Spreadsheet:
    cells: dict[Key, Cell] = field(default_factory=dict)
    widths: dict[int, float] = field(default_factory=dict)  # a column's, if not the default

    def width(self, column: int) -> float:
        return self.widths.get(column, COLUMN_W)

    def present(self) -> None:
        """Every cell shown again, after a width or a format changed."""
        for (column, _), cell in self.cells.items():
            cell.present(self.width(column))

    def cell(self, key: Key) -> Cell:
        return self.cells.get(key) or Cell()

    def put(self, key: Key, entry: str, *, calc: bool | None = None) -> None:
        """Type `entry` into a cell (an empty one is deleted unless it keeps a data type)."""
        cell = self.cells.get(key) or Cell()
        cell.entry = entry
        if calc is not None:
            cell.calc = calc
        if not entry and not cell.calc and not cell.style:
            self.cells.pop(key, None)
            return
        self.cells[key] = cell

    def last(self) -> Key:
        """The last column and row with something in them (0, 0 when empty)."""
        if not self.cells:
            return 0, 0
        return max(c for c, _ in self.cells), max(r for _, r in self.cells)

    def order(self) -> tuple[list[Key], set[Key]]:
        """The worked-out cells in an order where each comes after those it uses, and the
        cells in (or after) a loop."""
        uses = {key: uses_of(cell.entry) for key, cell in self.cells.items() if cell.worked_out}
        done: list[Key] = []
        state: dict[Key, int] = {}  # 1: being visited, 2: done
        looped: set[Key] = set()

        def visit(key: Key) -> bool:
            if state.get(key) == 2:  # noqa: PLR2004
                return key not in looped
            if state.get(key) == 1:
                return False
            state[key] = 1
            fine = True
            for used in uses.get(key, ()):
                if used in uses and not visit(used):
                    fine = False
            state[key] = 2
            if not fine:
                looped.add(key)
            done.append(key)
            return fine

        for key in sorted(uses):
            visit(key)
        return done, looped

    def engine_text(self, key: Key) -> str | None:
        """A worked-out cell's entry as the engine reads it: references replaced by values,
        `row`, `col` and `count` worked out, `cellif` as `when`. None when it uses a
        cell showing #ERR or #REF."""
        return self.formula(key)[0]

    def formula(self, key: Key) -> tuple[str | None, str]:
        """(`engine_text`, "") or, when the cell uses one showing #ERR or #REF, (None, what
        this cell shows: #REF if any it uses shows #REF, else #ERR)."""
        cell = self.cell(key)
        text = cell.entry[1:] if cell.entry.startswith("=") else cell.entry
        if LOST.search(_STRING.sub('""', text)):
            return None, REF
        try:
            text = _cell_functions(text)
            text = _weighted_sums(text)
            text = RANGE.sub(self._range_text, text)
            text = REFERENCE.sub(self._reference_text, text)
        except _UsesError as error:
            return None, error.shown
        return _cellif(text), ""

    def _reference_text(self, match: re.Match[str]) -> str:
        key = parse_cell(match.group(0))
        if key is None:
            return match.group(0)
        cell = self.cells.get(key)
        if cell is None or not cell.entry.strip():
            return "0"
        if cell.shown in FAILED:
            raise _UsesError(cell.shown)
        if cell.value is None:
            return '"' + cell.shown.replace('"', "") + '"'
        return f"({cell.value})"

    def _range_text(self, match: re.Match[str]) -> str:
        found = parse_range(match.group(0))
        if found is None:
            return match.group(0)
        items = []
        for key in cells_in(*found):
            cell = self.cells.get(key)
            if cell is None or not cell.entry.strip():
                continue
            if cell.shown in FAILED:
                raise _UsesError(cell.shown)
            items.append(cell.value if cell.value is not None else f'"{cell.shown}"')
        return "{" + ",".join(items) + "}"

    def to_dict(self) -> dict[str, object]:
        kept: dict[str, object] = {
            "cells": {cell_name(key): cell.to_dict() for key, cell in sorted(self.cells.items())}
        }
        if self.widths:
            kept["widths"] = {column_name(c): width for c, width in sorted(self.widths.items())}
        return kept

    @classmethod
    def from_dict(cls, raw: object) -> Spreadsheet:
        sheet = cls()
        cells = raw.get("cells") if isinstance(raw, dict) else None
        if not isinstance(cells, dict):
            return sheet
        for name, kept in cells.items():
            key = parse_cell(str(name))
            if key is None or not isinstance(kept, dict):
                continue
            entry = kept.get("entry", "")
            sheet.put(key, str(entry), calc=bool(kept.get("calc", False)))
            style = kept.get("format")
            style = str(style) if style in NUMBER_FORMATS else ""
            cell = sheet.cells.get(key)
            if cell is None and (
                style or kept.get("fraction") is True
            ):  # an empty cell keeps the format given to it
                cell = sheet.cells[key] = Cell()
            if cell is not None:
                cell.style = style
                cell.fraction = kept.get("fraction") is True
        widths = raw.get("widths") if isinstance(raw, dict) else None
        for name, width in widths.items() if isinstance(widths, dict) else ():
            column = column_index(str(name))
            if column is not None and isinstance(width, (int, float)) and wide_enough(width):
                sheet.widths[column] = float(width)
        return sheet


class _UsesError(Exception):
    """A formula uses a cell showing #ERR or #REF (`shown`), or a cell function is wrong."""

    def __init__(self, shown: str = ERROR) -> None:
        super().__init__(shown)
        self.shown = shown


FAILED = (ERROR, REF)


def syntax_probe(entry: str) -> str:
    """A formula (or a calculation cell's entry) with every reference as 0 and every range as
    {0}, for the engine to check its syntax before the cell is stored (ClassPad check 5 AL7:
    `=1+` is refused with Invalid Syntax and not stored)."""
    text = entry[1:] if entry.startswith("=") else entry
    text = RANGE.sub("{0}", text)
    return _cellif(REFERENCE.sub("0", text))


def closed(entry: str) -> str:
    """A formula with the closing brackets it lacks put in, as the device does when it is
    stored (UG p. 222: `=mean(B1:B3`)."""
    if not entry.startswith("="):
        return entry
    depth = 0
    for ch in entry:
        depth += {"(": 1, ")": -1}.get(ch, 0)
    return entry + ")" * max(0, depth)


def uses_of(entry: str) -> set[Key]:
    """The cells a formula or calculation entry uses."""
    found: set[Key] = set()
    for match in RANGE.finditer(entry):
        ends = parse_range(match.group(0))
        if ends is not None:
            found.update(cells_in(*ends))
    for match in REFERENCE.finditer(RANGE.sub(" ", entry)):
        key = parse_cell(match.group(0))
        if key is not None:
            found.add(key)
    return found


def moved(entry: str, columns: int, rows: int) -> str:
    """A formula pasted `columns` right and `rows` down: its relative references move with it,
    the `$` parts stay (UG p. 223). A column or row moved off the sheet is `?` (check 5 AL5:
    `=A8` a column left is `=?8`, `=A$1` is `=?$1`; the row's `A?` is a guess [TBC])."""
    if not entry.startswith("="):
        return entry

    def move(match: re.Match[str]) -> str:
        fixed_column, name, fixed_row, row = match.groups()
        column = column_index(name)
        if column is None:
            return match.group(0)
        new_column = column if fixed_column else column + columns
        new_row = int(row) - 1 if fixed_row else int(row) - 1 + rows
        column_text = column_name(new_column) if 0 <= new_column < COLUMNS else "?"
        row_text = str(new_row + 1) if 0 <= new_row < ROWS else "?"
        return f"{fixed_column}{column_text}{fixed_row}{row_text}"

    return "=" + REFERENCE.sub(move, entry[1:])


def _arguments(text: str, start: int) -> tuple[list[str], int]:
    """The arguments of a call whose `(` is at `start`, split at the top-level commas, and
    the index after its `)` (the end of the text if it is not closed)."""
    depth, pieces, begin = 0, [], start + 1
    for at in range(start, len(text)):
        ch = text[at]
        if ch in "({[":
            depth += 1
        elif ch in ")}]":
            depth -= 1
            if depth == 0:
                pieces.append(text[begin:at])
                return pieces, at + 1
        elif ch == "," and depth == 1:
            pieces.append(text[begin:at])
            begin = at + 1
    pieces.append(text[begin:])
    return pieces, len(text)


_CELL_FUNCTION = re.compile(r"(?<![A-Za-z0-9_])(row|col|count)\(")


def _cell_functions(text: str) -> str:
    """`row(B3)` is 3, `col(B3)` is 2 and `count(A1:B3)` the cells in the range, 6: blank and
    text cells count too (ClassPad check 5 AL9)."""
    while (match := _CELL_FUNCTION.search(text)) is not None:
        arguments, end = _arguments(text, match.end() - 1)
        found = parse_range(arguments[0]) if len(arguments) == 1 else None
        if found is None:
            raise _UsesError
        name = match.group(1)
        if name == "row":
            value = found[0][1] + 1
        elif name == "col":
            value = found[0][0] + 1
        else:
            value = len(cells_in(*found))
        text = text[: match.start()] + str(value) + text[end:]
    return text


_SUM = re.compile(r"(?<![A-Za-z0-9_])sum\(")


def _weighted_sums(text: str) -> str:
    """`sum(A1:A3,B1:B3)`: the second range is the first's frequencies, so the sum is of the
    products, 1·5+2·4+3·6 = 31 for 1, 2, 3 and 5, 4, 6 (Example 1305, seen on the emulator in
    ClassPad check 5 AL4: not 21, the two ranges' total)."""
    at = 0
    while (match := _SUM.search(text, at)) is not None:
        arguments, end = _arguments(text, match.end() - 1)
        at = match.end()
        if len(arguments) == 2 and all(RANGE.fullmatch(a.strip()) for a in arguments):  # noqa: PLR2004
            first, second = (a.strip() for a in arguments)
            product = f"sum(({first})*({second}))"
            text = text[: match.start()] + product + text[end:]
            at = match.start() + len(product)
    return text


_CELLIF = re.compile(r"(?<![A-Za-z0-9_])cellif\(")


def _cellif(text: str) -> str:
    """`cellif(test, if true, if false, if neither)` as the engine's `when`, which takes the
    same four (UG p. 241)."""
    return _CELLIF.sub("when(", text)


def iter_rows(sheet: Spreadsheet, column: int) -> Iterator[Cell]:
    """A column's cells from row 1 down to its last."""
    _, last = sheet.last()
    for row in range(last + 1):
        yield sheet.cell((column, row))


# ---- the window: the cell cursor, the selection and what is drawn ----------------------------

ROW_H = 18.0  # px a row at a scale of 1
COLUMN_W = 80.0  # px a column: the device's default Column Width (ClassPad check 5 AL6)
LEAST_W, MOST_W = 20.0, 400.0  # Column Width's limits (a guess: BB6)
FIGURES = 10  # the most significant figures shown, in a wide column (check 6 AP9)
SYSTEM, NORMAL_1, NORMAL_2 = "System", "Normal 1", "Normal 2"
NUMBER_FORMATS = (  # Format ▸ Number Format's list (check 6 AX3)
    SYSTEM, NORMAL_1, NORMAL_2,
    *(f"Fix {n}" for n in range(10)), *(f"Sci {n}" for n in range(10)),
)  # fmt: skip
HEAD_W = 30.0  # px the row numbers' column


@dataclass
class SheetCursor:
    """The selected cell, the other end of a selected range (`anchor`), and the top left cell
    drawn."""

    column: int = 0
    row: int = 0
    anchor: Key | None = None
    left: int = 0
    top: int = 0

    @property
    def key(self) -> Key:
        return self.column, self.row

    def selection(self) -> tuple[Key, Key]:
        """The selected range's top left and bottom right cells (one cell when no range)."""
        other = self.anchor or self.key
        return (
            (min(other[0], self.column), min(other[1], self.row)),
            (max(other[0], self.column), max(other[1], self.row)),
        )

    def go(self, key: Key, *, extend: bool = False) -> None:
        """Select a cell, or with `extend` make the range reach it."""
        if extend and self.anchor is None:
            self.anchor = self.key
        elif not extend:
            self.anchor = None
        self.column = max(0, min(COLUMNS - 1, key[0]))
        self.row = max(0, min(ROWS - 1, key[1]))

    def keep_in_view(self, sheet: Spreadsheet, width: float, rows: int, scale: float) -> None:
        self.left = min(self.left, self.column)
        while self.left + len(edges(sheet, self.left, width, scale)) - 1 <= self.column:
            self.left += 1
        self.top = min(max(self.top, self.row - rows + 1), self.row)

    def selection_name(self) -> str:
        start, end = self.selection()
        return cell_name(start) if start == end else f"{cell_name(start)}:{cell_name(end)}"


def edges(sheet: Spreadsheet, left: int, width: float, scale: float = 1.0) -> list[float]:
    """The left edges of the whole columns that fit beside the row numbers, from column `left`
    (at least one), and the last one's right edge."""
    found = [HEAD_W * scale]
    for column in range(left, COLUMNS):
        right = found[-1] + sheet.width(column) * scale
        if right > width and len(found) > 1:
            break
        found.append(right)
    return found


def cell_at(
    sheet: Spreadsheet, cursor: SheetCursor, x: float, y: float, scale: float = 1.0
) -> Key | None:
    """The cell under a point of the grid, or None on the heads."""
    row = int(y // (ROW_H * scale)) - 1
    if x < HEAD_W * scale or row < 0:
        return None
    column, right = cursor.left, (HEAD_W + sheet.width(cursor.left)) * scale
    while x >= right and column < COLUMNS:
        column += 1
        right += sheet.width(column) * scale
    key = (column, cursor.top + row)
    return key if key[0] < COLUMNS and key[1] < ROWS else None


def wide_enough(width: float) -> bool:
    return LEAST_W <= width <= MOST_W


def number_room(width: float) -> int:
    """The characters a number takes in a column: 7 in one 80 wide, 4 in one of 50 and 12 or
    more in one of 140 (check 5 AL6; check 6 AP9)."""
    return max(1, int((width - 8) // 10))


def size_of(value: Fraction | float | None) -> float | Decimal | None:
    """A number to be written: a Decimal for one past a float's range (`200!`), and None for
    one that is not finite."""
    if value is None:
        return None
    try:
        return float(value) if math.isfinite(value) else None
    except OverflowError:
        exact = Fraction(value)
        return Decimal(exact.numerator) / Decimal(exact.denominator)


def styled(text: str, room: int, style: str = "", *, fraction: bool = False) -> str:
    """A result as its cell shows it: a number that is not whole as a decimal (`7/3` as
    2.33333) unless the cell shows fractions, a whole one too long for the column with `ᴇ`
    (2.3ᴇ+10, check 5 AL6), one with a Number Format in it (Fix 2: 0.33, check 6 AX3) if it
    fits, and anything else as it is. The cell keeps the exact value for its formulas."""
    value = stats.number(text)
    size = size_of(value)
    if value is None or size is None or (fraction and "/" in text):
        return text
    kind, _, digits = style.partition(" ")
    if kind == "Fix" and len(found := f"{size:.{digits}f}") <= room:
        return found
    if kind == "Sci" and len(found := _powered(size, int(digits) or FIGURES)) <= room:
        return found
    if style == NORMAL_1 and 0 < abs(value) < 0.01:  # noqa: PLR2004 (as Basic Format's)
        return _with_power(size, room)
    if value == int(value) and len(text) <= room and "ᴇ" not in text:
        return text
    return decimal(size, room)


def needed(cell: Cell) -> float:
    """The width that shows a cell whole: a number to `FIGURES` figures, or its text."""
    if cell.value is None:
        return max(LEAST_W, len(cell.text) * 8.0 + 6)
    text = styled(cell.text, FIGURES + 4, cell.style, fraction=cell.fraction)
    return max(LEAST_W, len(text) * 10.0 + 8)


def decimal(value: float | Decimal, room: int = 7) -> str:
    """A worked-out number as a cell shows it: as many significant figures as fit in `room`
    characters (ClassPad check 5: `=mean(B1:B3)` of 2, 4, 1 shows 2.33333, a sum 10.3333 and
    `=1/3` 0.33333, AL6), else `ᴇ` with fewer (23456789012 shows 2.3ᴇ+10; the form of a
    negative power is [TBC])."""
    for figures in range(FIGURES, 0, -1):
        text = f"{value:.{figures}g}"
        if "e" not in text.lower() and len(text) <= room:
            return text
    return _with_power(value, room)


def _with_power(value: float | Decimal, room: int) -> str:
    """As many figures as fit before a power of ten, with no 0s at the end."""
    text = ""
    for figures in range(FIGURES, 0, -1):
        mantissa, _, power = _powered(value, figures).partition("ᴇ")
        if "." in mantissa:
            mantissa = mantissa.rstrip("0").rstrip(".")
        text = f"{mantissa}ᴇ{power}"
        if len(text) <= room:
            return text
    return text


def _powered(value: float | Decimal, figures: int) -> str:
    mantissa, _, power = f"{value:.{figures - 1}e}".lower().partition("e")
    return f"{mantissa}ᴇ{int(power):+d}"


def fitted(text: str, room: int) -> str:
    """A cell's text cut at the column's edge, with no `…` (ClassPad check 5 AL6)."""
    return text[:room]


def sheet_scene(sheet: Spreadsheet, cursor: SheetCursor, width: float, height: float,
                scale: float = 1.0) -> Scene:  # fmt: skip
    """The grid: the column letters and row numbers, the cells shown (text to the left, numbers
    to the right: UG p. 220), and the selection. Layers `grid`, `cells` and `cursor`."""
    row_h, head_w = ROW_H * scale, HEAD_W * scale
    size = 12 * scale
    rows = max(1, int(height // row_h) - 1)
    cursor.keep_in_view(sheet, width, rows, scale)
    across = edges(sheet, cursor.left, width, scale)
    columns = len(across) - 1

    def edge(column: int) -> float:
        """A column's left edge; past those shown, the grid's side it is on."""
        at = column - cursor.left
        return head_w if at < 0 else across[at] if at <= columns else width

    lines: list[Point] = [(0, row_h), (width, row_h), (head_w, 0), (head_w, height)]
    heads: list[Shape] = []
    for at in range(columns):
        right = across[at + 1]
        lines.extend([(right, 0), (right, height)])
        name = column_name(cursor.left + at) if cursor.left + at < COLUMNS else ""
        heads.append(Label((across[at] + right) / 2, 2 * scale, name, size, "ink", Align.CENTRE))
    for at in range(rows):
        bottom = (at + 2) * row_h
        lines.extend([(0, bottom), (width, bottom)])
        number = cursor.top + at + 1
        if number <= ROWS:
            heads.append(Label(head_w - 3 * scale, (at + 1) * row_h + 2 * scale, str(number),
                               size, "ink", Align.RIGHT))  # fmt: skip
    cells: list[Shape] = []
    for (column, row), cell in sheet.cells.items():
        at_c, at_r = column - cursor.left, row - cursor.top
        if not (0 <= at_c < columns and 0 <= at_r < rows) or not cell.shown:
            continue
        left, right = across[at_c], across[at_c + 1]
        room = max(1, int(sheet.width(column) // 8))  # 10 letters in 80 (check 5 AL6)
        y = (at_r + 1) * row_h + 2 * scale
        text = fitted(cell.shown, room)
        if cell.value is not None or cell.shown in FAILED:
            cells.append(Label(right - 3 * scale, y, text, size, "ink", Align.RIGHT))
        else:
            cells.append(Label(left + 3 * scale, y, text, size, "ink"))
    marks: list[Shape] = []
    start, end = cursor.selection()
    x0 = edge(start[0])
    y0 = (start[1] - cursor.top + 1) * row_h
    x1 = edge(end[0] + 1)
    y1 = (end[1] - cursor.top + 2) * row_h
    x0, y0 = max(x0, head_w), max(y0, row_h)
    x1, y1 = min(x1, width), min(y1, height)
    if x1 > x0 and y1 > y0:
        if start != end:
            marks.append(Fill(((x0, y0), (x1, y0), (x1, y1), (x0, y1)), "cursor", 0.15))
        marks.append(Box(x0 + 1, y0 + 1, x1 - x0 - 2, y1 - y0 - 2, Stroke("cursor", 2)))
    return Scene(
        width,
        height,
        (
            Layer("grid", (Segments(tuple(lines), Stroke("grid", 1)), *heads)),
            Layer("cells", tuple(cells)),
            Layer("cursor", tuple(marks)),
        ),
    )
