# Requirements traced here: FR-DEV-004, NFR-PORT-003
"""Scale instead of rebuild in the Noether (SDD-15 section 8.6): a small resize of the page (a
phone's system bars, a window dragged a little) scales the screen and the keys as they were laid
out, with no key or screen built again; a large one, a turn or another view lays them out again."""

from types import SimpleNamespace
from typing import cast

import flet as ft
import pytest
from tests.devices.nspire.test_splitter_drag import FakePage, handheld_app

from cassim.devices.nspire.ui.app import App
from cassim.devices.nspire.ui.layout import KEY_H, key_span
from cassim.devices.nspire.ui.state import Mode


def resize(app: App, page: FakePage, width: float, height: float) -> None:
    page.width, page.height = width, height
    app.on_resize(cast("ft.PageResizeEvent", SimpleNamespace(width=width, height=height)))


def keys(app: App) -> list[ft.Control]:
    return list(app.keypad.control.controls)


def test_a_phones_bars_scale_the_keys_without_building_them_again() -> None:
    app, page = handheld_app(412, 860)
    built = keys(app)
    scales = (app.state.scale, app.state.pad_scale)
    updates = page.updates
    resize(app, page, 412, 800)  # the system bars show
    assert app.fitted
    assert keys(app) == built  # the very same key controls: nothing was built again
    assert all(a is b for a, b in zip(keys(app), built, strict=True))
    assert (app.state.scale, app.state.pad_scale) == scales  # as laid out
    assert page.updates == updates + 1  # one update, of the boxes' sizes and scales
    plan = app.plan
    assert plan is not None
    assert app.pad_box is not None
    assert app.screen_box is not None
    # drawn at the plan's size for the new page, as a rebuild would draw them
    assert app.pad_box.factor == pytest.approx(plan.pad_scale / scales[1])
    assert app.pad_box.factor < 1
    assert app.pad_box.control.height == pytest.approx(key_span(11, KEY_H) * plan.pad_scale)
    assert app.screen_box.factor == pytest.approx(plan.scale / scales[0])
    resize(app, page, 412, 860)  # and hidden again
    assert app.fitted
    assert keys(app) == built
    assert app.pad_box.factor == pytest.approx(1)


def test_a_large_change_lays_the_keys_out_again() -> None:
    app, page = handheld_app(412, 860)
    built = keys(app)
    resize(app, page, 412, 600)  # far shorter: the keys would be scaled by under 0.85
    assert not app.fitted
    assert keys(app) != built
    plan = app.plan
    assert plan is not None
    assert app.state.pad_scale == plan.pad_scale
    assert app.pad_box is not None
    assert app.pad_box.factor == 1


def test_a_turn_and_a_change_of_view_lay_out_again() -> None:
    app, page = handheld_app(412, 860)
    resize(app, page, 860, 412)  # turned: Tablet, the keys beside the screen
    assert not app.fitted
    assert app.state.mode is Mode.TABLET
    app, page = handheld_app(1200, 800)
    app.set_mode(Mode.TABLET)
    assert not app.fitted


def test_scaling_does_not_drift_from_the_size_last_laid_out() -> None:
    """Small steps that add up to a large change lay out again once they pass the range, from
    the size last laid out, not the last step's."""
    app, page = handheld_app(412, 860)
    laid_out = app.state.pad_scale
    steps = []
    for height in range(850, 560, -10):
        resize(app, page, 412, height)
        steps.append(app.fitted)
    assert True in steps
    assert False in steps
    assert app.state.pad_scale != laid_out
    plan = app.plan
    assert plan is not None
    assert 0.85 <= plan.pad_scale / app.state.pad_scale <= 1.15


def test_a_key_pressed_while_scaled_is_drawn_at_the_scale_laid_out() -> None:
    """A key press rebuilds the keys that change (ctrl lights up) at the scale they were laid
    out at, so the keypad keeps its size on the page."""
    app, page = handheld_app(412, 860)
    resize(app, page, 412, 800)
    assert app.pad_box is not None
    factor, laid_out = app.pad_box.factor, app.state.pad_scale
    app.press("ctrl")
    assert app.state.pad_scale == laid_out
    assert app.pad_box.factor == factor


def test_the_pages_report_after_a_resize_does_not_lay_out_again() -> None:
    """The page reports what the browser offers at every resize too; only a change in what it
    reports (installed, a finger, the safe area) lays the app out again, so the scaled keys
    stay as they are (and a resize held back for the system bars stays held)."""
    app, page = handheld_app(412, 860)
    app.on_bridge()  # the first report
    built = keys(app)
    resize(app, page, 412, 800)
    factor = app.pad_box.factor
    app.on_bridge()  # the report that follows the resize
    assert keys(app) == built
    assert app.pad_box.factor == factor
    app.reported = ()  # what it reports changed (a finger, the safe area): laid out again
    app.on_bridge()
    assert app.pad_box.factor == 1


def test_computer_view_after_a_scaled_resize_lays_out_again_at_a_resize() -> None:
    """A scaled resize in Handheld view, then Computer view picked: a resize there lays the
    columns out for the new width and draws them again (`fitted` is a device view's, SDD-15
    section 8.6), not only the boxes' scales."""
    app, page = handheld_app(1200, 800)
    resize(app, page, 1180, 790)  # a window dragged a little: scaled
    assert app.fitted
    app.set_mode(Mode.COMPUTER)
    assert not app.fitted
    drawn: list[bool] = []
    app.refresh = lambda: drawn.append(True)
    resize(app, page, 1000, 800)  # narrower, as tall: the screen's height is the same
    assert not app.fitted
    assert drawn
