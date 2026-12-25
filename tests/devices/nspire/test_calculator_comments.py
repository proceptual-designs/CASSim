# Requirements traced here: FR-CALC-001
"""Actions ▸ Insert comment on a Calculator page (emulator run 8, R8-D2 item 5)."""

from cassim.device.editor import missing_closers, split_comment, text_places
from cassim.device.engine import RemoteSession
from cassim.devices.nspire.document import loads
from cassim.devices.nspire.pages.calculator import Calculator, calculator_of
from cassim.devices.nspire.screen import render
from cassim.devices.nspire.ui.state import AppState
from cassim.doc.serialize import dumps


def typed(state: AppState, text: str) -> None:
    for character in text:
        state.key_event(character)


def comment(state: AppState, text: str) -> None:
    state.run_action("open_menu", "menu")
    state.key_event("1")
    state.key_event("6")
    typed(state, text)
    state.key_event("Enter")


def calculator(state: AppState) -> Calculator:
    found = calculator_of(state.document.current)
    assert found is not None
    return found


def test_a_comment_is_a_line_with_no_result() -> None:
    state = AppState()
    typed(state, "2+3")
    state.key_event("Enter")
    comment(state, "pi is (about 3, or x^2")
    page = calculator(state)
    assert page.error is None
    assert page.history[-1].text == "©pi is (about 3, or x^2"  # as typed: no π, no power
    assert page.history[-1].result.text == ""
    lines = render(state.document).lines
    assert [line.text for line in lines] == ["2+3", "5", "©pi is (about 3, or x^2", ""]
    typed(state, "ans*2")
    state.key_event("Enter")
    assert page.history[-1].result.text == "10"  # the comment is not an answer


def test_a_comment_can_be_brought_down_changed_and_entered_again() -> None:
    state = AppState()
    comment(state, "hello")
    state.key_event("ArrowUp")
    page = calculator(state)
    assert page.recall == (0, "entry")  # it has no result to pick first
    state.key_event("Enter")
    typed(state, "2")
    state.key_event("Enter")
    assert [entry.text for entry in page.history] == ["©hello", "©hello2"]


def test_a_comment_after_an_entry_is_kept_and_not_worked_out() -> None:
    state = AppState()
    typed(state, "x:=4/2 ")
    state.run_action("insert", "©")
    typed(state, "half of ans, pi")
    state.key_event("Enter")
    page = calculator(state)
    assert page.error is None
    assert page.history[0].result.text == "2"
    assert "".join(str(node) for node in page.history[0].source).endswith("©half of ans, pi")


def test_comments_are_saved() -> None:
    state = AppState()
    comment(state, "part (a)")
    opened = calculator_of(loads(dumps(state.document)).current)
    assert opened is not None
    assert [entry.text for entry in opened.history] == ["©part (a)"]


def test_a_comment_does_not_wait_for_the_engine() -> None:
    page = Calculator(RemoteSession(0))
    for character in "©hi":
        page.editor.insert(character)
    page._enter(approximate=False)
    assert page.pending is None
    assert len(page.history) == 1


def test_where_the_text_is() -> None:
    assert text_places('a"b"c©d"') == {2, 6, 7}
    assert text_places('"©"+1') == {1}
    assert split_comment('"©"+(1©(x') == (list('"©"+(1'), list("©(x"))
    assert missing_closers(list("(1©(x")) == ")"
