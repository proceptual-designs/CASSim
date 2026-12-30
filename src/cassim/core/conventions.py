"""A dialect's output conventions: how the shared CAS writes a result (SDD-16 3.1, stage 4).

The SymPy adapter builds a result's syntax tree and its LaTeX; it is the only module that may
touch SymPy (AGENTS.md), so its printers stay there. What differs between devices is not the
printing machinery but its habits: which symbols stand for ⅇ and ⅈ, the words between
conditions, the order of factors, whether a pair of bounds is written as one chained relation.
Those are data, held here and given to the printers by the dialect's formatter. The Nspire's
are `devices/nspire/dialect/conventions.py`.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Conventions:
    # ---- the syntax tree (linear text) --------------------------------------------------------
    # Names of the constants, by a neutral key: pi, e, i, infinity, undefined.
    constants: Mapping[str, str] = field(default_factory=dict)
    # A CAS function's name as the device writes it (`log` -> `ln`), where it differs.
    function_names: Mapping[str, str] = field(default_factory=dict)
    # The relation symbols, by SymPy's rel_op: `==` -> `=`, `<=` -> `≤`.
    relations: Mapping[str, str] = field(default_factory=dict)
    square_root: str = "sqrt"  # x^(1/2) is written as a call to this
    # the root of a number or a name written without brackets: `√2`, `√x`
    bare_roots: bool = False
    piecewise: str = "piecewise"  # a piecewise result is written as a call to this
    # `x>=-3 and x<=1` written as the one relation `-3≤x≤1`
    chain_bounds: bool = False
    # a surd after the factors with variables: `h^3*√(3)`
    surds_after_variables: bool = False
    # an arbitrary integer before π: `n2·π`
    integers_before_pi: bool = False
    # beside an exponential a sum starts with a positive term: `(1-x)·ⅇ^(-x)`
    positive_first_beside_exponential: bool = False
    # ⅈ written after the rest of a term, `π/2·ⅈ`, `√(2)/2·ⅈ` (not inside an exponent)
    imaginary_last: bool = False
    # a variable whose powers lead a sum, highest first, before the other letters:
    # `x+h`, `x^2+2·h·x+h^2` (not `h+x`)
    main_variable: str = ""
    # linear factors in order of their roots: `(x+1)·(x-1)`, `(x+3)·(2·x-1)`
    factors_by_root: bool = False
    # a sum led by a negative power of a variable is written `-(x-1)`
    negative_sum_out: bool = False
    # a matrix written with each row in brackets, `[[1,2][3,4]]`, not `[1,2;3,4]`
    bracketed_rows: bool = False
    # a quote mark in a string written `\"`, as the dialect reads it (`Syntax.string_escapes`)
    escaped_strings: bool = False
    # a logarithm over ln(10) written as the common logarithm: `log(2)` (shown `log₁₀(2)`), not
    # `ln(2)/ln(10)`
    common_log: bool = False
    # Arbitrary constants written as a call, by kind: `{"n": "constn"}` writes the integer `@n1`
    # as `constn(1)` and `{"c": "const"}` the constant `c1` as `const(1)`. Not given, the name is
    # written as it is (`@n1`, shown `n1`; `c1`).
    arbitrary_calls: Mapping[str, str] = field(default_factory=dict)

    done_word: str = "Done"  # a command's result
    true_word: str = "true"
    false_word: str = "false"

    # ---- LaTeX (the 2D display) ----------------------------------------------------------------
    latex_constants: Mapping[str, str] = field(default_factory=dict)  # by the neutral keys
    latex_and: str = r"\ \mathbf{and}\ "
    latex_or: str = r"\ \mathbf{or}\ "
    latex_inverse_trig: str = "abbreviated"  # SymPy's inv_trig_style
    latex_ln: bool = False  # log written as ln
