"""FR-GRAPH-002, FR-GRAPH-008: what the pointer is on, on a Graphs page (`graph_pick`), and
fuzz tests of the rule (Simon, 2026-12-05: "Sometimes selecting the label / point / graph can
be tricky and the wrong element gets selected for moving").

The oracle here is written apart from `graph_pick`: a curve's distance from dense sampling, a
box's from plain geometry, and the rule as the module's docstring states it.
"""

import math
from collections.abc import Callable

import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st

from cassim.core.session import Session
from cassim.devices.nspire.pages import (
    graph_actions,
    graph_analyze,
    graph_context,
    graph_drag,
    graph_pick,
)
from cassim.devices.nspire.pages.graph_analyze import AnalysisObject
from cassim.devices.nspire.pages.graphs import Graphs
from cassim.graph.sampling import Window

WIDTH, HEIGHT = 400.0, 300.0
type Function = Callable[[float], float]


def _graphs(functions: list[Function], *, axes: bool = False) -> Graphs:
    """A page whose functions are plain Python (no engine), drawn WIDTH by HEIGHT."""
    graphs = Graphs(Session())
    graphs.show_axes = axes
    graphs.set_window(Window(-10, 10, -7.5, 7.5))
    graphs.scene(WIDTH, HEIGHT)
    graphs.functions = []
    for index, function in enumerate(functions):
        entry = graphs._entry(f"f{index + 1}")
        entry.expression = "x"  # a stand-in: only `compiled` is drawn and picked
        entry.compiled = function  # ty: ignore[invalid-assignment]
        graphs.functions.append(entry)
    return graphs


def _true_curve_distance(function: Function, x: float, y: float, reach: float) -> float:
    """The distance from (x, y) to the curve, from samples every 1/50 px across the reach (a
    jump of more than the plot's height between samples is a pole, not a line)."""
    window = Window(-10, 10, -7.5, 7.5)
    best = math.inf
    previous: tuple[float, float] | None = None
    steps = int(2 * (reach + 2) * 50)
    for n in range(steps + 1):
        sx = x - reach - 2 + n / 50
        gx = window.x_min + sx * (window.x_max - window.x_min) / WIDTH
        try:
            value = function(gx)
        except ArithmeticError, ValueError:
            previous = None
            continue
        if not math.isfinite(value):
            previous = None
            continue
        here = window.to_screen(gx, value, WIDTH, HEIGHT)
        best = min(best, math.hypot(here[0] - x, here[1] - y))
        if previous is not None and abs(here[1] - previous[1]) < HEIGHT:
            # the line between two samples 1/50 px apart, for a steep curve
            (ax, ay), (bx, by) = previous, here
            dx, dy = bx - ax, by - ay
            t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy or 1)))
            best = min(best, math.hypot(ax + t * dx - x, ay + t * dy - y))
        previous = here
    return best


# ---- a few cases worked by hand ---------------------------------------------------------------


def test_a_steep_curve_is_taken_from_the_side() -> None:
    """The old test looked only straight up and down from the pointer: 4 px to the left of a
    line with a screen slope of 50 it was 200 px away, and the curve could not be taken."""
    graphs = _graphs([lambda x: 37.5 * x])  # 50 px up for each px across
    x, y = graphs.window.to_screen(0.1, 3.75, WIDTH, HEIGHT)
    found = graph_pick.pick(graphs, x - 4, y)
    assert found is not None
    assert (found.kind, found.which) == ("curve", "0")
    assert found.distance == pytest.approx(4 * 50 / math.hypot(1, 50), abs=0.05)
    assert graph_actions.curve_at(graphs, x - 4, y) == 0


def test_a_pole_is_not_a_line() -> None:
    """tan x has no line up its asymptote: the pointer there takes nothing."""
    graphs = _graphs([math.tan])
    x, _ = graphs.window.to_screen(math.pi / 2, 0, WIDTH, HEIGHT)
    assert graph_pick.pick(graphs, x, HEIGHT / 2 - 40) is None
    assert graph_pick.pick(graphs, x + 0.3, HEIGHT / 2 + 40) is None


def test_on_a_label_the_label_wins_over_the_curve_under_it() -> None:
    graphs = _graphs([lambda x: 0.0])
    graphs.label_boxes["f1"] = (100.0, 140.0, 80.0, 20.0)  # across the x axis line y = 150
    found = graph_pick.pick(graphs, 120, 150)
    assert found is not None
    assert (found.kind, found.which) == ("label", "f1")
    found = graph_pick.pick(graphs, 120, 162)  # 2 px under the label, 12 px off the curve
    assert found is not None
    assert found.kind == "label"
    found = graph_pick.pick(graphs, 90, 150)  # left of the label, on the curve
    assert found is not None
    assert found.kind == "curve"


def test_a_point_on_its_curve_is_taken_near_its_dot() -> None:
    graphs = _graphs([lambda x: x / 2])
    graphs.objects.append(AnalysisObject("point", ("f1",), (2.0,)))
    sx, sy = graphs.window.to_screen(2, 1, WIDTH, HEIGHT)
    found = graph_pick.pick(graphs, sx + 3, sy + 3)
    assert found is not None
    assert (found.kind, found.which) == ("point", "0")
    found = graph_pick.pick(graphs, sx + 30, sy - 15 * 30 / 40)  # along the curve, off the dot
    assert found is not None
    assert found.kind == "curve"


def test_a_finger_reaches_further_than_a_mouse() -> None:
    graphs = _graphs([lambda x: 0.0])
    assert graph_pick.pick(graphs, 50, 150 + 15, graph_pick.MOUSE) is None
    found = graph_pick.pick(graphs, 50, 150 + 15, graph_pick.TOUCH)
    assert found is not None
    assert found.kind == "curve"


def test_an_axis_is_taken_only_when_nothing_else_is_in_reach() -> None:
    graphs = _graphs([lambda x: math.sin(x) / 10], axes=True)  # runs along the x axis
    found = graph_pick.pick(graphs, 300, 150)
    assert found is not None
    assert found.kind == "curve"
    graphs.functions.clear()
    found = graph_pick.pick(graphs, 300, 152)
    assert found is not None
    assert (found.kind, found.which) == ("axis", "x")
    assert graph_context.target_at(graphs, 300, 152) == "axis"


def test_the_keypad_grab_takes_a_label_and_the_arrows_move_it_as_one_undo_step() -> None:
    """FR-GRAPH-008: with the keypad's pointer on a curve's label, ctrl+click takes the label
    (not the curve under it); the arrows move it about two pixels a press (1/160 of the width,
    R10-A4); Enter lets it go; ctrl+Z puts it back."""
    from cassim.device.keys import Binding  # noqa: PLC0415

    graphs = _graphs([lambda x: 0.0])
    graphs.label_boxes["f1"] = (100.0, 140.0, 80.0, 20.0)
    assert graph_drag.grab(graphs, 110, 150)
    assert graphs.tools.grab is not None
    assert graphs.tools.grab.target == ("label", "f1")
    for _ in range(4):
        graph_drag.key(graphs, Binding("right"))
    graph_drag.key(graphs, Binding("enter"))
    assert graphs.tools.grab is None
    moved = graphs.label_places["f1"]
    assert graphs.window.to_screen(*moved, WIDTH, HEIGHT)[0] == pytest.approx(100 + 4 * WIDTH / 160)
    assert graphs.functions[0].expression == "x"  # the curve was not touched
    assert graphs.undo()
    assert "f1" not in graphs.label_places


def test_esc_lets_a_held_label_go_where_it_is() -> None:
    """R9-G4: Esc lets what is held go and keeps the move; ctrl+Z takes it back."""
    from cassim.device.keys import Binding  # noqa: PLC0415

    graphs = _graphs([lambda x: 0.0])
    graphs.label_boxes["f1"] = (100.0, 140.0, 80.0, 20.0)
    graph_drag.grab(graphs, 110, 150)
    graph_drag.key(graphs, Binding("down"))
    assert "f1" in graphs.label_places
    graph_drag.key(graphs, Binding("escape"))
    assert graphs.tools.grab is None
    assert "f1" in graphs.label_places
    assert graphs.undo()
    assert "f1" not in graphs.label_places


def test_with_dragging_graphs_off_a_curve_is_not_taken_but_a_label_is() -> None:
    """Simon, 2026-12-05: a setting to turn curve dragging off; labels and points still move."""
    graphs = _graphs([lambda x: 0.0])
    graphs.drag_curves = False
    assert not graph_drag.press(graphs, 50, 150, "keypad")
    assert graph_drag.grab(graphs, 50, 150)  # the keypad's click takes the plane instead
    assert graphs.tools.grab is not None
    assert graphs.tools.grab.target == (graph_drag.PLANE, "")
    graphs.tools.grab = None
    graphs.label_boxes["f1"] = (100.0, 140.0, 80.0, 20.0)
    assert graph_drag.grab(graphs, 110, 150)
    assert graphs.tools.grab is not None
    assert graphs.tools.grab.target == ("label", "f1")
    graphs.tools.grab = None
    assert graph_pick.CURVE not in graph_pick.drag_kinds(graphs, touch=False)
    graphs.drag_curves = True
    assert graph_pick.CURVE in graph_pick.drag_kinds(graphs, touch=False)
    assert graph_pick.CURVE not in graph_pick.drag_kinds(graphs, touch=True)


# ---- fuzzing ----------------------------------------------------------------------------------

coefficients = st.floats(-3, 3, allow_nan=False)


@st.composite
def curves(draw: st.DrawFn) -> Function:
    kind = draw(st.sampled_from(("line", "steep", "parabola", "sine", "tan", "step")))
    a, b, c = draw(coefficients), draw(coefficients), draw(coefficients)
    match kind:
        case "line":
            return lambda x: a * x + b
        case "steep":
            slope = draw(st.floats(20, 2000)) * (1 if a >= 0 else -1)
            return lambda x: slope * (x - b)
        case "parabola":
            return lambda x: a * (x - b) ** 2 + c
        case "sine":
            return lambda x: 3 * math.sin((a or 1) * x) + b
        case "tan":
            return lambda x: math.tan(x - b)
        case _:
            return lambda x: c + (2 if x > b else -2)


@st.composite
def scenes(draw: st.DrawFn) -> Graphs:
    graphs = _graphs(draw(st.lists(curves(), min_size=0, max_size=3)))
    for index in range(draw(st.integers(0, 2))):
        if not graphs.functions:
            break
        graphs.label_boxes[graphs.functions[index % len(graphs.functions)].name] = (
            draw(st.floats(0, WIDTH - 60)),
            draw(st.floats(0, HEIGHT - 20)),
            draw(st.floats(20, 120)),
            draw(st.floats(14, 24)),
        )
    for _ in range(draw(st.integers(0, 2))):
        if graphs.functions:
            name = draw(st.sampled_from([entry.name for entry in graphs.functions]))
            graphs.objects.append(AnalysisObject("point", (name,), (draw(st.floats(-9, 9)),)))
    graphs.show_axes = draw(st.booleans())
    return graphs


pointers = st.tuples(st.floats(0, WIDTH), st.floats(0, HEIGHT))
reaches = st.sampled_from((graph_pick.MOUSE, graph_pick.TOUCH, graph_pick.KEYPAD))


def _oracle_distance(graphs: Graphs, found: graph_pick.Target, x: float, y: float) -> float:
    """How far the pointer is from the thing, worked out here."""
    if found.kind == "curve":
        compiled = graphs.functions[int(found.which)].compiled
        assert compiled is not None
        return _true_curve_distance(compiled, x, y, 60)
    if found.kind == "point":
        (sx, sy) = found.anchor
        return max(0.0, math.hypot(sx - x, sy - y) - graph_pick.DOT)
    if found.kind == "axis":
        ox, oy = graphs.window.to_screen(0, 0, WIDTH, HEIGHT)
        return abs(y - oy) if found.which == "x" else abs(x - ox)
    box = next(b for k, w, b, _ in graph_pick.boxes(graphs) if (k, w) == (found.kind, found.which))
    left, top, width, height = box
    return math.hypot(max(left - x, 0, x - left - width), max(top - y, 0, y - top - height))


def _limit(found: graph_pick.Target, reach: graph_pick.Reach) -> float:
    """The furthest the rule lets that kind be taken from."""
    return {
        "curve": reach.curve,
        "point": reach.point,
        "axis": reach.axis,
    }.get(found.kind, reach.box + reach.least)


@settings(max_examples=300, deadline=None)
@given(scenes(), pointers, reaches)
def test_nothing_far_away_is_picked(graphs: Graphs, pointer: tuple[float, float], reach) -> None:
    found = graph_pick.pick(graphs, *pointer, reach)
    if found is None:
        return
    distance = _oracle_distance(graphs, found, *pointer)
    assert distance <= _limit(found, reach) + 0.5
    assert found.distance == pytest.approx(distance, abs=0.6)


@settings(max_examples=300, deadline=None)
@given(scenes(), pointers, reaches)
def test_the_pick_follows_the_rule(graphs: Graphs, pointer: tuple[float, float], reach) -> None:
    """Something the pointer is on beats everything; else the nearest; axes last."""
    found = graph_pick.candidates(graphs, *pointer, reach)
    picked = graph_pick.pick(graphs, *pointer, reach)
    if not found:
        assert picked is None
        return
    assert picked is not None
    on = [target for target in found if target.on]
    if on:
        assert picked.on
        assert picked.distance == min(target.distance for target in on)
        return
    others = [target for target in found if target.kind != "axis"]
    if others:
        assert picked.kind != "axis"
        assert picked.distance == min(target.distance for target in others)
    else:
        assert picked.kind == "axis"


@settings(max_examples=200, deadline=None)
@given(scenes(), pointers)
def test_a_finger_finds_whatever_a_mouse_finds(
    graphs: Graphs, pointer: tuple[float, float]
) -> None:
    by_mouse = {
        (t.kind, t.which) for t in graph_pick.candidates(graphs, *pointer, graph_pick.MOUSE)
    }
    by_finger = {
        (t.kind, t.which) for t in graph_pick.candidates(graphs, *pointer, graph_pick.TOUCH)
    }
    # Except an axis near the origin: a finger leaves the axes alone within its reach of the
    # origin, where a drag stays a pan (`max(AXIS_ORIGIN_GAP, reach.axis)`), a mouse within 10 px
    ox, oy = graphs.window.to_screen(0, 0, WIDTH, HEIGHT)
    x, y = pointer
    if abs(x - ox) <= graph_pick.TOUCH.axis:
        by_mouse.discard(("axis", "x"))
    if abs(y - oy) <= graph_pick.TOUCH.axis:
        by_mouse.discard(("axis", "y"))
    assert by_mouse <= by_finger


@settings(max_examples=200, deadline=None)
@given(scenes(), st.data(), reaches)
def test_a_pointer_on_a_label_takes_that_label(
    graphs: Graphs,
    data: st.DataObject,
    reach,
) -> None:
    assume(graphs.label_boxes)
    name = data.draw(st.sampled_from(sorted(graphs.label_boxes)))
    left, top, width, height = graphs.label_boxes[name]
    x = data.draw(st.floats(left, left + width))
    y = data.draw(st.floats(top, top + height))
    others = [
        b
        for kind, which, b, _ in graph_pick.boxes(graphs)
        if (kind, which) != ("label", name)
        and b[0] <= x <= b[0] + b[2]
        and b[1] <= y <= b[1] + b[3]
    ]
    points = [p for p in graph_pick.points(graphs) if math.hypot(p[1] - x, p[2] - y) <= 10]
    assume(not others and not points)  # nothing else drawn on that spot
    found = graph_pick.pick(graphs, x, y, reach)
    assert found is not None
    assert (found.kind, found.which) == ("label", name)


@settings(max_examples=200, deadline=None)
@given(scenes(), st.floats(5, WIDTH - 5), reaches)
def test_a_pointer_on_a_curve_takes_a_curve_through_that_spot(
    graphs: Graphs,
    x: float,
    reach,
) -> None:
    assume(graphs.functions)
    entry = graphs.functions[0]
    assert entry.compiled is not None
    gx = graphs.window.x_min + x * 20 / WIDTH
    try:
        value = entry.compiled(gx)
    except ArithmeticError:
        return
    _, y = graphs.window.to_screen(gx, value, WIDTH, HEIGHT)
    assume(5 <= y <= HEIGHT - 5)
    clear = all(
        not (b[0] - 20 <= x <= b[0] + b[2] + 20 and b[1] - 20 <= y <= b[1] + b[3] + 20)
        for *_, b, _ in graph_pick.boxes(graphs)
    ) and all(math.hypot(p[1] - x, p[2] - y) > 30 for p in graph_pick.points(graphs))
    assume(clear)
    found = graph_pick.pick(graphs, x, y, reach)
    assert found is not None
    assert found.kind == "curve"
    assert found.distance <= 0.75  # this curve, or another through the same spot


def test_a_drag_from_a_worked_out_point_takes_nothing_so_it_pans() -> None:
    """Simon, 2026-12-05: a drag that starts on a zero or a maximum pans the plane ("I think
    move (pan) the graph"), not the curve under it; beside it the curve is still taken, and a
    kept point that slides is still taken. The keypad's click takes nothing there either."""
    graphs = _graphs([lambda x: x])
    graphs.objects.append(AnalysisObject("zero", ("f1",), (-2.0, 2.0)))  # (0, 0): (200, 150)
    kinds = graph_pick.drag_kinds(graphs, touch=False)
    assert graph_pick.drag_target(graphs, 201, 149, graph_pick.MOUSE, kinds) is None
    assert not graph_drag.press(graphs, 201, 149, "keypad")
    assert graph_drag.grab(graphs, 201, 149)  # the keypad's click takes the plane there
    assert graphs.tools.grab is not None
    assert graphs.tools.grab.target == (graph_drag.PLANE, "")
    graphs.tools.grab = None
    beside = graph_pick.drag_target(graphs, 260, 90, graph_pick.MOUSE, kinds)
    assert beside is not None
    assert beside.kind == graph_pick.CURVE
    graphs.objects.append(AnalysisObject("point", ("f1",), (3.0,)))  # (3, 3): (260, 90)
    kept = graph_pick.drag_target(graphs, 260, 90, graph_pick.MOUSE, kinds)
    assert kept is not None
    assert kept.kind == graph_pick.POINT


def _typed(expression: str, function: Function) -> Graphs:
    graphs = _graphs([function])
    graphs.functions[0].expression = expression
    return graphs


def test_dragging_a_traced_point_draws_no_second_point_at_the_pointer() -> None:
    """TIN-G11 (Simon, 2026-12-07): "when dragging a traced point it shows an extra point
    following the mouse". The point slides along its curve, and nothing is drawn at the
    pointer itself (FR-GRAPH-008)."""
    graphs = _graphs([lambda x: x])
    graphs.objects.append(AnalysisObject("point", ("f1",), (3.0,)))  # (3, 3): (260, 90)
    assert graph_drag.press(graphs, 260, 90, "mouse")
    graph_drag.move(graphs, 300, 200)  # well off the curve: x = 5
    assert graphs.objects[0].bounds == pytest.approx((5.0,))
    view = graph_pick.viewport(graphs)
    assert graph_drag.grab_shapes(graphs, view, lambda _: "ink") == ()
    graph_drag.release(graphs)


def test_a_minimum_on_the_vertex_does_not_keep_the_vertex_from_being_dragged() -> None:
    """TIN-G11 (Simon, 2026-12-07; decision 0034, item 19 as amended): Minimum on x² sits on
    the vertex; a drag from it takes the parabola and translates it (the four-way cursor), and
    the minimum goes with it, worked out again (FR-GRAPH-003, FR-GRAPH-008)."""
    graphs = _typed("x^2", lambda x: x * x)
    graphs.objects.append(AnalysisObject("minimum", ("f1",), (-3.0, 3.0)))  # (0, 0): (200, 150)
    kinds = graph_pick.drag_kinds(graphs, touch=False)
    found = graph_pick.drag_target(graphs, 201, 149, graph_pick.MOUSE, kinds)
    assert found is not None
    assert found.kind == graph_pick.CURVE
    assert graph_drag.hover(graphs, 201, 149) == graph_drag.MOVE
    assert graph_drag.press(graphs, 201, 149, "mouse")
    graph_drag.move(graphs, 241, 119)  # 2 right, 1.5 up
    graph_drag.release(graphs)
    assert graphs.functions[0].expression == "(x-2)^2+1.5"
    assert graphs.objects[0].bounds == pytest.approx((-1.0, 5.0))
    outcome = graph_analyze_result(graphs, 0)
    assert outcome == pytest.approx((2.0, 1.5), abs=1e-6)
    assert graphs.undo()  # one step: the function and its minimum go back together
    assert graphs.functions[0].expression == "x^2"
    assert graphs.objects[0].bounds == pytest.approx((-3.0, 3.0))


def graph_analyze_result(graphs: Graphs, index: int) -> tuple[float, float] | None:
    outcome = graph_analyze.result(graphs, graphs.objects[index])
    return None if outcome is None else outcome.point


def test_a_maximum_on_a_sine_crest_takes_the_sine_to_stretch_it() -> None:
    """Decision 0034, item 19 as amended: a sine's maximum is its stretch handle, so a drag
    from a worked-out maximum there stretches the sine (FR-GRAPH-008)."""
    graphs = _typed("2*sin(x)", lambda x: 2 * math.sin(x))
    graphs.objects.append(AnalysisObject("maximum", ("f1",), (0.0, 3.0)))  # (π/2, 2)
    x, y = 200 + 10 * math.pi, 110
    found = graph_pick.drag_target(graphs, x, y, graph_pick.MOUSE, graph_pick.DRAGGED)
    assert found is not None
    assert found.kind == graph_pick.CURVE
    assert graph_drag.hover(graphs, x, y) == graph_drag.STRETCH


def test_a_zero_away_from_the_vertex_still_pans() -> None:
    """TIN-G17: Zero on x²-4 at (2, 0) is not on the vertex (0, -4), so a drag from it takes
    nothing and pans; the axis under it is not taken either (FR-GRAPH-002)."""
    graphs = _typed("x^2-4", lambda x: x * x - 4)
    graphs.show_axes = True
    graphs.objects.append(AnalysisObject("zero", ("f1",), (0.0, 5.0)))  # (2, 0): (240, 150)
    kinds = graph_pick.drag_kinds(graphs, touch=False)
    assert graph_pick.drag_target(graphs, 241, 149, graph_pick.MOUSE, kinds) is None
    assert graph_drag.hover(graphs, 241, 149) == ""
    assert not graph_drag.press(graphs, 241, 149, "mouse")


def test_a_worked_out_point_on_a_hidden_curve_does_not_take_it() -> None:
    graphs = _typed("x^2", lambda x: x * x)
    graphs.functions[0].visible = False
    graphs.objects.append(AnalysisObject("minimum", ("f1",), (-3.0, 3.0)))
    assert graph_pick.drag_target(graphs, 201, 149, graph_pick.MOUSE, graph_pick.DRAGGED) is None


def test_by_touch_a_worked_out_vertex_still_pans() -> None:
    """A quick finger drag never takes a curve (decision 0034, item 21), on a vertex too."""
    graphs = _typed("x^2", lambda x: x * x)
    graphs.objects.append(AnalysisObject("minimum", ("f1",), (-3.0, 3.0)))
    assert graph_drag.target(graphs, 201, 149, "touch") is None
    found = graph_drag.target(graphs, 201, 149, "hold")
    assert found is not None
    assert found.kind == graph_pick.CURVE
