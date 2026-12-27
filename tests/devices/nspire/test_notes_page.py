# Requirements traced here: FR-NOTE-001
"""The Notes page: text and Math Boxes (PLAN.md M4 4f, FR-NOTE-001; emulator notes N1-N5)."""

import json
from types import SimpleNamespace
from typing import Any, cast

import flet as ft
import pytest

from cassim.device.engine import EngineCore, RemoteSession, check_reply, graph_calc_op
from cassim.device.keys import Binding
from cassim.device.menu import MenuItem
from cassim.devices.nspire.document import PageKind, loads
from cassim.devices.nspire.pages.notes import ARROW, MAX_LENGTH, REPLY_BASE, Block, Notes, notes_of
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
    assert [block.math for block in notes.blocks] == [False, True, False]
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
    # as it comes from the browser's worker, checked (Simon, 2026-12-26: a stored variable's
    # answer was refused there, and no test went that way)
    remote.accept(sent, check_reply(json.loads(json.dumps(engine.apply(0, sent)))))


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


# ---- a Math Box in its line, and the context menus (Simon, 2026-12-26) ------------------------


def _worked_out(state: AppState) -> None:
    state.run_action("notes", "math_box")
    state.run_action("notes_text", "1:2+3")
    state.run_action("notes", "evaluate")


def test_after_esc_typing_goes_on_beside_the_answer_and_enter_starts_a_line_below() -> None:
    """N2: the text typed after Esc is on the answer's line, not in the Math Box."""
    state, notes = _notes_page()
    _worked_out(state)
    state.run_action("escape")
    state.run_action("insert", "so far")
    assert notes.blocks[1].text == "2+3"
    assert notes.beside(2)
    assert notes.text == f"2+3 {ARROW} 5 so far"
    state.run_action("notes_caret", "2:3,3")
    state.run_action("notes_text", "2:so \nfar")  # Enter in the middle, in the text box itself
    assert [block.text for block in notes.blocks] == ["", "2+3", "so ", "far"]
    assert (notes.current, notes.start) == (3, 0)
    assert not notes.beside(3)
    again = notes_of(loads(dumps(state.document)).current)
    assert again is not None
    assert again.text == notes.text == f"2+3 {ARROW} 5 so \nfar"
    state.run_action("notes_focus", "3")  # Backspace there joins the lines again
    assert notes.takes(Binding("backspace"))
    assert notes.blocks[2].text == "so far"
    assert (notes.current, notes.start) == (2, 3)
    assert not notes.takes(Binding("backspace"))  # the text box's own


def test_enter_in_a_box_with_text_after_it_goes_on_to_the_text() -> None:
    """CD3: no new box then; the cursor is after the answer."""
    state, notes = _notes_page()
    _worked_out(state)
    state.run_action("escape")
    state.run_action("insert", "so far")
    state.run_action("notes_focus", "1")
    state.run_action("notes_caret", "1:3,3")
    state.run_action("notes", "evaluate")
    assert [block.math for block in notes.blocks] == [False, True, False]
    assert (notes.current, notes.start) == (2, 0)


def test_only_the_box_with_the_keyboard_moves_the_cursor() -> None:
    """Every box reports a cursor when it is drawn; a click may report its place before it
    reports the keyboard (found in the browser, 2026-12-27)."""
    notes = Notes(None, [Block("before "), Block(math=True), Block("after")], current=1)
    notes.caret("2:5,5")
    notes.caret("0:7,7")
    assert (notes.current, notes.start) == (1, 0)
    notes.caret("2:1,3")
    notes.focus("2")
    assert (notes.current, notes.start, notes.end) == (2, 1, 3)
    notes.caret("2:2,2")
    assert (notes.start, notes.end) == (2, 2)
    notes.focus("9")  # a box that has gone
    notes.caret("9:1,1")
    assert notes.current == 2


@pytest.mark.parametrize(
    ("text", "at", "wanted"),
    [
        ("before after", 7, ["before ", "[]", "after"]),
        ("one\ntwo three\nfour", 8, ["one\ntwo ", "[]", "three", "four"]),
        ("one\ntwo", 4, ["one", "[]", "two"]),
        ("after", 0, ["[]", "after"]),
        ("the end", 7, ["the end", "[]"]),
    ],
)
def test_a_box_goes_in_at_the_cursor(text: str, at: int, wanted: list[str]) -> None:
    """CD3: the text is split round it."""
    state, notes = _notes_page()
    state.run_action("notes_text", f"0:{text}")
    state.run_action("notes_caret", f"0:{at},{at}")
    state.run_action("notes", "math_box")
    assert ["[]" if block.math else block.text for block in notes.blocks] == wanted
    assert notes.block.math


def test_an_answer_goes_as_soon_as_its_box_is_changed() -> None:
    """CD10: and it is not worked out until Enter, even when the page is shown again or the
    document is opened again."""
    state, notes = _notes_page()
    _worked_out(state)
    view = CalculatorView(state).notes_view
    view.refresh(notes)
    state.run_action("notes_text", "1:2+4")  # typed in the box itself, which is not drawn again
    view.refresh(notes)
    assert not view.answers[1].visible
    assert notes.blocks[1].result == ""
    notes.recalculate()
    assert notes.blocks[1].result == ""
    again = notes_of(loads(dumps(state.document)).current)
    assert again is not None
    assert (again.blocks[1].text, again.blocks[1].result) == ("2+4", "")
    notes.current = 1
    state.run_action("notes", "evaluate")
    assert notes.blocks[1].result == "6"


def test_an_answer_to_what_a_box_was_is_left_out() -> None:
    """In the browser the answer comes back later: the box may have been changed meanwhile."""
    session = RemoteSession(1)
    notes = Notes(session, [Block("2+3", math=True)])
    notes.evaluate()
    index = REPLY_BASE + notes.blocks[0].id
    notes.typed("0:2+4")
    session.graph_calc_inbox.append({"index": index, "text": "5"})
    notes.take_replies()
    assert notes.blocks[0].result == ""
    assert not session.graph_calc_inbox


def test_an_answer_that_comes_while_typing_leaves_the_boxes_alone() -> None:
    """In the browser the answer comes later, and a box drawn again loses what is typed in it
    meanwhile (found in Handheld view, 2026-12-27)."""
    state, _ = _notes_page()
    session = RemoteSession(1)
    notes = Notes(session, [Block("2+3", math=True)])
    view = CalculatorView(state).notes_view
    notes.evaluate()
    view.refresh(notes)
    boxes = view.boxes
    assert not view.answers[0].visible
    notes.typed("1:12")
    session.graph_calc_inbox.append({"index": REPLY_BASE + notes.blocks[0].id, "text": "5"})
    notes.take_replies()
    view.refresh(notes)
    assert view.boxes is boxes
    assert (view.answers[0].value, view.answers[0].visible) == (f"{ARROW} 5", True)
    assert notes.blocks[1].text == "12"


def test_backspace_by_a_math_box() -> None:
    """CD8: straight after a worked-out box it takes the answer first and goes into the box;
    in an empty box it takes the box away and leaves its line."""
    state, notes = _notes_page()
    _worked_out(state)
    state.run_action("escape")
    state.run_action("backspace")
    assert (notes.block.text, notes.block.result, notes.start) == ("2+3", "", 3)
    state.run_action("backspace")
    assert notes.block.text == "2+"
    notes.insert_math_box()
    assert notes.takes(Binding("backspace"))  # with the keyboard in the box itself
    assert [block.math for block in notes.blocks] == [False, True, False]
    assert notes.block.text == ""


def test_text_is_as_wide_as_the_page_and_a_math_box_as_its_maths() -> None:
    state, _ = _notes_page()
    _worked_out(state)
    state.run_action("escape")
    view = CalculatorView(state)
    view.refresh()
    text, line = view.notes_view.column.controls
    assert isinstance(text, ft.GestureDetector)
    row = text.content
    assert isinstance(row, ft.Row)
    assert row.controls[0].expand
    assert isinstance(line, ft.Row)
    assert line.wrap
    assert len(line.controls) == 3  # the maths, its answer, the text beside it
    assert view.notes_view.unseen[1].value == "2+3"
    view.notes_view._typed(1, "2+34")
    assert view.notes_view.unseen[1].value == "2+34"  # grows as one types


def _context(state: AppState, arg: str = "") -> list[MenuItem]:
    state.run_action("context_menu", arg)
    assert state.menu is not None
    items = list(state.menu.root.items)
    state.run_action("escape")
    return items


def test_the_context_menus_are_the_devices() -> None:
    """N3: one for a Math Box and one for text, in the device's order and numbering."""
    state, notes = _notes_page()
    _worked_out(state)
    box = _context(state, "1")
    assert notes.current == 1
    assert [(item.key, item.label) for item in box] == [
        ("1", "Show warning info…"),
        ("2", "Cut"),
        ("3", "Copy"),
        ("4", "Paste"),
        ("5", "Delete"),
        ("6", "Format text…"),
        ("7", "Color"),
        ("8", "Math box attributes…"),
        ("9", "Actions"),
    ]
    assert [item.label for item in box if item.enabled] == ["Paste", "Delete", "Actions"]
    assert box[8].items[0].enabled  # Evaluate
    text = _context(state, "0")
    assert [(item.key, item.label) for item in text] == [
        ("1", "Cut"),
        ("2", "Copy"),
        ("3", "Paste"),
        ("4", "Delete"),
        ("5", "Format text…"),
        ("6", "Color"),
        ("7", "Insert math box"),
        ("8", "Insert chem box"),
        ("9", "Actions"),
        ("A", "Select variable"),
        ("B", "Symbols…"),
    ]
    assert not text[8].items[0].enabled


def test_cut_copy_and_paste_from_the_context_menu() -> None:
    state, notes = _notes_page()
    sent: list[str] = []
    state.clipboard_out = sent.append
    state.run_action("notes_text", "0:one two")
    state.run_action("notes_caret", "0:3,7")
    cut, copy = _context(state, "0")[:2]
    assert cut.enabled
    assert copy.enabled
    assert notes.selection() == " two"  # the right-click keeps the selection
    state.run_action("cut")
    assert (notes.text, sent) == ("one", [" two"])
    state.run_action("paste")
    assert notes.text == "one two"
    asked: list[bool] = []
    state.request_paste = lambda: asked.append(True)
    state.run_action("context_menu", "0")
    state.key_event("3")  # Paste: the app reads the system clipboard for it
    assert asked == [True]
    assert state.menu is None


def test_a_right_click_reaches_the_page_once() -> None:
    """The block and the page under it both hear the press."""
    state, _ = _notes_page()
    view = CalculatorView(state)
    view.refresh()
    seen: list[tuple[str, str]] = []
    view.notes_view.on_action = lambda action, arg: seen.append((action, arg))
    view.notes_view._context(0)
    view.notes_view._context(-1)
    assert seen == [("context_menu", "0")]
    view.notes_view._context(-1)  # below the text
    assert seen[1:] == [("context_menu", "-1")]


def test_a_math_box_can_store_a_variable_in_the_browser() -> None:
    notes, remote, engine = _remote_notes()
    notes.insert_math_box()
    notes.typed("1:f(x):=x^2")
    notes.evaluate()
    _answer(remote, engine)
    notes.take_replies()
    assert notes.blocks[1].result == "Done"


def test_pasting_nothing_leaves_the_selection() -> None:
    state, notes = _notes_page()
    state.run_action("notes_text", "0:one two")
    state.run_action("notes_caret", "0:0,7")
    state.run_action("paste")  # the browser gave no text, and nothing was copied here
    assert notes.text == "one two"
    assert notes.selection() == "one two"


def test_a_function_of_several_lines_pasted_in_a_math_box_still_runs() -> None:
    state, notes = _notes_page()
    state.run_action("notes", "math_box")
    state.run_action("paste", "Define f(n)=Func\nLocal v\nv:=n+1\nReturn v\nEndFunc\n")
    assert notes.block.text == "Define f(n)=Func:Local v:v:=n+1:Return v:EndFunc"
    state.run_action("notes", "evaluate")
    state.run_action("insert", "f(3)")
    state.run_action("notes", "evaluate")
    assert [block.result for block in notes.blocks if block.text] == ["Done", "4"]


def test_backspace_brings_one_line_up_beside_a_math_box() -> None:
    state, notes = _notes_page()
    _worked_out(state)
    state.run_action("escape")
    state.run_action("insert", "abc\nd\ne")
    assert [block.text for block in notes.blocks[2:]] == ["abc", "d\ne"]
    state.run_action("notes_caret", "3:0,0")
    state.run_action("backspace")
    assert [block.text for block in notes.blocks[2:]] == ["abcd", "e"]
    assert notes.beside(2)
    assert (notes.current, notes.start) == (2, 3)
