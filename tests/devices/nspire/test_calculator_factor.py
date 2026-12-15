# Requirements traced here: FR-CAT-001
"""Noether's Calculator page shows `factor` of a number as its prime factors, as the handheld
does (Reference Guide, factor(rationalNumber))."""

from __future__ import annotations

from cassim.devices.nspire.pages.calculator import calculator_on
from cassim.devices.nspire.ui.state import AppState


def _enter(state: AppState, line: str) -> None:
    for char in line:
        state.key_event(char)
    state.key_event("Enter")


def test_factor_of_a_number_is_drawn_as_prime_powers() -> None:
    state = AppState()
    _enter(state, "factor(360)")
    entry = calculator_on(state.document.current).history[-1]
    assert entry.result.text == "2^3*3^2*5"
    assert entry.result.latex == r"2^{3} \cdot 3^{2} \cdot 5"
    _enter(state, "ans+1")
    assert calculator_on(state.document.current).history[-1].result.text == "361"


def test_factor_of_a_fraction_is_drawn_stacked() -> None:
    state = AppState()
    _enter(state, "factor(12/35)")
    entry = calculator_on(state.document.current).history[-1]
    assert entry.result.text == "2^2*3/(5*7)"
    assert entry.result.latex == r"\frac{2^{2} \cdot 3}{5 \cdot 7}"
