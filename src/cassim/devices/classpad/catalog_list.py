"""The Catalog keyboard's list (SDD-16 section 4.3; guide digest section 2.4).

On the device the Catalog tab is an alphabetical list of every function, command and system
variable, with letter buttons to jump along it, a Form choice (All, Func, Cmd, Sys, User) and
INPUT to type the selected name. CASSim lists the names it knows are the ClassPad's: every
command of the Action and Interactive menus (from the How Do I book's screens) and every function
on the soft keyboards. A name the dialect lacks is listed greyed, as in the menus. The device's
catalog holds many more names (its system variables, the Program commands); they join this list
as they are built. Functions are listed with their opening bracket and commands without, as on
the device.

Pure Python: no Flet.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache

from cassim.devices.classpad import keyboards, menus

FORMS = ("All", "Func", "Cmd")  # the device's Form list also has Sys and User
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
LETTERS_SHOWN = 6  # letter buttons at once, between ◀ and ▶ (check 1, D1-D2-catalog-keyboard)


@dataclass(frozen=True)
class Entry:
    """A catalog line: the name as listed, the text INPUT types, and whether CASSim has it."""

    name: str
    text: str
    built: bool

    @property
    def function(self) -> bool:
        return self.name.endswith("(")


# Commands, listed and typed without a bracket: the menus' words, and the commands whose menu
# item only opens a dialog or acts at once.
COMMANDS = menus.WORDS | {"DispStat", "Clear_a_z", "DelVar"}


def _named(name: str) -> bool:
    """A name the list holds: it starts with a plain letter (not `ⅇ^(`, an operator's key)."""
    return name[:1].isascii() and name[:1].isalpha()


def _leaves(items: tuple[menus.Item, ...]) -> list[menus.Item]:
    found: list[menus.Item] = []
    for item in items:
        found += _leaves(item.items) if item.items else [item]
    return found


@cache
def entries() -> tuple[Entry, ...]:
    """Every catalog line, in the device's order: alphabetical, ignoring case."""
    found: dict[str, Entry] = {}
    for item in (*_leaves(menus.ACTION), *_leaves(menus.INTERACTIVE)):
        name = item.text.strip() or item.label
        if item.command in COMMANDS:  # typed without a bracket, whatever the menu's dialog does
            name = item.command
        if not _named(name):
            continue  # an operator or a symbol: on the keyboards, not in this list
        text = item.text or item.label
        if item.command in COMMANDS and text.endswith("("):
            text = f"{name} "
        entry = Entry(name, text, menus.enabled(item))
        kept = found.get(name.casefold())
        if kept is None or (entry.built and not kept.built):
            found[name.casefold()] = entry
    boards = (keyboards.MATH1, keyboards.MATH2, keyboards.MATH3, keyboards.TRIG, keyboards.ADVANCE)
    for board in boards:
        for row in board.rows:
            for key in row:
                if key.text.endswith("(") and _named(key.text):
                    found.setdefault(key.text.casefold(), Entry(key.text, key.text, True))
    return tuple(sorted(found.values(), key=lambda entry: entry.name.casefold()))


def listed(form: str = "All", letter: str = "") -> tuple[Entry, ...]:
    """The lines of one Form, from the first that starts with `letter` (or a later letter) on:
    a letter button jumps along the list, it does not shorten it above."""
    lines = entries()
    if form == "Func":
        lines = tuple(entry for entry in lines if entry.function)
    elif form == "Cmd":
        lines = tuple(entry for entry in lines if not entry.function)
    if letter:
        start = next(
            (i for i, entry in enumerate(lines) if entry.name[:1].casefold() >= letter.casefold()),
            len(lines),
        )
        lines = lines[start:]
    return lines


def letters(page: int) -> str:
    """The letter buttons on `page` (0 is A to F); the last page is the alphabet's end."""
    start = max(0, min(page * LETTERS_SHOWN, len(LETTERS) - LETTERS_SHOWN))
    return LETTERS[start : start + LETTERS_SHOWN]


def pages() -> int:
    return -(-len(LETTERS) // LETTERS_SHOWN)
