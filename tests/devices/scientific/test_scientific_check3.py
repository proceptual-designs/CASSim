"""Emulator check 3 (2026-12-10): what the makers' own PC emulators showed, as tests.

Rows are named as in the evidence repository's `docs/testing/emulator-scientific3-results.md`
(FX: the fx-82AU PLUS II 2nd edition emulator, SX: the SX-II MATRIXn emulator, HP: the HP 10s
Virtual Calculator, EL: the Sharp EL-531TH simulator; E and F: TI-SmartView 2.1.3 on the
TI-30XS and TI-34 MultiView). Each starts from Reset All, as the captures did. Decided by Simon
on 2026-12-11 (decision 0046, check 3 section): follow the emulators, except that the HP 10s's
degrees, minutes and seconds use the minute and second marks, and no trailing point or `'`
separator is added.

Requirements: FR-FX-DSP-002, FR-FX-DSP-004, FR-FX-DSP-008, FR-FX-MEM-001, FR-FX-STA-002,
FR-FX-UI-005. E12 (the TI-30XS's HYP mark) is in `test_scientific_ui.py`.
"""

from __future__ import annotations

import pytest

from cassim.devices.scientific import display as fmt
from cassim.devices.scientific import keys as k
from cassim.devices.scientific import layouts as L
from cassim.devices.scientific.display import Setup
from cassim.devices.scientific.state import ScientificState
from cassim.devices.scientific.tutorials import layout_state

S, A = k.SHIFT, k.ALPHA
SECOND = "SHIFT"  # the TI layouts' 2nd key
STAT = (SECOND, "DATA")
QUIT = (SECOND, k.MODE)
BOTH_TI = pytest.mark.parametrize("layout", [L.TI30XS, L.TI34], ids=lambda layout: layout.id)


def fresh(layout: L.Layout = L.FX82) -> ScientificState:
    """The calculator after its own Reset All."""
    state = layout_state(layout)
    state.reset()
    return state


def keys(layout: L.Layout, state: ScientificState, *names: str) -> ScientificState:
    """Press the layout's keys by key id; a digit string presses each digit. An id the layout
    has no key for (a `TI_` function) goes to the calculator as it is."""
    for name in names:
        for one in list(name) if name.isdigit() else [name]:
            if one.startswith("TI_"):
                state.press(one)
                continue
            for key in L.press(layout.key(one), shift=state.shift, alpha=state.alpha):
                state.press(key)
    return state


def shown(state: ScientificState) -> str:
    return state.error if state.screen == "error" else state.answer_text()


def column(*values: str) -> tuple[str, ...]:
    """Key ids that type each value into a TI list and move down."""
    out: list[str] = []
    for value in values:
        whole, _, part = value.partition(".")
        out += [whole] if whole else []
        out += [k.DOT, part] if part else []
        out.append(k.DOWN)
    return tuple(out)


# ---- Part A: fx-82AU PLUS II ------------------------------------------------------------------


def test_a1_history_reaches_15_calculations() -> None:
    """FR-FX-DSP-004: after 1 = 2 = … 40 =, ▲ from AC reaches 40 back to 26, and no further."""
    state = fresh()
    for n in range(1, 41):
        keys(L.FX82, state, str(n), k.EQ)
    keys(L.FX82, state, k.AC)
    keys(L.FX82, state, *[k.UP] * 15)
    assert shown(state) == "26"
    assert not state.annunciators()["▲"]
    keys(L.FX82, state, k.UP, k.UP)
    assert shown(state) == "26"
    assert shown(keys(L.FX82, state, k.DOWN)) == "27"
    other = fresh(L.HP10S)
    for n in range(1, 41):
        keys(L.HP10S, other, str(n), k.EQ)
    assert len(other.history) == 30  # the other calculators keep 30


def test_a2_arrows_do_nothing_while_a_statement_shows_with_disp() -> None:
    state = fresh()
    keys(L.FX82, state, "3", k.ADD, "3", A, k.X3, "3", k.MUL, "3", k.EQ)
    assert shown(state) == "6"
    assert state.annunciators()["Disp"]
    keys(L.FX82, state, k.LEFT, k.LEFT, k.RIGHT)
    assert shown(state) == "6"
    assert state.annunciators()["Disp"]
    assert shown(keys(L.FX82, state, k.EQ)) == "9"
    keys(L.FX82, state, k.LEFT)
    assert not state.showing_result
    assert state.display().text().startswith("3+3:3×3")
    assert state.editor.pos == len(state.editor.items)


def test_a3_an_empty_statement_is_an_error_when_equals_reaches_it() -> None:
    """1::2: the first = shows 1 with Disp; the second is Syntax ERROR, and stays; ◀ puts the
    cursor on the second colon."""
    state = fresh()
    keys(L.FX82, state, "1", A, k.X3, A, k.X3, "2", k.EQ)
    assert shown(state) == "1"
    assert state.annunciators()["Disp"]
    keys(L.FX82, state, k.EQ)
    assert shown(state) == "Syntax ERROR"
    assert shown(keys(L.FX82, state, k.EQ)) == "Syntax ERROR"
    keys(L.FX82, state, k.LEFT)
    assert state.display().text().startswith("1::2")
    assert state.editor.pos == 2
    start = fresh()
    keys(L.FX82, start, A, k.X3, A, k.NEG, k.MUL, "3", k.EQ)  # :A×3
    assert shown(start) == "Syntax ERROR"


def test_a4_sto_adds_the_store_to_the_entry_and_runs_it() -> None:
    """FR-FX-MEM-001: 2 STO A is 2→A / 2; 2:A×3 STO A runs 2 (Disp), then A×3→A / 6."""
    state = fresh()
    keys(L.FX82, state, "2", S, k.RCL, k.NEG)
    assert state.display().text() == "2→A\n2"
    assert float(state.variables["A"]) == 2
    keys(L.FX82, state, k.AC, "2", A, k.X3, A, k.NEG, k.MUL, "3", S, k.RCL, k.NEG)
    assert shown(state) == "2"
    assert state.annunciators()["Disp"]
    keys(L.FX82, state, k.EQ)
    assert state.display().text() == "A×3→A\n6"
    assert float(state.variables["A"]) == 6
    assert not state.annunciators()["Disp"]
    assert shown(keys(L.FX82, state, k.AC, k.RCL, k.NEG)) == "6"
    after = fresh()
    keys(L.FX82, after, "5", k.EQ, S, k.RCL, k.NEG)  # on an answer: Ans→A
    assert after.display().text() == "Ans→A\n5"


# ---- Part B: SX-II MATRIXn --------------------------------------------------------------------


def test_b3_the_sx2_has_the_colon_and_multi_statements() -> None:
    assert L.SX2.key(k.X3).alpha_label == ":"
    state = fresh(L.SX2)
    keys(L.SX2, state, "3", k.ADD, "3", A, k.X3, "3", k.MUL, "3", k.EQ)
    assert shown(state) == "6"
    assert state.annunciators()["Disp"]
    assert shown(keys(L.SX2, state, k.EQ)) == "9"
    assert not state.annunciators()["Disp"]
    assert shown(keys(L.SX2, state, k.EQ)) == "6"


# ---- Part C: HP 10s ---------------------------------------------------------------------------


def test_c8_the_10s_answers_a_decimal_and_its_dms_key_turns_it() -> None:
    """FR-FX-DSP-008: 2°20°30°+0°39°30° = gives 3; ° ' " gives the degrees, minutes and
    seconds (Simon: with the minute and second marks, no trailing point), and again 3."""
    state = fresh(L.HP10S)
    keys(L.HP10S, state, "2", k.DMS, "20", k.DMS, "30", k.DMS, k.ADD)
    keys(L.HP10S, state, "0", k.DMS, "39", k.DMS, "30", k.DMS, k.EQ)
    assert shown(state) == "3"
    assert shown(keys(L.HP10S, state, k.DMS)) == "3°0′0″"  # noqa: RUF001
    assert shown(keys(L.HP10S, state, k.DMS)) == "3"


@pytest.mark.parametrize("layout", [L.HP10S, L.EL531], ids=lambda layout: layout.id)
def test_c10_d3_d4_no_trailing_point_or_tick_separators(layout: L.Layout) -> None:
    """Simon, 2026-12-11: 150 stays 150 (the emulators show 150.), and the EL-531 adds no '
    separators (1'234'500. on the simulator); the 10s keeps its commas."""
    state = fresh(layout)
    assert shown(keys(layout, state, "2", k.MUL, "75", k.EQ)) == "150"
    big = shown(keys(layout, state, "12345", k.MUL, "100", k.EQ))
    assert big == ("1,234,500" if layout is L.HP10S else "1234500")


# ---- Part D: EL-531TH -------------------------------------------------------------------------


def test_d8_eng_shows_ten_digits() -> None:
    """ENG with TAB 9: 0.624 is 624.0000000×10⁻³ (ten digits), not 624.000000000."""
    eng = Setup(disp="Eng", digits=9)
    assert fmt.to_text(fmt.decimal(0.624, eng)) == fmt.to_text(fmt.decimal(624e-3, eng))
    assert fmt.decimal(0.624, eng)[0] == fmt.Text("624.0000000")
    assert fmt.decimal(0.16, eng)[0] == fmt.Text("160.0000000")
    assert fmt.decimal(1.5, eng)[0] == fmt.Text("1.500000000")
    assert fmt.decimal(0.624, Setup(disp="Eng", digits=2))[0] == fmt.Text("624.00")


# ---- Part E: TI-30XS MultiView ----------------------------------------------------------------


def test_e4_e5_divide_keeps_a_surd_and_gives_a_decimal_otherwise() -> None:
    """FR-FX-UI-005: √8÷2 is √2 and √2÷2 is √2/2 on the TI-30XS; π÷2 is 1.570796327; on the
    TI-34 √8÷2 is a decimal."""
    root = (SECOND, k.X2)
    assert shown(keys(L.TI30XS, fresh(L.TI30XS), *root, "8", k.RIGHT, k.DIV, "2", k.EQ)) == "√2"
    half = keys(L.TI30XS, fresh(L.TI30XS), *root, "2", k.RIGHT, k.DIV, "2", k.EQ)
    assert shown(half) == "(√2)⌟2"
    assert shown(keys(L.TI30XS, half, k.SD)) == "0.707106781"
    assert shown(keys(L.TI30XS, fresh(L.TI30XS), "PI", k.DIV, "2", k.EQ)) == "1.570796327"
    assert shown(keys(L.TI30XS, fresh(L.TI30XS), "1", k.DIV, "3", k.EQ)) == "0.333333333"
    ti34 = keys(L.TI34, fresh(L.TI34), k.SQRT, "8", k.RIGHT, k.DIV, "2", k.EQ)
    assert shown(ti34) == "1.414213562"


def _quartiles(lists: tuple[tuple[str, ...], tuple[str, ...]]) -> tuple[str, str, str]:
    state = keys(L.TI30XS, fresh(L.TI30XS), "DATA", *column(*lists[0]), k.RIGHT)
    keys(L.TI30XS, state, *column(*lists[1]))
    keys(L.TI30XS, state, *STAT, "1", k.DOWN, k.RIGHT, k.RIGHT, k.EQ, k.EQ)
    found = dict(line.split(":")[1].split("=") for line in state.menu_spec().options)
    return found["Q1"], found["Med"], found["Q3"]


def test_e8_e9_quartiles_when_the_total_meets_the_position() -> None:
    """FR-FX-STA-002: 2, 3, 4 with 0.5, 0.5, 3: Q1 3.5 (the total is 1 at 3, exactly n/4, so
    the mean of 3 and 4), Med 4, Q3 4. 1 to 5 with 1, 1, 1.5, 1, 1: 2, 3, 4. And the earlier D5
    (2, 3, 4 with 1.5, 2, 1): 2, 3, 3."""
    assert _quartiles((("2", "3", "4"), ("0.5", "0.5", "3"))) == ("3.5", "4", "4")
    assert _quartiles((("1", "2", "3", "4", "5"), ("1", "1", "1.5", "1", "1"))) == ("2", "3", "4")
    assert _quartiles((("2", "3", "4"), ("1.5", "2", "1"))) == ("2", "3", "3")


@BOTH_TI
def test_e11_f10_clear_on_a_stat_error_goes_to_the_data_editor(layout: L.Layout) -> None:
    """STAT (lists of unequal length) and FRQ DOMAIN (a negative frequency), started from the
    home screen: quit does nothing; clear goes to the data editor at L1(1)."""
    state = keys(layout, fresh(layout), "DATA", *column("33", "49"), k.RIGHT)
    keys(layout, state, *column("5", "14", "1"), *QUIT)
    keys(layout, state, *STAT, "2", k.DOWN, k.DOWN, k.EQ)
    assert (state.screen, state.display().title) == ("error", "STAT")
    keys(layout, state, *QUIT)
    assert state.screen == "error"
    keys(layout, state, k.AC)
    assert state.screen == "ti_data"
    assert state.ti_data_cursor == (0, 0)
    keys(layout, state, k.RIGHT, k.NEG, "1", k.EQ, k.DOWN, k.DEL, *QUIT)  # L2 −1 14
    keys(layout, state, *STAT, "1", k.DOWN, k.RIGHT, k.RIGHT, k.EQ, k.EQ)
    assert (state.screen, state.display().title) == ("error", "FRQ DOMAIN")
    keys(layout, state, k.AC)
    assert (state.screen, state.ti_data_cursor) == ("ti_data", (0, 0))
    other = keys(layout, fresh(layout), "1", k.DIV, "0", k.EQ, k.AC)
    assert other.screen == "calc"  # other errors still go back to the entry


# ---- Part F: TI-34 MultiView ------------------------------------------------------------------


def test_f3_the_ti34_toggle_never_gives_a_surd() -> None:
    """FR-FX-UI-005: √8 is 2.828427125, and ◂▸ leaves it so (never 2√2); π still toggles."""
    state = keys(L.TI34, fresh(L.TI34), k.SQRT, "8", k.EQ)
    assert shown(state) == "2.828427125"
    assert shown(keys(L.TI34, state, k.SD)) == "2.828427125"
    assert shown(keys(L.TI34, state, k.SD)) == "2.828427125"
    pi = keys(L.TI34, fresh(L.TI34), "PI", k.EQ)
    assert shown(pi) == "π"
    assert shown(keys(L.TI34, pi, k.SD)) == "3.141592654"
    surd = keys(L.TI30XS, fresh(L.TI30XS), SECOND, k.X2, "8", k.EQ, k.SD, k.SD)
    assert shown(surd) == "2√2"  # the TI-30XS still toggles back to the surd
