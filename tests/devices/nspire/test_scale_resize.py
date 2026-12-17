# Requirements traced here: FR-DEV-004, NFR-PORT-002, NFR-PORT-003
"""Scale instead of rebuild in the Noether (SDD-15 section 8.6): a small resize of the page (a
phone's system bars, a window dragged a little) scales the screen and the keys as they were laid
out, with no key or screen built again; a large one, a turn or another view lays them out again."""

import asyncio
from dataclasses import asdict
from types import SimpleNamespace
from typing import Any, cast

import flet as ft
import pytest
from tests.devices.nspire.test_splitter_drag import FakePage, handheld_app

from cassim.app.shell import BrowserOffers
from cassim.app.system_bars import steady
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


# The installed app on a Pixel 6, fullscreen: the system bars take 73 px while they show, and
# the safe area (the camera cutout) is not the same with them
FULL, BARS = (412.0, 914.0), (412.0, 841.0)
CUTOUT, NO_CUTOUT = (30.0, 0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 0.0)


def installed_app() -> tuple[App, FakePage]:
    app, page = handheld_app(*FULL)
    app.shell.bridge = installed_bridge(CUTOUT)
    app.steady = steady(cast("ft.Page", page), app.on_resize, app.shell)  # as `start` does

    async def no_wait(_: float) -> None:
        return None

    app.steady.sleep = no_wait
    app.on_bridge()  # the first report, looked at once it has waited for a resize
    run_held(page)
    return app, page


def installed_bridge(safe_area: tuple[float, float, float, float]) -> Any:
    offers = BrowserOffers(
        standalone=True, installed=True, fullscreen_display=True, touch=True, safe_area=safe_area
    )
    return SimpleNamespace(**asdict(offers))  # the page's bridge, as `Shell.offers` reads it


def run_held(page: FakePage) -> None:
    """The held resizes' waits end, and a report's wait for its resize (the app's other tasks,
    such as saving, stay queued)."""
    waits = ("_later", "_report_later")
    held = [task for task in page.tasks if getattr(task, "__name__", "") in waits]
    page.tasks = [task for task in page.tasks if task not in held]
    for task in held:
        asyncio.run(task)


def drawn(app: App) -> tuple[float, ...]:
    """Where the keys and the screen are drawn, and the padding round them."""
    assert app.pad_box is not None
    assert app.screen_box is not None
    pad = app.outer.padding
    assert isinstance(pad, ft.Padding)
    return tuple(
        round(float(value or 0), 1)
        for value in (
            app.pad_box.control.width,
            app.pad_box.control.height,
            app.screen_box.control.width,
            app.screen_box.control.height,
            pad.top,
            pad.bottom,
        )
    )


def bars_step(app: App, page: FakePage, step: str) -> None:
    """One thing the page does round a Back swipe: a resize (the page's size, then Flet's
    event), or the page's report (with the page's size as Flet has it then)."""
    if step.startswith("resize"):
        size = BARS if step == "resize bars" else FULL
        page.width, page.height = size
        assert app.steady is not None
        asyncio.run(app.steady.handle(SimpleNamespace(width=size[0], height=size[1])))
    elif step == "hold ends":
        run_held(page)
    else:
        app.shell.bridge = installed_bridge(NO_CUTOUT if step == "report bars" else CUTOUT)
        app.on_bridge()


@pytest.mark.parametrize(
    "steps",
    [
        # the page's report reaches the app before Flet's resize does, both ways (the Pixel 6:
        # the keypad stayed laid out for the shorter page, 2026-12-17)
        ("report bars", "resize bars", "report full", "resize full", "hold ends"),
        ("resize bars", "report bars", "resize full", "report full", "hold ends"),
        ("resize bars", "report bars", "report full", "resize full", "hold ends"),
        ("report bars", "resize bars", "resize full", "report full", "hold ends"),
        # the bars stay past the hold, then go
        ("resize bars", "report bars", "hold ends", "report full", "resize full"),
        ("resize bars", "report bars", "hold ends", "resize full", "report full"),
    ],
    ids=["reports-first", "resizes-first", "mixed", "report-then-resize", "stay", "stay-2"],
)
def test_the_bars_of_a_back_swipe_leave_the_layout_as_it_was(steps: tuple[str, ...]) -> None:
    """SDD-15 section 8.5: in the installed fullscreen app the system bars show for 3 s after
    a Back swipe; whatever order the page's report and its resize come in, the keys and the
    screen end up drawn for the full page again."""
    app, page = installed_app()
    before = drawn(app)
    for step in steps:
        bars_step(app, page, step)
    run_held(page)
    assert drawn(app) == before


def test_while_the_bars_show_the_layout_waits_for_them() -> None:
    """The report the bars bring is not laid out while their resize is held: the page is drawn
    as before under them (SDD-15 section 8.5)."""
    app, page = installed_app()
    before = drawn(app)
    built = keys(app)
    bars_step(app, page, "resize bars")
    bars_step(app, page, "report bars")
    assert drawn(app) == before
    assert keys(app) == built
