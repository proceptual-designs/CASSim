# Requirements traced here: FR-RUN-011, FR-PY-001, FR-PROG-003, NFR-SEC-002, NFR-SEC-004
"""Pseudocode and Python functions stored in a Problem and called from the CAS (SDD-19 part 4)."""

from __future__ import annotations

import subprocess
import sys
from typing import Any

import pytest

from cassim.core.builtin_names import is_function_name
from cassim.core.code import quoted, unquoted
from cassim.core.tracing import Trace
from cassim.device.code_text import CodeMistake, definitions
from cassim.device.engine import (
    EngineCore,
    Reply,
    eval_op,
    graph_calc_op,
    graph_compile_op,
    trace_from,
)

TANGENT = """
def tangent(f, x, a):
    return tangentLine(f, x, a)


def turning(f, x):
    return solve(derivative(f, x) == 0, x)
"""
FACTORIAL = "def fact(n):\n    if n <= 1:\n        return 1\n    return n * fact(n - 1)\n"


class Problem:
    def __init__(self) -> None:
        self.core = EngineCore()

    def store(self, source: str, name: str = "page", language: str = "python") -> list[str]:
        lines = definitions(language, source, name, is_function_name)
        for line in lines.values():
            reply = self.core.apply(0, [graph_calc_op(3, line, wakes=True)])
            assert reply["graph_calcs"][0]["text"] == "Done", reply["graph_calcs"]
        return list(lines)

    def result(self, line: str, **more: Any) -> dict[str, Any]:
        result = self.core.apply(0, [{**eval_op(line, approximate=False), **more}])["result"]
        assert result is not None
        return dict(result)

    def answer(self, line: str) -> str:
        result = self.result(line)
        return result["error"] or result["text"]

    def graph(self, expression: str) -> dict[str, Any]:
        reply: Reply = self.core.apply(0, [graph_compile_op("f1", expression)])
        return dict(reply["graph_compiles"][0])


def test_python_functions_do_algebra_when_called_from_an_entry() -> None:
    problem = Problem()
    assert problem.store(TANGENT) == ["tangent", "turning"]  # nothing else, so no program
    assert problem.answer("tangent(x^2,x,3)") == "6*x-9"
    assert problem.answer("turning(x^2-4*x,x)") == "x=2"
    assert problem.answer("tangent(x^2,x,3)+9") == "6*x"
    assert problem.answer("expand(tangent(x^2,x,t))") == "2*t*x-t^2"


def test_a_pseudocode_function_and_one_given_as_an_expression() -> None:
    problem = Problem()
    source = "define twice(f(x), a)\n    return f(f(a))\n"
    assert problem.store(source, language="pseudocode") == ["twice"]
    assert problem.answer("twice(x^2-2,3)") == "47"
    assert problem.answer("twice(x^2,t)") == "t^4"


def test_functions_call_each_other_whichever_language_they_are_in() -> None:
    problem = Problem()
    problem.store(FACTORIAL)
    problem.answer("Define half(n)=Func:Return fact(n)/2:EndFunc")
    problem.store("def third(n):\n    return half(n) / 3\n")
    assert problem.answer("third(4)") == "4"
    assert problem.answer("seq(fact(n),n,1,5)") == "{1,2,6,24,120}"


def test_a_function_reads_the_problems_variables_and_changes_none() -> None:
    problem = Problem()
    problem.answer("a:=5")
    problem.store("def moved(x):\n    a2 = a + 1\n    return x + a2\n")
    assert problem.answer("moved(t)") == "t+6"
    assert problem.answer("a2") == "a2"


def test_a_page_of_functions_has_its_constants() -> None:
    problem = Problem()
    assert problem.store("g = 9.8\n\ndef weight(m):\n    return m * g\n") == ["weight"]
    assert problem.answer("weight(10)") == "98."
    assert problem.answer("g") == "g"


def test_a_program_shows_lines_and_changes_variables() -> None:
    problem = Problem()
    problem.answer("n:=3")
    source = "total = 0\nfor k in range(n):\n    total = total + k\n    print(k, total)\n"
    assert problem.store(source, "adding") == ["adding"]
    done = problem.result("adding()")
    assert (done["text"], list(done["printed"])) == ("Done", ["0 0", "1 1", "2 3"])
    assert problem.answer("total") == "3"
    assert "Not allowed in a function" in problem.answer("1+adding()")


def test_what_a_program_did_before_an_error_stays() -> None:
    problem = Problem()
    problem.store("b = 7\nprint(b)\nc = [1, 2][5]\n", "bad")
    done = problem.result("bad()")
    assert done["error"].startswith("bad, line 3:")
    assert list(done["printed"]) == ["7"]
    assert problem.answer("b") == "7"


def test_a_name_the_calculator_has_is_kept_in_the_program() -> None:
    problem = Problem()
    problem.store("sum = 4\nd2 = sum + 1\n", "own")
    done = problem.result("own()")
    assert done["error"] is None
    assert any("sum was not stored" in warning for warning in done["warnings"])
    assert problem.answer("d2") == "5"


def test_a_locked_variable_is_not_changed() -> None:
    problem = Problem()
    problem.answer("k:=1")
    problem.answer("Lock k")
    problem.store("k = 2\n", "locks")
    assert problem.result("locks()")["error"]
    assert problem.answer("k") == "1"


@pytest.mark.parametrize(
    ("source", "call", "said"),
    [
        (FACTORIAL, "fact(t)", "line 2: cannot tell whether"),
        (FACTORIAL, "fact(200)", "more than 100 deep"),
        (FACTORIAL, "fact()", "needs a value for n"),
        (FACTORIAL, "fact(1,2)", "takes 1 argument"),
        ("def f(x):\n    while x > 0:\n        x = x + 1\n", "f(1)", "does it ever end"),
        ("def f(x):\n    y = input()\n    return y\n", "f(1)", "input is for programs"),
    ],
)
def test_an_error_says_which_function_and_line(source: str, call: str, said: str) -> None:
    problem = Problem()
    problem.store(source)
    answer = problem.answer(call)
    assert answer.startswith(call.partition("(")[0])
    assert said in answer


def test_code_that_goes_round_through_the_calculator_stops() -> None:
    problem = Problem()
    problem.answer("Define back(n)=Func:Return forth(n):EndFunc")
    problem.store("def forth(n):\n    return back(n)\n")
    assert problem.result("forth(1)")["error"]
    problem.store(FACTORIAL)
    assert problem.answer("fact(5)") == "120"  # and it can be used after


def test_a_graph_works_out_each_way_a_test_can_go() -> None:
    problem = Problem()
    problem.store("def bent(x):\n    if x < 0:\n        return -x\n    return x**2\n")
    found = problem.graph("bent(x)")
    assert found["error"] is None
    assert "x" in found["source"]
    assert problem.graph("bent(x)+1")["error"] is None


def test_a_default_may_be_left_out() -> None:
    problem = Problem()
    problem.store("def power(x, n=2):\n    return x**n\n")
    assert problem.answer("power(t)") == "t^2"
    assert problem.answer("power(t,3)") == "t^3"


def test_a_file_that_is_opened_runs_no_code() -> None:
    """A graph, an entry and a definition: nothing runs until the person runs something."""
    core = EngineCore()
    (line,) = definitions("python", "def f(x):\n    return x + 1\n", "p", is_function_name).values()
    compiled = core.apply(0, [graph_calc_op(-1, line), graph_compile_op("f1", "f(x)")])
    assert "has not run" in (compiled["graph_compiles"][0]["error"] or "")
    opened = core.apply(0, [{**eval_op("f(2)", approximate=False), "opening": True}])
    assert opened["result"] is not None
    assert opened["result"]["text"] == "Not run"
    entry = core.apply(0, [eval_op("1+1", approximate=False)])
    assert "f" in {row["name"] for row in entry["changed"]}  # so what uses it is worked out again
    assert core.apply(0, [graph_compile_op("f1", "f(x)")])["graph_compiles"][0]["error"] is None


def test_an_answer_made_by_code_is_kept_with_its_entry() -> None:
    problem = Problem()
    problem.store(FACTORIAL)
    assert problem.result("fact(3)")["ran"] is not None
    assert problem.result("3!").get("ran") is None


def test_a_definition_is_one_line_that_reads_back() -> None:
    source = 'def f(x):\n    # 50% "quoted" © @\n    return x\n'
    assert unquoted(quoted(source)) == source
    (line,) = definitions("python", source, "p", is_function_name).values()
    assert "\n" not in line
    core = EngineCore()
    reply = core.apply(0, [graph_calc_op(1, line)])
    (row,) = reply["changed"]
    assert row["source"] == line
    again = EngineCore().apply(0, [graph_calc_op(1, row["source"])])
    assert again["changed"] == reply["changed"]


@pytest.mark.parametrize(
    ("source", "line", "said"),
    [
        ("def f(x)\n    return x\n", 1, "syntax"),
        ("import os\n", 1, "does not have this"),
        ("", 0, "nothing here"),
        ("def shift(x):\n    return x\n", 1, "command of the calculator"),
        ("def f(x):\n    return x\n\ndef F(x):\n    return 1\n", 4, "defined twice"),
    ],
)
def test_a_mistake_in_the_text_has_its_line(source: str, line: int, said: str) -> None:
    with pytest.raises(CodeMistake) as found:
        definitions("python", source, "p", is_function_name)
    assert found.value.line == line
    assert said in found.value.said


def test_a_program_page_named_for_its_function_gets_a_name_of_its_own() -> None:
    problem = Problem()
    source = "def area(r):\n    return r**2\n\nprint(area(3))\n"
    assert problem.store(source, "area") == ["area", "area_run"]
    assert problem.answer("area(2)") == "4"
    assert list(problem.result("area_run()")["printed"]) == ["9"]


def test_capitals_in_a_name_do_not_matter_as_the_calculator_has_it() -> None:
    problem = Problem()
    problem.store("def Area(R):\n    return R**2\n")
    assert problem.answer("area(3)") == "9"
    assert problem.answer("AREA(4)") == "16"


def test_the_words_are_only_names_elsewhere() -> None:
    problem = Problem()
    assert problem.answer("python:=3") == "3"
    assert problem.answer("Define g(x)=python*x") == "Done"
    assert problem.answer("g(2)") == "6"


def test_the_interpreter_is_loaded_only_for_a_problem_with_code() -> None:
    """Every start pays for what a session imports."""
    script = (
        "import sys; from cassim.device.engine import EngineCore, eval_op;"
        "from cassim.devices.nspire.dialect import NSPIRE;"
        "EngineCore(NSPIRE).apply(0, [eval_op('1+1', approximate=False)]);"
        "print(any(name.startswith('cassim.runtime') for name in sys.modules))"
    )
    assert _python(script) == "False"


def test_reading_a_page_of_code_does_not_load_the_cas() -> None:
    """The interface reads it, where SymPy is never loaded (decision 0027)."""
    script = (
        "import sys; from cassim.device.code_text import definitions;"
        "definitions('python', 'def f(x): return x', 'p', lambda name: False);"
        "print('sympy' in sys.modules)"
    )
    assert _python(script) == "False"


def _python(script: str) -> str:
    done = subprocess.run(
        [sys.executable, "-c", script], check=False, capture_output=True, text=True
    )
    assert not done.returncode, done.stderr
    return done.stdout.strip()


def _traced(problem: Problem, line: str) -> Trace:
    trace = trace_from(problem.result(line, traced=True)["trace"])
    assert trace is not None
    return trace


def test_a_trace_has_a_step_for_each_line_run() -> None:
    problem = Problem()
    problem.store(FACTORIAL)
    trace = _traced(problem, "fact(2)")
    said = [(s.call, s.at + 1, s.kind, s.test or s.note, s.returned) for s in trace.steps]
    assert said == [
        (-1, 0, "call", "fact(2)", "2"),
        (0, 2, "test", "2 ≤ 1", ""),
        (0, 4, "call", "fact(1)", "1"),
        (2, 2, "test", "1 ≤ 1", ""),
        (2, 3, "return", "", "1"),
        (0, 4, "return", "", trace.steps[-1].returned),
    ]


def test_a_return_shows_how_it_was_worked_out() -> None:
    problem = Problem()
    problem.store(FACTORIAL)
    assert _traced(problem, "fact(2)").steps[-1].returned.endswith("1 = 2")


def test_a_program_and_the_calculators_function_it_calls_are_in_one_trace() -> None:
    problem = Problem()
    problem.answer("Define half(n)=Func:Local h:h:=n/2:Return h:EndFunc")
    problem.store(
        "total = 0\nfor k in range(2):\n    total = total + half(k)\nprint(total)\n", "go"
    )
    trace = _traced(problem, "go()")
    halves = [n for n, s in enumerate(trace.steps) if s.function == "half" and s.kind == "call"]
    assert len(halves) == 2
    assert {trace.steps[n].call for n in halves} == {0}
    assert trace.steps[halves[0]].at + 1 == 3
    assert (trace.steps[-1].kind, trace.steps[-1].note) == ("show", "1/2")
    kept = [s.changes for s in trace.steps if s.call == 0 and s.kind == "set"]
    assert kept == [(("total", "0"),), (("total", "0"),), (("total", "1/2"),)]


def test_a_trace_ends_at_the_mistake_and_names_what_had_no_value() -> None:
    problem = Problem()
    problem.store("def f(x):\n    y = x + zz\n    return [1][y]\n")
    trace = _traced(problem, "f(1)")
    assert [s.kind for s in trace.steps] == ["call", "set", "error"]
    assert trace.steps[-1].at + 1 == 3
    assert trace.unknown == ("zz",)


def test_a_long_run_is_traced_as_far_as_is_kept() -> None:
    problem = Problem()
    problem.store("def many(n):\n    for k in range(n):\n        s = k\n    return s\n")
    result = problem.result("many(4000)", traced=True)
    assert result["text"] == "3999"
    trace = trace_from(result["trace"])
    assert trace is not None
    assert trace.cut


def test_a_setting_turns_code_off_and_on() -> None:
    """SDD-19 part 4: for practice under exam conditions. The functions stay stored."""
    problem = Problem()
    problem.store(FACTORIAL)
    problem.core.apply(0, [{"op": "settings", "values": {"code": "off"}}])
    assert "fact is code, and Pseudocode and Python is off" in problem.answer("fact(5)")
    problem.core.apply(0, [{"op": "settings", "values": {"code": "on"}}])
    assert problem.answer("fact(5)") == "120"


def test_code_that_calls_code_stops_at_the_setting_too() -> None:
    problem = Problem()
    problem.store(FACTORIAL)
    problem.answer("Define g(n)=Func:Return fact(n)+1:EndFunc")
    assert problem.answer("g(3)") == "7"
    problem.core.apply(0, [{"op": "settings", "values": {"code": "off"}}])
    assert "off in Document settings" in problem.answer("g(3)")


def test_a_function_shares_a_list_only_within_the_code() -> None:
    """As Python does; the Problem's own variables a function never changes."""
    problem = Problem()
    problem.store("def grow(L):\n    L += [9]\n\ndef f(L):\n    grow(L)\n    return len(L)\n")
    problem.answer("m:={1,2}")
    assert problem.answer("f(m)") == "3"
    assert problem.answer("m") == "{1,2}"


def test_math_by_name_is_exact_as_the_calculator_is() -> None:
    problem = Problem()
    problem.store("import math\ndef f(x):\n    return math.sin(math.radians(x)) + math.sqrt(8)\n")
    assert problem.answer("f(30)") in ("2*√(2)+1/2", "1/2+2*√(2)")


def test_the_wikis_example_and_what_it_says_about_noether() -> None:
    """docs/wiki/Noether.md, "Pages in Python or pseudocode"."""
    problem = Problem()
    problem.store("def turning(f, x):\n    return solve(derivative(f, x) == 0, x)\n")
    assert problem.answer("turning(x^3-3x,x)") == "x=-1 or x=1"
    page = (
        "def f(x):\n    return cas('solve(x^2=4,x)')\n\n"
        "def g(x):\n    return solve(x**2 - 4 == 0, x)\n\n"
        "def h(x):\n    return w + 1\n\n"
        "def k(x):\n    return integral(x, x, 0, 1)\n\n"
        "def m(x):\n    return sqrt(8)\n\n"
        "def n(x):\n    y = float(input())\n    return y\n"
    )
    problem.store(page)
    assert problem.answer("g(x)") == problem.answer("f(x)") == "x=-2 or x=2"
    assert [problem.answer(f"{name}(x)") for name in "hkm"] == ["w+1", "1/2", "2*√(2)"]
    assert "give the function its value as an argument" in problem.answer("n(1)")


def test_code_follows_the_mode_of_the_function_that_calls_it() -> None:
    problem = Problem()
    problem.store("def s(x):\n    return sin(x)\n")
    problem.result("Define d(x)=Func:setMode(2,2):Return s(x):EndFunc")
    problem.result("Define e(x)=Func:setMode(2,2):Return sin(x):EndFunc")
    assert problem.answer("d(30)") == problem.answer("e(30)") == "1/2"
    assert problem.answer("s(30)") == "sin(30)"  # and only there


def test_a_program_ends_well_with_a_number_too_big_for_a_decimal() -> None:
    problem = Problem()
    problem.store("x = 1e200 * 1e200\ny = 2\n", "big")
    assert "rror" not in problem.answer("big()")
    assert problem.answer("y") == "2"
    assert problem.answer("x") in ("∞", "1.ᴇ400")


def test_a_line_that_calls_a_function_makes_the_page_a_program() -> None:
    """`y = f(0)` is not a constant: it is run by the program, and not at each call of `f`."""
    problem = Problem()
    assert problem.store("def f(x):\n    return 1/x\n\ny = f(0)\n", "work") == ["f", "work"]
    assert problem.answer("f(2)") == "1/2"
    assert "work" in problem.answer("work()")
    assert problem.store("g = 10\ndef w(m):\n    return m * g\n", "none") == ["w"]
    assert problem.answer("w(2)") == "20"


def test_a_constant_may_have_a_functions_letter_in_the_other_case() -> None:
    problem = Problem()
    problem.store("G ← 10\ng(x) ← G * x\n", language="pseudocode")
    assert problem.answer("g(2)") == "20"


def test_constants_given_together_are_a_functions_too() -> None:
    """FR-RUN-011"""
    problem = Problem()
    source = "g, h = 9.8, 2\ndef w(m):\n    return m*g*h"
    for line in definitions("python", source, "w", is_function_name).values():
        problem.result(line)
    assert problem.result("w(10)")["text"] == "196."
