"""The TI-Nspire CX CAS keymaps (FR-DEV-007: device data lives here, not in `cassim.device`).

Sources: `docs/design/shortcuts.md` and the emulator runs in `docs/testing/`. Handheld key names
are CASSim's own labels for the keypad keys; the computer names are browser `KeyboardEvent.key`
values with a `ctrl+`, `shift+` or `alt+` prefix.
"""

from cassim.core.settings import Settings
from cassim.device.editor import MARK
from cassim.device.keys import Binding, Key, Keymap, Keypad, gap
from cassim.device.profile import Profile
from cassim.devices.nspire import pages
from cassim.devices.nspire.menus import DOC, MENU, MENUS, WIZARDS

__all__ = ["DOC", "MENU", "PROFILE"]

MODIFIERS = ("shift", "ctrl")

_ARROWS = {
    "left": Binding("left"),
    "right": Binding("right"),
    "up": Binding("up"),
    "down": Binding("down"),
}

HANDHELD: Keymap = {
    **_ARROWS,
    "click": Binding("select"),  # the touchpad's centre: chooses in a menu
    "ctrl+up": Binding("dialog", "page_sorter"),
    "ctrl+left": Binding("prev_page"),
    "ctrl+right": Binding("next_page"),
    "esc": Binding("escape"),
    "ctrl+esc": Binding("undo"),
    "shift+esc": Binding("redo"),  # the keypad's shift, then esc (run 5, H8 b)
    "doc": Binding("open_menu", "doc"),
    "ctrl+doc": Binding("add_page"),
    "shift+doc": Binding("add_problem"),
    "menu": Binding("open_menu", "menu"),
    "tab": Binding("tab"),
    "shift+tab": Binding("shift_tab"),
    # shift, then an arrow extends the selection a step; in a matrix, left and right take the
    # cell's text, then cells along the row, and up and down cells down a column (emulator
    # run 9, R9-D4)
    "shift+left": Binding("select_left"),
    "shift+right": Binding("select_right"),
    "shift+up": Binding("select_cells", "row:-1"),
    "shift+down": Binding("select_cells", "row:1"),
    "var": Binding("open_menu", "variables"),
    "ctrl+var": Binding("insert", "→"),
    "ctrl+shift": Binding("caps"),  # the shift key's ctrl layer, CAPS
    "del": Binding("backspace", "whole"),  # a template goes in one press (run 5, F3)
    "ctrl+del": Binding("clear"),
    "=": Binding("insert", "="),
    "ctrl+=": Binding("open_menu", "relations"),
    "trig": Binding("open_menu", "trig"),
    "templates": Binding("open_menu", "templates"),
    "ctrl+templates": Binding("insert", ":="),
    "ctrl+t": Binding("graphs", "table"),  # the split-screen table on a Graphs page
    "catalog": Binding("open_menu", "catalog"),
    "ctrl+catalog": Binding("open_menu", "symbols"),
    "enter": Binding("enter"),
    # ⏎ chooses in a menu. In a matrix, piecewise or system template it adds a row below, as a
    # computer's alt+Enter does (TI's help, "Inserting a Row or Column into a Matrix"; not yet
    # seen on the emulator); elsewhere on a Calculator page it does nothing (results M3).
    "return": Binding("select", "return"),
    "ctrl+enter": Binding("approximate"),
    # shift, then enter adds a column to a matrix, as a computer's shift+Enter does; elsewhere
    # it does nothing (Simon, on a CX II, 2026-12-05).
    "shift+enter": Binding("grid_add", "col"),
    "plus": Binding("insert", "+"),
    "shift+plus": Binding("template", "integral"),
    "minus": Binding("insert", "-"),
    "shift+minus": Binding("template", "derivative"),
    "times": Binding("insert", "*"),
    "ctrl+times": Binding("insert_linear", f'"{MARK}"'),  # a pair of quotes
    "div": Binding("insert", "/"),
    "ctrl+div": Binding("template", "fraction"),
    "shift+div": Binding("insert", "\\"),
    "pow": Binding("insert", "^"),
    "ctrl+pow": Binding("template", "nth_root"),
    "square": Binding("power", "2"),
    "ctrl+square": Binding("template", "root"),
    "exp": Binding("insert", "ⅇ^"),
    "ctrl+exp": Binding("insert_linear", f"ln({MARK})"),  # as the menus paste a function
    "10x": Binding("insert", "10^"),
    "ctrl+10x": Binding("template", "log"),  # log with a base slot first
    "ctrl+(": Binding("insert_linear", f"[{MARK}]"),  # a bracket pair, cursor inside
    "ctrl+)": Binding("insert_linear", f"{{{MARK}}}"),
    # (−) negates: typed as it stands, so first on a line it does not take Ans as − does
    "neg": Binding("insert_linear", "-"),
    "ctrl+neg": Binding("insert", "Ans"),
    "space": Binding("insert", " "),
    "ctrl+space": Binding("insert", "_"),
    "EE": Binding("insert", "ᴇ"),
    "punct": Binding("open_menu", "punctuation"),
    "accent": Binding("accent"),  # the flag key's place: cycles the letter's accents
    "pi": Binding("open_menu", "symbols"),  # the π ⅈ ∞ ⅇ θ pop-up (run 8, R8-D2 H7 a)
    "ctrl+c": Binding("copy"),  # as on the handheld: ctrl, then the letter
    "ctrl+x": Binding("cut"),
    "ctrl+v": Binding("paste"),
    "ctrl+z": Binding("undo"),  # TI's shortcut sheet lists both for the handheld; a computer's
    "ctrl+y": Binding("redo"),  # the emulator's shift+Escape is not redo (S7 g); CASSim's is
    "ctrl+8": Binding("home"),
    "ctrl+2": Binding("end"),
    "ctrl+7": Binding("first_line"),  # the first history row (S5 b)
    "ctrl+1": Binding("last_line"),  # back to the entry line (S5 b2)
    "ctrl+tab": Binding("page_layout", "next"),  # the next pane of a split page
    "ctrl+menu": Binding("context_menu"),  # a sheet's context menu
}

COMPUTER: Keymap = {
    "ctrl+k": Binding("page_layout", "next"),  # Select app: the next pane of a split page
    "ctrl+Tab": Binding("page_layout", "next"),  # in a browser's tab, the browser's own
    "ctrl+4": Binding("page_layout", "group"),
    "ctrl+6": Binding("page_layout", "ungroup"),
    # Lists & Spreadsheet (check 6, E10, E23); other pages ignore them
    "ctrl+g": Binding("goto"),
    "ctrl+r": Binding("recalculate"),
    "PageUp": Binding("page_up"),
    "PageDown": Binding("page_down"),
    "ContextMenu": Binding("context_menu"),
    "shift+F10": Binding("context_menu"),
    "ArrowLeft": Binding("left"),
    "ArrowRight": Binding("right"),
    "ArrowUp": Binding("up"),
    "ArrowDown": Binding("down"),
    "Home": Binding("home_key"),  # with a history line picked it goes to the first line (H2 c)
    "End": Binding("end"),
    "Escape": Binding("escape"),
    "CapsLock": Binding("caps"),  # the same lock as the keypad's ctrl+shift
    "F1": Binding("dialog", "help"),
    "F2": Binding("open_menu", "menu"),
    "F4": Binding("open_menu", "doc"),
    "Tab": Binding("tab"),
    "shift+Tab": Binding("shift_tab"),
    "shift+ArrowLeft": Binding("select_left"),
    "shift+ArrowRight": Binding("select_right"),
    "shift+ArrowUp": Binding("select_cells", "row:-1"),
    "shift+ArrowDown": Binding("select_cells", "row:1"),
    "alt+shift+ArrowLeft": Binding("select_cells", "col:-1"),
    "alt+shift+ArrowRight": Binding("select_cells", "col:1"),
    "ctrl+shift+ArrowLeft": Binding("select_word_left"),
    "ctrl+shift+ArrowRight": Binding("select_word_right"),
    # the previous and next page, as the keypad's ctrl with an arrow, even while something is
    # typed: they are not word moves (emulator run 8, R8-D2 H7 b)
    "ctrl+ArrowLeft": Binding("prev_page"),
    "ctrl+ArrowRight": Binding("next_page"),
    "ctrl+Backspace": Binding("delete_word_left"),
    "ctrl+Delete": Binding("delete_word_right"),
    "shift+Home": Binding("select_to_start"),
    "shift+End": Binding("select_to_end"),
    "ctrl+a": Binding("select_all"),
    # The split-screen table on a Graphs page, as on the device. Most browsers keep ctrl+T for
    # a new tab and never pass it on: Menu > 7 Table does the same.
    "ctrl+t": Binding("graphs", "table"),
    "ctrl+i": Binding("add_page"),
    "ctrl+m": Binding("notes", "math_box"),  # a Math Box on a Notes page
    "ctrl+f": Binding("program", "find"),  # and its Find
    "ctrl+b": Binding("program", "store"),  # the Program Editor's Check syntax & store
    "ctrl+alt+i": Binding("add_problem"),
    "ctrl+s": Binding("dialog", "save"),
    "ctrl+o": Binding("dialog", "open_document"),
    "ctrl+n": Binding("new_document"),  # most browsers keep ctrl+N for a new window
    "ctrl+l": Binding("open_menu", "variables"),
    "ctrl+ArrowUp": Binding("dialog", "page_sorter"),
    "alt+ArrowRight": Binding("next_page"),
    "alt+ArrowLeft": Binding("prev_page"),
    "alt+shift+c": Binding("dialog", "view:computer"),
    "alt+shift+h": Binding("dialog", "view:handheld"),
    "alt+shift+t": Binding("dialog", "view:tablet"),
    "ctrl+c": Binding("copy"),
    "ctrl+x": Binding("cut"),
    "ctrl+v": Binding("paste"),
    "Backspace": Binding("backspace"),
    "Delete": Binding("delete"),
    "Enter": Binding("enter"),
    "ctrl+Enter": Binding("approximate"),
    # In a matrix: an empty row below, an empty column to the right; in a piecewise or system
    # template a row below (emulator run 8, R8-D1 F5 T8 c, R8-D2 T7)
    "alt+Enter": Binding("grid_add", "row"),
    "shift+Enter": Binding("grid_add", "col"),
    "ctrl+/": Binding("template", "fraction"),
    "ctrl+z": Binding("undo"),
    "ctrl+y": Binding("redo"),
    "ctrl+ ": Binding("insert", "_"),
    "ctrl+=": Binding("insert", "≠"),  # as the Teacher Software does
}


_ANGLE = {"radian": "RAD", "degree": "DEG", "gradian": "GRAD"}
_CALC = {"auto": "AUTO", "exact": "EXACT", "approximate": "APPROX"}
_DOMAIN = {"real": "REAL", "rectangular": "RECT", "polar": "POLAR"}


def status_line(settings: Settings) -> str:
    """The settings shown in the title bar: `RAD AUTO REAL`."""
    return f"{_ANGLE[settings.angle]} {_CALC[settings.calc]} {_DOMAIN[settings.domain]}"


_PAIR = 0.5  # the narrow keys that sit two to a column on the handheld


def _fn(name: str, label: str, ctrl: str = "", shift: str = "") -> Key:
    return Key(name, label, shift=shift, ctrl=ctrl, width=_PAIR, style="fn")


def _digit(name: str, ctrl: str = "") -> Key:
    return Key(name, name, ctrl=ctrl, style="digit")


def _alpha(name: str, label: str = "", ctrl: str = "", width: float = 0.0, join: str = "") -> Key:
    return Key(
        name,
        label or name,
        ctrl=ctrl,
        width=width or _ALPHA,
        height=_LETTER_H,
        style="alpha",
        join=join,
        outline=name in _OUTLINED,
    )


def _nav(name: str, label: str, ctrl: str = "", width: float = 1.0, *, shift: str = "") -> Key:
    return Key(name, label, shift=shift, ctrl=ctrl, width=width, style="nav")


_ALPHA = 5 / 9  # nine letter keys across the five-unit keypad
_LETTER_H = 0.75  # the letter keys are shorter than the others
_RETURN_TAB = 0.3  # how far return's upright rises into the row above (Simon, 2026-11-14)
# Letter widths of return's foot: a symmetric L, its foot as long as its upright is tall
# (tests/devices/nspire/test_keypad_shapes.py checks the two, in pixels)
_RETURN_FOOT = 1.3
_OUTLINED = frozenset("xyz")  # the usual variable names stand out
# The accent key, in the place of the handheld's flag key. The keypad draws it as a flag icon
# (`ui.views`); this text label, a letter with marks above and below, names it elsewhere.
ACCENT_LABEL = "ệ"
_SIDE = 1.0  # the columns either side of the touchpad
_PAD = 1.0  # each touchpad cell

# The handheld's key layout and secondary labels (FR-DEV-005), in CASSim's own drawing: no TI
# artwork. Units: a digit key is 1 wide; the keypad is 5 units across. Scratchpad and home have
# nothing to do yet, so they are gaps.
_MAIN: Keypad = (
    (
        _nav("esc", "esc", ctrl="undo"),
        gap(),
        Key("up", "▲", ctrl="sorter", width=_PAD, style="pad"),
        gap(),
        gap(_SIDE),
    ),
    (
        gap(_SIDE),
        Key("left", "◀", ctrl="◀ page", width=_PAD, style="pad"),
        Key("click", "●", width=_PAD, style="pad"),
        Key("right", "▶", ctrl="page ▶", width=_PAD, style="pad"),
        _nav("doc", "doc", ctrl="+page", shift="+problem"),
    ),
    (
        _nav("tab", "tab"),
        gap(),
        Key("down", "▼", width=_PAD, style="pad"),
        gap(),
        _nav("menu", "menu", ctrl="context menu"),
    ),
    (
        Key("ctrl", "ctrl", width=_PAIR * 2, style="ctrl"),
        _nav("shift", "shift", ctrl="CAPS"),
        gap(),
        _nav("var", "var", ctrl="sto→"),
        _nav("del", "del", ctrl="clear"),
    ),
    (
        _fn("=", "=", ctrl="≠≥▸"),
        _fn("trig", "trig"),
        _digit("7"),
        _digit("8"),
        _digit("9"),
        _fn("templates", "▦", ctrl=":="),
        _fn("catalog", "cat", ctrl="∞β°"),
    ),
    (
        _fn("pow", "^", ctrl="ⁿ√"),
        _fn("square", "x²", ctrl="√"),
        _digit("4"),
        _digit("5"),
        _digit("6"),
        _fn("times", "×", ctrl='""'),
        _fn("div", "÷", ctrl="a/b", shift="\\"),
    ),
    (
        _fn("exp", "eˣ", ctrl="ln"),
        _fn("10x", "10ˣ", ctrl="log"),
        _digit("1"),
        _digit("2"),
        _digit("3"),
        _fn("plus", "+", shift="∫"),
        _fn("minus", "−", shift="d/dx"),
    ),
    (
        _fn("(", "(", ctrl="[ ]"),
        _fn(")", ")", ctrl="{ }"),
        _digit("0"),
        _digit("."),
        Key("neg", "(−)", ctrl="ans", style="digit"),
        # the ring says this is the key that evaluates, not the small return (Simon, 2026-11-14)
        Key("enter", "enter", ctrl="≈", style="enter", outline=True),
    ),
)

# The letter block, alphabetical as on the CX II, or QWERTY (ten keys across) as a System Setting.
_ABC: Keypad = (
    tuple(
        _alpha(n, label)
        for n, label in (("EE", "EE"), *((c, c) for c in "abcdefg"), ("punct", "?!▸"))
    ),
    tuple(
        _alpha(n, label)
        for n, label in (("pi", "π▸"), *((c, c) for c in "hijklmn"), ("accent", ACCENT_LABEL))
    ),
    (
        *(_alpha(n, label) for n, label in ((",", ","), *((c, c) for c in "opqrstu"))),
        # only a short tab of return rises into this row: it is a small key, not enter
        Key("return", "", width=_ALPHA, height=_RETURN_TAB, style="alpha", join="down"),
    ),
    # Space and the foot of the L-shaped return fill the corner; space takes what the foot leaves
    (
        gap(_ALPHA, _LETTER_H),
        *(_alpha(c) for c in "vwxyz"),
        _alpha("space", "␣", ctrl="_", width=_ALPHA * (3 - _RETURN_FOOT)),
        Key("return", "⏎", width=_ALPHA * _RETURN_FOOT, height=_LETTER_H, style="alpha", join="up"),
    ),
)
_Q = 0.5  # ten QWERTY keys across
_QWERTY: Keypad = (
    tuple(_alpha(c, width=_Q) for c in "qwertyuiop"),
    (*(_alpha(c, width=_Q) for c in "asdfghjkl"), _alpha("return", "⏎", width=_Q)),
    (
        _alpha("EE", "EE", width=_Q),
        *(_alpha(c, width=_Q) for c in "zxcvbnm"),
        _alpha(",", ",", width=_Q),
        _alpha("punct", "?!▸", width=_Q),
    ),
    (
        gap(_Q, _LETTER_H),
        _alpha("pi", "π▸", width=_Q),
        _alpha("space", "␣", ctrl="_", width=_Q * 6),
        gap(_Q, _LETTER_H),
        _alpha("accent", ACCENT_LABEL, width=_Q),
    ),
)
KEYPAD: Keypad = (*_MAIN, *_ABC)
KEYPAD_QWERTY: Keypad = (*_MAIN, *_QWERTY)
KEYPADS = {"ABC": KEYPAD, "QWERTY": KEYPAD_QWERTY}  # the letter layouts, by setting name

# The device's names for its page types (`PageKind` values)
PAGES = {str(page_type.kind): page_type.title for page_type in pages.PAGES}


def _shortcuts(keymap: Keymap) -> Keymap:
    """The ctrl shortcuts with a letter or a digit (ctrl+I, ctrl+7)."""
    return {
        name: binding
        for name, binding in keymap.items()
        if name.startswith("ctrl+") and len(name) == len("ctrl+i") and name[-1].isalnum()
    }


# A ctrl shortcut with a letter or a digit works from both keyboards: on the keypad as ctrl, then
# the key (ctrl, I adds a page), on a computer as one chord (ctrl+7 is the first row). Where both
# bind a chord already they agree (tests/unit/test_keymap_shortcuts.py).
HANDHELD = {**_shortcuts(COMPUTER), **HANDHELD}
COMPUTER = {**_shortcuts(HANDHELD), **COMPUTER}

# The computer keys that stand for a keypad key. Each also takes that key's ctrl and shift
# layers where the computer keymap has nothing of its own for the chord: ctrl+F4 adds a page as
# ctrl, then doc does, shift+Escape redoes as shift, then esc (Simon, 2026-12-05: "Keyboard
# control should work the same as keypad control where reasonable"). A browser or the system
# may keep some chords (ctrl+F4 closes a tab, ctrl+Escape opens the Windows Start menu).
KEYPAD_KEYS = {
    "F2": "menu",
    "F4": "doc",
    "Enter": "enter",
    "Escape": "esc",
    "Tab": "tab",
    "Backspace": "del",
    "ArrowLeft": "left",
    "ArrowRight": "right",
    "ArrowUp": "up",
    "ArrowDown": "down",
}


def _keypad_layers(computer: Keymap, handheld: Keymap) -> Keymap:
    """The ctrl and shift layers of the keypad keys in `KEYPAD_KEYS`, as computer chords."""
    return {
        f"{layer}+{key}": handheld[f"{layer}+{pad}"]
        for key, pad in KEYPAD_KEYS.items()
        for layer in MODIFIERS
        if f"{layer}+{pad}" in handheld and f"{layer}+{key}" not in computer
    }


COMPUTER = {**COMPUTER, **_keypad_layers(COMPUTER, HANDHELD)}

PROFILE = Profile(
    "TI-Nspire CX CAS",
    HANDHELD,
    COMPUTER,
    MODIFIERS,
    KEYPAD,
    status_line,
    MENUS,
    WIZARDS,
    KEYPADS,
    PAGES,
)
