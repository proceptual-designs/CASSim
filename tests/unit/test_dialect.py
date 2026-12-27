# Requirements traced here: FR-PROF-001, FR-PROF-002
"""The dialect split, stage 1 (SDD-16 section 3.1): a session, the engine, the worker and the
document are built with a dialect. The Nspire's is the only one, and it is the default, so
everything that names none behaves exactly as before."""

from collections.abc import Collection
from dataclasses import dataclass, field, replace

import pytest

from cassim.app.worker_script import worker_source
from cassim.bundle import DEVICES
from cassim.core import ast, catalog
from cassim.core.catalog import Catalog
from cassim.core.catalog.registry import eager
from cassim.core.dialect import DIALECTS, default_dialect, dialect_named
from cassim.core.errors import TISyntaxError
from cassim.core.lexer import tokenize
from cassim.core.parser import parse
from cassim.core.session import Session
from cassim.core.settings import Calc, Settings
from cassim.core.syntax import Syntax
from cassim.core.values import Str, Value
from cassim.device.engine import EngineCore, local_session
from cassim.devices import load
from cassim.devices.nspire.dialect import NSPIRE, NspireDialect
from cassim.devices.nspire.dialect.syntax import SYNTAX
from cassim.doc.document import Document


@dataclass(frozen=True)
class Recording(NspireDialect):
    """The Nspire's dialect, noting each line it reads and each answer it writes."""

    name: str = "recording"
    read: list[str] = field(default_factory=list)
    written: list[str] = field(default_factory=list)

    def parse(self, line: str, functions: Collection[str] = ()) -> ast.Line:
        self.read.append(line)
        return super().parse(line, functions)

    def default_settings(self) -> Settings:
        return Settings(calc=Calc.APPROXIMATE)

    def text(self, value: Value, settings: Settings) -> str:
        shown = super().text(value, settings)
        self.written.append(shown)
        return f"<{shown}>"


def test_the_nspire_is_the_default_everywhere() -> None:
    assert Session().dialect is NSPIRE
    assert local_session().dialect is NSPIRE
    assert EngineCore().dialect is NSPIRE
    assert dialect_named("nspire") is NSPIRE
    assert DIALECTS["nspire"] is NSPIRE  # the ClassPad's registers beside it, not as default
    assert NSPIRE.default_settings() == Settings()


def test_a_session_reads_and_writes_in_its_dialect() -> None:
    dialect = Recording()
    session = Session(dialect=dialect)
    assert session.settings.calc is Calc.APPROXIMATE  # the dialect's new-document settings
    result = session.eval("1/4")
    assert dialect.read == ["1/4"]
    assert result.text == "<0.25>"
    session.eval("a:=3")
    (row,) = session.variables()
    assert row.text == "<3.>"  # the variable list is written in the dialect too


def test_the_nspire_dialect_writes_what_core_always_wrote() -> None:
    session = Session()
    assert session.eval("solve(x^2=4,x)").text == "x=-2 or x=2"
    assert session.eval("2/4").latex == r"\frac{1}{2}"


def test_an_unknown_dialect_is_refused_by_name() -> None:
    with pytest.raises(ValueError, match="no dialect named 'prime'"):
        dialect_named("prime")


def test_the_engine_makes_every_problem_in_its_dialect() -> None:
    dialect = Recording()
    core = EngineCore(dialect)
    reply = core.apply(1, [{"op": "eval", "line": "1/2", "approximate": False}])
    assert core.sessions[1].dialect is dialect
    assert reply["result"] is not None
    assert reply["result"]["text"] == "<0.5>"


def test_the_worker_is_told_its_devices_dialect() -> None:
    source = worker_source("cassim.device.engine", "nspire")
    assert "from cassim.device.engine import EngineCore" in source
    assert 'core = EngineCore(dialect_named("nspire"))' in source
    assert "__ENGINE" not in source
    for device in map(load, DEVICES):
        if device.engine is not None:
            dialect_named(device.engine.dialect)  # every device's engine names a known one
    nspire = load("nspire").engine
    assert nspire is not None
    assert nspire.dialect == "nspire"


def test_a_document_takes_its_new_settings_from_its_dialect() -> None:
    types = load("nspire").pages
    assert Document(types).dialect is NSPIRE
    assert Document(types).settings == Settings()
    document = Document(types, dialect=Recording())
    assert document.settings.calc is Calc.APPROXIMATE


# ---- stage 2a: the catalogue is the dialect's ------------------------------------------------


@dataclass(frozen=True)
class Shouting(NspireDialect):
    """The Nspire's dialect with one command of its own and `abs` written differently."""

    name: str = "shouting"
    own: Catalog = field(default_factory=lambda: Catalog(base=catalog.SHARED))

    @property
    def catalog(self) -> Catalog:
        return self.own


def test_a_dialects_catalogue_extends_and_overrides_the_shared_one() -> None:
    """SDD-16 3.1 stage 2: commands both devices share are registered once; a device that
    differs registers its own in a catalogue built on the shared one, and only its sessions
    see it."""
    dialect = Shouting()

    @eager("shout", 1, into=dialect.own)
    def shout(_host: object, args: list[Value]) -> Value:
        word = args[0]
        return Str(f"{word.value}!" if isinstance(word, Str) else "?")

    @eager("abs", 1, into=dialect.own)
    def loud_abs(_host: object, _args: list[Value]) -> Value:
        return Str("ABS")

    session = Session(dialect=dialect)
    assert session.eval('shout("hi")').text == session.eval('"hi!"').text
    assert session.eval("abs(-2)").text == session.eval('"ABS"').text  # the dialect's own wins
    assert session.eval("√(4)").text == "2"  # the shared catalogue is still there
    assert session.is_function("shout")
    nspire = Session()
    assert nspire.eval("abs(-2)").text == "2"
    assert not nspire.is_function("shout")
    assert not catalog.is_builtin("shout")
    assert "shout" in dialect.own.function_names()
    assert "abs" in dialect.own.canonical_names()


def test_the_nspire_dialects_catalogue_is_the_shared_one() -> None:
    assert NSPIRE.catalog is catalog.SHARED
    assert catalog.SHARED.lookup("abs") is catalog.lookup("abs")
    assert catalog.SHARED.lookup_command("SortA") is not None
    assert "Decimal" in catalog.SHARED.conversion_names()


# ---- stage 2b: the lexer and parser read with the dialect's syntax ---------------------------


@dataclass(frozen=True)
class Spelled(NspireDialect):
    """The Nspire's dialect with `<>` for `≠` and one more statement written without
    parentheses."""

    name: str = "spelled"

    @property
    def syntax(self) -> Syntax:
        return OTHER_SYNTAX


OTHER_SYNTAX = replace(
    SYNTAX,
    operators={**SYNTAX.operators, "<>": "≠"},
    commands={**SYNTAX.commands, "shout": "Shout"},
)


def test_a_dialect_reads_lines_with_its_own_syntax() -> None:
    """SDD-16 3.1 stage 2b: the spellings are the dialect's data; the grammar is shared."""
    assert [t.text for t in tokenize("a<>b", OTHER_SYNTAX)][:3] == ["a", "≠", "b"]
    with pytest.raises(TISyntaxError):
        parse("a<>b")  # the Nspire has no `<>`
    session = Session(dialect=Spelled())
    assert session.eval("3<>4").text == "true"
    (statement,) = Spelled().parse("Shout x").statements
    assert isinstance(statement, ast.Command)
    assert statement.name == "Shout"
    assert NSPIRE.syntax is SYNTAX
    assert default_dialect() is NSPIRE  # registered by the Nspire's package (tests/conftest)


# ---- stage 3a: the Nspire's dialect is the device's, registered with core --------------------


def test_with_no_dialect_registered_a_session_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    """SDD-16 3.1 stage 3 (decided 2026-12-01): core keeps a registry the device fills when
    imported. With nothing registered, a session fails plainly; the editor, which an app
    without a calculator also uses, knows no commands."""
    from cassim.core import dialect as registry  # noqa: PLC0415
    from cassim.device import editor  # noqa: PLC0415

    monkeypatch.setattr(registry, "_default", [])
    with pytest.raises(LookupError, match="no calculator dialect is registered"):
        Session()
    assert editor.catalog_spelling("sorta") is None
    assert not editor.is_catalog_name("SortA")


def test_the_worker_imports_its_devices_dialect() -> None:
    source = worker_source("cassim.device.engine", "nspire")
    assert "import cassim.devices.nspire.dialect" in source
    assert 'dialect_named("nspire")' in source


def test_core_holds_no_devices_tables() -> None:
    """The Nspire's dialect and syntax are the device's; core keeps only the shapes."""
    from cassim.core import dialect, syntax  # noqa: PLC0415

    assert not hasattr(dialect, "NSPIRE")
    assert not hasattr(dialect, "NspireDialect")
    assert not hasattr(syntax, "NSPIRE")
    assert dialect_named("nspire") is NSPIRE


# ---- stage 3b-1: the catalogue and the sheet write values through the dialect ----------------


def test_a_result_shown_in_a_form_of_its_own_is_written_by_the_dialect() -> None:
    """SDD-16 3.1 stage 3b: `7/3▶propFrac` shows `2+1/3`; its parts are written by the
    session's dialect, not by a formatter imported into the shared catalogue."""
    dialect = Recording()
    session = Session(dialect=dialect)
    shown = session.eval("propFrac(7/3)")
    assert "1/3" in dialect.written  # the fraction part went through the dialect's writer
    assert shown.text.startswith("<")  # and so did the whole answer


def test_core_holds_the_writing_machinery_and_the_nspire_its_rules() -> None:
    """The writer and the 2D printer are shared (`core.writer`, `core.pretty`); the Nspire's
    number rules, ASCII spellings and conventions are its own."""
    import importlib.util  # noqa: PLC0415

    from cassim.core import writer  # noqa: PLC0415
    from cassim.devices.nspire.dialect import format as nspire  # noqa: PLC0415
    from cassim.devices.nspire.dialect.conventions import CONVENTIONS  # noqa: PLC0415

    assert importlib.util.find_spec("cassim.core.format") is None  # the Nspire's rules left core
    assert importlib.util.find_spec("cassim.devices.nspire.dialect.pretty") is None
    value = Session().eval("1/3+x").value
    assert value is not None
    settings = Settings()
    assert nspire.to_text(value, settings) == writer.text(
        value, settings, CONVENTIONS, nspire.numbers
    )


# ---- stage 3b-2: an error's wording is the dialect's -----------------------------------------


@dataclass(frozen=True)
class Worded(NspireDialect):
    """The Nspire's dialect, wording its errors another way."""

    name: str = "worded"

    def error_message(self, code: int) -> str:
        return f"Problem {code}"


def test_a_session_words_its_errors_in_its_dialect() -> None:
    """SDD-16 3.1 stage 3b: core raises a code; the session's dialect words it. An error with
    its own message keeps it."""
    from cassim.core import errors  # noqa: PLC0415

    assert Session(dialect=Worded()).eval("1+").text == f"Problem {errors.SYNTAX}"
    assert Session().eval("1+").text == "Syntax error"  # the Nspire's
    assert errors.TIError(errors.DOMAIN).message == "Domain error"  # no session: the default
    assert errors.TIError(errors.DOMAIN, "Own words").message_in(Worded()) == "Own words"
