# Requirements traced here: FR-DEV-009, FR-DEV-003, NFR-USE-003
"""How a dialog on the device's screen is drawn (decision 0047, SDD-15 section 9.6), after Simon's
feedback of 2026-12-05: readable choice lists in every theme, a scroll bar with ▲ and ▼ when the
rows do not fit, no blank above the message, the keyboard button wherever a dialog is on the
screen, and a choice box's list over the rows below it, never pushing them down."""

from __future__ import annotations

from typing import Any, cast

import flet as ft
import pytest

from cassim.app import screen_form
from cassim.app.screen_form import FormScroll, Look, draw, list_box, measure
from cassim.app.theme import THEMES, Theme, contrast
from cassim.device.keys import Binding
from cassim.device.screen_form import ScreenForm
from cassim.device.wizard import Field

CHOICES = tuple((f"Float{n}", f"Float{n}") for n in range(1, 13))
FIELDS = (
    Field("angle", "Angle", "radian", choices=(("radian", "Radian"), ("degree", "Degree"))),
    Field("digits", "Display digits", "Float8", choices=CHOICES),
    Field("n", "N", "0"),
    Field("i", "I (%)", "0"),
    Field("pv", "PV", "0"),
    Field("pmt", "Pmt", "0"),
    Field("fv", "FV", "0"),
    Field("ppy", "PpY", "1"),
    Field("cpy", "CpY", "1"),
    Field("ascii", "Results as keyboard text", "0", choices=(("0", "Off"), ("1", "On"))),
)


def px(scale: float = 1.0) -> Any:
    return lambda value: value * scale


def opened(fields: tuple[Field, ...] = FIELDS, **options: object) -> ScreenForm:
    return ScreenForm("Finance solver", fields, lambda _: None, **options)  # ty: ignore[invalid-argument-type]


def look(theme: Theme = THEMES["Dark"], room: tuple[float, float] = (320, 222)) -> Look:
    return Look(theme, px(), room)


def walk(control: object, ground: str | None = None) -> list[tuple[object, str | None]]:
    """Every control under `control`, with the colour of the nearest opaque ground behind it."""
    found = [(control, ground)]
    colour = getattr(control, "bgcolor", None)
    if isinstance(colour, str) and colour.startswith("#") and len(colour) == 7:
        ground = colour
    for name in ("content", "controls"):
        child = getattr(control, name, None)
        for item in child if isinstance(child, list) else [child] if child is not None else []:
            found.extend(walk(item, ground))
    return found


def texts(control: object) -> list[str]:
    return [c.value for c, _ in walk(control) if isinstance(c, ft.Text) and c.value]


def tap(control: object) -> None:
    cast("Any", control).on_tap(None)


@pytest.mark.parametrize("name", list(THEMES))
def test_every_text_in_the_dialog_reads_against_its_ground(name: str) -> None:
    """Simon: "the text needs to be black when unselected in the drop down (or some suitable
    contrast depending on color scheme)": the open list's options were the dialog's white text
    on the screen's light ground. Every text, the open list's and the message's included, now
    has at least 4.5:1 against what is behind it, in every theme (the message had a dark red on
    the dialog's dark ground in the Light theme)."""
    theme = THEMES[name]
    form = opened()
    form.key(Binding("form", "tap:1"))  # Display digits, its list open
    form.problems = "N must be a number."
    layer = draw(form, look(theme), lambda _: None, FormScroll())
    checked = 0
    for control, ground in walk(layer):
        if isinstance(control, ft.Text) and isinstance(control.color, str) and ground:
            assert contrast(control.color, ground) >= 4.5, (control.value, control.color, ground)
            checked += 1
    assert checked > 10
    assert "Float3" in texts(layer)  # the open list was among them


def test_rows_that_do_not_fit_scroll_with_a_bar_and_its_arrows() -> None:
    """Simon: "show the scroll bar on the right with the up/down arrows like the real cas". The
    bar is drawn only when the rows scroll; ▼ steps them down a row, and a redraw (every key)
    keeps the place."""
    scroll = FormScroll()
    form = opened()
    layer = draw(form, look(), lambda _: None, scroll)
    sizes = measure(form, look())
    assert sizes.scrolls
    marks = texts(layer)
    assert "▲" in marks
    assert "▼" in marks
    down = next(
        c
        for c, _ in walk(layer)
        if isinstance(c, ft.GestureDetector)
        and isinstance(c.content, ft.Container)
        and c.content.tooltip == "Scroll down"
    )
    tap(down)
    step = screen_form.ROW + screen_form.ROW_GAP
    assert scroll.offset == pytest.approx(step)
    draw(form, look(), lambda _: None, scroll)  # a key redraws the dialog
    assert scroll.offset == pytest.approx(step)
    few = opened(FIELDS[:3])
    assert not measure(few, look()).scrolls
    assert "▲" not in texts(draw(few, look(), lambda _: None, FormScroll()))


def test_the_rows_follow_the_focus_and_stay_put_while_typing() -> None:
    """The bug seen on 2026-12-05: typing in a box low in the Finance Solver scrolled its rows
    back to the top at every key, out of sight of the box."""
    scroll = FormScroll()
    form = opened()
    draw(form, look(), lambda _: None, scroll)
    form.focus_field("cpy")
    draw(form, look(), lambda _: None, scroll)
    sizes = measure(form, look())
    row = sizes.row_of(form.focus)
    assert scroll.offset > 0
    assert sizes.tops[row] >= scroll.offset
    assert sizes.tops[row] + sizes.rows[row] <= scroll.offset + sizes.view + 0.01
    kept = scroll.offset
    for key in "42":
        form.key(Binding("insert", key))
        draw(form, look(), lambda _: None, scroll)
    assert scroll.offset == kept


def test_the_dialog_is_as_tall_as_its_parts_with_no_blank_above_the_message() -> None:
    """Simon: "remove the extra blank space before the red message". The rows took a share of a
    height worked out from rough row sizes, and the room left over showed above the message.
    Every part now has a fixed height, and the dialog is their sum."""
    form = opened(FIELDS[:3])
    form.problems = "N must be a number."
    sizes = measure(form, look())
    px_ = screen_form
    below = 2 * px_.SPACE + sizes.problems + px_.BUTTON + px_.PAD + px_.BORDER
    assert sizes.height == pytest.approx(sizes.rows_top + sizes.content + below)
    assert sizes.view == sizes.content
    layer = draw(form, look(), lambda _: None, FormScroll())
    dialog = next(
        c for c, _ in walk(layer) if isinstance(c, ft.Container) and c.height == sizes.height
    )
    column = cast("ft.Column", dialog.content)
    assert all(not getattr(part, "expand", False) for part in column.controls)
    assert (
        cast("ft.Container", column.controls[2]).height == sizes.problems
    )  # the message, straight after the rows


def test_a_choice_boxs_list_lies_over_the_rows_below_it() -> None:
    """Simon's choice (2026-12-05): "the drop down box should display on top of the items below
    instead of displacing them". The rows do not move when a list opens; the list goes under its
    box, or over it when there is more room above, and keeps inside the screen."""
    closed, form = opened(), opened()
    form.key(Binding("form", "tap:0"))  # Angle, near the top: its list opens downward
    assert form.listing
    assert measure(form, look()) == measure(closed, look())  # nothing below has moved
    sizes = measure(form, look())
    where = list_box(form, sizes, look(), 0.0)
    assert where is not None
    assert not where.up
    room_h = look().room[1]
    dialog_top = (room_h - sizes.height) / 2
    box_bottom = dialog_top + sizes.rows_top + (sizes.rows[0] + screen_form.BOX) / 2
    assert where.top == pytest.approx(box_bottom)
    assert where.top + where.height <= room_h
    low = opened()
    low.focus_field("ascii")
    low.key(Binding("form", "tap:9"))  # the last box: its list opens upward
    scroll = FormScroll()
    layer = draw(low, look(), lambda _: None, scroll)
    up = list_box(low, measure(low, look()), look(), scroll.offset)
    assert up is not None
    assert up.up
    assert up.top >= 0
    stack = cast("ft.Stack", layer)
    assert (
        cast("ft.Container", stack.controls[-1]).top == up.top
    )  # drawn last: over the dialog's rows
    assert "On" in texts(stack.controls[-1])


def test_one_tap_opens_a_choice_boxs_list_and_a_tap_on_an_option_sets_it() -> None:
    """Simon's choice (2026-12-05), TIN-D3: one tap on a choice box opens its list, the box
    shows a ▾ (▴ while open), and a tap on an option sets it and closes the list."""
    form = opened()
    assert form.focus == 2  # the first text box
    layer = draw(form, look(), lambda _: None, FormScroll())
    assert texts(layer).count("▾") == 3  # every choice box
    form.key(Binding("form", "tap:1"))
    assert form.listing
    assert "▴" in texts(draw(form, look(), lambda _: None, FormScroll()))
    form.key(Binding("form", "pick:Float3"))
    assert form.value("digits") == "Float3"
    assert not form.listing
    first = opened()
    first.focus_field("angle")  # the focus already on the box (Document settings opens so)
    first.key(Binding("form", "tap:0"))
    assert first.listing


def test_a_greyed_option_keeps_its_place_in_the_disabled_colour_and_takes_no_tap() -> None:
    """SDD-15 (Simon, 2026-12-15: greyed, not hidden): an option CASSim has not built is in the
    open list where the device has it, in `menu_disabled`, with nothing to tap."""
    box = Field("test", "Test", "a", choices=(("a", "A"), ("b", "B"), ("c", "C")), greyed=("b",))
    form = opened((box,))
    form.key(Binding("form", "tap:0"))
    picked: list[str] = []
    layer = draw(form, look(), picked.append, FormScroll())
    listing = cast("ft.Stack", layer).controls[-1]  # drawn last, over the rows
    theme = THEMES["Dark"]
    colours = {c.value: c.color for c, _ in walk(listing) if isinstance(c, ft.Text)}
    assert colours == {"A": theme.accent_text, "B": theme.menu_disabled, "C": theme.screen_text}
    tappable: dict[str, object] = {}
    for control, _ in walk(listing):
        inner = getattr(getattr(control, "content", None), "content", None)
        if isinstance(control, ft.GestureDetector) and isinstance(inner, ft.Text):
            tappable[str(inner.value)] = control
    assert sorted(tappable) == ["A", "C"]
    tap(tappable["C"])
    assert picked == ["pick:c"]


def test_the_keyboard_button_is_on_every_touch_screen_dialog() -> None:
    """TIN-D4: the button that hands a box to the system keyboard was drawn only while a text
    box had the focus, so Simon saw none. On a touch screen it is now always at the dialog's
    foot, small, off until pressed, and greyed while the focus is not in a text box; on a
    computer it is not drawn (Simon, 2026-12-05: "Keep it there? -- No")."""
    actions: list[str] = []
    form = opened()
    layer = draw(form, look(), actions.append, FormScroll())
    keys = [
        c
        for c, _ in walk(layer)
        if isinstance(c, ft.Container) and c.tooltip == "Type with the system keyboard"
    ]
    assert len(keys) == 1
    pressables = [
        c for c, _ in walk(layer) if isinstance(c, ft.GestureDetector) and c.content is keys[0]
    ]
    tap(pressables[0])
    assert actions == ["keyboard"]
    form.focus_field("angle")  # a choice box: the button greyed, not hidden
    layer = draw(form, look(), actions.append, FormScroll())
    greyed = [
        c for c, _ in walk(layer) if isinstance(c, ft.Container) and c.tooltip == "For a text box"
    ]
    assert len(greyed) == 1
    assert not any(
        isinstance(c, ft.GestureDetector) and c.content is greyed[0] for c, _ in walk(layer)
    )
    form.focus_field("n")  # a text box: still no button on a computer
    computer = Look(THEMES["Dark"], px(), (320, 222), touch=False)
    layer = draw(form, computer, actions.append, FormScroll())
    assert not [
        c
        for c, _ in walk(layer)
        if isinstance(c, ft.Container)
        and c.tooltip in ("Type with the system keyboard", "For a text box")
    ]


def test_what_a_lesson_points_at_is_ringed_in_the_lessons_colour() -> None:
    """The ClassPad's lessons ring the box a step wants filled, then OK (check CCP2), in the
    colour its keys glow in; the focused box keeps the focus ring."""
    theme = THEMES["Dark"]
    form = opened()

    def edges(glow: str) -> list[object]:
        layer = draw(form, Look(theme, px(), (320, 222), glow=glow), lambda _: None, FormScroll())
        return [
            c.border
            for c, _ in walk(layer)
            if isinstance(c, ft.Container)
            and isinstance(c.border, ft.Border)
            and c.border.top.color == theme.panel_accent
            and c.border.top.width >= 2  # thick: a plain edge may share the colour
        ]

    assert edges("") == []
    assert len(edges("OK")) == 1
    assert len(edges("pv")) == 1
    form.focus_field("pv")
    assert edges("pv") == []  # the focus ring shows where the keys type


def _texts(control: object) -> list[str]:
    found: list[str] = []

    def walk(item: object) -> None:
        if isinstance(item, ft.Text) and isinstance(item.value, str):
            found.append(item.value)
        for name in ("content", "controls"):
            child = getattr(item, name, None)
            for part in child if isinstance(child, list) else [child]:
                if isinstance(part, ft.Control):
                    walk(part)

    walk(control)
    return found


def test_the_nspires_look_fills_the_screen_when_long_and_has_a_variables_arrow() -> None:
    """Emulator run 9, R9-I1 and R9-I7: a dialog whose rows do not fit fills the whole screen;
    a short one stays a centred panel; each text box has a ▸ for the variables (R9-FU-I-c)."""
    plain = Look(THEMES["Dark"], px(), (320, 240), plain=True)
    long_sizes = measure(opened(), plain)
    assert (long_sizes.width, long_sizes.height) == pytest.approx((320, 240))
    short = opened(FIELDS[2:4], variables=lambda: ())
    short_sizes = measure(short, plain)
    assert short_sizes.width < 320
    assert short_sizes.height < 240
    assert _texts(draw(short, plain, lambda _: None, FormScroll())).count("▸") == 2


def test_only_boxes_with_a_list_have_an_arrow() -> None:
    """Emulator run 10, R10-B3: Window Settings' bounds have no ▸ (its dialog lists no
    variables); its scales have one, for their own list."""
    plain = Look(THEMES["Dark"], px(), (320, 240), plain=True)
    fields = (
        Field("xmin", "XMin", "-10"),
        Field("xscale", "XScale", "Auto", suggestions=("Auto", "1")),
    )
    form = opened(fields)
    assert _texts(draw(form, plain, lambda _: None, FormScroll())).count("▸") == 1


def test_an_empty_box_alert_is_drawn_over_the_dialog_with_its_ok() -> None:
    """R9-I6: the second dialog shows its title and lines, and its OK acts `alert`."""
    form = ScreenForm("Normal Cdf", (Field("upper", "Upper Bound"),), lambda _: None, required=True)
    form.key(Binding("enter"))
    texts = _texts(draw(form, look(), lambda _: None, FormScroll()))
    assert "Input error" in texts
    assert "• Upper Bound" in texts


def test_the_whole_dialog_is_faded_under_the_input_error() -> None:
    """R9-I6: the first dialog, title and buttons too, is faded while the second is open."""
    form = ScreenForm("Normal Cdf", (Field("upper", "Upper Bound"),), lambda _: None, required=True)

    def opacities() -> list[float]:
        found: list[float] = []

        def walk(control: object) -> None:
            if isinstance(control, ft.Container) and control.width is not None:
                found.append(control.opacity if control.opacity is not None else 1.0)
            for child in _children(control):
                walk(child)

        walk(draw(form, look(), lambda _: None, FormScroll()))
        return found

    assert 0.35 not in opacities()
    form.key(Binding("enter"))
    assert 0.35 in opacities()


def _children(item: object) -> list[ft.Control]:
    found: list[ft.Control] = []
    for name in ("content", "controls"):
        child = getattr(item, name, None)
        found += [
            part
            for part in (child if isinstance(child, list) else [child])
            if isinstance(part, ft.Control)
        ]
    return found
