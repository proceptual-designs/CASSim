"""Opening a document that has programs (FR-PROG-001, FR-PROG-002, FR-DOC-003, NFR-SEC-002): what
they had done is there, and none of them is run."""

import asyncio
import json
from types import SimpleNamespace
from typing import Any, cast

import flet as ft
import pytest

from cassim.core import ast
from cassim.core.programs import Runner as ProgramRunner
from cassim.core.session import NOT_RUN
from cassim.core.values import Value
from cassim.device.engine import EngineCore, LocalEngine, RemoteSession, check_op
from cassim.device.keys import Binding
from cassim.device.wizard import Wizard
from cassim.devices.nspire.pages import PAGES
from cassim.devices.nspire.pages.calculator import Calculator, calculator_of
from cassim.devices.nspire.pages.program import program_of
from cassim.devices.nspire.runner import Runner
from cassim.devices.nspire.ui.state import AppState, Mode
from cassim.devices.nspire.ui.views import wizard_dialog
from cassim.doc.document import Document
from cassim.doc.serialize import dumps, loads

PROGRAM = "Define p()=Prgm:Disp 1:x:=7:y:={1/3,0.25}:g(t):=t^2:DelVar gone:EndPrgm"


def enter(state: AppState, *lines: str) -> Calculator:
    page = calculator_of(state.document.current)
    assert page is not None
    for line in lines:
        page.editor.clear()
        page.editor.insert_linear(line)
        state.run(Binding("enter"))
        page.error = None
    return page


def calculator(document: Document, page: int = 0) -> Calculator:
    found = calculator_of(document.problems[0].pages[page])
    assert found is not None
    return found


def answers(page: Calculator) -> list[str]:
    return [entry.result.text for entry in page.history]


@pytest.fixture
def ran(monkeypatch: pytest.MonkeyPatch) -> list[bool]:
    """Whether each program or function run from now on is a function."""
    found: list[bool] = []
    run = ProgramRunner.run

    def spy(self: ProgramRunner, program: ast.Program) -> Value:
        found.append(program.is_function)
        return run(self, program)

    monkeypatch.setattr(ProgramRunner, "run", spy)
    return found


def saved(*lines: str) -> str:
    state = AppState()
    enter(state, *lines)
    return dumps(state.document)


def test_opening_puts_back_what_a_program_did_without_running_it(ran: list[bool]) -> None:
    text = saved("gone:=1", PROGRAM, "p()", "x+1", "ans+1")
    ran.clear()
    document = loads(text, PAGES)
    assert ran == []
    page = calculator(document)
    assert answers(page)[2:] == ["Done", "8", "9"]
    assert page.history[2].result.printed == ("1",)
    session = document.problems[0].session
    assert session.eval("y").text == "{1/3,0.25}"
    assert session.eval("g(3)").text == "9"
    assert not session.is_defined("gone")
    assert dumps(document) == text  # and saves the same again


def test_a_programs_error_is_kept_with_what_it_had_changed(ran: list[bool]) -> None:
    text = saved("Define p()=Prgm:x:=7:x:=1+{1,2}+{1,2,3}:EndPrgm", "p()")
    ran.clear()
    document = loads(text, PAGES)
    page = calculator(document)
    assert ran == []
    assert page.history[1].result.error is not None
    assert page.history[1].result.text.startswith('"Error: ')
    assert document.problems[0].session.eval("x").text == "7"
    assert dumps(document) == text


def test_a_file_that_says_nothing_of_its_programs_does_not_run_them(ran: list[bool]) -> None:
    """A hand-made file, or one whose `ran` is not as CASSim writes it."""
    data = json.loads(saved(PROGRAM, "x:=1:p()", "x"))
    entries = data["problems"][0]["pages"][0]["entries"]
    for damaged in (None, 5, {"text": "Done", "printed": [], "changes": [["x"]]}):
        ran.clear()
        entries[1] = {"nodes": entries[1]["nodes"]}
        if damaged is not None:
            entries[1]["ran"] = damaged
        document = loads(json.dumps(data), PAGES)
        assert ran == []
        assert answers(calculator(document)) == ["Done", NOT_RUN, "x"]


def test_what_a_file_puts_back_cannot_run_a_program(ran: list[bool]) -> None:
    data = json.loads(saved(PROGRAM, "p()"))
    entry = data["problems"][0]["pages"][0]["entries"][1]
    entry["ran"]["changes"] = [["z", "p()"], ["f", "f():=p()"]]
    entry["ran"]["text"] = entry["ran"]["full"] = "p()"
    ran.clear()
    document = loads(json.dumps(data), PAGES)
    assert ran == []
    assert not document.problems[0].session.is_defined("z")


def test_a_function_still_works_when_a_file_is_opened() -> None:
    document = loads(saved("Define f(n)=Func:If n>1:Return n^2:0:EndFunc", "f(3)"), PAGES)
    assert answers(calculator(document)) == ["Done", "9"]


def test_opening_in_the_browser_and_a_cancel_after_it(ran: list[bool]) -> None:
    text = saved(PROGRAM, "p()", "x+1")
    ran.clear()

    async def run() -> tuple[Document, RemoteSession]:
        document = await Runner(LocalEngine()).load(text, PAGES)
        session = document.problems[0].session
        assert isinstance(session, RemoteSession)
        return document, session

    document, session = asyncio.run(run())
    assert ran == []
    assert answers(calculator(document)) == ["Done", "Done", "8"]
    assert calculator(document).history[1].result.printed == ("1",)
    core = EngineCore()
    core.reset({0: [check_op(op) for op in json.loads(json.dumps(session.journal))]})
    assert core.sessions[0].eval("x").text == "7"
    assert ran == []


def with_editor(text: str) -> AppState:
    """A Calculator page, then a Program Editor page after it that has stored `text`."""
    state = AppState()
    state.run_action("add_page", "program")
    state.run_action("notes_text", f"0:{text}")
    state.run_action("program", "store")
    page = program_of(state.document.current)
    assert page is not None
    assert page.message.startswith("Stored")
    return state


def reopened(state: AppState) -> Document:
    return loads(dumps(state.document), PAGES)


SQUARE = "Define f(x)=\nFunc\nx^2\nEndFunc"


def test_a_calculator_page_before_the_editor_finds_its_function() -> None:
    state = with_editor(SQUARE)
    state.document.go(0, 0)
    enter(state, "f(3)")
    document = reopened(state)
    assert answers(calculator(document)) == ["9"]
    assert document.problems[0].session.eval("f(4)").text == "16"


def test_a_change_that_was_not_stored_does_not_lose_what_was() -> None:
    state = with_editor(SQUARE)
    state.run_action("notes_text", f"0:{SQUARE.replace('x^2', 'x^')}")
    document = reopened(state)
    page = program_of(document.problems[0].pages[1])
    assert page is not None
    assert page.title == "*f"
    assert "x^\n" in page.text
    assert document.problems[0].session.eval("f(3)").text == "9"
    assert page.stored == SQUARE


def test_the_definition_in_use_is_the_one_that_was() -> None:
    """An older entry of a Calculator page defines the same name: the editor's had replaced it.
    One entered after the editor's stays."""
    state = AppState()
    enter(state, "f(x):=x+1")
    state.run_action("add_page", "program")
    state.run_action("notes_text", f"0:{SQUARE}")
    state.run_action("program", "store")
    assert reopened(state).problems[0].session.eval("f(3)").text == "9"
    state.document.go(0, 0)
    enter(state, "f(x):=x+2")
    assert reopened(state).problems[0].session.eval("f(3)").text == "5"


def test_run_checks_again_after_a_mistake_is_put_right() -> None:
    state = with_editor(SQUARE)
    state.run_action("notes_text", f"0:{SQUARE.removesuffix('EndFunc')}")
    state.run_action("program", "check")
    state.run_action("notes_text", f"0:{SQUARE}")
    state.run_action("program", "run")
    page = calculator_of(state.document.current)
    assert page is not None
    assert page.editor.linear() == "f()"


def test_a_deleted_program_with_a_remark_can_be_entered_again() -> None:
    text = "Define r(x)=\nFunc\n© twice x\n2*x © or x+x\nEndFunc"
    state = with_editor(text)
    session = state.document.problems[0].session
    (row,) = session.variables()
    state.document.go(0, 0)
    enter(state, "DelVar r")
    assert not session.is_defined("r")
    enter(state, row.source)
    assert session.eval("r(4)").text == "8"


@pytest.mark.parametrize("way", ["cancel", "dismiss"])
def test_closing_a_programs_dialog_redraws_so_that_it_goes_on(way: str) -> None:
    """Computer view: the redraw is what starts the entry's next run in the browser."""
    state, drawn = AppState(mode=Mode.COMPUTER), []
    forms: list[Wizard] = []
    state.show_wizard = forms.append
    page = enter(state, 'Define q()=Prgm:Request "a?",z:Disp 5:EndPrgm', "q()")
    state.prepare()
    assert forms
    host = SimpleNamespace(show_dialog=lambda _: None, pop_dialog=lambda: None)
    dialog = wizard_dialog(cast("ft.Page", host), state, forms[-1], lambda: drawn.append(1))
    if way == "cancel":
        (button,) = [b for b in dialog.actions if cast("ft.TextButton", b).content == "Cancel"]
        cast("Any", button).on_click(None)
    else:
        cast("Any", dialog).on_dismiss()
    assert drawn == [1]
    assert page.question is None
    assert page.history[-1].result.printed == ("5",)
