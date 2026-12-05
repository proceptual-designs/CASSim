# Requirements traced here: FR-DEV-009, FR-DEV-004, FR-DEV-007
"""The dialog drawn on a device's screen (decision 0047): the device's keys type into its boxes,
Tab goes round them, a choice box changes with the arrows, Enter is OK and Esc is Esc."""

from __future__ import annotations

from cassim.device.editor import MARK
from cassim.device.keys import Binding
from cassim.device.screen_form import CALCULATE, CANCEL, ESCAPE, OK, ScreenForm
from cassim.device.wizard import Field

FIELDS = (
    Field("lower", "Lower Bound", "0"),
    Field("upper", "Upper Bound", "1"),
    Field("angle", "Angle", "radian", choices=(("radian", "Radian"), ("degree", "Degree"))),
    Field("matrix", "Matrix Form", "0", toggle=True),
)


def opened(**options: object) -> tuple[ScreenForm, list[str], list[dict[str, str]]]:
    pressed: list[str] = []
    changes: list[dict[str, str]] = []
    form = ScreenForm("Normal Cdf", FIELDS, pressed.append, **options)  # ty: ignore[invalid-argument-type]
    form.on_change = changes.append
    return form, pressed, changes


def keys(form: ScreenForm, *bindings: Binding | str) -> None:
    for key in bindings:
        form.key(Binding("insert", key) if isinstance(key, str) else key)


def test_the_first_text_box_has_the_focus_with_its_text_selected() -> None:
    form, _, _ = opened()
    assert form.box == FIELDS[0]
    assert form.selected
    keys(form, "-", "1")  # typing replaces the selected text
    assert form.value("lower") == "-1"
    assert not form.selected


def test_tab_goes_round_the_boxes_and_the_buttons() -> None:
    form, _, _ = opened()
    names = []
    for _ in range(form.stops):
        names.append(form.box.name if form.box is not None else form.button)
        form.key(Binding("tab"))
    assert names == ["lower", "upper", "angle", "matrix", OK, CANCEL]
    assert form.focus == 0  # round again
    form.key(Binding("shift_tab"))
    assert form.button == CANCEL


def test_the_cursor_moves_and_deletes_in_a_box() -> None:
    form, _, changes = opened()
    keys(form, "1", "2", "3", Binding("left"), Binding("backspace"), "9")
    assert form.value("lower") == "193"
    keys(form, Binding("home"), Binding("delete"), Binding("end"), "0")
    assert form.value("lower") == "930"
    keys(form, Binding("clear"))
    assert form.value("lower") == ""
    assert changes[-1]["lower"] == ""


def test_a_key_that_pastes_a_function_leaves_the_cursor_inside_it() -> None:
    form, _, _ = opened()
    keys(form, Binding("insert_linear", f"ln({MARK})"), "2")
    assert form.value("lower") == "ln(2)"
    keys(form, Binding("power", "2"))
    assert form.value("lower") == "ln(2^2)"
    keys(form, Binding("template", "integral"))  # a 2D template types nothing in a box
    assert form.value("lower") == "ln(2^2)"


def test_the_arrows_change_a_choice_and_space_a_toggle() -> None:
    form, _, changes = opened()
    form.focus_field("angle")
    form.key(Binding("down"))
    assert form.value("angle") == "degree"
    assert form.choice_label(FIELDS[2]) == "Degree"
    form.key(Binding("down"))
    assert form.value("angle") == "radian"  # round again
    form.key(Binding("tab"))
    keys(form, " ")
    assert form.value("matrix") == "1"
    assert changes[-1]["matrix"] == "1"


def test_enter_is_ok_esc_is_escape_and_a_button_presses_itself() -> None:
    form, pressed, _ = opened()
    form.key(Binding("enter"))
    form.key(Binding("escape"))
    form.focus_on(len(FIELDS) + 1)
    form.key(Binding("enter"))
    assert pressed == [OK, ESCAPE, CANCEL]


def test_taps_focus_a_box_open_a_choice_list_and_pick_from_it() -> None:
    form, pressed, _ = opened()
    form.key(Binding("form", "tap:2"))
    assert form.box == FIELDS[2]
    assert form.listing
    form.key(Binding("escape"))  # Esc closes the list, not the dialog
    assert not form.listing
    assert pressed == []
    form.key(Binding("form", "tap:2"))
    form.key(Binding("form", "pick:degree"))
    assert form.value("angle") == "degree"
    assert not form.listing
    form.key(Binding("form", "tap:3"))
    assert form.value("matrix") == "1"
    form.key(Binding("form", "press:OK"))
    assert pressed == [OK]


def test_the_system_keyboard_is_off_until_its_button_is_pressed() -> None:
    form, _, _ = opened()
    assert not form.keyboard
    form.key(Binding("form", "keyboard"))
    assert form.keyboard
    form.key(Binding("form", "text:2.5"))
    assert form.value("lower") == "2.5"


def test_show_me_puts_a_value_in_a_box_and_focuses_it() -> None:
    form, _, changes = opened()
    form.set("upper", "3", focus=True)
    assert form.box == FIELDS[1]
    assert form.value("upper") == "3"
    assert changes[-1]["upper"] == "3"


def test_a_live_dialog_calculates_the_box_enter_was_pressed_in_and_copies_a_box() -> None:
    fields = (Field("pv", "PV", "0"), Field("ppy", "PpY", "12"), Field("cpy", "CpY", "12"))
    pressed: list[str] = []
    form = ScreenForm(
        "Finance Solver",
        fields,
        pressed.append,
        buttons=(CALCULATE, OK, CANCEL),
        live=True,
        copies=(("ppy", "cpy"),),
    )
    form.focus_field("ppy")
    keys(form, "4")
    assert form.value("cpy") == "4"
    form.key(Binding("enter"))
    assert pressed == [CALCULATE]
    assert form.calculated == "ppy"
