"""The Graph & Table application's number table (SDD-16 section 5; the user's guide, 3-3).

Table Input gives the x values: a start, an end and a step. The table has a column of x and one
for each ticked y= graph in the Graph Editor, in the editor's order. A cell is written short, to
fit its column; the selected cell is written in full at the foot of the table.

Our guesses, to check on the emulator (check 2, rows I13 and I14) [TBC]: Table Input starts at
-3, 3 and 1; at most 999 rows; a cell shows six significant digits; a value that is not a real
number shows `Undefined`. Nothing here imports Flet or SymPy.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from cassim.devices.classpad.dialect.numbers import decimal_text
from cassim.graph.scene import Align, Box, Label, Layer, Point, Scene, Segments, Shape, Stroke

type Function = Callable[[float], float]

TITLE = "Table Input"  # the dialog, as the device names it
MOST_ROWS = 999  # [TBC]
CELL_DIGITS = 6  # [TBC] significant digits in a cell
UNDEFINED = "Undefined"
_SHOW_AS_ZERO = 1e-12  # x values built from a step: 0.1·3-0.3 is shown 0


@dataclass(frozen=True)
class TableInput:
    """Table Input's start, end and step."""

    start: float = -3.0
    end: float = 3.0
    step: float = 1.0

    def __post_init__(self) -> None:
        values = (self.start, self.end, self.step)
        if not all(math.isfinite(value) for value in values):
            msg = "start, end and step must be numbers"
            raise ValueError(msg)
        if self.step <= 0:
            msg = "the step must be more than 0"
            raise ValueError(msg)
        if self.start > self.end:
            msg = "the start must not be more than the end"
            raise ValueError(msg)
        if not math.isfinite((self.end - self.start) / self.step) or self.rows() > MOST_ROWS:
            msg = f"that makes more than {MOST_ROWS} rows: use a bigger step"
            raise ValueError(msg)

    def rows(self) -> int:
        """How many x values: the start, then a step at a time up to the end (the end is in
        when a whole number of steps reaches it, allowing for rounding)."""
        return math.floor((self.end - self.start) / self.step + 1e-9) + 1

    def xs(self) -> list[float]:
        """The x values, each the start plus a whole number of steps (no drift from adding)."""
        values = []
        for row in range(self.rows()):
            x = self.start + row * self.step
            values.append(0.0 if abs(x) < _SHOW_AS_ZERO * max(1.0, abs(self.step)) else x)
        return values


@dataclass(frozen=True)
class Column:
    """A column of the table: its head (`x`, `y1`…) and its values; None is not a real number."""

    name: str
    values: tuple[float | None, ...]


def columns(table_input: TableInput, graphs: Sequence[tuple[str, Function]]) -> list[Column]:
    """The x column, then one for each graph given (name and function), in order."""
    xs = table_input.xs()
    found = [Column("x", tuple(xs))]
    found.extend(Column(name, tuple(_value(function, x) for x in xs)) for name, function in graphs)
    return found


def cell_text(value: float | None, digits: int = CELL_DIGITS) -> str:
    """A value as a cell shows it: `digits` significant digits in Normal 1's form."""
    if value is None:
        return UNDEFINED
    if value == 0:
        return "0"
    size = Decimal(repr(abs(value)))
    shown = size.quantize(Decimal(1).scaleb(size.adjusted() - digits + 1), ROUND_HALF_UP)
    if shown >= Decimal(10) ** digits:  # more whole digits than the cell holds: 1.23457ᴇ+8
        mantissa, exponent = decimal_text(size, f"sci{digits}").split("ᴇ")
        text = f"{mantissa.rstrip('0').rstrip('.')}ᴇ{exponent}"
    else:
        text = decimal_text(size, f"float{digits}")
    return f"-{text}" if value < 0 else text


def full_text(value: float | None) -> str:
    """The selected cell's value, in full (ten digits), for the foot of the table."""
    return cell_text(value, 10)


def _value(function: Function, x: float) -> float | None:
    try:
        y = float(function(x))
    except ArithmeticError, ValueError, TypeError:
        return None
    return y if math.isfinite(y) else None


# ---- drawing the table ------------------------------------------------------------------------

ROW_H = 18.0  # px a row, at a scale of 1
_PAD = 4.0  # px between a cell's text and its column's edge


@dataclass
class TableCursor:
    """The selected cell (row and column, column 0 being x) and the first row shown."""

    row: int = 0
    column: int = 1
    top: int = 0

    def move(self, rows: int, columns: int, *, down: int = 0, across: int = 0) -> None:
        """Move by whole cells, staying in the table."""
        self.row = max(0, min(rows - 1, self.row + down))
        self.column = max(0, min(columns - 1, self.column + across))

    def keep_in_view(self, shown: int) -> None:
        """Scroll so the selected row is among the `shown` rows."""
        if self.row < self.top:
            self.top = self.row
        elif self.row >= self.top + shown:
            self.top = self.row - shown + 1


def shown_rows(height: float, scale: float = 1.0) -> int:
    """How many rows fit under the heads and above the foot line."""
    return max(1, int(height / (ROW_H * scale)) - 2)


def table_scene(
    table: Sequence[Column], cursor: TableCursor, width: float, height: float, scale: float = 1.0
) -> Scene:
    """The table: the heads, the rows from `cursor.top`, and the foot line with the selected
    cell in full. Layers: `grid` (lines and heads), `cells` (one label a column, a row a line,
    as the Nspire's sheet: spike A) and `cursor` (the selected cell's box and the foot)."""
    row_h = ROW_H * scale
    size = 12 * scale
    shown = shown_rows(height, scale)
    count = len(table[0].values) if table else 0
    column_w = width / max(1, len(table))
    stroke = Stroke("grid", 1)
    lines: list[Point] = [(0, row_h), (width, row_h), (0, height - row_h), (width, height - row_h)]
    heads: list[Shape] = []
    cells: list[Shape] = []
    for index, column in enumerate(table):
        left, right = index * column_w, (index + 1) * column_w
        if index:
            lines.extend([(left, 0), (left, height - row_h)])
        heads.append(Label(right - _PAD, 2 * scale, column.name, size, "ink", Align.RIGHT))
        texts = [cell_text(value) for value in column.values[cursor.top : cursor.top + shown]]
        if texts:
            cells.append(
                Label(right - _PAD, row_h + 2 * scale, "\n".join(texts), size, "ink", Align.RIGHT,
                      line_height=row_h)
            )  # fmt: skip
    marks: list[Shape] = []
    if count and table:
        cursor.move(count, len(table))  # the graphs may have changed: stay inside the table
        row = cursor.row - cursor.top
        if 0 <= row < shown:
            x = cursor.column * column_w
            box = Box(x + 1, row_h * (row + 1) + 1, column_w - 2, row_h - 2, Stroke("cursor", 2))
            marks.append(box)
        chosen = table[cursor.column]
        value = chosen.values[cursor.row]
        foot = f"{chosen.name}={full_text(value)}"
        marks.append(Label(_PAD, height - row_h + 2 * scale, foot, size, "ink"))
    return Scene(
        width,
        height,
        (
            Layer("grid", (Segments(tuple(lines), stroke), *heads)),
            Layer("cells", tuple(cells)),
            Layer("cursor", tuple(marks)),
        ),
    )
