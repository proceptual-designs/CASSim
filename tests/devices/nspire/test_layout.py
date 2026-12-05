"""First-visit mode and the Handheld fit (FR-DEV-004, NFR-PORT-003)."""

import pytest

from cassim.app.sizes import PHONE_SIDE
from cassim.device.keys import keypad_units
from cassim.devices.nspire import keymap as nspire
from cassim.devices.nspire.ui.layout import (
    DEFAULT_RATIO,
    KEY_GAP,
    MAX_SCALE,
    MAX_SHARE,
    MAX_ZOOM,
    MIN_SCALE,
    MIN_SHARE,
    MIN_ZOOM,
    PHONE_MARGIN,
    STATUS_H,
    Sizing,
    computer_columns,
    computer_screen_height,
    handheld_plan,
    handheld_width,
    key_span,
    keypad_size,
    physical_ratio,
    starting_mode,
    tablet_corner,
    tablet_width_for,
)
from cassim.devices.nspire.ui.state import AppState, Mode, System

UNITS = keypad_units(nspire.KEYPAD)  # five keys across
PAD = keypad_size(*UNITS)


@pytest.mark.parametrize(
    ("width", "mode"),
    [
        (360, Mode.HANDHELD),
        (PHONE_SIDE - 1, Mode.HANDHELD),
        (PHONE_SIDE, Mode.TABLET),
        (1280, Mode.TABLET),
        (None, Mode.TABLET),
        (0, Mode.TABLET),
    ],
)
def test_first_visit_mode_follows_the_window(width: float | None, mode: Mode) -> None:
    """Simon, 2026-12-05: Tablet on a large window, Handheld on a phone; Computer view does not
    look like the device a student practises on, so it is there only when chosen."""
    assert starting_mode(width) is mode


def test_a_phone_starts_in_handheld_upright_and_tablet_on_its_side() -> None:
    """SDD-15 section 8.2."""
    assert starting_mode(390, 844) is Mode.HANDHELD
    assert starting_mode(844, 390) is Mode.TABLET
    assert starting_mode(1280, 800) is Mode.TABLET
    assert starting_mode(768, 1024) is Mode.TABLET  # a tablet


def test_a_phone_in_portrait_stacks_the_keypad_under_the_screen() -> None:
    plan = handheld_plan(390, 844, *UNITS)
    assert not plan.side_by_side
    assert max(320 * plan.scale, PAD[0] * plan.pad_scale) <= 390  # fits across
    assert plan.scale * 240 + PAD[1] * plan.pad_scale <= 844  # and down


def test_a_phone_in_landscape_puts_the_keypad_beside_the_screen() -> None:
    plan = handheld_plan(844, 390, *UNITS)
    assert plan.side_by_side
    assert plan.scale * 320 + PAD[0] * plan.pad_scale <= 844
    assert max(240 * plan.scale, PAD[1] * plan.pad_scale) <= 390


def test_the_scale_is_clamped() -> None:
    assert handheld_plan(4000, 3000, *UNITS).scale == MAX_SCALE
    assert handheld_plan(50, 50, *UNITS).scale == MIN_SCALE


def test_an_unknown_window_size_uses_natural_size() -> None:
    plan = handheld_plan(None, None, *UNITS)
    assert (plan.scale, plan.side_by_side) == (1.0, False)


def test_narrower_than_the_keypad_scales_down() -> None:
    plan = handheld_plan(PAD[0] - 40, 2000, *UNITS)
    assert plan.scale < 1


def test_the_app_state_draws_everything_at_the_handheld_scale() -> None:
    state = AppState()
    assert (state.scale, state.px(44), state.math_size) == (1.0, 44, state.system.math_size)
    state.scale = 1.5
    assert state.px(44) == 66
    assert state.math_size == state.system.math_size * 1.5


def test_half_keys_and_their_gap_make_one_key() -> None:
    assert key_span(0.5) * 2 + KEY_GAP == key_span(1)
    assert key_span(5 / 9) * 9 + 8 * KEY_GAP == pytest.approx(key_span(5))


def test_the_computer_screen_fills_the_window_height() -> None:
    assert computer_screen_height(900) > computer_screen_height(700) >= 300
    assert computer_screen_height(None) > 300
    assert computer_screen_height(200) == 300


def test_computer_columns_keep_the_workspace_prominent_and_allow_scrolling() -> None:
    wide, wide_total = computer_columns(1280, 230, 320, keypad_visible=True)
    assert wide["sidebar"] == 300
    assert wide["keypad"] == 320
    assert wide["workspace"] > wide["sidebar"]
    assert wide_total == pytest.approx(1280 - 2 * 12)

    narrow, narrow_total = computer_columns(700, 230, 320, keypad_visible=True)
    assert narrow["workspace"] == 320
    assert narrow_total > 700 - 2 * 12
    hidden, hidden_total = computer_columns(700, 230, 320, keypad_visible=False)
    assert hidden_total < narrow_total
    assert hidden["workspace"] > narrow["workspace"]


def test_a_phone_in_portrait_fills_the_width_and_height() -> None:
    """NFR-PORT-003: on a Pixel-sized window the screen and the keys both reach across (the keys
    used to be drawn at 0.8 of the screen, leaving blank space at the sides and the bottom)."""
    sizing = Sizing(bar=STATUS_H, margin=PHONE_MARGIN, splitter=False)
    plan = handheld_plan(412, 915, *UNITS, sizing)
    room_w, room_h = 412 - 2 * PHONE_MARGIN, 915 - 2 * PHONE_MARGIN - STATUS_H
    assert not plan.side_by_side
    assert 320 * plan.scale == pytest.approx(room_w)
    assert PAD[0] * plan.pad_scale > 0.85 * room_w
    used = 240 * plan.scale + sizing.between + PAD[1] * plan.pad_scale
    assert used == pytest.approx(room_h, abs=1)


@pytest.mark.parametrize(("width", "height"), [(1366, 768), (1920, 1080), (994, 720), (700, 1400)])
def test_handheld_view_on_a_computer_keeps_the_devices_own_proportions(
    width: float, height: float
) -> None:
    """Simon, 2026-12-05: Handheld view drew a large screen over a small keypad. Away from a
    phone it is the CX II's shape, the screen as wide as the keys (Simon, later that day: "the
    screen at the same width as the keypad"), the whole scaled as one to fit the window."""
    sizing = Sizing(bar=STATUS_H, side=False, physical=True)
    plan = handheld_plan(width, height, *UNITS, sizing)
    assert not plan.side_by_side
    assert plan.pad_scale == pytest.approx(plan.scale * physical_ratio(UNITS[0]))
    keys_w, keys_h = PAD[0] * plan.pad_scale, PAD[1] * plan.pad_scale
    assert keys_w == pytest.approx(320 * plan.scale)  # the keys as wide as the screen
    assert 1.8 < keys_h / (240 * plan.scale) < 2.2  # and about twice as tall
    room_w, room_h = width - 2 * 12, height - 2 * 12 - STATUS_H - sizing.between
    tall = 240 * plan.scale + keys_h
    assert tall <= room_h + 0.5
    assert handheld_width(plan, *UNITS) <= room_w + 0.5
    assert tall == pytest.approx(room_h, abs=1) or keys_w == pytest.approx(room_w, abs=1)


def test_the_devices_proportions_give_way_to_a_dragged_splitter_and_a_phone() -> None:
    """The splitter's share is the student's choice; a phone keeps both parts full width."""
    shared = handheld_plan(1366, 768, *UNITS, Sizing(0.3, bar=STATUS_H, side=False, physical=True))
    assert shared.share == pytest.approx(0.3)
    phone = handheld_plan(
        412, 915, *UNITS, Sizing(bar=STATUS_H, margin=PHONE_MARGIN, splitter=False)
    )
    assert phone.pad_scale != pytest.approx(phone.scale * physical_ratio(UNITS[0]))


def test_the_keypad_gives_way_before_the_screen() -> None:
    """When the parts do not fit along the split the keypad shrinks first, but not below
    DEFAULT_RATIO of the screen; then both shrink together."""
    plan = handheld_plan(844, 390, *UNITS)
    assert plan.side_by_side
    assert 240 * plan.scale == pytest.approx(390 - 2 * 12 - 44)  # the screen fills the height
    tight = handheld_plan(360, 640, *UNITS)
    assert tight.pad_scale >= tight.scale * DEFAULT_RATIO - 1e-9
    assert tight.scale * 240 + tight.pad_scale * PAD[1] + 22 <= 640 - 24 - 44 + 1


def test_the_splitter_can_take_the_keypad_from_small_to_large() -> None:
    """A dragged share moves each part over a wide range, not a few pixels (the splitter bug)."""
    small = handheld_plan(1000, 600, *UNITS, Sizing(MIN_SHARE))
    large = handheld_plan(1000, 600, *UNITS, Sizing(MAX_SHARE))
    assert small.side_by_side == large.side_by_side
    assert large.pad_scale > 2 * small.pad_scale
    assert small.scale > large.scale


def test_a_share_fills_the_room_along_the_split() -> None:
    plan = handheld_plan(1000, 600, *UNITS, Sizing(0.4))
    assert plan.share == pytest.approx(0.4)
    assert plan.side_by_side
    pad_w, _ = PAD
    screen = plan.scale * 320
    assert screen + plan.pad_scale * pad_w <= plan.extent + 1


def test_the_splitter_starts_from_the_share_drawn() -> None:
    auto = handheld_plan(1000, 600, *UNITS)
    again = handheld_plan(1000, 600, *UNITS, Sizing(auto.share))
    assert again.pad_scale == pytest.approx(auto.pad_scale, rel=0.02)


def test_the_share_and_zoom_are_clamped() -> None:
    assert handheld_plan(844, 390, *UNITS, Sizing(9)).share == MAX_SHARE
    assert handheld_plan(844, 390, *UNITS, Sizing(0.001)).share == MIN_SHARE
    fit = handheld_plan(844, 390, *UNITS).scale
    assert handheld_plan(844, 390, *UNITS, Sizing(zoom=9)).scale == pytest.approx(fit * MAX_ZOOM)
    assert handheld_plan(844, 390, *UNITS, Sizing(zoom=0.1)).scale == pytest.approx(fit * MIN_ZOOM)


def test_the_sizes_are_kept_with_the_system_settings() -> None:
    """The zoom is kept with the settings; the splits are kept for the visit only (`App`)."""
    system = System(zoom=1.25)
    assert System.loads(system.dumps()).zoom == 1.25
    assert "keypad_share" not in system.dumps()
    assert System.loads('{"start_mode": "handheld", "math_size": 20, "zoom": 99}').zoom == 1.0


# ---- Tablet view: the screen beside the keys, its size chosen by its corner grip ------------
TABLET = Sizing(bar=STATUS_H, side=True)


@pytest.mark.parametrize(("width", "height"), [(1024, 768), (1366, 768), (1920, 1080)])
def test_tablet_view_starts_with_a_sensible_split(width: float, height: float) -> None:
    """Simon, 2026-12-05: entering Tablet view picks a sensible split of the window. The keys
    are as tall as the room lets them be (taking at most half the row), the screen takes the
    rest of the row's width and is as tall as the keys, so it shows more than 240 lines' worth."""
    plan = handheld_plan(width, height, *UNITS, TABLET)
    room_w, room_h = width - 2 * 12, height - 2 * 12 - STATUS_H
    extent = room_w - TABLET.beside
    keys_w, keys_h = PAD[0] * plan.pad_scale, PAD[1] * plan.pad_scale
    assert plan.side_by_side
    assert keys_w <= extent / 2 + 0.5
    assert keys_h == pytest.approx(room_h, abs=1) or keys_w == pytest.approx(extent / 2, abs=1)
    assert plan.screen_h == pytest.approx(max(keys_h, 240 * plan.scale))
    assert plan.screen_h > 240 * plan.scale  # more lines than the screen's own shape shows
    assert plan.screen_h <= room_h + 0.5
    assert 320 * plan.scale + keys_w <= extent + 0.5
    assert 320 * plan.scale + keys_w == pytest.approx(extent, abs=1) or plan.scale == MAX_SCALE


def test_tablets_screen_size_is_chosen_and_clamped() -> None:
    chosen = handheld_plan(1366, 768, *UNITS, Sizing(bar=STATUS_H, side=True, screen_w=600))
    assert 320 * chosen.scale == pytest.approx(600)
    assert PAD[0] * chosen.pad_scale <= 1366 - 24 - TABLET.beside - 600 + 0.5
    room_h = 768 - 24 - STATUS_H
    tall = handheld_plan(1366, 768, *UNITS, Sizing(bar=STATUS_H, side=True, screen_h=9999))
    assert tall.screen_h == pytest.approx(room_h)
    short = handheld_plan(1366, 768, *UNITS, Sizing(bar=STATUS_H, side=True, screen_h=1))
    assert short.screen_h == pytest.approx(240 * short.scale)  # not under its 240 lines
    wide = handheld_plan(1366, 768, *UNITS, Sizing(bar=STATUS_H, side=True, screen_w=9999))
    assert 240 * wide.scale <= room_h + 0.5  # the screen still fits the room's height


@pytest.mark.parametrize("move", [-200.0, -60.0, -5.0, 0.0, 7.0, 80.0])
def test_tablets_corner_grip_follows_the_pointer_one_for_one(move: float) -> None:
    """The screen and the keys both change as the grip moves (the two centred together in the
    row), so the width is found for where the corner must be: the corner lands under the
    pointer, not twice or half as far."""
    plan = handheld_plan(1366, 768, *UNITS, TABLET)
    corner = tablet_corner(plan, *UNITS)
    width = tablet_width_for(corner + move, 1366, 768, *UNITS, TABLET)
    moved = handheld_plan(1366, 768, *UNITS, Sizing(bar=STATUS_H, side=True, screen_w=width))
    assert tablet_corner(moved, *UNITS) == pytest.approx(corner + move, abs=0.5)
