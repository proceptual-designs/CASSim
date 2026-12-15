# Requirements traced here: FR-CALC-004, FR-CALC-005, FR-DEV-005, FR-DOC-002
"""The Nspire's keypad, entry line, history and menus as emulator run 8 and the tutorials check
showed them (2026-12-04: `emulator-calc9-results.md` Part D and its follow-up, and
`nspire-tutorials-results.md`, in the evidence repository)."""

from __future__ import annotations

from cassim.device.editor import Editor, Kind, Template
from cassim.device.entry_session import EntryRules, EntrySession
from cassim.device.keys import Binding
from cassim.device.lessons import Mode, Type
from cassim.devices.nspire import lessons as N
from cassim.devices.nspire.menus import SYMBOLS
from cassim.devices.nspire.pages.calculator import Calculator, calculator_of, calculator_on
from cassim.devices.nspire.ui.state import AppState


def _calculator(state: AppState) -> Calculator:
    return calculator_on(state.document.current)


def _keys(state: AppState, *keys: str) -> None:
    for key in keys:
        state.press_keypad(key)


def _type(state: AppState, text: str) -> None:
    for char in text:
        state.key_event(char)


def _nspire_editor() -> Editor:
    return EntrySession(rules=EntryRules(nspire=True)).editor


# ---- 1 and 2: the ÷ key, Ans, and the history ---------------------------------------------------


def test_the_divide_key_types_a_slash_and_the_history_stacks_it() -> None:
    """T1: the ÷ key types `/` on one line; after enter the history draws the fractions
    stacked, while the entry's text stays as typed."""
    state = AppState()
    _keys(state, "1", "div", "3", "plus", "1", "div", "6")
    calculator = _calculator(state)
    assert calculator.editor.linear() == "1/3+1/6"
    assert not any(isinstance(node, Template) for node in calculator.editor.root)
    _keys(state, "enter")
    entry = calculator.history[-1]
    assert entry.text == "1/3+1/6"
    assert entry.result.text == "1/2"
    fractions = [n for n in entry.nodes if isinstance(n, Template) and n.kind is Kind.FRACTION]
    assert len(fractions) == 2
    assert "frac" in entry.latex


def test_an_operator_on_an_empty_line_writes_ans_and_the_history_shows_its_value() -> None:
    """T2 and T6: ÷ or − first on a line writes `Ans/` or `Ans−` at once; the history shows the
    value Ans had (`180/9`, `56-6`)."""
    state = AppState()
    _keys(state, "1", "2", "times", "1", "5", "enter", "div")
    calculator = _calculator(state)
    assert calculator.editor.linear() == "Ans/"
    _keys(state, "9", "enter")
    assert (calculator.history[-1].text, calculator.history[-1].result.text) == ("180/9", "20")
    _keys(state, "7", "times", "8", "enter", "minus")
    assert calculator.editor.linear() == "Ans-"
    _keys(state, "6", "enter")
    assert (calculator.history[-1].text, calculator.history[-1].result.text) == ("56-6", "50")


def test_an_empty_enter_runs_the_last_entry_again_with_the_new_ans() -> None:
    """R8-D2 H6 c and e: `3`, `ans+1`, then empty enters give `3+1`, `4+1`, `5+1`."""
    state = AppState()
    _type(state, "3")
    state.key_event("Enter")
    _type(state, "ans+1")
    state.key_event("Enter")
    state.key_event("Enter")
    state.key_event("Enter")
    calculator = _calculator(state)
    assert [(e.text, e.result.text) for e in calculator.history[1:]] == [
        ("3+1", "4"),
        ("4+1", "5"),
        ("5+1", "6"),
    ]


# ---- 3: a menu pastes both brackets; a typed ) steps over -----------------------------------


def test_solve_from_the_menu_pastes_both_brackets_and_a_typed_bracket_steps_over() -> None:
    """T4: Menu 3 1 types `solve()` with the cursor inside; `x+5=2,x)` then gives
    `solve(x+5=2,x)` with no doubled bracket."""
    state = AppState()
    state.key_event("F2")
    _keys(state, "3", "1")
    calculator = _calculator(state)
    assert calculator.editor.linear() == "solve()"
    assert calculator.editor.pos == len("solve(")
    _type(state, "x+5=2,x)")
    assert calculator.editor.linear() == "solve(x+5=2,x)"
    state.key_event("Enter")
    assert calculator.history[-1].result.text == "x=-3"


def test_a_typed_bracket_closes_an_inner_one_before_stepping_over() -> None:
    """Only a balanced line steps over: in `solve((x+1|)` the `)` closes the inner bracket."""
    editor = _nspire_editor()
    editor.insert_linear("solve(▮)", "▮")
    editor.insert_text("(x+1)")
    assert editor.linear() == "solve((x+1))"
    assert editor.pos == len("solve((x+1)")
    editor.insert_text(")")
    assert editor.linear() == "solve((x+1))"
    assert editor.pos == len(editor.root)


def test_a_typed_bracket_comes_with_its_pair_and_steps_over_it() -> None:
    """Run 9, R9-D2: in `solve(|)` the typed `(` shows its `)` at once; `x+1`, then `)` steps
    over the inner one and a second `)` over the pasted one."""
    editor = _nspire_editor()
    editor.insert_linear("solve(▮)", "▮")
    editor.insert_text("(")
    assert editor.linear() == "solve(())"
    assert editor.pos == len("solve((")
    editor.insert_text("x+1")
    assert editor.linear() == "solve((x+1))"
    editor.insert_text(")")
    assert editor.pos == len("solve((x+1)")
    editor.insert_text(")")
    assert editor.linear() == "solve((x+1))"
    assert editor.pos == len(editor.root)


def test_a_stray_closing_bracket_adds_an_opening_one_at_the_start() -> None:
    """Run 9, R9-D2: `abc)` shows `(abc)`; Left, then `)` gives `((abc))` with no step-over
    (the cursor between the two closing brackets)."""
    editor = _nspire_editor()
    editor.insert_text("abc)")
    assert editor.linear() == "(abc)"
    assert editor.pos == len("(abc)")
    editor.left()
    editor.insert_text(")")
    assert editor.linear() == "((abc))"
    assert editor.pos == len("((abc)")


def test_backspace_deletes_one_bracket_of_a_typed_pair() -> None:
    """Simon, 2026-12-16: backspace takes only the bracket before the cursor, so `f(x+1)` can be
    edited to `f(x+1` and closed again (the emulator deletes both, run 10, R10-B5). An empty
    typed pair still goes together: `(` then backspace leaves nothing."""
    editor = _nspire_editor()
    editor.insert_text("(")
    editor.backspace()
    assert editor.linear() == ""
    editor.insert_text("(2+3")
    assert editor.linear() == "(2+3)"
    editor.home()
    editor.right()
    editor.backspace()
    assert (editor.linear(), editor.pos) == ("2+3)", 0)
    editor = _nspire_editor()
    editor.insert_text("2+3)")  # a stray `)` makes `(2+3)`
    assert editor.linear() == "(2+3)"
    editor.backspace()
    assert (editor.linear(), editor.pos) == ("(2+3", len("(2+3"))
    editor = _nspire_editor()
    editor.insert_text("(x")
    editor.right()  # past the `)` the `(` brought
    editor.backspace()
    assert (editor.linear(), editor.pos) == ("(x", 2)


def test_deleting_the_close_bracket_of_f_of_x_plus_1_leaves_the_open_one() -> None:
    """`f(x+1)`, backspace after the `)`: `f(x+1`, drawn with the `(` alone; `)` closes it again."""
    editor = _nspire_editor()
    editor.insert_text("f(x+1")
    editor.insert_text(")")  # steps over the `)` the `(` brought
    assert (editor.linear(), editor.pos) == ("f(x+1)", 6)
    editor.backspace()
    assert (editor.linear(), editor.pos) == ("f(x+1", 5)
    assert editor.missing_closers() == ")"
    assert "(" in editor.latex()
    assert ")" not in editor.latex()
    editor.insert_text(")")
    assert (editor.linear(), editor.pos) == ("f(x+1)", 6)


def test_deleting_the_open_bracket_leaves_the_close_one_and_a_typed_open_closes_it() -> None:
    """`f(|x+1)`, backspace: `fx+1)`; `(` typed there is one bracket, not a new pair."""
    editor = _nspire_editor()
    editor.insert_text("f(x+1)")
    editor.home()
    editor.right()
    editor.right()
    editor.backspace()
    assert (editor.linear(), editor.pos) == ("fx+1)", 1)
    assert ")" in editor.latex()
    editor.insert_text("(")
    assert (editor.linear(), editor.pos) == ("f(x+1)", 2)
    editor.insert_text("(")  # balanced again: a typed `(` brings its `)`
    assert editor.linear() == "f(()x+1)"


def test_a_line_with_a_lone_bracket_is_entered_as_the_handheld_enters_it() -> None:
    """Enter closes an open bracket at the end (`f(x+1` is `f(x+1)`, as on the handheld) and a
    `)` with nothing to close is a syntax error."""
    state = AppState()
    calculator = _calculator(state)
    _type(state, "f(x):=x^2")
    _keys(state, "right", "enter")
    _type(state, "f(x+1)")
    _keys(state, "del")
    assert calculator.editor.linear() == "f(x+1"
    _keys(state, "enter")
    assert calculator.history[-1].text == "f(x+1)"
    assert state.screen().error is None
    _type(state, "f(x+1)")
    for _ in "x+1)":
        _keys(state, "left")
    _keys(state, "del")
    assert calculator.editor.linear() == "fx+1)"
    _keys(state, "enter")
    assert state.screen().error is not None


def test_undo_brings_back_a_deleted_bracket() -> None:
    state = AppState()
    calculator = _calculator(state)
    _type(state, "f(x+1)")
    _keys(state, "del")
    assert calculator.editor.linear() == "f(x+1"
    _keys(state, "ctrl", "esc")
    assert calculator.editor.linear() == "f(x+1)"
    _keys(state, "del")  # the pair is a pair again: only the `)` goes
    assert calculator.editor.linear() == "f(x+1"


def test_backspace_on_a_pasted_bracket_takes_only_that_one() -> None:
    """A bracket a menu pasted, or one in a line not typed as a pair, is deleted alone."""
    editor = _nspire_editor()
    editor.paste(list("solve()"))
    editor.backspace()
    assert editor.linear() == "solve("


def test_a_bracket_in_quotes_is_not_paired() -> None:
    editor = _nspire_editor()
    editor.insert_text('"a(')
    assert editor.linear() == '"a('


def test_other_devices_editors_do_not_step_over() -> None:
    editor = Editor()
    editor.insert_linear("f(▮)", "▮")
    editor.insert_text(")")
    assert editor.linear() == "f())"


def test_the_catalog_and_the_variable_list_paste_a_function_with_its_brackets() -> None:
    """R8-D2 item 7 (a Catalog paste has its brackets, the cursor inside); a user function from
    the var key comes the same way (run 7, R7-B11 on a Graphs page)."""
    state = AppState()
    state.press_keypad("catalog")
    _type(state, "ni")
    state.key_event("Enter")
    calculator = _calculator(state)
    assert calculator.editor.linear() == "nInt()"
    assert calculator.editor.pos == len("nInt(")
    calculator.editor.clear()
    _type(state, "f(x):=x^2")
    state.key_event("Enter")
    state.press_keypad("var")
    state.key_event("Enter")
    assert calculator.editor.linear() == "f()"


def test_define_and_delete_variable_paste_their_command_and_a_space() -> None:
    """T3 and R8-D2 item 7: Actions is 1, Delete Variable 3; `DelVar a` gives Done."""
    state = AppState()
    _type(state, "a:=5")
    state.key_event("Enter")
    state.key_event("F2")
    _keys(state, "1", "3")
    calculator = _calculator(state)
    assert calculator.editor.linear() == "DelVar "
    _type(state, "a")
    state.key_event("Enter")
    assert calculator.history[-1].result.text == "Done"
    state.key_event("F2")
    _keys(state, "1", "1")
    assert calculator.editor.linear() == "Define "


# ---- 4: undo from the keypad ----------------------------------------------------------------


def test_keypad_ctrl_then_esc_undoes_one_step_and_menu_then_esc_keeps_the_entry() -> None:
    """T5 and R8-FU-6: ctrl, esc takes back one key (`2+3` to `2+`); ctrl Z undoes and ctrl Y
    redoes (R8-D2 H1 k); menu then esc closes the menu and keeps the entry."""
    state = AppState()
    _keys(state, "2", "plus", "3")
    calculator = _calculator(state)
    _keys(state, "menu", "esc")
    assert state.menu is None
    assert calculator.editor.linear() == "2+3"
    _keys(state, "esc")
    assert calculator.editor.linear() == "2+3"
    _keys(state, "ctrl", "esc")
    assert calculator.editor.linear() == "2+"
    _keys(state, "ctrl", "y")
    assert calculator.editor.linear() == "2+3"
    _keys(state, "ctrl", "z")
    assert calculator.editor.linear() == "2+"


def test_a_lesson_lets_undo_take_back_typing_but_not_an_earlier_answer() -> None:
    state = AppState()
    state.replace_document(N.start_document(state, N.FIRST_CALCULATION.start))
    run = N.LessonRun(state, N.FIRST_CALCULATION, Mode.GUIDE)
    state.gate = run
    _keys(state, "1", "div", "3", "plus")
    _keys(state, "ctrl", "esc")
    assert run.entry() == "1/3"
    assert run.session.next_act == Type("1/3+1/6")
    _keys(state, "plus", "1", "div", "6", "enter")
    assert run.session.step == 2
    _keys(state, "ctrl", "esc")  # nothing typed: it would undo the answer, so it is refused
    assert len(calculator_on(state.document.current).history) == 1
    assert run.session.hint


# ---- 5: ctrl with an arrow changes page, and undo goes back over it -----------------------


def test_page_moves_are_undo_steps_before_the_pages_own() -> None:
    """R8-D2 H1 i: `abc`, Home, `x`, ctrl+Left, ctrl+Right; ctrl+Z goes back to the other page,
    then here again, then `abc`, then an empty line."""
    state = AppState()
    state.run_action("add_page", "calculator")
    _type(state, "abc")
    state.key_event("Home")
    _type(state, "x")
    calculator = _calculator(state)
    assert calculator.editor.linear() == "xabc"
    state.key_event("ArrowLeft", ctrl=True)
    assert state.document.page == 0
    state.key_event("ArrowRight", ctrl=True)
    assert state.document.page == 1
    state.key_event("z", ctrl=True)
    assert state.document.page == 0
    state.key_event("z", ctrl=True)
    assert state.document.page == 1
    assert calculator.editor.linear() == "xabc"
    state.key_event("z", ctrl=True)
    assert calculator.editor.linear() == "abc"
    state.key_event("z", ctrl=True)
    assert calculator.editor.linear() == ""
    assert state.document.page == 1
    state.key_event("y", ctrl=True)  # redo comes back the same way
    assert calculator.editor.linear() == "abc"


def test_typing_after_a_page_move_is_undone_before_the_move() -> None:
    state = AppState()
    state.run_action("add_page", "calculator")
    state.key_event("ArrowLeft", ctrl=True)
    _type(state, "7")
    state.key_event("z", ctrl=True)
    assert state.document.page == 0
    assert _calculator(state).editor.linear() == ""
    state.key_event("z", ctrl=True)
    assert state.document.page == 1


def test_typing_more_digits_after_leaving_and_coming_back_is_undone_before_the_move() -> None:
    """FR-DOC-002: `12`, ctrl+Right, ctrl+Left, `3`; ctrl+Z takes back the `3` first, though
    digits typed in a run are otherwise one undo step."""
    state = AppState()
    state.run_action("add_page", "calculator")
    state.key_event("ArrowLeft", ctrl=True)
    _type(state, "12")
    state.key_event("ArrowRight", ctrl=True)
    state.key_event("ArrowLeft", ctrl=True)
    _type(state, "3")
    assert _calculator(state).editor.linear() == "123"
    state.key_event("z", ctrl=True)
    assert state.document.page == 0
    assert _calculator(state).editor.linear() == "12"


def test_ctrl_8_and_ctrl_2_go_to_the_start_and_end_of_the_line() -> None:
    """R8-D2 H7 b."""
    state = AppState()
    _type(state, "ab+cd")
    state.key_event("8", ctrl=True)
    _type(state, "q")
    state.key_event("2", ctrl=True)
    _type(state, "q")
    assert _calculator(state).editor.linear() == "qab+cdq"


# ---- 6: forward Delete in front of a fraction ---------------------------------------------


def test_forward_delete_selects_a_fraction_then_keeps_its_numerator() -> None:
    """R8-D1 F5 T3 f: Delete in front of `7/9` selects it; a second leaves `7`, selected, so
    typing replaces it; Delete at the end of the line does nothing."""
    state = AppState()
    state.key_event("/", ctrl=True)
    _type(state, "7")
    state.key_event("Tab")
    _type(state, "9")
    state.key_event("Tab")
    _type(state, "+3")
    calculator = _calculator(state)
    state.key_event("Delete")  # at the end: nothing
    assert calculator.editor.linear() == "((7)/(9))+3"
    state.key_event("Home")
    state.key_event("Delete")
    assert calculator.editor.linear() == "((7)/(9))+3"
    assert calculator.editor.selection()
    state.key_event("Delete")
    assert calculator.editor.linear() == "7+3"
    _type(state, "q")
    assert calculator.editor.linear() == "q+3"


# ---- 7: adding matrix rows and columns, and piecewise rows --------------------------------


def test_alt_return_adds_a_row_below_and_shift_return_a_column_to_the_right() -> None:
    """R8-D1 F5 T8 c: from the last cell of [1 2; 3 4] the cursor stays in its cell."""
    state = AppState()
    state.run(Binding("template", "matrix:2,2"))
    for value in "1234":
        _type(state, value)
        if value != "4":
            state.key_event("Tab")
    state.key_event("Enter", alt=True)
    _type(state, "5")
    calculator = _calculator(state)
    assert calculator.editor.linear() == "[1,2;3,45;,]"
    state.key_event("Enter", shift=True)
    _type(state, "6")
    assert calculator.editor.linear() == "[1,2,;3,456,;,,]"


def test_alt_return_in_a_piecewise_template_adds_a_row_and_moves_into_it() -> None:
    """R8-D2 T7: alt+Return in the last condition adds a row; the cursor is in its value."""
    editor = _nspire_editor()
    editor.insert_template(Kind.PIECEWISE, (2, 2))
    editor.tab()
    editor.tab()
    editor.tab()  # the last condition
    editor.add_grid_line("row")
    template = editor.root[0]
    assert isinstance(template, Template)
    assert len(template.slots) == 6
    assert editor.path == [(0, 4)]


# ---- 8: Recall Definition -----------------------------------------------------------------


def test_recall_definition_lists_only_functions_and_pastes_the_definition() -> None:
    """R8-D2 item 5: only `f` is offered (not a, l, m); it pastes `Define f(x)=x²`, not run."""
    state = AppState()
    for text in ("a:=3", "l:={1,2}", "m:=[1,2;3,4]", "f(x):=x^2"):
        _type(state, text)
        state.key_event("Enter")
    state.key_event("F2")
    _keys(state, "1", "2")
    menu = state.screen().menu
    assert menu is not None
    assert [row.label for row in menu.rows] == ["f(x)"]
    state.key_event("Enter")
    calculator = _calculator(state)
    assert calculator.editor.linear() == "Define f(x)=x^(2)"
    assert len(calculator.history) == 4


def test_recall_definition_with_no_functions_offers_nothing_to_paste() -> None:
    state = AppState()
    state.key_event("F2")
    _keys(state, "1", "2")
    menu = state.screen().menu
    assert menu is not None
    assert [row.label for row in menu.rows] == ["(none)"]
    state.key_event("Enter")
    assert _calculator(state).editor.linear() == ""


# ---- 9 to 11 ------------------------------------------------------------------------------


def test_the_insert_key_does_nothing() -> None:
    """Simon, 2026-12-04: there is no overwrite mode; typing always inserts."""
    state = AppState()
    assert state.binding_for("Insert") is None
    _type(state, "abc")
    state.key_event("Home")
    state.key_event("Insert")
    _type(state, "x")
    assert _calculator(state).editor.linear() == "xabc"


def _marked(build: list[str | Binding], lefts: int) -> str:
    editor = _nspire_editor()
    for step in build:
        if isinstance(step, Binding) and step.action == "template":
            editor.insert_template(Kind(step.arg))
        elif isinstance(step, Binding):
            getattr(editor, step.action)()
        else:
            editor.insert_text(step)
    for _ in range(lefts):
        editor.left()
    editor.insert("q")
    return editor.linear()


def test_left_arrow_step_units() -> None:
    """R8-FU-7: π and ᴇ are one step; an exponent costs three (into its end, past the 2, out the
    front); a fraction three, entering the numerator at its end, never the denominator."""
    assert [_marked(["2π+1"], n) for n in (1, 2, 3, 4)] == ["2π+q1", "2πq+1", "2qπ+1", "q2π+1"]
    assert [_marked(["2ᴇ3"], n) for n in (1, 2, 3)] == ["2ᴇq3", "2qᴇ3", "q2ᴇ3"]
    power = ["x^2", Binding("right"), "+1"]
    assert [_marked(power, n) for n in range(1, 7)] == [
        "x^(2)+q1",
        "x^(2)q+1",
        "x^(2q)+1",
        "x^(q2)+1",
        "xq^(2)+1",
        "qx^(2)+1",
    ]
    fraction = [Binding("template", "fraction"), "1", Binding("tab"), "2", Binding("tab"), "+3"]
    assert [_marked(fraction, n) for n in range(1, 8)] == [
        "((1)/(2))+q3",
        "((1)/(2))q+3",
        "((1q)/(2))+3",
        "((q1)/(2))+3",
        *["q*((1)/(2))+3"] * 3,
    ]


def test_shift_up_and_down_do_nothing_to_a_picked_history_row() -> None:
    """R8-FU-9."""
    state = AppState()
    for text in ("expand((x+1)*(x+2))", "2+3"):
        _type(state, text)
        state.key_event("Enter")
    calculator = _calculator(state)
    for _ in range(3):
        state.key_event("ArrowUp")
    assert calculator.recall == (0, "result")
    for key in ("ArrowUp", "ArrowDown"):
        state.key_event(key, shift=True)
        assert calculator.recall == (0, "result")


def test_the_pi_key_opens_the_small_symbol_pop_up() -> None:
    """R8-D2 H7 a: π ⅈ ∞ ⅇ θ, then ° ʳ ᵍ and a minute mark; Return on π types π."""
    state = AppState()
    state.press_keypad("pi")
    menu = state.screen().menu
    assert menu is not None
    assert menu.title == SYMBOLS.label
    assert [row.label for row in menu.rows][:5] == ["π", "ⅈ", "∞", "ⅇ", "θ"]
    state.key_event("Enter")
    calculator = calculator_of(state.document.current)
    assert calculator is not None
    assert calculator.editor.linear() == "π"
