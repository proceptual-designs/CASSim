"""Browser key events become key names (FR-DEV-001)."""

import asyncio
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any, cast

import flet as ft
import pytest
from tests.devices.nspire.test_splitter_drag import handheld_app

from cassim.app.appearance import Appearance
from cassim.app.keyboard import in_case, key_name, repeat_interval
from cassim.devices.nspire.pages.calculator import calculator_on
from cassim.devices.nspire.ui import app as app_module

# (key, modifiers as letters: s shift, c ctrl, a alt, m meta, expected name)
CASES = [
    ("A", "", "a"),
    ("A", "s", "A"),
    ("6", "s", "^"),
    ("9", "s", "("),
    ("Slash", "", "/"),
    ("Slash", "c", "ctrl+/"),
    ("Z", "c", "ctrl+z"),
    ("Z", "m", "ctrl+z"),
    ("Enter", "c", "ctrl+Enter"),
    ("Enter", "a", "alt+Enter"),
    ("Tab", "s", "shift+Tab"),
    ("Arrow Left", "", "ArrowLeft"),
    ("Space", "c", "ctrl+ "),
    ("Shift Left", "", None),
    ("Escape", "", "Escape"),
    ("F1", "", "F1"),
    ("H", "sa", "alt+shift+h"),
    ("F5", "", None),
]


@pytest.mark.parametrize(("key", "mods", "name"), CASES)
def test_key_name(key: str, mods: str, name: str | None) -> None:
    got = key_name(key, shift="s" in mods, ctrl="c" in mods, alt="a" in mods, meta="m" in mods)
    assert got == name


def test_arrow_repeat_accelerates_after_a_sustained_hold() -> None:
    slow, fast = repeat_interval(0.5), repeat_interval(5)
    assert fast < slow <= 0.08  # about a keyboard's rate from the start, then faster
    assert repeat_interval(1.19) == slow
    assert repeat_interval(1.2) == fast


def test_arrow_repeat_stops_on_release(monkeypatch: pytest.MonkeyPatch) -> None:
    app, page = handheld_app()
    monkeypatch.setattr(app, "refresh", lambda: None)
    monkeypatch.setattr(app_module, "REPEAT_DELAY", 0.01)
    monkeypatch.setattr(app_module, "repeat_interval", lambda _: 0.01)
    calculator = calculator_on(app.state.document.current)
    calculator.editor.insert_text("123456789")
    key = ft.KeyboardEvent(
        "keyboard_event", cast("ft.Page", page), "Arrow Left", False, False, False, False
    )

    async def hold_and_release() -> None:
        app.keyboard_down("Arrow Left")
        await app.on_key(key)
        assert calculator.editor.pos == 8
        task = asyncio.create_task(page.tasks.pop())
        await asyncio.sleep(0.035)
        app.keyboard_up("Arrow Left")
        released_at = calculator.editor.pos
        await task
        assert calculator.editor.pos == released_at
        assert released_at < 8

    asyncio.run(hold_and_release())


def test_an_arrow_whose_release_would_not_be_heard_does_not_repeat(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The page reports every key pressed, but only the key listener reports a release, and only
    while it has the focus. After a long press and Insert cell on a sheet it has not: one tap of
    an arrow ran the cursor away, and more taps of it did nothing."""
    app, page = handheld_app()
    monkeypatch.setattr(app, "refresh", lambda: None)
    monkeypatch.setattr(app_module, "REPEAT_DELAY", 0.01)
    monkeypatch.setattr(app_module, "repeat_interval", lambda _: 0.01)
    calculator = calculator_on(app.state.document.current)
    calculator.editor.insert_text("123456789")

    def left() -> ft.KeyboardEvent:
        return ft.KeyboardEvent(
            "keyboard_event", cast("ft.Page", page), "Arrow Left", False, False, False, False
        )

    async def tap_twice() -> None:
        await app.on_key(left())  # the listener hears neither the press nor the release
        task = asyncio.create_task(page.tasks.pop())
        await asyncio.sleep(0.05)
        assert calculator.editor.pos == 8
        await asyncio.wait_for(task, 1)
        await app.on_key(left())
        await app.on_key(left())  # a held key's own repeats, from the keyboard
        assert calculator.editor.pos == 6
        app.keyboard_down("Arrow Left")  # the listener has the focus again
        await app.on_key(left())
        assert calculator.editor.pos == 5
        task = asyncio.create_task(page.tasks.pop())
        await asyncio.sleep(0.05)
        app.keyboard_up("Arrow Left")
        await task
        assert calculator.editor.pos < 5

    asyncio.run(tap_twice())


def test_keypad_arrow_hold_repeats_until_release(monkeypatch: pytest.MonkeyPatch) -> None:
    app, page = handheld_app()
    monkeypatch.setattr(app, "refresh", lambda: None)
    monkeypatch.setattr(app_module, "REPEAT_DELAY", 0.01)
    monkeypatch.setattr(app_module, "repeat_interval", lambda _: 0.01)
    calculator = calculator_on(app.state.document.current)
    calculator.editor.insert_text("123456789")

    async def hold_and_release() -> None:
        app.hold_keypad_arrow("left", True)
        assert calculator.editor.pos == 8
        task = asyncio.create_task(page.tasks.pop())
        await asyncio.sleep(0.035)
        app.hold_keypad_arrow("left", False)
        released_at = calculator.editor.pos
        await task
        assert calculator.editor.pos == released_at
        assert released_at < 8

    asyncio.run(hold_and_release())


def test_keypad_arrow_tap_is_not_duplicated_and_cancel_stops_hold() -> None:
    app, _ = handheld_app()
    events: list[tuple[str, bool]] = []
    taps: list[str] = []
    app.keypad.on_arrow_hold = lambda name, down: events.append((name, down))
    app.keypad.on_key = taps.append
    key = next(key for row in app.state.keypad for key in row if key.name == "left")
    control = app.keypad._key(key)
    assert isinstance(control, ft.GestureDetector)
    assert control.on_tap_down is not None
    assert control.on_tap_up is not None
    assert control.on_tap is not None
    assert control.on_tap_cancel is not None
    event = cast("ft.TapEvent", None)
    down = cast("Callable[[ft.TapEvent], None]", control.on_tap_down)
    up = cast("Callable[[ft.TapEvent], None]", control.on_tap_up)
    tap = cast("Callable[[ft.TapEvent], None]", control.on_tap)
    cancel = cast("Callable[[ft.TapCancelEvent], None]", control.on_tap_cancel)
    down(event)
    up(event)
    tap(event)
    assert events == [("left", True), ("left", False)]
    assert taps == []
    tap(event)
    assert taps == ["left"]
    down(event)
    cancel(cast("ft.TapCancelEvent", None))
    assert events[-2:] == [("left", True), ("left", False)]


@pytest.mark.parametrize("name", ["Light", "High contrast"])
def test_a_held_keypad_arrow_still_repeats_after_a_theme_change(name: str) -> None:
    """A keypad made again for a new theme lacked the hold's repeat, so in any theme but Dark
    a held on-screen arrow moved once (found when the screens began to match the theme)."""
    app, _ = handheld_app()
    before = app.keypad
    app.apply_theme(Appearance(name))
    assert app.keypad is not before  # a new keypad, in the new colours
    assert app.keypad.on_arrow_hold == app.hold_keypad_arrow


def test_leaving_the_window_forgets_the_arrow_that_was_down(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The release is lost with the window's focus. The press it left behind vouched for a later
    tap the listener did not hear, and the cursor ran on. A press counts once only, too."""
    app, page = handheld_app()
    monkeypatch.setattr(app, "refresh", lambda: None)
    monkeypatch.setattr(app_module, "REPEAT_DELAY", 0.01)
    monkeypatch.setattr(app_module, "repeat_interval", lambda _: 0.01)
    calculator = calculator_on(app.state.document.current)
    calculator.editor.insert_text("123456789")

    def left() -> ft.KeyboardEvent:
        return ft.KeyboardEvent(
            "keyboard_event", cast("ft.Page", page), "Arrow Left", False, False, False, False
        )

    async def tap_unheard() -> None:
        before = calculator.editor.pos
        await app.on_key(left())
        await asyncio.wait_for(asyncio.create_task(page.tasks.pop()), 1)
        assert calculator.editor.pos == before - 1

    async def go() -> None:
        app.keyboard_down("Arrow Left")
        app.on_lifecycle(cast("ft.AppLifecycleStateChangeEvent", inactive))
        assert app.arrow_heard is None
        await tap_unheard()
        app.on_lifecycle(cast("ft.AppLifecycleStateChangeEvent", inactive))
        assert not app.releases_unheard
        app.keyboard_down("Arrow Left")  # held, and its release lost
        await app.on_key(left())
        task = asyncio.create_task(page.tasks.pop())
        await asyncio.sleep(0.03)
        app.arrow_event = None  # another key ended the repeats
        await task
        await tap_unheard()

    inactive = SimpleNamespace(state=ft.AppLifecycleState.INACTIVE)
    asyncio.run(go())


def test_a_held_arrow_does_not_pile_up_while_the_engine_works(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With releases unheard the keyboard's own repeats move the cursor; while the engine works
    they were all kept, and the cursor ran on long after the key was let go."""
    app, page = handheld_app()
    monkeypatch.setattr(app, "refresh", lambda: None)
    clock = [100.0]
    monkeypatch.setattr(app_module.time, "monotonic", lambda: clock[0])
    app.releases_unheard = True
    app.starting = True  # busy: as while the engine works

    def press(after: float) -> None:
        clock[0] += after
        event = ft.KeyboardEvent(
            "keyboard_event", cast("ft.Page", page), "Arrow Left", False, False, False, False
        )
        asyncio.run(app.on_key(event))

    press(1.0)
    for _ in range(30):
        press(0.033)
    assert len(app.typeahead) == 1
    press(0.3)  # a second tap is kept
    assert len(app.typeahead) == 2


def test_ctrl_up_acts_once_however_long_it_is_held(monkeypatch: pytest.MonkeyPatch) -> None:
    """The page sorter opened and closed over and over, for ever once the arrow's release was
    missed (Simon, 2026-12-29)."""
    app, page = handheld_app()
    monkeypatch.setattr(app, "refresh", lambda: None)
    clock = [100.0]
    monkeypatch.setattr(app_module.time, "monotonic", lambda: clock[0])

    def press(after: float) -> bool:
        clock[0] += after
        event = ft.KeyboardEvent(
            "keyboard_event", cast("ft.Page", page), "Arrow Up", False, True, False, False
        )
        asyncio.run(app.on_key(event))
        assert not page.tasks  # nothing goes on by itself
        return app.state.sorting

    app.keyboard_down("Arrow Up")
    assert press(1.0)
    assert press(0.5)  # the keyboard's own repeats
    assert all(press(0.033) for _ in range(30))
    app.keyboard_up("Arrow Up")
    app.keyboard_down("Arrow Up")
    assert not press(0.3)  # a second press closes it
    assert press(2.0)  # its release was missed: a later press still counts
    app.on_lifecycle(cast("Any", SimpleNamespace(state=ft.AppLifecycleState.INACTIVE)))
    assert not press(0.3)


def test_the_enter_that_closes_the_sorter_does_not_press_page_manager_too(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The button keeps the browser's focus with a screen reader on, so the same Enter opened the
    sorter again (FR-DOC-001)."""
    app, page = handheld_app()
    clock = [100.0]
    monkeypatch.setattr(app_module.time, "monotonic", lambda: clock[0])

    def slow() -> None:  # a full page on a slow phone
        clock[0] += 0.8

    monkeypatch.setattr(app, "refresh", slow)
    app.page_manager()
    assert app.state.sorting
    clock[0] += 1
    event = ft.KeyboardEvent(
        "keyboard_event", cast("ft.Page", page), "Enter", False, False, False, False
    )
    asyncio.run(app.on_key(event))
    clock[0] += 0.02
    app.page_manager()
    assert not app.state.sorting
    clock[0] += 0.05
    app.page_manager()  # a press of its own, however soon
    assert app.state.sorting


def test_caps_lock_swaps_the_case_of_a_typed_letter_only() -> None:
    assert in_case("a", caps=True) == "A"
    assert in_case("A", caps=True) == "a"  # Shift with the lock on
    assert in_case("a", caps=False) == "a"
    for name in ("ctrl+z", "Enter", "^", "2", None):
        assert in_case(name, caps=True) == name


def _caps_app(monkeypatch: pytest.MonkeyPatch) -> tuple[Any, SimpleNamespace, Callable[..., None]]:
    """The Nspire app, the page's bridge, and a key: what the page says of the lock, then it."""
    app, page = handheld_app()
    bridge = SimpleNamespace(caps_lock=None, touch=False)
    monkeypatch.setattr(app, "refresh", lambda: None)
    monkeypatch.setattr(type(app.shell), "caps_lock", property(lambda _: bridge.caps_lock))

    def press(key: str, *, lock: bool | None) -> None:
        bridge.caps_lock = lock
        event = ft.KeyboardEvent(
            "keyboard_event", cast("ft.Page", page), key, False, False, False, False
        )
        asyncio.run(app.on_key(event))

    return app, bridge, press


def test_a_caps_lock_that_was_on_before_the_app_opened_counts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FR-CALC-004, decision 0024: the page says whether the lock is on."""
    app, _, press = _caps_app(monkeypatch)
    calculator = calculator_on(app.state.document.current)
    press("A", lock=True)
    assert app.state.caps
    press("Caps Lock", lock=False)  # the page has said it is off: not turned over again
    assert not app.state.caps
    press("B", lock=False)
    press("C", lock=True)  # turned on in another window
    app.state.press_keypad("ctrl")
    app.state.press_keypad("shift")  # the keypad's own lock stands until the computer's changes
    press("D", lock=True)
    assert calculator.editor.linear() == "AbCd"


def test_without_a_page_to_ask_the_caps_lock_key_is_followed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app, _, press = _caps_app(monkeypatch)
    press("Caps Lock", lock=None)
    assert app.state.caps
    press("Caps Lock", lock=None)
    assert not app.state.caps
