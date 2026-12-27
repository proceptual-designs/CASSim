# Requirements traced here: FR-CAT-002, FR-CAT-003
"""Units of measurement: quantities, conversions, constants and temperatures."""

import math

import pytest

from cassim.core import units
from cassim.core.session import Session
from cassim.core.settings import Settings, updated
from cassim.device.editor_ast import result_latex
from cassim.devices.nspire.menus import CATALOG


def shown(*lines, **settings):
    session = Session(updated(Settings(), settings))
    text = ""
    for line in lines:
        text = session.eval(line).text
    return text


@pytest.mark.parametrize(
    ("line", "wanted"),
    [
        # emulator check 5, D32
        ("3_m", "3.*_m"),
        ("3_m+2_m", "5.*_m"),
        ("2_km▶_m", "2000.*_m"),
        ("5_c", "1.4989623ᴇ9*_m/_s"),
        ("5_g", "49.03325*_m/_s^2"),
        ("5_c+3_g", "Inconsistent units"),
        # Catalog run 9, part F
        ("tmpCnv(100_°C,_°F)", "212.*_°F"),
        ("ΔtmpCnv(100_°C,_°F)", "180.*_°F"),
        ("deltaTmpCnv(100_°C,_°F)", "180.*_°F"),
    ],
)
def test_as_on_the_emulator(line, wanted):
    assert shown(line) == wanted


@pytest.mark.parametrize(
    ("line", "wanted"),
    [
        ("5_cm+1_in", "0.0754*_m"),
        ("60_mph▶_km/_hr", "96.56064*_km/_hr"),
        ("1_acre▶_m^2", "4046.8564*_m^2"),
        ("{1_m,2_m}▶_cm", "{100.*_cm,200.*_cm}"),
        ("[1_m,2_m]▶_cm", "[100.*_cm,200.*_cm]"),
        ("√(9_m^2)", "3.*_m"),
        ("70_kg*_g", "686.4655*_N"),
        ("12_V/(4_Ω)", "3.*_A"),
        ("1/2*1200_kg*(20_m/_s)^2", "240000.*_J"),
        ("solve(5_m=v*2_s,v)", "v=2.5*_m/_s"),
        ("3_m>2_cm", "true"),
        ("-3_m", "-3.*_m"),
        ("tmpCnv(20_@dC,_°K)", "293.15*_°K"),
        ("tmpCnv(-40_°F,_°C)", "-40.*_°C"),
    ],
)
def test_quantities_are_worked_out_in_si_units(line, wanted):
    assert shown(line) == wanted


@pytest.mark.parametrize(
    ("line", "wanted"),
    [
        ("3_m+2_s", "Inconsistent units"),
        ("3_m+2", "Inconsistent units"),
        ("5_m▶_kg", "Inconsistent units"),
        ("tmpCnv(5_m,_°F)", "Invalid use of units"),
        ("tmpCnv(5_°C,_m)", "Invalid use of units"),
        ("_m:=3", "Invalid variable or function name"),
        ("2_km▶_m+1", "Syntax error"),
    ],
)
def test_errors(line, wanted):
    assert shown(line) == wanted


def test_a_sum_with_a_temperature_in_it_says_what_to_use():
    assert "tmpCnv" in Session().eval("(20_°C+t)▶_°F").hint
    assert not Session().eval("5_m▶_kg").hint


def test_a_conversion_changes_only_the_display():
    assert shown("6_ft▶_cm", "ans+1_m") == "2.8288*_m"
    assert shown("5_m→d", "d▶_ft") == "16.404199*_ft"


def test_a_unit_of_your_own():
    assert shown("_lap:=400_m", "12_lap▶_km") == "4.8*_km"
    assert shown("5_foo+3_foo") == "8*_foo"  # one with no size


def test_exact_mode_and_ctrl_enter():
    assert shown("3_cm", calc="exact") == "3*_m/100"
    assert Session().eval("6_ft▶_cm", approximate=True).text == "182.88*_cm"


def test_an_underscore_elsewhere_is_as_before():
    assert shown("{1,_,3}") == "{1,_,3}"
    assert shown("x_1+x_1") == "2*x_1"


def test_units_are_upright():
    latex = result_latex("3.*_°C")
    assert latex is not None
    assert r"\mathrm{C}" in latex
    assert result_latex("5.*_m") == r"5.\cdot \_\mathrm{m}"


@pytest.mark.parametrize(
    ("name", "size"),
    [
        ("_gal", 0.003785411784),
        ("_psi", 6894.757293168),
        ("_hp", 745.69987158),
        ("_ltyr", 299792458 * 365.25 * 86400),
        ("_acre", 4046.8564224),
        ("_tsp", 0.003785411784 / 768),
        ("_F", 1),
        ("_dm", 0.1),
        ("_Ang", 1e-10),
        ("_PS", 735.49875),
        ("_mbar", 100),
    ],
)
def test_sizes_of_units(name, size):
    assert math.isclose(float(units.UNITS[name].size), size, rel_tol=1e-9)


def test_the_flux_quantum_is_written_as_the_device_writes_it():
    """Emulator run 14, R14-BQ5; `_Φ0`, as CASSim had it at first, still reads."""
    assert units.UNITS["_ϕ0"] == units.UNITS["_Φ0"]
    assert "_Φ0" not in units.CONSTANT_NAMES


def test_every_unit_in_a_kind_measures_the_same_thing():
    for kind, names in units.KINDS.items():
        if kind == "Temperature":
            assert set(names) == set(units.TEMPERATURES)
            continue
        assert len({units.UNITS[name].powers for name in names}) == 1, kind


def test_the_catalogs_units_tab_types_every_unit():
    tab = CATALOG.items[2]
    typed = {item.arg for kind in tab.items for item in kind.items if item.action == "insert"}
    assert typed == {
        *units.CONSTANT_NAMES,
        *(name for names in units.KINDS.values() for name in names),
    }
    session = Session()
    for name in typed:
        assert session.eval(f"2{name}").error is None, name
