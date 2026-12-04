# Requirements traced here: FR-CALC-004, FR-DEV-005, FR-DEV-007
"""The handheld keypad's shift with enter, left and right in a matrix, as Simon found them on a
TI-Nspire CX II (2026-12-05): shift, then enter adds a column; shift, then left selects the
cursor's row and shift, then right its column. The computer keyboard's keys are unchanged."""

from __future__ import annotations

from cassim.device.editor import Kind
from cassim.device.keys import Binding
from cassim.devices.nspire.keymap import COMPUTER, HANDHELD
from cassim.devices.nspire.pages.calculator import Calculator, calculator_on
from cassim.devices.nspire.ui.state import AppState


def _calculator(state: AppState) -> Calculator:
    return calculator_on(state.document.current)


def _keys(state: AppState, *keys: str) -> None:
    for key in keys:
        state.press_keypad(key)


def _matrix(state: AppState) -> Calculator:
    """[1,2;3,4] on the entry line, the cursor after the 4."""
    state.run(Binding("template", "matrix:2,2"))
    _keys(state, "1", "tab", "2", "tab", "3", "tab", "4")
    calculator = _calculator(state)
    assert calculator.editor.linear() == "[1,2;3,4]"
    return calculator


def test_the_keypad_shift_enter_adds_a_column_as_the_computer_shift_enter_does() -> None:
    assert HANDHELD["shift+enter"] == COMPUTER["shift+Enter"] == Binding("grid_add", "col")
    state = AppState()
    calculator = _matrix(state)
    _keys(state, "shift", "enter", "5")
    assert calculator.editor.linear() == "[1,2,;3,45,]"
    assert not calculator.history  # nothing was run


def test_the_keypad_shift_enter_does_nothing_outside_a_matrix() -> None:
    """Before 2026-12-05 the keypad had no shift+enter at all: it still changes nothing, runs
    nothing and leaves no undo step."""
    state = AppState()
    _keys(state, "1", "plus", "2")
    calculator = _calculator(state)
    depth = calculator.entry.depth
    _keys(state, "shift", "enter")
    assert calculator.editor.linear() == "1+2"
    assert not calculator.history
    assert calculator.entry.depth == depth


def test_the_computer_shift_enter_outside_a_matrix_leaves_no_undo_step() -> None:
    state = AppState()
    _keys(state, "7")
    calculator = _calculator(state)
    depth = calculator.entry.depth
    state.key_event("Enter", shift=True)
    state.key_event("Enter", alt=True)
    assert calculator.editor.linear() == "7"
    assert calculator.entry.depth == depth


def test_the_keypad_shift_left_selects_the_row_and_del_removes_it() -> None:
    state = AppState()
    calculator = _matrix(state)
    _keys(state, "shift", "left")
    assert calculator.editor.cell_sel == ("row", 1, 1)
    assert calculator.editor.selected_cells() == [2, 3]
    _keys(state, "del")
    assert calculator.editor.linear() == "[1,2]"


def test_the_keypad_shift_right_selects_the_column_and_copies_it_as_a_matrix() -> None:
    state = AppState()
    calculator = _matrix(state)
    _keys(state, "shift", "right")
    assert calculator.editor.cell_sel == ("col", 1, 1)
    assert calculator.editor.selected_cells() == [1, 3]
    _keys(state, "ctrl", "c")
    (copied,) = calculator.entry.clipboard.nodes
    assert getattr(copied, "kind", None) is Kind.MATRIX
    _keys(state, "del")
    assert calculator.editor.linear() == "[1;3]"


def test_a_selected_row_goes_in_one_del_even_after_a_template_in_its_cell() -> None:
    """The keypad's del takes a template before the cursor in one press; with a row selected
    it takes the row, and only the row."""
    state = AppState()
    state.run(Binding("template", "matrix:2,1"))
    _keys(state, "1", "tab", "ctrl", "div", "2", "right")  # a fraction in the second cell
    calculator = _calculator(state)
    _keys(state, "shift", "left", "del")
    assert calculator.editor.linear() == "[1]"


def test_shift_then_an_arrow_selects_characters_outside_a_matrix() -> None:
    state = AppState()
    _keys(state, "1", "2", "3", "shift", "left", "shift", "left")
    calculator = _calculator(state)
    assert calculator.editor.anchor == 3
    assert calculator.editor.span == (1, 3)
    assert calculator.editor.cell_sel is None


def test_the_computer_shift_arrows_still_select_characters_in_a_matrix() -> None:
    """A computer's shift+Left is not the keypad's: rows and columns there are shift+Up/Down
    and alt+shift+Left/Right (decision 0024)."""
    state = AppState()
    calculator = _matrix(state)
    state.key_event("ArrowLeft", shift=True)
    assert calculator.editor.cell_sel is None
    assert calculator.editor.span == (0, 1)
