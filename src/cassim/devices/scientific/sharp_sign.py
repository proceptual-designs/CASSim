"""The Sharp EL-531's +/− key: it changes the sign of the number being typed (emulator check 5,
V4 and W): `3 +/−` is −3, pressed again 3; `6 × 3 +/− =` is −18; `+/− 2 x² =` is (−2)² = 4. The
line shows the number in brackets, `(-3)`, as the EL-531 does once = is pressed.

Pure Python: no Flet.
"""

from __future__ import annotations

from cassim.devices.scientific.editor import Editor, Item, Tok

NUMBER = frozenset("0123456789.")


def _id(seq: list[Item], index: int) -> str:
    item = seq[index] if 0 <= index < len(seq) else None
    return item.id if isinstance(item, Tok) else ""


def _number_start(seq: list[Item], end: int) -> int:
    """Where the run of digits that ends just before `end` starts (`end` when there is none)."""
    start = end
    while start > 0 and _id(seq, start - 1) in NUMBER:
        start -= 1
    return start


def toggle(editor: Editor) -> None:
    """+/− at the cursor: unwrap a signed number the cursor is in or just after; sign the
    number just before the cursor; or start a signed number, `(-▮)`, for the digits to come."""
    seq = editor.seq
    pos = editor.pos
    # just after "( neg digits )": take the sign off
    if _id(seq, pos - 1) == ")":
        start = _number_start(seq, pos - 1)
        if _id(seq, start - 1) == "neg" and _id(seq, start - 2) == "(":
            del seq[pos - 1]
            del seq[start - 2 : start]
            editor.pos = pos - 3
            return
    # inside "( neg digits ▮ )": take the sign off, the cursor after the digits
    if _id(seq, pos) == ")":
        start = _number_start(seq, pos)
        if _id(seq, start - 1) == "neg" and _id(seq, start - 2) == "(":
            del seq[pos]
            del seq[start - 2 : start]
            editor.pos = pos - 2
            return
    start = _number_start(seq, pos)
    if start < pos:  # digits just before the cursor: sign them
        seq.insert(pos, Tok(")"))
        seq[start:start] = [Tok("("), Tok("neg")]
        editor.pos = pos + 3
        return
    seq[pos:pos] = [Tok("("), Tok("neg"), Tok(")")]  # a signed number to come
    editor.pos = pos + 2


def finish(editor: Editor) -> None:
    """A key that is not a digit ends the signed number: the cursor leaves its bracket, so
    `+/− 2 x²` is (−2)², as on the EL-531 (emulator check 5, W5)."""
    seq = editor.seq
    pos = editor.pos
    if _id(seq, pos) == ")":
        start = _number_start(seq, pos)
        if _id(seq, start - 1) == "neg" and _id(seq, start - 2) == "(":
            if start == pos:  # no digits: a plain minus sign, `+/− π` is −π (review)
                seq[pos - 2 : pos + 1] = [Tok("neg")]
                editor.pos = pos - 1
            else:
                editor.pos = pos + 1


def delete(editor: Editor) -> bool:
    """DEL at a signed number: just after it, its last digit goes (the bracket with the last
    one); just after its sign, the sign and the bracket go and the digits stay. False when the
    cursor is at neither, for the editor's own DEL (review: no `)` is left on its own)."""
    seq = editor.seq
    pos = editor.pos
    if _id(seq, pos - 1) == ")":
        start = _number_start(seq, pos - 1)
        if _id(seq, start - 1) == "neg" and _id(seq, start - 2) == "(":
            if start < pos - 1:
                del seq[pos - 2]
                editor.pos = pos - 2
            else:
                del seq[start - 2 : pos]
                editor.pos = start - 2
            return True
    if _id(seq, pos - 1) == "neg" and _id(seq, pos - 2) == "(":
        end = pos
        while _id(seq, end) in NUMBER:
            end += 1
        if _id(seq, end) == ")":
            del seq[end]
            del seq[pos - 2 : pos]
            editor.pos = pos - 2
            return True
    return False
