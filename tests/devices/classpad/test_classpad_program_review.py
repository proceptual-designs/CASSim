# Requirements traced here: FR-PROG-005, FR-PROG-003, NFR-SEC-002, FR-DOC-003
"""Cauchy's programs, as the review of 2026-12-29 found them: what a run leaves in the document,
what an opened document may run, and remarks, strings and `Switch`."""

from __future__ import annotations

import asyncio
import json
from importlib.resources import files

import pytest
from tests.devices.classpad.test_classpad_basic import printed
from tests.devices.classpad.test_classpad_eactivity import calc, results
from tests.devices.classpad.test_classpad_eactivity import opened as eactivity
from tests.devices.classpad.test_classpad_main import started, type_entry
from tests.devices.classpad.test_classpad_program_app import opened, run

from cassim.device.program_text import coloured
from cassim.devices.classpad import document
from cassim.devices.classpad import programs as model
from cassim.devices.classpad.ui.app import ClassPadApp


def reopened(app: ClassPadApp) -> ClassPadApp:
    again = started()
    asyncio.run(again.open_document(document.loads(app.dump_document())))
    return again


def answer(app: ClassPadApp, entry: str) -> str:
    app.show_app("main")
    type_entry(app, entry)
    return app.area.pairs[-1].text


def test_an_opened_eactivity_runs_no_code() -> None:
    app = eactivity(calc('Define f(x)=Python "def f(x): return x+1"'), calc("f(2)"), calc("1+1"))
    text = app.dump_document()
    assert results(app) == ["done", "Not run", "2"]
    again = started()
    asyncio.run(again.open_document(document.loads(text)))
    asyncio.run(again.eact.reload())
    assert results(again) == ["done", "Not run", "2"]
    asyncio.run(again.eact.work_out(0))  # EXE: the person asks for it
    assert results(again) == ["done", "3", "2"]


def test_the_output_follows_an_entry_that_is_changed() -> None:
    app = opened(model.File("p", text="Print a"), model.File("q", text="Print a+1"))
    for entry in ("3⇒a", "p()", "q()"):
        answer(app, entry)
    assert app.program.output.lines == ["3", "4"]
    app.program.output.clear()
    app.editing = 0
    asyncio.run(app._execute("7⇒a", 0))
    assert app.program.output.lines == ["7", "8"]


@pytest.mark.parametrize("text", ['say "hi"', "a\\b", "a\\\\b", 'end\\"'])
def test_a_string_with_a_quote_mark_is_kept(text: str) -> None:
    app = opened(model.File("p", text="InputStr s\nPrint s"))
    app.ask_question = lambda _asks, said, _typed=None: said(text)  # ty: ignore[invalid-assignment]
    answer(app, "p()")
    assert app.program.output.lines == [text]
    shown = answer(app, "s")
    assert shown not in ("s", "")
    assert answer(reopened(app), "s") == shown


@pytest.mark.parametrize("text", ['say "hi"', "a\\\\b"])
def test_a_string_with_a_quote_mark_goes_to_basic_and_back(text: str) -> None:
    code = model.File("p", text=f"print({text!r})\n", language="python")
    basic = code.translated("", 2, [])
    assert isinstance(basic, model.File)
    app = opened(basic)
    run(app)
    assert app.program.output.lines == [text]


def test_what_the_loader_ran_is_in_the_document() -> None:
    app = opened(model.File("p", text="Define g(x)=x+1\nDelVar w\n5⇒v"))
    answer(app, "9⇒w")
    run(app)
    again = reopened(app)
    assert [answer(again, each) for each in ("g(1)", "w", "v")] == ["2", "w", "5"]
    assert "made" in json.loads(again.dump_document())
    assert answer(reopened(again), "g(1)") == "2"


def test_what_a_failed_program_stored_is_in_the_document() -> None:
    app = opened(model.File("p", text="5⇒w\nIf q=1\nThen\nPrint 1\nIfEnd"))
    app.show_app("main")
    type_entry(app, "p()")
    assert not app.area.pairs
    app._set_entry("", field=app.entry)
    assert answer(app, "w") == "5"
    assert answer(reopened(app), "w") == "5"


def test_the_loader_leaves_mains_ans_alone() -> None:
    app = opened(model.File("p", text="Return 7"))
    answer(app, "100")
    run(app)
    assert answer(app, "ans+1") == "101"


def test_a_program_that_deletes_another_takes_its_file_away() -> None:
    app = opened(model.File("q", text="Print 1"), model.File("p", text="DelVar q"))
    app.program.programs.chosen = "p"
    run(app)
    assert set(app.program.programs.files) == {"p"}
    assert set(reopened(app).program.programs.files) == {"p"}


def test_switch_works_its_subject_out_once() -> None:
    cases = "\n".join(f"Case {n}\nPrint {n}\nBreak" for n in (1, 2, 3))
    text = f"For 1⇒k To 40\nSwitch rand(1,3)\n{cases}\nDefault\nPrint 0\nSwitchEnd\nNext"
    assert set(printed(text)) == {"1", "2", "3"}


def test_back_closes_the_trace_first() -> None:
    app = opened(model.File("p", text="Print 1"))
    app.program.run(traced=True)
    app.page.run_tasks()  # ty: ignore[missing-attribute]
    assert app.tracing is not None
    keyboard = app.keyboard_panel.visible
    assert app.close_topmost()
    assert app.tracing is None
    assert app.keyboard_panel.visible is keyboard


def test_the_programs_challenge_asks_for_a_name_that_can_be_used() -> None:
    raw = files("cassim.devices.classpad").joinpath("lessons.json").read_text(encoding="utf-8")
    asked = [
        word
        for name in ("Write a program ",)
        for part in raw.split(name)[1:]
        if (word := part.split()[0]).isidentifier() and part.split()[1] == "that"
    ]
    assert asked == ["fact6"]
    assert model.name_problem(asked[0]) is None


@pytest.mark.parametrize(
    ("line", "remark"),
    [
        ("dSolve(y'=x,x,y)⇒s", ""),
        ("y''+y=0", ""),
        ("5°3'20\"+1", ""),
        ("Print 1'show one", "'show one"),
        ("Print (1)'show 'one", "'show 'one"),
        ("Print \"it's\" 'x", "'x"),
        ("'all of it", "'all of it"),
    ],
)
def test_a_remark_is_told_from_a_prime(line: str, remark: str) -> None:
    assert "".join(part for part, kind in coloured(line, model.WORDS) if kind == "comment") == (
        remark
    )


def test_a_remark_needs_no_space_before_it() -> None:
    assert printed("Print 1'show one\nPrint (2)'two") == ["1", "2"]


def test_a_derivative_makes_no_comment_in_code() -> None:
    notes: list[str] = []
    found = model.File("p", text="dSolve(y'=x,x,y)⇒s").translated("python", 2, notes)
    assert isinstance(found, model.Mistake) or "#" not in found.text


@pytest.mark.parametrize("language", [[], {}, 3, None])
def test_a_damaged_language_leaves_out_its_file_only(language: object) -> None:
    good = {"name": "q", "kind": "normal", "given": "", "text": "1"}
    bad = {**good, "name": "p", "language": language}
    assert set(model.Programs.from_dict({"files": [bad, good]}).files) == {"q"}
