# Requirements traced here: NFR-PERF-004
"""Noether's Settings dialog ends with CASSim's Spare engine choice (decision 0053), then
"Turn with the phone" (decision 0054)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from types import SimpleNamespace
from typing import cast

import flet as ft
import pytest

from cassim.app.shell import Shell
from cassim.app.spare_engine import POLICY, SpareChoice, SparePolicy
from cassim.devices.nspire import DEVICE
from cassim.devices.nspire.ui.app import App
from cassim.devices.nspire.ui.state import AppState


@pytest.fixture
def policy() -> Iterator[SparePolicy]:
    saved = (POLICY.choice, POLICY.memory, POLICY.handheld)
    yield POLICY
    POLICY.choice, POLICY.memory, POLICY.handheld = saved


# What the page reports on a phone whose browser does not say how much memory it has
PHONE = SimpleNamespace(
    installable=False, can_fullscreen=False, standalone=False, in_fullscreen=False,
    installed=False, touch=True, safe_area=(0, 0, 0, 0), offline_state="unsupported",
    offline_message="", offline_retry=False, update_ready=False, update_fetching=False,
    memory=None,
)  # fmt: skip


class Page(SimpleNamespace):
    dialog: ft.AlertDialog

    def __init__(self) -> None:
        super().__init__(width=1280, height=800, url="", services=[])

    def show_dialog(self, dialog: ft.AlertDialog) -> None:
        self.dialog = dialog

    def pop_dialog(self) -> None:
        pass

    def update(self) -> None:
        pass

    def run_task(self, handler: object, *args: object) -> None:
        pass


def test_the_spare_engine_is_next_to_last_and_greyed_on_the_desktop(
    policy: SparePolicy,
) -> None:
    page = Page()
    app = App(Shell(cast("ft.Page", page), DEVICE), AppState())
    app.open_system_settings("Settings")
    content = page.dialog.content
    assert isinstance(content, ft.Column)
    bottom = content.controls[-2]  # then Turn with the phone, last
    assert isinstance(bottom, ft.Column)
    dropdown = bottom.controls[0]
    assert isinstance(dropdown, ft.Dropdown)
    assert dropdown.label == "Spare engine"
    assert dropdown.disabled  # the desktop app has no engine worker (SDD-15: greyed)
    policy.choice = SpareChoice.AUTOMATIC
    dropdown.value = "off"
    cancel, ok = page.dialog.actions
    assert isinstance(cancel, ft.TextButton)
    assert cancel.content == "Cancel"
    assert isinstance(ok, ft.TextButton)
    assert ok.on_click is not None
    cast("Callable[[], object]", ok.on_click)()
    assert policy.choice is SpareChoice.AUTOMATIC  # greyed: OK does not change it


def test_in_the_browser_ok_keeps_the_choice(policy: SparePolicy) -> None:
    page = Page()
    shell = Shell(cast("ft.Page", page), DEVICE)
    shell.bridge = cast("object", PHONE)  # ty: ignore[invalid-assignment]
    written: list[tuple[str, str]] = []
    shell.write_global = lambda key, text: written.append((key, text))  # ty: ignore[invalid-assignment]
    POLICY.memory, POLICY.handheld = (lambda: None), shell.handheld
    policy.choice = SpareChoice.AUTOMATIC
    app = App(shell, AppState())
    app.open_system_settings("Settings")
    content = page.dialog.content
    assert isinstance(content, ft.Column)
    bottom = content.controls[-2]  # then Turn with the phone, last
    assert isinstance(bottom, ft.Column)
    dropdown = bottom.controls[0]
    assert isinstance(dropdown, ft.Dropdown)
    assert not dropdown.disabled
    assert next(o.text for o in dropdown.options or []) == "Automatic (off here)"  # a phone
    dropdown.value = "on"
    ok = page.dialog.actions[-1]
    assert isinstance(ok, ft.TextButton)
    assert ok.on_click is not None
    cast("Callable[[], object]", ok.on_click)()
    assert policy.choice is SpareChoice.ON
    assert ("cassim.spare_engine", "on") in written  # beside the Handheld setup's own save
