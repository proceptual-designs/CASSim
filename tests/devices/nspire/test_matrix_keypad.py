# Requirements traced here: FR-CALC-004, FR-DEV-005, FR-DEV-007
"""The handheld keypad in a matrix. Shift, then enter adds a column, as Simon found on a TI-Nspire
CX II (2026-12-05); shift, then an arrow selects cells (emulator run 9, R9-D4); return adds a
row, as TI's help says."""

from __future__ import annotations

from cassim.device.editor import Template
from cassim.device.keys import Binding
from cassim.devices.nspire.keymap import COMPUTER, HANDHELD
from cassim.devices.nspire.pages.calculator import Calculator, calculator_on
from cassim.devices.nspire.ui.state import AppState, Mode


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
    state.key_event("Enter", shift=True)  # alt+Enter starts a line: test_multiline_entry.py
    assert calculator.editor.linear() == "7"
    assert calculator.entry.depth == depth


def test_the_keypad_shift_arrows_select_cells_in_a_matrix() -> None:
    """Emulator run 9, R9-D4 (which takes back Simon's 2026-12-05 report from his CX II):
    shift, then left takes the cell's text, then cells along the row; shift, then up or down
    cells down a column; del on a whole row takes it out."""
    assert HANDHELD["shift+left"] == COMPUTER["shift+ArrowLeft"] == Binding("select_left")
    assert HANDHELD["shift+right"] == COMPUTER["shift+ArrowRight"] == Binding("select_right")
    assert HANDHELD["shift+down"] == COMPUTER["shift+ArrowDown"]
    state = AppState()
    calculator = _matrix(state)
    _keys(state, "shift", "left")
    assert calculator.editor.cell_sel is None
    assert calculator.editor.span == (0, 1)
    _keys(state, "shift", "left")
    assert calculator.editor.selected_cells() == [2, 3]
    _keys(state, "del")
    assert calculator.editor.linear() == "[1,2]"
    _keys(state, "ctrl", "esc")
    assert calculator.editor.linear() == "[1,2;3,4]"


def test_the_keypad_shift_down_selects_down_a_column() -> None:
    state = AppState()
    calculator = _matrix(state)
    calculator.editor.path[-1] = (0, 0)
    calculator.editor.pos = 1
    _keys(state, "shift", "down")
    assert calculator.editor.selected_cells() == [0, 2]
    _keys(state, "del")
    assert calculator.editor.linear() == "[2;4]"


# ---- the keypad's return adds a row, as alt+Enter (TI's help, not yet seen on the emulator) --


def test_the_keypad_return_adds_a_row_below_in_a_matrix() -> None:
    state = AppState(mode=Mode.HANDHELD)
    calculator = _matrix(state)
    _keys(state, "return", "5")
    assert calculator.editor.linear() == "[1,2;3,45;,]"
    assert not calculator.history  # nothing was run
    _keys(state, "ctrl", "esc", "ctrl", "esc")  # the 5, then the row
    assert calculator.editor.linear() == "[1,2;3,4]"


def test_the_keypad_return_adds_a_row_to_a_piecewise_template() -> None:
    state = AppState(mode=Mode.HANDHELD)
    state.run(Binding("template", "piecewise:2"))
    calculator = _calculator(state)
    template = calculator.editor.root[0]
    assert isinstance(template, Template)
    _keys(state, "return")
    assert len(template.slots) == 6


def test_the_keypad_return_does_nothing_outside_a_grid() -> None:
    state = AppState(mode=Mode.HANDHELD)
    _keys(state, "1", "plus", "2")
    calculator = _calculator(state)
    depth = calculator.entry.depth
    _keys(state, "return")
    assert calculator.editor.linear() == "1+2"
    assert not calculator.history
    assert calculator.entry.depth == depth


def test_the_keypad_return_still_chooses_in_a_menu() -> None:
    state = AppState(mode=Mode.HANDHELD)
    calculator = _matrix(state)
    _keys(state, "menu")
    assert state.menu is not None
    level = len(state.menu.levels)
    _keys(state, "return")  # 1 Actions opens
    assert state.menu is not None
    assert len(state.menu.levels) == level + 1
    assert calculator.editor.linear() == "[1,2;3,4]"


def test_the_keypad_return_adds_a_row_on_a_graphs_entry_line() -> None:
    """A piecewise function on a Graphs page: return and alt+Enter add a row there too."""
    state = AppState(mode=Mode.HANDHELD)
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    state.run(Binding("template", "piecewise:2"))
    editor = graphs.functions[graphs.active_index].editing.editor
    template = editor.root[0]
    assert isinstance(template, Template)
    _keys(state, "return")
    assert len(template.slots) == 6
    state.key_event("Enter", alt=True)
    assert len(template.slots) == 8


def test_shift_then_an_arrow_selects_characters_outside_a_matrix() -> None:
    state = AppState()
    _keys(state, "1", "2", "3", "shift", "left", "shift", "left")
    calculator = _calculator(state)
    assert calculator.editor.anchor == 3
    assert calculator.editor.span == (1, 3)
    assert calculator.editor.cell_sel is None


def test_the_computer_shift_arrows_select_characters_in_a_matrix() -> None:
    """Rows and columns are the computer's shift+Up/Down and alt+shift+Left/Right
    (decision 0024)."""
    state = AppState()
    calculator = _matrix(state)
    state.key_event("ArrowLeft", shift=True)
    assert calculator.editor.cell_sel is None
    assert calculator.editor.span == (0, 1)
