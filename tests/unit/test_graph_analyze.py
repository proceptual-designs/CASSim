"""FR-GRAPH-003: Analyze Graph on the Graphs page: prompts, kept results that recompute when
the function changes (graphs D14, graphs5 R5-D32 and R5-D33)."""

import math

import pytest

from cassim.device.keys import Binding
from cassim.devices.nspire.document import loads
from cassim.devices.nspire.pages import graph_analyze
from cassim.devices.nspire.pages.graph_analyze import AnalysisObject
from cassim.devices.nspire.pages.graph_tools import Tool
from cassim.devices.nspire.pages.graphs import Graphs, graphs_of
from cassim.devices.nspire.ui.state import AppState
from cassim.doc.serialize import dumps
from cassim.graph.sampling import Viewport
from cassim.graph.scene import Box, Dots, Fill, Label, Polyline, Segments

WIDTH, HEIGHT = 318.0, 212.0


def page(*expressions: str) -> tuple[AppState, Graphs]:
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    for index, expression in enumerate(expressions):
        graphs.submit(index, expression)
    graphs.scene(WIDTH, HEIGHT)
    return state, graphs


def pick(state: AppState, *keys: str) -> None:
    state.key_event("F2")
    for key in keys:
        state.key_event(key)


def labels(graphs: Graphs, layer: str) -> list[str]:
    found = graphs.scene(WIDTH, HEIGHT).layer(layer)
    assert found is not None
    return [shape.text for shape in found.shapes if isinstance(shape, Label)]


def screen_x(x: float) -> float:
    return (x + 10) * WIDTH / 20


def bound(state: AppState, x: float) -> None:
    state.run_action("graphs", f"tap:{screen_x(x)},100")


def test_analyze_graph_menu_is_numbered_as_on_the_device() -> None:
    state, _ = page("x^2")
    pick(state, "6")
    assert state.menu is not None
    rows = state.menu.view().rows
    assert [(row.key, row.label, row.enabled) for row in rows] == [
        ("1", "Zero", True),
        ("2", "Minimum", True),
        ("3", "Maximum", True),
        ("4", "Intersection", True),
        ("5", "Inflection", True),
        ("6", "dy/dx", True),
        ("7", "Integral", True),
        ("8", "Bounded Area", True),
        ("9", "Analyze conics", False),
    ]


def test_zero_asks_for_bounds_and_marks_the_point() -> None:
    """D14: `lower bound?`, `upper bound?`, then the point (-1.73,0) of x^3-3x."""
    state, graphs = page("x^3-3x")
    pick(state, "6", "1")
    assert graphs.tools.tool is Tool.ANALYZE
    assert labels(graphs, "tool") == ["lower bound?"]
    tool = graphs.scene(WIDTH, HEIGHT).layer("tool")
    assert tool is not None
    assert any(isinstance(shape, Segments) and shape.stroke.dashed for shape in tool.shapes)
    bound(state, -2.5)
    assert labels(graphs, "tool") == ["upper bound?"]
    bound(state, -1)
    assert labels(graphs, "analysis") == ["(-1.73,0)"]
    assert graphs.tools.tool is None  # the tool ends with its result (R10-N2)
    assert labels(graphs, "tool") == []


def test_a_zero_that_touches_the_axis_is_found() -> None:
    """graphs2 D14: Zero on x^2 gave (0,0)."""
    state, graphs = page("x^2")
    pick(state, "6", "1")
    bound(state, -3)
    bound(state, 4)
    assert labels(graphs, "analysis") == ["(0,0)"]


def test_no_zero_in_the_bounds_says_so() -> None:
    """graphs2 D14: "No zero found within the specified bounds"; after its OK the tool has
    ended (R9-FU-J7)."""
    state, graphs = page("x^2+1")
    pick(state, "6", "1")
    bound(state, -3)
    bound(state, 3)
    # an Error dialog over the graph (R6-A8); other keys wait, Enter closes it
    assert labels(graphs, "tool") == ["Error", "No zero found within the specified bounds", "OK"]
    assert graphs.objects == []
    state.key_event("ArrowLeft")
    assert "OK" in labels(graphs, "tool")
    state.key_event("Enter")
    assert graphs.tools.tool is None
    assert labels(graphs, "tool") == []


def test_the_tool_ends_after_every_result_typed_or_clicked() -> None:
    """R9-J1, T18, R10-N2: after a result the tool has ended (the second go needs Menu 6 4
    again), whether the bounds were typed, clicked or one of each."""
    state, graphs = page("x^2", "x+2")
    pick(state, "6", "4")
    for key in ("0", "Enter", "3", "Enter"):
        state.key_event(key)
    assert labels(graphs, "analysis") == ["(2,4)"]
    assert graphs.tools.tool is None
    pick(state, "6", "4")
    bound(state, -2)
    bound(state, 0)
    assert labels(graphs, "analysis") == ["(2,4)", "(-1,1)"]
    assert graphs.tools.tool is None
    pick(state, "6", "4")
    for key in ("-", "3", "Enter"):
        state.key_event(key)
    bound(state, 3)  # R10-N2: typed lower, clicked upper; the crossing nearest the middle
    assert labels(graphs, "analysis")[-1] == "(-1,1)"
    assert graphs.tools.tool is None


def test_kept_points_follow_the_function_when_it_changes() -> None:
    """R5-D32: zero and maximum of f2 = sin(x) move when f2 is redefined as 2sin(x)."""
    state, graphs = page("x^2", "sin(x)")
    pick(state, "6", "3")
    assert labels(graphs, "tool") == ["graph?"]
    state.key_event("ArrowDown")
    assert labels(graphs, "tool") == ["graph f2", "graph?"]
    state.key_event("Enter")
    assert labels(graphs, "tool") == ["lower bound?"]
    state.key_event("0")
    state.key_event("Enter")
    state.key_event("3")
    state.key_event("Enter")
    assert labels(graphs, "analysis") == ["(1.57,1)"]
    state.key_event("Escape")
    graphs.submit(1, "2sin(x)")
    assert labels(graphs, "analysis") == ["(1.57,2)"]
    graphs.submit(1, "x+5")  # the greatest value is now at the upper bound (R6-A8)
    assert labels(graphs, "analysis") == ["(3,8)"]


def test_a_tap_picks_the_nearest_graph() -> None:
    state, graphs = page("x^2", "x-5")
    pick(state, "6", "2")
    state.run_action("graphs", f"tap:{screen_x(2)},{(20 / 3 + 3) * HEIGHT / (40 / 3)}")
    assert graphs.tools.picked == ["f2"]


def test_integral_shades_and_stays_live() -> None:
    """R5-D33: typed bounds 0 and 2 on cos(x) give 0.909; 2sin(x) then gives 2.83."""
    state, graphs = page("cos(x)")
    pick(state, "6", "7")
    for key in ("0", "Enter", "2", "Enter"):
        state.key_event(key)
    analysis = graphs.scene(WIDTH, HEIGHT).layer("analysis")
    assert analysis is not None
    assert any(isinstance(shape, Fill) for shape in analysis.shapes)
    assert sum(len(shape.points) for shape in analysis.shapes if isinstance(shape, Dots)) == 2
    assert labels(graphs, "analysis") == ["0.909"]
    graphs.submit(0, "2sin(x)")
    assert labels(graphs, "analysis") == ["2.83"]


def test_intersection_and_bounded_area_use_both_graphs() -> None:
    """graphs2 D14: with two graphs, no `graph?` prompt; (1.3,2.3) for 4-x^2 and x+1."""
    state, graphs = page("4-x^2", "x+1")
    pick(state, "6", "4")
    assert labels(graphs, "tool") == ["lower bound?"]
    bound(state, 0)
    bound(state, 2)
    assert labels(graphs, "analysis") == ["(1.3,2.3)"]
    state.key_event("Escape")
    pick(state, "6", "8")
    bound(state, -1.5)
    bound(state, 0)
    assert labels(graphs, "analysis")[-1] == "4.5"  # the integral of 3-x-x^2 over -1.5..0


def test_a_graph_picked_by_the_keypad_is_no_longer_highlighted() -> None:
    """Batch review: after Enter takes the graph ▼ chose, it is not drawn thick as the next."""
    state, graphs = page("x^2", "x+2", "-5")
    pick(state, "6", "4")
    state.key_event("Arrow Down")
    assert graphs.tools.hovered == "f2"
    state.key_event("Enter")
    assert graphs.tools.picked == ["f2"]
    assert graphs.tools.hovered == ""


def test_minimum_inflection_and_dydx() -> None:
    state, graphs = page("x^3-3x")
    pick(state, "6", "2")
    bound(state, 0)
    bound(state, 2)
    state.key_event("Escape")
    pick(state, "6", "5")
    bound(state, -1)
    bound(state, 1)
    state.key_event("Escape")
    pick(state, "6", "6")
    assert labels(graphs, "tool") == ["position?"]
    bound(state, 2)
    assert labels(graphs, "analysis") == ["(1,-2)", "(0,0)", "dy/dx=9"]


def test_kept_results_survive_save_and_load() -> None:
    state, _ = page("cos(x)")
    pick(state, "6", "7")
    for key in ("0", "Enter", "2", "Enter", "Escape"):
        state.key_event(key)
    restored = graphs_of(loads(dumps(state.document)).current)
    assert restored is not None
    assert restored.objects == [AnalysisObject("integral", ("f1",), (0.0, 2.0))]
    restored.scene(WIDTH, HEIGHT)
    assert labels(restored, "analysis") == ["0.909"]


@pytest.mark.parametrize(
    "data",
    [
        "x",
        {"kind": "spin", "names": ["f1"], "bounds": [0, 1]},
        {"kind": "zero", "names": "f1", "bounds": [0, 1]},
        {"kind": "zero", "names": ["f1", "f2"], "bounds": [0, 1]},
        {"kind": "zero", "names": ["f1"], "bounds": [0]},
        {"kind": "zero", "names": ["f1"], "bounds": [0, math.inf]},
        {"kind": "zero", "names": ["f1"], "bounds": [0, True]},
    ],
)
def test_bad_saved_results_are_dropped(data: object) -> None:
    assert AnalysisObject.load(data) is None


def test_analysis_needs_enough_graphs_and_a_known_item() -> None:
    state, graphs = page("x^2")
    pick(state, "6", "4")  # Intersection needs two graphs
    assert graphs.tools.tool is None
    with pytest.raises(ValueError, match="unknown Analyze Graph item"):
        graph_analyze.start(graphs, "spin")
    assert graph_analyze.key(graphs, Binding("left")) is False
    assert graph_analyze.perform(graphs, "zoom:fit") is False


def typed_box(graphs: Graphs) -> Box:
    tool = graphs.scene(WIDTH, HEIGHT).layer("tool")
    assert tool is not None
    return next(shape for shape in tool.shapes if isinstance(shape, Box))


def test_typing_and_pointer_keys_while_analysing() -> None:
    state, graphs = page("x^2")
    pick(state, "6", "1")
    state.key_event("5")
    # R10-A3: the typed bound is in a box at the pointer; the prompt does not change
    assert labels(graphs, "tool") == ["5", "lower bound?"]
    box = typed_box(graphs)
    x, y = graphs.tools.pointer or (0, 0)
    assert box.x >= x
    assert box.y <= y <= box.y + box.height
    state.key_event("-")
    assert typed_box(graphs).width > box.width  # it widens as it is typed
    state.key_event("Backspace")
    state.key_event("Backspace")
    state.run_action("insert", "x")  # not part of a number
    assert labels(graphs, "tool") == ["lower bound?"]
    state.key_event("5")
    state.key_event("Escape")  # drops the typing only
    assert graphs.tools.tool is Tool.ANALYZE
    before = graphs.tools.pointer
    state.key_event("ArrowLeft")
    assert graphs.tools.pointer != before
    state.key_event("Enter")
    assert len(graphs.tools.bounds) == 1
    state.key_event("1")
    state.key_event(".")
    state.key_event(".")
    state.key_event("Enter")  # `1..` is not a number: ignored
    assert len(graphs.tools.bounds) == 1


def test_a_minimum_at_a_bound_is_the_bound_point() -> None:
    """R6-A8: Minimum on x^2 from 1 to 3 marks the lower bound, (1,1)."""
    state, graphs = page("x^2")
    pick(state, "6", "2")
    bound(state, 1)
    bound(state, 3)
    assert labels(graphs, "analysis") == ["(1,1)"]


def screen_y(y: float) -> float:
    return (20 / 3 - y) * HEIGHT / (40 / 3)  # the Standard window's y from -6.67 to 6.67


def test_with_several_graphs_a_zero_takes_three_clicks() -> None:
    """FR-GRAPH-003, R9-G6: with three graphs a Zero takes three clicks: the graph, then the
    lower bound, then the upper. At `graph?` there is no dotted line (R9-G7)."""
    state, graphs = page("x^2-4", "x+1", "x^3")
    pick(state, "6", "1")
    assert labels(graphs, "tool") == ["graph?"]
    tool = graphs.scene(WIDTH, HEIGHT).layer("tool")
    assert tool is not None
    assert not any(isinstance(shape, Segments) and shape.stroke.dashed for shape in tool.shapes)
    state.run_action("graphs", f"tap:{screen_x(1.5)},{screen_y(-1.75)}")  # on f1
    assert graphs.tools.picked == ["f1"]
    assert graphs.tools.bounds == []
    assert labels(graphs, "tool") == ["lower bound?"]
    bound(state, 1.5)
    assert labels(graphs, "tool") == ["upper bound?"]
    bound(state, 3)
    assert labels(graphs, "analysis") == ["(2,0)"]
    assert graphs.tools.tool is None  # the tool has ended (R10-N2)
    pick(state, "6", "1")
    assert labels(graphs, "tool") == ["graph?"]  # the next go asks again
    state.run_action("graphs", f"tap:{screen_x(-2)},{screen_y(-1)}")  # on f2
    bound(state, -3)
    bound(state, 0)
    assert labels(graphs, "analysis") == ["(2,0)", "(-1,0)"]


def test_by_the_keys_graph_is_still_answered_first() -> None:
    """graphs2 D14: Down chooses the next graph (drawn thick, with its tag) and Enter takes it;
    then the bounds."""
    state, graphs = page("x^2-4", "x+1")
    pick(state, "6", "1")
    state.key_event("ArrowDown")
    assert labels(graphs, "tool") == ["graph f2", "graph?"]
    state.key_event("Enter")
    assert graphs.tools.picked == ["f2"]
    assert labels(graphs, "tool") == ["lower bound?"]
    for key in ("-", "3", "Enter", "0", "Enter"):
        state.key_event(key)
    assert labels(graphs, "analysis") == ["(-1,0)"]


def test_at_graph_the_curve_under_the_mouse_is_thick_with_its_tag() -> None:
    """FR-GRAPH-003, R9-G7: over f2 at `graph?` the prompt stays `graph?`, f2 is drawn thick
    and "graph f2" shows beside the pointer; no dotted line; a hover sets nothing."""
    state, graphs = page("x^2-4", "x+1")
    pick(state, "6", "1")
    x = screen_x(-2)
    graph_analyze.hover(graphs, x, screen_y(-1))
    assert labels(graphs, "tool") == ["graph f2", "graph?"]
    shapes = graph_analyze.tool_shapes(graphs, Viewport(graphs.window, WIDTH, HEIGHT))
    assert [s for s in shapes if isinstance(s, Polyline) and s.stroke.width >= 5]
    assert not [s for s in shapes if isinstance(s, Segments) and s.stroke.dashed]
    graph_analyze.hover(graphs, x, 5)  # over nothing
    assert labels(graphs, "tool") == ["graph?"]
    assert not graphs.tools.picked
    assert not graphs.tools.bounds


def test_intersection_at_a_crossing_takes_one_graph_a_click() -> None:
    """FR-GRAPH-003, R9-J4: a click where two of three graphs meet takes one graph; four
    clicks in all."""
    state, graphs = page("x^2", "x+2", "-5")
    pick(state, "6", "4")
    state.run_action("graphs", f"tap:{screen_x(1.98)},{screen_y(4.1)}")
    assert len(graphs.tools.picked) == 1
    assert graph_analyze.prompt(graphs) == "2nd graph?"
    state.run_action("graphs", f"tap:{screen_x(1.98)},{screen_y(4.1)}")
    assert sorted(graphs.tools.picked) == ["f1", "f2"]
    assert graphs.tools.bounds == []
    bound(state, 0)
    bound(state, 3)
    assert labels(graphs, "analysis") == ["(2,4)"]


def test_intersection_of_two_of_three_graphs_takes_four_clicks() -> None:
    """R9-G8: `graph?`, `2nd graph?`, then the bounds; a chosen graph is drawn as usual, not
    thick (R9-J4)."""
    state, graphs = page("x^2", "x+2", "-5")
    pick(state, "6", "4")
    assert graph_analyze.prompt(graphs) == "graph?"
    state.run_action("graphs", f"tap:{screen_x(-3)},{screen_y(9)}")  # on x^2 only
    assert graphs.tools.picked == ["f1"]
    assert graph_analyze.prompt(graphs) == "2nd graph?"
    thick = [
        shape
        for shape in graph_analyze.tool_shapes(graphs, Viewport(graphs.window, WIDTH, HEIGHT))
        if isinstance(shape, Polyline) and shape.stroke.width >= 5
    ]
    assert not thick
    state.run_action("graphs", f"tap:{screen_x(-3)},{screen_y(-1)}")  # on x+2
    assert graphs.tools.picked == ["f1", "f2"]
    assert graphs.tools.bounds == []
    bound(state, 0)
    bound(state, 3)
    assert labels(graphs, "analysis") == ["(2,4)"]


def test_after_the_lower_bound_the_region_is_shaded_not_dotted() -> None:
    """Simon, 2026-12-05: "I don't like the dot on the first click - showing the region
    selected would be useful": a band from the lower bound's dashed line to the pointer."""
    state, graphs = page("x^2-4")
    pick(state, "6", "1")
    bound(state, 1)
    graph_analyze.hover(graphs, screen_x(3), 50)
    shapes = graph_analyze.tool_shapes(graphs, Viewport(graphs.window, WIDTH, HEIGHT))
    assert not [shape for shape in shapes if isinstance(shape, Dots)]
    (band,) = [shape for shape in shapes if isinstance(shape, Fill)]
    xs = sorted({round(x, 6) for x, _ in band.points})
    assert xs == [round(screen_x(1), 6), round(screen_x(3), 6)]
    dashed = [shape for shape in shapes if isinstance(shape, Segments) and shape.stroke.dashed]
    assert len(dashed) == 2  # the lower bound's line and the pointer's


def test_a_dydx_with_several_graphs_takes_two_clicks() -> None:
    """R9-G6: one click for the graph, one for the position."""
    state, graphs = page("x^2", "x+2")
    pick(state, "6", "6")
    state.run_action("graphs", f"tap:{screen_x(1)},{screen_y(1)}")
    assert labels(graphs, "analysis") == []
    state.run_action("graphs", f"tap:{screen_x(1)},{screen_y(1)}")
    assert labels(graphs, "analysis") == ["dy/dx=2"]


@pytest.mark.parametrize("text_scale", [1.0, 1.6, 2.2])
def test_the_prompt_and_the_lowest_labels_stay_on_the_plot(text_scale: float) -> None:
    """Simon, 2026-12-05: in Tablet view the plot's text is drawn larger (`text_scale`) and the
    prompt at the lower left was cut off by the plot's bottom edge; so were the trace's readout
    and the y axis's lowest value."""
    state, graphs = page("x^2-4")
    graphs.text_scale = text_scale

    def bottoms(layer: str) -> list[float]:
        found = graphs.scene(WIDTH, HEIGHT).layer(layer)
        assert found is not None
        return [
            shape.y + 1.2 * shape.size * text_scale  # about a line of Roboto
            for shape in found.shapes
            if isinstance(shape, Label)
        ]

    pick(state, "6", "1")
    assert bottoms("tool")
    assert max(bottoms("tool")) <= HEIGHT
    assert max(bottoms("grid")) <= HEIGHT
    state.key_event("Escape")
    pick(state, "5", "1")  # Trace > Graph trace
    assert graphs.tools.tool is Tool.TRACE
    assert max(bottoms("tool")) <= HEIGHT


@pytest.mark.parametrize(
    ("lower", "upper", "zero"),
    [(-3, 3, "(0,0)"), (-2.6, 1, "(0,0)"), (-1, 2.5, "(0,0)"), (-3, 1, "(-2,0)"), (-1, 3, "(0,0)")],
)
def test_zero_is_the_one_nearest_the_middle_of_the_bounds(
    lower: float, upper: float, zero: str
) -> None:
    """FR-GRAPH-003, R10-A1: on (x+2)x(x-2) Zero gives the zero nearest the middle of the
    bounds; of two equally near (the device went either way) the left one."""
    state, graphs = page("(x+2)*x*(x-2)")
    pick(state, "6", "1")
    for value in (lower, upper):
        for key in str(value):
            state.key_event(key)
        state.key_event("Enter")
    assert labels(graphs, "analysis") == [zero]


@pytest.mark.parametrize(
    ("lower", "upper", "crossing"),
    [(-3, 3, "(0,0)"), (-3, 1, "(0,0)"), (-0.5, 3, "(2.12,1.06)")],
)
def test_intersection_is_the_one_nearest_the_middle_of_the_bounds(
    lower: float, upper: float, crossing: str
) -> None:
    """FR-GRAPH-003, R10-A2: (x+2)x(x-2) and 0.5x cross at -2.12, 0 and 2.12."""
    state, graphs = page("(x+2)*x*(x-2)", "0.5x")
    pick(state, "6", "4")
    bound(state, lower)
    bound(state, upper)
    assert labels(graphs, "analysis") == [crossing]
