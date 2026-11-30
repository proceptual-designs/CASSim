# Requirements traced here: FR-NOTE-001
"""The Notes page, text only (PLAN.md M4 4f, FR-NOTE-001)."""

from typing import Any, cast

import flet as ft

from cassim.devices.nspire.document import PageKind, loads
from cassim.devices.nspire.pages.notes import MAX_LENGTH, Notes, notes_of
from cassim.devices.nspire.ui.app import _NOTE_KEYS
from cassim.devices.nspire.ui.state import AppState
from cassim.devices.nspire.ui.views import CalculatorView
from cassim.doc.serialize import dumps


def _notes_page() -> tuple[AppState, Notes]:
    state = AppState()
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
    state.run_action("notes_text", "Find the turning points.\nThen sketch.")
    state.run_action("notes_caret", "4,8")
    assert notes.text == "Find the turning points.\nThen sketch."
    assert (notes.start, notes.end) == (4, 8)
    again = notes_of(loads(dumps(state.document)).current)
    assert again is not None
    assert again.text == notes.text
    state.run_action("notes_text", "x" * (MAX_LENGTH + 5))
    assert len(notes.text) == MAX_LENGTH


def test_the_keypad_types_at_the_cursor() -> None:
    state, notes = _notes_page()
    state.run_action("notes_text", "ab")
    state.run_action("notes_caret", "1,1")
    for key in ("x", "Enter"):
        state.press_keypad(key if key != "Enter" else "enter")
    assert notes.text == "ax\nb"
    assert (notes.start, notes.end) == (3, 3)
    assert notes.pushed  # the view writes it back into its box
    state.press_keypad("del")
    assert notes.text == "axb"
    state.run_action("notes_caret", "0,2")  # a selection: typing replaces it
    state.run_action("insert", "Z")
    assert notes.text == "Zb"
    state.run_action("left")  # to the start
    state.run_action("delete")  # the character after the cursor
    assert notes.text == "b"


def test_while_the_box_has_the_keyboard_the_app_leaves_typing_to_it() -> None:
    """The app takes the keyboard for the calculator; on a Notes page whose box has the focus,
    typing, moving and its undo are the box's own. Pages, menus and documents are not."""
    state, notes = _notes_page()
    state.run_action("notes_focus", "1")
    assert notes.focused
    for action in ("insert", "backspace", "enter", "left", "select_all", "copy", "paste", "undo"):
        assert action in _NOTE_KEYS
    for action in ("next_page", "prev_page", "open_menu", "dialog", "add_page"):
        assert action not in _NOTE_KEYS
    state.run_action("notes_focus", "0")
    assert not notes.focused


def test_the_view_shows_a_text_box_and_writes_the_keypads_typing_back() -> None:
    state, notes = _notes_page()
    view = CalculatorView(state)
    view.refresh()
    box = view.notes_view.box
    assert isinstance(box, ft.TextField)
    assert box.multiline
    assert any(control is view.notes_view.control for control in view.body.controls)
    reported: list[tuple[str, str]] = []
    view.notes_view.on_action = lambda action, arg: reported.append((action, arg))
    box.value = "typed"
    cast("Any", box.on_change)(ft.ControlEvent(name="change", control=box))
    assert reported == [("notes_text", "typed")]
    state.run_action("notes_text", "typed")
    state.run_action("notes_caret", "5,5")  # the box reports its cursor too
    view.refresh()
    assert box.value == "typed"
    state.run_action("insert", "!")  # the keypad
    view.refresh()
    assert box.value == "typed!"
    assert not notes.pushed
