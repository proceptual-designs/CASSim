"""Functions and programs of several lines: `Func…EndFunc` and `Prgm…EndPrgm` (FR-PROG-001).

Behaviour follows the Reference Guide; the wording of the errors is CASSim's own, and the rows to
check on the emulator are in the evidence repository's list.
"""

import math
from collections.abc import Callable

import pytest

from cassim.core import errors, programs
from cassim.core.compat.math_source import compile_math_source
from cassim.core.dialect import default_dialect
from cassim.core.session import Session
from cassim.device.engine import compile_graph


def _run(*lines: str) -> Session:
    session = Session()
    for line in lines:
        result = session.eval(line)
        assert result.error is None, (line, result.explained)
    return session


def _error(code: int) -> str:
    return default_dialect().error_message(code)


SIGN = "Define g(x)=Func:If x<0 Then:Return -x:ElseIf x<5 Then:Return x^2:Else:Return 3*x:EndIf"
FACTORIAL = "Define fac(n)=Func:Local i,p:p:=1:For i,1,n:p:=p*i:EndFor:Return p:EndFunc"


@pytest.mark.parametrize(
    ("define", "call", "answer"),
    [
        (f"{SIGN}:EndFunc", "g(-2)", "2"),
        (f"{SIGN}:EndFunc", "g(3)", "9"),
        (f"{SIGN}:EndFunc", "g(7)", "21"),
        (FACTORIAL, "fac(6)+1", "721"),
        # the last value worked out is the answer when there is no Return
        ("Define h(n)=Func:If n≤1:Return 1:n*h(n-1):EndFunc", "h(5)", "120"),
        ("Define s(x)=Func:x^2+a:EndFunc", "s(3)", "a+9"),
        # For counts down with a negative step, and by decimals and fractions
        ("Define d(x)=Func:Local i:For i,10,1,-3:If i<x:Return i:EndFor:0:EndFunc", "d(5)", "4"),
        ("Define t()=Func:Local i,s:s:=0:For i,0,1,1/4:s:=s+i:EndFor:s:EndFunc", "t()", "5/2"),
        # Loop with Cycle and Exit; While; Goto
        (
            "Define l()=Func:Local i,c:c:=0:i:=0:Loop:i:=i+1:If i=5:Cycle:If i>10:Exit:c:=c+i"
            ":EndLoop:Return c:EndFunc",
            "l()",
            "50",
        ),
        ("Define w(n)=Func:While n>9:n:=n/10:EndWhile:Return n:EndFunc", "w(700)", "7"),
        (
            "Define o()=Func:Local i:i:=0:Lbl top:i:=i+1:If i<7:Goto top:Return i:EndFunc",
            "o()",
            "7",
        ),
        # a Local list and a Local function are the call's own
        (
            "Define m()=Func:Local l:l:={3,1,2}:SortA l:l[2]:=10:Return l:EndFunc",
            "m()",
            "{1,10,3}",
        ),
        (
            "Define n(x)=Func:Local f:Define f(t)=t^2+1:Return f(x)+f(2):EndFunc",
            "n(y)",
            "y^2+6",
        ),
        ("Define v()=Func:Local r:Try:r:=[1,2]*[3,4]:Else:r:=9:EndTry:r:EndFunc", "v()", "9"),
    ],
)
def test_functions(define: str, call: str, answer: str) -> None:
    result = _run(define).eval(call)
    assert (result.error, result.text) == (None, answer)


def test_local_variables_leave_the_problem_alone() -> None:
    session = _run("i:=8", FACTORIAL, "fac(4)")
    assert session.eval("i").text == "8"
    assert session.eval("p").text == "p"


def test_a_function_cannot_change_a_variable_of_the_problem() -> None:
    session = _run("Define s()=Func:k:=3:Return k:EndFunc", "k:=1")
    assert session.eval("s()").error == _error(errors.INVALID_IN_FUNCTION)
    assert session.eval("k").text == "1"


def test_a_local_variable_has_no_value_until_it_is_given_one() -> None:
    result = _run("y:=2", "Define v(x)=Func:Local y:Return y+x:EndFunc").eval("v(1)")
    assert result.explained == f"{_error(errors.NOT_DEFINED)}: y"


GCD = """Define gcdp(a,b)=Prgm
Local d  © the remainder
While b≠0
  d:=mod(a,b)
  a:=b
  b:=d
  Disp a," ",b
EndWhile
Disp "GCD=",a
res:=a
EndPrgm"""


def test_a_program_of_several_lines_shows_and_stores() -> None:
    session = _run(GCD)
    result = session.eval("gcdp(4560,450)")
    assert result.text == "Done"
    assert result.printed == ("450   60", "60   30", "30   0", "GCD= 30")
    assert session.eval("res").text == "30"


def test_a_program_keeps_its_lines_and_remarks_when_restored() -> None:
    row = next(row for row in _run(GCD).variables() if row.name == "gcdp")
    assert row.source.endswith(GCD.partition("=")[2])
    again = _run(row.source)
    assert again.eval("gcdp(12,8)").printed[-1] == "GCD= 4"


def test_a_program_is_not_a_value() -> None:
    session = _run(GCD)
    assert session.eval("gcdp(4,2)+1").error == _error(errors.INVALID_IN_FUNCTION)


def test_a_program_may_run_another_and_stop_ends_both() -> None:
    session = _run(
        'Define inner(n)=Prgm:Disp "in",n:If n=2:Stop:EndPrgm',
        'Define outer(n)=Prgm:inner(n):Disp "after":EndPrgm',
    )
    assert session.eval("outer(1)").printed == ("in 1", "after")
    stopped = session.eval("outer(2)")
    assert (stopped.printed, stopped.text) == (("in 2",), "Done")


def test_what_was_shown_before_an_error_is_kept() -> None:
    result = _run('Define p()=Prgm:Disp "one":[1,2]*[3,4]:EndPrgm').eval("p()")
    assert result.error is not None
    assert result.printed == ("one",)


def test_try_gives_the_error_number_and_pass_err_passes_it_on() -> None:
    session = _run(
        "Define p(x)=Prgm:Try:q:=[1,x]*[3,4]:Else:Disp errCode:ClrErr:Disp errCode:EndTry:EndPrgm",
        "Define r()=Prgm:Try:q:=[1,2]*[3,4]:Else:PassErr:EndTry:EndPrgm",
    )
    first, second = session.eval("p(1)").printed
    assert int(first) > 0
    assert second == "0"
    assert session.eval("r()").error == session.eval("[1,2]*[3,4]").error


def test_set_mode_lasts_until_the_program_ends() -> None:
    session = _run(
        "Define m(x)=Prgm:Local o:o:=setMode({2,2,1,16}):Disp sin(30),x*1.:setMode(o):"
        "Disp sin(π/6),x*1.:EndPrgm"
    )
    assert session.eval("m(π)").printed == ("1/2 3.14", "1/2 3.1415927")
    assert session.eval("sin(π/6)").text == "1/2"
    assert session.eval("setMode(2,1)").error == _error(errors.OUTSIDE_PROGRAM)


@pytest.mark.parametrize("pair", ["9,1", "2,4", "8,3", "1,0"])
def test_set_mode_refuses_a_setting_there_is_not(pair: str) -> None:
    session = _run(f"Define m()=Prgm:setMode({pair}):EndPrgm")
    assert session.eval("m()").error == _error(errors.DOMAIN)


@pytest.mark.parametrize(
    ("define", "call", "code"),
    [
        (f"{SIGN}:EndFunc", "g(a)", errors.UNDECIDED_TEST),
        ("Define n()=Func:EndFunc", "n()", errors.NO_VALUE_RETURNED),
        ("Define n()=Func:Local a:a:=1:Return:EndFunc", "n()", errors.NO_VALUE_RETURNED),
        ("Define n()=Func:Exit:EndFunc", "n()", errors.OUTSIDE_LOOP),
        ("Define n()=Func:Stop:EndFunc", "n()", errors.INVALID_IN_FUNCTION),
        ("Define n()=Func:Disp 1:EndFunc", "n()", errors.INVALID_IN_FUNCTION),
        ("Define n()=Func:Goto nowhere:EndFunc", "n()", errors.LABEL_NOT_FOUND),
        ("Define n()=Func:Local i:For i,1,5,0:i:EndFor:EndFunc", "n()", errors.DOMAIN),
    ],
)
def test_errors_while_running(define: str, call: str, code: int) -> None:
    assert _run(define).eval(call).error == _error(code)


def test_a_loop_that_never_ends_is_stopped(monkeypatch: pytest.MonkeyPatch) -> None:
    """NFR-REL: the desktop has no engine worker to end, and Try must not catch it."""
    monkeypatch.setattr(programs, "MOST_STEPS", 500)
    session = _run("Define f()=Func:Loop:Try:1:Loop:EndLoop:Else:2:EndTry:EndLoop:EndFunc")
    assert session.eval("f()").error == _error(errors.TOO_MANY_STEPS)


@pytest.mark.parametrize("line", ["Local a", "If x>3", "Return 4", "For i,1,3", "Func:1:EndFunc"])
def test_statements_of_a_program_are_refused_outside_one(line: str) -> None:
    result = Session().eval(line)
    assert (result.error, result.unread) == (_error(errors.OUTSIDE_PROGRAM), True)


@pytest.mark.parametrize(
    ("line", "missing"),
    [
        ("Define f(x)=Func:Return x", "EndFunc is missing"),
        ("Define f(x)=Func:If x>0 Then:Return x:EndFunc", "EndIf is missing"),
        ("Define f(x)=Prgm:For i,1,2:Disp i:EndPrgm", "EndFor is missing"),
        ("Define f(x)=Prgm:Try:Disp 1:EndTry:EndPrgm", "Else is missing"),
        ("Define f(x)=Func:If x>0 Then:1:ElseIf x<0:2:EndIf:EndFunc", "Then is missing"),
        ("Define f=Func:1:EndFunc", "a function or program needs brackets: f(x) or p()"),
    ],
)
def test_a_block_that_is_not_ended_says_so(line: str, missing: str) -> None:
    assert Session().eval(line).hint == missing


def test_the_words_of_a_program_are_ordinary_names_elsewhere() -> None:
    session = _run("if:=3", "then:=4", "loop:=5")
    assert session.eval("if*then+loop").text == "17"


@pytest.mark.parametrize(
    "body",
    [
        "Func:If x<0:Return -x:Return x:EndFunc",
        "Func:If x<0 Then:1:ElseIf x=0 Then:0:ElseIf x=1 Then:5:Else:2:EndIf:EndFunc",
        "Prgm:Local i,j:For i,1,x,2:Disp i:EndFor:Try:Lbl a:Else:PassErr:EndTry:Goto a:EndPrgm",
        "Func:While x>1:x:=x-1:EndWhile:Loop:Exit:EndLoop:Return:EndFunc",
    ],
)
def test_a_program_is_written_as_it_is_read(body: str) -> None:
    """The tree writes itself without the source too, and reads back to the same tree."""
    from dataclasses import replace  # noqa: PLC0415

    from cassim.core import ast  # noqa: PLC0415

    def program(text: str) -> ast.Program:
        (statement,) = default_dialect().parse(f"Define f(x)={text}").statements
        assert isinstance(statement, ast.Define)
        assert isinstance(statement.body, ast.Program)
        return statement.body

    first = program(body)
    assert program(str(replace(first, source=""))) == first


# ---- what a program asks: Request, RequestStr and Text


AREA = 'Define area()=Prgm:runs:=runs+1:Request "Radius:",r:Disp "Area",π*r^2:EndPrgm'


def test_request_stops_with_a_question_and_changes_nothing_until_it_is_answered() -> None:
    session = _run("runs:=0", AREA)
    asked = session.eval("area()", answers=())
    assert asked.asks is not None
    assert (asked.asks.prompt, asked.asks.wants_answer) == ("Radius:", True)
    assert session.eval("runs").text == "0"
    done = session.eval("area()", answers=("6/2",))
    assert (done.asks, done.printed) == (None, ("Radius: 6/2", "Area 9*π"))
    assert (session.eval("runs").text, session.eval("r").text) == ("1", "3")


def test_random_numbers_are_the_same_when_the_program_runs_again_with_the_answer() -> None:
    session = _run(
        'Define dice()=Prgm:n:=randInt(1,10^6):Text string(n):Request "n?",g:Disp n:EndPrgm'
    )
    first = session.eval("dice()", answers=())
    assert first.asks is not None
    done = session.eval("dice()", answers=("", "1"))
    assert done.printed == (first.asks.prompt, "n? 1", first.asks.prompt)


def test_request_may_define_a_function_and_say_whether_it_was_cancelled() -> None:
    session = _run('Define p()=Prgm:Request "f(x)=",f(x),0,ok:Disp f(2),ok:EndPrgm')
    assert session.eval("p()", answers=("x^2+1",)).printed == ("5 1",)
    assert session.eval("p()", answers=(None,)).printed == ("5 0",)  # f is as it was


def test_request_str_keeps_the_answer_as_text() -> None:
    session = _run('Define p()=Prgm:RequestStr "Name:",s,0:Disp dim(s),s:EndPrgm')
    assert session.eval("p()", answers=("a+b",)).printed == ("3 a+b",)


def test_disp_at_writes_over_a_line_of_what_the_program_shows() -> None:
    """FR-PROG-001: the Reference Guide's two examples."""
    session = _run(
        'Define z()=Prgm:For n,1,3:DispAt 1,"N:",n:Disp "Hello":EndFor:EndPrgm',
        "Define gap()=Prgm:DispAt 3,7:Disp 8:DispAt 2.,9:EndPrgm",
    )
    assert session.eval("z()").printed == ("N: 3", "Hello", "Hello", "Hello")
    assert session.eval("gap()").printed == ("", "9", "7", "8")


@pytest.mark.parametrize(
    ("statement", "code"),
    [
        ("DispAt 0,1", errors.DISPLAY_LINE),
        ("DispAt 9,1", errors.DISPLAY_LINE),
        ("DispAt 1.5,1", errors.DISPLAY_LINE),
        ("DispAt k,1", errors.DISPLAY_LINE),
        ("DispAt 1", errors.TOO_FEW_ARGUMENTS),
        ("Wait -1", errors.DOMAIN),
        ("Wait 101", errors.DOMAIN),
        ("Wait k", errors.DOMAIN),
        ("Wait 1,2", errors.TOO_MANY_ARGUMENTS),
        ("Wait 0.5", None),
    ],
)
def test_the_limits_of_disp_at_and_wait(statement: str, code: int | None) -> None:
    result = _run(f"Define p()=Prgm:{statement}:EndPrgm").eval("p()")
    assert result.error == (None if code is None else _error(code))


@pytest.mark.parametrize("statement", ["DispAt 1,2", "Wait 1"])
def test_disp_at_and_wait_are_for_programs_only(statement: str) -> None:
    function = _run(f"Define f()=Func:{statement}:Return 1:EndFunc")
    assert function.eval("f()").error == _error(errors.INVALID_IN_FUNCTION)
    assert Session().eval(statement).error == _error(errors.OUTSIDE_PROGRAM)


def test_an_answer_that_cannot_be_read_is_an_error() -> None:
    session = _run('Define p()=Prgm:Request "x:",x:EndPrgm')
    for answer in ("2+", "y:=3"):
        assert session.eval("p()", answers=(answer,)).error == _error(errors.SYNTAX), answer
    # OK on an emptied box (emulator check 6 run 14, BT7)
    assert session.eval("p()", answers=("",)).error == _error(errors.ARGUMENT)


def test_a_program_cannot_ask_where_no_one_can_answer() -> None:
    session = _run(AREA, "runs:=0")
    assert session.eval("area()").error == _error(errors.CANNOT_ASK)
    function = _run('Define f()=Func:Request "x:",x:Return x:EndFunc')
    assert function.eval("f()", answers=()).error == _error(errors.INVALID_IN_FUNCTION)


def _graphed(body: str, *more: str) -> tuple[Callable[[float], float], str | None]:
    session = Session()
    for line in (*more, f"Define g(x)={body}"):
        assert session.eval(line).error is None
    reply = compile_graph(session, "f1", "g(x)")
    if reply["source"] is None:
        return lambda _: 0.0, reply["error"]
    return compile_math_source(reply["source"]), None


@pytest.mark.parametrize(
    ("body", "values"),
    [
        ("Func:If x<0 Then:Return -x:Else:Return x^2:EndIf:EndFunc", {-3: 3, 0: 0, 4: 16}),
        (
            "Func:If x<0:Return 0:If x≥0 and x<2 Then:Return 1:ElseIf x<5 Then:Return 2:EndIf:"
            "Return 3:EndFunc",
            {-1: 0, 1: 1, 3: 2, 9: 3},
        ),
        # the same test again goes the same way, and so does its opposite
        (
            "Func:Local t:0→t:If x>1:t+1→t:If x>1:t+1→t:If x≤1:t+5→t:Return t:EndFunc",
            {0: 5, 2: 2},
        ),
        ("Func:Local s,k:0→s:For k,1,3:s+x^k→s:EndFor:If s>10:Return 10:s:EndFunc", {1: 3, 4: 10}),
        ("Func:If x<18200:Return 0:Return 0.16*(x-18200):EndFunc", {100: 0, 20000: 288}),
    ],
)
def test_a_function_with_a_test_can_be_graphed(body: str, values: dict[float, float]) -> None:
    """FR-PROG-001, FR-GRAPH-001: worked out once for each way its tests can go."""
    drawn, error = _graphed(body)
    assert error is None
    assert {at: drawn(at) for at in values} == pytest.approx(values)


def test_a_way_that_ends_in_an_error_is_not_drawn() -> None:
    drawn, error = _graphed('Func:If x>0:Return ln(x):Return "no":EndFunc')
    assert error is None
    assert drawn(1) == 0
    assert math.isnan(drawn(-1))


def test_a_function_that_cannot_be_split_into_ways_says_so() -> None:
    _, error = _graphed("Func:While x>1:x-1→x:EndWhile:x:EndFunc")
    assert error == _error(errors.UNDECIDED_TEST)  # a loop on x has no end of ways
    _, error = _graphed("Func:If a:Return 1:2:EndFunc")
    assert error == _error(errors.UNDECIDED_TEST)


def test_a_test_on_a_symbol_is_still_an_error_on_a_calculator_page() -> None:
    session = Session()
    session.eval("Define g(x)=Func:If x<0:Return 1:2:EndFunc")
    assert session.eval("g(a)").error is not None
    assert session.eval("g(3)").text == "2"
