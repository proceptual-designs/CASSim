"""The Spreadsheet's column widths, number formats and fractions (FR-SHEET-001), against
ClassPad check 5 AL6 and check 6 AP9 and AX3."""

from __future__ import annotations

from typing import Any

import pytest
from tests.devices.classpad.test_classpad_sheet_edit import fill_in, select
from tests.devices.classpad.test_classpad_spreadsheet import opened, shown, type_cell
from tests.devices.classpad.test_classpad_statistics import run

from cassim.devices.classpad import sheet_edit, statgraph
from cassim.devices.classpad import sheet_graph as charts
from cassim.devices.classpad import spreadsheet as model
from cassim.graph.scene import Box, Label


@pytest.mark.parametrize(
    ("width", "wanted"),
    [
        (80, ("0.33333", "1.41421", "1ᴇ+12", "123457")),
        (50, ("0.33", "1.41", None, "1ᴇ+5")),  # the device cuts 1ᴇ+12 here
        (140, ("0.3333333333", "1.414213562", "1ᴇ+12", "123456.789")),
    ],
)
def test_the_digits_follow_the_width(width: float, wanted: tuple[str | None, ...]) -> None:
    """AP9."""
    room = model.number_room(width)
    values = (1 / 3, 2**0.5, 1e12, 123456.789)
    for value, text in zip(values, wanted, strict=True):
        assert text is None or model.decimal(value, room) == text


@pytest.mark.parametrize(
    ("style", "text", "wanted"),
    [
        ("Fix 2", "1/3", "0.33"),  # AX3
        ("Fix 0", "5/2", "2"),
        ("Fix 9", "1/3", "0.33333"),  # too long for the column
        ("Sci 3", "1/3", "3.33ᴇ-1"),
        ("Normal 1", "1/200", "5ᴇ-3"),
        ("Normal 2", "1/200", "0.005"),
        ("", "12", "12"),
        ("Fix 2", "x+1", "x+1"),
    ],
)
def test_the_number_formats(style: str, text: str, wanted: str) -> None:
    assert model.styled(text, 7, style) == wanted


def test_width_format_and_fractions_in_the_app() -> None:
    app = opened()
    app.cassim_action("view:handheld")
    type_cell(app, "A1", "=1/3")
    type_cell(app, "B1", "7")
    select(app, "A1")
    fill_in(app.sheet.open_column_width(), width="140")
    assert shown(app, "A1") == "0.3333333333"
    form: Any = app.sheet.open_column_width()
    assert form.value("width") == "140"
    fill_in(form, width="5")
    assert "from 20 to 400" in str(form.problems)
    form.set("width", "80")
    form.on_press("OK")
    fill_in(app.sheet.open_number_format(), format="Fix 2")
    assert shown(app, "A1") == "0.33"
    app.sheet.toggle_fraction()
    assert shown(app, "A1") == "1/3"
    app.sheet.toggle_fraction()
    fill_in(app.sheet.open_number_format(), format="System")
    app.sheet.menu("autofit")
    assert shown(app, "A1") == "0.3333333333"
    assert shown(app, "B1") == "7"  # the other columns stay
    assert app.sheet.sheet.widths == {0: 128}


def test_the_grid_the_taps_and_the_view_follow_the_widths() -> None:
    sheet, cursor = model.Spreadsheet(), model.SheetCursor()
    sheet.widths = {0: 160.0, 1: 40.0}
    sheet.put((1, 0), "5")
    sheet.cells[1, 0].settle()
    assert model.edges(sheet, 0, 400) == [30, 190, 230, 310, 390]
    assert model.cell_at(sheet, cursor, 100, 25) == (0, 0)
    assert model.cell_at(sheet, cursor, 200, 25) == (1, 0)
    assert model.cell_at(sheet, cursor, 240, 25) == (2, 0)
    layer = model.sheet_scene(sheet, cursor, 400, 200).layer("cells")
    assert layer is not None
    assert [shape.x for shape in layer.shapes if isinstance(shape, Label)] == [227]
    cursor.go((4, 0))
    model.sheet_scene(sheet, cursor, 400, 200)
    assert cursor.left == 1  # A goes, and B to E fit
    sheet.widths[4] = 400.0  # wider than the screen: it is the only column shown
    model.sheet_scene(sheet, cursor, 400, 200)
    assert cursor.left == 4
    cursor.go((63, 0))
    model.sheet_scene(sheet, cursor, 400, 200)
    assert model.cell_at(sheet, cursor, 399, 25) in {None, (63, 0)}


def test_widths_and_formats_are_kept_and_follow_their_cells() -> None:
    sheet = model.Spreadsheet()
    sheet.put((1, 0), "=1/3")
    sheet.cells[1, 0].style, sheet.cells[1, 0].fraction = "Fix 3", True
    sheet.widths[1] = 120.0
    other = model.Spreadsheet.from_dict(sheet.to_dict())
    assert (other.cells[1, 0].style, other.cells[1, 0].fraction) == ("Fix 3", True)
    assert other.widths == {1: 120.0}
    sheet_edit.insert(other, 0, 1, columns=True)
    assert other.widths == {2: 120.0}
    assert other.cells[2, 0].style == "Fix 3"
    bad = {
        "cells": {"A1": {"entry": "1", "format": "Loud"}},
        "widths": {"A": -5, "zz": 9, "B": "x"},
    }
    kept = model.Spreadsheet.from_dict(bad)
    assert (kept.cells[0, 0].style, kept.widths) == ("", {})


def test_a_copy_keeps_its_format() -> None:
    app = opened()
    type_cell(app, "A1", "=1/3")
    app.sheet.sheet.cells[0, 0].style = "Fix 1"
    select(app, "A1")
    app.sheet.menu("copy")
    select(app, "B1")
    app.sheet.menu("paste")
    run(app)
    assert shown(app, "B1") == "0.3"


# ---- the stacked graphs -----------------------------------------------------------------------

_DATA = [charts.Series("A", (1.0, 2.0)), charts.Series("B", (3.0, -2.0), (3.0, -2.0))]


def test_stacked_piles_up_and_100_percent_fills_the_scale() -> None:
    """AX5: the first series is lowest, and 100% Stacked's axis goes to 100."""
    assert charts.stacked(_DATA, percent=False) == [[(0, 1), (0, 2)], [(1, 4), (0, -2)]]
    assert charts.stacked(_DATA, percent=True) == [[(0, 25), (0, 50)], [(25, 100), (0, -50)]]
    gap = charts.Series("C", (5.0,), (None, 5.0))  # its empty first cell adds nothing
    assert charts.stacked([_DATA[0], gap], percent=False)[1] == [(1, 1), (2, 7)]


@pytest.mark.parametrize("kind", [charts.COLUMN, charts.BAR])
def test_a_stacked_chart_draws_its_piles(kind: str) -> None:
    data = [charts.Series("A", (1.0, 2.0)), charts.Series("B", (3.0, 2.0))]
    drawn = charts.plot(kind, data, charts.PERCENT)
    assert isinstance(drawn, charts.Chart)
    layer = drawn.scene(300, 200).layer("curves")
    assert layer is not None
    boxes = [shape for shape in layer.shapes if isinstance(shape, Box)]
    assert len(boxes) == 4
    along = {round(box.x if kind == charts.COLUMN else box.y, 6) for box in boxes}
    assert len(along) == 2  # one pile at each place


def test_a_stacked_line_is_the_total_so_far() -> None:
    data = [charts.Series("A", (1.0, 2.0)), charts.Series("B", (3.0, 2.0))]
    drawn = charts.plot(charts.LINE, data, charts.STACKED)
    assert isinstance(drawn, statgraph.Plot)
    assert [item.ys for item in drawn.drawn] == [(1, 2), (4, 4)]


def test_the_stacked_items_draw_in_the_app() -> None:
    app = opened()
    for name, text in (("A1", "1"), ("A2", "2"), ("B1", "3"), ("B2", "4")):
        type_cell(app, name, text)
    select(app, "A1:B2")
    app.sheet.menu("graph:Column:Stacked")
    assert isinstance(app.sheet.plot, charts.Chart)
    assert app.sheet.plot.form == charts.STACKED
    app.sheet.menu("series:row")  # drawn again in the same form
    assert isinstance(app.sheet.plot, charts.Chart)
    assert app.sheet.plot.form == charts.STACKED


def test_a_stacked_line_is_a_running_total() -> None:
    """A negative number takes from the line below it, and 100% is out of the plain total
    (check 7, BB8: 1, 2, 3 and 2, -1, 2 give 33.3, 200, 60 and 100 throughout)."""
    data = [charts.Series("A", (5.0, 5.0)), charts.Series("B", (-3.0, 2.0))]
    assert charts.running(data, percent=False) == [(5, 5), (2, 7)]
    assert charts.running(data, percent=True) == [
        pytest.approx((250, 500 / 7)), pytest.approx((100, 100)),
    ]  # fmt: skip
    device = [charts.Series("A", (1.0, 2.0, 3.0)), charts.Series("B", (2.0, -1.0, 2.0))]
    assert charts.running(device, percent=False)[1] == (3, 1, 5)
    assert charts.running(device, percent=True)[0] == pytest.approx((100 / 3, 200, 60))
    drawn = charts.plot(charts.LINE, data, charts.STACKED)
    assert isinstance(drawn, statgraph.Plot)
    assert [tuple(item.ys) for item in drawn.drawn] == [(5, 5), (2, 7)]
