"""Graph & Table after ClassPad emulator check 3, part O, and the tutorials check (CT17, CT19,
CT20): EXE stores a line but does not draw it, the windows' menus and buttons, and the graph
window's Clear All (SDD-16 section 5)."""

from __future__ import annotations

from typing import Any

from tests.devices.classpad.test_classpad_main import define, event, hard, started

from cassim.devices.classpad import document, menus
from cassim.devices.classpad.ui.app import ClassPadApp
from cassim.graph.sampling import Window


def curves(app: ClassPadApp) -> tuple[Any, ...]:
    layer = app.graph.scene(300, 200).layer("curves")
    assert layer is not None
    return layer.shapes


def typed_line(app: ClassPadApp, *labels: str) -> None:
    for label in labels:
        app.press(hard(label))
    app.press(hard("EXE"))
    page: Any = app.page
    page.run_tasks()


def test_exe_stores_a_line_and_the_draw_button_draws_it() -> None:
    """Check 3, O16; tutorials check CT17 and CT26: EXE stores, ticks and selects the next line
    but does not draw; View Window's OK draws the axes but not the line; the draw button does."""
    app = started()
    app.show_app("graph")
    typed_line(app, "x", "^", "2")
    function = app.graph.named("y1")
    assert function.compiled is not None
    assert function.checked
    assert app.graph_line == "y2"
    assert not curves(app)
    app._use_view_window(Window(-5, 5, -5, 10), app.graph.scales, app.graph.theta)
    assert app.graph.window == Window(-5, 5, -5, 10)
    assert not curves(app)
    app.tap_tool("Draw")
    assert curves(app)
    assert app.active_window == menus.GRAPH_WINDOW


def test_a_tap_on_the_graph_makes_it_active_and_draws() -> None:
    """Tutorials check CT19: y2 entered with EXE is drawn when the graph pane is tapped."""
    app = started()
    define(app, "y1", "x^2-2")
    app.show_app("graph")
    app._graph_focus("y2")
    typed_line(app, "x")
    assert [name for name, _ in app.graph.shown()] == ["y1"]
    app._graph_tap(event(local_position=None))
    assert [name for name, _ in app.graph.shown()] == ["y1", "y2"]


def test_the_windows_edit_menus_and_the_graphs_diamond_menu() -> None:
    """Check 3, O10 and O12: no Undo/Redo, Select All in all three windows; no Built-In in the
    graph window's ◆ menu."""
    for window in (menus.EDITOR_WINDOW, menus.GRAPH_WINDOW, menus.TABLE_WINDOW):
        edit = dict(menus.GRAPH_MENUS[window])["Edit"]
        assert [choice.label for choice in edit] == [
            "Cut", "Copy", "Paste", "Select All", "Clear All",
        ]  # fmt: skip
    diamond = dict(menus.GRAPH_MENUS[menus.GRAPH_WINDOW])[menus.MORE]
    assert "Built-In" not in [choice.label for choice in diamond]
    editor = dict(menus.GRAPH_MENUS[menus.EDITOR_WINDOW])[menus.MORE]
    assert "Built-In" in [choice.label for choice in editor]


def test_the_graphs_clear_all_asks_and_wipes_the_graphs_till_the_next_draw() -> None:
    """Check 3, O11: `Are you sure?`, then the graphs and sketches go; the editor keeps its
    lines."""
    app = started()
    define(app, "y1", "x^2")
    app.show_graph()
    app.graph_menu_action("clear_graph")
    page: Any = app.page
    dialog = page.dialogs[-1]
    assert (dialog.title.value, dialog.content.value) == ("Clear All", "Are you sure?")
    dialog.actions[-1].on_click(None)  # OK
    assert not curves(app)
    assert app.graph.named("y1").expression == "x^2"
    app.graph_menu_action("redraw")
    assert curves(app)


def test_exe_during_trace_leaves_the_point_and_its_label() -> None:
    """Check 3, N3: EXE fixes the traced point, `(0.1,0.01)` above it, and Trace goes on."""
    app = started()
    define(app, "y1", "x^2")
    app.start_trace()
    app.press(hard("▶"))
    app.press(hard("EXE"))
    (fixed,) = app.sketches
    assert (fixed.kind, fixed.text) == ("fixed", "(0.1,0.01)")
    assert app.analysis is not None
    assert app.analysis.action == "trace"
    layer = app._sketch_layer(300, 200)
    assert any(getattr(shape, "text", "") == "(0.1,0.01)" for shape in layer.shapes)


def test_a_document_with_the_old_dot_style_opens() -> None:
    """Check 3, O2: `Dot` is now `Dot Plot Type`; a document saved before keeps its dots."""
    app = started()
    define(app, "y1", "x")
    app.set_style("y1", "Dot Plot Type", "Red")
    text = app._dump("T").replace("Dot Plot Type", "Dot")
    kept = document.loads(text)
    assert kept.graphs[0].style == "Dot Plot Type"


def test_the_editors_arrow_beside_y_opens_the_palette_of_line_types() -> None:
    """Check 3, O7: `y=` on a y= line shows nothing; the ▼ beside it opens a palette of the 13
    types, three to a row; CASSim draws y=, r=, x= and the y inequalities (check 4, P12), so
    the x inequalities, xt= and y◆ are greyed."""
    app = started()
    app.cassim_action("view:handheld")
    app.show_app("graph")
    app._graph_focus("y1")
    assert app.active_window == menus.EDITOR_WINDOW
    app.choose_graph_type("y=")
    assert not app.type_palette.visible
    app.toggle_type_palette()
    assert app.type_palette.visible
    rows = app.type_palette.content.controls
    names = [cell.content.value for row in rows for cell in row.controls]
    assert names == list(menus.GRAPH_TYPES)
    assert names[:4] == ["y=", "y>", "x>", "xt="]
    enabled = [cell.content.value for row in rows for cell in row.controls if cell.on_click]
    assert enabled == ["y=", "y>", "y<", "r=", "y≥", "x=", "y≤"]
    app.choose_graph_type("x>")  # greyed: nothing
    assert app.type_palette.visible
    app.choose_graph_type("y=")
    assert not app.type_palette.visible
