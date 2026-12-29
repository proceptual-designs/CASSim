"""The ClassPad's Basic Format as the shared CAS's settings (SDD-16 4.2; digest 3.2).

Standard keeps exact results and Decimal gives decimals, as the Nspire's Auto and Approximate
do; Real and Complex are the Nspire's Real and Rectangular; the Number Format is the formatter's
`digits`; and Assistant shows an entry a step at a time (`core.assistant`). Descending Order has
no core setting yet.
"""

from cassim.core.settings import Angle, Assistant, Calc, Case, CodeCalls, Domain, Settings

DEFAULTS: dict[str, object] = {
    "format": "standard",
    "angle": "rad",
    "domain": "real",
    "number_format": "normal1",
}
_CALC = {"standard": Calc.AUTO, "decimal": Calc.APPROXIMATE}
_ANGLE = {"rad": Angle.RADIAN, "deg": Angle.DEGREE, "grad": Angle.GRADIAN}
_ASSISTANT = {"0": Assistant.OFF, "1": Assistant.ON}
_DOMAIN = {"real": Domain.REAL, "complex": Domain.RECTANGULAR}


# CASSim's course presets (FR-CPD-005), the Nspire's (`core.settings.PRESETS`) in the
# ClassPad's words: Methods is the device's own default; Specialist works in Complex, since its
# course has complex numbers; General works in Decimal and Degree, as its Nspire preset does
# (Approximate, Degree). Normal 1 throughout. [TBC] with VCE teachers who use the ClassPad.
COURSES: dict[str, dict[str, object]] = {
    "methods": dict(DEFAULTS),
    "specialist": {**DEFAULTS, "domain": "complex"},
    "general": {**DEFAULTS, "format": "decimal", "angle": "deg"},
}


def default_settings() -> Settings:
    return settings(DEFAULTS)


def from_core(chosen: Settings) -> Settings:
    """A course preset or `--set` from the command line (the Nspire's settings) as a Basic
    Format: its angle, Decimal or Standard, Real or Complex, and its number format when the
    ClassPad has it (`fix2`), else Normal 1. `COURSES` says the same for each preset (a test
    keeps them together)."""
    formats = {key for key, _ in NUMBER_FORMATS}
    return Settings(
        angle=chosen.angle if chosen.angle in _ANGLE_KEYS else Angle.RADIAN,
        calc=Calc.APPROXIMATE if chosen.calc is Calc.APPROXIMATE else Calc.AUTO,
        domain=Domain.REAL if chosen.domain is Domain.REAL else Domain.RECTANGULAR,
        digits=chosen.digits if chosen.digits in formats else "normal1",
        case=Case.SENSITIVE,
    )


def settings(basic_format: dict[str, object], base: Settings | None = None) -> Settings:
    """Core settings for a Basic Format, spelled as in the corpus; `base` keeps what it leaves
    out (a step's `set` changes only the keys it names)."""
    # Names are case-sensitive: `A` and `a` are two variables (digest 3.7)
    start = base if base is not None else Settings(digits="normal1", case=Case.SENSITIVE)
    return Settings(
        angle=_ANGLE.get(str(basic_format.get("angle", "")), start.angle),
        calc=_CALC.get(str(basic_format.get("format", "")), start.calc),
        domain=_DOMAIN.get(str(basic_format.get("domain", "")), start.domain),
        digits=str(basic_format.get("number_format", start.digits)),
        cas_mode=start.cas_mode,
        exp_format=start.exp_format,
        case=start.case,
        pretty=start.pretty,
        ascii=start.ascii,
        logic=start.logic,
        assistant=_ASSISTANT.get(str(basic_format.get("assistant", "")), start.assistant),
        code=CodeCalls(basic_format.get("code", start.code)),
    )


# Basic Format's choices, as the emulator lists them (classpad-shots/B3-number-format-list-*.png)
NUMBER_FORMATS: tuple[tuple[str, str], ...] = (
    ("normal1", "Normal 1"),
    ("normal2", "Normal 2"),
    *((f"fix{n}", f"Fix {n}") for n in range(10)),
    *((f"sci{n}", f"Sci {n}") for n in range(10)),
)
ANGLES: tuple[tuple[str, str], ...] = (("rad", "Radian"), ("deg", "Degree"), ("grad", "Grad"))
# The dialog's title and labels, the device's own words (title case, as it writes them)
TITLE = "Basic Format"
LABELS = {
    "number_format": "Number Format",
    "angle": "Angle",
    "complex": "Complex Format",
    "decimal": "Decimal Calculation",
    "assistant": "Assistant",
}
# The Advanced boxes CASSim does not build yet, with the device's defaults (Descending Order on)
NOT_BUILT: tuple[tuple[str, bool], ...] = (
    ("Descending Order", True),
    ("Variable is Real", False),
    ("Q\u2081, Q\u2083 on Data", False),
)
_ANGLE_KEYS = {Angle.RADIAN: "rad", Angle.DEGREE: "deg", Angle.GRADIAN: "grad"}


def basic_format(current: Settings) -> dict[str, str]:
    """The Basic Format dialog's values for `current`: Number Format, Angle, and the Complex
    Format and Decimal Calculation boxes ("1" ticked)."""
    return {
        "number_format": current.digits,
        "angle": _ANGLE_KEYS.get(current.angle, "rad"),
        "complex": "1" if current.domain is Domain.RECTANGULAR else "0",
        "decimal": "1" if current.calc is Calc.APPROXIMATE else "0",
        "assistant": "1" if current.assistant is Assistant.ON else "0",
        **({"code": current.code} if current.code is CodeCalls.OFF else {}),
    }


def from_basic_format(values: dict[str, str], current: Settings) -> Settings:
    """The settings after Set in the Basic Format dialog."""
    return settings(
        {
            "number_format": values.get("number_format", current.digits),
            "angle": values.get("angle", ""),
            "domain": "complex" if values.get("complex") == "1" else "real",
            "format": "decimal" if values.get("decimal") == "1" else "standard",
            "assistant": "1" if values.get("assistant") == "1" else "0",
            "code": values.get("code", current.code),  # CASSim's own, not in the dialog
        },
        base=current,
    )


# The status bar (SDD-16 section 4.2): `Alg Standard Real Rad`; tapping a word changes it
_FORMAT_WORDS = {Calc.AUTO: "Standard", Calc.APPROXIMATE: "Decimal"}
_DOMAIN_WORDS = {Domain.REAL: "Real", Domain.RECTANGULAR: "Cplx"}
_ANGLE_WORDS = {Angle.RADIAN: "Rad", Angle.DEGREE: "Deg", Angle.GRADIAN: "Gra"}
_NEXT_ANGLE = {Angle.RADIAN: "deg", Angle.DEGREE: "grad", Angle.GRADIAN: "rad"}


def status_words(current: Settings) -> tuple[str, str, str, str]:
    """The status bar's words: Alg or Assist, Standard or Decimal ("" in Assist, which has
    neither: check 7, BK), Real or Cplx, and Rad, Deg or Gra."""
    assist = current.assistant is Assistant.ON
    return (
        "Assist" if assist else "Alg",
        "" if assist else _FORMAT_WORDS.get(current.calc, "Standard"),
        _DOMAIN_WORDS.get(current.domain, "Real"),
        _ANGLE_WORDS.get(current.angle, "Rad"),
    )


def toggled(current: Settings, item: str) -> Settings:
    """The settings after tapping a status bar item: `assistant`, `format`, `domain` or `angle`
    (Rad, Deg, Gra in turn)."""
    if item == "assistant":
        change = "0" if current.assistant is Assistant.ON else "1"
    elif item == "format":
        change = "decimal" if current.calc is Calc.AUTO else "standard"
    elif item == "domain":
        change = "complex" if current.domain is Domain.REAL else "real"
    elif item == "angle":
        change = _NEXT_ANGLE.get(current.angle, "rad")
    else:
        return current
    return settings({item: change}, base=current)
