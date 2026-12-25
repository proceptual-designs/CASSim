"""The Graph Editor's Save and Open Graph Memory (FR-CPD-003, FR-DOC-001), against ClassPad
check 6 AV17."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest
from tests.devices.classpad.test_classpad_dynamic import settle
from tests.devices.classpad.test_classpad_graph_sheets import confirmed, drawn
from tests.devices.classpad.test_classpad_traced import app_with

from cassim.devices.classpad import document
from cassim.devices.classpad.ui import graph_memory
from cassim.devices.classpad.ui.app import ClassPadApp
from cassim.doc.serialize import DocumentFileError

CUBIC = ("y=", "x^3-3x", "")
CIRCLE = ("xt=", "cos(t)", "sin(t)")


def saved(name: str = "cubics") -> ClassPadApp:
    app = app_with(CUBIC, CIRCLE)
    app.cassim_action("view:handheld")
    form: Any = app.memory.open_save()
    form.set("name", name)
    form.on_press("OK")
    return app


def open_kept(app: ClassPadApp) -> None:
    form: Any = app.memory.open_open()
    form.on_press("OK")


def test_lines_are_kept_by_name_and_come_back() -> None:
    app = saved()
    app.clear_graph_editor()
    settle(app)
    app.define_graph("y1", "x^2")
    settle(app)
    open_kept(app)
    confirmed(app)  # y1=x^2 would be lost
    settle(app)
    assert app.graph.named("y1").expression == "x^3-3x"
    assert app.graph.named("y2").expression2 == "sin(t)"
    assert app.graph_rows["y1"][1].value == "x^3-3x"
    assert drawn(app) == []  # till the draw button
    app.draw_graphs()
    assert drawn(app) == ["y1", "y2"]
    assert asyncio.run(app.calculator.evaluate("y1(2)")).text == "2"


def test_a_line_not_in_the_set_is_undefined_after_it_opens() -> None:
    app = saved()
    app.define_graph("y5", "7x")
    settle(app)
    open_kept(app)
    confirmed(app)
    settle(app)
    assert app.graph.named("y5").expression == ""
    assert "7" not in asyncio.run(app.calculator.evaluate("y5(1)")).text


def test_nothing_is_asked_when_nothing_would_be_lost() -> None:
    app = saved()
    app.clear_graph_editor()
    settle(app)
    page: Any = app.page
    before = len(page.dialogs)
    open_kept(app)
    settle(app)
    assert len(page.dialogs) == before
    assert app.graph.named("y1").expression == "x^3-3x"


def test_a_name_used_before_asks_and_a_bad_one_is_refused() -> None:
    app = saved()
    app.define_graph("y1", "x^2")
    settle(app)
    form: Any = app.memory.open_save()
    form.set("name", "2 a")
    form.on_press("OK")
    assert list(app.memory.kept) == ["cubics"]
    form.set("name", "cubics")
    form.on_press("OK")
    assert app.memory.kept["cubics"][0].expression == "x^3-3x"
    confirmed(app)
    assert app.memory.kept["cubics"][0].expression == "x^2"


def test_it_says_when_there_is_nothing_to_save_or_open() -> None:
    app = app_with()
    shell: Any = app.shell
    app.graph_menu_action("save_memory")
    assert shell.notices[-1] == (graph_memory.SAVE, graph_memory.NO_LINES)
    app.graph_menu_action("open_memory")
    assert shell.notices[-1] == (graph_memory.OPEN, graph_memory.NOTHING_KEPT)


def test_a_document_keeps_the_graph_memory() -> None:
    app = saved()
    kept = document.loads(app._dump("d"))
    assert kept.memory == app.memory.kept
    other = app_with()
    asyncio.run(other._open(kept))
    assert other.memory.kept == app.memory.kept
    raw = json.loads(app._dump("d"))
    raw["graph_table"]["memory"] = {"a": [{"name": "y0"}]}
    with pytest.raises(DocumentFileError):
        document.loads(json.dumps(raw))
