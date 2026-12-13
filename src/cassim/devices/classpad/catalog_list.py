"""The Catalog keyboard's list (SDD-16 section 4.3; guide digest section 2.4; emulator check 2,
part J and follow-ups 5 and 6).

On the device the Catalog tab is one alphabetical list of every function, command and system
variable, with letter buttons to jump along it, a Form choice and INPUT to type the selected
name. The Forms are All, Func (the functions, listed with their `(`), Cmd (commands, keywords
such as ` and`, and the operators), Sys (system variables such as `ans` and the sequence terms
`aₙ`) and User (the functions the user has defined). All is the built-in list: the user's
functions are only under User (check 3, row L1: All lists 672 names, and `cis( f( g( h(` from
User are not among them). Check 4 (P1) counted 215 functions, 307 commands and 180 system
variables, 702 in all: the 30 that All leaves out are the names that start with a symbol other
than an operator (`∠( √( Σ(`, `° ⇒ π ∞`, `Σx x̄ p̂` …), listed only under their own Form
(`NOT_IN_ALL`). No name is in two Forms. CASSim lists the
names it knows are the ClassPad's: every command of the Action and Interactive menus, every
function on the soft keyboards, the operators and symbols it reads, and the system variables it
has. A name the dialect lacks is listed greyed, as in the menus.

The order (row J4): case is ignored; a subscript or superscript sorts as its plain character
(`aₙ` as `an`, `sin⁻¹(` as `sin-1(`), so subscript digits come before letters (`a₀ a₁ a₂
abExpR`); a leading space is ignored (` and` sorts as `and`); a Greek letter inside a name sorts
after the Latin ones (`SetΣdisp` after `SetTVariable`); names that start with a symbol or a
Greek letter are not under a letter but in the `*` group at the end, in the device's order.

INPUT (or a tap on the selected name) types a function with its `(`, a command with a space
after it (`Define `), except `DispStat`, and a system variable or an operator as it is (row J11).

Pure Python: no Flet.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from functools import cache

from cassim.devices.classpad import keyboards, menus

FORMS = ("All", "Func", "Cmd", "Sys", "User")
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ*"
LETTERS_SHOWN = 6  # letter buttons at once, between ◀ and ▶ (check 1, D1-D2-catalog-keyboard)
SYMBOLS = "*"  # the last letter button: the names that start with a symbol or a Greek letter

FUNC, CMD, SYS, USER = "Func", "Cmd", "Sys", "User"


@dataclass(frozen=True)
class Entry:
    """A catalog line: the name as listed, the text INPUT types, whether CASSim has it, and its
    Form (Func, Cmd, Sys or User)."""

    name: str
    text: str
    built: bool
    form: str = ""

    @property
    def function(self) -> bool:
        return self.name.endswith("(")


# Commands, listed and typed without a bracket: the menus' words, and the commands whose menu
# item only opens a dialog or acts at once.
COMMANDS = menus.WORDS | {"DispStat", "Clear_a_z", "DelVar"}
_INFIX = frozenset({"and", "or", "xor"})  # operators written between two values
NO_SPACE = frozenset({"DispStat"})  # a command INPUT types with no space after it (row J11)

# The operators and symbols the device lists at the end, in its order (row J4), as far as CASSim
# reads them: (name, text typed, Form). `#`, `'` and `"`, `θc`, the statistics results and `⊿list(`
# are the device's too; they join as CASSim has them.
_SYMBOLS: tuple[tuple[str, str, str], ...] = (
    ("+", "+", CMD),
    ("−", "−", CMD),
    ("×", "×", CMD),
    ("/", "/", CMD),
    ("^", "^", CMD),
    ("^2", "^2", CMD),
    ("^(−1)", "^(-1)", CMD),
    ("=", "=", CMD),
    ("≠", "≠", CMD),
    ("<", "<", CMD),
    (">", ">", CMD),
    ("≤", "≤", CMD),
    ("≥", "≥", CMD),
    ("!", "!", CMD),
    ("%", "%", CMD),
    ("|", "|", CMD),
    ("ʳ", "ʳ", CMD),
    ("°", "°", CMD),
    ("⇒", "⇒", CMD),
    (":=", ":=", CMD),
    ("π", "π", CMD),
    ("∞", "∞", CMD),
    ("∠(", "∠(", FUNC),
    ("√(", "√(", FUNC),
    ("Σ(", "Σ(", FUNC),
    ("Π(", "Π(", FUNC),
    ("∫(", "∫(", FUNC),
)
_SYMBOL_ORDER = {name: index for index, (name, _, _) in enumerate(_SYMBOLS)}
# The symbol-led names Func, Cmd and Sys list and All does not (check 4, P1), as far as CASSim
# has them; the operators (`+` to `ʳ`) are in All too
NOT_IN_ALL = frozenset({
    "∠(", "√(", "Σ(", "Π(", "∫(", "Δlist(",
    "°", "⇒", ":=", "#", "'", '"', "π", "∞",
    "θc", "Σx", "Σx²", "Σxy", "Σy", "Σy²", "σx", "σy", "χ²value",
    "x̄", "x̄₁", "x̄₂", "ȳ", "p̂", "p̂₁", "p̂₂",
})  # fmt: skip

# The system variables CASSim has: `ans`, and the sequence terms rSolve reads (`sequences`)
SYSTEM: tuple[str, ...] = (
    "ans",
    *(f"{t}{s}" for t in "abc" for s in ("₀", "₁", "₂", "ₙ", "ₙ₊₁", "ₙ₊₂")),
)


def _named(name: str) -> bool:
    """A name under a letter: it starts with a plain letter, after any leading space."""
    first = name.lstrip()[:1]
    return first.isascii() and first.isalpha()


def sort_key(name: str) -> tuple[int, int, str]:
    """Where `name` goes in the list (the rules in the module's notes)."""
    if not _named(name):
        return (1, _SYMBOL_ORDER.get(name, len(_SYMBOL_ORDER)), name)
    plain = unicodedata.normalize("NFKD", name.lstrip()).replace("−", "-")  # ₙ n, ⁻ −, italic i
    return (0, 0, plain.casefold())


def _leaves(items: tuple[menus.Item, ...]) -> list[menus.Item]:
    found: list[menus.Item] = []
    for item in items:
        found += _leaves(item.items) if item.items else [item]
    return found


def _command_text(name: str) -> str:
    return name if name in NO_SPACE else f"{name} "


@cache
def entries() -> tuple[Entry, ...]:
    """Every catalog line CASSim has (but the user's), in the device's order."""
    found: dict[str, Entry] = {}
    for item in (*_leaves(menus.ACTION), *_leaves(menus.INTERACTIVE)):
        name = item.text.strip() or item.label
        if item.command in COMMANDS:  # typed without a bracket, whatever the menu's dialog does
            name = item.command
        if not _named(name):
            continue  # an operator or a symbol: listed from `_SYMBOLS`
        function = name.endswith("(")
        text = item.text or item.label
        if item.command in COMMANDS:
            text = _command_text(name)
        if name in _INFIX:  # listed indented, as ` and`, typed with spaces (J3; check 3, N12)
            name, text = f" {name}", f" {name} "
        entry = Entry(name, text, menus.enabled(item), FUNC if function else CMD)
        kept = found.get(name.casefold())
        if kept is None or (entry.built and not kept.built):
            found[name.casefold()] = entry
    boards = (keyboards.MATH1, keyboards.MATH2, keyboards.MATH3, keyboards.TRIG, keyboards.ADVANCE)
    for board in boards:
        for row in board.rows:
            for key in row:
                typed_only = key.text in keyboards.TYPED_ONLY  # not worked out: not listed
                if key.text.endswith("(") and _named(key.text) and not typed_only:
                    found.setdefault(key.text.casefold(), Entry(key.text, key.text, True, FUNC))
    for name in SYSTEM:
        found.setdefault(name.casefold(), Entry(name, name, True, SYS))
    for name, text, form in _SYMBOLS:
        found.setdefault(name, Entry(name, text, True, form))
    return tuple(sorted(found.values(), key=lambda entry: sort_key(entry.name)))


def user_entries(names: list[str]) -> tuple[Entry, ...]:
    """The User Form: the functions the user has defined (`f` lists as `f(`)."""
    return tuple(
        sorted((Entry(f"{n}(", f"{n}(", True, USER) for n in names), key=lambda e: sort_key(e.name))
    )


def listed(form: str = "All", user: tuple[Entry, ...] = ()) -> tuple[Entry, ...]:
    """The lines of one Form, in order. All is the built-in Forms together but the symbol-led
    names (`NOT_IN_ALL`, check 4, P1); the user's functions are listed only under User (check
    3, row L1)."""
    if form == USER:
        return tuple(sorted(user, key=lambda entry: sort_key(entry.name)))
    if form == "All":
        return tuple(entry for entry in entries() if entry.name not in NOT_IN_ALL)
    return tuple(entry for entry in entries() if entry.form == form)


def first_at(lines: tuple[Entry, ...], letter: str) -> int | None:
    """Where a letter button scrolls the list to: the first name from `letter` on (the list is
    not shortened: the names above stay; row J2). `*` is the symbols at the end."""
    for index, entry in enumerate(lines):
        if letter == SYMBOLS:
            if not _named(entry.name):
                return index
        elif _named(entry.name) and sort_key(entry.name)[2][:1] >= letter.casefold():
            return index
    return None


def letters(page: int) -> str:
    """The letter buttons on `page`: A-F, G-L, M-R, S-X, then `Y Z *` (row J2)."""
    start = max(0, page) * LETTERS_SHOWN
    return LETTERS[start : start + LETTERS_SHOWN]


def pages() -> int:
    return -(-len(LETTERS) // LETTERS_SHOWN)
