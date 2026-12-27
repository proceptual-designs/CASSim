"""The Sequence application's cobweb diagram, and Table to List (UG 6-2; ClassPad check 6 AX8,
AX9 and AV15). FR-SEQ is the Nspire's: these are the ClassPad's equivalents (FR-CPD-003)."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from tests.devices.classpad.test_classpad_main import define, started
from tests.devices.classpad.test_classpad_statistics import run

from cassim.devices.classpad import cobweb
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad import sequence_editor as model
from cassim.devices.classpad import statistics as stats
from cassim.devices.classpad.ui.app import SEQ_APP, ClassPadApp
from cassim.devices.classpad.ui.sequence_view import FORMULA
from cassim.graph.scene import Label, Polyline


def with_sequence(
    formula: str = "0.5aₙ+2", first: str = "1", *, handheld: bool = True
) -> ClassPadApp:
    app = started()
    app.show_app(SEQ_APP)
    if handheld:
        app.cassim_action("view:handheld")
    assert asyncio.run(app.seq.store(model.RECURSIVE, 0, FORMULA, formula))
    assert asyncio.run(app.seq.store(model.RECURSIVE, 0, 0, first))
    return app


def test_each_exe_draws_one_stroke_as_the_emulator_does() -> None:
    """AX8: aₙ₊₁ = 0.5aₙ + 2 from 1; after six strokes, (3.625, 3.625)."""
    app = with_sequence()
    app.seq.draw_cobweb()
    diagram = app.seq.cobweb
    assert diagram is not None
    assert diagram.path() == [(1, 0)]
    for _ in range(6):
        app.seq.press(kb.Key("EXE", action=kb.EXE))
    assert diagram.path() == [
        (1, 0), (1, 2.5), (2.5, 2.5), (2.5, 3.25), (3.25, 3.25), (3.25, 3.625), (3.625, 3.625),
    ]  # fmt: skip
    window = app.seq.graph.window
    layer = diagram.scene(window, app.seq.graph.scales, 300, 200, 12).layer("curves")
    assert layer is not None
    words = [shape.text for shape in layer.shapes if isinstance(shape, Label)]
    assert words == ["xc=3.625", "yc=3.625"]
    lines = [shape for shape in layer.shapes if isinstance(shape, Polyline)]
    lowest = max(y for line in lines for _, y in line.points)
    assert all(s.y >= lowest for s in layer.shapes if isinstance(s, Label))  # under the graph
    assert app.seq.graph.window == model.DEFAULT_WINDOW  # as it stands
    app.seq.press(kb.Key("Esc", action=kb.ESC))
    assert not app.seq.graph_on
    assert app.seq.cobweb is None


def test_the_step_button_enter_and_zoom_auto() -> None:
    app = with_sequence(handheld=False)
    assert "Next step" not in [tool.label for tool in app.seq.tools()]
    app.seq.draw_cobweb()
    assert app.seq.tools()[0].label == "Next step"
    app.seq.computer_key("Enter")
    app.seq.next_stroke()
    assert app.seq.cobweb is not None
    assert app.seq.cobweb.strokes == 2
    app.seq.zoom_auto()
    window = app.seq.graph.window
    assert window.x_min < 1
    assert window.x_max > 3.625
    assert window.y_min < 0
    app.seq.draw_graph(model.CONNECT)  # the terms' graph takes its place
    assert app.seq.cobweb is None


@pytest.mark.parametrize("handheld", [True, False])
def test_every_ticked_line_is_drawn_and_down_goes_to_the_next(handheld: bool) -> None:
    """Check 7, BD1: bₙ₊₁ from its own first term."""
    app = with_sequence(handheld=handheld)
    assert asyncio.run(app.seq.store(model.RECURSIVE, 1, FORMULA, "2bₙ"))
    assert asyncio.run(app.seq.store(model.RECURSIVE, 1, 0, "0.5"))
    app.seq.draw_cobweb()
    first, second = app.seq.cobwebs
    assert app.seq.cobweb is first
    app.seq.next_stroke()
    if handheld:
        app.seq.press(kb.Key("▼", action=kb.DOWN))
    else:
        app.seq.computer_key("Arrow Down")
    assert app.seq.cobweb is second
    app.seq.next_stroke()
    assert (first.strokes, second.path()) == (1, [(0.5, 0), (0.5, 1)])
    alone = first.scene(app.seq.graph.window, app.seq.graph.scales, 300, 200, 12)
    both = first.scene(app.seq.graph.window, app.seq.graph.scales, 300, 200, 12, [second])
    counts = [
        sum(isinstance(s, Polyline) for s in layer.shapes)
        for layer in (alone.layer("curves"), both.layer("curves"))
        if layer is not None
    ]
    assert counts[1] == counts[0] + 2  # its curve and its stroke
    assert "Next sequence" in [tool.label for tool in app.seq.tools()]
    app.seq.next_cobweb()
    assert app.seq.cobweb is first


def test_a_cobweb_stops_where_there_is_no_next_term() -> None:
    app = with_sequence("√(aₙ-1)", "2")
    app.seq.draw_cobweb()
    diagram = app.seq.cobweb
    assert diagram is not None
    for _ in range(9):
        diagram.advance()
    assert diagram.path() == [(2, 0), (2, 1), (1, 1), (1, 0), (0, 0)]  # then √(-1)
    assert diagram.strokes == 4


@pytest.mark.parametrize("formula", ["aₙ+n", "aₙ+bₙ", "aₙ+x"])
def test_a_formula_in_anything_but_its_own_term_is_refused(formula: str) -> None:
    app = with_sequence(formula)
    with pytest.raises(ValueError, match=model.BAD_TERM):
        cobweb.cobwebs_of(app.seq.editor)
    app.seq.draw_cobweb()
    assert not app.seq.graph_on


def test_the_other_messages() -> None:
    editor = model.SequenceEditor()
    with pytest.raises(ValueError, match=model.NO_SEQUENCES):
        cobweb.cobwebs_of(editor)
    app = with_sequence()
    app.seq.editor.kind = model.KINDS[2]
    with pytest.raises(ValueError, match="one term"):
        cobweb.cobwebs_of(app.seq.editor)


# ---- Table to List ----------------------------------------------------------------------------


def _items(app: ClassPadApp, name: str) -> list[str] | None:
    result = asyncio.run(app.calculator.evaluate(name, keep_ans=True))
    return stats.items_of(result.full or result.text)


def test_table_to_list_stores_the_cursors_column() -> None:
    app = with_sequence()
    app.seq.menu("table_to_list")  # no table yet: nothing opens
    assert app.screen_form is None
    app.seq.make_table()
    app.seq.cursor.column = 1
    app.seq.menu("table_to_list")
    form: Any = app.screen_form
    form.set("name", "2x")
    form.on_press("OK")
    assert form.problems
    form.set("name", "terms")
    form.on_press("OK")
    run(app)
    items = _items(app, "terms")
    assert items is not None
    assert [float(item) for item in items] == [2.5, 3.25, 3.625, 3.8125, 3.90625]


def test_an_undefined_cell_keeps_its_place_in_the_list() -> None:
    """ClassPad check 7, BD2"""
    app = with_sequence()
    app.open_save_list([None, 1.0])
    form: Any = app.screen_form
    form.set("name", "d")
    form.on_press("OK")
    run(app)
    assert _items(app, "d") == ["Undefined", "1"]


def test_graph_and_tables_table_to_list() -> None:
    app = started()
    define(app, "y1", "x^2")
    app.show_table()
    app.table_cursor.column = 1
    app.graph_menu_action("table_to_list")
    page: Any = app.page
    dialog = page.dialogs[-1]
    box = next(b for b in dialog.content.controls if hasattr(b, "label"))
    box.value = "sq"
    dialog.actions[-1].on_click(None)
    run(app)
    items = _items(app, "sq")
    assert items is not None
    assert [float(item) for item in items] == [1, 4, 9, 16, 25]


def test_numbers_keep_their_digits() -> None:
    assert stats.number_texts([3.0, 0.1, 1.5e-7, 1 / 3, 1e20]) == [
        "3", "0.1", "1.5ᴇ-7", "0.3333333333333333", "1ᴇ20",
    ]  # fmt: skip
