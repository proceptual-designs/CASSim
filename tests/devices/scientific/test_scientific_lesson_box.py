"""The Scientific app's tutorials on a phone: in Handheld view they are in the shared Tutorials
box that slides over the calculator (SDD-14 section 7, SDD-17 section 3.3), as Noether's and
Cauchy's are.

Requirements: FR-TUT-001, FR-TUT-003, FR-TUT-005, FR-TUT-007.
"""

from __future__ import annotations

import asyncio
from typing import Any

import flet as ft
import pytest
from tests.devices.scientific.test_scientific_ui import FakePage, menu_item, started

from cassim.app import tutorials_panel
from cassim.app.theme import THEMES
from cassim.devices.scientific import keys as k
from cassim.devices.scientific.layouts import LAYOUTS
from cassim.devices.scientific.ui import app as ui

PHONES = {"pixel-412x915": (412, 915), "small-360x800": (360, 800), "iphone-390x844": (390, 844)}


def texts(control: object) -> list[str]:
    """Every word drawn in `control`, in order."""
    found: list[str] = []
    if isinstance(control, ft.Text):
        found.append(str(control.value or "") or "".join(str(s.text) for s in control.spans or []))
    for name in ("content", "controls"):
        child = getattr(control, name, None)
        for item in child if isinstance(child, list) else [child] if child is not None else []:
            if isinstance(item, ft.Control):
                found += texts(item)
    return found


def buttons(control: object) -> dict[str, Any]:
    """The text buttons in `control`, by their words."""
    found: dict[str, Any] = {}
    if isinstance(control, (ft.TextButton, ft.Button)) and isinstance(control.content, str):
        found[control.content] = control
    for name in ("content", "controls"):
        child = getattr(control, name, None)
        for item in child if isinstance(child, list) else [child] if child is not None else []:
            if isinstance(item, ft.Control):
                found |= buttons(item)
    return found


def tap_tab(app: ui.ScientificApp) -> None:
    """A tap on the tucked box's tab."""
    tab = app.lesson_box.tab.content
    assert isinstance(tab, ft.Semantics)
    detector = tab.content
    assert isinstance(detector, ft.GestureDetector)
    assert detector.on_tap is not None
    detector.on_tap(None)  # ty: ignore[too-many-positional-arguments, invalid-argument-type]


def opened(size: tuple[int, int] = (412, 915), lesson: str = "reset", layout: str = "fx82"):
    """A phone in Handheld view with the tutorials on and `lesson` picked."""
    app, shell, page = started(FakePage(*size))
    app.set_layout(layout)
    app.toggle_panel()  # CASSim > Tutorials
    app.lesson_index = [item.id for item in app.lessons].index(lesson)
    app.refresh()
    return app, shell, page


@pytest.mark.parametrize("size", PHONES.values(), ids=PHONES.keys())
@pytest.mark.parametrize("layout", LAYOUTS, ids=lambda layout: layout.id)
def test_the_box_covers_the_display_and_the_top_keys(size: tuple[int, int], layout) -> None:
    """FR-TUT-007: over the calculator, as wide as it, from its top down over the display,
    the keys round the D-pad and one or two rows of keys, until it is tall enough to read a
    step (400 px); the digits, the operators and = stay clear."""
    app, _, page = opened(size, layout=layout.id)
    width, height = size
    assert app.view == "handheld"
    assert app.over
    frame = app.lesson_box
    assert frame.visible
    assert frame.shown
    assert not frame.beside
    drawn = ui.BASE_WIDTH * app.scale
    assert frame.box.width == pytest.approx(min(width - 8, drawn, tutorials_panel.OVER_WIDTH))
    assert frame.box.right == pytest.approx(max(ui.OVER_MARGIN, (width - frame.box.width) / 2))
    assert frame.box.top == ui.BAR_HEIGHT + 2
    s, t = app.scale, app.stretch
    display_foot = (14 + 18 + 6) * s + 112 * s * (1 + (t - 1) / 2)
    assert frame.height == pytest.approx(app.over_cover())
    assert frame.height > display_foot + 60  # the display and the top keys
    assert frame.height < 0.6 * (height - ui.BAR_HEIGHT)
    covered = app.covered_keys()
    rows = app.shown_layout.rows
    first = [cell.id for cell in rows[0] if cell is not None]
    assert set(first) <= covered
    assert frame.height >= ui.READABLE or set(c.id for c in rows[1] if c) <= covered
    digits = {cell.id for row in rows[-4:] for cell in row if cell is not None}
    assert not covered & digits  # the digits, the operators and = stay clear
    assert {"0", "DOT", "EQ"} <= digits
    assert not app.panel.visible  # the panel below is not used
    page.drop_tasks()


def test_the_calculator_keeps_its_size_under_the_box() -> None:
    """FR-TUT-007: the box floats over the calculator, which keeps the whole screen."""
    app, _, page = started(FakePage(412, 915))
    scale, stretch = app.scale, app.stretch
    app.toggle_panel()
    assert (app.scale, app.stretch) == (scale, stretch)
    assert app.body.controls == [app.calculator_box.control]
    page.drop_tasks()


def test_a_key_with_no_lesson_open_tucks_the_box() -> None:
    """FR-TUT-001 (Simon, 2026-12-28): as in a lesson, but not SHIFT alone."""
    app, _, page = opened()
    app.on_key(k.SHIFT)
    assert app.lesson_box.shown
    app.on_key(k.SHIFT)
    app.on_key("7")
    assert not app.lesson_box.shown
    page.drop_tasks()


def test_a_key_tucks_the_box_and_its_tab_brings_it_back() -> None:
    """FR-TUT-001, FR-TUT-003 (SDD-17 section 3.3): during a lesson any key pressed tucks the
    box to its tab, which says the step and the next key; a tap on the tab brings it back. A
    wrong key is refused, and the tab says what to press instead."""
    app, _, page = opened()
    frame = app.lesson_box
    app.start_lesson()
    assert frame.shown  # the student reads the step first
    assert app._target_key() == k.SHIFT
    app.on_key("7")  # not the step's key
    assert not frame.shown
    assert frame.tab.visible
    assert frame.tab.top == ui.BAR_HEIGHT - 4  # over the calculator's title, clear of every key
    assert "Not that key: try" in texts(frame.tab)
    assert "SHIFT" in texts(frame.tab)
    frame.hint_over()
    assert texts(frame.tab)[-3:] == ["1/4", "Next", "SHIFT"]
    tap_tab(app)
    assert frame.shown
    assert not frame.tab.visible
    app.on_key(k.SHIFT)
    assert not frame.shown
    assert texts(frame.tab)[-1] == "9"
    app.on_key("9")  # step 1 done
    assert "Step 1 done · tap for step 2" in texts(frame.tab)
    tap_tab(app)
    assert "Step 2 of 4" in texts(frame.box)
    page.drop_tasks()


def test_a_covered_key_can_be_shown_from_the_box() -> None:
    """FR-TUT-001: SHIFT is under the box, so its Next row offers Show the key, which tucks the
    box; a key in view (a digit) needs no such button."""
    app, _, page = opened()
    frame = app.lesson_box
    app.start_lesson()
    assert k.SHIFT in app.covered_keys()
    shown = buttons(frame.box)
    assert "Show the key" in shown
    shown["Show the key"].on_click(None)
    assert not frame.shown
    tap_tab(app)
    app.on_key(k.SHIFT)
    tap_tab(app)
    assert app._target_key() == "9"
    assert "9" not in app.covered_keys()
    assert "Show the key" not in buttons(frame.box)
    page.drop_tasks()


def test_back_tucks_the_box_then_goes_on() -> None:
    """FR-TUT-007, SDD-15 section 8.5: Back slides the box out to its tab, as in Noether; the
    lesson goes on, and with the box tucked Back is not the app's."""
    app, _, page = opened()
    app.start_lesson()
    assert app.close_topmost()
    assert not app.lesson_box.shown
    assert app.session is not None
    assert app.panel_open
    assert not app.close_topmost()
    page.drop_tasks()


def test_a_lesson_runs_to_the_end_in_handheld_view() -> None:
    """FR-TUT-001 to -003: a whole lesson in the box over the calculator, the box brought back
    at the tab between steps; at the end the tab says the lesson is done, and the box says it
    is complete. End puts the student's calculation back."""
    app, _, page = opened(lesson="fractions")
    frame = app.lesson_box
    for key in ("4", "2"):
        app.on_key(key)
    app.start_lesson()
    session = app.session
    assert session is not None
    while not session.is_complete:
        step = session.step_index
        assert f"Step {step + 1} of {len(session.lesson.steps)}" in texts(frame.box)
        while session.step_index == step and not session.is_complete:
            target = app._target_key()
            assert target is not None
            app.on_layout_key(app._layout_key(target))
            assert not frame.shown
        if not session.is_complete:
            tap_tab(app)
    assert "Lesson done · tap to see" in texts(frame.tab)
    tap_tab(app)
    assert "Lesson complete" in texts(frame.box)
    assert "fractions" in app.completed
    buttons(frame.box)["End"].on_click(None)
    assert app.session is None
    assert app.state.display().text() == "42"
    assert "Start lesson" in buttons(frame.box)
    page.drop_tasks()


def test_show_me_tucks_the_box_as_it_starts(monkeypatch: pytest.MonkeyPatch) -> None:
    """FR-TUT-005: Show me tucks the box as its first key is pressed, so the keys are seen."""
    monkeypatch.setattr(ui, "DEMO_STEP", 0.0)
    monkeypatch.setattr(ui, "DEMO_NEW_STEP", 0.0)
    app, _, page = opened(lesson="prime")
    app.set_tutorial_mode("show")
    app.start_lesson()
    page.drop_tasks()
    assert app.lesson_box.shown
    asyncio.run(app._play())
    page.drop_tasks()
    assert not app.lesson_box.shown
    assert app.state.answer_text() == "2×3×5²×7"


def test_the_box_keeps_the_lessons_choices() -> None:
    """The box offers what the panel does: the topic, the lesson, Guide me, Show me and Test
    me, Show me's speed and Start lesson; during a lesson the choices give way to its name,
    and Test me has Check my answer and End test."""
    app, _, page = opened()
    words = texts(app.lesson_box.box)
    for label in ("Tutorials", "Guide me", "Show me", "Test me"):
        assert label in words
    assert "Start lesson" in buttons(app.lesson_box.box)
    app.set_tutorial_mode("show")
    assert "Speed" in texts(app.lesson_box.box)
    app.set_tutorial_mode("test")
    app.start_lesson()
    assert {"Check my answer", "End test"} <= set(buttons(app.lesson_box.box))
    assert "Your problem" in texts(app.lesson_box.box)
    page.drop_tasks()


def test_the_tutorials_menu_item_hides_and_shows_the_box() -> None:
    """CASSim > Tutorials (the top bar's Tutorials button is the menu's on a phone) turns the
    box off, tab and all, and on again, in view."""
    app, _, page = opened()
    app.start_lesson()
    app.on_key("7")
    assert app.lesson_box.tab.visible
    menu_item(app, "Tutorials").on_click(None)
    assert not app.panel_open
    assert not app.lesson_box.visible
    assert not app.lesson_box.tab.visible
    menu_item(app, "Tutorials").on_click(None)
    assert app.lesson_box.visible
    assert app.lesson_box.shown
    page.drop_tasks()


@pytest.mark.parametrize("name", ["Dark", "Light", "High contrast"])
def test_the_box_is_drawn_in_each_theme(name: str) -> None:
    """The box and its tab take the app's panel colours in every theme, the tab edged in the
    colour of the glowing key."""
    app, _, page = opened()
    app.apply_theme(ui.Appearance(theme_name=name))
    app.start_lesson()
    assert app.theme.background == THEMES[name].background
    skin = app.skin
    assert app.lesson_box.box.bgcolor == skin.panel
    assert app.lesson_box.tab.bgcolor == skin.panel
    tab_border = app.lesson_box.tab.border
    assert isinstance(tab_border, ft.Border)
    assert tab_border.top.color == skin.target
    page.drop_tasks()


def test_tablet_and_computer_views_keep_the_panel() -> None:
    """FR-TUT-007: the box is for Handheld view on a phone or in a narrow window; Tablet view
    (a phone on its side) and a computer keep the panel beside or below the calculator."""
    for size in ((915, 412), (1366, 650)):
        app, _, page = started(FakePage(*size))
        if not app.panel_open:
            app.toggle_panel()
        assert not app.over
        assert not app.lesson_box.visible
        assert app.panel.visible
        page.drop_tasks()


def test_a_narrow_window_has_the_box_over_the_calculator() -> None:
    """FR-TUT-007: Handheld view in a window narrower than 760 px that is not a phone has the
    box over the calculator, as Noether's does: as wide as the calculator and over it."""
    app, _, page = started(FakePage(700, 1000))
    assert not app.phone
    app.set_view("handheld")
    assert app.over
    assert app.lesson_box.visible
    drawn = ui.BASE_WIDTH * app.scale
    box = app.lesson_box.box
    assert box.width == pytest.approx(min(drawn, tutorials_panel.OVER_WIDTH))
    assert box.right == pytest.approx((700 - box.width) / 2)  # centred on the calculator
    assert app.lesson_box.box.top == ui.BAR_HEIGHT + 12
    page.drop_tasks()


@pytest.mark.parametrize("height", [600, 700])
def test_a_resize_across_the_beside_width_moves_the_lessons(height: int) -> None:
    """FR-TUT-007: Handheld view in a short computer window (the scale set by its height),
    resized across 760 px, a size the calculator is only scaled for: narrower, the lessons go
    into the box over the calculator, drawn; wider again, they are back beside it, shown."""
    app, _, page = started(FakePage(780, height))
    app.set_view("handheld")
    if not app.panel_open:
        app.toggle_panel()
    assert not app.over
    assert app.panel in app.body.controls
    page.width = 740
    app.refit()
    assert app.over
    assert app.lesson_box.visible
    assert app.panel not in app.body.controls
    assert app.lesson_box.box.content is not None  # the lesson drawn in the box
    assert not app.panel.visible
    page.width = 780
    app.refit()
    assert not app.over
    assert not app.lesson_box.visible
    assert app.panel in app.body.controls
    assert app.panel.visible
    page.drop_tasks()


RESTORE_FOOT = 6 + 48  # the restore button's top and an icon button's height with its tap target


@pytest.mark.parametrize("size", [(412, 915), (360, 800), (700, 1000)])
def test_the_box_and_its_tab_clear_the_restore_button(size: tuple[int, int]) -> None:
    """FR-TUT-007: with the menu bar hidden, the box over the calculator and its tab start
    below the button that brings the bar back, so neither the tab's Next key nor the box's
    Hide button is under it; the tab stays put from step to step."""
    app, _, page = started(FakePage(*size))
    app.set_view("handheld")
    if not app.panel_open:
        app.toggle_panel()
    app.lesson_index = [item.id for item in app.lessons].index("reset")
    assert app.over
    app.toggle_menu_bar()
    assert app.restore_button.visible
    frame = app.lesson_box
    assert frame.box.top >= RESTORE_FOOT
    assert frame.tab.top >= RESTORE_FOOT
    app.start_lesson()
    first = frame.tab.top
    assert first >= RESTORE_FOOT
    app.on_key(k.SHIFT)
    app.on_key("9")  # step 1 done
    assert frame.tab.visible
    assert frame.tab.top == first
    app.toggle_menu_bar()
    assert not app.restore_button.visible
    assert frame.box.top == ui.BAR_HEIGHT + (2 if app.phone else 12)
    page.drop_tasks()
