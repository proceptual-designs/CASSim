# Requirements traced here: FR-PROG-004, FR-RUN-011
"""Keys and `input` in programs in pseudocode and Python (SDD-19, step 6)."""

import pytest
from tests.device.test_code_functions import Problem
from tests.device.test_live_programs import Watched, ended

from cassim.core.builtin_names import is_function_name
from cassim.device.code_text import definitions
from cassim.device.engine import eval_op, graph_calc_op, trace_from
from cassim.device.live import LiveRun
from cassim.runtime.pseudocode import interp
from cassim.runtime.pseudocode.from_python import python_to_program

MOVE = """
def move(x, k):
    if k == "right":
        return x + 1
    elif k == "left":
        return x - 1
    return x

x = 0
k = ""
while k != "esc":
    k = getKey(1)
    x = move(x, k)
    print(x)
"""
MOVE_PSEUDOCODE = """
x ← 0
k ← ""
while k ≠ "esc" do
    k ← getKey(1)
    if k = "right" then
        x ← x + 1
    else if k = "left" then
        x ← x - 1
    end if
    print x
end while
"""
AREA = 'r = input_num("Radius? ")\nprint(pi * r**2)\n'


def watched(source: str, language: str = "python") -> Watched:
    watch = Watched()
    for line in definitions(language, source, "p", is_function_name).values():
        reply = watch.core.apply(0, [graph_calc_op(3, line, wakes=True)])
        assert reply["graph_calcs"][0]["text"] == "Done", reply["graph_calcs"]
    return watch


def started(watch: Watched) -> LiveRun:
    """A run of `p()` that the test takes a slice at a time."""
    op = eval_op("p()", approximate=False, live=True)
    return LiveRun(watch.core, 0, [op], watch.clock)


@pytest.mark.parametrize(
    ("source", "language"), [(MOVE, "python"), (MOVE_PSEUDOCODE, "pseudocode")]
)
def test_a_program_reads_each_key_as_it_is_pressed(source: str, language: str) -> None:
    watch = watched(source, language)
    waits = watch.start("p()")
    assert waits["wait"] is None
    assert watch.news is not None
    assert watch.news["reads_keys"]
    watch.keys("right")
    watch.keys("right")
    assert watch.lines == ["1", "2"]
    result = ended(watch.keys("left", "esc"))
    assert result["error"] is None
    assert result["printed"] == ["1", "2", "1", "1"]
    assert watch.value("x") == "1"  # a program's variables are the Problem's


def test_esc_is_the_programs_from_its_first_statement() -> None:
    watch = watched('k = ""\nwhile k == "":\n    k = getkey()\n')
    run = started(watch)
    news = run.advance()["news"]
    assert news is not None
    assert news["reads_keys"]
    for _ in range(50):
        run.advance()  # it polls, and goes on
    update = run.advance([{"kind": "key", "text": "a"}])
    assert ended(update)["error"] is None
    assert watch.value("k") == '"a"'


def test_input_asks_with_its_prompt_and_goes_on_from_there() -> None:
    watch = watched("print(1)\n" + AREA)
    watch.start("p()")
    assert watch.lines == ["1"]
    assert watch.news is not None
    assert watch.news["asks"] == {"prompt": "Radius? ", "wants_answer": True, "value": ""}
    assert ended(watch.say(("answer", "2")))["printed"] == ["1", "4*π"]


@pytest.mark.parametrize(
    ("typed", "kept"),
    [("2/3", "2/3"), ("√(8)", "2*√(2)"), ("2π", "2*π"), ("Sam", '"Sam"'), ("", '""')],
)
def test_what_is_typed_is_a_number_as_the_calculator_reads_it_or_text(
    typed: str, kept: str
) -> None:
    watch = watched("input a", "pseudocode")
    watch.start("p()")
    assert watch.news is not None
    assert watch.news["asks"] is not None
    assert watch.news["asks"]["prompt"] == "a"
    assert ended(watch.say(("answer", typed)))["error"] is None
    assert watch.value("a") == kept


def test_cancelling_the_dialog_ends_the_program() -> None:
    watch = watched("t = 5\n" + AREA)
    watch.start("p()")
    error = ended(watch.say(("answer", None)))["error"]
    assert "line 2: stopped: no value was given for r" in error
    assert watch.value("t") == "5"


def test_a_function_called_alone_can_wait_and_does_nothing_twice() -> None:
    source = (
        "def ask():\n    print('?')\n    k = getkey(1)\n    return k\n\n"
        "def main():\n    first = ask()\n    print(first)\n    return ask()\n\nlast = main()\n"
    )
    watch = watched(source)
    watch.start("p()")
    assert watch.lines == ["?"]
    watch.keys("a")
    assert watch.lines == ["?", "a", "?"]
    assert ended(watch.keys("b"))["error"] is None
    assert watch.value("last") == '"b"'


@pytest.mark.parametrize("line", ["x = 'k' + ask()", "if ask() == 'a':\n    print(2)"])
def test_one_in_a_calculation_cannot_and_says_what_to_do(line: str) -> None:
    watch = watched(f"def ask():\n    print('?')\n    return getkey(1)\n\n{line}\n")
    error = ended(watch.start("p()"))["error"]
    assert "line 5" in error
    assert "call it on a line of its own" in error


def test_a_key_can_be_waited_for_in_a_test() -> None:
    watch = watched("n = 0\nwhile getkey(1) != 'esc':\n    n = n + 1\n")
    watch.start("p()")
    assert ended(watch.keys("a", "b", "esc"))["error"] is None
    assert watch.value("n") == "2"


@pytest.mark.parametrize("body", ["pass", "n = n + 1"])
def test_stop_ends_a_program_that_runs_on_and_keeps_what_it_did(body: str) -> None:
    watch = watched(f"n = 7\nwhile True:\n    {body}\n")
    run = started(watch)
    for _ in range(20):
        assert run.advance()["reply"] is None
    update = run.advance([{"kind": "stop", "text": None}])
    assert ended(update)["error"] == "Break"
    assert int(watch.value("n")) >= 7


def test_a_live_program_has_no_limit_of_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(interp, "_MOST_WORK", 50)
    source = "def f(x):\n    return x\n\nn = 0\nfor i in range(200):\n    n = n + f(1)\n"
    watch = watched(source)
    assert ended(watch.start("p()"))["error"] is None
    assert watch.value("n") == "200"
    problem = Problem()
    problem.store(source, "p")
    assert "does it ever end" in problem.answer("p()")  # nobody can stop this one


def test_a_waiting_program_can_be_traced() -> None:
    watch = watched("k = getkey(1)\nn = input()\nprint(n)\n")
    watch.start("p()", traced=True)
    watch.keys("a")
    result = ended(watch.say(("answer", "3")))
    trace = trace_from(result["trace"])
    assert trace is not None
    changes = [change for step in trace.steps for change in step.changes]
    assert changes == [("k", "a"), ("n", "3")]  # each statement once, though it was run twice
    assert result["printed"] == ["3"]


def test_where_nobody_watches_input_runs_the_entry_again_with_the_answer() -> None:
    problem = Problem()
    problem.store(AREA, "p")
    asked = problem.result("p()", answers=[])
    assert asked["asks"]["prompt"] == "Radius? "
    assert problem.result("p()", answers=["3"])["printed"] == ["9*π"]


def test_the_prompt_is_read_from_python() -> None:
    (statement,) = python_to_program('x = float(input("x = "))').body
    assert isinstance(statement, interp.Input)
    assert statement.prompt == "x = "


def test_a_word_typed_is_not_what_the_problem_has_under_that_name() -> None:
    """The review of batch 2026-12-29: `a` was read as 5."""
    watch = watched('n = input("name")\nprint(n == "a", n)\n')
    watch.core.apply(0, [eval_op("a:=5", approximate=False)])
    watch.start("p()")
    assert ended(watch.say(("answer", "a")))["printed"] == ["True a"]


def test_a_line_that_changes_a_list_cannot_wait_after_it() -> None:
    """FR-RUN-011: done again when the answer came, it changed the list twice."""
    watch = watched("L = [1, 2, 3]\nx = L.pop() + input_num('a')\n")
    error = ended(watch.start("p()"))["error"]
    assert "a line of its own" in error
    watch = watched("L = [1, 2, 3]\nx = input_num('a') + L.pop()\n")
    watch.start("p()")
    assert ended(watch.say(("answer", "10")))["error"] is None
    assert (watch.value("x"), watch.value("L")) == ("13", "{1,2}")


def test_the_trace_shows_a_list_that_a_call_changes() -> None:
    """FR-PROG-003: and no second row for a later call."""
    source = "def f():\n    return 1\nL = [3, 1, 2]\nL.sort()\nx = L.pop()\nf()\n"
    watch = watched(source)
    op = eval_op("p()", approximate=False, traced=True)
    result = watch.core.apply(0, [op])["result"]
    assert result is not None
    trace = trace_from(result["trace"])
    assert trace is not None
    steps = trace.steps
    changed = [dict(step.changes).get("L") for step in steps if dict(step.changes).get("L")]
    assert changed == ["[3, 1, 2]", "[1, 2, 3]", "[1, 2]"]
    assert not [step for step in steps if step.kind == "set" and step.note == "f"]
