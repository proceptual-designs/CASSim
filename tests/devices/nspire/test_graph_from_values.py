# Requirements traced here: FR-PROG-002, FR-GRF-001, FR-RUN-011
"""Graphs of functions with a loop, which have no formula in x (Simon, 2026-12-29: an iterative
factorial would not graph)."""

import math
from time import perf_counter

import pytest
from tests.devices.nspire.test_code_pages_review import answered, stored

from cassim.core.builtin_names import is_function_name
from cassim.device import engine as engine_module
from cassim.device.code_text import definitions
from cassim.device.engine import (
    EngineCore,
    RemoteSession,
    check_op,
    eval_op,
    graph_points_op,
    local_session,
    wake_code,
)
from cassim.devices.nspire.pages import graph_analyze, graph_table, graph_tools
from cassim.devices.nspire.pages.graphs import Graphs, graphs_of
from cassim.devices.nspire.ui.state import AppState
from cassim.graph.sampled import Sampled, sample
from cassim.graph.sampling import Window

BASIC = "Define fac(n)=Func:Local i,p:p:=1:For i,1,n:p:=p*i:EndFor:Return p:EndFunc"
FOR = "def fac(n):\n    p = 1\n    for i in range(1, n + 1):\n        p = p * i\n    return p\n"
GUARD = FOR.replace("    p = 1\n", "    if n <= 0:\n        return 1\n    p = 1\n", 1)
WHILE = (
    "def fac(n):\n    p = 1\n    k = 1\n    while k < n:\n        k = k + 1\n"
    "        p = p * k\n    return p\n"
)
WINDOW = Window()


def drawn(source: str, line: str = "fac(x)") -> Graphs:
    state = stored(source, "p") if source.startswith("def") else AppState()
    if not source.startswith("def"):
        state.run_action("insert_linear", source)
        state.run_action("enter")
    state.run_action("add_page", "graphs")
    graphs = graphs_of(state.document.current)
    assert graphs is not None
    graphs.submit(0, line)
    graphs.update()
    return graphs


@pytest.mark.parametrize("source", [BASIC, FOR, GUARD, WHILE])
def test_an_iterative_factorial_is_graphed(source: str) -> None:
    entry = drawn(source).functions[0]
    assert entry.error == ""
    assert entry.compiled is not None
    xs = (-3.0, 0.0, 1.0, 2.0, 3.0, 4.0, 5.0)
    assert [entry.compiled(x) for x in xs] == [1, 1, 1, 2, 6, 24, 120]


def test_its_steps_are_not_joined() -> None:
    graphs = drawn(FOR)
    compiled = graphs.functions[0].compiled
    assert compiled is not None
    assert compiled(2.999) == 2
    assert compiled(3.001) == 6
    assert len(graphs.scene(318, 212).layers) > 0


def test_a_function_with_a_formula_keeps_it() -> None:
    graphs = drawn(FOR, "x^2")
    entry = graphs.functions[0]
    assert entry.sampled is None
    assert entry.source is not None


def test_a_branch_with_no_return_is_still_a_formula() -> None:
    graphs = drawn("Define half(x)=Func:If x<0:Return x:EndFunc", "half(x)")
    entry = graphs.functions[0]
    assert entry.sampled is None
    assert entry.compiled is not None
    assert entry.compiled(-2) == -2


def test_one_with_no_value_anywhere_says_why() -> None:
    entry = drawn(FOR, "fac(x+zz)").functions[0]
    assert entry.compiled is None
    assert "needs a real number" in entry.error


def test_moving_the_window_works_out_the_rest() -> None:
    graphs = drawn(FOR)
    graphs.set_window(Window(4, 6, 0, 200))
    graphs.update()
    points = graphs.functions[0].sampled
    assert points is not None
    assert points.window == graphs.window
    assert points.xs[0] <= 4
    assert points.xs[-1] >= 6
    assert points(5.5) == 120


def test_the_table_and_the_trace_are_exact_off_the_window() -> None:
    graphs = drawn(FOR)
    assert graph_table.value(graphs, "f1", 15.0) == math.factorial(15)
    assert graph_tools._value(graphs, graphs.functions[0], 12.3) == math.factorial(12)


def test_analyze_graph_says_that_it_needs_a_formula() -> None:
    graphs = drawn(FOR)
    graph_analyze.start(graphs, "zero")
    assert graphs.tools.picked == ["f1"]
    graph_analyze._set_bound(graphs, 0.0)
    assert graphs.tools.message == graph_analyze.NEEDS_FORMULA
    assert graphs.objects == []
    at = graph_analyze.AnalysisObject("point", ("f1",), (4.0,))
    assert graph_analyze.result(graphs, at) == graph_analyze.Result((4.0, 24.0))


def test_in_the_browser_the_engine_is_asked_once_for_a_window() -> None:
    session, engine = RemoteSession(0), EngineCore()
    answered(session, engine, eval_op(BASIC, approximate=False))
    graphs = Graphs(session)
    graphs.submit(0, "fac(x)")
    answered(session, engine)
    graphs.update()
    assert [op["op"] for op in session.outbox] == ["graph_points"]
    graphs.update()
    assert len(session.outbox) == 1
    assert graphs.functions[0].error  # Plotting…
    answered(session, engine)
    graphs.update()
    compiled = graphs.functions[0].compiled
    assert compiled is not None
    assert compiled(5) == 120
    assert not session.outbox
    assert not any(op["op"] == "graph_points" for op in session.journal)
    # a value that is not there yet: asked for once, and there after the reply
    assert graph_table.value(graphs, "f1", 15.0) is None
    assert graph_table.value(graphs, "f1", 15.0) is None
    assert len(session.outbox) == 1
    answered(session, engine)
    graphs.update()
    assert graph_table.value(graphs, "f1", 15.0) == math.factorial(15)


def test_values_of_the_function_before_are_dropped() -> None:
    session, engine = RemoteSession(0), EngineCore()
    answered(session, engine, eval_op(BASIC, approximate=False))
    graphs = Graphs(session)
    graphs.submit(0, "fac(x)")
    answered(session, engine)
    graphs.update()
    sent = session.take()
    graphs.submit(0, "x+1")
    session.accept(sent, engine.apply(0, sent))
    graphs.update()
    assert graphs.functions[0].compiled is None
    answered(session, engine)
    graphs.update()
    compiled = graphs.functions[0].compiled
    assert compiled is not None
    assert compiled(5) == 6


def test_the_op_is_checked_where_it_enters_the_engine() -> None:
    op = graph_points_op("f1", 3, window=WINDOW, at=(2.0,))
    assert check_op(dict(op)) == op
    for wrong in ({"name": "f1(1)"}, {"window": [1, 2]}, {"at": ["1"]}, {"number": "3"}):
        with pytest.raises(engine_module.EngineError):
            check_op({**op, **wrong})


SUMS = "Define s(n)=Func:Local i,t:If n≤0:Return:t:=0:For i,1,n:t:=t+i:EndFor:Return t:EndFunc"
ENDLESS = "Define g(x)=Func:While x≠1:x:=x-1:EndWhile:Return x:EndFunc"


def remote(source: str, line: str) -> tuple[Graphs, RemoteSession, EngineCore]:
    session, engine = RemoteSession(0), EngineCore()
    answered(session, engine, eval_op(source, approximate=False))
    graphs = Graphs(session)
    graphs.submit(0, line)
    answered(session, engine)
    graphs.update()
    return graphs, session, engine


def test_a_point_is_not_there_until_the_values_are() -> None:
    """The review of batch 2026-12-29: an AssertionError when such a document was opened."""
    graphs, session, engine = remote(BASIC, "fac(x)")
    at = graph_analyze.AnalysisObject("point", ("f1",), (4.0,))
    assert graphs.functions[0].sampled is not None
    assert graph_analyze.result(graphs, at) is None
    answered(session, engine)
    graphs.update()
    graph_analyze.result(graphs, at)
    answered(session, engine)
    graphs.update()
    assert graph_analyze.result(graphs, at) == graph_analyze.Result((4.0, 24.0))


def test_a_window_with_no_values_leaves_the_function_as_it_is() -> None:
    graphs = drawn(SUMS, "s(x)")
    assert graph_table.value(graphs, "f1", 3.0) == 6
    graphs.set_window(Window(-30, -10, -6, 6))
    graphs.update()
    assert graphs.functions[0].error == ""
    assert graph_table.value(graphs, "f1", 3.0) == 6
    graphs.set_window(WINDOW)
    graphs.update()
    compiled = graphs.functions[0].compiled
    assert compiled is not None
    assert compiled(4.0) == 10


def test_values_worked_out_before_go_with_the_next_window() -> None:
    graphs = drawn(SUMS, "s(x)")
    assert graph_table.value(graphs, "f1", 12.0) == 78
    assert not isinstance(graphs.session, RemoteSession)
    done = graphs.session.eval(SUMS.replace("Return t:", "Return 2*t:"))
    assert done.error is None
    graphs.set_window(Window(-9, 9, -6, 6))
    graphs.update()
    assert graph_table.value(graphs, "f1", 12.0) == 156


@pytest.mark.parametrize(
    "source", [ENDLESS, "def g(x):\n  while x != 1:\n    x = x - 1\n  return x\n"]
)
def test_a_loop_that_never_ends_does_not_hold_the_keys(source: str) -> None:
    session = local_session()
    wake_code(session)
    lines = (
        [source]
        if source is ENDLESS
        else definitions("python", source, "g", is_function_name).values()
    )
    for line in lines:
        assert session.eval(line).error is None
    ops = [graph_points_op("g", n, at=(n + 0.5,)) for n in range(1, 30)]
    allowed = engine_module.PointsTime()
    began = perf_counter()
    replies = [engine_module.graph_points(session, op, allowed) for op in ops]
    assert perf_counter() - began < 4  # 5 s each, before
    assert replies[0]["values"] == [(1.5, None)]
    assert replies[-1]["values"] == []
    assert replies[-1]["missed"] == [29.5]
    began = perf_counter()
    window = engine_module.graph_points(session, graph_points_op("g", 1, window=WINDOW))
    assert perf_counter() - began < 5
    assert len(window["values"]) > 10  # not all of the time on the first


def test_what_there_was_no_time_for_is_asked_for_again() -> None:
    graphs = drawn(BASIC)
    entry = graphs.functions[0]
    points = entry.sampled
    assert points is not None
    points.wanted.add(14.0)
    reply = engine_module.GraphPointsReply(
        name="f1", number=points.number, window=None, values=[], error=None, missed=[14.0]
    )
    graphs._take_points(entry, reply)
    assert graph_table.value(graphs, "f1", 14.0) == math.factorial(14)


# ---- the values ----------------------------------------------------------------------------------


def test_a_slow_function_is_drawn_from_what_there_was_time_for() -> None:
    asked: list[float] = []

    def slow(x: float) -> float:
        asked.append(x)
        return x

    found = sample(slow, WINDOW, lambda: len(asked) >= 30)
    assert len(found) == 30
    assert max(found) == pytest.approx(10, abs=1)  # across the window, not its left end
    assert min(found) == -10


def test_a_curve_is_smooth_with_the_values_a_browser_has_time_for() -> None:
    """About 200 in the time there is: bends come before the last of the even steps."""
    asked: list[float] = []

    def wave(x: float) -> float:
        asked.append(x)
        return math.sin(3 * x)

    points = Sampled(1)
    points.cover(WINDOW, sample(wave, WINDOW, lambda: len(asked) >= 200))
    off = max(abs(points(n / 97) - math.sin(3 * n / 97)) for n in range(-960, 961))
    height = WINDOW.y_max - WINDOW.y_min
    assert off < height / 400


def test_a_curve_is_close_to_its_values() -> None:
    points = Sampled(1)
    points.cover(WINDOW, sample(math.sin, WINDOW, lambda: False))
    for n in range(-95, 96):
        assert points(n / 9.7) == pytest.approx(math.sin(n / 9.7), abs=0.02)


def test_there_is_nothing_where_the_function_has_no_value() -> None:
    def root(x: float) -> float | None:
        return math.sqrt(x) if x >= 0 else None

    points = Sampled(1)
    points.cover(WINDOW, sample(root, WINDOW, lambda: False))
    for x in (-1.0, -0.01, 11.0):
        with pytest.raises(ValueError, match="no value"):
            points(x)
    assert points(0.0) == 0
    assert points(0.05) == pytest.approx(0.2236, abs=0.02)
