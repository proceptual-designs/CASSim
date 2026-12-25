"""The Graph Editor's five sheets (FR-GRAPH-001, FR-CPD-003, FR-DOC-001), against ClassPad
check 6 AV13."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest
from tests.devices.classpad.test_classpad_dynamic import settle
from tests.devices.classpad.test_classpad_traced import app_with

from cassim.devices.classpad import document
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad.graph_table import GraphTable
from cassim.devices.classpad.ui.app import ClassPadApp
from cassim.doc.serialize import DocumentFileError

CUBIC = ("y=", "x^3-3x", "")


def on_sheet_two(expression: str = "2x") -> ClassPadApp:
    """y1 on Sheet1 and y21 on Sheet2, which is in front and drawn."""
    app = app_with(CUBIC)
    app.sheets.tap(1)
    app.define_graph("y21", expression, then_draw=True)
    settle(app)
    return app


def drawn(app: ClassPadApp) -> list[str]:
    return [name for name, _ in app.graph.shown()]


def tabs(app: ClassPadApp) -> list[Any]:
    app.refresh()
    controls: list[Any] = app.sheets.control.controls
    return [(tab.content.content.value, tab.selected) for tab in controls]


def confirmed(app: ClassPadApp) -> None:
    """OK on the question that is open."""
    page: Any = app.page
    page.dialogs[-1].actions[-1].on_click(None)


def test_the_numbers_go_on_from_sheet_to_sheet() -> None:
    graph = GraphTable()
    assert (graph.front[0].name, graph.front[-1].name) == ("y1", "y20")
    graph.sheet = 1
    assert (graph.front[0].name, graph.front[-1].name) == ("y21", "y40")
    graph.sheet = 4
    assert graph.front[-1].name == "y100"
    assert graph.sheet_of("y41") == 2


def test_only_the_sheet_in_front_is_drawn_and_its_lines_shown() -> None:
    app = on_sheet_two()
    assert drawn(app) == ["y21"]
    assert list(app.graph_rows) == [f"y{n}" for n in range(21, 41)]
    assert len(app.graph_editor.controls) == 20
    assert app.graph_line == "y21"
    assert app.graph.colour("y21") == app.graph.colour("y1")
    app.sheets.tap(0)
    assert drawn(app) == ["y1"]
    assert app.graph_rows["y1"][1].value == "x^3-3x"
    assert app.graph.named("y21").expression == "2x"


def test_exe_and_the_cursor_stay_on_the_sheet() -> None:
    app = on_sheet_two()
    app.press(kb.Key("▲", action=kb.UP))
    assert app.graph_line == "y21"
    app._graph_focus("y40")
    app.press(kb.Key("▼", action=kb.DOWN))
    assert app.graph_line == "y40"


def test_main_uses_a_line_of_any_sheet() -> None:
    app = on_sheet_two()
    app.sheets.tap(0)
    result = asyncio.run(app.calculator.evaluate("y21(5)+y1(2)"))
    assert result.text == "12"


@pytest.mark.parametrize("handheld", [True, False])
def test_a_tap_on_the_tab_in_front_names_it(handheld: bool) -> None:
    app = app_with(CUBIC)
    if handheld:
        app.cassim_action("view:handheld")
    assert tabs(app)[:2] == [("Sheet1", True), ("Sheet2", False)]
    form: Any = app.sheets.open_name()
    if handheld:
        form.set("name", "cubics")
        form.on_press("OK")
    else:
        app.sheets.name(0, "cubics")
    assert tabs(app)[0] == ("cubics", True)
    app.graph_menu_action("default_name")
    assert tabs(app)[0] == ("Sheet1", True)


def test_clear_sheet_empties_the_front_one_and_clear_all_every_one() -> None:
    app = on_sheet_two()
    app.graph_menu_action("clear_sheet")
    confirmed(app)
    settle(app)
    assert app.graph.named("y21").expression == ""
    assert app.graph.named("y1").expression == "x^3-3x"
    app.graph_menu_action("clear_editor")
    confirmed(app)
    settle(app)
    assert app.graph.named("y1").expression == ""


def test_a_document_keeps_the_sheets() -> None:
    app = on_sheet_two()
    app.sheets.name(1, "lines")
    kept = document.loads(app._dump("d"))
    assert (kept.sheet, kept.sheet_names) == (1, ((1, "lines"),))
    other = app_with()
    asyncio.run(other._open(kept))
    assert other.graph.sheet_names[1] == "lines"
    assert other.graph_line == "y21"
    assert drawn(other) == ["y21"]
    assert other.graph_rows["y21"][1].value == "2x"
    assert other.graph.named("y1").expression == "x^3-3x"
    plain = json.loads(app_with(CUBIC)._dump("d"))["graph_table"]
    assert "sheet" not in plain
    assert "sheet_names" not in plain


@pytest.mark.parametrize(
    "bad", [{"sheet": 5}, {"sheet": True}, {"sheet_names": [[9, "a"]]}, {"sheet_names": "a"}]
)
def test_damaged_sheets_are_refused(bad: dict[str, object]) -> None:
    raw = json.loads(app_with(CUBIC)._dump("d"))
    raw["graph_table"] |= bad
    with pytest.raises(DocumentFileError):
        document.loads(json.dumps(raw))


def test_copy_formula_brings_its_sheet_to_the_front() -> None:
    app = on_sheet_two()
    app.copy_formula("y2", "3x+1")
    settle(app)
    assert app.graph.sheet == 0
    assert app.graph_rows["y2"][1].value == "3x+1"


def test_a_line_typed_and_not_entered_is_kept_when_another_sheet_is_shown() -> None:
    """PR 40's review."""
    app = on_sheet_two()
    app.line_input = False
    app._graph_focus("y22")
    app.graph_2d.load("x+7")
    app.sheets.tap(0)
    settle(app)
    app.sheets.tap(1)
    settle(app)
    assert app.graph.named("y22").expression == "x+7"
    assert app.graph_rows["y22"][1].value == "x+7"
