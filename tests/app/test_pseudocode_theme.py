# Requirements traced here: FR-THEME-001, FR-THEME-002
"""Pseudocode & Python follows the chosen theme everywhere (SDD-15 section 7.2): its toolbar,
the Pseudocode | Python switch, the trace layout button and the run controls are drawn in the
theme's panel colours, as Cauchy's entry row is, in every preset and after a live switch. In
the Light theme they were in the calculator keys' dark colours (Simon, 2026-12-18)."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import flet as ft
import pytest
from tests.app.test_pseudocode_view import DummyShell

from cassim.app.appearance import Appearance
from cassim.app.theme import THEME_NAMES, THEMES, Theme, contrast
from cassim.devices.pseudocode.ui.app import CodeApp


def walk(control: object) -> list[object]:
    found: list[object] = [control]
    for name in ("content", "controls", "title_controls"):
        child = getattr(control, name, None)
        for item in child if isinstance(child, list) else [child] if child is not None else []:
            found.extend(walk(item))
    return found


def buttons(app: CodeApp) -> list[ft.Button | ft.SegmentedButton]:
    shown = [
        c
        for c in walk(app.root) + walk(app.toolbar) + walk(app.trace_controls)
        if isinstance(c, ft.Button | ft.SegmentedButton)
    ]
    return list({id(c): c for c in shown}.values())


def colours(style: ft.ButtonStyle | None) -> set[str]:
    assert style is not None
    found: set[str] = set()
    for value in (style.bgcolor, style.color):
        values = value.values() if isinstance(value, dict) else [value]
        found.update(str(v) for v in values if v is not None)
    if style.side is not None and not isinstance(style.side, dict):
        found.add(str(style.side.color))
    return found


def allowed(theme: Theme) -> set[str]:
    return {
        theme.accent,
        theme.accent_text,
        theme.ctrl_on,
        theme.ctrl_on_text,
        theme.panel_text,
        theme.chip_edge,
        theme.menu_disabled,
        str(ft.Colors.TRANSPARENT),
    }


def app_in(name: str) -> CodeApp:
    shell = DummyShell()
    shell.page = SimpleNamespace(width=1200, height=800, padding=0, update=lambda: None)
    shell.appearance = Appearance(name)  # ty: ignore[missing-attribute]
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    app.page.controls = []
    app.arrange()
    return app


def check(app: CodeApp, theme: Theme) -> None:
    found = buttons(app)
    names = {str(getattr(b, "content", "")) for b in found}
    assert {"√π", "Run", "First", "Step"} <= names
    assert app.mode_button in found
    assert app.trace_layout in found
    for button in found:
        assert colours(button.style) <= allowed(theme), (button, theme)
    if theme.key not in allowed(theme):  # Light's keys are dark: never a code button
        assert all(theme.key not in colours(b.style) for b in found)
    for pane in (app.editor_pane, app.console_pane, app.items_pane, app.trace_pane):
        border = pane.container.border
        assert isinstance(border, ft.Border)
        assert border.top.color == theme.chip_edge
    assert app.line_band.bgcolor == theme.line_highlight


@pytest.mark.parametrize("name", THEME_NAMES)
def test_every_button_is_in_the_themes_colours(name: str) -> None:
    app = app_in(name)
    app.apply_theme()
    check(app, THEMES[name])


def test_a_live_switch_restyles_every_button() -> None:
    app = app_in("Dark")
    app.apply_theme()
    asyncio.run(app.run_code(SimpleNamespace()))  # ty: ignore[invalid-argument-type]
    for name in ("Light", "High contrast", "Dark"):
        app.apply_theme(Appearance(name))  # the dialog's preview, then Save
        check(app, THEMES[name])
        assert app.trace_grid.edge == THEMES[name].chip_edge
    light = THEMES["Light"]
    app.apply_theme(Appearance("Light"))
    run = app.run_button.style
    assert run is not None
    assert isinstance(run.bgcolor, dict)
    assert run.bgcolor[ft.ControlState.DEFAULT] == light.ctrl_on  # Run is the filled one


def test_the_light_theme_has_a_light_code_background() -> None:
    assert THEMES["Light"].code_background == "#ffffff"
    assert THEMES["Dark"].code_background == "#282a36"


@pytest.mark.parametrize("name", THEME_NAMES)
def test_the_code_is_drawn_in_colour_under_a_clear_field(name: str) -> None:
    """Syntax colouring (Simon, 2026-12-19): the field's own text is clear, and under it the
    code is drawn in the theme's code colours, again when the language changes."""
    app = app_in(name)
    theme = THEMES[name]
    assert app.fallback_editor.text_style is not None
    assert app.fallback_editor.text_style.color == ft.Colors.TRANSPARENT
    app.fallback_editor.value = 'print "hi" // note'
    app.refresh_line_numbers()
    coloured = {span.text: span.style.color for span in app.code_colours.spans or [] if span.style}
    assert coloured["print"] == theme.code_keyword
    assert coloured['"hi"'] == theme.code_string
    assert coloured["// note"] == theme.code_comment
    app.language = "python"
    app.fallback_editor.value = "def f(x):\n    return 2"
    app.refresh_line_numbers()
    coloured = {span.text: span.style.color for span in app.code_colours.spans or [] if span.style}
    assert coloured["def"] == theme.code_keyword
    assert coloured["f"] == theme.code_function
    assert coloured["2"] == theme.code_number


@pytest.mark.parametrize("name", THEME_NAMES)
def test_the_code_colours_are_readable(name: str) -> None:
    """Each kind of word shows on the page and on the trace's line band (4.5:1)."""
    theme = THEMES[name]
    for field in ("code_keyword", "code_definition", "code_function", "code_number", "code_string",
                  "code_comment", "code_operator", "panel_text"):  # fmt: skip
        for ground in (theme.background, theme.line_highlight):
            assert contrast(getattr(theme, field), ground) >= 4.5, (field, ground)


def test_lights_code_colours_read_as_firmly_as_plain_text() -> None:
    """Simon, 2026-12-20: in Light the colours were faint beside the black text (5.5 to 7:1);
    now 8.5:1 or more, comments 7:1."""
    theme = THEMES["Light"]
    for field in ("code_keyword", "code_definition", "code_function", "code_number", "code_string",
                  "code_operator"):  # fmt: skip
        assert contrast(getattr(theme, field), theme.background) >= 8.5, field
    assert contrast(theme.code_comment, theme.background) >= 7
