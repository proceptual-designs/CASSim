"""FR-GRAPH-003: Menu > Analyze graph > Analyze conics on a Noether Graphs page."""

import math

import pytest

from cassim.device.keys import Binding
from cassim.devices.nspire.document import loads
from cassim.devices.nspire.pages import graph_analyze, graph_context, graph_pick
from cassim.devices.nspire.pages.graphs import Graphs, graphs_of
from cassim.devices.nspire.ui.state import AppState
from cassim.doc.serialize import dumps
from cassim.graph import conics
from cassim.graph.scene import Segments

SIZE = (400, 400)
ELLIPSE = "(x-1)^2/25+(y+2)^2/9=1"


def _page(*relations: str) -> tuple[AppState, Graphs]:
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    graphs.scene(*SIZE)
    for text in relations:
        graphs.open_kind("relation")
        graphs.submit(graphs.active_index, text)
    return state, graphs


def _labels(graphs: Graphs, *kinds: str) -> list[str]:
    for kind in kinds:
        graph_analyze.perform(graphs, f"analyze:conic_{kind}")
        assert graphs.tools.message == ""
        assert graphs.tools.tool is None
    found = graph_analyze.point_labels(graphs, graph_pick.viewport(graphs))
    return [text for _, _, _, text in found]


def test_the_items_are_the_devices_in_its_order() -> None:
    """Run 13, AS10."""
    menu = graph_analyze.menu().items[-1]
    assert [(item.key, item.label) for item in menu.items] == [
        ("1", "Center"),
        ("2", "Vertices"),
        ("3", "Foci"),
        ("4", "Axes of symmetry"),
        ("5", "Directrix"),
        ("6", "Asymptotes"),
        ("7", "Radius"),
        ("8", "Eccentricity"),
        ("9", "Latus rectum"),
    ]


@pytest.mark.parametrize(
    ("equation", "kind", "labels"),
    [
        (ELLIPSE, "center", ["(1,-2)"]),
        (ELLIPSE, "vertices", ["(6,-2)", "(1,1)", "(-4,-2)", "(1,-5)"]),
        (ELLIPSE, "foci", ["(5,-2)", "(-3,-2)"]),
        (ELLIPSE, "axes", ["y=-2", "x=1"]),
        (ELLIPSE, "directrix", ["x=7.25", "x=-5.25"]),
        (ELLIPSE, "eccentricity", ["e=0.8"]),
        (ELLIPSE, "latus", ["length=3.6"]),
        ("x^2+y^2-6x+4y=12", "center", ["(3,-2)"]),
        ("x^2+y^2-6x+4y=12", "radius", ["r=5"]),
        ("x^2/9-y^2/4=1", "vertices", ["(3,0)", "(-3,0)"]),
        ("x^2/9-y^2/4=1", "asymptotes", ["y=0.667x", "y=-0.667x"]),
        ("y^2=8x", "directrix", ["x=-2"]),
        ("y^2=8x", "latus", ["length=8"]),
    ],
)
def test_each_feature_is_marked_with_its_label(equation: str, kind: str, labels: list[str]) -> None:
    _, graphs = _page(equation)
    assert sorted(_labels(graphs, kind)) == sorted(labels)


def test_a_parabola_that_is_a_function_is_a_conic() -> None:
    _, graphs = _page()
    graphs.select_empty_function()
    graphs.submit(graphs.active_index, "x^2/4")
    assert _labels(graphs, "foci", "directrix") == ["(0,1)", "y=-1"]


def test_with_two_conics_it_asks_which() -> None:
    _, graphs = _page("x^2+y^2=4", "(x-5)^2+y^2=1", "y=x")
    graph_analyze.perform(graphs, "analyze:conic_center")
    assert graph_analyze.prompt(graphs) == "graph?"
    graph_analyze.perform(graphs, "tap:{},{}".format(*graphs.window.to_screen(6, 0, *SIZE)))
    assert _labels(graphs) == ["(5,0)"]


def test_a_feature_the_conic_has_not_got_says_so() -> None:
    _, graphs = _page("x^2+y^2=4")
    graph_analyze.perform(graphs, "analyze:conic_asymptotes")
    assert graphs.tools.message == "This circle has no asymptotes"
    graph_analyze.key(graphs, Binding("enter", ""))
    assert graphs.tools.tool is None
    assert graphs.objects == []


def test_a_page_with_no_conic_says_what_is_needed() -> None:
    _, graphs = _page("y=x^3")
    graph_analyze.perform(graphs, "analyze:conic_foci")
    assert graphs.tools.message == graph_analyze.NEEDS_CONIC
    items = graph_analyze.menu(graphs).items[-1].items
    assert {(item.enabled, item.hint) for item in items} == {(False, graph_analyze.NEEDS_CONIC)}


def test_the_answers_follow_the_graph_and_are_saved() -> None:
    state, graphs = _page("x^2+y^2=4")
    assert _labels(graphs, "radius", "center") == ["r=2", "(0,0)"]
    names = [entry.name for entry in graphs.functions]
    graphs.submit(names.index("rel1"), "(x-1)^2+y^2=9")
    assert _labels(graphs) == ["r=3", "(1,0)"]
    again = graphs_of(loads(dumps(state.document)).current)
    assert again is not None
    assert again.objects == graphs.objects


def test_asking_twice_marks_once_and_an_answer_can_be_deleted() -> None:
    _, graphs = _page("x^2/9-y^2/4=1")
    assert len(_labels(graphs, "vertices", "vertices")) == 2
    graph_context.perform(graphs, "delete_object:0")
    assert _labels(graphs) == ["(-3,0)"]


def test_a_line_is_dashed_across_the_window() -> None:
    _, graphs = _page("x^2/9-y^2/4=1")
    _labels(graphs, "asymptotes")
    shapes = graph_analyze.object_shapes(graphs, graph_pick.viewport(graphs))
    lines = [shape for shape in shapes if isinstance(shape, Segments)]
    assert [line.stroke.dashed for line in lines] == [True, True]
    for line in lines:
        assert math.dist(*line.points) > SIZE[0]


def test_a_tilted_hyperbola_has_its_asymptotes() -> None:
    shape = conics.conic(conics.coefficients(lambda x, y: x * y - 1))
    lines = [answer.line for answer in conics.features(shape, conics.ASYMPTOTES)]
    assert {(abs(line.a), abs(line.b), line.c) for line in lines if line} == {(1, 0, 0), (0, 1, 0)}
