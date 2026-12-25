"""Graph & Table's Dynamic Graph: a slider for each letter in the graphs (FR-GRAPH-005).

As the ClassPad does it (check 6, AV10): ◆ ▸ Dynamic Graph asks nothing. Every letter but the
line's own variable gets a bar from -10 to 10 and starts at 1, whatever it held before, and the
graphs follow it; ◀ and ▶ move it by 1, as do the knob and a tap on the track. ✕ takes the bars
away and leaves the graphs, and the letters keep their values. Nothing here imports Flet or
SymPy.
"""

from __future__ import annotations

import math
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass

from cassim.core.ast import Call, Name, Node
from cassim.core.builtin_names import is_builtin
from cassim.core.errors import TIError
from cassim.devices.classpad.dialect import CLASSPAD

LOW, HIGH, STEP, START = -10.0, 10.0, 1.0, 1.0
TITLE = "Dynamic Graph"
NONE_FOUND = "Put a letter in a graph first, such as y1: a·x+b."  # CASSim's words
_NOT_LETTERS = frozenset({"x", "y", "t", "θ", "π", "pi", "ⅇ", "ⅈ", "∞", "infinity", "ans"})


@dataclass
class Slider:
    """One letter's bar."""

    name: str
    value: float = START

    @property
    def text(self) -> str:
        return f"{self.value:g}"

    def to(self, value: float) -> bool:
        """Move to the nearest step in the range; whether that is a change."""
        value = min(max(LOW + round((value - LOW) / STEP) * STEP, LOW), HIGH)
        changed = value != self.value
        self.value = value
        return changed


def letters(expression: str, *, every: bool = False) -> list[str]:
    """The names a line's sliders would set, in the order typed; none if it does not read.
    With `every`, x, y and t too (NumSolve's)."""
    skipped = _NOT_LETTERS - {"x", "y", "t"} if every else _NOT_LETTERS
    try:
        tree = CLASSPAD.parse(expression)
    except TIError, RecursionError:
        return []
    found: dict[str, None] = {}
    for node in _nodes(tree):
        if isinstance(node, Name) and node.text not in skipped and not is_builtin(node.text):
            found[node.text] = None
    return list(found)


def called_letters(expression: str) -> list[str]:
    """The single letters an expression uses as functions: the x of `2x(x+1)`, which is read as
    a function and not a product (decision 0007)."""
    try:
        tree = CLASSPAD.parse(expression)
    except TIError, RecursionError:
        return []
    names = [node.func for node in _nodes(tree) if isinstance(node, Call)]
    return [name for name in dict.fromkeys(names) if len(name) == 1 and name.isalpha()]


def followers(lines: Mapping[str, Sequence[str]], changed: Collection[str]) -> list[str]:
    """The lines (a name, and its expressions) that use a changed name, or a line that does:
    each after those it uses, so that each is worked out from new ones."""
    uses = {name: {used for text in texts for used in _used(text)} for name, texts in lines.items()}
    found = {name for name, used in uses.items() if used & set(changed)}
    while more := {name for name, used in uses.items() if name not in found and used & found}:
        found |= more
    waiting, order = [name for name in lines if name in found], list[str]()
    while waiting:
        ready = (n for n in waiting if not uses[n] & (set(waiting) - {n}))
        order.append(next(ready, waiting[0]))  # in a loop of lines, any will do
        waiting.remove(order[-1])
    return order


def _used(expression: str) -> set[str]:
    """Every name in an expression, a function's too."""
    try:
        nodes = _nodes(CLASSPAD.parse(expression))
    except TIError, RecursionError:
        return set()
    names = {node.text for node in nodes if isinstance(node, Name)}
    return names | {node.func for node in nodes if isinstance(node, Call)}


def sliders(expressions: Iterable[str]) -> list[Slider]:
    """A slider for each letter of these lines."""
    names = dict.fromkeys(name for text in expressions for name in letters(text))
    return [Slider(name) for name in names]


def _nodes(node: object) -> list[Node]:
    """Every node in a tree, parents first, left to right."""
    if isinstance(node, tuple | list):
        return [found for item in node for found in _nodes(item)]
    if not isinstance(node, Node):
        return []
    parts = getattr(node, "__dataclass_fields__", {})
    return [node, *(found for part in parts for found in _nodes(getattr(node, part)))]


def dump(shown: Iterable[Slider]) -> list[list[object]]:
    """The bars for a document: each name and value."""
    return [[slider.name, slider.value] for slider in shown]


def load(saved: object) -> list[Slider]:
    """The bars a document holds; what is not one is left out."""
    found: list[Slider] = []
    for item in saved if isinstance(saved, list) else []:
        if not (isinstance(item, list) and len(item) == 2):  # noqa: PLR2004 (a name, a value)
            continue
        name, value = item
        number = isinstance(value, int | float) and not isinstance(value, bool)
        if not (isinstance(name, str) and letters(name) == [name] and number):
            continue
        if math.isfinite(value) and all(slider.name != name for slider in found):
            slider = Slider(name)
            slider.to(float(value))
            found.append(slider)
    return found
