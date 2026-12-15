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


def test_a_greyed_option_is_listed_but_never_chosen() -> None:
    """SDD-15: an option the device has and CASSim does not yet stays in the list, greyed. The
    arrows pass over it, open or closed, a tap on it does nothing, and it will not do as a value
    (the ClassPad's χ² tests and ANOVAs in Calc ▸ Test; Simon, 2026-12-15)."""
    box = Field("test", "Test", "a", choices=(("a", "A"), ("b", "B"), ("c", "C")), greyed=("b",))
    form = ScreenForm("Test", (box,), lambda _: None)
    form.key(Binding("down"))
    assert form.value("test") == "c"  # over b
    form.key(Binding("down"))
    assert form.value("test") == "a"  # round again
    form.key(Binding("up"))
    assert form.value("test") == "c"
    form.key(Binding("form", "tap:0"))
    assert form.listing
    assert [form.greyed(value) for value, _ in form.options()] == [False, True, False]
    form.key(Binding("form", "pick:b"))
    assert (form.listing, form.value("test")) == (True, "c")  # nothing happened
    form.key(Binding("up"))
    assert form.value("test") == "a"  # the open list's ▲ passes over it too
    assert box.problem("b") == "Test: choose one of the options"
    assert box.problem("a") is None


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


# ---- the Nspire's rules (`arrow_focus`, `required`, `variables`; emulator run 9, part I) ----

L, R, U, D = Binding("left"), Binding("right"), Binding("up"), Binding("down")


def test_left_off_a_selection_lands_one_before_its_end_and_clear_takes_what_is_before() -> None:
    """R9-I4."""
    form, _, _ = opened(arrow_focus=True)
    keys(form, Binding("form", "text:2.5"))
    form.selected = True
    keys(form, L)
    assert form.cursor == 2  # 2.|5
    keys(form, Binding("form", "text:5678"))
    form.cursor = 2
    keys(form, Binding("clear"))
    assert (form.value("lower"), form.cursor) == ("78", 0)
    form.selected = True
    keys(form, Binding("clear"))
    assert form.value("lower") == ""


def test_up_and_down_drop_a_selection_first_then_go_round_boxes_and_buttons() -> None:
    """R9-I5, R9-FU-I-a: the first press only drops the selection; then the boxes, OK, Cancel
    and round; ▲ from the first box goes to Cancel."""
    form, _, _ = opened(arrow_focus=True)
    assert form.selected
    keys(form, D)
    assert (form.focus, form.selected) == (0, False)
    keys(form, D)
    assert (form.focus, form.selected) == (1, True)
    form.focus_on(3)
    keys(form, D, D)
    assert form.button == CANCEL
    keys(form, D)
    assert form.focus == 0
    keys(form, R, U)  # off the selection, then up: round to Cancel
    assert form.button == CANCEL


def test_a_choice_box_opens_with_right_previews_with_down_and_esc_restores() -> None:
    """R9-I7 (and T7): ▲ ▼ move the focus; ▶ opens the list; ▼ shows the next option in the
    box; Esc puts the old one back; Enter keeps it."""
    form, _, _ = opened(arrow_focus=True)
    form.focus_on(2)
    keys(form, D)
    assert form.focus == 3  # moved, the value unchanged
    assert form.value("angle") == "radian"
    form.focus_on(2)
    keys(form, R)
    assert form.listing
    keys(form, D)
    assert form.value("angle") == "degree"
    keys(form, Binding("escape"))
    assert (form.listing, form.value("angle")) == (False, "radian")
    keys(form, R, D, Binding("enter"))
    assert (form.listing, form.value("angle")) == (False, "degree")


def test_ok_with_an_empty_box_opens_a_second_dialog_naming_it() -> None:
    """R9-I6: OK goes no further; the second dialog's OK goes back to the empty box. A box
    whose label says it is optional may be empty."""
    fields = (Field("a", "Lower Bound", "1"), Field("b", "Upper Bound"), Field("c", "X (optional)"))
    pressed: list[str] = []
    form = ScreenForm("Normal Cdf", fields, pressed.append, required=True)
    keys(form, Binding("enter"))
    assert pressed == []
    assert form.alert[0] == "Input error"
    assert form.alert[1:] == ("This box needs a value:", "• Upper Bound")
    keys(form, "9")  # only its OK
    assert form.value("a") == "1"
    keys(form, Binding("form", "alert"))
    assert (form.alert, form.focus, form.selected) == ((), 1, False)
    keys(form, "2", Binding("enter"))
    assert pressed == [OK]


def test_a_text_boxs_arrow_lists_the_variables_and_a_choice_puts_the_name_in() -> None:
    """R9-FU-I-c: the ▸ beside a box opens the Problem's variables (one empty row if none);
    ▼ shows the name in the box, Enter keeps it selected, Esc puts the old value back."""
    form, _, _ = opened(arrow_focus=True, variables=lambda: ("qq",))
    keys(form, Binding("form", "vars:0"))
    assert form.options() == (("qq", "qq"),)
    keys(form, D)
    assert form.value("lower") == "qq"
    keys(form, Binding("escape"))
    assert form.value("lower") == "0"
    keys(form, Binding("form", "vars:0"), D, Binding("enter"))
    assert (form.value("lower"), form.selected, form.listing) == ("qq", True, False)
    empty, _, _ = opened(arrow_focus=True, variables=lambda: ())
    keys(empty, Binding("form", "vars:1"))
    assert empty.options() == (("", ""),)


def test_a_box_lists_its_own_suggestions_and_a_dialog_without_variables_has_no_list() -> None:
    """Emulator run 10, R10-B3: Window Settings' XScale offers `Auto` and `1`; its bounds,
    with no variables for the dialog, have no list."""
    fields = (
        Field("xmin", "XMin", "-10"),
        Field("xscale", "XScale", "Auto", suggestions=("Auto", "1")),
    )
    form = ScreenForm("Window settings", fields, lambda _: None, arrow_focus=True)
    assert not form.has_list(fields[0])
    assert form.has_list(fields[1])
    keys(form, Binding("form", "vars:0"))
    assert not form.listing
    keys(form, Binding("form", "vars:1"))
    assert form.options() == (("Auto", "Auto"), ("1", "1"))
    keys(form, Binding("form", "pick:1"))
    assert (form.value("xscale"), form.selected) == ("1", True)


def test_nspire_enter_in_a_box_being_edited_only_selects_its_text() -> None:
    """Emulator run 10, R10-B2: typed `-1`, Enter selects it and the focus stays; the next Enter
    is OK. Enter never moves the focus; Tab does."""
    form, pressed, _ = opened(arrow_focus=True)
    keys(form, "-", "1", Binding("enter"))
    assert pressed == []
    assert form.selected
    assert form.box == FIELDS[0]
    assert form.cursor == len("-1")
    form.key(Binding("enter"))
    assert pressed == [OK]
    # the Tab route: Tab, type, Enter selects, Enter is OK
    form, pressed, _ = opened(arrow_focus=True)
    keys(form, "2", Binding("tab"), "5", Binding("approximate"))
    assert form.box == FIELDS[1]
    assert form.selected
    assert pressed == []
    form.key(Binding("enter"))
    assert pressed == [OK]


def test_nspire_enter_on_an_untouched_box_is_ok_at_once() -> None:
    form, pressed, _ = opened(arrow_focus=True)
    form.key(Binding("enter"))
    assert pressed == [OK]


def test_without_the_nspire_rules_enter_in_a_box_is_ok() -> None:
    """The ClassPad's dialogs keep Enter as OK at once."""
    form, pressed, _ = opened()
    keys(form, "3", Binding("enter"))
    assert pressed == [OK]


def test_the_input_error_lists_every_empty_box() -> None:
    """CASSim's own: the second dialog names every empty box OK needs, as a bulleted list, and
    its OK goes back to the first of them (Simon, 2026-12-12, R9-I6)."""
    fields = (Field("a", "Lower Bound"), Field("b", "Upper Bound"), Field("c", "μ", "0"))
    form = ScreenForm("Normal Cdf", fields, lambda _: None, required=True)
    keys(form, Binding("enter"))
    assert form.alert == (
        "Input error",
        "These boxes need a value:",
        "• Lower Bound",
        "• Upper Bound",
    )
    keys(form, Binding("enter"))
    assert (form.alert, form.focus) == ((), 0)


def test_an_optional_box_may_be_empty() -> None:
    """Batch review: a box the dialog can do without (One-Variable Statistics' Category List,
    Sequence's Ceiling Value) does not stop OK."""
    fields = (Field("x", "X List", "a[]"), Field("category", "Category List", optional=True))
    pressed: list[str] = []
    form = ScreenForm("One-Variable Statistics", fields, pressed.append, required=True)
    keys(form, Binding("enter"))
    assert (pressed, form.alert) == ([OK], ())
