"""The Python that CASSim runs (FR-XLT-002, FR-XLT-003): each piece gives what Python gives, in
Python and as the pseudocode it is translated to, and what is left out says so in plain words."""

from __future__ import annotations

import contextlib
import io
import re
from pathlib import Path

import pytest

from cassim.runtime.pseudocode import (
    pseudocode_to_python,
    python_to_program,
    python_to_pseudocode,
    run,
)
from cassim.runtime.pseudocode.interp import Interpreter
from cassim.runtime.pseudocode.settings import Settings
from cassim.runtime.pseudocode.translation_error import TranslationError
from cassim.runtime.pseudocode.tree import Program

EVERYTHING = "from math import *\nfrom random import randint, seed\nimport math\nimport random\n"


def _run(program: Program, settings: Settings | None = None) -> list[str]:
    result = Interpreter(program, settings or Settings(), trace=False).run()
    assert result.error is None, result.error
    return result.output


def _python(source: str) -> list[str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        exec(EVERYTHING + source, {})
    return out.getvalue().splitlines()


SAME_AS_PYTHON = {
    "add to a variable": "x = 1\nx += 4\nprint(x)",
    "every operator": "x = 7\nx -= 1\nx *= 5\nx //= 4\nx **= 2\nx %= 10\nprint(x)",
    "the right side is one value": "x = 2\nx *= 3 + 4\nprint(x)\nx -= 1 - 5\nprint(x)",
    "add to an item": "L = [1, 2, 3]\nfor i in range(3):\n    L[i] += i\nprint(L[0], L[1], L[2])",
    "add to a total in a loop": "s = 0\nfor k in range(5):\n    s += k\nprint(s)",
    "add items to a list": "L = [1]\nM = L\nL += [2, 3]\nprint(len(M), M[2])",
    "add an item that uses the list": "L = [1]\nL += [len(L)]\nprint(L)",
    "add items worked out": "def f(x):\n    return 2 * x\nL = [1]\nL += [f(1), f(2)]\nprint(L)",
    "add text": 's = "a"\ns += "b"\nprint(s)',
    "pass in an if": "x = 1\nif x > 0:\n    pass\nelse:\n    print(9)\nprint(x)",
    "pass in a loop": "for k in range(3):\n    pass\nprint(k)",
    "pass in a function": "def f(x):\n    pass\nf(1)\nprint(2)",
    "continue in for": "for k in range(5):\n    if k % 2 == 0:\n        continue\n    print(k)",
    "continue in while": (
        "k = 0\nwhile k < 5:\n    k += 1\n    if k == 3:\n        continue\n    print(k)"
    ),
    "continue in an inner loop": (
        "for i in range(3):\n    for j in range(3):\n        if j == i:\n            continue\n"
        "        print(i, j)"
    ),
    "continue in while True": (
        "k = 0\nwhile True:\n    k += 1\n    if k < 4:\n        continue\n    print(k)\n"
        "    if k > 2:\n        break"
    ),
    "continue skips the test at the end": (
        "k = 0\nwhile True:\n    k += 1\n    if k == 3:\n        continue\n"
        "    if k >= 3:\n        break\nprint(k)"
    ),
    "break in the middle": (
        "k = 0\nwhile True:\n    if k > 3:\n        break\n    k += 1\nprint(k)"
    ),
    "return from while True": (
        "def f(n):\n    while True:\n        n += 1\n        if n % 7 == 0:\n"
        "            return n\nprint(f(8))"
    ),
    "math by name": "print(round(math.sqrt(2) + math.sin(1) + math.log(5), 4))",
    "math's constants": "print(round(math.pi + math.e, 4))",
    "whole numbers from math": "print(math.floor(2.5), math.ceil(2.5))",
    "random by name": "random.seed(1)\nprint(0 <= random.random() < 1, random.randint(4, 4))",
    "math under a short name": "import math as m\nprint(round(m.cos(m.pi / 3), 4))",
    "a variable with a function's name": "sqrt = 5\nprint(sqrt + math.floor(math.sqrt(16)))",
    "radians and degrees": (
        "print(round(sin(radians(30)), 4), round(degrees(asin(0.5)), 4), round(degrees(pi)))"
    ),
    "a list is shared with a function": (
        "def grow(L):\n    L.append(9)\n    L[0] = 5\nA = [1]\ngrow(A)\nprint(len(A), A[0], A[1])"
    ),
    "two names for one list": "A = [1]\nB = A\nB.append(2)\nprint(len(A))",
    "swap two variables": "a = 1\nb = 2\na, b = b, a\nprint(a, b)",
    "two at once in a loop": "a, b = 0, 1\nfor k in range(9):\n    a, b = b, a + b\nprint(a, b)",
    "three at once": "a, b, c = 1, 2, 3\na, b, c = c, a, b\nprint(a, b, c)",
    "swap two items": "L = [1, 2, 3]\nL[0], L[2] = L[2], L[0]\nprint(L[0], L[1], L[2])",
    "an index given in the same line": "i = 0\nL = [5, 6]\ni, L[i] = 1, 9\nprint(i, L[0], L[1])",
    "one value for two": "a = b = 3\na += 1\nprint(a, b)",
    "one list for two": "A = B = [1]\nB.append(2)\nprint(len(A))",
    "in a list": "L = [1, 2]\nif 1 in L and 5 not in L:\n    print(1)\nprint(not 2 in L)",
    "in text": 's = "abc"\nprint("bc" in s, "x" in s)',
    "from the end of a list": "L = [4, 5, 6]\nL[-1] = 7\nprint(L[-1], L[-2], L[len(L) - 1])",
    "a list of zeros": "n = 3\nL = [0] * n\nL[1] = 5\nprint(len(L), L[0], L[1], 2 * [1, 2])",
    "repeated text": 'print("ab" * 3)',
    "sort": "L = [3, 1, 2]\nM = L\nL.sort()\nprint(M[0], M[1], M[2])",
    "sorted": 'L = [3, 1.5, 2]\nprint(sorted(L), L)\nprint(sorted(["b", "a"])[0])',
    "insert and remove": "L = [5, 6, 5]\nL.insert(0, 4)\nL.insert(2, 9)\nL.remove(5)\nprint(L)",
    "insert at a variable": "L = [5, 6]\nk = 1\nL.insert(k, 4)\nL.insert(len(L), 7)\nprint(L)",
    "pop": "L = [4, 5, 6, 7]\na = L.pop()\nb = L.pop(0)\nL.pop(-1)\nprint(a, b, L)",
    "pop in a loop": "L = [1, 2, 3]\nwhile len(L) > 0:\n    print(L.pop())",
    "counting": "print(factorial(5), comb(5, 2), comb(2, 5), gcd(12, 18))\nprint(math.comb(4, 2))",
    "a factorial of your own": (
        "def factorial(n):|    f = 1|    for k in range(2, n + 1):|        f *= k|    return f|"
        "print(factorial(4))"
    ).replace("|", chr(10)),
    "a median": ("L = [7, 1, 5, 3]\nL.sort()\nn = len(L)\nprint((L[n // 2 - 1] + L[n // 2]) / 2)"),
    "whole numbers": 'print(int(3.7), int(-3.7), int("12") + 1)',
    "decimals": 'print(float(2), float("1.5") * 2, float("1e3"))',
    "text of a number": 'n = 5\nprint(str(n) + "a")',
}


def _numbers(lines: list[str]) -> list[list[object]]:
    """Each printed line's words, with 0.50 and 0.5 (and TRUE and True) the same."""
    found: list[list[object]] = []
    for line in lines:
        words: list[object] = []
        for word in line.split():
            try:
                words.append(float(word))
            except ValueError:
                words.append(word.lower())
        found.append(words)
    return found


@pytest.mark.parametrize("source", SAME_AS_PYTHON.values(), ids=SAME_AS_PYTHON.keys())
def test_it_gives_what_python_gives(source: str) -> None:
    """FR-XLT-004: run as Python, as its pseudocode, and as that put back into Python."""
    expected = _numbers(_python(source))
    assert _numbers(_run(python_to_program(source))) == expected
    pseudocode = python_to_pseudocode(source)
    again = run(pseudocode)
    assert again.error is None, (pseudocode, again.error)
    assert _numbers(again.output) == expected, pseudocode
    assert _numbers(_python(pseudocode_to_python(pseudocode))) == expected, pseudocode


@pytest.mark.parametrize(
    "text",
    [
        "True", "1 > 2", "3.0", "6 / 2", "0.0", "-2.5", "1e20", "1.5e-7", "1234567.0", "100000.0",
        "2 ** 0.5 > 1", "[1, 2.0, 'a', True]", "3 + 4j", "2j", "1 - 1j", "'a'",
        "str(2.0)", "float(3)", "sqrt(9)", "7 // 2", "[[1, 2], [3.0]]", "0.0001", "0.00001", "1e16",
    ],
)  # fmt: skip
def test_values_are_printed_as_python_prints_them(text: str) -> None:
    """FR-XLT-004: `True` and `3.0`, where pseudocode has TRUE and 3."""
    source = f"print({text})"
    assert _run(python_to_program(source)) == _python(source)


def test_the_significant_figures_setting_still_holds_in_python() -> None:
    program = python_to_program("print(1 / 3, 200 / 3, 2e7 / 3)")
    assert _run(program) == ["0.333333 66.6667 6666666.7"]


def _typed(source: str, *inputs: str) -> list[str]:
    result = Interpreter(python_to_program(source), Settings(), inputs, trace=False).run()
    assert result.error is None, result.error
    return result.output


@pytest.mark.parametrize(
    ("asked", "typed", "shown"),
    [
        ("input()", "3", "3 True"),
        ('input("n? ")', "ab", "ab True"),
        ("float(input())", "3", "3.0 False"),
        ('int(input("n? "))', " 3 ", "3 False"),
        ("2 * float(input())", "1.5", "3.0 False"),
        ("input_num()", "3", "3 False"),
        ("input_num()", "2.5", "2.5 False"),
        ('input_num("z? ")', "3+4j", "(3+4j) False"),
        ("input_num()", "3+4i", "(3+4j) False"),
        ("input_num() + 1", "1/2", "1.5 False"),
    ],
)
def test_what_is_typed(asked: str, typed: str, shown: str) -> None:
    """FR-XLT-002: `input()` gives text, as Python's does (Simon, 2026-12-30), and `input_num()`,
    CASSim's own, a number."""
    source = f"def text(v):\n    return v == str(v)\nx = {asked}\nprint(x, text(x))"
    assert _typed(source, typed) == [shown]


def test_several_values_in_one_line_are_asked_for_in_order() -> None:
    assert _typed("print(int(input()) - int(input()))", "9", "2") == ["7"]
    assert _typed('for k in range(2):\n    print(input("next"))', "a", "b") == ["a", "b"]


def test_a_function_of_the_programs_own_called_input_num_is_used() -> None:
    assert _typed("def input_num():\n    return 8\nx = input_num()\nprint(x)") == ["8"]


@pytest.mark.parametrize(
    ("source", "typed", "said"),
    [
        ("x = input()\nprint(x * 2.5)", "3", "x is text, not a number: use float(input())"),
        ("x = input()\nprint(x + 1)", "3", "x is text, not a number: use float(input())"),
        ("x = input()\nprint(x > 1)", "3", "or input_num()"),
        ('print("a" + 1)', "", "use str(), or a comma in print"),
        ("x = int(input())", "2.5", "int needs a whole number, not 2.5"),
        ("x = float(input())", "abc", "float needs a number, not abc"),
        ("x = float(input())", "1/2", "input_num() takes that"),
        ("x = input_num()", "abc", "input_num needs a number, not abc"),
        ("L = [1]\nprint(L[-2])", "", ""),
    ],
)
def test_a_slip_with_text_and_numbers_is_explained(source: str, typed: str, said: str) -> None:
    result = Interpreter(python_to_program(source), Settings(), [typed]).run()
    assert result.halt == "error"
    assert said in (result.error or "")


def test_values_given_together_are_one_row_of_the_trace() -> None:
    """FR-TRC-001: one line of the program is one step."""
    result = Interpreter(python_to_program("a, b = 1, 2\na, b = b, a"), Settings()).run()
    rows = [step for step in result.steps if step.kind == "assign"]
    assert [[(c.name, c.new) for c in row.changes] for row in rows] == [
        [("a", 1), ("b", 2)],
        [("a", 2), ("b", 1)],
    ]


@pytest.mark.parametrize(
    ("python", "pseudocode"),
    [
        ("a, b = 1, 2", "a ← 1\nb ← 2\n"),
        ("a, b = b, a", "new_a ← b\nb ← a\na ← new_a\n"),
        ("a = b = 1", "a ← 1\nb ← 1\n"),
        ("x = L[-1]", "x ← L[len(L)]\n"),
        ("if 1 not in L:\n    x = 2", "if 1 not in L then\n  x ← 2\nend if\n"),
        ("x = input()", "input x\n"),
        ("L.sort()", "sort(L)\n"),
        ("L.insert(0, x)", "insert(L, 1, x)\n"),
        ("x = L.pop(k)", "x ← pop(L, k + 1)\n"),
        ("x = input_num()", "input x\n"),
    ],
)
def test_the_new_python_as_pseudocode(python: str, pseudocode: str) -> None:
    """FR-XLT-004"""
    assert python_to_pseudocode(python) == pseudocode


# Python only: a part of a list, a list of a range, and the largest first
ONLY_PYTHON = [
    "L = [1, 2, 3, 4]\nprint(L[1:3], L[:2], L[2:], L[-2:], L[::-1], L[::2], L[5:])",
    "L = [1, 2]\nM = L[:]\nM.append(3)\nN = list(L)\nN.append(4)\nprint(L, M, N)",
    "print(list(range(5)), list(range(2, 9, 3)), list(range(3, 0, -1)), list(range(0)))",
    "print(sum(range(1, 11)), len(range(4)), max(range(3)), list())",
    "L = [2, 3, 1]\nprint(sorted(L, reverse=True))\nL.sort(reverse=True)\nprint(L)",
]


@pytest.mark.parametrize("source", ONLY_PYTHON)
def test_parts_and_ranges_are_pythons(source: str) -> None:
    """FR-PY-001"""
    assert _run(python_to_program(source)) == _python(source)
    with pytest.raises(TranslationError):
        python_to_pseudocode(source)


def test_random_choices() -> None:
    source = "L = [2, 4, 6]\nx = choice(L)\ny = random.uniform(1, 2)\nz = choice('HT')\n"
    said = "print(x in L, 1 <= y <= 2, z in 'HT')"
    assert _run(python_to_program(source + said)) == ["True True True"]
    back = pseudocode_to_python(python_to_pseudocode(source))
    assert "from random import choice, uniform" in back
    assert _run(python_to_program(back + said)) == ["True True True"]


@pytest.mark.parametrize(
    ("source", "said"),
    [
        ("L = []\nL.pop()", "the list is empty"),
        ("L = [1]\nL.pop(3)", "outside the list"),
        ("L = [1]\nL.remove(5)", "not in the list"),
        ('L = [1, "a"]\nL.sort()', "cannot compare"),
        ("x = 5\nx.sort()", "sort needs a list"),
        ("print(factorial(-1))", "factorial takes 0 to 1,000"),
        ("print(factorial(2.5))", "whole numbers"),
        ("print(comb(100000, 5))", "comb takes 0 to 10,000"),
        ("print(choice([]))", "something in it"),
        ("L = list(range(10**9))", "longer than 100,000"),
        ("L = [1]\nprint(L[::0])", "cannot be 0"),
        ("x = 5\nprint(x[1:2])", "only a list"),
    ],
)
def test_a_slip_with_a_list_is_explained(source: str, said: str) -> None:
    assert said in (Interpreter(python_to_program(source), Settings()).run().error or "")


def test_a_line_that_changes_a_list_shows_it_in_the_trace() -> None:
    """FR-TRC-001: `x = L.pop()` changes both, and `L.sort()` the list, on one row each."""
    source = "L = [3, 1, 2]\nL.sort()\nx = L.pop()\nL.insert(0, 9)"
    steps = Interpreter(python_to_program(source), Settings()).run().steps
    assert [(s.line, {c.name: c.new for c in s.changes}) for s in steps[:-1]] == [
        (1, {"L": [3, 1, 2]}),
        (2, {"L": [1, 2, 3]}),
        (3, {"x": 3, "L": [1, 2]}),
        (4, {"L": [9, 1, 2]}),
    ]
    assert steps[1].changes[0].old == [3, 1, 2]
    assert (steps[1].calc, steps[3].calc) == ("sort", "insert 0, 9")


def test_in_pseudocode_a_place_counts_from_one() -> None:
    """FR-XLT-004"""
    done = run("L ← [5, 6]\ninsert(L, 1, 4)\nx ← pop(L, 2)\nsort(L)\nprint L, x")
    assert done.output == ["[4, 6] 5"]
    assert "outside" in (run("L ← [5]\nx ← pop(L, 0)").error or "")
    assert "cannot insert at 4" in (run("L ← [5]\ninsert(L, 4, 1)").error or "")


@pytest.mark.parametrize("source", ["x = 2 * float(input())", "a = 1\nL = [a + 1] * 3"])
def test_what_runs_but_has_no_pseudocode_says_so(source: str) -> None:
    python_to_program(source)
    with pytest.raises(TranslationError):
        python_to_pseudocode(source)


def test_a_number_that_a_loop_counts_to_is_read_whole() -> None:
    """FR-XLT-001: `range(float(input()))` is an error in Python."""
    source = "input n\ninput a\nfor k from 1 to n\n  a ← a / 2\nend for\n"
    python = pseudocode_to_python(source)
    assert "n = int(input('n = '))" in python
    assert "a = float(input('a = '))" in python


def test_more_than_a_thousand_passes_run() -> None:
    """FR-SET-009"""
    source = "s = 0\nfor k in range(5000):\n    s += k\nprint(s)"
    assert _run(python_to_program(source)) == ["12497500"]


NEEDS_NO_IMPORT = [
    "sqrt(4)", "sin(0)", "cos(0)", "tan(0)", "asin(0)", "acos(1)", "atan(0)", "exp(0)", "log(1)",
    "log10(100)", "floor(2.5)", "ceil(2.5)", "pi", "e", "radians(180)", "degrees(1)",
    "randint(1, 1)", "random()", "math.sqrt(4)", "math.pi", "random.randint(2, 2)",
]  # fmt: skip


@pytest.mark.parametrize("text", NEEDS_NO_IMPORT)
def test_the_common_functions_need_no_import(text: str) -> None:
    """FR-XLT-002: a student does not have to import the basics, as pseudocode has them."""
    assert len(_run(python_to_program(f"print({text})"))) == 1


@pytest.mark.parametrize(
    "line",
    [
        "import math", "import random", "import math, random", "import math as m",
        "from math import *", "from random import *", "from math import sqrt, pi, degrees",
        "from cmath import phase",
    ],
)  # fmt: skip
def test_an_import_of_the_basics_is_fine_too(line: str) -> None:
    assert _run(python_to_program(f"{line}\nprint(sqrt(9))")) == ["3.0"]


@pytest.mark.parametrize(
    ("source", "said"),
    [
        ('x = 1\nprint(f"{x}")', "an f-string: separate what to print with commas"),
        ("x = [k for k in range(3)]", "a list made in one line"),
        ("L = [1, 2]\na, b = L", "giving several variables values from one thing"),
        ("(a, b) = c = 1, 2", "a second = after several variables"),
        ("x = (1, 2)", "a tuple: make a list"),
        ("x = None", "None"),
        ("x = 1 if 2 > 1 else 0", "if and else inside a line: use an if block"),
        ("x = 1\nif x is 1:\n    print(1)", "is: use =="),
        ("L = [1]\nL[0:1] = [2]", "a slice"),
        ("L = [1]\nL.reverse()", ".reverse()"),
        ("L = [1]\nL.pop(1, 2)", ".pop()"),
        ("L = [1]\nprint(sorted(L, key=abs))", "an argument given by name"),
        ("print(range(5))", "range outside a for loop"),
        ("def comb(a):\n    return math.comb(a, 1)", "the module's comb"),
        ("L = [1]\nL[randint(0, 0)] += 1", "a function call in the brackets"),
        ("f = lambda x: x", "lambda: define the function with def"),
        ("import numpy", "import numpy"),
        ("from math import perm", "from math import perm"),
        ("print(math.perm(3))", "math.perm"),
        ("print(1, end='')", "end= in print"),
        ("x = 0\nwhile x > 1:\n    x = 2\nelse:\n    print(1)", "else after a while loop"),
        ("def f(x):\n    global y\n    y = x", "global: return the new value"),
        ("x = 2 ^ 3", "^: use ** for a power"),
    ],
)
def test_what_is_left_out_is_named_as_a_student_would(source: str, said: str) -> None:
    """FR-XLT-003: in words from the page, not the names of Python's syntax tree."""
    with pytest.raises(TranslationError) as error:
        python_to_program(source)
    assert said in str(error.value)


def test_degree_mode_leaves_an_angle_in_degrees_alone() -> None:
    """FR-XLT-001: the angle functions take degrees there, so `radians` has nothing to do."""
    source = "print(round(sin(radians(30)), 4), round(degrees(atan(1)), 4))"
    degree = Settings(angle="degree")
    assert _run(python_to_program(source), degree) == ["0.5 45.0"]
    pseudocode = python_to_pseudocode("y = sin(radians(x))", degree=True)
    assert pseudocode == "y ← sin(x)\n"
    assert "y = sin(radians(x))" in pseudocode_to_python(pseudocode, degree)
    assert python_to_pseudocode("y = sin(radians(x))") == "y ← sin(radians(x))\n"


@pytest.mark.parametrize("word", ["break", "continue"])
def test_break_and_continue_need_a_loop(word: str) -> None:
    """FR-PSE-001: also where a function is called from a loop."""
    source = f"define f(x)\n  {word}\nend\nfor k from 1 to 2\n  y ← f(k)\nend for\n"
    assert run(source).error == f"{word} is only for inside a loop"


def test_continue_in_repeat_until_goes_to_the_test() -> None:
    """FR-XLT-004: and so it does in the Python, whose `while True` has its test at the end."""
    source = (
        "k ← 0\nrepeat\n  k ← k + 1\n  if k = 3 then\n    continue\n  end if\n  print k\n"
        "until k ≥ 3\n"
    )
    assert run(source).output == ["1", "2"]
    assert _python(pseudocode_to_python(source)) == ["1", "2"]


# ---- the wiki's list ----------------------------------------------------------------------------

WIKI = Path(__file__).parents[2] / "docs" / "wiki" / "Pseudocode.md"
GIVEN = 'a = 1\nb = 2\nx = 3\ny = 0.5\nL = [1, 2, 3]\nM = [[1, 2], [3, 4]]\nz = 3 + 4j\ns = "ab"\n'
# How each item of the list that is not a whole line by itself is tried
IN_FULL = {
    "if": "if x > 1:\n    y = 1", "elif": "if x > 5:\n    y = 1\nelif x > 1:\n    y = 2",
    "else": "if x > 5:\n    y = 1\nelse:\n    y = 2", "pass": "if x > 1:\n    pass",
    "for k in range(1, 10, 2)": "for k in range(1, 10, 2):\n    y = k",
    "for v in L": "for v in L:\n    y = v", "while": "while x < 9:\n    x += 1",
    "while True": "while True:\n    x += 1\n    if x > 9:\n        break\n    y = x",
    "break": "for v in L:\n    break", "continue": "for v in L:\n    continue",
    "else after": "for v in L:\n    y = v\nelse:\n    y = 0",
    "def f(x, n=2)": "def f(x, n=2):\n    return x**n\nprint(f(3), f(3, 3))",
    "return": "def f(x):\n    return x\nprint(f(3))",
    "f(3, n=5)": "def f(x, n=2):\n    return x**n\nprint(f(3, n=5))",
    "lambda": "f = lambda t: t", "global": "def f(t):\n    global x\n    x = t\nf(1)",
    "def f(x: int)": "def f(x: int):\n    return x",
    "return 1, 2": "def f(x):\n    return 1, 2\nf(1)",
    "match": "match x:\n    case 1:\n        y = 1", "try": "try:\n    x = 1\nexcept:\n    x = 2",
    "class": "class A:\n    pass", "and": "print(x > 1 and x < 5)", "or": "print(x > 1 or x < 5)",
    "not": "print(not x > 1)", "import random": "import random\nprint(random.randint(1, 1))",
    "import math": "import math\nprint(math.pi)", "None": "x = None",
}  # fmt: skip
OPERATORS = {"+", "-", "*", "/", "//", "%", "**", "==", "!=", "<", "<="}
FUNCTIONS = {
    "abs", "round", "sqrt", "exp", "log", "log10", "sin", "cos", "tan", "asin", "acos", "atan",
    "radians", "degrees", "floor", "ceil",
}  # fmt: skip


def _listed() -> tuple[list[str], list[str]]:
    """What the wiki says works, and what it says does not."""
    section = WIKI.read_text(encoding="utf-8").split("## Which Python it runs")[1].split("\n## ")[0]
    rows = [line.split(" | ") for line in section.splitlines() if line.startswith("| **")]
    assert len(rows) > 10

    def column(number: int) -> list[str]:
        return [text for row in rows for text in re.findall(r"`([^`]+)`", row[number])]

    return column(1), column(2)


def _tried(text: str) -> str:
    if text in OPERATORS:
        return f"print(x {text} 2)"
    if re.fullmatch(r"(//|\*\*|[-+*/%])=", text):
        return f"x {text} 2"
    if text in FUNCTIONS:
        return f"print({text}(1))"
    if text in IN_FULL:
        return IN_FULL[text]
    statement = "=" in re.sub(r"[(\[].*[)\]]|==", "", text) or text.startswith(("import", "from"))
    statement = statement or text.startswith(("L.append", "L.sort", "L.insert", "L.remove", "seed"))
    return text if statement or text.startswith("print") else f"print({text})"


def _outcome(text: str) -> str:
    """An error, or nothing if it ran."""
    try:
        program = python_to_program(GIVEN + _tried(text))
    except TranslationError as error:
        return str(error)
    return Interpreter(program, Settings(), inputs=["4"], trace=False).run().error or ""


@pytest.mark.parametrize("text", _listed()[0])
def test_what_the_wiki_says_works_does(text: str) -> None:
    """FR-XLT-002: the wiki's list is the one place that says which Python runs."""
    assert _outcome(text) == ""


@pytest.mark.parametrize("text", _listed()[1])
def test_what_the_wiki_says_is_left_out_is_refused(text: str) -> None:
    """FR-XLT-003: never a wrong answer in place of an error."""
    assert _outcome("else after" if text == "else" else text) != ""


@pytest.mark.parametrize(
    "source",
    [
        "L = [1]\nL += [len(L), len(L)]",
        "M = [[], []]\nM[randint(0, 1)] += [1, 2]",
        "L = [1]\ndef n():\n    return len(L)\nL += [n(), n()]",
    ],
)
def test_items_that_depend_on_the_list_they_go_in_are_refused(source: str) -> None:
    """Python works all of them out first; one at a time gives another answer (FR-XLT-004)."""
    with pytest.raises(TranslationError, match="depend on the list"):
        python_to_program(source)


def test_a_number_with_a_power_of_ten_is_not_eulers_number() -> None:
    """`1e+20` in pseudocode is 1·e + 20, which printed 22.7183 (found 2026-12-29)."""
    for source, wanted in (("1e20", "1E20"), ("2.5e-9", "2.5E-9"), ("300000.0", "300000.0")):
        text = python_to_pseudocode(f"print({source})")
        assert text.strip() == f"print {wanted}"
        assert float(run(text).output[0].replace("ᴇ", "e")) == float(source)
        assert float(source) == float(re.findall(r"print\((.*)\)", pseudocode_to_python(text))[0])


@pytest.mark.parametrize(
    "source",
    [
        "def pop(s):\n    return s.pop()\nprint(pop([1, 2]))",
        "def insert(L, x):\n    L.insert(0, x)\nM = [2]\ninsert(M, 1)\nprint(M[0], M[1])",
        "def sort(L):\n    M = L[:]\n    M.sort()\n    return M\nprint(sort([2, 1])[0])",
        "def slice(a):\n    return 9\nprint([1, 2, 3][1:][0], slice(1))",
        'x = "7"\nprint("0" * (3 - len(x)) + x)\nprint(3 * "4")',
        "L = [1, 2, 3]\nfor x in L:\n    L.remove(x)\nprint(len(L), L[0])",
        "L = [1, 2]\nfor x in L:\n    if x < 5:\n        L.append(x + 2)\nprint(len(L), L[-1])",
    ],
)
def test_it_runs_as_in_python(source: str) -> None:
    """FR-PY-001, FR-XLT-004: found by the review of 2026-12-30."""
    assert _run(python_to_program(source)) == _python(source)


def test_a_method_beside_a_function_of_its_name_is_not_translated() -> None:
    """FR-XLT-003: in pseudocode both would be `pop(…)`."""
    with pytest.raises(TranslationError, match="a list's pop beside your own pop"):
        python_to_pseudocode("def pop(s):\n    return s.pop()\nprint(pop([1, 2]))")


def test_values_given_together_when_a_function_reads_one_of_them() -> None:
    """FR-XLT-004"""
    source = "a = 5\ndef f():\n    return a\na, b = 1, f()\nprint(a, b)"
    assert run(python_to_pseudocode(source)).output == _python(source) == ["1 5"]


@pytest.mark.parametrize(
    ("pseudocode", "typed", "wanted"),
    [
        ("input n\nL ← [0] × n\nprint len(L)", "2", "2"),
        ("input n\nm ← n + 1\nprint factorial(m)", "3", "24"),
        ("input n\nprint gcd(n, 12)", "8", "4"),
        ("input r\nL ← [1, 2, 3]\nprint L[round(r × 2)]", "0.5", "1"),
    ],
)
def test_what_is_read_is_whole_only_where_python_needs_it(
    pseudocode: str, typed: str, wanted: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """FR-XLT-004: `int(input())` or `float(input())`, run by Python itself."""
    assert run(pseudocode, inputs=[typed]).output == [wanted]
    monkeypatch.setattr("builtins.input", lambda _="": typed)
    assert _python(pseudocode_to_python(pseudocode)) == [wanted]
