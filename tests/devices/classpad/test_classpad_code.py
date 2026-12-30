# Requirements traced here: FR-RUN-011, FR-XLT-002, FR-XLT-003, FR-PROG-005, NFR-SEC-002
"""Pseudocode and Python in Cauchy's Program application, and a program put from one of its three
languages into another (SDD-19 parts 5 and 6; Simon, 2026-12-29)."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import Any

import pytest
from tests.devices.classpad.test_classpad_main import started, type_entry
from tests.devices.classpad.test_classpad_program_app import opened, run, said

from cassim.core.settings import CodeCalls
from cassim.device.engine import local_session, wake_code
from cassim.devices.classpad import document, program_menus
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad import programs as model
from cassim.devices.classpad.dialect import CLASSPAD
from cassim.devices.classpad.ui.program_view import EDITOR, CodeField

FACT = "def fact(n):\n  r = 1\n  for k in range(2, n + 1):\n    r = r * k\n  return r\n"
FACT_BASIC = "Local r,k\n1⇒r\nFor 2⇒k To n\nr*k⇒r\nNext\nReturn r"


def put(file: model.File, target: str) -> tuple[model.File, list[str]]:
    notes: list[str] = []
    found = file.translated(target, 2, notes)
    assert isinstance(found, model.File), found
    return found, notes


def refused(file: model.File, target: str) -> model.Mistake:
    found = file.translated(target, 2, [])
    assert isinstance(found, model.Mistake), found
    return found


def shown_by(file: model.File, call: str) -> tuple[str, tuple[str, ...]]:
    """What a call gives and shows, in an engine of its own."""
    session = local_session(dialect=CLASSPAD)
    wake_code(session)
    assert file.mistake() is None, file
    for line in file.stored.values():
        assert session.preview(line).error is None, line
    result = session.eval(call, answers=("4",) * 3)
    assert result.error is None, (result, file)
    return result.text, tuple(result.printed)


# ---- from one language to another ----------------------------------------------------------------


SWITCH = """Switch A
Case 1
Return 10
Break
Case 2
Case 3
Return 20
Break
Default
Return 30
SwitchEnd"""
ODDS = "0⇒s\nFor 1⇒k To n Step 2\nIf k=3\nThen\nSkip\nIfEnd\ns+k⇒s\nNext\nReturn s"
EARLY = "If n<5\nThen\nReturn 1\nReturn\nIfEnd\n2*n⇒m\nReturn m"
LEAVES = "0⇒s\nDo\ns+1⇒s\nIf s=3\nThen\nBreak\nIfEnd\nLpWhile s<5\nPrint s"
ALWAYS = "0⇒s\nWhile 1=1\ns+1⇒s\nIf s>6\nThen\nBreak\nIfEnd\nWhileEnd\nPrint s"


@pytest.mark.parametrize(
    ("file", "call"),
    [
        (model.File("p", text=LEAVES), "p()"),
        (model.File("p", text="0⇒s\nDo\ns+1⇒s\nLpWhile s<5\nPrint s"), "p()"),
        (model.File("p", text=ALWAYS), "p()"),
        (model.File("p", given="A", text=SWITCH), "p(3)"),
        (model.File("p", text='Input A,"Side"\n\' squared\nPrint A^2'), "p()"),
        (model.File("p", text="{1,2}⇒l\naugment(l,{7})⇒l\nPrint l[3]\nPrint dim(l)"), "p()"),
        (model.File("p", text="Define g(x)=x^2+1\nPrint g(3)\nPrint log(2,8)"), "p()"),
        (model.File("p", given="n", text=ODDS), "p(7)"),
        (model.File("p", given="n", text=EARLY), "p(3)"),
        (model.File("p", given="n", text=EARLY), "p(7)"),
        (model.File("p", model.FUNCTION, "x", "x^2+√(x)"), "p(9)"),
    ],
)
def test_a_program_does_the_same_in_every_language(file: model.File, call: str) -> None:
    wanted = shown_by(file, call)
    pseudocode, _ = put(file, "pseudocode")
    python, _ = put(file, "python")
    again, _ = put(pseudocode, "")
    back, _ = put(python, "")
    found = [shown_by(each, call) for each in (pseudocode, python, again, back)]
    numbers = [(text, [line for line in lines if line != "Side"]) for text, lines in found]
    assert numbers == [(wanted[0], list(wanted[1]))] * 4


def test_python_becomes_classpad_basic() -> None:
    basic, notes = put(model.File("fact", text=FACT, language="python"), "")
    assert basic == model.File("fact", model.NORMAL, "n", FACT_BASIC)
    assert not notes
    assert shown_by(basic, "fact(5)")[0] == "120"


def test_a_return_that_is_not_last_has_a_plain_one_under_it() -> None:
    """Check 8, CR16: a value alone does not go back."""
    python = "def first(L):\n  for v in L:\n    if v > 2:\n      return v\n  return 0\n"
    basic, _ = put(model.File("first", text=python, language="python"), "")
    assert "Return v\nReturn\nIfEnd" in basic.text
    assert basic.text.endswith("Next\nReturn 0")
    assert basic.warning() is None
    assert shown_by(basic, "first({1,2,3,4})")[0] == "3"
    both = "def f(x):\n  if x > 0:\n    return 1\n  else:\n    return 2\n"
    basic, _ = put(model.File("f", text=both, language="python"), "")
    assert basic.text == "If x>0\nThen\nReturn 1\nElse\nReturn 2\nIfEnd"


def test_a_return_that_runs_on_is_not_a_return_in_python() -> None:
    mistake = refused(model.File("p", text="Return 5\nPrint 9"), "python")
    assert "still run" in mistake.said


def test_a_function_of_one_line_is_a_function_file() -> None:
    code = model.File("f", text="def f(x):\n  return x**2 + 1\n", language="python")
    assert put(code, "")[0] == model.File("f", model.FUNCTION, "x", "x^2+1")


def test_capitals_are_two_names_here() -> None:
    code = model.File("p", text="A = 1\na = 2\nprint(A)\n", language="python")
    assert put(code, "")[0].text == "1⇒A\n2⇒a\nPrint A"


def test_a_matrix_is_written_as_the_classpads() -> None:
    code = model.File("p", text="m = [[1,2],[3,4]]\nprint(m[1][0])\n", language="python")
    assert put(code, "")[0].text == "[[1,2][3,4]]⇒m\nPrint m[2,1]"


def test_what_is_not_quite_the_same_is_said() -> None:
    _, notes = put(model.File("p", text="SetDecimal\nPrint 1/3"), "python")
    assert notes == ["SetDecimal is left out: it has no equal here"]
    _, notes = put(model.File("p", given="n", text="n⇒s\nReturn s"), "python")
    assert notes == ["s: the function's own now, not the calculator's"]
    code = model.File("p", text="print('x', 1)\n", language="python")
    basic, notes = put(code, "")
    assert basic.text == 'Print "x"\nPrint 1'
    assert "own Print" in notes[0]


@pytest.mark.parametrize(
    ("file", "target", "words", "line"),
    [
        (model.File("p", text="1⇒A\nGoto a\nLbl a"), "python", "Goto a has no equal", 2),
        (model.File("p", text="Print 1\nGetKey k"), "pseudocode", "GetKey", 2),
        (model.File("p", text="If A=1\nThen\nBreak\nIfEnd"), "python", "neither", 3),
        (model.File("p", text="Switch A\nCase 1\nPrint 1\nCase 2\nPrint 2\nSwitchEnd"), "python",
         "runs on", 0),
        (model.File("p", text="verylongname = 3\n", language="python"), "", "8 letters", 1),
        (model.File("p", text="x = 1\ny = 'a' + 'b'\n", language="python"), "", "StrJoin", 2),
        (model.File("p", text=FACT, language="python"), "", "name the function p", 0),
    ],
)  # fmt: skip
def test_what_cannot_be_said_is_refused_at_its_line(
    file: model.File, target: str, words: str, line: int
) -> None:
    mistake = refused(file, target)
    assert words in mistake.said
    if line:
        assert f"ine {line}:" in mistake.said
        assert file.text.count("\n", 0, mistake.at) == line - 1


# ---- in the application --------------------------------------------------------------------------


def test_python_runs_from_the_loader_and_from_main() -> None:
    app = opened(model.File("fact", text=FACT + "print(fact(4))\n", language="python"))
    run(app)  # no parameter: its lines
    assert app.program.output.lines == ["24"]
    app.program.programs.parameter = "5"
    assert app.program.programs.call() == "fact(5)"
    type_entry(app, "fact(5)")
    assert app.area.pairs[-1].text == "120"


def test_a_file_of_functions_defines_them_all_until_it_does_not() -> None:
    two = "def dbl(x):\n  return 2*x\ndef sq(x):\n  return x**2\n"
    app = opened(model.File("tools", text=two, language="python"))
    session = app.calculator.session
    assert session.is_function("dbl")
    assert session.is_function("sq")
    clash = model.File("other", text="def sq(x):\n  return x\n", language="python")
    assert not asyncio.run(app.program.keep(clash))
    assert "in the file tools" in said(app)[-1][1]
    one = model.File("tools", text="def dbl(x):\n  return 2*x\n", language="python")
    assert asyncio.run(app.program.keep(one))
    assert not session.is_function("sq")


def test_an_error_in_code_opens_the_editor_at_its_line() -> None:
    app = opened(model.File("bad", text="x = 1\ny = nothing(x)\nprint(y)\n", language="python"))
    run(app)
    title, words = said(app)[-1]
    assert title == "ERROR!"
    assert "line 2" in words
    app.program._go_to("bad", 2)
    editor = app.program.programs.editor
    assert editor is not None
    assert editor.start == len("x = 1\n")


def test_a_trace_of_code_shows_its_working() -> None:
    text = "s = 0\nfor k in range(1, 3):\n    s = s + k**2\nprint(s)"
    app = opened(model.File("sq", text=text, language="python"))
    app.program.run(traced=True)
    page: Any = app.page
    page.run_tasks()
    assert app.tracing is not None
    notes = [row.note.replace(" ", "") for row in app.tracing.rows if "s" in row.values]
    assert notes[-1].startswith("s=1+2")
    assert notes[-1].endswith("=5")


def test_a_trace_shows_the_code() -> None:
    app = opened(model.File("fact", text=FACT, language="python"))
    app.program.programs.parameter = "3"
    app.program.run(traced=True)
    page: Any = app.page
    page.run_tasks()
    assert app.tracing is not None
    assert app.tracing.listing.language == "python"
    assert app.tracing.listing.lines[0] == "def fact(n):"


def test_a_key_is_read_by_its_name() -> None:
    app = opened(model.File("k", text="print(getKey())\n", language="python"))
    sent: list[Any] = []
    app.calculator.say = sent.append  # ty: ignore[invalid-assignment]
    app.program.begin("k()", in_main=False)
    app.program.key("ArrowUp")
    app.program.begin("2+3", in_main=False)
    app.program.key("ArrowUp")
    assert [each["text"] for each in sent] == ["up", "28"]


def test_the_language_menu_changes_what_is_written() -> None:
    app = opened(model.File("fact", given="n", text=FACT_BASIC))
    view = app.program
    view.show(EDITOR)
    assert [label for label, _ in view.menu_model()] == ["Edit", "Ctrl", "I/O", "Misc"]
    view.menu("language:python")
    editor = view.programs.editor
    assert editor is not None
    assert editor.text.startswith("def fact(n):\n  r = 1")
    assert editor.changed  # not saved by it
    assert view.names() == ["text"]  # its arguments are in its text
    assert [label for label, _ in view.menu_model()] == ["Edit", "Insert"]
    view.menu("indent:4")
    assert "\n    r = 1" in editor.text
    view.menu("language:")
    assert (editor.given, editor.text) == ("n", FACT_BASIC)


def test_what_a_program_asks_for_is_asked_for_in_python() -> None:
    """FR-RUN-011: `Input` is for a number and `InputStr` for text (Simon, 2026-12-30)."""
    file = model.File("p", text='Input r,"r?"\nInputStr n,"n?"\nPrint r')
    python = file.translated("python", 2, [])
    assert isinstance(python, model.File), python
    assert "r = input_num(" in python.text
    assert "n = input(" in python.text
    back = python.translated("", 2, [])
    assert isinstance(back, model.File), back
    assert "Input r" in back.text
    assert "InputStr n" in back.text


def test_a_program_with_no_equal_says_where_to_read_more() -> None:
    """FR-XLT-003"""
    app = opened(model.File("p", text="Lbl a\nGoto a"))
    app.program.show(EDITOR)
    app.program.menu("language:python")
    page, message = said(app)[-1]
    assert page == "Cauchy.html#change-the-language"
    assert "Line " in message
    assert "not written in Python" in message


def test_keys_type_code() -> None:
    editor = model.Editor.new(model.File("f", model.FUNCTION, language="python"))
    assert (editor.text, editor.start) == ("def f():\n  return ", 6)
    editor = model.Editor.new(model.File("p", language="python"))
    for key in ("x", "=", "2", "^", "3", "\n"):
        editor.type_code(key, 2)
    assert editor.text == "x = 2**3\n"
    editor.put_block("if ¦:\n\t".replace("¦", model.MARK), 2)
    assert editor.text == "x = 2**3\nif :\n  "
    assert editor.start == len("x = 2**3\nif ")


def test_code_can_be_turned_off() -> None:
    app = opened(model.File("fact", text=FACT, language="python"))
    field = CodeField(app.calculator.settings, app.use_settings)
    field.control.value = False
    field.apply()
    assert app.calculator.settings.code is CodeCalls.OFF
    type_entry(app, "fact(5)")
    assert "off" in said(app)[-1][1]
    app._default_setup()
    assert app.calculator.settings.code is CodeCalls.OFF
    view = app.program
    view._edit(model.File("q", text="Print 1"))
    view.menu("language:python")
    assert "turned off" in said(app)[-1][1]


def test_a_document_keeps_code_and_runs_none_of_it() -> None:
    app = opened(model.File("fact", text=FACT + "print(fact(4))\n", language="python"))
    app.program.programs.indent = 4
    type_entry(app, "fact(5)")
    app.use_settings(replace(app.calculator.settings, code=CodeCalls.OFF))
    kept = document.loads(app._dump("d"))
    assert kept.settings.code is CodeCalls.OFF
    kept = replace(kept, settings=replace(kept.settings, code=CodeCalls.ON))
    other = started()
    asyncio.run(other._open(kept))
    programs = other.program.programs
    assert programs.files == app.program.programs.files
    assert programs.indent == 4
    assert other.program.output.lines == []
    assert other.calculator.session.is_function("fact")
    assert other.area.pairs[-1].text == "120"


def test_a_file_whose_language_is_not_known_is_left_out() -> None:
    raw = {"name": "p", "kind": "normal", "given": "", "text": "1", "language": "basic"}
    assert model.Programs.from_dict({"files": [raw]}).files == {}


def test_every_block_of_the_menu_is_there() -> None:
    for language in ("python", "pseudocode"):
        bar = dict(program_menus.code_menus(language, 2))
        assert bar["Insert"][0].label == "Function"
        assert bar["Edit"][-1].label == "Indent"


def test_exe_goes_as_far_in_as_the_block() -> None:
    app = opened()
    view = app.program
    view._edit(model.File("p", text="while True:", language="python"))
    editor = view.programs.editor
    assert editor is not None
    editor.move(across=99)
    view.press(kb.Key("EXE", "", action=kb.EXE))
    assert editor.text == "while True:\n  "
