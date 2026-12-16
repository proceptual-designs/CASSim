"""The ClassPad's 2D (template) input: Main's entry line as the shared maths editor (SDD-16
section 4.3, FR-CALC-004, FR-DEV-001). What the device does with each key is from the guide and
videos; the emulator check list (check 2, part K) has what is still a guess."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import flet as ft
import flet.canvas as cv
import pytest
from tests.devices.classpad.test_classpad_main import hard, started, type_entry

from cassim.device.editor import Template, linear_text
from cassim.device.editor_ast import result_row, row_from_text
from cassim.device.templates import SPECS, Kind, register, spec_of, using
from cassim.devices.classpad import keyboards, lessons
from cassim.devices.classpad.dialect import CLASSPAD
from cassim.devices.classpad.dialect.catalog import FOURIER_DEFAULT, FOURIER_DEFINITIONS
from cassim.devices.classpad.entry import TEMPLATES, Entry2D
from cassim.devices.classpad.ui import app as classpad_app
from cassim.devices.classpad.ui.app import ClassPadApp

NAME = CLASSPAD.name


def key(app: ClassPadApp, *names: str) -> None:
    """A computer's keys, as the page reports them (`shift+6` is the 6 key with Shift held)."""
    page: Any = app.page
    for name in names:
        shift = name.startswith("shift+")
        event = SimpleNamespace(
            key=name.removeprefix("shift+"), shift=shift, ctrl=False, alt=False, meta=False
        )
        app.on_key(event)  # ty: ignore[invalid-argument-type]
        page.run_tasks()


def tap(app: ClassPadApp, *labels: str) -> None:
    """Tap keys by label: on the soft keyboard showing, else the keypad or a hard key."""
    page: Any = app.page
    for label in labels:
        board = keyboards.keyboard(app.keyboard_name, capitals=app.capitals)
        found = [k for row in board.rows for k in row if k.label == label]
        app.press(found[0] if found else hard(label))
        page.run_tasks()


def last(app: ClassPadApp) -> tuple[str, str]:
    pair = app.area.pairs[-1]
    return pair.entry, pair.text


# ---- the dialect's line forms -------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "log(2,x)",
        "diff(x^(2),x)",
        "diff(x^(2),x,2)",
        "diff(x^(2),x,3)",
        "lim(sin(x),x,0)",
        "∫(x,x,0,1)",
        "∫(x,x)",
        "Σ(k,k,1,5)",
        "Π(k,k,1,5)",
        "root(8,3)",
        "abs(x)",
        "√(x)",
        "[[1,2][3,4]]",
    ],
)
def test_a_template_reads_and_writes_the_classpads_line_form(text: str) -> None:
    """Line text becomes one template, and the template writes the same text back."""
    row = row_from_text(text, NAME)
    assert len(row) == 1
    assert isinstance(row[0], Template)
    with using(NAME):
        assert linear_text(row) == text


def test_the_logarithms_base_comes_first_only_on_the_classpad() -> None:
    """`log(2,8)` is log base 2 of 8 on the ClassPad and log base 8 of 2 on the Nspire: the same
    template, each dialect's own line form."""
    classpad = row_from_text("log(2,8)", NAME)[0]
    nspire = row_from_text("log(2,8)")[0]
    assert isinstance(classpad, Template)
    assert isinstance(nspire, Template)
    assert (classpad.kind, nspire.kind) == (Kind.LOG, Kind.LOG)
    assert ["".join(map(str, slot)) for slot in classpad.slots] == ["2", "8"]  # base, value
    assert ["".join(map(str, slot)) for slot in nspire.slots] == ["8", "2"]
    assert linear_text([nspire]) == "log(2,8)"  # outside `using`, the shared table writes


def test_a_one_sided_limit_stays_a_call_when_read_and_is_written_from_the_template() -> None:
    row = row_from_text("lim(1/x,x,0,1)", NAME)
    assert not any(isinstance(n, Template) and n.kind is Kind.LIMIT for n in row)
    entry = Entry2D()
    entry.session.template("limit")
    for text in ("x", "0", "+"):
        entry.session.insert(text)
        entry.session.move("tab")
    entry.session.insert("x")
    assert entry.text() == "lim(x,x,0,1)"


def test_a_dialects_template_must_keep_the_kinds_slots() -> None:
    wrong = SPECS[Kind.FRACTION]  # two slots, where a root has one
    with pytest.raises(ValueError, match="must keep"):
        register("wrong", {Kind.ROOT: wrong})


def test_every_template_key_is_on_a_keyboard_and_names_a_template() -> None:
    labels = {
        k.label
        for name in ("Math1", "Math2", "Math3", "Trig", "Advance")
        for row in keyboards.keyboard(name).rows
        for k in row
    }
    assert set(TEMPLATES) <= labels
    entry = Entry2D()
    for label in TEMPLATES:
        entry.press(keyboards.Key(label, "?"))
        entry.session.insert("1")
        entry.session.move("end")
    assert "?" not in entry.text()  # each put in its template, not the key's line text


# ---- Main's entry line --------------------------------------------------------------------------


def test_main_starts_with_template_input_and_the_line_key_swaps_it() -> None:
    """Digest 2.4: the keyboard's Line key chooses line input; what is typed stays."""
    app = started(line=False)
    assert app.entry_line is app.math_entry
    assert not app.line_input
    tap(app, "■/■", "1", "▼", "2")
    assert app.entry_text() == "((1)/(2))"
    tap(app, "Line")
    assert app.line_input
    assert app.entry_line is app.entry
    assert app.entry.value == "((1)/(2))"
    tap(app, "Line")
    assert not app.line_input
    # text typed or kept with Line on stays text with it off (ClassPad check 2, K9)
    assert "".join(map(str, app.entry2d.editor.root)) == "((1)/(2))"
    tap(app, "EXE")
    assert last(app) == ("((1)/(2))", "1/2")
    assert app.entry_text() == ""


def test_the_fraction_key_never_takes_the_term_before_it_and_x_squared_types_text() -> None:
    """ClassPad check 2, K2 and K3: the fraction key puts a new empty fraction after the term,
    the cursor in its top (EXE then says Invalid Syntax); x² and x⁻¹ type `^2` and `^(-1)`."""
    app = started(line=False)
    tap(app, "√■", "1", "6")
    key(app, "Arrow Right", "+", "x")
    tap(app, "x²")
    assert app.entry_text() == "√(16)+x^2"
    key(app, "+", "1")
    assert app.entry_text() == "√(16)+x^2+1"
    tap(app, "Clear", "3", "x⁻¹")
    assert app.entry_text() == "3^(-1)"
    tap(app, "Clear", "1", "■/■", "2")
    assert app.entry_text() == "1*((2)/())"
    tap(app, "EXE")  # an error dialog, and the entry stays
    shell: Any = app.shell
    assert shell.notices[-1] == ("ERROR!", "Invalid Syntax")
    assert app.entry_text() == "1*((2)/())"
    tap(app, "Clear", "■/■", "1", "▶", "2")  # ▶ from the top leaves the fraction
    assert app.entry_text() == "((1)/())2"
    tap(app, "Clear", "■/■", "1", "▼", "2")
    assert app.entry_text() == "((1)/(2))"


def test_math1s_logarithm_and_nth_root_templates() -> None:
    app = started(line=False)
    tap(app, "log■(■)", "2")
    key(app, "Arrow Right", "8", "Enter")
    assert last(app) == ("log(2,8)", "3")
    tap(app, "ⁿ√■", "3")
    key(app, "Arrow Right", "8", "Enter")
    assert last(app) == ("root(8,3)", "2")
    tap(app, "log₁₀(■)", "1", "0", "0", "EXE")  # it types log(10, (check 2, K3)
    assert last(app) == ("log(10,100)", "2")  # the bracket left open is closed, and shown so
    tap(app, "|■|", "(−)", "3", "EXE")
    assert last(app) == ("abs(−3)", "3")


def test_math2s_calculus_templates_calculate() -> None:
    """The derivative, integral (with and without bounds), limit, sum and product templates."""
    app = started(line=False)
    app.show_keyboard("Math2")
    tap(app, "d/d■")
    key(app, "x", "Arrow Right", "x", "shift+6", "3", "Enter")
    assert last(app) == ("diff(x^3,x)", "3*x^2")
    tap(app, "d²/d■²")
    key(app, "x", "Arrow Right", "x", "shift+6", "3", "Enter")
    assert last(app) == ("diff(x^3,x,2)", "6*x")
    # ClassPad check 2, K4: the integral starts in the integrand, ▶ goes to the variable and
    # then out; the bounds are reached only by a tap
    tap(app, "∫")
    key(app, "x", "Arrow Right", "x", "Arrow Right", "+", "1")
    assert app.entry_text() == "∫(x,x)+1"
    tap(app, "Clear", "∫")
    editor = app.entry2d.editor
    app._place_entry([(0, 0)], 0, extend=False)  # a tap on the lower bound
    key(app, "0")
    app._place_entry([(0, 1)], 0, extend=False)
    key(app, "1")
    app._place_entry([(0, 2)], 0, extend=False)
    key(app, "x", "Arrow Right", "x", "Enter")
    assert last(app) == ("∫(x,x,0,1)", "1/2")
    assert editor.root == [] or app.entry_text() == ""
    tap(app, "∫")  # the bounds left empty: an indefinite integral
    key(app, "x", "Arrow Right", "x", "Enter")
    assert last(app) == ("∫(x,x)", "x^2/2")
    tap(app, "lim")  # variable, point, expression: no direction box (K4, K5)
    key(app, "x", "Arrow Right", "2", "Arrow Right", "x", "Enter")
    assert last(app) == ("lim(x,x,2)", "2")
    tap(app, "Σ")  # variable, lower, expression: ▶ passes the upper bound (K4)
    key(app, "k", "Arrow Right", "1", "Arrow Right", "k", "Arrow Left", "Arrow Left")
    key(app, "Arrow Left")
    assert app.entry2d.editor.path[-1][1] == 1  # ◀ back through them the same way
    tap(app, "Clear", "Σ")
    key(app, "k", "Arrow Right", "1")
    app._place_entry([(0, 2)], 0, extend=False)  # the upper bound by a tap
    key(app, "5", "Arrow Right", "k", "Enter")
    assert last(app) == ("Σ(k,k,1,5)", "15")
    tap(app, "Π")
    key(app, "k", "Arrow Right", "1")
    app._place_entry([(0, 2)], 0, extend=False)
    key(app, "5", "Arrow Right", "k", "Enter")
    assert last(app) == ("Π(k,k,1,5)", "120")


def test_a_matrix_key_puts_in_a_grid_of_boxes() -> None:
    app = started(line=False)
    app.show_keyboard("Math2")
    tap(app, "[■■;■■]")  # ▶ along a row, then out of the matrix (ClassPad check 2, K4)
    key(app, "1", "Arrow Right", "2", "Arrow Right", "5")
    assert app.entry_text() == "[[1,2][,]]5"
    tap(app, "Clear", "[■■;■■]")
    key(app, "1", "Arrow Right", "2", "Arrow Down", "4", "Arrow Left", "Arrow Left", "3")
    assert app.entry_text() == "[[1,2][3,4]]"
    key(app, "Enter")
    assert last(app)[1] == "[[1,2][3,4]]"
    tap(app, "[■ ■]")
    key(app, "1", "Arrow Right", "2")
    assert app.entry_text() == "[[1,2]]"
    tap(app, "Clear")
    tap(app, "[■;■]")
    key(app, "1", "Arrow Right", "2")  # ▶ from the top cell leaves
    assert app.entry_text() == "[[1][]]2"


def test_a_key_with_no_template_types_its_text_and_a_pair_leaves_the_cursor_inside() -> None:
    app = started(line=False)
    tap(app, "sin", "π", "( )", "2")
    assert app.entry_text() == "sin(π(2)"
    tap(app, "⌫", "⌫")
    assert app.entry_text() == "sin(π)"


def test_the_cursor_keys_and_clear_work_on_the_2d_line() -> None:
    app = started(line=False)
    tap(app, "1", "2", "◀", "3")
    assert app.entry_text() == "132"
    tap(app, "▶", "4")
    assert app.entry_text() == "1324"
    tap(app, "Clear")
    assert app.entry_text() == ""
    app.edit_action("undo")  # Clear can be taken back
    assert app.entry_text() == "1324"


def test_a_computers_keys_type_into_the_2d_line() -> None:
    """FR-DEV-001: letters, digits and symbols type; Backspace, the arrows, Home and End edit;
    Enter is EXE. A `^` opens an exponent."""
    app = started(line=False)
    key(app, "x", "shift+6", "2", "-", "1")  # `^` and `/` type text (ClassPad check 2, K21)
    assert app.entry_text() == "x^2-1"
    key(app, "Backspace", "4", "Home", "3")
    assert app.entry_text() == "3x^2-4"
    key(app, "End", "/", "2")
    assert app.entry_text() == "3x^2-4/2"
    tap(app, "Clear")
    tap(app, "■/■")
    key(app, "1", "Tab", "2", "shift+Tab", "7")  # Tab and Shift+Tab do nothing
    assert app.entry_text() == "((127)/())"
    tap(app, "Clear")
    key(app, "3", "x", "shift+6", "2", "Enter")
    assert last(app)[0] == "3x^2"
    key(app, "F5", "Shift")  # keys with no meaning here are ignored
    assert app.entry_text() == ""


def test_the_computers_keys_are_a_dialogs_or_the_text_fields_when_those_have_them() -> None:
    app = started(line=False)
    tap(app, "Line")
    key(app, "7")  # line input: the text field takes its own keys from the browser
    assert app.entry2d.empty
    tap(app, "Line")
    app.show_app("graph")
    assert app.two_d  # the Graph Editor's line takes templates too (check 2, K13)
    key(app, "7")
    assert app.entry2d.empty
    assert app.field.value == "7"
    tap(app, "Line")
    key(app, "8")  # with line input the Graph Editor's lines are text fields
    assert app.field.value == "7"


def test_edit_menu_items_act_on_the_2d_line() -> None:
    app = started(line=False)
    shell: Any = app.shell
    key(app, "a", "+", "1", "2")
    app.edit_action("copy")  # nothing selected: the whole line
    assert shell.clipboard == "a+12"
    key(app, "shift+Arrow Left", "shift+Arrow Left")
    app.edit_action("cut")
    assert (app.entry_text(), shell.clipboard) == ("a+", "12")
    app.edit_action("undo")
    assert app.entry_text() == "a+12"
    app.edit_action("undo")  # Undo/Redo: the second puts the change back
    assert app.entry_text() == "a+"
    app.edit_action("select_all")
    app.edit_action("delete")
    assert app.entry_text() == ""
    shell.clipboard = "x^2+1"
    app.edit_action("paste")
    app.page.run_tasks()  # ty: ignore[unresolved-attribute]
    assert app.entry_text() == "x^(2)+1"
    assert Kind.POWER in [getattr(n, "kind", n) for n in app.entry2d.editor.root]


def test_interactive_takes_the_2d_selection_or_the_place_of_the_cursor() -> None:
    app = started(line=False)
    key(app, "x", "shift+6", "2", "-", "1")
    app.edit_action("select_all")
    app.interact("factor")
    app.page.run_tasks()  # ty: ignore[unresolved-attribute]
    assert last(app) == ("factor(x^(2)-1)", "(x+1)*(x-1)")  # in this order (check 2, K11)
    key(app, "2", "×")
    key(app, "x", "+", "x")
    key(app, "shift+Arrow Left", "shift+Arrow Left", "shift+Arrow Left")
    app.interact("simplify")
    app.page.run_tasks()  # ty: ignore[unresolved-attribute]
    assert last(app)[0] == "2*simplify(x+x)"  # read back through the parser: its own `*`


def test_changing_a_history_entry_brings_it_back_as_templates() -> None:
    app = started(line=False)
    tap(app, "■/■", "1", "▼", "2", "EXE")
    key(app, "5", "Enter")
    app.start_editing(0)
    assert [getattr(n, "kind", n) for n in app.entry2d.editor.root] == [Kind.FRACTION]
    key(app, "+", "1", "Enter")
    assert [(p.entry, p.text) for p in app.area.pairs] == [("((1)/(2))+1", "3/2"), ("5", "5")]
    assert app.editing is None


def test_up_and_down_move_in_a_template_and_through_the_history_outside_one() -> None:
    app = started(line=False)
    key(app, "7", "Enter")
    tap(app, "■/■", "1", "▼")  # the cursor is in the denominator
    key(app, "Arrow Up", "2")
    assert app.entry_text() == "((21)/())"  # back in the numerator, at the same place
    assert app.editing is None
    tap(app, "Clear")
    key(app, "Arrow Up")  # the history: its last result is selected (CT10)
    assert (app.chosen, app.editing) == ((0, "result"), None)
    key(app, "Arrow Up", "Arrow Right")  # its entry, then a cursor in it
    assert app.editing == 0
    assert app.entry_text() == "7"
    key(app, "Escape")
    assert app.editing is None


def test_the_history_draws_entries_as_maths_with_template_input_and_as_text_with_line_input() -> (
    None
):
    app = started(line=False)
    tap(app, "■/■", "1", "▼", "2", "EXE")
    key(app, *"Define f(x)=x", "Enter")
    pairs = app.area.pairs
    assert isinstance(app._typed(pairs[0], 14, 15), cv.Canvas)
    assert isinstance(app._typed(pairs[1], 14, 15), ft.Text)  # not an expression: as typed
    tap(app, "Line")
    # how it was entered counts, not the Line key now (ClassPad check 2, K8)
    assert isinstance(app._typed(pairs[0], 14, 15), cv.Canvas)
    type_entry(app, "1/2")
    assert isinstance(app._typed(app.area.pairs[-1], 14, 15), ft.Text)
    tap(app, "Line")
    assert isinstance(app._typed(app.area.pairs[-1], 14, 15), ft.Text)


def test_a_tap_in_the_drawn_line_places_the_cursor_and_a_long_press_selects() -> None:
    app = started(line=False)
    key(app, "1", "2", "3")
    app._place_entry([], 1, extend=False)
    key(app, "x")
    assert app.entry_text() == "1x23"
    app._place_entry([], 4, extend=True)
    assert app.entry2d.selected_text() == "23"


def test_handheld_puts_the_2d_line_in_the_history_and_changes_an_entry_in_place() -> None:
    app = started(line=False)
    app.cassim_action("view:handheld")
    key(app, "7", "Enter")
    assert app.history.controls[-1] is app.math_entry
    app.start_editing(0)
    assert app.math_entry not in app.history.controls  # it is inside the pair being changed
    assert app.entry_text() == "7"


# ---- from Simon's check on the testing build (2026-12-04) ---------------------------------------


def test_an_operator_first_puts_ans_in_front_as_the_device_shows() -> None:
    """ClassPad Manager shows `ans+1` for `+1` typed on an empty line."""
    app = started(line=False)
    key(app, "x", "shift+6", "2", "Enter")
    key(app, "+", "1")
    assert app.entry_text() == "ans+1"
    key(app, "Enter")
    assert last(app) == ("ans+1", "x^2+1")
    key(app, "-", "1")  # a computer's minus: the negative sign too (digest 3.3)
    assert app.entry_text() == "-1"
    tap(app, "Clear", "−", "1")  # the minus key writes ans (check 2, K16; tutorials check)
    assert app.entry_text() == "ans−1"
    tap(app, "Clear", "(−)", "1")
    assert app.entry_text() == "−1"
    for label, shown in (("×", "ans×"), ("÷", "ans/"), ("^", "ans^"), ("■/■", "((□)/())")):
        tap(app, "Clear", label)
        assert app.entry_text().replace("((", "((□", 1) == shown


def test_line_input_keeps_ans_in_the_history_too() -> None:
    app = started()
    type_entry(app, "5")
    type_entry(app, "*2")
    assert last(app) == ("ans*2", "10")


def test_the_power_key_starts_in_the_exponent_and_the_keypads_caret_is_text() -> None:
    """ClassPad check 2, K15, K18 and follow-up 7: the power key starts in the exponent, with
    no ans even on an empty line; ◀ from the exponent's start goes to where the base is typed.
    The keypad's ^ types text, `ans^` on an empty line."""
    app = started(line=False)
    key(app, "5", "Enter")
    tap(app, "■^■")
    key(app, "3")
    assert app.entry_text() == "^(3)"
    tap(app, "Clear", "■^■", "◀", "2")
    assert app.entry_text() == "2^()"
    tap(app, "Clear", "■^■", "x", "◀", "2", "◀", "◀", "3")
    assert app.entry_text() == "3^(2x)"
    tap(app, "Clear", "^", "3")
    assert app.entry_text() == "ans^3"
    key(app, "Enter")
    assert last(app) == ("ans^3", "125")
    tap(app, "Clear")
    key(app, "2", "+")
    tap(app, "■^■", "◀")
    key(app, "y", "Arrow Right", "2")
    assert app.entry_text() == "2+y^(2)"
    tap(app, "Clear")
    key(app, "x")
    tap(app, "■^■", "4")
    assert app.entry_text() == "x^(4)"
    tap(app, "Clear")
    key(app, "(", "x", ")")
    tap(app, "■^■", "2")
    assert app.entry_text() == "(x)^(2)"


def test_the_matrix_keys_hint_says_template_and_the_page_owns_the_lines_keys() -> None:
    from cassim.devices import classpad  # noqa: PLC0415
    from cassim.devices.classpad.entry import KEYMAP  # noqa: PLC0415

    matrix = {k.label: k.tip for row in keyboards.MATH2.rows for k in row if k.label[0] == "["}
    assert matrix == {
        "[■ ■]": "1×2 row matrix; in a matrix, adds a column",
        "[■;■]": "2×1 column matrix; in a matrix, adds a row",
        "[■■;■■]": "2×2 square matrix; in a matrix, adds a row and a column",
    }
    # tools.publish tells the page to keep these from the browser: Tab moved its focus as well
    assert classpad.PROFILE.computer is KEYMAP
    assert {"Tab", "shift+Tab", "ArrowLeft", "Backspace"} <= set(KEYMAP)


# ---- from the batch's code review (2026-12-04) --------------------------------------------------


def test_the_numeric_keypads_digits_and_ctrl_shift_z_reach_the_2d_line() -> None:
    app = started(line=False)
    key(app, "Numpad 7", "Numpad Multiply", "Numpad 6", "Numpad Enter")
    assert last(app) == ("7*6", "42")
    key(app, "a", "+", "1")
    undo = SimpleNamespace(key="Z", shift=False, ctrl=True, alt=False, meta=False)
    redo = SimpleNamespace(key="Z", shift=True, ctrl=True, alt=False, meta=False)
    app.on_key(undo)  # ty: ignore[invalid-argument-type]
    assert app.entry_text() == "a+"
    app.on_key(redo)  # ty: ignore[invalid-argument-type]
    assert app.entry_text() == "a+1"


def test_interactive_on_a_template_beside_a_term_keeps_the_product() -> None:
    """`x|y|` reads `x*abs(y)` in line form: the `*` stays when the template is what
    Interactive acts on."""
    app = started(line=False)
    key(app, "x")
    tap(app, "|■|")
    key(app, "y", "Arrow Right", "Backspace")  # Backspace highlights the template
    assert app.entry2d.around_selection() == ("x*", "abs(y)", "")
    app.interact("simplify")
    app.page.run_tasks()  # ty: ignore[unresolved-attribute]
    assert last(app)[0] == "x*simplify(abs(y))"


def test_the_line_key_in_graph_and_table_leaves_the_graph_editors_caret() -> None:
    app = started(line=False)
    app.show_app("graph")
    app._set_entry("x^2")
    assert app.selection == (3, 3)
    tap(app, "Line")
    assert app.selection == (3, 3)  # Main's line changed input; this caret is the editor's
    tap(app, "+")
    assert app.field.value == "x^2+"


def test_an_open_menus_keys_are_not_the_entry_lines() -> None:
    app = started(line=False)
    key(app, "5")
    app._menu_shown(1)
    key(app, "Arrow Up", "Enter", "7")
    assert (app.entry_text(), app.area.pairs) == ("5", [])
    app._menu_shown(-1)
    key(app, "7")
    assert app.entry_text() == "57"


def test_a_tall_template_gets_a_taller_entry_box_in_computer_view() -> None:
    app = started(line=False)
    short = app.math_entry.height or 0
    app.show_keyboard("Math2")
    tap(app, "[■■;■■]")
    assert (app.math_entry.height or 0) > short > 0
    assert app.math_entry.content is app.entry_row  # one kept row: it stays scrolled


# ---- matrices that grow, and the DMS key (Simon, 2026-12-04) ------------------------------------


def test_a_matrix_key_in_a_matrix_makes_it_bigger() -> None:
    """The row matrix key adds a column, the column matrix key a row and the 2 by 2 key one of
    each; the cursor stays in its cell and what was typed stays."""
    app = started(line=False)
    app.show_keyboard("Math2")
    tap(app, "[■■;■■]")
    key(app, "1", "Arrow Right", "2")
    tap(app, "[■■;■■]")  # 3 by 3; the cursor goes to the new row's first cell (K6)
    key(app, "9")
    assert app.entry_text() == "[[1,2,][,,][9,,]]"
    tap(app, "Clear")
    tap(app, "[■ ■]", "[■ ■]", "[■ ■]")  # 1 by 4; the cursor in the new column's cell (K22)
    key(app, "7")
    assert app.entry_text() == "[[,,,7]]"
    tap(app, "Clear")
    tap(app, "[■;■]", "[■;■]", "[■;■]")  # 4 by 1, the cursor in the new row
    key(app, "4", "Arrow Up", "3", "Arrow Up", "2", "Arrow Up", "1", "Enter")
    assert last(app)[1] == "[[1][2][3][4]]"
    tap(app, "[■ ■]", "[■;■]")  # 2 by 2 from a row and a row more
    assert app.entry_text() == "[[,][,]]"
    app.edit_action("undo")  # one step back: the row matrix again
    assert app.entry_text() == "[[,]]"


def test_a_matrix_key_outside_a_matrix_still_starts_a_new_one() -> None:
    app = started(line=False)
    app.show_keyboard("Math2")
    tap(app, "[■ ■]")
    key(app, "1", "Arrow Right", "2", "Arrow Right", "+")
    tap(app, "[■ ■]")
    key(app, "3", "Arrow Right", "4")
    assert app.entry_text() == "[[1,2]]+[[3,4]]"


def test_the_three_box_key_enters_degrees_minutes_and_seconds() -> None:
    """Math1's DMS key (the user guide's dms entry; Simon, 2026-12-04): three boxes, the same
    as dms(3,5,6). An empty box is 0."""
    app = started(line=False)
    dms = keyboards.MATH1.rows[3][0]
    assert dms.enabled
    tap(app, dms.label)
    key(app, "3", "Arrow Right", "5", "Arrow Right", "6")  # the arrows go through the boxes
    assert app.entry_text() == "dms(3,5,6)"
    key(app, "Enter")  # exact in Standard (ClassPad check 2, K17)
    assert last(app) == ("dms(3,5,6)", "617/200")
    tap(app, dms.label)
    key(app, "3", "Enter")  # empty boxes count 0
    assert last(app) == ("dms(3)", "3")
    tap(app, dms.label)
    key(app, "2", "Arrow Right", "3", "0", "Enter")
    assert last(app) == ("dms(2,30)", "5/2")
    tap(app, dms.label)
    key(app, "2", "Arrow Right", "Arrow Right", "3", "6", "Arrow Left", "Arrow Left", "Arrow Left")
    key(app, "Arrow Left", "1", "Enter")  # back through the empty minutes box to the degrees
    assert last(app) == ("dms(21,0,36)", "2101/100")
    key(app, *"dms(3,5,6)", "Enter")  # the function typed in line form
    assert last(app)[1] == "617/200"
    tap(app, "Line", dms.label)  # with Line on the key types dms( (K17)
    assert app.entry.value == "dms("
    tap(app, "Clear", "Line")
    # the keypad's own arrows too (seen on a phone, 2026-12-04: ▶ left the template)
    tap(app, dms.label, "3", "▶", "5", "▶", "6")
    assert app.entry_text() == "dms(3,5,6)"
    tap(app, "◀", "◀", "◀", "◀", "1")  # back through the minutes to the degrees
    assert app.entry_text() == "dms(31,5,6)"


def test_a_long_2d_entry_moves_only_when_its_cursor_nears_an_edge(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = started(line=False)
    key(app, *"12345")
    assert app.entry_offset == 0  # it fits: nothing scrolls
    key(app, *("1234567890+" * 30))
    far = app.entry_offset
    assert far > 0
    # typing goes on a fifth of the room short of the edge, not at it (Simon, 2026-12-04)
    room = app._entry_room()
    assert getattr(app.entry_row.controls[1], "width", 0) == pytest.approx(room * 0.2)
    monkeypatch.setattr(classpad_app, "ENTRY_AHEAD", 0.0)
    key(app, "1", "Backspace")  # drawn again as it was before: the cursor at the edge
    assert far - app.entry_offset > room * 0.15  # the line used to end at the edge
    monkeypatch.undo()
    key(app, "1", "Backspace")
    assert app.entry_offset == pytest.approx(far, abs=5)
    far = app.entry_offset
    key(app, "Arrow Left", "Arrow Left")
    assert app.entry_offset == far  # the cursor is still well inside: the line stays put
    key(app, "Home")
    assert app.entry_offset == 0


# ---- from the review of the batch's second push (2026-12-04) -----------------------------------


def test_a_matrix_grows_from_inside_a_template_in_its_cell() -> None:
    app = started(line=False)
    app.show_keyboard("Math2")
    tap(app, "[■■;■■]", "■/■")
    key(app, "1")
    tap(app, "[■ ■]")  # the cursor is in the fraction's top: the matrix still gains a column,
    key(app, "5")  # and the cursor goes to its new cell (ClassPad check 2, K22)
    assert app.entry_text() == "[[((1)/()),,5][,,]]"


def test_the_entry_lines_room_allows_for_the_keypad_panel_and_a_hand_scroll_is_kept() -> None:
    app = started(line=False)
    room = app._entry_room()
    app.keypad_shown = True
    assert app._entry_room() < room
    app.keypad_shown = False
    key(app, *("1234567890+" * 30))
    assert app.entry_offset > 0
    app.toggle_line_input()
    app.toggle_line_input()  # the row is back on the page, unscrolled: it is scrolled again
    assert app.entry_offset > 0


# ---- ClassPad check 2, part K (the emulator, 2026-12-04) ---------------------------------------


def test_backspace_at_the_start_of_a_box_steps_out_and_leaves_the_template() -> None:
    """K7: in an empty root, Backspace moves before the root; the next ones delete what is
    before it; the root stays. After a template, the first press highlights it."""
    app = started(line=False)
    key(app, "1", "+")
    tap(app, "√■", "⌫", "⌫")
    assert app.entry_text() == "1√()"
    tap(app, "⌫")
    assert app.entry_text() == "√()"
    tap(app, "Clear", "1", "+", "√■", "4", "▶", "⌫")
    assert app.entry2d.editor.selected  # highlighted first
    tap(app, "⌫")
    assert app.entry_text() == "1+"


def test_the_piecewise_key_makes_rows_of_expression_and_condition() -> None:
    """K14 and G9a: rows of {expression, condition}; ▶ goes expression, condition, out; ▼ to
    the next row; an empty last condition is "otherwise"; the key inside adds a row; with Line
    on it types `piecewise(`, the condition first."""
    app = started(line=False)
    app.show_keyboard("Math3")
    tap(app, "{■■")
    key(app, "x", "Arrow Right", "x", ">", "0", "Arrow Down", "Arrow Left")  # ▼: same column
    tap(app, "(−)")
    key(app, "x")
    assert app.entry_text() == "piecewise(x>0,x,−x)"
    key(app, "Enter")
    assert last(app)[0] == "piecewise(x>0,x,−x)"
    tap(app, "{■■")
    key(app, "x", "^", "2", "Arrow Right", "x", "<", "0", "Arrow Down", "Arrow Left", "x")
    key(app, "Arrow Right")
    key(app, "x", ">", "=", "0")
    assert app.entry_text() == "piecewise(x<0,x^2,piecewise(x>=0,x,1/0))"
    key(app, "Enter")
    assert last(app)[1] == "Undefined"  # G9a, with x unassigned
    tap(app, "{■■", "{■■")  # the key inside adds a row
    grid = app.entry2d.editor.root[0]
    assert isinstance(grid, Template)
    assert len(grid.slots) == 6
    # check 3, M9: with rows 3 and 4 empty the last (empty) row is the otherwise: no 1/0
    rows = ["x", "x>0", "-x", "x<0", "", "", "", ""]
    with using("classpad"):
        written = spec_of(Kind.PIECEWISE).linear(rows, 2)
    assert written == "piecewise(x>0,x,piecewise(x<0,-x,piecewise(,,)))"
    tap(app, "Clear", "Line", "{■■")
    assert app.entry.value == "piecewise("


def test_up_and_down_reach_an_integrals_and_a_sums_bounds() -> None:
    """Simon, 2026-12-05 (CCP6): "had to use the mouse to get into the integral's limits". ▶
    passes the bounds, as on the device (check 2, K4); ▲ and ▼ reach them (a guess)."""
    app = started(line=False)
    app.show_keyboard("Math2")
    tap(app, "∫")
    key(app, "x", "Arrow Right", "x", "Arrow Left", "Arrow Left")  # back in the integrand
    key(app, "Arrow Up", "1", "Arrow Down", "Arrow Down", "0")
    key(app, "Arrow Up", "Arrow Right", "Arrow Right", "Enter")
    assert last(app) == ("∫(x,x,0,1)", "1/2")
    tap(app, "Σ")
    key(app, "k", "Arrow Right", "1", "Arrow Right", "k", "Arrow Up", "5")
    key(app, "Arrow Down", "Arrow Right", "Enter")
    assert last(app) == ("Σ(k,k,1,5)", "15")


def test_the_action_menus_integral_types_text_even_in_2d_input() -> None:
    """Tutorials check CT16: Action ▸ Calculation ▸ ∫ types `∫(`, not Math2's template."""

    app = started(line=False)
    app.insert_command(lessons.menu_item(("Action", "Calculation", "∫")))
    assert app.entry_text() == "∫("
    assert not any(isinstance(node, Template) for node in app.entry2d.editor.root)


def test_math1s_brace_key_makes_two_equations_and_a_box_for_the_variables() -> None:
    """CT14: `{■` is a brace of two rows and a box after a bar; ▼ goes to row 2 and ▶ from
    there to the variables; it is solved as `solve({…},{x,y})`."""
    app = started(line=False)
    tap(app, "{■")
    (node,) = app.entry2d.editor.root
    assert isinstance(node, Template)
    assert (node.kind, len(node.slots)) == (Kind.SOLVE_SYSTEM, 3)
    key(app, *"2x+y=7")
    tap(app, "▼")
    key(app, *"x-y=2")
    tap(app, "▶")
    key(app, *"x,y")
    assert app.entry_text() == "solve({2x+y=7,x-y=2},{x,y})"
    key(app, "Enter")
    assert last(app) == ("solve({2x+y=7,x-y=2},{x,y})", "{x=3,y=1}")


def test_right_at_the_end_of_the_first_equation_goes_to_the_variables() -> None:
    """Check 5 P21 (FR-CALC-004): in `{■`, ▶ at the end of row 1 goes to the variables' box
    after the bar, not to row 2; row 2 is reached by ▼."""
    app = started(line=False)
    tap(app, "{■")
    key(app, *"x+y=3")
    tap(app, "▶")
    key(app, "7")
    assert app.entry_text() == "solve({x+y=3,},{7})"


def test_the_history_keeps_the_brace_form_and_copy_gives_the_line_form() -> None:
    """Check 5 P23 (FR-CALC-004): `{x+y=3, x−y=1 | x,y}` EXE gives `{x=2,y=1}`; the history
    draws the entry as the brace and it stays one when changed; Copy gives `solve(…)`."""
    app = started(line=False)
    tap(app, "{■")
    key(app, *"x+y=3")
    tap(app, "▼")
    key(app, *"x-y=1")
    tap(app, "▶")
    key(app, *"x,y", "Enter")
    assert last(app) == ("solve({x+y=3,x-y=1},{x,y})", "{x=2,y=1}")
    drawn = result_row(app.area.pairs[0].entry, CLASSPAD.name)
    assert drawn is not None
    assert [getattr(n, "kind", n) for n in drawn] == [Kind.SOLVE_SYSTEM]
    app.press(hard("▲"))
    app.press(hard("▲"))
    tap(app, "Copy")
    assert app.shell.clipboard == "solve({x+y=3,x-y=1},{x,y})"
    app.start_editing(0)
    assert [getattr(n, "kind", n) for n in app.entry2d.editor.root] == [Kind.SOLVE_SYSTEM]
    assert app.entry_text() == "solve({x+y=3,x-y=1},{x,y})"


def test_the_brace_key_types_solve_with_line_on() -> None:
    """Check 5 P22 (FR-CPD-004): with Line on, Math1's `{■` types `solve(`."""
    app = started(line=False)
    tap(app, "Line", "{■")
    assert app.entry.value == "solve("


def test_the_advance_keyboards_gamma_and_fourier_keys_are_templates_that_calculate() -> None:
    """Check 3, N14: Γ(□) and F□(□)[□] are 2D templates; Γ(5) is 24 and F_x(t)[1] is 0, and
    they are kept as `gamma(5)` and `fourier(t,x,1,1)`."""
    app = started(line=False)
    app.show_keyboard("Advance")
    tap(app, "Γ")
    (node,) = app.entry2d.editor.root
    assert isinstance(node, Template)
    assert node.kind is Kind.GAMMA
    key(app, "5", "Enter")
    assert last(app) == ("gamma(5)", "24")
    tap(app, "ℱ")  # noqa: RUF001 (the key's label)
    key(app, "x", "Arrow Right", "t", "Arrow Right", "1")
    assert app.entry_text() == "fourier(t,x,1,1)"
    key(app, "Enter")
    assert last(app) == ("fourier(t,x,1,1)", "0")
    app.start_editing(1)  # the history reads it back as the template
    assert [getattr(n, "kind", n) for n in app.entry2d.editor.root] == [Kind.FOURIER]


def test_the_fourier_templates_copy_names_the_pure_math_definition() -> None:
    """Check 5 P24 (FR-CPD-001): F_x(t)[2] copies as `fourier(t,x,2,1)`: the third box is ω
    and the fourth argument is Advanced Format's named definition, Pure Math, the second of
    five; with no fourth argument Pure Math is used."""
    assert FOURIER_DEFINITIONS[FOURIER_DEFAULT] == "Pure Math"
    assert FOURIER_DEFINITIONS.index("Pure Math") == 1
    app = started(line=False)
    app.show_keyboard("Advance")
    tap(app, "ℱ")  # noqa: RUF001 (the key's label)
    key(app, "x", "Arrow Right", "t", "Arrow Right", "2", "Enter")
    assert last(app) == ("fourier(t,x,2,1)", "0")
    type_entry(app, "fourier(ⅇ^(-x^2),x,w)")
    assert last(app)[1] == "√π*ⅇ^(-w^2/4)"  # Pure Math: no 1/√(2π) in front


@pytest.mark.parametrize(
    ("entry", "result"),
    [
        ("gamma(1/2)", "√π"),
        ("gamma(5/2)", "3*√π/4"),
        ("gamma(x)", "gamma(x)"),
        ("fourier(ⅇ^(-x^2),x,w,0)", "ⅇ^(-w^2/4)*√2/2"),
        ("fourier(cos(x),x,w,1)", "π*delta(w-1)+π*delta(w+1)"),
    ],
)
def test_gamma_and_fourier_values(entry: str, result: str) -> None:
    app = started()
    type_entry(app, entry)
    assert last(app)[1] == result


def test_the_fourier_transform_of_a_sine_is_two_deltas_in_complex_mode() -> None:
    """Check 5 P25 (FR-CPD-001): `fourier(sin(x),x,w,1)` is Non-Real in Calc in Real mode
    and δ(w+1)·π·ⅈ−δ(w−1)·π·ⅈ in Cplx, which Copy writes with `delta(`."""
    app = started()
    type_entry(app, "fourier(sin(x),x,w,1)")
    assert app.area.pairs[-1].error == "Non-Real in Calc"
    app.tap_tool("Real")  # to Cplx
    type_entry(app, "fourier(sin(x),x,w,1)")
    assert last(app)[1] == "-ⅈ*π*delta(w-1)+ⅈ*π*delta(w+1)"


def test_the_2d_line_left_open_is_shown_closed_and_drawn_as_maths() -> None:
    """FR-CPD-001 (Simon on a Pixel 6): `factor(22/35` typed on the 2D line, then EXE, is
    calculated and the history shows `factor(22/35)` drawn as maths, not as plain text."""
    app = started(line=False)
    key(app, *"factor(22/35", "Enter")
    entry, text = last(app)
    assert entry == "factor(22/35)"
    assert text
    assert app.area.pairs[-1].error is None
    assert result_row(entry, CLASSPAD.name) is not None
    drawn = app._typed(app.area.pairs[-1], 14, 18)
    assert not isinstance(drawn, ft.Text)
