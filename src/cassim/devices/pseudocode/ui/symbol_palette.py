"""The √π palette: the Unicode symbols and 2D templates the pseudocode accepts, to insert at
the caret of the code editor or the console input (Simon, 2026-11-30).

The symbols are the ones the Pseudocode syntax help page lists. A template such as `√()`
puts the caret inside its brackets.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import flet as ft


@dataclass(frozen=True, slots=True)
class Symbol:
    text: str  # what is inserted
    name: str  # the tooltip
    caret: int = 0  # how far back from the end of `text` the caret goes (a template's inside)
    label: str = ""  # what the button shows, if not `text`


SYMBOL_GROUPS: tuple[tuple[str, tuple[Symbol, ...]], ...] = (
    (
        "Assign and compare",
        (
            Symbol("←", "Assign"),
            Symbol("≠", "Not equal"),
            Symbol("≤", "Less or equal"),
            Symbol("≥", "Greater or equal"),
        ),
    ),
    (
        "Operators",
        (
            Symbol("×", "Multiply"),
            Symbol("÷", "Divide"),
            Symbol("√()", "Square root", caret=1, label="√□"),
            Symbol("||", "Absolute value", caret=1, label="|□|"),
        ),
    ),
    (
        "Powers",
        (
            Symbol("²", "Squared"),
            Symbol("³", "Cubed"),
            Symbol("⁻¹", "Reciprocal"),
            *(
                Symbol(char, f"Superscript {plain}")
                for char, plain in zip("⁰¹⁴⁵⁶⁷⁸⁹", "01456789", strict=True)
            ),
            Symbol("⁺", "Superscript plus"),
            Symbol("⁻", "Superscript minus"),
            Symbol("⁽⁾", "Superscript brackets", caret=1, label="⁽□⁾"),
            Symbol("ˣ", "Superscript x"),
            Symbol("ⁿ", "Superscript n"),
        ),
    ),
    (
        "Constants",
        (
            Symbol("π", "Pi"),
            Symbol("ⅇ", "Euler's number"),
            Symbol("∞", "Infinity"),
            Symbol("ᴇ", "Times ten to the power"),
        ),
    ),
    (
        "Logic",
        (
            Symbol("∧", "And"),
            Symbol("∨", "Or"),
            Symbol("¬", "Not"),
        ),
    ),
)


def insert_at(text: str, start: int, end: int, symbol: Symbol) -> tuple[str, int]:
    """`text` with the selection [start, end) replaced by the symbol, and the new caret."""
    start, end = sorted((max(0, min(len(text), start)), max(0, min(len(text), end))))
    inserted = text[:start] + symbol.text + text[end:]
    return inserted, start + len(symbol.text) - symbol.caret


def palette(
    on_pick: Callable[[Symbol], None],
    font_family: str,
    fallback_fonts: list[str],
) -> ft.Column:
    """The palette's groups of buttons, each inserting its symbol through `on_pick`."""

    def button(symbol: Symbol) -> ft.Control:
        return ft.TextButton(
            content=ft.Text(
                symbol.label or symbol.text,
                size=18,
                font_family=font_family,
                font_family_fallback=fallback_fonts,
            ),
            tooltip=f"{symbol.name} ({symbol.text})",
            width=48,
            height=44,
            on_click=lambda _: on_pick(symbol),
        )

    return ft.Column(
        [
            control
            for title, symbols in SYMBOL_GROUPS
            for control in (
                ft.Text(title, size=12, weight=ft.FontWeight.BOLD),
                ft.Row([button(symbol) for symbol in symbols], wrap=True, spacing=2),
            )
        ],
        spacing=4,
        tight=True,
        scroll=ft.ScrollMode.AUTO,
    )
