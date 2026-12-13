"""The TI-30X MultiView's function table, from TI's guidebook (pp. 33 to 35): table, y=, TABLE
SETUP (Start, Step, Auto or Ask-x, OK) and the x | y table. Pressed on the TI-30XS's own keys.

Requirements: FR-FX-UI-005.
Cited: FR-FX-UI-005.
"""

from __future__ import annotations

from cassim.devices.scientific import keys as k
from cassim.devices.scientific import layouts as L
from cassim.devices.scientific.layout import to_text
from cassim.devices.scientific.state import ScientificState
from cassim.devices.scientific.tutorials import layout_state

SECOND = "SHIFT"


def ti(layout: L.Layout = L.TI30XS) -> ScientificState:
    return layout_state(layout)


def press(state: ScientificState, *keys: str, layout: L.Layout = L.TI30XS) -> ScientificState:
    """Press the calculator's keys, by key id; a digit string presses each digit."""
    for key_id in keys:
        ids = list(key_id) if key_id.isdigit() and len(key_id) > 1 else [key_id]
        for one in ids:
            lkey = layout.key(one)
            for c in L.press(lkey, shift=state.shift, alpha=state.alpha):
                state.press(c)
    return state


def rows(state: ScientificState) -> tuple[tuple[str, ...], ...]:
    grid = state.display().grid
    assert grid is not None
    return grid.rows


def bottom(state: ScientificState) -> str:
    return to_text(state.display().input)


def parabola() -> ScientificState:
    """The guidebook's first problem: y = x(36 − x), Start 15, Step 3, Auto."""
    state = press(ti(), "TABLE", "VAR", k.LPAREN, "36", k.SUB, "VAR", k.RPAREN, k.EQ)
    return press(state, "15", k.DOWN, "3", k.DOWN, k.DOWN, k.EQ)


def test_table_lists_the_function_from_start_in_steps() -> None:
    """FR-FX-UI-005: Start 15, Step 3 shows (18, 324), the vertex, in the first three rows."""
    state = parabola()
    assert state.screen == "ti_table"
    assert rows(state) == (("15", "315"), ("18", "324"), ("21", "315"))
    grid = state.display().grid
    assert grid is not None
    assert grid.numbered is False  # x and y only, no row numbers
    assert bottom(state) == "x=15"


def test_the_arrows_scroll_and_the_bottom_line_shows_the_cell() -> None:
    state = press(parabola(), k.DOWN, k.DOWN, k.DOWN, k.RIGHT)
    assert rows(state) == (("18", "324"), ("21", "315"), ("24", "288"))
    assert bottom(state) == "y=288"


def test_the_setup_screen_shows_the_choices() -> None:
    state = press(ti(), "TABLE", "VAR", k.X2, k.EQ)
    assert state.display().title == "TABLE SETUP"
    assert state.display().options == ("▸Start=0", "Step=1", "[Auto] Ask-x", "OK")


def test_ask_x_takes_the_x_values_typed() -> None:
    """The guidebook's second problem: y = 3600 − 450x, Ask-x; y(8) is 0, so 8 months."""
    state = press(ti(), "TABLE", "3600", k.SUB, "450", "VAR", k.EQ)
    state = press(state, "0", k.DOWN, "1", k.DOWN, k.RIGHT, k.EQ, k.DOWN, k.EQ)
    assert rows(state) == (("", ""), ("", ""), ("", ""))
    press(state, "8", k.EQ, "5", k.EQ)
    assert rows(state)[:2] == (("8", "0"), ("5", "1350"))


def test_the_function_is_kept_for_next_time_and_saved() -> None:
    state = parabola()
    press(state, SECOND, "MODE")  # quit
    assert state.screen == "calc"
    press(state, "TABLE")
    assert state.screen == "ti_table_fx"
    assert to_text(state.display().input).startswith("x(36−x)")
    again = ti()
    again.from_dict(state.to_dict())
    assert again.ti_table_function.items == state.ti_table_function.items
    assert float(again.ti_table_start) == 15
    assert float(again.ti_table_step) == 3


def test_a_row_that_cannot_be_worked_out_says_error() -> None:
    state = press(
        ti(), "TABLE", "1", "FRAC", "VAR", k.RIGHT, k.EQ, "NEG", "2", k.DOWN, k.DOWN, k.DOWN
    )
    press(state, k.EQ)
    assert rows(state)[2] == ("0", "ERROR")


def test_a_step_of_zero_is_refused() -> None:
    state = press(ti(), "TABLE", "VAR", k.EQ, k.DOWN, "0", k.DOWN, k.DOWN, k.EQ)
    assert state.screen == "error"
    press(state, k.AC)
    assert state.screen == "ti_table_setup"


def test_clear_backs_up_one_screen_at_a_time() -> None:
    state = press(parabola(), k.AC)
    assert state.screen == "ti_table_setup"
    press(state, k.AC)
    assert state.screen == "ti_table_fx"
    press(state, k.AC)  # clears the function
    assert state.ti_table_function.is_empty()
    press(state, k.AC)
    assert state.screen == "calc"


def test_the_ti34_has_no_table_key() -> None:
    assert all(key is None or key.id != "TABLE" for row in L.TI34.rows for key in row)


def test_a_computer_keyboards_x_types_x_in_the_table_and_data_editor() -> None:
    """Simon (2026-12-13): x on the keyboard (ALPHA and the fx-82's `)`) typed `)` in the
    table's y= and the data editor, though it typed x on the home screen."""
    state = ti()
    for key in ("TI_TABLE", k.ALPHA, k.RPAREN, k.X2):
        state.press(key)
    assert to_text(state.display().input).startswith("x²")
    state = ti()
    for key in ("TI_DATA", k.ALPHA, k.RPAREN):
        state.press(key)
    assert to_text(state.display().input).startswith("x")
