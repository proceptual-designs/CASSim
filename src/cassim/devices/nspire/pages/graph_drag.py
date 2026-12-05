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

The keypad does the same (Simon, 2026-12-05; guessed from the device's touchpad, to be checked
in emulator check 6, run 9, part G): with the keypad's pointer on a curve, a click of the centre
key takes hold of it (`grab`), the arrows move the point taken, by the zoom pointer's step, and
the curve follows by the same rule as a mouse drag, drawn as it will be; a click, Enter or the
centre key lets it go as one undo step, and Esc puts it back. The keypad takes a label, a
point or text the same way (`graph_pick` decides what is under the pointer), and a setting in
CASSim's Settings turns curve dragging off (`Graphs.drag_curves`; decision 0034, items 13-16).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from cassim.core import ast
from cassim.core.errors import TIError
from cassim.core.parser import parse_expression
from cassim.devices.nspire.pages import graph_actions, graph_pick
from cassim.devices.nspire.pages.graph_tools import Grab
from cassim.graph.sampling import sample_function
from cassim.graph.scene import Dots, Label, Shape, Stroke

if TYPE_CHECKING:
    from cassim.device.keys import Binding
    from cassim.devices.nspire.pages.graphs import Graphs
    from cassim.graph.sampling import Viewport

VERTEX_REACH = 20.0  # px from a parabola's vertex where a drag translates it (a guess)
_POINTER_STEPS = 160  # an arrow moves a held curve's point 1/160 of the plot, as the zoom pointer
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
    """Any function moved by (dx, dy): x becomes (x-dx), and dy is added (R7-B2).

    Simon (2026-12-05): "repeated transformations need to simplify their function expression,
    otherwise it gets crazy". So the numbers are gathered as they go: an `x-h` or `x+h` already
    there takes the shift into its h (`ln(x-1)` moved 1 right is `ln(x-2)`, not `ln((x-1)-1)`),
    and a number added at the end takes the rise (`x^3+1` moved up 2 is `x^3+3`)."""
    try:
        tree = parse_expression(expression.replace("²", "^2"))
    except TIError, ValueError:
        return None
    shift = round(dx, 2)
    body, rise = tree, 0.0  # a number typed at the end is kept as typed if it does not move
    if round(dy, 2):
        body, k = _plus_k(tree)
        rise = round(k + dy, 2)

    def shifted(h: float) -> ast.Expr:
        return parse_expression(_shifted(round(h, 2)))

    def swap(node: ast.Expr) -> ast.Expr:
        if _is_x(node):
            return shifted(shift) if shift else node
        h = _x_minus(node)
        if h is not None and shift:
            return shifted(h + shift)
        if isinstance(node, ast.Binary):
            return ast.Binary(node.op, swap(node.left), swap(node.right))
        if isinstance(node, ast.Unary):
            return ast.Unary(node.op, swap(node.operand))
        if isinstance(node, ast.Call):
            return ast.Call(node.func, tuple(swap(arg) for arg in node.args))
        return node

    return f"{swap(body)}{_added(rise)}"


type Moved = Sine | Parabola | Line | tuple[float, float]  # a family, or any function's (dx, dy)


def dragged(  # noqa: PLR0913, PLR0917
    graphs: Graphs, expression: str, x0: float, y0: float, x1: float, y1: float
) -> str | None:
    """What a function becomes when its curve is grabbed at screen point (x0, y0) and let go at
    (x1, y1); None when it does not change."""
    moved = _moved(graphs, expression, x0, y0, x1, y1)
    if moved is None:
        return None
    if isinstance(moved, tuple):
        return _translated_text(expression, *moved)
    return moved.text()


def _moved(  # noqa: PLR0913, PLR0917
    graphs: Graphs, expression: str, x0: float, y0: float, x1: float, y1: float
) -> Moved | None:
    """The function's family with its new numbers, or the shift of any other function; None
    when it does not change."""
    (gx0, gy0), (gx1, gy1) = _graph_point(graphs, x0, y0), _graph_point(graphs, x1, y1)
    found = family(expression)
    if isinstance(found, Sine):
        if not _stretched(graphs, found, x0, y0):  # nearer a zero: a translation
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
        return None if moved == found else moved
    if isinstance(found, Parabola):
        if not _stretched(graphs, found, x0, y0):
            moved = Parabola(found.a, round(found.h + gx1 - gx0, 2), round(found.k + gy1 - gy0, 2))
        else:  # up and down about the vertex, through the pointer
            span = (gx1 - found.h) ** 2
            a = round((gy1 - found.k) / span, 2) if span > 0 else found.a
            moved = Parabola(a or found.a, found.h, found.k)
        return None if moved == found else moved
    if isinstance(found, Line):
        moved = Line(found.m, round(found.c - found.m * (gx1 - gx0) + gy1 - gy0, 2))
        return None if moved == found else moved
    if abs(gx1 - gx0) < 0.005 and abs(gy1 - gy0) < 0.005:  # noqa: PLR2004
        return None
    return gx1 - gx0, gy1 - gy0


def _stretched(graphs: Graphs, found: Sine | Parabola | Line | None, x: float, y: float) -> bool:
    """A drag that grabs this curve at screen point (x, y) stretches it (a sine near a maximum
    or minimum, a parabola on its arm); any other translates it."""
    if isinstance(found, Sine):
        gx, _ = _graph_point(graphs, x, y)
        return abs(math.sin(found.b * (gx - found.h))) >= math.sqrt(0.5)
    if isinstance(found, Parabola):
        vx, vy = graphs.window.to_screen(found.h, found.k, *graphs.viewport_size)
        return math.hypot(x - vx, y - vy) > VERTEX_REACH
    return False


def stretches(graphs: Graphs, index: int, x: float, y: float) -> bool:
    """Whether grabbing curve `index` at screen point (x, y) would stretch it: the pointer then
    shows a diagonal arrow, as the device's does (R8-B3), and a four-way one for a move."""
    if not 0 <= index < len(graphs.functions):
        return False
    return _stretched(graphs, family(graphs.functions[index].expression), x, y)


def _moved_function(function: Callable[[float], float], moved: Moved) -> Callable[[float], float]:
    """The moved curve as a function, worked out here (no engine): drawn while a curve is held."""
    match moved:
        case Sine(a, b, h, k):
            return lambda x: a * math.sin(b * (x - h)) + k
        case Parabola(a, h, k):
            return lambda x: a * (x - h) ** 2 + k
        case Line(m, c):
            return lambda x: m * x + c
        case (dx, dy):
            shift, rise = round(dx, 2), round(dy, 2)
            return lambda x: function(x - shift) + rise


def drag_curve(
    graphs: Graphs, index: int, start: tuple[float, float], end: tuple[float, float]
) -> None:
    """Rewrite function `index` for a drag of its curve from screen point `start` to `end`."""
    if not graphs.drag_curves or not 0 <= index < len(graphs.functions):
        return  # dragging graphs is off (CASSim's Settings)
    entry = graphs.functions[index]
    if not entry.expression:
        return
    text = dragged(graphs, entry.expression, *start, *end)
    if text is not None:
        graphs.remember()
        graphs.submit(index, text)


# ---- the keypad's pointer and arrows ----------------------------------------------------------


def grab(graphs: Graphs, x: float, y: float) -> bool:
    """A click by the keypad's pointer at screen point (x, y) with no tool on: it takes hold of
    what `graph_pick` finds there (a curve, while dragging graphs is on; a point's label, a
    point, text or a curve's label); while one is held it lets it go. False when there is
    nothing to take."""
    state = graphs.tools
    if state.grab is not None:
        drop(graphs)
        return True
    kinds = graph_pick.drag_kinds(graphs, touch=False)
    target = graph_pick.drag_target(graphs, x, y, graph_pick.KEYPAD, kinds)
    if target is None:
        return False
    if target.kind != graph_pick.CURVE:
        state.grab = Grab(-1, target.anchor, target.anchor, (target.kind, target.which))
        return True
    index = int(target.which)
    if not graphs.functions[index].expression:
        return False
    state.grab = Grab(index, (x, y), (x, y))
    return True


def drop(graphs: Graphs) -> None:
    """Let what is held go: a curve's function is rewritten, as one undo step (a point, a
    label or text has already moved, step by step, in one undo step)."""
    held, graphs.tools.grab = graphs.tools.grab, None
    if held is not None and held.target is None and held.at != held.start:
        drag_curve(graphs, held.index, held.start, held.at)


def move_object(graphs: Graphs, target: tuple[str, str], x: float, y: float) -> None:
    """Put a point, a point's label, text or a curve's label (`graph_pick` kind, which) with
    its anchor at screen point (x, y)."""
    kind, which = target
    if kind == graph_pick.POINT:
        graph_actions.move_point(graphs, int(which), x)
    elif kind == graph_pick.POINT_LABEL:
        graph_actions.move_point_label(graphs, int(which), x, y)
    elif kind == graph_pick.TEXT:
        graph_actions.move_text(graphs, int(which), x, y)
    elif kind == graph_pick.LABEL:
        graph_actions.place_label(graphs, which, x, y)


def key(graphs: Graphs, binding: Binding) -> bool:
    """A key while something is held: the arrows move it, Enter or the centre key lets it go,
    Esc puts it back. Every other key waits until it is let go. False when nothing is held."""
    state = graphs.tools
    held = state.grab
    if held is None:
        return False
    action = binding.action
    width, height = graphs.viewport_size
    step = width / _POINTER_STEPS
    moves = {"left": (-step, 0.0), "right": (step, 0.0), "up": (0.0, -step), "down": (0.0, step)}
    if action in moves:
        dx, dy = moves[action]
        x, y = held.at
        held.at = (min(max(x + dx, 0.0), width), min(max(y + dy, 0.0), height))
        if held.target is not None:
            if not held.moved:
                graphs.remember()  # the whole move is one undo step
                held.moved = True
            move_object(graphs, held.target, *held.at)
    elif action in ("enter", "select"):
        drop(graphs)
    elif action == "escape":
        state.grab = None
        if held.target is not None and held.moved:
            graphs.take_back()
    return True


def held_index(graphs: Graphs) -> int | None:
    """The function whose curve is held, if one is."""
    held = graphs.tools.grab
    return held.index if held is not None and 0 <= held.index < len(graphs.functions) else None


def grab_shapes(
    graphs: Graphs, viewport: Viewport, colour: Callable[[str], str]
) -> tuple[Shape, ...]:
    """While a curve is held: the curve where it will go, the point held, and the new function
    at the lower left (the old curve is drawn grey by the page)."""
    held = graphs.tools.grab
    if held is not None and held.target is not None:
        return (Dots((held.at,), "ink", 7),)  # the thing itself is drawn where it now is
    if held is None or not 0 <= held.index < len(graphs.functions):
        return ()
    entry = graphs.functions[held.index]
    found: list[Shape] = []
    moved = _moved(graphs, entry.expression, *held.start, *held.at)
    if moved is not None and entry.compiled is not None:
        weight = (graphs.attributes.get(entry.name) or graph_actions.Attributes()).weight
        stroke = Stroke(colour(entry.name), graph_actions.WEIGHT_PIXELS[weight])
        function = _moved_function(entry.compiled, moved)
        found.extend(sample_function(function, viewport, stroke=stroke))
    found.append(Dots((held.at,), "ink", 7))
    text = dragged(graphs, entry.expression, *held.start, *held.at) or entry.expression
    found.append(Label(4, viewport.height - 18 * graphs.text_scale, f"{entry.name}(x)={text}", 12))
    return tuple(found)
