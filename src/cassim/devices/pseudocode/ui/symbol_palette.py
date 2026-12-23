"""The √π palette: the Unicode symbols and 2D templates the pseudocode accepts, to insert at
the caret of the code editor or the console input (Simon, 2026-11-30).

The symbols are the ones the Pseudocode syntax help page lists. A template such as `√()`
puts the caret inside its brackets.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import flet as ft

from cassim.devices.pseudocode.typing_aids import ALIASES, OPERATORS, TO_SUPERSCRIPT
from cassim.runtime.pseudocode.typing_aid import LATEX_WORDS

SYMBOL_WIDTH = 48
TEMPLATE_WIDTH = 76  # a template's label (√□) needs more room than one symbol


@dataclass(frozen=True, slots=True)
class Symbol:
    text: str  # what is inserted
    name: str  # the tooltip
    caret: int = 0  # how far back from the end of `text` the caret goes (a template's inside)
    label: str = ""  # what the button shows, if not `text`
    # A power's button: this plain text drawn small and raised beside a box. The superscript
    # characters themselves come from whichever font has each (the code font has only ¹²³⁴ⁿ),
    # so as labels they sat at different heights or did not show (Pixel, 2026-12-04).
    raised: str = ""
    separated: bool = False  # a divider before it: it is not quite of its group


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
            # Shown on a box: a superscript alone is too small to read or tap (Pixel 6).
            Symbol("²", "Squared", raised="2"),
            Symbol("³", "Cubed", raised="3"),
            Symbol("⁻¹", "Reciprocal", raised="−1"),
            *(
                Symbol(char, f"Superscript {plain}", raised=plain)
                for char, plain in zip("⁰¹⁴⁵⁶⁷⁸⁹", "01456789", strict=True)
            ),
            Symbol("⁺", "Superscript plus", raised="+"),
            Symbol("⁻", "Superscript minus", raised="−"),
            Symbol("ˣ", "Superscript x", raised="x"),
            Symbol("ⁿ", "Superscript n", raised="n"),
            Symbol("⁽⁾", "Superscript brackets", caret=1, raised="(□)"),
        ),
    ),
    (
        "Constants",
        (
            Symbol("π", "Pi"),
            Symbol("ⅇ", "Euler's number"),
            Symbol("ⅈ", "Imaginary unit"),
            Symbol("∞", "Infinity"),
            # A way to write a number (2ᴇ3 is 2000), not a constant: set apart in the row
            Symbol("ᴇ", "Times ten to the power", label="□ᴇ□", separated=True),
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


def typed_forms(symbol: Symbol) -> list[str]:
    """What can be typed for the symbol and the typing aid turns into it: a digraph (`<-`),
    a LaTeX word (`\\sqrt`), an alias (`@pi`) or a power (`^2`)."""
    text = symbol.text
    if all(char in TO_SUPERSCRIPT.values() for char in text):
        plain = {sup: char for char, sup in TO_SUPERSCRIPT.items()}
        inside = "".join(plain[char] for char in text)
        if inside in {"+", "-"}:
            return []  # only inside a power, as in ^(x+1)
        return ["^(…)" if inside == "()" else f"^{inside}"]
    head = text[0] if symbol.caret else text  # a template: what goes before its brackets
    forms = [typed for typed, made in OPERATORS.items() if made == head]
    forms.extend(sorted((word for word, made in LATEX_WORDS.items() if made == head), key=len))
    forms.extend(alias for alias, made in ALIASES if made == head)
    return forms


def hint(symbol: Symbol) -> str:
    """The tooltip: "Assign (←): <-", or for a template "Square root √(): \\sqrt"."""
    shown = symbol.text if symbol.caret else f"({symbol.text})"
    forms = typed_forms(symbol)
    return f"{symbol.name} {shown}" + (f": {', '.join(forms)}" if forms else "")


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

    def shown(text: str, size: float) -> ft.Text:
        return ft.Text(
            text, size=size, font_family=font_family, font_family_fallback=fallback_fonts
        )

    def face(symbol: Symbol) -> ft.Control:
        if not symbol.raised:
            return shown(symbol.label or symbol.text, 18)
        return ft.Row(
            [
                shown("□", 18),
                # plain characters, small and lifted: the same in every font
                ft.Container(ft.Text(symbol.raised, size=13), padding=ft.Padding.only(bottom=12)),
            ],
            spacing=1,
            tight=True,
            alignment=ft.MainAxisAlignment.CENTER,
        )

    def button(symbol: Symbol) -> ft.Control:
        # Templates are wider, and last in their group, so the symbols keep a grid.
        wide = symbol.caret or len(symbol.label) > 2  # noqa: PLR2004 (a label of boxes)
        return ft.TextButton(
            content=face(symbol),
            tooltip=hint(symbol),
            width=TEMPLATE_WIDTH if wide else SYMBOL_WIDTH,
            height=44,
            on_click=lambda _: on_pick(symbol),
        )

    def buttons(symbols: tuple[Symbol, ...]) -> list[ft.Control]:
        row: list[ft.Control] = []
        for symbol in symbols:
            if symbol.separated:
                row.append(ft.Container(ft.VerticalDivider(width=13, thickness=1), height=28))
            row.append(button(symbol))
        return row

    return ft.Column(
        [
            control
            for title, symbols in SYMBOL_GROUPS
            for control in (
                ft.Text(title, size=12, weight=ft.FontWeight.BOLD),
                ft.Row(
                    buttons(symbols),
                    wrap=True,
                    spacing=2,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            )
        ],
        spacing=4,
        tight=True,
        scroll=ft.ScrollMode.AUTO,
    )
