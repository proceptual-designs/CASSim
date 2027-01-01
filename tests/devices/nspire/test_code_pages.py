# Requirements traced here: FR-RUN-011, FR-PY-001, FR-PROG-002, NFR-SEC-002
"""Pages of pseudocode and Python in the Program Editor (SDD-19 part 4)."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import flet as ft
import pytest

from cassim.app.code_text import LINE_HEIGHT
from cassim.app.program_view import ProgramView
from cassim.app.theme import THEMES
from cassim.core.builtin_names import is_function_name
from cassim.device.code_text import definitions
from cassim.device.code_typing import (
    BLOCKS,
    PYTHON_KEYS,
    indented,
    new_line,
    next_indent,
    reindented,
)
from cassim.device.editor import MARK
from cassim.device.engine import EngineCore, RemoteSession
from cassim.device.keys import Binding
from cassim.devices.nspire.document import PageKind, loads
from cassim.devices.nspire.menus import RECALL_DEFINITION, MenuItem
from cassim.devices.nspire.pages.calculator import calculator_on
from cassim.devices.nspire.pages.program import (
    ProgramPage,
    program_menu,
    program_of,
)
from cassim.devices.nspire.ui.state import RETURN, AppState, System
from cassim.doc.document import Document
from cassim.doc.serialize import dumps

AREA = "def area(r):\n    return pi * r**2\n\ndef twice(x):\n    return 2 * x\n"
ADDING = "total = 0\nfor k in range(4):\n    total = total + k\nprint(total)\n"


def new(name: str = "area", kind: str = "Func", language: str = "python") -> AppState:
    state = AppState()
    state.show_wizard = lambda _: None
    state.run_action("add_page", "program")
    values = {"name": name, "kind": kind, "language": language, "library": "none"}
    assert state.finish_form(values) == []
    return state


def editor(state: AppState) -> ProgramPage:
    page = program_of(state.document.current)
    assert page is not None
    return page


def stored(source: str, name: str = "area", language: str = "python") -> AppState:
    state = new(name, language=language)
    state.run_action("box_text", source)
    state.run_action("program", "store")
    assert editor(state).message.startswith("Stored "), editor(state).message
    return state


def value(state: AppState, line: str) -> str:
    return state.document.problems[0].session.eval(line).text


def test_new_starts_a_function_in_the_language_chosen() -> None:
    page = editor(new())
    assert page.text == "def area():\n  return "
    assert page.text[: page.start] == "def area("
    page = editor(new(language="pseudocode"))
    assert page.text == "define area()\n  return "
    assert editor(new("adding", "Prgm")).text == ""
    assert editor(new(language="")).text.startswith("Define area()=")


def test_check_and_store_puts_every_function_in_the_problem() -> None:
    state = stored(AREA)
    page = editor(state)
    assert (page.message, page.title) == ("Stored area, twice", "area")
    assert value(state, "area(t)") == "π*t^2"
    assert value(state, "twice(area(2))") == "8*π"


def test_a_mistake_has_its_line_and_the_cursor() -> None:
    state = new()
    state.run_action("box_text", "def area(r):\n    return r**\n")
    state.run_action("program", "store")
    page = editor(state)
    assert page.message.startswith("Line 2: ")
    assert page.text.count("\n", 0, page.start) == 1
    assert not state.document.problems[0].session.is_defined("area")


def test_run_types_the_function_or_the_program() -> None:
    state = stored(AREA)
    state.key_event("r", ctrl=True)
    state.key_event("3")
    state.key_event("Enter")
    assert calculator_on(state.document.current).history[-1].text == "area(3)"
    state = new("adding", "Prgm")
    state.run_action("box_text", ADDING)
    state.key_event("r", ctrl=True)
    state.key_event("Enter")
    last = calculator_on(state.document.current).history[-1]
    assert (last.text, last.result.printed) == ("adding()", ("6",))
    assert value(state, "total") == "6"


def test_the_page_is_named_for_its_functions_and_keeps_a_programs_name() -> None:
    state = stored("def region(r):\n    return r\n")
    assert editor(state).title == "region"
    state.run_action("box_text", "def region(r):\n    return r\nprint(region(2))\n")
    state.run_action("program", "store")
    assert editor(state).message == "Stored region, region_run"
    assert editor(state).runs == "region_run"


@pytest.mark.parametrize("source", [AREA, AREA + "print(area(1))\n"])
def test_the_page_is_saved_and_runs_nothing_when_opened(source: str) -> None:
    state = stored(source)
    state.key_event("r", ctrl=True)
    state.key_event("Escape")
    document = loads(dumps(state.document))
    page = next(p for p in map(program_of, document.problems[0].pages) if p is not None)
    assert (page.text, page.language, page.is_current) == (source, "python", True)
    session = document.problems[0].session
    assert "has not run" in (session.eval("area(2)").error or "")  # not by a key, so asleep


def test_an_entry_wakes_the_code_of_a_document_that_was_opened() -> None:
    state = stored(AREA)
    state.key_event("r", ctrl=True)
    state.key_event("2")
    state.key_event("Enter")
    opened = AppState()
    opened.document = loads(dumps(state.document))
    calculator = calculator_on(opened.document.current)
    assert calculator.history[-1].result.text == "4*π"  # kept with the entry
    session = opened.document.problems[0].session
    assert "has not run" in (session.eval("twice(4)").error or "")
    opened.key_event("1")
    opened.key_event("Enter")
    assert value(opened, "twice(4)") == "8"


def test_recall_definition_does_not_offer_a_page_of_code() -> None:
    state = stored(AREA)
    value(state, "Define g(x)=x")
    state.run_action("add_page", "calculator")
    menu = state._with_definitions(MenuItem("Menu", items=(MenuItem(RECALL_DEFINITION),)))
    assert [item.arg for item in menu.items[0].items] == ["Define g(x)=x"]


def test_open_shows_the_whole_page_a_function_came_from() -> None:
    state = stored(AREA + "print(area(1))\n", "page")
    state.run_action("program", "open:twice")
    page = editor(state)
    assert state.document.current.kind is PageKind.PROGRAM
    assert (page.language, page.name) == ("python", "page")
    assert page.text == AREA + "print(area(1))\n"
    page.check(store=True)
    assert page.message == "Stored area, twice, page"


def test_in_the_browser_the_engine_answers_later() -> None:
    remote, engine = RemoteSession(0), EngineCore()
    page = ProgramPage(remote, language="python", name="area")
    page.typed(AREA)
    page.check(store=True)
    sent = remote.take()
    remote.accept(sent, engine.apply(0, sent))
    page.take_replies()
    assert (page.message, page.title) == ("Stored area, twice", "area")
    assert page.is_current


def test_enter_goes_as_far_in_as_the_block_needs() -> None:
    assert next_indent("def f(x):", "python") == "  "
    assert next_indent("def f(x):", "python", 4) == "    "
    assert next_indent("    y = 1", "python") == "    "
    assert next_indent("x = 1", "python") == ""
    assert next_indent("  if x > 0 then", "pseudocode") == "    "
    before = "def f(x):\n    if x:"
    assert new_line(before, before + "\n") == 2
    assert new_line(before, before + "\nre") == 2  # typed fast
    assert new_line("a\nb", "a\n\nb") == 1
    assert new_line("a", "ab") is None
    assert new_line("a", "a\nb = 1\nc = 2") is None  # pasted
    assert new_line("a\nb", "a") is None
    state = new("p", "Prgm")
    for key in ("if x:", "\n"):
        editor(state).replace(key) if key != "\n" else state.key_event("Enter")
    assert editor(state).text == "if x:\n  "


def test_the_menu_sets_how_far_in_a_block_goes() -> None:
    """Two spaces unless one chooses four (Simon, 2026-12-29); it is kept for every page."""
    state, kept = new("p", "Prgm"), []
    state.save_system = lambda: kept.append(System.loads(state.system.dumps()).code_indent)

    def marked() -> list[str]:
        items = program_menu("python", state.system.code_indent).items[-2].items
        return [item.label for item in items if item.mark]

    assert marked() == ["2 spaces"]
    state.run_action("program", "indent:4")
    assert (marked(), kept) == (["4 spaces"], [4])
    editor(state).replace("if x:")
    state.key_event("Enter")
    assert editor(state).text == "if x:\n    "
    assert System.loads('{"code_indent": 3}').code_indent == 2


def test_code_is_put_to_another_indent() -> None:
    assert reindented("def f(x):\n    if x:\n        y\n\n    z", 2) == (
        "def f(x):\n  if x:\n    y\n\n  z"
    )


def test_a_page_is_put_in_another_language_and_what_it_stored_stays() -> None:
    """Simon, 2026-12-29: as the Pseudocode & Python app translates, with TI-Basic too."""
    state = stored("def area(r):\n  return pi * r**2\n")
    page = editor(state)
    state.run_action("program", "language:")
    assert (page.language, page.stored_in) == ("", "python")
    assert page.text == "Define area(r)=\nFunc\nReturn π*r^2\nEndFunc"
    assert (page.title, page.message) == ("*area", "TI-Basic. Ctrl+B stores it")
    assert page.is_current  # the Python is still what runs
    again = editor_of(loads(dumps(state.document)))
    assert (again.language, again.stored_in, again.is_current) == ("", "python", True)
    state.run_action("program", "store")
    assert (page.message, page.stored_in, page.is_current) == ("Stored area", "", True)
    assert value(state, "area(t)") == "π*t^2"
    state.run_action("program", "language:pseudocode")
    assert page.text == "define area(r)\n  return π × r²\nend\n"


def editor_of(document: Document) -> ProgramPage:
    page = program_of(document.current)
    assert page is not None
    return page


def test_a_page_that_cannot_be_translated_says_why_and_stays() -> None:
    state = stored(AREA)
    page = editor(state)
    state.run_action("program", "language:")
    assert (page.language, page.text) == ("python", AREA)
    assert "area, twice" in page.message
    state = new("steps", "Prgm", "")
    told: list[str] = []
    state.on_untranslated = told.append
    editor(state).show("Define steps()=\nPrgm\nTry\na:=1\nElse\nEndTry\nEndPrgm")
    state.run_action("program", "language:python")
    page = editor(state)
    assert told == [page.message]  # and in a dialog, with links to the help pages
    assert page.message == "Line 3: not written in Python: Try has no equal in pseudocode"
    assert (page.language, page.text[: page.start].count("\n")) == ("", 2)


def test_the_language_menu_marks_the_pages_own_and_greys_code_that_is_off() -> None:
    items = program_menu("").items[-1].items
    assert [(item.label, item.mark) for item in items] == [
        ("TI-Basic", "●"),
        ("Pseudocode", ""),
        ("Python", ""),
    ]
    assert [item.enabled for item in program_menu("", code=False).items[-1].items] == [
        True,
        False,
        False,
    ]


def test_an_empty_pages_hint_is_words_and_not_code() -> None:
    """`print(1 + 1)` there looked like a line that could not be deleted (Simon, 2026-12-29)."""
    view = ProgramView(THEMES["Dark"], lambda *_: None, lambda: 1.0)
    view.refresh(editor(new("steps", "Prgm")))
    assert view.box.value == ""
    assert view.box.hint_text == "Type your program here"
    assert view.box.hint_style is not None
    assert view.box.hint_style.italic


def test_a_block_goes_in_as_far_as_its_line() -> None:
    state = new("p", "Prgm")
    editor(state).replace("def f(x):\n  ")
    state.run_action("insert_linear", dict(BLOCKS["python"])["If and else"])
    page = editor(state)
    assert page.text == "def f(x):\n  if :\n    \n  else:\n    "
    assert page.text[: page.start].endswith("if ")


@pytest.mark.parametrize("language", ["python", "pseudocode"])
def test_every_block_in_the_menu_reads(language: str) -> None:
    fill = {"Function": "f"} | dict.fromkeys(("Print", "Return", "Input", "Wait for a key"), "x")
    inside = "        x = 1" if language == "python" else "        x ← 1"
    for label, text in BLOCKS[language]:
        block = text.replace("\t", "    ").replace(
            MARK, fill.get(label, "3" if label == "For each number" else "x > 1")
        )
        lines = [line if line.strip() else inside for line in block.split("\n")]
        if label == "Function":
            source = block + "1\n"
        else:
            body = "\n".join("    " + line if line != inside else line for line in lines)
            source = f"{'def g(x):' if language == 'python' else 'define g(x)'}\n{body}\n"
        assert definitions(language, source, "p", is_function_name), label
    assert [item.label for item in program_menu(language).items][-2:] == ["Indent", "Language"]


def test_the_calculators_keys_put_in_what_python_has() -> None:
    state = new("p", "Prgm")
    for typed in ("y", "→", "√(", "4", ")", "^", "2"):
        editor(state).perform(_insert(typed))
    assert editor(state).text == "y = sqrt(4)**2"
    for spelling in PYTHON_KEYS.values():
        assert spelling.isascii()


@pytest.mark.parametrize(
    ("keys", "text"),
    [("x==0", "x == 0"), ("x+=1", "x += 1"), ("x<=1", "x <= 1"), ("x//=2", "x //= 2"),
     ("x·=2", "x *= 2"), ("x^=2", "x **= 2"), ("x=2", "x = 2"), ("x>==", "x >=  = ")],
)  # fmt: skip
def test_equals_after_a_sign_makes_one_sign_with_it(keys: str, text: str) -> None:
    """FR-XLT-002: the keypad's = puts in ` = `, so pressed twice it gave ` =  = `."""
    state = new("p", "Prgm")
    for key in keys:
        editor(state).perform(_insert(key))
    assert editor(state).text == text


def test_a_change_by_the_keypad_takes_the_last_checks_message_away() -> None:
    """FR-XLT-002: `Stored tot` stayed over a page that had been changed (Pixel 6)."""
    page = editor(stored(AREA))
    assert page.message
    page.perform(_insert("x"))
    assert page.message == ""


def test_the_arrows_move_between_the_lines() -> None:
    """FR-XLT-002: ▲ and ▼ did nothing on a page of code (Pixel 6)."""
    page = editor(new("p", "Prgm"))
    page.show("x = 10\ny\nprint(x)", 5)
    places = []
    for key in ("down", "down", "down", "up", "up", "up"):
        page.perform(Binding(key))
        places.append(page.text[: page.start].replace("\n", "/"))
    assert places == ["x = 10/y", "x = 10/y/p", "x = 10/y/print(x)", "x = 10/y", "x", ""]


def test_the_return_key_starts_a_line_and_ctrl_a_selects_the_program() -> None:
    """FR-XLT-002: the keypad's ⏎ and ctrl then a did nothing on a program (Pixel 6)."""
    state = new("p", "Prgm")
    page = editor(state)
    page.show("for k in range(3):", 18)
    state.run(RETURN)
    assert page.text == "for k in range(3):\n  "
    state.run_action("select_all")
    assert page.selection() == page.text


def test_del_in_the_spaces_at_the_start_goes_out_by_a_block() -> None:
    """FR-XLT-002: `del` took one space and left the line lined up with nothing (Pixel 6)."""
    page = editor(new("p", "Prgm"))
    page.show("if a:\n    b", 10)
    left = []
    for _ in range(3):
        page.perform(Binding("backspace"))
        left.append(page.text)
    assert left == ["if a:\n  b", "if a:\nb", "if a:b"]
    page.show("if a:\n   b", 9)  # three: to the next place that lines up
    page.perform(Binding("backspace"))
    assert page.text == "if a:\n  b"
    page.show("a  b", 3)  # spaces inside a line go one at a time
    page.perform(Binding("backspace"))
    assert page.text == "a b"


def test_lines_that_do_not_line_up_are_told_in_plain_words() -> None:
    """FR-XLT-002: Python's `unindent does not match any outer indentation level`."""
    state = new("p", "Prgm")
    state.run_action("box_text", "for k in range(3):\n    a = k\n   b = k\n")
    state.run_action("program", "check")
    assert "do not line up with any line above" in editor(state).message


def test_the_page_scrolls_to_the_line_the_devices_keys_type_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FR-XLT-002: typing with the keypad went on below the screen (Pixel 6, 2026-12-31)."""
    view = ProgramView(THEMES["Dark"], lambda *_: None, lambda: 1.0, lambda: True)
    shown: list[tuple[float, float]] = []
    fake: Any = SimpleNamespace(
        run_task=lambda act, *places: shown.append(places) if act == view.follow.show else None
    )
    monkeypatch.setattr(view, "_page", lambda: fake)
    page = editor(new("p", "Prgm"))
    page.show("x = 1\n" * 30, 0)
    view.refresh(page)
    assert shown == []  # its width is not known yet
    view._sized(400)
    page.perform(Binding("down"))
    view.refresh(page)
    first = shown[-1]
    for _ in range(20):
        page.perform(Binding("down"))
    view.refresh(page)
    tall = 13 * LINE_HEIGHT
    assert shown[-1][0] - first[0] == pytest.approx(20 * tall - (tall - first[0]), abs=tall)
    count = len(shown)
    page.perform(Binding("right"))
    view.refresh(page)
    assert len(shown) == count  # the same line: the user may have scrolled away to read


def test_only_a_new_size_has_the_page_looked_at_again(monkeypatch: pytest.MonkeyPatch) -> None:
    """FR-XLT-002: the later looks bring the cursor's line back after the phone is turned. After
    a key they would pull the page from under a user who scrolled away to read."""
    scale = [1.0]
    view = ProgramView(THEMES["Dark"], lambda *_: None, lambda: scale[0], lambda: True)
    looks: list[float] = []
    monkeypatch.setattr(view.follow, "redrawn", lambda: looks.append(scale[0]))
    page = editor(new("p", "Prgm"))
    page.show("x = 1\n" * 30, 0)
    view.refresh(page)
    page.perform(Binding("insert", "7"))
    view.refresh(page)
    assert looks == []
    scale[0] = 0.8  # turned on its side
    view.refresh(page)
    assert looks == [0.8]


def test_the_cursor_is_drawn_when_the_devices_keys_type() -> None:
    """FR-XLT-002: with the keypad the box shows no cursor, so the page draws one, over the
    character after it and without moving the text."""
    keys = [True]
    view = ProgramView(THEMES["Dark"], lambda *_: None, lambda: 1.0, lambda: keys[0])
    page = editor(new("f"))

    def drawn() -> list[tuple[int, str]]:
        found = []
        for number, line in enumerate(view.over.controls):
            if isinstance(line, ft.Stack) and isinstance(line.controls[0], ft.Stack):
                caret = line.controls[1]
                assert isinstance(caret, ft.Container)
                assert isinstance(caret.content, ft.Text)
                found.append((number, "".join(s.text or "" for s in caret.content.spans or [])))
        return found

    view.refresh(page)
    assert drawn() == [(0, "def f(|:")]
    view._cursor = None
    tapped: Any = SimpleNamespace(selection=SimpleNamespace(start=8, end=8))
    view._selected(tapped)
    assert drawn() == [(0, "def f():|")]
    keys[0] = False
    view.refresh(page)
    assert drawn() == []


def _insert(text: str):
    return Binding("insert", text)


def test_the_view_colours_the_language_and_has_brackets_as_ti_basic_has() -> None:
    page = editor(stored(AREA))
    view = ProgramView(THEMES["Dark"], lambda *_: None, lambda: 1.0)
    view.refresh(page)
    assert len(view.over.controls) == AREA.count("\n") + 1
    first = view.over.controls[0]
    assert isinstance(first, ft.Stack)
    assert len(first.controls) == 2  # the line, and its block's bracket
    code_left = view.lines.left
    view.refresh(editor(new("steps", "Prgm", "")))
    assert code_left == view.lines.left


class Typing:
    """The view, with what a browser's box would report."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []
        self.view = ProgramView(THEMES["Dark"], lambda *said: self.sent.append(said), lambda: 1.0)
        self.view.refresh(editor(new("p", "Prgm")))

    def types(self, *texts: str) -> None:
        for text in texts:
            self.view._at = len(text)
            self.view._typed(text)

    def stops(self) -> str:
        asyncio.run(self.view._settle(self.view.box, self.view._text))
        assert self.view._text == (self.view.box.value or self.view._text)
        assert self.sent[-2] == ("box_text", self.view._text)
        assert self.sent[-1] == ("box_caret", f"{self.view._at},{self.view._at}")
        return self.view._text


def test_a_new_line_gets_its_spaces_when_typing_stops() -> None:
    typing = Typing()
    typing.types("if x:", "if x:\n")
    assert typing.sent[-1] == ("box_text", "if x:\n")  # nothing is written to a box in use
    assert typing.stops() == "if x:\n  "


def test_lines_typed_without_a_stop_get_theirs_together() -> None:
    typing = Typing()
    typing.types("def f(x):", "def f(x):\ni", "def f(x):\nif x:", "def f(x):\nif x:\n")
    typing.types("def f(x):\nif x:\nreturn x")
    assert typing.stops() == "def f(x):\n  if x:\n    return x"


def test_a_letter_typed_as_the_spaces_came_is_not_lost() -> None:
    typing = Typing()
    typing.types("if x:", "if x:\n")
    typing.stops()
    typing.types("if x:\ny")  # the box had not heard yet
    assert typing.view.box.value == typing.view._text == "if x:\n  y"


def test_the_cursor_goes_after_the_spaces_in_the_middle_of_a_program() -> None:
    """The browser puts it at the end of the text when new text comes: the page is not told that,
    and the box is sent back (Simon, 2026-12-29)."""
    typing, box = Typing(), None
    typing.types("if x:\ny = 1")
    typing.view._at = len("if x:\n")
    typing.view._typed("if x:\n\ny = 1")
    text = typing.stops()
    box = typing.view.box
    assert text == "if x:\n  \ny = 1"
    assert box.selection is None  # the text goes first
    end, at = len(text), len("if x:\n  ")
    said: Any = SimpleNamespace(selection=SimpleNamespace(start=end, end=end))
    typing.view._selected(said)
    assert typing.sent[-1] == ("box_caret", f"{at},{at}")
    assert box.selection == ft.TextSelection(base_offset=at, extent_offset=at)
    box.selection = None
    asyncio.run(typing.view._put_cursor(box, text, at))
    assert box.selection == ft.TextSelection(base_offset=at, extent_offset=at)
    box.selection = None
    asyncio.run(typing.view._put_cursor(box, "typed since", at))
    assert box.selection is None


def _spaces_put_in() -> tuple[Typing, str, int]:
    """A line started in the middle of a program has just been given its spaces."""
    typing = Typing()
    typing.types("if x:\ny = 1")
    typing.view._at = len("if x:\n")
    typing.view._typed("if x:\n\ny = 1")
    return typing, typing.stops(), len("if x:\n  ")


def _says(typing: Typing, start: int, end: int) -> None:
    event: Any = SimpleNamespace(selection=SimpleNamespace(start=start, end=end))
    typing.view._selected(event)


def test_a_cursor_moved_as_the_spaces_came_is_left_there() -> None:
    """Select all, or Home, at once after Enter was put back (2026-12-29)."""
    for start, end in ((0, 15), (0, 0)):
        typing, text, at = _spaces_put_in()
        box = typing.view.box
        _says(typing, start, end)
        asyncio.run(typing.view._put_cursor(box, text, at))
        assert box.selection is None
        assert typing.sent[-1] == ("box_caret", f"{start},{end}")


def test_a_slow_browser_does_not_leave_the_cursor_at_the_end() -> None:
    """Its reports may be old, or come twice: the browser test of Enter once failed so."""
    typing, text, at = _spaces_put_in()
    box, where = typing.view.box, ft.TextSelection(base_offset=at, extent_offset=at)
    _says(typing, at - 2, at - 2)  # where it was before the spaces
    for _ in range(2):
        box.selection = None
        _says(typing, len(text), len(text))
        assert box.selection == where
        _says(typing, at, at)
    assert typing.view._at == at
    typing.types(text[:at] + "z" + text[at:])  # typing goes on, and the cursor with it
    assert typing.view._cursor is None


def test_a_cursor_already_at_the_end_is_not_placed_again() -> None:
    """A letter typed at once came before it: `rint(k)p`."""
    typing = Typing()
    typing.types("if x:", "if x:\n")
    text = typing.stops()
    box = typing.view.box
    _says(typing, len(text), len(text))
    asyncio.run(typing.view._put_cursor(box, text, len(text)))
    assert box.selection is None


def test_spaces_that_were_rubbed_out_stay_out() -> None:
    typing = Typing()
    typing.types("if x:", "if x:\n")
    typing.stops()
    typing.types("if x:\n   ", "if x:\n  ", "if x:\n ", "if x:\n", "if x:\ny")
    assert typing.view._text == "if x:\ny"
    assert not typing.view._new_lines


def test_spaces_go_in_only_where_they_are_missing() -> None:
    text = "if x:\n  y = 1\nif z:\nw = 2"
    assert indented(text, {1, 3, 9}, len(text), "python") == (
        text[:-5] + "  w = 2",
        len(text) + 2,
    )


def test_the_languages_are_greyed_when_document_settings_turn_code_off() -> None:
    """SDD-19 part 4, SDD-15: greyed, not hidden; and the choice is kept in the file."""
    state = AppState()
    state.show_wizard = lambda _: None
    form = state.settings_form()
    assert form.defaults()["code"] == "on"
    assert form.finish({**form.defaults(), "code": "off"}) == []
    assert loads(dumps(state.document)).settings.code == "off"
    state.run_action("add_page", "program")
    values = {"name": "area", "kind": "Func", "language": "python", "library": "none"}
    assert state.finish_form(values) != []
    assert state.finish_form({**values, "language": ""}) == []
