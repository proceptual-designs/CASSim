# Requirements traced here: FR-PROG-005, FR-PROG-004, FR-DOC-003
"""The Program application as the ClassPad has it (check 8, 2026-12-30)."""

from __future__ import annotations

import asyncio
from typing import Any

import flet as ft
import pytest
from tests.devices.classpad.test_classpad_main import started, type_entry
from tests.devices.classpad.test_classpad_program_app import opened, run, said

from cassim.core.results import Question
from cassim.core.settings import Angle, Calc
from cassim.devices.classpad import document
from cassim.devices.classpad import programs as model


@pytest.mark.parametrize(
    ("typed", "kept"),
    [
        ("3=>p", "3⇒p"),
        ("For 1=>k To 3\nNext", "For 1⇒k To 3\nNext"),
        ('Print "a=>b"\n1=>c', 'Print "a=>b"\n1⇒c'),
        ("'x=>y\nPrint 1", "'x=>y\nPrint 1"),
    ],
)
def test_the_keyboards_arrow_is_written_as_the_store_key(typed: str, kept: str) -> None:
    """CR3: `=>` is refused there, and a computer has no key for `⇒`."""
    assert model.File("p", text=typed).tidied().text == kept


def test_saving_writes_the_store_key_in_the_editor() -> None:
    app = opened()
    app.program._edit(model.File("p"))
    editor = app.program.programs.editor
    assert editor is not None
    editor.show("3=>p\nPrint p", 12)
    assert asyncio.run(app.program.keep(editor.now))
    assert editor.text == "3⇒p\nPrint p"
    assert not editor.changed


@pytest.mark.parametrize(
    ("text", "warned"),
    [
        ("Return 5\nPrint 9", True),
        ("If x>0\nThen\nReturn 1\nIfEnd\nReturn 2", True),
        ("For 1⇒k To 3\nReturn k\nNext", True),
        ("Return 5", False),
        ("Return 5\nReturn\nPrint 9", False),
        ("If x>0\nThen\nReturn 1\nElse\nReturn 2\nIfEnd", False),
        ("If x>0\nThen\nReturn 1\nReturn\nIfEnd\nReturn 2", False),
        ("Switch x\nCase 1\nReturn 1\nBreak\nDefault\nReturn 2\nSwitchEnd", False),
        ("Switch x\nCase 1\nReturn 1\nDefault\nReturn 2\nSwitchEnd", True),
        ("Return\nPrint 9", False),
    ],
)
def test_a_return_that_runs_on_has_a_warning(text: str, warned: bool) -> None:
    """CR16: `Return 5` sets the value and the lines after it still run."""
    file = model.File("p", text=text)
    assert file.mistake() is None
    assert (file.warning() is not None) == warned


def test_the_warning_does_not_stop_it_being_saved() -> None:
    app = opened(model.File("p", text="Return 5\nPrint 9"))
    title, words, *_ = said(app)[-1]
    assert "warning" in title
    assert "Return 5 sets" in words
    assert "p" in app.program.programs.files


def test_the_settings_stay_as_a_program_leaves_them() -> None:
    """CR25: Main's status bar has Decimal and Deg after it, and so has the document."""
    app = opened(model.File("p", text="SetDecimal\nSetDegree"))
    run(app)
    settings = app.calculator.settings
    assert (settings.calc, settings.angle) == (Calc.APPROXIMATE, Angle.DEGREE)
    app.show_app("main")
    type_entry(app, "sin(30)")
    assert app.area.pairs[-1].text == "0.5"
    again = started()
    asyncio.run(again.open_document(document.loads(app.dump_document())))
    assert again.calculator.settings.angle is Angle.DEGREE


def test_an_entry_in_main_that_runs_one_changes_them_too() -> None:
    app = opened(model.File("p", text="SetDegree"))
    app.show_app("main")
    type_entry(app, "p()")
    assert app.calculator.settings.angle is Angle.DEGREE


def test_cancel_is_break_and_leaves_the_loader_open() -> None:
    """CR8, CR18. The ClassPad then opens the editor at the line; nothing is wrong with it, so
    Cauchy stays where it is."""
    app = opened(model.File("p", text="Input m\nPrint m"))
    window = app.program.window
    run(app, None)
    assert said(app)[-1][:2] == ("ERROR!", "Break")
    page: Any = app.page
    if page.dialogs and page.dialogs[-1].on_dismiss is not None:
        page.dialogs[-1].on_dismiss(None)
    assert app.program.window == window


def test_ok_does_nothing_on_an_empty_input() -> None:
    """CR18."""
    app = opened()
    app.device = False
    answers: list[str | None] = []
    app.ask_question(Question("m?", needs_answer=True), answers.append)
    dialog = app.question_dialog
    assert dialog is not None
    content: Any = dialog.content
    entry = next(each for each in content.controls if isinstance(each, ft.TextField))
    ok: Any = dialog.actions[1]
    ok.on_click(None)
    assert answers == []
    assert app.question_dialog is dialog
    entry.value = "5"
    ok.on_click(None)
    assert answers == ["5"]


@pytest.mark.parametrize("name", ["z3", "z16"])
def test_names_the_calculator_keeps(name: str) -> None:
    """CR0."""
    assert model.name_problem(name) is not None
