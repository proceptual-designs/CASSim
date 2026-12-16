# Requirements traced here: NFR-PORT-003, FR-DEV-003
"""The Noether with its screen and keys apart (SDD-15 section 8.7): either side of a foldable's
fold, and on a phone on its side."""

from types import SimpleNamespace
from typing import Any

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
    app.state.mode = Mode.COMPUTER  # a saved Start in: the fold wins
    with_segments(app, segments)
    app.arrange()
    assert app.state.mode is Mode.TABLET
    assert app.split is not None
    assert app.split.side_by_side is beside
    assert app.split.gap == 20
    assert (app.split_screen.width, app.split_screen.height) == segments[0][2:]
    assert (app.split_keys.width, app.split_keys.height) == segments[1][2:]
    app.set_mode(Mode.HANDHELD)  # picked from the menu: as chosen, across the fold
    assert app.split is None
    assert app.state.mode is Mode.HANDHELD


def test_the_split_goes_when_the_device_is_flat_again() -> None:
    app, _ = handheld_app(1100, 800)
    with_segments(app, BOOK)
    app.arrange()
    assert app.split is not None
    with_segments(app, ())
    app.arrange()
    assert app.split is None
    assert app.state.mode is Mode.TABLET
