# Requirements traced here: FR-THEME-001, FR-THEME-002, NFR-USE-003
"""Appearance > Calculator screen (Simon, 2026-12-18): the calculators' screens match the theme
by default, or keep the device's light LCD colours; one choice for every app, saved with the
theme, and greyed in Pseudocode & Python, which has no calculator screen."""

import json
from typing import cast

import flet as ft
import pytest
from tests.app.test_appearance import DialogPage, click, open_dialog

from cassim.app.appearance import (
    LIKE_CALCULATOR,
    MATCH_THEME,
    SCREEN_LABEL,
    SCREEN_NOTE,
    Appearance,
    CalculatorAppearanceDialog,
    CodeAppearanceDialog,
)
from cassim.app.theme import SCREEN_MATCHING, THEMES, contrast, theme_colours

CURVES = (
    "graph_blue",
    "graph_red",
    "graph_magenta",
    "graph_green",
    "graph_orange",
    "graph_brown",
    "graph_cyan",
    "graph_yellow",
)


def test_the_screen_matches_the_theme_by_default():
    appearance = Appearance()
    assert appearance.calculator_screen == MATCH_THEME
    assert appearance.theme.screen == SCREEN_MATCHING["Dark"]["screen"]


@pytest.mark.parametrize("name", list(THEMES))
def test_like_the_calculator_keeps_the_presets_lcd_colours(name: str):
    theme = Appearance(name, calculator_screen=LIKE_CALCULATOR).theme
    assert theme.screen == THEMES[name].screen
    assert theme.screen_text == THEMES[name].screen_text


def test_the_choice_round_trips_and_a_bad_value_matches_the_theme():
    saved = Appearance("Light", calculator_screen=LIKE_CALCULATOR)
    assert Appearance.from_data(json.loads(saved.dumps())) == saved
    data = {"theme_name": "Light", "calculator_screen": "sepia"}
    found = Appearance.from_data(data)
    assert found is not None
    assert found.calculator_screen == MATCH_THEME  # the theme is kept: no warning for this
    assert Appearance.from_data({"theme_name": "Light"}) == Appearance("Light")  # older saves


def test_a_customised_screen_colour_still_wins():
    overrides = {"Dark": {"screen": "#202020"}}
    assert Appearance("Dark", overrides).theme.screen == "#202020"


def test_the_dialog_previews_and_saves_the_choice():
    seen: list[str] = []
    dialog, _page, saved = open_dialog(on_preview=lambda a: seen.append(a.calculator_screen))
    assert dialog.screen_choice.selected == [MATCH_THEME]
    assert not dialog.screen_choice.disabled
    dialog.choose_screen(LIKE_CALCULATOR)
    assert seen == [LIKE_CALCULATOR]
    # Customise colours shows the screen colours in use
    assert dialog.boxes["screen"].value == THEMES["Dark"].screen
    click(dialog.save)
    assert saved[0].calculator_screen == LIKE_CALCULATOR


def test_pseudocode_greys_the_choice_with_a_note():
    page = DialogPage()
    dialog = CodeAppearanceDialog(cast("ft.Page", page), Appearance(), lambda _: None)
    assert dialog.screen_choice.disabled
    texts = [c.value for c in dialog.content.controls if isinstance(c, ft.Text)]
    assert SCREEN_LABEL in texts
    assert SCREEN_NOTE in texts


@pytest.mark.parametrize("name", list(THEMES))
def test_a_matched_screen_is_readable(name: str):
    """Text, selection, menu placeholders and the graph curves show on each matched screen."""
    theme = Appearance(name).theme
    assert contrast(theme.screen_text, theme.screen) >= 7
    assert contrast(theme.screen_text, theme.selection) >= 4.5
    assert contrast(theme.screen_text, theme.sheet_header) >= 4.5
    assert contrast(theme.screen_text, theme.sheet_edit) >= 4.5
    assert contrast(theme.menu_disabled, theme.screen) >= 3
    assert contrast(theme.sheet_axis, theme.screen) >= 3
    # error results and the cursor, drawn on the screen (code review, 2026-12-19)
    assert contrast(theme.screen_error, theme.screen) >= 4.5
    assert contrast(theme.screen_accent, theme.screen) >= 3
    for curve in CURVES:
        assert contrast(getattr(theme, curve), theme.screen) >= 3, curve


def test_the_matched_colours_are_theme_colours():
    """Every colour a matched screen changes is one Customise colours can edit."""
    for colours in SCREEN_MATCHING.values():
        assert set(colours) <= set(theme_colours(THEMES["Dark"]))


def test_pseudocode_has_its_code_colours_in_a_section_of_their_own():
    """Simon, 2026-12-20: the code's few colours, found without the long Customise list; a
    colour chosen shows at once and is saved for the preset."""
    page = DialogPage()
    seen: list[Appearance] = []
    saved: list[Appearance] = []
    dialog = CodeAppearanceDialog(
        cast("ft.Page", page), Appearance("Light"), saved.append, on_preview=seen.append
    )
    own = [str(row.controls[0].label) for row in dialog.own.controls]  # ty: ignore[unresolved-attribute]
    assert own == ["Keywords", "Functions", "Numbers", "Strings", "Comments", "Operators"]
    listed = [str(row.controls[0].label) for row in dialog.colours.controls[1:]]  # ty: ignore[unresolved-attribute]
    assert "Keywords" not in listed
    assert "Code keyword" not in listed  # not twice
    assert dialog.own_fold.visible
    assert not dialog.own.visible
    click(dialog.own_fold)
    assert dialog.own.visible
    dialog.boxes["code_keyword"].value = "#000080"
    dialog._typed("code_keyword")
    assert seen[-1].theme.code_keyword == "#000080"  # previewed at once
    click(dialog.save)
    assert saved[0].theme_overrides["Light"]["code_keyword"] == "#000080"


def test_the_other_apps_have_no_own_colours_section():
    page = DialogPage()
    dialog = CalculatorAppearanceDialog(cast("ft.Page", page), Appearance(), lambda _: None)
    assert not dialog.own_fold.visible
