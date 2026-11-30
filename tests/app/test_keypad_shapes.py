# Requirements traced here: FR-DEV-005
"""The keypad's key shapes, legends and outlines (FR-DEV-005)."""

from dataclasses import replace
from typing import Any

import flet as ft
import pytest

from cassim.app.theme import DARK
from cassim.devices.nspire import keymap
from cassim.devices.nspire.ui.keypad import Keypad, key_corners
from cassim.devices.nspire.ui.layout import KEY_GAP, KEY_H, key_span
from cassim.devices.nspire.ui.state import AppState


def drawn_keys(keypad: Keypad) -> list[tuple[Any, Any]]:
    """Every key piece and the control drawn for it, in order."""
    found = []
    for drawn_row, row in zip(keypad.control.controls, keypad.state.keypad, strict=True):
        found.extend(zip(row, drawn_row.controls, strict=True))  # ty: ignore[unresolved-attribute]
    return found


def unwrap(control: Any) -> Any:
    """The key itself, inside the gesture detector that takes its taps."""
    return control.content if isinstance(control, ft.GestureDetector) else control


def keys_named(keypad: Keypad, name: str) -> list[Any]:
    """The drawn controls of every key piece called `name`, in order."""
    return [(key, unwrap(control)) for key, control in drawn_keys(keypad) if key.name == name]


def texts_of(control: Any) -> list[str]:
    """Every text drawn in `control`, spans joined."""
    found = []
    stack = [control]
    while stack:
        item = stack.pop()
        if isinstance(item, ft.Text):
            found.append(item.value or "".join(span.text or "" for span in item.spans or []))
        for name in ("content", "controls"):
            inner = getattr(item, name, None)
            stack.extend(inner if isinstance(inner, list) else [inner] if inner else [])
    return found


def test_every_row_of_the_letter_block_is_the_same_width():
    for layout in keymap.KEYPADS.values():
        widths = {round(sum(key.width for key in row), 9) for row in layout[-4:]}
        assert len(widths) == 1


def test_space_and_a_symmetric_l_shaped_return_fill_the_corner():
    last = keymap.KEYPAD[-1]
    space, foot = last[-2], last[-1]
    assert (space.name, foot.name, foot.join) == ("space", "return", "up")
    assert space.width + foot.width == pytest.approx(keymap._ALPHA * 3)
    top = keymap.KEYPAD[-2][-1]
    assert (top.name, top.join) == ("return", "down")
    # Simon, 2026-11-14: a symmetric L, the foot as long as the upright is tall (within a pixel)
    upright = key_span(foot.height, KEY_H) + KEY_GAP + key_span(top.height, KEY_H)
    assert key_span(foot.width) == pytest.approx(upright, abs=1)
    assert foot.width > top.width  # still an L: the foot reaches left of the upright
    # the pieces line up at the right edge: both rows end there
    assert sum(k.width for k in keymap.KEYPAD[-2]) == pytest.approx(sum(k.width for k in last))


def test_the_return_pieces_are_drawn_as_one_l_with_the_symbol_in_the_foot():
    state = AppState()
    keypad = Keypad(state, lambda _: None)
    (top_key, top), (foot_key, foot) = keys_named(keypad, "return")
    # the short tab sits at the foot of its row, in a box as tall as the row
    row_height = state.kpx(key_span(keymap._LETTER_H, KEY_H))
    assert top.height == pytest.approx(row_height)
    assert top.alignment == ft.Alignment.BOTTOM_CENTER
    stack = unwrap(top.content)
    assert isinstance(stack, ft.Stack)  # the piece and the seam that fills the gap below it
    piece, seam = stack.controls
    assert piece.height == pytest.approx(state.kpx(key_span(keymap._RETURN_TAB, KEY_H)))
    assert piece.height < row_height / 2  # Simon, 2026-11-14: a small key, not enter
    assert seam.top == piece.height - 1  # overlaps by a pixel, so no hairline shows
    assert seam.height == pytest.approx(state.kpx(KEY_GAP) + 2)
    assert seam.bgcolor == piece.bgcolor
    assert key_corners(top_key, 7) == ft.BorderRadius(7, 7, 0, 0)
    assert key_corners(foot_key, 7) == ft.BorderRadius(7, 0, 7, 7)  # square where they meet
    assert foot.width == pytest.approx(state.kpx(key_span(foot_key.width)))
    assert texts_of(top) == [""]
    assert texts_of(foot) == ["⏎"]  # Simon, 2026-11-14: in the foot, where the arrow points


def test_both_pieces_press_return():
    pressed: list[str] = []
    keypad = Keypad(AppState(), pressed.append)
    (_, top), (_, foot) = [
        (key, control) for key, control in drawn_keys(keypad) if key.name == "return"
    ]
    top.content.on_tap(None)
    foot.on_tap(None)
    assert pressed == ["return", "return"]


def test_no_key_can_take_the_keyboard_focus():
    """Tab from a hardware keyboard must not land on a key, or Enter presses it as well
    (pixel-6-results P2): an ink Container is focusable, a GestureDetector is not."""
    pressed: list[str] = []
    keypad = Keypad(AppState(), pressed.append, on_cassim=lambda: pressed.append("cassim"))
    found = []
    stack: list[Any] = [keypad.control]
    while stack:
        item = stack.pop()
        if isinstance(item, ft.Container):
            assert not item.ink, "an ink key is focusable"
            assert item.on_click is None
        if isinstance(item, ft.GestureDetector):
            found.append(item)
        for name in ("content", "controls"):
            inner = getattr(item, name, None)
            stack.extend(inner if isinstance(inner, list) else [inner] if inner else [])
    assert len(found) > 40


def test_a_key_dims_while_it_is_pressed():
    pressed: list[str] = []
    keypad = Keypad(AppState(), pressed.append)
    ((_, detector),) = [(k, c) for k, c in drawn_keys(keypad) if k.name == "7"]
    detector.on_tap_down(None)
    assert detector.content.opacity == pytest.approx(0.6)
    detector.on_tap_up(None)
    detector.on_tap(None)
    assert detector.content.opacity == 1.0
    assert pressed == ["7"]


def test_the_accent_key_shows_a_letter_and_cycle_icon():
    keypad = Keypad(AppState(), lambda _: None)
    ((key, control),) = keys_named(keypad, "accent")
    (row,) = control.content.controls
    letter, icon = row.controls
    assert letter.value == "é"
    assert icon.icon == ft.Icons.SYNC
    assert key.label == keymap.ACCENT_LABEL
    assert keymap.HANDHELD["accent"].action == "accent"


def test_menu_key_shows_context_menu_legend_and_pending_layer():
    state = AppState()
    keypad = Keypad(state, lambda _: None)
    ((key, control),) = keys_named(keypad, "menu")
    labels, main = control.content.controls
    icon = labels.controls[0]
    assert key.ctrl == "context menu"
    assert control.tooltip == "ctrl: context menu"
    assert main.value == "menu"
    assert len(icon.shapes) == 4
    assert all(shape.paint.color == DARK.ctrl_label_light for shape in icon.shapes)
    assert keymap.HANDHELD["ctrl+menu"].action == "context_menu"

    state.press_keypad("ctrl")
    keypad.refresh()
    ((_, control),) = keys_named(keypad, "menu")
    labels, main = control.content.controls
    assert len(main.shapes) == 4
    assert all(shape.paint.color == DARK.key_colours(key.style)[1] for shape in main.shapes)


def test_doc_legend_changes_with_shift_and_creates_a_problem():
    state = AppState()
    keypad = Keypad(state, state.press_keypad)
    ((_, control),) = keys_named(keypad, "doc")
    labels, main = control.content.controls
    assert [(label.value, label.color) for label in labels.controls] == [
        ("+page", DARK.ctrl_label_light)
    ]
    assert main.value == "doc"

    state.press_keypad("shift")
    keypad.refresh()
    ((_, control),) = keys_named(keypad, "doc")
    labels, main = control.content.controls
    assert [(label.value, label.color) for label in labels.controls] == [
        ("+problem", DARK.shift_label_light)
    ]
    assert main.value == "doc"
    state.press_keypad("doc")
    assert state.pending == ""
    menu = state.screen().menu
    assert menu is not None
    assert menu.title == "Add a Problem"
    state.press_keypad("enter")
    assert state.screen().title == "2.1"


def test_shift_has_an_orange_ring_and_x_y_z_and_enter_have_a_green_ring():
    keypad = Keypad(AppState(), lambda _: None)
    ((_, shift),) = keys_named(keypad, "shift")
    assert shift.border == ft.Border.all(keypad.state.kpx(2), DARK.shift_outline)
    for name in ("x", "y", "z", "enter"):
        ((key, control),) = keys_named(keypad, name)
        assert key.outline
        assert control.border == ft.Border.all(keypad.state.kpx(2), DARK.key_outline)
    for name in "aw":
        ((key, control),) = keys_named(keypad, name)
        assert not key.outline
        assert control.border is None
    for name in "axz":
        ((_, control),) = keys_named(keypad, name)
        (label,) = control.content.controls
        assert label.weight == ft.FontWeight.W_600


def test_key_outlines_follow_theme_colours():
    theme = replace(DARK, shift_outline="#aa5500", key_outline="#116633")
    keypad = Keypad(AppState(), lambda _: None, theme)
    for name, colour in (("shift", theme.shift_outline), ("x", theme.key_outline)):
        ((_, control),) = keys_named(keypad, name)
        assert control.border == ft.Border.all(keypad.state.kpx(2), colour)


@pytest.mark.parametrize(
    ("modifier", "expected"),
    [
        ("plain", "a"),
        ("shift", "A"),
        ("caps", "A"),
        ("shift+caps", "a"),
    ],
)
def test_letter_key_shows_its_effective_case(modifier: str, expected: str) -> None:
    state = AppState()
    if "shift" in modifier:
        state.press_keypad("shift")
    if "caps" in modifier:
        state.caps = True
    keypad = Keypad(state, lambda _: None)
    ((_, control),) = keys_named(keypad, "a")
    assert texts_of(control) == [expected]


def test_a_held_arrow_has_no_tooltip() -> None:
    """By touch a tooltip shows on a long press, which took the press from the key after half
    a second: the arrow stopped repeating (Simon, 2026-11-30). Other keys keep theirs."""
    import flet as ft  # noqa: PLC0415

    from cassim.devices.nspire.ui.keypad import Keypad  # noqa: PLC0415
    from cassim.devices.nspire.ui.state import AppState  # noqa: PLC0415

    keypad = Keypad(AppState(), lambda _: None)
    keypad.on_arrow_hold = lambda *_: None
    keypad.refresh()
    arrows = [
        control
        for key, control in drawn_keys(keypad)
        if key.name in {"left", "right", "up", "down"}
    ]
    assert len(arrows) == 4
    for detector in arrows:  # every key is a GestureDetector (cassim.app.press)
        assert isinstance(detector, ft.GestureDetector)
        assert isinstance(detector.content, ft.Container)
        assert detector.content.tooltip is None  # an arrow that repeats while held
    ((_, menu),) = keys_named(keypad, "menu")
    assert menu.tooltip is not None  # other keys keep theirs
