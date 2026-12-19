"""Shortcuts for another kind of page do nothing on a Calculator page: ctrl+M (a Notes page's
Math Box) crashed it with "unknown action 'notes'" (Simon, 2026-12-18), and ctrl+T (a Graphs
page's table) did the same."""

import pytest

from cassim.devices.nspire import pages
from cassim.devices.nspire.keymap import COMPUTER, HANDHELD, Binding
from cassim.devices.nspire.pages.calculator import calculator_on
from cassim.devices.nspire.ui.state import AppState


@pytest.mark.parametrize("key", ["ctrl+m", "ctrl+t"])
def test_another_pages_shortcut_does_nothing_on_a_calculator_page(key: str) -> None:
    state = AppState()
    calculator = calculator_on(state.document.current)
    state.run(Binding("insert", "2"))
    state.run(COMPUTER[key])
    assert calculator.editor.linear() == "2"
    assert calculator.history == []
    assert calculator.error is None


@pytest.mark.parametrize("kind", [str(page.kind) for page in pages.PAGES])
def test_no_shortcut_crashes_a_new_page(kind: str) -> None:
    """Every key of both keymaps on a new page of each kind."""
    skipped = {"new_document", "add_problem", "add_page", "next_page", "prev_page"}
    for keys in (COMPUTER, HANDHELD):
        for binding in keys.values():
            if binding.action in skipped:
                continue
            state = AppState()
            state.run(Binding("add_page", kind))
            state.run(binding)
