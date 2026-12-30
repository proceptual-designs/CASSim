"""TI grammar tokenizer.

Alternative spellings are folded to one canonical form here (`<=` to `≤`, `@>` to `▶`), so the
parser sees each symbol in one form only. Text is otherwise kept as typed. The spellings are the
dialect's (`core.syntax.Syntax`); a line is read with the Nspire's unless another is named.

Three symbols look alike in ASCII but differ on the calculator, so canonical text is Unicode:
`e` is an ordinary variable, `ⅇ` is Euler's constant, and `ᴇ` is the exponent marker in `1.5ᴇ3`.
A plain `E` is also just a variable. The `@` spellings are TI's own (CAS guide 3.2, pp. 164-165).
"""

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum, auto

from cassim.core.dialect import default_dialect
from cassim.core.errors import MISSING_QUOTE, SYNTAX, TISyntaxError
from cassim.core.syntax import Syntax


class Kind(Enum):
    NUMBER = auto()
    DMS = auto()
    STRING = auto()
    NAME = auto()
    OP = auto()
    EOF = auto()


@dataclass(frozen=True, slots=True)
class Token:
    kind: Kind
    text: str
    pos: int
    space_before: bool = False


def _is_name_start(ch: str, syntax: Syntax) -> bool:
    return ch == "_" or (ch.isalpha() and ch not in syntax.not_name_chars)


def _is_name_char(ch: str, prev: str, dotted: bool, syntax: Syntax) -> bool:
    category = unicodedata.category(ch)
    if ch == "_" or category == "Mn":  # Mn: combining marks, as in stat.x̄
        return True
    if ch in syntax.not_name_chars:
        return False
    if category == "No":  # ² and ₁: stat.r² and χ²Cdf are names, x² is not
        return dotted or prev == "χ"
    return ch.isalnum()


_TEMPERATURE = re.compile("_(?:°|@d)[CFKR](?![0-9A-Za-z_])")


def _name_end(src: str, start: int, syntax: Syntax) -> int:
    """Return the end of the name at `start`, including `lib\\fn` and `stat.x` parts."""
    if syntax.units and (temperature := _TEMPERATURE.match(src, start)):
        return temperature.end()
    i = start + 1
    dotted = False
    while i < len(src):
        if _is_name_char(src[i], src[i - 1], dotted, syntax):
            i += 1
        elif src[i] in "\\." and i + 1 < len(src) and _is_name_start(src[i + 1], syntax):
            dotted = dotted or src[i] == "."
            i += 2
        else:
            break
    return i


def _escaped_string(src: str, start: int, space: bool) -> tuple[Token, int]:
    """A string in which `\\"` is a quote mark and `\\\\` a backslash."""
    found, i = "", start + 1
    while i < len(src) and src[i] != '"':
        i += src[i] == "\\" and src[i + 1 : i + 2] in ('"', "\\")
        found += src[i]
        i += 1
    if i >= len(src):
        raise TISyntaxError(MISSING_QUOTE, start)
    return Token(Kind.STRING, found, start, space), i + 1


def _scan_string(src: str, start: int, space: bool) -> tuple[Token, int]:
    end = src.find('"', start + 1)
    if end < 0:
        raise TISyntaxError(MISSING_QUOTE, start)
    return Token(Kind.STRING, src[start + 1 : end], start, space), end + 1


def _scan_name(src: str, start: int, space: bool, syntax: Syntax) -> tuple[Token, int]:
    end = _name_end(src, start, syntax)
    text = src[start:end]
    if text.startswith("_@d"):  # `_@dC` typed for `_°C`
        text = "_°" + text[3:]
    text = syntax.letter_names.get(text.casefold(), text)
    kind = Kind.OP if text.casefold() in syntax.word_operators else Kind.NAME
    if kind is Kind.NAME and syntax.primed_names:
        while end < len(src) and src[end] == "'":
            end += 1
        text = src[start:end]
    return Token(kind, text.casefold() if kind is Kind.OP else text, start, space), end


type _Read = Callable[[Syntax, re.Match[str]], str]

# Tokens with a fixed shape, in priority order: the syntax's pattern, the kind of token, and the
# way to read its match.
_FIXED_TOKENS: tuple[tuple[str, Kind, _Read], ...] = (
    ("dms", Kind.DMS, lambda _s, m: m.group().replace("@d", "°")),
    ("number", Kind.NUMBER, lambda _s, m: m.group().replace("@E", "ᴇ")),
    ("inverse_name", Kind.NAME, lambda _s, m: m.group()),
    ("caret_inverse", Kind.NAME, lambda _s, m: f"{m.group(1)}{m.group(2)}⁻¹".lower()),
    ("arrow_name", Kind.NAME, lambda _s, m: f"{m.group(1)}▶{m.group(2)}"),
    ("postfix_at", Kind.OP, lambda s, m: s.postfix_at[m.group(1)]),
    ("operator", Kind.OP, lambda s, m: s.operators[m.group()]),
    ("at_constant", Kind.NAME, lambda s, m: s.at_constants[m.group(1)]),
    ("at_name", Kind.NAME, lambda _s, m: m.group()),
)


def _scan_fixed(src: str, i: int, space: bool, syntax: Syntax) -> tuple[Token, int] | None:
    for pattern, kind, read in _FIXED_TOKENS:
        if m := syntax.pattern(pattern).match(src, i):
            return Token(kind, read(syntax, m), i, space), m.end()
    return None


def _scan(src: str, i: int, space: bool, syntax: Syntax) -> tuple[Token, int]:
    ch = src[i]
    if ch == '"':
        read = _escaped_string if syntax.string_escapes else _scan_string
        return read(src, i, space)
    found = _scan_fixed(src, i, space, syntax)
    if found:
        return found
    if ch in syntax.one_char_names:
        return Token(Kind.NAME, ch, i, space), i + 1
    if _is_name_start(ch, syntax):
        return _scan_name(src, i, space, syntax)
    raise TISyntaxError(SYNTAX, i)


_BLOCK = re.compile(r"=\s*Prgm\b", re.IGNORECASE)  # a definition's body is a program


def tokenize(src: str, syntax: Syntax | None = None) -> list[Token]:
    """Split an entry line into tokens, ending with an EOF token. `syntax` is the default
    dialect's unless named."""
    syntax = syntax if syntax is not None else default_dialect().syntax
    tokens: list[Token] = []
    i = 0
    space = False
    form = syntax.form
    lines = syntax.programs and (not form.only_in_blocks or _BLOCK.search(src) is not None)
    while i < len(src):
        if lines and src[i] == "\n":  # a program's lines (FR-PROG-001)
            tokens.append(Token(Kind.OP, ":", i, space))
        # a remark, to the end of its line; the `'` of `y'` or of `5°3'` is read with its token
        if lines and src[i] == form.remark:
            if form.lines_apart and not (tokens and tokens[-1].text == ":"):
                raise TISyntaxError(SYNTAX, i, hint="put the remark on a line of its own")
            i = end if (end := src.find("\n", i)) >= 0 else len(src)
            continue
        if src[i].isspace():
            i += 1
            space = True
            continue
        start = i
        token, i = _scan(src, i, space, syntax)
        if lines and form.store and token.text == "→" and src[start:i] != form.store:
            raise TISyntaxError(SYNTAX, start, hint=f"store with {form.store}")
        tokens.append(token)
        space = False
    tokens.append(Token(Kind.EOF, "", len(src), space))
    return tokens
