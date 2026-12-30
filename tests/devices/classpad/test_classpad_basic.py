# Requirements traced here: FR-PROG-005, FR-PROG-004, FR-PROG-003, NFR-SEC-004
"""ClassPad Basic, the language (SDD-19 part 5): from the user's guide, chapter 12, and as the
ClassPad does it (check 8, rows CR1 to CR31, 2026-12-30)."""

import pytest

from cassim.core import errors
from cassim.core.live import Live
from cassim.core.results import Question, Result
from cassim.core.session import Session
from cassim.devices.classpad.dialect import CLASSPAD
from cassim.devices.classpad.dialect.syntax import CLEARS, LATER, PROGRAM


def session() -> Session:
    return Session(dialect=CLASSPAD)


def define(problem: Session, name: str, text: str, given: str = "") -> None:
    done = problem.eval(f"Define {name}({given})=Prgm\n{text}\nEndPrgm")
    assert done.error is None, done


def run(text: str, *answers: str | None, before: str = "") -> Result:
    problem = session()
    if before:
        assert problem.eval(before).error is None
    define(problem, "p", text)
    return problem.eval("p()", answers=answers)


def _live(problem: Session, entry: str, live: Live) -> Result:
    """`entry` as a live run, with what it is to be told already said."""
    steps = problem.live(entry, live)
    while True:
        try:
            next(steps)
        except StopIteration as done:
            return done.value


def _asked(line: str) -> Question:
    problem = session()
    define(problem, "p", line)
    asked = problem.eval("p()", answers=[]).asks
    assert asked is not None
    return asked


def printed(text: str, *answers: str | None, before: str = "") -> list[str]:
    done = run(text, *answers, before=before)
    assert done.error is None, done
    return list(done.printed)


def test_the_guides_octahedron() -> None:
    """User's guide 12-1: OCTA, sides of 7."""
    text = 'SetDecimal\nInput A\nPrint "Surface"\nPrint 2*√(3)*A^2\nPrint √(2)/3*A^3'
    surface, area, volume = printed(text, "7")
    assert surface == "Surface"
    assert float(area) == pytest.approx(169.7409791, abs=1e-6)
    assert float(volume) == pytest.approx(161.6917506, abs=1e-6)


def test_parameters_are_local() -> None:
    """User's guide 12-1: the parameter box holds a and b, and 1,2 gives 3."""
    problem = session()
    problem.eval("10⇒a")
    define(problem, "z4", "Print a+b\na+1⇒a", "a,b")
    assert problem.eval("z4(1,2)").printed == ("3",)
    assert problem.eval("a").text == "10"


@pytest.mark.parametrize(
    ("x", "said"),
    [("2", ["1"]), ("0", ["2"]), ("-1", ["3"])],
)
def test_if_and_its_branches(x: str, said: list[str]) -> None:
    text = "If x>0\nThen\nPrint 1\nElseIf x=0\nThen\nPrint 2\nElse\nPrint 3\nIfEnd"
    assert printed(text, before=f"{x}⇒x") == said


@pytest.mark.parametrize("test", ["x>0", "{1,2}"])
def test_an_undecided_test_is_an_error(test: str) -> None:
    """Check 8, CR12 and CR24."""
    done = run(f"If {test}\nThen\nPrint 1\nIfEnd")
    assert done.error == "Undefined Result in Condition Judgment"


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("For 1⇒k To 10 Step 3\nPrint k\nNext\nPrint k", ["1", "4", "7", "10", "10"]),
        ("For 5⇒k To 1\nNext\nPrint k", ["5"]),
        ("For 3⇒k To 1 Step -1\nNext\nPrint k", ["1"]),
        ("For 3⇒k To 1 Step -1:Print k:Next", ["3", "2", "1"]),
        ("For 5⇒k To 1\nPrint k\nNext", []),
        ("0⇒k\nWhile k<3\nk+1⇒k\nIf k=2\nThen\nSkip\nIfEnd\nPrint k\nWhileEnd", ["1", "3"]),
        ("0⇒k\nDo\nk+1⇒k\nPrint k\nLpWhile k<3", ["1", "2", "3"]),
        ("9⇒k\nDo\nPrint k\nLpWhile k<3", ["9"]),
        ("For 1⇒k To 9\nIf k=3\nThen\nBreak\nIfEnd\nPrint k\nNext", ["1", "2"]),
        (  # check 8, CR27: it leaves the loop and not only the If
            "For 1⇒k To 2\nPrint k\nIf 1=1\nThen\nPrint 11\nBreak\nPrint 12\nIfEnd\n"
            "Print 13\nNext\nPrint 14",
            ["1", "11", "14"],
        ),
        ("0⇒k\nLbl a\nk+1⇒k\nPrint k\nIf k<3\nThen\nGoto a\nIfEnd", ["1", "2", "3"]),
    ],
)
def test_loops_and_jumps(text: str, said: list[str]) -> None:
    assert printed(text) == said


@pytest.mark.parametrize(("n", "said"), [(1, ["1"]), (2, ["2", "3"]), (3, ["3"]), (5, ["9"])])
def test_switch_runs_on_to_a_break(n: int, said: list[str]) -> None:
    text = (
        "Switch n\nCase 1\nPrint 1\nBreak\nCase 2\nPrint 2\nCase 3\nPrint 3\nBreak\n"
        "Default\nPrint 9\nSwitchEnd"
    )
    assert printed(text, before=f"{n}⇒n") == said


def test_skip_in_a_switch_is_the_loops() -> None:
    text = "For 1⇒k To 3\nSwitch k\nCase 2\nSkip\nSwitchEnd\nPrint k\nNext"
    assert printed(text) == ["1", "3"]


def test_a_subroutine_returns_and_stop_ends_all() -> None:
    problem = session()
    define(problem, "sub1", "Print 2\nReturn\nPrint 9")
    define(problem, "sub2", "Print 2\nStop\nPrint 9")
    define(problem, "main1", "Print 1\nsub1()\nPrint 3")
    define(problem, "main2", "Print 1\nsub2()\nPrint 3")
    assert problem.eval("main1()").printed == ("1", "2", "3")
    assert problem.eval("main2()").printed == ("1", "2")


def test_a_value_returned_does_not_end_the_program() -> None:
    """Check 8, CR16: `Return 5` sets the value and the run goes on; `Return` goes back."""
    problem = session()
    define(problem, "sub", "Print 2\nReturn 5\nPrint 9")
    define(problem, "back", "Print 2\nReturn 5\nReturn\nPrint 9")
    define(problem, "none", "Print 2\nStop")
    done = problem.eval("sub()")
    assert (done.text, done.printed) == ("5", ("2", "9"))
    done = problem.eval("sub()+1")
    assert (done.text, done.printed) == ("6", ("2", "9"))
    assert problem.eval("back()").printed == ("2",)
    assert problem.eval("none()+1").text == "done"


def test_a_program_in_an_expression_does_not_ask_twice() -> None:
    """A live statement that waits for an answer is run again from its start, so a program in
    the middle of one may not ask."""
    problem = session()
    define(problem, "sub", "Print 1\nInput m\nReturn m")
    core = Live()
    core.answers.append("3")
    done = _live(problem, "sub()+1", core)
    assert done.error is not None
    assert "line of its own" in done.hint
    assert done.printed == ("1",)
    core.answers.append("3")
    assert _live(problem, "sub()", core).text == "3"


def test_return_shows_a_variable() -> None:
    done = run("5⇒v\nReturn v")
    assert (done.text, done.error) == ("5", None)


def test_local_leaves_the_problems_variable() -> None:
    problem = session()
    problem.eval("1⇒t")
    define(problem, "p", "Local t,total\n7⇒t\n2⇒total\nPrint t+total")
    assert problem.eval("p()").printed == ("9",)
    assert problem.eval("t").text == "1"


def test_long_names_are_whole_in_a_program() -> None:
    assert printed("Print area+1") == ["area+1"]


def test_remarks() -> None:
    text = "'a remark: with \"marks\"\nPrint 1\nPrint 2:'and here\nPrint 3"
    assert printed(text) == ["1", "2", "3"]


def test_a_derivatives_prime_is_no_remark() -> None:
    assert printed("dSolve(y'=x,x,y)⇒s\nPrint 1") == ["1"]


def test_strings_keep_marks_after_a_backslash() -> None:
    """User's guide 12-1: `Japan:"Tokyo"` and `main\\abc`."""
    assert printed(r'Print "Japan:\"Tokyo\""' + "\n" + r'Print "main\\abc"') == [
        'Japan:"Tokyo"',
        r"main\abc",
    ]


def test_input_and_its_dialog() -> None:
    problem = session()
    define(problem, "p", 'Input n,"How many?","Eggs"\nPrint n+n')
    asked = problem.eval("p()", answers=[]).asks
    assert asked is not None
    assert (asked.prompt, asked.title, asked.wants_answer) == ("How many?", "Eggs", True)
    assert problem.eval("p()", answers=["x+1"]).printed == ("2*x+2",)
    define(problem, "q", "Input n")
    plain = problem.eval("q()", answers=[]).asks
    assert plain is not None
    assert plain.prompt == "n?"


@pytest.mark.parametrize("line", ["Input n", "InputStr n", 'Message "a"', "PrintNatural 1"])
def test_cancel_ends_the_program(line: str) -> None:
    """Check 8, CR8 and CR18."""
    done = run(f"Print 1\n{line}\nPrint 2", None)
    assert (done.error, done.printed) == ("Break", ("1",))


def test_only_input_text_may_be_left_empty() -> None:
    """Check 8, CR18: OK on Input's empty box does nothing."""
    for line, needs in (("Input n", True), ("InputFunc v(x)", True), ("InputStr n", False)):
        assert _asked(line).needs_answer is needs


@pytest.mark.parametrize(
    ("line", "said"),
    [
        ("Print 1=1", "1=1"),
        ("Print [[1,2][3,4]]", "[[1,2],[3,4]]"),
        ("Print {1,2}", "{1,2}"),
        ('Print "a][b"', "a][b"),
        ("Local u\nPrint u", "u"),
        ("Print 1/0", "Undefined"),
    ],
)
def test_what_print_writes(line: str, said: str) -> None:
    """Check 8, CR7, CR10 and CR24."""
    assert printed(line) == [said]


@pytest.mark.parametrize(
    ("line", "hint"),
    [
        ("If 1>0 Then\nPrint 1\nIfEnd", "next line"),
        ("For 1=>k To 3\nNext", "⇒"),
        ("4→q", "⇒"),
        ("Print 1 'after it", "line of its own"),
        ("Print (2)'after", "line of its own"),
        ("Break", "Break"),
        ("If 1=1\nThen\nBreak\nIfEnd", "Break"),
    ],
)
def test_what_the_calculator_does_not_take(line: str, hint: str) -> None:
    """Check 8, CR3, CR9, CR12, CR17, CR27 and CR28."""
    done = session().eval(f"Define p()=Prgm\n{line}\nEndPrgm")
    assert done.error == "Invalid Syntax"
    assert hint in done.hint


@pytest.mark.parametrize(
    ("line", "error"),
    [
        ("Prnt 3", "Invalid Syntax"),
        ('Prnt "a"', "Invalid Syntax"),
        ("zz()", "Undefined Variable"),
        ("Print {1,2}[3]", "Wrong Argument Type"),
    ],
)
def test_a_mistake_found_as_it_runs(line: str, error: str) -> None:
    """Check 8, CR6 and CR24."""
    done = run(f"Print 4\n{line}\nPrint 5")
    assert (done.error, done.printed) == (error, ("4",))


@pytest.mark.parametrize("line", ["area*3", "area+1", "f(3)⇒a", "5+5", "2 area"])
def test_an_expression_alone_on_a_line_is_no_mistake(line: str) -> None:
    assert run(f"2⇒area\nDefine f(x)=x^2\n{line}\nPrint 5").printed == ("5",)


def test_every_error_has_words() -> None:
    """No `Error 450`: a number means nothing to a student."""
    codes = {
        name: value
        for name, value in vars(errors).items()
        if name[0].isalpha()
        and name.isupper()
        and isinstance(value, int)
        and not isinstance(value, bool)
    }
    assert len(codes) > 30
    assert [name for name, code in codes.items() if str(code) in CLASSPAD.error_message(code)] == []


def test_an_answer_is_an_expression_only() -> None:
    """NFR-SEC-004: an answer is read by the calculator's own parser, and cannot store."""
    assert run("Input n", "5⇒z").error is not None
    assert run("Input n", "").error is not None


def test_input_of_text_and_of_a_function() -> None:
    assert printed('InputStr s,"Name?"\nPrint s', "Sam") == ["Sam"]
    assert printed('InputFunc v(x),"Rule?"\nPrint v(3)', "x^2") == ["9"]


@pytest.mark.parametrize(
    ("line", "said"),
    [
        ('StrLen "abcd",s', "4"),
        ('StrLeft "abcd",2,s', "ab"),
        ('StrRight "abcd",2,s', "cd"),
        ('StrMid "abcd",2,s', "bcd"),
        ('StrMid "abcd",2,s,2', "bc"),
        ('StrJoin "ab","cd",s', "abcd"),
        ('StrInv "abc",s', "cba"),
        ('StrUpr "aBc",s', "ABC"),
        ('StrLwr "aBc",s', "abc"),
        ('StrCmp "a","b",s', "-1"),
        ('StrSrc "banana","an",s', "2"),
        ('StrSrc "banana","an",s,3', "4"),
        ('StrRotate "abcde",s,2', "cdeab"),
        ('StrRotate "abcde",s,-1', "eabcd"),
        ("ExpToStr 2/4,s", "1/2"),
        ("NumToChr 65,s", "A"),
        ('NumToStr 1/3,"Fix 2",s', "0.33"),
        ('strToExp("1+2")⇒s', "3"),
    ],
)
def test_strings(line: str, said: str) -> None:
    assert printed(f"{line}\nPrint s") == [said]


def test_the_setup_stays_after_the_program() -> None:
    """Check 8, CR25."""
    problem = session()
    define(problem, "p", "SetDecimal\nPrint 1/4\nSetStandard\nSetDegree\nPrint sin(30)")
    assert problem.eval("p()").printed == ("0.25", "1/2")
    assert problem.eval("sin(30)").text == "1/2"
    define(problem, "q", "SetDecimal\nzz()")
    done = problem.eval("q()")
    assert done.error is not None
    assert done.setup == (("calc", "approximate"),)
    assert problem.eval("1/4").text == "0.25"


def test_clear_takes_the_lines_away() -> None:
    assert printed("Print 1\nClrText\nPrint 2") == [CLEARS, "2"]


@pytest.mark.parametrize(
    ("text", "hint"),
    [
        ("If 1\nPrint 1\nIfEnd", "Then"),
        ("For 1⇒k To 3\nPrint k", "Next"),
        ("For 1⇒k\nNext", "To"),
        ("While 1=1", "WhileEnd"),
        ("Do\nPrint 1", "LpWhile"),
        ("Switch 1\nPrint 1\nSwitchEnd", "Case"),
    ],
)
def test_a_block_left_open_says_what_is_missing(text: str, hint: str) -> None:
    done = session().eval(f"Define p()=Prgm\n{text}\nEndPrgm")
    assert done.error is not None
    assert hint in str(done)


@pytest.mark.parametrize("name", LATER)
def test_what_is_not_built_says_so(name: str) -> None:
    done = run(name)
    assert name in str(done)
    assert "not in Cauchy yet" in str(done)


def test_a_programs_words_are_names_in_main() -> None:
    """Nothing changes outside a program: `If` and `Print` are letters there."""
    problem = session()
    assert problem.eval("print+1").error is None
    assert problem.eval("to+1").error is None
    assert problem.eval("1\n+2").text == "3"


def test_every_command_is_built() -> None:
    known = set(PROGRAM.commands.values()) - {"Local"}
    assert [name for name in known if CLASSPAD.catalog.lookup_command(name) is None] == []


def test_skip_outside_a_loop_is_an_error() -> None:
    done = run("Skip")
    assert (done.error, done.hint) == ("Not in a loop", "Skip")


def test_the_trace_follows_do_and_switch() -> None:
    """FR-PROG-003: `LpWhile` and `Case` are steps on their own lines."""
    problem = session()
    define(
        problem,
        "p",
        "0⇒k\nDo\nk+1⇒k\nLpWhile k<2\nSwitch k\nCase 1\nPrint 1\nCase 2\nPrint 2\nSwitchEnd",
    )
    trace = problem.eval("p()", traced=True).trace
    assert trace is not None
    steps = [(step.at, step.kind, step.holds) for step in trace.steps[1:]]
    assert steps == [
        (0, "set", False),
        (2, "set", False),
        (3, "test", True),
        (2, "set", False),
        (3, "test", False),
        (5, "test", False),
        (7, "test", True),
        (8, "other", False),
        (9, "end", False),
    ]


def test_a_loop_with_no_end_stops() -> None:
    done = run("1⇒k\nWhile k>0\nWhileEnd")
    assert done.error is not None
    assert errors.TOO_MANY_STEPS
