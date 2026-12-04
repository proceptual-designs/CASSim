"""Dragging a curve on a Graphs page rewrites its function (FR-GRAPH-008), without Flet.

From emulator check 6, run 8 (R8-B3): a drag that grabs a sine at a zero, or a parabola at its
vertex, translates it, `2·sin(x)` to `2·sin(x-0.73)+0.4` and `x²` to `(x-2.01)²-1.2`. A drag that
grabs a sine near a maximum or minimum, or a parabola on its arm, stretches it so the grabbed
point follows the pointer: `2·sin(x)` to `1.7·sin(1.13·x)` (both ways, about the sine's centre
line and its zero) and `(x-2.01)²-1.2` to `1.71·(x-2.01)²-1.2` (up and down, about the vertex).
Any other function is translated, as run 7 saw (R7-B2). The new numbers are rounded to two
decimal places, with trailing zeros dropped, and those rounded values are what is stored.

Guessed, not seen on the device (decision 0034, item 9): where translating ends and stretching
begins. A sine translates when the grabbed x is nearer a zero than a maximum or minimum, and a
parabola when the grab is within `VERTEX_REACH` pixels of its vertex. The device moves the curve
while the pointer moves; CASSim rewrites it once, when the drag ends, and only with a mouse: on
a touch screen a drag that starts on a curve still moves the plane (Simon, 2026-11-29).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

from cassim.core import ast
from cassim.core.errors import TIError
from cassim.core.parser import parse_expression

if TYPE_CHECKING:
    from cassim.devices.nspire.pages.graphs import Graphs

VERTEX_REACH = 20.0  # px from a parabola's vertex where a drag translates it (a guess)
_MINUS = ("-", "−")


def shown(value: float) -> str:
    """A dragged coefficient: two decimal places, trailing zeros dropped (R8-B3: 0.4, 6.82)."""
    text = f"{round(value, 2):.2f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


@dataclass(frozen=True)
class Sine:
    """`a·sin(b·(x-h))+k`."""

    a: float
    b: float
    h: float
    k: float

    def text(self) -> str:
        inner = _shifted(self.h)
        if self.b != 1:
            inner = f"{shown(self.b)}*({inner})" if self.h else f"{shown(self.b)}*x"
        front = "" if self.a == 1 else "-" if self.a == -1 else f"{shown(self.a)}*"
        return f"{front}sin({inner}){_added(self.k)}"


@dataclass(frozen=True)
class Parabola:
    """`a·(x-h)²+k`."""

    a: float
    h: float
    k: float

    def text(self) -> str:
        square = f"({_shifted(self.h)})^2" if self.h else "x^2"
        front = "" if self.a == 1 else "-" if self.a == -1 else f"{shown(self.a)}*"
        return f"{front}{square}{_added(self.k)}"


@dataclass(frozen=True)
class Line:
    """`m·x+c`: translated only (a line's own drag was not tried on the device)."""

    m: float
    c: float

    def text(self) -> str:
        front = "" if self.m == 1 else "-" if self.m == -1 else f"{shown(self.m)}*"
        return f"{front}x{_added(self.c)}"


def _shifted(h: float) -> str:
    if not h:
        return "x"
    return f"x-{shown(h)}" if h > 0 else f"x+{shown(-h)}"


def _added(k: float) -> str:
    if not k:
        return ""
    return f"+{shown(k)}" if k > 0 else f"-{shown(-k)}"


# ---- recognising the two families -----------------------------------------------------------


def _number(node: ast.Expr) -> float | None:
    if isinstance(node, ast.Number):
        try:
            return float(node.text.replace("ᴇ", "e").removesuffix("."))
        except ValueError:
            return None
    if isinstance(node, ast.Unary) and node.op in _MINUS:
        value = _number(node.operand)
        return None if value is None else -value
    return None


def _is_x(node: ast.Expr) -> bool:
    return isinstance(node, ast.Name) and node.text == "x"


def _x_minus(node: ast.Expr) -> float | None:
    """h for `x`, `x-h` or `x+h`."""
    if _is_x(node):
        return 0.0
    if isinstance(node, ast.Binary) and node.op in ("+", *_MINUS) and _is_x(node.left):
        value = _number(node.right)
        if value is not None:
            return value if node.op in _MINUS else -value
    return None


def _scaled(node: ast.Expr) -> tuple[float, ast.Expr]:
    """(c, rest) for `c·rest`, `-rest` or `rest`."""
    if isinstance(node, ast.Binary) and node.op in ("*", "·"):
        value = _number(node.left)
        if value is not None:
            return value, node.right
    if isinstance(node, ast.Unary) and node.op in _MINUS:
        factor, rest = _scaled(node.operand)
        return -factor, rest
    return 1.0, node


def _plus_k(node: ast.Expr) -> tuple[ast.Expr, float]:
    if isinstance(node, ast.Binary) and node.op in ("+", *_MINUS):
        value = _number(node.right)
        if value is not None:
            return node.left, value if node.op == "+" else -value
    return node, 0.0


def family(expression: str) -> Sine | Parabola | Line | None:
    """The function as a sine, a parabola or a line in the forms the device writes, if it is
    one."""
    try:
        tree = parse_expression(expression.replace("²", "^2"))
    except TIError, ValueError:
        return None
    body, k = _plus_k(tree)
    a, core = _scaled(body)
    if _is_x(core):
        return Line(a, k) if a else None
    if isinstance(core, ast.Call) and core.func == "sin" and len(core.args) == 1:
        b, inner = _scaled(core.args[0])
        h = _x_minus(inner)
        return None if h is None or b == 0 else Sine(a, b, h, k)
    if isinstance(core, ast.Binary) and core.op == "^" and _number(core.right) == 2:  # noqa: PLR2004
        h = _x_minus(core.left)
        return None if h is None else Parabola(a, h, k)
    return None


# ---- the drag -------------------------------------------------------------------------------


def _graph_point(graphs: Graphs, x: float, y: float) -> tuple[float, float]:
    width, height = graphs.viewport_size
    window = graphs.window
    return (
        window.x_min + x * (window.x_max - window.x_min) / width,
        window.y_max - y * (window.y_max - window.y_min) / height,
    )


def _translated_text(expression: str, dx: float, dy: float) -> str | None:
    """Any function moved by (dx, dy): x becomes (x-dx), and dy is added (R7-B2)."""
    try:
        tree = parse_expression(expression.replace("²", "^2"))
    except TIError, ValueError:
        return None
    shift = round(dx, 2)

    def swap(node: ast.Expr) -> ast.Expr:
        if _is_x(node):
            return parse_expression(f"({_shifted(shift)})") if shift else node
        if isinstance(node, ast.Binary):
            return ast.Binary(node.op, swap(node.left), swap(node.right))
        if isinstance(node, ast.Unary):
            return ast.Unary(node.op, swap(node.operand))
        if isinstance(node, ast.Call):
            return ast.Call(node.func, tuple(swap(arg) for arg in node.args))
        return node

    text = str(swap(tree))
    return f"{text}{_added(round(dy, 2))}" if round(dy, 2) else text


def dragged(  # noqa: PLR0913, PLR0917
    graphs: Graphs, expression: str, x0: float, y0: float, x1: float, y1: float
) -> str | None:
    """What a function becomes when its curve is grabbed at screen point (x0, y0) and let go at
    (x1, y1); None when it does not change."""
    (gx0, gy0), (gx1, gy1) = _graph_point(graphs, x0, y0), _graph_point(graphs, x1, y1)
    found = family(expression)
    if isinstance(found, Sine):
        phase = found.b * (gx0 - found.h)
        if abs(math.sin(phase)) < math.sqrt(0.5):  # nearer a zero: a translation
            moved: Sine | Parabola | Line = Sine(
                found.a, found.b, round(found.h + gx1 - gx0, 2), round(found.k + gy1 - gy0, 2)
            )
        else:  # the grabbed point goes where the pointer is, about the centre line and zero
            a, b = found.a, found.b
            if (gx0 - found.h) * (gx1 - found.h) > 0:
                b = round(found.b * (gx0 - found.h) / (gx1 - found.h), 2)
            if (gy0 - found.k) * (gy1 - found.k) > 0:
                a = round(found.a * (gy1 - found.k) / (gy0 - found.k), 2)
            moved = Sine(a, b or found.b, found.h, found.k)
        return None if moved == found else moved.text()
    if isinstance(found, Parabola):
        vx, vy = graphs.window.to_screen(found.h, found.k, *graphs.viewport_size)
        if math.hypot(x0 - vx, y0 - vy) <= VERTEX_REACH:
            moved = Parabola(found.a, round(found.h + gx1 - gx0, 2), round(found.k + gy1 - gy0, 2))
        else:  # up and down about the vertex, through the pointer
            span = (gx1 - found.h) ** 2
            a = round((gy1 - found.k) / span, 2) if span > 0 else found.a
            moved = Parabola(a or found.a, found.h, found.k)
        return None if moved == found else moved.text()
    if isinstance(found, Line):
        moved = Line(found.m, round(found.c - found.m * (gx1 - gx0) + gy1 - gy0, 2))
        return None if moved == found else moved.text()
    if abs(gx1 - gx0) < 0.005 and abs(gy1 - gy0) < 0.005:  # noqa: PLR2004
        return None
    return _translated_text(expression, gx1 - gx0, gy1 - gy0)


def drag_curve(
    graphs: Graphs, index: int, start: tuple[float, float], end: tuple[float, float]
) -> None:
    """Rewrite function `index` for a drag of its curve from screen point `start` to `end`."""
    if not 0 <= index < len(graphs.functions):
        return
    entry = graphs.functions[index]
    if not entry.expression:
        return
    text = dragged(graphs, entry.expression, *start, *end)
    if text is not None:
        graphs.remember()
        graphs.submit(index, text)
