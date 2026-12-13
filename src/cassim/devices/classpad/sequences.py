"""The sequence terms the Advance keyboard and the Catalog type (emulator check 2, rows J7 and J8).

The device writes a sequence's terms with subscripts: `aₙ`, `aₙ₊₁`, `aₙ₊₂` and `a₁` (and the
same for b and c), so rSolve reads `rSolve(aₙ₊₁=2aₙ, a₁=1)`. CASSim's engine writes a term as a
call, `a(n+1)`, and this module turns the one into the other before a line is parsed, and back
in the answer: `{a(n)=2^(n-1)}` is shown `{aₙ=2ⁿ⁻¹}`, as the device shows it (check 3, N13).

Pure Python: no Flet, no SymPy.
"""

from __future__ import annotations

import re

_SUBSCRIPT_DIGITS = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")
_TERM = re.compile(r"([abc])(?:ₙ(?:₊([₁₂]))?|([₀₁₂₃₄₅₆₇₈₉]+))")


def _call(match: re.Match[str]) -> str:
    name, ahead, index = match.groups()
    if index is not None:
        call = f"{name}({index.translate(_SUBSCRIPT_DIGITS)})"
    elif ahead is not None:
        call = f"{name}(n+{ahead.translate(_SUBSCRIPT_DIGITS)})"
    else:
        call = f"{name}(n)"
    # After a letter the term is a factor, as `ab` is `a·b`: `ab₁` is `a·b(1)`, not a call to `ab`
    start = match.start()
    return f"*{call}" if start and match.string[start - 1].isalpha() else call


_SUBSCRIPTS = str.maketrans("0123456789+n", "₀₁₂₃₄₅₆₇₈₉₊ₙ")
_SUPERSCRIPTS = str.maketrans("0123456789+-n", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ⁿ")
_CALL = re.compile(r"\b([abc])\((n(?:\+[12])?|\d+)\)")
_POWER = re.compile(r"\^(?:\(([0-9n+-]+)\)|([0-9n]+))")


def has_terms(line: str) -> bool:
    """Whether `line` has a subscripted term (`aₙ`, `a₁`)."""
    return "ₙ" in line or any(ch in line for ch in "₀₁₂₃₄₅₆₇₈₉")


def as_terms(text: str) -> str:
    """An answer with its terms subscripted and its simple powers raised, as the device draws
    an rSolve answer: `{a(n)=2^(n-1)}` is `{aₙ=2ⁿ⁻¹}`, and `*` is `·`."""
    text = _CALL.sub(lambda m: m[1] + m[2].translate(_SUBSCRIPTS), text)
    text = _POWER.sub(lambda m: (m[1] or m[2]).translate(_SUPERSCRIPTS), text)
    return text.replace("*", "·")


def as_calls(line: str) -> str:
    """`line` with each subscripted term as a call: `aₙ₊₁=2aₙ` is `a(n+1)=2a(n)`, and `xaₙ` is
    `x*a(n)`."""
    if not has_terms(line):
        return line
    return _TERM.sub(_call, line)
