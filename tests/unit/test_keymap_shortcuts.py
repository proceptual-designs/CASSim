# Requirements traced here: FR-DEV-007, FR-DEV-001
"""Every ctrl shortcut with a letter or a digit works from both keyboards: the keypad (ctrl, then
the key) and a computer (one chord). Simon, 2026-11-14: ctrl, I on the keypad did nothing."""

import pytest

from cassim.device.menu import MenuItem
from cassim.devices.nspire.keymap import COMPUTER, HANDHELD
from cassim.devices.nspire.pages.calculator import calculator_of
from cassim.devices.nspire.ui.state import AppState


def shortcuts(keymap):
    return {
        k: v for k, v in keymap.items() if k.startswith("ctrl+") and len(k) == 6 and k[-1].isalnum()
    }


def test_both_keyboards_have_the_same_letter_and_digit_shortcuts():
    assert shortcuts(HANDHELD) == shortcuts(COMPUTER)


@pytest.mark.parametrize("key", ["i", "g", "r", "z", "l"])
def test_keypad_ctrl_then_a_letter_works(key):
    assert HANDHELD[f"ctrl+{key}"] == COMPUTER[f"ctrl+{key}"]


def test_keypad_ctrl_i_opens_the_application_list():
    state = AppState()
    state.press_keypad("ctrl")
    state.press_keypad("i")
    assert state.menu is not None
    rows = state.menu.view().rows
    assert [(row.key, row.label) for row in rows][:4] == [
        ("1", "Add Calculator"),
        ("2", "Add Graphs"),
        ("3", "Add Geometry"),
        ("4", "Add Lists & Spreadsheet"),
    ]
    state.press_keypad("4")
    assert state.document.current.kind == "spreadsheet"


def test_keyboard_ctrl_7_reaches_the_first_history_row():
    assert COMPUTER["ctrl+7"].action == "first_line"


@pytest.mark.parametrize(
    ("key", "arg"),
    [
        ("F1", "help"),
        ("alt+shift+c", "view:computer"),
        ("alt+shift+t", "view:tablet"),
        ("alt+shift+h", "view:handheld"),
    ],
)
def test_app_shortcuts_are_available_while_a_menu_is_open(key: str, arg: str) -> None:
    state = AppState()
    state.cassim_menu = lambda: MenuItem("CASSim")
    shown = []
    state.show_dialog = shown.append
    state.run_action("open_menu", "cassim")
    state.run(COMPUTER[key])
    assert shown == [arg]
    assert state.menu is None


# ---- computer keys that stand for keypad keys take its ctrl and shift layers (2026-12-05) ----


@pytest.mark.parametrize(
    ("chord", "keypad"),
    [
        ("ctrl+F4", "ctrl+doc"),
        ("shift+F4", "shift+doc"),
        ("ctrl+F2", "ctrl+menu"),
        ("ctrl+Escape", "ctrl+esc"),
        ("shift+Escape", "shift+esc"),
        ("ctrl+Enter", "ctrl+enter"),
        ("shift+Enter", "shift+enter"),
        ("shift+Tab", "shift+tab"),
        ("ctrl+ArrowUp", "ctrl+up"),
        ("ctrl+ArrowLeft", "ctrl+left"),
    ],
)
def test_a_computer_key_takes_its_keypad_keys_layers(chord: str, keypad: str) -> None:
    """FR-DEV-001: "Keyboard control should work the same as keypad control where reasonable
    (eg Ctrl-Doc)" (Simon, 2026-12-05)."""
    assert COMPUTER[chord] == HANDHELD[keypad]


def test_the_computer_keymaps_own_chords_come_first() -> None:
    """ctrl+Backspace deletes a word (the keypad's ctrl, then del clears the line)."""
    assert COMPUTER["ctrl+Backspace"] != HANDHELD["ctrl+del"]
    assert COMPUTER["ctrl+Backspace"].action == "delete_word_left"
    assert "shift+F2" not in COMPUTER  # the keypad's menu has no shift layer


def test_shift_f4_adds_a_problem_and_ctrl_f4_a_page() -> None:
    """Each asks which application, as the keypad's ctrl, then doc and shift, then doc do."""
    state = AppState()
    state.key_event("F4", ctrl=True)
    state.key_event("1")  # Add Calculator
    state.key_event("F4", shift=True)
    state.key_event("1")
    assert [problem for problem, _, _ in state.document.sorter()] == [0, 0, 1]


def test_ctrl_escape_undoes_and_shift_escape_redoes() -> None:
    state = AppState()
    for key in ("1", "Plus", "2"):
        state.key_event(key)
    calculator = calculator_of(state.document.current)
    assert calculator is not None
    state.key_event("Escape", ctrl=True)
    assert calculator.editor.linear() == "1+"
    state.key_event("Escape", shift=True)
    assert calculator.editor.linear() == "1+2"
