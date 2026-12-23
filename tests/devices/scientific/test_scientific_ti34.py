"""The TI-34 MultiView layout: its menus in place of function keys, int÷, op1 and op2, and its
mode screen.

Each case is an example from TI's guidebook (`references/scientific/` in the evidence
repository), pressed on the layout's own keys. They are checked against the guidebook only: not
yet on TI-SmartView or a calculator.

Requirements: FR-FX-UI-005.
Cited: FR-FX-UI-005.
"""

from __future__ import annotations

import pytest

from cassim.devices.scientific import keys as k
from cassim.devices.scientific import layouts as L
from cassim.devices.scientific.state import ScientificState
from cassim.devices.scientific.tutorials import layout_state

SECOND = "SHIFT"  # the layout's 2nd key
COMMA = (SECOND, k.DOT)


def ti34() -> ScientificState:
    return layout_state(L.TI34)


def press(state: ScientificState, *keys: str) -> ScientificState:
    """Press the TI-34's keys, by key id; a digit string presses each digit."""
    for key_id in keys:
        ids = list(key_id) if key_id.isdigit() and len(key_id) > 1 else [key_id]
        for one in ids:
            lkey = L.TI34.key(one)
            for c in L.press(lkey, shift=state.shift, alpha=state.alpha):
                state.press(c)
    return state


def answer(state: ScientificState) -> str:
    return state.answer_text()


@pytest.mark.parametrize(
    ("keys", "expected"),
    [
        # math 1 30 2nd , 84 ) enter: lcm(30,84)
        (("MATH", "1", "30", *COMMA, "84", k.RPAREN, k.EQ), "420"),
        # math ▶ 7 10 2nd , 6 ) enter: remainder(10,6)
        (("MATH", k.RIGHT, "7", "10", *COMMA, "6", k.RPAREN, k.EQ), "4"),
        # math ▶ 2 π 2nd , 3 ) enter: round(π,3)
        (("MATH", k.RIGHT, "2", "PI", *COMMA, "3", k.RPAREN, k.EQ), "3.142"),
        # math ▶ 3 23.45 ) enter: iPart(23.45); then fPart
        (("MATH", k.RIGHT, "3", "23", k.DOT, "45", k.RPAREN, k.EQ), "23"),
        (("MATH", k.RIGHT, "4", "23", k.DOT, "45", k.RPAREN, k.EQ), "0.45"),
        # 2 math 3 enter: 2³; math 4 8 ) enter: ³√(8)
        (("2", "MATH", "3", k.EQ), "8"),
        (("MATH", "4", "8", k.RPAREN, k.EQ), "2"),
        # 2nd log ▶ 1 5 ) × 2 enter: ln(5)×2
        ((SECOND, "PRB", k.RIGHT, "1", "5", k.RPAREN, k.MUL, "2", k.EQ), "3.218875825"),
        # 2nd log ▶ 2 .5 enter: e^(.5)
        ((SECOND, "PRB", k.RIGHT, "2", k.DOT, "5", k.EQ), "1.648721271"),
        # 2nd log 1 1 ) enter: log(1)
        ((SECOND, "PRB", "1", "1", k.RPAREN, k.EQ), "0"),
        # 2nd trig 3 45 ) enter: tan(45) in degrees; 2nd trig 6 1 ) enter: tan⁻¹(1)
        ((SECOND, "PI", "3", "45", k.RPAREN, k.EQ), "1"),
        ((SECOND, "PI", "6", "1", k.RPAREN, k.EQ), "45"),
        # 2 % × 150 enter
        (("2", "PCT", k.MUL, "150", k.EQ), "3"),
        # 2 ×10ⁿ 5 enter
        (("2", k.EXP, "5", k.EQ), "200000"),
        # (2 + 6) 2nd x⁻¹ enter
        ((k.LPAREN, "2", k.ADD, "6", k.RPAREN, SECOND, k.EXP, k.EQ), "1⌟8"),
    ],
)
def test_guidebook_examples(keys: tuple[str, ...], expected: str) -> None:
    assert answer(press(ti34(), *keys)) == expected


def test_integer_divide_gives_quotient_and_remainder() -> None:
    """17589 2nd int÷ 60 enter, then 2nd ans 2nd int÷ 60 enter: 4 hours 53 minutes 9 seconds.
    Only the quotient goes to ans."""
    state = press(ti34(), "17589", SECOND, k.DIV, "60", k.EQ)
    assert answer(state) == "293r9"
    assert float(state.variables["Ans"]) == 293
    press(state, SECOND, k.NEG, SECOND, k.DIV, "60", k.EQ)
    assert answer(state) == "4r53"


def test_integer_divide_by_zero() -> None:
    state = press(ti34(), "17", SECOND, k.DIV, "0", k.EQ)
    assert state.display().title == "DIVIDE BY 0"


def test_stored_operations() -> None:
    """2nd set op1 × 2 + 3 enter; 4 op1 gives 11 and 6 op1 gives 15 at once."""
    state = press(ti34(), SECOND, "OP1", k.MUL, "2", k.ADD, "3", k.EQ)
    assert answer(press(state, "4", "OP1")) == "n=1  11"  # a counter, as on SmartView (F2)
    assert answer(press(state, "6", "OP1")) == "n=1  15"
    assert answer(press(state, "OP1")) == "n=2  33"
    press(state, SECOND, "OP2", k.ADD)
    assert state.display().title == "op2="  # it stays while the operation is typed


def test_an_operation_applies_again_to_its_answer() -> None:
    """2nd set op2 × 10 enter; 1 op2 op2 op2 gives 1000."""
    state = press(ti34(), SECOND, "OP2", k.MUL, "10", k.EQ, "1", "OP2", "OP2", "OP2")
    assert answer(state) == "n=3  1000"


def test_harrys_savings() -> None:
    """The guidebook's problem: + 15 a week from 0, sixteen weeks to reach 240."""
    state = press(ti34(), SECOND, "OP1", k.ADD, "15", k.EQ, "0")
    for _ in range(16):
        press(state, "OP1")
    assert answer(state) == "n=16  240"


def test_an_operation_not_set_is_an_error() -> None:
    state = press(ti34(), "4", "OP1")
    assert state.display().title == "OP NOT DEFINED"


def test_the_mode_screen_has_the_ti34s_rows() -> None:
    state = press(ti34(), k.MODE)
    lines = state.display().options
    assert lines[0] == "▸[DEG] RAD"
    assert lines[1] == "[NORM] SCI"
    assert lines[4] == "[Un/d] n/d"
    assert lines[5] == "[MANSIMP] AUTOSIMP"
    press(state, k.DOWN, k.DOWN, k.DOWN, k.DOWN, k.RIGHT, k.EQ, k.AC)
    assert state.setup.fraction == "d/c"


def test_fractions_show_as_mixed_numbers() -> None:
    """n/d 3 ▼ 4 ▶ + 1 U n/d 7 ▼ 12 enter: 2 1/3 (Un/d is the TI-34's default)."""
    state = press(ti34(), k.FRAC, "3", k.DOWN, "4", k.RIGHT, k.ADD, "1", "MIXED", "7", k.DOWN)
    assert answer(press(state, "12", k.EQ)) == "2 1⌟3"


def test_improper_to_mixed_conversion() -> None:
    """9 n/d 2 ▶ 2nd n/d◂▸Un/d enter."""
    state = press(ti34(), k.MODE, k.DOWN, k.DOWN, k.DOWN, k.DOWN, k.RIGHT, k.EQ, k.AC)
    assert answer(press(state, "9", k.FRAC, "2", k.EQ)) == "9⌟2"
    state = press(state, "9", k.FRAC, "2", k.RIGHT, SECOND, "MIXED", k.EQ)
    assert answer(state) == "4 1⌟2"


def test_the_angle_menu_has_no_gradians() -> None:
    state = press(ti34(), SECOND, "MATH")
    assert state.display().options == ("▸1:°", "2:′", "3:″", "4:ʳ", "5:▸DMS")  # noqa: RUF001
    assert answer(press(state, k.AC, "1", k.DOT, "5", SECOND, "MATH", "5", k.EQ)) == "1°30′0″"  # noqa: RUF001


def test_menus_in_place_of_function_keys() -> None:
    state = press(ti34(), SECOND, "PI")
    assert state.display().options[3] == "4:sin⁻¹("
    state = press(ti34(), "MATH")
    assert state.display().options == ("▸1:lcm(", "2:gcd(", "3:³", "4:³√(")
    assert press(state, k.RIGHT).display().options[-1] == "7:remainder("


def test_simplify_is_not_built_yet() -> None:
    state = press(ti34(), "SIMP")
    assert state.display().title == "Not built yet"


def test_reset_keeps_the_ti34() -> None:
    state = press(ti34(), SECOND, "0", "2", k.MODE)
    assert len(state.display().options) == 6
