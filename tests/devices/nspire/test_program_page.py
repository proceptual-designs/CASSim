# Requirements traced here: FR-PROG-002, FR-DOC-003
"""The Program Editor page (FR-PROG-002, SDD-09 section 6)."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any, cast

import flet as ft
import pytest
from tests.devices.nspire.test_splitter_drag import handheld_app

from cassim.app.theme import THEMES
from cassim.core.session import Session
from cassim.device.engine import EngineCore, RemoteSession
from cassim.devices.nspire.document import PageKind, loads
from cassim.devices.nspire.pages.calculator import calculator_on
from cassim.devices.nspire.pages.program import ProgramPage, find_wizard, listing, program_of
from cassim.devices.nspire.ui.program_view import ProgramView
from cassim.devices.nspire.ui.state import AppState, Mode
from cassim.devices.nspire.ui.views import CalculatorView
from cassim.doc.serialize import dumps

STEPS = """Define steps(n)=
Prgm
Local k
For k,1,n
  Disp k^2
EndFor
EndPrgm"""


def editor(state: AppState) -> ProgramPage:
    page = program_of(state.document.current)
    assert page is not None
    return page


def app() -> AppState:
    """An app that can show a dialog."""
    state = AppState()
    state.show_wizard = lambda _: None
    return state


def new(name: str = "steps", kind: str = "Prgm") -> AppState:
    state = app()
    state.run_action("add_page", "program")
    assert state.form is not None
    assert state.form.title == "New program"
    assert state.finish_form({"name": name, "kind": kind, "library": "none"}) == []
    return state


def value(state: AppState, line: str) -> str:
    return state.document.problems[0].session.eval(line).text


def test_new_asks_for_a_name_and_starts_the_definition() -> None:
    page = editor(new())
    assert page.text == "Define steps()=\nPrgm\n\nEndPrgm"
    assert page.text[: page.start].endswith("Prgm\n")
    page = editor(new("area", "Func"))
    assert page.text == "Define area()=\nFunc\n\nEndFunc"
    assert page.text[: page.start] == "Define area("  # a function has a parameter


@pytest.mark.parametrize("name", ["", "2x", "sin", "a b"])
def test_a_name_that_will_not_do_is_refused(name: str) -> None:
    state = app()
    state.run_action("add_page", "program")
    assert state.finish_form({"name": name, "kind": "Prgm", "library": "none"})


def test_cancel_leaves_a_page_to_type_a_definition_on() -> None:
    state = app()
    state.run_action("add_page", "program")
    state.close_form()
    assert editor(state).text == ""
    state.key_event("2")
    assert editor(state).text == "2"
    assert state.form is None


def test_check_and_store_puts_the_program_in_the_problem() -> None:
    state = new()
    state.run_action("box_text", STEPS)
    page = editor(state)
    assert page.title == "*steps"
    state.key_event("b", ctrl=True)
    assert page.message == "Stored steps"
    assert page.title == "steps"
    result = state.document.problems[0].session.eval("steps(3)")
    assert result.printed == ("1", "4", "9")


def test_a_mistake_is_named_with_its_line_and_has_the_cursor() -> None:
    state = new()
    state.run_action("box_text", "" + STEPS.replace("For k,1,n", "For k,1,)"))
    state.run_action("program", "store")
    page = editor(state)
    assert page.message.startswith("Line 4: ")
    assert page.text.count("\n", 0, page.start) == 3
    assert not state.document.problems[0].session.is_defined("steps")


def test_check_alone_stores_nothing() -> None:
    state = new()
    state.run_action("box_text", STEPS)
    state.run_action("program", "check")
    assert editor(state).message == "No mistakes found"
    assert not state.document.problems[0].session.is_defined("steps")


def test_a_page_holds_one_definition() -> None:
    state = new()
    state.run_action("box_text", "2+3")
    state.run_action("program", "store")
    assert "one definition" in editor(state).message


def test_a_menu_statement_goes_in_over_its_lines() -> None:
    state = new()
    state.run_action("insert_linear", "While ▮\n\nEndWhile")
    page = editor(state)
    assert page.text == "Define steps()=\nPrgm\nWhile \n\nEndWhile\nEndPrgm"
    assert page.text[: page.start].endswith("While ")


def test_the_menu_has_the_statements_and_the_device_places() -> None:
    state = new()
    state.key_event("F2")
    assert state.menu is not None
    labels = [row.label for row in state.menu.view().rows]
    assert labels[1] == "Check syntax & store"
    assert labels[3:6] == ["Control", "Transfer", "I/O"]


def test_open_shows_a_stored_function_on_a_page_of_its_own() -> None:
    state = app()
    session = state.document.problems[0].session
    session.eval("Define f(x)=Func:If x<0 Then:Return -x:Else:Return x:EndIf:EndFunc")
    state.run_action("program", "choose")
    assert state.form is not None
    assert state.finish_form({"name": "f"}) == []
    page = editor(state)
    assert page.title == "f"
    assert page.text.splitlines() == [
        "Define f(x)=",
        "Func",
        "If x<0 Then",
        "Return -x",
        "Else",
        "Return x",
        "EndIf",
        "EndFunc",
    ]
    state.run_action("program", "store")
    assert page.message == "Stored f"
    assert value(state, "f(-3)") == "3"


def test_the_context_menu_is_the_devices() -> None:
    """Emulator run 14, R14-CD14: Cut, Copy and Delete are greyed with nothing selected."""
    state = new()
    page = editor(state)
    state.run_action("context_menu")
    assert state.menu is not None
    items = state.menu.root.items
    assert [(item.key, item.label) for item in items] == [
        ("1", "Cut"),
        ("2", "Copy"),
        ("3", "Paste"),
        ("4", "Delete"),
        ("5", "Check syntax & store"),
        ("6", "Check syntax"),
        ("7", "Select variable"),
        ("8", "Symbols…"),
        ("9", "Math templates…"),
    ]
    greyed = [item.label for item in items if not item.enabled]
    assert greyed == ["Cut", "Copy", "Delete", "Math templates…"]  # the page is plain text
    state.run_action("insert", "5")
    assert state.menu is None
    assert page.message == "Stored steps"
    page.caret("0,7")
    state.run_action("context_menu")
    state.run_action("insert", "1")  # Cut
    assert page.text.startswith("steps()=")
    assert state.document.clipboard.text == "Define "


def test_a_right_click_opens_the_context_menu() -> None:
    """The view hears it from Flet's own menu, which has no items to show."""
    said: list[tuple[str, str]] = []
    view = ProgramView(THEMES["Dark"], lambda *action: said.append(action), lambda: 1.0)
    view.refresh(editor(new()))
    row = cast(Any, view.column.controls[1])
    menu = row.controls[0].content
    assert isinstance(menu, ft.ContextMenu)
    assert not menu.secondary_items
    assert menu.on_dismiss is not None
    cast(Any, menu.on_dismiss)(None)
    assert said == [("context_menu", "")]
    assert view.box.mouse_cursor is ft.MouseCursor.CONTEXT_MENU


def test_open_with_nothing_to_open_says_so() -> None:
    state = app()
    state.run_action("program", "choose")
    assert state.form is not None
    state.finish_form({})
    assert len(state.document.sorter()) == 1


@pytest.mark.parametrize(
    "body",
    [
        "Prgm:For k,1,9,2:Disp k:EndFor:EndPrgm",
        "Prgm:Loop:Exit:EndLoop:While n>0:n-1→n:EndWhile:EndPrgm",
        "Prgm:Try:Disp 1/n:Else:ClrErr:EndTry:EndPrgm",
        "Func:If n>1:Return 1:If n=0 Then:Return 2:ElseIf n<0 Then:Return 3:EndIf:n:EndFunc",
        "Prgm:Lbl a:Goto a:EndPrgm",
        "n^2+1",
    ],
)
def test_a_listing_reads_back_as_the_same_definition(body: str) -> None:
    first, second = Session(), Session()
    assert first.eval(f"Define g(n)={body}").error is None
    (row,) = first.variables()
    text = listing(row.source)
    assert second.eval(text).error is None
    assert listing(second.variables()[0].source) == text


def test_the_page_is_saved_and_a_stored_program_works_again() -> None:
    state = new()
    state.run_action("box_text", STEPS)
    state.run_action("program", "store")
    document = loads(dumps(state.document))
    assert document.current.kind is PageKind.PROGRAM
    page = program_of(document.current)
    assert page is not None
    assert (page.text, page.name, page.title) == (STEPS, "steps", "steps")
    printed = document.problems[0].session.eval("steps(2)").printed
    assert printed == ("1", "4")


def test_a_page_that_was_not_stored_stays_so_when_loaded() -> None:
    state = new()
    state.run_action("box_text", STEPS)
    document = loads(dumps(state.document))
    assert not document.problems[0].session.is_defined("steps")


def test_run_stores_it_and_types_its_name_on_a_calculator_page() -> None:
    state = new()
    state.run_action("box_text", STEPS)
    state.key_event("r", ctrl=True)
    assert state.document.current.kind is PageKind.CALCULATOR
    state.key_event("2")
    state.key_event("Enter")
    calculator = calculator_on(state.document.current)
    assert calculator.history[-1].text == "steps(2)"
    assert calculator.history[-1].result.printed == ("1", "4")


def test_run_stays_on_the_page_when_there_is_a_mistake() -> None:
    state = new()
    state.run_action("box_text", "Define steps(n)=\nPrgm\nFor k")
    state.key_event("r", ctrl=True)
    assert editor(state).message.startswith("Line 3: ")


def test_find_selects_the_next_one_and_goes_round() -> None:
    state = new()
    state.run_action("box_text", STEPS)
    page = editor(state)
    page.start = page.end = 0
    found = []
    for _ in range(3):
        state.key_event("f", ctrl=True)
        assert state.form is not None
        assert state.finish_form({"text": "FOR"}) == []
        assert page.text[page.start : page.end].casefold() == "for"
        found.append(page.message)
    assert found == ["Line 4", "Line 6", "Line 4"]
    assert find_wizard(page).fields[0].default == "FOR"
    state.run_action("program", "find:a:b")
    assert page.message == "“a:b” is not here"


def test_go_to_line_puts_the_cursor_at_its_start() -> None:
    state = new()
    state.run_action("box_text", STEPS)
    state.key_event("g", ctrl=True)
    assert state.form is not None
    assert state.finish_form({"line": "8"})  # there are seven
    assert state.finish_form({"line": "5"}) == []
    page = editor(state)
    assert page.text[page.start :].startswith("  Disp k^2")
    assert page.message == "Line 5"


def test_in_the_browser_the_engine_answers_later() -> None:
    remote, engine = RemoteSession(0), EngineCore()
    page = ProgramPage(remote)
    page.typed(STEPS)
    page.check(store=True)
    assert page.message == "Storing…"
    page.typed(f"0:{STEPS}\n")  # typed on meanwhile: that is not stored
    sent = remote.take()
    remote.accept(sent, engine.apply(0, sent))
    page.take_replies()
    assert (page.message, page.title) == ("Stored steps", "*steps")
    assert [row.name for row in remote.variables()] == ["steps"]


def test_a_locked_name_is_not_stored_to() -> None:
    state = new()
    session = state.document.problems[0].session
    session.eval("steps(n):=n")
    session.eval("Lock steps")
    state.run_action("box_text", STEPS)
    state.run_action("program", "store")
    assert not editor(state).message.startswith("Stored")
    assert editor(state).title == "*steps"


def test_the_view_shows_the_name_the_message_and_the_text() -> None:
    state = new()
    state.run_action("box_text", STEPS)
    view = CalculatorView(state)
    view.refresh()
    assert view.program_view.heading.value == "*steps"
    state.run_action("program", "store")
    view.refresh()
    assert (view.program_view.heading.value, view.program_view.message.value) == (
        "steps",
        "Stored steps",
    )
    assert view.program_view.box.value == STEPS
    assert view.program_view.box.multiline


def test_a_dialog_or_a_menu_over_the_page_has_what_is_typed() -> None:
    """The text box keeps the keyboard under them: the 2 typed for Go to line went into the
    program (seen in a browser, 2026-12-26)."""
    app, _ = handheld_app()
    state = app.state
    state.mode = Mode.TABLET
    state.run_action("add_page", "program")
    assert state.finish_form({"name": "steps", "kind": "Prgm", "library": "none"}) == []
    state.close_form()
    state.run_action("box_text", STEPS)
    state.run_action("box_focus", "1")
    view = CalculatorView(state)

    def press(key: str, *, ctrl: bool = False) -> bool:
        """Press a key; whether the text box is then one that can be typed in."""
        event = SimpleNamespace(key=key, shift=False, ctrl=ctrl, alt=False, meta=False)
        asyncio.run(app.on_key(cast("Any", event)))
        view.refresh()
        return not view.program_view.box.read_only

    assert not press("G", ctrl=True)
    assert state.screen_form is not None
    press("5")
    assert press("Enter")
    assert editor(state).message == "Line 5"
    assert not press("F2")
    press("1")  # Actions
    press("6")  # Go to line…
    assert state.screen_form is not None
    assert editor(state).text == STEPS


def test_the_text_is_in_colour_over_the_box_and_is_left_as_typed() -> None:
    page = editor(new("f", "Prgm"))
    text = "Define f()=\nPrgm\nLoop\nExit\nEndLoop\nEndPrgm"
    page.show(text)
    view = ProgramView(THEMES["Dark"], lambda *_: None, lambda: 1.0)
    view.refresh(page)
    first = list(view.over.controls)
    assert len(first) == 6
    assert view.box.value == page.text == text
    padding = view.box.content_padding
    assert isinstance(padding, ft.Padding)
    assert padding.left == view.lines.left > 0
    view._typed(text.replace("Exit", "Exit2"))
    now = view.over.controls
    assert [a is b for a, b in zip(first, now, strict=True)] == [
        True,
        True,
        True,
        False,
        True,
        True,
    ]


def test_what_is_typed_shows_before_its_colour_does() -> None:
    page = editor(new("f", "Prgm"))
    view = ProgramView(THEMES["Dark"], lambda *_: None, lambda: 1.0)
    view.refresh(page)
    style = view.box.text_style
    assert style is not None
    assert style.color == THEMES["Dark"].menu_disabled
