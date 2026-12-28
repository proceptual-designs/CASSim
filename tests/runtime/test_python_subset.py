"""The Python that CASSim runs (FR-XLT-002, FR-XLT-003): each piece gives what Python gives, in
Python and as the pseudocode it is translated to, and what is left out says so in plain words."""

from __future__ import annotations

import contextlib
import io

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
    assert _run(python_to_program(f"{line}\nprint(sqrt(9))")) == ["3"]


@pytest.mark.parametrize(
    ("source", "said"),
    [
        ('x = 1\nprint(f"{x}")', "an f-string: separate what to print with commas"),
        ("x = [k for k in range(3)]", "a list made in one line"),
        ("a, b = 1, 2", "giving several variables values at once"),
        ("a = b = 1", "two = in one line"),
        ("x = (1, 2)", "a tuple: make a list"),
        ("x = None", "None"),
        ("x = 1 if 2 > 1 else 0", "if and else inside a line: use an if block"),
        ("L = [1]\nif 1 in L:\n    print(1)", "in, as a test"),
        ("x = 1\nif x is 1:\n    print(1)", "is: use =="),
        ("L = [1]\nprint(L[-1])", "the last item is L[len(L) - 1]"),
        ("L = [1]\nprint(L[0:1])", "a slice"),
        ("L = [1]\nL.pop()", ".pop()"),
        ("L = [1]\nL[randint(0, 0)] += 1", "a function call in the brackets"),
        ("x = 2 * float(input())", "input inside a calculation"),
        ("f = lambda x: x", "lambda: define the function with def"),
        ("import numpy", "import numpy"),
        ("from math import factorial", "from math import factorial"),
        ("print(math.factorial(3))", "math.factorial"),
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
    assert _run(python_to_program(source), degree) == ["0.5 45."]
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
