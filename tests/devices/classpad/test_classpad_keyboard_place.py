# Requirements traced here: FR-DEV-003, NFR-PORT-003
"""The Cauchy's soft keyboard by the keys (SDD-15 section 8.8): where the layout has room off
the screen (Tablet view, a fold), the Keyboard key goes round three states, closed, on the
screen and above the keys (beside them on a tabletop fold); in Handheld view and on a phone on
its side it shows and hides it."""

from __future__ import annotations

from typing import Any

from tests.devices.classpad.test_classpad_main import define, hard, press, sized
from tests.devices.classpad.test_classpad_screen_dialogs import walk

from cassim.app import sizes
from cassim.app.fold import Split
from cassim.app.shell import BrowserOffers
from cassim.devices.classpad.ui import skin
from cassim.devices.classpad.ui.app import ABOVE_KEYS, BESIDE_KEYS, ON_SCREEN, ClassPadApp

TABLETOP = ((0.0, 0.0, 1100.0, 390.0), (0.0, 410.0, 1100.0, 390.0))  # a fold across the middle


def states(app: ClassPadApp, presses: int) -> list[str]:
    """The keyboard's state after each of `presses` presses of the Keyboard key."""
    seen = []
    for _ in range(presses):
        app.press(hard("Keyboard"))
        seen.append(app.keyboard_state())
    return seen


def on_screen(app: ClassPadApp) -> bool:
    return app.keyboard_panel in walk(app.screen_frame)


def test_the_room_above_the_keys_is_measured() -> None:
    tablet = skin.plan(sizes.TABLET, 1280, 800)
    handheld = skin.plan(sizes.HANDHELD, 1280, 800)
    assert skin.keyboard_room(tablet) == ABOVE_KEYS
    assert skin.keyboard_room(handheld) == ""  # the keys are under the screen
    # a fold's keys' part: room when the keys and the keyboard fit at the screen's scale
    book = Split(True, (0, 0, 458, 412), (458, 0, 457, 412), fold=True)
    assert skin.keyboard_room(skin.Plan(0.9, True), book) == ABOVE_KEYS
    assert skin.keyboard_room(skin.Plan(1.2, True), book) == ""
    # a phone on its side has none: the room would shrink its keys (Simon, 2026-12-16)
    phone = Split(True, (0, 0, 458, 412), (458, 0, 457, 412), fold=False)
    assert skin.keyboard_room(skin.Plan(0.9, True), phone) == ""
    stacked = Split(False, *TABLETOP, fold=True)
    assert skin.keyboard_room(skin.Plan(0.8, False), stacked) == BESIDE_KEYS
    short = Split(False, (0, 0, 600, 300), (0, 300, 600, 112), fold=True)
    assert skin.keyboard_room(skin.Plan(0.9, False), short) == ""


def test_tablet_view_goes_round_three_states() -> None:
    app = sized(1280, 800)
    assert app.view == sizes.TABLET
    assert app.keys_room
    if app.keyboard_state():
        app.close_keyboard()
    assert states(app, 4) == [ON_SCREEN, ABOVE_KEYS, "", ON_SCREEN]


def test_handheld_view_shows_and_hides_it() -> None:
    app = sized(412, 915)
    assert app.view == sizes.HANDHELD
    assert app.keys_room == ""
    if app.keyboard_state():
        app.close_keyboard()
    assert states(app, 3) == [ON_SCREEN, "", ON_SCREEN]


def test_above_the_keys_it_is_in_the_keys_column_and_the_screen_is_uncovered() -> None:
    app = sized(1280, 800)
    app.close_keyboard()
    states(app, 1)
    assert on_screen(app)
    assert app.keyboard_panel in walk(app.root)
    states(app, 1)
    assert app.keyboard_state() == ABOVE_KEYS
    assert not on_screen(app)
    assert app.keyboard_panel in walk(app.root)  # beside the screen, with the keys
    assert app._keyboard_on_screen_h() == 0
    # the keys stay where they were: the keyboard in the room above them, inside the glass
    glass_h = app.plan.screen_h + skin.ICON_H + 2 * skin.BEZEL
    assert glass_h >= skin.KEYS_H + skin.KEYBOARD_ABOVE


def test_a_soft_key_types_in_both_places() -> None:
    app = sized(1280, 800)
    app.close_keyboard()
    for place in (ON_SCREEN, ABOVE_KEYS):
        states(app, 1)
        assert app.keyboard_state() == place
        app.show_keyboard("Var")
        app._set_entry("", field=app.entry)
        press(app, "x", "y")
        assert app.entry.value == "xy"


def test_back_closes_it_from_either_place() -> None:
    app = sized(1280, 800)
    app.close_keyboard()
    for presses in (1, 2):
        states(app, presses)
        assert app.keyboard_state()
        assert app.close_topmost()
        assert app.keyboard_state() == ""
        assert on_screen(app) or not app.keyboard_panel.visible
    assert not app.close_topmost()


def test_the_graph_takes_the_screens_full_height_above_the_keys() -> None:
    app = sized(1280, 800)
    app.close_keyboard()
    app.show_app("graph")
    define(app, "y1", "x^2")
    states(app, 1)
    covered = app.graph_canvas.height
    states(app, 1)
    uncovered = app.graph_canvas.height
    assert covered is not None
    assert uncovered is not None
    assert uncovered > covered


def test_the_place_is_kept_for_the_session_and_handheld_puts_it_on_the_screen() -> None:
    app = sized(1280, 800)
    app.close_keyboard()
    states(app, 2)
    app.set_view(sizes.HANDHELD, chosen=True)
    assert app.keyboard_state() == ON_SCREEN  # no room: on the screen
    assert on_screen(app)
    app.set_view(sizes.TABLET, chosen=True)
    assert app.keyboard_state() == ABOVE_KEYS  # back above the keys
    app.set_view(sizes.COMPUTER, chosen=True)
    assert app.keyboard_state() == ON_SCREEN  # Computer view's keyboard, under the entry line
    assert app.keys_room == ""


def test_a_phone_on_its_side_keeps_two_states_and_its_keys_size() -> None:
    app = sized(915, 412)
    assert app.split is not None
    assert not app.split.fold
    assert app.keys_room == ""
    app.close_keyboard()
    before = app.keys_box.factor
    assert states(app, 3) == [ON_SCREEN, "", ON_SCREEN]
    assert on_screen(app)
    assert app.keys_box.factor == before  # the keys keep their size
    _, keys_scale = skin.split_plan(app.split)
    assert keys_scale == skin.split_keys_scale(app.split)  # no room kept for the keyboard


def test_the_keyboard_key_says_where_it_is() -> None:
    app = sized(1280, 800)
    app.close_keyboard()
    assert "press to show it on the screen" in app._keyboard_tip()
    states(app, 1)
    assert "on the screen: press to move it above the keys" in app._keyboard_tip()
    states(app, 1)
    assert "above the keys: press to hide it" in app._keyboard_tip()
    handheld = sized(412, 915)
    assert handheld._keyboard_tip() in {"Show the soft keyboard", "Hide the soft keyboard"}
    page: Any = app.page
    page.run_tasks()


def tabletop() -> ClassPadApp:
    """The app on a foldable in its tabletop posture: the screen above the fold, keys below."""
    app = sized(1100, 800)
    shell: Any = app.shell
    shell.offers = BrowserOffers(segments=TABLETOP)
    app._browser_changed()  # the page reports the segments
    return app


def test_a_tabletop_fold_has_it_beside_the_keys_which_stay_put() -> None:
    app = tabletop()
    assert app.split is not None
    assert not app.split.side_by_side
    assert app.keys_room == BESIDE_KEYS
    app.close_keyboard()
    factor = app.keys_box.factor
    seen = []
    for _ in range(3):
        app.press(hard("Keyboard"))
        seen.append(app.keyboard_state())
        assert app.keys_box.factor == factor  # the keys keep their size and place
        if app.keyboard_state() == BESIDE_KEYS:
            assert not on_screen(app)
            assert app.keyboard_panel in walk(app.keys_box.control)
            assert app._keyboard_on_screen_h() == 0
            assert "beside the keys: press to hide it" in app._keyboard_tip()
    assert seen == [ON_SCREEN, BESIDE_KEYS, ""]
    assert factor * app.plan.scale >= app.plan.scale  # its keys no smaller than on the screen


def test_nothing_crosses_a_tabletop_fold() -> None:
    app = tabletop()
    app.close_keyboard()
    states(app, 2)
    assert app.keyboard_state() == BESIDE_KEYS
    split = app.split
    assert split is not None
    margin = skin.PHONE_MARGIN
    for box, rect in ((app.device_box, split.screen), (app.keys_box, split.keys)):
        width, height = box.natural
        assert width * box.factor <= rect[2] - 2 * margin + 1
        assert height * box.tall <= rect[3] - 2 * margin + 1
    assert (app.split_screen.width, app.split_screen.height) == split.screen[2:]
    assert (app.split_keys.width, app.split_keys.height) == split.keys[2:]
    assert split.screen[1] + split.screen[3] <= split.keys[1]  # the fold between them
