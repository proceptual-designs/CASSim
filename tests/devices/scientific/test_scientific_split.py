# Requirements traced here: NFR-PORT-003, FR-DEV-003
"""The Scientific app on a foldable and on a phone on its side (SDD-15 section 8.7): one body,
its display above its keys unless Settings > Display beside the keys says otherwise, drawn in
one segment of a foldable with the other left free (Simon, 2026-12-16)."""

from __future__ import annotations

import json

import flet as ft
import pytest
from tests.devices.scientific.test_scientific_ui import FakePage, started

from cassim.app.shell import BrowserOffers
from cassim.app.sizes import COMPUTER, HANDHELD, TABLET
from cassim.devices.scientific import layouts
from cassim.devices.scientific.ui import app as ui
from cassim.devices.scientific.ui.app import ALWAYS, AUTOMATIC, NEVER, display_beside

BOOK = ((0.0, 0.0, 540.0, 800.0), (560.0, 0.0, 540.0, 800.0))
LAPTOP = ((0.0, 0.0, 1100.0, 390.0), (0.0, 410.0, 1100.0, 390.0))

# Each window: its size, its segments, and where the display goes for each choice
WINDOWS = {
    "tablet": ((1100, 800), (), {AUTOMATIC: False, ALWAYS: True, NEVER: False}),
    "fold book": ((1100, 800), BOOK, {AUTOMATIC: False, ALWAYS: True, NEVER: False}),
    "fold laptop": ((1100, 800), LAPTOP, {AUTOMATIC: True, ALWAYS: True, NEVER: False}),
    "phone on its side": ((915, 412), (), {AUTOMATIC: True, ALWAYS: True, NEVER: False}),
}


def opened(size: tuple[int, int], segments=(), choice: str = AUTOMATIC, route: str = ""):
    store = {ui.PREFS_KEY: json.dumps({"beside": choice})}
    app, shell, page = started(FakePage(*size), route=route, store=store)
    shell.offers = BrowserOffers(segments=segments)
    app.fit()
    return app, shell, page


def frame_rect(frame: ft.Container) -> tuple[float, float, float, float]:
    return (frame.left or 0, frame.top or 0, frame.width or 0, frame.height or 0)


def apart(a: tuple[float, ...], b: tuple[float, ...]) -> bool:
    return a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0] or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1]


@pytest.mark.parametrize("choice", [AUTOMATIC, ALWAYS, NEVER])
def test_the_choice_counts_only_in_tablet_view(choice: str) -> None:
    for view in (COMPUTER, HANDHELD):
        assert not display_beside(choice, view, 10.0)
    assert display_beside(choice, TABLET, 10.0) == (choice != NEVER)
    assert display_beside(choice, TABLET, 40.0) == (choice == ALWAYS)


def test_automatic_puts_the_display_beside_only_below_the_threshold() -> None:
    assert display_beside(AUTOMATIC, TABLET, ui.BESIDE_BELOW - 0.1)
    assert not display_beside(AUTOMATIC, TABLET, ui.BESIDE_BELOW)


@pytest.mark.parametrize("window", list(WINDOWS))
@pytest.mark.parametrize("choice", [AUTOMATIC, ALWAYS, NEVER])
def test_display_beside_the_keys_for_each_choice_and_window(window: str, choice: str) -> None:
    size, segments, wanted = WINDOWS[window]
    app, _, page = opened(size, segments, choice)
    if window == "tablet":  # a large window opens in Computer view; Tablet view picked
        app.set_view(TABLET)
    assert app.view == TABLET
    assert app.beside == wanted[choice]
    assert app.in_segment == bool(segments)
    if app.beside:
        assert app.built_beside
        assert app.main_column.controls[-1] is not app.content  # the body of the two
        keys_h = app.calculator_box.control.height or 0
        room_h = app.area[3] - ui.BAR_HEIGHT - 2 * ui.SPLIT_MARGIN
        assert keys_h <= room_h + 1  # the keys as tall as the area allows, inside it
        assert (app.calculator_box.control.width or 0) <= app.area[2] / 2 + 1
    else:
        assert not app.built_beside
        assert app.main_column.controls == [app.top_bar, app.content]
    page.drop_tasks()


def test_stacked_keys_measure_as_recorded() -> None:
    """The numbers behind `BESIDE_BELOW` (the fx-82): small where it goes beside."""
    app, _, page = opened((1100, 800))
    assert app.stacked_key(915, 412) < ui.BESIDE_BELOW
    assert app.stacked_key(1100, 390) < ui.BESIDE_BELOW
    assert app.stacked_key(540, 800) > ui.BESIDE_BELOW
    assert app.stacked_key(1100, 800) > ui.BESIDE_BELOW
    page.drop_tasks()


@pytest.mark.parametrize(("segments", "chosen"), [(BOOK, BOOK[0]), (LAPTOP, LAPTOP[0])])
def test_a_fold_draws_one_body_in_one_segment_and_the_tutorials_in_the_other(
    segments: tuple[tuple[float, float, float, float], ...],
    chosen: tuple[float, float, float, float],
) -> None:
    """Simon (2026-12-16): never the display and the keys on two bodies across a fold."""
    app, _, page = opened((1100, 800), segments)
    app.panel_open = True
    app.fit()
    assert app.in_segment
    assert app.area == chosen
    assert frame_rect(app.main_frame) == chosen
    assert app.main_frame.clip_behavior == ft.ClipBehavior.HARD_EDGE  # nothing in the fold
    assert not app.calculator.shadow  # it would reach into the fold
    assert app.aside_frame.visible
    assert app.panel not in app.body.controls
    other = frame_rect(app.aside_frame)
    assert apart(other, chosen)
    assert app.aside_frame.clip_behavior == ft.ClipBehavior.HARD_EDGE
    app.panel_open = False
    app.fit()
    assert not app.aside_frame.visible  # the other segment left free
    page.drop_tasks()


@pytest.mark.parametrize("segments", [BOOK, LAPTOP])
def test_handheld_picked_on_a_fold_is_stacked_in_one_segment(
    segments: tuple[tuple[float, float, float, float], ...],
) -> None:
    app, _, page = opened((1100, 800), segments, ALWAYS)
    app.set_view(HANDHELD)
    assert app.view == HANDHELD
    assert not app.beside  # Handheld view is the calculator as it looks
    assert app.in_segment
    assert frame_rect(app.main_frame) == segments[0]
    assert (app.calculator_box.control.width or 0) <= segments[0][2]
    page.drop_tasks()


def test_a_saved_start_in_handheld_keeps_handheld_on_a_fold() -> None:
    store = {ui.PREFS_KEY: json.dumps({"start": HANDHELD})}
    app, shell, page = started(FakePage(1100, 800), store=store)
    shell.offers = BrowserOffers(segments=BOOK)
    app.fit()
    assert app.view == HANDHELD
    assert frame_rect(app.main_frame) == BOOK[0]
    page.drop_tasks()


def test_computer_view_picked_on_a_fold_is_drawn_across_it() -> None:
    app, _, page = opened((1100, 800), BOOK)
    app.set_view(COMPUTER)
    assert not app.in_segment
    assert not app.beside
    assert app.main_frame.width is None  # the whole room
    assert app.main_column.controls == [app.top_bar, app.content]
    page.drop_tasks()


def test_a_view_named_in_the_address_counts_as_picked() -> None:
    app, _, page = opened((1100, 800), BOOK, route="/scientific/debug/handheld")
    assert app.view == HANDHELD
    assert app.view_chosen
    page.drop_tasks()


def test_the_choice_is_kept_and_a_change_lays_out_again() -> None:
    app, shell, page = opened((915, 412))
    assert app.beside
    app._set_beside(NEVER)
    assert not app.beside
    assert json.loads(shell.store[ui.PREFS_KEY])["beside"] == NEVER
    app._set_beside("sideways")  # not a choice: Automatic
    assert app.beside_choice == AUTOMATIC
    assert app.beside
    page.drop_tasks()


def test_settings_offers_display_beside_the_keys() -> None:
    app, _, page = opened((1100, 800))
    app.open_settings()
    dialog = page.dialogs[-1]
    found = [
        c
        for c in dialog.content.controls
        if isinstance(c, ft.Dropdown) and c.label == "Display beside the keys"
    ]
    assert found
    assert [o.text for o in found[0].options or []] == ["Automatic", "Always", "Never"]
    assert found[0].value == AUTOMATIC
    page.drop_tasks()


@pytest.mark.parametrize("scale", [0.4, 0.58, 1.0, 1.4])
def test_the_keys_round_the_arrows_fit_their_width_at_every_size(scale: float) -> None:
    """SDD-15 section 8.7: on a phone on its side `ON` and `x!` were cut off (Pixel 6,
    2026-12-31), as a row's own gaps, 10 px each, did not shrink with the keys."""
    app, _, page = opened((863, 360))
    app.scale = scale
    for layout in layouts.LAYOUTS:
        app.shown_layout = layout
        inner = (ui.BASE_WIDTH - 28) * scale
        top = app._top_block(inner)
        dpad = (2 * 40 + 14 + 2 * 2) * scale
        sides = [c.controls[0].width for c in top.controls if isinstance(c.controls[0], ft.Row)]
        assert sides
        assert sum(sides) + dpad + top.spacing * (len(top.controls) - 1) <= inner + 0.01
    page.drop_tasks()
