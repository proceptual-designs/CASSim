# Requirements traced here: FR-RUN-011, FR-PY-001, FR-CPD-003
"""The shared code for pages of pseudocode and Python does not lean on the Nspire: here it is used
with the ClassPad's CAS, as Cauchy's pages are to use it (SDD-19 part 5)."""

from __future__ import annotations

from dataclasses import dataclass, replace

import pytest

from cassim.core.session import Session
from cassim.core.syntax import Syntax
from cassim.device.code_text import CodeMistake, definitions
from cassim.device.engine import local_session, wake_code
from cassim.devices.classpad.dialect import CLASSPAD, ClassPadDialect


@dataclass(frozen=True)
class WithCode(ClassPadDialect):
    """The ClassPad's, reading pseudocode and Python but not TI-Basic."""

    @property
    def syntax(self) -> Syntax:
        return replace(super().syntax, code=True)


def is_command(name: str) -> bool:
    return CLASSPAD.catalog.is_builtin(name)


def stored(source: str, language: str = "python") -> Session:
    session = local_session(dialect=WithCode())
    wake_code(session)
    for line in definitions(language, source, "page", is_command).values():
        assert session.preview(line).error is None, line
    return session


@pytest.mark.parametrize(
    ("language", "source", "call", "answer"),
    [
        ("python", "def g(a):\n    return diff(a**3, a)\n", "g(x)", "3*x^2"),
        ("python", "def q(x):\n    return solve(x**2 == 4, x)\n", "q(x)", "{x=-2,x=2}"),
        ("python", "def f(x):\n    if x > 2:\n        return x**2 + 1\n    return 0",
         "f(5/2)", "29/4"),
        ("pseudocode", "define h(n)\n    t ← 0\n    for k from 1 to n\n        t ← t + k\n"
         "    end for\n    return t\n", "h(5)", "15"),
    ],
)  # fmt: skip
def test_code_gives_the_classpads_own_answers(
    language: str, source: str, call: str, answer: str
) -> None:
    assert stored(source, language).preview(call).text == answer


def test_reading_code_does_not_bring_ti_basic_with_it() -> None:
    """The ClassPad has no `Func`: it is letters multiplied together."""
    session = local_session(dialect=WithCode())
    session.preview("Define p(x)=Func:Return x:EndFunc")
    assert session.preview("p(3)").text == "F*c*n*u"


def test_cauchy_reads_no_code_until_it_has_pages_for_it() -> None:
    session = local_session(dialect=CLASSPAD)
    assert session.preview('Define f(x)=Python "def f(x): return x"').error is not None


def test_a_name_is_refused_when_it_is_this_calculators_command() -> None:
    """`getKey` and `countIf` are the Nspire's; `solve` is the ClassPad's."""
    session = stored("def getKey(x):\n    return x + 1\n\ndef countIf(x):\n    return 2 * x\n")
    assert session.preview("getKey(2)").text == "3"
    assert session.preview("countIf(2)").text == "4"
    with pytest.raises(CodeMistake, match="solve is a command"):
        definitions("python", "def solve(x):\n    return x\n", "page", is_command)
