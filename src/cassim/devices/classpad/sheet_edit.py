"""The Spreadsheet application's Insert and Delete of rows and columns, Sort, Search, Import and
Export of variables, and CSV files (no Flet or SymPy; UG ch. 13; ClassPad check 6, AX1, AX2
and AX4).

A formula follows the cells it uses when rows or columns move: with a row put in above row 2,
`=A1+A2` is `=A1+A3`. A reference to a cell taken out is `??`, and the formula shows `#REF`. A
range keeps the cells it has left, and grows with one put in its middle (a guess: BB1).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction

from cassim.devices.classpad import statistics as stats
from cassim.devices.classpad.spreadsheet import (
    COLUMNS,
    FAILED,
    RANGE,
    REFERENCE,
    ROWS,
    Cell,
    Key,
    Spreadsheet,
    cell_name,
    cells_in,
    column_index,
    column_name,
    moved,
    size_of,
)
from cassim.sheet.fileio import read_csv

GONE = "??"  # a reference to a cell taken out (AX1)
VALUES, FORMULAS = "Values", "Formulas"
BY_ROWS, BY_COLUMNS = "Rows", "Columns"
LIST, MATRIX, EXPR = "LIST", "MATRIX", "EXPR"
_ROW = re.compile(r"\[([^\[\]]*)\]")
_QUOTED = re.compile(r'("[^"]*")')

# where a row or column goes, by its number: None when it is taken out or pushed off the sheet
type Shift = Callable[[int], int | None]


# ---- rows and columns -------------------------------------------------------------------------


def insert(sheet: Spreadsheet, at: int, count: int, *, columns: bool = False) -> None:
    """`count` empty rows (or columns) put in before number `at`."""
    size = COLUMNS if columns else ROWS

    def shift(place: int) -> int | None:
        new = place + count if place >= at else place
        return new if new < size else None

    _shifted(sheet, shift, columns=columns)


def delete(sheet: Spreadsheet, at: int, count: int, *, columns: bool = False) -> None:
    """`count` rows (or columns) from number `at` taken out, the rest closing up."""

    def shift(place: int) -> int | None:
        if at <= place < at + count:
            return None
        return place - count if place >= at + count else place

    _shifted(sheet, shift, columns=columns)


def _shifted(sheet: Spreadsheet, shift: Shift, *, columns: bool) -> None:
    cells: dict[Key, Cell] = {}
    for (column, row), cell in sheet.cells.items():
        new = shift(column if columns else row)
        if new is None:
            continue
        if cell.worked_out:  # a calculation cell's `A1+1` too
            cell.entry = _followed(cell.entry, shift, columns=columns)
        cells[(new, row) if columns else (column, new)] = cell
    sheet.cells = cells
    if columns:  # a column keeps its width
        moved_widths = ((shift(column), width) for column, width in sheet.widths.items())
        sheet.widths = {new: width for new, width in moved_widths if new is not None}


def _followed(entry: str, shift: Shift, *, columns: bool) -> str:
    """A formula whose references follow the cells they name."""
    size = COLUMNS if columns else ROWS

    def place(name: str, row: str) -> int | None:
        return column_index(name) if columns else int(row) - 1

    def written(parts: tuple[str, ...], new: int) -> str:
        fixed_column, name, fixed_row, row = parts
        if columns:
            return f"{fixed_column}{column_name(new)}{fixed_row}{row}"
        return f"{fixed_column}{name}{fixed_row}{new + 1}"

    def one(match: re.Match[str]) -> str:
        parts = match.groups()
        old = place(parts[1], parts[3])
        if old is None:
            return match[0]
        new = shift(old)
        return GONE if new is None else written(parts, new)

    def span(match: re.Match[str]) -> str:
        first, last = match.groups()[:4], match.groups()[4:]
        ends = place(first[1], first[3]), place(last[1], last[3])
        if ends[0] is None or ends[1] is None:
            return match[0]
        low, high = min(ends[0], ends[1]), max(ends[0], ends[1])
        left = [
            new for old in range(low, min(high, size - 1) + 1) if (new := shift(old)) is not None
        ]
        if not left:
            return GONE
        new_ends = (left[0], left[-1]) if ends[0] <= ends[1] else (left[-1], left[0])
        return f"{written(first, new_ends[0])}:{written(last, new_ends[1])}"

    def part(text: str) -> str:
        found: list[str] = []
        at = 0
        for match in RANGE.finditer(text):  # a range first: its ends are references too
            found += [REFERENCE.sub(one, text[at : match.start()]), span(match)]
            at = match.end()
        return "".join([*found, REFERENCE.sub(one, text[at:])])

    pieces = _QUOTED.split(entry)  # text in quotes stays as it is
    return "".join(piece if n % 2 else part(piece) for n, piece in enumerate(pieces))


# ---- Sort and Search --------------------------------------------------------------------------


def sort(sheet: Spreadsheet, start: Key, end: Key, key: int, *, descending: bool = False) -> None:
    """The range's rows in order of column `key`, each row moving whole and blanks last (AX2).
    Numbers come before text, as in Excel; a formula's relative references move with it."""

    def order(row: int) -> tuple[int, Fraction | float, str]:
        cell = sheet.cell((key, row))
        value = stats.number(cell.value) if cell.value else None
        return (0, value, "") if value is not None else (1, 0.0, cell.shown.lower())

    rows = range(start[1], end[1] + 1)
    filled = [row for row in rows if sheet.cell((key, row)).entry.strip()]
    blank = [row for row in rows if row not in filled]
    wanted = [*sorted(filled, key=order, reverse=descending), *blank]
    kept = {at: sheet.cells.pop(at) for at in cells_in(start, end) if at in sheet.cells}
    for new, old in zip(rows, wanted, strict=True):
        for column in range(start[0], end[0] + 1):
            cell = kept.get((column, old))
            if cell is not None:
                cell.entry = moved(cell.entry, 0, new - old)
                sheet.cells[column, new] = cell


@dataclass(frozen=True)
class Search:
    """Search's dialog as it was filled in, which Search Again uses."""

    text: str
    start: Key
    end: Key
    by: str = BY_COLUMNS
    look_in: str = VALUES
    case: bool = False
    entire: bool = False

    def matches(self, cell: Cell) -> bool:
        held, wanted = cell.shown if self.look_in == VALUES else cell.entry, self.text
        if not self.case:
            held, wanted = held.lower(), wanted.lower()
        return held == wanted if self.entire else wanted in held

    def find(self, sheet: Spreadsheet, after: Key | None = None) -> Key | None:
        """The first cell with the text, or the next past `after`, going round to the start."""
        places = cells_in(self.start, self.end)
        if self.by == BY_ROWS:
            places.sort(key=lambda place: (place[1], place[0]))
        if after in places:
            at = places.index(after) + 1
            places = [*places[at:], *places[:at]]
        return next((p for p in places if p in sheet.cells and self.matches(sheet.cells[p])), None)


# ---- Import and Export ------------------------------------------------------------------------


def imported(text: str) -> list[list[str]] | None:
    """A variable's value as rows of cells: a list goes down, a matrix fills a block, and
    anything else is one cell (AX4). None for a list or matrix that cannot be read."""
    text = text.strip()
    if text.startswith("{"):
        items = stats.items_of(text)
        return None if items is None else [[item] for item in items]
    if text.startswith("[["):
        rows = [stats.items_of("{" + row + "}") for row in _ROW.findall(text[1:-1])]
        found = [row for row in rows if row is not None]
        return found if len(found) == len(rows) else None
    return [[text]]


_FILE_NUMBER = re.compile(r"([+-]?(?:\d+\.?\d*|\.\d+))[eE]([+-]?\d+)")


def place_csv(sheet: Spreadsheet, start: Key, data: bytes) -> None:
    """A CSV file's cells put in from `start`, its formulas (`=A1+1`) as formulas and
    everything else as typed (FR-SHEET-003). An empty cell of the file empties the sheet's.
    Raises ValueError, with the sheet as it was, for a file that does not fit."""
    rows = read_csv(data, max_rows=ROWS, max_columns=COLUMNS)
    if start[1] + len(rows) > ROWS or start[0] + max(map(len, rows), default=0) > COLUMNS:
        raise ValueError(f"The file does not fit below and to the right of {cell_name(start)}")
    for down, row in enumerate(rows):
        for across, item in enumerate(row):
            text = f"={item.text}" if item.formula else item.text.strip()
            text = _FILE_NUMBER.sub(r"\1ᴇ\2", text) if _FILE_NUMBER.fullmatch(text) else text
            sheet.put((start[0] + across, start[1] + down), text, calc=False)


def csv_rows(sheet: Spreadsheet) -> list[list[str]]:
    """The sheet from A1 to its last cell, for a CSV file: values, not formulas, as other
    programs read them (`1e5`, and `1/3` as 0.333333333333333), and text as it shows."""
    if not sheet.cells:
        return []
    last = sheet.last()
    return [
        [_for_file(sheet.cell((column, row))) for column in range(last[0] + 1)]
        for row in range(last[1] + 1)
    ]


def _for_file(cell: Cell) -> str:
    if cell.value is None:
        return cell.text
    if not cell.worked_out:  # a number as it was typed, with every digit
        return cell.entry.strip().replace("−", "-").replace("ᴇ", "e")
    value = stats.number(cell.value)
    size = size_of(value)
    if value is None or size is None:
        return cell.text
    return str(int(value)) if value == int(value) else f"{size:.15g}"


EMPTY = "Undefined"  # what an empty cell is in a list or a matrix


def exported(sheet: Spreadsheet, start: Key, end: Key, kind: str) -> str:
    """The range as a list, column by column, a matrix, or its first cell alone (AX4). An
    empty cell is `Undefined`, so that the values after it keep their places (check 7, BB4).
    Raises ValueError for a cell showing an error, or text in a matrix."""

    def value(key: Key) -> str | None:
        cell = sheet.cell(key)
        if cell.shown in FAILED:
            raise ValueError("Invalid data")
        if not cell.entry.strip():
            return None
        if cell.value is None and kind == MATRIX:
            raise ValueError("A matrix cannot hold text")
        return cell.value if cell.value is not None else f'"{cell.shown}"'

    if kind == EXPR:
        found = value(start)
        if found is None:
            raise ValueError("Invalid data")
        return found
    if kind == MATRIX:
        rows = (
            ",".join(value((column, row)) or EMPTY for column in range(start[0], end[0] + 1))
            for row in range(start[1], end[1] + 1)
        )
        return "[" + "".join(f"[{row}]" for row in rows) + "]"
    items = [value(key) for key in cells_in(start, end)]
    if not any(items):
        raise ValueError("Invalid data")
    return "{" + ",".join(item or EMPTY for item in items) + "}"
