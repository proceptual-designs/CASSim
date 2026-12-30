# Requirements traced here: FR-RUN-005, FR-PSE-004, FR-PSE-005, FR-PSE-006, FR-TRC-002, FR-SET-006
"""Pseudocode parser, interpreter and trace tables (M7b; FR-PSE-*, FR-TRC-*, FR-SET-*)."""

import random
from fractions import Fraction
from typing import Any

import pytest

from cassim.devices.pseudocode.typing_aids import convert_region, convert_symbols, convert_typing
from cassim.runtime.pseudocode import (
    PRESETS,
    RunResult,
    Settings,
    parse,
    python_to_program,
    run,
    run_python,
    trace,
)
from cassim.runtime.pseudocode.errors import PseudocodeSyntaxError
from cassim.runtime.pseudocode.interp import Interpreter
from cassim.runtime.pseudocode.lexer import SUPERSCRIPT_RUN, tokenize
from cassim.runtime.pseudocode.typing_aid import GREEK_LOWER, GREEK_UPPER, LATEX_WORDS

_TO_SUPERSCRIPT = {plain: sup for sup, plain in SUPERSCRIPT_RUN.items()}


def sup(plain: str) -> str:
    """`x+1` written in superscripts (built from the lexer's table, not typed look-alikes)."""
    return "".join(_TO_SUPERSCRIPT[ch] for ch in plain)


BISECTION = """\
define bisection(f(x), x, a, b, t)
  c ← (a+b)/2
  if f(a)×f(b) > 0 then
    print "Require f(a) and f(b) to have different signs"
  else
    while (b-a)/2 > t do
      if f(a)×f(c) < 0 then
        b ← c
      else
        a ← c
      end if
      c ← (a+b)/2
    end while
    print c
  end if
end

bisection(x^4+x-2, x, -2, -1, 0.2)
"""


def out(source: str, **settings: Any) -> list[str]:
    result = run(source, Settings(**settings), [])
    assert result.halt == "finished", result.error
    return result.output


def failure(source: str, **settings: Any) -> RunResult:
    result = run(source, Settings(**settings), [])
    assert result.halt != "finished"
    return result


# ------------------------------------------------------------------------------------- lexing


def test_scientific_notation_uses_capital_e_only() -> None:
    """Dialect section 3: lowercase `e` is never an exponent marker, so 2e3 is 2 × e3."""
    kinds = [(t.kind, t.text) for t in tokenize("1E-3 2e3")][:-2]
    assert kinds == [("NUMBER", "1E-3"), ("NUMBER", "2"), ("NAME", "e3")]


def test_superscripts_and_minus_spellings() -> None:
    assert out("print 2³ + 10⁻¹", number="auto") == ["81/10"]
    assert out("print 5 − 2 – 1") == ["2"]


def test_constant_aliases_are_single_tokens_and_keep_source_columns() -> None:
    """FR-SYN-011: explicit @ macros use the canonical constant spelling."""
    tokens = tokenize("x ← 2@pi + @e")
    assert [
        (token.text, token.raw, token.col, token.end)
        for token in tokens
        if token.raw.startswith("@")
    ] == [
        ("π", "@pi", 5, 8),
        ("ⅇ", "@e", 11, 13),
    ]


@pytest.mark.parametrize("source", ["@Euler", "@piValue", "@e3"])
def test_constant_aliases_need_complete_token_boundaries(source: str) -> None:
    result = failure(f"print {source}")
    assert result.halt == "error"
    assert "unexpected character '@'" in (result.error or "")


def test_constant_aliases_are_not_reinterpreted_in_text_or_comments() -> None:
    assert out('print "@e @pi"\n// @e @pi\n# @e @pi') == ["@e @pi"]


@pytest.mark.parametrize(
    ("previous", "current", "expected"),
    [
        ("x <", "x <-", "x ←"),
        ("x <", "x <=", "x ≤"),
        ("x >", "x >=", "x ≥"),
        ("x !", "x !=", "x ≠"),
        ("print @", "print @e", "print ⅇ"),
        ("print @p", "print @pi", "print π"),
        ("print 2@", "print 2@i", "print 2ⅈ"),
        ("print @e", "print @e ", "print @e "),
    ],
)
def test_typing_aid_converts_single_keystrokes(previous: str, current: str, expected: str) -> None:
    assert convert_typing(previous, current) == expected


@pytest.mark.parametrize(
    ("previous", "current", "expected"),
    [
        ("x ", "x <-", "x ←"),
        ("x", "x <-", "x ←"),
        ("print ", "print @pi", "print π"),
        ("if a b", "if a <= b", "if a ≤ b"),
        ('print "', 'print "<-', 'print "<-'),
    ],
)
def test_typing_aid_converts_keystrokes_that_arrive_together(
    previous: str, current: str, expected: str
) -> None:
    """FR-SYN-013: on a busy machine several keys reach Python as one change; a short burst is
    converted as if typed one key at a time (a longer insertion is a paste, left alone)."""
    assert convert_typing(previous, current) == expected


@pytest.mark.parametrize(
    ("previous", "current"),
    [
        ('print "<', 'print "<-'),
        ("// x <", "// x <-"),
        ("name @e", "name @e3"),
        ("x <- 1", "x <- 1\nx <- 2"),
    ],
)
def test_typing_aid_leaves_text_comments_names_and_paste_alone(previous: str, current: str) -> None:
    assert convert_typing(previous, current) == current


def test_symbol_style_conversion_preserves_strings_comments_and_plain_names() -> None:
    source = 'x ← @pi × 2 // π\nprint "ⅇ ←"\npi ← 3'
    assert convert_symbols(source, "ascii") == ('x <- @pi * 2 // π\nprint "ⅇ ←"\npi <- 3')
    assert convert_symbols('x <- @e <= @pi\nprint "@e"', "unicode") == ('x ← ⅇ ≤ π\nprint "@e"')


@pytest.mark.parametrize("spelling", ["@e", "ⅇ"])
def test_explicit_euler_constant_cannot_be_shadowed(spelling: str) -> None:
    assert out(f"e ← 5\nprint {spelling}", euler_e=False) == ["2.71828"]


@pytest.mark.parametrize("spelling", ["@pi", "π"])
def test_explicit_pi_constant_cannot_be_shadowed(spelling: str) -> None:
    assert out(f"pi ← 5\nprint {spelling}") == ["3.14159"]


# ------------------------------------------------------------------------------------ parsing


@pytest.mark.parametrize(
    "source",
    [
        "x ← 5\nprint x",
        "x <- 5\nprint x",
        "x := 5\nprint x",
        "x = 5\nprint x",
        "X ← 5\nPRINT X",
        "x ← 5\nOutput(x)",
    ],
)
def test_assignment_and_print_spellings(source: str) -> None:
    """FR-PSE-003: tolerant input."""
    assert out(source) == ["5"]


def test_equals_assignment_warns() -> None:
    program = parse("x = 5")
    assert [w.message for w in program.warnings] == ["'=' used to assign; treated as '←'"]


def test_print_items_without_commas_warn_once() -> None:
    program = parse('print "a" 1 "b"')
    assert len(program.warnings) == 1  # one note per line, not per juxtaposition
    assert out('x ← 3\nprint "x is" x "and" x+1') == ["x is 3 and 4"]


def test_missing_end_if_is_a_warning_closed_by_dedent() -> None:
    """Dialect section 5.3 (VCAA 2023 sample MCQ 6 has no EndIf)."""
    source = "n ← 1\nIf n > 0 Then\n  print 1\nprint 2\n"
    program = parse(source)
    assert [w.message for w in program.warnings] == ["missing 'end if' for the if on line 2"]
    assert out(source) == ["1", "2"]


def test_flat_indentation_does_not_close_blocks() -> None:
    """Indentation is advisory: end keywords decide when the body is not indented."""
    assert out("for i from 1 to 2\nprint i\nend for\nprint 9") == ["1", "2", "9"]


@pytest.mark.parametrize(
    ("source", "fragment"),
    [
        ("end if", "closes nothing"),
        ("while 1 < 2\nprint 1", "missing 'end while'"),
        ("repeat\nprint 1", "no 'until'"),
        ("print (1", "expected"),
        ('print "abc', "unterminated"),
    ],
)
def test_syntax_errors_name_the_problem(source: str, fragment: str) -> None:
    with pytest.raises(PseudocodeSyntaxError, match=fragment):
        parse(source)


def test_syntax_error_in_run_is_a_result_with_a_line() -> None:
    result = run("x ← 1\nend if")
    assert (result.halt, result.error_line) == ("error", 2)


def test_closers_for_all_loop_spellings() -> None:
    source = (
        "for i from 1 to 2 do\nprint i\nnext i\nwhile false\nendwhile\nrepeat 2 times\nendrepeat"
    )
    assert out(source) == ["1", "2"]


def test_only_parens_group_and_brackets_make_lists() -> None:
    assert out("print (1+2)*3") == ["9"]
    assert out("a ← [1, 2, 3]\nprint a") == ["[1, 2, 3]"]
    assert out("a ← [7]\nprint a, len(a)") == ["[7] 1"]
    assert out("a ← []\nprint len(a)") == ["0"]
    assert failure("print [1+2]*3").halt == "error"  # a list, not a grouping


def test_one_line_if() -> None:
    assert out("x ← 2\nif x > 1 then print 7\nprint 8") == ["7", "8"]


# ------------------------------------------------------------------------- numbers and settings


def test_integer_division_by_mode() -> None:
    """Dialect section 8: Approx gives reals, Auto and Exact keep rationals."""
    assert out("print 1/3", number="approx", display=6) == ["0.333333"]
    assert out("print 1/3", number="auto") == ["1/3"]
    assert out("print 4/2", number="auto") == ["2"]
    assert out("print 0.5 × 3/4", number="auto") == ["0.375"]
    assert out("print 0.5 × 3/4", number="exact") == ["3/8"]


def test_whole_reals_keep_a_point() -> None:
    assert out("print 5.0\nprint 5", display=6) == ["5.", "5"]
    assert out("print 4/2", number="approx") == ["2."]


def test_display_precision() -> None:
    assert out("print 22000/7", display=6) == ["3142.86"]
    assert out("print 0.1+0.2", display=6) == ["0.3"]
    assert out("print 0.1+0.2", display="full") == ["0.30000000000000004"]


def test_sqrt_of_a_perfect_square_is_exact() -> None:
    assert out("print sqrt(4)\nprint sqrt(1/4)", number="auto") == ["2", "1/2"]


def test_power_rules() -> None:
    assert out("print 2^10") == ["1024"]
    assert out("print 2^-1", number="approx") == ["0.5"]
    assert out("print 2^-1", number="auto") == ["1/2"]
    assert "not a real number" in (failure("print (-8)^(1/3)", number="auto").error or "")


def test_real_domain_rejects_roots_of_negatives() -> None:
    assert "negative" in (failure("print sqrt(-4)").error or "")
    assert out("print sqrt(-4)", complex_domain=True) == ["2ⅈ"]


def test_angle_mode() -> None:
    assert out("print sin(30)", angle="degree", display=6) == ["0.5"]
    assert out("print asin(0.5)", angle="degree", display=6) == ["30."]


def test_mod_div_floor_semantics() -> None:
    assert out("print -7 div 2\nprint -7 mod 3\nprint 7 % 3") == ["-4", "2", "1"]


def test_round_is_half_up() -> None:
    assert out("print round(2.5)\nprint round(-2.5)\nprint round(1.25, 1)") == ["3", "-3", "1.3"]


def test_chained_comparison_and_logic() -> None:
    assert out("x ← 0.5\nprint -1 < x < 1\nprint 1 < x < 2\nprint not (x > 1) and true") == [
        "TRUE",
        "FALSE",
        "TRUE",
    ]


def test_strings() -> None:
    assert out('s ← "ab" + "cd"\nprint s, len(s)\nprint s = "abcd"') == ["abcd 4", "TRUE"]


def test_implicit_multiplication_and_split_names() -> None:
    source = "a ← 2\nb ← 3\nprint 2a + 3b\nprint ab\nprint a(b+1)\nprint ab²"
    for preset in ("vcaa", "author"):
        result = run(source, Settings(), [], syntax=PRESETS[preset])
        assert result.output == ["13", "6", "8", "18"]
    # The default and strict presets do not split a name: `ab` must be written a*b.
    result = run(source, Settings(), [], syntax=PRESETS["default"])
    assert result.output == ["13"]
    assert "did you mean a*b?" in (result.error or "")
    strict = run("a ← 2\nb ← 3\nprint ab", Settings(), [], syntax=PRESETS["strict"])
    assert "did you mean a*b?" in (strict.error or "")


def test_euler_toggle() -> None:
    """FR-SET-008: `e` is Euler's number by default; the toggle can turn it off."""
    assert out("print 2e^0") == ["2."]
    assert out("e ← 5\nprint e") == ["5"]
    assert "e is not defined" in (failure("print 2e^1", euler_e=False).error or "")


# ------------------------------------------------------------------------------- functions


def test_expression_form_and_function_form_agree() -> None:
    """FR-PSE-002: both ways of passing a function."""
    expression = "define twice(f(x), x, v)\n  return f(f(v))\nend\nprint twice(x^2, x, 3)"
    first_class = (
        "define g(x)\n  return x^2\nend\n"
        "define twice(f, v)\n  return f(f(v))\nend\nprint twice(g, 3)"
    )
    assert out(expression) == out(first_class) == ["81"]


def test_variable_mismatch_names_both() -> None:
    result = failure("define h(f(x), x)\n  return f(1)\nend\nprint h(t^2, x)")
    assert result.error == "the expression for f uses t but its variable is x"
    assert result.error_line == 4


def test_assignment_inside_function_is_local_and_globals_are_readable() -> None:
    source = "x ← 10\ndefine f()\n  y ← x + 1\n  x ← 99\n  return y\nend\nprint f(), x"
    assert out(source) == ["11 10"]


def test_default_parameters_and_recursion() -> None:
    source = (
        "define fact(n, k = 1)\n  if n <= 1 then\n    return k\n  end if\n"
        "  return fact(n-1, k*n)\nend\nprint fact(5)"
    )
    assert out(source) == ["120"]


def test_function_by_assignment() -> None:
    assert out("P(x) ← x² + 1\nprint P(3)") == ["10"]


def test_function_without_return_has_no_value() -> None:
    result = failure("define f()\n  x ← 1\nend\ny ← f()")
    assert "no value" in (result.error or "")


def test_undefined_variable_suggests_a_close_name() -> None:
    result = failure("R ← 3\nprint r + right")
    assert result.error == "r is not defined, did you mean R?"
    assert result.error_line == 2


def test_division_by_zero_keeps_the_trace() -> None:
    result = failure("x ← 1\ny ← 5/(x-1)\nprint y")
    assert (result.error, result.error_line) == ("division by zero", 2)
    assert [s.kind for s in result.steps] == ["assign", "halt"]


# ------------------------------------------------------------------------------ run limits


def test_loop_limit_stops_with_a_steppable_trace() -> None:
    """FR-SET-009, FR-TRC-005."""
    result = failure("x ← 0\nwhile true\n  x ← x + 1\nend while", max_iterations=50)
    assert result.halt == "step_limit"
    assert "50 loop passes" in (result.error or "")
    assert result.steps[-1].kind == "halt"
    assert result.variables["x"] == 50


def test_default_run_limits() -> None:
    """FR-SET-009: 100,000 passes per loop, 20,000 recorded steps, recursion depth 100."""
    s = Settings()
    assert (s.max_iterations, s.max_events, s.max_depth) == (100_000, 20_000, 100)
    assert failure("x ← 0\nwhile true\n  x ← x + 1\nend while").variables["x"] == 100_000


def test_loop_limit_is_per_loop_not_across_loops() -> None:
    two = "for i from 1 to 600\n  x ← i\nend for\nfor j from 1 to 600\n  y ← j\nend for\nprint x, y"
    assert out(two, max_events=100_000) == ["600 600"]


def test_recursion_limit() -> None:
    result = failure("define f(n)\n  return f(n+1)\nend\nprint f(0)", max_depth=20)
    assert result.halt == "step_limit"
    assert "20 deep" in (result.error or "")


def test_a_long_run_goes_on_without_its_trace_and_says_so() -> None:
    """FR-SET-009: the trace has the first steps only, and the answer is still right."""
    result = run("for i from 1 to 100\n  x ← i\nend for\nprint x", Settings(max_events=10))
    assert (result.halt, result.error, result.output) == ("finished", None, ["100"])
    assert not result.traced_all
    assert len(result.steps) == 11  # and where it ended
    assert run("print 1").traced_all


def test_cancelled_run_keeps_a_steppable_trace() -> None:
    """FR-RUN-012: Stop cancels the interpreter and retains the trace recorded so far."""
    result = run(
        "x ← 0\nwhile true\n  x ← x + 1\nend while",
        Settings(),
        cancelled=lambda: True,
    )
    assert result.halt == "cancelled"
    assert result.error == "stopped"
    assert result.steps[-1].kind == "halt"


# ---------------------------------------------------------------------- lists, random, input


def test_lists_are_one_based_by_default() -> None:
    source = "a ← [10, 20, 30]\nappend 40 to a\na[1] ← 11\nprint a[1], a[4], len(a), sum(a)"
    assert out(source) == ["11 40 4 101"]
    assert out("a ← [10, 20]\nprint a[0]", index_base=0) == ["10"]
    assert "outside the list" in (failure("a ← [1, 2]\nprint a[3]").error or "")


def test_for_each() -> None:
    assert out("t ← 0\nfor each v in [1, 2, 3]\n  t ← t + v\nend for\nprint t") == ["6"]


def test_seeded_random_matches_cpython() -> None:
    """FR-PSE-007: the runtime reproduces CPython's seeded sequence."""
    rng = random.Random(42)
    want = [str(rng.randint(1, 6)) for _ in range(5)]
    source = "for i from 1 to 5\n  print randint(1, 6)\nend for"
    assert out(source, seed=42) == want
    assert out(source, seed=42) == out(source, seed=42)


def test_input_infers_numbers_and_text() -> None:
    result = run(
        "input a\ninput b\ninput c\nprint a + 1, b, c", Settings(number="auto"), ["2", "3/4", "hi"]
    )
    assert result.output == ["3 3/4 hi"]
    assert result.variables["b"] == Fraction(3, 4)
    assert run("input a", inputs=[]).error == "waiting for a value for a"


# ---------------------------------------------------------------------------------- the trace


def test_trace_step_back_is_a_cursor_not_a_rerun() -> None:
    """FR-TRC-001: the table at any cursor is a prefix of the full table."""
    settings = Settings(number="auto")
    result = Interpreter(parse(BISECTION), settings).run()
    full = trace.vertical(result, settings, max_depth=1)
    for cursor in (1, 4, 9):
        part = trace.vertical(result, settings, cursor=cursor, max_depth=1)
        assert part.rows == full.rows[:cursor]


def test_vertical_table_matches_the_authors_bisection_example() -> None:
    """trace-tables.md section 2: line order and the values that change."""
    settings = Settings(number="auto")
    result = Interpreter(parse(BISECTION), settings).run()
    table = trace.vertical(result, settings, max_depth=1)
    assert [row.line for row in table.rows] == [1, 18, 2, 3, 6, 7, 10, 12, 6, 7, 8, 12, 6, 14]
    changes = [(row.line, row.cells) for row in table.rows if row.cells]
    assert changes == [
        (18, {"a": "−2", "b": "−1", "t": "0.2"}),
        (2, {"c": "−3/2"}),
        (10, {"a": "−3/2"}),
        (12, {"c": "−5/4"}),
        (8, {"b": "−5/4"}),
        (12, {"c": "−11/8"}),
    ]
    assert table.rows[4].calc == "(−1 − −2)/2 > 0.2 is true"
    assert table.rows[-1].calc == "-11/8"


def test_horizontal_table_matches_the_authors_desk_check() -> None:
    """trace-tables.md section 3: Init plus one column per pass, ticks, crosses and (skip)."""
    settings = Settings(number="auto")
    program = parse(BISECTION)
    result = Interpreter(program, settings).run()
    table = trace.horizontal(result, program, settings)
    assert table is not None
    assert table.columns == ["Init", "Loop 1", "Loop 2", "Loop 3"]
    by_code = {row.code: row.cells for row in table.rows}
    assert by_code["if f(a)×f(b) > 0 then"][0] == "12×−2 > 0 ✘"
    assert by_code["while (b-a)/2 > t do"][1:] == [
        "(−1 − −2)/2 > 0.2 ✔",
        "(−1 − −3/2)/2 > 0.2 ✔",
        "(−5/4 − −3/2)/2 > 0.2 ✘",
    ]
    assert by_code["b ← c"] == ["", "(skip)", "b ← −5/4", "(skip)"]
    assert by_code["a ← c"] == ["", "a ← −3/2", "(skip)", "(skip)"]
    assert by_code["print c"][3] == "-11/8"


def test_horizontal_table_does_not_skip_passes_that_have_not_happened() -> None:
    """FR-TRC-003: part way through, only finished passes show (skip); later ones are blank."""
    settings = Settings(number="auto")
    program = parse(BISECTION)
    result = Interpreter(program, settings).run()
    full = trace.horizontal(result, program, settings)
    assert full is not None
    # the first step that fills Loop 2
    cursor = next(n for n, s in enumerate(result.steps) if s.loop and s.loop[1] == 2) + 1

    table = trace.horizontal(result, program, settings, cursor=cursor)

    assert table is not None
    by_code = {row.code: row.cells for row in table.rows}
    assert by_code["b ← c"] == ["", "(skip)", "", ""]
    assert by_code["a ← c"] == ["", "a ← −3/2", "", ""]


SUM_TO = """\
define sum_to(n)
  total ← 0
  for k from 1 to n
    total ← total + k
  end for
  return total
end
print sum_to(2)
print sum_to(3)
"""


def test_a_call_has_its_own_horizontal_table() -> None:
    """FR-TRC-013 (Simon, 2026-12-21): two calls make the run two loops, so the whole run has
    no horizontal layout, but each call's window has one for the loop it runs."""
    settings = Settings()
    program = parse(SUM_TO)
    result = Interpreter(program, settings).run()
    assert trace.horizontal(result, program, settings) is None
    calls = [s.index for s in result.steps if s.kind == "call" and s.depth == 0]
    assert len(calls) == 2

    table = trace.call_horizontal(result, program, settings, calls[1])

    assert table is not None
    assert table.columns == ["Init", "Loop 1", "Loop 2", "Loop 3"]
    by_code = {row.code: row.cells for row in table.rows}
    assert by_code["define sum_to(n)"][0] == "sum_to(3) → 6; n ← 3"  # the call starts it
    assert by_code["total ← 0"][0] == "total ← 0"
    assert by_code["total ← total + k"][1:] == ["total ← 1", "total ← 3", "total ← 6"]
    assert by_code["return total"][3]  # after the loop: its last column
    part = trace.call_horizontal(result, program, settings, calls[1], cursor=calls[1] + 4)
    assert part is not None
    assert {row.code: row.cells for row in part.rows}["total ← total + k"] == [
        "", "total ← 1", "", ""
    ]  # fmt: skip


def call_cells(source: str, number: int) -> tuple[list[str], dict[str, list[str]]]:
    """The horizontal table of the `number`th call in the run: its columns, and each row's cells."""
    settings = Settings()
    program = parse(source)
    result = Interpreter(program, settings).run()
    calls = [s.index for s in result.steps if s.kind == "call"]
    table = trace.call_horizontal(result, program, settings, calls[number])
    assert table is not None
    return table.columns, {row.code: row.cells for row in table.rows}


SUM_FUNCTION = SUM_TO.partition("print")[0]


def test_a_call_made_in_a_loop_has_only_its_own_passes() -> None:
    """The caller's loop and pass number are not the function's."""
    columns, rows = call_cells(SUM_FUNCTION + "for i from 1 to 5\n  print sum_to(2)\nend for\n", 4)
    assert columns == ["Init", "Loop 1", "Loop 2"]
    assert rows["define sum_to(n)"] == ["sum_to(2) → 3; n ← 2", "", ""]
    assert rows["total ← 0"] == ["total ← 0", "", ""]


@pytest.mark.parametrize(
    ("loop", "end", "passes"),
    [("while n > 1", "end while", 3), ("repeat", "until n ≤ 1", 2)],
)
def test_a_call_with_a_condition_loop_has_a_horizontal_table(
    loop: str, end: str, passes: int
) -> None:
    source = f"define f(n)\n  {loop}\n    n ← n - 1\n  {end}\n  return n\nend\nprint f(3)\n"
    columns, rows = call_cells(source, 0)
    assert columns == ["Init", *(f"Loop {n}" for n in range(1, passes + 1))]
    assert rows["n ← n - 1"][1:3] == ["n ← 2", "n ← 1"]


def test_a_call_that_starts_with_another_call_shows_its_own_lines() -> None:
    source = (
        "define h(x)\n  return x + 1\nend\n"
        "define g(n)\n  t ← h(n)\n  for k from 1 to 2\n    t ← t + k\n  end for\n  return t\nend\n"
        "print g(3)\n"
    )
    _, rows = call_cells(source, 0)
    assert rows["define g(n)"][0] == "g(3) → 7; n ← 3"
    assert rows["t ← h(n)"][0] == "t ← 4"
    assert rows["t ← t + k"][1:] == ["t ← 5", "t ← 7"]


def test_a_recursive_calls_inner_calls_are_not_in_its_define_row() -> None:
    source = (
        "define f(n)\n  total ← 1\n  if n > 0 then\n    for k from 1 to 2\n"
        "      total ← total + f(n - 1)\n    end for\n  end if\n  return total\nend\nprint f(2)\n"
    )
    _, rows = call_cells(source, 0)
    assert rows["define f(n)"][1:] == ["", ""]
    assert rows["define f(n)"][0].endswith("n ← 2")


def test_a_call_without_exactly_one_loop_has_no_horizontal_table() -> None:
    settings = Settings()
    program = parse("define sq(x)\n  return x × x\nend\nprint sq(3)\n")
    result = Interpreter(program, settings).run()
    call = next(s.index for s in result.steps if s.kind == "call")
    assert trace.call_horizontal(result, program, settings, call) is None
    assert trace.call_horizontal(result, program, settings, 10_000) is None  # not a call


def test_horizontal_layout_needs_exactly_one_unnested_loop() -> None:
    nested = "for i from 1 to 2\n  for j from 1 to 2\n    print i\n  end for\nend for"
    program = parse(nested)
    result = Interpreter(program, Settings()).run()
    assert not result.horizontal_eligible
    assert trace.horizontal(result, program, Settings()) is None


def test_horizontal_layout_is_available_before_step_cursor_moves() -> None:
    """FR-TRC-004: layout eligibility comes from the completed recording, not the cursor."""
    program = parse(BISECTION)
    result = Interpreter(program, Settings(number="auto")).run()

    table = trace.horizontal(result, program, Settings(number="auto"), cursor=0)

    assert table is not None
    assert table.columns == ["Init", "Loop 1", "Loop 2", "Loop 3"]
    assert all(cell == "" for row in table.rows for cell in row.cells)


def test_trace_off_records_nothing_but_runs() -> None:
    result = run(BISECTION, Settings(number="auto"), trace=False)
    assert result.output == ["-11/8"]
    assert [s.kind for s in result.steps] == ["halt"]


def test_trace_cells_follow_the_settings() -> None:
    """FR-TRC-008: the same run shows fractions or decimals according to the number mode."""
    approx = Settings(number="approx", display=6)
    result = Interpreter(parse(BISECTION), approx).run()
    cells = [row.cells for row in trace.vertical(result, approx, max_depth=1).rows if row.cells]
    assert cells[1] == {"c": "−1.5"}


def test_vertical_trace_column_selection() -> None:
    """FR-TRC-002: variable and condition columns are selectable presentation data."""
    settings = Settings(number="auto")
    result = Interpreter(parse(BISECTION), settings).run()
    choices = trace.vertical_choices(result, settings, max_depth=1)
    assert "a" in choices.variables
    assert "b" in choices.variables
    assert "c" in choices.variables
    assert choices.conditions

    selected = trace.VerticalSelection(("a", "c"), choices.conditions[:1])
    table = trace.selected_vertical(
        result,
        settings,
        selected,
        cursor=4,
        max_depth=1,
    )
    assert table.variables == ["a", "c"]
    assert table.conditions == list(choices.conditions[:1])
    assert all(set(row.cells) <= {"a", "c"} for row in table.rows)
    assert all(set(row.conditions) <= set(choices.conditions[:1]) for row in table.rows)


DOUBLING = """\
define f(n)
  m ← n*2
  if m > 4 then
    return m
  end if
  return f(m)
end
y ← f(1)
print y"""


def test_a_call_row_expands_to_its_own_lines() -> None:
    """FR-TRC-013: a call to a function defined in the code is one top-level row; expanding it
    shows only that call's lines, and a call inside it expands the same way."""
    result = run(DOUBLING, Settings())
    top = trace.vertical(result, Settings())
    assert [(row.step, row.calc) for row in top.rows][:2] == [(0, "define f(n)"), (1, "f(1) → 8")]
    assert result.steps[1].kind == "call"

    first = trace.call_table(result, Settings(), 1)
    assert [row.line for row in first.rows] == [2, 3, 6, 6]
    assert first.variables == ["m"]
    assert first.rows[0].cells == {"m": "2"}
    nested = first.rows[2]
    assert (nested.calc, result.steps[nested.step].kind) == ("f(2) → 8", "call")

    second = trace.call_table(result, Settings(), nested.step)
    assert [row.line for row in second.rows] == [2, 3, 6, 6]
    assert second.rows[0].cells == {"m": "4"}


def test_a_call_row_shows_only_the_lines_reached_by_the_cursor() -> None:
    result = run(DOUBLING, Settings())

    assert [row.line for row in trace.call_table(result, Settings(), 1, cursor=4).rows] == [2, 3]
    assert trace.call_table(result, Settings(), 13).rows == []  # not a call row


def test_a_call_dialog_names_its_starting_values() -> None:
    result = run(DOUBLING, Settings())

    assert trace.call_parameters(result, 1, Settings()) == "n = 1"
    assert trace.call_parameters(result, 4, Settings()) == "n = 2"
    assert trace.call_parameters(result, 13, Settings()) == ""


def test_every_typing_aid_latex_word_converts_to_a_symbol_the_language_accepts() -> None:
    """FR-SYN-013: Greek letters (names) and the operator symbols the lexer reads; a word
    converts once a space follows it, and never into a character the lexer would reject."""
    for word, symbol in LATEX_WORDS.items():
        assert convert_typing(f"x {word}", f"x {word} ") == f"x {symbol} ", word
        tokenize(f"a {symbol} b")  # raises PseudocodeSyntaxError for an unknown character
    for symbol in [*GREEK_LOWER.values(), *GREEK_UPPER.values()]:
        if symbol == "π":  # the constant, not a name: it cannot be assigned
            assert run(f"print {symbol} > 3", Settings()).output == ["TRUE"]
            continue
        assert run(f"{symbol} ← 2\nprint {symbol}", Settings()).output == ["2"], symbol


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        (r"\leq ", "≤ "),  # not \le followed by q
        (r"\le ", "≤ "),
        (r"\theta ", "θ "),  # not \eta inside it
        (r"\eta ", "η "),
        (r"\varphi ", "φ "),
        (r"\ne ", "≠ "),
        (r"\nu ", "\u03bd "),  # Greek nu
        (r"\neg ", "¬ "),
        (r"\Sigma ", "Σ "),
        (r"\sigma ", "σ "),
        (r"\alphabet ", r"\alphabet "),  # not a word in the table
        (r'print "\alpha ', r'print "\alpha '),  # inside a string
    ],
)
def test_typing_aid_latex_words_do_not_capture_each_other(typed: str, expected: str) -> None:
    assert convert_typing(typed[:-1], typed) == expected


def test_typing_aid_latex_words_wait_for_a_space() -> None:
    assert convert_typing(r"\alph", r"\alpha") == r"\alpha"
    assert convert_typing(r"\alpha", "\\alpha\n") == "α\n"


@pytest.mark.parametrize(
    ("previous", "current", "expected"),
    [
        ("x^2", "x^2 ", "x² "),  # finished by a space
        ("y ← x^2", "y ← x^2\n", "y ← x²\n"),  # or a line break
        ("(x+1)^2", "(x+1)^2)", "(x+1)²)"),  # or a bracket
        ("x^10", "x^10+", "x¹⁰+"),
        ("x^-1", "x^-1 ", "x⁻¹ "),
        ("x^1", "x^10", "x^10"),  # the number may go on
        ("x^2", "x^2.", "x^2."),  # x^2.5
        ("x^2", "x^2e", "x^2e"),  # x^2e3
        ("x^", "x^n", "x^n"),  # only digits have superscripts here
        ("x^", "x^(", "x^("),
        ('print "x^2', 'print "x^2 ', 'print "x^2 '),  # inside a string
    ],
)
def test_typing_aid_writes_finished_powers_as_superscripts(
    previous: str, current: str, expected: str
) -> None:
    """FR-SYN-013: `^` and digits (and `^-` and digits) become superscripts once a character
    that cannot continue the number is typed; the language reads them as powers."""
    assert convert_typing(previous, current) == expected


def test_superscripts_leave_the_next_character_for_its_own_conversion() -> None:
    assert convert_region("x^2<=4", 0, 6) == "x²≤4"


def test_superscripts_from_the_typing_aid_run_as_powers() -> None:
    typed = "x ← 3\nprint x^2 + x^-1 - (x+1)^2\n"
    source = convert_region(typed, 0, len(typed))
    assert source == "x ← 3\nprint x² + x⁻¹ - (x+1)²\n"
    assert run(source, Settings()).output == ["-6.66667"]  # 9 + 1/3 - 16, in Approx mode


@pytest.mark.parametrize(
    ("exponent", "value"),
    [
        ("x+1", "16"),  # 2^(x+1) with x = 3
        ("(x+1)", "16"),  # superscript brackets too
        ("n", "4"),
        ("-x", "0.125"),
        ("2x", "64"),  # a product, as in 2^(2x)
        ("x-n", "2"),
    ],
)
def test_a_superscript_run_is_the_exponent(exponent: str, value: str) -> None:
    """FR-PSE-*: superscript letters, signs and brackets: `2ˣ⁺¹` reads as `2^(x+1)`."""
    assert run(f"x ← 3\nn ← 2\nprint 2{sup(exponent)}", Settings()).output == [value]
    assert run(f"x ← 3\nn ← 2\nprint 2^({exponent})", Settings()).output == [value]


def test_superscript_digits_still_bind_to_what_comes_before() -> None:
    assert run("x ← 3\nprint 2x²", Settings()).output == ["18"]
    assert run("print 2⁻¹ + 10³", Settings()).output == ["1000.5"]


def test_superscript_letters_are_not_part_of_a_name() -> None:
    kinds = [(t.kind, t.text) for t in tokenize(f"ab{sup('n')}")][:-2]
    assert kinds == [("NAME", "ab"), ("OP", "^"), ("OP", "("), ("NAME", "n"), ("OP", ")")]


@pytest.mark.parametrize(
    ("previous", "current", "expected"),
    [
        ("2^(x+1", "2^(x+1)", "2" + sup("x+1")),  # finished by its )
        ("2^(x + 1", "2^(x + 1)", "2" + sup("x+1")),  # spaces beside signs dropped
        ("2^((x+1)", "2^((x+1))", "2" + sup("(x+1)")),  # inner brackets kept
        ("2^(-n", "2^(-n)", "2" + sup("-n")),
        ("x^n", "x^n ", "x" + sup("n") + " "),  # a name, finished by a space
        ("x^-n", "x^-n)", "x" + sup("-n") + ")"),
        ("x^ab", "x^ab+", "x" + sup("ab") + "+"),
        ("2^(x+1", "2^(x+1", "2^(x+1"),  # not finished
        ("2^(2*x", "2^(2*x)", "2^(2*x)"),  # no superscript *
        ("2^(x/2", "2^(x/2)", "2^(x/2)"),
        ("2^(a b", "2^(a b)", "2^(a b)"),  # a space between names would join them
        ("x^q", "x^q ", "x^q "),  # Unicode has no superscript q
        ("x^N", "x^N ", "x^N "),  # nor a full set of capitals
        ("x^f", "x^f(", "x^f("),  # a function call
        ('print "2^(x+1', 'print "2^(x+1)', 'print "2^(x+1)'),  # inside a string
    ],
)
def test_typing_aid_writes_letters_signs_and_brackets_as_superscripts(
    previous: str, current: str, expected: str
) -> None:
    """FR-SYN-013: `2^(x+1)` becomes `2ˣ⁺¹`, which the language reads back as `2^(x+1)`."""
    assert convert_typing(previous, current) == expected


def test_a_superscripted_power_from_the_typing_aid_has_the_same_value() -> None:
    typed = "x ← 3\nn ← 2\nprint 2^(x+1) + x^n + 2^(x - n)\n"
    source = convert_region(typed, 0, len(typed))
    assert source == f"x ← 3\nn ← 2\nprint 2{sup('x+1')} + x{sup('n')} + 2{sup('x-n')}\n"
    assert run(source, Settings()).output == run(typed, Settings()).output == ["27"]


def test_a_call_window_shows_the_function_as_written() -> None:
    """FR-TRC-013: the function's own lines, from `define` to its `end`."""
    lines = trace.function_source(parse(DOUBLING), "f")
    assert [number for number, _ in lines] == [1, 2, 3, 4, 5, 6, 7]
    assert lines[0][1] == "define f(n)"
    assert lines[-1][1] == "end"
    assert trace.function_source(parse(DOUBLING), "g") == []


def test_a_list_row_shows_the_list_as_it_was_then() -> None:
    """FR-TRC-002: `d ← []` shows [] even though later appends change the list, and each
    append to a named list shows its new value (it was a reference, so the first row showed
    the final list)."""
    result = run("d ← []\nfor i from 1 to 3\n  append i*i to d\nend for\nprint d", Settings())
    table = trace.vertical(result, Settings())
    shown = [row.cells["d"] for row in table.rows if "d" in row.cells]
    assert shown == ["[]", "[1]", "[1, 4]", "[1, 4, 9]"]
    assert result.output == ["[1, 4, 9]"]


def test_a_call_row_keeps_its_parameters_out_of_the_program_columns() -> None:
    """FR-TRC-013: `f(1)` binds its own `n`; that belongs to the call (its window), so the
    program's table has no `n` column (and a parameter named like a program variable does not
    look like a change to it)."""
    result = run(DOUBLING, Settings())
    table = trace.vertical(result, Settings())
    assert table.variables == ["y"]
    assert table.rows[1].cells == {}
    assert trace.call_parameters(result, 1, Settings()) == "n = 1"  # still in the title


def test_a_define_line_is_a_row_of_the_trace() -> None:
    """A function definition is recorded where it is run, once, with its header."""
    result = run(
        "define g(f(x), x, h=10^-6)\n  return f(x + h)\nend\nprint g(x^2, x)\nf(t) ← t + 1",
        Settings(),
    )
    rows = trace.vertical(result, Settings()).rows
    assert [(row.line, row.calc) for row in rows][:1] == [(1, "define g(f(x), x, h = 10^−6)")]
    assert [s.kind for s in result.steps].count("define") == 1


def test_step_over_stops_after_each_top_level_line_with_its_calls_run() -> None:
    """Step in the main table runs a call's lines as one step (they show in its window)."""
    result = run(DOUBLING, Settings())
    stops = trace.step_over_stops(result)
    top = [s.index for s in result.steps if s.depth == 0 and s.kind != "halt"]
    assert len(stops) == len(top)
    assert stops[0] == 1  # the define row
    assert stops[1] == top[2]  # f(1) and everything inside it
    assert stops[-1] == len([s for s in result.steps if s.kind != "halt"])
    assert [row.line for row in trace.vertical(result, Settings(), cursor=stops[1]).rows] == [1, 8]
    assert [r.line for r in trace.call_table(result, Settings(), 1, cursor=stops[1]).rows] == [
        2,
        3,
        6,
        6,
    ]


def test_the_last_pass_is_finished_once_the_cursor_is_past_the_loop() -> None:
    """Review of batch 2026-12-01b: on a line after the loop, the last pass shows (skip) too,
    not only at the very end of the run."""
    settings = Settings(number="auto")
    source = (
        "total ← 0\nfor i from 1 to 3\n  if i = 2 then\n    total ← total + i\n  end if\n"
        "end for\nprint total\nprint 1"
    )
    program = parse(source)
    result = Interpreter(program, settings).run()
    steps = [step for step in result.steps if step.kind != "halt"]
    first_print = next(n for n, step in enumerate(steps) if step.output is not None)
    table = trace.horizontal(result, program, settings, cursor=first_print + 1)
    assert table is not None
    cells = {row.code: row.cells for row in table.rows}["total ← total + i"]
    assert cells[1] == "(skip)"
    assert cells[3] == "(skip)"  # the last pass, finished: the cursor is after the loop


def test_a_compact_horizontal_table_gives_later_passes_only_what_the_code_does_not_say() -> None:
    """Simon, 2026-12-20: passes headed 1, 2, 3; a value for one variable set, ✓ or ✗ for a
    test; Init gets values too, but keeps a test's worked text."""
    settings = Settings(number="auto")
    program = parse(BISECTION)
    result = Interpreter(program, settings).run()
    full = trace.horizontal(result, program, settings)
    table = trace.horizontal(result, program, settings, compact=True)
    assert full is not None
    assert table is not None
    assert table.columns == ["Init", "1", "2", "3"]
    by_code = {row.code: row.cells for row in table.rows}
    assert by_code["if f(a)×f(b) > 0 then"][0] == "12×−2 > 0 ✘"  # Init keeps the whole test
    first_c = next(row for row in table.rows if row.code == "c ← (a+b)/2")
    assert first_c.cells[0] == "−3/2"  # no `c ←` in Init either
    assert by_code["while (b-a)/2 > t do"][1:] == ["✔", "✔", "✘"]
    assert by_code["b ← c"] == ["", "(skip)", "−5/4", "(skip)"]
    assert by_code["print c"][3] == "-11/8"  # output as it was
    assert [row.code for row in table.rows] == [row.code for row in full.rows]


@pytest.mark.parametrize("text", ["x", "ab", "total", "print a"])
def test_converting_short_text_to_symbols_does_not_read_past_its_end(text: str) -> None:
    """A `@` spelling longer than what is left of the text was checked past its end."""
    assert convert_symbols(text, "unicode") == text


def test_loops_inside_loops_end_too() -> None:
    """FR-SET-009: each run of the inner loop is within its own limit."""
    source = "while true\n  for j from 1 to 50\n    x ← j\n  end for\nend while"
    result = run(source, Settings(max_work=1_000))
    assert result.halt == "step_limit"
    assert "1,000 loop passes and calls" in (result.error or "")
    assert Settings().max_work == 300_000


def test_stop_works_after_the_trace_is_full() -> None:
    """FR-RUN-012"""
    asked: list[int] = []

    def cancelled() -> bool:
        asked.append(1)
        return len(asked) > 200

    source = "for i from 1 to 5000\n  x ← i\nend for"
    result = run(source, Settings(max_events=10), cancelled=cancelled)
    assert result.halt == "cancelled"


def test_a_variable_changed_after_the_trace_is_full_is_no_constant() -> None:
    source = "z ← 1\nfor i from 1 to 50\n  x ← i\nend for\nz ← 2"
    assert "z" not in run(source, Settings(max_events=10)).constants


def test_the_else_of_a_python_program_has_its_line() -> None:
    """FR-TRC-002: a row for line 0 came first (review, 2026-12-30)."""
    source = "x = 5\nif x > 9:\n    print(1)\n# or\nelse:\n    print(2)\n"
    source += "for k in range(2):\n    print(k)"
    table = trace.horizontal(run_python(source), python_to_program(source), Settings())
    assert table is not None
    assert [row.line for row in table.rows][:5] == [1, 2, 3, 5, 6]
