"""A dialect's syntax: the spellings the lexer and parser read (SDD-16 3.1, stage 2b).

The grammar's shape (precedence, what a call or a list is) is shared by every calculator device;
what differs is the vocabulary: which spellings fold to which symbols (`<=` to `≤`, `@>` to
`▶`), the `@` forms, the word operators, the one-character names, the names with an arrow in
them, and the statements written without parentheses. A `Syntax` holds those as data, and the
lexer and parser read a line with one (`tokenize(src, syntax)`, `parse(line, syntax)`).

`NSPIRE` is the TI-Nspire CX CAS's: the tables `core/` has always had. Stage 3 moves it into
`devices/nspire/dialect/`.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType


@dataclass(frozen=True)
class Syntax:
    """One dialect's spellings. The patterns are compiled once, when the syntax is made."""

    operators: Mapping[str, str]  # spelling -> canonical operator
    postfix_at: Mapping[str, str]  # `@t` -> `ᵀ`: a postfix operator typed with `@`
    at_constants: Mapping[str, str]  # `@e` -> `ⅇ`: a constant typed with `@`
    word_operators: frozenset[str]  # `and`, `or`... read as operators, not names
    one_char_names: frozenset[str]  # symbols that are a whole name on their own: `π`, `√`
    not_name_chars: frozenset[str]  # letters to Python, but symbols to the calculator: `ᵀ`
    commands: Mapping[str, str]  # statements without parentheses: casefolded -> spelling
    number: str  # a number, with the exponent marker and the `@E` spelling
    dms: str  # a degrees-minutes-seconds angle
    inverse_name: str  # an inverse function shown with ⁻¹ in its name
    caret_inverse: str  # `sin^-1(` typed for the inverse sine
    arrow_name: str  # catalogue names with an arrow inside: `list▶mat(`
    at_name: str = r"@[A-Za-z][0-9A-Za-z]*"
    _compiled: dict[str, re.Pattern[str]] = field(
        default_factory=dict, init=False, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        ordered = sorted(self.operators, key=len, reverse=True)
        keys = "".join(self.postfix_at)
        constants = "".join(self.at_constants)
        self._compiled.update(
            operator=re.compile("|".join(re.escape(s) for s in ordered)),
            postfix_at=re.compile(rf"@([{re.escape(keys)}])(?![0-9A-Za-z])"),
            at_constant=re.compile(rf"@([{re.escape(constants)}])(?![0-9A-Za-z])"),
            at_name=re.compile(self.at_name),
            number=re.compile(self.number),
            dms=re.compile(self.dms),
            inverse_name=re.compile(self.inverse_name),
            caret_inverse=re.compile(self.caret_inverse, re.IGNORECASE),
            arrow_name=re.compile(self.arrow_name, re.IGNORECASE),
        )

    def pattern(self, name: str) -> re.Pattern[str]:
        """A compiled pattern: `operator`, `postfix_at`, `at_constant`, `at_name`, `number`,
        `dms`, `inverse_name`, `caret_inverse` or `arrow_name`."""
        return self._compiled[name]


_NSPIRE_COMMANDS = """
    ANOVA ANOVA2way ClearAZ ClrErr CopyVar CubicReg DelVar Disp DispAt ExpReg Fill
    FiveNumSummary FTest_2Samp LinRegBx LinRegMx LinRegtIntervals LinRegtTest LnReg Local
    Lock Logistic LogisticD LU MedMed MultReg MultRegIntervals MultRegTests OneVar PassErr
    PowerReg QR QuadReg QuartReg RandSeed RefreshProbeVars Request RequestStr SinReg SortA
    SortD Text tInterval tInterval_2Samp tTest tTest_2Samp TwoVar unLock Wait zInterval
    zInterval_1Prop zInterval_2Prop zInterval_2Samp zTest zTest_1Prop zTest_2Prop
    zTest_2Samp χ²2way χ²GOF
"""
_NSPIRE_ONE_CHAR_NAMES = frozenset("π∞ⅈⅇ√∫∏∑")

NSPIRE = Syntax(
    operators=MappingProxyType(
        {
            ":=": ":=",
            "<=>": "⇔",
            "=>": "⇒",
            "<=": "≤",
            ">=": "≥",
            "/=": "≠",
            "->": "→",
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
)
