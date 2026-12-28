# Requirements traced here: FR-NOTE-001
"""What was typed, from a hidden text box's reports."""

import itertools

from cassim.device.keys import Binding
from cassim.device.typing_box import FILL, TypingBox


def _said(keys: list[Binding]) -> str:
    return "".join({"backspace": "<", "enter": "/"}.get(key.action, key.arg) for key in keys)


def test_each_report_is_compared_with_the_last() -> None:
    box = TypingBox()
    start = box.value
    assert _said(box.changed(start + "a")) == "a"
    assert _said(box.changed(start + "abc")) == "bc"  # two at once: nothing is lost
    assert _said(box.changed(start + "ab")) == "<"
    assert _said(box.changed(start + "ab\n")) == "/"
    assert _said(box.changed(start + "ab\né")) == "é"
    assert _said(box.changed(start + "ab\né")) == ""


def test_a_correction_takes_the_word_and_types_another() -> None:
    box = TypingBox()
    start = box.value
    box.changed(start + "teh")
    assert _said(box.changed(start + "the")) == "<<he"


def test_backspace_works_with_nothing_typed_and_the_box_is_filled_again() -> None:
    box = TypingBox()
    for left in range(len(FILL) - 1, 15, -1):
        assert _said(box.changed(box.value[: 2 + left])) == "<"
    assert box.full
    box.reset()
    assert not box.full


def test_typing_on_its_way_when_the_box_is_reset_is_kept() -> None:
    box = TypingBox()
    old = box.value + "ab"
    box.changed(old)
    new = box.reset()
    assert new != old
    assert _said(box.changed(old + "c")) == "c"  # sent before the reset came
    assert _said(box.changed(old + "cd")) == "d"
    assert _said(box.changed(new + "e")) == "e"


def test_what_the_page_did_itself_is_not_done_again() -> None:
    box = TypingBox()
    old = box.value + "one two"
    box.changed(old)
    box.reset("done")
    assert box.changed(old + "pasted") == []  # Ctrl+V: the page has pasted
    assert _said(box.changed(old + "pasted!")) == "!"  # typed before the box was reset
    box = TypingBox()
    old = box.value + "one two"
    box.changed(old)
    box.reset("done")
    assert box.changed(old[:-3]) == []  # Ctrl+Backspace: the page has taken the word


def test_what_is_typed_in_front_of_the_mark_counts() -> None:
    """A browser put the cursor there after an accented letter, and after a reset."""
    box = TypingBox()
    start = box.value
    assert _said(box.changed(start + "é")) == "é"
    assert not box.full
    assert _said(box.changed("." + start + "é")) == "."
    assert box.full  # the page resets it, which puts the cursor right
    box.reset()
    assert _said(box.changed(". a" + start + "é")) == " a"
    new = box.value
    assert _said(box.changed("b" + new)) == "b"


def test_a_reset_always_moves_the_cursor() -> None:
    box = TypingBox()
    lengths = [len(box.value), *(len(box.reset()) for _ in range(3))]
    assert all(a != b for a, b in itertools.pairwise(lengths))


def test_a_report_from_two_resets_ago_is_not_typed_again() -> None:
    """Two resets before the browser has had the first (found in Chromium, 2026-12-27)."""
    box = TypingBox()
    start = box.value
    assert _said(box.changed(start + "one")) == "one"
    box.reset()
    box.reset()
    assert _said(box.changed(start + "one.")) == "."
    assert _said(box.changed(start + "one. ")) == " "
    now = box.value
    assert _said(box.changed(now + "b")) == "b"
    assert box.changed(start + "one. x") == []  # it has had them both since


def test_typing_far_ahead_of_the_page() -> None:
    """A slow computer with a long page: hundreds of resets the browser has not had."""
    box = TypingBox()
    start = box.value
    for count in range(1, 300):
        assert _said(box.changed(start + "x" * count)) == "x"
        box.reset()
    assert _said(box.changed(box.value + "-5")) == "-5"


def test_a_key_straight_after_a_move_counts() -> None:
    """A busy computer: the box has not had its reset yet (a Backspace was lost, 2026-12-27)."""
    box = TypingBox()
    old = box.value + "ok"
    box.changed(old)
    box.reset("moved")
    box.reset("moved")
    assert _said(box.changed(old[:-1])) == "<"
    assert _said(box.changed(old[:-1] + "n")) == "n"


def test_typing_over_a_selection_leaves_the_taking_to_the_page() -> None:
    box = TypingBox()
    old = box.value + "one two"
    box.changed(old)
    box.reset("moved")  # Shift+Left, three times
    assert _said(box.changed(old[:-3] + "x")) == "x"
    box = TypingBox()
    old = box.value + "one two"
    box.changed(old)
    box.reset("moved")
    assert _said(box.changed(old[:-3])) == "<"
    box = TypingBox()
    box.changed(box.value + "one two")
    box.reset("moved")  # Ctrl+A
    assert _said(box.changed("x")) == "x"
    assert _said(box.changed("xy")) == "y"
    assert _said(box.changed(box.value + "z")) == "z"


def test_an_edit_before_the_end_types_the_end_again() -> None:
    """A phone's or an iPad's keyboard: two spaces are a full stop and a space."""
    box = TypingBox()
    start = box.value
    box.changed(start + "word ")
    assert _said(box.changed(start + "word. ")) == "<. "
    assert _said(box.changed(start + "Word. ")) == "<<<<<<Word. "
    box = TypingBox()  # the filling is never taken for the end of a word
    assert _said(box.changed(box.value[:12] + "a" + box.value[12:])) == "a"
