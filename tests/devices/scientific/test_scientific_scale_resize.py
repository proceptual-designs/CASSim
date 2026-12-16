"""Scale instead of rebuild in the Scientific app (SDD-15 section 8.6): on a phone a small
change of height keeps the calculator as it was laid out and draws it taller or shorter, as its
keys' own stretch does; a large change lays it out again.

Requirements: FR-FX-DSP-001, NFR-PORT-003."""

from __future__ import annotations

import pytest
from tests.devices.scientific.test_scientific_ui import FakePage, started


def resize(app, page: FakePage, width: float, height: float) -> None:
    page.width, page.height = width, height
    app.on_resize()


def test_a_phones_bars_stretch_the_calculator_without_building_it_again() -> None:
    app, _, page = started(FakePage(412, 860))
    keys = dict(app.key_controls)
    stretch, scale = app.stretch, app.scale
    assert stretch > 1  # a tall phone: the keys grow to the height
    box = app.calculator_box
    before = box.control.height
    resize(app, page, 412, 800)  # the system bars show
    assert app.fitted
    assert app.key_controls == keys
    assert all(app.key_controls[name] is control for name, control in keys.items())
    assert (app.stretch, app.scale) == (stretch, scale)  # as laid out
    assert box.factor == 1  # as wide as before
    assert box.tall < 1
    assert box.control.height == pytest.approx(before * box.tall)
    resize(app, page, 412, 860)
    assert app.fitted
    assert box.tall == pytest.approx(1)
    page.drop_tasks()


def test_a_large_change_or_a_new_width_lays_it_out_again() -> None:
    app, _, page = started(FakePage(412, 860))
    keys = dict(app.key_controls)
    resize(app, page, 412, 600)
    assert not app.fitted
    assert app.key_controls != keys
    assert app.calculator_box.tall == 1
    keys = dict(app.key_controls)
    resize(app, page, 200, 600)  # far narrower: the scale changes by over 15%
    assert not app.fitted
    assert app.key_controls != keys
    page.drop_tasks()


def test_a_calculator_the_height_sets_is_scaled_both_ways() -> None:
    """Where the height sets the scale (the keys do not stretch), a small change of height
    scales the calculator as laid out, across as much as up and down."""
    app, _, page = started(FakePage(412, 640))
    assert app.stretch == 1
    keys, scale = dict(app.key_controls), app.scale
    resize(app, page, 412, 600)
    assert app.fitted
    assert app.key_controls == keys
    assert app.scale == scale
    box = app.calculator_box
    assert box.factor < 1
    assert box.tall == pytest.approx(box.factor)
    page.drop_tasks()
