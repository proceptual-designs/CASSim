"""The ClassPad's Main application: its history model and its view, run headless.

Requirements: FR-CPD-001 (the Main application's history and recalculation), FR-PROF-013 (a
device being built is not offered on Home).
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine
from types import SimpleNamespace
from typing import Any

import flet as ft
import pytest

from cassim import bundle
from cassim.app.appearance import Appearance
from cassim.app.home import home_choices
from cassim.app.main import Application
from cassim.device.engine import LocalEngine
from cassim.devices import load
from cassim.devices.classpad.dialect import CLASSPAD
from cassim.devices.classpad.dialect import settings as basic_format
from cassim.devices.classpad.main import LIMIT, Calculator, MainArea
from cassim.devices.classpad.ui.app import ClassPadApp


def calculator() -> Calculator:
    return Calculator(LocalEngine(CLASSPAD))


def entries(area: MainArea) -> list[tuple[str, str]]:
    return [(pair.entry, pair.text) for pair in area.pairs]


def test_entries_run_in_order_and_ans_follows() -> None:
    async def run() -> MainArea:
        area, calc = MainArea(), calculator()
        for entry in ("3=>a", "a^2", "+1", "solve(x^2-x-6=0,x)", "1+"):
            await area.submit(entry, calc)
        return area

    area = asyncio.run(run())
    assert entries(area)[:4] == [
        ("3=>a", "3"),
        ("a^2", "9"),
        ("+1", "10"),  # starts with ans (digest 3.3)
        ("solve(x^2-x-6=0,x)", "{x=-2,x=3}"),
    ]
    assert area.pairs[4].error == "Invalid Syntax"


def test_changing_an_entry_calculates_it_and_those_below_again() -> None:
    """SDD-16 4.3: EXE on an edited entry recalculates it and every entry below, in order, with
    ans starting from the entry above."""

    async def run() -> tuple[list[tuple[str, str]], list[tuple[str, str]], list[int]]:
        area, calc = MainArea(), calculator()
        for entry in ("3=>a", "a^2", "+1", "solve(x^2=a+1,x)"):
            await area.submit(entry, calc)
        seen: list[int] = []
        await area.edit(0, "5=>a", calc, seen.append)
        first = entries(area)
        await area.edit(2, "+10", calc)
        return first, entries(area), seen

    first, second, seen = asyncio.run(run())
    assert first == [
        ("5=>a", "5"),
        ("a^2", "25"),
        ("+1", "26"),
        ("solve(x^2=a+1,x)", "{x=-√6,x=√6}"),
    ]
    assert seen == [0, 1, 2, 3]
    assert second[2] == ("+10", "35")


def test_the_history_keeps_thirty_pairs_and_settings_reach_the_engine() -> None:
    async def run() -> tuple[MainArea, str]:
        area, calc = MainArea(), calculator()
        for n in range(LIMIT + 5):
            await area.submit(str(n), calc)
        calc.settings = basic_format.toggled(calc.settings, "format")  # Decimal
        return area, (await area.submit("1/3", calc)).text

    area, third = asyncio.run(run())
    assert len(area.pairs) == LIMIT
    assert area.pairs[0].entry == "6"
    assert third == "0.3333333333"


# ---- the view -----------------------------------------------------------------------------------


class FakePage(SimpleNamespace):
    def __init__(self) -> None:
        super().__init__(
            width=1200, height=800, controls=[], title="", padding=0, bgcolor="",
            theme_mode=None, on_keyboard_event=None, on_resize=None, fonts={},
        )  # fmt: skip
        self.tasks: list[Coroutine[Any, Any, Any]] = []

    def add(self, control: ft.Control) -> None:
        self.controls.append(control)

    def update(self) -> None:
        pass

    def run_task(self, handler: Callable[..., Coroutine[Any, Any, Any]], *args: object) -> None:
        self.tasks.append(handler(*args))

    def run_tasks(self) -> None:
        tasks, self.tasks = self.tasks, []
        for task in tasks:
            asyncio.run(task)


class FakeShell:
    def __init__(self) -> None:
        self.page = FakePage()
        self.home: Callable[[], None] | None = None
        self.appearance = Appearance()
        self.notices: list[tuple[str, str]] = []

    async def load_appearance(self) -> str:
        return ""

    def engine(self) -> None:
        return None  # the desktop: the engine runs in this process

    def notice(self, title: str, message: str) -> None:
        self.notices.append((title, message))


def started() -> ClassPadApp:
    shell = FakeShell()
    app = ClassPadApp(shell)  # ty: ignore[invalid-argument-type]
    asyncio.run(app.start())
    return app


def type_entry(app: ClassPadApp, text: str) -> None:
    app.entry.value = text
    app.execute()
    page: Any = app.page
    page.run_tasks()


def test_the_view_shows_entries_results_and_the_basic_format() -> None:
    app = started()
    type_entry(app, "solve(x^2-x-6=0,x)")
    type_entry(app, "1+")
    assert [(p.entry, p.text, p.error) for p in app.area.pairs] == [
        ("solve(x^2-x-6=0,x)", "{x=-2,x=3}", None),
        ("1+", "Invalid Syntax", "Invalid Syntax"),
    ]
    assert len(app.history.controls) == 2
    assert app.entry.value == ""
    words = [app.status_words[item].value for item in ("assistant", "format", "domain", "angle")]
    assert words == ["Alg", "Standard", "Real", "Rad"]
    app.toggle("angle")
    assert app.status_words["angle"].value == "Deg"
    type_entry(app, "sin(30)")
    assert app.area.pairs[-1].text == "1/2"


def test_clicking_an_entry_changes_it_and_recalculates_below() -> None:
    app = started()
    for text in ("2=>b", "b^3"):
        type_entry(app, text)
    app.start_editing(0)
    assert app.entry.value == "2=>b"
    assert app.editing_label.visible
    type_entry(app, "4=>b")
    assert [p.text for p in app.area.pairs] == ["4", "64"]
    assert app.editing is None
    assert not app.editing_label.visible


def test_the_classpad_is_a_preview_opened_by_name_and_not_in_any_bundle() -> None:
    """FR-PROF-013: until release 1 Home shows it as coming soon; in development `--app
    classpad` opens it."""
    assert "classpad" not in bundle.DEVICES
    assert "classpad" in bundle.PREVIEW
    assert not next(c for c in home_choices(bundle.DEVICES) if c.id == "classpad").available
    assert load("classpad").ui == "cassim.devices.classpad.ui"
    shell = SimpleNamespace(available_devices=(), home=None, route="/")
    page: Any = SimpleNamespace(run_task=lambda *_: None)
    app = Application(page, options={"app": "classpad"}, shell=shell)  # ty: ignore[invalid-argument-type]
    assert "classpad" in app.available
    plain = Application(page, options={}, shell=shell)  # ty: ignore[invalid-argument-type]
    assert "classpad" not in plain.available


@pytest.mark.parametrize("item", ["format", "domain", "angle"])
def test_each_status_word_changes_its_setting(item: str) -> None:
    before = basic_format.default_settings()
    after = basic_format.toggled(before, item)
    assert basic_format.status_words(after) != basic_format.status_words(before)
