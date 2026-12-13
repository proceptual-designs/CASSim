"""Plain-English notes on the calculators' terse menus, behind the ⓘ beside the calculator's name
(Simon, 2026-12-13: "there are many cryptic menus in scientific calculators").

A note says what the open menu's choices do, in CASSim's own words (decision 0028: never the
makers' manuals). It is keyed by the state's menu (or settings screen) name, so the same note
serves every model that shares the menu. A menu with no note shows no ⓘ. Pure data: no Flet.
"""

from __future__ import annotations

_NORM_CASIO = (
    "Norm 1 and Norm 2 both show as many digits as the answer needs. They differ only in when a "
    "small answer switches to ×10ⁿ:\n"
    "• Norm 1 switches below 0.01, so 1÷200 shows 5×10⁻³.\n"
    "• Norm 2 keeps decimals down to 10⁻⁹, so 1÷200 shows 0.005.\n"
    "Both switch at 10¹⁰ and above."
)
_FIX = (
    "Fix shows every answer with the same number of decimal places, rounded: Fix 3 shows 2.500 "
    "and 1.667. The value kept in memory is not rounded."
)
_SCI = (
    "Sci shows every answer as a number between 1 and 10 times a power of 10, with that many "
    "significant digits: Sci 3 shows 1234 as 1.23×10³. Sci 0 means ten digits."
)
_FRACTIONS = (
    "How fraction answers are shown:\n"
    "• a b/c: mixed numbers, so 7÷2 shows 3 1/2.\n"
    "• d/c: improper fractions, so 7÷2 shows 7/2."
)
_POINT = "Disp: whether answers use a decimal point (Dot) or a decimal comma (Comma)."
_ANGLES = (
    "The angle unit trigonometry uses:\n"
    "• Deg: degrees (a full turn is 360).\n"
    "• Rad: radians (a full turn is 2π).\n"
    "• Gra: gradians (a full turn is 400; rarely used in schools)."
)
_REGRESSIONS = (
    "The model fitted to (x, y) data:\n"
    "• Lin / A+BX / LINE: y = a + bx\n"
    "• Quad / _+CX² / QUAD: y = a + bx + cx²\n"
    "• Log / ln X / LOG: y = a + b ln x\n"
    "• Exp / e^X / EXP: y = a·eᵇˣ\n"
    "• A·B^X: y = a·bˣ\n"
    "• Pwr / A·X^B / PWR: y = a·xᵇ\n"
    "• Inv / 1/X / INV: y = a + b/x\n"
    "1-VAR and SD are for a single list of numbers."
)
_FSE = (
    "How the EL-531 shows answers:\n"
    "• FIX: a fixed number of decimal places (set by TAB).\n"
    "• SCI: a number between 1 and 10 times a power of 10 (TAB decimal places).\n"
    "• ENG: like SCI, but the power is a multiple of 3 (kilo, milli, micro…).\n"
    "• NORM1: as many digits as needed; decimals down to 10⁻⁹ (the default).\n"
    "• NORM2: as many digits as needed; switches to ×10ⁿ below 0.01."
)
_TAB = (
    "TAB is the number of decimal places (0 to 9) FIX, SCI and ENG show: with TAB 3, FIX shows "
    "2.500. In NORM1 and NORM2 answers show the digits they need, so TAB is not offered."
)

HINTS: dict[str, tuple[str, str]] = {
    "mode": (
        "MODE",
        "What the calculator is set up to do:\n"
        "• COMP: ordinary calculations.\n"
        "• STAT: statistics and regression from a table of data.\n"
        "• TABLE: a table of values of f(x).\n"
        "• VERIF: check whether an equation or inequality is true.\n"
        "Not every model has all four.",
    ),
    "stat_type": ("STAT type", _REGRESSIONS),
    "setup1": (
        "SETUP",
        "• MthIO: fractions, roots and powers typed and shown as written in a book. LineIO: "
        "everything on one line, as text.\n"
        "• Deg, Rad, Gra: the angle unit.\n"
        "• Fix, Sci, Norm: how many digits answers show (each asks for a number next).\n"
        "▼ shows more settings.",
    ),
    "setup2": (
        "SETUP (page 2)",
        "• ab/c, d/c: fraction answers as mixed numbers or improper fractions.\n"
        "• STAT: whether the data table has a frequency column.\n"
        "• Disp: decimal point or comma.\n"
        "• CONT: the screen's contrast.",
    ),
    "setup_io": (
        "MthIO",
        "With MthIO input, how answers are shown:\n"
        "• MathO: exact where it can (fractions, √2, π).\n"
        "• LineO: decimals.",
    ),
    "fix": ("Fix", _FIX),
    "sci": ("Sci", _SCI),
    "norm": ("Norm", _NORM_CASIO),
    "disp": ("Disp", _POINT),
    "freq": (
        "Frequency",
        "ON adds a FREQ column to the data table, for data given as values with counts. OFF has "
        "just the values (each counted once).",
    ),
    "clr": (
        "CLR",
        "• Setup: SETUP back to its defaults.\n"
        "• Memory: every variable (A, B, C… and Ans) set to 0.\n"
        "• All: both, as a reset.",
    ),
    "drg": (
        "Angle units",
        "Marks an angle typed in another unit than the calculator's: 90° is degrees, π/2ʳ "
        "radians, 100ᵍ gradians, whatever the angle setting.",
    ),
    "rel": (
        "Relations",
        "VERIF mode's relations: type both sides with one of these between them and = says "
        "whether it is true.",
    ),
    "stat": (
        "STAT",
        "• Type: the model fitted (a new type clears the data).\n"
        "• Data: the data table.\n"
        "• Sum: Σx, Σx² and other sums. Var: n, the mean x̄, σx (population) and sx (sample).\n"
        "• Reg: the fitted model's coefficients (a, b, r…) and estimates x̂, ŷ.\n"
        "• MinMax: the smallest and largest values (for one list, the quartiles and median too).",
    ),
    "ms_mode": (
        "MODE",
        "• COMP: ordinary calculations.\n"
        "• SD: statistics of one list.\n"
        "• REG: regression from (x, y) data.",
    ),
    "ms_angle": ("Angle unit", _ANGLES),
    "ms_disp": (
        "Display",
        f"{_FIX}\n\n{_SCI}\n\nNorm 1 switches small answers to ×10ⁿ below 0.01; Norm 2 keeps "
        "decimals down to 10⁻⁹.",
    ),
    "ms_frac": ("Fractions", _FRACTIONS),
    "ms_point": ("Disp", _POINT),
    "ms_reg": ("Regression", _REGRESSIONS),
    "ms_reg2": ("Regression", _REGRESSIONS),
    "ms_clr": (
        "CLR",
        "• Mcl (Scl in SD and REG): clear the variables (the statistics data).\n"
        "• Mode: the settings back to their defaults.\n"
        "• All: both, as a reset.",
    ),
    "hyp": (
        "hyp",
        "The hyperbolic functions sinh, cosh and tanh and their inverses. They are not "
        "trigonometry: they do not use the angle unit.",
    ),
    "sh_mode": (
        "MODE",
        "• NORMAL: ordinary calculations.\n• STAT: statistics and regression from data.",
    ),
    "sh_stat": ("STAT", _REGRESSIONS),
    "sh_setup": (
        "SET UP",
        "• FSE: how answers are shown (FIX, SCI, ENG, NORM1, NORM2).\n"
        "• TAB: decimal places for FIX, SCI and ENG; not offered in NORM1 or NORM2.",
    ),
    "sh_fse": ("FSE", _FSE),
    "sh_tab": ("TAB", _TAB),
    "sh_mclr": (
        "M-CLR",
        "• MEM: every variable and memory set to 0.\n"
        "• RESET: the calculator back to how it came, settings too.",
    ),
    "ti_mode": (
        "mode",
        "Each row is one setting; ◀ ▶ move along a row and enter chooses.\n"
        "• DEG, RAD, GRAD: the angle unit.\n"
        "• NORM, SCI, ENG: ordinary numbers, or ×10ⁿ (ENG: a power that is a multiple of 3).\n"
        "• FLOAT or 0–9: as many decimal places as needed, or that many, rounded.\n"
        "• CLASSIC: everything on one line. MATHPRINT: fractions and roots as written.\n"
        "• Un/d, n/d (TI-34): mixed numbers or improper fractions.\n"
        "• MANSIMP, AUTOSIMP (TI-34): whether fractions are simplified automatically.",
    ),
}


def hint(menu: str) -> tuple[str, str] | None:
    """The open menu's title and note, if it has one."""
    return HINTS.get(menu)
