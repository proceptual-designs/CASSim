# Requirements traced here: FR-TUT-011, FR-TUT-012
"""The checker (decision 0050): a tutorial's names against the device, and its route played."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from cassim.device import lesson_file
from cassim.device.lessons import Entry, Holds, Key, Lesson, Menu, Point, Result, Soft, Start, Tap
from cassim.devices.classpad import lessons as C
from cassim.devices.nspire import lessons as N


def with_step(lesson: Lesson, number: int, **change: object) -> Lesson:
    """`lesson` with its step `number` (from 1) changed."""
    steps = list(lesson.steps)
    steps[number - 1] = replace(steps[number - 1], **change)
    return replace(lesson, steps=tuple(steps))


def test_every_built_in_lesson_passes_the_checker() -> None:
    """FR-TUT-012: the built-in lessons are the checker's first test; the Nspire's are
    played too (the ClassPad's are played with its views, in its own tests)."""
    assert N.check_tutorial(N.LESSONS, played=True) == []
    assert C.check_tutorial(C.LESSONS) == []


NSPIRE_BAD = [
    (with_step(N.FIRST_CALCULATION, 2, do=(Key("kye"),)),
     "Lesson 1 (A first calculation), step 2: Noether's keypad has no key 'kye'"),
    (with_step(N.SOLVE_FROM_THE_MENU, 1, do=(Key("menu"), Menu(("Algebra", "Slove")))),
     "step 1: no menu item 'Algebra ▸ Slove' (at 'Slove')"),
    (with_step(N.FIRST_CALCULATION, 2, done=Holds("anz=1/2")),
     "step 2: there is no check 'anz=1/2'"),
    (with_step(N.FIRST_CALCULATION, 2, done=Holds("history=two")),
     "step 2: 'history' takes a whole number of lines, not 'two'"),
    (replace(N.FIRST_CALCULATION, challenge=replace(N.FIRST_CALCULATION.challenge, check="x")),
     "challenge: there is no check 'x'"),
    (replace(N.FIRST_CALCULATION, start=Start(pages=("geometry",))),
     "start: Noether has no page 'geometry' (one of calculator, graphs, spreadsheet, statistics)"),
    (with_step(N.FIRST_CALCULATION, 1, do=(Soft("Math1", "√"),)),
     "step 1: Noether has no soft keyboard"),
    (with_step(N.FIRST_CALCULATION, 1, do=(Tap("Cancel"),)),
     "step 1: there is nothing named 'Cancel' to tap (one of Back, Close, First, "
     "Last, OK, Out, Slider ▶, Slider ◀, Step)"),
    (with_step(N.FIRST_CALCULATION, 1, do=(Point(1, 2),)),
     "step 1: Noether's lessons cannot tap the graph yet"),
    (with_step(N.FIRST_CALCULATION, 2, expect=""),
     "step 2: a 'result' step needs 'expect'"),
    # batch review: values and start data that would fail only when played
    (with_step(N.FIRST_CALCULATION, 2, done=Holds("window=-5,5,-5")),
     "step 2: 'window' takes 4 numbers joined by ',', not '-5,5,-5'"),
    (with_step(N.FIRST_CALCULATION, 2, done=Holds("table=0,5,1")),
     "step 2: 'table' takes 0 or 2 numbers joined by ',', not '0,5,1'"),
    (replace(N.FIRST_CALCULATION, start=Start(pages=("graphs",), data=(("f2", "x"),))),
     "start: the functions a lesson starts with are f1, f2, ... in order, not 'f2'"),
]  # fmt: skip


@pytest.mark.parametrize(("lesson", "message"), NSPIRE_BAD, ids=[m for _, m in NSPIRE_BAD])
def test_the_checker_names_what_noether_does_not_have(lesson: Lesson, message: str) -> None:
    problems = N.check_tutorial([lesson])
    assert len(problems) == 1
    assert message in problems[0]


def test_a_route_that_does_not_finish_is_found_when_played() -> None:
    lesson = N.FIRST_CALCULATION
    names_fine = with_step(lesson, 1, do=(Key("2"),))  # types 2, never 1/3+1/6
    assert N.check_tutorial([names_fine]) == []  # every name is the device's
    assert N.check_tutorial([names_fine], played=True) == [
        "Lesson 1 (A first calculation), step 1: the step does not finish when its route is "
        "followed"
    ]
    wrong = with_step(lesson, 2, done=Result("2/3"), expect="2/3")
    assert N.check_tutorial([wrong], played=True) == [
        "Lesson 1 (A first calculation), step 2: the screen shows '1/2', not '2/3'"
    ]
    easy = replace(lesson, challenge=replace(lesson.challenge, check="history=0"))
    assert N.check_tutorial([easy], played=True) == [
        "Lesson 1 (A first calculation), challenge: its check passes before anything is done"
    ]
    unpassed = replace(lesson, challenge=replace(lesson.challenge, check="ans=7"))
    assert N.check_tutorial([unpassed], played=True) == [
        "Lesson 1 (A first calculation), challenge: the model answer does not pass the check"
    ]
    menu_later = with_step(lesson, 1, do=(Menu(("Calculus", "Integral")),), done=Entry("x"))
    assert "step 1:" in N.check_tutorial([menu_later], played=True)[0]


CLASSPAD_BAD = [
    (with_step(C.FIRST_CALCULATION, 2, do=(Key("ENTER"),)),
     "step 2: Cauchy has no key labelled 'ENTER'"),
    (with_step(C.FIRST_CALCULATION, 1, do=(Soft("Math9", "√"),)),
     "step 1: Cauchy has no soft keyboard 'Math9'"),
    (with_step(C.FIRST_CALCULATION, 1, do=(Soft("Math1", "kye"),)),
     "step 1: the Math1 keyboard has no key 'kye'"),
    (with_step(C.FIRST_CALCULATION, 3, do=(Menu(("Action", "Transformation", "aprox")),)),
     "step 3: no menu item 'aprox'"),
    (with_step(C.FIRST_CALCULATION, 2, done=Holds("anz=1/2")),
     "step 2: there is no check 'anz'"),
    (replace(C.FIRST_CALCULATION, start=Start(pages=("geometry",))),
     "start: Cauchy has no page 'geometry' (one of calculator, conics, diffeq, eactivity, "
     "financial, graph, numsolve, program, sequence, spreadsheet, statistics, verify)"),
    # batch review: values and start data that would fail only when played
    (replace(C.FIRST_CALCULATION, start=Start(pages=("graph",), data=(("f1", "x^2"),))),
     "start: 'f1' is not a Graph Editor line (y1 to y20) or a list (list1 to list6) of Cauchy's"),
    # the other applications: their menus, by the start's application, and their checks
    (with_step(C.SUMMARY_STATISTICS, 2, done=Holds("stat=7.5")),
     "step 2: 'stat' takes a name, '=' and a value, not '7.5'"),
    (with_step(C.SUMMARY_STATISTICS, 2, done=Holds("list7={1}")),
     "step 2: there is no check 'list7'"),
    (with_step(C.SUMMARY_STATISTICS, 2, do=(Menu(("Edit", "Open List")),)),
     "step 2: not built: ('Edit', 'Open List')"),
    (with_step(C.SUMMARY_STATISTICS, 2, do=(Menu(("Calc", "Median")),)),
     "step 2: no menu item 'Median' in ('Calc', 'Median')"),
    (with_step(C.FIRST_CALCULATION, 2, done=Holds("y21=x")),
     "step 2: there is no check 'y21'"),
    (with_step(C.FIRST_CALCULATION, 2, done=Holds("window=-5,5,-5")),
     "step 2: 'window' takes 4 numbers joined by ',', not '-5,5,-5'"),
]  # fmt: skip


@pytest.mark.parametrize(("lesson", "message"), CLASSPAD_BAD, ids=[m for _, m in CLASSPAD_BAD])
def test_the_checker_names_what_cauchy_does_not_have(lesson: Lesson, message: str) -> None:
    problems = C.check_tutorial([lesson])
    assert len(problems) == 1
    assert message in problems[0]


def test_checking_names_loads_no_engine() -> None:
    """Import checks a file in the app's own worker, where there is no SymPy (decision 0027):
    the names are checked on menus alone."""
    code = (
        "import sys\n"
        "from cassim.devices.nspire import lessons\n"
        "assert lessons.check_tutorial(lessons.LESSONS) == []\n"
        "print('sympy' in sys.modules)\n"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert done.stdout.strip() == "False"


WIKI = Path(__file__).resolve().parents[2] / "docs" / "wiki" / "Writing-tutorials.md"


def wiki_examples() -> dict[str, str]:
    """The Writing tutorials page's complete examples, by the device each is for."""
    blocks = re.findall(r"```json\n(.*?)```", WIKI.read_text(encoding="utf-8"), re.S)
    return {json.loads(block)["device"]: block for block in blocks}


def test_the_help_pages_examples_import_and_play() -> None:
    """FR-TUT-010: the examples on the help page are tutorials each app takes; Noether's is
    played here, Cauchy's in its own tests (it plays with the app's views)."""
    examples = wiki_examples()
    assert set(examples) == {"nspire", "classpad"}
    noether = lesson_file.loads(examples["nspire"], "nspire").lessons
    assert N.check_tutorial(noether, played=True) == []
    cauchy = lesson_file.loads(examples["classpad"], "classpad").lessons
    assert C.check_tutorial(cauchy) == []
    with_schema = json.loads(examples["nspire"]) | {"$schema": "https://help.cassim.app/x"}
    assert lesson_file.from_json(with_schema).lessons == noether
