"""The Graphs page's Actions: Attributes, Text, Coordinates and Equations, Calculate, Hide/Show,
Delete all, Select Region, and dragging points, text, labels and curves (emulator check 6, run 7:
R7-B2, R7-B8, R7-B9 and R7-B10; run 8: R8-B2 to R8-B7 and R8-FU-3).

Requirements: FR-GRAPH-008.
"""

from __future__ import annotations

import json
import math

import pytest

from cassim.core.session import Session
from cassim.device.engine import EngineCore, RemoteSession, graph_calc_op, store_op
from cassim.device.keys import Binding
from cassim.devices.nspire.pages import (
    graph_actions,
    graph_analyze,
    graph_context,
    graph_drag,
    graph_pick,
    graph_tools,
)
from cassim.devices.nspire.pages import graphs as graphs_page
from cassim.devices.nspire.pages.graph_analyze import AnalysisObject
from cassim.devices.nspire.pages.graphs import Graphs, dump_graphs
from cassim.devices.nspire.ui.state import AppState
from cassim.graph.sampling import Window
from cassim.graph.scene import Box, Dots, Fill, Label, Polyline


def graphs_with(*expressions: str) -> Graphs:
    graphs = Graphs(Session())
    for index, expression in enumerate(expressions):
        graphs.submit(index, expression)
    graphs.window = Window(-10, 10, -10, 10)
    graphs.scene(400, 400)  # the page knows its size
    return graphs


def test_a_kept_point_slides_along_its_curve() -> None:
    """A traced point that was kept can be dragged: it stays on its curve at the pointer's x.
    Worked-out points (a zero, a maximum) are not taken."""
    graphs = graphs_with("x^2")
    graphs.objects.append(AnalysisObject("point", ("f1",), (1.0,)))  # (1, 1): screen (220, 180)
    graphs.objects.append(AnalysisObject("minimum", ("f1",), (-2.0, 2.0)))  # (0, 0)
    assert graph_actions.point_at(graphs, 222, 183) == 0
    assert graph_actions.point_at(graphs, 200, 200) is None  # the minimum does not move
    graph_tools.perform(graphs, "drag_point:0,240,0")  # to x = 2
    assert graphs.objects[0] == AnalysisObject("point", ("f1",), (2.0,))
    assert graphs.functions[0].expression == "x^2"


def test_text_and_a_label_go_where_they_are_dropped_and_are_saved() -> None:
    graphs = graphs_with("x^2")
    graph_tools.perform(graphs, "text:1,2:note")
    assert graph_actions.text_at(graphs, 220, 160) == 0
    graph_tools.perform(graphs, "drag_text:0,300,100")  # screen (300, 100) is (5, 5)
    assert (graphs.texts[0].x, graphs.texts[0].y) == (5.0, 5.0)
    graph_tools.perform(graphs, "drag_label:f1,100,300")  # (-5, -5)
    assert graphs.label_places == {"f1": (-5.0, -5.0)}
    graph_tools.perform(graphs, "drag_label:f9,0,0")  # no such function
    assert set(graphs.label_places) == {"f1"}
    saved = dump_graphs(graphs)
    assert saved["label_places"] == {"f1": [-5.0, -5.0]}
    fresh = graphs_with("x^2")
    graphs_page._load_objects(fresh, {**saved, "label_places": {"f1": [-5, -5], "f2": ["a"]}})
    assert fresh.label_places == {"f1": (-5.0, -5.0)}  # a damaged place is left out
    assert (fresh.texts[0].x, fresh.texts[0].y) == (5.0, 5.0)


def test_a_kept_point_stays_where_its_function_has_a_value() -> None:
    """Dragged to where the function has no value, or off the plot, the point stays put and can
    still be dragged; before, it vanished for good (the review of PR 7)."""
    graphs = graphs_with("sqrt(x)")
    graphs.objects.append(AnalysisObject("point", ("f1",), (1.0,)))
    graph_tools.perform(graphs, "drag_point:0,100,0")  # x = -5: no square root there
    assert graphs.objects[0] == AnalysisObject("point", ("f1",), (1.0,))
    assert graph_actions.kept_points(graphs)
    graph_tools.perform(graphs, "drag_point:0,900,0")  # past the right edge: stops at it
    assert graphs.objects[0] == AnalysisObject("point", ("f1",), (10.0,))


def test_a_redefined_function_gets_its_label_back_beside_the_curve() -> None:
    graphs = graphs_with("x^2", "x")
    graph_tools.perform(graphs, "drag_label:f1,100,300")
    graph_tools.perform(graphs, "drag_label:f2,100,100")
    graphs.submit(0, "x^2")  # the same again: the label stays where it was put
    assert set(graphs.label_places) == {"f1", "f2"}
    graphs.submit(0, "x^3")
    assert set(graphs.label_places) == {"f2"}


def test_attributes_change_how_a_graph_is_drawn_and_are_saved() -> None:
    """R7-B8: thick and dashed; discrete as 25 points; the label in style 5, y=x+1 (the view
    typesets it; the scene draws no second label)."""
    graphs = graphs_with("x+1")
    values = {"weight": "2", "style": "2", "label": "5", "discrete": "0", "points": "25"}
    graph_tools.perform(graphs, f"attributes:f1:{json.dumps(values)}")
    curves = graphs.scene(400, 400).layer("curves")
    assert curves is not None
    lines = [shape for shape in curves.shapes if isinstance(shape, Polyline)]
    assert lines
    assert (lines[0].stroke.width, lines[0].stroke.dashed) == (4.5, True)
    assert not [s for s in curves.shapes if isinstance(s, Label)]
    entry = graphs.functions[0]
    assert graph_actions.label_latex(entry, graphs.attributes["f1"].label) == f"y={entry.latex}"
    values["discrete"] = "1"
    graph_tools.perform(graphs, f"attributes:f1:{json.dumps(values)}")
    curves = graphs.scene(400, 400).layer("curves")
    assert curves is not None
    (dots,) = [shape for shape in curves.shapes if isinstance(shape, Dots)]
    assert len(dots.points) == graph_actions.DEFAULT_POINTS
    saved = dump_graphs(graphs)
    assert saved["attributes"]["f1"]["discrete"] is True


def test_attributes_dialog_lists_the_devices_rows() -> None:
    graphs = graphs_with("x+1")
    wizard = graph_actions.attributes_wizard(graphs.functions[0], graph_actions.Attributes())
    assert [field.label for field in wizard.fields] == [
        "Line weight",
        "Line style",
        "Label style",
        "Continuous or discrete",
        "Number of points (discrete)",
    ]
    styles = [label for _, label in wizard.fields[2].choices]
    assert styles == ["1: f1", "2: f1(x)", "3: f1(x)=x+1", "4: y=f1(x)", "5: y=x+1"]


def test_text_coordinates_and_calculate_put_text_on_the_page() -> None:
    """R7-B10: Text places typed text; Calculate works an expression out beside it. R8-B7:
    Coordinates and Equations on a function's curve does nothing (run 7's guess, the curve's
    equation, was wrong); on a kept point it labels the coordinates."""
    graphs = graphs_with("x^2")
    graph_tools.perform(graphs, "tool:text")
    graph_tools.perform(graphs, "tap:300,100")
    assert graphs.tools.request == ("text", "5.0,5.0")
    graph_tools.perform(graphs, "text:5.0,5.0:3+4")
    graph_tools.perform(graphs, "tool:calculate")
    graph_tools.perform(graphs, "tap:300,100")
    assert [item.text for item in graphs.texts] == ["3+4", "7"]
    graph_tools.perform(graphs, "tool:coordinates")
    graph_tools.perform(graphs, "tap:200,200")  # on x² at the origin
    assert [item.text for item in graphs.texts] == ["3+4", "7"]
    graphs.objects.append(AnalysisObject("point", ("f1",), (1.0,)))  # (1, 1): screen (220, 180)
    graph_tools.perform(graphs, "tap:220,180")
    assert graphs.texts[-1].text == "(1, 1)"
    text = graphs.scene(400, 400).layer("text")
    assert text is not None
    assert [s.text for s in text.shapes if isinstance(s, Label)] == ["3+4", "7", "(1, 1)"]


def test_the_graphs_menu_has_actions_and_graph_entry_numbered_as_on_the_device() -> None:
    state = AppState()
    state.run_action("add_page", "graphs")
    menu = state._graphs_menu()
    assert menu is not None
    actions, _, entry = menu.items[:3]
    assert [(item.key, item.label, item.enabled) for item in actions.items] == [
        ("1", "Pointer", True),
        ("2", "Select", True),
        ("3", "Hide/show", True),
        ("4", "Attributes", True),
        ("5", "Set conditions", True),
        ("6", "Delete all", True),
        ("7", "Text", True),
        ("8", "Coordinates and equations", True),
        ("9", "Calculate", True),
        ("A", "Redefine", True),
        ("B", "Insert slider", True),  # D16
        ("C", "MathDraw", False),
    ]
    assert [(item.label, item.enabled) for item in actions.items[1].items] == [
        ("Region", True),
        ("Image", False),
        ("Grid", False),
    ]
    templates = entry.items[2]
    assert templates.label == "Equation templates"
    assert [(item.label, len(item.items)) for item in templates.items] == [
        ("Line", 3),
        ("Parabola", 4),
        ("Circle", 2),
        ("Ellipse", 1),
        ("Hyperbola", 2),
        ("Conic", 1),
    ]


def test_calculate_in_the_browser_goes_through_the_engine() -> None:
    """R7-B10 in the browser: the page's session is remote, so Calculate sends the text to the
    engine and places the answer when the reply comes back (it once called `eval` and failed)."""
    remote = RemoteSession(0)
    engine = EngineCore()
    graphs = Graphs(remote)
    graphs.window = Window(-10, 10, -10, 10)
    graphs.scene(400, 400)
    graph_tools.perform(graphs, "text:5.0,5.0:3+4")
    graph_tools.perform(graphs, "tool:calculate")
    graph_tools.perform(graphs, "tap:300,100")
    assert [item.text for item in graphs.texts] == ["3+4"]  # not yet: the engine is working
    sent = remote.take()
    remote.accept(sent, engine.apply(0, sent))
    graphs.update()
    assert [item.text for item in graphs.texts] == ["3+4", "7"]
    assert all(op["op"] != "graph_calc" for op in remote.journal)  # a replay leaves it out


def test_attributes_problems_show_in_the_dialog_and_a_loaded_step_is_kept() -> None:
    """A bad Number of points is reported before the dialog closes, and changing another
    attribute keeps the discrete step the document was saved with."""
    graphs = graphs_with("x^2")
    entry = graphs.functions[0]
    assert graph_actions.attributes_problems(entry, {"points": "abc"}) == [
        "Number of points must be a whole number."
    ]
    assert graph_actions.attributes_problems(entry, {"points": "5000"}) == [
        "Number of points must be from 1 to 1000."
    ]
    assert graph_actions.attributes_problems(entry, {"points": "40"}) == []
    graphs.attributes["f1"] = graph_actions.Attributes(discrete=True, step=0.5)
    graph_actions.apply_attributes(graphs, "f1", {"weight": "2", "discrete": "1", "points": "40"})
    assert graphs.attributes["f1"].step == 0.5
    assert graphs.attributes["f1"].weight == 2


def test_a_label_shows_as_soon_as_a_graph_is_entered() -> None:
    """R8-B2: `f1(x)=x²` beside the curve straight after Enter, label style 3 of 5; Attributes
    can change it (style 1 is the name alone)."""
    graphs = graphs_with("x^2")
    entry = graphs.functions[0]
    assert graph_actions.label_latex(entry, graph_actions.DEFAULT_LABEL_STYLE) == (
        rf"\mathbf{{f1}}(x)={entry.latex}"
    )
    assert graph_actions.label_latex(entry, 1) == r"\mathbf{f1}"


def test_dragged_coefficients_are_rounded_to_two_decimal_places() -> None:
    """R8-B3: 0.73, 6.82, 2.77 (a hundredth, not two significant figures); a trailing zero is
    dropped (0.4, 1.2, 1.7). Below 0.1 two significant figures (R10-N3 `+0.021`, R10-N5
    `-0.095·x`), to four places at most."""
    assert [graph_drag.shown(v) for v in (0.0213, -0.0952, 0.00001)] == ["0.021", "-0.095", "0"]
    assert [graph_drag.shown(v) for v in (0.7349, 6.8213, 0.4, 1.2, 1.70, 2.0, -0.004)] == [
        "0.73",
        "6.82",
        "0.4",
        "1.2",
        "1.7",
        "2",
        "-0.004",
    ]


def _drag(graphs: Graphs, start: tuple[float, float], end: tuple[float, float]) -> str:
    """Drag function f1's curve from graph point `start` to `end`; its new expression."""
    window, (width, height) = graphs.window, graphs.viewport_size
    x0, y0 = window.to_screen(*start, width, height)
    x1, y1 = window.to_screen(*end, width, height)
    graph_tools.perform(graphs, f"drag_curve:0,{x0!r},{y0!r},{x1!r},{y1!r}")
    return graphs.functions[0].expression


def test_a_curve_grabbed_at_a_zero_or_the_vertex_is_translated() -> None:
    """R8-B3: 2·sin(x) grabbed at the zero x = -2π and moved (0.73, 0.4) is 2·sin(x-0.73)+0.4;
    again by (0.22, 1.5) from 2·sin(x-6.82)+2.77 gives 2·sin(x-7.04)+4.27; x² grabbed at its
    vertex and moved to (2.01, -1.2) is (x-2.01)²-1.2."""
    graphs = graphs_with("2*sin(x)")
    assert _drag(graphs, (-6.28, 0), (-5.55, 0.4)) == "2*sin(x-0.73)+0.4"
    graphs.submit(0, "2*sin(x-6.82)+2.77")
    assert _drag(graphs, (6.82, 2.77), (7.04, 4.27)) == "2*sin(x-7.04)+4.27"
    graphs.submit(0, "x^2")
    assert _drag(graphs, (0, 0), (2.01, -1.2)) == "(x-2.01)^2-1.2"


def test_a_curve_grabbed_near_an_extremum_or_on_an_arm_is_stretched() -> None:
    """R8-B3: 2·sin(x) grabbed near its minimum (-7.85, -2) and let go at (-6.95, -1.7) is
    1.7·sin(1.13·x); (x-2.01)²-1.2 grabbed on its arm and pulled up is stretched about its
    vertex, 1.71·(x-2.01)²-1.2."""
    graphs = graphs_with("2*sin(x)")
    assert _drag(graphs, (-7.85, -2), (-6.95, -1.7)) == "1.7*sin(1.13*x)"
    graphs.submit(0, "(x-2.01)^2-1.2")
    assert _drag(graphs, (3.4, 0.732), (3.4, 2.1)) == "1.71*(x-2.01)^2-1.2"


def test_a_line_moves_at_its_intercept_and_turns_elsewhere_and_ln_scales() -> None:
    """R9-B3: x+1 grabbed at its y-intercept is moved (`x+0.57`), grabbed away from it is
    turned about it (`1.05·x+1`); ln(x) becomes ln(b·x) from any grab point (R9-B3, R9-FU-B3),
    so the curve goes through the drop point. ctrl+Z puts the function back (R8-B3)."""
    graphs = graphs_with("x+1")
    assert _drag(graphs, (0, 1), (1, 1.5)) == "x+0.5"
    graphs.submit(0, "x+1")
    assert _drag(graphs, (-5, -4), (-4, -3)) == "x+1"  # still on the line: no change
    assert _drag(graphs, (-5, -4), (-4, -3.2)) == "1.05*x+1"
    graphs.submit(0, "ln(x)")
    assert _drag(graphs, (1, 0), (2, 0)) == "ln(0.5*x)"
    assert graphs.undo()
    assert graphs.functions[0].expression == "ln(x)"
    assert graphs.redo()
    assert graphs.functions[0].expression == "ln(0.5*x)"
    assert _drag(graphs, (2, 0), (4, 0)) == "ln(0.25*x)"


def test_a_logarithm_changes_only_b_and_one_with_a_number_added_moves() -> None:
    """FR-GRAPH-008, R10-N4: 3·ln(x) dragged becomes 3·ln(b·x) (a kept), ln(x-1) becomes
    ln(b·x-1) (the 1 kept), each through the drop point; ln(x)+2 is translated,
    ln(x-1.09)+2.59."""
    graphs = graphs_with("3*ln(x)")
    assert _drag(graphs, (7, 3 * math.log(7)), (7, 6.6)) == "3*ln(1.29*x)"
    assert graph_drag.family("3*ln(1.29*x)") == graph_drag.Log(3, 1.29)
    graphs.submit(0, "ln(x-1)")
    assert _drag(graphs, (8, math.log(7)), (8.75, 2.45)) == "ln(1.44*x-1)"
    assert graph_drag.family("ln(1.44*x-1)") == graph_drag.Log(1, 1.44, 1)
    graphs.submit(0, "ln(x)+2")
    assert graph_drag.family("ln(x)+2") is None
    assert _drag(graphs, (1, 2), (2.09, 2.59)) == "ln(x-1.09)+2.59"


def test_a_constant_turns_away_from_its_intercept_and_moves_near_it() -> None:
    """FR-GRAPH-008, R10-N5: the constant 2 is a line with slope 0: grabbed at x = -6 and let go
    at (-5.25, 2.5) it turns about (0, 2), -0.095·x+2; grabbed at its y-intercept and moved up
    it is 2.45."""
    graphs = graphs_with("2")
    assert graph_drag.family("2") == graph_drag.Line(0, 2)
    assert _drag(graphs, (-6, 2), (-5.25, 2.5)) == "-0.095*x+2"
    graphs.submit(0, "2")
    assert _drag(graphs, (0, 2), (0, 2.45)) == "2.45"


def test_a_line_turned_flat_becomes_its_constant() -> None:
    """Batch review: x+1 turned about its y-intercept to the height y = 1 is the constant 1."""
    graphs = graphs_with("x+1")
    assert _drag(graphs, (5, 6), (5, 1)) == "1"


def test_a_context_delete_lets_a_selection_go() -> None:
    """Batch review: selections are list places, so a context menu Delete of another point lets
    them go (a selected later point would name its neighbour)."""
    state, graphs = _graphs_state("x^2")
    for x in (-3.0, 1.0, 3.0):
        graphs.objects.append(graph_analyze.AnalysisObject("point", ("f1",), (x,)))
    graphs.selected = {("point", "1")}
    state.run_action("graphs", "delete_object:0")
    assert not graphs.selected
    state.run(Binding("backspace"))
    assert [obj.bounds for obj in graphs.objects] == [(1.0,), (3.0,)]


def test_a_sine_moves_unless_grabbed_at_a_crest_and_keeps_its_bracket_number() -> None:
    """R9-B1: 2·sin(x) grabbed a quarter, half or three quarters of the way from a zero to the
    maximum is moved; within a few pixels of the maximum it is stretched (`2.52·sin(0.59·x)`).
    R9-B3: 2·sin(x-1) stretched from its maximum keeps the 1 (`2.52·sin(0.71·x-1)`), and moved
    from a zero the shifts merge (`2·sin(x-1.91)+0.58`)."""
    graphs = graphs_with("2*sin(x)")
    graphs.window = Window(-10, 10, -6.67, 6.67)
    graphs.scene(320, 214)  # the device's screen: 16 px a unit across
    for x in (0.39, 0.79, 1.18):
        graphs.submit(0, "2*sin(x)")
        assert _drag(graphs, (x, 2 * math.sin(x)), (x + 1, 2 * math.sin(x) + 0.7)).startswith(
            "2*sin(x-"
        )
    graphs.submit(0, "2*sin(x)")
    assert _drag(graphs, (math.pi / 2, 2), (2.66, 2.52)) == "2.52*sin(0.59*x)"
    graphs.submit(0, "2*sin(x-1)")
    assert _drag(graphs, (1 + math.pi / 2, 2), (3.62, 2.52)) == "2.52*sin(0.71*x-1)"
    assert graph_drag.family("2.52*sin(0.71*x-1)") == graph_drag.Sine(2.52, 0.71, 1 / 0.71, 0)
    graphs.submit(0, "2*sin(x-1)")
    assert _drag(graphs, (1 + math.pi, 0), (2 + math.pi - 0.09, 0.58)) == "2*sin(x-1.91)+0.58"


def test_a_parabola_moves_only_near_its_vertex() -> None:
    """R9-B2: x² grabbed 4 or 6 px from its vertex is moved; 8 px away (x = 0.5) it is
    stretched, about 7 px being the edge (VERTEX_REACH was 20 px)."""
    graphs = graphs_with("x^2")
    graphs.window = Window(-10, 10, -6.67, 6.67)
    graphs.scene(320, 214)
    assert _drag(graphs, (0.25, 0.0625), (1.25, 0.7)).startswith("(x-")
    graphs.submit(0, "x^2")
    assert _drag(graphs, (0.5, 0.25), (1.5, 0.95)) == "0.42*x^2"


def test_repeated_drags_keep_the_function_short() -> None:
    """Simon, 2026-12-05: "repeated transformations need to simplify their function
    expression, otherwise it gets crazy". The shift goes into an x-h already there and the rise
    into the number at the end (decision 0034, item 19)."""
    graphs = graphs_with("sqrt(x)")
    assert _drag(graphs, (1, 1), (2, 1.5)) == "sqrt(x-1)+0.5"
    assert _drag(graphs, (2, 1.5), (3, 2)) == "sqrt(x-2)+1"
    assert _drag(graphs, (3, 2), (1, 1)) == "sqrt(x)"
    graphs.submit(0, "x^3-2*x")
    assert _drag(graphs, (0, 0), (1, 1)) == "(x-1)^3-2*(x-1)+1"
    assert _drag(graphs, (1, 1), (3, 0)) == "(x-3)^3-2*(x-3)"


def test_hide_show_greys_hidden_graphs_while_on_and_hides_them_after() -> None:
    """R8-B5: with Hide/Show on a click turns a graph grey (hidden); after Esc it is gone, and
    choosing Hide/Show again shows it grey, where a click brings it back."""
    graphs = graphs_with("x+1")
    graph_tools.perform(graphs, "tool:hide_show")
    on_line = graphs.window.to_screen(3, 4, 400, 400)
    graph_tools.perform(graphs, f"tap:{on_line[0]},{on_line[1]}")
    assert not graphs.functions[0].visible
    curves = graphs.scene(400, 400).layer("curves")
    assert curves is not None
    assert {shape.stroke.colour for shape in curves.shapes if isinstance(shape, Polyline)} == {
        "axis"
    }
    graph_tools.perform(graphs, "escape")
    curves = graphs.scene(400, 400).layer("curves")
    assert curves is not None
    assert not curves.shapes
    graph_tools.perform(graphs, "tool:hide_show")
    graph_tools.perform(graphs, f"tap:{on_line[0]},{on_line[1]}")
    assert graphs.functions[0].visible


def curve_colours(graphs: Graphs) -> set[str]:
    curves = graphs.scene(400, 400).layer("curves")
    assert curves is not None
    return {shape.stroke.colour for shape in curves.shapes if isinstance(shape, Polyline)}


def give_conditions(graphs: Graphs, name: str, **values: str) -> None:
    graph_tools.perform(graphs, f"conditions:{name}:{json.dumps(values)}")


def test_show_when_hides_a_graph_while_its_test_is_false() -> None:
    """R8-FU-3 (b): with `a>0` the graph goes while a is -1 and is back at 2. A test that is
    neither true nor false (`x>0`, or a with no value) leaves it shown (R8-B5)."""
    session = Session()
    graphs = Graphs(session)
    graphs.submit(0, "x+1")
    graphs.window = Window(-10, 10, -10, 10)
    give_conditions(graphs, "f1", show_when="a>0")
    entry = graphs.functions[0]
    assert graphs.shown(entry)  # a has no value
    session.eval("a:=-1")
    assert not graphs.shown(entry)
    assert not curve_colours(graphs)
    assert graph_actions.curve_at(graphs, *graphs.window.to_screen(3, 4, 400, 400)) is None
    assert entry.visible  # its own Hide is untouched
    session.eval("a:=2")
    assert curve_colours(graphs) == {"graph_blue"}
    give_conditions(graphs, "f1", show_when="x>0")
    assert graphs.shown(entry)


def test_set_conditions_shows_a_graph_its_test_hides_so_that_it_can_be_changed() -> None:
    session = Session()
    session.eval("a:=-1")
    graphs = Graphs(session)
    graphs.submit(0, "x+1")
    graphs.window = Window(-10, 10, -10, 10)
    give_conditions(graphs, "f1", show_when="a>0")
    graph_tools.perform(graphs, "tool:hide_show")
    assert not curve_colours(graphs)  # Hide/Show is for the graphs it hid
    graph_tools.perform(graphs, "tool:conditions")
    assert curve_colours(graphs) == {"axis"}
    x, y = graphs.window.to_screen(3, 4, 400, 400)
    graph_tools.perform(graphs, f"tap:{x},{y}")
    assert graphs.tools.request == ("conditions", "f1")
    give_conditions(graphs, "f1", show_when="")
    graph_tools.perform(graphs, "escape")
    assert curve_colours(graphs) == {"graph_blue"}


def test_a_condition_colour_follows_its_expression() -> None:
    """R8-FU-3 (b): Line color `a+2` is green (4) with a=2 and red (7) with a=5. A value that is
    no palette number leaves the graph its own colour."""
    session = Session()
    graphs = Graphs(session)
    graphs.submit(0, "x+1")
    graphs.window = Window(-10, 10, -10, 10)
    give_conditions(graphs, "f1", line_colour="a+2")
    seen = []
    for value in ("2", "5", "1/2", "14", "-2"):
        session.eval(f"a:={value}")
        seen.append(graphs.colour("f1"))
    assert seen == ["graph_green", "graph_red", "graph_blue", "graph_blue", "graph_blue"]


def test_a_fill_colour_shades_an_inequality() -> None:
    graphs = Graphs(Session())
    graphs.window = Window(-10, 10, -10, 10)
    graphs.open_kind("relation")
    graphs.submit(graphs.active_index, "y>x")
    name = graphs.functions[graphs.active_index].name
    give_conditions(graphs, name, line_colour="7", fill_colour="4")
    curves = graphs.scene(400, 400).layer("curves")
    assert curves is not None
    fills = {s.colour for s in curves.shapes if isinstance(s, Fill)}
    assert fills == {"graph_green"}
    assert graphs.colour(name) == "graph_red"


def test_conditions_are_saved_with_the_page_and_kept_by_attributes() -> None:
    graphs = graphs_with("x+1")
    give_conditions(graphs, "f1", show_when=" a>0 ", line_colour="a+2")
    graph_tools.perform(graphs, f"attributes:f1:{json.dumps({'weight': '2'})}")
    saved = dump_graphs(graphs)["attributes"]["f1"]
    found = graph_actions.Attributes.load(json.loads(json.dumps(saved)))
    assert (found.weight, found.show_when, found.line_colour) == (2, "a>0", "a+2")
    assert found.fill_colour == ""
    form = graph_actions.conditions_wizard(graphs.functions[0], found)
    assert [field.default for field in form.fields] == ["a>0", "a+2", ""]
    assert all(field.optional for field in form.fields)
    bad = graph_actions.Attributes.load({**saved, "show_when": 3})
    assert bad.show_when == ""


def test_conditions_in_the_browser_are_worked_out_by_the_engine() -> None:
    """The page's session is remote: a condition is asked for when its variable changes, and the
    graph follows when the reply is in."""
    remote = RemoteSession(0)
    engine = EngineCore()

    def settle() -> None:
        for _ in range(3):
            sent = remote.take()
            remote.accept(sent, engine.apply(0, sent))
            graphs.update()

    graphs = Graphs(remote)
    graphs.window = Window(-10, 10, -10, 10)
    graphs.submit(0, "x+1")
    remote.outbox.append(store_op({"a": -1.0}))
    give_conditions(graphs, "f1", show_when="a>0", line_colour="a+2")
    settle()
    assert not graphs.shown(graphs.functions[0])
    remote.outbox.append(store_op({"a": 2.0}))
    settle()
    assert graphs.shown(graphs.functions[0])
    assert graphs.colour("f1") == "graph_green"


def test_set_conditions_opens_its_dialog_on_the_clicked_graph() -> None:
    state = AppState()
    shown: list[str] = []
    state.show_wizard = lambda form: shown.append(form.title)
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    graphs.submit(0, "x")
    graphs.scene(400, 400)
    state.run_action("graphs", "tool:conditions")
    x, y = graphs.window.to_screen(3, 3, 400, 400)
    state.run_action("graphs", f"tap:{x},{y}")
    state.prepare()  # a dialog the page wants opened is opened before it is drawn
    assert shown == ["Conditional attributes: graph f1"]


def test_delete_all_asks_first_and_undo_brings_everything_back() -> None:
    """R8-B5: Delete all asks; Yes removes every graph and label, the window stays; ctrl+Z
    restores them."""
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    graphs.submit(0, "x^2")
    graphs.submit(1, "2*sin(x)")
    graphs.texts.append(graph_actions.TextObject(1, 2, "note"))
    asked: list[tuple[str, str]] = []

    def ask(title: str, _message: str, action: str, then) -> None:
        asked.append((title, action))
        then()

    state.ask_confirm = ask
    graphs.entry_shown = False
    state.run_action("graphs", "ask:delete_all")
    assert asked == [("Delete everything on this page?", "Delete all")]
    assert [entry.expression for entry in graphs.functions] == [""]
    assert not graphs.texts
    state.run_action("undo", "")
    assert [entry.expression for entry in graphs.functions if entry.expression] == [
        "x^2",
        "2*sin(x)",
    ]
    assert [item.text for item in graphs.texts] == ["note"]


def test_select_region_takes_what_the_rectangle_touches_and_del_deletes_it() -> None:
    """R8-FU-3: click, move, click draws the rectangle; every whole object it touches is
    selected (a short piece of f2 is enough); the keypad's del deletes the selection, and
    choosing a tool drops it."""
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    graphs.submit(0, "x^2-4")
    graphs.submit(1, "x+1")
    graphs.window = Window(-10, 10, -10, 10)
    graphs.scene(400, 400)
    graph_tools.perform(graphs, "tool:region")
    for corner in ((-4.7, -3), (-4.4, -4)):  # crosses x+1 only
        x, y = graphs.window.to_screen(*corner, 400, 400)
        graph_tools.perform(graphs, f"tap:{x},{y}")
    assert graphs.selected == {("graph", "f2")}
    curves = graphs.scene(400, 400).layer("curves")
    assert curves is not None
    assert "grid" in {shape.stroke.colour for shape in curves.shapes if isinstance(shape, Polyline)}
    state.run_action("backspace", "whole")
    assert [entry.name for entry in graphs.functions if entry.expression] == ["f1"]
    assert graphs.undo()
    assert [entry.name for entry in graphs.functions if entry.expression] == ["f1", "f2"]
    graphs.selected = {("graph", "f1")}
    graph_tools.perform(graphs, "tool:attributes")
    assert not graphs.selected


def test_a_graphs_context_menu_deletes_it_and_hide_show_and_delete_all_are_live() -> None:
    graphs = graphs_with("x^2", "x+1")
    menu = graph_context.menu(graphs, "graph:f1")
    assert menu is not None
    delete = next(item for item in menu.items if item.label == "Delete")
    assert delete.enabled
    graph_context.perform(graphs, delete.arg)
    assert [entry.name for entry in graphs.functions if entry.expression] == ["f2"]
    plot = graph_context.menu(graphs, "plot")
    assert plot is not None
    live = {item.label for item in plot.items if item.enabled}
    assert {"Hide/show", "Delete all"} <= live


def _graphs_state(*expressions: str) -> tuple[AppState, Graphs]:
    """A Graphs page with these functions entered from the entry line, as a person would."""
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    for number, expression in enumerate(expressions):
        if number:
            state.run_action("tab", "")
        for character in expression:
            state.run_action("insert", character)
        state.run_action("enter", "")
    graphs.window = Window(-10, 10, -10, 10)
    graphs.scene(400, 400)
    return state, graphs


def _names(graphs: Graphs) -> list[tuple[str, str]]:
    return [(entry.name, entry.expression) for entry in graphs.functions]


def test_undoing_a_curve_drag_keeps_the_entries_and_their_names() -> None:
    """FR-GRAPH-008 (Simon, 2026-12-05): after a drag and ctrl+Z the empty entry was f5, not f4,
    so adding a graph skipped names; the entries are as they were, and the next one is f4."""
    state, graphs = _graphs_state("x^2", "2sin(x)", "x+1")
    assert _names(graphs)[-1] == ("f4", "")
    _drag(graphs, (0, 0), (1, 1))
    state.run_action("undo", "")
    assert [name for name, _ in _names(graphs)] == ["f1", "f2", "f3", "f4"]
    state.run_action("tab", "")
    assert graphs.functions[graphs.active_index].name == "f4"
    state.run_action("redo", "")
    state.run_action("undo", "")
    assert [name for name, _ in _names(graphs)] == ["f1", "f2", "f3", "f4"]


def test_undoing_a_drag_does_not_take_away_functions_entered_after_it() -> None:
    """FR-GRAPH-008 (Simon, 2026-12-05): f1 dragged, then f2 and f3 entered: ctrl+Z took f2 and
    f3 off the page with the drag. Entering a function is a step of its own, so ctrl+Z takes
    back f3, then f2 (each shown in the entry line as it was), then the drag."""
    state, graphs = _graphs_state("x^2")
    _drag(graphs, (0, 0), (1, 1))
    assert graphs.functions[0].expression == "(x-1)^2+1"
    graphs.entry_shown = True
    for expression in ("x+1", "x-1"):
        state.run_action("tab", "")
        for character in expression:
            state.run_action("insert", character)
        state.run_action("enter", "")
    assert _names(graphs) == [("f1", "(x-1)^2+1"), ("f2", "x+1"), ("f3", "x-1"), ("f4", "")]
    state.run_action("undo", "")
    assert _names(graphs) == [("f1", "(x-1)^2+1"), ("f2", "x+1"), ("f3", "")]
    assert graphs.entry_visible
    assert graphs.functions[graphs.active_index].name == "f3"
    graphs.entry_shown = False
    state.run_action("undo", "")
    assert _names(graphs) == [("f1", "(x-1)^2+1"), ("f2", "")]
    graphs.entry_shown = False
    state.run_action("undo", "")
    assert _names(graphs) == [("f1", "x^(2)"), ("f2", "")]
    state.run_action("redo", "")
    state.run_action("redo", "")
    assert _names(graphs) == [("f1", "(x-1)^2+1"), ("f2", "x+1"), ("f3", "")]


def test_a_redefined_function_is_put_back_as_it_was() -> None:
    """FR-GRAPH-008: ctrl+Z after f1 is typed over brings back its old definition."""
    state, graphs = _graphs_state("x^2")
    state.run_action("graphs_select", "0")
    graphs.entry_shown = True
    graphs.functions[0].editing.editor.clear()
    for character in "x+3":
        state.run_action("insert", character)
    state.run_action("enter", "")
    assert graphs.functions[0].expression == "x+3"
    state.run_action("undo", "")
    assert graphs.functions[0].expression == "x^(2)"
    assert graphs.functions[0].editing.editor.linear() == "x^(2)"


def _grab_at(graphs: Graphs, x: float, y: float) -> tuple[float, float]:
    point = graphs.window.to_screen(x, y, *graphs.viewport_size)
    graph_tools.perform(graphs, f"grab:{point[0]!r},{point[1]!r}")
    return point


def test_the_keypad_pointer_grabs_a_curve_and_the_arrows_move_it() -> None:
    """FR-GRAPH-008, R9-G2: with the keypad's pointer on a curve, ctrl+click takes hold of it;
    each arrow moves it about two handheld pixels (1/160 of the width: 0.125 a press here,
    R10-A4); the
    curve itself moves, with no grey copy, and its own label shows the new function; Enter lets
    go, as one undo step."""
    state, graphs = _graphs_state("x^2")
    _grab_at(graphs, 0, 0)  # the vertex: translated, as a mouse drag
    assert graph_drag.held_index(graphs) == 0
    for key in ("Arrow Right",) * 8 + ("Arrow Up",) * 4:
        state.key_event(key)
    scene = graphs.scene(400, 400)
    tool, curves = scene.layer("tool"), scene.layer("curves")
    assert tool is not None
    assert curves is not None
    assert not [s for s in curves.shapes if isinstance(s, Polyline)]  # no grey copy
    assert any(isinstance(s, Polyline) and s.stroke.colour == "graph_blue" for s in tool.shapes)
    assert not [s for s in tool.shapes if isinstance(s, Label)]  # not at the lower left
    assert graph_drag.held_text(graphs, 0) == "(x-1)^2+0.5"
    live = graphs.held_label(0)
    assert live is not None
    assert "0.5" in live[0]
    assert graphs.functions[0].expression == "x^(2)"  # not yet
    state.key_event("Enter")
    assert graph_drag.held_index(graphs) is None
    assert graphs.functions[0].expression == "(x-1)^2+0.5"
    state.run_action("undo", "")
    assert graphs.functions[0].expression == "x^(2)"


def test_esc_or_another_key_lets_a_held_curve_go_and_keeps_the_move() -> None:
    """FR-GRAPH-008, R9-G4 and R9-G5: Esc lets a held curve go and keeps the move (only ctrl+Z
    takes it back); a digit lets it go and types nothing; menu lets it go and opens the menu.
    A click off every curve takes the plane."""
    state, graphs = _graphs_state("2sin(x)")
    assert graph_drag.grab(graphs, *graphs.window.to_screen(0, 5, 400, 400))
    assert graph_drag.held_index(graphs) is None
    state.key_event("Escape")
    assert graphs.tools.grab is None
    _grab_at(graphs, 0, 0)  # a zero: translated
    for _ in range(4):
        state.key_event("Arrow Right")
    state.key_event("Escape")
    assert graph_drag.held_index(graphs) is None
    assert graphs.functions[0].expression == "2*sin(x-0.5)"
    state.run_action("undo", "")
    assert graphs.functions[0].expression == "2sin(x)"
    _grab_at(graphs, 0, 0)
    for _ in range(4):
        state.key_event("Arrow Down")
    state.key_event("8")
    assert graphs.tools.grab is None
    assert graphs.functions[0].expression == "2*sin(x)-0.5"
    assert all(not entry.editing.editor.linear() for entry in graphs.functions[1:])
    state.run_action("undo", "")
    _grab_at(graphs, 0, 0)
    state.key_event("Arrow Left")
    state.run(Binding("open_menu", "menu"))
    assert graphs.tools.grab is None
    assert graphs.functions[0].expression == "2*sin(x+0.12)"
    assert state.menu is not None
    assert state.menu.open


def test_a_plain_click_selects_and_does_not_take_hold() -> None:
    """R9-G1: a plain click (the mouse, a tap, the keypad's centre key) on a curve only selects
    it (drawn pale); on a label, text or a point it selects that; on empty space it drops the
    selection. Only ctrl+click or a held centre key takes hold."""
    _, graphs = _graphs_state("x^2")
    vertex = graphs.window.to_screen(0, 0, 400, 400)
    graph_tools.perform(graphs, f"select:keypad,{vertex[0]},{vertex[1]}")
    assert graphs.tools.grab is None
    assert graphs.selected == {("graph", "f1")}
    curves = graphs.scene(400, 400).layer("curves")
    assert curves is not None
    assert {s.stroke.colour for s in curves.shapes if isinstance(s, Polyline)} == {"grid"}
    graph_tools.perform(graphs, "select:mouse,20,380")
    assert not graphs.selected
    graphs.label_boxes["f1"] = (100.0, 140.0, 80.0, 20.0)
    graph_tools.perform(graphs, "select:mouse,110,150")
    assert graphs.selected == {("label", "f1")}
    graph_tools.perform(graphs, f"grab:{vertex[0]},{vertex[1]}")
    assert graph_drag.held_index(graphs) == 0
    assert not graphs.selected


def test_every_pointer_says_what_a_press_would_take() -> None:
    """FR-GRAPH-008 (Simon, 2026-12-05: one code for the mouse, a finger and the keypad's
    pointer): over the vertex a drag moves the parabola, on its arm it stretches it, over a
    kept point or a label the pointer is an open hand (R9-J3), and over empty space or a zero
    it takes nothing (a drag pans). A minimum on the vertex leaves the vertex to the parabola
    (decision 0034, item 19 as amended, 2026-12-07). By touch a curve is taken only after a
    hold. A curve is taken within about 5 px (R9-FU-G1)."""
    _, graphs = _graphs_state("x^2")
    vertex = graphs.window.to_screen(0, 0, 400, 400)
    arm = graphs.window.to_screen(-3, 9, 400, 400)
    assert graph_drag.hover(graphs, *vertex) == graph_drag.MOVE
    assert graph_drag.hover(graphs, *arm) == graph_drag.STRETCH
    assert graph_drag.hover(graphs, *arm, "keypad") == graph_drag.STRETCH
    assert graph_drag.hover(graphs, *arm, "touch") == ""
    assert graph_drag.hover(graphs, *arm, "hold") == graph_drag.STRETCH
    assert graph_drag.hover(graphs, 20, 380) == ""
    line = graphs_with("3")
    on = line.window.to_screen(-5, 3, 400, 400)
    # a constant is a line with slope 0: away from x = 0 it turns, near it it moves (R10-N5)
    assert graph_drag.hover(line, on[0], on[1] - 4) == graph_drag.TURN
    intercept = line.window.to_screen(0, 3, 400, 400)
    assert graph_drag.hover(line, intercept[0] + 2, intercept[1] - 2) == graph_drag.MOVE
    assert graph_drag.hover(line, on[0], on[1] - 7, "keypad") == ""
    graphs.objects.append(AnalysisObject("point", ("f1",), (-2.0,)))
    graphs.objects.append(AnalysisObject("minimum", ("f1",), (-1.0, 1.0)))
    graphs.scene(400, 400)
    assert graph_drag.hover(graphs, *graphs.window.to_screen(-2, 4, 400, 400)) == graph_drag.GRAB
    assert graph_drag.hover(graphs, *vertex) == graph_drag.MOVE
    assert graph_drag.press(graphs, *vertex, "mouse")
    assert graphs.tools.grab is not None
    assert graphs.tools.grab.index == 0


def test_a_mouse_drag_holds_the_curve_drawn_where_it_will_go_and_esc_keeps_the_move() -> None:
    """FR-GRAPH-008: a press, moves and a release by the mouse rewrite the curve once, as the
    keypad's ctrl+click, pointer and click do; while it is held it is drawn where it will go.
    Esc while a label is held lets it go where it is, and while the plane is held keeps the pan
    (R9-G1, R9-G4)."""
    state, graphs = _graphs_state("x^2")
    vertex = graphs.window.to_screen(0, 0, 400, 400)
    graph_tools.perform(graphs, f"press:mouse,{vertex[0]},{vertex[1]}")
    graph_tools.perform(graphs, f"move:{vertex[0] + 10},{vertex[1] - 20}")
    graph_tools.perform(graphs, f"move:{vertex[0] + 20},{vertex[1] - 40}")
    assert graph_drag.held_text(graphs, 0) == "(x-1)^2+2"
    graph_tools.perform(graphs, "release:")
    assert graphs.functions[0].expression == "(x-1)^2+2"
    graphs.label_boxes["f1"] = (100.0, 140.0, 80.0, 20.0)
    graph_tools.perform(graphs, "press:mouse,110,150")
    graph_tools.perform(graphs, "move:150,170")
    assert "f1" in graphs.label_places
    state.key_event("Escape")
    assert graphs.tools.grab is None
    assert "f1" in graphs.label_places
    window = graphs.window
    assert graph_drag.grab(graphs, 20, 380)  # the keypad's ctrl+click on empty space: the plane
    graph_drag.move(graphs, 40, 380)
    assert graphs.window.x_min == pytest.approx(window.x_min - 1)  # 20 px is 1 here
    state.key_event("Arrow Right")  # a step pans it on
    assert graphs.window.x_min < window.x_min - 1
    state.key_event("Escape")
    assert graphs.tools.grab is None
    assert graphs.window != window


def test_delete_all_deletes_the_functions_and_the_next_is_f1() -> None:
    """R9-B4: after Delete all the functions are no longer defined in the Problem (the var
    list shows `<none>`) and the entry line starts at f1 again; ctrl+Z defines them again."""
    graphs = graphs_with("x^2", "x+1", "ln(x)")
    assert graphs.session.is_defined("f3")
    graphs.delete_all()
    assert not any(graphs.session.is_defined(name) for name in ("f1", "f2", "f3"))
    assert [entry.name for entry in graphs.functions] == ["f1"]
    assert graphs.undo()
    assert [entry.expression for entry in graphs.functions if entry.expression] == [
        "x^2",
        "x+1",
        "ln(x)",
    ]
    assert graphs.session.is_defined("f2")


def test_delete_all_in_the_browser_asks_the_engine_to_delete_them() -> None:
    """R9-B4, with the engine elsewhere: a DelVar goes to it, kept in the journal."""
    session = RemoteSession(1)
    graphs = Graphs(session)
    graphs.functions[0].expression = "x^2"
    graphs.delete_all()
    assert session.outbox[-1]["op"] == "graph_calc"
    assert session.outbox[-1]["line"] == "DelVar f1"
    assert [entry.name for entry in graphs.functions] == ["f1"]


def test_delete_all_in_the_browser_leaves_the_engine_working() -> None:
    """Batch review: the engine takes Delete all's DelVar (no text object, index -1), so the
    Problem's later syncs and graphs still work; f1 is no longer defined."""
    session = RemoteSession(1)
    engine = EngineCore()

    def sync() -> None:
        sent = session.take()
        session.accept(sent, engine.apply(1, sent))

    graphs = Graphs(session)
    graphs.submit(0, "x^2")
    sync()
    graphs.delete_all()
    sync()
    assert not session.outbox
    graphs.submit(0, "x+1")
    sync()
    graphs.update()
    assert graphs.functions[0].compiled is not None
    assert graphs.functions[0].compiled(2) == 3


def test_a_calculate_that_does_not_work_out_leaves_the_engine_working() -> None:
    """Batch review: a reply with an error for a text that does not work out is taken."""
    session = RemoteSession(1)
    engine = EngineCore()
    session.outbox.append(graph_calc_op(0, "1/"))
    sent = session.take()
    reply = engine.apply(1, sent)
    assert reply["graph_calcs"][0]["text"] is None
    session.accept(sent, reply)
    assert not session.outbox


def test_a_redo_of_delete_all_deletes_the_functions_again() -> None:
    """Batch review: Delete all, ctrl+Z, ctrl+Y leaves no function defined, and the next one
    entered is f1, with an empty f2 after it."""
    graphs = graphs_with("x^2", "x+1", "x^3")
    graphs.delete_all()
    assert graphs.undo()
    assert graphs.session.is_defined("f2")
    assert graphs.redo()
    assert not any(graphs.session.is_defined(name) for name in ("f1", "f2", "f3"))
    graphs.submit(0, "x^3")
    assert [entry.name for entry in graphs.functions] == ["f1", "f2"]
    assert not graphs.session.is_defined("f2")


def test_typing_after_selecting_a_curve_edits_the_entry_line() -> None:
    """Batch review: a curve selected by a click is let go when the entry line takes the keys,
    so ◀ moves the cursor (no tip) and Backspace deletes a character, not the graph."""
    state, graphs = _graphs_state("x^2")
    vertex = graphs.window.to_screen(0, 0, 400, 400)
    graph_tools.perform(graphs, f"select:keypad,{vertex[0]},{vertex[1]}")
    assert graphs.selected == {("graph", "f1")}
    for char in "x+1":
        state.run(Binding("insert", char))
    assert not graphs.selected
    state.run(Binding("left"))
    assert graphs.tools.tip == ""
    state.run(Binding("backspace"))
    assert graphs.session.is_defined("f1")
    entry = graphs.functions[graphs.active_index]
    assert entry.editing.editor.linear() == "x1"


def test_select_region_takes_any_overlapping_text_or_a_label_alone_and_stays_on() -> None:
    """R9-B5: a rectangle over only the end of a text selects it; one round a curve's label
    only selects the label, and del deletes just the label; the tool stays on after a
    selection, and the next click on empty plot only drops it. R9-G10: the rectangle is
    finely dotted."""
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    graphs.submit(0, "x^2")
    graphs.window = Window(-10, 10, -10, 10)
    graphs.scene(400, 400)
    graphs.texts.append(graph_actions.TextObject(-7, -5, "abc"))
    box, _ = graph_pick.text_box(graphs, 0)
    graph_tools.perform(graphs, "tool:region")
    end = box[0] + box[2] - 2  # over the end of the text only
    graph_tools.perform(graphs, f"tap:{end},{box[1] - 5}")
    graph_tools.region_to(graphs, end + 20, box[1] + 30)
    shapes = graph_tools.shapes(graphs, graph_pick.viewport(graphs), lambda _: "ink")
    rectangle = [shape for shape in shapes if isinstance(shape, Box)]
    assert rectangle
    assert rectangle[0].stroke.dotted
    graph_tools.perform(graphs, f"tap:{end + 20},{box[1] + 30}")
    assert graphs.selected == {("text", "0")}
    assert graphs.tools.tool is graph_tools.Tool.REGION  # still on
    graph_tools.perform(graphs, "tap:380,20")  # only drops the selection
    assert not graphs.selected
    assert graphs.tools.corner is None
    graphs.label_boxes["f1"] = (300.0, 300.0, 60.0, 20.0)  # by itself, far from the curve
    for corner in ((290, 290), (370, 330)):
        graph_tools.perform(graphs, f"tap:{corner[0]},{corner[1]}")
    assert graphs.selected == {("label", "f1")}
    state.run_action("backspace", "whole")
    assert "f1" in graphs.hidden_labels
    assert graphs.functions[0].expression == "x^2"
    assert graphs.tools.tool is None  # del ends the tool


def test_a_dragged_point_label_stays_when_the_point_moves_by_a_redefinition() -> None:
    """R9-J1: the label `(2,4)` of an intersection, dragged up and right, stays where it was
    dropped when f2 is redefined (only its text changes); R9-J2: a traced point dragged takes
    its label with it. Both are kept when saved."""
    graphs = graphs_with("x^2", "x+2")
    graphs.objects.append(AnalysisObject("intersection", ("f1", "f2"), (0.0, 3.0)))
    graphs.objects.append(AnalysisObject("point", ("f1",), (-2.0,)))
    graphs.scene(400, 400)
    graph_actions.move_point_label(graphs, 0, 300, 50)
    graph_actions.move_point_label(graphs, 1, 50, 50)
    view = graph_pick.viewport(graphs)

    def corner(index: int) -> tuple[float, float]:
        return next(c for i, _, c, _ in graph_analyze.point_labels(graphs, view) if i == index)

    assert corner(0) == pytest.approx((300, 50))
    graphs.submit(1, "x+1")
    assert corner(0) == pytest.approx((300, 50))
    point = next(p for i, p, _, _ in graph_analyze.point_labels(graphs, view) if i == 1)
    graph_actions.move_point(graphs, 1, point[0] + 20, 0)
    moved = next(p for i, p, _, _ in graph_analyze.point_labels(graphs, view) if i == 1)
    assert corner(1)[0] == pytest.approx(50 + moved[0] - point[0])
    assert corner(1)[1] == pytest.approx(50 + moved[1] - point[1])
    saved = graphs.objects[0].dump()
    assert AnalysisObject.load(saved) == graphs.objects[0]


def test_a_sine_stretch_moves_no_worked_out_point_sideways() -> None:
    """Batch review: a stretch changes b, and h with it (c = b·h is kept), but the crests did
    not move right, so a Maximum's bounds stay put; a translation still moves them."""
    found = graph_drag.Sine(1, 1, 1, 0)
    assert graph_drag._shift(found, graph_drag.Sine(1, 0.71, 1 / 0.71, 0)) == 0.0
    assert graph_drag._shift(found, graph_drag.Sine(1, 1, 3, 0)) == 2.0


def test_a_negative_logarithm_is_translated() -> None:
    """Emulator run 11, P3: -ln(x) dragged is moved, not stretched: -ln(x+h)+k."""
    assert graph_drag.family("-ln(x)") is None
    graphs = graphs_with("-ln(x)")
    moved = _drag(graphs, (0.5, -math.log(0.5)), (-1.5, 2.0))
    assert moved.startswith("-ln(x+")  # moved left: x+h inside, k after


# ---- Redefine (R8-FU-3 (c)) ---------------------------------------------------------------------


def tap(graphs: Graphs, x: float, y: float) -> None:
    """A click at graph point (x, y)."""
    sx, sy = graphs.window.to_screen(x, y, 400, 400)
    graph_tools.perform(graphs, f"tap:{sx},{sy}")


def place_of(graphs: Graphs, index: int = 0) -> tuple[float, float]:
    outcome = graph_analyze.result(graphs, graphs.objects[index])
    assert outcome is not None
    assert outcome.point is not None
    return outcome.point


def test_redefine_moves_a_point_onto_another_graph() -> None:
    graphs = graphs_with("x^2", "x+1")
    graphs.objects.append(AnalysisObject("point", ("f1",), (2.0,)))
    graph_tools.perform(graphs, "tool:redefine")
    tap(graphs, 6, -6)  # no point there: it still asks for one
    assert graphs.tools.redefined is None
    tap(graphs, 2, 4)
    assert graphs.tools.redefined == 0
    tap(graphs, -5, -4)
    assert graphs.objects[0].names == ("f2",)
    assert place_of(graphs) == pytest.approx((-5, -4))
    assert graphs.tools.redefined is None
    assert graphs.tools.tool is graph_tools.Tool.REDEFINE  # on until Esc, as the other tools
    graphs.undo()
    assert graphs.objects == [AnalysisObject("point", ("f1",), (2.0,))]


def test_redefine_onto_empty_space_makes_a_free_point() -> None:
    """Emulator run 14, R14-BZ1. It goes anywhere when dragged, is saved, and can be put on a
    graph again."""
    graphs = graphs_with("x^2")
    graphs.objects.append(AnalysisObject("point", ("f1",), (2.0,)))
    graph_tools.perform(graphs, "tool:redefine")
    tap(graphs, 2, 4)
    tap(graphs, 6, -6)
    assert place_of(graphs) == pytest.approx((6, -6))
    graphs.submit(0, "x+1")
    assert place_of(graphs) == pytest.approx((6, -6))
    x, y = graphs.window.to_screen(-3, 5, 400, 400)
    graph_tools.perform(graphs, f"drag_point:0,{x},{y}")
    assert place_of(graphs) == pytest.approx((-3, 5))
    assert AnalysisObject.load(graphs.objects[0].dump()) == graphs.objects[0]
    tap(graphs, -3, 5)
    tap(graphs, 3, 4)
    assert (graphs.objects[0].kind, graphs.objects[0].names) == ("point", ("f1",))


def test_a_slope_on_empty_space_stays_its_graphs_at_the_points_x() -> None:
    """FR-GRAPH-003: check 6 run 15, CJ5. The point goes anywhere; the slope is written on the
    graph at its x, and follows as it is dragged."""
    graphs = graphs_with("x^2")
    graphs.objects.append(AnalysisObject("dydx", ("f1",), (2.0,)))
    graph_tools.perform(graphs, "tool:redefine")
    tap(graphs, 2, 4)
    tap(graphs, 3, -6)
    assert place_of(graphs) == pytest.approx((3, -6))

    def label() -> tuple[tuple[float, float], str]:
        view = graph_pick.viewport(graphs)
        ((_, _, corner, text),) = graph_analyze.point_labels(graphs, view)
        return corner, text

    x, y = graphs.window.to_screen(3, 9, 400, 400)
    dx, dy = graph_analyze.POINT_LABEL_OFFSET
    assert label() == (pytest.approx((x + dx, y + dy)), "dy/dx=6")
    # a pointer picks it up, as it does a free point
    at = graphs.window.to_screen(3, -6, 400, 400)
    assert graph_actions.point_at(graphs, *at) == 0
    graph_actions.move_point(graphs, 0, *graphs.window.to_screen(-1, 5, 400, 400))
    assert place_of(graphs) == pytest.approx((-1, 5))
    assert label()[1] == "dy/dx=-2"
    assert AnalysisObject.load(graphs.objects[0].dump()) == graphs.objects[0]
    graph_drag.follow(graphs, "f1", 1.0)
    assert place_of(graphs) == pytest.approx((-1, 5))
    tap(graphs, -1, 5)
    tap(graphs, 1, 1)  # onto the graph again
    assert len(graphs.objects[0].bounds) == 1


def test_a_free_point_can_be_picked_up() -> None:
    graphs = graphs_with("x^2")
    graphs.objects.append(AnalysisObject(graph_analyze.FREE, (), (3.0, -6.0)))
    assert graph_actions.point_at(graphs, *graphs.window.to_screen(3, -6, 400, 400)) == 0


def test_zoom_data_with_only_a_time_plot_widens_the_window_by_one() -> None:
    """Check 6 run 15, CJ4."""
    graphs = graphs_with()
    graphs.open_kind("sequence")
    graphs.submit(graphs.active_index, "n^2")
    before = graphs.window
    graph_tools.zoom(graphs, "data")
    assert graphs.window.x_max == pytest.approx(before.x_max + 1)
    assert graphs.window.y_min == pytest.approx(before.y_min - 1)


@pytest.mark.parametrize(
    ("values", "wrong"),
    [
        ({"show_when": "a>"}, ["Show when: a> is not a complete expression"]),
        ({"line_colour": "2+", "fill_colour": "(4"}, ["Line color", "Fill color"]),
        ({"show_when": "a>0 and x<2", "line_colour": "a+1"}, []),
        ({}, []),
    ],
)
def test_a_condition_that_is_not_an_expression_is_said(
    values: dict[str, str], wrong: list[str]
) -> None:
    """Emulator run 14, R14-BW4: the dialog stays, with why (FR-GRAPH-005)."""
    graphs = graphs_with("x^2")
    form = graph_actions.conditions_wizard(graphs.functions[0], graph_actions.Attributes())
    found = form.problems(values)
    assert len(found) == len(wrong)
    assert all(text.startswith(start) for text, start in zip(found, wrong, strict=True))


def test_redefine_at_a_crossing_makes_an_intersection_that_follows_the_graphs() -> None:
    graphs = graphs_with("x+1", "3-x")
    graphs.objects.append(AnalysisObject("point", ("f1",), (-4.0,)))
    graph_tools.perform(graphs, "tool:redefine")
    tap(graphs, -4, -3)
    tap(graphs, 1.1, 2.1)  # near the crossing, not on it
    assert graphs.objects[0].kind == "intersection"
    assert place_of(graphs) == pytest.approx((1, 2))
    graphs.submit(0, "x-5")
    graphs.scene(400, 400)
    assert place_of(graphs) == pytest.approx((4, -1))


def test_redefine_takes_the_crossing_clicked_of_several() -> None:
    graphs = graphs_with("x^2", "4")
    graphs.objects.append(AnalysisObject("minimum", ("f1",), (-1.0, 1.0)))
    for x in (2, -2):
        graph_tools.perform(graphs, "tool:redefine")
        tap(graphs, *place_of(graphs))
        tap(graphs, x, 4)
        assert place_of(graphs) == pytest.approx((x, 4))


def test_redefine_keeps_a_slope_a_slope_and_takes_the_label_along() -> None:
    graphs = graphs_with("x^2", "4")
    graphs.objects.append(AnalysisObject("dydx", ("f1",), (1.0,), place=(2.0, 3.0)))
    graph_tools.perform(graphs, "tool:redefine")
    tap(graphs, 1, 1)
    tap(graphs, 5, 4)
    assert (graphs.objects[0].kind, graphs.objects[0].names) == ("dydx", ("f2",))
    assert graphs.objects[0].place == pytest.approx((6, 6))


def test_a_points_own_menu_starts_redefine_with_that_point() -> None:
    graphs = graphs_with("x^2", "x+1")
    graphs.objects.append(AnalysisObject("point", ("f1",), (2.0,)))
    menu = graph_context.menu(graphs, "point:0")
    assert menu is not None
    (item,) = (item for item in menu.items if item.label == "Redefine")
    assert (item.key, item.enabled) == ("6", True)
    graph_tools.perform(graphs, item.arg)
    marks = [shape for layer in graphs.scene(400, 400).layers for shape in layer.shapes]
    assert any(isinstance(shape, Label) and "click a graph" in shape.text for shape in marks)
    tap(graphs, 3, 4)
    assert graphs.objects[0].names == ("f2",)
    graph_tools.perform(graphs, "escape")
    assert graphs.tools.tool is None


def test_redefine_forgets_a_point_that_was_deleted() -> None:
    graphs = graphs_with("x^2")
    graphs.objects.append(AnalysisObject("point", ("f1",), (2.0,)))
    graph_tools.perform(graphs, "redefine:0")
    graphs.objects.clear()
    graphs.scene(400, 400)
    tap(graphs, 1, 1)
    assert graphs.tools.redefined is None
