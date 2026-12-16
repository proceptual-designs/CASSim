"""The relayout held back while a phone shows its system bars for a moment (SDD-15 section 8.5,
`cassim.app.system_bars`).

NFR-PORT-002, NFR-PORT-003."""

from __future__ import annotations

import asyncio
import inspect
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, cast

import pytest

if TYPE_CHECKING:
    import flet as ft

from cassim.app.shell import BrowserOffers
from cassim.app.system_bars import (
    BARS_MAX,
    HOLD_SECONDS,
    REPORT_SECONDS,
    SteadyResize,
    bars_only,
    fullscreen_display,
    steady,
    steady_resize,
)

FULL = (412.0, 915.0)  # a Pixel 6, fullscreen
WITH_BARS = (412.0, 915.0 - 72.0)  # the status and navigation bars showing


class FakePage:
    def __init__(self, size: tuple[float, float] = FULL) -> None:
        self.width, self.height = size
        self.tasks: list[tuple[Any, tuple[object, ...]]] = []

    def run_task(self, handler: Any, *args: object) -> None:
        self.tasks.append((handler, args))

    def resize(self, size: tuple[float, float]) -> SimpleNamespace:
        self.width, self.height = size
        return SimpleNamespace(width=size[0], height=size[1])


def as_page(page: FakePage) -> ft.Page:
    return cast("ft.Page", page)


def held(transient: bool = True) -> tuple[FakePage, SteadyResize, list[tuple[float, float]]]:
    page = FakePage()
    laid: list[tuple[float, float]] = []

    def lay_out(event: SimpleNamespace) -> None:
        laid.append((event.width, event.height))

    resize = SteadyResize(as_page(page), lay_out, lambda: transient)

    async def sleep(_: float) -> None:
        return None

    resize.sleep = sleep
    return page, resize, laid


async def run_held(page: FakePage) -> None:
    tasks, page.tasks = page.tasks, []
    for handler, args in tasks:
        await handler(*args)


def test_bars_only_is_a_small_shrink_of_the_height_alone() -> None:
    assert bars_only(FULL, WITH_BARS)
    assert not bars_only(FULL, FULL)
    assert not bars_only(WITH_BARS, FULL)  # taller: the bars went away
    assert not bars_only(FULL, (400.0, WITH_BARS[1]))  # narrower too: a turn or a window
    assert not bars_only(FULL, (412.0, 915.0 - BARS_MAX - 1))  # the on-screen keyboard


def test_bars_that_go_away_again_lay_nothing_out() -> None:
    """Back in the installed fullscreen app: the bars show, Chrome hides them 3 s later, and
    the keypad neither shrinks nor grows back."""
    page, resize, laid = held()
    asyncio.run(resize.handle(page.resize(WITH_BARS)))
    assert laid == []
    assert resize.holding
    asyncio.run(resize.handle(page.resize(FULL)))
    asyncio.run(run_held(page))
    assert laid == []
    assert not resize.holding


def test_bars_that_stay_are_laid_out_after_the_hold() -> None:
    page, resize, laid = held()
    asyncio.run(resize.handle(page.resize(WITH_BARS)))
    asyncio.run(run_held(page))
    assert laid == [WITH_BARS]
    assert resize.laid_out == WITH_BARS
    asyncio.run(resize.handle(page.resize(FULL)))  # and when they go, the page grows again at once
    assert laid == [WITH_BARS, FULL]


def test_a_held_resize_waits_a_little_longer_than_chrome() -> None:
    page, resize, _ = held()
    slept: list[float] = []

    async def sleep(seconds: float) -> None:
        slept.append(seconds)

    resize.sleep = sleep
    asyncio.run(resize.handle(page.resize(WITH_BARS)))
    asyncio.run(run_held(page))
    assert slept == [HOLD_SECONDS]
    assert HOLD_SECONDS > 3.0  # Chromium's RESTORE_IMMERSIVE_MODE_DELAY_MILLIS


def test_a_newer_resize_replaces_the_held_one() -> None:
    page, resize, laid = held()
    asyncio.run(resize.handle(page.resize(WITH_BARS)))
    turned = (915.0, 412.0)
    asyncio.run(resize.handle(page.resize(turned)))  # a turn is laid out at once
    asyncio.run(run_held(page))  # and the held resize no longer counts
    assert laid == [turned]


@pytest.mark.parametrize(
    "size",
    [(412.0, 915.0 - BARS_MAX - 100), (400.0, 915.0), (412.0, 1000.0)],
    ids=["keyboard", "narrower", "taller"],
)
def test_other_resizes_are_laid_out_at_once(size: tuple[float, float]) -> None:
    page, resize, laid = held()
    asyncio.run(resize.handle(page.resize(size)))
    assert laid == [size]
    assert page.tasks == []


def test_outside_the_fullscreen_app_every_resize_is_laid_out_at_once() -> None:
    """A browser tab, the desktop, or a tab made fullscreen (Back leaves that for good)."""
    page, resize, laid = held(transient=False)
    asyncio.run(resize.handle(page.resize(WITH_BARS)))
    assert laid == [WITH_BARS]


def test_handlers_with_no_argument_or_async_are_called_as_flet_would() -> None:
    page = FakePage()
    calls: list[str] = []

    async def later() -> None:
        calls.append("async")

    plain = SteadyResize(as_page(page), lambda: calls.append("plain"), lambda: False)
    asyncio.run(plain.handle(page.resize(FULL)))
    asyncio.run(SteadyResize(as_page(page), later, lambda: False).handle(page.resize(FULL)))
    assert calls == ["plain", "async"]


def test_the_shell_says_whether_the_bars_come_and_go() -> None:
    assert fullscreen_display(SimpleNamespace(offers=BrowserOffers(fullscreen_display=True)))
    assert not fullscreen_display(SimpleNamespace(offers=BrowserOffers()))
    assert not fullscreen_display(SimpleNamespace())  # a test's simple shell
    page = FakePage()
    shell = SimpleNamespace(offers=BrowserOffers(fullscreen_display=True))
    laid: list[object] = []
    handler = steady_resize(as_page(page), laid.append, shell)
    # Flet awaits only what `inspect.iscoroutinefunction` says is one: an object with an async
    # `__call__` would be called and its coroutine dropped, and nothing laid out at all.
    assert inspect.iscoroutinefunction(handler)
    asyncio.run(handler(page.resize(WITH_BARS)))
    assert laid == []
    assert page.tasks  # held
    asyncio.run(handler(page.resize((300.0, 500.0))))
    assert len(laid) == 1  # a real resize is laid out at once


def test_the_page_reports_the_fullscreen_display() -> None:
    """The page's bridge tells the app when it is the installed app shown fullscreen."""
    from tools.publish import BODY_TAGS  # noqa: PLC0415

    assert 'matchMedia("(display-mode: fullscreen)")' in BODY_TAGS
    assert "fullscreenDisplay: fullscreenDisplay" in BODY_TAGS


def test_a_report_while_a_resize_is_held_waits_for_the_hold_to_end() -> None:
    """The page's report changes with the bars (the safe area): an app's layout for it waits
    while the resize is held, and the report is looked at again when the hold ends, either way
    it ends."""
    page, resize, laid = held()
    looked: list[tuple[float, float]] = []

    def again() -> None:
        looked.append((page.width, page.height))

    asyncio.run(resize.handle(page.resize(WITH_BARS)))
    assert resize.waits(again)
    assert looked == []
    asyncio.run(resize.handle(page.resize(FULL)))  # the bars went away
    assert looked == [FULL]  # looked at again at the full size, and nothing else laid out
    assert laid == []
    asyncio.run(run_held(page))
    assert looked == [FULL]

    asyncio.run(resize.handle(page.resize(WITH_BARS)))
    assert resize.waits(again)
    asyncio.run(run_held(page))  # the bars stayed: laid out, then the report looked at
    assert laid == [WITH_BARS]
    assert looked == [FULL, WITH_BARS]


def test_a_report_with_nothing_held_waits_for_the_resize_that_comes_with_it() -> None:
    """NFR-PORT-002, FR-PROF-016: the report comes before Flet's resize. In the fullscreen
    app it is looked at `REPORT_SECONDS` later: by then the bars' resize, if it came with it,
    is held, and the report waits with it. Laid out at once (a Pixel 6, 2026-12-17), the layout
    ran between the menu the bars closed and their resize, and Back went Home."""
    page, resize, laid = held()
    page.on_resize = resize.handle  # ty: ignore[unresolved-attribute]
    looked: list[str] = []
    waited: list[float] = []

    async def sleep(seconds: float) -> None:
        waited.append(seconds)

    resize.sleep = sleep
    assert resize.waits(lambda: looked.append("report"))  # the bars' report
    asyncio.run(resize.handle(page.resize(WITH_BARS)))  # then their resize: held
    report, hold = page.tasks
    page.tasks = []
    asyncio.run(report[0](*report[1]))
    assert waited == [REPORT_SECONDS]
    assert looked == []  # it waits with the hold
    asyncio.run(resize.handle(page.resize(FULL)))  # the bars go
    assert looked == ["report"]
    asyncio.run(hold[0](*hold[1]))
    assert laid == []

    assert resize.waits(lambda: looked.append("alone"))  # a report with no resize (Install)
    asyncio.run(run_held(page))
    assert looked == ["report", "alone"]


def test_outside_the_fullscreen_app_a_report_is_laid_out_at_once() -> None:
    page, resize, _ = held(transient=False)
    assert not resize.waits(lambda: None)
    assert page.tasks == []


def test_a_report_held_is_looked_at_after_a_resize_laid_out_at_once() -> None:
    page, resize, laid = held()
    looked: list[str] = []

    async def again() -> None:
        looked.append("again")

    asyncio.run(resize.handle(page.resize(WITH_BARS)))
    assert resize.waits(again)
    asyncio.run(resize.handle(page.resize((915.0, 412.0))))  # turned
    assert laid == [(915.0, 412.0)]
    assert looked == ["again"]


def test_the_bars_showing_tell_the_pages_back_once_a_hold() -> None:
    """Back takes the swipe's Back as the menu the bars' resize closed (`cassim.app.back`)."""
    page = FakePage()
    told: list[str] = []
    shell = SimpleNamespace(
        offers=BrowserOffers(fullscreen_display=True),
        back=SimpleNamespace(bars_shown=lambda: told.append("bars")),
    )
    resize = steady(as_page(page), lambda: None, shell)
    asyncio.run(resize.handle(page.resize(WITH_BARS)))
    asyncio.run(resize.handle(page.resize((412.0, 870.0))))  # still held: told once
    assert told == ["bars"]
    asyncio.run(resize.handle(page.resize(FULL)))
    asyncio.run(resize.handle(page.resize((300.0, 500.0))))  # not the bars
    assert told == ["bars"]
    steady(as_page(page), lambda: None, SimpleNamespace(offers=BrowserOffers()))  # no Back: fine


@pytest.mark.parametrize("how", ["stop", "unhooked"])
def test_a_closed_apps_held_work_does_not_run_after_it_has_gone(how: str) -> None:
    """A Back swipe to Home: the bars' resize is held and the page's report waits, then the app
    is unmounted (`stop`, or only `page.on_resize` cleared, as an app with `steady_resize`
    does). When the hold's time is up, neither the old app's layout nor its report runs."""
    page, resize, laid = held()
    looked: list[str] = []
    page.on_resize = resize.handle  # ty: ignore[unresolved-attribute]
    asyncio.run(resize.handle(page.resize(WITH_BARS)))
    assert resize.waits(lambda: looked.append("again"))
    if how == "stop":
        resize.stop()
    page.on_resize = None  # ty: ignore[unresolved-attribute]
    asyncio.run(run_held(page))
    assert laid == []
    assert looked == []
    assert not resize.holding
    resize.waits(lambda: looked.append("late"))  # a report that comes after
    asyncio.run(run_held(page))
    assert looked == []  # the app has gone: it is never looked at
