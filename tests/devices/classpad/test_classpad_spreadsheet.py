"""Cauchy's Spreadsheet application (UG ch. 13, 13-1 and 13-4; Examples 1303-1305).

The cells' formulas go through the real engine (FR-DEV-009, FR-SHEET-001, FR-SHEET-002); a
tap and a drag select (FR-SHEET-006) and a tap types a reference (FR-SHEET-008); references,
ranges, copying and the cell functions follow the guide (pp. 222-227, 241-242).
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from tests.devices.classpad.test_classpad_main import started
from tests.devices.classpad.test_classpad_statistics import run

from cassim.devices.classpad import document
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad import spreadsheet as model
from cassim.devices.classpad.ui.app import APP_LABELS, SHEET_APP, ClassPadApp
from cassim.graph.scene import Label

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
    assert model.moved("=A1", -1, 0) == "=#REF"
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
    assert sheet.engine_text((1, 0)) == "7+3+2"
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
    assert shown(app, "C1") == "2/3"
    type_cell(app, "D1", "2^3")  # a text cell: text
    assert (shown(app, "D1"), app.sheet.sheet.cell((3, 0)).value) == ("2^3", None)
    app.sheet.cursor.go((3, 0))
    app.sheet.toggle_type()  # a calculation cell works it out (p. 224)
    run(app)
    assert shown(app, "D1") == "8"
    type_cell(app, "E1", "=D1+1")
    assert shown(app, "E1") == "9"
    type_cell(app, "E2", "=1+")  # a syntax error
    assert shown(app, "E2") == model.ERROR
    type_cell(app, "E3", "=E2*2")
    assert shown(app, "E3") == model.ERROR
    type_cell(app, "F1", '=cellif(B1>=5,"Big","Small","Small")')
    assert shown(app, "F1") == "Small"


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
        "print(spreadsheet_view.model.moved('=A1', 1, 1))\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=False, timeout=60,
        encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )  # fmt: skip
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "=B2"
