"""A dialog drawn on a device's own screen (SDD-15 section 9.6, decision 0047).

`draw` turns a `cassim.device.screen_form.ScreenForm` into the controls a device lays over its
screen in Handheld and Tablet views: a box over the dimmed page with the dialog's title, a row
per box (its label, then the box), the message of a box that will not do, and the buttons.

The boxes are drawn, not Flutter text fields, so nothing takes the browser's focus and a phone
keeps its own keyboard down: the device's keys type into them. Every tap is an action of the
device's `form` binding (`tap:<n>`, `pick:<value>`, `press:<button>`, `keyboard`, `text:<v>`),
passed to `act`. A small keyboard button at the foot turns the focused text box into a text
field the system keyboard types into, for whoever wants it; it is off until pressed, and greyed
while the focus is not in a text box.

Every part has a fixed height (`measure`), so the dialog is as tall as its rows and no taller,
and when the rows do not fit the screen they scroll by CASSim's own arithmetic: the rows move
inside a clipped window, a scroll bar at the right with ▲ and ▼ shows where they are and steps
them (as the handheld's does), and a drag or the mouse wheel moves them too. Nothing is scrolled
by Flutter, so a redraw (every key) keeps the place, which `FormScroll` holds between redraws.

A choice box's open list is drawn over the rows below it, never pushing them down, or above the
box when there is no room below; it scrolls when it is long (Simon, 2026-12-05).
"""

from __future__ import annotations

import contextlib
from dataclasses import dataclass
from typing import TYPE_CHECKING

import flet as ft

from cassim.app.cassim_menu import MARK_FONTS
from cassim.app.press import pressable
from cassim.device.keys import Binding
from cassim.device.screen_form import OK as OK_LABEL

if TYPE_CHECKING:
    from collections.abc import Callable

    from cassim.app.theme import Theme
    from cassim.device.screen_form import ScreenForm
    from cassim.device.wizard import Field

# Sizes in the device's screen pixels (`Look.px` scales them)
WIDTH = 300  # the dialog's width when the screen has room
EDGE = 6  # the least room left round the dialog
PAD = 6  # inside the dialog's edge
SPACE = 4  # between the title, the rows, the message and the buttons
ROW = 24  # a row's height (two lines of label: `ROW_TWO`)
ROW_GAP = 4  # between rows
LINE = 15  # a line of label-sized text
ROW_TWO = 2 * LINE  # a row whose label takes two lines
BOX = ROW - 4  # a box's height, and an option's in an open list
BUTTON = ROW  # the buttons' row
TITLE_H = 21
BAR = 14  # the scroll bar's width, and its arrows' height
BAR_GAP = 3  # between the rows and the scroll bar
LABEL = 11  # text sizes
VALUE = 12
TITLE = 13
LIST_ROWS = 6  # options an open list shows before it scrolls
LABEL_SHARE = 0.42  # of a row's width, for its label
GLYPH = 0.55  # a character's width, as a share of its text size (for wrapping labels)
BORDER = 1  # the dialog's edge, in window pixels (not scaled)


def choice_style(*labels: str) -> ft.TextStyle | None:
    """For a choice that is a sign (≡, ⇒): left to Flutter, it asks for a font the site does not
    ship. Words keep the app's font, which a style with these would change."""
    if all(label.isascii() for label in labels):
        return None
    return ft.TextStyle(font_family_fallback=[*MARK_FONTS, "Math", "CASSim Math"])


@dataclass
class FormScroll:
    """Where a dialog's rows are scrolled to, in window pixels, kept by the device between
    redraws; and the dialog and focus it was last drawn for, so the rows follow the focus only
    when it moves."""

    offset: float = 0.0
    form: int = 0
    focus: int = -1


@dataclass(frozen=True)
class Look:
    """How the dialog is drawn: the theme, the screen's scale (`px`), the room it has on the
    screen (the screen's width and height under its title bar), and whether fingers are used:
    only then is the keyboard button drawn (Simon, 2026-12-05: not on a computer); and what a
    lesson points at (`glow`: a box's name or a button's), ringed in the lesson's colour as its
    keys are (the ClassPad's lessons; the Nspire's ring nothing in a dialog)."""

    theme: Theme
    px: Callable[[float], float]
    room: tuple[float, float]
    touch: bool = True
    glow: str = ""
    # The Nspire's look (emulator run 9, R9-I1, R9-I7, R9-I10): the title on the dialog's own
    # ground with no band, the labels muted and against their boxes, a ▸ beside each text box
    # for its variables, and a dialog whose rows do not fit filling the whole screen
    plain: bool = False


def _lines(text: str, width: float, size: float) -> int:
    """How many lines `text` takes at `size` in `width` (an estimate, on the safe side)."""
    per_line = max(1, int(width / (size * GLYPH)))
    return sum(max(1, -(-len(part) // per_line)) for part in text.split("\n"))


@dataclass(frozen=True)
class Measure:
    """The dialog's sizes, in window pixels: every part has a fixed height, so these are what
    is drawn. `tops` are the rows' tops within the rows (the hint is the first row when there
    is one); `view` is how much of the rows shows, less than `content` when they scroll."""

    width: float
    label: float  # a label's width
    rows: tuple[float, ...]  # each row's height
    tops: tuple[float, ...]
    content: float  # the rows' height
    view: float  # the window the rows show in
    problems: float  # the message's height (0 for none)
    height: float  # the dialog's
    rows_top: float  # from the dialog's top to the rows' window
    hint: bool  # the first row is the hint

    @property
    def scrolls(self) -> bool:
        return self.content > self.view + 0.5

    @property
    def most(self) -> float:
        """The furthest the rows scroll."""
        return max(0.0, self.content - self.view)

    def row_of(self, box: int) -> int:
        return box + (1 if self.hint else 0)

    def follow(self, box: int, offset: float) -> float:
        """The offset that shows box `box`'s row whole, moving as little as it can."""
        row = self.row_of(box)
        top, bottom = self.tops[row], self.tops[row] + self.rows[row]
        offset = min(offset, top)
        offset = max(offset, bottom - self.view)
        return max(0.0, min(self.most, offset))

    def thumb(self, offset: float, track: float, least: float) -> tuple[float, float]:
        """The scroll bar's thumb: its top in the track and its height."""
        if not self.scrolls:
            return 0.0, track
        height = max(least, min(track, track * self.view / self.content))
        return (track - height) * max(0.0, min(1.0, offset / self.most)), height


def measure(form: ScreenForm, look: Look) -> Measure:
    """The sizes of `form`'s dialog on a screen with `look.room` (see `Measure`)."""
    px = look.px
    room_w, room_h = look.room
    width = max(px(160), min(px(WIDTH), room_w - 2 * px(EDGE)))
    inner = width - 2 * px(PAD) - 2 * BORDER
    rows: list[float] = []
    if form.hint:
        rows.append(px(LINE) * _lines(form.hint, inner, px(LABEL)))
    label = (inner - px(BAR) - px(BAR_GAP)) * LABEL_SHARE
    for box in form.fields:
        two = not box.toggle and _lines(box.label, label, px(LABEL)) > 1
        rows.append(px(ROW_TWO) if two else px(ROW))
    tops: list[float] = []
    at = 0.0
    for height in rows:
        tops.append(at)
        at += height + px(ROW_GAP)
    content = max(0.0, at - px(ROW_GAP))
    problems = px(LINE) * _lines(form.problems, inner, px(LABEL)) if form.problems else 0.0
    rows_top = BORDER + px(PAD) + px(TITLE_H) + px(SPACE)
    below = px(SPACE) + (problems + px(SPACE) if problems else 0.0) + px(BUTTON) + px(PAD) + BORDER
    most = max(px(ROW), room_h - 2 * px(EDGE) - rows_top - below)
    if look.plain and content > most + 0.5:  # a long dialog fills the screen (R9-I7, I10)
        width = room_w
        label = (width - 2 * px(PAD) - 2 * BORDER - px(BAR) - px(BAR_GAP)) * LABEL_SHARE
        most = max(px(ROW), room_h - rows_top - below)
    view = min(content, most)
    return Measure(
        width,
        label,
        tuple(rows),
        tuple(tops),
        content,
        view,
        problems,
        rows_top + view + below,
        rows_top,
        bool(form.hint),
    )


@dataclass(frozen=True)
class ListBox:
    """Where a choice box's open list goes on the screen's room (from its top left): over the
    rows below the box, or above the box when there is not room below (`up`)."""

    left: float
    top: float
    width: float
    height: float
    up: bool


def list_box(form: ScreenForm, sizes: Measure, look: Look, offset: float) -> ListBox | None:
    """The open list of the focused choice box. It lies over the rows, never moving them, under
    the box, or over it when there is more room above; it scrolls when the screen is short. It
    is placed on the whole screen, not in the dialog, so a tap reaches it even past the dialog's
    edge."""
    box = form.box
    if not form.listing or box is None or not form.options():
        return None
    px = look.px
    room_w, room_h = look.room
    dialog_left, dialog_top = (room_w - sizes.width) / 2, (room_h - sizes.height) / 2
    row = sizes.row_of(form.focus)
    row_top = dialog_top + sizes.rows_top + sizes.tops[row] - offset
    box_top = row_top + (sizes.rows[row] - px(BOX)) / 2
    box_bottom = box_top + px(BOX)
    left = dialog_left + BORDER + px(PAD) + sizes.label + px(4)
    right = dialog_left + sizes.width - BORDER - px(PAD)
    if sizes.scrolls:
        right -= px(BAR) + px(BAR_GAP)
    wanted = min(len(form.options()), LIST_ROWS) * px(BOX) + px(4)
    below = room_h - px(EDGE) / 2 - box_bottom
    above = box_top - px(EDGE) / 2
    if wanted <= below or below >= above:
        return ListBox(left, box_bottom, right - left, min(wanted, max(px(BOX), below)), up=False)
    height = min(wanted, max(px(BOX), above))
    return ListBox(left, box_top - height, right - left, height, up=True)


def draw(
    form: ScreenForm, look: Look, act: Callable[[str], None], scroll: FormScroll
) -> ft.Control:
    """The dialog over the dimmed screen. Taps on the dimmed part do nothing: the dialog is
    modal, as on the handheld. `scroll` keeps the rows' place between redraws, and follows the
    focus when it moves to another box."""
    theme, px = look.theme, look.px
    sizes = measure(form, look)
    here = (id(form), form.focus)
    if (scroll.form, scroll.focus) != here:
        if scroll.form != here[0]:
            scroll.offset = 0.0
        if form.box is not None:
            scroll.offset = sizes.follow(form.focus, scroll.offset)
        scroll.form, scroll.focus = here
    scroll.offset = max(0.0, min(sizes.most, scroll.offset))
    rows = _rows(form, look, act, sizes)
    body = _Scroller(rows, sizes, look, scroll)
    parts: list[ft.Control] = [_title(form.title, look), body.control]
    if form.problems:
        parts.append(
            ft.Container(
                ft.Text(form.problems, size=px(LABEL), color=theme.dialog_problem_text),
                height=sizes.problems,
                alignment=ft.Alignment.TOP_LEFT,
            )
        )
    parts.append(_buttons(form, look, act))
    dialog = ft.Container(
        ft.Column(parts, spacing=px(SPACE), tight=True),
        width=sizes.width,
        height=sizes.height,
        bgcolor=theme.title_bar,
        padding=ft.Padding.symmetric(horizontal=px(PAD), vertical=px(PAD)),
        border_radius=px(6),
        border=ft.Border.all(BORDER, theme.key_label),
        shadow=ft.BoxShadow(blur_radius=8, color=ft.Colors.with_opacity(0.5, theme.shadow)),
        # a second dialog over this one: this one drawn faded, all of it (R9-I6)
        opacity=0.35 if form.alert else 1.0,
    )
    outside = ft.GestureDetector(  # not a clickable Container: those take Tab's focus
        content=ft.Container(bgcolor=ft.Colors.with_opacity(0.19, theme.shadow), expand=True),
        on_tap=lambda _: None,
    )
    layers: list[ft.Control] = [
        ft.Container(outside, left=0, top=0, right=0, bottom=0),
        ft.Container(
            ft.GestureDetector(content=dialog, on_tap=lambda _: None),
            alignment=ft.Alignment.CENTER,
            left=0,
            top=0,
            right=0,
            bottom=0,
        ),
    ]
    listing = list_box(form, sizes, look, scroll.offset)
    if listing is not None:
        body.listing = _options(form, look, act, listing)
        layers.append(body.listing)
    if form.alert:
        layers.append(_alert(form.alert, look, act))
    return ft.Stack(layers, alignment=ft.Alignment.CENTER, expand=True)


def _alert(lines: tuple[str, ...], look: Look, act: Callable[[str], None]) -> ft.Control:
    """The second dialog over the first (an empty box's), centred: its title, its lines and
    one OK, which has the focus (R9-I6)."""
    theme, px = look.theme, look.px
    title, *rest = lines
    ok = pressable(
        ft.Container(
            ft.Text(OK_LABEL, size=px(VALUE), color=theme.accent_text),
            bgcolor=theme.accent,
            border_radius=px(4),
            padding=ft.Padding.symmetric(horizontal=px(12)),
            height=px(BUTTON),
            alignment=ft.Alignment.CENTER,
        ),
        lambda: act("alert"),
    )
    panel = ft.Container(
        ft.Column(
            [
                ft.Text(title, size=px(TITLE), weight=ft.FontWeight.BOLD, color=theme.title_text),
                *(ft.Text(line, size=px(LABEL), color=theme.title_text) for line in rest),
                ft.Row([ft.Container(expand=True), ok]),
            ],
            spacing=px(SPACE),
            tight=True,
        ),
        width=min(px(200), look.room[0] - 2 * px(EDGE)),
        bgcolor=theme.title_bar,
        padding=px(PAD + 2),
        border_radius=px(6),
        border=ft.Border.all(BORDER, theme.key_label),
        shadow=ft.BoxShadow(blur_radius=8, color=ft.Colors.with_opacity(0.5, theme.shadow)),
    )
    return ft.Container(panel, alignment=ft.Alignment.CENTER, left=0, top=0, right=0, bottom=0)


class _Scroller:
    """The rows' window: the rows moved up by the offset inside a clipped box, and, when they do
    not all fit, the scroll bar at the right with ▲ and ▼ (tap to step a row), its thumb showing
    where they are. A drag on the rows or the mouse wheel moves them too."""

    def __init__(self, rows: ft.Control, sizes: Measure, look: Look, scroll: FormScroll) -> None:
        self.sizes, self.look, self.scroll = sizes, look, scroll
        px = look.px
        self.listing: ft.Container | None = None
        self.rows = ft.Container(rows, left=0, right=0, top=-scroll.offset)
        window = ft.Stack(
            [self.rows], height=sizes.view, clip_behavior=ft.ClipBehavior.HARD_EDGE, expand=True
        )
        self.track = max(px(4), sizes.view - 2 * px(BAR) - 2)
        self.thumb = ft.Container(
            left=0, right=0, bgcolor=look.theme.key_label, border_radius=px(BAR) / 3
        )
        self._place_thumb()
        self._drag_from: tuple[float, float] | None = None
        if not sizes.scrolls:
            self.control: ft.Control = ft.Container(window, height=sizes.view)
            return
        moved = ft.GestureDetector(
            content=window,
            on_vertical_drag_start=lambda e: self.drag_start(e.global_position.y),
            on_vertical_drag_update=lambda e: self.drag_to(e.global_position.y),
            on_scroll=lambda e: self.scroll_by(e.scroll_delta.y if e.scroll_delta else 0.0),
            expand=True,
        )
        bar = ft.Column(
            [
                self._arrow("▲", -1),
                ft.Container(
                    ft.Stack([self.thumb]),
                    height=self.track,
                    bgcolor=ft.Colors.with_opacity(0.25, look.theme.shadow),
                    border_radius=px(BAR) / 3,
                ),
                self._arrow("▼", 1),
            ],
            spacing=1,
            width=px(BAR),
            tight=True,
        )
        self.control = ft.Container(
            ft.Row(
                [moved, bar], spacing=px(BAR_GAP), vertical_alignment=ft.CrossAxisAlignment.START
            ),
            height=sizes.view,
        )

    def _arrow(self, mark: str, step: int) -> ft.Control:
        px, theme = self.look.px, self.look.theme
        return pressable(
            ft.Container(
                ft.Text(mark, size=px(BAR - 3), color=theme.key_text),
                width=px(BAR),
                height=px(BAR),
                alignment=ft.Alignment.CENTER,
                bgcolor=theme.key,
                border_radius=px(2),
                tooltip="Scroll up" if step < 0 else "Scroll down",
            ),
            lambda: self.scroll_by(step * self.look.px(ROW + ROW_GAP)),
        )

    def _place_thumb(self) -> None:
        top, height = self.sizes.thumb(self.scroll.offset, self.track, self.look.px(6))
        self.thumb.top, self.thumb.height = top, height

    def scroll_to(self, offset: float) -> None:
        """Show the rows from `offset` down (the open list goes with its box)."""
        offset = max(0.0, min(self.sizes.most, offset))
        moved, self.scroll.offset = offset - self.scroll.offset, offset
        self.rows.top = -offset
        self._place_thumb()
        controls = [self.rows, self.thumb]
        if self.listing is not None and moved:
            self.listing.top = (self.listing.top or 0.0) - moved
            controls.append(self.listing)
        for control in controls:
            with contextlib.suppress(RuntimeError):  # not on a page (the tests)
                control.update()

    def scroll_by(self, delta: float) -> None:
        self.scroll_to(self.scroll.offset + delta)

    def drag_start(self, y: float) -> None:
        self._drag_from = (y, self.scroll.offset)

    def drag_to(self, y: float) -> None:
        """A drag on the rows: they follow the finger (from where the drag started)."""
        if self._drag_from is None:
            self.drag_start(y)
            return
        start, offset = self._drag_from
        self.scroll_to(offset - (y - start))


def _title(text: str, look: Look) -> ft.Control:
    theme, px = look.theme, look.px
    if look.plain:  # bold, on the dialog's own ground (R9-I1)
        return ft.Container(
            ft.Text(
                text,
                size=px(TITLE),
                weight=ft.FontWeight.BOLD,
                color=theme.title_text,
                no_wrap=True,
            ),
            height=px(TITLE_H),
            alignment=ft.Alignment.CENTER_LEFT,
        )
    return ft.Container(
        ft.Text(
            text, size=px(TITLE), weight=ft.FontWeight.BOLD, color=theme.accent_text, no_wrap=True
        ),
        bgcolor=theme.accent,
        height=px(TITLE_H),
        padding=ft.Padding.symmetric(horizontal=px(6)),
        alignment=ft.Alignment.CENTER_LEFT,
        border_radius=px(4),
    )


def _rows(form: ScreenForm, look: Look, act: Callable[[str], None], sizes: Measure) -> ft.Column:
    theme, px = look.theme, look.px
    rows: list[ft.Control] = []
    if form.hint:
        rows.append(
            ft.Container(
                ft.Text(form.hint, size=px(LABEL), italic=True, color=theme.title_text),
                height=sizes.rows[0],
                alignment=ft.Alignment.TOP_LEFT,
            )
        )
    for box in form.fields:
        rows.append(_row(form, box, look, act, sizes))
    return ft.Column(rows, spacing=px(ROW_GAP), tight=True)


def _row(
    form: ScreenForm,
    box: Field,
    look: Look,
    act: Callable[[str], None],
    sizes: Measure,
) -> ft.Control:
    """A box's row: its label and the box, or a toggle with its label after it."""
    theme, px = look.theme, look.px
    index = form.fields.index(box)
    focused = form.focus == index
    height = sizes.rows[sizes.row_of(index)]
    if box.toggle:
        mark = "☑" if form.value(box.name) == "1" else "☐"
        content: ft.Control = pressable(
            ft.Container(
                ft.Row(
                    [
                        # the bundled symbols font: left to Flutter's fallback, ☑ asked for an
                        # emoji font the offline build lacks and drew as a box (Pixel 6)
                        ft.Text(
                            mark,
                            size=px(VALUE + 2),
                            color=theme.title_text,
                            style=ft.TextStyle(font_family_fallback=MARK_FONTS),
                        ),
                        ft.Text(box.label, size=px(LABEL), color=theme.title_text),
                    ],
                    spacing=px(4),
                    tight=True,
                ),
                border=_edge(theme, px, focused=focused, light=False, glows=look.glow == box.name),
                border_radius=px(3),
                padding=ft.Padding.symmetric(horizontal=px(3)),
            ),
            lambda: act(f"tap:{index}"),
        )
        return ft.Container(content, height=height, alignment=ft.Alignment.CENTER_LEFT)
    label = ft.Container(
        ft.Text(
            box.label,
            size=px(LABEL),
            color=theme.key_label if look.plain else theme.title_text,  # muted (R9-I1)
            max_lines=2,
            overflow=ft.TextOverflow.ELLIPSIS,
            text_align=ft.TextAlign.RIGHT if look.plain else ft.TextAlign.LEFT,
        ),
        width=sizes.label,
        alignment=ft.Alignment.CENTER_RIGHT if look.plain else ft.Alignment.CENTER_LEFT,
    )
    field = _box(form, box, look, act, focused=focused)
    if look.plain and form.has_list(box):  # its ▸: the variables or its own list (R10-B3)
        arrow = pressable(
            ft.Container(
                ft.Text("▸", size=px(VALUE), color=theme.screen_text),
                width=px(BOX),
                height=px(BOX),
                bgcolor=theme.screen,
                border=ft.Border.all(1, theme.key_label),
                border_radius=px(3),
                alignment=ft.Alignment.CENTER,
                tooltip="Variables",
            ),
            lambda: act(f"vars:{index}"),
        )
        field = ft.Row([ft.Container(field, expand=True), arrow], spacing=px(2))
    return ft.Container(
        ft.Row(
            [label, ft.Container(field, expand=True)],
            spacing=px(4),
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        height=height,
    )


def _edge(
    theme: Theme,
    px: Callable[[float], float],
    *,
    focused: bool,
    light: bool = True,
    glows: bool = False,
) -> ft.Border:
    """A box's or a button's edge: thick in the accent when it has the focus (the accent on a
    light box, the lighter menu accent on the dialog's dark ground); else, when a lesson points
    at it, thick in the lesson's colour."""
    if glows and not focused:
        return ft.Border.all(max(2.0, px(2.5)), theme.panel_accent)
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
    if box.choices:  # a ▾ (the Nspire's ▸) says a tap opens its list
        inside: ft.Control = ft.Row(
            [
                ft.Text(
                    form.choice_label(box),
                    size=px(VALUE),
                    color=theme.screen_text,
                    no_wrap=True,
                    overflow=ft.TextOverflow.ELLIPSIS,
                    expand=True,
                    style=choice_style(form.choice_label(box)),
                ),
                ft.Text(
                    ("▼" if look.plain else "▴")
                    if focused and form.listing
                    else ("▸" if look.plain else "▾"),
                    size=px(VALUE),
                    color=theme.screen_text,
                ),
            ],
            spacing=px(2),
        )
    else:
        inside = _text(form, box, look, focused=focused)
    return pressable(
        ft.Container(
            inside,
            height=px(BOX),
            bgcolor=theme.screen,
            border=_edge(theme, px, focused=focused, glows=look.glow == box.name),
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
        height=px(ROW),
        content_padding=ft.Padding.symmetric(horizontal=px(4)),
        # Straight into the model, with no redraw: a redraw would build the field again and
        # take the keyboard's focus from it at every letter
        on_change=lambda event: form.key(Binding("form", f"text:{event.control.value or ''}")),
        on_submit=lambda _: act("press:OK"),
    )


def _options(
    form: ScreenForm, look: Look, act: Callable[[str], None], where: ListBox
) -> ft.Container:
    """A choice box's open list, over the rows (`list_box` says where): a tap picks an option.
    The options are dark text on the screen's light ground, the one chosen in the accent; a
    greyed one (not built yet) is in `menu_disabled` and a tap on it does nothing."""
    theme, px = look.theme, look.px
    box = form.box
    assert box is not None
    value = form.value(box.name)

    def option(choice: str, label: str) -> ft.Control:
        chosen, greyed = choice == value, form.greyed(choice)
        colour = theme.menu_disabled if greyed else theme.screen_text
        row = ft.Container(
            ft.Text(
                label,
                size=px(VALUE),
                color=theme.accent_text if chosen else colour,
                no_wrap=True,
                style=choice_style(label),
            ),
            bgcolor=theme.accent if chosen else theme.screen,
            padding=ft.Padding.symmetric(horizontal=px(4)),
            height=px(BOX),
            alignment=ft.Alignment.CENTER_LEFT,
        )
        return row if greyed else pressable(row, lambda: act(f"pick:{choice}"))

    items: list[ft.Control] = [option(choice, label) for choice, label in form.options()]
    # Its own window, scrolled by a drag or the wheel, opening with the chosen option in view
    view = max(px(BOX), where.height - px(4) - 2)
    total = len(items) * px(BOX)
    most = max(0.0, total - view)
    chosen = next((n for n, (choice, _) in enumerate(form.options()) if choice == value), 0)
    shift = [max(0.0, min(most, chosen * px(BOX) - (view - px(BOX)) / 2))]
    column = ft.Container(ft.Column(items, spacing=0, tight=True), left=0, right=0, top=-shift[0])
    dragged: list[float] = [0.0, 0.0]

    def move_to(offset: float) -> None:
        shift[0] = max(0.0, min(most, offset))
        column.top = -shift[0]
        with contextlib.suppress(RuntimeError):  # not on a page (the tests)
            column.update()

    def drag_start(y: float) -> None:
        dragged[:] = [y, shift[0]]

    window = ft.GestureDetector(
        content=ft.Stack([column], clip_behavior=ft.ClipBehavior.HARD_EDGE),
        on_vertical_drag_start=lambda e: drag_start(e.global_position.y),
        on_vertical_drag_update=lambda e: move_to(dragged[1] - (e.global_position.y - dragged[0])),
        on_scroll=lambda e: move_to(shift[0] + (e.scroll_delta.y if e.scroll_delta else 0.0)),
    )
    return ft.Container(
        window,
        left=where.left,
        top=where.top,
        width=where.width,
        height=where.height,
        bgcolor=theme.screen,
        border=ft.Border.all(1, theme.key_label),
        border_radius=px(3),
        padding=ft.Padding.symmetric(vertical=px(2)),
        shadow=ft.BoxShadow(blur_radius=6, color=ft.Colors.with_opacity(0.4, theme.shadow)),
    )


def _buttons(form: ScreenForm, look: Look, act: Callable[[str], None]) -> ft.Control:
    """The dialog's buttons at its foot, right-aligned in the device's order, and the keyboard
    button at the left: small, off until pressed, greyed while the focus is not in a text box."""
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
                    border=_edge(theme, px, focused=focused, light=False, glows=look.glow == name),
                    border_radius=px(4),
                    padding=ft.Padding.symmetric(horizontal=px(10)),
                    height=px(BUTTON),
                    alignment=ft.Alignment.CENTER,
                ),
                lambda name=name: act(f"press:{name}"),
            )
        )
    box = form.box
    typing = box is not None and not box.choices and not box.toggle
    key = ft.Container(
        ft.Icon(
            ft.Icons.KEYBOARD,
            size=px(13),
            color=(theme.accent_text if form.keyboard else theme.key_text)
            if typing
            else theme.menu_disabled,
        ),
        bgcolor=theme.accent if form.keyboard and typing else theme.key,
        border_radius=px(4),
        padding=ft.Padding.symmetric(horizontal=px(5)),
        height=px(BUTTON),
        alignment=ft.Alignment.CENTER,
        tooltip="Type with the system keyboard" if typing else "For a text box",
    )
    keyboard: ft.Control = pressable(key, lambda: act("keyboard")) if typing else key
    left = [keyboard] if look.touch else []  # a computer's own keyboard types into the boxes
    return ft.Row([*left, ft.Container(expand=True), *buttons], spacing=px(6), height=px(BUTTON))
