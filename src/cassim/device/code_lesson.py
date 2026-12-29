"""A lesson's step on a page of pseudocode or Python: whether the page has what the step asks, and
the next key towards it (SDD-17, FR-TUT-003). The key's own name is the device's to give.
"""

from __future__ import annotations

from cassim.device.code_typing import depths, line_away
from cassim.device.lessons import in_order


def code_lines(text: str) -> list[tuple[int, str]]:
    """Each line that is not blank: how many blocks in it is, and its text, whose spaces
    do not count."""
    lines = [line for line in text.splitlines() if line.strip()]
    return [(d, "".join(line.split())) for d, line in zip(depths(lines), lines, strict=True)]


def _starts_line(code: str) -> bool:
    return not code.rpartition("\n")[2].strip(" ")


def _past_space(code: str, at: int) -> int:
    """`at`, or past a space there that `code` can do without (`f, x`; not `return x`)."""
    before, after = code[at - 1 : at], code[at + 1 : at + 2]
    needed = _starts_line(code[:at]) or (before.isalnum() and after.isalnum())
    return at + 1 if code[at : at + 1] == " " and not needed else at


def _along_code(code: str, wanted: str) -> int | None:
    """How far along `wanted` the lines of `code` are, or None when they are not its start."""
    at = 0
    for index, char in enumerate(code):
        if char == wanted[at : at + 1]:
            at += 1
        elif char == wanted[(on := _past_space(wanted, at)) : on + 1]:
            at = on + 1
        elif char != " " or _starts_line(code[:index]):
            return None
    return at


def code_step(code: str, cursor: int, wanted: str) -> int | str:
    """What brings a page of `code` nearer to `wanted`, from where its cursor is: the place in
    `wanted` of the character to type, or the key to press (an arrow, or backspace)."""
    before, after = code[:cursor], code[cursor:]
    at = _along_code(before, wanted)
    if at is None:  # go back to where something is missing, or take out what is wrong
        missing = in_order("".join(code.split()), "".join(wanted.split()))
        return "left" if missing else "del"
    spaced = _past_space(wanted, at)
    if not after or (after[:1] not in (wanted[at : at + 1], wanted[spaced : spaced + 1])):
        return "right" if after and at == len(wanted) else spaced
    below = line_away(code, cursor, 1)
    skips = below < len(code) or "\n" in after
    return "down" if skips and _along_code(code[:below], wanted) is not None else "right"
