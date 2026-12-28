"""Doc > Autoformat (Simon, 2026-12-20): tidy a program's layout without changing what it does.

Pseudocode: each line indented by its block (the parser says how deep each statement is), one
space around an operator and after a comma, none inside brackets or around `^`, a typed spelling
written as its symbol (`<-` as ←, `>=` as ≥), keywords in lower case, runs of blank lines as one.
Python: the same spacing and an indent of the chosen width. Everything else is kept as typed:
names, numbers, strings, comments, `*` or `×`, and whether `a[i]` has a space before its bracket
(`a [i]` is a list after a name, not an index).

The tidied text must mean the same program: the pseudocode's tree (`printer.shape`) or the
Python's (`ast.dump`, with the comments) is compared before and after, and if they differ the
program is left alone (`FormatError`). `Formatted` counts what changed, for a short summary.
"""

from __future__ import annotations

import ast
import io
import itertools
import keyword
import tokenize as pytokenize
from dataclasses import dataclass

from cassim.runtime.pseudocode.errors import PseudocodeError
from cassim.runtime.pseudocode.lexer import Token, tokenize
from cassim.runtime.pseudocode.parser import parse
from cassim.runtime.pseudocode.printer import shape
from cassim.runtime.pseudocode.syntax import DEFAULT, RESERVED, Syntax
from cassim.runtime.pseudocode.tree import (
    Define,
    For,
    ForEach,
    If,
    RepeatTimes,
    RepeatUntil,
    Stmt,
    While,
)

INDENTS = (2, 4)  # the indent widths Settings offers; 2 is the default (Simon, 2026-12-20)

# Typed spellings the typing aid also writes as symbols
SYMBOLS = {"<-": "←", "<=": "≤", ">=": "≥", "!=": "≠", "<>": "≠"}
KEYWORDS = RESERVED | {
    "define", "function", "print", "output", "input", "return", "break", "continue", "end", "endif",
    "endwhile", "wend", "endfor", "next", "endrepeat", "false",
}  # fmt: skip
_POWER = {"^", "**"}
_ARITHMETIC = {"+", "-", "−", "–", "*", "×", "·", "/", "÷"}  # may hug both sides, as typed
_UNARY = {"-", "−", "–", "+", "¬"}


class FormatError(ValueError):
    """The program cannot be tidied: it does not parse, or tidying would change it."""


@dataclass
class Formatted:
    text: str
    indented: int = 0  # lines whose indent changed
    spaced: int = 0  # lines whose spacing changed
    symbols: int = 0  # spellings written as their symbol
    keywords: int = 0  # keywords put in lower case
    blanks: int = 0  # blank lines taken out

    def summary(self) -> str:
        """What changed, for the student: "Indented 3 lines · spacing fixed on 2 lines"."""
        parts = [
            _count(self.indented, "indented {} line", "indented {} lines"),
            _count(self.spaced, "spacing fixed on {} line", "spacing fixed on {} lines"),
            _count(
                self.symbols, "{} spelling written as its symbol", "{} spellings written as symbols"
            ),
            _count(self.keywords, "{} keyword in lower case", "{} keywords in lower case"),
            _count(self.blanks, "{} extra blank line taken out", "{} extra blank lines taken out"),
        ]
        shown = [part for part in parts if part]
        if not shown:
            return "Already tidy: nothing to change."
        text = " · ".join(shown) + "."
        return text[0].upper() + text[1:]


def _ending(source: str, result: Formatted) -> Formatted:
    """The text ends as the program did, with or without a newline."""
    if not source.endswith("\n"):
        result.text = result.text.removesuffix("\n")
    return result


def _count(number: int, one: str, many: str) -> str:
    return "" if not number else (one if number == 1 else many).format(number)


def _symmetric(binary: list[bool], typed: list[int], spaced: set[int]) -> dict[int, int]:
    """The gaps either side of each binary arithmetic operator: one, as PEP 8 adapted for the
    classroom has it (Simon, 2026-12-21: `x * x - 2`, `(a + b) / 2`), or none for a power in
    `spaced` (`x**2`). `typed[i]` is the gap before token i; the result maps a token's index
    to the gap on both its sides."""
    gaps: dict[int, int] = {}
    for index, is_op in enumerate(binary):
        if not is_op or index + 1 >= len(typed):
            continue
        if index not in spaced:
            gaps[index] = 1
        else:  # a power: as typed when even (`e ** x`, `x**2`), else close
            left, right = typed[index], typed[index + 1]
            gaps[index] = min(left, 1) if left == right else 0
    return gaps


# --------------------------------------------------------------------------- pseudocode


def format_pseudocode(source: str, indent: int = 2, syntax: Syntax = DEFAULT) -> Formatted:
    """The program tidied, or FormatError when it does not parse or would change."""
    try:
        before = shape(parse(source, syntax).body)
    except PseudocodeError as error:
        msg = f"Autoformat needs a program without errors. {error}"
        raise FormatError(msg) from error
    for lower in (True, False):  # a name that is a keyword in capitals: keep its case
        result = _ending(source, _tidy_pseudocode(source, indent, syntax, lower_keywords=lower))
        try:
            after = shape(parse(result.text, syntax).body)
        except PseudocodeError:
            continue
        if after == before:
            return result
    msg = "Autoformat could not tidy this program without changing it."
    raise FormatError(msg)


def _depths(
    body: list[Stmt], depth: int, out: dict[int, tuple[int, int]], middles: set[int]
) -> None:
    """Each statement line's depth and the depth of the line after it; `middles` gets the
    lines that split a block (`else`, `else if`, `until`)."""
    for stmt in body:
        out.setdefault(stmt.line, (depth, depth))
        match stmt:
            case If(branches=branches, orelse=orelse, else_line=else_line):
                for index, (_, block, line) in enumerate(branches):
                    out[line or stmt.line] = (depth, depth + 1)
                    if index:
                        middles.add(line)
                    _depths(block, depth + 1, out, middles)
                if orelse is not None:
                    if else_line:
                        out[else_line] = (depth, depth + 1)
                        middles.add(else_line)
                    _depths(orelse, depth + 1, out, middles)
            case RepeatUntil(body=block, until_line=until_line):
                out[stmt.line] = (depth, depth + 1)
                _depths(block, depth + 1, out, middles)
                if until_line:
                    out[until_line] = (depth, depth)
                    middles.add(until_line)
            case (
                While(body=block)
                | For(body=block)
                | ForEach(body=block)
                | RepeatTimes(body=block)
                | Define(body=block)
            ):
                out[stmt.line] = (depth, depth + 1)
                _depths(block, depth + 1, out, middles)


def _tidy_pseudocode(
    source: str, indent: int, syntax: Syntax, *, lower_keywords: bool
) -> Formatted:
    lines = source.splitlines()
    by_line: dict[int, list[Token]] = {}
    for token in tokenize(source, syntax):
        if token.kind not in {"NEWLINE", "EOF"}:
            by_line.setdefault(token.line, []).append(token)
    depth_of, after_of, closes = _line_depths(parse(source, syntax).body, by_line, len(lines))
    result = Formatted("")
    rows: list[str | None] = []  # None for a blank line
    for number, text in enumerate(lines, start=1):
        tokens = by_line.get(number)
        if not text.strip():
            rows.append(None)
            continue
        if tokens is None:  # a comment on its own: as deep as the code after it
            depth = _comment_depth(number, depth_of, after_of, closes)
            code, spaced = text.strip(), False
        else:
            depth = depth_of[number]
            code, spaced = _code(tokens, text, result, lower_keywords=lower_keywords)
            rest = text[tokens[-1].end :]
            comment = rest.lstrip()
            if comment:
                code += " " * max(1, len(rest) - len(comment)) + comment.rstrip()
                spaced = spaced or len(rest) == len(comment)
        rows.append(_indented(text, code, " " * (indent * depth), spaced, result))
    result.text = _joined(rows, result)
    return result


def _line_depths(
    body: list[Stmt], by_line: dict[int, list[Token]], count: int
) -> tuple[dict[int, int], dict[int, int], set[int]]:
    """Each code line's depth and the depth of the line after it: a statement's from the tree;
    a line the tree does not hold (`end for`, `next`, `wend`) closes the block the line before
    it was in. Also the lines that close or split a block."""
    depths: dict[int, tuple[int, int]] = {}
    middles: set[int] = set()
    _depths(body, 0, depths, middles)
    depth_of: dict[int, int] = {}
    after_of: dict[int, int] = {}
    closes = set(middles)
    after = 0
    for number in range(1, count + 1):
        if number not in by_line:
            continue
        if number in depths:
            depth_of[number], after = depths[number]
        else:
            after = max(0, after - 1)
            depth_of[number] = after
            closes.add(number)
        after_of[number] = after
    return depth_of, after_of, closes


def _indented(text: str, code: str, indent: str, spaced: bool, result: Formatted) -> str:
    """The tidied line, counting what changed in it."""
    if text[: len(text) - len(text.lstrip())] != indent:
        result.indented += 1
    if spaced or text != text.rstrip():
        result.spaced += 1
    return indent + code


def _joined(rows: list[str | None], result: Formatted, most: int = 1) -> str:
    """The lines with no more than `most` blank lines in a row and none at the start or the
    end (Python keeps two, which PEP 8 asks for around a function)."""
    out: list[str] = []
    blank = 0
    for row in rows:
        if row is None:
            if blank >= most or not out:
                result.blanks += 1
            else:
                blank += 1
            continue
        out.extend([""] * blank)
        blank = 0
        out.append(row)
    result.blanks += blank
    return "\n".join(out) + "\n" if out else ""


def _comment_depth(
    number: int, depth_of: dict[int, int], after_of: dict[int, int], closes: set[int]
) -> int:
    """A comment on its own line is as deep as the code after it, or, just before a line that
    closes or splits a block (`end for`, `else`), as deep as the code inside the block."""
    following = next((line for line in sorted(depth_of) if line > number), None)
    earlier = [line for line in depth_of if line < number]
    if following is not None and following not in closes:
        return depth_of[following]
    return after_of[max(earlier)] if earlier else 0


def _spelling(token: Token, text: str, result: Formatted, *, lower_keywords: bool) -> str:
    typed = text[token.col : token.end]
    if token.kind == "OP" and typed in SYMBOLS:
        result.symbols += 1
        return SYMBOLS[typed]
    if (
        token.kind == "NAME"
        and lower_keywords
        and typed.lower() in KEYWORDS
        and typed != typed.lower()
    ):
        result.keywords += 1
        return typed.lower()
    return typed


def _operand_end(token: Token) -> bool:
    if token.kind in {"NUMBER", "STRING", "SUP"}:
        return True
    if token.kind == "NAME":
        return token.text.lower() not in KEYWORDS
    return token.text in {")", "]"}


def _is_keyword(token: Token | None) -> bool:
    return token is not None and token.kind == "NAME" and token.text.lower() in KEYWORDS


def _gap(before: Token | None, a: Token, b: Token, typed: int) -> int:  # noqa: PLR0911
    """The spaces between tokens `a` and `b` (`before` is the token before `a`); `typed` is
    how many there were."""
    if b.text in {",", ")", "]", ":"} or b.kind == "SUP":
        return 0
    if a.col == a.end or b.col == b.end:
        return 0  # the lexer's own tokens, as in 2ˣ: nothing typed to space
    if a.text == "√":
        return 0  # a root hugs what it is taken of: 2√4
    if a.text in {"(", "["}:
        return 0
    if a.text == ",":
        return 1
    if "|" in (a.text, b.text) or b.text == "√":
        return min(typed, 1)  # abs bars and a root: as typed
    if b.text in {"(", "["}:
        return min(typed, 1) if _operand_end(a) else 1
    if a.text in _POWER or b.text in _POWER:
        return 0
    unary = a.kind == "OP" and a.text in _UNARY | {"√"}
    if unary and (
        before is None
        or (before.kind == "OP" and before.text not in {")", "]"})
        or _is_keyword(before)
    ):
        return 0
    if a.kind == "OP" or b.kind == "OP":
        return 1
    if typed == 0 and _operand_end(a) and b.kind in {"NAME", "NUMBER"}:
        return 0  # 2x: a product as typed
    return 1


def _code(
    tokens: list[Token], text: str, result: Formatted, *, lower_keywords: bool
) -> tuple[str, bool]:
    """The line's code, tidied, and whether any spacing changed."""
    parts = [_spelling(tokens[0], text, result, lower_keywords=lower_keywords)]
    changed = False
    typed_gaps = [0, *(b.col - a.end for a, b in itertools.pairwise(tokens))]
    binary = [
        index > 0 and token.text in _ARITHMETIC and _operand_end(tokens[index - 1])
        for index, token in enumerate(tokens)
    ]
    around = _symmetric(binary, typed_gaps, set())
    for index in range(1, len(tokens)):
        a, b = tokens[index - 1], tokens[index]
        typed = typed_gaps[index]
        gap = around.get(index, around.get(index - 1, -1))
        if gap < 0:
            gap = _gap(tokens[index - 2] if index >= 2 else None, a, b, typed)  # noqa: PLR2004
        changed = changed or gap != typed
        parts.append(" " * gap + _spelling(b, text, result, lower_keywords=lower_keywords))
    return "".join(parts), changed


# --------------------------------------------------------------------------- Python

_PY_CLOSE = {")", "]", "}"}
_PY_ARITHMETIC = {"+", "-", "*", "/", "//", "%", "**", "@"}
_PY_OPEN = {"(", "[", "{"}
_STRING_STARTS = {
    getattr(pytokenize, name)
    for name in ("FSTRING_START", "TSTRING_START")
    if hasattr(pytokenize, name)
}
_STRING_ENDS = {
    getattr(pytokenize, name)
    for name in ("FSTRING_END", "TSTRING_END")
    if hasattr(pytokenize, name)
}


@dataclass
class _Py:
    kind: str  # NAME NUMBER STRING OP
    text: str
    row: int
    start: int
    end: int


def format_python(source: str, indent: int = 4) -> Formatted:
    """The Python tidied, or FormatError when it does not parse or would change."""
    try:
        before = ast.dump(ast.parse(source))
    except SyntaxError as error:
        msg = f"Autoformat needs a program without errors. Line {error.lineno}: {error.msg}"
        raise FormatError(msg) from error
    result = _ending(source, _tidy_python(source, indent))
    try:
        after = ast.dump(ast.parse(result.text))
    except SyntaxError as error:
        msg = "Autoformat could not tidy this program without changing it."
        raise FormatError(msg) from error
    if after != before or _comments(result.text) != _comments(source):
        msg = "Autoformat could not tidy this program without changing it."
        raise FormatError(msg)
    return result


def _comments(source: str) -> list[str]:
    tokens = pytokenize.generate_tokens(io.StringIO(source).readline)
    return [token.string for token in tokens if token.type == pytokenize.COMMENT]


def _source_string(lines: list[str], start: tuple[int, int], end: tuple[int, int]) -> _Py:
    """An f-string (or t-string) as one token, as typed: Python 3.12 splits it into parts."""
    (row, col), (end_row, end_col) = start, end
    if row == end_row:
        text = lines[row - 1][col:end_col]
    else:
        text = "\n".join(
            [lines[row - 1][col:], *lines[row : end_row - 1], lines[end_row - 1][:end_col]]
        )
    return _Py("STRING", text, row, col, end_col)


def _python_lines(source: str) -> list[tuple[int, int, list[_Py], str | None]]:
    """Each logical line: its first and last row, its tokens (an f-string as one) and the
    comment at its end, with the indent depth from INDENT and DEDENT."""
    lines = source.splitlines()
    out: list[tuple[int, int, list[_Py], str | None]] = []
    tokens: list[_Py] = []
    comment: str | None = None
    first = 0
    string_from: tuple[int, int] | None = None
    nesting = 0
    for token in pytokenize.generate_tokens(io.StringIO(source).readline):
        kind = token.type
        if kind in _STRING_STARTS:
            nesting += 1
            if nesting == 1:
                string_from = token.start
            continue
        if nesting:
            if kind in _STRING_ENDS:
                nesting -= 1
                if nesting == 0 and string_from is not None:
                    first = first or string_from[0]
                    tokens.append(_source_string(lines, string_from, token.end))
            continue
        if kind in {pytokenize.NAME, pytokenize.NUMBER, pytokenize.STRING, pytokenize.OP}:
            first = first or token.start[0]
            name = pytokenize.tok_name[kind]
            tokens.append(_Py(name, token.string, token.start[0], token.start[1], token.end[1]))
        elif kind == pytokenize.COMMENT:
            if tokens:
                comment = token.string
            else:
                out.append((token.start[0], token.start[0], [], token.string))
        elif kind == pytokenize.NEWLINE:
            out.append((first, token.start[0], tokens, comment))
            tokens, comment, first = [], None, 0
    return out


def _py_gap(before: _Py | None, a: _Py, b: _Py, inside: str) -> int:  # noqa: PLR0911
    """The spaces between Python tokens `a` and `b`; `inside` is the innermost open bracket."""
    if b.text in _PY_CLOSE | {",", ";", ".", ":"} or a.text == "." or a.text in _PY_OPEN:
        return 0
    if a.text in {",", ";"}:
        return 1
    if a.text == ":":
        return 0 if inside == "[" else 1  # a slice, or a block or dict
    if b.text in {"(", "["}:  # a call or an index hugs what it applies to
        callable_ = a.kind in {"NAME", "STRING"} and not keyword.iskeyword(a.text)
        return 0 if callable_ or a.text in _PY_CLOSE else 1
    if "**" in (a.text, b.text):
        return 0
    if "=" in (a.text, b.text):
        return 0 if inside == "(" else 1  # a keyword argument or a default
    if a.kind == "OP" and a.text in {"-", "+", "~", "*"} and _starts_operand(before):
        return 0  # a sign, or *args
    if a.text == "@" and before is None:
        return 0  # a decorator
    return 1


def _starts_operand(before: _Py | None) -> bool:
    """Whether an operator after `before` is a sign (unary), not between two operands."""
    if before is None:
        return True
    if before.kind == "OP":
        return before.text not in _PY_CLOSE
    return before.kind == "NAME" and keyword.iskeyword(before.text) and before.text not in {
        "True", "False", "None",
    }  # fmt: skip


def _python_depths(source: str) -> dict[int, int]:
    """Each code row's block depth, from INDENT and DEDENT."""
    depth_by_row: dict[int, int] = {}
    depth = 0
    for token in pytokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == pytokenize.INDENT:
            depth += 1
        elif token.type == pytokenize.DEDENT:
            depth -= 1
        elif token.type not in {pytokenize.NL, pytokenize.COMMENT, pytokenize.NEWLINE}:
            depth_by_row.setdefault(token.start[0], depth)
    return depth_by_row


def _python_code(tokens: list[_Py], comment: str | None, old_line: str) -> tuple[str, bool]:
    """One line's tokens tidied, with its comment two spaces after (PEP 8), or as typed when
    further; and whether the spacing changed."""
    brackets: list[str] = []
    parts = [tokens[0].text]
    changed = False
    if tokens[0].text in _PY_OPEN:
        brackets.append(tokens[0].text)
    typed_gaps = [0, *(b.start - a.end for a, b in itertools.pairwise(tokens))]
    binary = [
        index > 0
        and token.text in _PY_ARITHMETIC
        and not _starts_operand(tokens[index - 1])
        and tokens[index - 1].text not in {",", "("}
        for index, token in enumerate(tokens)
    ]
    power = {index for index, token in enumerate(tokens) if token.text == "**"}
    around = _symmetric(binary, typed_gaps, power)
    for index in range(1, len(tokens)):
        a, b = tokens[index - 1], tokens[index]
        before = tokens[index - 2] if index >= 2 else None  # noqa: PLR2004
        gap = around.get(index, around.get(index - 1, -1))
        if gap < 0:
            gap = _py_gap(before, a, b, brackets[-1] if brackets else "")
        changed = changed or gap != typed_gaps[index]
        parts.append(" " * gap + b.text)
        if b.text in _PY_OPEN:
            brackets.append(b.text)
        elif b.text in _PY_CLOSE and brackets:
            brackets.pop()
    code = "".join(parts)
    if comment is not None:
        typed = len(old_line.rstrip()) - len(comment) - tokens[-1].end
        code += " " * max(2, typed) + comment
        changed = changed or typed < 2  # noqa: PLR2004
    return code, changed


def _tidy_python(source: str, indent: int) -> Formatted:
    lines = source.splitlines()
    result = Formatted("")
    depth_by_row = _python_depths(source)
    verbatim = _string_rows(source)
    logical = _python_lines(source)
    code_rows = sorted(first for first, _, tokens, _ in logical if tokens)
    new_rows: dict[int, list[str]] = {}
    for first, last, tokens, comment in logical:
        old_line = lines[first - 1]
        if not tokens:  # a comment on its own line: as deep as the code after it
            later = [row for row in code_rows if row > first]
            depth = depth_by_row.get(later[0], 0) if later else 0
            code, spaced = comment or "", False
        else:
            depth = depth_by_row.get(first, 0)
            code, spaced = _python_code(tokens, comment, old_line)
        new_indent = " " * (indent * depth)
        if first != last:  # brackets over several lines: indented, the rest kept as typed
            shift = len(new_indent) - (len(old_line) - len(old_line.lstrip()))
            rows = [_indented(old_line, old_line.strip(), new_indent, False, result)]
            for row in range(first + 1, last + 1):
                more = lines[row - 1]
                if row in verbatim:  # inside a string: part of its value
                    rows.append(more)
                    continue
                lead = len(more) - len(more.lstrip())
                rows.append(" " * max(0, lead + shift) + more.strip())
            new_rows[first] = rows
            continue
        new_rows[first] = [_indented(old_line, code, new_indent, spaced, result)]
    rows: list[str | None] = []
    for row in range(1, len(lines) + 1):
        if row in new_rows:
            rows.extend(new_rows[row])
        elif not lines[row - 1].strip() and not _inside(row, logical):
            rows.append(None)
    result.text = _joined(rows, result, most=2)
    return result


def _string_rows(source: str) -> set[int]:
    """The rows a multi-line string goes on to (not the one it starts on)."""
    rows: set[int] = set()
    try:
        tokens = list(pytokenize.generate_tokens(io.StringIO(source).readline))
    except pytokenize.TokenError, SyntaxError:
        return rows
    opened: list[int] = []
    for token in tokens:
        if token.type == pytokenize.STRING:
            rows.update(range(token.start[0] + 1, token.end[0] + 1))
        elif token.type in _STRING_STARTS:
            opened.append(token.start[0])
        elif token.type in _STRING_ENDS and opened:
            rows.update(range(opened.pop() + 1, token.end[0] + 1))
    return rows


def _inside(row: int, logical: list[tuple[int, int, list[_Py], str | None]]) -> bool:
    return any(first < row <= last for first, last, _, _ in logical)
