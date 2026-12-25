# Requirements traced here: FR-NOTE-001
"""The Notes page: text and Math Boxes (PLAN.md M4 4f, FR-NOTE-001; emulator notes N1-N5)."""

from types import SimpleNamespace
from typing import Any, cast

import flet as ft

from cassim.device.engine import EngineCore, RemoteSession, graph_calc_op
from cassim.devices.nspire.document import PageKind, loads
from cassim.devices.nspire.pages.notes import ARROW, MAX_LENGTH, Notes, notes_of
from cassim.devices.nspire.ui.app import _NOTE_KEYS
from cassim.devices.nspire.ui.state import AppState, Mode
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


# ---- review of batch 2026-12-01 ------------------------------------------------------------


def _remote_notes() -> tuple[Notes, RemoteSession, EngineCore]:
    remote = RemoteSession(0)
    return Notes(remote), remote, EngineCore()


def _answer(remote: RemoteSession, engine: EngineCore) -> None:
    sent = remote.take()
    remote.accept(sent, engine.apply(0, sent))


def test_evaluate_and_replace_on_an_empty_box_leaves_the_next_enter_alone() -> None:
    state, notes = _notes_page()
    state.run_action("notes", "math_box")
    state.run_action("notes", "replace")  # empty: nothing to replace
    state.run_action("notes_text", "1:2*3")
    state.run_action("notes", "evaluate")
    assert notes.blocks[1].math
    assert notes.blocks[1].result == "6"


def test_two_notes_pages_take_only_their_own_answers() -> None:
    remote = RemoteSession(0)
    engine = EngineCore()
    first, second = Notes(remote), Notes(remote)
    for notes, line in ((first, "1+1"), (second, "2+2")):
        notes.insert_math_box()
        notes.typed(f"1:{line}")
        notes.evaluate()
    assert first.blocks[1].id != second.blocks[1].id
    _answer(remote, engine)
    second.take_replies()  # the page shown takes its own answer only
    assert second.blocks[1].result == "4"
    assert first.blocks[1].result == ""
    first.take_replies()
    assert first.blocks[1].result == "2"


def test_in_the_browser_a_box_approximates_and_shows_the_engines_error() -> None:
    notes, remote, engine = _remote_notes()
    notes.insert_math_box()
    notes.typed("1:a:=1/4")
    notes.evaluate(approximate=True)  # not approx(a:=1/4), which cannot be read
    notes.typed("2:1/")
    notes.evaluate()
    _answer(remote, engine)
    notes.take_replies()
    assert notes.blocks[1].result == "0.25"
    assert notes.blocks[2].result not in {"", "Error"}  # the desktop's message, not "Error"


def test_a_math_box_assignment_survives_an_engine_reset() -> None:
    """A Math Box can store a variable, so its op is kept in the journal that a Cancel
    replays; a box that only reads stays out of it."""
    notes, remote, engine = _remote_notes()
    notes.insert_math_box()
    notes.typed("1:b:=7")
    notes.evaluate()
    notes.typed("2:b+1")
    notes.evaluate()
    _answer(remote, engine)
    assert [op["line"] for op in remote.journal if op["op"] == "graph_calc"] == ["b:=7"]
    fresh = EngineCore()
    fresh.reset({0: remote.journal})
    reply = fresh.apply(0, [graph_calc_op(1, "b")])
    assert reply["graph_calcs"][0]["text"] == "7"


def test_keypad_clear_empties_the_current_block_only() -> None:
    state, notes = _notes_page()
    state.run_action("notes_text", "0:keep this")
    state.run_action("notes", "math_box")
    state.run_action("notes_text", "1:2+3")
    state.run_action("clear")
    assert notes.blocks[0].text == "keep this"
    assert notes.blocks[1].text == ""


def test_enter_in_a_focused_text_box_is_not_typed_twice() -> None:
    state, notes = _notes_page()
    state.run_action("notes_focus", "0")
    state.run_action("notes_text", "0:a\n")  # the box put the new line in itself
    state.run_action("enter")
    assert notes.text == "a\n"


def test_the_view_redraws_its_boxes_when_the_zoom_changes() -> None:
    state, _ = _notes_page()
    view = CalculatorView(state)
    view.refresh()
    before = view.notes_view.boxes[0].text_size
    view.notes_view.scale = lambda: 1.5
    view.refresh()
    assert view.notes_view.boxes[0].text_size != before


def test_a_note_tapped_on_a_touch_screen_takes_enter_from_the_device_keys() -> None:
    """The box is read-only, so it puts in no new line of its own."""
    state, notes = _notes_page()
    view = CalculatorView(state)
    view.touch_screen = True
    state.mode = Mode.HANDHELD
    view.refresh()
    box = view.notes_view.boxes[0]
    cast(Any, box.on_focus)(None)
    assert notes.current == 0
    for key, text in (("insert", "a"), ("enter", ""), ("insert", "b")):
        state.run_action(key, text)
    assert notes.text == "a\nb"


def test_on_a_touch_screen_handheld_notes_are_typed_on_the_device_keys() -> None:
    """As on the device: in Handheld and Tablet view the phone's keyboard stays down and the
    keypad types (Simon, 2026-12-21); Computer view keeps the phone's keyboard."""
    state, _ = _notes_page()
    view = CalculatorView(state)
    view.touch_screen = True
    state.mode = Mode.HANDHELD
    view.refresh()
    assert view.notes_view.boxes[0].read_only
    state.mode = Mode.COMPUTER
    view.refresh()
    assert not view.notes_view.boxes[0].read_only
    view.touch_screen = False
    state.mode = Mode.HANDHELD
    view.refresh()  # a mouse and keyboard: the computer's keys type
    assert not view.notes_view.boxes[0].read_only


def test_a_box_drawn_again_keeps_the_cursor_the_keypad_put_there() -> None:
    """A new text box reports its cursor at the end of its text, which the page took for the
    user's: Left on the keypad, then a key, typed at the end."""
    state, notes = _notes_page()
    state.run_action("notes_text", "0:ab")
    view = CalculatorView(state, on_action=state.run_action)
    state.run_action("left")
    state.run_action("left")
    state.run_action("right")
    view.refresh()

    def report(at: int) -> None:
        box = view.notes_view.boxes[0]
        assert box.on_selection_change is not None
        event = SimpleNamespace(selection=ft.TextSelection(base_offset=at, extent_offset=at))
        view.notes_view._selected(0, cast("ft.TextSelectionChangeEvent[ft.TextField]", event))

    report(2)  # the new box's own report
    assert notes.start == 1
    assert view.notes_view.boxes[0].selection == ft.TextSelection(base_offset=1, extent_offset=1)
    report(1)
    report(2)  # and then the user's
    assert notes.start == 2
