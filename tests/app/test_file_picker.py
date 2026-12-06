# Requirements traced here: FR-DOC-010, FR-EDT-003
"""What the browser's file picker is asked to offer (decision 0049)."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import flet as ft
import pytest

from cassim.app.shell import Shell, picker_filter
from cassim.doc.serialize import OPEN_EXTENSIONS

IOS, MACOS = ft.PagePlatform.IOS, ft.PagePlatform.MACOS
ANDROID, WINDOWS = ft.PagePlatform.ANDROID, ft.PagePlatform.WINDOWS


@pytest.mark.parametrize("platform", [IOS, MACOS])
def test_safari_on_apple_devices_is_not_asked_to_filter_cassim_files(platform: object) -> None:
    """Safari on an iPhone or iPad greys out a `.cassim` file when the picker filters by an
    extension it does not know, so on Apple devices the picker offers every file (an iPad says
    it is a Mac). The app then checks what it reads."""
    assert picker_filter(OPEN_EXTENSIONS, platform, web=True) == (ft.FilePickerFileType.ANY, None)
    code = ("py", "txt", "pseudo")
    assert picker_filter(code, platform, web=True) == (ft.FilePickerFileType.ANY, None)


def test_known_types_are_still_filtered_on_apple_devices() -> None:
    assert picker_filter(("csv",), IOS, web=True) == (ft.FilePickerFileType.CUSTOM, ["csv"])


@pytest.mark.parametrize(("platform", "web"), [(WINDOWS, True), (ANDROID, True), (IOS, False)])
def test_other_browsers_filter_by_extension(platform: object, web: bool) -> None:
    custom = (ft.FilePickerFileType.CUSTOM, ["cassim", "json"])
    assert picker_filter(OPEN_EXTENSIONS, platform, web=web) == custom


def test_the_shell_gives_the_picker_the_filter() -> None:
    asked: list[dict[str, Any]] = []

    async def pick_files(**options: Any) -> list[Any]:
        asked.append(options)
        return [SimpleNamespace(bytes=b"{}")]

    shell = Shell.__new__(Shell)
    shell.page = SimpleNamespace(platform=IOS, web=True)  # ty: ignore[invalid-assignment]
    shell.files = SimpleNamespace(pick_files=pick_files)  # ty: ignore[invalid-assignment]
    assert asyncio.run(shell.pick_file(OPEN_EXTENSIONS, "Import document")) == "{}"
    assert asked[-1]["file_type"] == ft.FilePickerFileType.ANY
    assert asked[-1]["allowed_extensions"] is None

    shell.page = SimpleNamespace(platform=WINDOWS, web=True)  # ty: ignore[invalid-assignment]
    asyncio.run(shell.pick_file(OPEN_EXTENSIONS, "Import document"))
    assert asked[-1]["file_type"] == ft.FilePickerFileType.CUSTOM
    assert asked[-1]["allowed_extensions"] == ["cassim", "json"]
