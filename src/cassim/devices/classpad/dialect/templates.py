"""The ClassPad's line forms for the 2D editor's templates, where they differ from the shared
table (`cassim.device.templates`): `log(base,value)` has the base first, a derivative is
`diff(`, a limit is `lim(` and degrees, minutes and seconds are `dms(`, whose three boxes the
arrows go through. The slots and the drawing are the shared kind's.

Importing this registers them under the dialect's name; `templates.using("classpad")` then
writes and reads these forms.
"""

from __future__ import annotations

from dataclasses import replace

from cassim.core import ast
from cassim.device.templates import SPECS, Call, Kind, Spec, register

NAME = "classpad"  # `ClassPadDialect.name`


def _called(kind: Kind, call: Call) -> Spec:
    """The shared kind, written as and read back from `call`."""
    return replace(SPECS[kind], linear=call.write, call=call)


def _limit(slots: list[str], _cols: int) -> str:
    """`lim(expression,variable,point)`, with 1 or -1 after it for a limit from the right or
    the left (the direction slot holds + or -)."""
    text = slots[2].strip().replace("−", "-")
    direction = "," + {"+": "1", "-": "-1"}.get(text, text) if text else ""
    return f"lim({slots[3]},{slots[0]},{slots[1]}{direction})"


def _matrix(slots: list[str], cols: int) -> str:
    """`[[1,2][3,4]]`: each row in its own brackets."""
    rows = [",".join(slots[i : i + cols]) for i in range(0, len(slots), cols)]
    return "[" + "".join(f"[{row}]" for row in rows) + "]"


def _dms(slots: list[str], _cols: int) -> str:
    """`dms(degrees,minutes,seconds)`: an empty box is 0, and empty ones at the end are left
    out, as the function's own arguments may be."""
    parts = [slot.strip() for slot in slots]
    while len(parts) > 1 and not parts[-1]:
        parts.pop()
    return f"dms({','.join(part or '0' for part in parts)})"


def _piecewise(slots: list[str], cols: int) -> str:
    """Rows of (expression, condition) as nested calls with the condition first: an empty last
    condition is the "otherwise", and with none the last call ends `1/0`, as the ClassPad
    copies it: `piecewise(x<0,x^2,piecewise(x≥0,x,1/0))` (check 2, G9a and K14)."""
    rows = [slots[i : i + cols] for i in range(0, len(slots), cols)]
    text = "1/0"
    if rows and not rows[-1][1].strip():
        text = rows.pop()[0]
    for value, condition in reversed(rows):
        text = f"piecewise({condition},{value},{text})"
    return text


def _solve_system(node: object) -> list[tuple[object, ...]] | None:
    """`solve({a,b},{x,y})` as the `{■` template's slots: the two equations, then the
    variables. The history keeps the brace form, and so does an entry changed in it (check 5
    P23: only Copy gives the line form)."""
    match node:
        case ast.Call(
            func="solve", args=(ast.ListLit(items=(first, second)), ast.ListLit(items=names))
        ) if names:
            return [(first,), (second,), names]
    return None


OWN: dict[Kind, Spec] = {
    Kind.SOLVE_SYSTEM: replace(SPECS[Kind.SOLVE_SYSTEM], read=_solve_system),
    Kind.PIECEWISE: replace(SPECS[Kind.PIECEWISE], linear=_piecewise),
    # the Math1 key's three boxes: the arrows go through them, and it is the dms function
    Kind.DMS: replace(SPECS[Kind.DMS], linear=_dms, call=Call("dms", (0, 1, 2)), walked=True),
    Kind.MATRIX: replace(SPECS[Kind.MATRIX], linear=_matrix),
    # ▶ goes from the base (or the index) to the value: a guess, as for the derivative's boxes
    Kind.LOG: replace(_called(Kind.LOG, Call("log", (0, 1))), walked=True),
    Kind.NTH_ROOT: replace(SPECS[Kind.NTH_ROOT], walked=True),
    Kind.DERIVATIVE2: _called(Kind.DERIVATIVE2, Call("diff", (1, 0, "2"))),
    Kind.DERIVATIVE: _called(Kind.DERIVATIVE, Call("diff", (1, 0))),
    Kind.DERIVATIVE_N: _called(Kind.DERIVATIVE_N, Call("diff", (2, 1, 0))),
    # read back from the three-argument form; one with a direction stays a call
    Kind.LIMIT: replace(SPECS[Kind.LIMIT], linear=_limit, call=Call("lim", (3, 0, 1))),
    # the Advance keyboard's Γ(□) and F□(□)[□]; the Fourier template copies with a fourth
    # argument 1, `fourier(t,x,1,1)` for F_x(t)[1] (check 3, N14: which box is which a guess)
    Kind.GAMMA: _called(Kind.GAMMA, Call("gamma", (0,))),
    Kind.FOURIER: _called(Kind.FOURIER, Call("fourier", (1, 0, 2, "1"))),
}

register(NAME, OWN)
