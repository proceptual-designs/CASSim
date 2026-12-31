"""Graph & Table after Simon's check of the testing build (2026-12-05; SDD-16 section 5.2): the
skin's cursor keys in templates, each window's menu bar and toolbar, the axes' labels, 2D input
in the Graph Editor, a line's style and colour, and Trace keeping the cursor keys."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import flet.canvas as cv
import pytest
from tests.devices.classpad.test_classpad_2d import key, tap
from tests.devices.classpad.test_classpad_main import (
    define,
    hard,
    key_event,
    readout,
    started,
)

from cassim.devices.classpad import document
from cassim.devices.classpad.dialect import settings as basic_format
from cassim.devices.classpad.graph_table import (
    COLOURS,
    GRID_COLOUR,
    GRID_DOT_COLOUR,
    STYLES,
    GraphFormat,
)
from cassim.devices.classpad.ui.app import ClassPadApp, _graph_colours
from cassim.graph.scene import Dots, Label, Marker, Polyline, Segments


def handheld(*, line: bool = False) -> ClassPadApp:
    app = started(line=line)
    app.cassim_action("view:handheld")
    return app


def skin_arrow(app: ClassPadApp, label: str) -> Any:
    """The skin's own cursor key (the round pad between the side keys), as drawn."""
    row: Any = app.hard_row
    pad: Any = row.controls[1].content
    up, middle, down = pad.controls
    left, _, right = middle.controls
    return {"▲": up, "◀": left, "▶": right, "▼": down}[label]


def press_skin(app: ClassPadApp, *labels: str) -> None:
    page: Any = app.page
    for label in labels:
        skin_arrow(app, label).on_click(None)
        page.run_tasks()


def menu_labels(app: ClassPadApp, bar: list[Any]) -> list[str]:
    return [app.device_menus[menu] for menu in bar]


def device_bar(app: ClassPadApp) -> list[Any]:
    menu_row: Any = app.device_menu_row
    menu_bar: Any = menu_row.content.controls[0]
    return list(menu_bar.controls)


def device_tools(app: ClassPadApp) -> list[str]:
    row: Any = app.device_toolbar.content
    return [control.tooltip for control in row.controls]


def scene_labels(app: ClassPadApp) -> list[str]:
    layer = app.graph.scene(308, 184, look=app.graph_format).layer("axes")
    assert layer is not None
    names = {"x", "y", "O"}  # not the axes' numbers
    return [
        shape.text for shape in layer.shapes if isinstance(shape, Label) and shape.text in names
    ]


# ---- 1: the skin's ▶ and ▼ in a template (Simon's retry: they work; kept as a test) -----------


def test_the_skins_cursor_keys_walk_a_templates_boxes() -> None:
    """FR-CPD-004, FR-CALC-004: the handheld skin's ▼ goes to a fraction's denominator and ▶
    leaves a root, as the computer's arrows do (ClassPad check 2, K2, K7)."""
    app = handheld()
    tap(app, "■/■", "1")
    press_skin(app, "▼")
    tap(app, "2")
    assert app.entry_text() == "((1)/(2))"
    tap(app, "Clear", "√■", "4")
    press_skin(app, "▶")
    tap(app, "+", "1")
    assert app.entry_text() == "√(4)+1"


# ---- 2: each window's menus and buttons (FR-DEV-008) -----------------------------------------


def test_each_graph_and_table_window_has_its_own_menus_and_buttons() -> None:
    """FR-DEV-008, FR-CPD-003: `⚙ File Edit Type ◆` over the Graph Editor, `⚙ Edit Zoom
    Analysis ◆` over the graph and `⚙ Edit T-Fact Graph ◆` over the table (check 2
    screenshots; user's guide pp. 95-96), on the device's bar and in Computer view's."""
    app = handheld()
    app.show_app("graph")
    assert app.active_window == "editor"
    assert menu_labels(app, device_bar(app)[1:]) == ["File", "Edit", "Type", "◆"]
    assert device_tools(app) == [
        "Draw",
        "Summary table",
        "Table",
        "y=Type",
        "Graph types",  # the ▼ beside y= (check 3, O7)
        "View Window",
        "Table input",
    ]
    define(app, "y1", "x^2")
    app.tap_tool("Draw")
    assert app.active_window == "graph"
    assert menu_labels(app, device_bar(app)[1:]) == ["Edit", "Zoom", "Analysis", "◆"]
    tools = device_tools(app)
    assert tools[:4] == ["Graph Editor", "Dynamic Graph", "Table", "View Window"]
    assert tools[-1] == "More buttons"  # ▶: the second page
    app._turn_toolbar()
    assert device_tools(app)[:7] == [
        "Root", "Max", "Min", "Table input", "Summary table", "Zoom in",
        "Zoom out",
    ]  # check 3, O6  # fmt: skip
    app._turn_toolbar()
    app.tap_tool("Table")
    assert app.active_window == "table"
    assert menu_labels(app, device_bar(app)[1:]) == ["Edit", "T-Fact", "Graph", "◆"]
    app.tap_tool("Graph Editor")
    assert app.active_window == "editor"
    app.cassim_action("view:computer")
    bar: Any = app.computer_bar.controls
    assert bar[:3] == [app.cassim_menu, app.doc_menu, app.settings_menu]
    assert menu_labels(app, bar[3:]) == ["File", "Edit", "Type", "◆"]


def test_the_graph_editors_type_menu_changes_the_line_type() -> None:
    app = started()
    app.show_app("graph")
    type_menu: Any = app.window_menus["editor"][2]
    items = {item.content: item for item in type_menu.controls}
    assert not items["y=Type"].disabled
    assert not items["r=Type"].disabled
    items["r=Type"].on_click(None)
    assert app.graph_kind == "r="
    assert not items["ShadeType"].disabled
    inequality = items["Inequality"]
    assert [i.content for i in inequality.controls][:4] == ["y>Type", "y<Type", "y≥Type", "y≤Type"]


def test_clear_all_and_redraw_from_the_windows_menus() -> None:
    app = started()
    app.show_app("graph")
    define(app, "y1", "x^2")
    app.start_trace()
    app.graph_menu_action("redraw")  # ◆ ▸ ReDraw: the graph drawn again, the answer gone
    assert app.analysis is None
    app.graph_menu_action("clear_editor")
    page: Any = app.page
    page.dialogs[-1].actions[-1].on_click(None)  # OK
    page.run_tasks()
    assert app.graph.named("y1").expression == ""
    assert app.graph_rows["y1"][1].value == ""


# ---- 3: the axes' names (Graph Format's Labels) -----------------------------------------------


def test_the_axes_are_named_and_graph_format_turns_the_names_off() -> None:
    """FR-GRAPH-002: `x`, `y` and `O`, as the device draws them with Graph Format's Labels on
    (its default; user's guide p. 36). Off, they go, and a document keeps the setting."""
    app = started()
    assert scene_labels(app) == ["x", "y", "O"]
    dialog: Any = app.open_graph_format()
    content: Any = dialog.content
    content.controls[3].value = False  # after Axes, Grid and Inequality Plot, as on the device
    ok: Any = dialog.actions[-1]
    ok.on_click(None)
    assert not app.graph_format.labels
    assert scene_labels(app) == []
    kept = document.loads(app._dump("T"))
    assert kept.labels is False
    app.graph_format = GraphFormat()
    asyncio.run(app._open(kept))
    assert not app.graph_format.labels


def test_the_axes_have_numbers_and_grid_lines_until_graph_format_turns_them_off() -> None:
    """Check 3, O14: the device starts with Axes Number (each scale mark's value: −7 to 7
    along x and −4 to 4 along y in the default window) and Grid Line; Graph Format changes
    them, and a document keeps them."""
    app = started()
    layer = app.graph.scene(308, 184, look=app.graph_format).layer("axes")
    assert layer is not None
    numbers = [s.text for s in layer.shapes if isinstance(s, Label) and s.text not in "xyO"]
    assert numbers[:3] == ["−7", "−6", "−5"]
    assert "7" in numbers
    assert "4" in numbers
    assert "−4" in numbers
    grid = [s for s in layer.shapes if isinstance(s, Segments) and s.stroke.colour == GRID_COLOUR]
    assert grid
    dialog: Any = app.open_graph_format()
    content: Any = dialog.content
    content.controls[0].value = "on"
    content.controls[1].value = "off"
    dialog.actions[-1].on_click(None)
    assert app.graph_format == GraphFormat(True, "on", "off")
    layer = app.graph.scene(308, 184, look=app.graph_format).layer("axes")
    assert layer is not None
    assert [s.text for s in layer.shapes if isinstance(s, Label)] == ["x", "y", "O"]
    assert not [s for s in layer.shapes if isinstance(s, Dots) or s == grid[0]]
    kept = document.loads(app._dump("T"))
    assert kept.graph_format == GraphFormat(True, "on", "off")
    assert document.loads(document.dumps("T", app.calculator.settings, [])).graph_format == (
        GraphFormat()
    )


def test_minus_one_has_no_number_and_the_origin_a_bold_o() -> None:
    """Check 4, P13 (FR-GRAPH-002): with Axes Number, −1 is left out on both axes and the origin
    shows one bold `O` below-left (no 0 on either axis); the grid is cyan, lines about 2 dots
    wide, and Grid On draws 2×2 square dots at each lattice point."""
    app = started()
    layer = app.graph.scene(308, 184, look=app.graph_format).layer("axes")
    assert layer is not None
    labels = [s for s in layer.shapes if isinstance(s, Label)]
    numbers = [s.text for s in labels if s.text not in "xyO"]
    assert "−1" not in numbers
    assert "0" not in numbers
    assert numbers.count("1") == 2  # 1 on each axis
    assert numbers.count("−2") == 2
    (origin,) = [s for s in labels if s.text == "O"]
    assert origin.bold
    (lines,) = [
        s for s in layer.shapes if isinstance(s, Segments) and s.stroke.colour == GRID_COLOUR
    ]
    assert lines.stroke.width == 1
    colours = _graph_colours(app.theme)
    faint = colours[GRID_COLOUR]  # the lines' cyan is faint, the small dots' is not
    assert faint.startswith(app.theme.graph_cyan)
    assert faint != colours[GRID_DOT_COLOUR] == app.theme.graph_cyan
    look = GraphFormat(True, "number", "on")
    layer = app.graph.scene(308, 184, look=look).layer("axes")
    assert layer is not None
    (dots,) = [s for s in layer.shapes if isinstance(s, Dots)]
    assert (dots.colour, dots.size, dots.marker) == (GRID_DOT_COLOUR, 2, Marker.SQUARE)
    assert len(dots.points) == 15 * 9  # x −7 to 7, y −4 to 4


def test_with_the_y_axis_off_screen_y_stays_at_the_nearer_edge() -> None:
    """Check 3, O15 and N9: x from 1 to 5 keeps `y` at the top left, no `O`; x from -770 to
    -154 puts it at the top right."""
    app = started()
    app.graph.window = app.graph.window.__class__(1, 5, -2, 2)  # x from 1: no y axis
    assert scene_labels(app) == ["x", "y"]
    axes = app.graph.scene(300, 200).layer("axes")
    assert axes is not None
    (y,) = [s for s in axes.shapes if isinstance(s, Label) and s.text == "y"]
    assert y.x < 20
    app.graph.window = app.graph.window.__class__(-770, -154, -2, 2)
    axes = app.graph.scene(300, 200).layer("axes")
    assert axes is not None
    (y,) = [s for s in axes.shapes if isinstance(s, Label) and s.text == "y"]
    assert y.x > 280


# ---- 4: 2D input in the Graph Editor (ClassPad check 2, K13) ----------------------------------


def test_the_graph_editors_line_takes_templates_and_is_drawn_as_maths() -> None:
    """FR-CALC-004: with template input the Graph Editor's selected line is the same 2D editor
    as Main's: a fraction's ▼, a power's exponent, and EXE stores and draws it."""
    app = started(line=False)
    app.show_app("graph")
    tap(app, "■/■", "1", "▼", "x")
    assert app.field.value == "((1)/(x))"
    tap(app, "EXE")
    page: Any = app.page
    page.run_tasks()
    function = app.graph.named("y1")
    assert function.expression == "((1)/(x))"
    assert function.compiled is not None
    assert app.graph_line == "y2"
    tap(app, "x", "■^■", "2")
    assert app.field.value == "x^(2)"
    tap(app, "EXE")
    page.run_tasks()
    assert app._expression_shown("y2") == "x^2"
    # y1 is drawn as maths (a canvas), a tap on it selects it and brings back its templates
    holder: Any = app.graph_holders["y1"]
    assert isinstance(holder.content.controls[0], cv.Canvas)
    holder.on_click(None)
    assert app.graph_line == "y1"
    assert app.graph_2d.text() == "((1)/(x))"


def test_the_computers_keys_type_into_the_graph_editors_2d_line() -> None:
    app = started(line=False)
    app.show_app("graph")
    key(app, "x", "-", "1", "Enter")
    assert app.graph.named("y1").expression == "x-1"
    assert app.graph_line == "y2"
    key(app, "Arrow Up")
    assert app.graph_line == "y1"
    key(app, "2")  # no `ans` in the Graph Editor
    assert app.field.value == "x-12"


def test_a_typed_line_is_stored_as_typed_and_line_input_keeps_text_fields() -> None:
    app = started(line=False)
    app.show_app("graph")
    app.set_entry_text("x^3-3x")  # a lesson's Show me
    tap(app, "EXE")
    page: Any = app.page
    page.run_tasks()
    assert app.graph.named("y1").expression == "x^3-3x"
    tap(app, "Line")
    holder: Any = app.graph_holders["y2"]
    assert holder.content is app.graph_rows["y2"][1]  # a text field again


# ---- 5: a line's style and colour (user's guide p. 98) -----------------------------------------


def test_style_settings_sets_a_lines_type_and_colour_and_the_graph_draws_it() -> None:
    """FR-GRAPH-008: the style area beside a line opens Style Settings (Graph Plot, Line
    Color); the graph is drawn in the chosen style, and a document keeps it."""
    app = started()
    define(app, "y1", "x^2")
    assert app.graph_styles["y1"].content is not None  # a line with an expression has one
    assert app.graph_styles["y2"].content is None
    dialog: Any = app.open_style("y1")
    character, plot, colour, area = dialog.content.controls
    assert (character.disabled, area.disabled) == (True, True)  # greyed (check 3, O1)
    assert [o.key for o in plot.options] == [
        "Normal", "Thick", "Broken Thick", "Dot Plot Type", "Thin",
    ] == list(STYLES)  # check 3, O2  # fmt: skip
    assert [o.key for o in colour.options] == [*COLOURS, "White", "Auto", "Clear"]
    assert [o.disabled for o in colour.options][-3:] == [True, True, True]
    assert (plot.value, colour.value) == ("Normal", "Blue")
    plot.value, colour.value = "Thick", "Red"
    ok: Any = dialog.actions[-1]
    ok.on_click(None)
    function = app.graph.named("y1")
    assert (function.style, function.colour) == ("Thick", "Red")
    curves = app.graph.scene(300, 200).layer("curves")
    assert curves is not None
    stroke = next(s for s in curves.shapes if isinstance(s, Polyline)).stroke
    assert (stroke.colour, stroke.width) == ("curve2", 4.0)
    kept = document.loads(app._dump("T"))
    assert (kept.graphs[0].style, kept.graphs[0].colour) == ("Thick", "Red")
    app.set_style("y1", "Broken Thick", "Blue")  # its place's colour: kept as none
    assert function.colour == ""
    curves = app.graph.scene(300, 200).layer("curves")
    assert curves is not None
    stroke = next(s for s in curves.shapes if isinstance(s, Polyline)).stroke
    assert stroke.dashed


def test_a_damaged_style_is_refused() -> None:
    text = document.dumps(
        "T", basic_format.default_settings(), [], [document.Graph("y1", "x", style="Wavy")]
    )
    with pytest.raises(document.DocumentFileError, match="Graph Editor"):
        document.loads(text)


# ---- 6: Trace keeps the cursor keys (Simon, 2026-12-05) ------------------------------------------


def test_trace_keeps_the_arrow_keys_when_a_menu_gives_the_focus_back() -> None:
    """FR-GRAPH-002: Trace from the Analysis menu, then the menu gives the focus back to the
    Graph Editor's line: ◀ and ▶ (the computer's and the skin's) still move the trace point
    and Trace stays on; ▲ ▼ change graph."""
    app = handheld(line=True)
    app.show_app("graph")
    define(app, "y1", "x^2")
    define(app, "y2", "x")
    app.start_trace()
    app._graph_focused("y1")  # the focus back in y1's field
    assert app.analysis is not None
    app.on_key(key_event("Arrow Right"))
    press_skin(app, "▶", "▶")
    assert readout(app) == "xc=0.3   yc=0.09"
    press_skin(app, "◀")
    assert readout(app) == "xc=0.2   yc=0.04"
    press_skin(app, "▼")
    assert app.analysis is not None
    assert app.analysis.name == "y2"
    assert readout(app) == "xc=0.2   yc=0.2"
    app.press(hard("▲"))
    assert app.analysis.name == "y1"
    assert app.active_window == "graph"


def test_a_tap_on_the_graph_makes_it_the_active_window() -> None:
    app = started()
    app.show_app("graph")
    assert app.active_window == "editor"
    app._graph_tap(SimpleNamespace(local_position=None))  # ty: ignore[invalid-argument-type]
    assert app.active_window == "graph"


def _arrows_keep_the_graph(app: ClassPadApp) -> list[str]:
    """Press the computer's and the skin's arrows several times, after a closing menu gave the
    focus back to a Graph Editor line; the graph keeps the window. The readouts seen."""
    app._graph_focused(app.graph_line)  # what a menu closing does (Simon, 2026-12-05)
    line = app.graph_line
    seen = []
    for press in ("Arrow Right", "Arrow Right", "Arrow Left", "▶", "▶", "◀", "▼", "▲"):
        if press.startswith("Arrow"):
            app.on_key(key_event(press))
        else:
            press_skin(app, press)
        assert app.analysis is not None
        assert app.analysis.active, press
        assert app.active_window == "graph", press
        assert not app.editor_focused
        assert app.graph_line in (line, app.analysis.name)
        seen.append(readout(app))
    return seen


@pytest.mark.parametrize(
    ("item", "graphs"),
    [
        ("root", ("x^3-3x",)),
        ("min", ("x^3-3x",)),
        ("max", ("x^3-3x",)),
        ("y_intercept", ("x^2-1",)),
        ("inflection", ("x^3-3x",)),
        ("intersection", ("x^2", "x+2")),
    ],
)
def test_g_solves_answers_keep_the_arrow_keys(item: str, graphs: tuple[str, ...]) -> None:
    """FR-GRAPH-003: after a G-Solve answer ◀ ▶ step through the answers and ▲ ▼ change
    graph, a couple of presses or many, and the Graph Editor never takes the keys (Simon,
    2026-12-05: "using the arrows goes back to the function input after a couple of taps")."""
    app = handheld(line=True)
    app.show_app("graph")
    for n, expression in enumerate(graphs, start=1):
        define(app, f"y{n}", expression)
    app.show_graph()
    app.start_gsolve(item)
    assert app.analysis is not None
    if app.analysis.action == "pick":
        app.press(hard("EXE"))
    seen = _arrows_keep_the_graph(app)
    assert all(seen)
    if item in ("root", "intersection"):
        assert len(set(seen)) > 1  # ◀ ▶ went to another answer


def test_trace_and_the_integrals_pointer_keep_the_arrow_keys() -> None:
    app = handheld(line=True)
    app.show_app("graph")
    define(app, "y1", "x^2")
    define(app, "y2", "x")
    app.start_trace()
    seen = _arrows_keep_the_graph(app)
    assert seen[0] != seen[1]  # ▶ moved the pointer
    app.press(hard("Esc"))
    app.start_gsolve("integral")
    app.press(hard("EXE"))  # y1 picked: ∫dx's pointer for Lower
    _arrows_keep_the_graph(app)
    app.press(hard("EXE"))  # Lower fixed
    app.press(hard("▶"))
    app.press(hard("EXE"))  # Upper: the answer
    assert app.analysis is not None
    assert app.analysis.found
    _arrows_keep_the_graph(app)


def test_the_arrows_on_the_graph_with_nothing_on_it_pan_and_leave_the_graph_editor_alone() -> None:
    """A G-Solve that finds nothing ends; the arrows then pan the view (check 3, O19), and the
    Graph Editor's line stays as it was."""
    app = handheld(line=True)
    app.show_app("graph")
    define(app, "y1", "x^2+1")
    app.show_graph()
    app.start_gsolve("root")
    page: Any = app.page
    page.pop_dialog()  # ERROR! Not Found
    assert app.analysis is None
    line = app.graph_line
    window = app.graph.window
    press_skin(app, "◀")
    assert app.graph.window.x_min == pytest.approx(window.x_min - 1)  # a scale mark left
    press_skin(app, "▶", "▲")
    assert app.graph.window.y_max == pytest.approx(window.y_max + 1)
    press_skin(app, "▼")
    app.on_key(key_event("Arrow Up"))
    assert app.graph.window.y_min == pytest.approx(window.y_min + 1)
    assert app.graph_line == line
    assert app.active_window == "graph"
