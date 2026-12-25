"""More list functions: counting and choosing by a condition, building, turning and filling
lists, and cubic interpolation. Values checked against the Teacher Software's own results are in
`docs/testing/emulator-catalog9-results.md` (evidence repository), part C3."""

import bisect
import itertools
from collections.abc import Iterator, Sequence

from cassim.core import ast, errors
from cassim.core.catalog.lists import seqgen
from cassim.core.catalog.registry import Host, command, eager, lazy
from cassim.core.compat import sympy_adapter as cas
from cassim.core.errors import TIError
from cassim.core.settings import variable_key
from cassim.core.valueops import as_expr, list_of, map_value, raw_list, raw_of
from cassim.core.values import (
    Bool,
    Empty,
    Expr,
    ListValue,
    MatrixValue,
    Raw,
    Shown,
    Str,
    Unevaluated,
    Value,
    Void,
)

_LONGEST = 100_000
# The placeholder for each element in a condition: `countIf(l,?<10)`
_ELEMENT = "?"
_WORD_BITS = 64


def _leaves(value: Value) -> Iterator[Value]:
    """The elements of a list or matrix, or the value itself, without empty elements."""
    if isinstance(value, ListValue):
        for item in value.items:
            yield from _leaves(item)
    elif isinstance(value, MatrixValue):
        for row in value.rows:
            for cell in row:
                yield from _leaves(cell)
    elif not isinstance(value, Empty):
        yield value


def _number(value: Value) -> complex | None:
    """A value as a number, or None for a string, `undef` or an expression with a variable."""
    if isinstance(value, Shown):
        value = value.value
    if not isinstance(value, Expr) or cas.is_undefined(value.raw):
        return None
    return cas.number_value(value.raw)


@eager("count", 1, None)
def count(host: Host, args: list[Value]) -> Value:
    """How many elements of the arguments are numbers: strings, `undef` and expressions with a
    variable are not counted."""
    found = sum(_number(item) is not None for arg in args for item in _leaves(arg))
    return Expr(cas.integer(found))


def _mentions_element(node: ast.Expr) -> bool:
    if isinstance(node, ast.Name):
        return node.text == _ELEMENT
    if isinstance(node, ast.Compare):
        return _mentions_element(node.first) or any(_mentions_element(t) for _, t in node.rest)
    if isinstance(node, ast.Binary):
        return _mentions_element(node.left) or _mentions_element(node.right)
    if isinstance(node, ast.Unary | ast.Postfix):
        return _mentions_element(node.operand)
    if isinstance(node, ast.Call):
        return any(_mentions_element(arg) for arg in node.args)
    return False


def _meets(host: Host, node: ast.Expr, items: Sequence[Value]) -> list[bool]:
    """Which items meet a criterion: a condition with `?` for the element, or a value the
    element has to equal."""
    if _mentions_element(node):
        key = variable_key(host.settings, _ELEMENT)
        found: list[bool] = []
        for item in items:
            try:
                with host.bound({key: item}):
                    met = host.expr(node)
            except TIError as error:
                if error.code != errors.DATA_TYPE:
                    raise
                found.append(False)  # `"abc"<3`: a string among the numbers does not meet it
                continue
            truth = met.value if isinstance(met, Bool) else cas.truth(raw_of(met))
            found.append(truth is True)
        return found
    wanted = host.expr(node)
    return [_same(item, wanted) for item in items]


def _same(left: Value, right: Value) -> bool:
    if isinstance(left, Str) or isinstance(right, Str):
        return isinstance(left, Str) and isinstance(right, Str) and left.value == right.value
    if isinstance(left, Bool) or isinstance(right, Bool):
        return left == right
    a, b = raw_of(left), raw_of(right)
    if cas.is_undefined(a) or cas.is_undefined(b):
        return False
    return cas.equal(a, b)


def _all_items(value: Value) -> list[Value]:
    if isinstance(value, ListValue):
        return list(value.items)
    if isinstance(value, MatrixValue):
        return [cell for row in value.rows for cell in row]
    return [value]


@lazy("countIf", 2)
def count_if(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`countIf(list, criterion)`: how many elements equal a value, or meet a condition with
    `?` for the element."""
    items = [item for item in _all_items(host.expr(args[0])) if not isinstance(item, Empty)]
    return Expr(cas.integer(sum(_meets(host, args[1], items))))


@lazy("sumIf", 2, 3)
def sum_if(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`sumIf(list, criterion[, sumList])`: the sum of the elements that meet it, or of the
    ones in the same places of sumList."""
    tested = _all_items(host.expr(args[0]))
    added = _all_items(host.expr(args[2])) if len(args) > 2 else tested  # noqa: PLR2004
    if len(added) != len(tested):
        raise TIError(errors.DIMENSION_MISMATCH)
    pairs = [
        (item, other)
        for item, other in zip(tested, added, strict=True)
        if not isinstance(item, Empty) and not isinstance(other, Empty)
    ]
    met = _meets(host, args[1], [item for item, _ in pairs])
    chosen = [raw_of(other) for (_, other), yes in zip(pairs, met, strict=True) if yes]
    return Expr(cas.add_all(chosen))


@eager("frequency", 2)
def frequency(host: Host, args: list[Value]) -> Value:
    """`frequency(list, bins)`: how many elements are at most the first bin, then in each gap
    up to the next bin (its end included), then above the last. Strings are left out."""
    ends = [_number(item) for item in _all_items(args[1])]
    if not ends or any(end is None or end.imag for end in ends):
        raise TIError(errors.DATA_TYPE)
    bins = [end.real for end in ends if end is not None]
    if any(b < a for a, b in itertools.pairwise(bins)):
        raise TIError(errors.DOMAIN)
    counts = [0] * (len(bins) + 1)
    for item in _leaves(args[0]):
        number = _number(item)
        if number is not None and not number.imag:
            counts[bisect.bisect_left(bins, number.real)] += 1
    return list_of([cas.integer(each) for each in counts])


def _part(value: Value, row: int, column: int | None) -> Value:
    """The element of a result in the same place as the condition's; a single value is used in
    every place."""
    if isinstance(value, ListValue) and column is None:
        if row >= len(value.items):
            raise TIError(errors.DIMENSION_MISMATCH)
        return value.items[row]
    if isinstance(value, MatrixValue) and column is not None:
        if row >= len(value.rows) or column >= len(value.rows[0]):
            raise TIError(errors.DIMENSION_MISMATCH)
        return value.rows[row][column]
    return value


@eager("ifFn", 2, 4)
def if_function(host: Host, args: list[Value]) -> Value:
    """`ifFn(condition, true[, false[, unknown]])`: chosen for each element of the condition;
    a choice that is not given is `undef`."""
    condition, *choices = args
    missing = Expr(cas.constant("undef"))
    when_true, when_false, unknown = [*choices, missing, missing][:3]

    def choose(test: Value, row: int = 0, column: int | None = None) -> Value:
        if isinstance(test, Unevaluated):  # `"a"<2.5`
            truth = None
        else:
            truth = test.value if isinstance(test, Bool) else cas.truth(raw_of(test))
        chosen = unknown if truth is None else when_true if truth else when_false
        return _part(chosen, row, column)

    if isinstance(condition, ListValue):
        return ListValue(tuple(choose(item, n) for n, item in enumerate(condition.items)))
    if isinstance(condition, MatrixValue):
        return MatrixValue(
            tuple(
                tuple(as_expr(choose(cell, r, c)) for c, cell in enumerate(row))
                for r, row in enumerate(condition.rows)
            )
        )
    return choose(condition)


def _whole(value: Value) -> int:
    number = cas.integer_value(raw_of(value))
    if number is None:
        raise TIError(errors.DOMAIN)
    return number


@eager("newList", 1)
def new_list(host: Host, args: list[Value]) -> Value:
    """A list of zeros."""
    size = _whole(args[0])
    if not 0 <= size <= _LONGEST:
        raise TIError(errors.DOMAIN)
    return list_of([cas.integer(0)] * size)


@eager("freqTable▶list", 2)
def frequency_table_to_list(host: Host, args: list[Value]) -> Value:
    """Each element of the first list repeated as often as the second says: `{1,2},{3,1}` is
    `{1,1,1,2}`."""
    if not isinstance(args[0], ListValue):
        raise TIError(errors.DATA_TYPE)
    counts = [_whole(Expr(raw)) for raw in raw_list(args[1])]
    if len(counts) != len(args[0].items):
        raise TIError(errors.DIMENSION_MISMATCH)
    if any(each < 0 for each in counts) or sum(counts) > _LONGEST:
        raise TIError(errors.DOMAIN)
    pairs = zip(args[0].items, counts, strict=True)
    return ListValue(tuple(item for item, times in pairs for _ in range(times)))


def _bits(value: Value) -> int:
    """A whole number as 64 unsigned bits."""
    return _whole(value) & ((1 << _WORD_BITS) - 1)


def _signed(bits: int) -> Value:
    bits &= (1 << _WORD_BITS) - 1
    return Expr(cas.integer(bits - (1 << _WORD_BITS) if bits >> (_WORD_BITS - 1) else bits))


@eager("rotate", 1, 2)
def rotate(host: Host, args: list[Value]) -> Value:
    """`rotate(list[, n])`, or of a string or a whole number's 64 bits: n places to the left,
    or to the right for a negative n; one to the right with no n."""
    source, places = args[0], _whole(args[1]) if len(args) > 1 else -1
    if isinstance(source, ListValue):
        turn = places % len(source.items) if source.items else 0
        return ListValue(source.items[turn:] + source.items[:turn])
    if isinstance(source, Str):
        turn = places % len(source.value) if source.value else 0
        return Str(source.value[turn:] + source.value[:turn])
    bits, turn = _bits(source), places % _WORD_BITS
    return _signed(bits << turn | bits >> (_WORD_BITS - turn))


@eager("shift", 1, 2)
def shift(host: Host, args: list[Value]) -> Value:
    """`shift(list[, n])`, or of a string or a whole number's 64 bits: as `rotate`, but what
    goes off one end is lost; `undef`, spaces or bits like the leftmost one come in."""
    source, places = args[0], _whole(args[1]) if len(args) > 1 else -1
    if isinstance(source, ListValue):
        size = min(abs(places), len(source.items))
        gap = (Expr(cas.constant("undef")),) * size
        kept = source.items[size:] if places > 0 else source.items[: len(source.items) - size]
        return ListValue(kept + gap if places > 0 else gap + kept)
    if isinstance(source, Str):
        letters = source.value
        size = min(abs(places), len(letters))
        blank = " " * size
        return Str(letters[size:] + blank if places > 0 else blank + letters[: len(letters) - size])
    size = min(abs(places), _WORD_BITS)
    number = _bits(_signed(_whole(source)))
    if places > 0:
        return _signed(number << size)
    signed = number - (1 << _WORD_BITS) if number >> (_WORD_BITS - 1) else number
    return _signed(signed >> size)


_SEQUENCE_LENGTH = 2500  # when nMax is left out or 0


@lazy("seqn", 1, 4)
def sequence_of_n(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`seqn(expr of u and n, initialTerms[, nMax[, ceiling]])` and `seqn(expr of n[, nMax[,
    ceiling]])`: `seqGen` for u and n from 1."""
    body, *rest = args
    initial: tuple[ast.Expr, ...] = ()
    if rest and isinstance(host.expr(rest[0]), ListValue):
        initial = (rest.pop(0),)
    if len(rest) > 2:  # noqa: PLR2004 (nMax and the ceiling)
        raise TIError(errors.TOO_MANY_ARGUMENTS)
    last = _whole(host.expr(rest[0])) if rest else 0
    bounds = ast.ListLit((ast.Number("1"), ast.Number(str(last or _SEQUENCE_LENGTH))))
    ceiling = (ast.Number("1"), rest[1]) if len(rest) > 1 else ()
    if ceiling and not initial:
        initial = (ast.ListLit(()),)
    return seqgen(host, (body, ast.Name("n"), ast.Name("u"), bounds, *initial, *ceiling))


@eager("interpolate", 4)
def interpolate(host: Host, args: list[Value]) -> Value:
    """`interpolate(x, xList, yList, slopeList)`: the cubic through the points either side of x
    with the slopes given there; `undef` outside the points."""
    xs, ys, slopes = (raw_list(arg) for arg in args[1:])
    if not len(xs) == len(ys) == len(slopes):
        raise TIError(errors.DIMENSION_MISMATCH)

    def at(value: Value) -> Value:
        x = raw_of(value)
        for n in range(len(xs) - 1):
            low, high = cas.real_float(xs[n]), cas.real_float(xs[n + 1])
            here = cas.real_float(x)
            if low is None or high is None or here is None:
                raise TIError(errors.DATA_TYPE)
            if min(low, high) <= here <= max(low, high) and low != high:
                width = xs[n + 1] - xs[n]
                s: Raw = (x - xs[n]) / width
                near = (1 + 2 * s) * ys[n] + s * width * slopes[n]
                far = (3 - 2 * s) * ys[n + 1] - (1 - s) * width * slopes[n + 1]
                return Expr((1 - s) ** 2 * near + s**2 * far)
        return Expr(cas.constant("undef"))

    return map_value(at, args[0])


@command("Fill")
def fill(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`Fill value, name`: every element of a stored list or matrix becomes the value."""
    if len(args) != 2:  # noqa: PLR2004
        raise TIError(errors.TOO_FEW_ARGUMENTS if len(args) < 2 else errors.TOO_MANY_ARGUMENTS)  # noqa: PLR2004
    node = args[1]
    if not isinstance(node, ast.Name):
        raise TIError(errors.VARIABLE_NAME_NEEDED)
    name = variable_key(host.settings, node.text)
    stored = host.scope.get(name)
    if not isinstance(stored, ListValue | MatrixValue):
        raise TIError(errors.DATA_TYPE)
    value = Expr(cas.finish(raw_of(host.expr(args[0])), host.settings))
    host.store(node, map_value(lambda _item: value, stored))
    return Void()
