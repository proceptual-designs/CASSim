"""The TI-Nspire CX CAS's output conventions (SDD-16 3.1, stage 4): the habits the shared
printers had built in, now the Nspire's data. Each comes from an emulator check, cited where
it was found."""

from types import MappingProxyType

from cassim.core.conventions import Conventions

CONVENTIONS = Conventions(
    constants=MappingProxyType(
        {"pi": "π", "e": "ⅇ", "i": "ⅈ", "infinity": "∞", "undefined": "undef"}
    ),
    function_names=MappingProxyType(
        {
            "log": "ln",
            "CommonLog": "log",
            "Abs": "abs",
            "asin": "sin⁻¹",
            "acos": "cos⁻¹",
            "atan": "tan⁻¹",
            "asec": "sec⁻¹",
            "acsc": "csc⁻¹",
            "acot": "cot⁻¹",
            "asinh": "sinh⁻¹",
            "acosh": "cosh⁻¹",
            "atanh": "tanh⁻¹",
            "asech": "sech⁻¹",
            "acsch": "csch⁻¹",
            "acoth": "coth⁻¹",
            "re": "real",
            "im": "imag",
            "arg": "angle",
            "conjugate": "conj",
        }
    ),
    relations=MappingProxyType({"==": "=", "!=": "≠", "<": "<", "<=": "≤", ">": ">", ">=": "≥"}),
    square_root="√",
    piecewise="when",
    chain_bounds=True,  # `-3≤x≤1`
    surds_after_variables=True,  # `h^3*√(3)` (emulator check 6, K4)
    integers_before_pi=True,  # `n2·π`, `(2·n1-1)·π/2` (emulator run 6, R6-B2, R6-B3)
    positive_first_beside_exponential=True,  # `(1-x)·ⅇ^(-x)` (emulator run 6, R6-B4)
    # `π/2·ⅈ`, `√(2)/2·ⅈ`, `ln(3)/2-π/2·ⅈ` (corpus domain.rectangular; decision 0052)
    imaginary_last=True,
    # `(x+h)·(x+h-3)` (corpus c6r9.tutorial.define-function; decision 0052)
    main_variable="x",
    negative_sum_out=True,  # `-(3*c1-1)`, `-(√3+2)` (emulator check 6, K4, K7)
    common_log=True,  # `log₁₀(2)`, typed `log(2)` (emulator run 9, R9-A3, R9-A7)
    # bold upright ⅇ, bold italic ⅈ, `undef`; `and`/`or` between conditions; `sin⁻¹`; `ln`
    latex_constants=MappingProxyType(
        {"e": r"\mathbf{e}", "i": r"\boldsymbol{i}", "undefined": r"\text{undef}"}
    ),
    latex_and=r"\ \mathbf{and}\ ",
    latex_or=r"\ \mathbf{or}\ ",
    latex_inverse_trig="power",
    latex_ln=True,
)
