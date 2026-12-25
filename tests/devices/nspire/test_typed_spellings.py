"""FR-CALC-001: what an entry typed on a computer's keyboard looks like in the history
(emulator run 8, D1 F2)."""

import pytest

from cassim.device.editor import linear_text
from cassim.device.keys import Binding
from cassim.devices.nspire.pages.calculator import Calculator, Entry


def entered(line: str) -> Entry:
    page = Calculator()
    for character in line:
        page.perform(Binding("insert", character))
    assert linear_text(page.editor.root) == line  # nothing changes until Enter
    page.perform(Binding("enter", ""))
    return page.history[-1]


@pytest.mark.parametrize(
    ("typed", "shown", "answer"),
    [
        ("theta", "θ", "θ"),
        ("a>=b", "a≥b", "a≥b"),
        ("a<=>b", "a⇔b", "not a and not b or a and b"),
        ("5=:w", "5→w", "5"),
        ("[1,2]@t", "[1,2]ᵀ", "[1;2]"),
        ("1@r", "1ʳ", "1"),
        ("30@d", "30°", "π/6"),
        ("50@g", "50ᵍ", "π/4"),
        ("pi@>Decimal", "π▶Decimal", "3.1415927"),
        ("2@E3", "2ᴇ3", "2000."),
        ("2@<pi/3", "2∠π/3", "1+√(3)*ⅈ"),
        ("100_@dC", "100_°C", "100*_°C"),
        ("30@d15'0\"", "30°15'0\"", "121*π/720"),
    ],
)
def test_a_symbol_typed_in_ascii_is_the_symbol_once_entered(
    typed: str, shown: str, answer: str
) -> None:
    entry = entered(typed)
    assert (entry.text, entry.result.text) == (shown, answer)


def test_text_between_quote_marks_stays_as_typed() -> None:
    entry = entered('"pi @d sqrt(2)"')
    assert entry.text == entry.result.text == '"pi @d sqrt(2)"'


def test_a_conversion_is_upright_as_a_catalog_name() -> None:
    assert r"\mathrm{D}" in entered("pi@>Decimal").latex
