"""The TI MultiView layouts' data editor (L1 to L3), 1-Var and 2-Var Stats and StatVars.

Each case is an example from TI's guidebooks (`references/scientific/` in the evidence
repository), pressed on the layout's own keys. They are checked against the guidebooks only:
not yet on TI-SmartView or a calculator.

Requirements: FR-FX-UI-005.
Cited: FR-FX-UI-005 FR-FX-STA-002 FR-FX-STA-004 FR-FX-STA-005.
"""

from __future__ import annotations

import pytest

from cassim.devices.scientific import keys as k
from cassim.devices.scientific import layouts as L
from cassim.devices.scientific.state import ScientificState
from cassim.devices.scientific.tutorials import layout_state

SECOND = "SHIFT"  # the layout's 2nd key
STAT = (SECOND, "DATA")
QUIT = (SECOND, k.MODE)


def press(layout: L.Layout, state: ScientificState, *keys: str) -> ScientificState:
    """Press the layout's keys, by key id; a digit string presses each digit."""
    for key_id in keys:
        ids = list(key_id) if key_id.isdigit() and len(key_id) > 1 else [key_id]
        for one in ids:
            for c in L.press(layout.key(one), shift=state.shift, alpha=state.alpha):
                state.press(c)
    return state


def column(*values: str) -> tuple[str, ...]:
    """The keys that type values down a list: each value, then ▼."""
    keys: list[str] = []
    for value in values:
        whole, _, part = value.partition(".")
        keys += [whole] if whole else []
        keys += [k.DOT, part] if part else []
        keys.append(k.DOWN)
    return tuple(keys)


def options(state: ScientificState) -> tuple[str, ...]:
    """The menu on screen, without the cursor mark."""
    return tuple(line.removeprefix("▸") for line in state.menu_spec().options)


BOTH = pytest.mark.parametrize("layout", [L.TI30XS, L.TI34], ids=lambda layout: layout.id)


@BOTH
def test_data_shows_three_lists_and_takes_numbers(layout: L.Layout) -> None:
    state = press(layout, layout_state(layout), "DATA", *column("45", "55"), k.RIGHT, "30", k.EQ)
    shown = state.display()
    assert shown.kind == "grid"
    assert shown.grid is not None
    assert shown.grid.headers == ("L1", "L2", "L3")
    assert shown.grid.rows[0] == ("45", "30", "")
    assert [float(x) for x in state.ti_lists[0]] == [45, 55]
    assert shown.grid.cursor == (1, 1)  # below the 30, ready for the next


@BOTH
def test_one_variable_statistics(layout: L.Layout) -> None:
    """The mean of {45, 55, 55, 55}: data data ▼▼▼ enter clears all, 2nd stat 1 ▼▼ enter works
    it out, 2 types x̄ on the home screen, and × 2 enter carries on from it."""
    state = press(layout, layout_state(layout), "DATA", "DATA", k.DOWN, k.DOWN, k.DOWN, k.EQ)
    press(layout, state, *column("45", "55", "55"), "55", k.EQ, *STAT, "1", k.DOWN, k.DOWN, k.EQ)
    assert state.display().title == "StatVars"
    assert options(state)[:2] == ("1:n=4", "2:x̄=52.5")
    assert press(layout, state, "2", k.EQ).answer_text() == "52.5"
    assert press(layout, state, k.MUL, "2", k.EQ).answer_text() == "105"


@BOTH
def test_two_variable_statistics_predict_x(layout: L.Layout) -> None:
    """(45, 30) and (55, 25): the line's x for y = 45 is 15. StatVars is on the stat menu once
    there are statistics, and ▲ from the top reaches the end of its list."""
    state = press(layout, layout_state(layout), "DATA", *column("45", "55"), k.RIGHT)
    press(layout, state, *column("30", "25"), *STAT, "2", k.DOWN, k.DOWN, k.EQ, *QUIT)
    assert state.screen == "calc"
    press(layout, state, *STAT)
    assert options(state)[-1] == "3:StatVars"
    ups = 6 if layout is L.TI30XS else 2  # the TI-30XS lists minX to maxY last
    press(layout, state, "3", *([k.UP] * ups), k.EQ, "45", k.RPAREN, k.EQ)
    assert state.answer_text() == "15"


def test_weighted_average_with_a_frequency_list() -> None:
    """The TI-30XS guidebook's test scores 12, 13, 10, 11 with weights 1, 0.5, 1, 0.5: n is 3 and
    the mean 11.33; Sx is an error for frequencies that are not whole. Changing the last score
    to 15 gives a mean of 12."""
    layout = L.TI30XS
    state = press(layout, layout_state(layout), "DATA", *column("12", "13", "10", "11"), k.RIGHT)
    press(layout, state, *column("1", ".5", "1", ".5"))
    press(layout, state, *STAT, "1", k.DOWN, k.RIGHT, k.RIGHT, k.EQ, k.EQ)
    assert options(state)[:3] == ("1:n=3", "2:x̄=11.33333333", "3:Sx=Error")
    assert float(state.ti_stat["Σx"]) == 34  # the weighted sum of the scores
    press(layout, state, *QUIT, "DATA", k.DOWN, k.DOWN, k.DOWN, "15", k.DOWN)
    press(layout, state, *STAT, "1", k.DOWN, k.DOWN, k.EQ)  # FRQ is still L2
    assert options(state)[1] == "2:x̄=12"


def test_the_ti34s_test_scores() -> None:
    """Ada's scores 73, 94, 85, 78 average 82.5, and so do 73, 88, 85, 84."""
    layout = L.TI34
    state = press(layout, layout_state(layout), "DATA", *column("73", "94", "85", "78"))
    press(layout, state, *STAT, "1", k.DOWN, k.DOWN, k.EQ)
    assert options(state)[1] == "2:x̄=82.5"
    press(layout, state, *QUIT, "DATA", k.DOWN, "88", k.DOWN, k.DOWN, "84", k.DOWN)
    press(layout, state, *STAT, "1", k.DOWN, k.DOWN, k.EQ)
    assert options(state)[1] == "2:x̄=82.5"
    assert [float(x) for x in state.ti_lists[0]] == [73, 88, 85, 84]


def test_the_ti34s_braking_distances() -> None:
    """Speeds 33, 49, 65, 79 and distances 5.3, 14.45, 20.21, 38.45: the line of best fit is
    y = 0.6773251896x − 18.66637321, and at 55 kph it gives 18.59 m."""
    layout = L.TI34
    state = press(layout, layout_state(layout), "DATA", "DATA", "4")
    press(layout, state, *column("33", "49", "65", "79"), k.RIGHT)
    press(layout, state, *column("5.3", "14.45", "20.21", "38.45"))
    press(layout, state, *STAT, "2", k.DOWN, k.DOWN, k.EQ)
    found = dict(line.split(":")[1].split("=") for line in options(state) if "=" in line)
    assert found["a"] == "0.6773251896"
    assert found["b"] == "−18.66637321"
    press(layout, state, *QUIT, *STAT, "3", k.UP, k.EQ, "55", k.RPAREN, k.EQ)
    assert float(state.variables["Ans"]) == pytest.approx(18.59, abs=0.005)


def test_quartiles_follow_the_school_convention() -> None:
    """Q1 and Q3 are the medians of the lower and upper halves: 6.5 and 42.5 for the squares
    1 to 64 (the TI-30XS lists them; the TI-34's guidebook has none)."""
    layout = L.TI30XS
    state = press(layout, layout_state(layout), "DATA")
    press(layout, state, *column("1", "4", "9", "16", "25", "36", "49", "64"))
    press(layout, state, *STAT, "1", k.DOWN, k.DOWN, k.EQ)
    found = dict(line.split(":")[1].split("=") for line in state.menu_spec().options)
    assert (found["Q1"], found["Med"], found["Q3"]) == ("6.5", "20.5", "42.5")
    assert (found["minX"], found["maxX"]) == ("1", "64")  # lower-case m (SmartView D3)
    assert state.menu_spec().options[9].startswith("A:Q3")  # past 9, letters
    other = press(L.TI34, layout_state(L.TI34), "DATA", *column("1", "4", "9"))
    press(L.TI34, other, *STAT, "1", k.DOWN, k.DOWN, k.EQ)
    assert [line.split(":")[1].split("=")[0] for line in options(other)] == [
        "n", "x̄", "Sx", "σx", "Σx", "Σx²",
    ]  # fmt: skip


@BOTH
def test_statistics_need_data(layout: L.Layout) -> None:
    state = press(layout, layout_state(layout), *STAT, "1", k.DOWN, k.DOWN, k.EQ)
    assert state.display().title == "STAT"
    press(layout, state, k.AC)  # clear on a STAT error goes to the data editor (check 3, E11)
    assert state.screen == "ti_data"
    press(layout, state, *column("1", "2"), k.RIGHT, *column("5"))
    press(layout, state, *STAT, "2", k.DOWN, k.DOWN, k.EQ)  # lists of unequal length
    assert state.display().title == "STAT"


@BOTH
def test_statvars_is_offered_only_after_statistics(layout: L.Layout) -> None:
    state = layout_state(layout)
    assert options(press(layout, state, *STAT)) == ("1:1-Var Stats", "2:2-Var Stats")


@BOTH
def test_clearing_and_deleting(layout: L.Layout) -> None:
    state = press(layout, layout_state(layout), "DATA", *column("1", "2", "3"), k.UP, k.UP)
    press(layout, state, k.DEL)
    assert [float(x) for x in state.ti_lists[0]] == [1, 3]
    press(layout, state, "DATA")
    assert options(state)[:4] == ("1:Clear L1", "2:Clear L2", "3:Clear L3", "4:Clear ALL")
    press(layout, state, "1")
    assert state.ti_lists[0] == []
    assert state.screen == "ti_data"
    assert press(layout, state, k.AC).screen == "calc"  # clear backs up to the home screen


@BOTH
def test_a_wrong_entry_is_an_error_and_clear_returns_to_the_lists(layout: L.Layout) -> None:
    state = press(layout, layout_state(layout), "DATA", "1", k.DIV, "0", k.EQ)
    assert state.display().title == "DIVIDE BY 0"
    assert press(layout, state, k.AC).screen == "ti_data"


@BOTH
def test_the_lists_are_saved_with_the_calculator(layout: L.Layout) -> None:
    state = press(layout, layout_state(layout), "DATA", *column("45", "5.5"), *QUIT)
    again = layout_state(layout)
    again.from_dict(state.to_dict())
    assert [float(x) for x in again.ti_lists[0]] == [45, 5.5]
    assert again.ti_lists[1:] == [[], []]


@BOTH
def test_reset_clears_the_lists_and_statistics(layout: L.Layout) -> None:
    state = press(layout, layout_state(layout), "DATA", *column("4", "6"))
    press(layout, state, *STAT, "1", k.DOWN, k.DOWN, k.EQ, *QUIT, SECOND, "0", "2")
    assert state.ti_lists == [[], [], []]
    assert not state.ti_stat
