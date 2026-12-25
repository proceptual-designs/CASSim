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


def test_the_settings_are_saved_and_reach_the_engines_thread() -> None:
    state = AppState()
    form = state.settings_form()
    values = {**form.defaults(), "digits": "fix12", "exp_format": "engineering"}
    assert form.finish({**values, "vector": "spherical"}) == []
    kept = loads(dumps(state.document)).settings
    assert (kept.digits, kept.exp_format, kept.vector) == ("fix12", "engineering", "spherical")
    assert kept.angle is Angle.RADIAN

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
