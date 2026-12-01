"""The ClassPad's Basic Format as the shared CAS's settings (SDD-16 4.2; digest 3.2).

Standard keeps exact results and Decimal gives decimals, as the Nspire's Auto and Approximate
do; Real and Complex are the Nspire's Real and Rectangular; the Number Format is the formatter's
`digits`. Algebra/Assistant and Descending Order have no core setting yet.
"""

from cassim.core.settings import Angle, Calc, Case, Domain, Settings

DEFAULTS: dict[str, object] = {
    "format": "standard",
    "angle": "rad",
    "domain": "real",
    "number_format": "normal1",
}
_CALC = {"standard": Calc.AUTO, "decimal": Calc.APPROXIMATE}
_ANGLE = {"rad": Angle.RADIAN, "deg": Angle.DEGREE, "grad": Angle.GRADIAN}
_DOMAIN = {"real": Domain.REAL, "complex": Domain.RECTANGULAR}


def default_settings() -> Settings:
    return settings(DEFAULTS)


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
    )


# The status bar (SDD-16 section 4.2): `Alg Standard Real Rad`; tapping a word changes it
_FORMAT_WORDS = {Calc.AUTO: "Standard", Calc.APPROXIMATE: "Decimal"}
_DOMAIN_WORDS = {Domain.REAL: "Real", Domain.RECTANGULAR: "Cplx"}
_ANGLE_WORDS = {Angle.RADIAN: "Rad", Angle.DEGREE: "Deg", Angle.GRADIAN: "Gra"}
_NEXT_ANGLE = {Angle.RADIAN: "deg", Angle.DEGREE: "grad", Angle.GRADIAN: "rad"}


def status_words(current: Settings) -> tuple[str, str, str, str]:
    """The status bar's words: Alg (Assistant is not built), Standard or Decimal, Real or
    Cplx, and Rad, Deg or Gra."""
    return (
        "Alg",
        _FORMAT_WORDS.get(current.calc, "Standard"),
        _DOMAIN_WORDS.get(current.domain, "Real"),
        _ANGLE_WORDS.get(current.angle, "Rad"),
    )


def toggled(current: Settings, item: str) -> Settings:
    """The settings after tapping a status bar item: `format`, `domain` or `angle` (Rad, Deg,
    Gra in turn)."""
    if item == "format":
        change = "decimal" if current.calc is Calc.AUTO else "standard"
    elif item == "domain":
        change = "complex" if current.domain is Domain.REAL else "real"
    elif item == "angle":
        change = _NEXT_ANGLE.get(current.angle, "rad")
    else:
        return current
    return settings({item: change}, base=current)
