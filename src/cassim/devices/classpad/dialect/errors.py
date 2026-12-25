"""The ClassPad's error messages, by the shared CAS's error codes (SDD-16 4.2; digest 5.1).

Short functional labels from the guide's error list (NFR-LEG-008 allows these); CASSim's own
wording where the guide has none for the condition.
"""

from cassim.core.errors import (
    ARGUMENT,
    CAS_RESTRICTED,
    CIRCULAR,
    DATA_TYPE,
    DIMENSION,
    DIMENSION_MISMATCH,
    DOMAIN,
    INVALID_INPUT,
    INVALID_LIST_OR_MATRIX,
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
    ARGUMENT: "Wrong Argument Type",
    SYNTAX: "Invalid Syntax",
    MISSING_OPEN_PAREN: "Incorrect Number of Parenthesis",
    MISSING_CLOSE_PAREN: "Incorrect Number of Parenthesis",
    MISSING_QUOTE: "Invalid String",
    MISSING_CLOSE_BRACKET: "Invalid Syntax",
    MISSING_CLOSE_BRACE: "Invalid Syntax",
    DATA_TYPE: "Wrong Argument Type",
    DIMENSION: "Invalid Dimension",
    DIMENSION_MISMATCH: "Invalid Dimension",
    DOMAIN: "Domain",
    INVALID_LIST_OR_MATRIX: "Invalid Data Type",
    TOO_FEW_ARGUMENTS: "Incorrect Number of Arguments",
    TOO_MANY_ARGUMENTS: "Incorrect Number of Arguments",
    CAS_RESTRICTED: "Not available on this calculator",  # CASSim's: the ClassPad has no CAS Off
    RESERVED_NAME: "Reserved Name or System Variable",
    RECURSION: "Insufficient Memory",
    NOT_A_FUNCTION: "Not Function Name or Program Name",
    MEMORY: "Insufficient Memory",
    NOT_DIAGONALIZABLE: "Domain",  # [TBC]
    SINGULAR: "Domain",  # [TBC] the guide names no error for a singular matrix
    VARIABLE_NAME_NEEDED: "Argument must be a variable name",
    USE_DERIVATIVE_AT_POINT: "Wrong Argument Type",  # [TBC]
    NO_SOLUTION: "No Solution",
    VARIABLE_IN_USE: "Variable in Use",
    LOCKED: "Variable in Use",  # no entry locks a variable here yet
    INVALID_INPUT: "Not Appropriate Numerical Value Input",
    NON_REAL: "Non-Real in Calc",
    CIRCULAR: "Circular Reference",  # at Define (check 2, G3)
}
