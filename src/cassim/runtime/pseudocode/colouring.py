"""Syntax colouring for the code editor (Simon, 2026-12-19).

Each line of a program is cut into runs of text, each with a kind: `keyword`, `function`,
`number`, `string`, `comment`, `operator` or `plain` (names, spaces and anything not read).
Pseudocode is read with CASSim's own lexer and syntax file, so a word is coloured as the
interpreter reads it; Python with Python's tokenizer. The words translation pairs up are the
same kind in both languages: `print`, `input` and `append` are keywords in pseudocode, so
they are keywords in Python too, and a name called with `(` is a function in both.

A line that does not read yet (a string still being typed) keeps the runs read before the
problem; the rest of the line is a string when it starts with a quote, else plain. Nothing
here raises: colouring never stops the editor.
"""

import contextlib
import io
import keyword
import token
import tokenize
from typing import Literal

from cassim.runtime.pseudocode.errors import PseudocodeSyntaxError
from cassim.runtime.pseudocode.lexer import _QUOTES, Token, _comment_marker, _tokenize_line
from cassim.runtime.pseudocode.syntax import DEFAULT, RESERVED, Syntax

type Kind = Literal["keyword", "function", "number", "string", "comment", "operator", "plain"]
type Run = tuple[str, Kind]
type Line = list[Run]

KINDS: tuple[Kind, ...] = (
    "keyword", "function", "number", "string", "comment", "operator", "plain",
)  # fmt: skip
# Words outside the syntax file's keyword tables that read as keywords: truth values and the
# block words a closer such as `end if` or `next` is made of
_LITERAL_WORDS = frozenset({"true", "false"})
_CONSTANTS = frozenset({"π", "ⅇ", "ⅈ", "∞"})
# Python names that translate to a pseudocode keyword (`from_python`): coloured as keywords
PYTHON_KEYWORD_NAMES = frozenset({"print", "input", "input_num", "append"})
_PYTHON_STRING_PARTS = frozenset(
    {"STRING", "FSTRING_START", "FSTRING_MIDDLE", "FSTRING_END", "TSTRING_START",
     "TSTRING_MIDDLE", "TSTRING_END"}
)  # fmt: skip


def _pseudocode_keywords(syntax: Syntax) -> frozenset[str]:
    words = set(RESERVED) | _LITERAL_WORDS
    for spellings in syntax.keywords.values():
        words |= {word for word, mode in spellings.items() if mode != "no"}
    for closer, (_, mode) in syntax.closers.items():
        if mode != "no":
            words |= {word for word in closer if not word.startswith("<")}
    for else_if, mode in syntax.else_if.items():
        if mode != "no":
            words |= set(else_if)
    return frozenset(words)


def _runs(text: str, spans: list[tuple[int, int, Kind]]) -> Line:
    """The line's text as runs: the coloured spans in order, plain text between them."""
    runs: Line = []
    at = 0
    for start, end, kind in sorted(spans):
        if start < at:
            continue  # overlapping (should not happen): keep the first
        if start > at:
            runs.append((text[at:start], "plain"))
        runs.append((text[start:end], kind))
        at = end
    if at < len(text):
        runs.append((text[at:], "plain"))
    return _merged(runs)


def _merged(runs: Line) -> Line:
    """Neighbouring runs of one kind as one."""
    merged: Line = []
    for text, kind in runs:
        if not text:
            continue
        if merged and merged[-1][1] == kind:
            merged[-1] = (merged[-1][0] + text, kind)
        else:
            merged.append((text, kind))
    return merged


_TOKEN_KINDS: dict[str, Kind] = {
    "NUMBER": "number", "SUP": "number", "STRING": "string", "OP": "operator",
}  # fmt: skip


def _pseudocode_kind(
    tokens: list[Token], index: int, keywords: frozenset[str], syntax: Syntax
) -> Kind:
    found = tokens[index]
    fixed = _TOKEN_KINDS.get(found.kind)
    if fixed is not None:
        return fixed
    if found.text in _CONSTANTS:
        return "number"
    if syntax.kw(found.raw or found.text) in keywords:
        return "keyword"
    after = tokens[index + 1] if index + 1 < len(tokens) else None
    called = after is not None and after.kind == "OP" and after.text == "("
    return "function" if called and after.col == found.end else "plain"


def colour_pseudocode(source: str, syntax: Syntax = DEFAULT) -> list[Line]:
    """Each line of `source` as coloured runs, read as `syntax` reads it."""
    keywords = _pseudocode_keywords(syntax)
    lines: list[Line] = []
    for number, text in enumerate(source.split("\n"), start=1):
        tokens: list[Token] = []
        problem: int | None = None
        try:
            _tokenize_line(text, number, tokens, syntax, lambda *_: None)
        except PseudocodeSyntaxError as error:
            problem = error.col
        spans = [
            (found.col, found.end, _pseudocode_kind(tokens, i, keywords, syntax))
            for i, found in enumerate(tokens)
        ]
        read = max((found.end for found in tokens), default=0)
        if problem is not None:
            problem = max(problem, read)
            rest = "string" if text[problem : problem + 1] in _QUOTES else "plain"
            spans.append((problem, len(text), rest))
        else:
            spans.extend(_comment(text, read, syntax))
        lines.append(_runs(text, spans))
    return lines


def _comment(text: str, after: int, syntax: Syntax) -> list[tuple[int, int, Kind]]:
    """The comment that ends the line, after the last token read."""
    for at in range(after, len(text)):
        if text[at] in " \t":
            continue
        marker = _comment_marker(text, at, syntax)
        if marker is not None and syntax.comments.get(marker) != "no":
            return [(at, len(text), "comment")]
        return []
    return []


def colour_python(source: str) -> list[Line]:
    """Each line of `source` as coloured runs, read by Python's tokenizer. What follows a
    problem (an unclosed bracket or string while typing) is left plain."""
    texts = source.split("\n")
    spans: list[list[tuple[int, int, Kind]]] = [[] for _ in texts]
    found: list[tokenize.TokenInfo] = []
    finished = False
    with contextlib.suppress(tokenize.TokenError, SyntaxError):  # keep the tokens read so far
        found.extend(tokenize.generate_tokens(io.StringIO(source).readline))
        finished = True
    for index, info in enumerate(found):
        kind = _python_kind(found, index)
        if kind is None:
            continue
        (first, start), (last, end) = info.start, info.end
        for row in range(first, last + 1):  # a string over several lines
            if not 1 <= row <= len(texts):
                continue
            begin = start if row == first else 0
            stop = end if row == last else len(texts[row - 1])
            spans[row - 1].append((begin, stop, kind))
    lines = [_runs(text, line) for text, line in zip(texts, spans, strict=True)]
    if finished:
        return lines
    # A string still being typed is a string to the end of its line, and the lines after it
    # are read on their own
    row, col = found[-1].end if found else (1, 0)
    text = texts[row - 1]
    quote = min((at for at in (text.find(q, col) for q in "\"'") if at >= 0), default=-1)
    if quote >= 0:
        lines[row - 1] = _runs(text, [*spans[row - 1], (quote, len(text), "string")])
    if row < len(texts):
        lines[row:] = colour_python("\n".join(texts[row:]))
    return lines


_PYTHON_KINDS: dict[str, Kind] = {
    "COMMENT": "comment", "NUMBER": "number", "OP": "operator",
    **dict.fromkeys(_PYTHON_STRING_PARTS, "string"),
}  # fmt: skip


def _python_kind(found: list[tokenize.TokenInfo], index: int) -> Kind | None:
    info = found[index]
    name = token.tok_name[info.type]
    if name != "NAME":
        return _PYTHON_KINDS.get(name)
    if keyword.iskeyword(info.string) or info.string in PYTHON_KEYWORD_NAMES:
        return "keyword"
    after = found[index + 1] if index + 1 < len(found) else None
    called = after is not None and after.string == "(" and after.start == info.end
    return "function" if called else None


def colour(source: str, language: str, syntax: Syntax = DEFAULT) -> list[Line]:
    """`source` coloured as `language` ("python", else pseudocode)."""
    if language == "python":
        return colour_python(source)
    return colour_pseudocode(source, syntax)
