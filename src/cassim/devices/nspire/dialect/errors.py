"""The TI-Nspire CX CAS's error messages, by the shared CAS's error codes (SDD-16 3.1).

The codes and wording come from the Error Codes appendix of the TI-Nspire CAS Reference Guide
(short functional labels, as NFR-LEG-008 allows); some are the simulator's, and a few are
CASSim's own where the device's are not known.
"""

from cassim.core.errors import (
    ARGUMENT,
    CAS_RESTRICTED,
    CIRCULAR,
    DATA_TYPE,
    DIMENSION,
    DIMENSION_MISMATCH,
    DOMAIN,
    IMPLIED_MULTIPLY,
    INCONSISTENT_UNITS,
    INVALID_INPUT,
    INVALID_LIST_OR_MATRIX,
    INVALID_UNITS,
    LOCKED,
    MEMORY,
    MISSING_CLOSE_BRACE,
    MISSING_CLOSE_BRACKET,
    MISSING_CLOSE_PAREN,
    MISSING_OPEN_PAREN,
    MISSING_QUOTE,
    NO_SOLUTION,
    NON_REAL,
    NOT_A_FUNCTION,
    NOT_DIAGONALIZABLE,
    RECURSION,
    RESERVED_NAME,
    SINGULAR,
    SYNTAX,
    TOO_FEW_ARGUMENTS,
    TOO_MANY_ARGUMENTS,
    USE_DERIVATIVE_AT_POINT,
    VARIABLE_IN_USE,
    VARIABLE_NAME_NEEDED,
)

MESSAGES: dict[int, str] = {
    ARGUMENT: "Argument error",
    SYNTAX: "Syntax error",
    MISSING_OPEN_PAREN: "Missing (",
    MISSING_CLOSE_PAREN: "Missing )",
    MISSING_QUOTE: 'Missing "',
    MISSING_CLOSE_BRACKET: "Missing ]",
    MISSING_CLOSE_BRACE: "Missing }",
    DATA_TYPE: "Data type",
    DIMENSION: "Dimension error",
    DIMENSION_MISMATCH: "Dimension mismatch",
    INCONSISTENT_UNITS: "Inconsistent units",
    INVALID_UNITS: "Invalid use of units",
    DOMAIN: "Domain error",
    INVALID_LIST_OR_MATRIX: "Invalid list or matrix",
    TOO_FEW_ARGUMENTS: "Too few arguments",
    TOO_MANY_ARGUMENTS: "Too many arguments",
    CAS_RESTRICTED: "CAS computations are restricted in CAS Off and Exact Arithmetic modes.",
    RESERVED_NAME: "Invalid variable or function name",
    RECURSION: "Recursion too deep",
    CIRCULAR: "A variable is defined in terms of itself",  # CASSim's own wording
    NOT_A_FUNCTION: "Name is not a function",
    MEMORY: "Memory",
    NOT_DIAGONALIZABLE: "Matrix not diagonalizable",
    SINGULAR: "Singular matrix",
    VARIABLE_NAME_NEEDED: "Argument must be a variable name",
    USE_DERIVATIVE_AT_POINT: "Use Derivative at a Point",
    NO_SOLUTION: "No solution found",
    VARIABLE_IN_USE: (
        "Cannot accept change, variable in use: Cannot change to requested variable type."
    ),
    LOCKED: "Variable is protected: use unLock first",  # the second half is CASSim's own
    INVALID_INPUT: "Cannot accept change: Invalid input.",
    NON_REAL: "Non-real result",
    IMPLIED_MULTIPLY: "Invalid implied multiply",
}
