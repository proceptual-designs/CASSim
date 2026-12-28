"""The CASSim menu, built once for Home and every app (SDD-15 section 4).

`cassim_sections` returns the menu as data: five sections in a fixed order (navigate, view,
set up, the app, help), each a tuple of `Item`s. An item that cannot be used now is greyed,
never left out, so positions (and the Nspire's menu numbers) do not move; only what is fixed
for the app (Home in this bundle, a keypad, keyboard shortcuts) can leave an item out. Each app
draws the data its own way: `menu_bar_controls` for a Flet menu bar (Home, Pseudocode,
Scientific), the Nspire as a numbered device-style panel. A chosen item's `action` goes first to
`Shell.menu_action`, which does the ones every app shares, and else to the app.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, cast

import flet as ft

from cassim.app import about
from cassim.app.cutout import CUTOUT_LABEL, offered

if TYPE_CHECKING:
    from cassim.app.shell import BrowserOffers
    from cassim.app.theme import Theme

Mark = Literal["", "check", "radio"]
MARKS = {"check": "✓", "radio": "●"}  # drawn before the label when the item is on
# The bundled Noto Sans Symbols 2, which has both marks, as each app registers it ("Symbols" in
# Home, Nspire and Pseudocode, "CASSim Symbols" in Scientific). Left to Flutter's own font
# fallback, ✓ drew as an empty box on Android (Pixel 6, 2026-11-29).
MARK_FONTS = ["Symbols", "CASSim Symbols"]
SYMBOLS_FILE = "fonts/NotoSansSymbols2-Regular.ttf"  # in the app's assets
GLYPH_MARKS = {glyph: mark for mark, glyph in MARKS.items()}
LOCK_MARK = "lock"  # a padlock before a locked variable's name, as in the variable list
NOT_ON_A_PHONE = "Not on a phone"
OFFLINE_LABELS = {
    "checking": "Offline: preparing",
    "ready": "Offline: ready",
    "unavailable": "Offline: unavailable",
    "update_failed": "Update failed",
    "unsupported": "Offline: unknown",
}
# The actions `Shell.menu_action` does for every app; the rest are the app's own.
SHELL_ACTIONS = frozenset(
    {"fullscreen", "install", "uninstall", "update", "offline_status", "help", "about"}
)


@dataclass(frozen=True)
class Item:
    """One menu item. `mark` makes it a toggle (✓, `check`) or one of a choice (●, `radio`),
    drawn when `on`. `shortcut` is a key name (Ctrl+O); `hint` explains a greyed item."""

    label: str
    action: str
    enabled: bool = True
    mark: Mark = ""
    on: bool = False
    shortcut: str = ""
    hint: str = ""


Section = tuple[Item, ...]


@dataclass(frozen=True)
class View:
    """One of the app's views (Computer, Tablet, Handheld). Its action is `view:<id>`."""

    id: str
    label: str
    shortcut: str = ""
    phone: bool = True  # usable on a phone


# Computer, Tablet and Handheld with their shortcuts, for an app that offers all three
STANDARD_VIEWS = (
    View("computer", "Computer", shortcut="Alt+Shift+C", phone=False),
    View("tablet", "Tablet", shortcut="Alt+Shift+T"),
    View("handheld", "Handheld", shortcut="Alt+Shift+H"),
)
VIEW_SHORTCUTS = {"alt+shift+c": "computer", "alt+shift+t": "tablet", "alt+shift+h": "handheld"}


@dataclass(frozen=True)
class Panel:
    """A panel the app can show or hide (Keypad, Tutorials). Its action is `panel:<id>`."""

    id: str
    label: str
    shown: bool
    enabled: bool = True
    hint: str = ""


@dataclass(frozen=True)
class AppMenu:
    """What an app puts in the CASSim menu: facts fixed for the app, and its current state.
    `view` is the current view's id; `avoid_cutout` is the shared Avoid cutout choice
    (`cassim.app.cutout`; None on Home, which has no View section); `shortcuts` and `settings`
    say whether the app has those dialogs; `fullscreen` is False on Home."""

    home: bool = False
    views: tuple[View, ...] = ()
    view: str = ""
    panels: tuple[Panel, ...] = ()
    phone: bool = False
    avoid_cutout: bool | None = None
    shortcuts: bool = False
    settings: bool = True
    fullscreen: bool = True
    only_view: str = ""  # a view id: the others are greyed while Tutorials is on (SDD-17)
    keys: bool = True  # name each item's shortcut beside it (Pseudocode: Computer view only)
    help_key: bool = False  # F1 opens Help (Noether, Pseudocode; Scientific's F1 is Shift)


HOME_MENU = AppMenu(settings=False, fullscreen=False)


def offline_label(offers: BrowserOffers) -> str:
    return OFFLINE_LABELS.get(offers.offline_state, OFFLINE_LABELS["unsupported"])


WHILE_TUTORIALS = "Not while Tutorials is on"


def cassim_sections(offers: BrowserOffers, app: AppMenu) -> tuple[Section, ...]:
    """The menu's sections, in the fixed order; empty ones are left out (Home has no View)."""
    product = about.installed_name()  # the site's own name on a single-app site
    phone = app.phone
    navigate = (Item("Home", "home"),) if app.home else ()
    show: list[Item] = [
        Item(
            f"{v.label} view",
            f"view:{v.id}",
            enabled=(v.phone or not phone) and app.only_view in ("", v.id),
            mark="radio",
            on=v.id == app.view,
            shortcut=v.shortcut if app.keys else "",
            hint=(
                NOT_ON_A_PHONE
                if phone and not v.phone
                else ("" if app.only_view in ("", v.id) else WHILE_TUTORIALS)
            ),
        )
        for v in app.views
    ]
    show += [
        Item(p.label, f"panel:{p.id}", enabled=p.enabled, mark="check", on=p.shown, hint=p.hint)
        for p in app.panels
    ]
    if app.avoid_cutout is not None and offered(offers, phone=phone):
        show.append(Item(CUTOUT_LABEL, "cutout", mark="check", on=app.avoid_cutout))
    elif app.fullscreen:
        show.append(
            Item(
                "Fullscreen",
                "fullscreen",
                enabled=offers.can_fullscreen and (offers.in_fullscreen or not offers.standalone),
                mark="check",
                on=offers.in_fullscreen,
            )
        )
    set_up = (
        *((Item("Settings…", "settings"),) if app.settings else ()),
        Item("Appearance…", "appearance"),
        *((Item("Keyboard shortcuts…", "shortcuts"),) if app.shortcuts else ()),
    )
    install = (
        Item(f"Uninstall {product}…", "uninstall")
        if offers.installed
        else Item(f"Install {product}…", "install", enabled=offers.can_install)
    )
    the_app = (
        install,
        Item(offers.update_label, "update"),
        Item(offline_label(offers), "offline_status", hint=offers.offline_message),
    )
    help_section = (
        Item("Help (wiki)…", "help", shortcut="F1" if app.keys and app.help_key else ""),
        Item(f"About {product}…", "about"),
    )
    return tuple(
        section for section in (navigate, tuple(show), set_up, the_app, help_section) if section
    )


def needs_attention_tooltip(offers: BrowserOffers) -> str:
    """The CASSim button's tooltip: why it carries the attention dot, if it does."""
    if offers.update_ready:
        return "CASSim menu: update ready"
    if offers.needs_attention:
        return "CASSim menu: offline setup failed"
    return "CASSim menu"


def cassim_button_content(
    offers: BrowserOffers, theme: Theme, colour: str | None = None
) -> ft.Control:
    """The CASSim menu button's label, with the attention dot when an update is ready or
    offline setup failed (SDD-15 section 3)."""
    label = ft.Text(about.product_name(), color=colour)
    if not offers.needs_attention:
        return label
    dot = ft.Icon(ft.Icons.CIRCLE, size=8, color=theme.attention, semantics_label="attention")
    return ft.Row([label, dot], spacing=4, tight=True)


def mark_control(glyph: str, size: float, colour: str | None = None) -> ft.Container:
    """The ✓ or ● before an item that is on (or a blank of the same size), drawn as an icon in a
    box as tall as the label's line and centred in it. As a glyph of the symbols font it sat
    above the middle of the label, whose font has other metrics (Simon, 2026-12-05)."""
    mark = GLYPH_MARKS.get(glyph, glyph)
    icon: ft.Control | None = None
    if mark == "check":
        icon = ft.Icon(ft.Icons.CHECK, size=size, color=colour)
    elif mark == "radio":
        icon = ft.Icon(ft.Icons.CIRCLE, size=round(size * 0.55, 1), color=colour)
    elif mark == LOCK_MARK:
        icon = ft.Icon(ft.Icons.LOCK_OUTLINE, size=size, color=colour, semantics_label="Locked")
    glyph = MARKS.get(mark, "")
    box = ft.Container(icon, width=size + 3, height=size + 3, alignment=ft.Alignment.CENTER)
    box.data = glyph  # what it shows, for the tests and a screen reader's label
    return box


def menu_bar_controls(
    sections: Sequence[Section], run: Callable[[str], None], theme: Theme
) -> list[ft.Control]:
    """The items of a Flet `SubmenuButton`, with a divider between sections. Marked items show
    ✓ or ● before the label when on, and a blank of the same width when off, so labels line up."""
    marked = any(item.mark for section in sections for item in section)
    width = label_width(item.label for section in sections for item in section)
    controls: list[ft.Control] = []
    for number, section in enumerate(sections):
        if number:
            controls.append(ft.Divider(height=1, thickness=1))
        controls.extend(
            _menu_bar_item(item, run, theme, marked=marked, width=width) for item in section
        )
    return controls


def label_width(labels: Iterable[str]) -> float:
    """Room for a menu's longest label, so the shortcuts beside the labels line up in a
    column (Roboto at 14 px averages under 7.5 px a character)."""
    return max((len(label) for label in labels), default=0) * 7.5 + 20


def with_key(label: str, key: str, width: float, theme: Theme) -> ft.Control:
    """A menu item's label with its shortcut after it, in the hint colour, as a desktop app's
    menus show them (Simon, 2026-12-20). Flet 1.0.5 drew no `MenuItemButton.trailing`, so
    the F1 and Alt+Shift+C kept for these items had never shown; the key is in the content."""
    return ft.Row(
        [
            ft.Container(ft.Text(label), width=width),
            ft.Text(key, size=12, color=theme.menu_hint),
        ],
        spacing=0,
        tight=True,
    )


@ft.control
class MenuItem(ft.MenuItemButton):
    """A Flet `MenuItemButton` whose screen-reader label reaches the browser: Flet 1.0.5's own
    field is `semantic_label`, but its client reads `semantics_label`, so the label was lost
    (a ✓ or ● item read as its label alone, not "Keypad, on")."""

    semantics_label: str | None = None


def _menu_bar_item(
    item: Item, run: Callable[[str], None], theme: Theme, *, marked: bool, width: float
) -> ft.MenuItemButton:
    leading = None
    if marked:
        leading = mark_control(item.mark if item.mark and item.on else "", 13)
    action = item.action
    spoken = f"{item.label}, {'on' if item.on else 'off'}" if item.mark else None
    return MenuItem(
        content=with_key(item.label, item.shortcut, width, theme) if item.shortcut else item.label,
        leading=leading,
        on_click=(lambda _: run(action)) if item.enabled else None,  # None draws it greyed
        tooltip=item.hint or None,
        semantics_label=spoken or (item.label if item.shortcut else None),
        data=action,
    )


def item_label(control: ft.MenuItemButton) -> str:
    """A menu item's label, with or without its shortcut beside it."""
    content = control.content
    if isinstance(content, ft.Row):
        box = content.controls[0]
        assert isinstance(box, ft.Container)
        return str(cast("ft.Text", box.content).value)
    return str(content)


# A menu bar that draws nothing of its own: only its buttons show
PLAIN_BAR = ft.MenuStyle(
    bgcolor=ft.Colors.TRANSPARENT,
    elevation=0,
    padding=0,
    shadow_color=ft.Colors.TRANSPARENT,
)


def menu_over(face: ft.Control, menu: ft.SubmenuButton, label: str = "") -> ft.Control:
    """A menu whose button is `face`, any control (plain text in the title on a calculator's
    skin, an icon in a panel's title), at `face`'s own size: `menu` (with no content of its own)
    lies over it in a `PLAIN_BAR`, clipped to it, so a tap on `face` opens it. A Flet
    `SubmenuButton`, not a `PopupMenuButton`: Back closes it with a new key (SDD-15 section 8.5),
    and a popup's menu is a route Flet gives Python no way to close. A menu button is at least
    64 by 48, so it is clipped, and `face` decides the size. A screen reader hears a button
    named `label` (else the menu's tooltip): the menu's own button has no content to name it."""
    menu.content = None
    menu.style = ft.ButtonStyle(padding=0, shape=ft.RoundedRectangleBorder(radius=4))
    bar = ft.MenuBar(controls=[menu], style=PLAIN_BAR, clip_behavior=ft.ClipBehavior.HARD_EDGE)
    stack = ft.Stack([face, ft.Container(bar, left=0, top=0, right=0, bottom=0)])
    tip = menu.tooltip if isinstance(menu.tooltip, str) else ""
    return ft.Semantics(content=stack, label=label or tip or None, button=True)


def fill_cassim_menu(
    menu: ft.SubmenuButton,
    offers: BrowserOffers,
    app: AppMenu,
    run: Callable[[str], None],
    theme: Theme,
) -> None:
    """Draw the CASSim menu into a menu bar's button: its label (with the attention dot), its
    tooltip and its items. Called again whenever what the menu shows changes."""
    menu.content = cassim_button_content(offers, theme)
    menu.tooltip = needs_attention_tooltip(offers)
    menu.controls = menu_bar_controls(cassim_sections(offers, app), run, theme)
