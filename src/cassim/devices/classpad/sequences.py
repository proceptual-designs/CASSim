"""The sequence terms the Advance keyboard and the Catalog type (emulator check 2, rows J7 and J8).

The device writes a sequence's terms with subscripts: `aₙ`, `aₙ₊₁`, `aₙ₊₂` and `a₁` (and the
same for b and c), so rSolve reads `rSolve(aₙ₊₁=2aₙ, a₁=1)`. CASSim's engine writes a term as a
call, `a(n+1)`, and this module turns the one into the other before a line is parsed. The answer
is still written with calls (`{a(n)=2^(n-1)}`, where the device shows `{aₙ=2ⁿ⁻¹}`).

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


def as_calls(line: str) -> str:
    """`line` with each subscripted term as a call: `aₙ₊₁=2aₙ` is `a(n+1)=2a(n)`, and `xaₙ` is
    `x*a(n)`."""
    if "ₙ" not in line and not any(ch in line for ch in "₀₁₂₃₄₅₆₇₈₉"):
        return line
    return _TERM.sub(_call, line)
