"""How a calculator program's text is shown: its words by kind, for colour, and its blocks, for the
brackets drawn beside them (FR-PROG-002, SDD-09 section 8). No Flet, and nothing is parsed, so
half-typed text is shown too. The text itself is never changed: a statement can hold 2D maths,
and brackets need no spaces put in and kept right (Simon, 2026-12-26).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import cached_property, lru_cache
from typing import Literal

from cassim.core.builtin_names import is_function_name
from cassim.core.dialect import default_dialect
from cassim.core.syntax import PROGRAM_WORDS

# At the depth of the line that opened a block, one of these goes on with it
_GOES_ON = frozenset({"else", "elseif", "elif", "except", "finally"})
_WORD = re.compile(r"[^\W\d]\w*")
_TOKEN = r"""(?P<comment>REMARK.*)
    |(?P<string>"INSIDE*"?)
    |(?P<number>DEGREES\d+\.?\d*(?:ᴇ-?\d+)?|\.\d+)
    |(?P<word>[^\W\d][\w.]*PRIMES)
    |(?P<operator>:=|[-+*/×÷^=≠<>≤≥→⇒&|:])
    |(?P<plain>\s+|.)"""

_DEGREES = r"""\d+\.?\d*°\d+\.?\d*'(?:\d+\.?\d*")?|"""

type Part = Literal["first", "middle", "last"]
type Run = tuple[str, str]  # some text and its kind, one of the Code view's (`theme.code_*`)


@dataclass(frozen=True, eq=False)
class Words:
    """What a calculator's own language is told apart by."""

    opens: frozenset[str]  # the words, casefolded, that start a block
    closes: frozenset[str]
    remark: str  # the character a remark starts with
    kinds: Callable[[], dict[str, str]]  # words with no bracket after them, casefolded
    if_needs_then: bool = False  # an `If` opens a block only with a `Then` on its line
    escapes: bool = False  # a backslash in a string keeps the quote mark after it

    @cached_property
    def token(self) -> re.Pattern[str]:
        inside = r'(?:\\.|[^"])' if self.escapes else '[^"]'
        text = _TOKEN.replace("REMARK", re.escape(self.remark)).replace("INSIDE", inside)
        prime = self.remark == "'"  # which `y'` and `5°3'20"` have too
        text = text.replace("PRIMES", "'*" if prime else "")
        text = text.replace("DEGREES", _DEGREES if prime else "")
        return re.compile(text, re.VERBOSE)

    def code(self, line: str) -> str:
        """The line with its strings and remark blanked: words there are not the program's."""
        return "".join(
            " " * len(found[0]) if found.lastgroup in ("string", "comment") else found[0]
            for found in self.token.finditer(line)
        )


def is_program(text: str) -> bool:
    return any(word.casefold() in ("func", "prgm") for word in _WORD.findall(TI_BASIC.code(text)))


def blocks(text: str, language: Words | None = None) -> list[tuple[int, int, int]]:
    """Each block's first and last line, and how many blocks it is in. One still being typed
    goes to the last line there is."""
    language = language or TI_BASIC
    found: list[tuple[int, int, int]] = []
    open_: list[int] = []
    lines = text.split("\n")
    for number, line in enumerate(lines):
        for part in re.split(r":(?!=)", language.code(line)):
            words = [word.casefold() for word in _WORD.findall(part)]
            if not words:
                continue
            alone = words[0] == "if" and language.if_needs_then and "then" not in words
            if words[0] in language.opens and not alone:
                open_.append(number)
            elif words[0] in language.closes and open_:
                first = open_.pop()
                if number > first:
                    found.append((first, number, len(open_)))
    last = len(lines) - 1
    found.extend((first, last, level) for level, first in enumerate(open_) if last > first)
    return sorted(found)


def indented_blocks(text: str) -> list[tuple[int, int, int]]:
    """The same for Python and pseudocode, by how far in the lines are: a line and those further
    in after it, with an `else` and an `end if` at its own depth."""
    lines = text.split("\n")
    depth = [len(line) - len(line.lstrip(" ")) for line in lines]
    found: list[tuple[int, int, int]] = []
    open_: list[tuple[int, int, int]] = []  # its first line, its last so far, how far in it is

    def close(at: int) -> None:
        first, last, _ = open_.pop()
        last = max(last, at)
        if last > first:
            found.append((first, last, len(open_)))

    for number, line in enumerate(lines):
        if not line:
            continue
        here, first_word = depth[number], _WORD.match(line.strip())
        word = first_word[0].casefold() if first_word else ""
        while open_ and open_[-1][2] > here:
            close(0)
        if open_ and open_[-1][2] == here:
            first, last, _ = open_[-1]
            if last > first and word in _GOES_ON:
                open_[-1] = (first, number, here)
                continue
            ends = last > first and (word.startswith("end") or word == "until")
            close(number if ends else 0)
            if ends:
                continue
        open_ = [(first, number, far) for first, _, far in open_]
        open_.append((number, number, here))
    while open_:
        close(0)
    return sorted(found)


def brackets(
    text: str, language: str = "", words: Words | None = None
) -> list[list[tuple[int, Part]]]:
    """For each line, the brackets beside it: how many blocks each is in, and whether the line
    is its first, its last or one between. `language` is "python" or "pseudocode", or empty for
    the calculator's own, told apart by `words` (TI-Basic's if not given)."""
    found: list[list[tuple[int, Part]]] = [[] for _ in range(text.count("\n") + 1)]
    for first, last, level in indented_blocks(text) if language else blocks(text, words):
        found[first].append((level, "first"))
        found[last].append((level, "last"))
        for line in range(first + 1, last):
            found[line].append((level, "middle"))
    return found


@lru_cache(maxsize=1)
def _word_kinds() -> dict[str, str]:
    """Words with no bracket after them, casefolded. Those that steer a program, those that make
    a function, and those that do something are three kinds, so a page is not all one colour
    (Simon, 2026-12-26)."""
    syntax = default_dialect().syntax
    return {
        **dict.fromkeys(syntax.commands, "function"),
        **dict.fromkeys(PROGRAM_WORDS, "keyword"),
        **dict.fromkeys(syntax.word_operators, "operator"),
        **dict.fromkeys(("define", "func", "endfunc", "prgm", "endprgm", "local"), "definition"),
    }


TI_BASIC = Words(
    opens=frozenset({"for", "while", "loop", "try", "if"}),
    closes=frozenset({"endif", "endfor", "endwhile", "endloop", "endtry"}),
    remark="©",
    kinds=_word_kinds,
    if_needs_then=True,
)


def coloured(line: str, words: Words | None = None) -> tuple[Run, ...]:
    """One line cut into runs. The calculator's own functions and commands are of the kind
    `function`; one's own functions are plain, as its variables are. All of it is plain in an
    app with no calculator dialect (Cauchy alone)."""
    try:
        return _coloured(line, words or TI_BASIC)
    except LookupError:  # not kept: a dialect may be registered later (the all-in-one app)
        return ((line, "plain"),) if line else ()


@lru_cache(maxsize=2_000)
def _coloured(line: str, words: Words) -> tuple[Run, ...]:
    runs: list[Run] = []
    for found in words.token.finditer(line):
        kind, text = str(found.lastgroup), found[0]
        if kind == "word":
            called = line[found.end() :].startswith("(")
            built_in = called and is_function_name(text)
            kind = "function" if built_in else words.kinds().get(text.casefold(), "plain")
        runs.append((text, kind))
    return tuple(runs)
