# Requirements traced here: FR-NOTE-001
"""The Notes page: text with Math Boxes in its lines (FR-NOTE-001; emulator notes N1 to N5, and
check 6 run 14, CD1 to CD10)."""

import json
from types import SimpleNamespace
from typing import Any, cast

import flet as ft
import flet.canvas as cv
import pytest

from cassim.device.engine import EngineCore, RemoteSession, check_reply, graph_calc_op
from cassim.device.keys import Binding
from cassim.device.menu import MenuItem
from cassim.device.screen_form import OK
from cassim.device.text_flow import Place
from cassim.devices.nspire.document import PageKind, loads
from cassim.devices.nspire.pages.box_links import followers
from cassim.devices.nspire.pages.notes import (
    ARROW,
    Attributes,
    MathBox,
    Notes,
    Words,
    attributes_from,
    dump_notes,
)
from cassim.devices.nspire.pages.written import MAX_LENGTH, REPLY_BASE, written_of
from cassim.devices.nspire.ui.app import _NOTE_KEYS
from cassim.devices.nspire.ui.state import AppState, Mode
from cassim.devices.nspire.ui.views import CalculatorView
from cassim.doc.serialize import dumps


def _notes_page(state: AppState | None = None) -> tuple[AppState, Notes]:
    state = state or AppState()
    for key in ("F4", "4", "8"):  # Doc > Insert > Notes
        state.key_event(key)
    notes = state.notes
    assert isinstance(notes, Notes)
    assert state.document.current.kind is PageKind.NOTES
    return state, notes


def _type(state: AppState, text: str) -> None:
    for char in text:
        state.run_action("enter" if char == "\n" else "insert", "" if char == "\n" else char)


def _keys(state: AppState, *names: Any) -> None:
    for name in names:
        state.run_action(name)


def _seen(notes: Notes) -> list[str]:
    """The page's blocks: words as they are, a box as `[2+3=5]`."""
    return [
        block.text
        if isinstance(block, Words)
        else f"[{block.text}{'=' + block.result if block.result else ''}]"
        for block in notes.blocks
    ]


def _box(notes: Notes, index: int) -> MathBox:
    block = notes.blocks[index]
    assert isinstance(block, MathBox)
    return block


def _worked_out(state: AppState, text: str = "2+3") -> None:
    state.run_action("notes", "math_box")
    _type(state, text)
    state.run_action("enter")


def _at(notes: Notes, place: Place) -> str:
    """Where a click is to be made, as the view says it."""
    x, top, bottom = notes.flow().caret(place)
    return f"{x},{(top + bottom) / 2}"


def _reopened(state: AppState) -> Notes:
    again = written_of(loads(dumps(state.document)).current)
    assert isinstance(again, Notes)
    return again


def test_doc_insert_adds_a_notes_page_that_is_not_a_stub_any_more() -> None:
    state, _ = _notes_page()
    state.run_action("open_menu", "doc")
    assert state.menu is not None
    insert = next(item for item in state.menu.root.items if item.label == "Insert")
    notes = next(item for item in insert.items if item.label == "Notes")
    assert notes.hint == ""  # no "not built yet"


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
    assert notes.in_box
    state.run_action("open_menu", "menu")
    assert state.menu is not None
    assert state.menu.root.items[0].items[0].enabled  # Evaluate, inside one


def test_what_is_typed_is_the_page_and_is_saved() -> None:
    state, notes = _notes_page()
    _type(state, "Find the turning points.\nThen sketch.")
    assert notes.text == "Find the turning points.\nThen sketch."
    assert _reopened(state).text == notes.text
    state.run_action("insert", "x" * (MAX_LENGTH + 5))
    assert len(notes.text) == MAX_LENGTH


def test_the_keys_edit_words() -> None:
    state, notes = _notes_page()
    _type(state, "ab\ncd")
    _keys(state, "left", "left", "backspace")
    assert notes.text == "abcd"
    _keys(state, "delete")
    assert notes.text == "abd"
    _keys(state, "select_right", "cut")
    assert notes.text == "ab"
    _type(state, "x two three")
    _keys(state, "select_word_left")
    assert notes.selection() == "three"
    _type(state, "3")  # typed over
    assert notes.text == "abx two 3"
    _keys(state, "home", "word_right", "delete_word_left")
    assert notes.text == " two 3"
    _keys(state, "select_all")
    assert notes.selection() == notes.text
    _keys(state, "right", "left")  # the first leaves the selection at its end
    assert (notes.pos, notes.anchor) == (5, None)


def test_a_math_box_sits_in_the_line_and_opens_another_below() -> None:
    """CD1, CD2: Esc takes the empty box and its line away, and typing goes on after the 5."""
    state, notes = _notes_page()
    _type(state, "The sum is ")
    state.key_event("m", ctrl=True)
    _type(state, "2+3")
    state.run_action("enter")
    assert _seen(notes) == ["The sum is ", "[2+3=5]", "\n", "[]", ""]
    assert notes.in_box
    lines = notes.flow().lines
    assert {run.block for run in lines[0].runs} == {0, 1, 2}
    assert {run.block for run in lines[1].runs} == {2, 3, 4}
    state.run_action("escape")
    _type(state, " so far")
    assert notes.text == f"The sum is 2+3 {ARROW} 5 so far"
    again = _reopened(state)  # saved, and worked out on opening
    assert _seen(again) == ["The sum is ", "[2+3=5]", " so far"]


@pytest.mark.parametrize(
    ("text", "back", "wanted"),
    [
        ("before after", 5, ["before ", "[]", "after"]),
        ("one\ntwo", 3, ["one\n", "[]", "two"]),
        ("after", 5, ["", "[]", "after"]),
        ("the end", 0, ["the end", "[]", ""]),
    ],
)
def test_a_box_goes_in_at_the_cursor(text: str, back: int, wanted: list[str]) -> None:
    """CD3: the words are split round it."""
    state, notes = _notes_page()
    _type(state, text)
    _keys(state, *["left"] * back)
    state.run_action("notes", "math_box")
    assert _seen(notes) == wanted
    assert notes.in_box


def test_enter_with_text_after_the_box_goes_on_to_it() -> None:
    """CD3: no new box then, and the fraction is stacked on both sides."""
    state, notes = _notes_page()
    _type(state, "before after")
    _keys(state, *["left"] * 5)
    _worked_out(state, "1/2")
    assert [type(block) for block in notes.blocks] == [Words, MathBox, Words]
    assert (notes.current, notes.pos) == (2, 0)
    box = _box(notes, 1)
    assert len(box.entry.editor.root) == len(box.shown.root) == 1  # a template each
    state.run_action("escape")
    assert notes.current == 2
    assert notes.text == f"before 1/2 {ARROW} 1/2after"
    assert _reopened(state).text == notes.text


def test_selected_words_go_in_a_new_box() -> None:
    state, notes = _notes_page()
    _type(state, "find 2+3")
    _keys(state, "select_left", "select_left", "select_left")
    state.run_action("notes", "math_box")
    assert _seen(notes) == ["find ", "[2+3]", ""]


def test_the_arrows_go_through_a_box() -> None:
    """CD7: outside, inside, a press a character, one over the arrow, through the answer."""
    state, notes = _notes_page()
    _type(state, "ab ")
    _worked_out(state)
    state.run_action("escape")
    _type(state, " cd")
    notes.put(Place(0, pos=3))
    stops = []
    for _ in range(8):
        stops.append((notes.place.part, notes.place.pos))
        state.run_action("right")
    there = [("text", 3), *(("input", n) for n in range(4)), ("answer", 0), ("answer", 1)]
    assert stops == [*there, ("text", 0)]
    assert (notes.current, notes.pos) == (2, 1)
    back = []
    for _ in range(8):
        state.run_action("left")
        back.append((notes.place.part, notes.place.pos))
    assert back == stops[::-1]


def test_backspace_by_a_math_box() -> None:
    """CD8: straight after a worked-out box it takes the answer and goes into the box; in an
    empty box it takes the box away and leaves its line."""
    state, notes = _notes_page()
    _worked_out(state)
    state.run_action("backspace")
    assert _seen(notes) == ["", "[2+3=5]", "\n"]
    _keys(state, "backspace", "backspace")  # the line, then the answer
    assert _seen(notes) == ["", "[2+3]", ""]
    assert notes.place == Place(1, "input", 3)
    state.run_action("backspace")
    assert _seen(notes) == ["", "[2+]", ""]
    _keys(state, "right", "backspace")  # from after a box with no answer
    assert _seen(notes) == ["", "[2]", ""]
    _keys(state, "backspace", "backspace")
    assert _seen(notes) == [""]


def test_enter_after_a_box_is_a_new_line() -> None:
    """CD8."""
    state, notes = _notes_page()
    _worked_out(state)
    _keys(state, "escape", "enter")
    assert _seen(notes) == ["", "[2+3=5]", "\n"]
    state.run_action("backspace")
    assert _seen(notes) == ["", "[2+3=5]", ""]


def test_an_answer_goes_as_soon_as_its_box_is_changed() -> None:
    """CD10: and it is not worked out until Enter, even when the page is shown again or the
    document is opened again."""
    state, notes = _notes_page()
    _worked_out(state)
    notes.put(Place(1, "input", 3))
    _keys(state, "backspace")
    _type(state, "4")
    assert _seen(notes)[1] == "[2+4]"
    notes.recalculate()
    assert _seen(notes)[1] == "[2+4]"
    assert _seen(_reopened(state))[1] == "[2+4]"
    state.run_action("enter")
    assert _seen(notes)[1] == "[2+4=6]"


def test_moving_in_a_box_keeps_its_answer() -> None:
    state, notes = _notes_page()
    _worked_out(state)
    notes.put(Place(1, "input", 1))
    _keys(state, "home", "end", "select_left", "copy", "tab")
    assert _seen(notes)[1] == "[2+3=5]"


def test_an_answer_is_copied_but_not_typed_in() -> None:
    state, notes = _notes_page()
    sent: list[str] = []
    state.clipboard_out = sent.append
    _worked_out(state, "2/3+1")
    notes.put(Place(1, "answer", 0))
    _type(state, "9")
    assert _seen(notes)[1].endswith("=5/3]")
    _keys(state, "select_right", "copy")
    assert sent == ["((5)/(3))"]  # as a Calculator page copies one
    notes.put(Place(3, "input"))
    state.run_action("paste")  # maths keeps its fraction
    assert len(_box(notes, 3).entry.editor.root) == 1


def test_a_box_takes_templates_and_closes_its_brackets() -> None:
    """CD6."""
    state, notes = _notes_page()
    state.run_action("notes", "math_box")
    state.run_action("template", "fraction")
    _type(state, "1")
    _keys(state, "down")
    _type(state, "4")
    state.run_action("enter")
    assert _box(notes, 1).result == "1/4"


def test_a_math_box_uses_the_problems_variables_and_follows_them() -> None:
    """N5: a box holding a variable shows its value now, after a change on another page."""
    state = AppState()
    _type(state, "a:=4\n")
    state, notes = _notes_page(state)
    _worked_out(state, "a^2")
    assert _box(notes, 1).result == "16"
    state.prepare()
    state.run_action("prev_page")
    _type(state, "a:=5\n")
    state.prepare()
    state.run_action("next_page")
    state.prepare()  # shown again: worked out again
    assert _box(notes, 1).result == "25"


def _changed(state: AppState, notes: Notes, index: int, text: str) -> None:
    """Another input in a box, and Enter."""
    notes.put(Place(index, "input", 0))
    _keys(state, "select_all", "backspace")
    _type(state, f"{text}\n")


def test_the_boxes_that_use_a_changed_variable_follow_at_once() -> None:
    """FR-NOTE-001: check 6 run 15, CH1."""
    state, notes = _notes_page()
    state.run_action("notes", "math_box")
    _type(state, "a:=2\nDefine f(x)=x+a\nc+b\nb:=a+1\nc:=10*b\nf(1)\n7+1\n")
    # the box above the ones it uses is right too, whatever the order on the page
    notes.recalculate()
    results = lambda: [b.result for b in notes.blocks if isinstance(b, MathBox)]  # noqa: E731
    assert results()[2:7] == ["33", "3", "30", "3", "8"]
    _changed(state, notes, 1, "a:=5")
    assert results()[2:7] == ["66", "6", "60", "6", "8"]


def test_a_box_not_entered_and_one_that_stores_the_same_name_are_left_alone() -> None:
    state, notes = _notes_page()
    state.run_action("notes", "math_box")
    _type(state, "a:=2\na:=3\na+1\na+2")  # Enter is not pressed in the last
    _changed(state, notes, 1, "a:=5")
    assert [_box(notes, n).result for n in (3, 5, 7)] == ["3", "6", ""]


def test_in_the_browser_the_boxes_that_follow_are_asked_for_after_the_one_changed() -> None:
    notes, remote, engine = _remote_notes()
    _entered(notes, "a:=2")
    _entered(notes, "a+1")
    _answer(remote, engine)
    notes.take_replies()
    notes.put(Place(1, "input", 4))
    notes.perform(Binding("backspace"))
    notes.perform(Binding("insert", "7"))
    notes.perform(Binding("enter"))
    _answer(remote, engine)
    notes.take_replies()
    assert _box(notes, 3).result == "8"


def test_lines_that_use_each_other_are_each_worked_out_once() -> None:
    assert followers("a:=1", ["b:=a+c", "c:=b", "1/", "d"], ()) == [0, 1]
    assert followers("a+1", ["a"], ()) == []


def test_ctrl_m_and_del_in_a_box_with_an_answer() -> None:
    """CH5: the answer goes and typing replaces the input; CH6: Del takes the whole answer."""
    state, notes = _notes_page()
    _worked_out(state)
    notes.put(Place(1, "input", 1))
    state.run_action("notes", "math_box")
    assert _seen(notes)[1] == "[2+3]"
    _type(state, "9")
    assert _seen(notes)[1] == "[9]"
    state.run_action("enter")
    notes.put(Place(1, "answer", 0))
    state.run_action("delete")
    assert _seen(notes)[1] == "[9]"
    assert not notes.answering


def test_enter_in_an_empty_box_opens_another_below() -> None:
    """CH2"""
    state, notes = _notes_page()
    state.run_action("notes", "math_box")
    state.run_action("enter")
    assert _seen(notes) == ["", "[]", "\n", "[]", ""]
    assert notes.current == 3


def test_approximate_and_evaluate_and_replace() -> None:
    state, notes = _notes_page()
    state.run_action("notes", "math_box")
    _type(state, "1/4")
    state.run_action("notes", "approximate")
    assert _box(notes, 1).result == "0.25"
    _type(state, "2*3")
    state.run_action("notes", "replace")
    assert _seen(notes)[2:] == ["\n6"]
    _type(state, "!")
    assert _seen(notes)[2:] == ["\n6!"]


def test_evaluate_and_replace_on_an_empty_box_leaves_the_next_enter_alone() -> None:
    state, notes = _notes_page()
    state.run_action("notes", "math_box")
    state.run_action("notes", "replace")  # empty: nothing to replace
    _type(state, "2*3\n")
    assert _box(notes, 1).result == "6"


def test_undo_and_redo() -> None:
    state, notes = _notes_page()
    _type(state, "one two")
    _worked_out(state)
    done = _seen(notes)
    _keys(state, "undo", "undo", "undo")  # the answer, the typing in the box, the box
    assert _seen(notes) == ["one two"]
    state.run_action("undo")
    assert _seen(notes) == ["one "]
    _keys(state, "redo", "redo", "redo", "redo")
    assert _seen(notes) == done
    _keys(state, *["undo"] * 6)
    assert _seen(notes) == [""]
    state.run_action("undo")  # nothing left here: the page itself, as elsewhere
    assert state.document.current.kind is not PageKind.NOTES


def test_a_message_and_a_list_as_answers() -> None:
    state, notes = _notes_page()
    _worked_out(state, "seq(n,n,1,60)")
    _worked_out(state, "1/")
    assert _box(notes, 3).failed or _box(notes, 5).failed
    notes.width = 30.0
    runs = [run for run in notes.flow().runs if (run.block, run.part) == (1, "answer")]
    assert len(runs) > 2  # a long list goes on over several lines (CD5: ours, not the device's)
    assert all(run.x + run.width <= 30 for run in runs)


# ---- in the browser: the answers come later -------------------------------------------------


def _remote_notes() -> tuple[Notes, RemoteSession, EngineCore]:
    remote = RemoteSession(0)
    return Notes(remote), remote, EngineCore()


def _entered(notes: Notes, text: str, *, approximate: bool = False) -> None:
    if not notes.in_box:
        notes.insert_math_box()
    for char in text:
        notes.perform(Binding("insert", char))
    notes.evaluate(approximate=approximate)


def _answer(remote: RemoteSession, engine: EngineCore) -> None:
    sent = remote.take()
    # as it comes from the browser's worker, checked (Simon, 2026-12-26: a stored variable's
    # answer was refused there, and no test went that way)
    remote.accept(sent, check_reply(json.loads(json.dumps(engine.apply(0, sent)))))


def test_two_notes_pages_take_only_their_own_answers() -> None:
    remote = RemoteSession(0)
    engine = EngineCore()
    first, second = Notes(remote), Notes(remote)
    _entered(first, "1+1")
    _entered(second, "2+2")
    _answer(remote, engine)
    second.take_replies()  # the page shown takes its own answer only
    assert (_box(first, 1).result, _box(second, 1).result) == ("", "4")
    first.take_replies()
    assert _box(first, 1).result == "2"


def test_in_the_browser_a_box_approximates_and_shows_the_engines_error() -> None:
    notes, remote, engine = _remote_notes()
    _entered(notes, "a:=1/4", approximate=True)  # not approx(a:=1/4), which cannot be read
    _entered(notes, "1/")
    _answer(remote, engine)
    notes.take_replies()
    assert _box(notes, 1).result == "0.25"
    assert _box(notes, 3).result not in {"", "Error"}  # the desktop's message, not "Error"
    assert _box(notes, 3).failed


def test_a_math_box_assignment_survives_an_engine_reset() -> None:
    """A Math Box can store a variable, so its op is kept in the journal that a Cancel
    replays; a box that only reads stays out of it."""
    notes, remote, engine = _remote_notes()
    _entered(notes, "b:=7")
    _entered(notes, "b+1")
    _answer(remote, engine)
    assert [op["line"] for op in remote.journal if op["op"] == "graph_calc"] == ["b:=7"]
    fresh = EngineCore()
    fresh.reset({0: remote.journal})
    reply = fresh.apply(0, [graph_calc_op(1, "b")])
    assert reply["graph_calcs"][0]["text"] == "7"


def test_an_answer_to_what_a_box_was_is_left_out() -> None:
    notes, remote, _ = _remote_notes()
    _entered(notes, "2+3")
    notes.put(Place(1, "input", 3))
    notes.perform(Binding("insert", "4"))
    remote.graph_calc_inbox.append({"index": REPLY_BASE + _box(notes, 1).id, "text": "5"})
    notes.take_replies()
    assert _box(notes, 1).result == ""
    assert not remote.graph_calc_inbox


def test_an_answer_put_in_place_of_its_box_keeps_the_cursor_where_it_was() -> None:
    notes, remote, engine = _remote_notes()
    notes.insert_math_box()
    for char in "2*3":
        notes.perform(Binding("insert", char))
    notes.evaluate(replace=True)
    notes.put(Place(2))
    notes.perform(Binding("insert", " apples"))
    _answer(remote, engine)
    notes.take_replies()
    assert notes.text == "6 apples"
    assert notes.pos == len(notes.text)


def test_keypad_clear_empties_the_current_block_only() -> None:
    state, notes = _notes_page()
    _type(state, "keep this")
    state.run_action("notes", "math_box")
    _type(state, "2+3")
    state.run_action("clear")
    assert _seen(notes) == ["keep this", "[]", ""]


def test_a_function_of_several_lines_pasted_in_a_math_box_still_runs() -> None:
    state, notes = _notes_page()
    state.run_action("notes", "math_box")
    state.run_action("paste", "Define f(x)=Func\nReturn x+1\nEndFunc")
    state.run_action("enter")
    assert not _box(notes, 1).failed
    _type(state, "f(2)\n")
    assert _box(notes, 3).result == "3"


@pytest.mark.parametrize(
    ("blocks", "wanted"),
    [
        (
            [{"text": "one"}, {"text": "2+3", "math": True}, {"text": " so far"}, {"text": "end"}],
            f"one\n2+3 {ARROW} 5 so far\nend",
        ),
        (
            [{"text": ""}, {"text": "2+3", "math": True}, {"text": "1+1", "math": True}],
            f"2+3 {ARROW} 5\n1+1 {ARROW} 2",
        ),
    ],
)
def test_a_page_saved_before_boxes_were_in_the_line_opens_as_it_looked(
    blocks: list[dict[str, Any]], wanted: str
) -> None:
    state, _ = _notes_page()
    saved = json.loads(dumps(state.document))

    def notes_data(node: Any) -> dict[str, Any] | None:
        if isinstance(node, dict):
            if "inline" in node:
                return node
            node = list(node.values())
        if isinstance(node, list):
            return next((found for each in node if (found := notes_data(each))), None)
        return None

    data = notes_data(saved)
    assert data is not None
    del data["inline"]
    data["blocks"] = blocks
    again = written_of(loads(json.dumps(saved)).current)
    assert isinstance(again, Notes)
    assert again.text == wanted


# ---- the view ----------------------------------------------------------------------------------


def _view(state: AppState) -> CalculatorView:
    view = CalculatorView(state, on_action=state.run_action)
    view.refresh()
    return view


def _drawn(view: CalculatorView) -> str:
    """The words and maths letters drawn, line by line."""
    lines = []
    for canvas in view.notes_view.lines.controls:
        assert isinstance(canvas, cv.Canvas)
        texts = [shape for shape in canvas.shapes if isinstance(shape, cv.Text)]
        lines.append("".join(shape.value or "" for shape in texts))
    return "\n".join(lines)


def test_the_page_is_drawn_and_a_line_that_stays_is_kept() -> None:
    state, notes = _notes_page()
    view = _view(state)
    assert _drawn(view) == "Type a note"
    _type(state, "one\ntwo ")
    _worked_out(state)
    view.refresh()
    assert [line.replace(" ", "") for line in _drawn(view).splitlines()[:2]] == ["one", "two2+35"]
    first = view.notes_view.lines.controls[0]
    _type(state, "7")
    view.refresh()
    assert view.notes_view.lines.controls[0] is first
    assert view.notes_view.read.label == notes.text


def typed(value: str) -> Any:
    return SimpleNamespace(data=value)


def test_what_the_hidden_box_reports_is_typed_and_a_key_is_not_typed_twice() -> None:
    state, notes = _notes_page()
    view = _view(state).notes_view
    start = view.typing.value
    view._reported(typed(start + "é'"))
    assert notes.text == "é'"
    assert view.takes("insert")
    assert not view.takes("left")
    assert view.sink.value != start  # it starts again: its own cursor has moved
    view.on_action("box_focus", "1")
    assert notes.focused
    state.run_action("open_menu", "menu")
    view.refresh(notes, 300, 200, covered=True)
    view._reported(typed(view.typing.value + "3"))  # it is for the menu
    assert notes.text == "é'"


def test_on_a_touch_screen_handheld_notes_are_typed_on_the_device_keys() -> None:
    """As on the device: in Handheld and Tablet view the phone's keyboard stays down and the
    keypad types (Simon, 2026-12-21); Computer view keeps the phone's keyboard."""
    state, _ = _notes_page()
    view = CalculatorView(state)
    view.touch_screen = True
    state.mode = Mode.HANDHELD
    view.refresh()
    assert view.notes_view.sink.read_only
    state.mode = Mode.COMPUTER
    view.refresh()
    assert not view.notes_view.sink.read_only
    view.touch_screen = False
    state.mode = Mode.HANDHELD
    view.refresh()  # a mouse and keyboard: the computer's keys type
    assert not view.notes_view.sink.read_only


def test_clicks_place_the_cursor_extend_and_select_a_word() -> None:
    state, notes = _notes_page()
    _type(state, "one two ")
    _worked_out(state)
    view = _view(state).notes_view

    def tap(place: Place) -> None:
        x, top, bottom = notes.flow().caret(place)
        at = ft.Offset(x * view.size, (top + bottom) / 2 * view.size)
        view._tapped(cast("Any", SimpleNamespace(local_position=at)))

    tap(Place(0, pos=5))
    assert notes.place == Place(0, pos=5)
    tap(Place(0, pos=5))
    assert notes.selection() == "two"
    tap(Place(1, "input", 1))
    assert notes.place == Place(1, "input", 1)
    state.run_action("notes_extend", _at(notes, Place(1, "input", 3)))
    assert notes.selection() == "+3"
    view.shift = lambda: True
    tap(Place(1, "input", 0))
    assert notes.selection() == "2"
    view.shift = lambda: False
    tap(Place(1, "answer", 1))
    assert notes.answering


def test_up_and_down_go_by_line_and_the_page_follows_the_cursor() -> None:
    state, notes = _notes_page()
    _type(state, "\n".join(f"line {n}" for n in range(60)))
    view = _view(state).notes_view
    assert view._scroll > 0  # the end is in view
    _keys(state, "up", "up")
    assert notes.text[: notes.pos].count("\n") == 57
    _keys(state, *["up"] * 57)
    view.refresh(notes, 300, 200)
    assert view._scroll == 0


def test_the_program_editors_box_keeps_its_own_keys() -> None:
    for action in ("insert", "backspace", "left", "select_all", "copy", "paste", "undo"):
        assert action in _NOTE_KEYS
    for action in ("enter", "escape", "next_page", "open_menu", "dialog", "add_page"):
        assert action not in _NOTE_KEYS


# ---- the context menus (Simon, 2026-12-26) ----------------------------------------------------


def _context(state: AppState, arg: str = "") -> list[MenuItem]:
    state.run_action("context_menu", arg)
    assert state.menu is not None
    items = list(state.menu.root.items)
    state.run_action("escape")
    return items


def test_the_context_menus_are_the_devices() -> None:
    """N3: one for a Math Box and one for text, in the device's order and numbering."""
    state, notes = _notes_page()
    _type(state, "words ")
    _worked_out(state)
    box = _context(state, _at(notes, Place(1, "input", 1)))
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
    live = [item.label for item in box if item.enabled]
    assert live == ["Paste", "Delete", "Math box attributes…", "Actions"]
    assert box[8].items[0].enabled  # Evaluate
    text = _context(state, _at(notes, Place(0)))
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
        ("C", "Math templates…"),
        ("D", "Shapes"),
    ]
    assert not text[8].items[0].enabled


def _attributes(state: AppState, **values: str) -> None:
    """Choose Math box attributes from the box's context menu, and press OK."""
    state.run_action("context_menu", "")
    state.key_event("8")
    form = state.screen_form
    assert form is not None
    assert form.title == "Math box attributes"
    for name, value in values.items():
        form.set(name, value)
    form.press(OK)
    assert state.screen_form is None


def test_a_boxs_own_angle_and_digits() -> None:
    """CD13: in place of the document's, for this box alone, and saved with it."""
    state, notes = _notes_page()
    state.mode = Mode.HANDHELD
    _worked_out(state, "sin(90)*1.")
    before = _box(notes, 1).result
    notes.put(Place(1, "input", 2))
    _attributes(state, angle="degree", digits="fix2")
    assert _box(notes, 1).result == "1.00"
    assert state.document.settings.angle.value == "radian"
    notes.put(Place(3, "input"))
    _type(state, "sin(90)*1.\n")
    assert _box(notes, 3).result == before
    again = _reopened(state)
    assert (_box(again, 1).result, _box(again, 3).result) == ("1.00", before)
    notes.put(Place(1, "input", 2))
    _attributes(state, angle="auto")
    state.run_action("undo")
    assert _box(notes, 1).attributes.angle == "degree"


def test_in_the_browser_the_engine_has_a_boxs_own_settings() -> None:
    notes, remote, engine = _remote_notes()
    _entered(notes, "sin(90)")
    notes.put(Place(1, "input"))
    notes.set_attributes({"angle": "degree"})
    _entered(notes, "sin(0)+cos(0)")
    _answer(remote, engine)
    notes.take_replies()
    assert _box(notes, 1).result == "1"


def test_a_box_hides_its_input_or_its_answer_or_is_not_worked_out() -> None:
    state, notes = _notes_page()
    state.mode = Mode.HANDHELD
    _type(state, "It is ")
    _worked_out(state)
    state.run_action("escape")
    notes.put(Place(1, "input", 1))
    _attributes(state, show="output")
    assert {run.part for run in notes.flow().runs if run.block == 1} == {"input", "answer"}
    _keys(state, *["right"] * 5)  # out of it: the input goes
    assert notes.current == 2
    assert {run.part for run in notes.flow().runs if run.block == 1} == {"answer"}
    assert notes.text == "It is 5"
    state.run_action("left")
    assert notes.answering
    _attributes(state, show="input")
    assert notes.text == "It is 2+3"
    _keys(state, "end", "right")
    assert notes.current == 2  # no answer to go through
    notes.put(Place(1, "input", 1))
    _attributes(state, show="none")
    assert _box(notes, 1).result == ""
    _attributes(state, show="both")
    assert _box(notes, 1).result == ""  # it comes back with Enter (check 6 run 15, CH12)
    notes.put(Place(1, "input", 1))
    state.run_action("enter")
    assert _box(notes, 1).result == "5"


@pytest.mark.parametrize("symbol", ["", "=", "≠", "≈", "≡", "⇒"])
def test_the_sign_before_an_answer(symbol: str) -> None:
    state, notes = _notes_page()
    state.mode = Mode.HANDHELD
    _worked_out(state)
    notes.put(Place(1, "input", 1))
    _attributes(state, symbol=symbol)
    assert notes.text.split("\n")[0] == " ".join(part for part in ("2+3", symbol, "5") if part)
    runs = [run for run in notes.flow().runs if run.block == 1]
    assert runs[1].x + runs[1].inset > runs[0].x + runs[0].width  # room between them
    _view(state)


def test_a_file_with_attributes_that_will_not_do_opens() -> None:
    wrong = {"show": 3, "symbol": "x", "digits": "float99", "angle": "turns", "more": []}
    assert attributes_from(wrong) == Attributes()
    assert attributes_from([1]) == Attributes()


def test_a_template_chosen_in_text_goes_in_a_box() -> None:
    state, notes = _notes_page()
    _type(state, "half ")
    state.run_action("context_menu", "")
    state.key_event("c")
    assert state.menu is not None
    state.run_action("escape")
    state.run_action("template", "fraction")
    _type(state, "1")
    _keys(state, "down")
    _type(state, "2")
    assert notes.in_box
    state.run_action("enter")
    assert _box(notes, 1).result == "1/2"


def test_cut_copy_and_paste_from_the_context_menu() -> None:
    state, notes = _notes_page()
    sent: list[str] = []
    state.clipboard_out = sent.append
    _type(state, "one two")
    _keys(state, *["select_left"] * 4)
    cut, copy = _context(state, _at(notes, Place(0, pos=5)))[:2]
    assert cut.enabled
    assert copy.enabled
    assert notes.selection() == " two"  # the right-click keeps the selection
    state.run_action("cut")
    assert (notes.text, sent) == ("one", [" two"])
    state.run_action("paste")
    assert notes.text == "one two"
    asked: list[bool] = []
    state.request_paste = lambda: asked.append(True)
    state.run_action("context_menu", "0,0")
    state.key_event("3")  # Paste: the app reads the system clipboard for it
    assert asked == [True]
    assert state.menu is None


def test_pasting_nothing_leaves_the_selection() -> None:
    state, notes = _notes_page()
    _type(state, "one")
    _keys(state, "select_all", "paste")
    assert notes.selection() == "one"


def test_the_hint_goes_when_the_first_line_is_left_empty() -> None:
    state, _ = _notes_page()
    view = _view(state)
    _type(state, "\na")
    view.refresh()
    assert "Type a note" not in _drawn(view)


def test_a_decimal_stays_one_when_its_variable_changes() -> None:
    """FR-NOTE-001: ctrl+Enter in a Math Box, and in the document saved."""
    state, notes = _notes_page()
    state.run_action("notes", "math_box")
    _type(state, "a:=2\na/3")
    state.run_action("approximate")
    assert _box(notes, 3).result == "0.66666667"
    _changed(state, notes, 1, "a:=5")
    assert _box(notes, 3).result == "1.6666667"
    saved = dump_notes(notes)
    assert [b.get("approximate") for b in saved["blocks"] if b.get("math")][:2] == [None, True]
