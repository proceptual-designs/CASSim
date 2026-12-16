# Requirements traced here: NFR-PORT-003, FR-DEV-003, FR-TUT-001
"""The Noether with its screen and keys apart (SDD-15 section 8.7): either side of a foldable's
fold, and on a phone on its side."""

from types import SimpleNamespace
from typing import Any

import flet as ft
import pytest
from tests.devices.nspire.test_splitter_drag import handheld_app

from cassim.app.fold import Split
from cassim.device.keys import keypad_units
from cassim.devices.nspire import keymap as nspire
from cassim.devices.nspire.ui.app import App
from cassim.devices.nspire.ui.layout import KEY_H, SCREEN_W, split_plan
from cassim.devices.nspire.ui.state import Mode

UNITS = keypad_units(nspire.KEYPAD)
BOOK = ((0.0, 0.0, 540.0, 800.0), (560.0, 0.0, 540.0, 800.0))
LAPTOP = ((0.0, 0.0, 1100.0, 390.0), (0.0, 410.0, 1100.0, 390.0))


def with_segments(app: App, segments: tuple[tuple[float, float, float, float], ...]) -> None:
    shell: Any = app.shell
    shell.bridge = SimpleNamespace(
        installable=False, can_fullscreen=True, standalone=False, in_fullscreen=False,
        installed=False, touch=True, safe_area=(0, 0, 0, 0), offline_state="ready",
        offline_message="", offline_retry=False, update_ready=False, segments=segments,
    )  # fmt: skip


def test_the_split_plan_fills_each_part() -> None:
    plan = split_plan(Split(True, BOOK[0], BOOK[1], fold=True), *UNITS, margin=12, status=20)
    assert plan.side_by_side
    assert SCREEN_W * plan.scale == pytest.approx(540 - 24)  # as wide as its part
    assert plan.screen_h == 800 - 24 - 20  # as tall, less the status line: more lines
    assert plan.pad_scale == pytest.approx(min(516 / 316, 776 / 480))


def test_a_phone_on_its_side_has_keys_as_tall_as_it_allows() -> None:
    """A Pixel 6's browser tab on its side, 915 by 412: the keys take the height (a key 34 px
    tall, against 31 in Tablet view before), the screen the rest of the width."""
    app, _ = handheld_app(915, 412)
    app.state.mode = Mode.TABLET
    app.arrange()
    assert app.split is not None
    assert not app.split.fold
    assert app.split.keys[3] == 412
    assert KEY_H * app.state.pad_scale > 33
    assert app.split.screen[2] > 600  # the screen keeps the rest
    assert app.frame.controls == [app.layout]  # no bar across the page


@pytest.mark.parametrize(("segments", "beside"), [(BOOK, True), (LAPTOP, False)])
def test_a_fold_splits_the_screen_and_keys_until_a_view_is_picked(
    segments: tuple[tuple[float, float, float, float], ...], *, beside: bool
) -> None:
    app, _ = handheld_app(1100, 800)
    app.state.mode = app.state.system.start_mode = Mode.COMPUTER  # saved: the fold wins
    with_segments(app, segments)
    app.arrange()
    assert app.state.mode is Mode.TABLET
    assert app.split is not None
    assert app.split.side_by_side is beside
    assert app.split.gap == 20
    assert (app.split_screen.width, app.split_screen.height) == segments[0][2:]
    assert (app.split_keys.width, app.split_keys.height) == segments[1][2:]
    app.set_mode(Mode.HANDHELD)  # picked from the menu: in one segment, the other free
    assert app.split is None
    assert app.state.mode is Mode.HANDHELD
    chosen = segments[0]  # the left of a book; of two as tall, the top
    assert app.segment == chosen
    inside_segment(app, chosen)
    app.set_mode(Mode.TABLET)  # Tablet view picked: the split again
    assert app.segment is None
    assert app.split is not None
    assert app.split.fold


def inside_segment(app: App, segment: tuple[float, float, float, float]) -> None:
    """The handheld is drawn inside `segment`: the outer padding leaves the rest bare."""
    padding = app.outer.padding
    assert isinstance(padding, ft.Padding)
    x, y, w, h = segment
    assert padding.left >= x
    assert padding.top >= y
    assert 1100 - padding.right <= x + w
    assert 800 - padding.bottom <= y + h
    plan = app.plan
    assert plan is not None
    screen_w = SCREEN_W * plan.scale
    assert screen_w <= w  # sized to the segment, as on a phone


def test_a_saved_start_in_handheld_draws_in_one_segment_of_a_fold() -> None:
    app, _ = handheld_app(1100, 800)
    app.state.system.start_mode = Mode.HANDHELD
    app.state.mode = Mode.HANDHELD
    with_segments(app, BOOK)
    app.arrange()
    assert app.state.mode is Mode.HANDHELD
    assert app.split is None
    assert app.segment == BOOK[0]
    inside_segment(app, BOOK[0])


def test_the_split_goes_when_the_device_is_flat_again() -> None:
    app, _ = handheld_app(1100, 800)
    app.state.system.start_mode = None  # nothing saved
    with_segments(app, BOOK)
    app.arrange()
    assert app.split is not None
    with_segments(app, ())
    app.arrange()
    assert app.split is None
    assert app.state.mode is Mode.TABLET


def test_tutorials_on_a_fold_keep_handheld_view_with_the_lesson_over_the_screen() -> None:
    """FR-TUT-001: Tutorials allows only Handheld view, and a fold's split does not turn it to
    Tablet (as on the Cauchy); the lesson still goes over the screen's part (SDD-15 section
    8.7). Off again, the view before comes back."""
    app, _ = handheld_app(1100, 800)
    app.state.system.start_mode = None  # nothing saved
    with_segments(app, BOOK)
    app.arrange()
    assert app.state.mode is Mode.TABLET  # the fold's split
    app.tutorials.toggle()
    assert app.state.mode is Mode.HANDHELD
    assert app.split is not None
    assert app.split.fold
    app.arrange()  # a resize, or the page's report
    assert app.state.mode is Mode.HANDHELD
    app.tutorials.toggle()
    assert app.state.mode is Mode.TABLET
    assert app.split is not None
