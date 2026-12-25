"""What the review of the 2026-12-26 batch found: the engine's part (FR-PROG-001, FR-CAT-002,
FR-CAT-003, FR-SHEET-001, FR-EVAL-006)."""

import json

import pytest

from cassim.core.compat.finance import internal_rate, net_present_value
from cassim.core.session import Session
from cassim.device.engine import EngineCore, RemoteSession, check_op, graph_calc_op
from cassim.devices.classpad.dialect import CLASSPAD
from cassim.devices.nspire.pages.graphs import Graphs
from cassim.sheet.sheet import Sheet


def text(line: str, *before: str) -> str:
    session = Session()
    for each in before:
        assert session.eval(each).error is None, each
    done = session.eval(line)
    return done.error or done.text


@pytest.mark.parametrize("body", ["ClearAZ", "Lock b", "unLock b"])
def test_a_function_cannot_clear_or_lock_the_problems_variables(body: str) -> None:
    session = Session()
    for line in ("a:=5", "b:=2", f"Define f(n)=Func:{body}:Return n:EndFunc"):
        assert session.eval(line).error is None
    assert session.eval("f(1)").error is not None
    assert session.eval("a").text == "5"
    assert not session.scope.locked
    assert session.eval(f"Define p()=Prgm:{body}:EndPrgm").error is None
    assert session.eval("p()").error is None  # a program may


@pytest.mark.parametrize("kind", ["Prgm:Stop:EndPrgm", "Func:Stop:Return 1:EndFunc"])
def test_a_cell_that_calls_a_stop_is_an_error(kind: str) -> None:
    session = Session()
    session.eval(f"Define p()={kind}")
    sheet = Sheet(session)
    sheet.set_cell(0, 1, "=p()")
    assert sheet.shown(0, 1).text == "#ERR"
    sheet.recalculate()
    assert sheet.shown(0, 1).text == "#ERR"


def test_only_an_entry_runs_a_program() -> None:
    """A Math Box, a cell or a graph is worked out again unasked, so it does not run one."""
    session = Session()
    session.eval("Define p()=Prgm:x:=7:EndPrgm")
    refused = session.preview("p()")
    assert refused.error is not None
    assert "Calculator page" in refused.hint
    assert not session.is_defined("x")
    session.set_ans("p()")
    assert not session.is_defined("x")


def test_a_function_with_an_if_is_graphed_without_the_browser_too() -> None:
    session = Session()
    session.eval("Define h(x)=Func:If x<0 Then:Return -x:Else:Return x^2:EndIf:EndFunc")
    graphs = Graphs(session)
    graphs.submit(0, "h(x)")
    entry = graphs.functions[0]
    assert entry.error == ""
    assert entry.compiled is not None
    assert [entry.compiled(x) for x in (-3.0, 3.0)] == [3, 9]


@pytest.mark.parametrize(
    ("line", "check", "expected"),
    [("CopyVar a,b", "b", "5"), ("a:=6", "a", "6"), ("DelVar a", "a", "a")],
)
def test_what_a_math_box_stores_is_there_after_a_cancel(
    line: str, check: str, expected: str
) -> None:
    remote, engine = RemoteSession(0), EngineCore()
    for each in ("a:=5", line, "a+1"):
        remote.outbox.append(graph_calc_op(3, each))
    sent = remote.take()
    remote.accept(sent, engine.apply(0, sent))
    assert [op["line"] for op in remote.journal if op["op"] == "graph_calc"] == ["a:=5", line]
    rebuilt = EngineCore()
    rebuilt.reset({0: [check_op(op) for op in json.loads(json.dumps(remote.journal))]})
    assert rebuilt.sessions[0].eval(check).text == expected


def test_the_classpad_has_no_units_in_its_sums() -> None:
    done = Session(dialect=CLASSPAD).eval("_x+3")
    assert (done.error, done.text) == (None, "_x+3")


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("tmpCnv(0_°C,_°F)", "32.*_°F"),
        ("tmpCnv(0_°K,_°C)", "-273.15*_°C"),
        ("ΔtmpCnv(0_°C,_°F)", "0"),
    ],
)
def test_a_temperature_of_zero_is_converted(line: str, expected: str) -> None:
    assert text(line).replace("·", "*") == expected


def test_a_zero_with_no_unit_is_still_refused() -> None:
    assert text("tmpCnv(0,_°F)") == "Invalid use of units"


@pytest.mark.parametrize(
    ("owed", "paid", "periods"), [(100000, 1000, 180), (100000, 1000, 360), (100000, 800, 170)]
)
def test_the_rate_of_a_long_loan(owed: int, paid: int, periods: int) -> None:
    flows = [-float(owed)] + [float(paid)] * periods
    rate = internal_rate(flows)
    assert -1 < rate < 2
    assert net_present_value(rate, flows) == pytest.approx(0, abs=1e-4)


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ('format(-0.5,"g2")', '"-0.50"'),
        ('format(-1234.5,"g1")', '"-1,234.5"'),
        ('format(1ᴇ18,"f")', '"1000000000000000000"'),
        ('format(1ᴇ300,"f2")', '"1' + "0" * 300 + '.00"'),
        ('format(1,"f999999999")', "Domain error"),
        ("series(ⅇ^(1/(x-1)),x,3,1)", "series(ⅇ^(1/(x-1)),x,3,1)"),
        ("dominantTerm(ⅇ^(1/(x-1)),x,1)", "dominantTerm(ⅇ^(1/(x-1)),x,1)"),
    ],
)
def test_format_and_series(line: str, expected: str) -> None:
    assert text(line) == expected
