"""The errors the shared CAS raises, by code (SDD-16 3.1, stage 3b-2).

A code names what went wrong; its wording is the dialect's (`Dialect.error_message`): the
Nspire's, with the numbers of the Error Codes appendix of its Reference Guide, is in
`devices/nspire/dialect/errors.py`. An error raised with its own message keeps it.
"""

import logging

from cassim.core.dialect import Dialect, default_dialect

_log = logging.getLogger(__name__)

SYNTAX = 910
MISSING_OPEN_PAREN = 680
MISSING_CLOSE_PAREN = 690
MISSING_QUOTE = 700
MISSING_CLOSE_BRACKET = 710
MISSING_CLOSE_BRACE = 720
DATA_TYPE = 210
DIMENSION = 230  # an index past the end of a list (emulator check 6, G7)
DIMENSION_MISMATCH = 240
DOMAIN = 260
INVALID_LIST_OR_MATRIX = 510
TOO_FEW_ARGUMENTS = 930
TOO_MANY_ARGUMENTS = 940
# Not in the guide (3.2 predates the setting); the simulator's number was not captured.
CAS_RESTRICTED = -1
# Ours, for language that a later milestone will implement.
NOT_IMPLEMENTED = -2
# Ours: the simulator shows no number for these. The wording of RESERVED_NAME, RECURSION and
# NOT_A_FUNCTION is the simulator's (emulator check 6, part B); the rest are not captured.
RESERVED_NAME = -3
RECURSION = -4
MEMORY = -5
SINGULAR = -6
VARIABLE_NAME_NEEDED = -7
USE_DERIVATIVE_AT_POINT = -8
NO_SOLUTION = -9
# A store to a list that a spreadsheet column is linked to, or to a formula column's variable
# (emulator check run 2, G4, G9, G14).
VARIABLE_IN_USE = -10
INVALID_INPUT = -11
NOT_A_FUNCTION = -12
# Ours: a Python exception that no TI error covers, a bug in CASSim (see `internal`).
INTERNAL = -13
# A function defined in terms of itself: the ClassPad refuses it at Define (its check 2, G3).
CIRCULAR = -14
# Ours: a name called with itself in its arguments, `x(x+1)`, which reads as a product typed
# without its `*`; the Nspire refuses it (tutorials check, T15).
IMPLIED_MULTIPLY = -15
LOCKED = 980  # the guide's "Variable is protected"
NOT_DIAGONALIZABLE = 665
INCONSISTENT_UNITS = 345
# TI's numbers for functions and programs (Reference Guide, Error Codes and Messages)
NO_VALUE_RETURNED = 10
UNDECIDED_TEST = 20
INVALID_IN_FUNCTION = 450
OUTSIDE_PROGRAM = 550
OUTSIDE_LOOP = 560
NOT_DEFINED = 960
LABEL_NOT_FOUND = -16  # Ours
DISPLAY_LINE = -19  # Ours: `DispAt` with a line that is not 1 to 8
IN_CODE = -20  # Ours: an error in a function or program in another language, in its own words
CANNOT_ASK = -18  # Ours: `Request` where there is no one to answer (a graph, a sheet)
BREAK = 180  # TI's number: the person stopped the program
TOO_MANY_STEPS = -17  # Ours: a program that does not end
TOO_SLOW = -21  # Ours: one value of a graph took too long (`Dialogue.until`)
INVALID_UNITS = 650  # not a temperature, in tmpCnv
NON_REAL = 800  # TI's number for a non-real result in Real mode
ARGUMENT = 40  # TI's number: nfMax with a variable that has no value (emulator run 11, U3)


# Warnings: the entry succeeds, and its history row gets a triangle that shows the text
# (FR-CALC-007, decision 0026).
NON_REAL_CALCULATION = "Non-real calculation"
# CASSim's own wording (the device's text is not reused): solve gave decimals found by a search.
NUMERIC_SOLUTION = "Solved numerically: there may be other solutions"
# CASSim's own wording for three more of the device's warnings (emulator check 6, runs 5 to 7):
# a simplification that cancels a factor in a variable; solve returning an equation it could not
# solve; and a `|` condition that is not a variable compared with a constant.
DOMAIN_WIDER = "The result may be defined for values where the input is not"
OLD_DATES = "dbd is an old name: dbd_MDY (month first) and dbd_DMY (day first) replace it"
# CASSim's own way with a unit after a number, which the device reads differently (run 14, CE1)
UNIT_WITH_NUMBER = (
    "A number and its unit are read as one quantity. The calculator divides by the number alone:"
    " there, put brackets round it, as in 1_km/(2_hr)"
)
ADDED_TO_DIAGONAL = "The number was added to the diagonal only: use .+ or .- for every entry"
POINT_OF_NUMBER = (
    "The point was read as part of the number, so this is not entry by entry: for that, put"
    " brackets round the number, as in (2).^m"
)
MORE_SOLUTIONS = "Not solved: there may be solutions; try a guess or bounds"
# CASSim's own wording: fMin found its answer where an exponential shrinks to nothing, and the
# device warns that a value too small for it was taken as zero (emulator run 9, R9-A4).
UNDERFLOW = "A value too small to represent (underflow) was taken as 0"
# CASSim's own wording: nfMax or nfMin ran off to the end of its search towards a value it never
# reaches, `nfMax(-ⅇ^(-x),x)`; the device answers 2301. with an underflow warning instead
# (emulator run 11, Q6; decision 0052).
NOT_REACHED = (
    "No true maximum or minimum: the value only approaches a limit, so this is where the search"
    " ended"
)
CONSTRAINT_IGNORED = (
    "The condition may not have been used: compare the variable with a number, as in x>0 and x<5"
)


class TIError(Exception):
    """An error the calculator would report to the user.

    `message` is the device's (`Syntax error`). `hint` is CASSim's own: what in particular is
    wrong, where that is known (`an equation is needed`). It is shown after the message and is
    not part of it, so an error is still told by its message.
    """

    def __init__(self, code: int, message: str | None = None, *, hint: str = "") -> None:
        self.code = code
        self.own_message = message  # given where it was raised, else the dialect's wording
        self.hint = hint
        super().__init__(message if message is not None else f"error {code}")

    def message_in(self, dialect: Dialect) -> str:
        """The message as `dialect` words it, unless the error was raised with its own."""
        return (
            self.own_message if self.own_message is not None else dialect.error_message(self.code)
        )

    @property
    def message(self) -> str:
        """The message in the default dialect's words: for a reader with no session (a
        session words its errors in its own dialect, `message_in`)."""
        return self.message_in(default_dialect())


_MOST_SHOWN = 300  # characters of an internal error's message, which can quote a long formula


def internal(error: Exception) -> TIError:
    """A TIError for an unexpected exception, such as one SymPy raises that we did not foresee.

    The entry shows the exception's type and message, so a user can report it; the traceback goes
    to the log (the browser console), not the screen.
    """
    _log.error("unexpected error during evaluation", exc_info=error)
    detail = str(error)
    if len(detail) > _MOST_SHOWN:
        detail = detail[: _MOST_SHOWN - 1] + "…"
    name = type(error).__name__
    return TIError(
        INTERNAL, f"Internal error: {name}: {detail}" if detail else f"Internal error: {name}"
    )


class TISyntaxError(TIError):
    """The entry line could not be read. `pos` is a character offset into it."""

    def __init__(self, code: int, pos: int, message: str | None = None, *, hint: str = "") -> None:
        super().__init__(code, message, hint=hint)
        self.pos = pos
