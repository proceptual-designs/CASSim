# Requirements traced here: FR-CALC-004
"""The Nspire's history as emulator run 9 showed it (2026-12-10: `emulator-calc10-results.md`
Part D, in the evidence repository)."""

from __future__ import annotations

from cassim.device.editor import Kind, Row, Template
from cassim.devices.nspire.pages.calculator import calculator_on
from cassim.devices.nspire.ui.state import AppState


def _fractions(row: Row | tuple[object, ...]) -> int:
    """The stacked fractions in a row, in templates' boxes too."""
    count = 0
    for node in row:
        if isinstance(node, Template):
            count += node.kind is Kind.FRACTION
            count += sum(_fractions(slot) for slot in node.slots)
    return count


def test_define_draws_its_right_side_stacked() -> None:
    """R9-D9: `Define g(x)=1/2+x` is drawn with ½ stacked; the result is Done."""
    state = AppState()
    for char in "Define g(x)=1/2+x":
        state.key_event(char)
    state.key_event("Enter")
    entry = calculator_on(state.document.current).history[-1]
    assert entry.result.text == "Done"
    assert entry.text == "Define g(x)=1/2+x"
    assert _fractions(entry.nodes) == 1
    assert r"\frac{1}{2}" in entry.latex


def test_a_piecewise_template_draws_its_values_stacked() -> None:
    """R9-D9: a 2-piece template with `1/2` typed in a value draws ½ stacked in the history."""
    state = AppState()
    calculator = calculator_on(state.document.current)
    calculator.editor.insert_template(Kind.PIECEWISE, (2, 2))
    for part in ("1/2", "x<0", "x", "x>0"):
        for char in part:
            state.key_event(char)
        calculator.editor.tab()
    state.key_event("Enter")
    entry = calculator.history[-1]
    assert entry.text == "piecewise(1/2,x<0,x,x>0)"
    assert _fractions(entry.nodes) == 1
    assert r"\frac{1}{2}" in entry.latex
    assert r"\frac{1}{2}" in entry.result.latex
