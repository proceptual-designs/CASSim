"""The ClassPad's soft keyboards, as data (SDD-16 sections 3 and 4.3; slice 8e).

The tabs and key positions follow the device: digest section 2.4, checked against videos for
Math1 and Math3 (`cp-video-notes.md` in the evidence repository). Each key puts its text into the
entry line at the caret, in the spelling the ClassPad dialect reads: `ⅈ` for the i key, `ⅇ^(` for
`e^■`, `abs(` for `|■|`. That is line input, which the Line key turns on; with it off (as the
device starts) Main's entry line takes templates, and `entry.TEMPLATES` says which key puts in
which. The Graph Editor's lines are always typed in line form.

The math sets share a top row (Line, fraction, √, π, ⇒) and a bottom row (back, copy, paste, ans,
EXE). Nothing here imports Flet.
"""

from __future__ import annotations

from dataclasses import dataclass

# What a key does when it does not type text.
BACKSPACE, COPY, PASTE, EXE, CAPS, LINE = "backspace", "copy", "paste", "exe", "caps", "line"
# The hard keys above the keypad, and Shift's cut and undo (digest section 2.1)
KEYBOARD, SHIFT, CLEAR, CUT, UNDO = "keyboard", "shift", "clear", "cut", "undo"
LEFT, RIGHT, UP, DOWN = "left", "right", "up", "down"
# The icon panel under the screen, left to right (digest section 2.1)
SETTINGS, MENU, MAIN, RESIZE, SWAP, ROTATE, ESC = (
    "settings", "menu", "main", "resize", "swap", "rotate", "esc"
)  # fmt: skip
# Keys that write `ans` in front of themselves on an empty line, in both kinds of input (check 2,
# K16; the tutorials check, CT4 and "also seen"): the operators, minus included. The fraction key
# and x² do not, but with Line on the fraction key types `/` and so does (G9e).
ANS_KEYS = frozenset({"+", "−", "×", "÷", "^"})
# Keys for what CASSim does not build yet: Main has one window, so Resize and Swap do nothing,
# and Rotate waits for the views to turn. They are drawn greyed.
NOT_BUILT = frozenset({RESIZE, SWAP, ROTATE})


@dataclass(frozen=True)
class Key:
    """One key: its label, the text it types, and how far back the caret goes after it (into
    brackets). `action` is set instead of `text` for the keys that do something else."""

    label: str
    text: str = ""
    back: int = 0
    action: str = ""
    tip: str = ""
    italic: bool = False  # a single-letter variable, drawn in italics as on the device

    @property
    def enabled(self) -> bool:
        return bool(self.text or self.action) and self.action not in NOT_BUILT


@dataclass(frozen=True)
class Keyboard:
    name: str
    rows: tuple[tuple[Key, ...], ...]


def _key(label: str, text: str | None = None, tip: str = "", back: int = 0) -> Key:
    return Key(label, label if text is None else text, back, tip=tip)


def _pair(label: str) -> Key:
    """`( )`, `{ }` and `[ ]`: both brackets, with the caret between them."""
    return Key(label, label.replace(" ", ""), back=1)


def _letter(letter: str) -> Key:
    return Key(letter, letter, italic=True, tip="A single-letter variable")


# The keypad's and Number's ÷ types `/`: the device shows no ÷ glyph (check 2, G2; CT1, CT4)
_DIVIDE = Key("÷", "/", tip="Divide (shown /)")
_MINUS = Key("−", "−", tip="Minus; on an empty line, ans−")

_TOP = (
    Key("Line", action=LINE, tip="Line input: type entries as text, or with templates when off"),
    _key("■/■", "/", "Fraction (a / in line input)"),
    _key("√■", "√(", "Square root"),
    _key("π"),
    _key("⇒", tip="Store: value⇒name"),
)
_BOTTOM = (
    Key("⌫", action=BACKSPACE, tip="Delete before the caret"),
    Key("Copy", action=COPY, tip="Copy the entry line, or its selection"),
    Key("Paste", action=PASTE, tip="Paste at the caret"),
    _key("ans", tip="The last result"),
    Key("EXE", action=EXE, tip="Calculate"),
)
_SIN_COS_TAN = (_key("sin", "sin("), _key("cos", "cos("), _key("tan", "tan("))

MATH1 = Keyboard(
    "Math1",
    (
        _TOP,
        (
            _key("■^■", "^", "Power"),
            _key("e^■", "ⅇ^(", "e to a power"),
            _key("ln", "ln("),
            _key("log■(■)", "log(", "Logarithm to a base: log(base,value)"),
            _key("ⁿ√■", "root(", "nth root: root(value,n)"),
        ),
        (
            _key("|■|", "abs(", "Absolute value"),
            _key("x²", "^2", "Square"),
            _key("x⁻¹", "^(-1)", "Reciprocal"),
            _key("log₁₀(■)", "log(10,", "Logarithm to base 10: log(10,value)"),
            _key("solve(", tip="solve(equation,variable)"),
        ),
        (
            # Degrees, minutes and seconds in three boxes, the same as dms(3,5,6) (the user
            # guide's dms entry; Simon, 2026-12-04: CASSim had read the key as a mixed number,
            # which the ClassPad does not have). With Line on it types dms( (check 2, K17)
            Key("■°■'■\"", "dms(", tip="Degrees, minutes and seconds: 3°5'6\" is dms(3,5,6)"),
            _key("toDMS", "toDMS(", "Convert to degrees, minutes and seconds"),
            # with Line on it types `solve(` (check 5 P22)
            _key("{■", "solve(", "Simultaneous equations: two equations, then the variables"),
            _pair("{ }"),
            _pair("( )"),
        ),
        (*_SIN_COS_TAN, _key("°", tip="Degrees"), _key("ʳ", tip="Radians")),
        _BOTTOM,
    ),
)

MATH2 = Keyboard(
    "Math2",
    (
        _TOP,
        (
            _key("■^■", "^", "Power"),
            _key("e^■", "ⅇ^(", "e to a power"),
            _key("ln", "ln("),
            _key("i", "ⅈ", "The imaginary unit"),
            _key("∞", tip="Infinity"),
        ),
        (  # seen on the device (2024 Methods video bqlWnVQFwHY 4:33; How Do I book p. 77)
            _key("|■|", "abs(", "Absolute value"),
            _key("d/d■", "diff(", "Derivative: diff(expression,variable)"),
            _key("d²/d■²", "diff(", "Second derivative: diff(expression,variable,2)"),
            # One ∫ template; its bounds are left empty for an indefinite integral
            _key(
                "∫", "∫(", "Integral: ∫(expression,variable) or ∫(expression,variable,lower,upper)"
            ),
            _key("lim", "lim(", "Limit: lim(expression,variable,point)"),
        ),
        (
            Key("[■ ■]", "[[,]]", back=3, tip="1×2 row matrix; in a matrix, adds a column"),
            Key("[■;■]", "[[][]]", back=4, tip="2×1 column matrix; in a matrix, adds a row"),
            Key(
                "[■■;■■]",
                "[[,][,]]",
                back=6,
                tip="2×2 square matrix; in a matrix, adds a row and a column",
            ),
            _key("Σ", "Σ(", "Sum: Σ(expression,variable,lower,upper)"),
            _key("Π", "Π(", "Product: Π(expression,variable,lower,upper)"),
        ),
        (*_SIN_COS_TAN, _letter("θ"), _letter("t")),
        _BOTTOM,
    ),
)

MATH3 = Keyboard(
    "Math3",
    (
        _TOP,
        (
            _key("Define", "Define ", "Define f(x)=expression"),
            _letter("f"),
            _letter("g"),
            _key("i", "ⅈ", "The imaginary unit"),
            _key("∞", tip="Infinity"),
        ),
        (
            _key("solve(", tip="solve(equation,variable)"),
            _key("dSlv", "dSolve(", "dSolve(equation,x,y) or with conditions"),
            _key("'", tip="Prime: y'"),
            # The piecewise brace: rows of {expression, condition}, an empty condition being
            # "otherwise"; pressed inside one it adds a row; with Line on it types `piecewise(`,
            # the condition first (check 2, K14, G9a)
            Key("{■■", "piecewise(", tip="Piecewise: piecewise(condition,value,otherwise)"),
            _key("|", tip="With: expression|condition"),
        ),
        (_key("<"), _key(">"), _pair("( )"), _pair("{ }"), _pair("[ ]")),
        (_key("≤"), _key("≥"), _key("="), _key("≠"), _key("∠", tip="Angle (polar form)")),
        _BOTTOM,
    ),
)

TRIG = Keyboard(
    "Trig",
    (
        _TOP,
        (*_SIN_COS_TAN, _key("i", "ⅈ", "The imaginary unit"), _key("∞", tip="Infinity")),
        (
            _key("sin⁻¹", "sin⁻¹("),
            _key("cos⁻¹", "cos⁻¹("),
            _key("tan⁻¹", "tan⁻¹("),
            _letter("θ"),
            _letter("t"),
        ),
        (
            _key("sinh", "sinh("),
            _key("cosh", "cosh("),
            _key("tanh", "tanh("),
            _key("°", tip="Degrees"),
            _key("ʳ", tip="Radians"),
        ),
        (
            _key("sinh⁻¹", "sinh⁻¹("),
            _key("cosh⁻¹", "cosh⁻¹("),
            _key("tanh⁻¹", "tanh⁻¹("),
            _key("■^■", "^", "Power"),
        ),
        _BOTTOM,
    ),
)

_ALPHABET = "abcdefghijklmnopqrstuvwxyz"


def _var(capitals: bool) -> Keyboard:
    """Six letters a row, then y, z, brackets, comma, store and CAPS (check 1, D1-var-keyboard)."""
    letters = _ALPHABET.upper() if capitals else _ALPHABET
    rows = [tuple(_letter(c) for c in letters[i : i + 6]) for i in range(0, 24, 6)]
    caps = Key("CAPS", action=CAPS, tip="Capital letters")
    last = (*(_letter(c) for c in letters[24:]), _pair("( )"), _key(","), _key("⇒"), caps)
    return Keyboard("Var", (*rows, last, _BOTTOM))


def _abc(capitals: bool) -> Keyboard:
    def row(keys: str) -> tuple[Key, ...]:
        return tuple(_key(c.upper() if capitals else c) for c in keys)

    caps = Key("CAPS", action=CAPS, tip="Capital letters")
    return Keyboard(
        "abc",
        (
            tuple(_key(c) for c in "1234567890"),  # check 1, D1-abc-keyboard
            row("qwertyuiop"),
            row("asdfghjkl"),
            (caps, *row("zxcvbnm"), _key("␣", " ", "Space")),
            _BOTTOM,
        ),
    )


NUMBER = Keyboard(  # as the keypad, operators down the right (check 2, G10a)
    "Number",
    (
        (_key("="), _letter("x"), _letter("y"), _letter("z"), _key("^")),
        (_key("("), _key("7"), _key("8"), _key("9"), _DIVIDE),
        (_key(")"), _key("4"), _key("5"), _key("6"), _key("×")),
        (_key(","), _key("1"), _key("2"), _key("3"), _MINUS),
        (
            _key("(−)", "−", "Negative"),
            _key("0"),
            _key("."),
            _key("ᴇ", "ᴇ", "Times ten to the power (EXP)"),
            _key("+"),
        ),
        _BOTTOM,
    ),
)

_TYPED_ONLY_TIP = "CASSim types it but does not work it out yet"


def _typed_only(label: str, text: str, tip: str) -> Key:
    """A transform key: it types the function's line form (the device puts in a 2D template),
    and CASSim keeps the call unevaluated."""
    return Key(label, text, tip=f"{tip}: {_TYPED_ONLY_TIP}")


# The Advance keyboard (check 1, D1-advance-keyboard; check 2, row J7): every key works on the
# device. The sequence terms type `aₙ`, and `₊₁` after it makes `aₙ₊₁` (`sequences` reads them
# as `a(n+1)`). Γ and the Fourier key put in 2D templates and are worked out (check 3, N14); the
# other transforms, δ and H type their line forms, and CASSim cannot work them out yet.
ADVANCE = Keyboard(
    "Advance",
    (
        (
            _TOP[0],
            _key("int", "int(", "The integer part"),
            _key("!", tip="Factorial"),
            _key("nPr", "nPr(", "Permutations"),
            _key("nCr", "nCr(", "Combinations"),
        ),
        (
            _key("aₙ", tip="The sequence a's nth term"),
            _key("bₙ", tip="The sequence b's nth term"),
            _key("cₙ", tip="The sequence c's nth term"),
            _key("rSlv", "rSolve(", "Solve a recurrence relation: rSolve(aₙ₊₁=2aₙ,a₁=1)"),
        ),
        (
            _key("₊₁", tip="After aₙ: the next term, aₙ₊₁"),
            _key("₊₂", tip="After aₙ: the term after the next, aₙ₊₂"),
            _letter("n"),
        ),
        (
            _key("ℱ", "fourier(", "Fourier transform: F with the variable, (expression), [ω]"),  # noqa: RUF001
            _typed_only("ℱ⁻¹", "invFourier(", "Inverse Fourier transform"),  # noqa: RUF001
            _typed_only("ℒ", "laplace(", "Laplace transform"),  # noqa: RUF001
            _typed_only("ℒ⁻¹", "invLaplace(", "Inverse Laplace transform"),  # noqa: RUF001
            _key("Γ", "gamma(", "The gamma function: Γ(5) is 24"),
        ),
        (
            _typed_only("δ", "delta(", "Dirac's delta"),
            _typed_only("δ(n)", "delta(", "Dirac's delta's nth derivative: delta(x,n)"),
            _typed_only("H", "heaviside(", "Heaviside's step function"),
        ),
        _BOTTOM,
    ),
)
TYPED_ONLY = frozenset({"invFourier(", "laplace(", "invLaplace(", "delta(", "heaviside("})

CATALOG = "Catalog"  # a list, not a grid of keys (`catalog_list.py`)
PAGE_ONE = 6  # the tabs before ▼: Math1 to abc
NAMES = ("Math1", "Math2", "Math3", "Trig", "Var", "abc", CATALOG, "Advance", "Number")


def keyboard(name: str, *, capitals: bool = False) -> Keyboard:
    """The keyboard on tab `name`; Var and abc show capitals after CAPS."""
    fixed = {"Math1": MATH1, "Math2": MATH2, "Math3": MATH3, "Trig": TRIG, "Number": NUMBER,
             "Advance": ADVANCE}  # fmt: skip
    if name in fixed:
        return fixed[name]
    if name == "Var":
        return _var(capitals)
    if name == "abc":
        return _abc(capitals)
    msg = f"no ClassPad keyboard named {name!r}"
    raise KeyError(msg)


# ---- the hard keys and the icon panel (the Handheld and Tablet skin; digest section 2.1) -------

ICON_PANEL = (
    Key("⚙", action=SETTINGS, tip="Settings: Basic Format and the other setups"),
    Key("Menu", action=MENU, tip="The applications"),
    Key("Main", action=MAIN, tip="The Main application"),
    Key("Resize", action=RESIZE, tip="Resize: Main has one window here"),
    Key("Swap", action=SWAP, tip="Swap: Main has one window here"),
    Key("Rotate", action=ROTATE, tip="Rotate: not built yet"),
    Key("Esc", action=ESC, tip="Stop changing an entry, or close"),
)
HARD_KEYS = (
    Key("Keyboard", action=KEYBOARD, tip="Show or hide the soft keyboard"),
    Key("Shift", action=SHIFT, tip="The next key's second function"),
    Key("◀", action=LEFT, tip="Caret left"),
    Key("▲", action=UP, tip="The entry above"),
    Key("▼", action=DOWN, tip="The entry below"),
    Key("▶", action=RIGHT, tip="Caret right"),
    Key("⌫", action=BACKSPACE, tip="Delete before the caret"),
    Key("Clear", action=CLEAR, tip="Clear the entry line; during a calculation, Break"),
)
# The keypad's rows, as on the device (digest section 2.1): operators down the right
KEYPAD = Keyboard(
    "Keypad",
    (
        (_key("="), _letter("x"), _letter("y"), _letter("z"), _key("^"), _DIVIDE),
        (_key("("), _key("7"), _key("8"), _key("9"), _key("×")),
        (_key(")"), _key("4"), _key("5"), _key("6"), _MINUS),
        (_key(","), _key("1"), _key("2"), _key("3"), _key("+")),
        (
            _key("(−)", "−", "Negative"),
            _key("0"),
            _key("."),
            _key("EXP", "ᴇ", "Times ten to the power"),
            Key("EXE", action=EXE, tip="Calculate"),
        ),
    ),
)
# Shift then a keypad key (the guide's defaults, p. 247; digest section 2.1). Keys the guide's
# table leaves unclear ([?] in the digest) do nothing after Shift.
SHIFTED: dict[str, Key] = {
    "=": Key("Copy", action=COPY),
    "x": Key("Cut", action=CUT),
    "y": Key("Paste", action=PASTE),
    "z": Key("Undo", action=UNDO),
    "1": _key("sin", "sin("),
    "2": _key("cos", "cos("),
    "3": _key("tan", "tan("),
    "5": _key("ln", "ln("),
    ".": _key("i", "ⅈ"),
    "EXE": _key("ans"),
}


def shifted(key: Key) -> Key | None:
    """What `key` does after Shift, or None if nothing."""
    return SHIFTED.get(key.label)


# ---- the entry line -----------------------------------------------------------------------------


def _clamp(text: str, start: int, end: int) -> tuple[int, int]:
    low, high = sorted((max(0, min(len(text), start)), max(0, min(len(text), end))))
    return low, high


def typed(text: str, start: int, end: int, key: Key, *, ans: bool = False) -> tuple[str, int]:
    """`text` with the selection [start, end) replaced by the key's text, and the new caret.
    With `ans` (Main's entry line) an operator key on an empty line writes `ans` before it."""
    start, end = _clamp(text, start, end)
    written = key.text
    if ans and not text and (key.label in ANS_KEYS or key.text == "/"):
        written = "ans" + written
    return text[:start] + written + text[end:], start + len(written) - key.back


def backspace(text: str, start: int, end: int) -> tuple[str, int]:
    """Delete the selection, or the character before the caret."""
    start, end = _clamp(text, start, end)
    if start == end:
        start = max(0, start - 1)
    return text[:start] + text[end:], start
