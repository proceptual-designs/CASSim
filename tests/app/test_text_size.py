# Requirements traced here: NFR-USE-003, FR-RUN-008, FR-THEME-002
"""Text size (SDD-15 section 7.4): one setting in the shared Appearance dialog, kept with the
appearance for every app, 50% to 200% as Noether's Zoom was (up to 150% in the calculators:
Noether, Cauchy and Scientific). Noether zooms everything in
Computer view, and in Handheld and Tablet view its screen's contents and the lesson, while the
screen and the keys keep fitting the window; Cauchy scales Computer view's text; the Scientific
app its Tutorials; Pseudocode its code, line numbers, console and trace table. A Noether zoom
saved before is taken once."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from typing import Any, cast

import flet as ft
import pytest
from tests.app.test_appearance import DialogPage, click, open_dialog, read_from
from tests.app.test_pseudocode_view import DummyShell
from tests.devices.classpad.test_classpad_main import started as classpad_started
from tests.devices.nspire.test_splitter_drag import handheld_app
from tests.devices.scientific.test_scientific_ui import started as scientific_started

from cassim.app.appearance import (
    APPEARANCE_KEY,
    CALCULATOR_CAP_NOTE,
    CALCULATOR_TEXT_SIZE,
    MAX_TEXT_SIZE,
    MIN_TEXT_SIZE,
    TEXT_SIZE_LABEL,
    Appearance,
    CalculatorAppearanceDialog,
    calculator_appearance_dialog,
    load_appearance,
)
from cassim.devices.nspire.ui.state import AppState, Mode
from cassim.devices.nspire.ui.views import system_settings_dialog
from cassim.devices.pseudocode.ui.app import (
    CONSOLE_FONT_SIZE,
    EDITOR_FONT_SIZE,
    ROW_HEIGHT,
    CodeApp,
)


def texts(control: object) -> list[str]:
    """Every string a control tree shows."""
    found: list[str] = []
    if isinstance(control, ft.Text) and isinstance(control.value, str):
        found.append(control.value)
    for name in ("content", "controls", "actions", "title"):
        child = getattr(control, name, None)
        for item in child if isinstance(child, list) else [child] if child is not None else []:
            if isinstance(item, ft.Control):
                found.extend(texts(item))
    return found


# ---- the setting ----------------------------------------------------------------------------


def test_unset_by_default_and_kept_with_the_appearance() -> None:
    assert Appearance().text_size is None
    assert Appearance().text_scale == 1.0
    assert "text_size" not in json.loads(Appearance().dumps())  # nothing chosen: not written
    chosen = Appearance("Light", text_size=1.5)
    loaded = asyncio.run(load_appearance(read_from({APPEARANCE_KEY: chosen.dumps()})))
    assert loaded.appearance == chosen
    assert loaded.appearance.text_scale == 1.5


@pytest.mark.parametrize("bad", [9, 0.1, "big", True, None])
def test_a_size_out_of_range_is_left_out_and_the_theme_kept(bad: object) -> None:
    text = json.dumps({"theme_name": "Light", "theme_overrides": {}, "text_size": bad})
    loaded = asyncio.run(load_appearance(read_from({APPEARANCE_KEY: text})))
    assert (loaded.appearance.theme_name, loaded.appearance.text_size, loaded.error) == (
        "Light",
        None,
        "",
    )


def test_the_dialog_has_text_size_and_previews_it_live() -> None:
    """Sentence case, Noether's range and steps, a percent beside it; the app is drawn again at
    the new size when the slider is let go; Save keeps it, Cancel puts the saved look back."""
    previews: list[Appearance] = []
    dialog, _page, saved = open_dialog(Appearance(text_size=1.25), on_preview=previews.append)
    assert TEXT_SIZE_LABEL == "Text size"
    assert TEXT_SIZE_LABEL in texts(dialog.dialog)
    slider = dialog.size_slider
    assert (slider.min, slider.max, slider.divisions) == (50, 200, 30)
    assert (MIN_TEXT_SIZE, MAX_TEXT_SIZE) == (0.5, 2.0)
    assert slider.value == 125
    assert dialog.size_shown.value == "125%"
    dialog.set_text_size(1.5)
    assert previews[-1].text_size == 1.5
    assert dialog.size_shown.value == "150%"
    click(dialog.save)
    assert saved[-1].text_size == 1.5
    dialog, _page, _saved = open_dialog(Appearance(text_size=1.25), on_preview=previews.append)
    dialog.set_text_size(2.0)
    click(dialog.cancel)
    assert previews[-1].text_size == 1.25  # the saved size again


def test_a_calculators_dialog_goes_to_150_and_keeps_a_larger_stored_size() -> None:
    """Simon, 2026-12-18: the calculators cap Text size at 150%, Pseudocode keeps 200%. A 200%
    chosen elsewhere shows as 150% and is saved unchanged unless the slider is moved."""
    assert CALCULATOR_TEXT_SIZE == 1.5
    page = DialogPage()
    saved: list[Appearance] = []
    dialog = calculator_appearance_dialog(
        cast("ft.Page", page), Appearance(text_size=2.0), saved.append
    )
    assert isinstance(dialog, CalculatorAppearanceDialog)
    slider = dialog.size_slider
    assert (slider.min, slider.max, slider.divisions) == (50, 150, 20)
    assert slider.value == 150
    assert dialog.size_shown.value == "150%"
    assert CALCULATOR_CAP_NOTE in texts(dialog.dialog)
    click(dialog.save)
    assert saved[-1].text_size == 2.0  # not lowered by a save from a calculator
    dialog = calculator_appearance_dialog(
        cast("ft.Page", page), Appearance(text_size=2.0), saved.append
    )
    dialog.set_text_size(1.25)
    click(dialog.save)
    assert saved[-1].text_size == 1.25  # moved here: the new size for every app
    plain, _page, _saved = open_dialog(Appearance(text_size=2.0))
    assert (plain.size_slider.max, plain.size_slider.value) == (200, 200)
    assert CALCULATOR_CAP_NOTE not in texts(plain.dialog)


def test_the_calculator_scale_is_capped() -> None:
    assert Appearance(text_size=2.0).calculator_text_scale == 1.5
    assert Appearance(text_size=1.25).calculator_text_scale == 1.25
    assert Appearance().calculator_text_scale == 1.0


def test_noethers_settings_no_longer_have_zoom() -> None:
    page = DialogPage()
    dialog = system_settings_dialog(cast("ft.Page", page), AppState(), lambda: None)
    assert not any("Zoom" in text for text in texts(dialog))


# ---- each app -------------------------------------------------------------------------------


def test_noether_zooms_at_the_text_size_and_adopts_an_older_zoom_once() -> None:
    app, _ = handheld_app(1200, 800)
    shell: Any = app.shell
    shell.write_global = lambda _key, _text: None
    app.state.system.zoom = 1.25  # Settings > Zoom, saved before it moved
    app.adopt_zoom()
    assert shell.appearance.text_size == 1.25
    app.state.system.zoom = 1.75  # a later zoom does not replace a chosen size
    app.adopt_zoom()
    assert shell.appearance.text_size == 1.25
    app.apply_theme()
    assert app.state.system.zoom == 1.25
    app.apply_theme(Appearance(text_size=1.5))  # a preview
    assert app.state.system.zoom == 1.5
    unset, _ = handheld_app(1200, 800)
    unset.adopt_zoom()  # no zoom saved: nothing chosen for the person
    assert unset.shell.appearance.text_size is None


def test_noether_uses_at_most_150_percent() -> None:
    app, _ = handheld_app(1200, 800)
    shell: Any = app.shell
    shell.write_global = lambda _key, _text: None
    app.apply_theme(Appearance(text_size=2.0))
    assert app.state.system.zoom == 1.5
    cast("Any", app.page).show_dialog = lambda _dialog: None
    app.open_appearance()
    sliders = [c for c in _all(app.typing_dialog) if isinstance(c, ft.Slider)]
    assert [slider.max for slider in sliders] == [150]


def _noether_at(width: float, height: float, size: float) -> Any:
    app, _ = handheld_app(width, height)
    shell: Any = app.shell
    shell.write_global = lambda _key, _text: None
    app.apply_theme(Appearance(text_size=size))
    app.arrange()
    return app


@pytest.mark.parametrize(("width", "height"), [(412, 915), (915, 412)])
def test_noethers_keys_and_screen_keep_their_size_on_a_phone_and_the_text_grows(
    width: int, height: int
) -> None:
    """Simon, Pixel 6, 2026-12-18: at a larger text size the keypad grew past a phone's screen.
    In Handheld and Tablet view the text size now draws the screen's contents larger, in a
    screen of the same size, and the keys keep the size that fits the window."""
    plain, large = _noether_at(width, height, 1.0), _noether_at(width, height, 1.5)
    assert large.state.mode.device
    assert large.pad_box.natural == pytest.approx(plain.pad_box.natural)  # the keys' size
    assert large.state.pad_scale == pytest.approx(plain.state.pad_scale)
    assert large.plan.scale == pytest.approx(plain.plan.scale)  # the screen's drawn size
    assert large.state.scale == pytest.approx(1.5 * plain.state.scale)  # its text, larger
    assert large.state.math_size == pytest.approx(1.5 * plain.state.math_size)
    assert large.view.screen_room()[0] == pytest.approx(320 / 1.5)  # it shows less


def test_noethers_computer_view_still_zooms_everything() -> None:
    app = _noether_at(1200, 800, 1.5)
    app.state.mode = Mode.COMPUTER
    app.arrange()
    assert (app.state.scale, app.state.pad_scale) == (1.5, 1.5)
    assert app.text_zoom == 1.0


def test_noethers_lesson_grows_with_the_text() -> None:
    assert panel_sizes(1.5) == pytest.approx([1.5 * size for size in panel_sizes(1.0)])


def panel_sizes(scale: float) -> list[float]:
    """The sizes of the Tutorials box's title and lesson words at `scale`, before a lesson."""
    from cassim.app import tutorials_panel as panel  # noqa: PLC0415 (only this test)

    app, _ = handheld_app(412, 915)
    shown = app.tutorials.shown
    look = panel.Look(app.theme, "Noether", lambda _t: "", text_scale=scale)
    built = panel.build(shown, app.tutorials.actions, look)
    lesson = panel.lesson_shown(shown)
    assert lesson is not None
    wanted = ("Tutorials", lesson.problem)
    sizes = [t.size for t in _all(built) if isinstance(t, ft.Text) and t.value in wanted and t.size]
    assert len(sizes) == len(wanted)
    return sizes


def test_pseudocode_code_console_and_trace_grow() -> None:
    shell = DummyShell()
    shell.page = SimpleNamespace(width=1200, height=800, padding=0, update=lambda: None)
    shell.appearance = Appearance(text_size=1.5)  # ty: ignore[unresolved-attribute]
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    app.apply_theme()
    assert app.fallback_editor.text_style is not None
    assert app.fallback_editor.text_style.size == EDITOR_FONT_SIZE * 1.5
    numbers = [box.content for box in app.line_number_gutter.controls]  # ty: ignore[unresolved-attribute]
    assert numbers
    assert {number.style.size for number in numbers} == {EDITOR_FONT_SIZE * 1.5}
    assert app.row_height == ROW_HEIGHT * 1.5
    assert app.console.size == CONSOLE_FONT_SIZE * 1.5
    assert app.trace_grid.scale == 1.5
    asyncio.run(app.run_code(SimpleNamespace()))  # ty: ignore[invalid-argument-type]
    sizes = {t.size for t in _all(app.trace) if isinstance(t, ft.Text) and t.value and t.size}
    assert sizes
    assert min(sizes) >= 12 * 1.5 - 0.01
    app.apply_theme(Appearance(text_size=2.0))  # Pseudocode goes on to 200%
    assert app.console.size == CONSOLE_FONT_SIZE * 2.0
    app.apply_theme(Appearance())  # back to 100%
    assert app.fallback_editor.text_style is not None
    assert app.fallback_editor.text_style.size == EDITOR_FONT_SIZE


def _all(control: object) -> list[object]:
    found: list[object] = [control]
    for name in ("content", "controls"):
        child = getattr(control, name, None)
        for item in child if isinstance(child, list) else [child] if child is not None else []:
            found.extend(_all(item))
    return found


def test_scientific_tutorials_grow() -> None:
    app, shell, page = scientific_started()
    assert app.ts(12) == 12
    app.apply_theme(Appearance(text_size=1.5))
    assert app.ts(12) == 18
    sizes = [t.size for t in _all(app.panel) if isinstance(t, ft.Text) and t.size]
    assert sizes
    assert min(sizes) >= 11 * 1.5
    app.apply_theme(Appearance(text_size=2.0))  # up to 150% in a calculator
    assert app.ts(12) == 18
    assert isinstance(app.open_appearance(), CalculatorAppearanceDialog)
    app.apply_theme(shell.appearance)
    assert app.ts(12) == 12
    page.drop_tasks()


def test_cauchy_computer_views_text_grows() -> None:
    app = classpad_started()
    assert app.view == "computer"
    words = next(iter(app.status_words.values()))
    assert words.size == 13
    app.apply_theme(Appearance(text_size=1.5))
    assert words.size == 13 * 1.5
    assert app.entry.text_size == 16 * 1.5
    app.apply_theme(Appearance(text_size=2.0))  # up to 150% in a calculator
    assert words.size == 13 * 1.5
    assert isinstance(app.open_appearance(), CalculatorAppearanceDialog)
    app.set_view("handheld", chosen=True)  # the device fitted to the window keeps its scale
    assert words.size == app.plan.px(11)
