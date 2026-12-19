"""Key colours (Simon, 2026-12-20): a few colours a person changes first, and every other
colour worked out from them unless it is customised itself."""

from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from cassim.app.theme import (
    BEHIND,
    FOLLOWS,
    KEY_COLOURS,
    READ_ON,
    READABLE,
    THEME_FIELDS,
    THEMES,
    contrast,
    follow,
    preset,
    theme_colours,
    themed,
    worked_out,
)

colours = st.integers(0, 0xFFFFFF).map(lambda n: f"#{n:06x}")


@pytest.mark.parametrize("name", list(THEMES))
@pytest.mark.parametrize("match_screen", [False, True])
def test_a_preset_is_unchanged_until_a_colour_is_changed(name: str, match_screen: bool) -> None:
    own = theme_colours(preset(name, match_screen=match_screen))
    assert worked_out(name, {}, match_screen=match_screen) == own


def test_every_follower_and_key_is_a_colour_customise_lists() -> None:
    keys = {key for _, key in KEY_COLOURS}
    assert keys <= set(THEME_FIELDS)
    assert set(FOLLOWS) <= set(THEME_FIELDS)
    assert set(FOLLOWS.values()) <= keys
    assert not set(FOLLOWS) & keys  # a key colour follows nothing
    assert set(READ_ON) | set(READ_ON.values()) <= set(THEME_FIELDS)
    assert set(BEHIND) | set(BEHIND.values()) <= set(THEME_FIELDS)


def test_a_follower_moves_with_its_key_colour() -> None:
    green = themed("Dark", {"accent": "#2e7d32"})
    assert green.panel_accent != THEMES["Dark"].panel_accent
    assert green.title_bar != THEMES["Dark"].title_bar
    assert green.graph_blue == THEMES["Dark"].graph_blue  # a colour that follows nothing stays


def test_a_customised_follower_keeps_its_own_colour() -> None:
    theme = themed("Dark", {"accent": "#2e7d32", "panel_accent": "#123456"})
    assert theme.panel_accent == "#123456"


def test_follow_keeps_a_colour_when_the_key_is_unchanged() -> None:
    assert follow("#a6d2ff", "#2462a1", "#2462A1") == "#a6d2ff"


def test_a_grey_key_makes_its_followers_grey() -> None:
    theme = themed("Dark", {"accent": "#808080"})
    r, g, b = (int(theme.title_bar[n : n + 2], 16) for n in (1, 3, 5))
    assert max(r, g, b) - min(r, g, b) <= 3


@settings(max_examples=60, deadline=None)
@given(
    name=st.sampled_from(list(THEMES)),
    key=st.sampled_from([key for _, key in KEY_COLOURS]),
    colour=colours,
)
def test_text_stays_readable_whatever_a_key_colour_becomes(
    name: str, key: str, colour: str
) -> None:
    """Text on a colour, and a colour behind text, are kept at 4.5:1 unless one of the pair is
    customised itself (a key colour is customised: Text on Background is the person's own)."""
    shown = worked_out(name, {key: colour})
    for text, ground in [*READ_ON.items(), *((t, g) for g, t in BEHIND.items())]:
        if key in (text, ground):
            continue
        assert contrast(shown[text], shown[ground]) >= READABLE - 0.01, (text, ground)
