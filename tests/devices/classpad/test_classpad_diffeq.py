"""DiffEq-Graph, the Differential Equation Graph application (UG ch. 5; ClassPad check 6 AY4):
solutions checked against exact ones. FR-CPD-003."""

from __future__ import annotations

import asyncio
import math
from collections.abc import Callable
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st
from tests.devices.classpad.test_classpad_main import started

from cassim.devices.classpad import diffeq_graph as model
from cassim.devices.classpad import document
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad.ui.app import APP_LABELS, DIFFEQ_APP, ClassPadApp
from cassim.graph.sampling import Viewport, Window
from cassim.graph.scene import Stroke

SPAN = (-7.7, 7.7)


def one(f: Callable[[float, float], float]) -> model.System:
    def slopes(x: float, state: model.State) -> model.State | None:
        try:
            return (f(x, state[0]),)
        except ArithmeticError, ValueError:
            return None

    return slopes


@pytest.mark.parametrize(
    ("f", "exact", "x0"),
    [
        (lambda _, y: 0.5 * y, lambda x: math.exp(0.5 * x), 0.0),  # AY4
        (lambda x, _: math.cos(x), math.sin, 0.0),
        (lambda x, y: x - y, lambda x: x - 1 + 2 * math.exp(-x), 0.0),
        (lambda _, y: y * (1 - y), lambda x: 1 / (1 + math.exp(-x)), 0.0),  # logistic
    ],
)
def test_first_order_solutions_match_the_exact_ones(
    f: Callable[[float, float], float], exact: Callable[[float], float], x0: float
) -> None:
    points = model.solution(one(f), x0, (exact(x0),), SPAN)
    assert (points[0][0], points[-1][0]) == pytest.approx(SPAN)
    for x, (y,) in points:
        assert y == pytest.approx(exact(x), rel=1e-5, abs=1e-5)


def test_a_solution_stops_at_an_asymptote() -> None:
    """y' = 1/x from (1, 0) is ln x, for x > 0 only; y' = y² from (0, 1) is 1/(1 - x)."""
    log = model.solution(one(lambda x, _: 1 / x), 1.0, (0.0,), SPAN)
    assert 0 < log[0][0] < 0.06
    assert log[-1][1][0] == pytest.approx(math.log(7.7), abs=1e-5)
    square = model.solution(one(lambda _, y: y * y), 0.0, (1.0,), SPAN)
    assert 0.9 < square[-1][0] < 1
    assert all(y > 0 for _, (y,) in square)


def test_a_solution_stops_at_a_vertical_tangent() -> None:
    """y' = -x/y from (0, 2): the upper half of a circle."""
    circle = model.solution(one(lambda x, y: -x / y), 0.0, (2.0,), SPAN)
    assert -2 < circle[0][0] < -1.9
    assert 1.9 < circle[-1][0] < 2
    assert all(x * x + y * y == pytest.approx(4, abs=1e-3) for x, (y,) in circle)


def test_a_wild_equation_stops_and_does_not_hang() -> None:
    calls = 0

    def wild(x: float, _: float) -> float:
        nonlocal calls
        calls += 1
        return math.sin(1e5 * x)

    model.solution(one(wild), 0.0, (0.0,), SPAN)
    assert calls <= 120_000


def test_a_second_order_equation_as_a_system() -> None:
    """AY4: y1' = y2, y2' = -y1 from (0, 1, 0) is the cosine."""
    points = model.solution(lambda _, s: (s[1], -s[0]), 0.0, (1.0, 0.0), SPAN)
    assert all(s[0] == pytest.approx(math.cos(x), abs=1e-5) for x, s in points)


def test_the_solution_direction() -> None:
    f = one(lambda _, y: y)
    assert model.solution(f, 0.0, (1.0,), SPAN, model.FORWARD)[0][0] == 0
    assert model.solution(f, 0.0, (1.0,), SPAN, model.BACKWARD)[-1][0] == 0
    assert len(model.solution(f, 9.0, (1.0,), SPAN, model.FORWARD)) == 1  # past the range


@given(st.floats(-3, 3), st.floats(-3, 3), st.floats(-2, 2))
def test_a_linear_equation_from_any_point(x0: float, y0: float, k: float) -> None:
    points = model.solution(one(lambda _, y: k * y), x0, (y0,), (-4, 4))
    for x, (y,) in points:
        assert y == pytest.approx(y0 * math.exp(k * (x - x0)), rel=1e-3, abs=1e-3)


VIEW = Viewport(Window(-6, 6, -3, 3), 240, 120)


def test_the_field_points_the_right_way() -> None:
    pen = Stroke("axis", 1)
    (lines,) = model.vectors(lambda _x, _y: (1, 1), VIEW, 12, pen, heads=False)
    assert len(lines.points) == 12 * 6 * 2
    (x0, y0), (x1, y1) = lines.points[:2]
    assert x1 > x0
    assert y1 < y0  # up the screen
    assert ((x0 + x1) / 2, (y0 + y1) / 2) == pytest.approx((10, 10))
    (arrows,) = model.vectors(lambda _x, _y: (1, 1), VIEW, 12, pen, heads=True)
    assert len(arrows.points) == 3 * len(lines.points)
    assert model.vectors(lambda _x, _y: (0, 0), VIEW, 12, pen, heads=True) == []
    assert model.vectors(lambda _x, _y: None, VIEW, 12, pen, heads=True) == []


def test_a_phase_planes_arrows_are_longer_where_it_moves_faster() -> None:
    """Check 7, BF1: x' = y, y' = -x, until Unit Vectors is ticked."""

    def lengths(*, unit: bool) -> list[float]:
        pen = Stroke("axis", 1)
        (found,) = model.vectors(lambda x, y: (y, -x), VIEW, 12, pen, heads=False, unit=unit)
        ends = found.points
        return [math.dist(ends[at], ends[at + 1]) for at in range(0, len(ends), 2)]

    grown, same = lengths(unit=False), lengths(unit=True)
    middle, corner = 2 * 12 + 6, 0
    assert grown[corner] == pytest.approx(1.05 * 20)
    assert 0 < grown[middle] < grown[middle + 2] < grown[corner]
    (found,) = model.vectors(
        lambda x, y: (y, -x), VIEW, 12, Stroke("axis", 1), heads=False, unit=False
    )
    shares = []
    for (ax, ay), (bx, by) in zip(found.points[::2], found.points[1::2], strict=True):
        x, y = (ax + bx) / 40 - 6, 3 - (ay + by) / 40
        shares.append(math.dist((ax, ay), (bx, by)) / math.hypot(x, y))
    assert max(shares) == pytest.approx(min(shares))  # in step all the way (check 8, CO8)
    assert max(same) == pytest.approx(min(same))


def test_a_curve_is_drawn_in_pieces_and_never_far_out() -> None:
    points = [(0.0, 0.0), (1.0, 1e9), (2.0, 1e9), (3.0, 0.0), (4.0, 1.0)]
    first, second = model.curve(points, VIEW, Stroke("ink", 1))
    assert len(first.points) == 2
    assert len(second.points) == 3
    assert all(-120 <= y <= 240 for piece in (first, second) for _, y in piece.points)


def test_what_is_typed_and_kept() -> None:
    editor = model.Editor()
    assert editor.to_dict() == {}
    assert model.right_side("y'=x+y", ("y'",)) == "x+y"
    assert model.right_side(" x+y ", ("y'",)) == "x+y"
    editor.kind = model.NTH
    assert editor.start_names() == ("xi", "y1i")
    editor.equations[model.NTH][:2] = ["y2", "-y1"]
    assert editor.order() == 2
    assert editor.start_names() == ("xi", "y1i", "y2i")
    editor.add(["0", "1", "0"])
    editor.steps, editor.window = 20, (0, 5, -1, 1)
    assert model.Editor.from_dict(editor.to_dict()) == editor
    for _ in range(20):
        editor.add(["0"])
    assert len(editor.conditions[model.NTH]) == model.MOST_CONDITIONS
    bad = {"kind": "9th", "window": [1, 0, 0, 1], "steps": 999, "times": [5, 0, 1], "field": 3}
    assert model.Editor.from_dict(bad) == model.Editor()
    assert model.window_error(0, 0, 0, 1)


# ---- the application --------------------------------------------------------------------------


def opened(*equations: str, kind: str = model.FIRST, handheld: bool = True) -> ClassPadApp:
    app = started()
    app.show_app(DIFFEQ_APP)
    if handheld:
        app.cassim_action("view:handheld")
    app.diffeq.menu(f"type:{kind}")
    for at, text in enumerate(equations):
        app.diffeq.fill(f"eq:{at}", text)
    return app


def drawn(app: ClassPadApp, *starts: tuple[str, ...]) -> list[list[model.Point]]:
    app.diffeq.show_tab(model.IC)
    app.diffeq.editor.conditions[app.diffeq.editor.kind].clear()
    for start in starts:
        app.diffeq.editor.add(start)
    app.diffeq.show_tab(model.IC)  # a box for each
    assert asyncio.run(app.diffeq.make_graph())
    assert app.diffeq.drawn is not None
    return app.diffeq.drawn.curves


@pytest.mark.parametrize("handheld", [True, False])
def test_the_emulators_first_order_graph(handheld: bool) -> None:
    app = opened("y'=0.5y", handheld=handheld)
    (curve,) = drawn(app, ("0", "1"))
    assert curve[-1] == pytest.approx((7.7, math.exp(3.85)), rel=1e-5)
    graph = app.diffeq.drawn
    assert graph is not None
    assert app.diffeq._direction(graph, 0, 2) == pytest.approx((1, 1))
    assert len(app.diffeq.scene(graph, 12).layers) == 2


def test_the_guides_three_curves_and_ticks() -> None:
    """Examples 0501 and 0502: y' = y^2 - x from (0, 0), (0, 0.5) and (0, 1)."""
    app = opened("y^2-x")
    assert len(drawn(app, ("0", "0"), ("0", "0.5"), ("0", "1"))) == 3
    app.diffeq._tick(1, on=False)
    assert asyncio.run(app.diffeq.make_graph())
    assert app.diffeq.drawn is not None
    assert [row for row, _ in app.diffeq.drawn.starts] == [0, 2]


def test_the_guides_phase_plane() -> None:
    """Examples 0503 and 0504: x' = x, y' = -y from (1, 1) is xy = 1."""
    app = opened("x", "-y", kind=model.SECOND)
    (curve,) = drawn(app, ("1", "1"))
    assert all(x * y == pytest.approx(1, rel=1e-4) for x, y in curve)
    assert curve[-1][0] == pytest.approx(math.exp(7.7), rel=1e-4)


def test_an_nth_order_system_even_with_graphs_of_the_same_names() -> None:
    """AY4's cosine, and the guide's y'' = x - y; Graph & Table's y1 and y2 do not get in."""
    app = opened("y2", "-y1", kind=model.NTH)
    asyncio.run(app.calculator.define_graph("y1", "x^2"))
    asyncio.run(app.calculator.define_graph("y2", "5"))
    (curve,) = drawn(app, ("0", "1", "0"))
    assert all(y == pytest.approx(math.cos(x), abs=1e-5) for x, y in curve)
    app.diffeq.menu(f"type:{model.NTH}")
    app.diffeq.fill("eq:1", "x-y1")
    (curve,) = drawn(app, ("0", "1", "0"))
    assert all(y == pytest.approx(x + math.cos(x) - math.sin(x), abs=1e-5) for x, y in curve)


def test_each_nth_line_filled_brings_another_up_to_ten() -> None:
    """Check 7, BF1: y = y as five lines, and all ten."""
    app = opened(kind=model.NTH)
    view = app.diffeq
    assert view.names() == ["eq:0"]
    for at in range(9):
        view.fill(f"eq:{at}", f"y{at + 2}")
        assert view.names()[-1] == f"eq:{at + 1}"
    view.fill("eq:9", "y1")
    assert len(view.names()) == 10
    assert list(view.boxes) == view.names()
    (curve,) = drawn(app, ("0", *["1"] * 10))  # every derivative is y: ⅇ^x
    assert curve[-1][1] == pytest.approx(math.exp(7.7), rel=1e-4)
    view.show_tab(model.DIFFEQ)
    view.fill("eq:9", "")
    view.fill("eq:8", "")
    assert len(view.names()) == 9


def test_the_zoom_menu_and_edits_ticks() -> None:
    """Check 7, BF4."""
    app = opened("x", "y", kind=model.SECOND)
    drawn(app, ("0", "1"))
    view, start = app.diffeq, model.DEFAULT_WINDOW
    view.menu("zoom_in")
    assert view.editor.window == pytest.approx([each / 2 for each in start])
    view.menu("previous")
    assert view.editor.window == start
    view.menu("previous")
    view.menu("original")
    assert view.editor.window == start
    view.menu("zoom_out")
    view.menu("square")
    width, height = view._size()
    x_min, x_max, y_min, y_max = view.editor.window
    assert (y_max - y_min) / (x_max - x_min) == pytest.approx(height / width)
    view.menu("quick")
    view.menu("box")
    view.drag_start(width / 2, height / 4)
    view.drag(width, height / 2)
    assert view.drawn is not None
    view.scene(view.drawn, 12)
    view.drag_end()
    assert view.editor.window == pytest.approx((0, 7.7, 0, 2.2566 / 2))
    window = view.editor.window
    view.menu("box")
    view.drag_start(5, 5)
    view.drag(7, 90)  # too thin to be a box
    view.drag_end()
    assert (view.editor.window, view.mode) == (window, "pan")

    def ticks() -> list[str]:
        items = [str(getattr(item, "content", "")) for item in view.menus[0].controls]
        return [item for item in items if item[:1] in "☑☐" and item]

    assert ticks() == ["☑ Arrows", "☐ Unit Vectors"]
    view.menu("unit")
    view.menu("arrows")
    assert (view.editor.unit, view.editor.field) == (True, model.LINE)
    assert ticks() == ["☐ Arrows", "☑ Unit Vectors"]
    assert model.Editor.from_dict(view.editor.to_dict()).unit


def test_an_exact_solution_drawn_over_it() -> None:
    app = opened("0.5y")
    app.diffeq.show_tab(model.GRAPHS)
    app.diffeq.fill("fn:0", "e^(0.5x)".replace("e", "\u2147"))
    app.diffeq._tick(0, on=True)
    (curve,) = drawn(app, ("0", "1"))
    assert app.diffeq.drawn is not None
    ((_, function),) = app.diffeq.drawn.functions
    assert all(function(x) == pytest.approx(y, rel=1e-5) for x, y in curve)


def test_what_will_not_do_is_said(monkeypatch: pytest.MonkeyPatch) -> None:
    app = opened()
    notices: list[str] = []
    monkeypatch.setattr(app.shell, "notice", lambda _title, text: notices.append(text))
    assert not asyncio.run(app.diffeq.make_graph())
    app.diffeq.fill("eq:0", "x+")
    assert not asyncio.run(app.diffeq.make_graph())
    app.diffeq.fill("eq:0", "x")
    app.diffeq.editor.add(["fish(", "0"])
    assert not asyncio.run(app.diffeq.make_graph())
    app.diffeq.menu("trace")
    assert "type an equation" in notices[0].lower()
    assert len(notices) == 4
    assert app.diffeq.drawn is None


def test_a_start_point_added_dragged_and_the_graph_panned() -> None:
    app = opened("0.5y")
    (before,) = drawn(app, ("0", "1"))
    view = app.diffeq
    graph = view.drawn
    assert graph is not None
    width, height = view._size()
    view.menu("select")
    x, y = model.window_of(view.editor).to_screen(0, 1, width, height)
    view.drag_start(x + 5, y)
    view.drag(width / 2, height / 2 + 20)
    view.drag_end()
    assert graph.curves[0] != before
    assert float(view.editor.conditions[model.FIRST][0].values[1]) < 0
    window = view.editor.window
    view.drag_start(3, 3)  # not on a point: Select moves nothing
    view.drag(30, 30)
    view.drag_end()
    assert view.editor.window == window
    view.menu("pan")
    view.drag_start(10, 10)
    view.drag(10 + width / 10, 10)
    view.drag_end()
    assert view.editor.window[0] == pytest.approx(window[0] - 1.54)
    assert view.editor.window[2:] == pytest.approx(window[2:])
    view.menu("modify")
    view.tap(width / 2, height / 2)
    assert len(view.editor.conditions[model.FIRST]) == 2


def test_trace_the_keys_and_the_menus() -> None:
    app = opened("0.5y")
    drawn(app, ("0", "1"), ("0", "-1"))
    view = app.diffeq
    view.menu("trace")
    assert view.drawn is not None
    assert view.trace is not None
    assert view.drawn.curves[0][view.trace[1]] == pytest.approx((0, 1))
    view.press(kb.Key("right", action=kb.RIGHT))
    assert view.drawn.curves[0][view.trace[1]][0] > 0
    view.press(kb.Key("down", action=kb.DOWN))
    assert view.drawn.curves[1][view.trace[1]] == pytest.approx((0, -1))
    assert view.computer_key("Escape")
    assert view.drawn is None
    assert not view.close_window()
    view.show_tab(model.DIFFEQ)
    view.press(kb.Key("Clear", action=kb.CLEAR))
    view.press(kb.Key("4", "4"))
    assert view.lesson_entry() == "4"
    view.menu("cut")
    view.menu("paste")
    assert view.editor.equations[model.FIRST][0] == "4"
    view.show_tab(model.IC)
    view.focus = "ic:0:1"
    view.menu("delete_condition")
    assert len(view.editor.conditions[model.FIRST]) == 1
    view.menu("clear_all")
    assert view.names() == []
    app.tap_tool("Add condition")
    assert view.names() == ["ic:0:0", "ic:0:1"]


def test_view_window() -> None:
    app = opened("x", "y", kind=model.SECOND)
    app.diffeq.open_view_window()
    form: Any = app.screen_form
    form.set("steps", "99")
    form.on_press("OK")
    assert "1 to 40" in str(form.problems)
    form.set("steps", "20")
    form.set("xmax", "-9")
    form.on_press("OK")
    assert "max" in str(form.problems)
    form.set("xmax", "5")
    form.set("t0", "50")
    form.on_press("OK")
    assert "t0" in str(form.problems)
    form.set("t0", "1")
    form.on_press("OK")
    editor = app.diffeq.editor
    assert (editor.steps, editor.window[1], editor.times[0]) == (20, 5, 1)


def test_the_editor_comes_back_with_the_document() -> None:
    app = opened("0.5y")
    drawn(app, ("0", "1"))
    kept = document.loads(app.dump_document())
    other = started()
    asyncio.run(other.diffeq.load(kept.diffeq))
    assert other.diffeq.editor == model.Editor.from_dict(app.diffeq.editor.to_dict())
    assert asyncio.run(other.diffeq.make_graph())


def test_it_is_on_the_application_menu() -> None:
    assert APP_LABELS[DIFFEQ_APP] == "DiffEq-Graph"


def test_a_graph_wanted_while_one_is_made_is_made_after_it() -> None:
    """Review of the 2026-12-25 batch: a second quick tap added a condition with no curve."""
    app = opened("0.5*y")
    drawn(app, ("0", "1"))
    view = app.diffeq
    view.menu("modify")
    made = view.make_graph

    async def tapped_meanwhile() -> bool:
        view.make_graph = made
        width, height = view._size()
        view.tap(width / 4, height / 4)
        return await made()

    view.make_graph = tapped_meanwhile
    width, height = view._size()
    view.tap(width / 2, height / 2)
    page: Any = app.page
    page.run_tasks()
    assert view.drawn is not None
    ticked = [c for c in view.editor.conditions[model.FIRST] if c.ticked]
    assert len(view.drawn.curves) == len(ticked) == 3
    assert not view.drawing
