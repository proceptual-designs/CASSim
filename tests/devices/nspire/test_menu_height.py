# Requirements traced here: FR-DEV-001
"""A Noether menu on the screen is as tall as the screen allows (Simon, 2026-12-18): every row
shows when they fit, with no ▲ or ▼, and only a list longer than the screen scrolls. This holds
in Handheld, Tablet and Computer view, for a submenu too, and at Text size 150%."""

from __future__ import annotations

from typing import Any

import pytest
from tests.devices.nspire.test_splitter_drag import handheld_app

from cassim.app.appearance import Appearance
from cassim.devices.nspire.ui.state import Mode
from cassim.devices.nspire.ui.views import TITLE_H


def _app(width: float, height: float, mode: Mode, size: float = 1.0) -> Any:
    app, _ = handheld_app(width, height)
    shell: Any = app.shell
    shell.write_global = lambda _key, _text: None
    app.state.mode = mode
    app.apply_theme(Appearance(text_size=size))
    app.arrange()
    return app


def _on_screen(app: Any) -> None:
    """Every panel ends inside the screen, under its title bar."""
    foot = app.view.menu_foot()
    assert foot is not None
    assert foot <= app.view.control.height


SIZES = [
    (412, 915, Mode.HANDHELD),  # a phone upright
    (1024, 768, Mode.TABLET),
    (1366, 768, Mode.COMPUTER),
]


@pytest.mark.parametrize(("width", "height", "mode"), SIZES)
def test_the_calculators_menu_shows_every_row_with_no_arrows(
    width: int, height: int, mode: Mode
) -> None:
    """Its nine rows: on the handheld's 240-pixel screen it showed eight and a ▼."""
    app = _app(width, height, mode)
    app.act("open_menu", "menu")
    box = app.view._boxes[-1]
    assert box.lines == 9
    assert (box.start, box.stop) == (0, 9)
    assert box.height == 2 * box.pad + box.header + 9 * box.line + box.hint  # no ▲ ▼ rows
    _on_screen(app)


@pytest.mark.parametrize(("width", "height", "mode"), SIZES[1:])
def test_a_submenu_fills_a_taller_screen(width: int, height: int, mode: Mode) -> None:
    """Algebra's 13 rows fit Tablet's and Computer's taller screens whole (Computer showed 16 at
    most, and Tablet only what fitted 240 pixels)."""
    app = _app(width, height, mode)
    app.act("open_menu", "menu")
    app.act("menu_pick", "0:2")  # 3: Algebra
    box = app.view._boxes[-1]
    assert box.depth == 1
    assert box.lines == 13
    assert box.shown == 13
    _on_screen(app)


@pytest.mark.parametrize(("width", "height", "mode"), SIZES)
def test_a_list_longer_than_the_screen_still_scrolls_to_its_foot(
    width: int, height: int, mode: Mode
) -> None:
    app = _app(width, height, mode)
    app.act("open_menu", "catalog")
    box = app.view._boxes[-1]
    assert box.lines > box.shown >= 3
    assert box.stop < box.lines  # a ▼ to say there is more
    _on_screen(app)
    # and it uses the room: one more row would not fit above the foot (room is kept for a ▲
    # too, which shows once it scrolls)
    room = app.view.control.height - app.state.px(TITLE_H) - (box.top + box.height)
    assert room < box.line + box.arrow + app.state.px(8)


def test_computer_view_shows_more_than_its_old_sixteen_rows() -> None:
    app = _app(1366, 900, Mode.COMPUTER)
    app.act("open_menu", "catalog")
    assert app.view._boxes[-1].shown > 16


@pytest.mark.parametrize(("width", "height", "mode"), SIZES)
def test_at_150_percent_the_menu_still_fits_the_screen(width: int, height: int, mode: Mode) -> None:
    app = _app(width, height, mode, size=1.5)
    for path in (("menu",), ("menu", "0:2"), ("catalog",)):
        app.act("open_menu", path[0])
        for pick in path[1:]:
            app.act("menu_pick", pick)
        _on_screen(app)
        app.act("escape", "")
        app.act("escape", "")
