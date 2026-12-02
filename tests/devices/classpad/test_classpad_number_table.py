"""The Graph & Table number table (SDD-16 section 5): Table Input, the columns, the cells."""

from __future__ import annotations

import math

import pytest

from cassim.devices.classpad.number_table import (
    MOST_ROWS,
    UNDEFINED,
    TableInput,
    cell_text,
    columns,
    full_text,
)


def test_table_input_gives_the_x_values_from_start_to_end() -> None:
    assert TableInput().xs() == [-3, -2, -1, 0, 1, 2, 3]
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
    assert columns(TableInput(), [("y1", lambda x: 1 / x)])[1].values[3] is None  # 1/0


def test_cells_are_short_and_the_foot_is_full() -> None:
    assert cell_text(math.pi) == "3.14159"
    assert cell_text(-2 / 3) == "-0.666667"
    assert cell_text(123456789) == "1.23457ᴇ+8"  # not 123457000
    assert cell_text(1e6) == "1ᴇ+6"
    assert cell_text(999999) == "999999"
    assert cell_text(0.000125) == "1.25ᴇ-4"
    assert cell_text(None) == UNDEFINED
    assert cell_text(0.0) == "0"
    assert full_text(math.pi) == "3.141592654"
