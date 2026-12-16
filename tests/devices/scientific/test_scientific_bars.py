"""The Scientific app on an installed phone while the system bars show for a moment after a Back
swipe (SDD-15 sections 8.5 and 8.6): whatever order the page's report and its resize come in,
the calculator ends up drawn for the full page again (a Pixel 6 left it laid out for the shorter
page, with an empty band below it, 2026-12-17).

NFR-PORT-002, NFR-PORT-003.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import flet as ft
import pytest
from tests.devices.scientific.test_scientific_ui import FakePage, FakeShell, started

from cassim.app.shell import BrowserOffers
from cassim.devices.scientific.ui.app import ScientificApp

FULL, BARS = (412.0, 914.0), (412.0, 841.0)
CUTOUT, NO_CUTOUT = (30.0, 0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 0.0)


def offers(safe_area: tuple[float, float, float, float]) -> BrowserOffers:
    return BrowserOffers(
        standalone=True, installed=True, fullscreen_display=True, touch=True, safe_area=safe_area
    )


def installed_app() -> tuple[ScientificApp, FakeShell, FakePage]:
    app, shell, page = started(FakePage(*FULL))
    shell.offers = offers(CUTOUT)
    assert app.steady is not None

    async def no_wait(_: float) -> None:
        return None

    app.steady.sleep = no_wait
    app.on_bridge()  # the first report
    return app, shell, page


def run_held(page: FakePage) -> None:
    """The held resizes' waits end (the app's other tasks stay queued)."""
    held = [task for task in page.tasks if getattr(task, "__name__", "") == "_later"]
    page.tasks = [task for task in page.tasks if task not in held]
    for task in held:
        asyncio.run(task)


def drawn(app: ScientificApp) -> tuple[float, ...]:
    """Where the calculator is drawn: its box's size (laid out at it, or scaled to it from a
    layout near it, SDD-15 section 8.6) and the padding above it."""
    box = app.calculator_box
    padding = app.root.padding
    assert isinstance(padding, ft.Padding)
    return tuple(
        round(float(value or 0), 1)
        for value in (box.control.width, box.control.height, padding.top)
    )


def step(app: ScientificApp, shell: FakeShell, page: FakePage, what: str) -> None:
    if what.startswith("resize"):
        size = BARS if what == "resize bars" else FULL
        page.width, page.height = size
        assert app.steady is not None
        asyncio.run(app.steady.handle(SimpleNamespace(width=size[0], height=size[1])))
    elif what == "hold ends":
        run_held(page)
    else:
        shell.offers = offers(NO_CUTOUT if what == "report bars" else CUTOUT)  # ty: ignore[unresolved-attribute]
        app.on_bridge()


@pytest.mark.parametrize(
    "steps",
    [
        ("report bars", "resize bars", "report full", "resize full", "hold ends"),
        ("resize bars", "report bars", "resize full", "report full", "hold ends"),
        ("resize bars", "report bars", "report full", "resize full", "hold ends"),
        ("report bars", "resize bars", "resize full", "report full", "hold ends"),
        ("resize bars", "report bars", "hold ends", "report full", "resize full"),
        ("resize bars", "report bars", "hold ends", "resize full", "report full"),
    ],
    ids=["reports-first", "resizes-first", "mixed", "report-then-resize", "stay", "stay-2"],
)
def test_the_bars_of_a_back_swipe_leave_the_calculator_as_it_was(steps: tuple[str, ...]) -> None:
    app, shell, page = installed_app()
    before = drawn(app)
    for what in steps:
        step(app, shell, page, what)
    run_held(page)
    assert drawn(app) == before
    page.drop_tasks()


def test_while_the_bars_show_the_calculator_stays_as_laid_out() -> None:
    app, shell, page = installed_app()
    before = drawn(app)
    step(app, shell, page, "resize bars")
    step(app, shell, page, "report bars")
    assert drawn(app) == before
    page.drop_tasks()


def test_a_back_swipe_home_leaves_nothing_of_the_app_to_run_later(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The swipe's bars hold a resize and the report waits with it; the app is closed (Home);
    when the hold's time is up, the closed app is neither laid out nor its report looked at."""
    app, shell, page = installed_app()
    called: list[str] = []
    resize, bridge = app.on_resize, app.on_bridge
    monkeypatch.setattr(app, "on_resize", lambda: (called.append("resize"), resize()))
    monkeypatch.setattr(app, "on_bridge", lambda: (called.append("report"), bridge()))
    assert app.steady is not None
    app.steady.handler = app.on_resize
    step(app, shell, page, "resize bars")
    step(app, shell, page, "report bars")
    assert called == ["report"]  # it waits with the held resize
    app.unmount()
    run_held(page)
    assert called == ["report"]
    page.drop_tasks()
