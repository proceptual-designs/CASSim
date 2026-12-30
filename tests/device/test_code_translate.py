# Requirements traced here: FR-RUN-011, FR-XLT-002, FR-XLT-003, FR-PROG-002
"""A program from one of the Program Editor's three languages to another (SDD-19 part 6): each
translation is run beside the program it is from, and they are to give the same."""

from __future__ import annotations

from time import process_time
from typing import TYPE_CHECKING

import pytest

import cassim.devices.nspire.document  # noqa: F401 (its dialect is the one read here)
from cassim.core.builtin_names import is_function_name
from cassim.core.dialect import default_dialect
from cassim.core.settings import Settings
from cassim.device.code_text import CodeMistake, definitions
from cassim.device.code_translate import translated
from cassim.device.engine import local_session, wake_code

if TYPE_CHECKING:
    from cassim.core.session import Session

CODE = ("pseudocode", "python")

# A TI-Basic function's body, its arguments and calls to try
FUNCTIONS = {
    "factorial": ("n", "Local p,i\np:=1\nFor i,1,n\nP:=p*i\nEndFor\nReturn p", ("1", "6")),
    "last value": ("x", "If x>0 Then\nx^2\nElseIf x=0 Then\n7\nElse\n-x\nEndIf", ("3", "0", "-4")),
    "assigned last": ("x", "Local a\na:=x+1", ("3", "t")),
    "loops": (
        "n",
        "Local k,s\nk:=0\ns:=0\nLoop\nk:=k+1\nIf mod(k,2)=0\nCycle\nIf k>n\nExit\ns:=s+k\n"
        "EndLoop\nReturn s",
        ("1", "9"),
    ),
    "a while": (
        "a,b",
        "Local r\nWhile b≠0\nr:=mod(a,b)\na:=b\nb:=r\nEndWhile\nReturn a",
        ("84,36",),
    ),
    "a list": (
        "n",
        "Local l,i\nl:={}\nFor i,n,1,-1\nl:=augment(l,{i^2})\nEndFor\nl[1]:=0\n"
        "Return sum(l)+dim(l)",
        ("4",),
    ),
    "a matrix": ("x", "Local m\nm:=[1,x;3,4]\nm[1,1]:=x\nReturn m[1,2]*m[2,1]+m[1,1]", ("5", "t")),
    "logs": ("x", "Return ln(x)+log(x)+log(x,2)+√(x)+ⅇ^(x)", ("8", "t")),
    "angles": ("x", "Return sin⁻¹(x)+cos(x)+abs(x)+ceiling(x)", ("1/2",)),
    "algebra": ("a,b", "Return solve(a*x^2=b,x)", ("2,8",)),
    "a sum": ("n", "Return ∑(k^2,k,1,n)+n!", ("5",)),
    "with": ("a", "Return x^2+1|x=a", ("3", "t")),
    "text": ("s", 'Return s&"!"', ('"hi"',)),
    "logic": ("x", "Return when(x>1 and not x=3,x,-1)", ("2", "3")),
    "a power of ten": ("x", "Return x*1ᴇ20+2.5ᴇ⁻3".replace("⁻", "-"), ("2",)),
    "not a letter": ("e", "Return e+1", ("4",)),
    "a chain": ("x", "If 0<x≤2 Then\nReturn x\nEndIf\nReturn 0", ("2", "3")),
    "lists added": ("a", "Return a+{1,1}", ("{2,3}",)),
    "a list held": (
        "n",
        "Local l,m\nl:={n,2}\nm:=l\nm:=m*2+l\nReturn m-1",
        ("5",),
    ),
    "a list by its use": ("l,k", "If dim(l)=2 Then\nReturn l+k\nEndIf\nReturn 0", ("{1,2},{3,4}",)),
    "one line": ("x", "", ("3", "t")),
}


def to(text: str, start: str, target: str, name: str = "f", notes: list[str] | None = None) -> str:
    return translated(
        text,
        start,
        target,
        name=name,
        dialect=default_dialect(),
        is_command=is_function_name,
        notes=notes,
    )


def answers(text: str, language: str, calls: tuple[str, ...]) -> list[str]:
    session = local_session(Settings())
    wake_code(session)
    lines = [text] if not language else definitions(language, text, "f", is_function_name).values()
    for line in lines:
        done = session.eval(line)
        assert done.error is None, (text, done.error)
    found = []
    for call in calls:
        done = session.eval(f"f({call})")
        assert done.error is None, (text, call, done.error)
        found.append(done.text)
    return found


@pytest.mark.parametrize("language", CODE)
@pytest.mark.parametrize("label", FUNCTIONS)
def test_a_function_gives_the_same_in_each_language(label: str, language: str) -> None:
    args, body, calls = FUNCTIONS[label]
    basic = f"Define f({args})=" + (f"\nFunc\n{body}\nEndFunc" if body else "x^2+2*x")
    wanted = answers(basic, "", calls)
    code = to(basic, "", language)
    assert answers(code, language, calls) == wanted, code
    back = to(code, language, "")
    assert answers(back, "", calls) == wanted, back


@pytest.mark.parametrize(
    ("python", "calls"),
    [
        ("def f(L):\n  t = 0\n  for v in L:\n    t += v\n  return t / len(L)", ("{1,2,6}",)),
        ("def f(n):\n  if n < 2:\n    return n\n  return f(n - 1) + f(n - 2)", ("9",)),
        ("def f(n):\n  L = [1] + [n]\n  L.append(3)\n  return L", ("5",)),
        ("def f(a, b):\n  return a // b + a % b + round(a / b)", ("17,5",)),
        ("def f(x):\n  return min(x, 2, 5) + max(1, x)", ("4",)),
    ],
)
def test_python_gives_the_same_in_ti_basic(python: str, calls: tuple[str, ...]) -> None:
    basic = to(python, "python", "")
    given = [each.rstrip(".") for each in answers(basic, "", calls)]  # round(x,0) is `8.`
    assert given == answers(python, "python", calls), basic


def test_a_repeat_and_a_counted_loop_are_written_with_what_there_is() -> None:
    code = "define f(n)\n  repeat 3 times\n    n ← 2n\n  end repeat\n  repeat\n    n ← n - 1\n"
    code += "  until n mod 5 = 0\n  return n\nend"
    assert answers(to(code, "pseudocode", ""), "", ("4",)) == answers(code, "pseudocode", ("4",))


def test_a_program_keeps_its_questions_and_its_remarks() -> None:
    basic = (
        'Define f()=\nPrgm\n© Area of a circle\nRequest "Radius",r\na:=π*r^2 © in square units\n'
        'Disp "Area",a\nEndPrgm'
    )
    pseudocode = to(basic, "", "pseudocode")
    assert pseudocode == (
        '// Area of a circle\nprint "Radius"\ninput r\n// in square units\na ← π × r²\n'
        'print "Area", a\n'
    )
    assert to(pseudocode, "pseudocode", "") == (
        'Define f()=\nPrgm\n© Area of a circle\nRequest "Radius",r\n© in square units\na:=π*r^2\n'
        'Disp "Area",a\nEndPrgm'
    )
    assert "# in square units\n" in to(basic, "", "python")


@pytest.mark.parametrize(
    ("text", "start", "target", "line", "said"),
    [
        ("Define f()=\nPrgm\na:=1\nGoto b\nLbl b\nEndPrgm", "", "python", 4, "Goto b has no"),
        ("Define f()=\nPrgm\nTry\na:=1\nElse\nEndTry\nEndPrgm", "", "pseudocode", 3, "Try has no"),
        ("Define f()=\nPrgm\nDelVar a\nEndPrgm", "", "python", 3, "DelVar has no"),
        ("Define f(x)=\nFunc\nx+\nEndFunc", "", "python", 3, "Syntax"),
        ("def a(x):\n  return x\ndef b(x):\n  return x", "python", "", 0, "a, b"),
        ("def f(x):\n  X = 1\n  return x", "python", "", 2, "one name in TI-Basic"),
        ("def f(x):\n  if x > 1:\n    return 2\n  X = 1\n  return x", "python", "", 4, "one name"),
        (
            "def f(x):\n  while x > 9:\n    x = x - 1\n  if x > 1:\n    return 2\n"
            "  elif radians(x) > 1:\n    return 3\n  return x",
            "python",
            "",
            6,
            "radians",
        ),
        ("Define f(n)=\nPrgm\ntotal:=n\nDisp n\nEndPrgm", "", "python", 3, "stores total"),
        ("Define f(n)=\nPrgm\nDisp n\nl[1]:=n\nEndPrgm", "", "python", 4, "stores l"),
        ("def f(sum):\n  return 1", "python", "", 0, "a command of the calculator's"),
        ("def f(g, x):\n  return g(x, 1)", "python", "", 2, "given to this function"),
        ("def f(x):\n  print(x)\n  return x", "python", "", 0, "only a program can"),
        ("L = [[1], [2, 3]]", "python", "", 1, "not a matrix"),
        ("x = [k for k in L]", "python", "", 1, "a list made in one line"),
    ],
)
def test_what_cannot_be_said_is_refused_with_its_line(
    text: str, start: str, target: str, line: int, said: str
) -> None:
    with pytest.raises(CodeMistake) as mistake:
        to(text, start, target)
    assert said in mistake.value.said
    assert mistake.value.line == line or not line


def test_a_line_of_many_strings_is_read_at_once() -> None:
    """The review of batch 2026-12-29: each string made it ten times slower."""
    shown = ",".join(f'" solution {n} is ",a' for n in range(40))
    began = process_time()
    text = to(
        f'Define f()=\nPrgm\nDisp {shown},"© is a letter" © and this a remark\nEndPrgm',
        "",
        "python",
    )
    assert process_time() - began < 5
    assert "© is a letter" in text
    assert text.startswith("# and this a remark\n") or text.startswith("#  and this a remark\n")


def ran(text: str, language: str, call: str, *before: str) -> Session:
    session = local_session(Settings())
    wake_code(session)
    lines = [text] if not language else definitions(language, text, "f", is_function_name).values()
    for line in (*before, *lines, call):
        done = session.eval(line)
        assert done.error is None, (line, done.error)
    return session


@pytest.mark.parametrize("language", CODE)
def test_a_program_with_arguments_is_done_when_it_has_shown_its_lines(language: str) -> None:
    basic = "Define f(n)=\nPrgm\nLocal t\nt:=2*n\nDisp t\nEndPrgm"
    code = to(basic, "", language)
    for text, kind in ((basic, ""), (code, language), (to(code, language, ""), "")):
        session = ran(text, kind, "f(3)", "t:=7")
        done = session.eval("f(3)")
        assert (done.text, done.printed) == ("Done", ("6",)), text
        assert session.eval("t").text == "7", text


def test_a_function_that_shows_and_gives_nothing_is_an_error_in_a_sum() -> None:
    session = ran("def f(n):\n  print(n)", "python", "1")
    assert session.eval("f(3)").text == "Done"
    assert session.eval("f(3)+1").error is not None


def test_a_program_whose_names_are_no_longer_local_says_so() -> None:
    notes: list[str] = []
    basic = "Define f()=\nPrgm\nLocal t,u\nt:=1\nu:=t\nDisp u\nEndPrgm"
    translated(
        basic, "", "python", name="f", dialect=default_dialect(), is_command=is_function_name,
        notes=notes,
    )  # fmt: skip
    assert notes == ["t, u are not local now: a run changes the Problem's"]


def test_a_counter_takes_no_name_that_the_program_reads() -> None:
    code = "repeat 3 times\n  print i\nend repeat\n"
    basic = to(code, "pseudocode", "")
    session = ran(basic, "", "1", "i:=10")
    assert session.eval("f()").printed == ("10", "10", "10")
    assert session.eval("i").text == "10"
    assert "For i1," in to('repeat 2 times\n  print cas("i!")\nend repeat', "pseudocode", "")


def test_what_a_program_asks_for_is_asked_for_in_the_other_language() -> None:
    """FR-RUN-011: `Request` is for a number and `RequestStr` for text (Simon, 2026-12-30)."""
    basic = 'Define f()=\nPrgm\nRequest "r?",r\nRequestStr "n?",n\nDisp r,n\nEndPrgm'
    python = to(basic, "", "python")
    assert "r = input_num('r?')" in python
    assert "n = input('n?')" in python
    assert "print('r?')" not in python
    back = to(python, "python", "")
    assert 'Request "r?",r' in back
    assert 'RequestStr "n?",n' in back
    notes: list[str] = []
    assert "input n" in to(basic, "", "pseudocode", notes=notes)
    assert any(note.startswith("n: input takes a number") for note in notes)


@pytest.mark.parametrize(
    ("python", "basic"),
    [
        ("L = [0] * 4\nprint(L)", "seq(0,k,1,4)"),
        ("x = int(2.5)\nprint(x)", "iPart(2.5)"),
        ("x = str(5)\nprint(x)", "string(5)"),
        ("a = 1\nb = 2\na, b = b, a\nprint(a, b)", "new_a:=b"),
        ("L = [2, 1]\nL.sort()\nprint(L)", "SortA L"),
        ("x = comb(5, 2)\nprint(x)", "nCr(5,2)"),
        ("n = 4\nx = factorial(n)\nprint(x)", "n!"),
    ],
)
def test_the_new_python_in_ti_basic(python: str, basic: str) -> None:
    assert basic in to(python, "python", "")


@pytest.mark.parametrize(
    ("python", "said"),
    [
        ("L = [1]\nif 1 in L:\n    print(1)", "in, as a test"),
        ("L = [1, 2] * 2\nprint(L)", "only a list of one item"),
        ("x = 2 * float(input())\nprint(x)", "input"),
        ("L = [1, 2]\nx = L.pop()\nprint(x)", "pop has no equal"),
        ("x = choice([1, 2])\nprint(x)", "choice has no equal"),
    ],
)
def test_python_with_no_equal_in_ti_basic_says_so(python: str, said: str) -> None:
    """FR-XLT-003"""
    with pytest.raises(CodeMistake, match=said):
        to(python, "python", "")


def test_the_words_of_pythons_input_are_kept() -> None:
    python = 'r = input_num("Radius in cm")\nprint(r)\n'
    assert 'Request "Radius in cm",r' in to(python, "python", "")
    assert to(python, "python", "pseudocode") == 'print "Radius in cm"\ninput r\nprint r\n'


def test_a_repeated_item_that_may_differ_is_refused() -> None:
    """FR-XLT-003: `seq` works its item out for each place, and Python once."""
    with pytest.raises(CodeMistake, match="work the call out first"):
        to("def f(n):\n    return [randint(1, 6)] * n", "python", "")
    assert "seq(√(2),k,1,n)" in to("def f(n):\n    return [sqrt(2)] * n", "python", "")


def test_a_repeated_list_finds_a_free_counter() -> None:
    names = "k, j, k1, k2, k3"
    text = to(f"def f({names}):\n    return [0] * (k + j + k1 + k2 + k3)", "python", "")
    assert "seq(0,k4,1," in text
