# Requirements traced here: FR-NOTE-001
"""The Notes page: text and Math Boxes (PLAN.md M4 4f, FR-NOTE-001; emulator notes N1-N5)."""

from typing import Any, cast

import flet as ft

from cassim.devices.nspire.document import PageKind, loads
from cassim.devices.nspire.pages.notes import ARROW, MAX_LENGTH, Notes, notes_of
from cassim.devices.nspire.ui.app import _NOTE_KEYS
from cassim.devices.nspire.ui.state import AppState
from cassim.devices.nspire.ui.views import CalculatorView
from cassim.doc.serialize import dumps


def _notes_page(state: AppState | None = None) -> tuple[AppState, Notes]:
    state = state or AppState()
    for key in ("F4", "4", "8"):  # Doc > Insert > Notes
        state.key_event(key)
    notes = state.notes
    assert notes is not None
    assert state.document.current.kind is PageKind.NOTES
    return state, notes


def test_doc_insert_adds_a_notes_page_that_is_not_a_stub_any_more() -> None:
    state, _ = _notes_page()
    state.run_action("open_menu", "doc")
    assert state.menu is not None
    insert = next(item for item in state.menu.root.items if item.label == "Insert")
    notes = next(item for item in insert.items if item.label == "Notes")
    assert notes.hint == ""  # no "not built yet"


def test_what_is_typed_in_the_box_is_the_page_and_is_saved() -> None:
    state, notes = _notes_page()
    state.run_action("notes_text", "0:Find the turning points.\nThen sketch.")
    state.run_action("notes_caret", "0:4,8")
    assert notes.text == "Find the turning points.\nThen sketch."
    assert (notes.start, notes.end) == (4, 8)
    again = notes_of(loads(dumps(state.document)).current)
    assert again is not None
    assert again.text == notes.text
    state.run_action("notes_text", "0:" + "x" * (MAX_LENGTH + 5))
    assert len(notes.text) == MAX_LENGTH


def test_the_keypad_types_at_the_cursor() -> None:
    state, notes = _notes_page()
    state.run_action("notes_text", "0:ab")
    state.run_action("notes_caret", "0:1,1")
    state.press_keypad("x")
    state.press_keypad("enter")  # a new line in text
    assert notes.text == "ax\nb"
    assert (notes.start, notes.end) == (3, 3)
    assert notes.pushed  # the view writes it back into its box
    state.press_keypad("del")
    assert notes.text == "axb"
    state.run_action("notes_caret", "0:0,2")  # a selection: typing replaces it
    state.run_action("insert", "Z")
    assert notes.text == "Zb"
    state.run_action("left")  # to the start
    state.run_action("delete")  # the character after the cursor
    assert notes.text == "b"


def test_a_math_box_works_out_and_opens_another() -> None:
    """N2: ctrl+M, `2+3`, Enter shows `2+3 ▶ 5` and a new empty box below; Esc on the empty
    box takes it away."""
    state, notes = _notes_page()
    state.key_event("m", ctrl=True)
    assert notes.block.math
    state.run_action("notes_text", "1:2+3")
    state.run_action("notes", "evaluate")
    assert notes.blocks[1].result == "5"
    assert f"2+3 {ARROW} 5" in notes.text
    assert len(notes.blocks) == 3
    assert notes.current == 2
    assert notes.block.math
    state.run_action("escape")
    assert len(notes.blocks) == 2
    again = notes_of(loads(dumps(state.document)).current)  # saved, and worked out on opening
    assert again is not None
    assert again.blocks[1].result == "5"


def test_a_math_box_uses_the_problems_variables_and_follows_them() -> None:
    """N5: a box holding a variable shows its value now, after a change on another page."""
    state = AppState()
    for char in "a:=4":
        state.key_event(char)
    state.key_event("Enter")
    state, notes = _notes_page(state)
    state.run_action("notes", "math_box")
    state.run_action("notes_text", "1:a^2")
    state.run_action("notes", "evaluate")
    assert notes.blocks[1].result == "16"
    state.prepare()
    state.run_action("prev_page")
    for char in "a:=5":
        state.key_event(char)
    state.key_event("Enter")
    state.prepare()
    state.run_action("next_page")
    state.prepare()  # shown again: worked out again
    assert notes.blocks[1].result == "25"


def test_approximate_and_evaluate_and_replace() -> None:
    state, notes = _notes_page()
    state.run_action("notes", "math_box")
    state.run_action("notes_text", "1:1/4")
    state.run_action("notes", "approximate")
    assert notes.blocks[1].result == "0.25"
    state.run_action("notes", "math_box")
    state.run_action("notes_text", "3:2*3")
    state.run_action("notes", "replace")
    assert not notes.blocks[3].math
    assert notes.blocks[3].text == "6"


def test_the_notes_menu_has_the_devices_places_with_the_unbuilt_items_greyed() -> None:
    """N1: Actions, Templates, Insert, Format, Math Box Options, Calculations."""
    state, notes = _notes_page()
    state.run_action("open_menu", "menu")
    assert state.menu is not None
    root = state.menu.root
    assert [item.label for item in root.items] == [
        "Actions",
        "Templates",
        "Insert",
        "Format",
        "Math box options",
        "Calculations",
    ]
    actions = root.items[0].items
    assert not actions[0].enabled  # Evaluate, outside a Math Box
    insert = root.items[2].items
    assert insert[0].enabled  # Math box
    assert not insert[1].enabled  # Chem box
    for key in ("3", "1"):  # Insert > Math box
        state.key_event(key)
    assert notes.block.math
    state.run_action("open_menu", "menu")
    assert state.menu is not None
    assert state.menu.root.items[0].items[0].enabled  # Evaluate, inside one


def test_while_a_box_has_the_keyboard_the_app_leaves_typing_to_it() -> None:
    """The app takes the keyboard for the calculator; on a Notes page whose box has the focus,
    typing, moving and its undo are the box's own. Enter, Esc, pages, menus and documents are
    not: Enter and Esc act on Math Boxes."""
    state, notes = _notes_page()
    state.run_action("notes_focus", "0")
    assert notes.focused
    for action in ("insert", "backspace", "left", "select_all", "copy", "paste", "undo"):
        assert action in _NOTE_KEYS
    for action in ("enter", "escape", "next_page", "open_menu", "dialog", "add_page"):
        assert action not in _NOTE_KEYS
    state.run_action("notes_focus", "-1")
    assert not notes.focused


def test_the_view_shows_a_box_per_block_and_writes_the_keypads_typing_back() -> None:
    state, notes = _notes_page()
    view = CalculatorView(state)
    view.refresh()
    box = view.notes_view.boxes[0]
    assert isinstance(box, ft.TextField)
    assert box.multiline
    assert any(control is view.notes_view.control for control in view.body.controls)
    reported: list[tuple[str, str]] = []
    view.notes_view.on_action = lambda action, arg: reported.append((action, arg))
    box.value = "typed"
    cast("Any", box.on_change)(ft.ControlEvent(name="change", control=box))
    assert reported == [("notes_text", "0:typed")]
    state.run_action("notes_text", "0:typed")
    state.run_action("notes_caret", "0:5,5")  # the box reports its cursor too
    view.refresh()
    state.run_action("insert", "!")  # the keypad
    view.refresh()
    assert view.notes_view.boxes[0].value == "typed!"
    assert not notes.pushed
    state.run_action("notes", "math_box")
    state.run_action("notes_text", "1:2+3")
    state.run_action("notes", "evaluate")
    view.refresh()
    assert len(view.notes_view.boxes) == 3
    assert not view.notes_view.boxes[1].multiline
