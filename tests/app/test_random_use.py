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
from cassim.devices.classpad import programs as model
from cassim.devices.classpad import spreadsheet as sheet
from cassim.devices.classpad.ui.app import APP_LABELS, ClassPadApp
from cassim.devices.classpad.ui.tutorials import find_key
from cassim.devices.nspire.ui import app as nspire
from cassim.devices.nspire.ui.state import Mode
from cassim.devices.scientific.keylog import MAX_KEYS

VIEWS = ("computer", "tablet", "handheld")
STEPS = 40
COMPARED = 5  # steps between two comparisons of what is kept with a fresh drawing
SIZES = ((1366, 768), (500, 900), (390, 800), (1000, 700), (1200, 800))  # windows, in pixels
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


def resize_cauchy(app: ClassPadApp, size: tuple[int, int]) -> None:
    page: Any = app.page
    page.width, page.height = size
    app._resized()


def trace_cauchy(app: ClassPadApp) -> None:
    """Open a program's trace, which has the window to itself, or close the one open."""
    if app.tracing is not None:
        app.program._on_trace("trace", "close")
        return
    app.show_app("program")
    asyncio.run(app.program.keep(model.File("p", text="For 1⇒k To 2\nPrint k\nNext")))
    app.program.run(traced=True)


def drawn_afresh(app: ClassPadApp) -> None:
    """What Cauchy keeps between redraws is what it draws with nothing kept, on the page or not."""
    app.refresh()
    parts = (app.history, app.icon_row, app.hard_row, app.keypad, app.keyboard_panel, app.app_tabs)
    kept = [shown_by(part) for part in parts]
    app.kept_pairs, app.kept_keys, app.kept_tabs = Kept(), Kept(), Kept()
    app.refresh()
    assert kept == [shown_by(part) for part in parts]


def use_cauchy(app: ClassPadApp, chance: random.Random) -> object:  # noqa: PLR0911 (one a use)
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
        name, size = chance.choice(list(THEME_NAMES)), chance.choice((0.8, 1.0, 1.5))
        app.apply_theme(Appearance(theme_name=name, text_size=size))
        return name, size
    if kind < 0.36:
        resize_cauchy(app, size := chance.choice(SIZES))
        return size
    if kind < 0.4:
        trace_cauchy(app)
        return "trace"
    if kind < 0.42:
        app.toggle_keypad()
        return "keypad"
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
        for step in range(STEPS):
            done.append(use_cauchy(app, chance))
            tasks_of(app)
            if step % COMPARED == 0:
                drawn_afresh(app)
        app.refresh()
        client.check(app.root)
        drawn_afresh(app)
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
        bar = (app.toolbar, app.sidebar.control)
        kept = [shown_by(part) for part in bar]
        app.kept_toolbar, app.sidebar._kept = Kept(), Kept()
        app.sidebar._pages_from = app.sidebar._variables_from = None
        app.refresh()
        assert kept == [shown_by(part) for part in bar]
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
        app.kept_log, app.keylog_drawn, app.kept_chooser = Kept(), None, Kept()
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


def test_a_full_key_press_history_still_sends_only_the_new_key() -> None:
    """The oldest line goes with nearly every calculation then; the others are kept."""
    app, _, _ = scientific.started()
    app.set_view("computer")
    app.keylog_open = True
    for _ in range(MAX_KEYS // 4 + 3):
        app.keylog.press("1", "1")
        app.keylog.press("+", "Plus")
        app.keylog.press("2", "2")
        app.keylog.press("=", "Equals", ends_line=True)
    app.refresh()
    before = app.log_lines.controls
    app.on_key("1")
    after = app.log_lines.controls
    assert len(after) == len(before)  # the oldest went, a new one started
    assert all(old is new for old, new in zip(before[1:], after[:-1], strict=True))
    app.clear_keylog()
    app.on_key("1")
    assert len(app.log_lines.controls) == 1


def test_the_key_press_historys_hint_follows_the_text_size() -> None:
    app, _, _ = scientific.started()
    app.set_view("computer")
    app.keylog_open = True
    app.refresh()
    hint = app.log_lines.controls[0]
    app.apply_theme(Appearance(text_size=1.5))
    app.refresh()
    larger = app.log_lines.controls[0]
    assert isinstance(hint, ft.Text)
    assert isinstance(larger, ft.Text)
    assert (hint.size, larger.size) == (13, 19.5)


def test_a_window_resized_during_a_trace_has_the_devices_own_keys_after_it() -> None:
    """The view changes at once and the device's drawing only when the trace is closed, so the
    keys of Computer view were kept for the Handheld (review, 2026-12-31)."""
    app = classpad.started(line=False)
    app.set_view("computer", chosen=True)  # so a wide window does not pick another
    resize_cauchy(app, (1366, 768))  # the size it comes back to: the same plan
    app.refresh()
    trace_cauchy(app)
    tasks_of(app)
    assert app.tracing is not None
    resize_cauchy(app, (500, 900))
    app.refresh()
    assert (app.view, app.device) == ("handheld", False)
    resize_cauchy(app, (1366, 768))
    trace_cauchy(app)
    assert app.device
    drawn_afresh(app)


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


def test_a_key_sends_only_its_line_of_a_program() -> None:
    """With the device's keys the box is drawn again for each: not the lines over it."""
    app, fake = handheld_app(412, 840)
    page: Any = fake
    client = Counting()
    client.page.add(app.frame)
    page.update = app.frame.update
    app.state.run_action("add_page", "program")
    fields = {"name": "p", "kind": "Prgm", "language": "python", "library": "none"}
    app.state.finish_form(fields)
    app.state.run_action("box_text", "\n".join(f"x{n} = {n} * 2  # line" for n in range(40)))
    app.refresh()
    app.press("a")
    page.run_queued()
    assert client.bytes_of(lambda: app.press("b")) < 12_000  # 40,000 before


def test_noethers_toolbar_and_sidebar_are_sent_once() -> None:
    app, fake = handheld_app(1200, 800)
    page: Any = fake
    client = Counting()
    client.page.add(app.frame)
    page.update = app.frame.update
    app.state.mode = Mode.COMPUTER
    app.arrange()
    app.refresh()
    toolbar = list(app.toolbar.controls)
    pages = list(app.sidebar.page_list.controls)
    app.press("1")
    page.run_queued()
    assert all(a is b for a, b in zip(toolbar, app.toolbar.controls, strict=True))
    assert all(a is b for a, b in zip(pages, app.sidebar.page_list.controls, strict=True))


def test_scientifics_list_of_lessons_is_not_sent_for_each_key() -> None:
    app, _, _ = scientific.started()
    client = Counting()
    client.page.add(app.root)
    app.on_key("1")
    content = app.panel.content
    assert client.bytes_of(lambda: app.on_key("1")) < 5_500  # 6,800 before
    assert app.panel.content is content
    app.start_lesson()
    assert app.panel.content is not content


@pytest.mark.parametrize("view", ["handheld", "computer"])
def test_cauchys_statistics_sends_only_the_cells_that_change(view: str) -> None:
    app = classpad.started(line=False)
    client = Counting()
    client.page.add(app.root)
    app.cassim_action(f"view:{view}")
    app.show_app("statistics")
    tasks_of(app)
    stat: Any = app.stat
    stat.editor.items["list1"] = [str(n) for n in range(30)]
    app.refresh()
    one = kb.Key("1", "1", 1)
    app.press(one)
    assert client.bytes_of(lambda: app.press(one)) < 4_000  # 49,000 before
    assert client.bytes_of(lambda: stat.move(down=1)) < 5_000
    client.check(app.root)

    def texts() -> list[list[str]]:
        return [[box.content.value for box in row.controls] for row in stat.grid.controls]

    assert texts()[1][:2] == ["2", "1"]
    stat.editor.items["list1"] = ["7", "8"]
    app.refresh()
    assert texts()[1][:2] == ["2", "8"]
    assert texts()[2][:2] == ["3", ""]
    assert len(texts()) == 8
    stat.grid.controls[1].controls[1].on_click(None)  # a kept cell still selects its own place
    assert (stat.editor.column, stat.editor.row) == (0, 1)
    before = stat.names.controls[1]
    app.apply_theme(Appearance(theme_name="Light"))
    assert stat.names.controls[1] is not before
    client.check(app.root)


def test_a_drag_over_cauchys_spreadsheet_sends_only_the_selection() -> None:
    """FR-SHEET-006: each report of a drag drew the whole app, and fell behind the finger."""
    app = classpad.started(line=False)
    client = Counting()
    client.page.add(app.root)
    app.cassim_action("view:handheld")
    app.show_app("spreadsheet")
    tasks_of(app)
    view = app.sheet
    for row in range(8):
        view.sheet.put((0, row), str(row))
        view.sheet.cell((0, row)).settle()
    app.refresh()
    _, _, scale = view._size()

    def finger(row: int) -> Any:
        x, y = sheet.HEAD_W + sheet.COLUMN_W / 2, sheet.ROW_H * (row + 1.5)
        return SimpleNamespace(local_position=ft.Offset(x * scale, y * scale))

    drawn: list[int] = []
    draw = app._draw_keyboard
    app._draw_keyboard = lambda: (drawn.append(1), draw())  # ty: ignore[invalid-assignment]
    view._pan_down(finger(0))
    view._drag_start(finger(0))
    drawn.clear()
    assert 0 < client.bytes_of(lambda: view._drag(finger(3))) < 1_500  # 9,300 before
    assert client.bytes_of(lambda: view._drag(finger(3))) == 0  # the same cell
    assert view.cursor.selection() == ((0, 0), (0, 3))
    assert view.status.value == "A1:A4"
    client.check(app.root)
    assert drawn == []
    view.drop()
    assert drawn == [1]  # the rest of the page, once
    client.check(app.root)
