"""Code in colour: the code font, and a kind of word's colour on a background. The Code view and
Noether's programs share them."""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Callable, Iterable

import flet as ft

from cassim.app.theme import DARK, LIGHT, Theme, contrast
from cassim.device.program_text import Part, Words, brackets, coloured

CODE_FONT = "CASSim Code"
# The code's font: Roboto Mono with the arrows, operators, superscripts and shapes it lacks,
# which the build copies in from Noto (`tools.publish.add_code_font`). The text field ignores
# a fallback font list and the code in colour under it does not, so a symbol from a fallback
# font gave the two different widths and heights, and the caret and selection drifted from
# the code they belong to (Simon, 2026-12-20). From one font both lay out alike.
CODE_FONT_FILE = "fonts/cassim-code.ttf"  # in a published build
CODE_FONT_SOURCE = "fonts/RobotoMono-Regular.ttf"  # what it is made from; run from source
LINE_HEIGHT = 1.4  # of the text's size
BRACKET_ROOM = 0.6  # of the text's size, for each bracket beside a program's blocks
CHARACTER = 0.6  # of the text's size: how wide each is in the code's font
CARET = "|"  # drawn in the middle of a character's width
FEWEST_BRACKETS = 3  # there is always room for these, so the text seldom moves across
CARET_DELAY = 0.05  # s: the cursor after new text for a box, once the text has arrived
READABLE = 4.5  # the least contrast of small text with what is behind it


def keep_cursor(_: object) -> None:
    """The `on_selection_change` of every box whose cursor the app places and that has no other.
    There is nothing to do, but without one Flet puts the cursor back at the last place the app
    gave it whenever the box is drawn again, in the middle of what was typed since."""


async def caret_after_text(box: ft.TextField, at: int, still: Callable[[], bool]) -> None:
    """Put a text box's cursor at `at` once the new text it was given has arrived, if that is
    `still` its text. The browser puts the cursor at the end when the text comes, after any cursor
    sent with it, so the text goes first, with no cursor (Simon, 2026-12-20 and 2026-12-29)."""
    await asyncio.sleep(CARET_DELAY)
    if still():
        box.selection = ft.TextSelection(base_offset=at, extent_offset=at)
        with contextlib.suppress(RuntimeError):  # not on the page any more
            box.update()


def caret_over(line: str, at: int, theme: Theme, size: float, left: float) -> ft.Control:
    """The cursor at place `at` of a line of code, to go over the line drawn from `left`: for a
    page typed with a device's own keys, whose text box shows none. It is a line of the same
    length, so that it wraps in the same places, with all but the cursor clear."""
    clear = ft.TextStyle(color=ft.Colors.TRANSPARENT)
    spans = [
        ft.TextSpan(line[:at], clear),
        ft.TextSpan(CARET, ft.TextStyle(color=theme.screen_accent, weight=ft.FontWeight.BOLD)),
        ft.TextSpan(line[at + 1 :], clear),
    ]
    half = size * CHARACTER / 2  # back to between two characters
    return ft.Container(
        ft.Text(spans=spans, style=code_style(size)),
        padding=ft.Padding.only(left=max(left - half, 0)),
        margin=ft.Margin.only(right=half),
    )


def code_colours(text: str, language: str) -> list[list[tuple[str, str]]]:
    """Python or pseudocode cut into runs by kind, a list for each line. Its reader is loaded only
    when there is some to colour: every app has this module, and most documents have no code."""
    from cassim.runtime.pseudocode.colouring import colour  # noqa: PLC0415

    return [list(line) for line in colour(text, language)]


def kind_colour(theme: Theme, kind: str) -> str:
    """The theme's colour for a kind of word, or for plain text."""
    return {
        "keyword": theme.code_keyword,
        "definition": theme.code_definition,
        "function": theme.code_function,
        "number": theme.code_number,
        "string": theme.code_string,
        "comment": theme.code_comment,
        "operator": theme.code_operator,
        # the brackets beside a program's blocks, by how many blocks they are in
        "block0": theme.code_operator,
        "block1": theme.code_number,
        "block2": theme.code_function,
    }.get(kind, theme.panel_text)


def colour_on_screen(theme: Theme, kind: str) -> str:
    """The same on a device's screen, which can be light in a dark theme: then the other
    theme's colour, so that it can be read."""
    if kind in ("", "plain"):
        return theme.screen_text
    choices = [kind_colour(each, kind) for each in (theme, LIGHT, DARK)]
    readable = (each for each in choices if contrast(each, theme.screen) >= READABLE)
    return next(readable, theme.screen_text)


def screen_spans(runs: Iterable[tuple[str, str]], theme: Theme) -> list[ft.TextSpan]:
    return [ft.TextSpan(text, ft.TextStyle(color=colour_on_screen(theme, k))) for text, k in runs]


def code_style(size: float) -> ft.TextStyle:
    """Code's text. A line is a whole number of pixels high, so that lines drawn one by one and
    a text box with them all stay level."""
    height = round(size * LINE_HEIGHT) / size
    return ft.TextStyle(font_family=CODE_FONT, size=size, height=height, letter_spacing=0)


class ProgramLines:
    """A program in colour, a control for each line, with brackets to the left of its blocks in
    every language (Simon, 2026-12-29). A line that has not changed keeps its control, so little
    is sent as one types."""

    def __init__(self, own: Words | None = None) -> None:
        self.own = own  # the calculator's own language; TI-Basic if not given
        self.controls: list[ft.Control] = []
        self.left = 0.0  # where the text starts
        self._keys: list[tuple[object, ...]] = []

    def draw(
        self, text: str, theme: Theme, size: float, *, before: float = 0.0, language: str = ""
    ) -> None:
        """`before` is room to leave at the left, for line numbers. `language` is "python" or
        "pseudocode", or empty for the calculator's own."""
        lines = text.split("\n")
        words: list[tuple[tuple[str, str], ...]]
        found = brackets(text, language, self.own)
        if language:
            words = [tuple(line) for line in code_colours(text, language)]
        else:
            words = [coloured(line, self.own) for line in lines]
        most = max((level + 1 for line in found for level, _ in line), default=0)
        self.left = before + size * BRACKET_ROOM * max(most, FEWEST_BRACKETS)
        old = dict(enumerate(zip(self._keys, self.controls, strict=True)))
        self._keys, self.controls = [], []
        for number, (line, parts) in enumerate(zip(words, found, strict=True)):
            key = (line, tuple(parts), theme, size, before, self.left)
            kept = old.get(number)
            self._keys.append(key)
            if kept is not None and kept[0] == key:
                self.controls.append(kept[1])
            else:
                self.controls.append(self._line(line, parts, theme, size, before))

    def _line(
        self,
        line: tuple[tuple[str, str], ...],
        parts: list[tuple[int, Part]],
        theme: Theme,
        size: float,
        before: float,
    ) -> ft.Control:
        words = ft.Text(spans=screen_spans(line or [(" ", "plain")], theme), style=code_style(size))
        layers: list[ft.Control] = [ft.Container(words, padding=ft.Padding.only(left=self.left))]
        for level, part in parts:
            edge = ft.BorderSide(1.5, colour_on_screen(theme, f"block{level % 3}"))
            middle = round(size * LINE_HEIGHT) / 2
            layers.append(
                ft.Container(
                    left=before + size * BRACKET_ROOM * level,
                    width=size * BRACKET_ROOM * 0.6,
                    top=middle if part == "first" else 0,
                    bottom=middle if part == "last" else 0,
                    border=ft.Border(
                        left=edge,
                        top=edge if part == "first" else ft.BorderSide.none(),
                        bottom=edge if part == "last" else ft.BorderSide.none(),
                    ),
                )
            )
        return ft.Stack(layers)
