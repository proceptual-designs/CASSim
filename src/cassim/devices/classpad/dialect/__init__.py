"""The Casio ClassPad II's CAS dialect (SDD-16 3.1 and 4; slice 8d): its syntax, its catalogue
(the shared one, with its own versions where it differs), its settings, how it writes answers and
how it words errors. Importing this registers it with `core.dialect`, not as the default: the
Nspire stays the default dialect.

The parser and the formatter are imported when first used, as the Nspire's are: the UI process
names a dialect but never runs one, and must not load SymPy (decision 0027).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from cassim.core.dialect import Dialect, register
from cassim.devices.classpad.dialect import settings as basic_format
from cassim.devices.classpad.dialect import templates as _templates  # noqa: F401 (registers)
from cassim.devices.classpad.dialect.syntax import SYNTAX

if TYPE_CHECKING:
    from collections.abc import Collection

    from cassim.core.ast import Line
    from cassim.core.catalog.registry import Catalog
    from cassim.core.settings import Settings
    from cassim.core.syntax import Syntax
    from cassim.core.values import Value


@dataclass(frozen=True)
class ClassPadDialect:
    """The fx-CP400 on the current OS (SDD-16 section 1)."""

    name: str = "classpad"

    @property
    def syntax(self) -> Syntax:
        return SYNTAX

    def parse(self, line: str, functions: Collection[str] = ()) -> Line:
        from cassim.core.parser import parse  # noqa: PLC0415

        typed = line.lstrip()
        if typed[:1] and typed[0] in self.syntax.ans_before:
            line = "ans" + typed  # `+5` is `ans+5` (digest 3.3)
        return parse(line, self.syntax, functions)

    def default_settings(self) -> Settings:
        return basic_format.default_settings()

    @property
    def catalog(self) -> Catalog:
        from cassim.devices.classpad.dialect import basic  # noqa: F401, PLC0415 (registers)
        from cassim.devices.classpad.dialect.catalog import CATALOG  # noqa: PLC0415

        return CATALOG

    def error_message(self, code: int) -> str:
        from cassim.devices.classpad.dialect.errors import MESSAGES  # noqa: PLC0415

        return MESSAGES.get(code, f"Error {code}")

    def text(self, value: Value, settings: Settings) -> str:
        from cassim.devices.classpad.dialect.format import to_text  # noqa: PLC0415

        return to_text(value, settings)

    def latex(self, value: Value, settings: Settings, *, logic_symbols: bool = False) -> str:
        from cassim.devices.classpad.dialect.format import to_latex  # noqa: PLC0415

        return to_latex(value, settings, logic_symbols=logic_symbols)

    def ascii(self, text: str) -> str:
        from cassim.devices.classpad.dialect.format import to_ascii  # noqa: PLC0415

        return to_ascii(text)


CLASSPAD: Dialect = ClassPadDialect()
register(CLASSPAD)
