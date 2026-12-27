"""The TI-30XS MultiView layout: its settings screen, tabbed menus, variables and conversions.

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
from cassim.devices.scientific.editor import Editor, Tok
from cassim.devices.scientific.layout import to_text
from cassim.devices.scientific.state import ScientificState
from cassim.devices.scientific.tutorials import layout_state

SECOND = "SHIFT"  # the layout's 2nd key


def ti() -> ScientificState:
    return layout_state(L.TI30XS)


def press(state: ScientificState, *keys: str) -> ScientificState:
    """Press the TI-30XS's keys, by key id; a digit string presses each digit."""
    for key_id in keys:
        ids = list(key_id) if key_id.isdigit() and len(key_id) > 1 else [key_id]
        for one in ids:
            lkey = L.TI30XS.key(one)
            for c in L.press(lkey, shift=state.shift, alpha=state.alpha):
                state.press(c)
    return state


def answer(state: ScientificState) -> str:
    return state.answer_text()


def test_the_ti_layout_starts_in_mathprint_degrees_and_float() -> None:
    state = ti()
    assert (state.setup.angle, state.setup.disp, state.setup.natural_output) == (
        "DEG",
        "Norm",
        True,
    )
    assert state.display().kind == "calc"


@pytest.mark.parametrize(
    ("keys", "expected"),
    [
        # 2nd √ 25 enter (2nd functions)
        ((SECOND, k.X2, "25", k.EQ), "5"),
        # 60 + 5 × (−)12 enter (order of operations)
        (("60", k.ADD, "5", k.MUL, k.NEG, "12", k.EQ), "0"),
        # 6 2nd x√ 64 enter
        (("6", SECOND, k.POW, "64", k.EQ), "2"),
        # 2 2nd % × 150 enter (percentages)
        (("2", SECOND, k.LPAREN, k.MUL, "150", k.EQ), "3"),
        # 52 prb 2 5 enter: nCr
        (("52", "PRB", "2", "5", k.EQ), "2598960"),
        # 4 prb 3 enter: 4!
        (("4", "PRB", "3", k.EQ), "24"),
        # 2nd angle ▶ 1 3 2nd , 4 ) enter: R▸Pr(3,4)
        ((SECOND, "PRB", k.RIGHT, "1", "3", SECOND, k.DOT, "4", k.RPAREN, k.EQ), "5"),
    ],
)
def test_guidebook_examples(keys: tuple[str, ...], expected: str) -> None:
    assert answer(press(ti(), *keys)) == expected


@pytest.mark.parametrize(
    ("keys", "expected"),
    [
        (("0", k.DOT, "5", k.EQ), "0.5"),  # a decimal typed in gives a decimal
        (("1", k.FRAC, "4", k.RIGHT, k.ADD, k.DOT, "5", k.EQ), "0.75"),
        (("1", k.FRAC, "4", k.RIGHT, k.ADD, "1", k.FRAC, "2", k.EQ), "3⌟4"),
    ],
)
def test_decimals_typed_in_give_decimal_answers(keys: tuple[str, ...], expected: str) -> None:
    assert answer(press(ti(), *keys)) == expected


def test_an_operator_first_continues_from_ans() -> None:
    state = press(ti(), "3", k.MUL, "3", k.EQ)
    assert answer(press(state, k.MUL, "3", k.EQ)) == "27"


def test_toggle_switches_an_exact_answer_to_a_decimal() -> None:
    state = press(ti(), SECOND, k.X2, "8", k.EQ)
    assert answer(state) == "2√2"
    assert answer(press(state, k.SD)) == "2.828427125"


def test_percent_conversion_is_typed_and_shown_on_enter() -> None:
    """1 n/d 5 ▶ 2nd ▸% enter shows 20%."""
    state = press(ti(), "1", k.FRAC, "5", k.RIGHT, SECOND, k.RPAREN)
    assert "▸%" in state.display().text()
    assert answer(press(state, k.EQ)) == "20%"


def test_fraction_to_decimal_conversion() -> None:
    """4 2nd U n/d 1 n/d 2 2nd f◂▸d enter: a mixed number shown as a decimal."""
    state = press(ti(), "4", SECOND, k.FRAC, "1", k.DOWN, "2", k.RIGHT, SECOND, "TABLE", k.EQ)
    assert answer(state) == "4.5"


def test_the_variable_key_cycles_and_sto_stores() -> None:
    """15 sto▸ x enter stores 15 in x; x yzt abc pressed twice types y."""
    state = press(ti(), "15", "STO", "VAR", k.EQ)
    assert float(state.variables["x"]) == 15
    state = press(state, "4", "STO", "VAR", "VAR", k.EQ)
    assert float(state.variables["y"]) == 4
    assert answer(press(state, k.AC, "VAR", k.MUL, "VAR", "VAR", k.EQ)) == "60"


def test_each_press_of_the_variable_key_replaces_the_last_variable() -> None:
    state = press(ti(), "VAR", "VAR", "VAR")
    assert state.display().text().strip() == "z"
    state = press(state, "VAR", "VAR", "VAR", "VAR", "VAR")
    assert state.display().text().strip() == "x"  # after c comes x again


def test_recall_lists_the_variables_and_inserts_one() -> None:
    state = press(ti(), "15", "STO", "VAR", k.EQ, k.AC, SECOND, "STO")
    assert state.display().options[0] == "▸1:x=15"
    assert answer(press(state, "1", k.ADD, "1", k.EQ)) == "16"


def test_clear_var_clears_the_seven_variables() -> None:
    state = press(ti(), "15", "STO", "VAR", k.EQ, SECOND, "VAR")
    assert state.display().title == "Clear Var"
    press(state, "1")
    assert float(state.variables["x"]) == 0


def test_the_mode_screen_sets_radians_and_scientific_notation() -> None:
    state = press(ti(), k.MODE)
    assert state.display().options[0] == "▸[DEG] RAD GRAD"
    press(state, k.RIGHT, k.EQ, k.DOWN, k.EQ, k.AC)  # the cursor stays in RAD's column: SCI
    assert (state.setup.angle, state.setup.disp) == ("RAD", "Sci")
    assert answer(press(state, k.SIN, k.FRAC, "PI", k.DOWN, "2", k.RIGHT, k.RPAREN, k.EQ)) == (
        "1×10⁰"
    )


def test_fixed_places_from_the_mode_screen() -> None:
    state = press(ti(), k.MODE, k.DOWN, k.DOWN, k.RIGHT, k.RIGHT, k.RIGHT, k.EQ, SECOND, k.MODE)
    assert (state.setup.disp, state.setup.digits) == ("Fix", 2)
    # ÷ gives a decimal first, in FIX 2 as anywhere; ◂▸ gives the fraction (SmartView, A2)
    assert answer(press(state, "2", k.DIV, "3", k.EQ)) == "0.67"
    assert answer(press(state, k.SD)) == "2⌟3"


def test_classic_shows_one_line() -> None:
    state = press(ti(), k.MODE, k.DOWN, k.DOWN, k.DOWN, k.EQ, k.AC)
    assert state.setup.input == "line"


def test_prb_and_angle_menus_have_two_tabs() -> None:
    state = press(ti(), "PRB")
    assert state.display().options == ("▸1:nPr", "2:nCr", "3:!")
    assert press(state, k.RIGHT).display().options == ("▸1:rand", "2:randint(")
    assert press(state, k.LEFT).display().options[0] == "▸1:nPr"
    press(state, k.AC, SECOND, "PRB")
    assert press(state, k.RIGHT).display().options[0] == "▸1:R▸Pr("


def test_degrees_minutes_and_seconds_add_and_show_as_dms() -> None:
    """12°31'45" + 26°54'38", then ▸DMS: 39°26'23" (the guidebook's angle problem)."""
    state = ti()
    for part in (("12", "1"), ("31", "2"), ("45", "3")):
        press(state, part[0], SECOND, "PRB", part[1])
    press(state, k.ADD)
    for part in (("26", "1"), ("54", "2"), ("38", "3")):
        press(state, part[0], SECOND, "PRB", part[1])
    press(state, k.EQ)
    assert float(state.variables["Ans"]) == pytest.approx(39 + 26 / 60 + 23 / 3600)
    press(state, SECOND, "PRB", "6", k.EQ)
    assert answer(state) == "39°26′23″"  # noqa: RUF001


def test_dms_conversion_of_a_decimal() -> None:
    """1.5 2nd angle 6 enter: 1°30'0"."""
    assert answer(press(ti(), "1", k.DOT, "5", SECOND, "PRB", "6", k.EQ)) == "1°30′0″"  # noqa: RUF001


@pytest.mark.parametrize(
    ("keys", "expected"),
    [
        # 1 n/d 3 + 1 n/d 4: in CLASSIC an operator ends the fraction
        (("1", k.FRAC, "3", k.ADD, "1", k.FRAC, "4", k.EQ), "7⌟12"),
        # 3 n/d 4 + 1 2nd U n/d 7 n/d 12 enter (the guidebook's Classic example)
        (("3", k.FRAC, "4", k.ADD, "1", SECOND, k.FRAC, "7", k.FRAC, "12", k.EQ), "7⌟3"),
    ],
)
def test_classic_fractions(keys: tuple[str, ...], expected: str) -> None:
    state = press(ti(), k.MODE, k.DOWN, k.DOWN, k.DOWN, k.EQ, k.AC)
    assert answer(press(state, *keys)) == expected


def test_hyperbolic_sine() -> None:
    """2nd hyp sin 5 ) + 2 enter."""
    state = press(ti(), SECOND, "PI", k.SIN, "5", k.RPAREN, k.ADD, "2", k.EQ)
    assert answer(state) == "76.20321058"


def test_errors_use_the_guidebook_names() -> None:
    state = press(ti(), "1", k.DIV, "0", k.EQ)
    assert state.display().title == "DIVIDE BY 0"
    assert state.display().footer == "Error"  # a second line, as on SmartView (A9)
    press(state, k.AC)
    assert state.screen == "calc"
    assert len(state.editor.items) == 3  # clear goes back to the entry, kept
    state = press(ti(), SECOND, k.X2, k.NEG, "4", k.EQ)
    assert state.display().title == "DOMAIN"


def test_reset_asks_first() -> None:
    state = press(ti(), "15", "STO", "VAR", k.EQ, SECOND, "0")
    assert state.display().options == ("▸1:No", "2:Yes")
    press(state, "2")
    assert float(state.variables["x"]) == 0


def test_the_settings_are_saved_with_the_calculator() -> None:
    state = press(ti(), k.MODE, k.DOWN, k.RIGHT, k.RIGHT, k.EQ, k.AC)
    assert state.ti_settings.notation == "ENG"
    again = ti()
    again.from_dict(state.to_dict())
    assert again.ti_settings.notation == "ENG"


def shown_entry(state: ScientificState) -> str:
    shown = state.display()
    return shown.title + to_text(shown.input)


def test_the_constant_applies_to_each_entry() -> None:
    """2nd K ×3 enter; 2 enter is 2×3, 5 enter 5×3; 2nd K turns it off (TI-SmartView, E2)."""
    state = press(ti(), SECOND, "DIV")
    assert state.display().title == "K="
    press(state, k.MUL, "3")
    assert state.display().title == "K="
    assert not state.annunciators()["K"]
    press(state, k.EQ)
    assert shown_entry(state) == "K=×3"
    assert state.annunciators()["K"]
    press(state, "2")
    assert shown_entry(state).startswith("2")
    press(state, k.EQ)
    assert (shown_entry(state), answer(state)) == ("2×3", "6")
    press(state, "5", k.EQ)
    assert (shown_entry(state), answer(state)) == ("5×3", "15")
    press(state, SECOND, "DIV")
    assert not state.annunciators()["K"]
    assert state.screen == "calc"
    assert answer(press(state, "2", k.EQ)) == "2"


def test_the_constant_guidebook_examples() -> None:
    """×2+3 on 4 and 6; reset to x² for 5 and 20; ×5−2 on −5 and −1 (guidebook, p. 35)."""
    state = press(ti(), SECOND, "DIV", k.MUL, "2", k.ADD, "3", k.EQ)
    assert answer(press(state, "4", k.EQ)) == "11"
    assert answer(press(state, "6", k.EQ)) == "15"
    press(state, SECOND, "DIV", SECOND, "DIV")
    assert shown_entry(state).startswith("K=×2+3")  # the old one, to change or clear
    press(state, k.AC, k.X2, k.EQ)
    assert answer(press(state, "5", k.EQ)) == "25"
    assert answer(press(state, "20", k.EQ)) == "400"
    state = press(ti(), SECOND, "DIV", k.MUL, "5", k.SUB, "2", k.EQ)
    assert answer(press(state, k.NEG, "5", k.EQ)) == "−27"
    assert answer(press(state, k.NEG, "1", k.EQ)) == "−7"


def test_the_constant_on_an_empty_line_uses_the_last_answer() -> None:
    state = press(ti(), "7", k.EQ, SECOND, "DIV", k.ADD, "2", k.EQ)
    assert answer(press(state, k.EQ)) == "9"
    assert answer(press(state, k.EQ)) == "11"


def test_the_constant_stays_on_the_line_after_an_error() -> None:
    """Check 6, AR4: clear leaves `5÷0×3`, the cursor before the ×; enter adds K again."""
    state = press(ti(), SECOND, "DIV", k.MUL, "3", k.EQ, "5", k.DIV, "0", k.EQ)
    assert (state.screen, state.display().title) == ("error", "DIVIDE BY 0")
    press(state, k.AC)
    assert shown_entry(state).startswith("5÷0")
    assert len(state.editor.items) == 5
    press(state, k.DEL, "5", k.EQ)
    assert (shown_entry(state), answer(state)) == ("5÷5×3×3", "9")


def test_an_empty_or_abandoned_constant_stays_off() -> None:
    for last in ((k.EQ,), (SECOND, "DIV"), (SECOND, k.MODE)):
        state = press(ti(), SECOND, "DIV", *last)
        assert state.display().title == ""
        assert not state.annunciators()["K"]
        assert answer(press(state, "4", k.EQ)) == "4"


def test_classic_reset_and_another_calculator_turn_the_constant_off() -> None:
    def on() -> ScientificState:
        return press(ti(), SECOND, "DIV", k.MUL, "3", k.EQ)

    classic = press(on(), k.MODE, k.DOWN, k.DOWN, k.DOWN, k.EQ, k.AC)
    assert classic.setup.input == "line"
    reset = press(on(), SECOND, "0", "2")
    for state in (classic, reset):
        assert not state.annunciators()["K"]
        assert answer(press(state, "4", k.EQ)) == "4"
    for state in (on(), press(ti(), SECOND, "DIV", k.MUL)):
        state.use_layout(L.TI34.modes, linear=False, dialect="ti", model="ti34")
        assert (state.ti_k_on, state.ti_setting_op, state.display().title) == (False, 0, "")


@pytest.mark.parametrize(
    "line",
    [
        [Tok("2"), Tok("→"), Tok("x")],  # AR8
        [Tok("Ans"), Tok("▸FD")],  # AR10
        [Tok("2"), Tok("▸%")],
    ],
)
def test_the_constant_makes_a_store_or_a_conversion_an_error(line: list[Tok]) -> None:
    """Check 6, AR8 and AR10: K goes after `→x` and `▸%` too. Copied, and explained (Simon,
    2026-12-27)."""
    state = press(ti(), SECOND, "DIV", k.MUL, "3", k.EQ, "2", k.EQ)
    state.editor = Editor(list(line))
    state.editor.end()
    state.showing_result = False
    press(state, k.EQ)
    shown = state.display()
    assert shown.title == "SYNTAX"
    assert "2nd K" in shown.footer
    assert float(state.variables["x"]) == 0
    state.standard_errors = True
    assert "2nd K" not in state.display().footer
    press(state, k.AC)
    assert len(state.editor.items) == len(line) + 2
    press(state, SECOND, "DIV")
    assert not state.annunciators()["K"]
    press(state, k.AC, "6", k.MUL, k.EQ)  # an error of the line's own says nothing of K
    assert "2nd K" not in state.display().footer


def test_enter_on_an_old_line_copies_it_first() -> None:
    """Check 6, AR3: ▲ to `2×3`, enter writes it on a new line; enter again adds K."""
    state = press(ti(), SECOND, "DIV", k.MUL, "3", k.EQ, "2", k.EQ, "5", k.EQ, k.UP, k.EQ)
    assert not state.showing_result
    press(state, k.EQ)
    assert (shown_entry(state), answer(state)) == ("2×3×3", "18")
