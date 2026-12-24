"""Cauchy's graphs are in Basic Format's angle unit (FR-GRAPH-001, FR-DEV-009)."""

import math
from typing import Any

import pytest
from tests.devices.classpad.test_classpad_main import define, started
from tests.devices.classpad.test_classpad_statistics import run

from cassim.devices.classpad import sequence_editor as model
from cassim.devices.classpad.graph_table import DEFAULT_THETA
from cassim.devices.classpad.ui.app import ClassPadApp
from cassim.graph.scene import Polyline


def turn(app: ClassPadApp) -> None:
    """The status bar's angle word: Rad, Deg, Gra."""
    app.toggle("angle")
    run(app)


def test_a_new_angle_unit_draws_the_graphs_again() -> None:
    app = started()
    define(app, "y1", "sin(x)")
    define(app, "y2", "diff(sin(x),x)")
    app.graph.draw()
    turn(app)  # Deg
    sine, slope = (app.graph.named(name).compiled for name in ("y1", "y2"))
    assert sine is not None
    assert slope is not None
    assert sine(90) == pytest.approx(1)
    assert slope(1) == pytest.approx((sine(1.001) - sine(0.999)) / 0.002, rel=1e-6)
    assert dict(app.graph.shown())["y1"] is sine
    assert app.graph.theta == (0, 360, 3)
    for _ in range(2):  # Gra, and Rad again
        turn(app)
    assert app.graph.theta == DEFAULT_THETA
    assert dict(app.graph.shown())["y1"](math.pi / 2) == pytest.approx(1)


def test_a_line_not_drawn_yet_waits_for_the_draw_button() -> None:
    app = started()
    define(app, "y1", "x")
    app.graph.draw()
    app.define_graph("y1", "sin(x)")  # stored with EXE, not drawn
    run(app)
    turn(app)
    assert dict(app.graph.shown())["y1"](5) == 5


def test_a_polar_graph_is_a_whole_turn_in_degrees() -> None:
    app = started()
    turn(app)
    app.graph.named("y1").kind = "r="
    define(app, "y1", "2")
    app.graph.draw()
    scene = app.graph.scene(300, 300, angle=app.calculator.settings.angle)
    points = [p for s in scene.layers[1].shapes if isinstance(s, Polyline) for p in s.points]
    window = app.graph.window
    left, _ = window.to_screen(-2, 0, 300, 300)
    right, _ = window.to_screen(2, 0, 300, 300)
    assert min(x for x, _ in points) == pytest.approx(left, abs=0.5)
    assert max(x for x, _ in points) == pytest.approx(right, abs=0.5)


def test_a_sequence_follows_the_angle_unit() -> None:
    app = started()
    line = app.seq.editor.lines(model.EXPLICIT)[0]
    page: Any = app.page
    page.run_task(app.seq._compile, model.EXPLICIT, 0, "sin(n)")
    run(app)
    unused = [0.0] * 6
    assert line.compiled is not None
    assert line.compiled(90, *unused) == pytest.approx(math.sin(90))
    turn(app)
    assert line.compiled(90, *unused) == pytest.approx(1)
