"""The ClassPad's output conventions (SDD-16 4.2; digest section 5). Where the guide does not say,
the Nspire's habits are kept for now and marked [TBC]: the emulator check (SDD-16 section 9)
settles them."""

from types import MappingProxyType

from cassim.core.conventions import Conventions

CONVENTIONS = Conventions(
    escaped_strings=True,
    constants=MappingProxyType(
        {"pi": "π", "e": "ⅇ", "i": "ⅈ", "infinity": "∞", "undefined": "Undefined"}
    ),
    function_names=MappingProxyType(
        {
            "log": "ln",
            "Abs": "abs",
            "asin": "sin⁻¹",
            "acos": "cos⁻¹",
            "atan": "tan⁻¹",
            "asinh": "sinh⁻¹",
            "acosh": "cosh⁻¹",
            "atanh": "tanh⁻¹",
            "re": "re",
            "im": "im",
            "arg": "arg",
            "conjugate": "conjg",
            "Heaviside": "heaviside",
            "DiracDelta": "delta",  # a Fourier transform's: Copy gives `delta(` (check 5 P25)
        }
    ),
    relations=MappingProxyType({"==": "=", "!=": "≠", "<": "<", "<=": "≤", ">": ">", ">=": "≥"}),
    square_root="√",
    bare_roots=True,  # `√2*x`, `√(x+1)` (digest 5)
    piecewise="piecewise",
    chain_bounds=True,  # `-1<x<1` (digest 3.3)
    surds_after_variables=True,  # [TBC]
    integers_before_pi=False,  # `2·π·constn(1)`, `360·constn(1)` (emulator check 1, trig-general)
    positive_first_beside_exponential=True,  # [TBC]
    factors_by_root=True,  # `(x+1)·(x-1)` (ClassPad check 2, K11)
    negative_sum_out=False,  # `-x/2+3/2` (ClassPad emulator check 1, F5b)
    bracketed_rows=True,  # `[[1,3][2,4]]` (digest 3.3)
    # `constn(1)` for an arbitrary integer and `const(1)` for an arbitrary constant (digest 5).
    # A variable the user names `c1` is written `const(1)` too, the cost of SymPy's one name.
    arbitrary_calls=MappingProxyType({"n": "constn", "c": "const"}),
    done_word="done",
    true_word="TRUE",
    false_word="FALSE",
    latex_constants=MappingProxyType(
        {"e": r"\mathrm{e}", "i": r"\mathrm{i}", "undefined": r"\text{Undefined}"}
    ),
    latex_and=r"\ \mathrm{and}\ ",
    latex_or=r"\ \mathrm{or}\ ",
    latex_inverse_trig="power",
    latex_ln=True,
)
