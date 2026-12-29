"""Typing a page of pseudocode or Python with a calculator's keys: what the keys put in, the blocks
its menu offers and the spaces a new line starts with (SDD-19 part 4, FR-RUN-011). No Flet, and
nothing of any one calculator's: the page, its menu and its wording are the device's.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from cassim.device.editor import MARK

if TYPE_CHECKING:
    from collections.abc import Iterable

INDENTS = (2, 4)  # the spaces a block may go in by, the usual one first (as in the Code view)
INDENT = INDENTS[0]
_AT_ONCE = 4  # letters typed quickly that a text box may report together
_DEFINE = {"python": ("def", ":"), "pseudocode": ("define", "")}  # before a name, and after it
_PSEUDOCODE_OPENS = frozenset({"define", "if", "else", "elseif", "for", "while", "repeat"})
# What the calculator's keys put in, as Python has it
PYTHON_KEYS = {"√(": "sqrt(", "→": " = ", ":=": " = ", "=": " = ", "ⅈ": "1j"}
# and in place of these signs in what any key puts in: `10^`, `ⅇ^`
_PYTHON_SIGNS = str.maketrans(
    {"^": "**", "≤": "<=", "≥": ">=", "≠": "!=", "π": "pi", "ⅇ": "e", "ᴇ": "e", "·": "*"}
)
# A sign that = after it makes one sign with: `==`, `<=`, `+=`
_WITH_EQUALS = re.compile(r"(?<![=<>!]) *(//|\*\*|[=<>!+\-*/%]) *$")
# A menu's blocks: a label, and the text with `MARK` where the cursor goes and a tab for each
# step in
BLOCKS = {
    "python": (
        ("Function", f"def {MARK}():\n\treturn "),
        ("If", f"if {MARK}:\n\t"),
        ("If and else", f"if {MARK}:\n\t\nelse:\n\t"),
        ("For each number", f"for k in range({MARK}):\n\t"),
        ("While", f"while {MARK}:\n\t"),
        ("Print", f"print({MARK})"),
        ("Input", f"{MARK} = float(input())"),
        ("Wait for a key", f"{MARK} = getKey(1)"),
        ("Return", f"return {MARK}"),
    ),
    "pseudocode": (
        ("Function", f"define {MARK}()\n\treturn "),
        ("If", f"if {MARK} then\n\t\nend if"),
        ("If and else", f"if {MARK} then\n\t\nelse\n\t\nend if"),
        ("For each number", f"for k from 1 to {MARK}\n\t\nend for"),
        ("While", f"while {MARK} do\n\t\nend while"),
        ("Print", f"print {MARK}"),
        ("Input", f"input {MARK}"),
        ("Wait for a key", f"{MARK} ← getKey(1)"),
        ("Return", f"return {MARK}"),
    ),
}


def new_function(language: str, name: str, indent: int = INDENT) -> tuple[str, int]:
    """An empty function, and the place between its brackets."""
    word, end = _DEFINE[language]
    head = f"{word} {name}("
    return f"{head}){end}\n{' ' * indent}return ", len(head)


def key_text(language: str, key: str, before: str) -> tuple[int, str]:
    """What a key that puts in `key` puts in here, after `before`, and how many characters of
    that it takes out first: `=` after `x = ` makes `x == `."""
    if language != "python":
        return 0, key
    joined = _WITH_EQUALS.search(before) if key == "=" else None
    if joined is not None:
        return len(before) - joined.start(), f" {joined[1]}= "
    if key.startswith("ln("):  # Python's log is the calculator's ln
        key = key.replace("ln(", "log(", 1)
    return 0, PYTHON_KEYS.get(key, key.translate(_PYTHON_SIGNS))


def set_in(block: str, before: str, indent: int = INDENT) -> str:
    """`block` with its lines as far in as the line it is put on, which `before` ends with."""
    block = block.replace("\t", " " * indent)
    line = before.rpartition("\n")[2]
    return block.replace("\n", "\n" + line[: len(line) - len(line.lstrip(" "))])


def next_indent(line: str, language: str, indent: int = INDENT) -> str:
    """The spaces a new line after `line` starts with: further in after one that opens a block."""
    here = line[: len(line) - len(line.lstrip(" "))]
    code = line.strip()
    if language == "python":
        opens = code.endswith(":")
    else:
        opens = code.split(" ")[0].casefold() in _PSEUDOCODE_OPENS and "return" not in code
    return here + " " * indent if opens else here


def new_line(before: str, now: str) -> int | None:
    """The line (from 0) that Enter has just started, when that is what was typed: with a letter
    or two after it, if they came as fast. None for anything else, such as text pasted in."""
    more = len(now) - len(before)
    if not 0 < more <= _AT_ONCE:
        return None
    pairs = zip(before, now, strict=False)
    at = next((n for n, (old, new) in enumerate(pairs) if old != new), len(before))
    typed = now[at : at + more]
    if now[at + more :] != before[at:] or typed.count("\n") != 1:
        return None
    at += typed.index("\n")
    while at and now[at - 1] == "\n":  # among new lines, any of them could be the one
        at -= 1
    return now.count("\n", 0, at) + 1


def indented(
    text: str, lines: Iterable[int], cursor: int, language: str, indent: int = INDENT
) -> tuple[str, int]:
    """`text` with the spaces that the new `lines` (from 0) still lack, and the cursor with them."""
    found = text.split("\n")
    for number in sorted(lines):
        if not 0 < number < len(found) or found[number].startswith(" "):
            continue
        spaces = next_indent(found[number - 1], language, indent)
        if cursor >= sum(len(line) + 1 for line in found[:number]):
            cursor += len(spaces)
        found[number] = spaces + found[number]
    return "\n".join(found), cursor


def depths(lines: Iterable[str]) -> list[int]:
    """How many blocks in each line is, however many spaces a step is."""
    steps, found = [0], []
    for line in lines:
        here = len(line) - len(line.lstrip(" "))
        while steps[-1] > here:
            steps.pop()
        if here > steps[-1]:
            steps.append(here)
        found.append(len(steps) - 1)
    return found


def reindented(text: str, indent: int) -> str:
    """`text` with `indent` spaces for each block a line is in."""
    lines = text.split("\n")
    pairs = zip(lines, depths(lines), strict=True)
    return "\n".join(" " * (indent * depth) + line.lstrip(" ") for line, depth in pairs)


def line_away(text: str, at: int, step: int) -> int:
    """The place in the line `step` below that of `at`, as far along it; where there is no such
    line, the start or the end of the text."""
    lines = text.split("\n")
    before = text[:at].split("\n")
    number = len(before) - 1 + step
    if number < 0:
        return 0
    if number >= len(lines):
        return len(text)
    return sum(len(line) + 1 for line in lines[:number]) + min(len(before[-1]), len(lines[number]))
