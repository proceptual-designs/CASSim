# Requirements traced here: FR-RUN-011, FR-PY-001, FR-PROG-002, FR-GRAPH-001, FR-NOTE-001
"""Pages of pseudocode and Python among a document's other pages: what the review of the
2026-12-28b batch found."""

from __future__ import annotations

import pytest

from cassim.device.engine import EngineCore, Op, RemoteSession, eval_op, graph_calc_op
from cassim.devices.nspire.document import loads
from cassim.devices.nspire.keymap import HANDHELD
from cassim.devices.nspire.pages.graphs import Graphs, graphs_of
from cassim.devices.nspire.pages.notes import Notes
from cassim.devices.nspire.pages.program import ProgramPage, program_of
from cassim.devices.nspire.pages.written import written_of
from cassim.devices.nspire.ui.state import AppState
from cassim.doc.serialize import dumps

DOUBLE = "def twice(x):\n    return 2 * x\n"
NOT_RUN = "has not run"


def answered(session: RemoteSession, engine: EngineCore, *more: Op) -> None:
    sent = [*session.take(), *more]
    session.accept(sent, engine.apply(session.id, sent))


def stored(source: str, name: str) -> AppState:
    state = AppState()
    state.show_wizard = lambda _: None
    state.run_action("add_page", "program")
    values = {"name": name, "kind": "Prgm", "language": "python", "library": "none"}
    assert state.finish_form(values) == []
    state.run_action("box_text", source)
    state.run_action("program", "store")
    return state


def reopened(state: AppState) -> AppState:
    opened = AppState()
    opened.document = loads(dumps(state.document))
    return opened


def code_page(state: AppState) -> ProgramPage:
    return next(p for p in map(program_of, state.document.problems[0].pages) if p is not None)


def graphs_page(state: AppState) -> Graphs:
    return next(p for p in map(graphs_of, state.document.problems[0].pages) if p is not None)


def test_run_goes_by_what_is_written_before_the_engine_has_answered() -> None:
    session = RemoteSession(0)
    page = ProgramPage(session, language="python", name="area")
    page.typed("def f(x):\n    return x\n")
    page.check(store=True)
    assert page.runs == "f"
    answered(session, EngineCore())
    page.take_replies()
    page.typed("def g(x):\n    return x\n")
    page.check(store=True)
    assert page.runs == "g"


def test_checking_without_storing_leaves_what_was_stored_its_name() -> None:
    state = stored("print(1)\n", "p")
    state.run_action("box_text", DOUBLE)
    state.run_action("program", "check")
    assert set(code_page(state).definitions) == {"p"}
    names = {row.name for row in reopened(state).document.problems[0].session.variables()}
    assert "p" in names
    assert "twice" not in names


def test_a_store_that_is_refused_leaves_what_was_stored_its_name() -> None:
    state = stored("print(1)\n", "p")
    state.document.problems[0].session.eval("twice:=1")
    state.document.problems[0].session.eval("Lock twice")
    state.run_action("box_text", DOUBLE)
    state.run_action("program", "store")
    page = code_page(state)
    assert page.mistaken
    assert set(page.definitions) == {"p"}
    assert set(code_page(reopened(state)).definitions) == {"p"}


@pytest.mark.parametrize(
    ("key", "text"),
    [("10x", "10**"), ("exp", "e**"), ("square", "**2"), ("ctrl+exp", "log()"), ("pow", "**")],
)
def test_the_calculators_powers_are_pythons(key: str, text: str) -> None:
    page = ProgramPage(None, language="python")
    assert page.perform(HANDHELD[key])
    assert page.text == text


def test_every_sign_a_key_puts_in_is_one_python_has() -> None:
    for name, binding in HANDHELD.items():
        if binding.action in ("insert", "insert_linear"):
            page = ProgramPage(None, language="python")
            page.perform(binding)
            assert not set(page.text) & set("^≤≥≠→πⅇⅈᴇ·√"), name


@pytest.mark.parametrize(
    ("kind", "lines"),
    [("function", ["twice(x)"]), ("polar", ["twice(θ)"]), ("relation", ["y=twice(x)"])],
)
def test_graphs_that_use_code_are_drawn_once_something_is_run(kind: str, lines: list[str]) -> None:
    state = stored(DOUBLE, "p")
    state.run_action("add_page", "graphs")
    graphs = graphs_page(state)
    graphs.perform_entry(f"kind:{kind}")
    for line in lines:
        state.run_action("insert_linear", line)
        state.run_action("enter")
    entry = next(e for e in graphs.functions if e.expression)
    assert not entry.error
    opened = reopened(state)
    graphs = graphs_page(opened)
    entry = next(e for e in graphs.functions if e.expression)
    graphs.update()
    assert NOT_RUN in entry.error
    opened.run_action("add_page", "calculator")
    opened.key_event("1")
    opened.key_event("Enter")
    graphs.update()
    assert not entry.error


def test_in_the_browser_a_graph_is_asked_for_again_when_code_wakes() -> None:
    session, engine = RemoteSession(0), EngineCore()
    page = ProgramPage(session, name="p", stored=DOUBLE, stored_as="p", stored_in="python")
    page.put_back()
    graphs = Graphs(session)
    graphs.submit(0, "twice(x)")
    answered(session, engine)
    graphs.update()
    assert NOT_RUN in graphs.functions[0].error
    answered(session, engine, eval_op("1+1", approximate=False))
    graphs.update()
    assert [op["op"] for op in session.outbox] == ["graph_compile"]
    answered(session, engine)
    graphs.update()
    assert not graphs.functions[0].error
    assert graphs.functions[0].compiled is not None
    graphs.update()
    assert not session.outbox  # once


def test_enter_in_a_math_box_wakes_code() -> None:
    opened = reopened(stored(DOUBLE, "p"))
    opened.run_action("add_page", "notes")
    notes = written_of(opened.document.current)
    assert isinstance(notes, Notes)
    opened.key_event("m", ctrl=True)
    opened.run_action("insert_linear", "twice(4)")
    opened.run_action("enter")
    assert "8" in notes.written()


def test_code_stays_awake_when_a_cancel_replays_the_problem() -> None:
    """A live entry that ran code is replayed as its answer, which wakes nothing itself."""
    session, engine = RemoteSession(0), EngineCore()
    page = ProgramPage(session, name="p", stored=DOUBLE, stored_as="p", stored_in="python")
    page.put_back()
    answered(session, engine)
    answered(session, engine, eval_op("twice(2)", approximate=False, live=True))
    answered(session, engine, graph_calc_op(1, "a:=twice(3)"))
    again = EngineCore()
    again.reset({0: session.journal})
    assert again.sessions[0].eval("a").text == "6"
