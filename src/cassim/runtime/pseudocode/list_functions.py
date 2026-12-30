"""Functions that change or choose from a list, count, or make random numbers: Python's names and
meanings (FR-PY-001), and the pseudocode's with the list first: `sort(L)` for `L.sort()`.

A place in a list counts from the settings' `index_base`: 0 in Python, 1 in pseudocode. `slice`,
`list` and `range` are for Python only, which is read into them.
"""

from __future__ import annotations

import math
from functools import cmp_to_key
from typing import TYPE_CHECKING

from cassim.runtime.pseudocode import arith
from cassim.runtime.pseudocode.errors import PseudocodeRuntimeError

if TYPE_CHECKING:
    from cassim.runtime.pseudocode.interp import Interpreter

LONGEST = 100_000  # items of a list made by `list(range(...))`
LARGEST = 1_000  # 1000! has 2,568 digits
IN_PLACE = frozenset({"sort", "insert", "remove", "pop"})  # they change the list they are given
NOT_GIVEN = ""  # an end of a slice that was left out, `L[:3]`


def arity(name: str, args: list[object], low: int, high: int | None = None) -> None:
    high = low if high is None else high
    if not low <= len(args) <= high:
        want = str(low) if low == high else f"{low} to {high}"
        raise PseudocodeRuntimeError(f"{name} takes {want} argument(s), got {len(args)}")


def _list(name: str, value: object) -> list[object]:
    if not isinstance(value, list):
        raise PseudocodeRuntimeError(f"{name} needs a list, not {arith.type_name(value)}")
    return value


def _whole(name: str, value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise PseudocodeRuntimeError(f"{name} needs whole numbers")
    return value


def _order(a: object, b: object) -> int:
    less, more = arith.compare("<", a, b), arith.compare(">", a, b)
    if not (isinstance(less, bool) and isinstance(more, bool)):
        raise PseudocodeRuntimeError("cannot put these in order: a name has no value")
    return more - less


def _in_order(it: Interpreter, name: str, args: list[object]) -> list[object]:
    """Smallest first; in Python `reverse=True` is the largest first."""
    arity(name, args, 1, 2 if it.settings.python else 1)
    items = _list(name, args[0])
    return sorted(items, key=cmp_to_key(_order), reverse=args[1:] == [True])


def _sorted(it: Interpreter, args: list[object]) -> object:
    return _in_order(it, "sorted", args)


def _sort(it: Interpreter, args: list[object]) -> object:
    items = _in_order(it, "sort", args)
    _list("sort", args[0])[:] = items


def _insert(it: Interpreter, args: list[object]) -> object:
    arity("insert", args, 3)
    items, place = _list("insert", args[0]), _whole("insert", args[1]) - it.settings.index_base
    if not it.settings.python and not 0 <= place <= len(items):
        raise PseudocodeRuntimeError(f"cannot insert at {args[1]}: the list has {len(items)} items")
    items.insert(place, args[2])


def _remove(_: Interpreter, args: list[object]) -> object:
    arity("remove", args, 2)
    items = _list("remove", args[0])
    for place, item in enumerate(items):
        if arith.contains(args[1], [item]):
            del items[place]
            return
    raise PseudocodeRuntimeError("remove: that is not in the list")


def _pop(it: Interpreter, args: list[object]) -> object:
    arity("pop", args, 1, 2)
    items = _list("pop", args[0])
    if not items:
        raise PseudocodeRuntimeError("pop: the list is empty")
    if len(args) == 1:
        return items.pop()
    _, place = it.list_slot(items, args[1])
    return items.pop(place)


def _slice(_: Interpreter, args: list[object]) -> object:
    items, *ends = args
    if not isinstance(items, list):
        raise PseudocodeRuntimeError("only a list can have a part taken with [ : ]")
    start, stop, step = (None if e == NOT_GIVEN else _whole("[ : ]", e) for e in ends)
    if step == 0:
        raise PseudocodeRuntimeError("the step of [ : : ] cannot be 0")
    return items[start:stop:step]


def _range(_: Interpreter, args: list[object]) -> object:
    arity("range", args, 1, 3)
    ends = [_whole("range", each) for each in args]
    if len(ends) == 3 and ends[2] == 0:  # noqa: PLR2004
        raise PseudocodeRuntimeError("the step of range cannot be 0")
    found = range(*ends)
    if found and abs(found[-1] - found[0]) // abs(found.step) >= LONGEST:
        raise PseudocodeRuntimeError(f"that list is longer than {LONGEST:,}")
    return list(found)


def _new_list(_: Interpreter, args: list[object]) -> object:
    arity("list", args, 0, 1)
    if args and isinstance(args[0], str):
        return list(args[0])
    return list(_list("list", args[0])) if args else []


def _factorial(_: Interpreter, args: list[object]) -> object:
    arity("factorial", args, 1)
    n = _whole("factorial", args[0])
    if not 0 <= n <= LARGEST:
        raise PseudocodeRuntimeError(f"factorial takes 0 to {LARGEST:,}")
    return math.factorial(n)


def _comb(_: Interpreter, args: list[object]) -> object:
    arity("comb", args, 2)
    n, r = (_whole("comb", each) for each in args)
    if min(n, r) < 0 or n > 10 * LARGEST:
        raise PseudocodeRuntimeError(f"comb takes 0 to {10 * LARGEST:,}")
    return math.comb(n, r)


def _gcd(_: Interpreter, args: list[object]) -> object:
    return math.gcd(*(_whole("gcd", each) for each in args))


def _uniform(it: Interpreter, args: list[object]) -> object:
    arity("uniform", args, 2)
    low, high = (float(arith.real_value("uniform", each)) for each in args)
    return it.rng.uniform(low, high)


def _choice(it: Interpreter, args: list[object]) -> object:
    arity("choice", args, 1)
    if not isinstance(args[0], list | str) or not args[0]:
        raise PseudocodeRuntimeError("choice needs a list with something in it")
    return it.rng.choice(args[0])


FUNCTIONS = {
    "sorted": _sorted, "sort": _sort, "insert": _insert, "remove": _remove, "pop": _pop,
    "factorial": _factorial, "comb": _comb, "gcd": _gcd, "uniform": _uniform, "choice": _choice,
}  # fmt: skip
PYTHON_ONLY = {"slice": _slice, "range": _range, "list": _new_list}
