# Requirements traced here: NFR-USE-001, FR-STAT-001
"""A scrolling column that keeps a place in view (`cassim.app.follow`)."""

from __future__ import annotations

import asyncio
from typing import Any

import flet as ft
import pytest
from tests.app.flet_client import FletClient

from cassim.app.follow import Follow, offset_for


@pytest.mark.parametrize(
    ("top", "bottom", "wanted"),
    [(120, 140, None), (80, 100, 80), (290, 310, 110), (100, 300, None)],
)
def test_it_scrolls_no_further_than_it_must(
    top: float, bottom: float, wanted: float | None
) -> None:
    assert offset_for(top, bottom, at=100, room=200) == wanted


def test_it_waits_until_the_browser_has_said_how_much_shows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    column = ft.Column()
    follow, asked = Follow(column), []

    async def scroll_to(**place: Any) -> None:
        asked.append(place["offset"])

    monkeypatch.setattr(column, "scroll_to", scroll_to)
    asyncio.run(follow.show(500, 520))
    assert asked == []
    follow.room = 100
    asyncio.run(follow.show(500, 520))
    asyncio.run(follow.show(500, 520))  # there already
    assert asked == [420]


def test_a_column_put_back_on_the_page_is_scrolled_to_its_place_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The browser starts it at its top again; what was typed next stayed out of sight."""
    monkeypatch.setattr("cassim.app.follow.PLACED", 0.0)
    tasks: list[Any] = []
    monkeypatch.setattr(ft.Page, "run_task", lambda _, task, *args: tasks.append(task(*args)))
    client, column = FletClient(), ft.Column()
    follow, asked = Follow(column), []

    async def scroll_to(**place: Any) -> None:
        asked.append(place["offset"])

    monkeypatch.setattr(column, "scroll_to", scroll_to)

    def run() -> None:
        while tasks:
            asyncio.run(tasks.pop(0))

    client.page.controls = [column]
    client.page.update()
    run()
    follow.room = 100
    asyncio.run(follow.show(500, 520))
    client.page.controls = [ft.Text("another view")]
    client.page.update()
    client.page.controls = [ft.Container(column)]  # a new layout: another parent
    client.page.update()
    asyncio.run(follow.show(500, 520))  # not laid out yet: left to the scroll to come
    assert asked == [420]
    run()
    assert asked == [420, 420]


def test_a_column_drawn_at_another_size_is_sent_to_its_place_whatever_it_said(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A phone turned on its side: the program went back to its top, with the line being typed
    out of sight (a Pixel 6, 2027-01-01)."""
    monkeypatch.setattr("cassim.app.follow.PLACED", 0.0)
    monkeypatch.setattr("cassim.app.follow.LOOKS", (0.0, 0.0))
    tasks: list[Any] = []
    monkeypatch.setattr(ft.Page, "run_task", lambda _, task, *args: tasks.append(task(*args)))
    client, column = FletClient(), ft.Column()
    follow, asked = Follow(column), []

    async def scroll_to(**place: Any) -> None:
        asked.append(place["offset"])

    def run() -> None:
        while tasks:
            asyncio.run(tasks.pop(0))

    monkeypatch.setattr(column, "scroll_to", scroll_to)
    follow.redrawn()  # before it is on a page: nothing
    client.page.controls = [column]
    client.page.update()
    run()
    follow.room = 100
    asyncio.run(follow.show(500, 520))
    follow.redrawn()  # the browser did nothing with that scroll, and said nothing
    assert follow.at == 420
    run()
    assert asked == [420, 420, 420]
    follow.wanted = (20, 40)  # a place at the top
    follow.redrawn()
    run()
    assert asked[3:] == [0, 0]
