"""The table of built-in functions and commands, filled by the modules beside this one.

A function is *eager* (its arguments are evaluated first and arrive as values) or *lazy* (it gets
the syntax tree, for `seq`, `when` and others that decide what to evaluate). A command is a
statement written without parentheses, such as `SortA l`.
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Protocol

from cassim.core import ast
from cassim.core.builtin_names import canonical
from cassim.core.scope import Function, Scope
from cassim.core.settings import Settings
from cassim.core.syntax import Syntax
from cassim.core.values import Raw, Value


class Host(Protocol):
    """What a catalog entry may ask of the evaluator running it."""

    @property
    def settings(self) -> Settings: ...

    @property
    def scope(self) -> Scope: ...

    @property
    def syntax(self) -> Syntax:
        """The dialect's syntax, for reading a string at run time, as `expr` does."""
        ...

    @property
    def constraints(self) -> tuple[Raw, ...]:
        """Relations from an enclosing `|`, for functions that solve within a domain."""
        ...

    def expr(self, node: ast.Expr) -> Value: ...

    def note_non_real(self) -> None:
        """A real-only function was given a real value outside its real domain, so the result
        is complex. In Real mode that is an error unless the final value turns out real."""
        ...

    def warn(self, message: str) -> None:
        """Give the entry a warning triangle with this message (FR-CALC-007)."""
        ...

    def text(self, value: Value) -> str:
        """`value` as the dialect writes it, under the current settings: for a result shown
        in a form of its own (`7/3▶propFrac` is `2+1/3`)."""
        ...

    def lookup(self, name: str) -> Value | None:
        """The value a variable has now (a binding, then the Problem), if it has one."""
        ...

    def stored(self, name: str) -> Value | Function | None:
        """What a name holds, for a command that changes it: a running program's own variable,
        else the Problem's (FR-PROG-001)."""
        ...

    def change_modes(self, changes: dict[str, str]) -> None:
        """Change settings until the running function or program ends (`setMode`)."""
        ...

    def each_way(self, work: Callable[[], Raw], variable: str) -> Raw:
        """`work` done for each way that tests on `variable` can go, as one value in pieces."""
        ...

    def bound(self, bindings: dict[str, Value]) -> AbstractContextManager[None]: ...

    def store(self, target: ast.Expr, value: Value | Function) -> None:
        """Store under the name a command was given, refusing what `:=` would refuse."""
        ...


type Eager = Callable[[Host, list[Value]], Value]
type Lazy = Callable[[Host, tuple[ast.Expr, ...]], Value]
type CommandRun = Callable[[Host, tuple[ast.Expr, ...]], Value]
type ConversionRun = Callable[[Host, Value, list[Value]], Value]


@dataclass(frozen=True, slots=True)
class EagerEntry:
    name: str
    run: Eager
    low: int
    high: int | None  # None means any number of arguments from `low`
    cas: bool


@dataclass(frozen=True, slots=True)
class LazyEntry:
    name: str
    run: Lazy
    low: int
    high: int | None
    cas: bool


type Entry = EagerEntry | LazyEntry


class Catalog:
    """A dialect's built-in functions, commands and `▶` conversions (SDD-16 3.1, stage 2).

    A catalogue may extend a `base`: a name it does not have is looked up there. Commands that
    two devices share and that work the same way are registered once, in `SHARED`; a device whose
    version differs registers its own in a catalogue built on `SHARED`, which then wins.
    """

    def __init__(self, base: Catalog | None = None) -> None:
        self.base = base
        self._functions: dict[str, Entry] = {}
        self._commands: dict[str, CommandRun] = {}
        self._conversions: dict[str, ConversionRun] = {}
        self._conversion_names: list[str] = []
        self._hidden: set[str] = set()

    # ---- registering ----------------------------------------------------------------------

    def add_function(self, entry: Entry) -> None:
        self._functions[entry.name.casefold()] = entry

    def hide(self, name: str) -> None:
        """A shared function this device does not have: its name is an unknown one here."""
        self._hidden.add(canonical(name))

    def add_command(self, name: str, run: CommandRun) -> None:
        self._commands[name.casefold()] = run

    def add_conversion(self, name: str, run: ConversionRun) -> None:
        self._conversions[name.casefold()] = run
        if name not in self._conversion_names:
            self._conversion_names.append(name)

    # ---- looking up -----------------------------------------------------------------------

    def _all_functions(self) -> dict[str, Entry]:
        inherited = self.base._all_functions() if self.base is not None else {}
        kept = {name: entry for name, entry in inherited.items() if name not in self._hidden}
        return kept | self._functions

    def lookup(self, name: str) -> Entry | None:
        found = self._functions.get(canonical(name))
        if found is None and self.base is not None and canonical(name) not in self._hidden:
            return self.base.lookup(name)
        return found

    def lookup_command(self, name: str) -> CommandRun | None:
        found = self._commands.get(name.casefold())
        if found is None and self.base is not None:
            return self.base.lookup_command(name)
        return found

    def lookup_conversion(self, name: str) -> ConversionRun | None:
        found = self._conversions.get(name.casefold())
        if found is None and self.base is not None:
            return self.base.lookup_conversion(name)
        return found

    def is_builtin(self, name: str) -> bool:
        return self.lookup(name) is not None

    def function_names(self) -> list[str]:
        """Every function, as spelled in the catalog, for completion."""
        return sorted({e.name for e in self._all_functions().values()}, key=str.casefold)

    def conversion_names(self) -> list[str]:
        inherited = self.base.conversion_names() if self.base is not None else []
        return sorted(set(inherited) | set(self._conversion_names), key=str.casefold)

    def canonical_names(self) -> frozenset[str]:
        """The key of every function, for `tools.builtin_names` and its test."""
        return frozenset(self._all_functions())

    def spellings(self) -> dict[str, str]:
        """The catalog's spelling of every function, by its key, for `tools.builtin_names`."""
        return {key: entry.name for key, entry in self._all_functions().items()}


# Every command CASSim has so far. The modules beside this one register into it on import; it is
# the Nspire dialect's catalogue (`devices.nspire.dialect.NspireDialect.catalog`).
SHARED = Catalog()


def eager[F: Callable[..., Value]](
    name: str, low: int, high: int | None = -1, *, cas: bool = False, into: Catalog = SHARED
) -> Callable[[F], F]:
    """Register a function whose arguments are evaluated first. `high` defaults to `low`.

    `cas=True` marks a function that CAS Off and Exact Arithmetic refuse outright.
    """
    top = low if high == -1 else high
    return _register(into, lambda function: EagerEntry(name, function, low, top, cas))


def lazy[F: Callable[..., Value]](
    name: str, low: int, high: int | None = -1, *, cas: bool = False, into: Catalog = SHARED
) -> Callable[[F], F]:
    """Register a function that receives its arguments unevaluated."""
    top = low if high == -1 else high
    return _register(into, lambda function: LazyEntry(name, function, low, top, cas))


def _register[F: Callable[..., Value]](
    into: Catalog, make: Callable[[F], Entry]
) -> Callable[[F], F]:
    def decorate(function: F) -> F:
        into.add_function(make(function))
        return function

    return decorate


def command(name: str, *, into: Catalog = SHARED) -> Callable[[CommandRun], CommandRun]:
    """Register a statement such as `SortA`. `name` is the spelling the parser knows."""

    def decorate(function: CommandRun) -> CommandRun:
        into.add_command(name, function)
        return function

    return decorate


def conversion(name: str, *, into: Catalog = SHARED) -> Callable[[ConversionRun], ConversionRun]:
    """Register a `▶name` conversion. It gets the value and the evaluated target arguments."""

    def decorate(function: ConversionRun) -> ConversionRun:
        into.add_conversion(name, function)
        return function

    return decorate


# The shared catalogue's lookups, for callers that do not run a dialect (the REPL's completion,
# `tools.builtin_names`). The evaluator asks its own dialect's catalogue instead.
lookup_conversion = SHARED.lookup_conversion
lookup = SHARED.lookup
lookup_command = SHARED.lookup_command
function_names = SHARED.function_names
conversion_names = SHARED.conversion_names
canonical_names = SHARED.canonical_names
spellings = SHARED.spellings
is_builtin = SHARED.is_builtin
