"""The Graph & Table application's number table (SDD-16 section 5; the user's guide, 3-3).

Table Input gives the x values: a start, an end and a step. The table has a column of x and one
for each ticked y= graph in the Graph Editor, in the editor's order. A cell is written short, to
fit its column; the selected cell is written in full at the foot of the table, with no name
before it (the graph's function shows at the top of the table instead).

From the emulator (check 2, rows I13, I14 and I20): Table Input starts at 1, 5 and 1; a cell
holds six characters, sign included (`99.912`, `-0.037`, `0.0123`), and a value of a million or
more is `1.0ᴇ+6` (two significant digits); a number typed with an x cell selected replaces that
row's x. The Sequence table's cells (ClassPad check 5 AK7: 1/27 is `0.0370`, 1/243 `4.1ᴇ-3`)
show that a value below 0.01 goes to the ᴇ form and that a rounded value keeps its last zero;
Graph & Table's are taken to be the same [TBC]. Still our guesses [TBC]: at most 999 rows; a
negative ᴇ value keeps its two digits (`-1.2ᴇ+8`, seven characters); the foot's full value has
15 significant digits; a value that is not a real number shows `Undefined`. Nothing
here imports Flet or SymPy.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from cassim.devices.classpad.dialect.numbers import decimal_text
from cassim.graph.scene import Align, Box, Fill, Label, Layer, Point, Scene, Segments, Shape, Stroke

type Function = Callable[[float], float]

TITLE = "Table Input"  # the dialog, as the device names it
MOST_ROWS = 999  # [TBC]
CELL_WIDTH = 6  # characters in a cell, sign included (check 2, row I13)
FULL_DIGITS = 15  # significant digits at the foot (row I14: `997071.569812474`)
UNDEFINED = "Undefined"
_SHOW_AS_ZERO = 1e-12  # x values built from a step: 0.1·3-0.3 is shown 0


@dataclass(frozen=True)
class TableInput:
    """Table Input's start, end and step."""

    start: float = 1.0
    end: float = 5.0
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
    graph: str = ""  # the Graph Editor's line it belongs to; "" for the variable's column


def columns(
    table_input: TableInput,
    graphs: Sequence[tuple[str, Function]],
    typed: Mapping[int, float] | None = None,
    *,
    variable: str = "x",
    lines: Sequence[str] = (),
) -> list[Column]:
    """The column of `variable` (x, θ, t or y), then one for each graph given (name and
    function), in order, with the editor's line it is from in `lines`. `typed` holds the
    values typed over rows (row: x)."""
    xs = table_input.xs()
    for row, x in (typed or {}).items():
        if 0 <= row < len(xs):
            xs[row] = x
    found = [Column(variable, tuple(xs))]
    for at, (name, function) in enumerate(graphs):
        line = lines[at] if at < len(lines) else name
        found.append(Column(name, tuple(_value(function, x) for x in xs), line))
    return found


def cell_text(value: float | None, width: int = CELL_WIDTH) -> str:
    """A value as a cell shows it: as many decimal places as `width` characters hold (the sign
    and point included), or `1.2ᴇ+6` when the whole part has `width` digits or more or the value
    is below 0.01. A rounded value keeps its zeros (`0.0370`), an exact one drops them. The ᴇ form
    has two significant digits if they fit in `width`, else one: `-2ᴇ-8`, `-1ᴇ+9` (check 3, N1:
    `1.6ᴇ-8` but `-2ᴇ-8`; `-78125` fits but `-279936` is `-3ᴇ+5`)."""
    if value is None:
        return UNDEFINED
    if value == 0:
        return "0"
    size = Decimal(repr(abs(value)))
    room = width - (value < 0)
    whole = max(1, size.adjusted() + 1)  # digits before the point
    places = room - whole - 1
    small = size < _SMALLEST_PLAIN
    if whole >= width or small:
        text = _short(size, room)
    else:
        rounded = size.quantize(Decimal(1).scaleb(-max(0, places)), ROUND_HALF_UP)
        if rounded.adjusted() + 1 > whole:  # 99999.7 rounds up to a digit more: ᴇ form
            text = _short(size, room)
        else:
            text = format(rounded, "f")
            exact = Decimal(f"{abs(value):.10g}") == rounded  # 0.1+0.2 is 0.3, as typed
            text = text.rstrip("0").rstrip(".") if "." in text and exact else text
    if text == "0":
        return "0"
    return f"-{text}" if value < 0 else text


def _short(size: Decimal, room: int) -> str:
    """The ᴇ form in `room` characters: two significant digits, or one if two do not fit."""
    text = decimal_text(size, "sci2")
    return text if len(text) <= room else decimal_text(size, "sci1")


_SMALLEST_PLAIN = Decimal("0.01")  # below this a cell is in the ᴇ form (check 5 AK7)


def full_text(value: float | None) -> str:
    """The selected cell's value in full (15 significant digits), for the foot of the table."""
    if value is None:
        return UNDEFINED
    if value == 0:
        return "0"
    text = decimal_text(Decimal(repr(abs(value))), f"float{FULL_DIGITS}")
    return f"-{text}" if value < 0 else text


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
    """The selected cell (row and column, column 0 being x) and the first row shown. The
    first x is selected at first (tutorials check CT20)."""

    row: int = 0
    column: int = 0
    top: int = 0

    def move(self, rows: int, columns: int, *, down: int = 0, across: int = 0) -> None:
        """Move by whole cells, staying in the table."""
        self.row = max(0, min(rows - 1, self.row + down))
        self.column = max(0, min(columns - 1, self.column + across))

    def scroll(self, rows: int, shown: int, count: int) -> None:
        """Scroll the rows by `rows` without moving the selection (the wheel; row I20)."""
        self.top = max(0, min(max(0, count - shown), self.top + rows))

    def keep_in_view(self, shown: int) -> None:
        """Scroll so the selected row is among the `shown` rows."""
        if self.row < self.top:
            self.top = self.row
        elif self.row >= self.top + shown:
            self.top = self.row - shown + 1


def shown_rows(height: float, scale: float = 1.0) -> int:
    """How many rows fit under the heads and above the foot line."""
    return max(1, int(height / (ROW_H * scale)) - 2)


def table_scene(  # noqa: PLR0913 (the table, its cursor and size, and the function)
    table: Sequence[Column],
    cursor: TableCursor,
    width: float,
    height: float,
    scale: float = 1.0,
    *,
    function: tuple[str, str] = ("", "ink"),
) -> Scene:
    """The table: the heads, the rows from `cursor.top`, and the foot line with the selected
    cell in full. `function` (`y1=x^3-3·x` and its colour) shows over the heads while a
    graph's cell is selected (row I14). Layers: `grid` (lines and heads), `cells` (one label a
    column, a row a line, as the Nspire's sheet: spike A) and `cursor` (the selected cell's box
    and the foot)."""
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
        marks.append(Label(_PAD, height - row_h + 2 * scale, full_text(value), size, "ink"))
        if function[0] and cursor.column > 0:
            marks.append(Fill(((0, 0), (width, 0), (width, row_h), (0, row_h)), "screen", 1.0))
            marks.append(Label(_PAD, 2 * scale, function[0], size, function[1]))
    return Scene(
        width,
        height,
        (
            Layer("grid", (Segments(tuple(lines), stroke), *heads)),
            Layer("cells", tuple(cells)),
            Layer("cursor", tuple(marks)),
        ),
    )
