"""Relations in x and y on a Noether Graphs page (FR-GRAPH-001; emulator-graphs2 D15)."""

import math

import pytest

from cassim.device.engine import EngineCore, RemoteSession, graph_compile_op
from cassim.devices.nspire.document import loads
from cassim.devices.nspire.pages.graphs import RELATION, Graphs, graphs_of, split_relation
from cassim.devices.nspire.ui.state import EQUATION_TEMPLATES, AppState
from cassim.doc.serialize import dumps
from cassim.graph import implicit
from cassim.graph.sampling import Viewport, Window
from cassim.graph.scene import Fill, Segments, Stroke


def _graphs_page() -> tuple[AppState, Graphs]:
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    return state, graphs


def _menu(state: AppState, *keys: str) -> None:
    state.key_event("F2")
    for key in keys:
        state.key_event(key)


def _type(state: AppState, text: str) -> None:
    for character in text:
        state.key_event(character)


def _shapes(graphs: Graphs) -> list[object]:
    layer = graphs.scene(400, 400).layer("curves")
    assert layer is not None
    return list(layer.shapes)


def _segment_points(graphs: Graphs) -> list[tuple[float, float]]:
    """The relation's curve in graph units, on a 400 by 400 plot."""
    window = graphs.window
    return [
        (
            window.x_min + sx * (window.x_max - window.x_min) / 400,
            window.y_max - sy * (window.y_max - window.y_min) / 400,
        )
        for shape in _shapes(graphs)
        if isinstance(shape, Segments)
        for sx, sy in shape.points
    ]


@pytest.mark.parametrize(
    ("typed", "found"),
    [
        ("x^2+y^2=9", ("(x^2+y^2)-(9)", "=")),
        ("y<x+1", ("(y)-(x+1)", "<")),
        ("y>=x^2", ("(y)-(x^2)", "≥")),
        ("y≤2", ("(y)-(2)", "≤")),
        ("x=3", ("(x)-(3)", "=")),
        ("y=sin(x)|x>0", ("(y)-(sin(x))|x>0", "=")),
        ("y=x and x>0", ("(y)-(x)|x>0", "=")),
        ("y=f(x=1)", ("(y)-(f(x=1))", "=")),  # a symbol inside brackets is not the relation's
    ],
)
def test_a_relation_splits_at_its_one_top_level_symbol(typed: str, found: tuple[str, str]) -> None:
    assert split_relation(typed) == found


@pytest.mark.parametrize("typed", ["x+y", "0<x<1", "=3", "y="])
def test_text_without_one_whole_relation_is_not_a_relation(typed: str) -> None:
    assert split_relation(typed) is None


def test_menu_relation_draws_a_circle() -> None:
    """Menu > 3 Graph entry/edit > 2 Relation: `rel1(x,y)`, a relation typed in, Enter."""
    state, graphs = _graphs_page()
    _menu(state, "3", "2")
    entry = graphs.functions[graphs.active_index]
    assert (entry.kind, entry.name, entry.prompts) == (RELATION, "rel1", ("rel1(x,y):",))
    assert not entry.has_span
    _type(state, "x*x+y*y=9")
    state.key_event("Enter")
    assert entry.error == ""
    assert entry.drawn
    points = _segment_points(graphs)
    assert len(points) > 100
    assert all(abs(math.hypot(x, y) - 3) < 0.05 for x, y in points)
    assert not any(isinstance(shape, Fill) for shape in _shapes(graphs))  # `=`: no region
    assert not graphs.session.is_defined("rel1")  # no function is defined


def test_an_inequality_shades_its_side() -> None:
    """`y<x+1`: the line, and the region below it shaded (emulator-graphs2 D15)."""
    _, graphs = _graphs_page()
    graphs.open_kind(RELATION)
    index = graphs.active_index
    graphs.submit(index, "y<x+1")
    entry = graphs.functions[index]
    assert entry.error == ""
    assert (entry.symbol, entry.drawn) == ("<", True)
    assert all(abs(y - (x + 1)) < 0.05 for x, y in _segment_points(graphs))
    fills = [shape for shape in _shapes(graphs) if isinstance(shape, Fill)]
    assert fills
    window = graphs.window
    for fill in fills:
        for sx, sy in fill.points:
            x = window.x_min + sx * (window.x_max - window.x_min) / 400
            y = window.y_max - sy * (window.y_max - window.y_min) / 400
            assert y <= x + 1 + 0.15  # below the line, to within a cell


def test_text_without_a_relation_symbol_says_what_to_type() -> None:
    _, graphs = _graphs_page()
    graphs.open_kind(RELATION)
    index = graphs.active_index
    graphs.submit(index, "x+y")
    entry = graphs.functions[index]
    assert "relation" in entry.error
    assert not entry.drawn


def test_a_jump_is_not_drawn_as_a_crossing() -> None:
    """`y=tan(x)`'s g changes sign across each asymptote too; no segment is drawn there."""
    viewport = Viewport(Window(-3, 3, -3, 3), 300, 300)
    shapes = implicit.curve(lambda x, y: y - math.tan(x), viewport, Stroke("curve1", 2))
    assert shapes
    for sx, _ in shapes[0].points:
        x = -3 + 6 * sx / 300
        assert abs(abs(x) - math.pi / 2) > 0.03


def test_a_template_opens_a_relation_with_its_form() -> None:
    """Menu > 3 > 3 Equation templates > 3 Circle > 1 Center form."""
    state, graphs = _graphs_page()
    _menu(state, "3", "3", "3", "1")
    entry = graphs.functions[graphs.active_index]
    assert entry.kind == RELATION
    assert EQUATION_TEMPLATES["Center form"] == "(x-h)^2+(y-k)^2=r^2"
    assert entry.editing.editor.linear() == "(x-h)^(2)+(y-k)^(2)=r^(2)"  # powers as typed
    assert not entry.drawn  # its letters are to be replaced first


def test_the_engine_compiles_a_relation_in_x_and_y() -> None:
    remote = RemoteSession(0)
    engine = EngineCore()
    graphs = Graphs(remote)
    graphs.window = Window(-5, 5, -5, 5)
    graphs.open_kind(RELATION)
    index = graphs.active_index
    graphs.submit(index, "x^2+y^2=4")
    entry = graphs.functions[index]
    assert entry.error == "Plotting…"
    sent = remote.take()
    name = f"rel1@{graphs.number}"  # another page can have a rel1 too
    assert sent == [graph_compile_op(name, "(x^2+y^2)-(4)", "x", "y")]
    remote.accept(sent, engine.apply(0, sent))
    graphs.update()
    assert entry.error == ""
    assert entry.drawn
    assert all(abs(math.hypot(x, y) - 2) < 0.05 for x, y in _segment_points(graphs))


def test_a_relation_is_saved_and_drawn_again_when_opened() -> None:
    state, graphs = _graphs_page()
    graphs.open_kind(RELATION)
    graphs.submit(graphs.active_index, "y>=x^2")
    reopened = graphs_of(loads(dumps(state.document)).current)
    assert reopened is not None
    found = [entry for entry in reopened.functions if entry.kind == RELATION and entry.expression]
    assert [(entry.name, entry.symbol, entry.drawn) for entry in found] == [("rel1", "≥", True)]


def test_a_relation_leaves_a_users_own_rel1_alone() -> None:
    """Review: a relation was compiled as rel1 and then `DelVar rel1`, deleting a variable of
    the user's by that name. It is compiled under an internal name."""
    state, graphs = _graphs_page()
    session = state.document.problems[0].session
    session.eval("rel1:=7")
    _menu(state, "3", "2")
    entry = graphs.functions[graphs.active_index]
    _type(state, "x*x+y*y=9")
    state.key_event("Enter")
    assert entry.drawn
    assert session.is_defined("rel1")
    assert [row.text for row in session.variables() if row.name == "rel1"] == ["7"]
