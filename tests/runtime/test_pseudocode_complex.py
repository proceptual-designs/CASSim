"""Complex numbers in pseudocode (FR-PSE-011, FR-SET-003): exact parts, the Real or Complex
domain, how they are shown and typed, and what they become in Python and back."""

import math
from fractions import Fraction

import pytest
from hypothesis import given
from hypothesis import strategies as st

from cassim.devices.pseudocode.typing_aids import convert_symbols
from cassim.runtime.pseudocode import Settings, TranslationError, arith, run
from cassim.runtime.pseudocode.exact_complex import Gaussian, made
from cassim.runtime.pseudocode.from_python import python_to_pseudocode
from cassim.runtime.pseudocode.interp import infer_input
from cassim.runtime.pseudocode.settings import updated
from cassim.runtime.pseudocode.to_python import pseudocode_to_python

AUTO = Settings(number="auto")
COMPLEX = Settings(complex_domain=True)


def shown(expression: str, **changes: object) -> str:
    result = run(f"print {expression}", updated(Settings(), changes))
    assert result.error is None, result.error
    return result.output[0]


def error(expression: str, **changes: object) -> str:
    return run(f"print {expression}", updated(Settings(), changes)).error or ""


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("(1+2i)*(3-i)", "5+5ⅈ"),
        ("(1+2ⅈ)(3-ⅈ)", "5+5ⅈ"),
        ("ⅈ", "ⅈ"),
        ("-ⅈ", "-ⅈ"),
        ("3-ⅈ", "3-ⅈ"),
        ("ⅈ²", "-1"),
        ("(1+ⅈ)^8", "16"),
        ("(1+2ⅈ)-(1+2ⅈ)", "0"),
        ("complex(1, 2)", "1+2ⅈ"),
        ("complex(3, 0)", "3"),
        ("2@i", "2ⅈ"),
        ("0.5+2ⅈ", "0.5+2.ⅈ"),  # a decimal anywhere makes it approximate
        ("0.5ⅈ", "0.5ⅈ"),
        ("(0.5+ⅈ)(0.5-ⅈ)", "1.25"),
    ],
)
def test_whole_numbers_stay_exact(expression: str, expected: str) -> None:
    """FR-PSE-011: in every number mode, a part that is zero is left out."""
    assert shown(expression) == expected
    assert shown(expression, number="auto") == expected


def test_division_follows_the_number_mode() -> None:
    assert shown("(1+2ⅈ)÷(3-ⅈ)") == "0.1+0.7ⅈ"
    assert shown("(1+2ⅈ)÷(3-ⅈ)", number="auto") == "1/10+7ⅈ/10"
    assert shown("(1+ⅈ)^-2") == "-0.5ⅈ"
    assert shown("(1+ⅈ)^-2", number="auto") == "-ⅈ/2"
    assert shown("0.5+0.25ⅈ", number="exact") == "1/2+ⅈ/4"
    assert "division by zero" in error("(1+ⅈ)÷(ⅈ-ⅈ)")


def test_the_domain_decides_roots_and_logs_of_negative_numbers() -> None:
    """FR-SET-003: an error in Real, which says what to choose; an answer in Complex."""
    for expression in ("√(-4)", "(-8)^(1/3)"):
        assert "Real domain; choose Complex" in error(expression)
    assert "positive" in error("ln(-1)")
    assert shown("√(-4)", complex_domain=True) == "2ⅈ"
    assert shown("√(-1/4)", complex_domain=True, number="auto") == "ⅈ/2"
    assert shown("√(-2)", complex_domain=True) == "1.41421ⅈ"
    assert shown("(-8)^(1/3)", complex_domain=True) == "1.+1.73205ⅈ"
    assert shown("ln(-1)", complex_domain=True) == "3.14159ⅈ"
    assert shown("log10(-100)", complex_domain=True) == "2.+1.36438ⅈ"
    assert shown("√(9)", complex_domain=True) == "3"  # a real answer stays real
    assert "positive" in error("ln(0)", complex_domain=True)


def test_roots_of_complex_numbers_are_exact_where_they_can_be() -> None:
    assert shown("√(3+4ⅈ)") == "2+ⅈ"
    assert shown("√(-3-4ⅈ)") == "1-2ⅈ"
    assert shown("√(1+ⅈ)") == "1.09868+0.45509ⅈ"


def test_the_functions_of_a_complex_number() -> None:
    assert shown("re(3-4ⅈ)") == "3"
    assert shown("im(3-4ⅈ)") == "-4"
    assert shown("conj(3-4ⅈ)") == "3+4ⅈ"
    assert shown("|3-4ⅈ|") == "5"
    assert shown("|1+ⅈ|") == "1.41421"
    assert shown("arg(1+ⅈ)", angle="degree") == "45."
    assert shown("arg(-2)") == "3.14159"
    assert [shown(f"{name}(2.5)") for name in ("re", "im", "conj")] == ["2.5", "0.", "2.5"]
    assert "not defined" in error("arg(0)")
    assert "comparison needs real numbers" in error("1+ⅈ < 2")
    assert "real number" in error("floor(1+ⅈ)")


def test_a_program_can_use_the_new_function_names_for_itself() -> None:
    assert run("re ← 4\narg ← 5\nprint re × arg", Settings()).output == ["20"]
    source = "define re(x)\n  return x + 1\nend\nprint re(1)"
    assert run(source, Settings()).output == ["2"]
    assert ".real" not in pseudocode_to_python(source)


def test_rounding_error_is_not_shown_as_a_part() -> None:
    """ⅇ^(ⅈπ) is -1+1.2ᴇ-16ⅈ in decimals: shown as -1., and in full when asked."""
    assert shown("ⅇ^(ⅈπ)") == "-1."
    assert shown("exp(ⅈπ/2)") == "1.ⅈ"
    assert "ⅈ" in shown("ⅇ^(ⅈπ)", display="full")
    assert shown("1+0.000001ⅈ") == "1.+1.ᴇ-6ⅈ"  # small, but not rounding error


def test_i_is_an_ordinary_variable_once_assigned() -> None:
    assert run("i ← 3\nprint 2i, 2ⅈ", Settings()).output == ["6 2ⅈ"]
    assert run("for i from 1 to 2\n  print i\nend for", Settings()).output == ["1", "2"]


def test_the_symbol_is_a_word_of_its_own() -> None:
    """`a+bⅈ` is a + b × ⅈ, not a variable called bⅈ; and it is printed that way."""
    source = "a ← 1\nb ← 2\nprint a+bⅈ, ⅇ^(ⅈπ)"
    assert run(source, Settings()).output == ["1+2ⅈ -1."]
    assert "a + bⅈ" in python_to_pseudocode("a = 1\nb = 2\nprint(a + b * 1j)").replace(" × ", "")
    assert run("ⅈ ← 3", Settings()).error is not None


@pytest.mark.parametrize(
    ("typed", "value"),
    [
        ("1+2i", Gaussian(1, 2)),
        ("1 - ⅈ", Gaussian(1, -1)),
        ("-2ⅈ", Gaussian(0, -2)),
        ("−2i", Gaussian(0, -2)),
        ("ⅈ", Gaussian(0, 1)),
        ("1/2+3/4i", Gaussian(Fraction(1, 2), Fraction(3, 4))),
        ("0.5+2i", 0.5 + 2j),
        ("3+0i", 3),
        ("i", "i"),  # a name or a letter, as typed text
        ("hi", "hi"),
        ("1/0+i", "1/0+i"),
    ],
)
def test_input_reads_a_complex_number(typed: str, value: object) -> None:
    found = infer_input(typed, AUTO)
    assert found == value
    assert type(found) is type(value)


def test_the_trace_brackets_a_complex_value_in_a_product_or_power() -> None:
    steps = run("z ← 1+2ⅈ\nw ← z^2-z\nv ← 1+z", Settings()).steps
    calcs = [step.calc for step in steps]
    assert calcs[0] == "z = 1 + 2ⅈ = 1+2ⅈ"
    assert calcs[1] == "w = (1+2ⅈ)^2 − (1+2ⅈ) = −4+2ⅈ"
    assert calcs[2] == "v = 1 + 1+2ⅈ = 2+2ⅈ"


SMALL = st.integers(-50, 50)
PARTS = st.one_of(SMALL, st.fractions(-20, 20, max_denominator=12))
NUMBERS = st.builds(made, PARTS, PARTS)


@given(NUMBERS, NUMBERS)
def test_exact_arithmetic_agrees_with_pythons(x: object, y: object) -> None:
    """The exact answers are Python's decimal ones, and undo each other exactly."""

    def close(exact: object, decimal: complex) -> bool:
        assert arith.is_number(exact)
        assert not isinstance(exact, float)
        return abs(complex(exact) - decimal) <= 1e-9 * max(1.0, abs(decimal))

    assert arith.is_number(x)
    assert arith.is_number(y)
    a, b = complex(x), complex(y)
    assert close(arith.add(x, y), a + b)
    assert close(arith.sub(x, y), a - b)
    assert close(arith.mul(x, y), a * b)
    assert close(arith.power(x, 3, AUTO), a * a * a)
    if y != 0:
        assert close(arith.div(x, y, AUTO), a / b)
        assert arith.mul(arith.div(x, y, AUTO), y) == x


@given(NUMBERS)
def test_a_square_has_its_exact_root(z: object) -> None:
    source_settings = Settings(number="auto", complex_domain=True)
    square = arith.mul(z, z)
    text = arith.format_value(square, source_settings)
    result = run(f"print √({text})", source_settings)
    assert result.error is None
    assert result.output[0] in {
        arith.format_value(z, source_settings),
        arith.format_value(arith.neg(z), source_settings),
    }


def test_python_gets_cmath_and_its_own_complex_numbers() -> None:
    code = pseudocode_to_python("z ← 1+2ⅈ\nprint √(z), ln(z), arg(z), re(z), im(z), conj(z)")
    assert "from cmath import log, phase, sqrt" in code
    assert "z = 1 + 2j" in code
    assert "sqrt(z), log(z), phase(z), z.real, z.imag, z.conjugate()" in code
    assert "from math" not in code
    degrees = pseudocode_to_python("print arg(1+ⅈ)", Settings(angle="degree"))
    assert "degrees(phase(1 + 1j))" in degrees
    assert "from cmath import sqrt" in pseudocode_to_python("print √(-4)", COMPLEX)
    assert "cmath" not in pseudocode_to_python("print √(4)")


def test_a_division_of_complex_numbers_is_not_a_fraction_in_python() -> None:
    """Python's Fraction refuses a complex number."""
    code = pseudocode_to_python("z ← 1+2ⅈ\nw ← z/2\nprint 1/2 + w", AUTO)
    assert "w = z / 2" in code
    assert "Fraction(1) / Fraction(2)" in code


def test_the_natural_log_is_log_in_python() -> None:
    """`ln(2)` was left as `ln(2)`, which Python does not have."""
    for name in ("ln", "loge"):
        code = pseudocode_to_python(f"print {name}(2)")
        assert "from math import log" in code
        assert "print(log(2))" in code
    back = python_to_pseudocode("from math import log\nprint(log(2))")
    assert "print ln(2)" in back
    assert run(back, Settings(display=8)).output == [f"{math.log(2):.8g}"]


@pytest.mark.parametrize("settings", [Settings(), COMPLEX, AUTO, Settings(angle="degree")])
def test_a_complex_program_comes_back_from_python_the_same(settings: Settings) -> None:
    source = "a ← 3\nz ← a - 4ⅈ\nprint z², √(z), |z|, arg(z), conj(z), re(z) + im(z), 0.5ⅈ, ⅈ"
    back = python_to_pseudocode(pseudocode_to_python(source, settings))
    assert run(back, settings).output == run(source, settings).output
    assert "0.5ⅈ" in back


@pytest.mark.parametrize("number", ["approx", "auto", "exact"])
@pytest.mark.parametrize(
    "program",
    [
        "z ← 0\nfor n from 1 to 20\n  z ← z^2 + 1 + ⅈ\nend for",
        "print (1+ⅈ)^30000",
        "print 7^30000",
        "x ← 1/3\nx ← x^10000\nprint [x]",
    ],
)
def test_a_number_too_long_to_write_is_an_error_not_a_crash(program: str, number: str) -> None:
    """Whole parts double in length each time a complex number is squared, and Python refuses to
    write a whole number of more than 4,300 digits."""
    result = run(program, updated(Settings(), {"number": number}), trace=True)
    if number == "approx" and "1/3" in program:
        assert result.error is None  # a decimal, rounded to 0
    else:
        assert "too large" in (result.error or "")


@pytest.mark.parametrize(
    "program",
    [
        "for ⅈ from 1 to 3\n  print ⅈ\nend for",
        "for each ⅈ in [1, 2]\n  print ⅈ\nend for",
        "f(ⅈ) ← ⅈ + 1",
        "define f(ⅈ)\n  return ⅈ\nend define",
        "ⅈ ← 3",
        "input ⅈ",
    ],
)
def test_the_imaginary_unit_cannot_be_a_variable(program: str) -> None:
    assert "ⅈ is a constant and cannot be a variable" in (run(program).error or "")


@pytest.mark.parametrize(
    ("python", "printed"),
    [
        ("z = 3 + 4j\nw = 5 + 1j\nre = z.real\nprint(w.real)", "5"),
        ("z = 3 + 4j\nfor k in range(3):\n    im = z.imag\nprint(im)", "4"),
        ("z = 1 + 2j\nconj = z.conjugate()\nprint(conj.conjugate())", "1+2ⅈ"),
        ("from cmath import phase\nz = 1j\narg = phase(z)\nprint(phase(1))", "0"),
        ("from math import log\nln = log(1)\nprint(log(1))", "0"),
        ("z = 1 + 2j\ndef f(re):\n    return re + z.real\nprint(f(4))", "5"),
        ("z = 1 + 2j\nre = z.real\nre_ = 7\nprint(z.real + re_)", "8"),
        ("re = 3\nprint(re)", "3"),
    ],
)
def test_python_variables_do_not_hide_the_functions_translate_writes(
    python: str, printed: str
) -> None:
    result = run(python_to_pseudocode(python))
    assert result.error is None
    assert result.output[0].rstrip(".") == printed
    assert python_to_pseudocode("re = 3\nprint(re)") == "re ← 3\nprint re\n"


@pytest.mark.parametrize(
    ("program", "expected"),
    [
        ("z ← 3+4ⅈ\nre ← re(z)\nprint re", "re = z.real"),
        ("arg ← arg(1+ⅈ)\nprint arg", "arg = phase(1 + 1j)"),
        ("ln ← ln(2)\nprint ln", "ln = log(2)"),
        ("sqrt ← sqrt(4)\nprint sqrt", "sqrt_ = sqrt(4)"),
        ("x ← 1\nif x > ln(2) then\n  ln ← ln(3)\nend if", "ln = log(3)"),
    ],
)
def test_a_result_named_after_its_function_translates(program: str, expected: str) -> None:
    python = pseudocode_to_python(program)
    assert expected in python
    code = python_to_pseudocode(python)
    assert run(code).output == run(program).output


@pytest.mark.parametrize(
    "program",
    [
        "z ← 3+4ⅈ\nre ← re(z)\nprint re(z)",
        "z ← 3+4ⅈ\nfor k from 1 to 2\n  re ← re(z)\nend for",
        "define f(z)\n  return re(z)\nend define\nre ← f(3)",
    ],
)
def test_a_call_that_may_mean_the_variable_is_refused(program: str) -> None:
    """The pseudocode reads `re(z)` as a product once `re` has a value; Python would not."""
    with pytest.raises(TranslationError, match="rename the variable"):
        pseudocode_to_python(program)


def test_ascii_symbols_keep_the_imaginary_unit_apart_from_a_name() -> None:
    source = "x ← 1\nprint cos(x)+ⅈsin(x)\nprint ⅈ²+ⅈ_a+ⅈ3"
    ascii_source = convert_symbols(source, "ascii")
    assert "@i sin(x)" in ascii_source
    assert "@i²+@i _a+@i 3" in ascii_source
    first = "print cos(1)+ⅈsin(1)+ⅈ²"
    assert run(convert_symbols(first, "ascii")).output == run(first).output
    assert convert_symbols("@i²", "unicode") == "ⅈ²"
