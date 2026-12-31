"""Built-in colour themes and their editable colour values."""

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass, field, fields, replace
from functools import lru_cache


@dataclass(frozen=True)
class Theme:
    background: str
    screen: str
    screen_text: str
    title_bar: str
    accent: str
    key: str
    key_text: str
    key_label: str
    modifier_on: str
    error: str
    selection: str
    # A keypad key's style (`digit`, `fn`, `nav`...) -> (fill, label colour); others use `key`.
    key_styles: Mapping[str, tuple[str, str]] = field(default_factory=dict)
    shift_label: str = "#e8b04a"  # the shift layer's small label (ctrl uses `key_label`)
    ctrl_label_dark: str = "#a6d2ff"
    ctrl_label_light: str = "#245c96"
    shift_label_light: str = "#965200"
    shift_outline: str = "#aa6500"
    key_outline: str = "#3d8053"  # x, y, z and enter
    ctrl_on: str = "#c6ddf7"
    ctrl_on_text: str = "#143a60"
    key_edge: str = "#14161a"
    status_text: str = "#ffd479"
    home_card: str = "#2b2f36"
    panel_text: str = "#f2f4f7"
    panel_accent: str = "#a6d2ff"
    menu_accent: str = "#a6d2ff"
    title_text: str = "#ffffff"
    accent_text: str = "#ffffff"
    sheet_axis: str = "#4d5a49"
    sheet_grid: str = "#66725f"
    sheet_header: str = "#cfd8c7"
    sheet_edit: str = "#ffffff"
    menu_hint: str = "#a9c4e0"
    menu_disabled: str = "#7d8894"  # a menu placeholder for a command CASSim does not have yet
    attention: str = "#e53935"  # the dot on the CASSim button (SDD-15 section 3)
    warning: str = "#f5c518"  # the warning triangle; a lesson's "not yet" feedback
    success: str = "#22c55e"  # a lesson's "well done" feedback
    chip_edge: str = "#6b7482"  # the outline of a status chip
    line_highlight: str = "#2f3f55"  # the current line in a code view
    # Graphs page function colours in the device's order (f1 blue, f2 red, f3 black = the
    # screen text, then magenta, green, orange, brown), drawn on the screen colour.
    graph_blue: str = "#1f4fe0"
    graph_red: str = "#d01c1c"
    graph_magenta: str = "#c0189c"
    graph_green: str = "#1e7b1e"
    graph_orange: str = "#c25400"
    graph_brown: str = "#8b4513"
    # The ClassPad's other two line colours (Style Settings), darkened to show on the screen
    graph_cyan: str = "#0a8fa6"
    graph_yellow: str = "#b59a00"
    # Data & Statistics plots, one colour per plotted series, in order
    plot_1: str = "#4f9dff"
    plot_2: str = "#ff6b6b"
    plot_3: str = "#5fd068"
    plot_4: str = "#ffb84d"
    plot_5: str = "#c77dff"
    plot_6: str = "#4dd0e1"
    shadow: str = "#000000"  # shadows and the dimmed layer behind a menu, used translucent
    pointer_fill: str = "#ffffff"  # the arrow the keypad's centre key moves
    pointer_edge: str = "#000000"
    on_error: str = "#ffffff"  # text on an error message's colour
    # An error message and the accent (a cursor, a selected point, a focused box) drawn on a
    # calculator's screen: the LCD colours by default, brighter on a matched dark or black
    # screen, where `error` and `accent` were 2.5:1 (code review, 2026-12-19)
    screen_error: str = "#b3261e"
    screen_accent: str = "#2462a1"
    on_error_muted: str = "#ffd0cc"
    problem_text: str = "#ff8a80"  # what is wrong with a dialog's field
    # The same on an on-screen dialog (decision 0047), whose ground is `title_bar` in every
    # theme (4.5:1 on it): `problem_text` is for light dialogs in the Light theme
    dialog_problem_text: str = "#ffa8a0"
    code_background: str = "#282a36"  # behind the code editor (its Dracula colours)
    # The code editor's colours for each kind of word (`cassim.runtime.pseudocode.colouring`),
    # on the page and on the trace's line band; plain text is `panel_text`
    code_keyword: str = "#ff8fd0"
    code_definition: str = "#ffb86c"  # TI-Basic: what makes a function (Func, Local)
    code_function: str = "#50fa7b"
    code_number: str = "#c9a6ff"
    code_string: str = "#f1fa8c"
    code_comment: str = "#aab4da"
    code_operator: str = "#8be9fd"

    def key_colours(self, style: str) -> tuple[str, str]:
        return self.key_styles.get(style, (self.key, self.key_text))


DARK = Theme(
    background="#14161a",
    screen="#e6ecdf",
    screen_text="#10140c",
    title_bar="#2f4a63",
    accent="#2462a1",
    key="#2b2f36",
    key_text="#f2f4f7",
    key_label="#a6d2ff",
    modifier_on="#e0a030",
    error="#b3261e",
    selection="#bcd3f0",
    key_styles={
        "digit": ("#4a515c", "#ffffff"),
        "fn": ("#2b2f36", "#f2f4f7"),
        "nav": ("#dfe3e8", "#14161a"),
        "pad": ("#dfe3e8", "#14161a"),
        "enter": ("#dfe3e8", "#14161a"),
        "alpha": ("#cfd4db", "#14161a"),
        "ctrl": ("#2462a1", "#ffffff"),
    },
)

LIGHT = replace(
    DARK,
    background="#f1f3f5",
    key_edge="#f1f3f5",
    status_text="#364b60",
    home_card="#ffffff",
    panel_text="#14161a",
    panel_accent="#245c96",
    attention="#c62828",
    problem_text="#b3261e",
    warning="#965200",
    success="#1e7b1e",
    chip_edge="#7d8894",
    line_highlight="#dbe7f4",
    code_background="#ffffff",  # behind CodeMirror's light theme, as the editor itself
    # at least 8.5:1 on the page, comments 7:1, so the code reads as firmly as plain text
    # beside it (Simon, 2026-12-20: they were 5.5 to 7:1)
    code_keyword="#741e79",
    code_definition="#841a1a",
    code_function="#154388",
    code_number="#693900",
    code_string="#134f23",
    code_comment="#4a525b",
    code_operator="#004d5c",
)
HIGH_CONTRAST = replace(
    DARK,
    background="#000000",
    screen="#ffffff",
    screen_text="#000000",
    key="#000000",
    key_text="#ffffff",
    key_edge="#ffffff",
    status_text="#ffffff",
    home_card="#000000",
    attention="#ff5252",
    warning="#ffd600",
    success="#00e676",
    chip_edge="#ffffff",
    line_highlight="#003a70",
    code_comment="#c3cbef",
    key_styles={
        "digit": ("#000000", "#ffffff"),
        "fn": ("#000000", "#ffffff"),
        "nav": ("#ffffff", "#000000"),
        "pad": ("#ffffff", "#000000"),
        "enter": ("#ffffff", "#000000"),
        "alpha": ("#ffffff", "#000000"),
        "ctrl": ("#2462a1", "#ffffff"),
    },
)
THEMES: dict[str, Theme] = {"Dark": DARK, "Light": LIGHT, "High contrast": HIGH_CONTRAST}
THEME_NAMES = tuple(THEMES)  # the presets, in the order every Appearance dialog shows them
DEFAULT_THEME = "Dark"  # FR-THEME-001
COLOUR_FIELDS = tuple(item.name for item in fields(Theme) if item.name != "key_styles")
STYLE_FIELDS = tuple(f"{style}.{part}" for style in DARK.key_styles for part in ("fill", "text"))
THEME_FIELDS = (*COLOUR_FIELDS, *STYLE_FIELDS)
_HEX = re.compile(r"#[0-9a-fA-F]{6}\Z")
SRGB_THRESHOLD = 0.04045
SRGB_LINEAR_LIMIT = 0.0031308  # the same point, in linear light


def theme_colours(theme: Theme) -> dict[str, str]:
    colours = {name: getattr(theme, name) for name in COLOUR_FIELDS}
    for style, (fill, text) in theme.key_styles.items():
        colours[f"{style}.fill"] = fill
        colours[f"{style}.text"] = text
    return colours


def valid_theme_overrides(value: object) -> bool:
    return isinstance(value, dict) and all(
        isinstance(name, str)
        and name in THEME_FIELDS
        and isinstance(colour, str)
        and _HEX.fullmatch(colour) is not None
        for name, colour in value.items()
    )


# A calculator's screen when Appearance > Calculator screen is "Match the theme" (Simon,
# 2026-12-18): dark in Dark, white in Light and black in High contrast, with curves, sheet lines
# and selection that show on it. "Like the calculator" keeps each preset's light LCD colours.
_BRIGHT_CURVES = {
    "graph_blue": "#6ea8ff",
    "graph_red": "#ff7070",
    "graph_magenta": "#f07ad8",
    "graph_green": "#5fd068",
    "graph_orange": "#ffa94d",
    "graph_brown": "#d9a273",
    "graph_cyan": "#4dd0e1",
    "graph_yellow": "#f5d547",
}
SCREEN_MATCHING: dict[str, dict[str, str]] = {
    "Dark": {
        "screen": "#1b1f24",
        "screen_text": "#e8eaed",
        "selection": "#2f4f73",
        "sheet_axis": "#9aa4ae",
        "sheet_grid": "#4a525c",
        "sheet_header": "#2b3139",
        "sheet_edit": "#0f1216",
        "screen_error": "#ff8a80",
        "screen_accent": "#6ea8ff",
        **_BRIGHT_CURVES,
    },
    "Light": {
        "screen": "#ffffff",
        "screen_text": "#000000",
        "sheet_header": "#e3e7ec",  # neutral, not the LCD's green, by a white screen
        "graph_yellow": "#8f7a00",  # the preset's own is too faint on white
    },
    "High contrast": {
        "screen": "#000000",
        "screen_text": "#ffffff",
        "selection": "#003a70",
        "sheet_axis": "#ffffff",
        "sheet_grid": "#808080",
        "sheet_header": "#1f1f1f",
        "sheet_edit": "#000000",
        "screen_error": "#ff8a80",
        "screen_accent": "#6ea8ff",
        **_BRIGHT_CURVES,
    },
}


def preset(name: str, *, match_screen: bool = False) -> Theme:
    """A preset's own colours; with `match_screen`, its calculator screen matches the theme."""
    base = THEMES[name]
    return replace(base, **SCREEN_MATCHING[name]) if match_screen else base


# Key colours (Simon, 2026-12-20): the few a person changes first, by label. Every other colour
# in FOLLOWS moves with its key colour when that changes, unless it is customised itself; the
# rest keep the preset's value until customised.
KEY_COLOURS: tuple[tuple[str, str], ...] = (
    ("Background", "background"),
    ("Text", "panel_text"),
    ("Accent", "accent"),
    ("Error", "error"),
    ("Calculator screen", "screen"),
    ("Screen text", "screen_text"),
    ("Keys", "key"),
)
KEY_LABELS = {key: label for label, key in KEY_COLOURS}
_FOLLOWERS: dict[str, tuple[str, ...]] = {
    "background": ("home_card", "code_background", "key_edge"),
    "panel_text": ("title_text", "status_text", "menu_hint", "chip_edge"),
    "accent": (
        "title_bar", "panel_accent", "menu_accent", "ctrl_on", "ctrl_on_text", "accent_text",
        "line_highlight", "screen_accent", "key_label", "ctrl.fill", "ctrl.text",
    ),
    "error": (
        "on_error", "on_error_muted", "problem_text", "dialog_problem_text", "screen_error",
        "attention",
    ),
    "screen": ("selection", "sheet_header", "sheet_edit"),
    "screen_text": ("sheet_axis", "sheet_grid"),
    "key": ("key_text", "digit.fill", "digit.text", "fn.fill", "fn.text"),
}  # fmt: skip
FOLLOWS: dict[str, str] = {field: key for key, group in _FOLLOWERS.items() for field in group}
# Text drawn on a colour: after following, it is kept readable there (4.5:1)
READ_ON: dict[str, str] = {
    "title_text": "title_bar",
    "accent_text": "accent",
    "ctrl_on_text": "ctrl_on",
    "ctrl.text": "ctrl.fill",
    "on_error": "error",
    "key_text": "key",
    "digit.text": "digit.fill",
    "fn.text": "fn.fill",
    "screen_text": "screen",
    "panel_text": "background",
}
# A colour drawn behind text: after following, it is kept where the text reads on it
BEHIND: dict[str, str] = {
    "line_highlight": "panel_text",
    "home_card": "panel_text",
    "code_background": "panel_text",
    "selection": "screen_text",
    "sheet_header": "screen_text",
    "sheet_edit": "screen_text",
}
READABLE = 4.5
BODY_TEXT = 7.0  # Text and Screen text, when a new ground makes them change
GREY_CHROMA = 0.02  # an OKLab chroma below this has no hue to speak of
MAX_CHROMA = 0.32


def _linear(value: float) -> float:
    return value / 12.92 if value <= SRGB_THRESHOLD else ((value + 0.055) / 1.055) ** 2.4


def _gamma(value: float) -> float:
    value = min(1.0, max(0.0, value))
    return 12.92 * value if value <= SRGB_LINEAR_LIMIT else 1.055 * value ** (1 / 2.4) - 0.055


def to_oklab(colour: str) -> tuple[float, float, float]:
    r, g, b = (_linear(int(colour[n : n + 2], 16) / 255) for n in (1, 3, 5))
    l_ = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m_ = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s_ = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (
        0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
        1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
        0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_,
    )


def from_oklab(lab: tuple[float, float, float]) -> str:
    big_l, a, b = lab
    l_ = (big_l + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (big_l - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (big_l - 0.0894841775 * a - 1.2914855480 * b) ** 3
    rgb = (
        4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
        -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
        -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_,
    )
    return "#" + "".join(f"{round(_gamma(v) * 255):02x}" for v in rgb)


def follow(colour: str, was: str, now: str) -> str:
    """`colour` moved as its key colour moved from `was` to `now`, in OKLab's lightness, chroma
    and hue, where equal steps look equal: the same change of lightness, its strength scaled
    and its hue turned as the key's were (a grey key's new hue and strength are taken as
    they are)."""
    if was.lower() == now.lower():
        return colour
    (lc, cc, hc), (lw, cw, hw), (ln, cn, hn) = (_lch(to_oklab(c)) for c in (colour, was, now))
    if cw > GREY_CHROMA:
        chroma, hue = cc * cn / cw, hc + hn - hw
    else:
        chroma, hue = cn, hn
    chroma = min(chroma, MAX_CHROMA)
    lightness = min(1.0, max(0.0, lc + ln - lw))
    return from_oklab((lightness, chroma * math.cos(hue), chroma * math.sin(hue)))


def _lch(lab: tuple[float, float, float]) -> tuple[float, float, float]:
    return lab[0], math.hypot(lab[1], lab[2]), math.atan2(lab[2], lab[1])


def readable(text: str, ground: str, goal: float = READABLE) -> str:
    """`text`, made lighter or darker until it reads on `ground` (`goal`, 4.5:1 by default),
    towards whichever of white and black reads better there."""
    if contrast(text, ground) >= goal:
        return text
    target = "#ffffff" if contrast("#ffffff", ground) >= contrast("#000000", ground) else "#000000"
    start, end = to_oklab(text), to_oklab(target)
    for step in range(1, 21):
        t = step / 20
        mixed = from_oklab(tuple(s + (e - s) * t for s, e in zip(start, end, strict=True)))  # ty: ignore[invalid-argument-type]
        if contrast(mixed, ground) >= goal:
            return mixed
    return target


def worked_out(
    name: str, overrides: Mapping[str, str], *, match_screen: bool = False
) -> dict[str, str]:
    """Every colour of preset `name` with `overrides`: a key colour that is overridden moves
    the colours that follow it (FOLLOWS) and are not overridden themselves, and text on a
    colour is then kept readable there (READ_ON) unless it is overridden."""
    own = theme_colours(preset(name, match_screen=match_screen))
    colours = dict(own)
    for shade, key in FOLLOWS.items():
        # text on a colour keeps its own colour, made readable below, rather than tinted
        if shade not in overrides and key in overrides and shade in own and shade not in READ_ON:
            colours[shade] = follow(own[shade], own[key], overrides[key])
    colours.update({k: v for k, v in overrides.items() if k in colours})
    for text, ground in READ_ON.items():  # first the text, then what goes behind it
        moved = colours[text] != own[text] or colours[ground] != own[ground]
        if text not in overrides and moved:
            goal = BODY_TEXT if text in KEY_LABELS else READABLE
            colours[text] = readable(colours[text], colours[ground], goal)
    for ground, text in BEHIND.items():
        moved = colours[text] != own[text] or colours[ground] != own[ground]
        if ground not in overrides and moved:
            colours[ground] = readable(colours[ground], colours[text])
    return colours


def themed(name: str, overrides: Mapping[str, str], *, match_screen: bool = False) -> Theme:
    """The preset with the user's own colours. The apps read it many times in each redraw, so the
    last few are kept."""
    return _themed(name, tuple(overrides.items()), match_screen=match_screen)


@lru_cache(maxsize=16)
def _themed(name: str, overrides: tuple[tuple[str, str], ...], *, match_screen: bool) -> Theme:
    base = preset(name, match_screen=match_screen)
    colours = worked_out(name, dict(overrides), match_screen=match_screen)
    styles = {
        style: (colours[f"{style}.fill"], colours[f"{style}.text"]) for style in base.key_styles
    }
    return replace(base, **{key: colours[key] for key in COLOUR_FIELDS}, key_styles=styles)


def luminance(colour: str) -> float:
    components = [int(colour[n : n + 2], 16) / 255 for n in (1, 3, 5)]
    linear = [
        v / 12.92 if v <= SRGB_THRESHOLD else ((v + 0.055) / 1.055) ** 2.4 for v in components
    ]
    return sum(a * b for a, b in zip(linear, (0.2126, 0.7152, 0.0722), strict=True))


def contrast(a: str, b: str) -> float:
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


# The colours the Appearance dialog offers to pick from (`cassim.app.appearance`)
PALETTE = (
    "#000000",
    "#14161a",
    "#2b2f36",
    "#4a515c",
    "#808080",
    "#cfd4db",
    "#f1f3f5",
    "#ffffff",
    "#143a60",
    "#245c96",
    "#2462a1",
    "#7fb2e8",
    "#a6d2ff",
    "#c6ddf7",
    "#27603c",
    "#3d8053",
    "#78b590",
    "#e8b04a",
    "#aa6500",
    "#965200",
    "#e0a030",
    "#b3261e",
    "#6a428a",
    "#f0d7b4",
)

# Text on a colour of the user's own: near-black on a light one, white on a dark one
INK_ON_LIGHT = "#111111"
INK_ON_DARK = "#ffffff"
