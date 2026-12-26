"""Symbols a browser may have no font for are drawn from the fonts the app ships (FR-PWA-002)."""

import flet as ft

from cassim.devices.nspire.menus import SYMBOLS
from cassim.devices.nspire.ui.views import CODE_FONT, FONTS, MATH_FONT, SYMBOL_FONT, label_text


def _fonts(text: ft.Text) -> list[tuple[str | None, object]]:
    return [
        (span.text, span.style.font_family if isinstance(span.style, ft.TextStyle) else None)
        for span in text.spans or []
    ]


def test_each_run_of_a_label_has_the_font_that_draws_it() -> None:
    drawn = _fonts(label_text("a∠b ▶⇒"))
    assert drawn == [
        ("a", None),
        ("∠", MATH_FONT),
        ("b ", None),
        ("▶", SYMBOL_FONT),
        ("⇒", MATH_FONT),
    ]
    assert {MATH_FONT, SYMBOL_FONT, CODE_FONT} == FONTS.keys()


def test_the_palettes_angle_sign_names_its_font() -> None:
    assert "∠" in [item.label for item in SYMBOLS.items]
    assert _fonts(label_text("∠")) == [("∠", MATH_FONT)]
