# Requirements traced here: NFR-PERF-004
"""Cauchy's CASSim ▸ Settings… holds CASSim's Spare engine choice (decision 0053): Cauchy runs
an engine worker as Noether does, so it has the same choice."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterator
from typing import cast

import flet as ft
import pytest
from tests.devices.classpad.test_classpad_main import FakeShell

from cassim.app.spare_engine import POLICY, SpareChoice, SpareField, SparePolicy
from cassim.devices.classpad.ui.app import ClassPadApp


@pytest.fixture
def policy() -> Iterator[SparePolicy]:
    saved = (POLICY.choice, POLICY.memory, POLICY.handheld)
    yield POLICY
    POLICY.choice, POLICY.memory, POLICY.handheld = saved


class SpareShell(FakeShell):
    def __init__(self) -> None:
        super().__init__()
        self.chosen: list[SpareChoice] = []

    def spare_field(self) -> SpareField:
        return SpareField(POLICY.choice, True, False, self.chosen.append)


def test_cauchy_settings_opens_the_spare_engine_choice(policy: SparePolicy) -> None:
    shell = SpareShell()
    app = ClassPadApp(shell)  # ty: ignore[invalid-argument-type]
    asyncio.run(app.start())
    app.cassim_action("settings")
    dialog = shell.page.dialogs[-1]
    title = dialog.title
    assert isinstance(title, ft.Text)
    assert title.value == "Settings"
    content = dialog.content
    assert isinstance(content, ft.Column)
    field = content.controls[-1]
    assert isinstance(field, ft.Column)
    dropdown = field.controls[0]
    assert isinstance(dropdown, ft.Dropdown)
    assert dropdown.label == "Spare engine"
    dropdown.value = "off"
    ok = dialog.actions[-1]
    assert isinstance(ok, ft.TextButton)
    assert ok.on_click is not None
    cast("Callable[[object], object]", ok.on_click)(None)
    assert shell.chosen == [SpareChoice.OFF]
