# Requirements traced here: FR-FX-UI-005
"""Exact trig values on every model (emulator check 6, AQ1 to AQ4; the evidence repository)."""

import pytest

from cassim.devices.scientific import keys as k
from cassim.devices.scientific import layouts as L
from cassim.devices.scientific.editor import Editor, Tok
from cassim.devices.scientific.layout import to_text
from cassim.devices.scientific.tutorials import layout_state


def answers(layout: L.Layout, function: str, angle: str, *, exact: bool = False) -> list[str]:
    """The answer after a reset, and what the fraction or decimal key turns it to."""
    state = layout_state(layout)
    if exact:
        state.setup.output = "math"
    state.editor = Editor([Tok(f"{function}("), *map(Tok, angle), Tok(")")])
    found = []
    for key in (k.EQ, k.SD):
        state.press(key)
        found.append(to_text(state.display().result))
    return found


@pytest.mark.parametrize("layout", [L.FX82, L.SX2, L.HP10S, L.EL531, L.TI30XS, L.TI34])
def test_a_half_is_a_fraction_first_on_the_ti30xs_alone(layout: L.Layout) -> None:
    wanted = ["1⌟2", "0.5"] if layout is L.TI30XS else ["0.5", "1⌟2"]
    assert answers(layout, "sin", "30") == wanted
    assert answers(layout, "cos", "60") == wanted
    assert answers(layout, "tan", "45")[0] == "1"


@pytest.mark.parametrize(
    ("layout", "first", "then"),
    [
        (L.FX82, "0.8660254038", "0.8660254038"),
        (L.SX2, "0.8660254038", "0.8660254038"),
        (L.HP10S, "0.866025403", "0.866025403"),  # the last digit cut, not rounded
        (L.EL531, "0.866025403", "0.866025403"),
        (L.TI30XS, "(√3)⌟2", "0.866025404"),
        (L.TI34, "0.866025404", "0.866025404"),
    ],
)
def test_only_the_ti30xs_has_surds(layout: L.Layout, first: str, then: str) -> None:
    assert answers(layout, "sin", "60") == [first, then]


@pytest.mark.parametrize("layout", [L.FX82, L.SX2])
def test_math_output_has_fractions_but_no_surds(layout: L.Layout) -> None:
    """AQ4: with MathO, sin 30° is 1/2 and sin 45° still a decimal."""
    assert answers(layout, "sin", "30", exact=True) == ["1⌟2", "0.5"]
    assert answers(layout, "sin", "45", exact=True)[0] == "0.7071067812"
