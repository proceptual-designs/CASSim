"""The spare engine: whether a second engine worker is kept booted for Cancel (decision 0053).

In the browser a device's engine runs in its own Pyodide worker, so Cancel can end it at once
(decision 0016). A spare worker, booted after the active one is ready, makes the next calculation
start at once after Cancel, but it is a whole Pyodide runtime (about 54 MB of wasm, 0016). So the
spare is kept only where there is memory to spare:

- **Automatic** (the default): on when the browser reports at least `SPARE_MEMORY_GB` of memory
  (`navigator.deviceMemory`: Chrome, Edge and Android round it to 0.25, 0.5, 1, 2, 4 or 8, so in
  practice 8), off when it reports less. Safari and Firefox report nothing: then it is on for a
  computer and off for a phone or tablet (the page's main pointer is a finger, or the page says it
  is Android or iOS).
- **On** or **Off**: the person's choice, at the bottom of CASSim's Settings dialog, kept for
  every app in this browser (`SPARE_ENGINE_KEY`).

Every app's `WorkerEngine` follows `POLICY`, the one policy the shell sets; a change takes effect
at once (an existing spare is ended, or a new one booted). Without a spare Cancel still ends the
busy worker at once, and the next calculation waits for a new worker to boot (2 to 4 s, 0027).

Kept apart from `cassim.app.web`, which needs Pyodide, so the policy and the swap are tested here.
"""

from __future__ import annotations

import asyncio
import weakref
from collections.abc import Callable
from enum import StrEnum
from typing import Any, Protocol

import flet as ft

from cassim.device.engine import EngineError, Op, Reply, check_reply

# Below this much memory (in GB, as `navigator.deviceMemory` reports it) Automatic keeps no spare.
SPARE_MEMORY_GB = 6.0
# At start-up the spare waits this long after the active engine is ready, so it does not compete
# with replaying the autosaved document and the first keys on a phone. After a Cancel there is no
# wait: the user may cancel again.
SPARE_DELAY = 3.0

SPARE_ENGINE_KEY = "cassim.spare_engine"  # shell-wide: every app reads the same choice
SPARE_LABEL = "Spare engine"
SPARE_EXPLANATION = (
    "A spare engine makes the next calculation start at once after Cancel, but uses more memory."
)
SPARE_UNAVAILABLE = "Only in the browser, where the engine runs in a worker."


class SpareChoice(StrEnum):
    AUTOMATIC = "automatic"
    ON = "on"
    OFF = "off"


def read_choice(text: str | None) -> SpareChoice:
    """The saved choice; Automatic when none was saved or it is not one of the choices."""
    try:
        return SpareChoice((text or "").strip())
    except ValueError:
        return SpareChoice.AUTOMATIC


def wants_spare(choice: SpareChoice, memory_gb: float | None, handheld: bool) -> bool:
    """Whether to keep a spare engine: `memory_gb` is what the browser reports (None or 0 when
    it reports nothing) and `handheld` whether this is a phone or tablet."""
    if choice is SpareChoice.ON:
        return True
    if choice is SpareChoice.OFF:
        return False
    if memory_gb:
        return memory_gb >= SPARE_MEMORY_GB
    return not handheld


class _Engine(Protocol):
    def spare_changed(self) -> None: ...


class SparePolicy:
    """The choice and what the browser reports, for every engine at once. The shell sets
    `memory` and `handheld` from the page, and the choice when it is loaded or changed."""

    def __init__(self) -> None:
        self.choice = SpareChoice.AUTOMATIC
        self.memory: Callable[[], float | None] = lambda: None
        self.handheld: Callable[[], bool] = lambda: False
        self._engines: weakref.WeakSet[_Engine] = weakref.WeakSet()

    def wants(self) -> bool:
        return wants_spare(self.choice, self.memory(), self.handheld())

    def automatic(self) -> bool:
        """What Automatic would choose here, for the Settings dialog."""
        return wants_spare(SpareChoice.AUTOMATIC, self.memory(), self.handheld())

    def watch(self, engine: _Engine) -> None:
        self._engines.add(engine)

    def set_choice(self, choice: SpareChoice) -> None:
        """Keep `choice` and let every engine start or end its spare now."""
        self.choice = choice
        for engine in list(self._engines):
            engine.spare_changed()


POLICY = SparePolicy()


class EngineWorker(Protocol):
    """One engine worker (`cassim.app.web._Worker`): booted when `ready` is done."""

    ready: asyncio.Future[None]

    async def send(self, message: dict[str, Any]) -> dict[str, Any]: ...

    def terminate(self) -> None: ...


class SpareEngine:
    """The `Engine` for the browser: an active worker and, when `policy` wants one, a spare
    booted once the active one is ready. `make_worker` boots a new worker."""

    def __init__(
        self,
        make_worker: Callable[[], EngineWorker],
        policy: SparePolicy = POLICY,
        delay: float = SPARE_DELAY,
    ) -> None:
        self._make = make_worker
        self._policy = policy
        self._active = make_worker()
        self._spare: EngineWorker | None = None
        policy.watch(self)
        self._spare_task: asyncio.Future[None]  # kept so the task is not collected
        self._spare_task = asyncio.ensure_future(self._start_spare(delay))

    @property
    def has_spare(self) -> bool:
        return self._spare is not None

    async def _start_spare(self, delay: float = 0.0) -> None:
        """Boot the spare once the active engine is ready and `delay` seconds have passed, if
        the policy still wants one then."""
        active = self._active
        try:
            await active.ready
            await asyncio.sleep(delay)
        except asyncio.CancelledError, EngineError:
            return
        if self._active is active and self._spare is None and self._policy.wants():
            self._spare = self._make()

    def spare_changed(self) -> None:
        """The policy changed: end the spare it no longer wants, or boot one it now wants."""
        if self._policy.wants():
            if self._spare is None:
                self._spare_task = asyncio.ensure_future(self._start_spare())
        elif self._spare is not None:
            self._spare.terminate()
            self._spare = None

    async def run(self, problem: int, ops: list[Op]) -> Reply:
        return check_reply(await self._active.send({"op": "run", "problem": problem, "ops": ops}))

    async def reset(self, journals: dict[int, list[Op]]) -> None:
        await self._active.send({"op": "reset", "journals": journals})
        self._spare_task = asyncio.ensure_future(self._start_spare())

    def cancel(self) -> bool:
        """End the busy worker at once and make the spare the active engine, or boot a new one
        when there is no spare."""
        self._active.terminate()
        self._active = self._spare if self._spare is not None else self._make()
        self._spare = None
        return True


# ---- the setting, at the bottom of CASSim's Settings dialog --------------------------------------


def choice_options(automatic_on: bool) -> list[ft.DropdownOption]:
    """Automatic says what it chooses on this device."""
    here = "on" if automatic_on else "off"
    return [
        ft.DropdownOption(key=SpareChoice.AUTOMATIC.value, text=f"Automatic ({here} here)"),
        ft.DropdownOption(key=SpareChoice.ON.value, text="On"),
        ft.DropdownOption(key=SpareChoice.OFF.value, text="Off"),
    ]


class SpareField:
    """The Spare engine choice and its one-line explanation. Greyed (SDD-15) where there is no
    engine worker: the desktop app runs its engine in its own process."""

    def __init__(
        self,
        choice: SpareChoice,
        available: bool,
        automatic_on: bool,
        on_choice: Callable[[SpareChoice], None] = lambda _choice: None,
    ) -> None:
        self.on_choice = on_choice  # called by `apply` with the choice (the shell keeps it)
        self.dropdown = ft.Dropdown(
            label=SPARE_LABEL,
            value=choice.value,
            options=choice_options(automatic_on),
            width=240,
            disabled=not available,
            tooltip=None if available else SPARE_UNAVAILABLE,
        )
        self.control = ft.Column(
            [self.dropdown, ft.Text(SPARE_EXPLANATION, size=12, width=240)],
            spacing=4,
            tight=True,
        )

    @property
    def choice(self) -> SpareChoice:
        return read_choice(self.dropdown.value)

    def apply(self) -> None:
        """The dialog's OK: keep the choice, where it can be changed."""
        if not self.dropdown.disabled:
            self.on_choice(self.choice)


def spare_settings_dialog(page: ft.Page, field: SpareField) -> ft.AlertDialog:
    """CASSim's Settings dialog for an app whose only CASSim setting is the spare engine
    (Cauchy): the choice, Cancel and OK (SDD-15 section 9.1)."""

    def apply(_: object) -> None:
        page.pop_dialog()
        field.apply()

    dialog = ft.AlertDialog(
        title=ft.Text("Settings"),
        scrollable=True,  # on a short screen the choice scrolls, Cancel and OK below it
        content=ft.Column([field.control], tight=True, spacing=12),
        actions=[
            ft.TextButton("Cancel", on_click=lambda _: page.pop_dialog()),
            ft.TextButton("OK", on_click=apply),
        ],
    )
    page.show_dialog(dialog)
    return dialog
