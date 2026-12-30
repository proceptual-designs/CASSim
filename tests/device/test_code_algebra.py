# Requirements traced here: NFR-SEC-004
"""Algebra in pseudocode and Python programs (SDD-19 part 1), in both calculators' dialects."""

from __future__ import annotations

import pytest

import cassim.devices.classpad.dialect
import cassim.devices.nspire.dialect  # noqa: F401 (each registers its dialect)
from cassim.core.dialect import dialect_named
from cassim.core.session import Session
from cassim.device.code_algebra import SessionAlgebra, code_settings
from cassim.runtime.pseudocode import Interpreter, RunResult, python_to_program, run, trace


def session(name: str = "nspire", *lines: str) -> Session:
    made = Session(dialect=dialect_named(name))
    for line in lines:
        assert not made.eval(line).error, line
    return made


def python(source: str, on: Session | None = None) -> RunResult:
    on = on if on is not None else session()
    program = python_to_program(source)
    return Interpreter(program, code_settings(on), algebra=SessionAlgebra(on)).run()


def shown(source: str, *lines: str, dialect: str = "nspire") -> str:
    result = python(source, session(dialect, *lines))
    assert result.error is None, result.error
    return "|".join(result.output)


@pytest.mark.parametrize("dialect", ["nspire", "classpad"])
def test_the_designs_examples(dialect: str) -> None:
    source = """def tangent(f, x, a):
    return tangentLine(f, x, a)

def turning(f, x):
    return solve(derivative(f, x) == 0, x)

print(tangent(x**2, x, 3))
print(turning(x**2 - 4*x, x))
"""
    answer = "x=2" if dialect == "nspire" else "[x=2]"
    assert shown(source, dialect=dialect) == f"6*x-9|{answer}"


@pytest.mark.parametrize(
    ("expression", "answer"),
    [
        ("2*t + 1", "2*t+1"),
        ("-x", "-x"),
        ("x - x", "0"),
        ("(x + 1)**2 / (x + 1)", "x+1"),
        ("sqrt(2)", "√(2)"),
        ("sqrt(16)", "4"),
        ("2**(1/2)", "√(2)"),
        ("1/2 + 1/3", "5/6"),
        ("0.1 + 0.2", "0.3"),
        ("sin(pi/3)", "√(3)/2"),
        ("e**x", "ⅇ^x"),
        ("log10(100)", "2"),
        ("asin(1)", "π/2"),
        ("abs(x)", "abs(x)"),
        ("i + 1", "i+1"),
        ("round(sqrt(2), 3)", "1.414"),
        ("factor(12)", "2^2*3"),
        ("expand((x + 1)**2)", "x^2+2*x+1"),
        ("sum([x, x, 1])", "2*x+1"),
        ("min(3, sqrt(2))", "√(2)"),
        ("len([x, 1])", "2"),
        ("[x] + [1]", "[x, 1]"),
        ("det([[1, 2], [3, 4]])", "-2"),
        ("nInt(x**2, x, 0, 3)", "9.0"),
        ("nDerivative(x**2, x == 3)", "6.0"),
        ("limit(sin(x)/x, x, 0)", "1"),
        ("solve(x**2 == 4, x)", "x=-2 or x=2"),
        ("solve([x + y == 3, x - y == 1], [x, y])", "x=2 and y=1"),
        ("zeros(x**2 - 1, x)", "[-1, 1]"),
        ("0 < x < 1", "0<x<1"),
        ("sqrt(2) < 2", "True"),
        ("x == x", "True"),
        ("7 // 2", "3"),
        ("7 % 4", "3"),
    ],
)
def test_an_expressions_value(expression: str, answer: str) -> None:
    got = shown(f"print({expression})")
    assert got == answer


def test_a_program_reads_the_problems_variables_and_functions() -> None:
    lines = ("a:=5", "Define f(x)=x^2+x", "l:={1,2,3}")
    assert shown("print(a*x, f(3), f(t), sum(l), l[2])", *lines) == "5*x 12 t^2+t 6 3"
    on = session("nspire", *lines)
    before = on.scope.revision
    python("a = 7\nx = 1\nprint(a)", on)
    assert on.scope.revision == before  # a program's own variables are not the Problem's


def test_cas_reads_text_with_the_calculators_parser() -> None:
    source = 'def roots(a):\n    return cas("solve(x^2=a,x)")\n\nprint(roots(9), cas("√(8)"))'
    assert shown(source) == "x=-3 or x=3 2*√(2)"
    for text in ("5→b", "b:=5", "__import__('os')", "2+"):
        on = session()
        assert python(f'print(cas("{text}"))', on).halt == "error"
        assert not on.is_defined("b")
    assert "cas needs maths as text" in (python("print(cas(3))").error or "")


@pytest.mark.parametrize(
    ("source", "said"),
    [
        ("if x > 0:\n    print(1)", "cannot tell whether x>0 is true"),
        ("while x:\n    print(1)", "cannot tell whether x is true"),
        ("print(g(3))", "g is not defined"),
        ("print(solve)", "solve is a function"),
        ("def g(x):\n    return x**2\n\nprint(derivative(g, x))", "g is a function: write g(x)"),
        ("for k in range(1, x):\n    print(k)", "a for loop"),
        ("print(solve(x))", "Too few arguments"),
    ],
)
def test_what_cannot_be_done_is_said_plainly(source: str, said: str) -> None:
    result = python(source)
    assert result.halt == "error"
    assert said in (result.error or "")
    assert "Internal" not in (result.error or "")


def test_a_function_given_with_its_variable() -> None:
    source = "def g(x):\n    return x**2\n\nprint(derivative(g(x), x), derivative(g(t), t))"
    assert shown(source) == "2*x 2*t"
    on = session()
    pseudo = "define D(f(x), x)\n  return derivative(f(x), x)\nend\nprint D(a×t^2, t)"
    done = run(pseudo, code_settings(on), algebra=SessionAlgebra(on))
    assert (done.output, done.error) == (["2*a*t"], None)


def test_loops_with_algebra_and_the_names_with_no_value() -> None:
    result = python("total = 0\nfor k in range(1, 4):\n    total = total + x**k\nprint(total)")
    assert result.output == ["x^3+x^2+x"]
    assert result.symbols == ("x",)
    table = trace.vertical(result, code_settings(session()))
    cells = [row.cells["total"] for row in table.rows if "total" in row.cells]
    assert cells == ["0", "x", "x^2+x", "x^3+x^2+x"]
    assert "(x^2+x)" not in table.rows[-2].calc


def test_the_settings_follow_the_problem() -> None:
    on = session()
    assert code_settings(on).number == "auto"
    assert code_settings(on).display == 8
    assert code_settings(session("classpad")).number == "exact"  # Standard: 0.5 is 1/2
    assert shown("print(0.5)", dialect="classpad") == "1/2"


def test_without_a_calculator_nothing_changes() -> None:
    """The Code view on its own (SDD-19, decided 1): a typing mistake is an error."""
    assert run("print x").error == "x is not defined"
    assert run("print sqrt(2)").output == ["1.41421"]
    assert run("print solve(1, 2)").error == "solve is not defined"


@pytest.mark.parametrize("dialect", ["nspire", "classpad"])
def test_lists_and_counting_with_exact_values(dialect: str) -> None:
    """FR-PY-001: the program's own functions, on a calculator too."""
    source = """L = sorted([3, sqrt(2), 1])
L.insert(0, factorial(4))
x = L.pop()
print(L[1:3], x, comb(5, 2), gcd(12, 18), L[-1] ** 2)
"""
    root = "√(2)" if dialect == "nspire" else "√2"
    assert shown(source, dialect=dialect) == f"[1, {root}] 3 10 6 2"


def test_letters_cannot_be_put_in_order() -> None:
    assert "a name has no value" in (python("print(sorted([w, 1]))").error or "")


def test_the_last_row_of_a_matrix() -> None:
    """FR-PY-001: m[-1], as L[-1]."""
    source = 'm = cas("[1,2;3,4]")\nprint(m[-1][0], m[0][0])'
    assert shown(source) == "3 1"
    assert "row -3 is outside" in (python(source.replace("-1", "-3")).error or "")
