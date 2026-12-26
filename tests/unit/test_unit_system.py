# Requirements traced here: FR-CAT-002, FR-CAT-003
"""Unit system: SI, or Eng/US (feet and pounds)."""

import pytest

from cassim.core.session import Session
from cassim.core.settings import Settings, updated
from cassim.devices.nspire.document import loads
from cassim.devices.nspire.ui.state import AppState
from cassim.doc.serialize import dumps

US = {"unit_system": "us"}


def shown(*lines, **settings):
    session = Session(updated(Settings(), settings))
    text = ""
    for line in lines:
        text = session.eval(line).text
    return text


@pytest.mark.parametrize(
    ("line", "wanted"),
    [
        ("12_ft", "12.*_ft"),
        ("1_mi", "5280.*_ft"),
        ("3_m", "9.8425197*_ft"),
        ("5_lb", "5.*_lb"),
        ("2_acre", "87120.*_ft^2"),
        ("7_lbf", "7.*_lbf"),
        ("3_Btu", "3.*_Btu"),
        ("4_hp", "4.*_hp"),
        ("30_psi", "30.*_psi"),
        ("60_mph", "88.*_ft/_s"),
        ("12_V", "12.*_V"),  # no customary unit of its own
        ("9_s", "9.*_s"),
        ("{1_ft,2_ft}", "{1.*_ft,2.*_ft}"),
        ("[1_ft,2_ft]", "[1.*_ft,2.*_ft]"),
        ("solve(10_ft=v*2_s,v)", "v=5.*_ft/_s"),
        ("3_ft>2_in", "true"),
        ("a*2_ft", "2.*_ft*a"),
        ("5", "5"),
    ],
)
def test_a_result_is_in_feet_and_pounds(line, wanted):
    assert shown(line, **US) == wanted


def test_a_conversion_and_the_default_are_unchanged():
    assert shown("12_ft▶_m", **US) == "3.6576*_m"
    assert shown("12_ft") == "3.6576*_m"


def test_an_exact_result_stays_exact():
    assert shown("1_yd", calc="exact", **US) == "3*_ft"


def test_only_the_display_changes():
    assert shown("d:=12_ft", "d▶_in", **US) == "144.*_in"
    assert shown("12_ft", "ans+1_ft", **US) == "13.*_ft"


def test_the_mode_is_number_8():
    assert (shown("getMode(8)"), shown("getMode(8)", **US)) == ("1", "2")
    program = "Define p()=Prgm:setMode(8,2):Disp 12_ft:EndPrgm"
    session = Session(Settings())
    session.eval(program)
    assert session.eval("p()").printed == ("12.*_ft",)
    assert session.eval("12_ft").text == "3.6576*_m"  # the mode is back


def test_the_setting_is_in_document_settings_and_kept_in_a_file():
    state = AppState()
    form = state.settings_form()
    assert form.defaults()["unit_system"] == "si"
    assert form.finish({**form.defaults(), "unit_system": "us"}) == []
    assert loads(dumps(state.document)).settings.unit_system == "us"


@pytest.mark.parametrize(
    ("line", "settings", "wanted"),
    [
        ("70_kg*_g", {}, "686.4655*_N"),
        ("255", {"base": "hex"}, "0hFF"),
        ("255▶Base10", {"base": "hex"}, "255"),
        ("[1,1]", {"vector": "cylindrical"}, "[√(2) ∠π/4]"),
        ('"a",12_ft', US, "a 12.*_ft"),
    ],
)
def test_a_program_shows_a_value_as_an_entry_does(line, settings, wanted):
    """Disp left out the Base, the Vector format and the named units."""
    session = Session(updated(Settings(), settings))
    session.eval(f"Define p()=Prgm:Disp {line}:EndPrgm")
    assert session.eval("p()").printed == (wanted,)
