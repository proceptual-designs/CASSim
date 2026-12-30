"""The TI-Nspire CX CAS's spellings, read by the shared lexer and parser (SDD-16 3.1)."""

from types import MappingProxyType

from cassim.core.builtin_names import PLANNED
from cassim.core.syntax import Syntax

_NSPIRE_COMMANDS = """
    ANOVA ANOVA2way ClearAZ ClrErr CopyVar CubicReg DelVar Disp DispAt ExpReg Fill
    FiveNumSummary FTest_2Samp LinRegBx LinRegMx LinRegtIntervals LinRegtTest LnReg Local
    Lock Logistic LogisticD LU MedMed MultReg MultRegIntervals MultRegTests OneVar PassErr
    PowerReg QR QuadReg QuartReg RandSeed RefreshProbeVars Request RequestStr SinReg SortA
    SortD Text tInterval tInterval_2Samp tTest tTest_2Samp TwoVar unLock Wait zInterval
    zInterval_1Prop zInterval_2Prop zInterval_2Samp zTest zTest_1Prop zTest_2Prop
    zTest_2Samp χ²2way χ²GOF
"""
_NSPIRE_ONE_CHAR_NAMES = frozenset("π∞ⅈⅇ√∫∏∑?")  # `?` is countIf's element

SYNTAX = Syntax(
    operators=MappingProxyType(
        {
            ":=": ":=",
            "<=>": "⇔",
            "=>": "⇒",
            "<=": "≤",
            ">=": "≥",
            "/=": "≠",
            "->": "→",
            "=:": "→",
            "@>": "▶",
            "@<": "∠",
            "►": "▶",  # the guide's glyph; ▶ is the one the handheld shows
            "−": "-",
            "·": "*",
            "×": "*",
            "∗": "*",
            ".^": ".^",
            ".*": ".*",
            "./": "./",
            ".+": ".+",
            ".-": ".-",
            **{ch: ch for ch in "+-*/^=<>≤≥≠(){}[],;:|!%°'&#∠→▶ᵀʳᵍ⇒⇔"},
        }
    ),
    postfix_at=MappingProxyType({"t": "ᵀ", "r": "ʳ", "g": "ᵍ", "d": "°"}),
    at_constants=MappingProxyType({"e": "ⅇ", "i": "ⅈ"}),
    programs=True,
    code=True,
    unbuilt_names=PLANNED,
    letter_names=MappingProxyType({"theta": "θ"}),  # emulator run 8, D1 F2
    word_operators=frozenset({"and", "or", "not", "xor", "nor", "nand"}),
    one_char_names=_NSPIRE_ONE_CHAR_NAMES,
    not_name_chars=_NSPIRE_ONE_CHAR_NAMES | frozenset("ᵀʳᵍᴇ"),
    commands=MappingProxyType({name.casefold(): name for name in _NSPIRE_COMMANDS.split()}),
    number=r"0[bB][01]+|0[hH][0-9a-fA-F]+|(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:(?:ᴇ|@E)[+-]?[0-9]+)?",
    dms=r"""[0-9]+(?:\.[0-9]*)?(?:°|@d)[0-9]+(?:\.[0-9]*)?'(?:[0-9]+(?:\.[0-9]*)?")?""",
    # TI displays inverse functions this way; arcsin is the typed form.
    inverse_name=r"(?:sin|cos|tan|sec|csc|cot)h?⁻¹",
    # Typed on the keyboard, `sin^-1(x)` is the inverse sine, not `1/sin`; `sin(x)^-1` is not.
    caret_inverse=r"(sin|cos|tan|sec|csc|cot)(h?)\^(?:-1|\(-1\))(?=\()",
    arrow_name=r"(freqTable|list|mat|exp|P|R)(?:▶|►|@>)(list|mat|Rx|Ry|Pr|Pθ|Ptheta)(?=\()",
    own_name_call_errors=True,  # `x(4-x)` (tutorials check, T15)
    sum_argument_factored=True,  # `f(x+h)` is `(x+h)·(x+h-3)` (tutorials check, T10)
    functions_of_matrices=True,
    number_added_to_diagonal=True,
    inequalities_stay=True,  # check 6, CO1
    squares_make_one=True,
    units=True,  # `3_m`, `2_km▶_m`, `tmpCnv(100_°C,_°F)` (Catalog run 9, part F)
    stored_values_follow=True,  # `a:=x+1`, `x:=2`: a is 3 (check 6)
)
