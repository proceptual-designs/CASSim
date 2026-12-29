# Requirements traced here: FR-DEV-004, FR-DEV-003
"""Turning a phone (decision 0054, SDD-15 section 8.4): "Turn with the phone" and the page's lock.

The page script's rule itself (phone or tablet, installed or tab, the setting, a foldable) is
tested in a browser: tests/e2e/test_orientation_browser.py.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable, Coroutine
from typing import Any, cast

import flet as ft
import pytest
from tests.app.test_pseudocode_view import DummyShell
from tests.devices.classpad.test_classpad_main import started as classpad_started
from tests.devices.scientific.test_scientific_ui import started as scientific_started
from tools import publish

from cassim.app import shell as shell_module
from cassim.app import sizes
from cassim.app.orientation import (
    NOT_IN_DESKTOP_APP,
    NOT_ON_THIS_DEVICE,
    TURN_EXPLANATION,
    TURN_KEY,
    TURN_LABEL,
    TurnField,
    cassim_settings_dialog,
    read_turn,
    unavailable_reason,
)
from cassim.app.shell import Shell
from cassim.app.spare_engine import POLICY, SpareChoice, SpareField
from cassim.devices.nspire.ui.state import AppState
from cassim.devices.nspire.ui.views import system_settings_dialog
from cassim.devices.pseudocode.ui.app import CodeApp


class DialogPage:
    """Enough of a page for a dialog: what it showed, and its size."""

    def __init__(self, width: float = 390, height: float = 844) -> None:
        self.width, self.height = width, height
        self.dialog: ft.AlertDialog | None = None
        self.services: list[object] = []
        self.tasks: list[Coroutine[Any, Any, Any]] = []

    def show_dialog(self, dialog: ft.AlertDialog) -> None:
        self.dialog = dialog

    def pop_dialog(self) -> None:
        self.dialog = None

    def run_task(self, handler: Callable[..., Coroutine[Any, Any, Any]], *args: object) -> None:
        self.tasks.append(handler(*args))

    def run_tasks(self) -> None:
        while self.tasks:
            asyncio.run(self.tasks.pop(0))


class FakeBridge:
    def __init__(self) -> None:
        self.sent: list[bool] = []
        self.memory: float | None = None  # read by the spare engine's policy

    def orientation(self, *, turn: bool) -> None:
        self.sent.append(turn)


def browser_shell(
    monkeypatch: pytest.MonkeyPatch, page: DialogPage, saved: str | None = None
) -> tuple[Shell, FakeBridge, dict[str, str]]:
    """A shell as in the browser: a bridge to the page, and shell-wide storage."""
    bridge = FakeBridge()
    # The shell points the spare engine's shared policy at this bridge: put it back after.
    monkeypatch.setattr(POLICY, "memory", POLICY.memory)
    monkeypatch.setattr(POLICY, "handheld", POLICY.handheld)
    stored: dict[str, str] = {} if saved is None else {TURN_KEY: saved}
    monkeypatch.setattr(shell_module, "make_bridge", lambda _changed: bridge)

    async def read_global(self: Shell, full: str) -> str | None:
        return stored.get(full)

    monkeypatch.setattr(Shell, "read_global", read_global)
    monkeypatch.setattr(
        Shell, "write_global", lambda _self, full, text: stored.update({full: text})
    )
    shell = Shell(cast("ft.Page", page))
    page.run_tasks()
    return shell, bridge, stored


# ---- the setting --------------------------------------------------------------------------------


def test_off_by_default_and_read_as_saved() -> None:
    """FR-DEV-004: a phone's installed app stays upright unless the person chose otherwise."""
    assert not read_turn(None)
    assert not read_turn("")
    assert not read_turn("off")
    assert read_turn("on")


def test_greyed_on_the_desktop_and_where_the_window_is_not_a_phone() -> None:
    assert unavailable_reason(browser=False, phone=True) == NOT_IN_DESKTOP_APP
    assert unavailable_reason(browser=True, phone=False) == NOT_ON_THIS_DEVICE
    # open in a phone's tab too (it changes nothing there yet), so it can be set before installing
    assert unavailable_reason(browser=True, phone=True) is None


def test_the_wording_is_sentence_case_and_one_line() -> None:
    """SDD-15 section 9.2: sentence case; the explanation is the one line Simon agreed."""
    assert TURN_LABEL == "Turn with the phone"
    assert TURN_EXPLANATION == (
        "Off keeps the installed app upright on a phone. "
        "On lets it turn, with Tablet view in landscape."
    )
    for text in (TURN_LABEL, NOT_IN_DESKTOP_APP, NOT_ON_THIS_DEVICE):
        assert text[0].isupper()
        assert not re.search(r" [A-Z]", text.replace(" Tablet", ""))


def test_the_field_applies_only_where_it_can_be_changed() -> None:
    chosen: list[bool] = []
    field = TurnField(turn=False, on_turn=chosen.append)
    assert not field.switch.disabled
    field.switch.value = True
    field.apply()
    assert chosen == [True]
    greyed = TurnField(turn=False, reason=NOT_ON_THIS_DEVICE, on_turn=chosen.append)
    assert greyed.switch.disabled
    assert greyed.switch.tooltip == NOT_ON_THIS_DEVICE
    greyed.switch.value = True
    greyed.apply()
    assert chosen == [True]


# ---- the shell keeps it and tells the page ------------------------------------------------------


def test_the_desktop_app_greys_it_and_tells_no_page() -> None:
    page = DialogPage()
    shell = Shell(cast("ft.Page", page))
    assert shell.bridge is None
    assert not page.tasks  # nothing to read for a page that is not there
    field = shell.turn_field()
    assert field.switch.disabled
    assert field.switch.tooltip == NOT_IN_DESKTOP_APP


@pytest.mark.parametrize(("saved", "turn"), [(None, False), ("off", False), ("on", True)])
def test_the_page_hears_the_saved_choice_at_start(
    monkeypatch: pytest.MonkeyPatch, saved: str | None, turn: bool
) -> None:
    shell, bridge, _ = browser_shell(monkeypatch, DialogPage(), saved)
    assert shell.turn_with_phone is turn
    assert bridge.sent == [turn]


def test_a_change_is_kept_for_every_app_and_takes_effect_at_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    shell, bridge, stored = browser_shell(monkeypatch, DialogPage())
    field = shell.turn_field()
    assert not field.switch.disabled  # a phone-sized window in the browser
    field.switch.value = True
    field.apply()
    assert stored == {TURN_KEY: "on"}
    assert bridge.sent == [False, True]  # the page unlocks now, not at the next start
    shell.turn_field().apply()  # unchanged: nothing written or sent
    assert bridge.sent == [False, True]
    shell.save_turn_with_phone(turn=False)
    assert stored == {TURN_KEY: "off"}
    assert bridge.sent == [False, True, False]


@pytest.mark.parametrize("size", [(800, 1280), (1280, 800), (1366, 768)])
def test_greyed_where_the_window_is_not_phone_sized(
    monkeypatch: pytest.MonkeyPatch, size: tuple[int, int]
) -> None:
    """A tablet, an unfolded foldable, a Chromebook or a computer is never locked."""
    shell, _, _ = browser_shell(monkeypatch, DialogPage(*size))
    field = shell.turn_field()
    assert field.switch.disabled
    assert field.switch.tooltip == NOT_ON_THIS_DEVICE


# ---- at the bottom of every app's Settings ------------------------------------------------------


def last_control(dialog: ft.AlertDialog | None) -> ft.Control:
    assert dialog is not None
    content = dialog.content
    assert isinstance(content, ft.Column)
    return content.controls[-1]


def confirm(dialog: ft.AlertDialog | None, label: str) -> None:
    assert dialog is not None
    button = dialog.actions[-1]
    assert isinstance(button, ft.TextButton)
    assert button.content == label
    handler = cast("Callable[..., object]", button.on_click)
    handler(None)


def recording_field() -> tuple[TurnField, list[bool]]:
    chosen: list[bool] = []
    field = TurnField(turn=False, on_turn=chosen.append)
    field.switch.value = True
    return field, chosen


def test_noether_settings_end_with_it() -> None:
    page = DialogPage()
    field, chosen = recording_field()
    dialog = system_settings_dialog(cast("ft.Page", page), AppState(), lambda: None, shared=[field])
    assert last_control(dialog) is field.control
    ok = dialog.actions[-1]
    assert isinstance(ok, ft.TextButton)
    assert ok.content == "OK"
    handler = cast("Callable[[], object]", ok.on_click)  # Noether's OK takes no event
    handler()
    assert chosen == [True]


def test_noether_settings_end_with_spare_engine_then_it() -> None:
    page = DialogPage()
    field, chosen = recording_field()
    spared: list[SpareChoice] = []
    spare = SpareField(SpareChoice.AUTOMATIC, True, True, spared.append)
    spare.dropdown.value = "off"
    dialog = system_settings_dialog(
        cast("ft.Page", page), AppState(), lambda: None, shared=[spare, field]
    )
    content = dialog.content
    assert isinstance(content, ft.Column)
    assert content.controls[-2:] == [spare.control, field.control]
    assert dialog.scrollable
    ok = dialog.actions[-1]
    assert isinstance(ok, ft.TextButton)
    handler = cast("Callable[[], object]", ok.on_click)  # Noether's OK takes no event
    handler()
    assert spared == [SpareChoice.OFF]
    assert chosen == [True]


def test_cauchy_settings_show_spare_engine_then_it() -> None:
    app = classpad_started()
    field, chosen = recording_field()
    spared: list[SpareChoice] = []
    spare = SpareField(SpareChoice.AUTOMATIC, True, True, spared.append)
    spare.dropdown.value = "on"
    shell: Any = app.shell
    shell.turn_field = lambda: field
    shell.spare_field = lambda: spare
    app.cassim_action("settings")
    dialog = app.page.dialogs[-1]  # ty: ignore[missing-attribute]
    assert dialog.scrollable
    code, *shared = dialog.content.controls
    assert code.label == "Pseudocode and Python in programs"  # Cauchy's own comes first
    assert shared == [spare.control, field.control]
    confirm(dialog, "OK")
    assert spared == [SpareChoice.ON]
    assert chosen == [True]


def test_cauchy_has_a_settings_dialog_with_it() -> None:
    page = DialogPage()
    field, chosen = recording_field()
    dialog = cassim_settings_dialog(cast("ft.Page", page), field)
    assert page.dialog is dialog
    assert isinstance(dialog.title, ft.Text)
    assert dialog.title.value == "Settings"
    assert [b.content for b in dialog.actions if isinstance(b, ft.TextButton)] == ["Cancel", "OK"]
    assert last_control(dialog) is field.control
    confirm(dialog, "OK")
    assert chosen == [True]
    assert page.dialog is None


def test_cauchy_offers_settings_when_the_shell_has_the_choice() -> None:
    app = classpad_started()
    field, chosen = recording_field()
    shell: Any = app.shell
    shell.turn_field = lambda: field
    app.cassim_action("settings")
    dialog = app.page.dialogs[-1]  # ty: ignore[missing-attribute]
    assert last_control(dialog) is field.control
    confirm(dialog, "OK")
    assert chosen == [True]


def test_scientific_settings_end_with_it() -> None:
    app, shell, page = scientific_started()
    field, chosen = recording_field()
    shell_any: Any = shell
    shell_any.turn_field = lambda: field
    app.open_settings()
    dialog = page.dialogs[-1]
    assert isinstance(dialog, ft.AlertDialog)
    assert last_control(dialog) is field.control
    confirm(dialog, "Apply")
    assert chosen == [True]
    page.drop_tasks()


def test_pseudocode_settings_end_with_it() -> None:
    shell = DummyShell()
    page = DialogPage()
    shell.page = page  # ty: ignore[invalid-assignment]
    field, chosen = recording_field()
    shell_any: Any = shell
    shell_any.turn_field = lambda: field
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    app.open_settings()
    assert last_control(page.dialog) is field.control
    assert page.dialog is not None
    assert page.dialog.scrollable  # SDD-15 9.1: a phone's short screen scrolls the settings
    confirm(page.dialog, "Save")
    assert chosen == [True]


# ---- the page script --------------------------------------------------------------------------


def test_the_page_script_uses_the_apps_phone_size() -> None:
    assert f"var PHONE_SIDE = {sizes.PHONE_SIDE};" in publish.ORIENTATION_SCRIPT


def test_the_page_runs_the_orientation_script_and_hears_the_setting() -> None:
    assert "<script>/*CASSIM_ORIENTATION*/</script>" in publish.BODY_TAGS
    assert 'op === "orientation") window.cassimOrientation.setTurn(m.data.turn)' in (
        publish.BODY_TAGS
    )
    # before the main script, whose message handler calls it
    assert publish.BODY_TAGS.index("CASSIM_ORIENTATION") < publish.BODY_TAGS.index(
        "BroadcastChannel"
    )
