"""Pseudocode & Python's keyboard shortcuts (Simon, 2026-12-18): one table for the keys, the
buttons' hover hints and CASSim > Keyboard shortcuts…"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import flet as ft
import pytest
from tests.app.test_pseudocode_view import DummyShell
from tools import publish

from cassim.app.appearance import Appearance
from cassim.app.cassim_menu import VIEW_SHORTCUTS, item_label
from cassim.app.keyboard import key_name
from cassim.devices.pseudocode import shortcuts
from cassim.devices.pseudocode.shortcuts import BY_ACTION, BY_KEY, SHORTCUTS, toggle_comment
from cassim.devices.pseudocode.ui.app import CodeApp

# A browser key event for each shortcut, as Flet reports it
EVENTS = {
    "open": ("O", {"ctrl": True}),
    "save": ("S", {"ctrl": True}),
    "help": ("F1", {}),
    "run": ("Enter", {"ctrl": True}),
    "step": ("Arrow Right", {"alt": True}),
    "back": ("Arrow Left", {"alt": True}),
    "first": ("Arrow Left", {"alt": True, "shift": True}),
    "last": ("Arrow Right", {"alt": True, "shift": True}),
    "language": ("P", {"alt": True}),
    "layout": ("T", {"alt": True}),
    "comment": ("Slash", {"ctrl": True}),
    "autoformat": ("F", {"alt": True, "shift": True}),
    "console": ("C", {"alt": True}),
    "symbols": ("S", {"alt": True}),
    "larger": ("Equal", {"alt": True}),
    "smaller": ("Minus", {"alt": True}),
}


class Shell(DummyShell):
    def __init__(self) -> None:
        super().__init__()
        self.appearance = Appearance()
        self.saved: list[Appearance] = []
        self.page = SimpleNamespace(
            width=1200, height=800, padding=0, update=lambda: None, dialogs=[]
        )
        self.page.show_dialog = self.page.dialogs.append
        self.page.pop_dialog = self.page.dialogs.pop

    def save_appearance(self, appearance: Appearance) -> None:
        self.appearance = appearance
        self.saved.append(appearance)


def started() -> tuple[CodeApp, Shell]:
    shell = Shell()
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    app.page.controls = []
    app.arrange()
    return app, shell


def press(app: CodeApp, action: str) -> None:
    key, modifiers = EVENTS[action]
    event = SimpleNamespace(
        key=key,
        shift=modifiers.get("shift", False),
        ctrl=modifiers.get("ctrl", False),
        alt=modifiers.get("alt", False),
        meta=False,
    )
    app.on_keyboard(cast("ft.KeyboardEvent", event))


def test_alt_page_up_and_down_still_go_to_the_first_and_last_step() -> None:
    """A Chromebook has no Page keys, so First and Last are Alt+Shift+← and → (Simon,
    2026-12-20); a keyboard with Page keys keeps Alt+Page Up and Alt+Page Down."""
    assert BY_KEY[key_name("Page Up", alt=True) or ""] == "first"
    assert BY_KEY[key_name("Page Down", alt=True) or ""] == "last"
    assert BY_ACTION["first"].shown == "Alt+Shift+←"


def test_a_macs_command_key_counts_as_ctrl() -> None:
    app, _ = started()
    calls: list[str] = []
    app.saved.save = lambda _=None: calls.append("save")  # ty: ignore[invalid-assignment]
    event = SimpleNamespace(key="S", shift=False, ctrl=False, alt=False, meta=True)  # Cmd+S
    app.on_keyboard(cast("ft.KeyboardEvent", event))
    assert calls == ["save"]


@pytest.mark.parametrize("action", list(EVENTS))
def test_each_shortcut_is_the_key_a_browser_reports(action: str) -> None:
    key, modifiers = EVENTS[action]
    assert BY_KEY[key_name(key, **modifiers) or ""] == action


def test_every_shortcut_is_listed_and_none_clashes() -> None:
    assert set(EVENTS) == set(BY_ACTION)
    keys = [key for s in SHORTCUTS for key in s.keys]
    assert len(keys) == len(set(keys))
    assert not set(keys) & set(VIEW_SHORTCUTS)  # Alt+Shift+C, T, H choose the view
    assert not {"F5", "alt+Home", "alt+End"} & set(keys)  # the browser keeps these


def test_each_buttons_hover_hint_names_its_shortcut() -> None:
    """Simon, 2026-12-18: the shortcuts are also hover hints on the buttons."""
    app, _ = started()
    for button, action in (
        (app.run_button, "run"),
        (app.step_button, "step"),
        (app.back_button, "back"),
        (app.start_button, "first"),
        (app.end_button, "last"),
        (app.language_switch, "language"),
        (app.trace_layout, "layout"),
        (app.symbol_button, "symbols"),
    ):
        assert str(button.tooltip).endswith(f"({BY_ACTION[action].shown})"), action


def test_the_menu_lists_them_all() -> None:
    app, shell = started()
    items = [c for c in app.cassim_menu.controls if isinstance(c, ft.MenuItemButton)]
    assert "Keyboard shortcuts…" in [str(c.content) for c in items]
    app.cassim_action("shortcuts")
    dialog = cast("Any", shell.page).dialogs[-1]
    shown = [
        row.controls[0].content.value for row in dialog.content.controls if isinstance(row, ft.Row)
    ]
    assert shown == [s.shown for s in SHORTCUTS]


def test_alt_p_switches_the_language_and_the_switch_follows() -> None:
    app, shell = started()
    del shell.page.update  # the editor is not on a page here: nothing to redraw
    press(app, "language")
    assert app.language == "python"
    assert app.language_switch.selected == ["python"]
    press(app, "language")
    assert app.language == "pseudocode"


def test_alt_t_and_alt_c_change_the_layout_and_the_console() -> None:
    app, _ = started()
    before, console = app.trace_mode, app.console_pane.collapsed
    press(app, "layout")
    assert app.trace_mode != before
    press(app, "console")
    assert app.console_pane.collapsed != console


def test_alt_equals_and_minus_step_the_shared_text_size() -> None:
    app, shell = started()
    press(app, "larger")
    assert shell.appearance.text_size == 1.1
    press(app, "smaller")
    press(app, "smaller")
    assert shell.appearance.text_size == 0.9
    assert app.text_scale == 0.9


def test_ctrl_slash_comments_the_selected_lines_and_back() -> None:
    app, _ = started()
    app.fallback_editor.value = "x ← 1\n  y ← 2\nprint x"
    app.editor_selection = (0, 10)  # the first two lines
    press(app, "comment")
    assert app.fallback_editor.value == "// x ← 1\n  // y ← 2\nprint x"
    assert app.current_source == app.fallback_editor.value
    press(app, "comment")
    assert app.fallback_editor.value == "x ← 1\n  y ← 2\nprint x"


def test_comment_toggling_keeps_blank_lines_and_indents() -> None:
    assert toggle_comment(["a", "", "  b"], "#") == ["# a", "", "  # b"]
    assert toggle_comment(["# a", "", "  #b"], "#") == ["a", "", "  b"]
    assert toggle_comment(["# a", "b"], "#") == ["# # a", "# b"]  # not all comments: add


def test_the_plain_arrows_are_left_to_the_code() -> None:
    """Step and Back took the plain arrows, which also move the caret in the code."""
    app, _ = started()
    moved: list[str] = []
    app.step_forward = lambda _: moved.append("step")  # ty: ignore[invalid-assignment]
    event = SimpleNamespace(key="Arrow Right", shift=False, ctrl=False, alt=False, meta=False)
    app.on_keyboard(cast("ft.KeyboardEvent", event))
    assert moved == []
    assert shortcuts.hint("run", "Run") == "Run (Ctrl+Enter)"


def test_ctrl_s_saves_and_ctrl_o_opens() -> None:
    """Simon, 2026-12-20: Doc's standard keys. Ctrl+S saves a named program at once and asks
    for a name otherwise; a key pressed while a dialog is open does nothing more."""
    app, _ = started()
    calls: list[str] = []
    app.saved.save = lambda _=None: calls.append("save")  # ty: ignore[invalid-assignment]
    app.saved.open = lambda _=None: calls.append("open")  # ty: ignore[invalid-assignment]
    press(app, "save")
    press(app, "open")
    assert calls == ["save", "open"]
    app.page._dialogs = SimpleNamespace(controls=[ft.AlertDialog(open=True)])  # ty: ignore[invalid-assignment]
    press(app, "save")
    assert calls == ["save", "open"]


def test_the_doc_menu_shows_its_keys_in_computer_view_only() -> None:
    """Simon, 2026-12-20: as a desktop app's menus do; a touch view has no keyboard to name."""
    app, _ = started()
    app.set_view("computer")
    for item, label, key in ((app.save_item, "Save", "Ctrl+S"), (app.open_item, "Open…", "Ctrl+O")):
        assert item_label(item) == label
        assert isinstance(item.content, ft.Row)
        assert cast("ft.Text", item.content.controls[1]).value == key
    keyed = [c for c in app.cassim_menu.controls if isinstance(c, ft.MenuItemButton)]
    assert any(isinstance(c.content, ft.Row) for c in keyed)  # Alt+Shift+C, F1
    app.set_view("handheld")
    assert app.save_item.content == "Save"
    keyed = [c for c in app.cassim_menu.controls if isinstance(c, ft.MenuItemButton)]
    assert not any(isinstance(c.content, ft.Row) for c in keyed)


def test_the_page_asks_for_alt_equals_and_minus_only_in_fullscreen_or_an_app() -> None:
    """ChromeOS keeps Alt+= and Alt+− for its windows; a fullscreen page or installed app may
    ask for those two keys and no others (Keyboard Lock), and gives them back when it is not
    fullscreen (Simon, 2026-12-20)."""
    script = publish.KEYS_SCRIPT
    assert 'kb.lock(["Equal", "Minus"])' in script
    assert script.count("kb.lock(") == 1
    assert "kb.unlock()" in script
    assert "if (!kb || !kb.lock) return;" in script  # a browser without it changes nothing
    assert 'ORIENTATION_SCRIPT + "\\n" + KEYS_SCRIPT' in Path(publish.__file__).read_text(
        encoding="utf-8"
    )


@pytest.mark.parametrize(
    ("platform", "in_code", "steps"),
    [
        (ft.PagePlatform.MACOS, True, False),  # Option+→ moves by a word in the code
        (ft.PagePlatform.MACOS, False, True),
        (ft.PagePlatform.IOS, True, False),
        (ft.PagePlatform.WINDOWS, True, True),  # Alt+→ does nothing in text there
        (ft.PagePlatform.LINUX, True, True),  # a Chromebook
    ],
)
def test_option_arrows_edit_the_text_they_are_in_on_a_mac(
    platform: ft.PagePlatform, in_code: bool, steps: bool
) -> None:
    """Simon, 2026-12-20: on a Mac or iPad, Option+arrows keep their text editing in the code
    and the Console input, and step through the trace everywhere else."""
    app, _ = started()
    app.page.platform = platform
    moved: list[str] = []
    app.step_forward = lambda _=None: moved.append("step")  # ty: ignore[invalid-assignment]
    app.to_end = lambda _=None: moved.append("last")  # ty: ignore[invalid-assignment]
    if in_code:
        app.set_insert_target("code")
    press(app, "step")
    press(app, "last")
    assert moved == (["step", "last"] if steps else [])
    app.left_text("code")
    press(app, "step")
    assert moved[-1:] == ["step"]  # out of the code, it steps everywhere


def test_escape_leaves_the_code_for_run() -> None:
    app, _ = started()
    app.page.platform = ft.PagePlatform.MACOS
    tasks: list[object] = []
    app.page.run_task = tasks.append  # ty: ignore[invalid-assignment]
    app.set_insert_target("console")
    event = SimpleNamespace(key="Escape", shift=False, ctrl=False, alt=False, meta=False)
    app.on_keyboard(cast("ft.KeyboardEvent", event))
    assert tasks == [app.run_button.focus]
    assert app.typing_in is None
    moved: list[str] = []
    app.step_forward = lambda _=None: moved.append("step")  # ty: ignore[invalid-assignment]
    press(app, "step")
    assert moved == ["step"]
