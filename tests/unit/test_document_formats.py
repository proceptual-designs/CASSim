"""FR-EVAL-002: Document Settings' Display digits, Exponential format and Vector format."""

from decimal import Decimal

import pytest

from cassim.core.session import Session
from cassim.core.settings import Angle, Settings, updated
from cassim.device.engine import EngineCore, RemoteSession, graph_calc_op
from cassim.devices.nspire.dialect.numbers import decimal_text
from cassim.devices.nspire.document import loads
from cassim.devices.nspire.ui.state import AppState
from cassim.doc.serialize import dumps


def _text(line: str, **changes: str) -> str:
    return Session(updated(Settings(), changes)).eval(line).text


def test_the_dialog_lists_the_devices_choices() -> None:
    """Float, Float1 to 12 and Fix0 to 12, as the setMode menu lists them (R8-D1, E7)."""
    form = AppState().settings_form()
    digits = [value for value, _ in form.field("Display digits").choices]
    assert (digits[0], digits[1], digits[12], digits[13], digits[-1]) == (
        "float",
        "float1",
        "float12",
        "fix0",
        "fix12",
    )
    assert len(digits) == 26
    assert [label for _, label in form.field("Exponential format").choices] == [
        "Normal",
        "Scientific",
        "Engineering",
    ]
    assert [label for _, label in form.field("Vector format").choices] == [
        "Rectangular",
        "Cylindrical",
        "Spherical",
    ]


def test_plain_float_and_the_longest_fix() -> None:
    assert _text("approx(1/3)", digits="float") == "0.333333333333"
    assert _text("approx(2)", digits="float") == "2."
    assert _text("approx(1/3)", digits="fix12") == "0.333333333333"
    assert _text("approx(1/8)", digits="fix10") == "0.1250000000"
    assert _text("getMode(1)", digits="float") == "1"
    assert _text("getMode(1)", digits="fix12") == "26"


@pytest.mark.parametrize(
    ("value", "exp_format", "shown"),
    [
        ("12345.678", "scientific", "1.23ᴇ4"),
        ("0.0009996", "scientific", "1.00ᴇ-3"),
        ("12345.678", "engineering", "12.3ᴇ3"),
        ("999999", "engineering", "1.00ᴇ6"),
        ("5", "scientific", "5.00ᴇ0"),
    ],
)
def test_fix_keeps_its_decimal_places_in_scientific_form(
    value: str, exp_format: str, shown: str
) -> None:
    """Engineering has the same figures as Scientific (emulator run 13, AS2)."""
    assert decimal_text(Decimal(value), "fix2", exp_format) == shown


def test_vectors_by_length_and_angle() -> None:
    """The same forms as ▶Cylind and ▶Sphere: `[2·√2 ∠π/4 3]` (Catalog run 9, part F)."""
    assert _text("[2,2,3]", vector="cylindrical") == _text("[2,2,3]▶Cylind")
    assert _text("[1,1,√(2)]", vector="spherical") == _text("[1,1,√(2)]▶Sphere")
    assert _text("[1,1]", vector="spherical") == "[√(2) ∠π/4]"
    assert _text("[1,1]", vector="cylindrical", angle="degree") == "[√(2) ∠45]"
    assert _text("getMode(6)", vector="spherical") == "3"
    # not a vector of two or three parts
    for line in ("[1,2;3,4]", "[1,2,3,4]", "[5]", "{1,1}"):
        assert _text(line, vector="cylindrical") == _text(line)


def test_only_the_display_changes() -> None:
    session = Session(updated(Settings(), {"vector": "cylindrical"}))
    column = session.eval("[1;1]")
    assert column.text.count("∠") == 1
    assert ";" in column.text or "\n" in column.text
    session.eval("[3,4]")
    assert session.eval("norm(ans)").text == "5"


@pytest.mark.parametrize(
    ("line", "hexadecimal", "binary"),
    [
        ("255", "0hFF", "0b11111111"),
        ("0b101+1", "0h6", "0b110"),
        ("{10,x,1/2,1.5}", "{0hA,x,1/2,1.5}", "{0b1010,x,1/2,1.5}"),
        ("[10;x]", "[0hA;x]", "[0b1010;x]"),
        ("x+10", "x+10", "x+10"),
        ("10▶Base10", "10", "10"),
        ("10▶Base2", "0b1010", "0b1010"),
        ("5>3", "true", "true"),
        ("-1", "0h" + "F" * 16, "0b" + "1" * 64),  # the guide, ▶Base2
        ("2^63", "0h8" + "0" * 15, "0b1" + "0" * 63),
        ("2^64", "0h0", "0b0"),
    ],
)
def test_whole_numbers_in_the_documents_base(line: str, hexadecimal: str, binary: str) -> None:
    assert _text(line, base="hex") == hexadecimal
    assert _text(line, base="binary") == binary


def test_the_base_changes_only_what_is_shown() -> None:
    session = Session(updated(Settings(), {"base": "hex"}))
    assert session.eval("a:=10").text == "0hA"
    assert session.eval("ans+a").text == "0h14"
    assert session.eval("1/a").text == "1/10"
    assert session.eval("10", approximate=True).text == "10."
    # what a page reads back is decimal; what it shows a person is not
    assert session.preview("a").text == "10"
    assert session.preview("a", based=True).text == "0hA"


def test_get_mode_has_the_base() -> None:
    assert _text("getMode(7)▶Base10", base="binary") == "3"
    assert _text("getMode(7)") == "1"


@pytest.mark.parametrize(
    ("line", "shown"),
    [
        ("not 5", "-6"),
        ("5 nand 3", "-2"),
        ("5 nor 3", "-8"),
        ("not {0,1}", "{-1,-2}"),
        ("true nand false", "true"),
        ("true nor false", "false"),
        ("not x>1", "x≤1"),
        ("x>1 nand x<2", "x≤1 or x≥2"),
        ("0hFFFFFFFFFFFFFFFF", "-1"),  # 64 bits, with a sign
        ("2^64+5 and 7", "5"),
        ("{10,11}▶Base16", "{0hA,0hB}"),
        ("[10,11]▶Base16", "[0hA,0hB]"),
        ("0hFF▶Base10", "255"),
        ("x▶Base16", "Domain error"),
    ],
)
def test_whole_numbers_bit_by_bit(line: str, shown: str) -> None:
    assert _text(line) == shown


def test_the_settings_are_saved_and_reach_the_engines_thread() -> None:
    state = AppState()
    form = state.settings_form()
    values = {**form.defaults(), "digits": "fix12", "exp_format": "engineering"}
    assert form.finish({**values, "vector": "spherical", "base": "hex"}) == []
    kept = loads(dumps(state.document)).settings
    assert (kept.digits, kept.exp_format, kept.vector) == ("fix12", "engineering", "spherical")
    assert kept.angle is Angle.RADIAN
    assert kept.base == "hex"

    remote, engine = RemoteSession(0), EngineCore()
    remote.set(vector="cylindrical")
    sent = [*remote.take(), graph_calc_op(0, "[1,1]")]
    (reply,) = engine.apply(0, sent).get("graph_calcs", [])
    assert reply["text"] == "[√(2) ∠π/4]"


def test_a_reopened_document_keeps_what_its_settings_do() -> None:
    """They came back as plain text, which `is` checks passed over: Results as keyboard text
    and a letter case that matters were forgotten."""
    state = AppState()
    form = state.settings_form()
    form.finish({**form.defaults(), "ascii": "on", "case": "sensitive"})
    session = loads(dumps(state.document)).problems[0].session
    assert isinstance(session, Session)
    assert session.eval("√(2)").text == "sqrt(2)"
    session.eval("A:=1")
    assert session.eval("a").text == "a"
