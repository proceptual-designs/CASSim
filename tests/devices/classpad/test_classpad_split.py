# Requirements traced here: NFR-PORT-003, FR-DEV-003
"""The Cauchy with its screen and keys apart (SDD-15 section 8.7): either side of a foldable's
fold, and on a phone on its side."""

from __future__ import annotations

from typing import Any

from tests.devices.classpad.test_classpad_main import sized

from cassim.app.fold import Split
from cassim.app.shell import BrowserOffers
from cassim.devices.classpad.ui import skin

BOOK = ((0.0, 0.0, 540.0, 800.0), (560.0, 0.0, 540.0, 800.0))


def test_the_split_plan_fills_the_screens_part_and_the_keys_theirs() -> None:
    plan, keys = skin.split_plan(Split(True, BOOK[0], BOOK[1], fold=True))
    assert plan.menus_on_device  # CASSim's menus on the screen's body
    width, height = skin.split_screen_size(plan)
    assert plan.px(width) <= 540 - 4
    assert plan.px(height) <= 800 - 4 + 1
    assert keys * skin.SPLIT_KEYS_W <= 540 - 4
    assert keys > plan.scale * 0.9  # the keys as large as their part allows


def test_a_phone_on_its_side_has_large_keys() -> None:
    app = sized(915, 412)
    assert app.view == "tablet"
    assert app.split is not None
    assert not app.split.fold
    keypad_key = skin.KEYPAD_ROW_H * app.keys_box.factor * app.plan.scale
    assert keypad_key > 30  # 17 px in Tablet view before


def test_a_fold_splits_the_device_until_a_view_is_picked() -> None:
    app = sized(1100, 800)
    shell: Any = app.shell
    shell.offers = BrowserOffers(segments=BOOK)
    app._browser_changed()  # the page reports the segments
    assert app.split is not None
    assert app.split.fold
    assert (app.split_keys.width, app.split_keys.height) == (540.0, 800.0)
    app.cassim_action("view:handheld")
    assert app.split is None
    assert app.view == "handheld"
