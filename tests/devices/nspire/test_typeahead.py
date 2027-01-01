# Requirements traced here: NFR-USE-001
"""Keys typed while the engine works are kept and run in order once it is free, as a handheld
keeps them, instead of being lost (the flows browser test lost a sheet's typing this way)."""

import asyncio
from types import SimpleNamespace
from typing import Any, cast

import flet as ft
from tests.devices.nspire.test_splitter_drag import DEVICE, FakePage, handheld_app

from cassim.app.shell import Shell
from cassim.device.engine import LocalEngine
from cassim.devices.nspire.pages.calculator import calculator_on
from cassim.devices.nspire.runner import Runner
from cassim.devices.nspire.ui.app import App
from cassim.devices.nspire.ui.state import AppState, Mode


def key(app, name: str) -> None:
    event = SimpleNamespace(key=name, shift=False, ctrl=False, alt=False, meta=False)
    asyncio.run(app.on_key(event))


def typed(app) -> str:
    calculator = calculator_on(app.state.document.current)
    assert calculator is not None
    return calculator.editor.linear()


def test_keys_typed_while_busy_run_in_order_when_free() -> None:
    app, page = handheld_app()
    app.starting = True  # busy: as while the engine works
    for name in ("1", "2", "+", "3"):
        key(app, name)
    app.press("4")  # a keypad tap waits too
    assert typed(app) == ""
    app.starting = False
    app.refresh()
    assert typed(app) == "12+34"
    assert not app.typeahead
    for task in page.tasks:
        task.close()


def test_escape_while_busy_drops_the_keys_typed_after_the_run() -> None:
    app, page = handheld_app()
    app.starting = True
    key(app, "7")
    key(app, "Escape")
    app.starting = False
    app.refresh()
    assert typed(app) == ""
    for task in page.tasks:
        task.close()


def test_a_key_after_enter_goes_into_the_next_entry() -> None:
    """Enter runs the entry; the key typed after it starts the next one, as typed."""
    app, page = handheld_app()
    app.starting = True
    for name in ("2", "Enter", "5"):
        key(app, name)
    app.starting = False
    app.refresh()
    calculator = calculator_on(app.state.document.current)
    assert calculator is not None
    assert [entry.result.text for entry in calculator.history] == ["2"]
    assert typed(app) == "5"
    for task in page.tasks:
        task.close()


def test_a_kept_paste_reads_the_clipboard_when_it_runs() -> None:
    """Ctrl+V typed while busy pastes what the clipboard holds then, not an empty paste."""
    app, page = handheld_app()

    async def pasted() -> str:
        return "42"

    app.shell.pasted = pasted
    app.starting = True
    ctrl_v = SimpleNamespace(key="V", shift=False, ctrl=True, alt=False, meta=False)
    asyncio.run(app.on_key(ctrl_v))  # ty: ignore[invalid-argument-type]
    app.starting = False
    app.refresh()
    page.run_queued()
    assert typed(app) == "42"


def test_the_queue_refuses_keys_when_full_rather_than_losing_the_first() -> None:
    app, page = handheld_app()
    app.starting = True
    key(app, "1")
    for _ in range(100):
        key(app, "2")
    assert len(app.typeahead) == 64
    first = app.typeahead[0]
    assert not isinstance(first, str)
    assert first.arg == "1"
    for task in page.tasks:
        task.close()


def test_the_on_screen_keyboards_enter_is_kept_after_its_characters() -> None:
    app, page = handheld_app()
    app.starting = True
    report: Any = SimpleNamespace(data=(app.sink.value or "") + "1\n")
    app.on_sink(report)
    assert [k.action for k in app.typeahead if not isinstance(k, str)][-1:] == ["enter"]
    for task in page.tasks:
        task.close()


def test_a_menu_choice_while_busy_is_kept_and_later_keys_follow_it() -> None:
    """A menu's row tapped while the engine works is chosen when it is free, before the keys
    pressed after it. It was dropped: Insert cell did nothing if the sheet was still working."""
    app, page = handheld_app()
    app.act("open_menu", "menu")
    menu = app.state.menu
    assert menu is not None
    app.starting = True
    app.act("menu_pick", "0:0")  # Actions, which opens its submenu
    key(app, "Escape")  # Esc still drops what waits
    assert not app.typeahead
    app.act("menu_pick", "0:0")
    app.act("menu_pick", "0:1")  # a second tap of a menu not yet changed
    assert len(menu.levels) == 1
    assert len(app.typeahead) == 1
    app.starting = False
    app.refresh()
    assert len(menu.levels) == 2
    assert not app.typeahead
    for task in page.tasks:
        task.close()


def test_keys_before_the_engine_starts_wait_for_the_answer() -> None:
    """On a slow phone, keys come between Enter and the start of the run. They changed the entry
    line, so the answer was filed beside another entry, and a second Enter ran the entry twice."""

    async def go() -> tuple[list[tuple[str, str]], str]:
        page = FakePage(1200, 700)
        cast("Any", page).run_task = lambda work, *args: asyncio.ensure_future(work(*args))
        runner = Runner(LocalEngine())
        state = AppState(mode=Mode.HANDHELD, sessions=runner.new_session)
        app = App(Shell(cast("ft.Page", page), DEVICE), state, runner)
        app.arrange()
        for name in ("2", "+", "3"):
            app.press(name)
        app.press("enter")
        app.refresh()  # another redraw before the run starts
        app.press("7")
        app.press("enter")
        app.press("5")
        calculator = calculator_on(app.state.document.current)
        assert calculator is not None
        while app.busy or app.typeahead:
            await asyncio.sleep(0.001)
        return [(e.text, e.result.text) for e in calculator.history], calculator.editor.linear()

    history, line = asyncio.run(asyncio.wait_for(go(), 20))
    assert history == [("2+3", "5"), ("7", "7")]
    assert line == "5"
