"""A dialog drawn on a device's own screen (SDD-15 section 9.6, decision 0047).

`draw` turns a `cassim.device.screen_form.ScreenForm` into the controls a device lays over its
screen in Handheld and Tablet views: a box over the dimmed page with the dialog's title, a row
per box (its label, then the box), the message of a box that will not do, and the buttons. It
is sized to the screen and scrolls inside when its rows do not fit.

The boxes are drawn, not Flutter text fields, so nothing takes the browser's focus and a phone
keeps its own keyboard down: the device's keys type into them. Every tap is an action of the
device's `form` binding (`tap:<n>`, `pick:<value>`, `press:<button>`, `keyboard`, `text:<v>`),
passed to `act`. On a touch screen a small keyboard button turns the focused box into a text
field the system keyboard types into, for whoever wants it; it is off until pressed.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

import flet as ft

from cassim.app.press import pressable
from cassim.device.keys import Binding

if TYPE_CHECKING:
    from collections.abc import Callable

    from cassim.app.theme import Theme
    from cassim.device.screen_form import ScreenForm
    from cassim.device.wizard import Field

FOCUS_KEY = "screen-form-focus"  # the focused row, for `scroll_to`
WIDTH = 300  # the dialog's width, in the device's screen pixels, when the screen has room
EDGE = 6  # the least room left round the dialog
ROW = 24  # a row's height
LABEL = 11  # text sizes
VALUE = 12
TITLE = 13
LIST_ROWS = 6  # options a choice box's open list shows before it scrolls


def focus_key() -> ft.ScrollKey:
    """The key `scroll_to` finds the focused row by (Flet's stubs hide ScrollKey's argument)."""
    return cast("Any", ft.ScrollKey)(value=FOCUS_KEY)


@dataclass(frozen=True)
class Look:
    """How the dialog is drawn: the theme, the screen's scale (`px`), the room it has on the
    screen and whether to offer the system keyboard."""

    theme: Theme
    px: Callable[[float], float]
    room: tuple[float, float]  # the screen's width and height under its title bar
    touch: bool = False


def draw(form: ScreenForm, look: Look, act: Callable[[str], None]) -> tuple[ft.Control, ft.Column]:
    """The dialog over the dimmed screen, and its rows (which scroll to the focused box). Taps
    on the dimmed part do nothing: the dialog is modal, as on the handheld."""
    theme, px = look.theme, look.px
    width = max(px(160), min(px(WIDTH), look.room[0] - 2 * px(EDGE)))
    rows: list[ft.Control] = []
    if form.hint:
        rows.append(ft.Text(form.hint, size=px(LABEL), italic=True, color=theme.title_text))
    for box in form.fields:
        rows.append(_row(form, box, look, act, width))
    body = ft.Column(rows, spacing=px(4), scroll=ft.ScrollMode.AUTO, tight=True)
    parts: list[ft.Control] = [_title(form.title, look), ft.Container(body, expand=True)]
    if form.problems:
        parts.append(ft.Text(form.problems, size=px(LABEL), color=theme.problem_text))
    parts.append(_buttons(form, look, act))
    rows_height = (len(form.fields) + bool(form.hint)) * px(ROW + 4)
    if form.listing:
        rows_height += px(ROW) * LIST_ROWS
    natural = px(TITLE + 14) + rows_height + px(ROW + 16) + (px(28) if form.problems else 0)
    height = min(natural, look.room[1] - 2 * px(EDGE))
    dialog = ft.Container(
        ft.Column(parts, spacing=px(4)),
        width=width,
        height=height,
        bgcolor=theme.title_bar,
        padding=px(6),
        border_radius=px(6),
        border=ft.Border.all(1, theme.key_label),
        shadow=ft.BoxShadow(blur_radius=8, color=ft.Colors.with_opacity(0.5, theme.shadow)),
    )
    outside = ft.GestureDetector(  # not a clickable Container: those take Tab's focus
        content=ft.Container(bgcolor=ft.Colors.with_opacity(0.19, theme.shadow), expand=True),
        on_tap=lambda _: None,
    )
    layer = ft.Stack(
        [
            ft.Container(outside, left=0, top=0, right=0, bottom=0),
            ft.Container(
                ft.GestureDetector(content=dialog, on_tap=lambda _: None),
                alignment=ft.Alignment.CENTER,
                left=0,
                top=0,
                right=0,
                bottom=0,
            ),
        ],
        alignment=ft.Alignment.CENTER,
        expand=True,
    )
    return layer, body


def _title(text: str, look: Look) -> ft.Control:
    theme, px = look.theme, look.px
    return ft.Container(
        ft.Text(text, size=px(TITLE), weight=ft.FontWeight.BOLD, color=theme.accent_text),
        bgcolor=theme.accent,
        padding=ft.Padding.symmetric(horizontal=px(6), vertical=px(2)),
        border_radius=px(4),
    )


def _row(
    form: ScreenForm,
    box: Field,
    look: Look,
    act: Callable[[str], None],
    width: float,
) -> ft.Control:
    """A box's row: its label and the box, or a toggle with its label after it."""
    theme, px = look.theme, look.px
    index = form.fields.index(box)
    focused = form.focus == index
    tap = lambda: act(f"tap:{index}")  # noqa: E731
    if box.toggle:
        mark = "☑" if form.value(box.name) == "1" else "☐"
        content: ft.Control = pressable(
            ft.Container(
                ft.Row(
                    [
                        ft.Text(mark, size=px(VALUE + 2), color=theme.title_text),
                        ft.Text(box.label, size=px(LABEL), color=theme.title_text),
                    ],
                    spacing=px(4),
                ),
                border=_edge(theme, px, focused=focused, light=False),
                border_radius=px(3),
                padding=ft.Padding.symmetric(horizontal=px(3)),
            ),
            tap,
        )
        return ft.Container(content, key=focus_key() if focused else None)
    label_width = (width - px(12)) * 0.42
    label = ft.Container(
        ft.Text(box.label, size=px(LABEL), color=theme.title_text),
        width=label_width,
        alignment=ft.Alignment.CENTER_LEFT,
    )
    field = _box(form, box, look, act, focused=focused)
    row: list[ft.Control] = [ft.Row([label, ft.Container(field, expand=True)], spacing=px(4))]
    if focused and form.listing and box.choices:
        row.append(_options(form, box, look, act, label_width))
    return ft.Container(
        ft.Column(row, spacing=px(2), tight=True), key=focus_key() if focused else None
    )


def _edge(
    theme: Theme, px: Callable[[float], float], *, focused: bool, light: bool = True
) -> ft.Border:
    """A box's or a button's edge: thick in the accent when it has the focus (the accent on a
    light box, the lighter menu accent on the dialog's dark ground)."""
    if not focused:
        return ft.Border.all(1, theme.key_label)
    return ft.Border.all(max(2.0, px(2.5)), theme.accent if light else theme.menu_accent)


def _box(
    form: ScreenForm,
    box: Field,
    look: Look,
    act: Callable[[str], None],
    *,
    focused: bool,
) -> ft.Control:
    theme, px = look.theme, look.px
    index = form.fields.index(box)
    if focused and form.keyboard and not box.choices:
        return _system_box(form, box, look, act)
    if box.choices:
        inside: ft.Control = ft.Row(
            [
                ft.Text(
                    form.choice_label(box),
                    size=px(VALUE),
                    color=theme.screen_text,
                    no_wrap=True,
                    overflow=ft.TextOverflow.ELLIPSIS,
                    expand=True,
                ),
                ft.Text("▾", size=px(VALUE), color=theme.screen_text),
            ],
            spacing=px(2),
        )
    else:
        inside = _text(form, box, look, focused=focused)
    return pressable(
        ft.Container(
            inside,
            height=px(ROW - 4),
            bgcolor=theme.screen,
            border=_edge(theme, px, focused=focused),
            border_radius=px(3),
            padding=ft.Padding.symmetric(horizontal=px(4)),
            alignment=ft.Alignment.CENTER_LEFT,
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
        ),
        lambda: act(f"tap:{index}"),
    )


def _text(form: ScreenForm, box: Field, look: Look, *, focused: bool) -> ft.Control:
    """A text box's value; in the focused box, the cursor (or the text selected)."""
    theme, px = look.theme, look.px
    text = form.value(box.name)

    def words(value: str, **style: object) -> ft.Text:
        return ft.Text(value, size=px(VALUE), color=theme.screen_text, no_wrap=True, **style)  # ty: ignore[invalid-argument-type]

    if not focused:
        return words(text)
    if form.selected and text:
        return ft.Container(words(text), bgcolor=theme.selection)
    cursor = ft.Container(width=max(1.5, px(1.2)), height=px(VALUE + 2), bgcolor=theme.accent)
    before, after = text[: form.cursor], text[form.cursor :]
    return ft.Row([words(before), cursor, words(after)], spacing=0, tight=True)


def _system_box(form: ScreenForm, box: Field, look: Look, act: Callable[[str], None]) -> ft.Control:
    """The focused box as a text field, for the system keyboard (the keyboard button)."""
    px = look.px
    return ft.TextField(
        value=form.value(box.name),
        autofocus=True,
        dense=True,
        text_size=px(VALUE),
        height=px(ROW + 4),
        content_padding=ft.Padding.symmetric(horizontal=px(4)),
        # Straight into the model, with no redraw: a redraw would build the field again and
        # take the keyboard's focus from it at every letter
        on_change=lambda event: form.key(Binding("form", f"text:{event.control.value or ''}")),
        on_submit=lambda _: act("press:OK"),
    )


def _options(
    form: ScreenForm, box: Field, look: Look, act: Callable[[str], None], indent: float
) -> ft.Control:
    """A choice box's open list, under it: a tap picks an option."""
    theme, px = look.theme, look.px
    value = form.value(box.name)
    items: list[ft.Control] = [
        pressable(
            ft.Container(
                ft.Text(
                    label,
                    size=px(VALUE),
                    color=theme.accent_text if choice == value else theme.title_text,
                ),
                bgcolor=theme.accent if choice == value else None,
                padding=ft.Padding.symmetric(horizontal=px(4), vertical=px(1)),
                height=px(ROW - 4),
            ),
            lambda choice=choice: act(f"pick:{choice}"),
        )
        for choice, label in box.choices
    ]
    shown = min(len(items), LIST_ROWS)
    return ft.Container(
        ft.Column(items, spacing=0, scroll=ft.ScrollMode.AUTO),
        height=shown * px(ROW - 4) + px(4),
        margin=ft.Margin.only(left=indent + px(4)),
        bgcolor=theme.screen,
        border=ft.Border.all(1, theme.key_label),
        border_radius=px(3),
        padding=px(2),
    )


def _buttons(form: ScreenForm, look: Look, act: Callable[[str], None]) -> ft.Control:
    """The dialog's buttons at its foot, right-aligned in the device's order; on a touch screen
    a keyboard button at the left."""
    theme, px = look.theme, look.px
    start = len(form.fields)
    buttons: list[ft.Control] = []
    for number, name in enumerate(form.buttons):
        focused = form.focus == start + number
        buttons.append(
            pressable(
                ft.Container(
                    ft.Text(name, size=px(VALUE), color=theme.key_text),
                    bgcolor=theme.key,
                    border=_edge(theme, px, focused=focused, light=False),
                    border_radius=px(4),
                    padding=ft.Padding.symmetric(horizontal=px(10), vertical=px(2)),
                ),
                lambda name=name: act(f"press:{name}"),
            )
        )
    extra: list[ft.Control] = []
    if look.touch and form.box is not None and not form.box.choices and not form.box.toggle:
        extra.append(
            pressable(
                ft.Container(
                    ft.Icon(ft.Icons.KEYBOARD, size=px(14), color=theme.key_text),
                    bgcolor=theme.accent if form.keyboard else theme.key,
                    border_radius=px(4),
                    padding=ft.Padding.symmetric(horizontal=px(6), vertical=px(2)),
                    tooltip="Type with the system keyboard",
                ),
                lambda: act("keyboard"),
            )
        )
    return ft.Row([*extra, ft.Container(expand=True), *buttons], spacing=px(6))
