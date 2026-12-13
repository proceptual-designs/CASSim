"""Error messages: each calculator's own words (emulator check 5, part X), explained by default
(Simon, 2026-12-13), or only the calculator's own with the setting off.

Requirements: FR-FX-UI-005.
Cited: FR-FX-UI-005.
"""

from __future__ import annotations

import pytest

from cassim.devices.scientific import keys as k
from cassim.devices.scientific import layouts as L
from cassim.devices.scientific.state import ScientificState
from cassim.devices.scientific.tutorials import layout_state

PROMPT = "[AC] :Cancel  [◀][▶] :Goto"


def run(layout: L.Layout, *names: str, standard: bool = False) -> ScientificState:
    state = layout_state(layout)
    state.standard_errors = standard
    for key in names:
        state.press(key)
    return state


@pytest.mark.parametrize(
    ("names", "title", "kind"),
    [
        (("6", k.MUL, k.EQ), "Error 1", "Syntax error"),
        (("1", "DIV", "0", k.EQ), "Error 2", "Math error"),
    ],
)
def test_the_el531_numbers_its_errors(names: tuple[str, ...], title: str, kind: str) -> None:
    """FR-FX-UI-005: X1, X2: Error 1 (syntax) and Error 2; explained unless standard is on."""
    shown = run(L.EL531, *names).display()
    assert (shown.title, shown.footer) == (title, f"{kind}: ◀ ▶ to edit")
    shown = run(L.EL531, *names, standard=True).display()
    assert (shown.title, shown.footer) == (title, "")


def test_the_hp10s_shows_one_line_when_standard() -> None:
    """X1: the HP 10s shows Syntax ERROR alone; CASSim's Cancel and Goto help is the extra."""
    assert run(L.HP10S, "6", k.MUL, k.EQ).display().footer == PROMPT
    shown = run(L.HP10S, "6", k.MUL, k.EQ, standard=True).display()
    assert (shown.title, shown.footer) == ("Syntax ERROR", "")


@pytest.mark.parametrize("standard", [False, True])
def test_the_fx82_shows_its_own_four_lines_either_way(standard: bool) -> None:
    shown = run(L.FX82, "6", k.MUL, k.EQ, standard=standard).display()
    assert (shown.title, shown.footer) == ("Syntax ERROR", PROMPT)
