"""A calculator's dialect: how its entry lines are read and its answers written (SDD-16 3.1).

The CAS in `core/` is shared by every calculator device. What differs between them (the syntax,
the catalogue, how answers and errors are written, the settings) is the dialect. A `Session` is
built with one, and so are the engine and the document that make sessions.

A device's dialect lives in its own package (the Nspire's in `devices/nspire/dialect/`), and
`core/` may not import a device. So a device registers its dialect here when it is imported, and
one of them is the default: what a `Session` that names no dialect uses (decided 2026-12-01,
SDD-16 3.1 stage 3). A process that makes sessions imports the device first: the Nspire package,
the engine's worker (by the device's name), the test set-up, the tools and the REPL. If none has,
`default_dialect` says so plainly rather than guessing.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Collection

    from cassim.core.ast import Line
    from cassim.core.catalog.registry import Catalog
    from cassim.core.settings import Settings
    from cassim.core.syntax import Syntax
    from cassim.core.values import Value


class Dialect(Protocol):
    """What a calculator device gives the shared CAS."""

    @property
    def name(self) -> str:
        """The device's id (`nspire`), which also names the dialect in the engine's worker."""
        ...

    @property
    def syntax(self) -> Syntax:
        """The spellings its lines are read with (stage 2b)."""
        ...

    def parse(self, line: str, functions: Collection[str] = ()) -> Line:
        """Read one entry line. Raises `TISyntaxError` if it cannot be read. `functions` are the
        stored ones among the syntax's `product_letters`."""
        ...

    def default_settings(self) -> Settings:
        """The settings of a new document."""
        ...

    @property
    def catalog(self) -> Catalog:
        """The built-in functions, commands and `▶` conversions (stage 2)."""
        ...

    def error_message(self, code: int) -> str:
        """How the device words the error with this code (`core.errors`, stage 3b-2)."""
        ...

    def text(self, value: Value, settings: Settings) -> str:
        """An answer as linear text, in the canonical Unicode spellings."""
        ...

    def latex(self, value: Value, settings: Settings, *, logic_symbols: bool = False) -> str:
        """An answer as LaTeX, for the 2D display."""
        ...

    def ascii(self, text: str) -> str:
        """Linear text respelt so that it can be typed on a plain keyboard."""
        ...


DIALECTS: dict[str, Dialect] = {}
_default: list[Dialect] = []  # the registered default, if any


def register(dialect: Dialect, *, default: bool = False) -> None:
    """Make `dialect` known by its name; with `default`, it is what an unnamed session uses."""
    DIALECTS[dialect.name] = dialect
    if default:
        _default[:] = [dialect]


def default_dialect() -> Dialect:
    """The dialect a session that names none uses."""
    if not _default:
        msg = (
            "no calculator dialect is registered: import a device's dialect first "
            "(cassim.devices.nspire.dialect)"
        )
        raise LookupError(msg)
    return _default[0]


def dialect_named(name: str) -> Dialect:
    """The dialect with this name: how the engine's worker, given only text, finds its own."""
    found = DIALECTS.get(name)
    if found is None:
        msg = f"no dialect named {name!r}; known: {', '.join(sorted(DIALECTS))}"
        raise ValueError(msg)
    return found
