"""The TI MultiView layouts: cases from the code review of 2026-12-03, each one a key sequence
that crashed or gave a wrong answer. Checked against the guidebooks only.

Requirements: FR-FX-UI-005.
Cited: FR-FX-UI-005.
"""

from __future__ import annotations

import pytest

from cassim.devices.scientific import examples, ti
from cassim.devices.scientific import keys as k
from cassim.devices.scientific import layouts as L
from cassim.devices.scientific.editor import Tok
from cassim.devices.scientific.state import MODES, ScientificState
from cassim.devices.scientific.tutorials import layout_state

SECOND = "SHIFT"  # the layout's 2nd key
BOTH = pytest.mark.parametrize("layout", [L.TI30XS, L.TI34], ids=lambda layout: layout.id)


def press(layout: L.Layout, state: ScientificState, *keys: str) -> ScientificState:
    """Press the layout's keys, by key id; a digit string presses each digit. An id the layout
    has no key for (a `TI_` function) goes to the calculator as it is."""
    for key_id in keys:
        ids = list(key_id) if key_id.isdigit() and len(key_id) > 1 else [key_id]
        for one in ids:
            if one.startswith("TI_"):
                state.press(one)
                continue
            for c in L.press(layout.key(one), shift=state.shift, alpha=state.alpha):
                state.press(c)
    return state


def fresh(layout: L.Layout) -> ScientificState:
    return layout_state(layout)


def use(state: ScientificState, layout: L.Layout) -> None:
    state.use_layout(
        layout.modes, linear=layout.linear, dialect=layout.dialect, model=layout.id
    )  # as the Calculator keys chip does


# ---- round( and statistics past the range ---------------------------------------------------


def test_round_of_a_number_too_large_to_round_is_the_number() -> None:
    state = fresh(L.TI34)
    press(L.TI34, state, "MATH")
    state.press(k.RIGHT)
    press(L.TI34, state, "2", "1", k.EXP, "30")
    state.press(k.RIGHT)  # out of the exponent
    press(L.TI34, state, SECOND, k.DOT, "2", k.RPAREN, k.EQ)
    assert state.screen == "calc"
    assert float(state.variables["Ans"]) == 1e30


@BOTH
def test_statistics_of_huge_values_show_an_error_and_do_not_crash(layout: L.Layout) -> None:
    state = fresh(layout)
    press(layout, state, "DATA", "1", k.EXP, "60", k.EQ, SECOND, "DATA", "1")
    state.press(k.DOWN)
    state.press(k.DOWN)
    state.press(k.EQ)  # CALC
    shown = state.display().options  # drawing the list must not raise
    assert any(line.endswith("=Error") for line in shown) or state.screen == "error"


def test_two_variable_statistics_that_overflow_are_an_error() -> None:
    state = fresh(L.TI30XS)
    press(L.TI30XS, state, "DATA", "1", k.EXP, "80", k.EQ)
    state.press(k.RIGHT)
    press(L.TI30XS, state, "2", k.EQ, SECOND, "DATA", "2")
    for _ in range(2):
        state.press(k.DOWN)
    state.press(k.EQ)
    assert state.screen == "error"


# ---- CLASSIC ---------------------------------------------------------------------------------


def classic() -> ScientificState:
    state = fresh(L.TI30XS)
    state.setup.input = state.setup.output = "line"
    return state


def test_classic_takes_operators_under_a_root_and_in_a_power() -> None:
    state = press(L.TI30XS, classic(), "2", k.POW, k.LPAREN, "3", k.ADD, "1", k.RPAREN, k.EQ)
    assert state.answer_text() == "16"
    state = press(L.TI30XS, classic(), SECOND, k.X2, k.LPAREN, "4", k.ADD, "5", k.RPAREN, k.EQ)
    assert state.answer_text() == "3"


def test_classic_still_ends_a_fraction_at_an_operator() -> None:
    state = press(L.TI30XS, classic(), "3", k.FRAC, "4", k.ADD, "1", k.FRAC, "4", k.EQ)
    assert state.answer_text() == "1"


def test_classic_shows_decimals_unless_a_fraction_is_typed() -> None:
    """FR-FX-UI-005: CLASSIC has no surds or exact trig values (sin(30°) is 0.5, √8 a decimal);
    a fraction typed with n/d still gives a fraction."""
    state = press(L.TI30XS, classic(), "TI_TRIG", "1", "30", k.RPAREN, k.EQ)
    assert state.answer_text() == "0.5"
    state = press(L.TI30XS, classic(), SECOND, k.X2, "8", k.EQ)
    assert state.answer_text() == "2.828427125"
    assert press(L.TI30XS, classic(), "1", k.FRAC, "3", k.EQ).answer_text() == "1⌟3"


# ---- f◂▸d on an answer ------------------------------------------------------------------------


def test_fd_on_a_decimal_answer_gives_the_fraction_and_back() -> None:
    state = press(L.TI30XS, fresh(L.TI30XS), "0", k.DOT, "25", k.EQ)
    assert state.answer_text() == "0.25"
    press(L.TI30XS, state, "TI_FD", k.EQ)
    assert state.answer_text() == "1⌟4"
    press(L.TI30XS, state, "TI_FD", k.EQ)
    assert state.answer_text() == "0.25"
    press(L.TI30XS, state, "TI_FD", k.EQ)
    assert state.answer_text() == "1⌟4"


def test_fd_on_a_divide_answer_gives_the_fraction_and_back() -> None:
    """SmartView H2: 1 ÷ 4 is 0.25; f◂▸d gives 1/4, then 0.25 again."""
    state = press(L.TI30XS, fresh(L.TI30XS), "1", k.DIV, "4", k.EQ)
    assert state.answer_text() == "0.25"
    press(L.TI30XS, state, "TI_FD", k.EQ)
    assert state.answer_text() == "1⌟4"
    press(L.TI30XS, state, "TI_FD", k.EQ)
    assert state.answer_text() == "0.25"
    fraction = press(L.TI30XS, fresh(L.TI30XS), "1", k.FRAC, "4", k.EQ)
    assert fraction.answer_text() == "1⌟4"
    press(L.TI30XS, fraction, "TI_FD", k.EQ)
    assert fraction.answer_text() == "0.25"


# ---- the degree mark --------------------------------------------------------------------------


def degrees(state: ScientificState, *before: str) -> ScientificState:
    """Type `before`, then ° from the angle menu."""
    press(L.TI30XS, state, *before, SECOND, "PRB", "1")
    return state


def test_the_degree_mark_means_degrees_in_radian_mode() -> None:
    state = fresh(L.TI30XS)
    state.setup.angle = "RAD"
    degrees(state, k.SIN, "30")
    press(L.TI30XS, state, k.RPAREN, k.EQ)
    assert float(state.variables["Ans"]) == pytest.approx(0.5)


def test_an_angle_in_degrees_answers_as_a_number_until_dms_is_asked_for() -> None:
    state = degrees(fresh(L.TI30XS), "12")
    press(L.TI30XS, state, k.EQ)
    assert state.answer_text() == "12"


# ---- mode from another screen -----------------------------------------------------------------


@BOTH
def test_mode_from_a_menu_opens_the_settings_screen_but_not_from_an_error(
    layout: L.Layout,
) -> None:
    """SmartView H3: mode from a menu opens the settings; on an error it does nothing, and
    clear returns to the entry."""
    state = press(layout, fresh(layout), "PRB", k.MODE)
    assert state.screen == "ti_mode"
    assert state.display().options[0].startswith("▸[DEG]")
    state = press(layout, fresh(layout), "1", k.DIV, "0", k.EQ)
    assert state.screen == "error"
    press(layout, state, k.MODE)
    assert state.screen == "error"
    press(layout, state, k.AC)
    assert state.screen == "calc"
    assert len(state.editor.items) == 3


# ---- a change of calculator -------------------------------------------------------------------


@pytest.mark.parametrize("keys", [("DATA",), (k.MODE,)])
def test_another_calculator_does_not_keep_the_tis_screen(keys: tuple[str, ...]) -> None:
    state = press(L.TI30XS, fresh(L.TI30XS), *keys)
    assert state.screen.startswith("ti_")
    use(state, L.DEFAULT)
    assert state.screen == "calc"
    assert state.display().kind == "calc"


def test_another_ti_starts_with_its_own_settings() -> None:
    state = press(L.TI30XS, fresh(L.TI30XS), k.MODE)
    state.press(k.DOWN)
    state.press(k.RIGHT)
    state.press(k.EQ)  # SCI
    assert state.setup.disp == "Sci"
    use(state, L.TI34)
    assert state.setup.disp == "Norm"
    press(L.TI34, state, k.MODE)
    assert state.display().options[1] == "[NORM] SCI"


def test_the_settings_screen_shows_what_setup_holds() -> None:
    """The Settings dialog writes SETUP: the TI's screen reads it and does not keep its own."""
    state = fresh(L.TI30XS)
    state.setup.disp, state.setup.digits, state.setup.trim = "Fix", 3, False
    press(L.TI30XS, state, k.MODE)
    lines = state.display().options
    assert lines[1].startswith("[NORM]")
    assert "[3]" in lines[2]
    assert ti.chosen(state)[2] == 4


def test_the_ti34_has_no_gradians_to_cycle_to() -> None:
    state = fresh(L.TI34)
    state.set_angle("RAD")
    state.set_angle("GRA")
    assert state.setup.angle == "DEG"
    other = fresh(L.TI30XS)
    other.set_angle("GRA")
    use(other, L.TI34)
    assert other.setup.angle == "DEG"


# ---- examples and the computer keyboard --------------------------------------------------------


@BOTH
def test_the_fx82s_examples_are_not_offered(layout: L.Layout) -> None:
    for index in range(len(examples.EXAMPLES)):
        assert layout.title in examples.missing(index, layout, layout.modes)


def test_a_typed_x_is_the_tis_variable() -> None:
    state = fresh(L.TI30XS)
    press(L.TI30XS, state, "5", "TI_STO", "TI_VAR", k.EQ)
    for key in (k.ALPHA, k.RPAREN, k.ADD, "1", k.EQ):  # what typing x + 1 Enter sends
        state.press(key)
    assert state.answer_text() == "6"
    state.press(k.ALPHA)
    state.press(k.SD)  # y
    assert [item.id for item in state.editor.items if isinstance(item, Tok)] == ["y"]


# ---- from the batch's second review (2026-12-04) ------------------------------------------------


def test_a_file_saved_in_table_mode_opens_in_comp_on_a_ti() -> None:
    """The TI MultiView layouts have COMP only and no key to leave another mode."""
    saved = ScientificState(allowed_modes=("COMP", "STAT", "VERIFY", "TABLE"))
    saved.press(k.MODE)
    saved.press("4")
    assert saved.mode == "TABLE"
    ti_state = ScientificState()
    ti_state.use_layout(("COMP",), linear=False, dialect="ti", model="ti30xs")
    ti_state.from_dict(saved.to_dict())
    assert (ti_state.mode, ti_state.screen) == ("COMP", "calc")


def test_a_reload_keeps_the_fx82s_stat_editor() -> None:
    """The first layout after a saved state is loaded is not a change of calculator."""
    state = ScientificState()
    state.use_layout(MODES, linear=False, model="fx82")
    state.press(k.MODE)
    state.press("2")
    state.press("1")
    state.press("5")
    state.press(k.EQ)  # a value: a STAT state with no data opens on the calculation screen
    assert state.screen == "stat_editor"
    again = ScientificState()
    again.from_dict(state.to_dict())
    assert again.screen == "stat_editor"
    again.use_layout(MODES, linear=False, model="fx82", switch_display=False)
    assert again.screen == "stat_editor"
