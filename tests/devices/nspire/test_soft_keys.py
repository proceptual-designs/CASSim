# Requirements traced here: FR-DEV-004
"""Computer view on a phone or tablet: a tap where typing goes opens the on-screen keyboard (a
hidden text box takes the focus), and what is typed there reaches the calculator."""

from types import SimpleNamespace
from typing import Any

from tests.devices.nspire.test_splitter_drag import handheld_app

from cassim.devices.nspire.pages.calculator import calculator_on
from cassim.devices.nspire.ui import soft_keys
from cassim.devices.nspire.ui.state import Mode


def touch_app(*, touch: bool) -> Any:
    app, page = handheld_app(1000, 700)
    shell: Any = app.shell
    shell.bridge = SimpleNamespace(
        installable=False,
        can_fullscreen=True,
        standalone=False,
        in_fullscreen=False,
        installed=False,
        touch=touch,
        safe_area=(0, 0, 0, 0),
        offline_state="ready",
        offline_message="Ready for offline use.",
        offline_retry=False,
        update_ready=False,
    )
    app.state.mode = Mode.COMPUTER
    app.arrange()
    page.tasks.clear()
    return app, page


def test_a_tap_in_the_entry_line_opens_the_keyboard_on_a_touch_screen() -> None:
    app, page = touch_app(touch=True)
    app.act("place", ":0")
    assert len(page.tasks) >= 1
    assert any("focus" in task.__qualname__ for task in page.tasks)
    for task in page.tasks:
        task.close()


def test_no_keyboard_with_a_mouse_or_in_handheld() -> None:
    app, page = touch_app(touch=False)
    app.offer_keyboard("place")
    assert not page.tasks
    app, page = touch_app(touch=True)
    app.state.mode = Mode.HANDHELD
    app.offer_keyboard("place")
    assert not page.tasks
    app.state.mode = Mode.COMPUTER
    app.offer_keyboard("enter")  # not a tap where typing goes
    assert not page.tasks


def report(app: Any, value: str) -> None:
    app.on_sink(SimpleNamespace(data=value))


def test_what_is_typed_reaches_the_entry_line() -> None:
    app, page = touch_app(touch=True)
    start = app.sink.value
    report(app, start + "1+2")
    calculator = calculator_on(app.state.document.current)
    assert calculator.editor.linear() == "1+2"
    report(app, start + "1+")  # Backspace
    assert calculator.editor.linear() == "1+"
    report(app, start + "1+3")
    report(app, start + "1+3\n")  # Enter
    assert calculator.history[-1].result.text == "4"
    for _ in range(3):  # an answer's place in the box is not the entry line's
        report(app, start + "1+3\n5")
    assert calculator.editor.linear() == "5"
    for task in page.tasks:
        task.close()


def test_a_key_typed_before_the_box_was_reset_counts_once() -> None:
    """7*6 gave 462, 77*6, on a busy computer (2026-12-27)."""
    app, page = touch_app(touch=True)
    app.sink_focused = True
    calculator = calculator_on(app.state.document.current)
    old = app.sink.value
    report(app, old + "7")
    app.state.held = 0.0
    import asyncio  # noqa: PLC0415

    left = SimpleNamespace(key="Arrow Left", shift=False, ctrl=False, alt=False, meta=False)
    asyncio.run(app.on_key(left))  # moves the page's cursor, and starts the box again
    app.arrow_event = None
    assert app.sink.value != old
    report(app, old + "7*")  # the browser has not had the new text yet
    report(app, old + "7*6")
    assert calculator.editor.linear() == "*67"
    for task in page.tasks:
        task.close()


def test_hardware_keys_are_not_typed_twice_while_the_box_has_focus() -> None:
    app, _ = touch_app(touch=True)
    app.sink_focused = True
    event = SimpleNamespace(key="7", shift=False, ctrl=False, alt=False, meta=False)
    import asyncio  # noqa: PLC0415

    asyncio.run(app.on_key(event))
    assert calculator_on(app.state.document.current).editor.linear() == ""


def test_physical_escape_cancels_pending_keypad_modifiers() -> None:
    """FR-DEV-001: physical Escape cancels keypad Ctrl or Shift and closes the open menu."""
    app, page = touch_app(touch=True)
    import asyncio  # noqa: PLC0415

    for modifier in ("ctrl", "shift"):
        app.state.key_event("F2")
        app.state.press_keypad(modifier)
        assert app.state.pending == modifier
        asyncio.run(
            app.on_key(
                SimpleNamespace(key="Escape", shift=False, ctrl=False, alt=False, meta=False)
            )
        )
        assert app.state.pending == ""
        assert app.state.screen().menu is None
    for task in page.tasks:
        task.close()


def test_physical_escape_cancels_pending_keypad_modifier_while_busy() -> None:
    app, page = touch_app(touch=True)
    app.starting = True
    app.state.press_keypad("shift")
    import asyncio  # noqa: PLC0415

    asyncio.run(
        app.on_key(SimpleNamespace(key="Escape", shift=False, ctrl=False, alt=False, meta=False))
    )
    assert app.state.pending == ""
    for task in page.tasks:
        task.close()


def test_the_hidden_box_is_in_the_toolbar_only_for_the_on_screen_keyboard() -> None:
    """Elsewhere Tab could focus it, and Enter then went to the box (pixel-6-results P2)."""
    app, _ = touch_app(touch=True)
    app.refresh()
    assert app.sink_box in app.toolbar.controls
    app, _ = touch_app(touch=False)
    app.refresh()
    assert app.sink_box not in app.toolbar.controls


def test_keys_reach_the_calculator_when_the_box_is_not_in_use() -> None:
    """A stale focus flag (the box left the toolbar while focused) must not swallow keys."""
    app, _ = touch_app(touch=False)
    app.sink_focused = True
    event = SimpleNamespace(key="7", shift=False, ctrl=False, alt=False, meta=False)
    import asyncio  # noqa: PLC0415

    asyncio.run(app.on_key(event))
    assert calculator_on(app.state.document.current).editor.linear() == "7"


def test_the_hidden_box_says_where_its_cursor_is() -> None:
    """Else Flet moves it back to its last reset at each redraw, and letters typed fast went among
    those before them (FR-NOTE-001; found 2026-12-29)."""
    _, sink = soft_keys.box(lambda _: None, lambda _: None)
    assert sink.on_selection_change is not None
