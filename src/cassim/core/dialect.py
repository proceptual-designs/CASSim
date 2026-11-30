"""A calculator's dialect: how its entry lines are read and its answers written (SDD-16 3.1).

The CAS in `core/` is shared by every calculator device. What differs between them (the syntax,
the catalogue, how answers and errors are written, the settings) is the dialect. A `Session` is
built with one, and so are the engine and the document that make sessions.

Stage 1 of the split (SDD-16 section 3.1, PLAN.md M8 slice 8a-1) passes the dialect through, and
the Nspire is its only implementation. Stage 2a gives each dialect its catalogue (`catalog`, a
`core.catalog.Catalog`; the Nspire's is the shared one). The Nspire still uses the module-level
tables in `core/` (the parser, `core.format`, `core.settings`); stage 2b makes the lexer and
parser tables dialect data, and stage 3 moves the Nspire's tables into
`devices/nspire/dialect/`. Until then every caller that names no dialect gets the Nspire's, and
behaves exactly as before.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from cassim.core.settings import Settings
from cassim.core.syntax import NSPIRE as NSPIRE_SYNTAX
from cassim.core.syntax import Syntax

if TYPE_CHECKING:
    from cassim.core.ast import Line
    from cassim.core.catalog.registry import Catalog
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

    def parse(self, line: str) -> Line:
        """Read one entry line. Raises `TISyntaxError` if it cannot be read."""
        ...

    def default_settings(self) -> Settings:
        """The settings of a new document."""
        ...

    @property
    def catalog(self) -> Catalog:
        """The built-in functions, commands and `▶` conversions (stage 2)."""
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


@dataclass(frozen=True)
class NspireDialect:
    """The TI-Nspire CX CAS: the tables `core/` has always had.

    The parser and the formatter are imported when first used, not with this module: the UI
    process names a dialect but never runs one, and must not load SymPy (decision 0027)."""

    name: str = "nspire"

    @property
    def syntax(self) -> Syntax:
        return NSPIRE_SYNTAX

    def parse(self, line: str) -> Line:
        from cassim.core.parser import parse  # noqa: PLC0415

        return parse(line, self.syntax)

    def default_settings(self) -> Settings:
        return Settings()

    @property
    def catalog(self) -> Catalog:
        """Every command CASSim has so far, registered by the `core.catalog` modules on import."""
        from cassim.core import catalog  # noqa: PLC0415

        return catalog.SHARED

    def text(self, value: Value, settings: Settings) -> str:
        from cassim.core.format import to_text  # noqa: PLC0415

        return to_text(value, settings)

    def latex(self, value: Value, settings: Settings, *, logic_symbols: bool = False) -> str:
        from cassim.core.format import to_latex  # noqa: PLC0415

        return to_latex(value, settings, logic_symbols=logic_symbols)

    def ascii(self, text: str) -> str:
        from cassim.core.format import to_ascii  # noqa: PLC0415

        return to_ascii(text)


NSPIRE: Dialect = NspireDialect()

DIALECTS: dict[str, Dialect] = {NSPIRE.name: NSPIRE}


def dialect_named(name: str) -> Dialect:
    """The dialect with this name: how the engine's worker, given only text, finds its own."""
    found = DIALECTS.get(name)
    if found is None:
        msg = f"no dialect named {name!r}; known: {', '.join(sorted(DIALECTS))}"
        raise ValueError(msg)
    return found
