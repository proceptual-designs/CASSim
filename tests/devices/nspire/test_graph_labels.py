"""Every kind of graph has a label on the plot by default (FR-GRAPH-001; Simon, 2026-12-25)."""

from typing import cast

import pytest

from cassim.app.theme import DARK
from cassim.core.session import Session
from cassim.devices.nspire.pages import graph_context, graph_curves, graph_pick
from cassim.devices.nspire.pages.graphs import Graphs
from cassim.devices.nspire.ui.graphs_view import GraphsView
from cassim.graph.sampling import Window
from cassim.graph.scene import Polyline

SIZE = (400.0, 440.0)
KINDS = {
    "relation": (("x^2+y^2=9",), "x{}^{2}+y{}^{2}=9"),
    "parametric": (("3*cos(t)", "2*sin(t)"), r"\mathbf{y1}(t)="),
    "polar": (("2+2*cos(θ)",), r"\mathbf{r1}(\theta)="),
    "scatter": (("xs", "ys"), r"(\mathbf{x}\mathbf{s},\mathbf{y}\mathbf{s})"),
    "sequence": (("n/2", ""), r"\mathbf{u1}(n)="),
    "diffeq": (("0.5*y1", "0", "1"), r"\mathbf{y1\_1}"),
}


def _graphs(kind: str, *texts: str) -> tuple[Graphs, str]:
    session = Session()
    session.eval("xs:={1,2,3}")
    session.eval("ys:={2,4,6}")
    graphs = Graphs(session)
    entry = graphs.add_curve(kind)
    graphs.submit(graphs.functions.index(entry), *texts)
    assert not entry.error
    return graphs, entry.name


def _view(graphs: Graphs) -> GraphsView:
    view = GraphsView(DARK, lambda *_: None, lambda: 1.0)
    view.refresh(graphs, *SIZE)
    return view


@pytest.mark.parametrize("kind", KINDS)
def test_each_kind_of_graph_is_labelled_in_its_colour_beside_it(kind: str) -> None:
    texts, shown = KINDS[kind]
    graphs, name = _graphs(kind, *texts)
    view = _view(graphs)
    (latex, _, _), label = view._labels[name]
    assert shown in latex
    left, top, across, tall = view._label_boxes[name]
    assert left >= 0
    assert top >= 0
    assert left + across <= SIZE[0]
    # its top or bottom left corner is by a point of the graph
    window, entry = graphs.window, next(e for e in graphs.functions if e.name == name)
    size = view._width, view._plot_height
    points = [window.to_screen(*p, *size) for p in graph_curves.drawn_points(graphs, entry)]
    assert min(max(abs(left - x), min(abs(top + tall - y), abs(top - y))) for x, y in points) < 25
    assert label.left == left


@pytest.mark.parametrize("kind", KINDS)
def test_a_label_is_hidden_from_the_graph_menu_and_dragged(kind: str) -> None:
    graphs, name = _graphs(kind, *KINDS[kind][0])
    view = _view(graphs)
    left, top = view._label_boxes[name][:2]
    found = graph_pick.pick(graphs, left + 8, top + 8, graph_pick.MOUSE)
    assert found is not None
    assert (found.kind, found.which) == (graph_pick.LABEL, name)
    graph_context.perform(graphs, f"label_toggle:{name}")
    view.refresh(graphs, *SIZE)
    assert name not in view._labels
    graph_context.perform(graphs, f"label_toggle:{name}")
    graphs.label_places[name] = (-5.0, 5.0)
    view.refresh(graphs, *SIZE)
    assert view._label_boxes[name][:2] == graphs.window.to_screen(-5, 5, 400, view._plot_height)


def test_a_circles_label_is_outside_it_to_the_upper_right() -> None:
    graphs, name = _graphs("relation", "x^2+y^2=9")
    view = _view(graphs)
    left, top, _, tall = view._label_boxes[name]
    window = graphs.window
    x = window.x_min + left / 400 * (window.x_max - window.x_min)
    y = window.y_max - (top + tall) / view._plot_height * (window.y_max - window.y_min)
    assert x > 1
    assert y > 1
    assert x * x + y * y > 8


def test_a_graph_off_the_window_has_no_label_and_one_partly_off_does() -> None:
    graphs, name = _graphs("relation", "(x-12)^2+y^2=9")
    assert name in _view(graphs)._labels
    graphs, name = _graphs("relation", "(x-30)^2+y^2=9")
    assert name not in _view(graphs)._labels


def test_a_field_with_no_starting_point_has_no_label() -> None:
    """The device names a solution, not the field (R12-AF6)."""
    graphs, name = _graphs("diffeq", "0.5*y1", "", "")
    assert name not in _view(graphs)._labels


def test_a_changed_relation_changes_its_label() -> None:
    graphs, name = _graphs("relation", "x^2+y^2=9")
    view = _view(graphs)
    index = [entry.name for entry in graphs.functions].index(name)
    graphs.submit(index, "y<x+1")
    view.refresh(graphs, *SIZE)
    assert r"\lt" in view._labels[name][0][0]


def test_a_pan_moves_the_label_without_following_the_line_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    graphs, name = _graphs("relation", "x^2+y^2=9")
    view = _view(graphs)
    before = cast("float", view._labels[name][1].left)
    monkeypatch.setattr(graph_curves, "label_anchor", None)  # not called while rough
    view.rough = True
    graphs.set_window(Window(-8, 12, graphs.window.y_min, graphs.window.y_max))
    view.refresh(graphs, *SIZE)
    assert view._labels[name][1].left == pytest.approx(before - 40)


def test_a_scatter_label_names_its_lists_beside_the_last_dot() -> None:
    """R13-AT6: `(xs,ys)`, and `s1:user-defined` for lists typed in."""
    graphs, name = _graphs("scatter", "{1,2,3}", "{2,4,1}")
    entry = next(e for e in graphs.functions if e.name == name)
    assert entry.latex == r"\mathbf{s1}\text{:user-defined}"
    assert graph_curves.label_anchor(graphs, entry) == (3, 1)
    graphs.set_window(Window(0, 2.5, 0, 5))  # the last dot is off the window
    assert graph_curves.label_anchor(graphs, entry) == (2, 4)


@pytest.mark.parametrize(
    ("relation", "dotted"), [("y<x+1", True), ("y>x+1", True), ("y≤x+1", False), ("y=x+1", False)]
)
def test_the_edge_of_a_strict_inequality_is_dotted(relation: str, dotted: bool) -> None:
    """R13-AD1."""
    graphs, name = _graphs("relation", relation)
    entry = next(e for e in graphs.functions if e.name == name)
    assert graphs._stroke(entry).dotted is dotted
    layer = graphs.scene(400, 400).layer("curves")
    assert layer is not None
    # The dots start again in each piece: in the short pieces of a relation's line they made it
    # look solid, so a dotted edge is one long line
    lines = [shape for shape in layer.shapes if isinstance(shape, Polyline)]
    assert [len(line.points) > 50 for line in lines] == ([True] if dotted else [])


@pytest.mark.parametrize(("relation", "below"), [("y<x-4", True), ("y<4-x", False)])
def test_a_label_is_on_the_side_its_line_does_not_go(relation: str, below: bool) -> None:
    """R13-AT2: `y<x+1` has its label just under the line."""
    graphs, name = _graphs("relation", relation)
    view = _view(graphs)
    left, top, across, tall = view._label_boxes[name]
    entry = next(e for e in graphs.functions if e.name == name)
    size = view._width, view._plot_height
    points = [graphs.window.to_screen(*p, *size) for p in graph_curves.drawn_points(graphs, entry)]
    assert not any(left < x < left + across and top < y < top + tall for x, y in points)
    assert (min(points, key=lambda p: abs(p[0] - left))[1] <= top + 1) is below
