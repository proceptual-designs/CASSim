"""Emulator check 4 (2026-12-11): what the makers' own PC emulators showed, as tests.

Rows are named as in the evidence repository's `docs/testing/emulator-scientific4-results.md`
(A: the fx-82AU PLUS II 2nd edition emulator, B: the SX-II MATRIXn emulator, D: the Sharp
EL-531TH simulator, E: TI-SmartView 2.1.3 on the TI-30XS MultiView). Each starts from Reset
All, as the captures did. Decision 0046, check 4 section. The TI-34's MANSIMP rows (F) wait
for Simon and are not built.

Requirements: FR-FX-DSP-004, FR-FX-MEM-001, FR-FX-STA-002, FR-FX-UI-005.
"""

from __future__ import annotations

from cassim.devices.scientific import keys as k
from cassim.devices.scientific import layouts as L
from cassim.devices.scientific.state import ScientificState
from cassim.devices.scientific.tutorials import layout_state

S, A = k.SHIFT, k.ALPHA
SECOND = "SHIFT"  # the TI layouts' 2nd key
STAT = (SECOND, "DATA")
QUIT = (SECOND, k.MODE)


def fresh(layout: L.Layout = L.FX82) -> ScientificState:
    """The calculator after its own Reset All."""
    state = layout_state(layout)
    state.reset()
    return state


def keys(layout: L.Layout, state: ScientificState, *names: str) -> ScientificState:
    """Press the layout's keys by key id; a digit string presses each digit."""
    for name in names:
        for one in list(name) if name.isdigit() else [name]:
            for key in L.press(layout.key(one), shift=state.shift, alpha=state.alpha):
                state.press(key)
    return state


def shown(state: ScientificState) -> str:
    return state.error if state.screen == "error" else state.answer_text()


def reached(layout: L.Layout, state: ScientificState) -> list[str]:
    """AC, then ▲ until it stops: the answers ▲ reaches, newest first."""
    keys(layout, state, k.AC)
    seen: list[str] = []
    while True:
        keys(layout, state, k.UP)
        if seen and state.history_index == len(state.history) - len(seen):
            break
        seen.append(shown(state))
    return seen


# ---- Part A: fx-82AU PLUS II, and B3: SX-II ---------------------------------------------------


def test_a1_the_fx82_history_is_limited_by_memory() -> None:
    """FR-FX-DSP-004: twelve long entries (123456789×987654321 and the like): ▲ reaches 7; with
    short ones (1 = … 40 =) it reaches 15 (check 3)."""
    state = fresh()
    seconds = [f"98765432{d}" for d in "13456789"]
    entries = [("123456789", s) for s in seconds] + [(f"12345678{d}", "987654321") for d in "1345"]
    for first, second in entries:
        keys(L.FX82, state, first, k.MUL, second, k.EQ)
    assert len(state.history) == 7
    assert state.display().text().startswith("123456785×987654321")
    assert shown(state) == "1.219326272×10¹⁷"
    assert len(reached(L.FX82, state)) == 7
    short = fresh()
    for n in range(1, 41):
        keys(L.FX82, short, str(n), k.EQ)
    found = reached(L.FX82, short)
    assert (len(found), found[-1]) == (15, "26")


def test_b3_the_sx2_reaches_16_short_entries() -> None:
    """FR-FX-DSP-004: on the SX-II, 1 = … 40 =, then ▲ reaches 40 back to 25."""
    state = fresh(L.SX2)
    for n in range(1, 41):
        keys(L.SX2, state, str(n), k.EQ)
    found = reached(L.SX2, state)
    assert (len(found), found[0], found[-1]) == (16, "40", "25")


def test_other_calculators_keep_30() -> None:
    state = fresh(L.HP10S)
    for _ in range(12):
        keys(L.HP10S, state, "123456789", k.MUL, "987654321", k.EQ)
    for n in range(1, 41):
        keys(L.HP10S, state, str(n), k.EQ)
    assert len(state.history) == 30


def test_a2_sto_on_an_empty_line_shows_and_stores_nothing() -> None:
    """FR-FX-MEM-001: 7 STO A, 2+3 =, AC, STO A: the screen stays blank and A keeps 7. STO on
    an answer is still Ans→A. The SX-II is taken to do the same."""
    for layout in (L.FX82, L.SX2):
        state = fresh(layout)
        keys(layout, state, "7", S, k.RCL, k.NEG)
        assert state.display().text() == "7→A\n7"
        keys(layout, state, "2", k.ADD, "3", k.EQ, k.AC, S, k.RCL, k.NEG)
        assert not state.showing_result
        assert state.editor.is_empty()
        assert not state.shift
        assert float(state.variables["A"]) == 7
        keys(layout, state, "2", k.ADD, "3", k.EQ, S, k.RCL, k.NEG)
        assert state.display().text() == "Ans→A\n5"
        assert float(state.variables["A"]) == 5


# ---- Part D: EL-531TH -------------------------------------------------------------------------


def test_d1_tab_is_offered_only_once_fix_sci_or_eng_is_set() -> None:
    """In NORM1 SET UP shows FSE and an unnumbered TAB whose key does nothing; after SET UP 0 2
    (ENG) it is 1:TAB, and TAB 2 gives 624.00×10⁻³ for 0.624."""
    state = fresh(L.EL531)
    keys(L.EL531, state, "SETUP")
    assert state.menu_spec().options == ("0:FSE", "TAB")
    keys(L.EL531, state, "1")
    assert state.menu == "sh_setup"
    keys(L.EL531, state, "0", "2", "SETUP")
    assert state.menu_spec().options == ("0:FSE", "1:TAB")
    keys(L.EL531, state, "1", "2", "0", k.DOT, "624", k.EQ)
    assert shown(state) == "624.00×10⁻³"


# ---- Part E: TI-30XS MultiView ----------------------------------------------------------------


def test_e1_the_surd_term_comes_first() -> None:
    """FR-FX-UI-005: (1+√2)÷2 is (√2+1)/2, stacked; √8÷4 and √12÷3 as before."""
    root = (SECOND, k.X2)
    one = keys(L.TI30XS, fresh(L.TI30XS), k.LPAREN, "1", k.ADD, *root, "2", k.RIGHT)
    keys(L.TI30XS, one, k.RPAREN, k.DIV, "2", k.EQ)
    assert shown(one) == "(√2+1)⌟2"
    assert shown(keys(L.TI30XS, fresh(L.TI30XS), *root, "8", k.RIGHT, k.DIV, "4", k.EQ)) == (
        "(√2)⌟2"
    )
    third = keys(L.TI30XS, fresh(L.TI30XS), *root, "12", k.RIGHT, k.DIV, "3", k.EQ)
    assert shown(third) == "(2√3)⌟3"


def test_e2_quit_does_nothing_on_an_error_and_clear_keeps_the_entry() -> None:
    """DIVIDE BY 0: 2nd quit leaves the error showing; clear goes home with 1÷0 still on the
    line and the cursor in it."""
    for layout in (L.TI30XS, L.TI34):
        state = keys(layout, fresh(layout), "1", k.DIV, "0", k.EQ)
        assert (state.screen, state.error) == ("error", "DIVIDE BY 0")
        keys(layout, state, *QUIT)
        assert (state.screen, state.error) == ("error", "DIVIDE BY 0")
        assert not state.shift
        keys(layout, state, k.AC)
        assert state.screen == "calc"
        assert not state.showing_result
        assert state.display().text().startswith("1÷0")


def test_e3_sx_is_an_error_with_frequencies_that_are_not_whole() -> None:
    """FR-FX-STA-002: L1 2, 3, 4 with L2 1, 0.5, 2.5: n=4, x̄=3.375, Sx=Error, σx 0.856956825."""
    state = keys(L.TI30XS, fresh(L.TI30XS), "DATA", "2", k.DOWN, "3", k.DOWN, "4", k.DOWN)
    keys(L.TI30XS, state, k.RIGHT, "1", k.DOWN, k.DOT, "5", k.DOWN, "2", k.DOT, "5", k.DOWN)
    keys(L.TI30XS, state, *STAT, "1", k.DOWN, k.RIGHT, k.RIGHT, k.EQ, k.EQ)
    lines = [line.split(":", 1)[1] for line in state.menu_spec().options]
    assert lines[:3] == ["n=4", "x̄=3.375", "Sx=Error"]
    assert lines[3].startswith("σx=0.85695682")


def test_the_subtract_key_starts_a_negative_number_on_the_casio_keypads() -> None:
    """Simon's check S-A4 (2026-12-13): − 2 = gives −2 on the fx-82, where CASSim said Syntax
    ERROR; 3 × − 2 = gives −6. Other makers' keypads are not recorded, so they keep the error."""
    for layout in (L.FX82, L.SX2):
        assert shown(keys(layout, fresh(layout), k.SUB, "2", k.EQ)) == "−2", layout.id
        assert shown(keys(layout, fresh(layout), "3", k.MUL, k.SUB, "2", k.EQ)) == "−6"
    state = fresh(L.FX82)
    keys(L.FX82, state, "5", k.EQ, k.SUB, "2", k.EQ)
    assert shown(state) == "3"  # after an answer − still continues from Ans


def test_the_ti30xs_starts_an_empty_lines_subtract_from_ans() -> None:
    """Simon's check (2026-12-13): on the TI-30XS, − 3 shows Ans−3; its (−) key adds another sign
    each press, so (−)(−)3 is 3."""
    state = keys(L.TI30XS, fresh(L.TI30XS), "5", k.EQ, k.AC, k.SUB, "3")
    assert [getattr(item, "id", None) for item in state.editor.items] == ["Ans", "−", "3"]
    assert shown(keys(L.TI30XS, state, k.EQ)) == "2"
    assert shown(keys(L.TI30XS, fresh(L.TI30XS), k.NEG, k.NEG, "3", k.EQ)) == "3"


def test_the_el531_starts_an_empty_lines_subtract_with_zero() -> None:
    """Simon's check (2026-12-13): on the EL-531, − 3 shows 0−3 and gives −3; 6 × − 3 is still an
    error (its +/− key is needed there)."""
    state = keys(L.EL531, fresh(L.EL531), k.SUB, "3")
    assert [getattr(item, "id", None) for item in state.editor.items] == ["0", "−", "3"]
    assert shown(keys(L.EL531, state, k.EQ)) == "−3"
    assert keys(L.EL531, fresh(L.EL531), "6", k.MUL, k.SUB, "3", k.EQ).screen == "error"


def test_a_calculation_from_another_model_is_marked_in_the_history() -> None:
    """Simon (2026-12-13): a calculation typed on the fx-82 and reached with ▲ on the EL-531 shows
    "fx-82" small in the status row, as re-run there it follows the EL-531's rules; the mark is
    kept in a saved state, and a calculation typed on this model has none."""
    state = keys(L.FX82, fresh(L.FX82), "2", k.ADD, "3", k.EQ)
    state.use_layout(L.EL531.modes, linear=L.EL531.linear, dialect="sharp", model="el531")
    keys(L.EL531, state, "4", k.EQ, k.ON, k.UP)  # ON/C clears the line
    assert state.entry_model() == ""  # 4, typed here
    keys(L.EL531, state, k.UP)
    assert (shown(state), state.entry_model()) == ("5", "fx-82")
    reopened = fresh(L.EL531)
    reopened.use_layout(L.EL531.modes, linear=L.EL531.linear, dialect="sharp", model="el531")
    reopened.from_dict(state.to_dict())
    assert [entry.model for entry in reopened.history] == ["fx82", "el531"]


def test_the_el531s_norm1_keeps_small_decimals_and_norm2_switches() -> None:
    """Simon (2026-12-13): CASSim had Casio's numbering. On the EL-531, NORM1 (the default after
    a reset) keeps decimals down to 10⁻⁹; NORM2 switches below 0.01 (emulator check 3: 1÷2000 is
    5×10⁻⁴ in NORM2)."""
    state = fresh(L.EL531)
    assert shown(keys(L.EL531, state, "1", k.DIV, "2000", k.EQ)) == "0.0005"
    for choice, expected in ((4, "5×10⁻⁴"), (3, "0.0005")):
        state = fresh(L.EL531)
        state._sh_pick_fse(choice)
        assert shown(keys(L.EL531, state, "1", k.DIV, "2000", k.EQ)) == expected
