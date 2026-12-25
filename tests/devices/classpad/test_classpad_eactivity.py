"""eActivity (UG ch. 10; ClassPad check 6 AY2): rows, recalculation and strips. FR-CPD-003."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from tests.devices.classpad.test_classpad_main import started

from cassim.devices.classpad import document
from cassim.devices.classpad import eactivity as model
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad.graph_table import DEFAULT_WINDOW
from cassim.devices.classpad.ui.app import APP_LABELS, EACT_APP, GRAPH_APP, ClassPadApp
from cassim.devices.classpad.ui.spreadsheet_view import SpreadsheetView
from cassim.graph.sampling import Window

EXE = kb.Key("EXE", action=kb.EXE)
ESC = kb.Key("esc", action=kb.ESC)


def opened(*rows: dict[str, object], handheld: bool = True) -> ClassPadApp:
    app = started()
    if handheld:
        app.cassim_action("view:handheld")
    app.show_app(EACT_APP)
    asyncio.run(app.eact.load({"rows": list(rows)}))
    asyncio.run(app.eact.reload())
    app.refresh()
    return app


def calc(text: str) -> dict[str, object]:
    return {"kind": model.CALC, "text": text}


def note(text: str) -> dict[str, object]:
    return {"kind": model.TEXT, "text": text}


def results(app: ClassPadApp) -> list[str | None]:
    return [
        None if row.result is None else row.result.error or row.result.text
        for row in app.eact.page.rows
        if row.kind == model.CALC
    ]


@pytest.mark.parametrize("handheld", [True, False])
def test_the_emulators_rows_work_out_again(handheld: bool) -> None:
    """AY2: 2+3 is 5 and ans+1 is 6; with 2+4 above, 7."""
    app = opened(calc("2+3"), note("and one more"), calc("ans+1"), handheld=handheld)
    assert results(app) == ["5", "6"]
    app.eact.fill("0", "2+4")
    assert results(app) == [None, "6"]
    asyncio.run(app.eact.work_out(0))
    assert results(app) == ["6", "7"]
    app.eact.fill("2", "+3")  # an operator first is ans+3, as in Main
    asyncio.run(app.eact.work_out(2))
    assert results(app) == ["6", "9"]


def test_the_toolbar_says_which_kind_of_row_the_cursor_is_in() -> None:
    app = opened(calc("1"), note("words"))
    assert app.eact.tools()[0].text == "1+2"
    app.eact._focused("1")
    assert app.eact.tools()[0].text == "Abc"


def test_an_error_and_an_empty_row_do_not_stop_the_rows_below() -> None:
    app = opened(calc("-2"), calc("1+("), calc(""), calc("ans^2"))
    first, second, third, fourth = results(app)
    assert (first, third, fourth) == ("-2", None, "4")
    assert second


def test_mains_ans_and_history_are_left_alone() -> None:
    app = started()
    asyncio.run(app.area.submit("10", app.calculator))
    app.show_app(EACT_APP)
    asyncio.run(app.eact.load({"rows": [calc("2+3"), calc("7⇒k")]}))
    asyncio.run(app.eact.reload())
    assert app.area.entries() == ["10"]
    assert asyncio.run(app.calculator.evaluate("ans+1")).text == "11"
    assert asyncio.run(app.calculator.evaluate("k")).text == "7"  # a variable is shared


def test_exe_and_the_keys() -> None:
    app = opened(calc(""))
    view = app.eact
    view.press(kb.Key("4", "4"))
    view.press(EXE)
    assert [row.kind for row in view.page.rows] == [model.CALC, model.CALC]
    assert view.focus == "1"
    view.press(EXE)  # an empty last row does not make another
    assert len(view.page.rows) == 2
    view.convert()
    view.fill("1", "Now try")
    view.bold()
    view.press(EXE)
    assert [row.kind for row in view.page.rows] == [model.CALC, model.TEXT, model.TEXT]
    assert view.page.rows[1].bold
    view.press(kb.Key("del", action=kb.BACKSPACE))  # an empty row goes
    assert len(view.page.rows) == 2
    assert view.focus == "1"
    view.menu("cut")
    view.menu("paste")
    assert view.page.rows[1].text == "Now try"
    view.menu("row:calc")
    assert view.page.rows[2].kind == model.CALC
    view.menu("delete")
    view.menu("delete")
    view.menu("delete")
    assert view.page == model.Page()


def test_a_strip_keeps_its_own_work() -> None:
    app = opened(calc("1+1"))
    app.num.fill("equation", "y=x")
    view = app.eact
    view.menu("strip:numsolve")
    asyncio.run(view.open_strip(1))
    assert view.strip is not None
    assert view.menu_model() == view.strip.menu_model()
    assert view.menus is view.strip.menus
    assert "Main" not in [tool.label for tool in view.tools()]
    view.fill("equation", "a=b+1")
    view.press(EXE)
    view.fill("=b", "4")
    app.refresh()
    view.press(ESC)
    assert view.strip is None
    assert view.menus is view.own_menus
    assert view.page.rows[1].data["values"]["b"] == "4"
    assert app.num.boxes["equation"].value == "y=x"  # NumSolve itself is as it was
    view.menu("strip:numsolve")  # a second strip starts empty
    asyncio.run(view.open_strip(2))
    assert view.lesson_entry() == ""
    assert view.close_window()
    assert not view.close_window()


@pytest.mark.parametrize("app_name", sorted(model.STRIPS))
@pytest.mark.parametrize("handheld", [True, False])
def test_every_strip_opens_and_closes(app_name: str, handheld: bool) -> None:
    app = opened({"kind": "strip", "app": app_name, "text": "Try this"}, handheld=handheld)
    asyncio.run(app.eact.open_strip(0))
    app.refresh()
    assert (app.app_name == GRAPH_APP) == app_name.startswith("graph")
    app.tap_tool("Close the strip")
    assert app.eact.strip is None
    assert app.app_name == EACT_APP


def test_back_closes_a_verify_strip_without_leaving_the_page() -> None:
    app = opened({"kind": "strip", "app": "verify"})
    asyncio.run(app.eact.open_strip(0))
    assert app.eact.close_window()
    assert app.app_name == EACT_APP
    assert app.eact.strip is None


def test_the_document_keeps_a_strip_still_open() -> None:
    app = opened(note("Notes below"), {"kind": "strip", "app": model.NOTES, "text": "Hints"})
    asyncio.run(app.eact.open_strip(1))
    app.eact.press(kb.Key("a", "a"))
    app.eact.press(EXE)
    app.eact.press(kb.Key("b", "b"))
    kept = document.loads(app.dump_document())
    assert app.eact.strip is not None
    other = started()
    asyncio.run(other.eact.load(kept.eactivity))
    assert other.eact.page.rows[1].data == {"text": "a\nb"}
    assert other.eact.page.rows[1].text == "Hints"


def test_what_a_document_may_hold() -> None:
    assert model.Page().to_dict() == {}
    assert model.Page.from_dict({"rows": "x"}) == model.Page()
    odd = {"rows": [3, {"kind": "strip", "app": "rockets", "text": "t"}, {"kind": "calc"}]}
    assert [row.kind for row in model.Page.from_dict(odd).rows] == [model.TEXT, model.CALC]


def test_new_asks_first(monkeypatch: pytest.MonkeyPatch) -> None:
    app = opened(calc("2"))
    asked: list[Any] = []
    monkeypatch.setattr(app.shell, "confirm", lambda *args: asked.append(args[-1]))
    app.eact.menu("new")
    assert app.eact.page.rows[0].text == "2"
    asyncio.run(asked[0]())
    assert app.eact.page == model.Page()
    assert APP_LABELS[EACT_APP] == "eActivity"


def test_a_document_opened_over_an_eactivity_is_worked_out() -> None:
    """Review of the 2026-12-25 batch: its rows had no results until eActivity was left."""
    app = opened(calc("2+3"))
    kept = document.loads(app.dump_document())
    app.eact.fill("0", "1")
    asyncio.run(app._open(kept))
    assert results(app) == ["5"]


def tasks(app: ClassPadApp) -> None:
    page: Any = app.page
    page.run_tasks()


def lines(app: ClassPadApp) -> list[tuple[str, str]]:
    return [(line.name, line.expression) for line in app.graph_lines()]


def with_graphs(expression: str = "x^2") -> ClassPadApp:
    """An eActivity with two Graph strips, and `expression` in Graph & Table itself."""
    app = started()
    app.cassim_action("view:handheld")
    app.show_app(GRAPH_APP)
    asyncio.run(app._define_graph("y1", expression))
    app._fill_graph_fields()
    app.draw_graphs()
    tasks(app)
    app.graph.window = Window(-2, 2, -1, 9)
    app.show_app(EACT_APP)
    rows = [{"kind": "strip", "app": "graph"}, {"kind": "strip", "app": "graph_editor"}]
    asyncio.run(app.eact.load({"rows": rows}))
    return app


def value(app: ClassPadApp, entry: str) -> str:
    return asyncio.run(app.calculator.evaluate(entry)).text


def test_a_graph_strip_borrows_graph_and_table_and_gives_it_back() -> None:
    app = with_graphs()
    asyncio.run(app.eact.open_strip(0))
    assert app.app_name == GRAPH_APP
    assert not app.editor_focused  # Graph opens on the graph, Graph Editor on its lines
    assert lines(app) == []  # though showing the screen saved the document
    assert app.graph.window == DEFAULT_WINDOW
    assert value(app, "y1(3)") == "y1(3)"  # the application's own y1 is away
    asyncio.run(app._define_graph("y1", "x+5"))
    app.graph.window = Window(0, 4, 0, 10)
    assert value(app, "y1(3)") == "8"
    assert app.close_topmost()  # Back
    tasks(app)
    assert app.app_name == EACT_APP
    assert value(app, "y1(3)") == "9"
    assert lines(app) == [("y1", "x^2")]
    assert app.graph.window == Window(-2, 2, -1, 9)
    assert app.graph.picture  # drawn, as it was
    asyncio.run(app.eact.open_strip(0))
    assert lines(app) == [("y1", "x+5")]
    assert app.graph.window == Window(0, 4, 0, 10)


def test_each_graph_strip_has_its_own_work_even_when_opened_at_once() -> None:
    app = with_graphs()
    asyncio.run(app.eact.open_strip(1))
    assert app.editor_focused
    asyncio.run(app._define_graph("y1", "2x"))
    app.tap_tool("Close the strip")
    asyncio.run(app.eact.open_strip(0))  # before the application has its own back
    tasks(app)
    assert lines(app) == []
    app.show_app("main")  # any way out of the strip
    tasks(app)
    assert lines(app) == [("y1", "x^2")]
    assert [line["expression"] for line in app.eact.page.rows[1].data["functions"]] == ["2x"]


def test_a_document_saved_with_a_graph_strip_open_has_both() -> None:
    app = with_graphs()
    asyncio.run(app.eact.open_strip(0))
    asyncio.run(app._define_graph("y1", "x+5"))
    kept = document.loads(app.dump_document())
    assert [line.expression for line in kept.graphs] == ["x^2"]
    assert kept.window == (-2, 2, -1, 9)
    asyncio.run(app._open(kept))  # over the strip open
    tasks(app)
    assert lines(app) == [("y1", "x^2")]
    assert app.graph_strip.row is None
    app.show_app(EACT_APP)
    asyncio.run(app.eact.open_strip(0))
    assert lines(app) == [("y1", "x+5")]


def test_a_sequence_a_sheet_and_a_loan_can_be_strips() -> None:
    rows: list[dict[str, object]] = [
        {"kind": "strip", "app": name} for name in ("sequence", "spreadsheet", "financial")
    ]
    app = opened(*rows)
    asyncio.run(app.eact.open_strip(1))
    strip = app.eact.strip
    assert isinstance(strip, SpreadsheetView)
    assert strip is not app.sheet
    asyncio.run(strip.load({"cells": {"A1": {"entry": "3"}, "A2": {"entry": "=A1^2"}}}))
    app.close_topmost()
    assert app.sheet.sheet.cells == {}
    asyncio.run(app.eact.open_strip(1))
    assert strip.sheet.cells[0, 1].shown == "9"
