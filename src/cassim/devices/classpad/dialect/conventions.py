"""The ClassPad's output conventions (SDD-16 4.2; digest section 5). Where the guide does not say,
the Nspire's habits are kept for now and marked [TBC]: the emulator check (SDD-16 section 9)
settles them."""

from types import MappingProxyType

from cassim.core.conventions import Conventions

CONVENTIONS = Conventions(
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
        }
    ),
    relations=MappingProxyType({"==": "=", "!=": "≠", "<": "<", "<=": "≤", ">": ">", ">=": "≥"}),
    square_root="√",
    piecewise="piecewise",
    chain_bounds=True,  # `-1<x<1` (digest 3.3)
    surds_after_variables=True,  # [TBC]
    integers_before_pi=True,  # `180·constn(1)` (digest 5)
    positive_first_beside_exponential=True,  # [TBC]
    negative_sum_out=True,  # [TBC]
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
