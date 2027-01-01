"""Cauchy's Spreadsheet application (UG ch. 13, 13-1 and 13-4; Examples 1303-1305).

The cells' formulas go through the real engine (FR-DEV-009, FR-SHEET-001, FR-SHEET-002); a
tap and a drag select (FR-SHEET-006) and a tap types a reference (FR-SHEET-008); references,
ranges, copying and the cell functions follow the guide (pp. 222-227, 241-242).
"""

from __future__ import annotations

import asyncio
import json
from fractions import Fraction
from types import SimpleNamespace
from typing import Any

import flet as ft
import flet.canvas as cv
import pytest
from tests.devices.classpad.test_classpad_main import started
from tests.devices.classpad.test_classpad_statistics import run

from cassim.devices.classpad import document
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad import sheet_graph as charts
from cassim.devices.classpad import spreadsheet as model
from cassim.devices.classpad import statistics as stats
from cassim.devices.classpad.statgraph import Plot
from cassim.devices.classpad.ui.app import APP_LABELS, SHEET_APP, ClassPadApp
from cassim.graph.scene import Align, Label

# ---- names and references ---------------------------------------------------------------------


def test_column_names_run_to_bl() -> None:
    assert [model.column_name(c) for c in (0, 25, 26, 63)] == ["A", "Z", "AA", "BL"]
    assert [model.column_index(n) for n in ("A", "Z", "AA", "BL", "BM", "a")] == [
        0, 25, 26, 63, None, None,
    ]  # fmt: skip
    assert model.parse_cell("$B$3") == (1, 2)
    assert model.parse_cell("A1000") is None
    assert model.parse_range("B3:A1") == ((0, 0), (1, 2))


def test_a_range_is_read_down_each_column() -> None:
    """UG p. 242: A1:B3 holding 1 3 5 and 2 4 6 is {1,3,5,2,4,6}."""
    sheet = model.Spreadsheet()
    for row, (a, b) in enumerate(((1, 2), (3, 4), (5, 6))):
        sheet.put((0, row), str(a))
        sheet.put((1, row), str(b))
    sheet.put((2, 4), "=mean(A1:B3)")
    for cell in sheet.cells.values():
        if not cell.worked_out:
            cell.settle()
    assert sheet.engine_text((2, 4)) == "mean({1,3,5,2,4,6})"
    assert model.uses_of("=A1+$B$2*sum(C1:C3)") == {(0, 0), (1, 1), (2, 0), (2, 1), (2, 2)}


def test_relative_references_move_and_absolute_ones_stay() -> None:
    """UG p. 223: a reference to A1 in C1 copied to D12."""
    assert model.moved("=A1", 1, 11) == "=B12"
    assert model.moved("=$A$1", 1, 11) == "=$A$1"
    assert model.moved("=$A1", 1, 11) == "=$A12"
    assert model.moved("=A$1", 1, 11) == "=B$1"
    assert model.moved("=A1+mean(A1:A3)", 0, 2) == "=A3+mean(A3:A5)"
    assert model.moved("=A1", -1, 0) == "=?1"  # check 5 AL5
    assert model.moved("=A1", 0, -1) == "=A?"  # [TBC]
    assert model.moved("A1", 1, 1) == "A1"  # text is pasted as it is


def test_the_cell_functions_and_loops() -> None:
    sheet = model.Spreadsheet()
    sheet.put((0, 0), "5")
    sheet.put((0, 2), "x")
    sheet.put((1, 0), "=row(C7)+col(C7)+count(A1:A3)")
    sheet.put((1, 1), '=cellif(A1>=5,"Big","Small","Small")')
    sheet.put((2, 0), "=C2")
    sheet.put((2, 1), "=C1")
    for cell in sheet.cells.values():
        if not cell.worked_out:
            cell.settle()
    assert sheet.engine_text((1, 0)) == "7+3+3"  # count: every cell of A1:A3 (check 5 AL9)
    assert sheet.engine_text((1, 1)) == 'when((5)>=5,"Big","Small","Small")'
    order, looped = sheet.order()
    assert looped == {(2, 0), (2, 1)}
    assert set(order) == {(1, 0), (1, 1), (2, 0), (2, 1)}


# ---- the app ----------------------------------------------------------------------------------


def opened() -> ClassPadApp:
    app = started()
    assert APP_LABELS[SHEET_APP] == "Spreadsheet"
    app.show_app(SHEET_APP)
    run(app)
    return app


def type_cell(app: ClassPadApp, name: str, entry: str) -> None:
    key = model.parse_cell(name)
    assert key is not None
    app.sheet.cursor.go(key)
    app.sheet.line.value = entry
    app.sheet.exe()
    run(app)


def shown(app: ClassPadApp, name: str) -> str:
    key = model.parse_cell(name)
    assert key is not None
    return app.sheet.sheet.cell(key).shown


def test_formulas_work_out_and_follow_their_cells() -> None:
    """UG p. 222: =mean(B1:B3) in B5; Example 1305's frequencies."""
    app = opened()
    for name, entry in (("B1", "2"), ("B2", "4"), ("B3", "9")):
        type_cell(app, name, entry)
    type_cell(app, "B5", "=mean(B1:B3")  # the bracket is closed for you (p. 222)
    assert app.sheet.sheet.cell((1, 4)).entry == "=mean(B1:B3)"
    assert shown(app, "B5") == "5"
    assert app.sheet.cursor.key == (1, 5)  # the cursor goes down after EXE
    type_cell(app, "B3", "3")
    assert shown(app, "B5") == "3"
    type_cell(app, "C1", "=B1/B3")
    assert shown(app, "C1") == "0.66667"  # a decimal (ClassPad check 5 AL10), 7 wide (AL6)
    type_cell(app, "D1", "2^3")  # a text cell: text
    assert (shown(app, "D1"), app.sheet.sheet.cell((3, 0)).value) == ("2^3", None)
    app.sheet.cursor.go((3, 0))
    app.sheet.toggle_type()  # a calculation cell works it out (p. 224)
    run(app)
    assert shown(app, "D1") == "8"
    type_cell(app, "E1", "=D1+1")
    assert shown(app, "E1") == "9"
    type_cell(app, "E2", "=ln(0)")  # worked out as an error
    assert shown(app, "E2") in (model.ERROR, "Undefined")
    type_cell(app, "E3", '=1+"a"*{1,2}^{1,2,3}')  # an error from the engine
    assert shown(app, "E3") == model.ERROR
    type_cell(app, "E4", "=E3*2")
    assert shown(app, "E4") == model.ERROR
    type_cell(app, "F1", '=cellif(B1>=5,"Big","Small","Small")')
    assert shown(app, "F1") == "Small"


def test_pasted_references_move_as_in_excel() -> None:
    """ClassPad check 5 AL5: C5:C8 = `=A1`, `=$A$1`, `=$A1`, `=A$1` pasted at C10 are `=A6`,
    `=$A$1`, `=$A6`, `=A$1`; at B12 a column left, `=?8` and `=?$1` show #REF (FR-SHEET-002)."""
    app = opened()
    view = app.sheet
    type_cell(app, "A1", "1")
    for row, entry in zip((5, 6, 7, 8), ("=A1", "=$A$1", "=$A1", "=A$1"), strict=True):
        type_cell(app, f"C{row}", entry)
    view._select((2, 4), (2, 7))
    view.menu("copy")
    view._select((2, 9), (2, 9))
    view.menu("paste")
    run(app)
    entries = [view.sheet.cell((2, row)).entry for row in range(9, 13)]
    assert entries == ["=A6", "=$A$1", "=$A6", "=A$1"]
    view._select((1, 11), (1, 11))
    view.menu("paste")
    run(app)
    entries = [view.sheet.cell((1, row)).entry for row in range(11, 15)]
    assert entries == ["=?8", "=$A$1", "=$A8", "=?$1"]
    assert [shown(app, f"B{row}") for row in range(12, 16)] == [model.REF, "1", "0", model.REF]
    view._select((1, 11), (1, 11))
    assert view.line.value == "=?8"  # the edit box writes the missing column `?`
    type_cell(app, "D1", '=cellif(A1>2,"Big?","Small")')  # a ? in text is not a reference
    assert shown(app, "D1") == "Small"


def test_a_finger_that_rests_in_a_selection_before_it_drags_copies_it() -> None:
    """Flutter reports a tap once a finger has rested 0.1 s, before the drag: the selection it
    went down in is still the one that is copied (a Pixel 6, 2027-01-01; FR-SHEET-006)."""
    app = opened()
    view = app.sheet
    for name, entry in (("A1", "1"), ("A2", "2")):
        type_cell(app, name, entry)
    _, _, scale = view._size()

    def finger(column: int, row: int) -> Any:
        x = (model.HEAD_W + model.COLUMN_W * (column + 0.5)) * scale
        return SimpleNamespace(local_position=ft.Offset(x, model.ROW_H * (row + 1.5) * scale))

    view._select((0, 0), (0, 1))  # A1:A2
    view.line.value = "5"  # typed, no EXE yet
    view._pan_down(finger(0, 0))
    view._drag_start(finger(0, 0))  # at once, and no further than its own cell
    view.drop()
    assert view.line.value == "5"
    view._pan_down(finger(0, 0))
    view._tap(finger(0, 0))
    view._drag_start(finger(0, 0))
    view._drag(finger(1, 3))  # to B4
    view.drop()
    run(app)
    assert [view.sheet.cell((1, r)).entry for r in (3, 4)] == ["1", "2"]
    assert view.cursor.selection() == ((1, 3), (1, 4))


def test_a_drag_from_inside_a_selection_copies_it() -> None:
    """ClassPad check 5 AL5: a drag from an unselected cell selects; one that starts inside
    the selected range copies its cells where it ends, references moved as in a paste
    (FR-SHEET-006)."""
    app = opened()
    view = app.sheet
    for name, entry in (("A1", "1"), ("A2", "2"), ("B1", "=A1*10"), ("B2", "=A2*10")):
        type_cell(app, name, entry)
    _, _, scale = view._size()

    def finger(column: int, row: int) -> Any:
        x = (model.HEAD_W + model.COLUMN_W * (column + 0.5)) * scale
        return SimpleNamespace(local_position=ft.Offset(x, model.ROW_H * (row + 1.5) * scale))

    view._select((1, 0), (1, 1))  # B1:B2
    view._pan_down(finger(1, 1))  # inside it, at B2
    view._drag_start(finger(1, 1))
    view._drag(finger(2, 3))  # to C4
    assert view.sheet.cell((2, 2)).entry == ""  # nothing until the finger lifts
    view.drop()
    run(app)
    assert [view.sheet.cell((2, r)).entry for r in (2, 3)] == ["=B3*10", "=B4*10"]
    assert [shown(app, n) for n in ("B1", "C3", "C4")] == ["10", "0", "0"]
    assert view.cursor.selection() == ((2, 2), (2, 3))
    view._pan_down(finger(0, 4))  # outside: a new selection
    view._drag_start(finger(0, 4))
    view._drag(finger(0, 5))
    view.drop()
    assert view.cursor.selection() == ((0, 4), (0, 5))


def test_fill_range_writes_formulas_and_fill_sequence_values() -> None:
    """ClassPad check 5 AL8: Fill Range `=B1*2` over A6:A9 writes relative formulas (A6 holds
    `=B1*2`); Fill Sequence `x^2` from 1 to 4 at B6 writes the values 1, 4, 9, 16; a Range of
    `A9A6:A9` is an Invalid Syntax (FR-SHEET-001)."""
    app = opened()
    view = app.sheet
    page: Any = app.page
    for row, entry in enumerate(("2", "4", "7", "8"), start=1):
        type_cell(app, f"B{row}", entry)
    view._select((0, 5), (0, 5))
    view.open_fill_range()
    dialog = page.dialogs[-1]
    formula, cells = (b for b in dialog.content.controls if hasattr(b, "label"))
    formula.value, cells.value = "=B1*2", "A9A6:A9"
    dialog.actions[-1].on_click(None)
    assert dialog.content.controls[-1].value == "Invalid Syntax"  # the dialog's error line
    cells.value = "A6:A9"
    dialog.actions[-1].on_click(None)
    run(app)
    assert [view.sheet.cell((0, r)).entry for r in range(5, 9)] == [
        "=B1*2", "=B2*2", "=B3*2", "=B4*2",
    ]  # fmt: skip
    assert [shown(app, f"A{r}") for r in range(6, 10)] == ["4", "8", "14", "16"]
    view._select((1, 5), (1, 5))
    view.open_fill_sequence()
    dialog = page.dialogs[-1]
    boxes = {b.label: b for b in dialog.content.controls if hasattr(b, "label")}
    assert boxes["Start"].value == "B6"
    boxes["Expr."].value, boxes["Low"].value, boxes["High"].value = "x^2", "1", "4"
    dialog.actions[-1].on_click(None)
    run(app)
    assert [view.sheet.cell((1, r)).entry for r in range(5, 9)] == ["1", "4", "9", "16"]


def test_copy_paste_fill_and_delete() -> None:
    app = opened()
    view = app.sheet
    type_cell(app, "A1", "1")
    type_cell(app, "A2", "2")
    type_cell(app, "B1", "=A1*10")
    view.cursor.go((1, 0))
    view.menu("copy")
    view.cursor.go((1, 1))
    view.menu("paste")
    run(app)
    assert view.sheet.cell((1, 1)).entry == "=A2*10"
    assert shown(app, "B2") == "20"
    page: Any = app.page
    view.cursor.go((2, 0))
    view.open_fill_range()
    dialog = page.dialogs[-1]
    formula, cells = (b for b in dialog.content.controls if hasattr(b, "label"))
    formula.value, cells.value = "=A1+1", "C1:C2"
    dialog.actions[-1].on_click(None)
    run(app)
    assert [shown(app, n) for n in ("C1", "C2")] == ["2", "3"]
    view.cursor.go((3, 0))
    view.open_fill_sequence()
    dialog = page.dialogs[-1]
    boxes = {b.label: b for b in dialog.content.controls if hasattr(b, "label")}
    boxes["Expr."].value, boxes["High"].value = "x^2", "4"
    dialog.actions[-1].on_click(None)
    run(app)
    assert [shown(app, f"D{r}") for r in range(1, 5)] == ["1", "4", "9", "16"]
    view.cursor.go((3, 0))
    view.cursor.go((3, 3), extend=True)
    assert view.cursor.selection_name() == "D1:D4"
    view.menu("delete_cells")
    run(app)
    assert shown(app, "D1") == ""


def test_handheld_keys_a_reference_tap_and_a_document() -> None:
    app = opened()
    app.cassim_action("view:handheld")
    view = app.sheet
    type_cell(app, "A1", "7")
    view.cursor.go((1, 0))
    view._load_line()
    app.press(kb.Key("=", "="))
    view.menu("insert:sum(")
    assert view.line.value == "=sum("
    # a tap on A1 while a formula is typed types its name (p. 223)
    view.line.value = "=2*"
    _, _, scale = view._size()
    x = (model.HEAD_W + model.COLUMN_W / 2) * scale
    y = (model.ROW_H * 1.5) * scale
    view.tap_at(x, y)
    assert view.line.value == "=2*A1"
    app.press(kb.Key("EXE", action=kb.EXE))
    run(app)
    assert shown(app, "B1") == "14"
    app.press(kb.Key("▲", action=kb.UP))
    assert view.cursor.key == (1, 0)
    assert view.line.value == "=2*A1"
    scene = model.sheet_scene(view.sheet, view.cursor, 300, 200)
    texts = [s.text for s in scene.layers[1].shapes if isinstance(s, Label)]
    assert sorted(texts) == ["14", "7"]
    saved = json.loads(app._dump("sheet"))
    assert saved["spreadsheet"]["cells"]["B1"] == {"entry": "=2*A1"}
    other = started()
    asyncio.run(other.sheet.load(document.loads(json.dumps(saved)).spreadsheet))
    run(other)
    assert other.sheet.sheet.cell((1, 0)).shown == "14"


def test_a_finger_drag_selects_from_the_cell_it_went_down_on() -> None:
    """On a Pixel 6 a drag from A1 to A4 selected A2:A4: the start event comes only once the
    finger has passed the touch slop, by then on the next row (2026-12-15). The drag starts
    where the finger went down. The Keyboard key redraws the grid to fill the room."""
    app = opened()
    app.cassim_action("view:handheld")
    view = app.sheet
    _, _, scale = view._size()
    x = (model.HEAD_W + model.COLUMN_W / 2) * scale

    def finger(row: int) -> Any:
        return SimpleNamespace(local_position=ft.Offset(x, model.ROW_H * (row + 1.5) * scale))

    view._pan_down(finger(0))
    view._drag_start(finger(1))
    view._drag(finger(3))
    assert view.cursor.selection() == ((0, 0), (0, 3))

    def drawn() -> int:
        layer = view.grid.controls[0]
        assert isinstance(layer, cv.Canvas)
        return len(layer.shapes)

    rows = drawn()
    app.toggle_keyboard()
    assert drawn() > rows  # more rows drawn in the room the keyboard left


# ---- Graph and Calc (13-2, 13-3) ---------------------------------------------------------------


def _filled(rows: list[tuple[str, ...]]) -> model.Spreadsheet:
    sheet = model.Spreadsheet()
    for row, values in enumerate(rows):
        for column, value in enumerate(values):
            if value:
                sheet.put((column, row), value)
    for cell in sheet.cells.values():
        cell.settle()
    return sheet


def test_a_range_gives_a_series_a_column_or_a_row() -> None:
    """Column Series reads each column, Row Series each row; text cells are left out."""
    sheet = _filled([("1", "2"), ("3", "x"), ("5", "6")])
    by_column = charts.series(sheet, (0, 0), (1, 2))
    assert by_column == [charts.Series("A", (1.0, 3.0, 5.0)), charts.Series("B", (2.0, 6.0))]
    by_row = charts.series(sheet, (0, 0), (1, 2), by_row=True)
    assert [item.name for item in by_row] == ["1", "2", "3"]
    assert by_row[0].values == (1.0, 2.0)


def test_each_graph_kind_draws_from_its_series() -> None:
    """pp. 232-234: Scatter takes the first series as x; Pie and Histogram use the first."""
    data = [charts.Series("A", (1.0, 2.0, 3.0)), charts.Series("B", (2.0, 4.0, 5.0)),
            charts.Series("C", (1.0, 1.0, 2.0))]  # fmt: skip
    scatter = charts.plot(charts.SCATTER, data)
    assert isinstance(scatter, Plot)
    assert [(d.xs, d.ys) for d in scatter.drawn] == [
        ((1.0, 2.0, 3.0), (2.0, 4.0, 5.0)), ((1.0, 2.0, 3.0), (1.0, 1.0, 2.0)),
    ]  # fmt: skip
    line = charts.plot(charts.LINE, data[:1])
    assert isinstance(line, Plot)
    assert line.drawn[0].xs == (1.0, 2.0, 3.0)  # against 1, 2, 3
    boxes = charts.plot(charts.BOX, data)
    assert isinstance(boxes, Plot)
    assert len(boxes.drawn) == 3
    for kind in charts.KINDS:
        scene = charts.plot(kind, data).scene(300, 200)
        curves = scene.layer("curves")
        assert curves is not None
        assert curves.shapes, kind
    pie = charts.plot(charts.PIE, data).scene(300, 200).layer("curves")
    assert pie is not None
    assert len(pie.shapes) == 3  # a slice for each of A's values
    with pytest.raises(ValueError, match="Too few data"):
        charts.plot(charts.LINE, [charts.Series("A", ())])


def test_every_graph_has_one_number_on_each_axis() -> None:
    """ClassPad check 5 AM1: every graph type (Pie has no axes) writes one number on each
    axis: for A1:B4 = 1…4 and 2, 4, 7, 8, x 4 and y 5 (Line, Column, Scatter), y 4 and x 5
    (Bar), y 1 (Histogram; its x is 6, not the device's 4, as our bars are wider: Simon's
    choice, check 6 AP14); Box Whisker has its x number only."""
    data = [charts.Series("A", (1.0, 2.0, 3.0, 4.0)), charts.Series("B", (2.0, 4.0, 7.0, 8.0))]
    for kind in charts.KINDS:
        scene = charts.numbered(charts.plot(kind, data), 300, 200)
        numbers = scene.layer("numbers")
        if kind == charts.PIE:
            assert numbers is None
            continue
        assert numbers is not None, kind
        labels = [s for s in numbers.shapes if isinstance(s, Label)]
        assert len(labels) == (1 if kind == charts.BOX else 2), kind  # boxes: x only
        texts = [s.text for s in labels]
        seen = {charts.BAR: ["5", "4"], charts.HISTOGRAM: ["6", "1"]}.get(kind, ["4", "5"])
        if kind != charts.BOX:
            assert texts == seen, kind
    eight = [charts.Series("A", tuple(float(n) for n in range(1, 9)))]
    numbers = charts.numbered(charts.plot(charts.BOX, eight), 300, 200).layer("numbers")
    assert numbers is not None
    assert [s.text for s in numbers.shapes if isinstance(s, Label)] == ["8"]  # check 6 AP30


def test_calc_works_on_the_selected_columns() -> None:
    """p. 237: One-Variable on (a) or (b), the paired ones on (c) or (d)."""
    sheet = _filled([("1", "2", "1"), ("2", "4", "2"), ("3", "7", "1"), ("4", "8", "1")])
    one = charts.calculate(stats.ONE_VARIABLE, charts.columns_of(sheet, (0, 0), (0, 3)))
    assert one == stats.one_variable([Fraction(n) for n in (1, 2, 3, 4)])
    weighted = charts.calculate(stats.ONE_VARIABLE, charts.columns_of(sheet, (0, 0), (2, 3))[::2])
    assert weighted == stats.one_variable([Fraction(n) for n in (1, 2, 2, 3, 4)])
    fit = charts.calculate("Linear Reg", charts.columns_of(sheet, (0, 0), (1, 3)))
    xs, ys = [Fraction(n) for n in (1, 2, 3, 4)], [Fraction(n) for n in (2, 4, 7, 8)]
    assert fit == stats.regression("Linear Reg", xs, ys)
    paired = charts.calculate(stats.TWO_VARIABLE, charts.columns_of(sheet, (0, 0), (2, 3)))
    assert paired == stats.two_variable([*xs[:2], xs[1], *xs[2:]], [*ys[:2], ys[1], *ys[2:]])
    text = _filled([("1",), ("a",)])
    with pytest.raises(ValueError, match="Incorrect Argument"):  # check 5 AM6
        charts.columns_of(text, (0, 0), (0, 1))


def test_the_graph_window_and_calc_in_the_app() -> None:
    app = opened()
    view = app.sheet
    for name, entry in (("A1", "1"), ("A2", "2"), ("A3", "3"), ("B1", "3"), ("B2", "5"),
                        ("B3", "7")):  # fmt: skip
        type_cell(app, name, entry)
    full = view._size()[1]
    view._select((0, 0), (1, 2))
    view.menu("graph:" + charts.SCATTER)
    assert isinstance(view.plot, Plot)
    assert view.graph_box.visible
    assert view._size()[1] == full / 2  # the sheet gives the lower half to the graph
    view.menu("series:row")
    assert view.by_row
    view.close_graph()
    assert view.plot is None
    view.menu("calc:Linear Reg")
    assert view.report is not None
    assert dict(view.report.rows)["a"].strip() == "2"
    assert view.plot is None  # check 5 AM5: the results only, no graph
    view.press(kb.Key("EXE", action=kb.EXE))
    assert view.report is None
    type_cell(app, "A4", "x")
    view._select((0, 0), (0, 3))
    view.menu("calc:" + stats.ONE_VARIABLE)
    assert app.shell.notices[-1] == ("ERROR!", "Incorrect Argument")  # check 5 AM6


def test_the_spreadsheet_screen_loads_without_mpmath() -> None:
    """The app's screens run in the browser's Python, which has no mpmath or SymPy."""
    import os  # noqa: PLC0415
    import subprocess  # noqa: PLC0415
    import sys  # noqa: PLC0415

    code = (
        "import sys\n"
        "class Block:\n"
        "    def find_spec(self, name, path=None, target=None):\n"
        "        if name.split('.')[0] in ('mpmath', 'sympy'):\n"
        "            raise ImportError(name)\n"
        "sys.meta_path.insert(0, Block())\n"
        "from cassim.devices.classpad.ui import spreadsheet_view\n"
        "from cassim.devices.classpad import sheet_graph\n"
        "print(spreadsheet_view.model.moved('=A1', 1, 1))\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=False, timeout=60,
        encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )  # fmt: skip
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "=B2"


def test_scatter_and_calc_pair_the_columns_row_by_row() -> None:
    """Review fix: a blank cell in one column leaves out its row in Scatter and Calc, so x and
    y stay paired (FR-SHEET-001)."""
    sheet = _filled([("1", "10"), ("2", ""), ("3", "30"), ("4", "40")])
    scatter = charts.plot(charts.SCATTER, charts.series(sheet, (0, 0), (1, 3)))
    assert isinstance(scatter, Plot)
    assert (scatter.drawn[0].xs, scatter.drawn[0].ys) == ((1.0, 3.0, 4.0), (10.0, 30.0, 40.0))
    texts = _filled([("1", "10"), ("2", "x"), ("3", "30")])
    scatter = charts.plot(charts.SCATTER, charts.series(texts, (0, 0), (1, 2)))
    assert isinstance(scatter, Plot)
    assert (scatter.drawn[0].xs, scatter.drawn[0].ys) == ((1.0, 3.0), (10.0, 30.0))
    xs, ys = charts.columns_of(sheet, (0, 0), (1, 3))
    assert (xs, ys) == ([1, 3, 4], [10, 30, 40])
    fit = charts.calculate("Linear Reg", [xs, ys])
    assert fit == stats.regression("Linear Reg", [Fraction(n) for n in (1, 3, 4)],
                                   [Fraction(n) for n in (10, 30, 40)])  # fmt: skip


def test_a_drag_keeps_the_selected_cell_where_it_began() -> None:
    """Review fix: a drag moved the selected cell to its end while the box kept the start's
    entry, so EXE wrote A1's 1 over A3's formula and the arrows stopped moving (FR-SHEET-006)."""
    app = opened()
    view = app.sheet
    for name, entry in (("A1", "1"), ("A2", "2"), ("A3", "=A1+A2")):
        type_cell(app, name, entry)
    _, _, scale = view._size()
    x = (model.HEAD_W + model.COLUMN_W / 2) * scale

    def finger(row: int) -> Any:
        return SimpleNamespace(local_position=ft.Offset(x, model.ROW_H * (row + 1.5) * scale))

    view._pan_down(finger(0))
    view._drag_start(finger(0))
    view._drag(finger(2))
    assert view.cursor.selection() == ((0, 0), (0, 2))
    assert view.cursor.key == (0, 0)
    assert view.line.value == "1"
    assert not view._editing()
    view.exe()
    run(app)
    assert view.sheet.cell((0, 2)).entry == "=A1+A2"
    assert shown(app, "A3") == "3"


def test_a_tap_then_a_drag_in_a_formula_types_one_range() -> None:
    """Review fix: a tap on A1 typed `A1`, and a drag from A1 then typed it again:
    `=sum(A1A1:A3` (FR-SHEET-008)."""
    app = opened()
    view = app.sheet
    view.cursor.go((1, 0))
    view._load_line()
    view.line.value = "=sum("
    _, _, scale = view._size()
    x = (model.HEAD_W + model.COLUMN_W / 2) * scale

    def at(row: int) -> tuple[float, float]:
        return x, model.ROW_H * (row + 1.5) * scale

    view.tap_at(*at(0))
    assert view.line.value == "=sum(A1"
    view.drag_from(*at(0))
    view._drag(SimpleNamespace(local_position=ft.Offset(*at(2))))
    assert view.line.value == "=sum(A1:A3"


def test_the_graph_menu_has_the_stacked_forms() -> None:
    """pp. 232-234: Line, Column and Bar each have Clustered, Stacked and 100% Stacked."""
    from cassim.devices.classpad.ui.spreadsheet_view import MENUS  # noqa: PLC0415

    graph = dict(MENUS)["Graph"]
    assert [c.label for c in graph] == [
        "Line", "Column", "Bar", "Pie", "Scatter", "Histogram", "Box Whisker",
        "Row Series", "Column Series",
    ]  # fmt: skip
    for choice in graph[:3]:
        assert [(c.label, bool(c.action)) for c in choice.items] == [
            ("Clustered", True), ("Stacked", True), ("100% Stacked", True),
        ]  # fmt: skip


def test_the_list_commands_the_dialect_lacks_are_greyed() -> None:
    """SDD-15 (Simon, 2026-12-15: commands not built are greyed, not hidden). Calc ▸
    List-Statistics and List-Calculation type a command only when the ClassPad dialect has it,
    as Main's Action menu does. Quartile 1 is `Q₁(`, as on the device (check 6 AU6). The sheet's own
    Cell-Calculation functions all type."""
    from cassim.devices.classpad.menus import READY  # noqa: PLC0415
    from cassim.devices.classpad.ui.spreadsheet_view import MENUS  # noqa: PLC0415

    calc = {c.label: c.items for c in dict(MENUS)["Calc"] if c.items}
    assert [(c.label, c.action) for c in calc["Cell-Calculation"]] == [
        ("row", "insert:row("), ("col", "insert:col("), ("count", "insert:count("),
        ("cellif", "insert:cellif("),
    ]  # fmt: skip
    for name in ("List-Statistics", "List-Calculation"):
        for item in calc[name]:
            built = item.label in READY or item.label == "⊿list"
            assert item.action == (f"insert:{item.label}(" if built else "")
    actions = {c.label: c.action for c in calc["List-Statistics"]}
    assert (actions["mean"], actions["Q₁"]) == ("insert:mean(", "insert:Q₁(")


def test_a_key_typed_on_a_selected_cell_replaces_its_entry() -> None:
    """ClassPad check 5 AL10: a cell holding 3, selected, then keypad 1 becomes 1, not 31;
    the keys after the first add to what was typed."""
    app = opened()
    app.cassim_action("view:handheld")
    view = app.sheet
    type_cell(app, "A1", "3")
    view.cursor.go((0, 0))
    view._load_line()
    assert view.line.value == "3"
    app.press(kb.Key("1", "1"))
    app.press(kb.Key("2", "2"))
    assert view.line.value == "12"
    app.press(kb.Key("EXE", action=kb.EXE))
    run(app)
    assert shown(app, "A1") == "12"


def test_a_syntax_error_is_refused_and_a_self_reference_is_ref() -> None:
    """ClassPad check 5 AL7: `=1+` gives an Invalid Syntax dialog and is not stored; `=C1` in
    C1 and a cell that uses it show #REF; `=A3` with text in A3 shows the text."""
    app = opened()
    view = app.sheet
    shell: Any = app.shell
    type_cell(app, "A1", "=1+")
    assert shell.notices[-1] == ("ERROR!", "Invalid Syntax")
    assert (0, 0) not in view.sheet.cells
    assert (view.cursor.key, view.line.value) == ((0, 0), "=1+")  # the box keeps it
    type_cell(app, "C1", "=C1")
    type_cell(app, "C2", "=C1+1")
    assert [shown(app, "C1"), shown(app, "C2")] == [model.REF, model.REF]
    type_cell(app, "A3", "abc")
    type_cell(app, "C3", "=A3")
    assert shown(app, "C3") == "abc"
    scene = model.sheet_scene(view.sheet, view.cursor, 300, 200)
    refs = [s for s in scene.layers[1].shapes if isinstance(s, Label) and s.text == model.REF]
    assert refs
    assert all(s.align == Align.RIGHT for s in refs)


def test_a_question_mark_in_a_string_is_not_a_lost_reference() -> None:
    """Batch review (FR-SHEET-002): a `?` inside quotes is text, not a reference pushed off the
    sheet (check 5 AL5), so `="Is it OK?"` and a `cellif` with it do not show #REF;
    a `?8` outside quotes still does."""
    app = opened()
    type_cell(app, "A1", "2")
    type_cell(app, "B1", '="Is it OK?"')
    type_cell(app, "B2", '=cellif(A1>0,"Is it OK?","NO")')
    assert model.REF not in (shown(app, "B1"), shown(app, "B2"))
    sheet = app.sheet.sheet
    sheet.put((1, 2), '=cellif(A1>0,?8,"OK?")')  # as a paste leaves it (AL5)
    assert sheet.formula((1, 2)) == (None, model.REF)


def test_count_counts_every_cell_and_sum_leaves_blanks_out() -> None:
    """ClassPad check 5 AL9: with A1:A5 = 2, 8, abc, 8 and a blank, `count(A1:A5)` is 5; a
    sum over blanks leaves them out; `=A9` with A9 empty is 0."""
    app = opened()
    for name, entry in (("A1", "2"), ("A2", "8"), ("A3", "abc"), ("A4", "8"), ("B1", "2")):
        type_cell(app, name, entry)
    type_cell(app, "C1", "=count(A1:A5)")
    type_cell(app, "C2", "=sum(A4:B5)")
    type_cell(app, "C3", "=A9")
    assert [shown(app, n) for n in ("C1", "C2", "C3")] == ["5", "8", "0"]


def test_sum_of_two_ranges_weights_the_first_by_the_second() -> None:
    """Example 1305, seen on the emulator (ClassPad check 5 AL4): with A1:A3 = 1, 2, 3 and
    B1:B3 = 5, 4, 6, `=sum(A1:A3,B1:B3)` is 31, as the booklet shows (1·5+2·4+3·6)."""
    app = opened()
    for column, values in (("A", ("1", "2", "3")), ("B", ("5", "4", "6"))):
        for row, value in enumerate(values, start=1):
            type_cell(app, f"{column}{row}", value)
    type_cell(app, "C1", "=sum(A1:A3,B1:B3)")
    type_cell(app, "C2", "=sum(A1:B3)")
    type_cell(app, "C3", "=sum(A1:A3,2)")  # a start, not a range: as before
    assert [shown(app, n) for n in ("C1", "C2", "C3")] == ["31", "21", "5"]


def test_a_result_that_is_not_whole_shows_as_a_decimal() -> None:
    """ClassPad check 5 AL10 and AL9: `=mean(B1:B3)` of 2, 4, 1 shows 2.33333, not 7/3; a
    formula that uses it keeps the exact value."""
    app = opened()
    for name, entry in (("B1", "2"), ("B2", "4"), ("B3", "1")):
        type_cell(app, name, entry)
    type_cell(app, "B5", "=mean(B1:B3)")
    type_cell(app, "C5", "=B5+8")
    type_cell(app, "D5", "=B5*3")
    type_cell(app, "E5", "=x/3")
    assert [shown(app, n) for n in ("B5", "C5", "D5")] == ["2.33333", "10.3333", "7"]
    assert shown(app, "E5") != "0.333333"  # not a number: as the engine gives it
    assert model.decimal(1 / 3e7) == "3.33ᴇ-8"


def test_values_fit_the_column_and_text_is_cut_with_no_ellipsis() -> None:
    """ClassPad check 5 AL6: column width 80; `=1/3` shows 0.33333, 23456789012 shows
    2.3ᴇ+10 (its box keeps every digit), and `abcdefghijklmnop` shows `abcdefghij`."""
    assert model.COLUMN_W == 80
    app = opened()
    type_cell(app, "C3", "=1/3")
    type_cell(app, "C4", "23456789012")
    type_cell(app, "D1", "1234567")
    assert [shown(app, n) for n in ("C3", "C4", "D1")] == ["0.33333", "2.3ᴇ+10", "1234567"]
    type_cell(app, "A1", "abcdefghijklmnop")
    scene = model.sheet_scene(app.sheet.sheet, app.sheet.cursor, 400, 200)
    layer = scene.layer("cells")
    assert layer is not None
    texts = [s.text for s in layer.shapes if isinstance(s, Label)]
    assert "abcdefghij" in texts
    assert not any("…" in text for text in texts)


def test_linear_reg_form_is_shared_with_statistics() -> None:
    """FR-STAT-004, ClassPad check 5 AG3: Linear Reg's form, chosen on its results, is
    remembered in the Spreadsheet's Linear Reg too, and the other way round."""
    app = opened()
    view = app.sheet
    for name, entry in (("A1", "1"), ("A2", "2"), ("A3", "3"), ("B1", "3"), ("B2", "5"),
                        ("B3", "7")):  # fmt: skip
        type_cell(app, name, entry)
    app.stat.linear_form = "y=a+b·x"  # chosen in the Statistics application
    view._select((0, 0), (1, 2))
    view.menu("calc:Linear Reg")
    assert view.report is not None
    assert view.report.formula == "y=a+b·x"
    assert (dict(view.report.rows)["a"].strip(), dict(view.report.rows)["b"].strip()) == ("1", "2")
    again = view.change_form("y=a·x+b")
    assert again is not None
    assert again.formula == "y=a·x+b"
    assert dict(again.rows)["a"].strip() == "2"
    assert app.stat.linear_form == "y=a·x+b"


def test_a_click_or_an_arrow_does_not_extend_a_selection() -> None:
    """ClassPad check 5 AL5: shift+click and shift+arrows do not extend a selection; a tap
    or an arrow moves to one cell (only a drag selects a range)."""
    app = opened()
    view = app.sheet
    view._select((0, 0), (1, 2))
    _, _, scale = view._size()
    view.tap_at((model.HEAD_W + model.COLUMN_W * 2.5) * scale, model.ROW_H * 1.5 * scale)
    assert view.cursor.selection() == ((2, 0), (2, 0))
    view._select((0, 0), (1, 2))
    assert view.computer_key("Arrow Down")
    start, end = view.cursor.selection()
    assert start == end
