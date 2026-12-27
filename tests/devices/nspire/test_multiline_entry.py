"""FR-CALC-001, FR-PROG-001: a Calculator entry of several lines. alt+Enter starts a new line, so
that a function or program is typed with a statement on each."""

import pytest

from cassim.device import math_layout as ml
from cassim.device.editor import Editor, Row, Template, position_near, row_latex, text_places
from cassim.devices.nspire.document import loads
from cassim.devices.nspire.lessons import LESSONS, on_lines, open_lesson
from cassim.devices.nspire.pages.calculator import Calculator, calculator_on
from cassim.devices.nspire.ui.state import AppState
from cassim.doc.serialize import dumps


def _page(state: AppState) -> Calculator:
    return calculator_on(state.document.current)


def _type(state: AppState, text: str) -> None:
    """Keys as a computer sends them, `⏎` for alt+Enter."""
    for char in text:
        if char == "⏎":
            state.key_event("Enter", alt=True)
        else:
            state.key_event(char, shift=char.isupper())


def _editor(text: str) -> Editor:
    editor = Editor()
    editor.multiline = True
    editor.insert_linear(text)
    return editor


def test_a_function_typed_on_several_lines_runs() -> None:
    state = AppState()
    _type(state, "Define g(x)=Func⏎If x<0 Then⏎Return 0⏎EndIf⏎Return x^2⏎EndFunc")
    page = _page(state)
    wanted = "Define g(x)=Func\nIf x<0 Then\nReturn 0\nEndIf\nReturn x^(2)\nEndFunc"
    assert page.editor.linear() == wanted  # out of the exponent, then the new line
    state.key_event("Enter")
    assert page.error is None
    assert page.history[-1].result.text == "Done"
    assert "\n" in page.history[-1].nodes  # and the history shows its lines
    _type(state, "g(-3)+g(3)")
    state.key_event("Enter")
    assert page.history[-1].result.text == "9"


def test_no_new_line_on_an_empty_entry_or_in_a_matrix_or_a_graph() -> None:
    state = AppState()
    page = _page(state)
    _type(state, "⏎")
    assert page.editor.is_empty
    state.run_action("template", "matrix:1,1")
    _type(state, "5⏎")
    matrix = page.editor.root[0]
    assert isinstance(matrix, Template)
    assert len(matrix.slots) == 2  # a row of the matrix, as before
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    _type(state, "x+1⏎")
    assert graphs.functions[0].editing.editor.linear() == "x+1"


def test_the_keypads_return_starts_a_line_only_in_a_function_or_program() -> None:
    """It does nothing in any other entry (emulator results M3)."""
    state = AppState()
    page = _page(state)
    _type(state, "1+1")
    state.run_action("select", "return")
    assert page.editor.linear() == "1+1"
    page.editor.clear()
    _type(state, "Define p()=Prgm")
    state.run_action("select", "return")
    assert page.editor.linear() == "Define p()=Prgm\n"
    assert not page.history


def test_up_down_home_and_end_keep_to_the_lines() -> None:
    editor = _editor("abcdef\nxy\n\nlonger")
    editor.up()
    assert editor.pos == 10  # the empty line
    editor.up()
    assert editor.pos == 7  # its left end is the nearest place
    editor.end()
    assert editor.pos == 9
    editor.up()
    assert editor.pos == 2
    editor.up()  # the first line: nowhere to go
    assert editor.pos == 2
    editor.home()
    assert editor.pos == 0
    editor.down()
    editor.select_to_end()
    assert editor.selection() == ["x", "y"]


def test_up_on_the_first_line_does_not_leave_for_the_history() -> None:
    state = AppState()
    _type(state, "1+1")
    state.key_event("Enter")
    _type(state, "Prgm⏎Disp 1")
    for _ in range(3):
        state.key_event("Arrow Up")
    assert _page(state).recall is None


def test_each_line_is_set_under_the_last_and_the_cursor_is_on_its_own() -> None:
    editor = _editor("a:=1/2\n\nbb")
    layout = ml.layout(editor.root)
    tops = [layout.caret([], pos)[1] for pos in (0, 6, 7, 8, 10)]
    assert tops[0] == tops[1] < tops[2] < tops[3] == tops[4]
    assert layout.caret([], 7)[0] == layout.caret([], 8)[0] == layout.caret([], 0)[0]
    for pos in range(len(editor.root) + 1):  # a click on each place finds it
        x, top, bottom = layout.caret([], pos)
        assert layout.hit(x, (top + bottom) / 2) == ((), pos)
    assert layout.hit(50.0, 50.0) == ((), len(editor.root))
    # one box on each line that has something chosen
    boxes = layout.selections([], 3, 9)
    assert len(boxes) == 3
    assert boxes[0][1] < boxes[1][1] < boxes[2][1]
    assert layout.width == ml.layout(_editor("a:=1/2").root).width


def test_a_tall_line_pushes_the_next_one_down() -> None:
    plain = ml.layout(["a", "\n", "b"])
    half = Template(ml.Kind.FRACTION, [["1"], ["2"]])
    tall = ml.layout([half, "\n", "b"])
    assert tall.caret([], 2)[1] > plain.caret([], 2)[1]
    # brackets do not stretch over a line's end
    assert ml.stretched_brackets(["(", half, "\n", ")"]) == {}


def test_a_remark_or_an_open_quote_ends_with_its_line() -> None:
    row = list('©no\nx"a\ny')
    assert text_places(row) == {1, 2, 6}
    editor = _editor("© a^\n")
    editor.insert("^")
    assert isinstance(editor.root[-1], Template)  # maths again on the next line


def test_a_bracket_is_paired_on_its_own_line() -> None:
    state = AppState()
    _type(state, "Prgm⏎abc)")
    assert _page(state).editor.linear() == "Prgm\n(abc)"


def test_backspace_joins_lines_and_undo_parts_them_again() -> None:
    state = AppState()
    _type(state, "Prgm⏎x")
    state.key_event("Arrow Left")
    state.key_event("Backspace")
    assert _page(state).editor.linear() == "Prgmx"
    state.key_event("z", ctrl=True)
    assert _page(state).editor.linear() == "Prgm\nx"


def test_pasted_text_keeps_its_lines_in_the_calculator_only() -> None:
    state = AppState()
    state.run_action("paste", "Prgm\r\n  Disp   1\r\n\r\nEndPrgm\r\n")
    assert _page(state).editor.linear() == "Prgm\nDisp 1\nEndPrgm"
    assert not _page(state).history  # nothing runs until Enter (NFR-SEC-002)
    editor = Editor()
    editor.paste(["a", "\n", "b"])  # copied lines, in an entry with one
    assert editor.linear() == "a:b"


@pytest.mark.parametrize("line", ["a:=1\nb:=a+1\nb^2", "a:=1:b:=a+1:b^2"])
def test_lines_and_colons_are_the_same_to_the_engine(line: str) -> None:
    state = AppState()
    page = _page(state)
    page.editor.insert_linear(line)
    state.key_event("Enter")
    assert page.history[-1].result.text == "4"


def test_a_picked_entry_comes_down_with_its_lines_and_the_document_keeps_them() -> None:
    state = AppState()
    _type(state, "Define f(x)=Func⏎Return x⏎EndFunc")
    state.key_event("Enter")
    page = calculator_on(loads(dumps(state.document)).current)
    assert page.history[-1].nodes == _page(state).history[-1].nodes
    for key in ("Arrow Up", "Arrow Up", "Enter"):
        state.key_event(key)
    assert _page(state).editor.linear() == "Define f(x)=Func\nReturn x\nEndFunc"


def test_the_latex_and_the_estimates_have_the_lines_too() -> None:
    row: Row = [*"ab\nc"]
    assert row_latex(row) == r"\begin{array}{l}ab \\ c\end{array}"
    assert position_near(row, 50.0) == 2


def test_a_lesson_takes_a_line_or_a_colon_and_points_to_return() -> None:
    """FR-TUT-003: `:` in a lesson is the end of a statement, typed either way; the `:` of
    `:=` and one in quotes are themselves. The ⏎ key glows for a new line."""
    assert (
        on_lines('Define p()=Prgm:Disp "a:b":a:=1:EndPrgm')
        == 'Define p()=Prgm\nDisp "a:b"\na:=1\nEndPrgm'
    )
    lesson = next(lesson for lesson in LESSONS if lesson.id == "program-that-asks")
    run = open_lesson(lesson)
    for act in lesson.steps[0].do:
        run.perform(act)
    assert _page(run.state).editor.linear() == "Define c()=Prgm\n\nEndPrgm"
    for char in 'Request "Radius",r':
        run.state.key_event(char, shift=char.isupper())
    press = run.press()
    assert press is not None
    assert press.key == "return"
    run.state.run_action("select", "return")
    assert run.session.step == 2
    run.state.key_event(":")  # and a colon in place of a line is no mistake
    assert run.session.hint == ""


def test_a_programs_question_is_asked_in_a_lesson() -> None:
    lesson = next(lesson for lesson in LESSONS if lesson.id == "program-that-asks")
    run = open_lesson(lesson)
    for step in lesson.steps:
        for act in step.do:
            run.perform(act)
    assert _page(run.state).history[-1].result.printed == ("Radius 3", "6*π", "9*π")
