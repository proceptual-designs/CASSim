"""A dialect's syntax: the spellings the lexer and parser read (SDD-16 3.1, stage 2b).

The grammar's shape (precedence, what a call or a list is) is shared by every calculator device;
what differs is the vocabulary: which spellings fold to which symbols (`<=` to `≤`, `@>` to
`▶`), the `@` forms, the word operators, the one-character names, the names with an arrow in
them, and the statements written without parentheses. A `Syntax` holds those as data, and the
lexer and parser read a line with one (`tokenize(src, syntax)`, `parse(line, syntax)`).

A device's syntax is its own data: the Nspire's is `devices/nspire/dialect/syntax.py`.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

# The words that open, divide and end a program's blocks, and its other statements that are not
# commands of a dialect (`Syntax.programs`), casefolded to their spelling
PROGRAM_WORDS: Mapping[str, str] = MappingProxyType(
    {
        word.casefold(): word
        for word in (
            *("Func", "EndFunc", "Prgm", "EndPrgm", "If", "Then", "ElseIf", "Else", "EndIf"),
            *("For", "EndFor", "While", "EndWhile", "Loop", "EndLoop", "Try", "EndTry"),
            *("Return", "Exit", "Cycle", "Stop", "Goto", "Lbl"),
        )
    }
)


@dataclass(frozen=True)
class ProgramForm:
    """How a dialect writes its programs: the words of its blocks, by which the shared parser
    reads them into the shared statements (`core.ast`). TI-Basic's is `TI_BASIC`."""

    # The first word of a statement, casefolded -> the parser's method that reads it
    statements: Mapping[str, str]
    # The words that end a block or a condition, casefolded -> spelling, so that no product runs
    # into them: `If x<0 Then` is not `0*Then`
    stops: Mapping[str, str]
    bodies: frozenset[str]  # the words a definition's block opens with
    outside: frozenset[str] = frozenset()  # words refused in an entry with "only in a program"
    remark: str = "©"  # starts a remark, to the end of its line
    # Statements that only a program has, casefolded -> spelling: `print` is a name elsewhere
    commands: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))
    # Lines and remarks are read only in the text of a block. Elsewhere a line's end is a space
    # and the remark's sign has its other meaning (the ClassPad's `'`)
    only_in_blocks: bool = False
    # `Return a` in a program sets the value it has for its caller, and the run goes on: a plain
    # `Return` goes back. Such a program can be called in an expression (check 8, CR16)
    returns_values: bool = False
    where: str = "on a Calculator page"  # that an entry can be typed and so run a program
    store: str = ""  # the one spelling of the store key that a program takes, if only one
    lines_apart: bool = False  # `Then` and a remark each start a line, or come after a `:`
    keeps_last: bool = False  # after a `For` its variable is the last value used, not the next
    setup_stays: bool = False  # a program's settings are the document's after it
    strict_names: bool = False  # `Prnt 3`, and `zz()` alone on a line, are errors
    unset_is_name: bool = False  # `Local a` with no value yet is the letter a
    undecided_lists: bool = False  # `If {1,2}` is the same error as a test on a letter


TI_BASIC = ProgramForm(
    statements=MappingProxyType(
        {
            **{"if": "_if", "for": "_for", "while": "_while", "loop": "_loop", "try": "_try"},
            **{"return": "_return", "exit": "_jump", "cycle": "_jump", "stop": "_jump"},
            **{"goto": "_jump", "lbl": "_jump"},
        }
    ),
    stops=MappingProxyType(
        {
            word: spelling
            for word, spelling in PROGRAM_WORDS.items()
            if word.startswith(("end", "else")) or word == "then"
        }
    ),
    bodies=frozenset({"func", "prgm"}),
    outside=frozenset(
        {"func", "prgm", "return", "if", "for", "while", "local", "goto", "lbl"},
    ),
)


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
    # `√3` without brackets: the root takes the next operand (the ClassPad's results read so)
    prefix_roots: bool = False
    # `[[1,2][3,4]]`: inside a matrix, `[` straight after `]` starts the next row (the ClassPad)
    adjacent_matrix_rows: bool = False
    # `y'` and `y''` are names, free unless a differential equation binds them (the ClassPad's
    # dSolve and impDiff results read so); otherwise `'` is a postfix operator
    primed_names: bool = False
    # `expr|{a=2,b=5}`: a list of conditions after `|` means all of them (the ClassPad)
    listed_conditions: bool = False
    # What `expr|condition` gives when its values make a condition false: the ClassPad says
    # `No Solution` (`g(5)` outside a Define's domain). Empty: the condition is set aside.
    false_condition: str = ""
    # `ans|-π≤x≤π` on a list of families `x=2·π·constn(1)+π/3` picks the members that meet it
    # (the ClassPad); otherwise a condition on x leaves a family as it is
    conditions_pick_families: bool = False
    # Round brackets left open are closed at the end of the line: `(2` is 2 (the ClassPad)
    closes_brackets: bool = False
    # Above zero, a typed decimal is a fraction in Auto mode (the ClassPad's Standard): exact, or
    # a near one (`cas.near_fraction`); the device holds this many significant digits. Zero: a
    # decimal is a float.
    decimal_fractions: int = 0
    # An unknown run of letters is single-letter variables: `ab` is `a·b` when no `ab` is stored
    # and it is not a built-in name or one of `whole_names` (the ClassPad's Var keyboard).
    # The evaluator applies it, since only it knows what is stored.
    single_letter_names: bool = False
    whole_names: frozenset[str] = frozenset()
    # Letters whose brackets multiply unless a function of the name is stored: `x(x+1)` is
    # `x·(x+1)` (the ClassPad's x key; Simon, 2026-12-27). Any other letter is a function's.
    product_letters: frozenset[str] = frozenset()
    # The dialect's own spellings of the shared constants, read exactly as written: the
    # ClassPad writes undef as `Undefined` and must read it back (name, constant)
    constant_names: tuple[tuple[str, str], ...] = ()
    # A variable's name spelled in letters, in any case: the Nspire reads `theta` as θ
    letter_names: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))
    # A line that starts with one of these operators starts with `ans` (the ClassPad)
    ans_before: str = ""
    # Each entry numbers its arbitrary constants from 1 again, `constn(1)`, `const(1)` (the
    # ClassPad); otherwise they go on from the last ones the Problem showed (the Nspire)
    constants_restart: bool = False
    # `Func…EndFunc` and `Prgm…EndPrgm` blocks and the statements in them, read as `form` says
    programs: bool = False
    form: ProgramForm = TI_BASIC
    # `"say \\"hi\\""`: a backslash before a quote mark or a backslash keeps it (the ClassPad)
    string_escapes: bool = False
    # A definition may hold pseudocode or Python, `Define f(x)=Python "…"` (`core/code.py`)
    code: bool = False
    # Functions of the device's that CASSim has not built (casefolded): no name to store to either
    unbuilt_names: frozenset[str] = frozenset()
    # An empty or unclosed argument is `ans`: `sin()` and `sin(` are sin(ans) (the ClassPad)
    empty_argument_is_ans: bool = False
    # Define refuses a function that calls itself, even through another (the ClassPad)
    refuses_circular: bool = False
    # A name called with itself in its arguments, `x(4-x)`, is an error rather than an unknown
    # function: it was probably meant as a product (the Nspire)
    own_name_call_errors: bool = False
    # A function of a sum whose value has that sum as a factor is written with it taken out:
    # `f(x+h)` for f(x)=x²-3·x is `(x+h)·(x+h-3)` (the Nspire)
    sum_argument_factored: bool = False
    # A stored value is worked out again with the values its variables have now: `a:=x+1`,
    # `x:=2`, then a is 3 (the Nspire, check 6)
    # `sin(m)` is the matrix sine, not the sine of each entry (the TI-Nspire's Reference Guide)
    functions_of_matrices: bool = False
    # `(x<2)*a` and `(x<2)^2` stay as they are (the Nspire); the ClassPad refuses them
    inequalities_stay: bool = False
    # `m+3` adds 3 to the diagonal of a square matrix (the TI-Nspire's Reference Guide, + and -);
    # `m.+3` adds it to every entry
    number_added_to_diagonal: bool = False
    # a name that starts with `_` is a unit, `3_m`, and `▶_cm` converts to one (`core/units.py`)
    units: bool = False
    # `sin(x)^2+cos(x)^2` is 1 without being asked (the Nspire; the ClassPad's needs `simplify`)
    squares_make_one: bool = False
    stored_values_follow: bool = False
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
