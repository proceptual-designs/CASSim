"""Scale instead of rebuild in the Cauchy (SDD-15 section 8.6): a small resize of the page
keeps the device as it was laid out, scaled, and a phone's screen takes the new height; a large
one lays it out again.

Requirements: NFR-PORT-003."""

from __future__ import annotations

from tests.devices.classpad.test_classpad_main import sized

from cassim.devices.classpad.ui import skin


def resize(app, width: int, height: int) -> int:
    """Resize the page; how many times the device was laid out (built) again."""
    built = []
    arrange = app._arrange
    app._arrange = lambda: (built.append(1), arrange())[1]
    app.page.width, app.page.height = width, height
    app._resized()
    del app._arrange
    return len(built)


def test_a_phones_bars_change_only_the_screens_height() -> None:
    app = sized(412, 860)
    assert app.view == "handheld"
    box = app.device_box
    scale = app.plan.scale
    screen_h = app.plan.screen_h
    assert resize(app, 412, 800) == 0  # the system bars show: nothing is built again
    assert app.plan.scale == scale  # the phone's width sets it
    assert app.plan.screen_h < screen_h  # the screen gives up the height
    assert app.screen_frame is not None
    assert app.screen_frame.height == app.plan.px(app.plan.screen_h)
    width, height = skin.device_size(app.plan)
    assert (box.control.width, box.control.height) == (app.plan.px(width), app.plan.px(height))
    assert resize(app, 412, 860) == 0
    assert app.plan.screen_h == screen_h


def test_a_small_change_of_scale_scales_the_device() -> None:
    app = sized(1200, 800)  # Tablet: the window's height sets the scale
    scale = app.plan.scale
    assert resize(app, 1200, 760) == 0
    assert app.plan.scale == scale  # drawn as laid out...
    box = app.device_box
    wanted = skin.plan("tablet", 1200, 760).scale
    assert box.factor == wanted / scale  # ...and scaled to the new window
    assert box.factor < 1


def test_a_large_change_lays_the_device_out_again() -> None:
    app = sized(412, 860)
    scale = app.plan.scale
    # past the least screen: the whole device would shrink by over 15%
    assert resize(app, 412, 560) == 1
    assert app.plan.scale < scale
    assert app.device_box.factor == 1
