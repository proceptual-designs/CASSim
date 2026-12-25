"""Random numbers: `rand`, `randInt`, `randNorm`, `randBin` and the `RandSeed` command.

The generator is L'Ecuyer's combined generator (1988), so `RandSeed n` gives the same numbers
as the handheld (decision 0030).
"""

import math
import random
from collections.abc import Callable

from cassim.core import ast, errors
from cassim.core.catalog.registry import Host, command, eager, lazy
from cassim.core.compat import sympy_adapter as cas
from cassim.core.errors import TIError
from cassim.core.settings import variable_key
from cassim.core.valueops import list_of, matrix_of, raw_of
from cassim.core.values import Expr, ListValue, Raw, Value, Void

# The most values one call may ask for.
_MAX_COUNT = 100_000


class _Generator:
    """L'Ecuyer's combined multiplicative generator, seeded as `RandSeed` does."""

    _MODULUS_1 = 2147483563
    MODULUS_2 = 2147483399

    def __init__(self) -> None:
        self.seed(random.randrange(1, self.MODULUS_2))

    def seed(self, number: int) -> None:
        if number == 0:
            self._first, self._second = 12345, 67890
        else:
            self._first = 40014 * number % self._MODULUS_1
            self._second = number % self.MODULUS_2

    @property
    def state(self) -> tuple[int, int]:
        return self._first, self._second

    @state.setter
    def state(self, state: tuple[int, int]) -> None:
        self._first, self._second = state

    def random(self) -> float:
        """A number in [0, 1)."""
        self._first = 40014 * self._first % self._MODULUS_1
        self._second = 40692 * self._second % self.MODULUS_2
        value = (self._first - self._second) / self._MODULUS_1
        return value + 1 if value < 0 else value

    def randint(self, low: int, high: int) -> int:
        return low + int((high - low + 1) * self.random())

    def binomial(self, trials: int, chance: float) -> int:
        return sum(self.random() < chance for _ in range(trials))

    def gauss(self, mean: float, deviation: float) -> float:
        """The polar method, keeping the second of the pair, as the handheld does."""
        while True:
            first, second = 2 * self.random() - 1, 2 * self.random() - 1
            size = first * first + second * second
            if 0 < size < 1:
                return mean + deviation * second * math.sqrt(-2 * math.log(size) / size)


_generator = _Generator()


def _count(args: list[Value], position: int) -> int | None:
    """The optional number of values asked for, or None for a single one."""
    if len(args) <= position:
        return None
    number = cas.integer_value(raw_of(args[position]))
    if number is None or not 0 <= number <= _MAX_COUNT:
        raise TIError(errors.DOMAIN)
    return number


def _draw(count: int | None, make: Callable[[], float | int]) -> Value:
    if count is None:
        return Expr(_number(make()))
    return list_of([_number(make()) for _ in range(count)])


def _number(value: float | int) -> Raw:
    return cas.integer(value) if isinstance(value, int) else cas.from_float(value)


def _real(value: Value) -> float:
    number = cas.real_float(raw_of(value))
    if number is None:
        raise TIError(errors.DATA_TYPE)
    return number


@eager("rand", 0, 1)
def rand(host: Host, args: list[Value]) -> Value:
    return _draw(_count(args, 0), _generator.random)


@eager("randInt", 2, 3)
def rand_int(host: Host, args: list[Value]) -> Value:
    """`randInt(low, high[, count])`: whole numbers from low to high, both included."""
    low, high = (cas.integer_value(raw_of(arg)) for arg in args[:2])
    if low is None or high is None:
        raise TIError(errors.DOMAIN)
    low, high = min(low, high), max(low, high)
    return _draw(_count(args, 2), lambda: _generator.randint(low, high))


@eager("randNorm", 2, 3)
def rand_norm(host: Host, args: list[Value]) -> Value:
    """`randNorm(mean, deviation[, count])`."""
    mean, deviation = _real(args[0]), _real(args[1])
    if deviation < 0:
        raise TIError(errors.DOMAIN)
    return _draw(_count(args, 2), lambda: _generator.gauss(mean, deviation))


@eager("randBin", 2, 3)
def rand_bin(host: Host, args: list[Value]) -> Value:
    """`randBin(trials, probability[, count])`."""
    trials, chance = cas.integer_value(raw_of(args[0])), _real(args[1])
    if trials is None or trials < 0 or not 0 <= chance <= 1:
        raise TIError(errors.DOMAIN)
    return _draw(_count(args, 2), lambda: _generator.binomial(trials, chance))


def random_state() -> tuple[int, int]:
    """Where the random numbers have got to, for `restore_random` to go back to."""
    return _generator.state


def restore_random(state: tuple[int, int]) -> None:
    _generator.state = state


@command("RandSeed")
def rand_seed(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`RandSeed n` makes the following random numbers repeatable."""
    if len(args) != 1:
        raise TIError(errors.TOO_FEW_ARGUMENTS if not args else errors.TOO_MANY_ARGUMENTS)
    number = cas.integer_value(raw_of(host.expr(args[0])))
    _generator.seed(random.randrange(1, _Generator.MODULUS_2) if number is None else number)
    return Void()


_LARGEST_COEFFICIENT = 9
_MOST_CELLS = 10_000
_HIGHEST_ORDER = 99


def _coefficient() -> int:
    return _generator.randint(-_LARGEST_COEFFICIENT, _LARGEST_COEFFICIENT)


@eager("randMat", 2)
def rand_mat(host: Host, args: list[Value]) -> Value:
    """`randMat(rows, columns)`: whole numbers from -9 to 9. The last cell is drawn first, as on
    the device, so a seed gives the same matrix (Catalog run 9, part C3)."""
    height, width = (cas.integer_value(raw_of(arg)) for arg in args)
    if height is None or width is None or height < 1 or width < 1 or height * width > _MOST_CELLS:
        raise TIError(errors.DOMAIN)
    cells = [cas.integer(_coefficient()) for _ in range(height * width)][::-1]
    return matrix_of([cells[n * width : (n + 1) * width] for n in range(height)])


@lazy("randPoly", 2)
def rand_poly(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`randPoly(var, order)`: coefficients from -9 to 9, the constant term drawn first, and the
    first coefficient not 0."""
    name, order_node = args
    if not isinstance(name, ast.Name):
        raise TIError(errors.SYNTAX)
    order = cas.integer_value(raw_of(host.expr(order_node)))
    if order is None or not 0 <= order <= _HIGHEST_ORDER:
        raise TIError(errors.DOMAIN)
    drawn = [_coefficient() for _ in range(order + 1)]
    while drawn[-1] == 0:
        drawn[-1] = _coefficient()
    x = cas.symbol(variable_key(host.settings, name.text))
    return Expr(cas.add_all([cas.integer(c) * x**power for power, c in enumerate(drawn)]))


@eager("randSamp", 2, 3)
def rand_samp(host: Host, args: list[Value]) -> Value:
    """`randSamp(list, count[, noRepl])`: elements chosen at random, with replacement unless
    noRepl is 1."""
    source, wanted = args[0], _count(args, 1)
    if not isinstance(source, ListValue):
        raise TIError(errors.DATA_TYPE)
    once = cas.integer_value(raw_of(args[2])) if len(args) > 2 else 0  # noqa: PLR2004
    items = list(source.items)
    if once not in (0, 1) or not items or wanted is None or (once and wanted > len(items)):
        raise TIError(errors.DOMAIN)
    chosen: list[Value] = []
    for _ in range(wanted):
        place = _generator.randint(0, len(items) - 1)
        chosen.append(items.pop(place) if once else items[place])
    return ListValue(tuple(chosen))
