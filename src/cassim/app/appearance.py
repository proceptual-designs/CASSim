"""The colour theme and text size every app shares: one choice for the whole of CASSim, saved
shell-wide, and the one Appearance dialog that changes it (SDD-15 section 7; FR-THEME-001,
FR-THEME-002, NFR-USE-003)."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import NamedTuple

import flet as ft

from cassim.app.sizes import dialog_width
from cassim.app.theme import (
    DEFAULT_THEME,
    PALETTE,
    THEME_FIELDS,
    THEME_NAMES,
    THEMES,
    Theme,
    preset,
    theme_colours,
    themed,
    valid_theme_overrides,
)

APPEARANCE_KEY = "cassim.appearance"  # shell-wide: Home and every app read the same text
LEGACY_KEY = "cassim.system"  # the Nspire's System Settings, which held the theme until SDD-15
INVALID = "Saved theme settings are invalid; Dark defaults are in use."
CUSTOMISE_HINT = "Tap a swatch or type #RRGGBB. Custom colours may reduce contrast."
# Text size, as Noether's Zoom was (50% to 200% in steps of 5%): what each app makes larger is
# in SDD-15 section 7.4
TEXT_SIZE_LABEL = "Text size"
MIN_TEXT_SIZE, MAX_TEXT_SIZE, TEXT_SIZE_STEPS = 0.5, 2.0, 30
TEXT_SIZE_STEP = 0.05
# The calculators (Noether, Cauchy, Scientific) go up to 150%: their screens have no room
# for more (Simon, 2026-12-18). The stored size is still the shared one, up to 200%.
CALCULATOR_TEXT_SIZE = 1.5
CALCULATOR_CAP_NOTE = "Calculators show up to 150%."
# The calculators' screens (Noether, Cauchy, Scientific): in the theme's own colours, or in the
# device's light LCD colours (Simon, 2026-12-18; the default matches the theme)
SCREEN_LABEL = "Calculator screen"
MATCH_THEME, LIKE_CALCULATOR = "theme", "calculator"
SCREEN_CHOICES = {MATCH_THEME: "Match the theme", LIKE_CALCULATOR: "Like the calculator"}
SCREEN_NOTE = "Calculators only."


@dataclass
class Appearance:
    """The chosen preset, the colours changed in each preset (only the changes) and the text
    size (None until one is chosen: an app may then take its own older setting, once)."""

    theme_name: str = DEFAULT_THEME
    theme_overrides: dict[str, dict[str, str]] = field(default_factory=dict)
    text_size: float | None = None
    calculator_screen: str = MATCH_THEME

    @property
    def match_screen(self) -> bool:
        """Whether the calculators' screens take the theme's colours."""
        return self.calculator_screen == MATCH_THEME

    @property
    def text_scale(self) -> float:
        """The text size as a factor, 1 when none was chosen."""
        return 1.0 if self.text_size is None else self.text_size

    def text_scale_up_to(self, largest: float) -> float:
        """The text size as a factor, no larger than `largest` (an app's own limit)."""
        return min(self.text_scale, largest)

    @property
    def calculator_text_scale(self) -> float:
        """The text size a calculator uses: a size over 150% shows as 150% there."""
        return self.text_scale_up_to(CALCULATOR_TEXT_SIZE)

    @property
    def theme(self) -> Theme:
        return themed(
            self.theme_name,
            self.theme_overrides.get(self.theme_name, {}),
            match_screen=self.match_screen,
        )

    @property
    def mode(self) -> ft.ThemeMode:
        return theme_mode(self.theme_name)

    def dumps(self) -> str:
        data: dict[str, object] = {
            "theme_name": self.theme_name,
            "theme_overrides": self.theme_overrides,
        }
        if self.text_size is not None:
            data["text_size"] = self.text_size
        data["calculator_screen"] = self.calculator_screen
        return json.dumps(data)

    @classmethod
    def from_data(cls, data: object) -> Appearance | None:
        """The appearance `data` describes, or None when any part of it is not valid."""
        if not isinstance(data, dict):
            return None
        name = data.get("theme_name", DEFAULT_THEME)
        overrides = data.get("theme_overrides", {})
        if not (
            isinstance(name, str)
            and name in THEMES
            and isinstance(overrides, dict)
            and all(
                isinstance(key, str) and key in THEMES and valid_theme_overrides(value)
                for key, value in overrides.items()
            )
        ):
            return None
        overrides = {key: dict(value) for key, value in overrides.items() if value}
        screen = data.get("calculator_screen")
        return cls(
            name,
            overrides,
            read_text_size(data.get("text_size")),
            screen if isinstance(screen, str) and screen in SCREEN_CHOICES else MATCH_THEME,
        )


def read_text_size(value: object) -> float | None:
    """A saved text size, or None when there is none or it is out of range (the theme is kept:
    a bad size alone is not worth a warning)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if not MIN_TEXT_SIZE <= value <= MAX_TEXT_SIZE:
        return None
    return round(float(value), 2)


def theme_mode(name: str) -> ft.ThemeMode:
    """Flet's light or dark mode for a preset: only Light is light."""
    return ft.ThemeMode.LIGHT if name == "Light" else ft.ThemeMode.DARK


class Loaded(NamedTuple):
    appearance: Appearance
    error: str  # a message for the person, empty unless the saved text was unreadable
    saved: bool  # a theme was saved in this browser (so an app's own older choice is not used)
    migrated: bool = False  # it came from the Nspire's old settings and is not yet in its own key


async def load_appearance(read: Callable[[str], Awaitable[str | None]]) -> Loaded:
    """The saved appearance. Before SDD-15 the theme was kept in the Nspire's System Settings,
    so a browser that has nothing under `APPEARANCE_KEY` takes its theme from there."""
    text = await read(APPEARANCE_KEY)
    legacy = text is None
    if text is None:
        text = await read(LEGACY_KEY)
        if text is None:
            return Loaded(Appearance(), "", saved=False)
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if legacy and isinstance(data, dict) and "theme_name" not in data:
        return Loaded(Appearance(), "", saved=False)  # from before themes could be chosen
    found = Appearance.from_data(data)
    if found is None:
        return Loaded(Appearance(), INVALID, saved=True)
    return Loaded(found, "", saved=True, migrated=legacy)


def field_label(name: str) -> str:
    return name.replace(".", " ").replace("_", " ").capitalize()


def pick_colour(page: ft.Page, title: str, edge: str, selected: Callable[[str], None]) -> None:
    def choose(colour: str) -> None:
        page.pop_dialog()
        selected(colour)
        page.update()

    page.show_dialog(
        ft.AlertDialog(
            title=ft.Text(title),
            content=ft.Row(
                [
                    ft.IconButton(
                        icon=ft.Icons.CIRCLE,
                        icon_color=colour,
                        style=ft.ButtonStyle(side=ft.BorderSide(1, edge)),
                        tooltip=colour,
                        on_click=lambda _, value=colour: choose(value),
                    )
                    for colour in PALETTE
                ],
                wrap=True,
                width=220,
            ),
            actions=[ft.TextButton("Cancel", on_click=lambda _: page.pop_dialog())],
        )
    )


def percent(size: float) -> str:
    return f"{round(size * 100)}%"


class AppearanceDialog:
    """CASSim > Appearance…: the preset, the text size, the app's own look (`extra`, such as
    Scientific's calculator model) and, folded away, every colour of the preset. A change of
    preset or text size is shown at once through `on_preview`; Cancel puts the saved look back.
    Buttons in Material order: Reset preset on the left, then Cancel and Save on the right
    (SDD-15 sections 7.3, 9.1)."""

    largest = MAX_TEXT_SIZE  # the Text size slider's top (`CalculatorAppearanceDialog`)
    calculators = True  # False where there is no calculator screen (`CodeAppearanceDialog`)
    # The app's own few colours, in a section of their own above Customise colours, which
    # then leaves them out (`CodeAppearanceDialog`'s Code colours): (label, field) pairs
    own_title = ""
    own_colours: tuple[tuple[str, str], ...] = ()

    def __init__(
        self,
        page: ft.Page,
        appearance: Appearance,
        on_save: Callable[[Appearance], None],
        *,
        extra: Sequence[ft.Control] = (),
        on_preview: Callable[[Appearance], None] | None = None,
    ) -> None:
        self.page = page
        largest, calculators = self.largest, self.calculators
        self.saved = appearance
        self.on_save = on_save
        self.on_preview = on_preview
        self.previewed = False
        self.drafts = {name: dict(v) for name, v in appearance.theme_overrides.items()}
        self.selected = appearance.theme_name
        self.text_size = appearance.text_size
        self.calculator_screen = appearance.calculator_screen
        self.edge = appearance.theme.chip_edge
        width = dialog_width(page, 300)
        self.boxes = {
            name: ft.TextField(label=field_label(name), value=value, width=width - 80, dense=True)
            for name, value in theme_colours(self._preset(self.selected)).items()
        }
        self.swatches: dict[str, ft.IconButton] = {}
        own = {key: label for label, key in self.own_colours}
        for key, label in own.items():
            self.boxes[key].label = label
        rows = [self._row(name) for name in THEME_FIELDS if name not in own]
        self.own = ft.Column([self._row(name) for name in own], spacing=8, visible=False)
        self.own_fold = ft.TextButton(
            self.own_title, icon=ft.Icons.EXPAND_MORE, on_click=self._fold_own, visible=bool(own)
        )
        self.choice = ft.SegmentedButton(
            selected=[self.selected],
            segments=[ft.Segment(value=name, label=name) for name in THEME_NAMES],
            show_selected_icon=False,
            on_change=self._choose,
        )
        self.colours = ft.Column(
            [ft.Text(CUSTOMISE_HINT, size=12), *rows], spacing=8, visible=False
        )
        self.customise = ft.TextButton(
            "Customise colours", icon=ft.Icons.EXPAND_MORE, on_click=self._fold
        )
        # An app with a smaller limit shows the stored size up to it; the stored size only
        # changes when the slider is moved here
        shown = appearance.text_scale_up_to(largest)
        self.size_shown = ft.Text(percent(shown), width=48)
        self.size_slider = ft.Slider(
            min=MIN_TEXT_SIZE * 100,
            max=largest * 100,
            divisions=round((largest - MIN_TEXT_SIZE) / TEXT_SIZE_STEP),
            value=round(shown * 100),
            label="{value}%",
            expand=True,
            on_change=self._sizing,
            on_change_end=self._sized,
        )
        size_row = ft.Row([self.size_slider, self.size_shown], spacing=4, width=width)
        size_note = [ft.Text(CALCULATOR_CAP_NOTE, size=12)] if largest < MAX_TEXT_SIZE else []
        # The calculators' screens: greyed in an app that has none (Pseudocode & Python)
        self.screen_choice = ft.SegmentedButton(
            selected=[self.calculator_screen],
            segments=[ft.Segment(value=key, label=label) for key, label in SCREEN_CHOICES.items()],
            show_selected_icon=False,
            disabled=not calculators,
            on_change=self._screen_chosen,
        )
        screen_note = [] if calculators else [ft.Text(SCREEN_NOTE, size=12)]
        self.reset = ft.TextButton("Reset preset", on_click=self._reset)
        self.cancel = ft.TextButton("Cancel", on_click=self._cancel)
        self.save = ft.TextButton("Save", on_click=self._save)
        self.content = ft.Column(
            [
                ft.Text("Theme", size=13, weight=ft.FontWeight.W_600),
                self.choice,
                ft.Text(TEXT_SIZE_LABEL, size=13, weight=ft.FontWeight.W_600),
                size_row,
                *size_note,
                ft.Text(SCREEN_LABEL, size=13, weight=ft.FontWeight.W_600),
                self.screen_choice,
                *screen_note,
                *extra,
                self.own_fold,
                self.own,
                self.customise,
                self.colours,
            ],
            scroll=ft.ScrollMode.AUTO,
            tight=True,
            width=width,
            spacing=10,
        )
        self.dialog = ft.AlertDialog(
            title=ft.Text("Appearance"),
            content=self.content,
            actions=[self.reset, ft.Row([self.cancel, self.save], tight=True, spacing=4)],
            actions_alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        )
        self._show(self.selected)
        page.show_dialog(self.dialog)

    # ---- what a tap does ----------------------------------------------------------------------

    def select(self, name: str) -> None:
        """Choose a preset, as a tap on its segment does."""
        self.choice.selected = [name]
        self._choose(None)

    def _choose(self, _: object) -> None:
        name = self.choice.selected[0] if self.choice.selected else self.selected
        if name not in THEMES or not self._collect():
            self.choice.selected = [self.selected]
            self.page.update()
            return
        self.selected = name
        self._show(name)
        self._preview()
        self.page.update()

    def choose_screen(self, choice: str) -> None:
        """Choose how the calculators' screens look, as a tap on its segment does."""
        self.screen_choice.selected = [choice]
        self._screen_chosen(None)

    def _screen_chosen(self, _: object) -> None:
        chosen = self.screen_choice.selected[0] if self.screen_choice.selected else ""
        if chosen not in SCREEN_CHOICES or not self._collect():
            self.screen_choice.selected = [self.calculator_screen]
            self.page.update()
            return
        self.calculator_screen = chosen
        self._show(self.selected)  # the screen colours' defaults change with it
        self._preview()
        self.page.update()

    def set_text_size(self, size: float) -> None:
        """Choose a text size (a factor), as letting go of the slider does."""
        self.size_slider.value = round(size * 100)
        self._sized(None)

    def _sizing(self, _: object) -> None:
        """The slider moving: its number follows; the app is drawn again when it is let go."""
        self.size_shown.value = percent((self.size_slider.value or 100) / 100)
        self.page.update()

    def _sized(self, _: object) -> None:
        self.text_size = round((self.size_slider.value or 100) / 100, 2)
        self.size_shown.value = percent(self.text_size)
        self._preview()
        self.page.update()

    def _fold(self, _: object) -> None:
        self._unfold(not self.colours.visible)
        self.page.update()

    def _fold_own(self, _: object) -> None:
        self.own.visible = not self.own.visible
        self.own_fold.icon = ft.Icons.EXPAND_LESS if self.own.visible else ft.Icons.EXPAND_MORE
        self._fit()
        self.page.update()

    def _reset(self, _: object) -> None:
        self.drafts.pop(self.selected, None)
        self._show(self.selected)
        self._preview()
        self.page.update()

    def _cancel(self, _: object) -> None:
        self.page.pop_dialog()
        if self.previewed and self.on_preview is not None:
            self.on_preview(self.saved)  # the saved look again

    def _save(self, _: object) -> None:
        if not self._collect():
            return
        self.page.pop_dialog()
        self.on_save(self.draft())

    # ---- the colours --------------------------------------------------------------------------

    def draft(self) -> Appearance:
        return Appearance(
            self.selected,
            {name: dict(v) for name, v in self.drafts.items() if v},
            self.text_size,
            self.calculator_screen,
        )

    def _preset(self, name: str) -> Theme:
        """A preset's colours with the screen as chosen here: Customise colours starts there."""
        return preset(name, match_screen=self.calculator_screen == MATCH_THEME)

    def _preview(self) -> None:
        if self.on_preview is not None:
            self.previewed = True
            self.on_preview(self.draft())

    def _row(self, name: str) -> ft.Control:
        box = self.boxes[name]
        swatch = ft.IconButton(
            icon=ft.Icons.CIRCLE,
            icon_color=box.value,
            style=ft.ButtonStyle(side=ft.BorderSide(1, self.edge)),
            tooltip=f"Choose {box.label}",
            on_click=lambda _, key=name: self._pick(key),
        )
        self.swatches[name] = swatch
        box.on_change = lambda _, key=name: self._typed(key)
        return ft.Row([box, swatch], spacing=8, tight=True)

    def _show(self, name: str) -> None:
        values = theme_colours(self._preset(name))
        values.update(self.drafts.get(name, {}))
        for key, box in self.boxes.items():
            box.value = values[key]
            box.error = None
            self.swatches[key].icon_color = values[key]

    def _unfold(self, shown: bool) -> None:
        self.colours.visible = shown
        self.customise.icon = ft.Icons.EXPAND_LESS if shown else ft.Icons.EXPAND_MORE
        self._fit()

    def _fit(self) -> None:
        """An open list of colours scrolls inside the dialog, so the dialog keeps to the window."""
        room = min(450, max(180, (self.page.height or 700) - 200))
        self.content.height = room if self.colours.visible or self.own.visible else None

    def _collect(self) -> bool:
        values = {key: (box.value or "").strip() for key, box in self.boxes.items()}
        if not valid_theme_overrides(values):
            for name, box in self.boxes.items():
                box.error = None if valid_theme_overrides({name: values[name]}) else "Use #RRGGBB"
            self._unfold(True)  # the mistake is in the folded colours: show them
            self.page.update()
            return False
        defaults = theme_colours(self._preset(self.selected))
        self.drafts[self.selected] = {
            name: value for name, value in values.items() if value != defaults[name]
        }
        return True

    def _pick(self, name: str) -> None:
        def set_colour(colour: str) -> None:
            self.boxes[name].value = colour
            self.boxes[name].error = None
            self.swatches[name].icon_color = colour
            self._preview_colours()

        pick_colour(self.page, str(self.boxes[name].label), self.edge, set_colour)

    def _typed(self, name: str) -> None:
        value = (self.boxes[name].value or "").strip()
        if valid_theme_overrides({name: value}):
            self.swatches[name].icon_color = value
            self._preview_colours()
            self.page.update()

    def _preview_colours(self) -> None:
        """A colour chosen or typed shows in the app at once (section 7.3: changes preview live)
        once every box holds a colour; Cancel puts the saved look back."""
        values = {key: (box.value or "").strip() for key, box in self.boxes.items()}
        if valid_theme_overrides(values) and self._collect():
            self._preview()


def appearance_dialog(
    page: ft.Page,
    appearance: Appearance,
    on_save: Callable[[Appearance], None],
    *,
    extra: Sequence[ft.Control] = (),
    on_preview: Callable[[Appearance], None] | None = None,
) -> AppearanceDialog:
    """Open the Appearance dialog (see `AppearanceDialog`)."""
    return AppearanceDialog(page, appearance, on_save, extra=extra, on_preview=on_preview)


class CodeAppearanceDialog(AppearanceDialog):
    """The Appearance dialog in Pseudocode & Python, which has no calculator screen: Calculator
    screen is greyed, with a note that it is for the calculators. The code's colours have a
    section of their own (Simon, 2026-12-20: they were among the many in Customise colours)."""

    calculators = False
    own_title = "Code colours"
    own_colours = (
        ("Keywords", "code_keyword"),
        ("Functions", "code_function"),
        ("Numbers", "code_number"),
        ("Strings", "code_string"),
        ("Comments", "code_comment"),
        ("Operators", "code_operator"),
    )


class CalculatorAppearanceDialog(AppearanceDialog):
    """The Appearance dialog in Noether, Cauchy and Scientific: Text size goes up to 150%
    (a larger size chosen elsewhere shows as 150% and is kept unless the slider is moved)."""

    largest = CALCULATOR_TEXT_SIZE


def calculator_appearance_dialog(
    page: ft.Page,
    appearance: Appearance,
    on_save: Callable[[Appearance], None],
    *,
    extra: Sequence[ft.Control] = (),
    on_preview: Callable[[Appearance], None] | None = None,
) -> AppearanceDialog:
    """Open a calculator's Appearance dialog (see `CalculatorAppearanceDialog`)."""
    return CalculatorAppearanceDialog(page, appearance, on_save, extra=extra, on_preview=on_preview)
