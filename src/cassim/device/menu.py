"""Menus as data (FR-DEV-001, FR-DEV-007): a tree of items and the state of walking through it.

A profile supplies the trees. Items are chosen with Up/Down and Enter, or by the item's key (1 to 9,
then A to Z, as on the handheld). Right opens a submenu, Left or Escape goes back. A click or tap
picks a row of any open level (`pick`), so the menus work by touch and mouse too.

Two other shapes, as on the handheld: a *grid* (`columns`: the trig, templates and symbol keys),
where the arrows move in two dimensions and items have no keys; and a *jump list* (`jump`: the
Catalog, the variables), where typed letters build a search and the highlight moves to the first
item starting with it. The device jumps on the last letter alone; CASSim narrows on all of them
(`getN` finds `getNum(`), Esc clears the search and a second Esc closes the menu (decision 0034).
"""

from __future__ import annotations

import string
from dataclasses import dataclass, field
from typing import Literal

from cassim.device.keys import Action, Binding

KEYS = string.digits[1:] + string.ascii_uppercase  # 1 to 9, then A to Z


@dataclass(frozen=True)
class MenuItem:
    """A leaf does `action`; an item with `items` opens a submenu. `key` overrides the position.

    `hint` is the syntax shown beside the item (`solve(Equation, Var)`). A label ending in `…`
    opens a dialog, as on the handheld. A disabled item is a greyed placeholder: it keeps its
    place and number (so the numbering matches the device) but cannot be chosen."""

    label: str
    action: Action | Literal[""] = ""
    arg: str = ""
    items: tuple[MenuItem, ...] = ()
    key: str = ""
    hint: str = ""
    enabled: bool = True
    columns: int = 0  # a submenu drawn as a grid this many items wide
    jump: bool = False  # a submenu where a typed letter jumps to the first item starting with it
    start: tuple[int, ...] = ()  # submenus opened at once (the Catalog opens on its first tab)
    icon: str = ""  # a grid cell drawn as this named picture instead of its label
    mark: str = ""  # drawn before the label: ✓ for a toggle that is on, ● for the current choice
    rule: bool = False  # a thin line above the item: it starts a section (SDD-15 section 4.1)
    extra: bool = False  # a CASSim extra, which the calculator does not have: tagged as one


@dataclass(frozen=True)
class Row:
    """One drawn row of an open menu."""

    key: str
    label: str
    submenu: bool
    selected: bool
    hint: str = ""
    enabled: bool = True
    icon: str = ""
    mark: str = ""
    rule: bool = False
    extra: bool = False


@dataclass(frozen=True)
class Panel:
    """One open level: its title and rows. Submenus cascade to the right of their parent."""

    title: str
    rows: tuple[Row, ...]
    columns: int = 0  # a grid, this many cells wide
    keyless: bool = False  # no keys drawn (grids and jump lists)


@dataclass(frozen=True)
class MenuView:
    title: str  # the path so far, "Menu > Algebra"
    rows: tuple[Row, ...]  # the deepest level, which takes the keys
    panels: tuple[Panel, ...] = ()  # every open level, outermost first
    hint: str = ""  # the syntax of the highlighted row
    search: str = ""  # the letters typed in the deepest level, a jump list
    extra: bool = False  # whether the highlighted row is a CASSim extra


@dataclass
class _Level:
    item: MenuItem
    index: int = 0
    search: str = ""  # a jump list's typed letters


def item_keys(item: MenuItem) -> list[str]:
    """The key of each child of `item`: its own key, else the next one not taken ("" once the 35
    are used up, as in the Catalog's long list)."""
    used = {child.key for child in item.items if child.key}
    spare = (key for key in KEYS if key not in used)
    return [child.key or next(spare, "") for child in item.items]


@dataclass
class MenuState:
    """An open menu. `press` returns the binding of a chosen leaf, which closes the menu."""

    root: MenuItem
    levels: list[_Level] = field(default_factory=list)
    open: bool = True

    def __post_init__(self) -> None:
        self.levels = [_Level(self.root)]
        for index in self.root.start:
            self._choose(index, only_submenu=True)

    @property
    def level(self) -> _Level:
        return self.levels[-1]

    def keys(self) -> list[str]:
        """The key of each item of the current level."""
        return item_keys(self.level.item)

    def view(self) -> MenuView:
        panels = tuple(
            Panel(
                entry.item.label,
                tuple(
                    Row(
                        "" if entry.item.columns or entry.item.jump else key,
                        item.label,
                        bool(item.items),
                        index == entry.index,
                        item.hint,
                        item.enabled,
                        item.icon,
                        item.mark,
                        item.rule,
                        item.extra,
                    )
                    for index, (key, item) in enumerate(
                        zip(item_keys(entry.item), entry.item.items, strict=True)
                    )
                ),
                entry.item.columns,
                bool(entry.item.columns or entry.item.jump),
            )
            for entry in self.levels
        )
        title = " > ".join(entry.item.label for entry in self.levels)
        level = self.level
        chosen = level.item.items[level.index] if level.item.items else MenuItem("")
        rows = panels[-1].rows
        return MenuView(title, rows, panels, chosen.hint, level.search, chosen.extra)

    def press(self, action: Action, arg: str = "") -> Binding | None:
        """Handle a navigation action (`up`, `down`, `left`, `right`, `enter`, `escape`) or an
        `insert` of an item key. Returns the binding to run when a leaf is chosen."""
        level = self.level
        count = len(level.item.items)
        if self._move(action) or self._edit_search(action):
            return None
        match action:
            case "insert" if arg.isdigit() and len(self.levels) > 1 and self._keyless:
                self.levels.pop()  # a digit in a tab of the Catalog switches tab
                return self.press(action, arg)
            case "insert" if level.item.jump:
                self._jump(arg)
            case "insert" if level.item.columns:
                pass  # grid cells have no keys
            case "left" | "backspace":
                self._back()
            case "escape":
                self.open = False
            case "right" | "enter" | "select" if count:
                return self._choose(level.index, only_submenu=action == "right")
            case "insert":
                keys = self.keys()
                if arg.upper() in keys:
                    return self._choose(keys.index(arg.upper()), only_submenu=False)
            case "menu_pick":
                depth, _, index = arg.partition(":")
                return self.pick(int(depth), int(index))
            case "menu_back":
                self._back()
            case "menu_page" if count:  # a click on "more": move the highlight by a page
                level.index = max(0, min(count - 1, level.index + int(arg)))
        return None

    def _edit_search(self, action: str) -> bool:
        """Backspace takes a letter off a jump list's search and Esc clears it."""
        level = self.level
        if not level.search or action not in ("backspace", "escape"):
            return False
        level.search = level.search[:-1] if action == "backspace" else ""
        return True

    @property
    def _keyless(self) -> bool:
        return bool(self.level.item.columns or self.level.item.jump)

    def _move(self, action: str) -> bool:
        """Up and Down (by a row in a grid), and Left and Right inside a grid."""
        level = self.level
        count = len(level.item.items)
        columns = level.item.columns
        steps = {"up": -(columns or 1), "down": columns or 1}
        if columns:
            steps.update(left=-1, right=1)
        if action not in steps or not count:
            return False
        level.index = (level.index + steps[action]) % count
        return True

    def _jump(self, letter: str) -> None:
        """A jump list: add `letter` to the search and move to the first item whose label starts
        with it. A letter that no item continues with is not added."""
        level = self.level
        search = (level.search + letter).casefold()
        found = next(
            (
                n
                for n, item in enumerate(level.item.items)
                if item.label.casefold().startswith(search)
            ),
            None,
        )
        if found is not None:
            level.index, level.search = found, level.search + letter

    def positions(self) -> list[int]:
        """The highlighted row of each open level, to open the menu there again (`reopen`)."""
        return [level.index for level in self.levels]

    def reopen(self, positions: list[int]) -> None:
        """Open the levels at `positions` again, as far as they still exist (the Catalog opens
        on the tab and the row it was left at, as the device does: run 5, E5)."""
        self.levels = [_Level(self.root)]
        for depth, index in enumerate(positions):
            items = self.level.item.items
            if not 0 <= index < len(items):
                return
            self.level.index = index
            if depth + 1 < len(positions) and items[index].items:
                self.levels.append(_Level(items[index]))

    def pick(self, depth: int, index: int) -> Binding | None:
        """A click on row `index` of open level `depth`: deeper levels close, then the row is
        chosen (a submenu opens, a leaf runs). Clicking an open submenu's row closes it."""
        if not 0 <= depth < len(self.levels):
            return None
        opened = depth + 1 < len(self.levels) and self.levels[depth].index == index
        del self.levels[depth + 1 :]
        if opened or not 0 <= index < len(self.level.item.items):
            return None
        return self._choose(index, only_submenu=False)

    def _back(self) -> None:
        if len(self.levels) > 1:
            self.levels.pop()
        else:
            self.open = False

    def _choose(self, index: int, *, only_submenu: bool) -> Binding | None:
        item = self.level.item.items[index]
        self.level.index = index
        if not item.enabled:
            return None  # a placeholder: highlighted, but it does nothing and the menu stays open
        if item.items:
            self.levels.append(_Level(item))
            return None
        if only_submenu:
            return None
        if not item.action:
            msg = f"enabled menu leaf {item.label!r} has no action"
            raise ValueError(msg)
        self.open = False
        return Binding(item.action, item.arg)
