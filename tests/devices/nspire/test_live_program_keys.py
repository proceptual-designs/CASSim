# Requirements traced here: FR-PROG-004
"""Which keys go to a running program, and which stop it, in the app (SDD-19 part 2)."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any, cast

import flet as ft
from tests.devices.nspire.test_splitter_drag import DEVICE, FakePage

from cassim.app.shell import Shell
from cassim.device.engine import LocalEngine
from cassim.devices.nspire.pages.calculator import Calculator, calculator_of
from cassim.devices.nspire.runner import Runner
from cassim.devices.nspire.ui.app import App
from cassim.devices.nspire.ui.state import AppState, Mode

READS = "Define p()=Prgm:Local k:Loop:k:=getKey(1):Disp k:EndLoop:EndPrgm"
LOOPS = "Define p()=Prgm:Local i:i:=0:Loop:i:=i+1:DispAt 1,i:EndLoop:EndPrgm"


def played(program: str, act: Callable[[App, Calculator], Awaitable[None]]) -> Calculator:
    """`act` done while `p()` runs, then the page once it has stopped."""

    async def go() -> Calculator:
        page = FakePage(1200, 700)
        cast("Any", page).run_task = lambda work, *args: asyncio.ensure_future(work(*args))
        runner = Runner(LocalEngine())
        state = AppState(mode=Mode.HANDHELD, sessions=runner.new_session)
        app = App(Shell(cast("ft.Page", page), DEVICE), state, runner)
        app.arrange()
        app.watch_programs()
        calculator = calculator_of(state.document.current)
        assert calculator is not None
        for line in (program, "p()"):
            calculator.editor.insert_linear(line)
            app.press("enter")
            while calculator.pending is not None and calculator.live is None:
                await asyncio.sleep(0)
        assert app.live is not None
        await act(app, calculator)
        while app.running:
            await asyncio.sleep(0.001)
        return calculator

    return asyncio.run(asyncio.wait_for(go(), 20))


async def shown(calculator: Calculator, count: int) -> None:
    while calculator.live is not None and len(calculator.live.lines) < count:
        await asyncio.sleep(0)


def key(app: App, name: str, *, shift: bool = False, ctrl: bool = False) -> Awaitable[None]:
    page = app.page
    event = ft.KeyboardEvent("keyboard_event", page, name, shift, ctrl, False, False)
    return app.on_key(event)


def test_a_program_that_reads_keys_has_them_all_but_ctrl_c() -> None:
    """The keypad and a computer's keyboard give the same names, esc and menu too (CF1, CF2);
    ctrl with a key gives nothing."""

    async def act(app: App, calculator: Calculator) -> None:
        for name in ("a", "shift", "a", "esc", "menu", "ctrl", "5", "neg"):
            app.press(name)
        await shown(calculator, 5)
        for name in ("B", "Escape", "Arrow Left", "Enter"):
            await key(app, name)
        await key(app, "B", shift=True)
        await shown(calculator, 10)
        assert app.state.menu is None
        assert app.running
        await key(app, "C", ctrl=True)

    entry = played(READS, act).history[-1]
    wanted = ("a", "A", "esc", "menu", "-", "b", "esc", "left", "enter", "B")
    assert entry.result.printed == wanted
    assert entry.result.error == "Break"


def test_esc_stops_a_program_that_reads_no_keys_and_typing_waits() -> None:
    async def act(app: App, calculator: Calculator) -> None:
        await shown(calculator, 1)
        app.press("7")
        assert list(app.typeahead) == ["7"]
        app.press("esc")

    calculator = played(LOOPS, act)
    assert calculator.history[-1].result.error == "Break"
    assert calculator.editor.linear() == ""


def test_the_stop_button_stops_it() -> None:
    async def act(app: App, calculator: Calculator) -> None:
        await shown(calculator, 1)
        app.view.on_stop()

    assert played(READS.replace("getKey(1)", "getKey()"), act).history[-1].result.error == "Break"


def test_the_keypad_types_in_a_programs_dialog() -> None:
    """The program is still running, but the keys are the dialog's: they do not wait for it."""

    async def act(app: App, calculator: Calculator) -> None:
        while app.state.screen_form is None:
            await asyncio.sleep(0)
        for name in ("1", "2", "enter"):
            app.press(name)
        assert not app.typeahead

    program = 'Define p()=Prgm:Request "Radius",r:Disp r+1:EndPrgm'
    assert played(program, act).history[-1].result.printed == ("Radius 12", "13")
