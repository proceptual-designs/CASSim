# Requirements traced here: FR-CAT-001, FR-CALC-004
"""Noether's menus and pages as emulator check 6, run 12 showed them (2026-12-15:
`emulator-check6-run12-results.md`, parts AN and AE, in the evidence repository)."""

from __future__ import annotations

from cassim.devices.nspire.pages.calculator import Calculator, calculator_on
from cassim.devices.nspire.ui.state import AppState


def _calculator(state: AppState) -> Calculator:
    return calculator_on(state.document.current)


def _type(state: AppState, text: str) -> None:
    for char in text:
        state.key_event(char)


def test_difference_list_pastes_delta_list_and_a_typed_delta_list_is_shown_so() -> None:
    """Run 12 AN8: Menu > Statistics > List operations > 6 Difference list pastes `ΔList()`;
    a typed `deltaList(` is taken and shown as `ΔList(` in the history."""
    state = AppState()
    for key in ("F2", "6", "4", "6"):
        state.key_event(key)
    calculator = _calculator(state)
    assert calculator.editor.linear() == "ΔList()"
    calculator.editor.clear()
    _type(state, "deltaList({1,4,9})")
    state.key_event("Enter")
    entry = calculator.history[-1]
    assert (entry.text, entry.result.text) == ("ΔList({1,4,9})", "{3,5}")
    _type(state, "ΔList({1,4,9,16})")
    state.key_event("Enter")
    assert calculator.history[-1].result.text == "{3,5,7}"
