"""FR-PROG-003: what a traced entry records of the functions and programs it runs."""

import json

import pytest

from cassim.core.dialect import default_dialect
from cassim.core.session import Session
from cassim.core.tracing import ENTRY, MOST_TRACED, Trace, TraceStep, numbered
from cassim.device.engine import (
    EngineCore,
    EngineError,
    check_reply,
    eval_op,
    trace_from,
    trace_payload,
)
from cassim.device.program_trace import Listing, ProgramTrace

SAVINGS = "Define b(n)=Func:Local i,v:v:=100:For i,1,n:v:=1.02v+50:EndFor:Return v:EndFunc"
FACTORIAL = "Define fac(n)=Func:If n=0:Return 1:Return n*fac(n-1):EndFunc"


def _session(*definitions: str) -> Session:
    session = Session()
    for each in definitions:
        assert session.eval(each).error is None, each
    return session


def _trace(session: Session, line: str, *answers: str) -> Trace:
    trace = session.eval(line, traced=True, answers=answers).trace
    assert trace is not None
    return trace


def _brief(trace: Trace) -> list[tuple[int, str, dict[str, str]]]:
    return [(step.at, step.kind, dict(step.changes)) for step in trace.steps]


def test_an_entry_is_traced_only_when_asked() -> None:
    session = _session(SAVINGS)
    assert session.eval("b(2)").trace is None
    assert _trace(session, "1+1") == Trace(())


def test_each_statement_of_a_loop_is_a_step_with_what_it_changed() -> None:
    trace = _trace(_session(SAVINGS), "b(2)")
    assert _brief(trace) == [
        (-1, "call", {"n": "2"}),
        (0, "other", {}),
        (1, "set", {"v": "100"}),
        (2, "loop", {"i": "1"}),
        (3, "set", {"v": "152."}),
        (2, "loop", {"i": "2"}),
        (3, "set", {"v": "205.04"}),
        (2, "loop", {"i": "3"}),
        (4, "return", {}),
    ]
    assert trace.steps[0].returned == trace.steps[-1].returned == "205.04"
    assert [step.note for step in trace.steps if step.kind == "loop"] == ["", "", "the loop ends"]


def test_a_run_that_reaches_the_last_line_ends_there() -> None:
    """Simon, 2026-12-29: it ended on the loop. One that leaves by Return or Stop ends on that."""
    program = "Define p(n)=\nPrgm\nFor i,1,n\n  Disp i\nEndFor\nEndPrgm\n"
    traced = ProgramTrace(
        _trace(_session(program), "p(2)"), "p(2)", lambda _: Listing.of(program, default_dialect())
    )
    assert [(row.line, row.note) for row in traced.rows[-2:]] == [
        (3, "the loop ends"),
        (6, "the program ends"),
    ]
    traced.move("last")
    assert traced.line == 6
    function = _trace(_session("Define h(n)=Func:n+1:EndFunc"), "h(2)")
    assert (function.steps[-1].kind, function.steps[-1].note) == ("end", "the function gives 3")
    stopped = _trace(_session("Define q()=Prgm:Disp 1:Stop:EndPrgm"), "q()")
    assert "end" not in [step.kind for step in stopped.steps]


def test_tests_are_steps_and_an_else_if_has_a_place_of_its_own() -> None:
    text = "Define g(x)=Func:If x<0 Then:0:ElseIf x<2 Then:x^2:Else:√(x):EndIf:EndFunc"
    session = _session(text)
    found = [(s.at, s.test, s.holds) for s in _trace(session, "g(5)").steps if s.kind == "test"]
    assert found == [(0, "5<0", False), (2, "5<2", False)]
    last = _trace(session, "g(5)").steps[-2]  # before EndFunc
    assert (last.at, last.kind, last.note) == (4, "show", "√(5)")  # exact, as the CAS writes it


def test_the_result_column_shows_the_working_with_values() -> None:
    """Simon, 2026-12-29: as the Pseudocode & Python app's trace does."""
    text = (
        "Define g(x,l)=Func:Local k,m:k:=-x:l[2]:=k^2+l[1]:m:=∑(k^2,k,1,x):"
        "m:=k^2+x|k=3:m:=l[randInt(1,1)]:Return m+y:EndFunc"
    )
    steps = _trace(_session(text), "g(3,{1,2,3})").steps
    notes = [step.note for step in steps if step.kind == "set"]
    assert notes == [
        "k = -3",
        "l[2] = (-3)^2+1 = 10",
        "m = ∑(k^2,k,1,3) = 14",  # k is the sum's own letter
        "m = k^2+3 | k=3 = 12",
        "m = l[randInt(1,1)] = 1",  # not worked out twice: it could be another number
    ]
    assert steps[-1].returned == "1+y = y+1"  # y has no value


def test_a_long_value_stays_a_name_in_the_working() -> None:
    steps = _trace(
        _session("Define h(l)=Func:Local s:s:=sum(l):Return s:EndFunc"), "h(seq(n,n,1,40))"
    ).steps
    assert [step.note for step in steps if step.kind == "set"] == ["s = sum(l) = 820"]


def test_a_call_inside_a_call_belongs_to_it() -> None:
    steps = _trace(_session(FACTORIAL), "fac(2)").steps
    calls = [(n, s.call, s.note, s.returned) for n, s in enumerate(steps) if s.kind == "call"]
    assert calls == [(0, ENTRY, "fac(2)", "2"), (2, 0, "fac(1)", "1"), (4, 2, "fac(0)", "1")]
    assert [s.kind for s in steps if s.call == 0] == ["test", "call", "return"]


def test_an_error_is_one_step_where_it_happened() -> None:
    inner = "Define r(x)=Func:Local k:k:=0:Return {1,2}[x]:EndFunc"
    outer = "Define s(x)=Func:Return r(x):EndFunc"
    steps = _trace(_session(inner, outer), "s(5)").steps
    errors = [(s.function, s.at) for s in steps if s.kind == "error"]
    assert errors == [("r", 2)]


def test_a_store_that_is_refused_is_not_shown_as_a_change() -> None:
    steps = _trace(_session("Define h(x)=Func:k:=3:EndFunc"), "h(1)").steps
    assert (steps[-1].kind, steps[-1].changes) == ("error", ())
    assert "k is not Local" in steps[-1].note


def test_a_program_shows_what_it_asks_and_displays() -> None:
    steps = _trace(_session('Define p()=Prgm:Request "R",r:Disp π*r^2:EndPrgm'), "p()", "3").steps
    assert dict(steps[1].changes) == {"r": "3"}
    assert steps[2].note == "9*π"


def test_a_long_run_goes_on_past_what_is_kept() -> None:
    text = "Define w(n)=Func:Local i,t:t:=0:For i,1,n:t:=t+1:EndFor:Return t:EndFunc"
    result = _session(text).eval("w(3000)", traced=True)
    assert result.text == "3000"
    assert result.trace is not None
    assert result.trace.cut
    assert len(result.trace.steps) == MOST_TRACED


@pytest.mark.parametrize("traced", [False, True])
def test_tracing_does_not_change_the_answer(traced: bool) -> None:
    session = _session(SAVINGS, FACTORIAL)
    assert (
        session.eval("b(12)+fac(5)", traced=traced).text
        == _session(SAVINGS, FACTORIAL).eval("b(12)+fac(5)").text
    )


def test_every_statement_has_a_place_in_the_listing() -> None:
    text = (
        "Define z(n)=\nPrgm\nLocal i\nFor i,1,n\n  If i=1 Then\n    Disp 1\n  ElseIf i=2 Then\n"
        "    Disp 2\n  Else\n    Disp 3\n  EndIf\nEndFor\nTry\n  Disp 4\nElse\n  Disp 5\nEndTry\n"
        "EndPrgm"
    )
    places = Listing.of(text, default_dialect()).places
    assert places == (3, 4, 5, 6, 7, 8, 10, 13, 14, 16, 18)  # with EndPrgm after them
    assert Listing.of("not a program", default_dialect()) == Listing()
    assert Listing.of("f(x):=(((", default_dialect()) == Listing()


def test_the_places_match_the_order_the_run_numbers_them() -> None:
    from cassim.core import ast  # noqa: PLC0415
    from cassim.core.parser import parse  # noqa: PLC0415

    statement = parse(SAVINGS.replace("b(n):=", "Define b(n)=")).statements[0]
    assert isinstance(statement, ast.Define)
    assert isinstance(statement.body, ast.Program)
    assert len(statement.body.places) == len(list(numbered(statement.body.body)))


def test_get_key_finds_no_key_in_a_run_that_nobody_watches() -> None:
    """A live run: `tests/device/test_live_programs.py`."""
    session = _session("Define k(n)=Prgm:Disp getKey(n):EndPrgm")
    assert session.eval("k(0)", answers=()).printed == ("",)
    assert session.eval("k(1)", answers=()).error is not None


# ---- to the engine and back ---------------------------------------------------------------------


def test_a_trace_crosses_to_the_interface_whole() -> None:
    trace = _trace(_session(FACTORIAL), "fac(3)")
    assert trace_from(trace_payload(trace)) == trace
    assert trace_from(None) is None
    assert Trace((TraceStep(0, 1, "set"),)).cut is False
    assert eval_op("f(1)", approximate=False)["op"] == "eval"
    assert "traced" not in eval_op("f(1)", approximate=False)
    assert eval_op("f(1)", approximate=False, traced=True).get("traced") is True


def test_a_traced_entry_comes_back_from_the_worker() -> None:
    core = EngineCore()
    core.apply(0, [eval_op(FACTORIAL, approximate=False)])
    reply = core.apply(0, [eval_op("fac(2)", approximate=False, traced=True)])
    result = check_reply(json.loads(json.dumps(reply)))["result"]
    assert result is not None
    assert trace_from(result.get("trace")) == _trace(_session(FACTORIAL), "fac(2)")
    plain = core.apply(0, [eval_op("fac(2)", approximate=False)])["result"]
    assert plain is not None
    assert "trace" not in plain
    result["trace"] = {"steps": [[1, 2]], "cut": False, "unknown": []}
    with pytest.raises(EngineError):
        check_reply({**reply, "result": result})


# ---- stepping through it ------------------------------------------------------------------------


def _program_trace(session: Session, line: str) -> ProgramTrace:
    texts = {"b": SAVINGS.replace(":L", "\nL").replace(":F", "\nF").replace(":R", "\nR")}
    dialect = default_dialect()
    return ProgramTrace(
        _trace(session, line), line, lambda name: Listing.of(texts.get(name, ""), dialect)
    )


def test_stepping_forwards_and_back_shows_the_values_reached() -> None:
    trace = _program_trace(_session(SAVINGS), "b(2)")
    assert (trace.title, trace.cursor, trace.line) == ("b(2)", 0, 0)
    assert trace.variables == ["n", "v", "i"]
    assert (trace.value("n"), trace.value("v")) == ("2", "")
    for _ in range(4):
        trace.move("step")
    assert (trace.value("v"), trace.value("i")) == ("152.", "1")
    trace.move("back")
    assert trace.value("v") == "100"
    trace.move("last")
    assert (trace.title, trace.value("v")) == ("b(2) → 205.04", "205.04")
    trace.move("first")
    trace.move("back")
    assert trace.cursor == 0
    trace.move("go:99")
    assert trace.cursor == 8
    assert not trace.move("close")


def test_a_call_opens_and_comes_back_to_where_it_was() -> None:
    trace = _program_trace(_session(FACTORIAL), "fac(3)")
    trace.move("go:2")
    assert trace.rows[1].is_call
    trace.enter()
    assert (trace.title, trace.cursor, trace.can_go_out) == ("fac(2)", 0, True)
    assert not trace.move("open:0")  # not a call this one makes
    assert trace.move("out")
    assert (trace.title, trace.cursor, trace.can_go_out) == ("fac(3)", 2, False)
    assert not trace.move("out")


def test_an_entry_of_two_calls_lists_them() -> None:
    trace = _program_trace(_session(FACTORIAL), "fac(1)+fac(2)")
    assert trace.title == "fac(1)+fac(2)"
    assert [(row.is_call, row.note) for row in trace.rows] == [
        (True, "fac(1) → 1"),
        (True, "fac(2) → 2"),
    ]
