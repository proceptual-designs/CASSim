# Requirements traced here: FR-EVAL-006, NFR-PERF-004, NFR-REL-002
"""The spare engine (decision 0053): kept by the device's memory, or by the person's choice at the
bottom of CASSim's Settings; Cancel works with and without it."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterator
from types import SimpleNamespace
from typing import Any, cast

import flet as ft
import pytest

from cassim.app import spare_engine
from cassim.app.orientation import cassim_settings_dialog
from cassim.app.shell import Shell
from cassim.app.spare_engine import (
    POLICY,
    SPARE_ENGINE_KEY,
    SPARE_EXPLANATION,
    SPARE_LABEL,
    SPARE_MEMORY_GB,
    SpareChoice,
    SpareEngine,
    SpareField,
    SparePolicy,
    read_choice,
    wants_spare,
)
from cassim.device.live import News, Said

# ---- the policy ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("memory", "handheld", "wanted"),
    [
        (8.0, False, True),
        (8.0, True, True),  # a phone that reports enough memory keeps it
        (SPARE_MEMORY_GB, True, True),
        (4.0, False, False),  # a computer that reports little memory does not
        (4.0, True, False),
        (0.5, True, False),
        (None, False, True),  # not reported (Safari, Firefox): a computer keeps it
        (None, True, False),  # ... a phone or tablet does not
        (0.0, True, False),  # the page sends 0 for "not reported"
        (0.0, False, True),
    ],
)
def test_automatic_follows_the_reported_memory(
    memory: float | None, handheld: bool, wanted: bool
) -> None:
    assert wants_spare(SpareChoice.AUTOMATIC, memory, handheld) is wanted


@pytest.mark.parametrize(("memory", "handheld"), [(8.0, False), (2.0, True), (None, True)])
def test_the_setting_overrides_automatic(memory: float | None, handheld: bool) -> None:
    assert wants_spare(SpareChoice.ON, memory, handheld)
    assert not wants_spare(SpareChoice.OFF, memory, handheld)


def test_a_saved_choice_reads_back_and_anything_else_is_automatic() -> None:
    assert [read_choice(c.value) for c in SpareChoice] == list(SpareChoice)
    assert read_choice(None) is SpareChoice.AUTOMATIC
    assert read_choice("sometimes") is SpareChoice.AUTOMATIC


# ---- the engine, with fake workers -----------------------------------------------------------


class FakeWorker:
    """A worker that boots at once and answers every message."""

    made: list[FakeWorker]

    def __init__(self, made: list[FakeWorker]) -> None:
        self.ready: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        self.ready.set_result(None)
        self.sent: list[dict[str, Any]] = []
        self.terminated = False
        made.append(self)

    async def send(self, message: dict[str, Any]) -> dict[str, Any]:
        self.sent.append(message)
        return {"ok": True, "results": [], "variables": []}

    async def live(self, message: dict[str, Any], heard: Callable[[News], None]) -> dict[str, Any]:
        raise NotImplementedError

    def say(self, said: Said) -> None:
        raise NotImplementedError

    def terminate(self) -> None:
        self.terminated = True


def make_policy(
    choice: SpareChoice = SpareChoice.AUTOMATIC, memory: float | None = None
) -> SparePolicy:
    policy = SparePolicy()
    policy.choice = choice
    policy.memory = lambda: memory
    return policy


async def settle() -> None:
    for _ in range(5):
        await asyncio.sleep(0)


def engine_with(policy: SparePolicy) -> tuple[SpareEngine, list[FakeWorker]]:
    made: list[FakeWorker] = []
    return SpareEngine(lambda: FakeWorker(made), policy, delay=0), made


def test_a_spare_is_booted_when_the_policy_wants_one() -> None:
    async def go() -> None:
        engine, made = engine_with(make_policy(memory=8))
        await settle()
        assert engine.has_spare
        assert len(made) == 2
        assert engine.cancel()  # the spare becomes the active engine at once
        assert made[0].terminated
        assert len(made) == 2
        await engine.reset({1: []})
        assert made[1].sent[-1] == {"op": "reset", "journals": {1: []}}
        await settle()
        assert len(made) == 3
        assert engine.has_spare

    asyncio.run(go())


def test_with_the_spare_off_cancel_makes_a_new_worker_and_reset_replays() -> None:
    async def go() -> None:
        engine, made = engine_with(make_policy(memory=2))  # below the threshold
        await settle()
        assert not engine.has_spare
        assert len(made) == 1
        assert engine.cancel()  # still at once: the busy worker is ended
        assert made[0].terminated
        assert len(made) == 2  # a new worker, booting
        journals: dict[int, list[Any]] = {1: [{"op": "new_problem"}]}
        await engine.reset(journals)  # the Runner's restart path replays the journals
        assert made[1].sent == [{"op": "reset", "journals": journals}]
        await settle()
        assert len(made) == 2
        assert not engine.has_spare

    asyncio.run(go())


def test_changing_the_setting_ends_or_starts_the_spare_at_once() -> None:
    async def go() -> None:
        policy = make_policy(memory=8)
        engine, made = engine_with(policy)
        await settle()
        spare = made[1]
        policy.set_choice(SpareChoice.OFF)
        assert spare.terminated
        assert not engine.has_spare
        policy.set_choice(SpareChoice.ON)
        await settle()
        assert engine.has_spare
        assert len(made) == 3
        policy.set_choice(SpareChoice.ON)  # already has one: no second spare
        await settle()
        assert len(made) == 3

    asyncio.run(go())


def test_a_spare_waits_for_the_active_engine_to_be_ready() -> None:
    async def go() -> None:
        made: list[FakeWorker] = []

        def slow() -> FakeWorker:
            worker = FakeWorker(made)
            if len(made) == 1:
                worker.ready = asyncio.get_running_loop().create_future()
            return worker

        policy = make_policy(SpareChoice.OFF)
        engine = SpareEngine(slow, policy, delay=0)
        policy.set_choice(SpareChoice.ON)  # turned on while the engine still boots
        await settle()
        assert not engine.has_spare
        made[0].ready.set_result(None)
        await settle()
        assert engine.has_spare
        assert len(made) == 2

    asyncio.run(go())


# ---- the shell and the Settings dialogs ------------------------------------------------------


@pytest.fixture
def policy() -> Iterator[SparePolicy]:
    saved = (POLICY.choice, POLICY.memory, POLICY.handheld)
    yield POLICY
    POLICY.choice, POLICY.memory, POLICY.handheld = saved


def test_phone_or_tablet_is_the_touch_pointer_or_the_platform() -> None:
    def handheld(touch: bool | None, platform: object) -> bool:
        bridge = None if touch is None else SimpleNamespace(touch=touch)
        shell = SimpleNamespace(bridge=bridge, page=SimpleNamespace(platform=platform))
        return Shell.handheld(cast("Shell", shell))

    assert handheld(True, ft.PagePlatform.MACOS)  # an iPad says it is a Mac
    assert handheld(False, ft.PagePlatform.ANDROID)
    assert handheld(None, ft.PagePlatform.IOS)
    assert not handheld(False, ft.PagePlatform.WINDOWS)
    assert not handheld(None, ft.PagePlatform.LINUX)


def test_the_choice_is_kept_for_every_app(policy: SparePolicy) -> None:
    writes: list[tuple[str, str]] = []
    shell = SimpleNamespace(write_global=lambda key, text: writes.append((key, text)))
    policy.choice = SpareChoice.AUTOMATIC
    Shell.save_spare_choice(cast("Shell", shell), SpareChoice.OFF)
    assert policy.choice is SpareChoice.OFF
    assert writes == [(SPARE_ENGINE_KEY, "off")]
    Shell.save_spare_choice(cast("Shell", shell), SpareChoice.OFF)  # unchanged: not written
    assert len(writes) == 1

    async def read_global(key: str) -> str | None:
        return "on" if key == SPARE_ENGINE_KEY else None

    loader = SimpleNamespace(read_global=read_global)
    asyncio.run(Shell.load_spare_choice(cast("Shell", loader)))
    assert policy.choice is SpareChoice.ON


class DialogPage:
    dialog: ft.AlertDialog

    def show_dialog(self, dialog: ft.AlertDialog) -> None:
        self.dialog = dialog

    def pop_dialog(self) -> None:
        pass


def press(button: ft.Control) -> None:
    assert isinstance(button, ft.TextButton)
    assert button.on_click is not None
    cast("Callable[[object], object]", button.on_click)(None)


def test_the_field_says_what_automatic_chooses_here() -> None:
    field = SpareField(SpareChoice.AUTOMATIC, available=True, automatic_on=False)
    assert field.dropdown.label == SPARE_LABEL == "Spare engine"
    texts = [option.text for option in field.dropdown.options or []]
    assert texts == ["Automatic (off here)", "On", "Off"]
    assert field.dropdown.value == "automatic"
    explanation = field.control.controls[-1]
    assert isinstance(explanation, ft.Text)
    assert explanation.value == SPARE_EXPLANATION


def test_cauchy_style_settings_dialog_keeps_the_choice_on_ok_only() -> None:
    chosen: list[SpareChoice] = []
    field = SpareField(SpareChoice.AUTOMATIC, True, True, chosen.append)
    page = DialogPage()
    cassim_settings_dialog(cast("ft.Page", page), field)
    title = page.dialog.title
    assert isinstance(title, ft.Text)
    assert title.value == "Settings"
    assert page.dialog.scrollable  # a short screen: the choice scrolls above Cancel and OK
    cancel, ok = page.dialog.actions
    assert isinstance(cancel, ft.TextButton)
    assert cancel.content == "Cancel"
    field.dropdown.value = "off"
    press(cancel)
    assert chosen == []
    press(ok)
    assert chosen == [SpareChoice.OFF]


def test_greyed_on_the_desktop_and_never_applied() -> None:
    chosen: list[SpareChoice] = []
    field = SpareField(SpareChoice.ON, available=False, automatic_on=True, on_choice=chosen.append)
    assert field.dropdown.disabled
    assert field.dropdown.tooltip == spare_engine.SPARE_UNAVAILABLE
    field.apply()
    assert chosen == []
