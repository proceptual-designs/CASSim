# Requirements traced here: NFR-PORT-003, FR-DEV-003
"""The Scientific app with its display and keys apart (SDD-15 section 8.7): either side of a
foldable's fold, and on a phone on its side."""

from __future__ import annotations

from tests.devices.scientific.test_scientific_ui import FakePage, started

from cassim.app.shell import BrowserOffers
from cassim.app.sizes import TABLET

BOOK = ((0.0, 0.0, 540.0, 800.0), (560.0, 0.0, 540.0, 800.0))


def test_a_phone_on_its_side_has_the_keys_at_the_right_as_tall_as_it_allows() -> None:
    app, _, _ = started(FakePage(915, 412))
    assert app.view == TABLET
    assert app.split is not None
    assert not app.split.fold
    keys_h = app.split.keys[3]
    assert keys_h == 412
    assert app.calculator_box.control.height <= keys_h - 8 + 1  # the keys fill the height
    assert app.calculator_box.control.height >= keys_h - 8 - 40
    assert app.main_column.controls[0] is not app.top_bar  # the bar is over the display


def test_a_fold_splits_the_display_and_keys_until_a_view_is_picked() -> None:
    app, shell, _ = started(FakePage(1100, 800))
    shell.offers = BrowserOffers(segments=BOOK)
    app.on_bridge()
    assert app.split is not None
    assert app.split.fold
    assert app.built_split
    assert (app.calculator_box.control.width or 0) <= 540 - 8
    assert not app.angle_chip.visible  # the whole bar would not fit 540 px: the phone's
    assert not app.calculator.shadow  # it would reach into the fold
    app.set_view("handheld")  # picked: as chosen, across the fold
    assert app.split is None
    assert not app.built_split
    assert app.main_column.controls == [app.top_bar, app.content]
    assert app.angle_chip.visible
