# Requirements traced here: NFR-USE-001, FR-STAT-001
"""A scrolling column that keeps a place in view (`cassim.app.follow`)."""

from __future__ import annotations

import asyncio
from typing import Any

import flet as ft
import pytest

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
