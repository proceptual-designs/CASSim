"""The Graph & Table number table (SDD-16 section 5): Table Input, the columns, the cells."""

from __future__ import annotations

import math

import pytest

from cassim.devices.classpad.number_table import (
    MOST_ROWS,
    UNDEFINED,
    TableCursor,
    TableInput,
    cell_text,
    columns,
    full_text,
    shown_rows,
    table_scene,
)
from cassim.graph.scene import Box, Label


def test_table_input_gives_the_x_values_from_start_to_end() -> None:
    assert TableInput().xs() == [1, 2, 3, 4, 5]  # Start 1, End 5, Step 1 (check 2, row I13)
    assert TableInput(0, 1, 0.1).xs() == pytest.approx([n / 10 for n in range(11)])
    assert TableInput(-0.3, 0.3, 0.1).xs()[3] == 0  # not 5.55e-17
    assert TableInput(0, 1, 0.3).xs() == pytest.approx([0, 0.3, 0.6, 0.9])  # 1 is not reached
    assert TableInput(2, 2, 1).xs() == [2]


@pytest.mark.parametrize(
    ("start", "end", "step", "problem"),
    [
        (0, 1, 0, "step"),
        (0, 1, -1, "step"),
        (2, 1, 1, "start"),
        (0, math.inf, 1, "numbers"),
        (0, MOST_ROWS, 1, "rows"),
    ],
)
def test_a_bad_table_input_is_refused(start: float, end: float, step: float, problem: str) -> None:
    with pytest.raises(ValueError, match=problem):
        TableInput(start, end, step)


def test_the_columns_are_x_then_each_graph() -> None:
    table = columns(TableInput(-1, 1, 1), [("y1", lambda x: x**2), ("y3", math.sqrt)])
    assert [c.name for c in table] == ["x", "y1", "y3"]
    assert table[1].values == (1, 0, 1)
    assert table[2].values == (None, 0, 1)  # √-1 is not a real number
    assert columns(TableInput(-3, 3, 1), [("y1", lambda x: 1 / x)])[1].values[3] is None  # 1/0
    typed = columns(TableInput(), [("y1", lambda x: x**3 - 3 * x)], [1, 2.5, 3, 4, 5])  # row I14
    assert typed[0].values == (1, 2.5, 3, 4, 5)
    assert typed[1].values[1] == pytest.approx(8.125)


def test_cells_are_short_and_the_foot_is_full() -> None:
    """Emulator check 2, rows I13 and I14: six characters a cell, sign and point included, a
    million or more as `1.0ᴇ+6`; the foot holds the value in full."""
    x3 = [x**3 - 3 * x for x in (0.0123, 99.9123, 199.8123)]
    assert [cell_text(x) for x in (0.0123, 99.9123, 199.8123, 299.7123)] == [
        "0.0123", "99.912", "199.81", "299.71",
    ]  # fmt: skip
    assert [cell_text(y) for y in x3] == ["-0.037", "1.0ᴇ+6", "8.0ᴇ+6"]
    assert cell_text(math.pi) == "3.1416"
    assert cell_text(-2 / 3) == "-0.667"
    assert cell_text(123456789) == "1.2ᴇ+8"
    assert cell_text(999999) == "1.0ᴇ+6"
    assert cell_text(12345.6) == "12346"
    assert cell_text(0.000125) == "1.3ᴇ-4"  # [TBC] below 0.001
    # check 3, N1: a negative ᴇ form has one significant digit (`-1.6ᴇ-8` is seven characters)
    assert [cell_text(y) for y in (-1.5625e-8, -1.953125e-9, 1.953125e-9, 1.5625e-8)] == [
        "-2ᴇ-8", "-2ᴇ-9", "2.0ᴇ-9", "1.6ᴇ-8",
    ]  # fmt: skip
    assert [cell_text(-(x**7)) for x in (5, 6, 15, 19, 20)] == [
        "-78125", "-3ᴇ+5", "-2ᴇ+8", "-9ᴇ+8", "-1ᴇ+9",
    ]  # fmt: skip
    assert (full_text(-1.5625e-8), full_text(-(20**7))) == ("-1.5625ᴇ-8", "-1280000000")
    assert (cell_text(110), cell_text(-2), cell_text(8.125)) == ("110", "-2", "8.125")
    assert cell_text(None) == UNDEFINED
    assert cell_text(0.0) == "0"
    assert full_text(x3[1]) == "997071.569812474"
    assert full_text(99.9123) == "99.9123"
    assert full_text(math.pi) == "3.14159265358979"


def test_the_table_scene_has_a_label_a_column_and_the_cursor_on_its_own_layer() -> None:
    table = columns(TableInput(-3, 3, 1), [("y1", lambda x: x**2)])
    cursor = TableCursor(row=2, column=1)
    scene = table_scene(table, cursor, 200, 200, function=("y1=x^2", "curve1"))
    cells = scene.layer("cells")
    assert cells is not None
    texts = [shape.text for shape in cells.shapes if isinstance(shape, Label)]
    assert texts == ["-3\n-2\n-1\n0\n1\n2\n3", "9\n4\n1\n0\n1\n4\n9"]
    marks = scene.layer("cursor")
    assert marks is not None
    assert any(isinstance(shape, Box) for shape in marks.shapes)
    foot = [shape.text for shape in marks.shapes if isinstance(shape, Label)]
    assert foot == ["1", "y1=x^2"]  # the value alone, and the function over the heads


def test_the_cursor_moves_inside_the_table_and_scrolls() -> None:
    cursor = TableCursor()
    cursor.move(7, 2, down=-1, across=5)
    assert (cursor.row, cursor.column) == (0, 1)
    cursor.move(7, 2, down=6)
    shown = shown_rows(100)  # 5 rows fit in 100 px
    assert shown == 3
    cursor.keep_in_view(shown)
    assert (cursor.row, cursor.top) == (6, 4)
    scene = table_scene(columns(TableInput(-3, 3, 1), []), cursor, 100, 100)
    cells = scene.layer("cells")
    assert cells is not None
    first = cells.shapes[0]
    assert isinstance(first, Label)
    assert first.text == "1\n2\n3"
    cursor.scroll(-3, shown, 7)  # the wheel: the rows move, the selection stays
    assert (cursor.row, cursor.top) == (6, 1)
    cursor.scroll(-5, shown, 7)
    assert cursor.top == 0


def test_a_range_too_wide_to_count_is_refused() -> None:
    with pytest.raises(ValueError, match="rows"):
        TableInput(-1e308, 1e308, 1)


def test_a_cell_rounding_up_to_seven_digits_takes_the_exponent_form() -> None:
    assert cell_text(999999.7) == cell_text(1000000.2)
