# Requirements traced here: FR-PROG-005, FR-PROG-004, FR-PROG-003, NFR-SEC-002, FR-DOC-003
"""Cauchy's Program application (user's guide ch. 12; SDD-19 part 5): its files, its editor, runs
from the Program Loader and from Main, and the document."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import flet as ft
import pytest
from tests.devices.classpad.test_classpad_main import started, type_entry

from cassim.device.program_text import blocks, coloured
from cassim.devices.classpad import document, program_menus
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad import programs as model
from cassim.devices.classpad.menus import Choice
from cassim.devices.classpad.ui.app import PROGRAM_APP, ClassPadApp
from cassim.devices.classpad.ui.program_view import EDITOR, LOADER

OCTA = 'SetDecimal\nInput A\nPrint "Surface"\nPrint 2*√(3)*A^2'


def opened(*files: model.File) -> ClassPadApp:
    app = started()
    app.show_app(PROGRAM_APP)
    for file in files:
        assert asyncio.run(app.program.keep(file))
    return app


def run(app: ClassPadApp, *answers: str | None) -> None:
    """Run the Loader's program, its questions answered in order."""
    left = list(answers)
    app.ask_question = lambda _asks, answer, _typed=None: answer(left.pop(0))  # ty: ignore[invalid-assignment]
    app.program.run()
    page: Any = app.page
    page.run_tasks()


def said(app: ClassPadApp) -> list[tuple[str, str]]:
    shell: Any = app.shell
    return shell.notices


# ---- the files -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("file", "at", "box"),
    [
        (model.File("p", text="Print 1\nx+"), 10, ""),
        (model.File("p", given="a,", text="Print 1"), 2, model.GIVEN),
        (model.File("p", text="If x>0\nPrint 1\nIfEnd"), None, ""),
        (model.File("f", model.FUNCTION, "x", "Print x"), None, ""),
    ],
)
def test_a_mistake_is_placed_in_the_file(file: model.File, at: int | None, box: str) -> None:
    mistake = file.mistake()
    assert mistake is not None
    assert mistake.box == box
    if at is not None:
        assert abs(mistake.at - at) <= 1


@pytest.mark.parametrize("text", ["Print 1\nEndPrgm\n5⇒a", "Print 1\nEndPrgm:q()"])
def test_a_file_is_one_definition_and_runs_nothing(text: str) -> None:
    """NFR-SEC-002: text that ends its own program would be run as the file is stored."""
    assert model.File("p", text=text).mistake() is not None


@pytest.mark.parametrize("name", ["", "2a", "a b", "toolongname", "sin", "Print", "if"])
def test_names(name: str) -> None:
    assert model.name_problem(name) is not None
    assert model.name_problem("OCTA") is None


def test_the_output_window_keeps_earlier_runs_until_it_is_cleared() -> None:
    output = model.Output()
    output.start()
    output.hear(0, ["1"])
    output.hear(1, ["2"])
    output.hear(0, ["1", "2"])  # the end of the run says all of it again
    output.start()
    output.hear(0, ["3"])
    assert output.lines == ["1", "2", "3"]
    output.hear(1, ["\f", "4"])
    assert output.lines == ["4"]


def test_the_editors_words() -> None:
    text = "If x>0\nThen\nFor 1⇒k To 3\nPrint k\nNext\nIfEnd"
    assert blocks(text, model.WORDS) == [(0, 5, 0), (2, 4, 1)]
    line = 'Print "it\'s \\"1\\"" \' If'
    kinds = coloured(line, model.WORDS)
    assert "".join(part for part, _ in kinds) == line
    assert ("Print", "function") in kinds
    assert kinds[-1] == ("' If", "comment")


def test_every_command_the_menus_type_is_one_the_language_reads() -> None:
    def leaves(choices: tuple[Choice, ...]) -> list[Choice]:
        return [leaf for c in choices for leaf in (leaves(c.items) if c.items else [c])]

    greyed = {c.label for _, items in program_menus.EDITOR_MENUS for c in leaves(items)
              if not c.action}  # fmt: skip
    assert {"Locate", "DrawGraph", "GetPen", "Compress"} <= greyed
    assert not greyed & {"Print", "Input", "GetKey", "If", "LpWhile", "strToExp(", "Define"}


# ---- the editor ----------------------------------------------------------------------------------


def test_the_device_keys_type_and_the_menus_put_commands_in() -> None:
    app = opened()
    view = app.program
    view._edit(model.File("p"))
    assert view.window == EDITOR
    app.other_choice("insert:Print ", view.menu)
    for key in (kb.Key("7", "7"), kb.Key("EXE", action=kb.EXE), kb.Key("8", "8")):
        app.press(key)
    editor = view.programs.editor
    assert editor is not None
    assert editor.text == "Print 7\n8"
    app.press(kb.Key("▲", action=kb.UP))
    app.press(kb.Key("9", "9"))
    assert editor.text == "P9rint 7\n8"


def test_saving_says_where_a_mistake_is_and_keeps_what_was_saved() -> None:
    app = opened(model.File("p", text="Print 1"))
    view = app.program
    view.programs.open("p")
    editor = view.programs.editor
    assert editor is not None
    editor.text = "Print 1\nIf"
    assert not asyncio.run(view.keep(editor.now))
    assert said(app)[-1][0] == "ERROR!"
    assert view.programs.files["p"].text == "Print 1"
    assert editor.title.startswith("*")


# ---- running -------------------------------------------------------------------------------------


def test_the_guides_octahedron_from_the_loader() -> None:
    app = opened(model.File("OCTA", text=OCTA))
    run(app, "7")
    assert app.program.output.lines[0] == "Surface"
    assert float(app.program.output.lines[1]) == pytest.approx(169.7409791)
    assert said(app)[-1][0] == "Done"
    assert not app.busy


def test_parameters_and_what_it_stores() -> None:
    app = opened(model.File("add", given="a,b", text="a+b⇒s\nPrint s"))
    app.program.boxes["parameter"].value = "1,2"
    app.program._typed("parameter", "1,2")
    run(app)
    assert app.program.output.lines == ["3"]
    kept = json.loads(app.dump_document())
    assert kept["variables"] == {"s": "3"}


def test_an_error_opens_the_editor_at_its_line() -> None:
    app = opened(model.File("p", text="Print 1\nStrLen 3,n\nPrint 2"))
    run(app)
    title, words, *_ = said(app)[-1]
    assert title == "ERROR!"
    assert "p, line 2" in words
    page: Any = app.page
    page.dialogs[-1].on_dismiss(None)
    editor = app.program.programs.editor
    assert app.program.window == EDITOR
    assert editor is not None
    assert editor.start == len("Print 1\n")


def test_a_program_run_from_main_shows_its_output_and_does_not_pause() -> None:
    app = opened(model.File("p", given="n", text="Print n\nPause\nPrint n+1"))
    app.show_app("main")
    type_entry(app, "p(4)")
    assert [(pair.entry, pair.error) for pair in app.area.pairs] == [("p(4)", None)]
    assert app.program.output.lines == ["4", "5"]
    assert app.program_output.visible


def test_delvar_in_main_takes_the_file_away() -> None:
    app = opened(model.File("p", text="Print 1"))
    app.show_app("main")
    type_entry(app, "DelVar p")
    assert "p" not in app.program.programs.files


def test_main_does_not_take_a_program_typed_into_it() -> None:
    app = started()
    type_entry(app, "Define p()=Prgm:Print 1:EndPrgm")
    assert not app.area.pairs


# ---- the document --------------------------------------------------------------------------------


def test_opening_a_document_runs_no_program() -> None:
    """NFR-SEC-002: the entry has what the program left, and running it again would count on."""
    app = opened(
        model.File("count", text="c+1⇒c\nPrint c"), model.File("f4", "function", "x", "2x")
    )
    app.show_app("main")
    for entry in ("0⇒c", "count()", "f4(3)"):
        type_entry(app, entry)
    text = app.dump_document()

    again = started()
    asyncio.run(again.open_document(document.loads(text)))
    assert [pair.text for pair in again.area.pairs] == [pair.text for pair in app.area.pairs]
    assert again.program.output.lines == []
    assert set(again.program.programs.files) == {"count", "f4"}
    type_entry(again, "c")
    assert again.area.pairs[-1].text == "1"
    assert json.loads(again.dump_document())["main"]["kept"][0][0] == 1

    bare = json.loads(text)
    del bare["main"]["kept"]
    asyncio.run(again.open_document(document.loads(json.dumps(bare))))
    type_entry(again, "c")
    assert again.area.pairs[-1].text == "0"


def test_a_file_being_written_is_kept_and_a_damaged_one_left_out() -> None:
    app = opened(model.File("p", text="Print 1"))
    app.program.programs.open("p")
    assert app.program.programs.editor is not None
    app.program.programs.editor.text = "Print 1\nIf"
    kept = app.program.dump()
    found = model.Programs.from_dict(kept)
    assert found.editor is not None
    assert (found.editor.text, found.editor.changed) == ("Print 1\nIf", True)
    raw = {"files": [{"name": "sin", "kind": "normal", "given": "", "text": ""}, 3], "chosen": 4}
    assert model.Programs.from_dict(raw) == model.Programs()


def test_trace_has_a_button_beside_run_and_shows_the_working() -> None:
    """Simon, 2026-12-29: it was only in the Run menu."""
    app = opened(model.File("squares", text="0⇒s\nFor 1⇒k To 2\ns+k^2⇒s\nNext"))
    tools = app.program.tools()
    assert [tool.label for tool in tools[:2]] == ["Run", "Trace"]
    assert "CASSim extra" in tools[1].tip
    app.tap_tool("Trace")
    page: Any = app.page
    page.run_tasks()
    assert app.tracing is not None
    notes = [row.note for row in app.tracing.rows if "s" in row.values]
    assert notes == ["s = 0", "s = 0+1^2 = 1", "s = 1+2^2 = 5"]


def test_the_trace_has_the_window_to_itself_until_it_is_closed() -> None:
    app = opened(model.File("p", text="For 1⇒k To 2\nPrint k\nNext"))
    app.program.run(traced=True)
    page: Any = app.page
    page.run_tasks()
    assert app.tracing is not None
    assert app.tracing.listing.lines == ("For 1⇒k To 2", "Print k", "Next")
    assert [row.line for row in app.tracing.rows[:2]] == [1, 2]
    assert app.tracing.rows[-1].line == 0  # the wrapper's end is not shown
    assert isinstance(app.root.content, ft.Control)
    app.program._on_trace("trace", "close")
    assert app.tracing is None
    assert app.program.window == LOADER
