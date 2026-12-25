"""◆ ▸ Dynamic Graph's sliders (FR-GRAPH-005, FR-CPD-003), against ClassPad check 6, AV10."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from tests.devices.classpad.test_classpad_main import started, type_entry
from tests.devices.classpad.test_classpad_traced import app_with

from cassim.devices.classpad import document, dynamic
from cassim.devices.classpad.ui.app import ClassPadApp

LINE = ("y=", "a*x^2+b", "")


def settle(app: ClassPadApp) -> None:
    page: Any = app.page
    page.run_tasks()


def at(app: ClassPadApp, x: float, name: str = "y1") -> float:
    function = app.graph.named(name).compiled
    assert function is not None
    return function(x)


def opened(*lines: tuple[str, str, str]) -> ClassPadApp:
    app = app_with(*lines)
    app.graph_menu_action("dynamic")
    settle(app)
    return app


def test_the_letters_of_a_line() -> None:
    assert dynamic.letters("a*x^2+b*x+a") == ["a", "b"]
    assert dynamic.letters("sin(k*x)+π+ⅇ^(x)") == ["k"]
    assert dynamic.letters("{x^2-a,b}|0<x<c") == ["a", "b", "c"]
    assert dynamic.letters("a*(") == dynamic.letters("a*") == []


def test_each_letter_starts_at_one_and_the_graph_is_drawn() -> None:
    """AV10: a and b undefined draw nothing; Dynamic Graph gives each a bar at 1, and a stored 0
    is replaced."""
    app = app_with(LINE)
    assert app.graph.named("y1").compiled is None
    app.calculator.session.store_numbers({"b": 0.0})
    app.graph_menu_action("dynamic")
    settle(app)
    assert [(s.name, s.value) for s in app.sliders] == [("a", 1), ("b", 1)]
    assert at(app, 2) == pytest.approx(5)
    assert [name for name, _ in app.graph.shown()] == ["y1"]
    assert app.slider_box.visible


def test_moving_a_bar_draws_the_graph_again() -> None:
    """AV10: ▶ takes a from 1 to 2; the second letter's ◀ takes it from 1 to 0."""
    app = opened(LINE)
    app.move_slider("a", 2)
    app.move_slider("b", 0)
    settle(app)
    assert at(app, 2) == pytest.approx(8)
    assert app.slider_bars["a"][0].value == "a=2"
    bar = app.slider_bars["a"][1]
    app.move_slider("a", 3.4)  # a drag gives any number: the nearest step
    settle(app)
    assert app.sliders[0].value == 3
    assert app.slider_bars["a"][1] is bar  # the same control, or a drag would be cut short


def test_a_bar_stops_at_its_ends() -> None:
    slider = dynamic.Slider("a")
    assert slider.to(99)
    assert slider.value == 10
    assert not slider.to(11)
    assert slider.to(-99)
    assert slider.value == -10


def test_only_the_lines_with_the_letter_are_worked_out_again() -> None:
    app = opened(LINE, ("y=", "x", ""))
    other = app.graph.named("y2").compiled
    app.move_slider("a", 5)
    settle(app)
    assert app.graph.named("y2").compiled is other


def test_a_parametric_graph_and_a_shaded_one_follow() -> None:
    app = opened(("xt=", "a*cos(t)", "b*sin(t)"), ("y◆", "{0,c}|0<x<4", ""))
    assert [s.name for s in app.sliders] == ["a", "b", "c"]
    app.move_slider("b", 3)
    app.move_slider("c", 7)
    settle(app)
    second, upper = app.graph.named("y1").compiled2, app.graph.named("y2").compiled2
    assert second is not None
    assert upper is not None
    assert second(1.5707963) == pytest.approx(3)
    assert upper(1) == 7


def test_no_letter_says_so_and_closing_leaves_the_graph() -> None:
    app = opened(("y=", "x^2", ""))
    shell: Any = app.shell
    assert shell.notices[-1] == (dynamic.TITLE, dynamic.NONE_FOUND)
    assert app.sliders == []
    app = opened(LINE)
    app.move_slider("a", 4)
    settle(app)
    app.close_dynamic()
    assert not app.slider_box.visible
    assert at(app, 1) == pytest.approx(5)


def test_clear_all_takes_the_bars_away() -> None:
    app = opened(LINE)
    app.clear_graph_editor()
    settle(app)
    assert app.sliders == []


def test_a_document_keeps_the_bars() -> None:
    app = opened(LINE)
    app.move_slider("a", -3)
    settle(app)
    kept = document.loads(app._dump("d"))
    assert kept.sliders == (("a", -3.0), ("b", 1.0))
    again = started()
    page: Any = again.page
    page.run_task(again.open_document, kept)
    page.run_tasks()
    assert at(again, 1) == pytest.approx(-2)
    assert [s.name for s in again.sliders] == ["a", "b"]


def test_a_damaged_bar_is_left_out() -> None:
    saved = [["a", 2], ["a", 3], ["x", 1], ["sin", 1], ["b", "2"], ["c"], ["d", 99], ["2", 1], 5]
    assert [(s.name, s.value) for s in dynamic.load(saved)] == [("a", 2), ("d", 10)]
    assert dynamic.load(None) == []


def test_the_arrows_are_named_buttons() -> None:
    """A screen reader finds each arrow, and it moves its own bar."""
    app = opened(LINE)
    box: Any = app.slider_box.content
    rows = box.controls[0].controls
    buttons = {c.label: c.content for row in rows for c in row.controls if hasattr(c, "button")}
    assert list(buttons) == ["a down by 1", "a up by 1", "b down by 1", "b up by 1"]
    buttons["a up by 1"].on_click(None)
    buttons["b down by 1"].on_click(None)
    settle(app)
    assert [s.value for s in app.sliders] == [2, 0]


def reopened(app: ClassPadApp) -> ClassPadApp:
    again = started()
    asyncio.run(again._open(document.loads(app._dump("d"))))
    settle(again)
    return again


def test_the_letters_outlast_their_bars_in_the_document() -> None:
    """Review of the 2026-12-25 batch: a graph in `a` drew nothing after a reload once its bars
    were closed (FR-DOC-003)."""
    app = opened(LINE)
    app.move_slider("a", 3)
    settle(app)
    app.close_dynamic()
    again = reopened(app)
    assert again.sliders == []
    assert at(again, 2) == pytest.approx(13)
    type_entry(app, "5⇒a")  # changed since: the document has what it is now
    assert document.loads(app._dump("d")).variables["a"] == "5"
    type_entry(app, "DelVar a")
    assert "a" not in document.loads(app._dump("d")).variables


def test_a_line_that_calls_a_changed_line_follows_too() -> None:
    app = opened(("y=", "y2(x)+1", ""), ("y=", "a*x", ""), ("y=", "y1(x)+y2(x)", ""))
    app.move_slider("a", 4)
    settle(app)
    assert [at(app, 2, name) for name in ("y1", "y2", "y3")] == pytest.approx([9, 8, 17])


def test_the_lines_that_follow_come_after_those_they_use() -> None:
    lines = {"y1": ["y2(x)+y3(x)"], "y2": ["y3(x)"], "y3": ["a*x"], "y4": ["b*x"], "y5": ["x"]}
    assert dynamic.followers(lines, {"a"}) == ["y3", "y2", "y1"]
    assert dynamic.followers(lines, {"b"}) == ["y4"]
    loop = {"y1": ["y2(x)+a"], "y2": ["y1(x)"], "y3": ["x+("]}
    assert sorted(dynamic.followers(loop, {"a"})) == ["y1", "y2"]


def test_table_to_list_is_kept_in_the_document() -> None:
    app = app_with(LINE)
    page: Any = app.page
    page.run_task(app._save_list, "heights", [1.0, 2.5])
    page.run_tasks()
    again = reopened(app)
    type_entry(again, "sum(heights)")
    assert again.area.pairs[-1].text == "7/2"


def test_damaged_variables_are_left_out() -> None:
    assert document._variables({"a": "1", "b": 2, "c d": "3", "e": " "}) == {"a": "1"}
    assert document._variables([1]) == {}
