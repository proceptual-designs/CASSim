# Requirements traced here: NFR-PERF-006, FR-DEV-002
"""Each app used at random: keys, views, themes and applications. Nothing may raise, and the
browser must have what the app means. A part an app keeps between redraws (`cassim.app.kept`) must
be what it would draw afresh, and a redraw that changes nothing must send little.

Everyday runs use a few seeds; `tools.local_ci --thorough` uses many (marked slow).
"""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import flet as ft
import msgpack
import pytest
from flet.controls.base_control import BaseControl
from flet.messaging.protocol import configure_encode_object_for_msgpack
from tests.app import test_pseudocode_view as code
from tests.app.flet_client import FletClient
from tests.devices.classpad import test_classpad_main as classpad
from tests.devices.nspire.test_splitter_drag import handheld_app
from tests.devices.scientific import test_scientific_ui as scientific

import cassim.app.flet_diff  # noqa: F401  (mends a Flet fault, as the app does when it starts)
from cassim.app.appearance import Appearance
from cassim.app.kept import Kept
from cassim.app.shell import BrowserOffers
from cassim.app.theme import THEME_NAMES, themed
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad.ui.app import APP_LABELS, ClassPadApp
from cassim.devices.classpad.ui.tutorials import find_key
from cassim.devices.nspire.ui import app as nspire
from cassim.devices.nspire.ui.state import Mode

VIEWS = ("computer", "tablet", "handheld")
STEPS = 40
SEEDS = [
    *range(4),
    *(pytest.param(seed, marks=pytest.mark.slow) for seed in range(4, 60)),
]


@pytest.fixture(autouse=True)
def _no_calls_to_the_browser(monkeypatch: pytest.MonkeyPatch) -> None:
    """The stand-in browser answers no method calls (focus, scroll to)."""

    async def nothing(*_args: object, **_kwargs: object) -> None:
        return None

    monkeypatch.setattr(BaseControl, "_invoke_method", nothing)
    monkeypatch.setattr(ft.Page, "run_task", lambda *_: None)  # these pages have no event loop


class Counting(FletClient):
    """The stand-in browser, counting the bytes it is sent."""

    sent = 0

    def send_message(self, message: Any) -> None:
        default = configure_encode_object_for_msgpack(BaseControl)
        self.sent += len(msgpack.packb(message.body, default=default))
        super().send_message(message)

    def bytes_of(self, act: Callable[[], object]) -> int:
        before = self.sent
        act()
        return self.sent - before


def shown_by(root: ft.Control) -> Any:
    """What a control and all in it look like, without Flet's own numbers."""

    def bare(value: Any) -> Any:
        if isinstance(value, dict):
            return {key: bare(item) for key, item in value.items() if key != "_i"}
        return [bare(item) for item in value] if isinstance(value, list) else value

    return bare(FletClient._wire(root))


def cauchy(*, line: bool) -> tuple[ClassPadApp, Counting]:
    app = classpad.started(line=line)
    client = Counting()
    client.page.add(app.root)
    return app, client


def tasks_of(app: ClassPadApp) -> None:
    page: Any = app.page
    page.run_tasks()


def use_cauchy(app: ClassPadApp, chance: random.Random) -> object:
    """One thing a person may do in Cauchy; what it was."""
    kind = chance.random()
    if kind < 0.12:
        app.show_app(name := chance.choice(list(APP_LABELS)))
        return name
    if kind < 0.17:
        app.cassim_action(f"view:{(view := chance.choice(VIEWS))}")
        return view
    if kind < 0.21:
        app.toggle_line_input()
        return "Line"
    if kind < 0.27:
        app.show_keyboard(name := chance.choice(kb.NAMES))
        return name
    if kind < 0.3:
        app.apply_theme(Appearance(theme_name=(name := chance.choice(list(THEME_NAMES)))))
        return name
    board = [] if app.keyboard_name == kb.CATALOG else kb.keyboard(app.keyboard_name).rows
    keys = [k for row in (*board, *kb.KEYPAD.rows, kb.HARD_KEYS) for k in row if k.enabled]
    app.press(key := chance.choice(keys))
    return key.label


@pytest.mark.parametrize("seed", SEEDS)
def test_cauchy_used_at_random(seed: int) -> None:
    chance = random.Random(seed)
    app, client = cauchy(line=chance.random() < 0.5)
    done: list[object] = []
    try:
        for _ in range(STEPS):
            done.append(use_cauchy(app, chance))
            tasks_of(app)
        app.refresh()
        client.check(app.root)
        kept = shown_by(app.root)
        app.kept_pairs, app.kept_keys = Kept(), Kept()
        app.refresh()
        assert kept == shown_by(app.root)
    except Exception as error:
        error.add_note(f"after {done}")
        raise


@pytest.mark.parametrize("seed", SEEDS)
def test_noether_used_at_random(seed: int, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(nspire, "AUTOSAVE_DELAY", 0.0)  # half a second of each step
    chance = random.Random(seed)
    app, fake = handheld_app(1200, 800)
    page: Any = fake
    client = Counting()
    client.page.add(app.frame)
    page.update = app.frame.update
    page.show_dialog = page.pop_dialog = lambda *_: None
    names = [key.name for row in app.state.keypad for key in row if key.name]
    done: list[object] = []
    try:
        for _ in range(STEPS):
            if chance.random() < 0.05:
                app.state.mode = chance.choice(list(Mode))
                done.append(app.state.mode)
                app.arrange()
            else:
                done.append(name := chance.choice(names))
                app.press(name)
            page.run_queued()
        app.refresh()
        app.frame.update()
        client.check(app.frame)
    except Exception as error:
        error.add_note(f"after {done}")
        raise


@pytest.mark.parametrize("seed", SEEDS)
def test_scientific_used_at_random(seed: int) -> None:
    chance = random.Random(seed)
    app, _, _ = scientific.started()
    client = Counting()
    client.page.add(app.root)
    done: list[object] = []
    try:
        for _ in range(STEPS):
            kind = chance.random()
            if kind < 0.06:
                app.set_view(view := chance.choice(VIEWS))
                done.append(view)
            elif kind < 0.1:
                app.toggle_side_pane("keylog")
                done.append("keylog")
            else:
                key = chance.choice(list(app.shown_layout.all_keys()))
                done.append(key.plain)
                app._feed(list(key.plain), key, from_demo=False)
        app.refresh()
        client.check(app.root)
        kept = shown_by(app.root)
        app.kept_log, app.keylog_drawn = Kept(), None
        app.refresh()
        assert kept == shown_by(app.root)
    except Exception as error:
        error.add_note(f"after {done}")
        raise


@pytest.mark.parametrize("seed", SEEDS)
def test_the_code_view_used_at_random(seed: int) -> None:
    chance = random.Random(seed)
    app = code.CodeApp(code.DummyShell())  # ty: ignore[invalid-argument-type]
    client = Counting()
    client.page.add(app.root)
    app.set_source(code.BISECTION)
    acts: dict[str, Callable[[], object]] = {
        "run": lambda: asyncio.run(app.run_code(SimpleNamespace())),  # ty: ignore[invalid-argument-type]
        "type": lambda: code.typed(app, app.source() + chance.choice("x1+(\n"), None),
        "erase": lambda: code.typed(app, app.source()[:-1], None),
        "again": lambda: app.set_source(code.BISECTION),
    }
    names = ["step", "back", "first", "last", "layout", "language", "comment", "autoformat"]
    acts |= {name: lambda name=name: app.shortcut(name) for name in names}
    done: list[str] = []
    try:
        for _ in range(STEPS):
            done.append(chance.choice(list(acts)))
            acts[done[-1]]()
        app.root.update()
        client.check(app.root)
    except Exception as error:
        error.add_note(f"after {done}")
        raise


# ---- a redraw sends what changed ----------------------------------------------------------------


@pytest.mark.parametrize("view", VIEWS)
def test_cauchys_redraw_does_not_send_the_history_or_the_keypad_again(view: str) -> None:
    app, client = cauchy(line=False)
    app.cassim_action(f"view:{view}")
    for n in range(12):
        classpad.type_entry(app, f"(x+{n})^2/3")
    app.refresh()
    assert client.bytes_of(app.refresh) < 6_000  # 65,000 before
    app.show_app("spreadsheet")
    tasks_of(app)
    app.refresh()
    one = find_key(app, "1")
    assert one is not None
    assert client.bytes_of(lambda: app.press(one)) < 10_000  # 37,000 before


def test_a_kept_part_of_cauchy_is_drawn_again_when_it_changes() -> None:
    app, _ = cauchy(line=False)
    app.cassim_action("view:handheld")
    classpad.type_entry(app, "1+1")
    classpad.type_entry(app, "2+2")
    first, second = app.history.controls[:2]
    keys = app.keypad.controls
    app.refresh()
    assert app.history.controls[0] is first
    assert app.keypad.controls is keys
    app.choose((1, "result"))
    assert app.history.controls[0] is first
    assert app.history.controls[1] is not second  # highlighted
    app.apply_theme(Appearance(theme_name="Light"))
    assert app.history.controls[0] is not first
    assert app.keypad.controls is not keys


def test_scientifics_key_press_history_sends_only_the_new_key() -> None:
    app, _, _ = scientific.started()
    app.set_view("computer")
    client = Counting()
    client.page.add(app.root)
    app.keylog_open = True
    for _ in range(20):
        app.on_key("1")
    few = client.bytes_of(lambda: app.on_key("1"))
    for _ in range(80):
        app.on_key("1")
    assert client.bytes_of(lambda: app.on_key("1")) < few + 2_000  # 40,000 more before


def test_the_theme_is_worked_out_once() -> None:
    chosen = Appearance(theme_overrides={"Dark": {"accent": "#ff0000"}})
    assert chosen.theme is chosen.theme
    assert chosen.theme.accent == "#ff0000"
    chosen.theme_overrides["Dark"]["accent"] = "#00ff00"  # changed in place, as the dialog does
    assert chosen.theme.accent == "#00ff00"
    assert themed("Dark", {}).accent != "#00ff00"


def test_a_parametric_lines_second_box_is_drawn_as_its_first() -> None:
    """Its look, and no on-screen keyboard over the device (review, 2026-12-30)."""
    app, _ = cauchy(line=True)
    shell: Any = app.shell
    shell.offers = BrowserOffers(touch=True)
    app.cassim_action("view:handheld")
    app.show_app("graph")
    app.refresh()
    first, second = app.graph_rows["y1"][1], app.graph_rows2["y1"]
    assert first.keyboard_type is ft.KeyboardType.NONE
    for name in ("keyboard_type", "border", "content_padding", "text_size", "color"):
        assert getattr(second, name) == getattr(first, name), name
