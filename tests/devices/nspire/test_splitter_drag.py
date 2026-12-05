# Requirements traced here: FR-DEV-004
"""Dragging the Handheld splitter: drag steps are coalesced into one redraw, and a redraw rebuilds
only the part whose scale changed. A redraw of the screen and all the keys for every step made the
drag lag behind the pointer (PLAN.md, M2 note of 2026-11-08)."""

import asyncio
from collections.abc import Callable, Coroutine
from types import SimpleNamespace
from typing import Any, cast

import flet as ft
import pytest

from cassim.app.shell import Shell
from cassim.devices.nspire import DEVICE
from cassim.devices.nspire.ui.app import App
from cassim.devices.nspire.ui.state import AppState, Mode


class FakePage(SimpleNamespace):
    """Just enough of a Flet page for `App` to arrange itself."""

    def __init__(self, width: float, height: float) -> None:
        super().__init__(width=width, height=height, url="", services=[], updates=0)
        self.tasks: list[Coroutine[Any, Any, None]] = []

    def run_task(self, handler: Callable[..., Coroutine[Any, Any, None]], *args: object) -> None:
        self.tasks.append(handler(*args))

    def update(self) -> None:
        self.updates += 1

    def run_queued(self) -> None:
        tasks, self.tasks = self.tasks, []
        for task in tasks:
            asyncio.run(task)


def handheld_app(width: float = 1200, height: float = 700) -> tuple[App, FakePage]:
    page = FakePage(width, height)
    app = App(Shell(cast("ft.Page", page), DEVICE), AppState(mode=Mode.HANDHELD))
    app.arrange()
    page.tasks.clear()
    return app, page


def test_many_drag_steps_make_one_redraw() -> None:
    app, page = handheld_app()
    redraws: list[float | None] = []
    redraw = app.resize_now
    app.resize_now = lambda: (redraws.append(app.handheld_share), redraw())[1]  # ty: ignore[invalid-assignment]
    for share in (0.30, 0.32, 0.34, 0.36, 0.38):
        app.handheld_share = share
        app.resize_soon()
    assert len(page.tasks) == 1  # the later steps only moved the share
    page.run_queued()
    assert redraws == [0.38]  # one redraw, at the share the pointer reached
    app.resize_soon()  # and the next step is not locked out
    assert len(page.tasks) == 1
    page.run_queued()


def test_a_redraw_rebuilds_only_the_part_whose_scale_changed() -> None:
    """Here (Handheld view, its splitter dragged) the screen is limited by the width of the
    window, so the splitter changes only the keys' scale: the history is not drawn again."""
    app, page = handheld_app(640, 1400)
    app.handheld_share = 0.2
    app.resize_now()
    screen_scale = app.state.scale
    view_refreshes: list[int] = []
    app.view.refresh = lambda: view_refreshes.append(1)  # ty: ignore[invalid-assignment]
    keys = app.keypad.control.controls
    app.handheld_share = 0.22
    app.resize_now()
    assert app.state.scale == screen_scale
    assert view_refreshes == []
    assert app.keypad.control.controls is not keys  # the keys were drawn at their new scale
    assert page.updates >= 2


def test_handheld_view_always_opens_in_the_devices_shape() -> None:
    """Simon, 2026-12-05: Handheld view opens with the screen as wide as the keys, whatever an
    earlier drag of its splitter chose (the share was kept with the settings and, once dragged,
    Handheld view never had the device's shape again). A drag now lasts until the view changes."""
    from cassim.device.keys import keypad_units  # noqa: PLC0415
    from cassim.devices.nspire.ui.layout import physical_ratio  # noqa: PLC0415

    app, _ = handheld_app(1366, 768)
    plan = app.plan
    assert plan is not None
    units = keypad_units(app.state.keypad)
    assert plan.pad_scale == pytest.approx(plan.scale * physical_ratio(units[0]))
    app.split_drag_start(600, 300)
    app.split_drag_to(600, 360)  # the bar 60 px down: the keys smaller
    app.resize_now()
    assert app.handheld_share is not None
    assert app.plan is not None
    assert app.plan.pad_scale != pytest.approx(app.plan.scale * physical_ratio(units[0]))
    app.set_mode(Mode.TABLET)
    app.set_mode(Mode.HANDHELD)
    assert app.handheld_share is None
    assert app.plan.pad_scale == pytest.approx(app.plan.scale * physical_ratio(units[0]))
    assert "keypad_share" not in app.state.system.dumps()  # not kept with the settings


def test_tablets_corner_grip_resizes_the_screen_and_is_kept_for_the_visit() -> None:
    """Simon, 2026-12-05: a grip at the screen's bottom-right corner in Tablet view makes the
    screen longer (more lines) or wider, the keys taking the rest; the corner follows the
    pointer one for one, and the size stays while the app is open."""
    from cassim.device.keys import keypad_units  # noqa: PLC0415
    from cassim.devices.nspire.ui.layout import tablet_corner  # noqa: PLC0415

    app, _ = handheld_app(1366, 768)
    app.set_mode(Mode.TABLET)
    units = keypad_units(app.state.keypad)
    plan = app.plan
    assert plan is not None
    corner, height = tablet_corner(plan, *units), plan.screen_h
    assert app.view.control.height == pytest.approx(height)
    app.screen_drag_start(800, 700)
    app.screen_drag_to(780, 690)
    app.screen_drag_to(740, 600)  # positions from the drag's start: 60 left, 100 up
    app.resize_now()
    assert app.plan is not None
    assert tablet_corner(app.plan, *units) == pytest.approx(corner - 60, abs=0.5)
    assert app.plan.screen_h == pytest.approx(max(height - 100, 240 * app.plan.scale))
    assert app.view.control.height == pytest.approx(app.plan.screen_h)
    chosen = app.tablet_screen
    app.set_mode(Mode.COMPUTER)
    app.set_mode(Mode.TABLET)
    assert app.tablet_screen == chosen  # kept for the visit
    app.reset_split()  # a double-click on the grip
    assert app.tablet_screen == (None, None)
    assert app.plan.screen_h == pytest.approx(height)


def test_tablets_corner_grip_is_faint_until_the_pointer_is_over_it() -> None:
    """Simon, 2026-12-05: "Always visible, but maybe fainter and then made to stand out with
    mouse/pointer over"."""
    from cassim.devices.nspire.ui.app import GRIP_FAINT  # noqa: PLC0415

    app, _ = handheld_app(1366, 768)
    grip = app.screen_grip()
    assert isinstance(grip, ft.GestureDetector)
    box = grip.content
    assert isinstance(box, ft.Container)
    assert box.opacity == GRIP_FAINT < 1
    assert grip.on_enter is not None
    assert grip.on_exit is not None
    cast("Callable[[object], object]", grip.on_enter)(None)
    assert box.opacity == 1
    cast("Callable[[object], object]", grip.on_exit)(None)
    assert box.opacity == GRIP_FAINT
