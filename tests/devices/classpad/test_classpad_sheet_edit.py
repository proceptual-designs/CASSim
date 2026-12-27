"""The Spreadsheet's Insert, Delete, Sort, Search, Import and Export (FR-SHEET-001,
FR-SHEET-006), against ClassPad check 6, AX1, AX2 and AX4."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st
from tests.devices.classpad.test_classpad_main import started, type_entry
from tests.devices.classpad.test_classpad_spreadsheet import opened, shown, type_cell
from tests.devices.classpad.test_classpad_statistics import run

from cassim.devices.classpad import document, sheet_edit, sheet_graph
from cassim.devices.classpad import spreadsheet as model
from cassim.devices.classpad.ui.app import ClassPadApp


def held(**cells: str) -> model.Spreadsheet:
    sheet = model.Spreadsheet()
    for name, entry in cells.items():
        key = model.parse_cell(name)
        assert key is not None
        sheet.put(key, entry)
        sheet.cells[key].settle()
    return sheet


def entries(sheet: model.Spreadsheet) -> dict[str, str]:
    return {model.cell_name(key): cell.entry for key, cell in sorted(sheet.cells.items())}


def select(app: ClassPadApp, name: str) -> None:
    found = model.parse_range(name)
    assert found is not None
    app.sheet._select(*found)


def entry(app: ClassPadApp, name: str) -> str:
    key = model.parse_cell(name)
    assert key is not None
    return app.sheet.sheet.cell(key).entry


def fill_in(form: Any, **values: str) -> None:
    for name, value in values.items():
        form.set(name, value)
    form.on_press("OK")


def test_formulas_follow_their_cells_through_a_row() -> None:
    """AX1: =A1+A2, a row put in above row 2, taken out again, then row 2 itself deleted."""
    app = opened()
    for name, text in (("A1", "1"), ("A2", "2"), ("B1", "=A1+A2")):
        type_cell(app, name, text)
    select(app, "A2")
    app.sheet.menu("put_in:rows")
    run(app)
    assert (entry(app, "B1"), shown(app, "B1")) == ("=A1+A3", "3")
    app.sheet.menu("take_out:rows")
    run(app)
    assert (entry(app, "B1"), shown(app, "B1")) == ("=A1+A2", "3")
    app.sheet.menu("take_out:rows")
    run(app)
    assert (entry(app, "B1"), shown(app, "B1")) == ("=A1+??", "#REF")


def test_formulas_follow_their_cells_through_a_column() -> None:
    """AX1: a column put in before A, then the column used deleted."""
    app = opened()
    for name, text in (("A1", "1"), ("A2", "2"), ("B1", "=A1+A2")):
        type_cell(app, name, text)
    select(app, "A1")
    app.sheet.menu("put_in:columns")
    run(app)
    assert (entry(app, "C1"), shown(app, "C1")) == ("=B1+B2", "3")
    select(app, "B1")
    app.sheet.menu("take_out:columns")
    run(app)
    assert (entry(app, "B1"), shown(app, "B1")) == ("=??+??", "#REF")


@pytest.mark.parametrize(
    ("before", "at", "count", "after"),
    [
        ("=sum(A1:A5)", 1, 2, "=sum(A1:A3)"),  # the middle of a range
        ("=sum(A1:A5)", 3, 4, "=sum(A1:A3)"),  # its end and past it
        ("=sum(A2:A3)", 1, 2, "=sum(??)"),
        ("=sum($A$4:B6)", 0, 1, "=sum($A$3:B5)"),
        ('="A5"&A5', 0, 1, '="A5"&A4'),  # text in quotes stays
    ],
)
def test_ranges_keep_the_cells_they_have_left(before: str, at: int, count: int, after: str) -> None:
    sheet = held(C20=before)
    sheet_edit.delete(sheet, at, count)
    assert list(entries(sheet).values()) == [after]


def test_a_range_grows_and_cells_pushed_off_the_sheet_go() -> None:
    sheet = held(A1="1", B1="=sum(A1:A5)", A999="9", BL1="8")
    sheet_edit.insert(sheet, 2, 1)
    assert entries(sheet) == {"A1": "1", "B1": "=sum(A1:A6)", "BL1": "8"}
    sheet_edit.insert(sheet, 0, 1, columns=True)
    assert entries(sheet) == {"B1": "1", "C1": "=sum(B1:B6)"}


@given(st.integers(0, 12), st.integers(1, 4), st.booleans())
def test_taking_out_what_was_put_in_changes_nothing(at: int, count: int, columns: bool) -> None:
    sheet = held(A1="1", C7="=A1+$B$9*sum(A1:D8)", F12="text")
    before = entries(sheet)
    sheet_edit.insert(sheet, at, count, columns=columns)
    sheet_edit.delete(sheet, at, count, columns=columns)
    assert entries(sheet) == before


def test_sort_moves_whole_rows_with_blanks_last() -> None:
    """AX2."""
    cells = {"A1": "3", "B1": "c", "A2": "1", "B2": "a", "B3": "blank", "A4": "2", "B4": "b"}
    sheet = held(**cells, C1="=A1*2", D2="outside")
    sheet_edit.sort(sheet, (0, 0), (2, 3), 0)
    assert entries(sheet) == {
        "A1": "1", "B1": "a", "A2": "2", "B2": "b", "A3": "3", "B3": "c", "C3": "=A3*2",
        "B4": "blank", "D2": "outside",
    }  # fmt: skip
    sheet_edit.sort(sheet, (0, 0), (2, 3), 0, descending=True)
    assert [entries(sheet).get(f"A{row}") for row in range(1, 5)] == ["3", "2", "1", None]


def test_search_goes_to_each_cell_in_turn() -> None:
    sheet = held(A1="Cat", B1="dog", A2="concat", B2="cat")
    search = sheet_edit.Search("cat", (0, 0), (1, 1))
    first = search.find(sheet)
    assert first == (0, 0)
    assert search.find(sheet, first) == (0, 1)
    assert search.find(sheet, (0, 1)) == (1, 1)
    assert search.find(sheet, (1, 1)) == (0, 0)  # round again
    exact = sheet_edit.Search("cat", (0, 0), (1, 1), sheet_edit.BY_ROWS, case=True, entire=True)
    assert exact.find(sheet) == (1, 1)
    assert sheet_edit.Search("bird", (0, 0), (1, 1)).find(sheet) is None


def test_sort_and_search_in_the_app() -> None:
    app = opened()
    app.cassim_action("view:handheld")
    for name, text in (("A1", "3"), ("A2", "1"), ("B1", "x"), ("B2", "y")):
        type_cell(app, name, text)
    select(app, "A1")
    form: Any = app.sheet.open_sort()
    assert (form.value("range"), form.value("key")) == ("A1:B2", "A")
    fill_in(form)
    run(app)
    assert [entry(app, name) for name in ("A1", "A2", "B1", "B2")] == ["1", "3", "y", "x"]
    fill_in(app.sheet.open_search(), text="X")
    assert app.sheet.cursor.key == (1, 1)
    shell: Any = app.shell
    fill_in(app.sheet.open_search(), text="nothing")
    assert shell.notices[-1][0] == "Search"


def test_import_and_export() -> None:
    """AX4: a list goes down, a matrix fills a block, and a list is read column by column."""
    app = opened()
    type_entry(app, "{1,2,1/3}⇒p")
    type_entry(app, "[[1,10][2,30]]⇒q")
    app.cassim_action("view:handheld")
    fill_in(app.sheet.open_import(), variable="q", cell="A1")
    run(app)
    assert [shown(app, name) for name in ("A1", "B1", "A2", "B2")] == ["1", "10", "2", "30"]
    fill_in(app.sheet.open_import(), variable="p", cell="D2")
    run(app)
    assert [shown(app, name) for name in ("D2", "D3", "D4")] == ["1", "2", "0.33333"]
    for kind, wanted in (("LIST", "{1,2,10,30}"), ("MATRIX", "[[1,10][2,30]]"), ("EXPR", "1")):
        fill_in(app.sheet.open_export(), variable="r", type=kind, range="A1:B2")
        run(app)
        stored = {row.name: row.text for row in app.calculator.session.variables()}
        assert stored["r"].replace(", ", ",") == wanted
    fill_in(app.sheet.open_import(), variable="nothing", cell="A1")
    run(app)
    shell: Any = app.shell
    assert "Undefined" in shell.notices[-1][1]
    assert shown(app, "A1") == "1"


def test_an_empty_cell_is_undefined_in_an_export() -> None:
    """ClassPad check 7, BB4 (FR-SHEET-001): the values after it keep their places."""
    sheet = held(A1="1", A3="3", B1="hi")
    assert sheet_edit.exported(sheet, (0, 0), (0, 2), "LIST") == "{1,Undefined,3}"
    assert sheet_edit.exported(sheet, (0, 0), (0, 2), "MATRIX") == "[[1][Undefined][3]]"
    assert sheet_edit.exported(sheet, (0, 0), (1, 0), "LIST") == '{1,"hi"}'
    with pytest.raises(ValueError, match="text"):
        sheet_edit.exported(sheet, (0, 0), (1, 0), "MATRIX")
    with pytest.raises(ValueError, match="Invalid data"):
        sheet_edit.exported(sheet, (3, 0), (3, 2), "LIST")


def test_an_exported_variable_is_kept_in_the_document() -> None:
    """Review of the 2026-12-25 batch: it was only on the engine, and a reload lost it."""
    app = opened()
    app.cassim_action("view:handheld")
    type_cell(app, "A1", "4")
    fill_in(app.sheet.open_export(), variable="r", type="EXPR", range="A1")
    run(app)
    again = started()
    asyncio.run(again._open(document.loads(app._dump("s"))))
    type_entry(again, "r+1")
    assert again.area.pairs[-1].text == "5"


def test_a_calculation_cells_references_follow_an_insert() -> None:
    sheet = held(A1="3", B1="7")
    sheet.put((1, 1), "A1+1", calc=True)
    sheet.put((1, 2), "A1+1", calc=False)  # text, as typed
    sheet_edit.insert(sheet, 0, 1)
    assert sheet.cell((1, 2)).entry == "A2+1"
    assert sheet.cell((1, 3)).entry == "A1+1"


def test_a_number_past_a_floats_range() -> None:
    """`=200!` stopped the sheet (review); it is drawn, sorted and written to a file."""
    huge = "7" + "0" * 400
    assert model.styled(huge, 7) == "7ᴇ+400"
    assert model.styled(huge, 7, "Fix 2") == "7ᴇ+400"
    assert model.styled(huge, 9, "Sci 3") == "7.00ᴇ+400"
    assert model.styled(huge + "/3", 9) == "2.33ᴇ+400"
    sheet = held(A1=huge, A2="5")
    sheet_edit.sort(sheet, (0, 0), (0, 1), 0)
    assert [sheet.cell((0, row)).entry for row in (0, 1)] == ["5", huge]
    sheet.cell((0, 1)).entry = "=x"
    assert sheet_edit.csv_rows(sheet) == [["5"], [huge]]
    assert sheet_graph.series(sheet, (0, 0), (0, 1))[0].cells == (5.0, None)


def test_an_empty_cell_keeps_its_number_format() -> None:
    sheet = model.Spreadsheet.from_dict({"cells": {"B2": {"entry": "", "format": "Fix 2"}}})
    assert sheet.cell((1, 1)).style == "Fix 2"
    assert model.Spreadsheet.from_dict(sheet.to_dict()).cell((1, 1)).style == "Fix 2"
