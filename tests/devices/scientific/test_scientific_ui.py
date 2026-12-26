"""The CASSim Scientific view, run headless against a stand-in shell.

Requirements: FR-FX-DSP-001, FR-FX-DSP-002, FR-FX-SHR-001, FR-FX-SHR-002, FR-TUT-001,
FR-TUT-002, FR-TUT-005, FR-FX-UI-001 to -004, FR-FX-UI-007 (phones).
Cited: FR-FX-UI-001 FR-FX-UI-002 FR-FX-UI-003 FR-FX-UI-004 FR-FX-UI-007 FR-TUT-003.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable, Coroutine
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import flet as ft
import flet.canvas as cv
import pytest

from cassim.app.appearance import APPEARANCE_KEY, LIKE_CALCULATOR, Appearance, load_appearance
from cassim.app.cutout import CUTOUT_KEY
from cassim.app.shell import BrowserOffers, Shell
from cassim.app.sizes import DIALOG_MARGIN
from cassim.app.theme import SCREEN_MATCHING, THEMES, contrast
from cassim.devices.scientific import keys as k
from cassim.devices.scientific import layouts, menu_hints
from cassim.devices.scientific.examples import EXAMPLES
from cassim.devices.scientific.keylog import KeyLog
from cassim.devices.scientific.layout import Frac, Sqrt, Text
from cassim.devices.scientific.layouts import LAYOUTS
from cassim.devices.scientific.state import ScientificState
from cassim.devices.scientific.ui import app as ui
from cassim.devices.scientific.ui import render
from cassim.devices.scientific.ui.app import BASE_WIDTH, PANEL_WIDTH, ScientificApp
from cassim.devices.scientific.ui.skins import SKINS


class FakePage:
    def __init__(self, width: float = 1366, height: float = 650) -> None:
        self.width = width
        self.height = height
        self.fonts: dict[str, str] = {}
        self.controls: list[ft.Control] = []
        self.tasks: list[Coroutine[Any, Any, Any]] = []
        self.dialogs: list[object] = []
        self._dialogs = SimpleNamespace(controls=[])
        self.title = ""
        self.padding = 0
        self.bgcolor = ""
        self.theme_mode = None
        self.on_keyboard_event: Callable[..., None] | None = None
        self.on_resize: Callable[..., None] | None = None

    def add(self, control: ft.Control) -> None:
        self.controls.append(control)

    def update(self) -> None:
        pass

    def run_task(self, handler: Callable[..., Coroutine[Any, Any, Any]], *args: object) -> None:
        self.tasks.append(handler(*args))

    def run_tasks(self) -> None:
        tasks, self.tasks = self.tasks, []
        for task in tasks:
            asyncio.run(task)

    def drop_tasks(self) -> None:
        for task in self.tasks:
            task.close()
        self.tasks = []

    def show_dialog(self, dialog: object) -> None:
        self.dialogs.append(dialog)

    def pop_dialog(self) -> None:
        if self.dialogs:
            self.dialogs.pop()


class FakeShell:
    def __init__(self, page: FakePage, route: str = "") -> None:
        self.page = page
        self.route = route
        self.home: Callable[[], None] | None = lambda: None
        self.update_label = "Check for updates"
        self.changed: Callable[[], None] = lambda: None
        self.store: dict[str, str] = {}
        self.notices: list[tuple[str, str]] = []
        self.copied: list[str] = []
        self.saved: list[tuple[str, str]] = []
        self.picked: str | None = None
        self.asked: list[tuple[str, ...]] = []  # what each file picker offered
        self.shared: dict[str, str] = {}  # shell-wide keys, such as the shared theme
        self.appearance = Appearance()
        self.appearance_saved = False
        self.avoid_cutout = False  # the shell's shared Avoid cutout (`cassim.app.cutout`)

    def toggle_avoid_cutout(self) -> bool:
        self.avoid_cutout = not self.avoid_cutout
        self.shared[CUTOUT_KEY] = "on" if self.avoid_cutout else "off"
        return self.avoid_cutout

    async def read(self, key: str) -> str | None:
        return self.store.get(key)

    async def read_kept(self, key: str, *_also: str) -> str | None:
        return await self.read(key)

    async def load_appearance(self) -> str:
        async def read_global(key: str) -> str | None:
            return self.shared.get(key)

        loaded = await load_appearance(read_global)
        self.appearance, self.appearance_saved = loaded.appearance, loaded.saved
        return loaded.error

    def save_appearance(self, appearance: Appearance) -> None:
        self.appearance, self.appearance_saved = appearance, True
        self.shared[APPEARANCE_KEY] = appearance.dumps()

    def read_failed(self, key: str) -> bool:
        return False

    async def written(self, *keys: str) -> bool:
        return True

    def write(self, key: str, text: str) -> None:
        self.store[key] = text

    def remove(self, key: str) -> None:
        self.store.pop(key, None)

    def notice(self, title: str, message: str) -> None:
        self.notices.append((title, message))

    def copy(self, text: str) -> None:
        self.copied.append(text)

    def link(self, fragment: str) -> str:
        return f"https://example.test/#/{fragment}"

    async def save_file(self, name: str, text: str, title: str = "") -> None:
        self.saved.append((name, text))

    async def pick_file(self, extensions: tuple[str, ...], title: str = "") -> str | None:
        self.asked.append(extensions)
        return self.picked

    def confirm(self, title: str, message: str, action: str, accept) -> None:
        asyncio.run(accept())

    share_link = Shell.share_link  # the real dialog, on this shell's page

    def help(self, page: str = "") -> None: ...
    def about(self) -> None: ...
    def activate_update(self) -> None: ...


def started(
    page: FakePage | None = None,
    route: str = "",
    store: dict[str, str] | None = None,
    shared: dict[str, str] | None = None,
):
    page = page or FakePage()
    shell = FakeShell(page, route)
    shell.store.update(store or {})
    shell.shared.update(shared or {})
    app = ScientificApp(shell)  # ty: ignore[invalid-argument-type]
    asyncio.run(app.start())
    return app, shell, page


def keyboard(app: ScientificApp, key: str, **mods: bool) -> None:
    event = SimpleNamespace(
        key=key,
        shift=mods.get("shift", False),
        ctrl=mods.get("ctrl", False),
        alt=mods.get("alt", False),
        meta=mods.get("meta", False),
    )
    app.on_keyboard(event)  # ty: ignore[invalid-argument-type]


def test_mount_and_start() -> None:
    app, _, page = started()
    assert page.title == "CASSim Scientific"
    assert page.controls == [app.root]
    assert page.on_keyboard_event == app.on_keyboard
    drawn = {key.id for key in app.layout.all_keys()}
    assert set(app.key_controls) == drawn  # FR-FX-DSP-001: every key is drawn
    app.unmount()
    assert page.on_keyboard_event is None
    assert page.controls == []


def _row_widths(app: ScientificApp) -> list[float]:
    column = app.calculator.content
    assert isinstance(column, ft.Column)
    widths = []
    for row in column.controls:
        if isinstance(row, ft.Row) and row.width and len(row.controls) >= 4:
            total = 0.0
            for cell in row.controls:
                face = cell.controls[-1] if isinstance(cell, ft.Column) else cell
                if isinstance(face, ft.Semantics):
                    face = face.content
                assert isinstance(face, ft.Container)  # a key, or a gap's spacer
                total += face.width or 0
            total += row.spacing * (len(row.controls) - 1)
            widths.append(total - row.width)
    return widths


def _drawn_keys(app: ScientificApp) -> list[tuple[str, float]]:
    """(key id, width) of every key face drawn."""
    return [(key_id, face.width or 0) for key_id, face in app.key_controls.items()]


@pytest.mark.parametrize("layout", LAYOUTS, ids=lambda layout: layout.id)
@pytest.mark.parametrize("size", [(360, 500), (1366, 650), (2560, 1400)])
def test_key_legends_stay_inside_their_key(layout, size: tuple[int, int]) -> None:
    """Legends such as sin⁻¹ D or ab/c⇔d/c Y ran into the gap between keys. As in the design
    mockup they are inset from the key's edges; a pair that would not fit is made smaller."""
    app, _, page = started(FakePage(*size))
    app.set_layout(layout.id)
    scale = app.scale
    for key_id, width in _drawn_keys(app):
        key = app.shown_layout.key(key_id)
        if not (key.shift_label or key.alpha_label):
            continue
        size_ = ui.legend_font_size(key.shift_label, key.alpha_label, width, scale)
        needed = (len(key.shift_label) + len(key.alpha_label)) * ui.LEGEND_ADVANCE * size_
        if key.shift_label and key.alpha_label:
            needed += ui.LEGEND_GAP * scale
        assert needed <= width - 2 * ui.LEGEND_INSET * scale + 1e-9, (layout.id, key_id, scale)
        assert size_ >= ui.LEGEND_MIN * scale
    page.drop_tasks()


def test_legends_keep_the_design_size_when_they_fit() -> None:
    assert ui.legend_font_size("STO", "", 51, 1.0) == ui.LEGEND_SIZE
    assert ui.legend_font_size("ab/c⇔d/c", "Y", 51, 1.0) < ui.LEGEND_SIZE


@pytest.mark.parametrize(("width", "height"), [(1366, 650), (1920, 935), (800, 600), (390, 760)])
def test_the_keypad_fits_the_calculator(width: float, height: float) -> None:
    """The review's bug: six-key rows were wider than the calculator, so ln, tan and M+ were
    cut off. Every row must fit inside the body at every size."""
    for layout in LAYOUTS:
        app, _, page = started(FakePage(width, height))
        app.set_layout(layout.id)
        overflow = _row_widths(app)
        assert overflow, layout.id
        assert all(excess <= 0.5 for excess in overflow), (layout.id, overflow)
        page.drop_tasks()


def test_the_calculator_scales_to_the_window() -> None:
    """FR-FX-DSP-001: the whole calculator fits a Chromebook-sized window."""
    for layout in LAYOUTS:
        app, _, page = started(FakePage(1366, 650))
        app.set_layout(layout.id)
        assert app.layout_height() * app.scale <= page.height - ui.BAR_HEIGHT, layout.id
        page.drop_tasks()
    small, _, _ = started(FakePage(360, 500))  # a phone: smaller keys rather than scrolling
    assert small.layout_height() * small.scale <= 500 - ui.BAR_HEIGHT
    big, _, _ = started(FakePage(2560, 1400))
    assert big.scale == ui.MAX_SCALE
    assert BASE_WIDTH * big.scale > BASE_WIDTH


def test_keypad_clicks_and_annunciators() -> None:
    """FR-FX-DSP-002."""
    app, _, page = started()
    for key in (k.SHIFT,):
        app.on_key(key)
    assert app.state.annunciators()["S"]
    for key in ("9", k.AC, "2", k.FRAC, "3", k.EQ):
        app.on_key(key)
    assert app.state.answer_text() == "2⌟3"
    page.drop_tasks()


def test_keyboard_input() -> None:
    """FR-FX-UI-004: typing, shortcuts and the modifier keys."""
    app, shell, page = started()
    keyboard(app, "2")
    keyboard(app, "Slash", ctrl=True)
    keyboard(app, "3")
    keyboard(app, "Arrow Right")
    keyboard(app, "Equal", shift=True)  # +
    keyboard(app, "r")
    keyboard(app, "2")
    keyboard(app, "Enter")
    assert app.state.display().text() == "2⌟3+√2\n2.080880229"  # surds are decimals
    keyboard(app, "c", ctrl=True)
    assert shell.copied == ["2.080880229"]
    keyboard(app, "F1")
    keyboard(app, "9")
    assert app.state.menu == "clr"
    keyboard(app, "Escape")
    assert app.state.screen == "calc"
    keyboard(app, "Numpad 7")
    assert app.state.display().text() == "7"
    page.drop_tasks()


def test_keyboard_in_verify_mode_types_equals() -> None:
    app, _, page = started()
    for key in (k.MODE, "3", "2"):
        app.on_key(key)
    keyboard(app, "Equal")
    keyboard(app, "2")
    keyboard(app, "Enter")
    assert app.state.answer_text() == "TRUE"
    page.drop_tasks()


def test_keys_are_ignored_while_a_dialog_is_open() -> None:
    app, _, page = started()
    page._dialogs.controls.append(SimpleNamespace(open=True))
    keyboard(app, "5")
    assert app.state.display().text() == ""


def test_keys_are_ignored_while_a_menu_is_open() -> None:
    """An arrow key that moves through the Doc menu must not also move the entry's cursor."""
    app, _, page = started()
    opened, closed = app.doc_menu.on_open, app.doc_menu.on_close
    assert callable(opened)
    assert callable(closed)
    opened(None)
    keyboard(app, "5")
    assert app.state.display().text() == ""
    closed(None)
    keyboard(app, "5")
    assert app.state.display().text() == "5"
    page.drop_tasks()


def test_hide_menu_bar_and_escape() -> None:
    """FR-FX-UI-002: presentation mode, with Esc bringing the bar back."""
    app, _, page = started()
    app.toggle_menu_bar()
    assert not app.top_bar.visible
    assert app.restore_button.visible
    keyboard(app, "Escape")
    assert app.top_bar.visible
    page.drop_tasks()


@pytest.mark.parametrize("size", [(412, 915), (360, 800)])
def test_the_display_label_keeps_clear_of_the_restore_button_on_a_phone(
    size: tuple[int, int],
) -> None:
    """Roadmap 0.4.2: on a phone the calculator reaches the page's top right, where the button
    that brings the menu bar back sits; its NATURAL DISPLAY label moves left, clear of it."""
    app, _, page = started(FakePage(*size))
    assert app.badge_clear == 0
    app.toggle_menu_bar()
    label_right = (size[0] - ui.BASE_WIDTH * app.scale) / 2 + 14 * app.scale
    assert label_right + app.badge_clear >= ui.RESTORE_INSET + ui.RESTORE_SIZE
    assert app.badge_room.padding == ft.Padding.only(right=app.badge_clear)
    app.toggle_menu_bar()
    assert app.badge_clear == 0
    page.drop_tasks()


def test_a_computers_display_label_stays_put_with_the_menu_bar_hidden() -> None:
    app, _, page = started()  # the calculator and its second column: clear of the corner
    app.toggle_menu_bar()
    assert app.badge_clear == 0
    page.drop_tasks()


def test_status_chips() -> None:
    """FR-FX-UI-001: the chips show the mode, angle and input, and change them."""
    app, _, page = started()
    app.cycle_angle()
    assert app.state.setup.angle == "RAD"
    label = app.angle_chip.content
    assert isinstance(label, ft.Text)
    assert label.value == "Rad"
    app.toggle_io()
    assert app.state.setup.input == "line"
    app.on_key(k.MODE)  # what the chip's click does
    assert app.state.menu == "mode"
    page.drop_tasks()


@pytest.mark.parametrize("name", list(SKINS))
def test_appearance_follows_the_shared_theme(name: str) -> None:
    """SDD-15 section 7.1: the theme chosen in any app (or on Home) is the one drawn here,
    and the page, bar and chips use the shared theme's colours."""
    app, shell, page = started()
    dialog = app.open_appearance()
    dialog.select(name)
    assert page.bgcolor == THEMES[name].background  # previewed before Save
    dialog.save.on_click(None)
    assert json.loads(shell.shared[APPEARANCE_KEY])["theme_name"] == name
    assert "theme" not in json.loads(shell.store["prefs"])
    again, _, page2 = started(shared=shell.shared)
    assert page2.bgcolor == THEMES[name].background
    assert again.appearance.theme_name == name
    assert again.skin.lcd == SCREEN_MATCHING[name]["screen"]  # the display matches the theme
    page.drop_tasks()
    page2.drop_tasks()


@pytest.mark.parametrize("name", list(THEMES))
def test_the_display_can_look_like_the_calculator(name: str) -> None:
    """Appearance > Calculator screen > Like the calculator: the display keeps the device's
    light LCD colours in every theme (Simon, 2026-12-18)."""
    app, shell, page = started()
    dialog = app.open_appearance()
    dialog.select(name)
    dialog.choose_screen(LIKE_CALCULATOR)
    assert app.skin.lcd == SKINS[name].lcd  # previewed before Save
    dialog.save.on_click(None)
    saved = json.loads(shell.shared[APPEARANCE_KEY])
    assert saved["calculator_screen"] == LIKE_CALCULATOR
    again, _, page2 = started(shared=shell.shared)
    assert again.skin.lcd == SKINS[name].lcd
    assert again.skin.lcd_text == SKINS[name].lcd_text
    page.drop_tasks()
    page2.drop_tasks()


def test_cancel_puts_the_saved_theme_back() -> None:
    app, shell, page = started()
    dialog = app.open_appearance()
    dialog.select("Light")
    assert page.bgcolor == THEMES["Light"].background
    dialog.cancel.on_click(None)
    assert page.bgcolor == THEMES["Dark"].background
    assert APPEARANCE_KEY not in shell.shared
    page.drop_tasks()


def test_an_older_scientific_theme_becomes_the_shared_one_once() -> None:
    """Before SDD-15 this app saved its own theme; with no shared theme saved, it is kept."""
    store = {"prefs": json.dumps({"theme": "Light"})}
    app, shell, page = started(store=store)
    assert app.appearance.theme_name == "Light"
    assert json.loads(shell.shared[APPEARANCE_KEY])["theme_name"] == "Light"
    shared = {APPEARANCE_KEY: Appearance("High contrast").dumps()}
    again, _, page2 = started(store=store, shared=shared)
    assert again.appearance.theme_name == "High contrast"  # a shared choice wins
    page.drop_tasks()
    page2.drop_tasks()


@pytest.mark.parametrize("name", list(THEMES))
def test_light_menu_bar_follows_the_theme(name: str) -> None:
    """SDD-15 gap 17: the bar was dark even in Light."""
    app, _, page = started(shared={APPEARANCE_KEY: Appearance(name).dumps()})
    assert app.top_bar.bgcolor == THEMES[name].background
    assert contrast(app.skin.bar_text, app.top_bar.bgcolor) >= 4.5
    page.drop_tasks()


def test_autosave_and_restore() -> None:
    """FR-FX-SHR-001: the calculator comes back after a reload."""
    app, shell, page = started()
    for key in (k.SHIFT, k.MODE, "4", "7", k.MPLUS, "3", k.ADD, "4", k.EQ):
        app.on_key(key)
    page.run_tasks()
    assert "autosave" in shell.store
    again, _, _ = started(store=shell.store)
    assert again.state.setup.angle == "RAD"
    assert float(again.state.variables["M"]) == 7
    assert again.state.display().text() == "3+4\n7"


def test_share_link_opens_on_start() -> None:
    """FR-FX-SHR-002: a link fills the calculator and wins over the autosave."""
    shared = ScientificState()
    for key in (k.MODE, "2", "1", "4", k.EQ, "6", k.EQ):
        shared.press(key)
    fragment = shared.share_fragment()
    app, _, _ = started(route=f"/{fragment}", store={"autosave": ScientificState().dumps()})
    assert app.state.mode == "STAT"
    assert len(app.state.stat_rows) == 2
    broken, shell, _ = started(route="/doc=broken!!")
    assert shell.notices
    assert broken.state.mode == "COMP"


def save_under(page: FakePage, name: str) -> None:
    """Type `name` into the Save as dialog and press Save."""
    dialog: Any = page.dialogs[-1]
    dialog.content.controls[1].value = name
    dialog.actions[-1].on_click(None)  # Save, last (Material order)
    page.run_tasks()


def test_open_and_save_use_app_storage_and_files_are_import_and_export() -> None:
    """FR-FX-SHR-006, FR-DOC-010 (decision 0033): Save and Open keep calculations by name in
    the app's storage; only Import file and Export file touch a file on disk."""
    app, shell, page = started()
    labels = [
        "|" if isinstance(item, ft.Divider) else str(getattr(item, "content", ""))
        for item in app.doc_menu.controls
    ]
    assert labels[:9] == [
        "New",
        "Open…",
        "Save",
        "Save as…",
        "|",
        "Import file…",
        "Export file…",
        "Share link…",
        "|",
    ]  # SDD-15 section 9.4
    assert not app.saved.dirty()  # a first visit has nothing to lose
    for key in ("5", k.EQ):
        app.on_key(key)
    assert app.saved.dirty()
    app.open_share_link()
    assert page.dialogs

    app.save()  # never saved: asks for a name
    save_under(page, "Homework")
    assert not shell.saved  # nothing was downloaded
    assert "doc:Homework" in shell.store
    assert shell.notices[-1][0] == "Saved"
    assert app.doc_name == "Homework"
    assert not app.saved.dirty()

    for key in (k.AC, "9", k.EQ):
        app.on_key(key)
    app.save_as()
    save_under(page, "Other")
    app.open_saved()  # the saved calculations, newest first
    rows: Any = page.dialogs[-1]
    assert [row.title.value for row in rows.content.controls] == ["Other", "Homework"]
    rows.content.controls[1].on_click(None)
    page.run_tasks()
    assert app.doc_name == "Homework"
    assert app.state.answer_text() == "5"

    asyncio.run(app.export_file())
    name, text = shell.saved[-1]
    assert name == "Homework.s.cassim"  # decision 0049

    shell.picked = text.replace('"Homework"', '"From a file"')
    app.import_file()
    page.run_tasks()
    assert app.doc_name == "From a file"
    assert shell.asked[-1] == ("cassim", "json")  # new `.s.cassim` and old `.cassim.json`
    assert app.saved.current.stored is None  # an imported file is saved nowhere here yet
    assert app.state.answer_text() == "5"
    shell.picked = json.dumps({"format": "cassim-document", "schema": 5, "device": "nspire"})
    app.import_file()
    page.run_tasks()
    # the app by its own name (decision 0048), said as Noether and Cauchy say it
    assert "this document is for Noether, not Scientific" in shell.notices[-1][1]
    page.drop_tasks()


def test_the_saved_name_survives_a_reload() -> None:
    """FR-FX-SHR-001, FR-DOC-010: the autosave keeps which saved calculation is open."""
    app, shell, page = started()
    app.on_key("5")
    app.save()
    save_under(page, "Homework")
    again, _, other_page = started(store=shell.store)
    assert again.doc_name == "Homework"
    assert again.saved.name == "Homework"
    page.drop_tasks()
    other_page.drop_tasks()


def test_reset_all_and_examples() -> None:
    app, _, page = started()
    app.load_example(0)
    assert app.state.mode == "STAT"
    app.confirm_reset()
    assert app.state.mode == "COMP"
    page.drop_tasks()


def test_guide_me_lesson() -> None:
    """FR-TUT-001 to -003 in the view: the keypad is not locked, a wrong key only hints;
    FR-TUT-008: the student's calculation is never saved over and comes back."""
    app, shell, page = started()
    for key in ("4", "2"):
        app.on_key(key)
    app.lesson_index = 0  # reset
    app.start_lesson()
    assert app._target_key() == k.SHIFT
    app.on_key("7")
    assert not app.feedback_ok
    assert app.state.display().text() != "7"
    for key in (k.SHIFT, "9", "3", k.EQ, k.AC):
        app.on_key(key)
    assert app.session is not None
    assert app.session.is_complete
    assert "reset" in app.completed
    assert "autosave" not in shell.store or "42" in shell.store["autosave"]
    app.stop_lesson()
    assert app.state.display().text() == "42"  # the student's work is back
    page.drop_tasks()


def test_back_and_skip() -> None:
    app, _, page = started()
    app.lesson_index = [lesson.id for lesson in app.lessons].index("fractions")
    app.start_lesson()
    app.lesson_skip()
    app.lesson_skip()
    assert app.state.display().text() == "2⌟□"
    app.lesson_back()
    assert app.state.display().text() == "□⌟□"
    page.drop_tasks()


def test_a_complete_lesson_has_no_skip_step() -> None:
    """Roadmap 0.4.2: once every step is done there is no step to skip."""
    app, _, page = started()
    app.lesson_index = [lesson.id for lesson in app.lessons].index("fractions")
    app.start_lesson()

    def labels() -> list[str]:
        return [str(button.content) for button in app._step_buttons().controls]

    assert "Skip step" in labels()
    session = app.session
    assert session is not None
    while not session.is_complete:
        app.lesson_skip()
    assert "Skip step" not in labels()
    assert labels() == ["Back", "Restart", "End"]
    page.drop_tasks()


def test_show_me_plays_the_lesson(monkeypatch: pytest.MonkeyPatch) -> None:
    """FR-TUT-005: Show me presses the keys itself."""
    monkeypatch.setattr(ui, "DEMO_STEP", 0.0)
    monkeypatch.setattr(ui, "DEMO_NEW_STEP", 0.0)
    app, _, page = started()
    app.set_tutorial_mode("show")
    app.lesson_index = [lesson.id for lesson in app.lessons].index("prime")
    app.start_lesson()
    page.drop_tasks()  # the playback the button scheduled; run it directly
    asyncio.run(app._play())
    page.drop_tasks()
    assert app.state.answer_text() == "2×3×5²×7"


def test_test_me() -> None:
    """FR-TUT-005: no glow; Check says right or wrong."""
    app, _, page = started()
    app.set_tutorial_mode("test")
    app.lesson_index = [lesson.id for lesson in app.lessons].index("prime")
    app.start_lesson()
    assert app._target_key() is None
    app.check_test()
    assert not app.feedback_ok
    for key in ("3", "6", "0", k.EQ, k.SHIFT, k.DMS):
        app.on_key(key)
    app.check_test()
    assert app.feedback_ok
    assert "prime" in app.completed
    page.drop_tasks()


def test_dialogs_open() -> None:
    app, _, page = started()
    for opener in (app.open_settings, app.open_appearance, app.open_shortcuts, app.save_as):
        opener()
    assert len(page.dialogs) == 4


def test_the_saved_calculator_shows_from_the_first_drawing() -> None:
    """FR-FX-UI-005: the page is first sent with the saved calculator's name and keys, not with
    the default fx-82's, which flashed before them."""
    sent: list[tuple[str, bool]] = []
    built: list[ScientificApp] = []

    class SendingPage(FakePage):
        def add(self, control: ft.Control) -> None:
            super().add(control)
            self.update()

        def update(self) -> None:
            if self.controls:
                app = built[0]
                sent.append((str(app.model_label.value), "SETUP" in app.key_controls))

    page = SendingPage()
    shell = FakeShell(page)
    shell.store["prefs"] = json.dumps({"layout": "el531"})
    built.append(ScientificApp(shell))  # ty: ignore[invalid-argument-type]
    asyncio.run(built[0].start())
    assert built[0].model_label.value != "fx-82"
    assert sent
    assert set(sent) == {(built[0].model_label.value, True)}


def test_appearance_chooses_a_calculator() -> None:
    """FR-FX-UI-005: the choice draws that calculator's keys, switches a linear calculator's
    display, and is remembered."""
    app, shell, page = started()
    app.set_layout("el531")
    assert app.shown_layout.id == "el531"
    assert "SETUP" in app.key_controls  # the SET UP key
    assert app.state.setup.input == "line"
    assert json.loads(shell.store["prefs"])["layout"] == "el531"
    again, _, page2 = started(store=shell.store)
    assert again.layout.id == "el531"
    assert "SETUP" in again.key_controls
    page.drop_tasks()
    page2.drop_tasks()


def test_layout_keys_type_on_the_calculator() -> None:
    app, _, page = started()
    app.set_layout("sx2")
    app.on_layout_key(app.layout.key("FACTORIAL"))  # x! has its own key here
    assert app.state.display().text() == "!"
    app.on_key(k.AC)
    for key_id in ("5", "FACTORIAL", k.EQ):
        app.on_layout_key(app.layout.key(key_id))
    assert app.state.answer_text() == "120"
    page.drop_tasks()


def test_guide_me_on_another_keypad() -> None:
    """FR-TUT-001 to -003: the glow, the wording and the checks follow the chosen keys."""
    app, _, page = started()
    app.set_layout("sx2")
    app.lesson_index = 0  # reset: SHIFT 9 3 = AC
    app.start_lesson()
    assert app.shown_layout.id == "sx2"
    assert app._target_face() == "2nd"
    app.on_layout_key(app.layout.key("7"))
    assert not app.feedback_ok
    assert "2nd" in app.feedback
    app.on_layout_key(app.layout.key("SHIFT"))
    assert app._target_face() == "9"
    for key_id in ("9", "3", k.EQ, k.AC):
        app.on_layout_key(app.layout.key(key_id))
    assert app.session is not None
    assert app.session.is_complete
    page.drop_tasks()


def test_a_modifier_waits_for_the_next_key() -> None:
    """On the EL-531, 2ndF then x² is x⁻¹: the lesson only judges the pair."""
    app, _, page = started()
    app.set_layout("el531")
    app.on_layout_key(app.layout.key("SHIFT"))
    assert app.pending == [k.SHIFT]
    app.on_layout_key(app.layout.key(k.X2))
    assert app.pending == []
    assert app.state.display().text() == "⁻¹"
    page.drop_tasks()


def test_a_calculator_offers_only_its_own_lessons() -> None:
    """FR-FX-UI-005: the HP 10s has no TABLE, so it has no TABLE lesson; its lessons use its keys
    and stay on them."""
    app, _, page = started()
    app.lesson_index = [lesson.id for lesson in app.lessons].index("stddev")
    app.set_layout("hp10s")
    assert "table" not in [lesson.id for lesson in app.lessons]
    assert app.lesson.id == "stddev"  # the same lesson, in the HP's keys
    app.start_lesson()
    assert app.shown_layout.id == "hp10s"
    assert app._target_face() == "MODE"
    page.drop_tasks()


# Test me for "reset" on each calculator, by its keypad (canonical keys, planned on the layout)
# and by the computer keyboard. The EL-531's M-CLR has no keyboard shortcut.
RESET_BY_KEYPAD = {
    "casio": [k.SHIFT, "9", "1", k.EQ, k.AC],
    "sx2": [k.SHIFT, "9", "1", k.EQ, k.AC],
    "ms": [k.SHIFT, k.MODE, "2", k.EQ],
    "sharp": ["MCLR", "0"],
}
RESET_BY_KEYBOARD = {
    "casio": ["F1", "9", "1", "Enter", "Escape"],
    "sx2": ["F1", "9", "1", "Enter", "Escape"],
    "ms": ["F1", ("m", {"ctrl": True}), "2", "Enter"],
}


@pytest.mark.parametrize("layout", LAYOUTS, ids=lambda layout: layout.id)
@pytest.mark.parametrize("how", ["keypad", "keyboard"])
def test_reset_test_passes_on_every_calculator_by_keypad_or_keyboard(layout, how: str) -> None:
    """Test me for "reset" is judged on the calculator, not the keys: it passes on every
    calculator (a linear one resets to LineIO), whether the keys are clicked or typed."""
    if how == "keyboard" and layout.dialect not in RESET_BY_KEYBOARD:
        pytest.skip("M-CLR has no keyboard shortcut")
    if layout.dialect == "ti":
        pytest.skip("the TI MultiView has no lessons yet")
    app, _, page = started()
    app.set_layout(layout.id)
    app.set_tutorial_mode("test")
    app.lesson_index = [lesson.id for lesson in app.lessons].index("reset")
    app.start_lesson()
    assert float(app.state.variables["A"]) == 5  # the test's own starting mess
    app.check_test()
    assert not app.feedback_ok
    if how == "keyboard":
        for name in RESET_BY_KEYBOARD[layout.dialect]:
            key, mods = name if isinstance(name, tuple) else (name, {})
            keyboard(app, key, **mods)
    else:
        steps = layouts.plan(app.shown_layout, RESET_BY_KEYPAD[layout.dialect])
        assert steps is not None
        for step in steps:
            for key in step.presses:
                app.on_layout_key(key)
    app.check_test()
    assert app.feedback_ok, (layout.id, how, app.feedback)
    page.drop_tasks()


def _texts(control: object) -> list[str]:
    found = []
    if isinstance(control, ft.MenuItemButton):
        return found  # an item's label and the key beside it are the menu's, not the title's
    if isinstance(control, ft.Text) and isinstance(control.value, str):
        found.append(control.value)
    if isinstance(control, ft.Container) and control.data in ("✓", "●", ""):
        found.append(control.data)  # a menu's mark, drawn as an icon
    for name in ("content", "controls"):
        child = getattr(control, name, None)
        for item in child if isinstance(child, list) else [child] if child is not None else []:
            found.extend(_texts(item))
    return found


@pytest.mark.parametrize(
    ("layout_id", "title"),
    [("fx82", "fx-82"), ("sx2", "SX-II"), ("el531", "EL-531"), ("hp10s", "10s")],
)
def test_calculator_title_names_the_series(layout_id: str, title: str) -> None:
    """The title on the calculator names the class of calculator its keys follow."""
    app, _, page = started()
    app.set_layout(layout_id)
    assert "".join(_texts(app.calculator)).startswith(f"CASSim Scientific ({title})")
    page.drop_tasks()


def test_the_calculators_are_a_menu_in_the_bar_and_in_the_title() -> None:
    """The bar's menu and the name in the title on the calculator both list every calculator,
    with ● by the one showing; the title's CASSim is the CASSim menu (Simon, 2026-12-04)."""
    app, _, page = started()
    assert app.model_label.value == "fx-82"
    assert [item.content for item in app.model_menu.controls] == [x.series for x in LAYOUTS]
    marks = [mark(item) for item in app.model_menu.controls]
    assert marks == ["●", "", "", "", "", ""]
    assert [item.content for item in app.badge_model.controls] == [x.series for x in LAYOUTS]
    assert [mark(item) for item in app.badge_model.controls] == marks
    target = LAYOUTS[4]
    app.badge_model.controls[4].on_click(None)
    assert app.layout is target
    assert app.model_label.value == app.badge_model_face.value == target.series
    assert mark(app.model_menu.controls[4]) == "●"
    app.model_menu.controls[1].on_click(None)
    assert app.layout is LAYOUTS[1]
    title = app.calculator.content.controls[0].controls[0]
    assert "".join(_texts(title)) == f"CASSim Scientific ({LAYOUTS[1].series})"
    for badge in (app.badge_cassim, app.badge_model):  # Back closes them (SDD-15 section 8.5)
        assert isinstance(badge, ft.SubmenuButton)
    assert [item.data for item in app.badge_cassim.controls if item.data] == [
        item.data for item in app.cassim_menu.controls if isinstance(item, ft.MenuItemButton)
    ]
    page.drop_tasks()


def test_the_ti_variable_key_is_drawn_as_printed() -> None:
    """x with yzt raised and abc lowered beside it, not the three in a row."""
    app, _, page = started()
    app.set_layout("ti30xs")
    face = app.key_controls["VAR"]
    assert _texts(face) == ["x", "yzt", "abc"]
    page.drop_tasks()


def menu_item(app: ScientificApp, label: str) -> Any:
    """The CASSim menu's item with `label`, or None."""
    return next(
        (
            c
            for c in app.cassim_menu.controls
            if isinstance(c, ft.MenuItemButton) and c.content == label
        ),
        None,
    )


def mark(item: Any) -> str:
    """The ✓ or ● drawn before a menu item's label ("" when off)."""
    return item.leading.data


def test_a_phone_hides_the_tutorials_and_fills_the_screen() -> None:
    """On a phone the tutorials start hidden (whatever was saved), the calculator fills the
    width and its keys grow to use the height; CASSim ▸ Tutorials brings them back in the box
    over the calculator, which keeps its size."""
    store = {"prefs": json.dumps({"panel": True})}
    app, shell, page = started(FakePage(390, 844), store=store)
    assert app.phone
    assert not app.panel_open
    assert not app.panel.visible
    assert app.calculator.width == pytest.approx(390 - 8, abs=2)  # the width, less a thin margin
    assert app.stretch > 1.2
    assert not app.angle_chip.visible
    assert not app.panel_button.visible
    assert mark(menu_item(app, "Tutorials")) == ""  # SDD-15 section 6: ✓ when shown
    stretch = app.stretch
    menu_item(app, "Tutorials").on_click(None)
    assert app.panel_open
    assert not app.panel.visible  # not below the calculator: over it
    assert app.lesson_box.visible
    assert app.stretch == stretch  # the calculator keeps the whole screen
    assert mark(menu_item(app, "Tutorials")) == "✓"
    assert json.loads(shell.store["prefs"])["panel"] is True  # a phone keeps the saved choice
    page.drop_tasks()


def test_tutorials_show_and_hide_from_the_menu_on_a_computer() -> None:
    app, shell, page = started()
    assert not app.phone
    assert app.panel_open
    assert mark(menu_item(app, "Tutorials")) == "✓"
    menu_item(app, "Tutorials").on_click(None)
    assert not app.panel.visible
    assert mark(menu_item(app, "Tutorials")) == ""
    assert json.loads(shell.store["prefs"])["panel"] is False
    page.drop_tasks()


def test_an_installed_phone_can_avoid_the_cutout() -> None:
    """As in the Nspire app: an installed phone draws under the camera cutout until CASSim ▸
    Avoid cutout keeps the calculator inside the safe area."""
    app, shell, page = started(FakePage(390, 844))
    assert menu_item(app, "Avoid cutout") is None  # not installed: Fullscreen instead
    assert menu_item(app, "Fullscreen") is not None
    shell.offers = BrowserOffers(installed=True, safe_area=(40, 0, 20, 0))
    app.on_bridge()
    assert not shell.avoid_cutout  # the shared choice: drawn under the cutout by default
    item = menu_item(app, "Avoid cutout")
    assert item is not None
    assert mark(item) == ""
    assert app.root.padding.top == 0
    item.on_click(None)
    assert mark(menu_item(app, "Avoid cutout")) == "✓"
    assert shell.avoid_cutout
    assert app.root.padding.top == 40
    assert app.root.padding.bottom == 20
    page.drop_tasks()


# ---- phones (simulated): the app laid out at real phone sizes -------------------------------

PHONES = {
    "small-360x640": (360, 640),
    "iphone-390x844": (390, 844),
    "pixel-412x915": (412, 915),
    "landscape-844x390": (844, 390),
}


def _walk(control: object):
    yield control
    for name in ("content", "controls", "actions", "title"):
        child = getattr(control, name, None)
        for item in child if isinstance(child, list) else [child] if child is not None else []:
            if isinstance(item, ft.Control):
                yield from _walk(item)


def _too_wide(dialog: ft.AlertDialog, room: float) -> list[str]:
    """What in a dialog would run off a screen `room` wide: a fixed width over it, a row of
    radio buttons that cannot wrap, or a radio label (they do not wrap) longer than fits."""
    problems = []
    for control in _walk(dialog.content):
        fixed = getattr(control, "width", None)
        if isinstance(fixed, (int, float)) and fixed > room + 0.5:
            problems.append(f"{type(control).__name__} width {fixed} > {room}")
        if isinstance(control, ft.Row) and not control.wrap:
            radios = [c for c in control.controls if isinstance(c, ft.Radio)]
            if len(radios) > 1:
                problems.append(f"a row of {len(radios)} radios that cannot wrap")
        if isinstance(control, ft.Radio) and control.label:
            label = control.label if isinstance(control.label, str) else ""
            if 48 + len(label) * ui.DIALOG_TEXT * 0.55 > room:
                problems.append(f"radio label {label!r} is too long")
    return problems


@pytest.mark.parametrize("size", PHONES.values(), ids=PHONES.keys())
@pytest.mark.parametrize("layout", LAYOUTS, ids=lambda layout: layout.id)
def test_phone_calculator_fits_the_screen(size: tuple[int, int], layout) -> None:
    """On a phone the calculator fills the width without running past it, and with the
    tutorials hidden all of it fits the height."""
    app, _, page = started(FakePage(*size))
    app.set_layout(layout.id)
    width, height = size
    if app.beside:  # on its side: the display beside the keys (SDD-15 section 8.7)
        keys_h = height - ui.BAR_HEIGHT - 2 * ui.SPLIT_MARGIN
        assert app.calculator_box.control.width <= width / 2 + 1
        assert app.calculator_box.control.height <= keys_h + 1
        assert app.calculator_box.control.height >= keys_h - 40  # the keys take the height
        page.drop_tasks()
        return
    drawn = BASE_WIDTH * app.scale
    assert drawn <= width - 4
    tall = (app.layout_height() + (app.stretch - 1) * app.key_height()) * app.scale
    assert tall <= height - ui.BAR_HEIGHT + 1
    # it fills the width, or (a short or landscape screen) the height
    assert drawn >= width - 16 or tall >= height - ui.BAR_HEIGHT - 30
    page.drop_tasks()


@pytest.mark.parametrize("size", PHONES.values(), ids=PHONES.keys())
@pytest.mark.parametrize("dialog", ["settings", "appearance", "shortcuts", "share"])
def test_phone_dialogs_fit_the_screen(size: tuple[int, int], dialog: str) -> None:
    """Every dialog fits a phone: the settings once had a 420 px column and rows of radio
    buttons with long labels, which ran off the screen."""
    app, _, page = started(FakePage(*size))
    for key in ("1", k.ADD, "2", k.EQ):
        app.on_key(key)
    {
        "settings": app.open_settings,
        "appearance": app.open_appearance,
        "shortcuts": app.open_shortcuts,
        "share": app.open_share_link,
    }[dialog]()
    shown = page.dialogs[-1]
    assert isinstance(shown, ft.AlertDialog)
    room = size[0] - DIALOG_MARGIN
    assert _too_wide(shown, room) == []
    page.drop_tasks()


def test_phone_settings_change_the_decimal_point() -> None:
    app, _, page = started(FakePage(390, 844))
    app.open_settings()
    dialog = page.dialogs[-1]
    groups = [c for c in _walk(dialog.content) if isinstance(c, ft.RadioGroup)]
    point = next(g for g in groups if g.value in ("dot", "comma"))
    point.value = "comma"
    apply = next(b for b in dialog.actions if isinstance(b, ft.TextButton) and b.content == "Apply")
    apply.on_click(None)
    assert app.state.setup.comma
    page.drop_tasks()


# ---- the natural display's drawing --------------------------------------------------------


def test_square_root_is_one_stroke_that_reaches_its_vinculum() -> None:
    """√ is drawn as one path, the sign then the vinculum, sized to the argument: the √
    character and a separate line did not meet, least of all over a fraction."""
    renderer = render.Renderer("#000", "#000")
    for arg in ((Text("8"),), (Frac((Text("1"),), (Text("2"),)),)):
        drawn = renderer.node(Sqrt(arg), 20)
        assert isinstance(drawn, cv.Canvas)
        path = drawn.shapes[0]
        assert isinstance(path, cv.Path)
        points = [
            (e.x, e.y) for e in path.elements if isinstance(e, (cv.Path.MoveTo, cv.Path.LineTo))
        ]
        sign_top, line_end = points[-2], points[-1]
        assert sign_top[1] == line_end[1]  # the sign's top is where the vinculum starts
        assert line_end[0] == drawn.width == render.node_width(Sqrt(arg), 20)
        assert points[2][1] > (drawn.height or 0) * 0.9  # the stroke reaches the baseline
    tall = renderer.node(Sqrt((Frac((Text("1"),), (Text("2"),)),)), 20)
    short = renderer.node(Sqrt((Text("8"),)), 20)
    assert isinstance(tall, cv.Canvas)
    assert isinstance(short, cv.Canvas)
    assert (tall.height or 0) > (short.height or 0)  # the sign grows with a fraction under it


def test_mixed_number_answer_is_spaced_like_the_entry() -> None:
    """The answer 1 3/4 had a whole character's space before the fraction; it now has the
    small gap the typed mixed number has."""
    answer = (Text("1 "), Frac((Text("3"),), (Text("4"),)))
    typed = (Text("1"), Frac((Text("3"),), (Text("4"),)))
    gap = render.width(answer, 20) - render.width(typed, 20)
    assert gap == pytest.approx(render.MIXED_GAP * 20)
    assert gap == 0  # the fraction follows the whole part directly, as in the entry


def test_new_clears_the_calculation_and_keeps_the_settings() -> None:
    """SDD-15 section 9.4: Doc > New clears memories and the entry but keeps SETUP (Reset all
    clears those too), and asks first when the work is unsaved."""
    app, shell, page = started()
    asked: list[str] = []
    shell.confirm = lambda title, _m, _a, accept: (asked.append(title), asyncio.run(accept()))
    app.cycle_angle()  # Rad
    for key in ("7", k.MPLUS, "2", k.ADD, "3", k.EQ):
        app.on_key(key)
    app.new_calculation()
    assert asked == ["Discard changes?"]
    assert app.state.setup.angle == "RAD"  # kept
    assert float(app.state.variables["M"]) == 0  # cleared
    assert app.state.display().text() == ""
    page.drop_tasks()


def test_an_example_asks_before_replacing_unsaved_work() -> None:
    app, shell, page = started()
    asked: list[str] = []
    shell.confirm = lambda title, _m, _a, _accept: asked.append(title)
    for key in ("1", k.ADD, "2", k.EQ):
        app.on_key(key)
    before = app.state.display().text()
    app.load_example(0)
    assert asked == ["Discard changes?"]
    assert app.state.display().text() == before
    page.drop_tasks()


# ---- CASSim extras and the hyp key (decision 0041, FR-FX-UI-008) --------------------------


def _face(app: ScientificApp, key_id: str) -> str:
    content = app.key_controls[key_id].content
    assert isinstance(content, ft.Text)
    return str(content.value)


def test_hyp_lights_and_renames_the_trig_keys() -> None:
    """FR-FX-UI-008: on the HP 10s, while hyp waits it is lit and sin, cos, tan read sinh, cosh,
    tanh (their SHIFT legends too); a setting turns the names off; hyp is not lit afterwards. The
    fx-82's hyp menu lights nothing (emulator check 2, A12)."""
    app, _, page = started()
    plain_fill = app.key_controls[k.HYP].bgcolor
    app.on_key(k.HYP)
    assert not app.state.hyp_waiting
    assert app.key_controls[k.HYP].bgcolor == plain_fill
    assert _face(app, k.SIN) == "sin"
    app.on_key(k.AC)
    app.set_layout("hp10s")
    plain_fill = app.key_controls[k.HYP].bgcolor
    app.on_key(k.HYP)
    assert app.state.hyp_waiting
    assert app.key_controls[k.HYP].bgcolor != plain_fill
    assert [_face(app, key) for key in (k.SIN, k.COS, k.TAN)] == ["sinh", "cosh", "tanh"]
    assert app.legend_controls[k.SIN].value == "sinh⁻¹"
    app.on_key(k.SIN)  # sinh
    assert not app.state.hyp_waiting
    assert _face(app, k.SIN) == "sin"
    assert app.legend_controls[k.SIN].value == "sin⁻¹"
    assert app.key_controls[k.HYP].bgcolor == plain_fill
    app.hyp_names = False
    app.on_key(k.AC)
    app.on_key(k.HYP)
    assert _face(app, k.SIN) == "sin"  # still lit, but the names stay
    assert app.key_controls[k.HYP].bgcolor != plain_fill
    page.drop_tasks()


def test_ti30xs_hyp_mark_reads_hyp() -> None:
    """FR-FX-UI-008: while hyp waits the TI-30XS lights HYP, in capitals (emulator check 3,
    E12), as the EL-531 does; the HP 10s keeps hyp."""
    app, _, page = started()
    app.set_layout("ti30xs")
    app.on_layout_key(app.shown_layout.key("SHIFT"))
    app.on_layout_key(app.shown_layout.key("PI"))
    assert app.state.hyp_waiting
    texts = _texts(app.lcd)
    assert "HYP" in texts
    assert "hyp" not in texts
    app.set_layout("hp10s")
    app.on_key(k.HYP)
    assert "hyp" in _texts(app.lcd)
    page.drop_tasks()


def test_settings_extras_are_remembered() -> None:
    """Exact surds go in the calculation's SETUP; TABLE and the hyp names are remembered in this
    browser, and TABLE joins the MODE menu as 4."""
    app, shell, page = started()
    app.open_settings()
    dialog = page.dialogs[-1]
    switches = {c.data: c for c in _walk(dialog.content) if isinstance(c, ft.Switch)}
    switches["Exact surds and π in MathO answers"].value = True
    switches["TABLE mode (MODE 4)"].value = True
    switches["Show sinh, cosh and tanh on the keys after hyp"].value = False
    apply = next(b for b in dialog.actions if isinstance(b, ft.TextButton) and b.content == "Apply")
    apply.on_click(None)
    assert app.state.setup.surds
    assert app.state.allowed_modes[-1] == "TABLE"
    prefs = json.loads(shell.store["prefs"])
    assert prefs["table"] is True
    assert prefs["hyp_names"] is False
    assert "table" in [lesson.id for lesson in app.lessons]
    page.drop_tasks()
    again, _, page = started(store=shell.store)
    assert again.extra_table
    assert not again.hyp_names
    page.drop_tasks()


def test_a_calculation_in_table_mode_switches_the_extra_on() -> None:
    """A shared or saved calculation in TABLE mode brings the TABLE extra with it."""
    sender = ScientificState(allowed_modes=("COMP", "STAT", "VERIFY", "TABLE"))
    for key in (k.MODE, "4", k.ALPHA, k.RPAREN, k.X2):
        sender.press(key)
    app, shell, page = started(route=f"/{sender.share_fragment()}")
    assert app.state.mode == "TABLE"
    assert app.extra_table
    assert "TABLE" in app.state.allowed_modes
    assert json.loads(shell.store["prefs"])["table"] is True
    page.drop_tasks()


def test_table_example_asks_for_the_extra() -> None:
    app, shell, page = started()
    index = next(i for i, (title, _) in enumerate(EXAMPLES) if title.startswith("Table"))
    app.load_example(index)
    assert shell.notices[-1] == (
        "Examples",
        "TABLE is an extra mode: switch it on in CASSim ▸ Settings first.",
    )
    page.drop_tasks()


def test_table_switched_off_in_table_mode_stays_off() -> None:
    """Switching the TABLE extra off while in TABLE mode goes back to COMP, so the extra does not
    switch itself on again."""
    app, shell, page = started()
    app.extra_table = True
    app.state.use_layout(
        app._modes(app.layout), linear=app.layout.linear, dialect=app.layout.dialect
    )
    for key in (k.MODE, "4"):
        app.state.press(key)
    assert app.state.mode == "TABLE"
    app.open_settings()
    dialog = page.dialogs[-1]
    switches = {c.data: c for c in _walk(dialog.content) if isinstance(c, ft.Switch)}
    switches["TABLE mode (MODE 4)"].value = False
    apply = next(b for b in dialog.actions if isinstance(b, ft.TextButton) and b.content == "Apply")
    apply.on_click(None)
    assert app.state.mode == "COMP"
    assert not app.extra_table
    assert "TABLE" not in app.state.allowed_modes
    assert json.loads(shell.store["prefs"])["table"] is False
    page.drop_tasks()


def test_reload_to_update_asks_about_an_unsaved_calculation() -> None:
    """SDD-15 section 5: Scientific tells the shell about unsaved work, and stops when left."""
    app, shell, page = started()
    assert shell.has_unsaved == app.saved.dirty
    app.unmount()
    assert shell.has_unsaved() is False
    page.drop_tasks()


def test_the_status_chips_take_taps_over_the_bars_height() -> None:
    """SDD-15 section 8.3: each chip is drawn small but takes taps across the bar's 48 px, and a
    tap there does what a tap on the chip does."""
    app, _, page = started()
    row = app.top_bar.content
    areas = [c for c in row.controls if isinstance(c, ft.Container) and c.content is app.mode_chip]
    assert len(areas) == 1
    assert areas[0].height == 48
    assert areas[0].on_click is app.mode_chip.on_click
    page.drop_tasks()


def test_a_phone_opens_in_handheld_upright_and_tablet_on_its_side() -> None:
    """SDD-15 sections 8.2 and 8.4: a phone follows its orientation; a computer opens in
    Computer view."""
    for size, view in (((390, 844), "handheld"), ((844, 390), "tablet"), ((1366, 650), "computer")):
        app, _, page = started(FakePage(*size))
        assert app.view == view
        page.drop_tasks()


@pytest.mark.parametrize("size", [(1280, 800), (1024, 768), (1000, 700)])
def test_tablet_and_handheld_keep_the_tutorials_beside_in_a_large_window(
    size: tuple[int, int],
) -> None:
    """FR-TUT-007, SDD-15 section 8.1 (Simon, 2026-12-17): in a tablet's or a computer's
    window, Handheld view has the tutorials beside the calculator, as Tablet view does and as
    Noether's and Cauchy's Handheld views do; the calculator is as large as in Tablet view."""
    app, _, page = started(FakePage(*size))
    app.set_view("tablet")
    assert app.body.wrap is False
    assert app.panel.width == PANEL_WIDTH
    tablet = app.scale
    app.set_view("handheld")
    assert not app.over
    assert not app.lesson_box.visible
    assert app.body.wrap is False
    assert app.body.controls == [app.calculator_box.control, app.panel]
    assert app.panel.visible
    assert app.panel.width == PANEL_WIDTH
    assert app.scale == pytest.approx(tablet)
    assert app.scale >= 0.9  # not shrunk badly
    page.drop_tasks()


def test_the_views_are_in_the_cassim_menu_with_their_shortcuts() -> None:
    app, _, page = started()
    app.cassim_action("view:handheld")
    assert app.view == "handheld"
    keyboard(app, "t", alt=True, shift=True)  # Alt+Shift+T
    assert app.view == "tablet"
    app.cassim_action("view:computer")
    assert app.view == "computer"
    page.drop_tasks()
    phone, _, page = started(FakePage(390, 844))
    phone.cassim_action("view:computer")  # greyed on a phone
    assert phone.view == "handheld"
    page.drop_tasks()


def test_start_in_is_kept_and_used_next_time() -> None:
    app, shell, page = started()
    app.open_settings()
    dialog = page.dialogs[-1]
    start = next(
        c for c in _walk(dialog.content) if isinstance(c, ft.Dropdown) and c.label == "Start in"
    )
    start.value = "tablet"
    apply = next(b for b in dialog.actions if isinstance(b, ft.TextButton) and b.content == "Apply")
    apply.on_click(None)
    assert json.loads(shell.store["prefs"])["start"] == "tablet"
    page.drop_tasks()
    again, _, page = started(store=shell.store)
    assert again.view == "tablet"
    page.drop_tasks()


def test_the_key_log_breaks_the_line_after_equals() -> None:
    """The key press history (owner's layout, 2026-12-02): a line per calculation."""
    log = KeyLog()
    for face in ("1", "+", "1"):
        log.press(face, face)
    log.press("=", "Equals", ends_line=True)
    log.press("2", "2")
    faces = [[key.face for key in line] for line in log.lines]
    assert faces == [["1", "+", "1", "="], ["2"]]
    assert log.text() == "[1] [+] [1] [=]\n[2]"
    log.clear()
    assert log.empty


def test_computer_view_shows_a_larger_display_and_the_key_press_history() -> None:
    """Computer view is one window, as TI's emulator is: the calculator, then a column with a
    larger copy of the display above the key press history."""
    app, shell, page = started(FakePage(1500, 900))
    assert app.view == "computer"
    assert app.side_shown
    assert app.body.controls == [app.calculator_box.control, app.splitter, app.side]
    assert app.big_lcd.width > app.lcd.width  # the display again, larger
    for face in ("1", "+", "1", "="):
        key = next(key for key in app.shown_layout.all_keys() if key.face == face)
        app.on_layout_key(key)
    assert [key.face for key in app.keylog.lines[0]] == ["1", "+", "1", "="]
    assert len(app.log_lines.controls) == 1  # one calculation, one line
    app.copy_keylog()
    assert shell.copied[-1] == "[1] [+] [1] [=]"
    app.clear_keylog()
    assert app.keylog.empty
    app.set_view("tablet")  # Tablet and Handheld keep the calculator and its tutorials only
    assert not app.side_shown
    assert app.body.controls == [app.calculator_box.control, app.panel]
    page.drop_tasks()


def test_a_narrow_computer_window_keeps_one_column() -> None:
    app, _, page = started(FakePage(700, 800))
    app.set_view("computer")
    assert not app.side_shown
    page.drop_tasks()


def test_the_second_column_panes_hide_collapse_and_resize() -> None:
    """Computer view's panes (owner, 2026-12-02): each hides (✕ or the CASSim menu), collapses
    to its title and resizes; the splitter sets the column's width; the sizes are saved."""
    app, shell, page = started(FakePage(1500, 900))
    big = app.big_scale
    app.cassim_action("panel:display")  # hidden from the CASSim menu
    assert not app.display_open
    assert app.display_pane.container.visible is False
    app.display_pane.close.on_click(None)  # and back with its own ✕ (here: the toggle)
    assert app.display_open
    app.keylog_pane.toggle_collapsed()
    assert app.keylog_pane.container.height == ui.TITLE_HEIGHT
    app.keylog_pane.toggle_collapsed()
    app.display_pane.height = 180.0  # dragged shorter: the larger display fits it
    app._side_resized()
    assert app.big_scale < big
    width = app.side.width
    app._drag_split(SimpleNamespace(global_delta=SimpleNamespace(x=100.0, y=0.0)))
    assert app.side.width == pytest.approx(width - 100)
    # the Tutorials box resizes by its corner grip too, and a long lesson scrolls in it
    stack = app.panel.content
    assert isinstance(stack, ft.Stack)
    assert stack.controls[1] is app.tutorials_grip
    assert stack.controls[0].scroll is ft.ScrollMode.AUTO
    # until dragged it fills the column to the calculator's foot, but no taller than the room
    # under the panes, so the grip stays in the window (Simon, 2026-12-12)
    tall = min(app.layout_height() * app.scale, 900 - ui.BAR_HEIGHT - 32)
    assert app.panel.height == tall - (180 + 12) - (app.keylog_pane.height + 12)
    app._resize_tutorials(SimpleNamespace(global_delta=SimpleNamespace(x=0.0, y=-900.0)))
    assert app.panel.height == ui.TUTORIALS_MIN
    app.toggle_tutorials_collapsed()
    assert app.panel.height is None  # collapsed: its title only
    column = app.panel.content
    assert isinstance(column, ft.Column)
    assert len(column.controls) == 1  # the tutorials' title row only
    app._save_prefs()
    prefs = json.loads(shell.store[ui.PREFS_KEY])
    assert prefs["side_width"] == pytest.approx(width - 100)
    assert prefs["display_height"] == 180.0
    assert prefs["tutorials_height"] == ui.TUTORIALS_MIN
    app.cassim_action("panel:display")
    app.cassim_action("panel:keylog")
    assert app.side_shown  # the column stays for the tutorials
    app.toggle_panel()
    assert not app.side_shown  # nothing left for the column: the old layout
    app.toggle_panel()
    restored, _, again = started(FakePage(1500, 900), store=dict(shell.store))
    assert not restored.display_open
    assert not restored.keylog_open
    page.drop_tasks()
    again.drop_tasks()


def test_display_and_history_are_greyed_outside_computer_view() -> None:
    app, _, page = started(FakePage(1500, 900))
    app.set_view("tablet")
    panels = {panel.id: panel for panel in app._menu_facts().panels}
    assert not panels["display"].enabled
    assert not panels["keylog"].enabled
    page.drop_tasks()


def test_a_short_window_does_not_shrink_the_saved_pane_heights() -> None:
    """Review of batch 2026-12-02: a pane is drawn no taller than the window, but keeps the
    height chosen for it; the history is rebuilt only when it changes."""
    app, _, page = started(FakePage(1500, 1200))
    app.keylog_pane.height = 600.0
    page.height = 500
    app.fit()
    assert app.keylog_pane.container.height < 600
    assert app.keylog_pane.height == 600.0
    page.height = 1200
    app.fit()
    assert app.keylog_pane.container.height == 600.0
    controls = app.log_lines.controls
    app.refresh()  # nothing pressed: the same keycaps
    assert app.log_lines.controls is controls
    key = next(key for key in app.shown_layout.all_keys() if key.face == "1")
    app.on_layout_key(key)
    assert app.log_lines.controls is not controls
    page.drop_tasks()


def test_the_calculator_menus_are_not_rebuilt_on_every_key() -> None:
    """An open menu keeps its items while keys are pressed (review, 2026-12-04)."""
    app, _, page = started()
    items = app.model_menu.controls
    app.refresh()
    app.refresh()
    assert app.model_menu.controls is items
    app.set_layout(LAYOUTS[1].id)
    assert app.model_menu.controls is not items
    page.drop_tasks()


def test_the_tutorials_alone_keep_the_column_and_fill_it() -> None:
    """Simon, 2026-12-12: with the larger display and the key press history hidden, the
    Tutorials box stays in Computer view's column, resizes by its grip, and until dragged is
    as tall as the calculator."""
    app, _, page = started(FakePage(1500, 1200))
    app.cassim_action("panel:display")
    app.cassim_action("panel:keylog")
    assert app.side_shown
    assert app.body.controls == [app.calculator_box.control, app.splitter, app.side]
    stack = app.panel.content
    assert isinstance(stack, ft.Stack)
    assert stack.controls[1] is app.tutorials_grip
    assert app.panel.height == pytest.approx(app.layout_height() * app.scale)
    app._resize_tutorials(SimpleNamespace(global_delta=SimpleNamespace(x=0.0, y=-100.0)))
    assert app.panel.height == pytest.approx(app.layout_height() * app.scale - 100)
    app.fill_tutorials()  # a double click on the grip: it fills the column again
    assert app.tutorials_height is None
    assert app.panel.height == pytest.approx(app.layout_height() * app.scale)
    page.drop_tasks()


def _sized_texts(control: ft.Control) -> list[tuple[str, float]]:
    """(text, size) of every Text in `control`, in order."""
    if isinstance(control, ft.Text):
        return [(control.value or "", control.size or 0)]
    found: list[tuple[str, float]] = []
    for child in getattr(control, "controls", None) or [getattr(control, "content", None)]:
        if isinstance(child, ft.Control):
            found += _sized_texts(child)
    return found


def test_the_fx82s_input_boxes_are_drawn_raised_and_stacked() -> None:
    """Simon's check (2026-12-13): x■, 10■, e■ and ■√□ had boxes as tall as the text; the box is
    now small and raised, as an exponent or an index, and the mixed fraction's boxes stacked."""
    app, _, page = started()
    face = app.key_controls[k.POW].content
    assert isinstance(face, ft.Row)
    (x, x_size), (box, box_size) = _sized_texts(face)
    assert (x, box) == ("x", "■")
    assert box_size == pytest.approx(x_size * ui.BOX_SCALE)
    assert face.vertical_alignment == ft.CrossAxisAlignment.START  # raised
    for label in ("10■", "e■", "■√□"):
        drawn = ui.boxed(label, lambda part, size: ft.Text(part, size=size), 8, "#fff")
        assert drawn is not None
        assert "".join(part for part, _ in _sized_texts(drawn)) == label
    mixed = ui.boxed("■□/□", lambda part, size: ft.Text(part, size=size), 8, "#fff")
    assert isinstance(mixed, ft.Row)
    assert [part for part, _ in _sized_texts(mixed)] == ["■", "□", "□"]
    assert ui.boxed("log", lambda part, size: ft.Text(part, size=size), 8, "#fff") is None
    page.drop_tasks()


def test_the_key_press_history_shows_a_scroll_bar() -> None:
    """Simon (2026-12-13): the history scrolled with no bar; it now has the scroll bar every other
    scrolling pane has, and still follows the newest line."""
    app, _, page = started()
    assert app.log_lines.scroll == ft.ScrollMode.AUTO
    assert app.log_lines.auto_scroll
    page.drop_tasks()


def test_a_terse_menu_has_an_info_flag_that_explains_it() -> None:
    """Simon (2026-12-13): ⓘ beside the calculator's name while a menu with a note is open; it
    opens CASSim's notice dialog with the note, and goes when the menu closes."""
    app, shell, page = started()
    assert not app.hint_button.visible
    app.state.open_menu("norm")
    app.refresh()
    assert app.hint_button.visible
    app.show_menu_hint()
    title, note = shell.notices[-1]
    assert title == "Norm"
    assert "Norm 2" in note
    app.state.screen = "calc"  # the menu closed
    app.refresh()
    assert not app.hint_button.visible
    page.drop_tasks()


def test_the_info_flag_stays_hidden_under_the_lesson_tab_on_a_phone() -> None:
    """Roadmap 0.4.2: over the calculator the Tutorials tab sits on the title's right end, and
    the orange ⓘ peeked out beside a short tab; it waits until the box is not over it."""
    app, _, page = started(FakePage(412, 915))
    app.set_view("handheld")
    if not app.panel_open:
        app.toggle_panel()
    assert app.over
    app.state.open_menu("norm")
    app.refresh()
    assert not app.hint_button.visible
    app.toggle_panel()  # Tutorials off: the flag is back
    app.refresh()
    assert app.hint_button.visible
    page.drop_tasks()


def test_every_menu_note_is_for_a_menu_the_calculators_have() -> None:
    source = (Path(ui.__file__).parents[1] / "state.py").read_text(encoding="utf-8")
    for menu in menu_hints.HINTS:
        assert f'case "{menu}"' in source, menu


def test_the_info_flag_is_text_sized_in_the_shift_colour() -> None:
    """Simon (2026-12-13): the flag made the title taller; it is now text the title's size, in
    the calculator's SHIFT (2nd) colour."""
    app, _, page = started()
    app.state.open_menu("norm")
    app.refresh()
    assert isinstance(app.hint_button, ft.Container)
    assert app.hint_text.size == pytest.approx(13 * app.scale)
    assert app.hint_text.color == app._legend_colours()[0]
    page.drop_tasks()


def _dropdowns(control: object) -> list[ft.Dropdown]:
    found = [control] if isinstance(control, ft.Dropdown) else []
    for name in ("content", "controls"):
        child = getattr(control, name, None)
        for item in child if isinstance(child, list) else [child] if child is not None else []:
            found.extend(_dropdowns(item))
    return found


def test_the_lesson_list_is_filtered_by_topic_and_the_topic_is_remembered() -> None:
    """As in Noether and Cauchy (Simon, 2026-12-16): All topics, then this calculator's topics;
    a topic narrows the lesson list and is kept with the preferences."""
    app, shell, _ = started()
    if not app.panel_open:
        app.toggle_panel()
    topic, picker = _dropdowns(app.panel)
    assert topic.value == "All topics"
    assert [o.text for o in topic.options] == [
        "All topics",
        "Getting started",
        "Number",
        "Trigonometry",
        "Statistics",
    ]  # Functions and graphs comes with the TABLE extra
    assert len(picker.options) == len(app.lessons)
    app.lesson_index = [lesson.id for lesson in app.lessons].index("fractions")
    app.set_topic("Statistics")  # Fractions is not statistics: the topic's first lesson
    assert {lesson.topic for lesson in app.listed} == {"Statistics"}
    assert app.lesson.topic == "Statistics"
    topic, picker = _dropdowns(app.panel)
    assert topic.value == "Statistics"
    assert all(str(o.text).startswith("Statistics: ") for o in picker.options)
    assert json.loads(shell.store["prefs"])["topic"] == "Statistics"
    again, _, _ = started(store=shell.store)
    assert again.tutorial_topic == "Statistics"
    assert again.lesson.topic == "Statistics"
    again.set_layout("hp10s")  # another calculator: the topic stays, with its own lessons
    assert {lesson.topic for lesson in again.listed} == {"Statistics"}
    again.set_topic("")
    assert len(again.listed) == len(again.lessons)


def test_settings_switch_labels_wrap_on_a_phone() -> None:
    """SDD-15 9.1 (Pixel 6, 2026-12-17): "Show sinh, cosh and tanh on the keys after hyp" was
    cut off, as a Switch's own label does not wrap. Each label is a wrapping text beside its
    switch, and a tap on it turns the switch."""
    app, _, page = started()
    app.open_settings()
    dialog = page.dialogs[-1]
    rows = [
        c
        for c in _walk(dialog.content)
        if isinstance(c, ft.Row) and any(isinstance(d, ft.Switch) for d in c.controls)
    ]
    switches = [c for c in _walk(dialog.content) if isinstance(c, ft.Switch)]
    assert len(rows) == len(switches) >= 3
    for row in rows:
        switch, box = row.controls
        assert isinstance(switch, ft.Switch)
        assert not switch.label
        assert isinstance(box, ft.Container)
        assert box.expand
        assert isinstance(box.content, ft.Text)
        assert box.content.value == switch.data
    hyp = next(row for row in rows if "sinh" in str(row.controls[1].content.value))
    switch = hyp.controls[0]
    was = switch.value
    hyp.controls[1].on_click(None)
    assert switch.value is (not was)
    page.drop_tasks()


@pytest.mark.parametrize(("layout_id", "rows"), [("ti30xs", 4), ("ti34", 6)])
def test_a_ti_mode_screen_has_each_row_on_one_line_at_a_phones_size(
    layout_id: str, rows: int
) -> None:
    """FR-FX-UI-007: the TI-34's mode screen drew its six rows in two columns, and
    "[CLASSIC] MATHPRINT" wrapped in its half of the display (Simon, 2026-12-18). A settings
    screen has a row to a line, at the menus' size (13 at scale 1, as on the TI-30XS), with its
    lines closer together when there are six, so that all of them fit the display."""
    app, _, page = started(FakePage(412, 915))
    app.set_layout(layout_id)
    state = app.state
    for c in layouts.press(app.layout.key(k.MODE), shift=False, alpha=False):
        state.press(c)
    app.refresh()
    s = app.scale
    lcd = app.lcd.content
    assert isinstance(lcd, ft.Column)
    body = lcd.controls[1]
    assert isinstance(body, ft.Column)
    columns = body.controls[-1]
    assert isinstance(columns, ft.Row)
    assert len(columns.controls) == 1  # one column: each row whole
    texts = [t for t in _texts(columns) if t]
    assert len(texts) == rows
    lines = [t for t in body.controls[-1].controls[0].controls if isinstance(t, ft.Text)]
    size = lines[0].size
    assert size == pytest.approx(13 * s)
    # Roboto Mono's characters are 0.6 em wide; the display's room inside its edge and padding
    width = (BASE_WIDTH - 28) * s - 22 * s
    assert max(len(t) for t in texts) * 0.6 * size <= width
    height = lines[0].style.height if lines[0].style else 1.3
    assert rows * size * height <= float(app.lcd.height or 0) - 28 * s + 0.01
    page.drop_tasks()
