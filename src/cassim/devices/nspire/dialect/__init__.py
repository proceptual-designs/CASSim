"""The TI-Nspire CX CAS's dialect (SDD-16 3.1): its syntax, its catalogue (the shared one) and
how it writes answers. Importing this registers it with `core.dialect` as the default.

The parser and the formatter are imported when first used, not with this module: the UI process
names a dialect but never runs one, and must not load SymPy (decision 0027).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from cassim.core.dialect import Dialect, register
from cassim.core.settings import Settings
from cassim.devices.nspire.dialect.syntax import SYNTAX

if TYPE_CHECKING:
    from collections.abc import Collection

    from cassim.core.ast import Line
    from cassim.core.catalog.registry import Catalog
    from cassim.core.syntax import Syntax
    from cassim.core.values import Value


@dataclass(frozen=True)
class NspireDialect:
    """The TI-Nspire CX CAS: the tables `core/` has always had.

    The parser and the formatter are imported when first used, not with this module: the UI
    process names a dialect but never runs one, and must not load SymPy (decision 0027)."""

    name: str = "nspire"

    @property
    def syntax(self) -> Syntax:
        return SYNTAX

    def parse(self, line: str, functions: Collection[str] = ()) -> Line:
        from cassim.core.parser import parse  # noqa: PLC0415

        return parse(line, self.syntax)

    def default_settings(self) -> Settings:
        return Settings()

    @property
    def catalog(self) -> Catalog:
        """Every command CASSim has so far, registered by the `core.catalog` modules on import."""
        from cassim.core import catalog  # noqa: PLC0415

        return catalog.SHARED

    def error_message(self, code: int) -> str:
        from cassim.devices.nspire.dialect.errors import MESSAGES  # noqa: PLC0415

        return MESSAGES.get(code, f"Error {code}")

    def text(self, value: Value, settings: Settings) -> str:
        from cassim.devices.nspire.dialect.format import to_text  # noqa: PLC0415

        return to_text(value, settings)

    def latex(self, value: Value, settings: Settings, *, logic_symbols: bool = False) -> str:
        from cassim.devices.nspire.dialect.format import to_latex  # noqa: PLC0415

        return to_latex(value, settings, logic_symbols=logic_symbols)

    def ascii(self, text: str) -> str:
        from cassim.devices.nspire.dialect.format import to_ascii  # noqa: PLC0415

        return to_ascii(text)


NSPIRE: Dialect = NspireDialect()
register(NSPIRE, default=True)
