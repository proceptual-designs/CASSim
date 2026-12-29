# Requirements traced here: FR-DEV-001, NFR-USE-001
"""What the calculators do not have is marked in the app and explained on the wiki (SDD-15
section 9.7; Simon, 2026-12-29)."""

from collections.abc import Iterator
from pathlib import Path

import flet as ft

from cassim.app import extras
from cassim.device.menu import MenuItem, MenuState
from cassim.devices.classpad import program_menus
from cassim.devices.classpad.menus import Choice
from cassim.devices.classpad.ui import spreadsheet_view
from cassim.devices.classpad.ui.app import ClassPadApp
from cassim.devices.nspire import menus
from cassim.devices.nspire.pages import program

WIKI = (Path(__file__).parents[1] / "docs/wiki/CASSim-extras.md").read_text(encoding="utf-8")


def tagged(item: MenuItem) -> Iterator[str]:
    if item.extra:
        yield item.label
    for inside in item.items:
        yield from tagged(inside)


def roots() -> list[MenuItem]:
    found = [each for each in vars(menus).values() if isinstance(each, MenuItem)]
    return [*found, program.program_menu(), program.program_menu("python")]


def test_every_extra_in_noether_is_on_the_wiki() -> None:
    labels = {label for root in roots() for label in tagged(root)}
    assert {"Trace…", "Language", "Indent", "Import/export", "Copy share link"} <= labels
    assert [label for label in sorted(labels) if f"**{label}**" not in WIKI] == []


def test_every_extra_in_cauchy_is_on_the_wiki() -> None:
    def inside(choices: tuple[Choice, ...]) -> Iterator[str]:
        for choice in choices:
            if choice.extra:
                yield choice.label
            yield from inside(choice.items)

    bars = (spreadsheet_view.MENUS, program_menus.LOADER_MENUS, program_menus.EDITOR_MENUS)
    labels = {label for bar in bars for _, choices in bar for label in inside(choices)}
    assert {"Import CSV…", "Export CSV…", "Trace Program"} <= labels
    assert all(f"**{label}**" in WIKI for label in labels)


def test_cauchys_menu_draws_the_tag_in_the_label() -> None:
    """Flet does not draw a menu button's `trailing` (seen 2026-12-29)."""
    label = ClassPadApp._choice_label(Choice("Import CSV…", "import_csv", extra=True))
    assert isinstance(label, ft.Row)
    text, mark = label.controls
    assert isinstance(text, ft.Text)
    assert text.value == "Import CSV…"
    assert isinstance(mark, ft.Container)
    assert ClassPadApp._choice_label(Choice("Import", "import")) == "Import"


def test_the_highlighted_extra_is_said_to_be_one() -> None:
    menu = MenuState(MenuItem("Menu", items=(MenuItem("Local"), MenuItem("Trace…", extra=True))))
    assert not menu.view().extra
    menu.press("down")
    assert menu.view().extra
    assert [row.extra for row in menu.view().rows] == [False, True]


def test_the_words_are_the_same_everywhere() -> None:
    assert extras.said("TI-Nspire") == program.EXTRA
    assert program.EXTRA in WIKI
    assert program.EXTRA in program.trace_wizard("f(3)").message
    assert program.new_wizard().message == program.CODE_EXTRA
    assert program.new_wizard(code=False).message == ""
