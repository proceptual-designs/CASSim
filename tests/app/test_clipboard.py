"""The system clipboard read never hangs ctrl+v (Pixel, 2026-12-21)."""

import asyncio
from types import SimpleNamespace

import flet as ft
import pytest

from cassim.app import shell as shell_module
from cassim.app.shell import Shell


def shell_reading(get: object, platform: ft.PagePlatform = ft.PagePlatform.ANDROID) -> Shell:
    shell = Shell.__new__(Shell)
    shell.page = SimpleNamespace(platform=platform)  # ty: ignore[invalid-assignment]
    shell.clipboard = SimpleNamespace(get=get)  # ty: ignore[invalid-assignment]
    return shell


def test_paste_gives_the_system_clipboards_text() -> None:
    async def get() -> str:
        return "x+1"

    assert asyncio.run(shell_reading(get).pasted()) == "x+1"


def test_a_read_that_never_answers_gives_nothing_in_time(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shell_module, "PASTE_TIMEOUT", 0.05)

    async def get() -> str:
        await asyncio.sleep(10)
        return "late"

    assert asyncio.run(shell_reading(get).pasted()) == ""


def test_a_computer_waits_for_the_answer_to_the_browsers_question(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Chrome asks before the first read; the user's Allow can take longer than a phone's limit."""
    monkeypatch.setattr(shell_module, "PASTE_TIMEOUT", 0.01)

    async def get() -> str:
        await asyncio.sleep(0.1)
        return "copied"

    assert asyncio.run(shell_reading(get, ft.PagePlatform.LINUX).pasted()) == "copied"


def test_a_refused_read_gives_nothing() -> None:
    async def get() -> str:
        raise RuntimeError("permission denied")

    assert asyncio.run(shell_reading(get).pasted()) == ""


class Menu:
    def __init__(self) -> None:
        self.calls: list[str] = []

    async def disable(self) -> None:
        self.calls.append("disable")

    async def enable(self) -> None:
        self.calls.append("enable")


def shell_with(touch: bool | None) -> tuple[Shell, Menu]:
    shell = Shell.__new__(Shell)
    menu = Menu()
    shell.context_menu = menu  # ty: ignore[invalid-assignment]
    shell.bridge = None if touch is None else SimpleNamespace(touch=touch)  # ty: ignore[invalid-assignment]
    shell.toolbar_applied = (False, False)
    return shell, menu


def test_a_touch_screen_gets_flutters_text_toolbar_only_where_wanted() -> None:
    shell, menu = shell_with(touch=True)
    asyncio.run(shell.text_toolbar(True))
    asyncio.run(shell.text_toolbar(False))
    assert menu.calls == ["disable", "enable"]


@pytest.mark.parametrize("touch", [False, None])
def test_a_mouse_or_the_desktop_keeps_the_browsers_menu(touch: bool | None) -> None:
    """Right-click must still reach CASSim's own menus."""
    shell, menu = shell_with(touch)
    asyncio.run(shell.text_toolbar(True))
    assert menu.calls == []
