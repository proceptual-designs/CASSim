"""Units of measurement: `3_m`, `2_km▶_mi`, `_c` (FR-CAT-002).

A unit is a name that starts with `_`. A quantity is kept in base units as soon as it is read,
so `5_cm+1_in` is a number of metres, and a result is shown in them or in the one named unit that
fits exactly (`_N` for `_kg·_m/_s²`). The names are the calculator's; the sizes are the
definitions of the units themselves, and the constants are those its reference guide lists.
The Eng/US unit system changes only what a result is shown in: feet and pounds.
Temperatures stay in the unit typed: only `tmpCnv` and `ΔtmpCnv` change them.
"""

from __future__ import annotations

from fractions import Fraction
from types import MappingProxyType
from typing import NamedTuple

BASE = ("_m", "_kg", "_s", "_A", "_°K", "_mol", "_cd")
TEMPERATURES = MappingProxyType(  # each scale's degrees in a kelvin, and its zero in kelvins
    {
        "_°C": (Fraction(1), Fraction("273.15")),
        "_°K": (Fraction(1), Fraction(0)),
        "_°F": (Fraction(9, 5), Fraction("273.15") - Fraction(32) * Fraction(5, 9)),
        "_°R": (Fraction(9, 5), Fraction(0)),
    }
)


class Unit(NamedTuple):
    size: Fraction  # in base units
    powers: tuple[int, ...]  # of each unit in BASE


# The Catalog's Units tab in the device's order (emulator run 14, R14-BQ5): each kind of quantity,
# and its units as `name=size of other units`
_KINDS = """
Length: _Ang=1e-10 m; _au=149597870700 m; _cm=.01 m; _dm=.1 m; _fath=6 ft; _fm=1e-15 m; _ft=12 in;
  _in=.0254 m; _km=1000 m; _ltyr=9460730472580800 m; _m; _μm=1e-6 m; _mi=5280 ft; _mil=.001 in;
  _mm=.001 m; _nm=1e-9 m; _Nmi=1852 m; _pc=3.0856775814914e16 m; _rod=16.5 ft; _yd=3 ft;
  _Å=1e-10 m
Area: _acre=4840 yd2; _ha=10000 m2
Volume: _cup=.0625 gal; _floz=.125 cup; _flozUK=.00625 galUK; _gal=231 in3; _galUK=4.54609 l;
  _l=.001 m3; _ml=.001 l; _pt=.125 gal; _qt=.25 gal; _tbsp=.5 floz; _tsp=4.92892159375 ml
Time: _day=24 hr; _hr=60 min; _μs=1e-6 s; _min=60 s; _ms=.001 s; _ns=1e-9 s; _s; _week=7 day;
  _yr=365.2422 day
Velocity: _knot=1 Nmi hr-1; _kph=1 km hr-1; _mph=1 mi hr-1
Temperature: _°C; _°F; _°K; _°R
Luminous intensity: _cd
Amount of substance: _mol
Mass: _amu=1.66053904e-27 kg; _gm=.001 kg; _kg; _lb=.45359237 kg; _mg=1e-6 kg; _mton=1000 kg;
  _oz=.0625 lb; _slug=14.593902937206 kg; _ton=2000 lb; _tonne=1000 kg; _tonUK=2240 lb
Force: _dyne=1e-5 N; _kgf=9.80665 N; _lbf=4.4482216152605 N; _N=1 kg m s-2; _tonf=2000 lbf
Energy: _Btu=1055.05585262 J; _cal=4.1868 J; _erg=1e-7 J; _eV=1.6021766208e-19 J; _ftlb=1 ft lbf;
  _J=1 N m; _kJ=1000 J; _kcal=1000 cal; _kWh=3600000 J; _latm=101.325 J
Power: _hp=550 ftlb s-1; _PS=75 kgf m s-1; _kW=1000 W; _W=1 J s-1
Pressure: _atm=101325 Pa; _bar=100000 Pa; _mbar=100 Pa; _inH2O=25.4 mmH2O; _inHg=25.4 mmHg;
  _mmH2O=9.80665 Pa; _mmHg=133.322387415 Pa; _Pa=1 N m-2; _kPa=1000 Pa; _psi=1 lbf in-2;
  _torr=133.32236842105 Pa
Viscosity, kinematic: _St=1e-4 m2 s-1
Viscosity, dynamic: _P=.1 Pa s
Frequency: _GHz=1e9 Hz; _Hz=1 s-1; _kHz=1000 Hz; _MHz=1e6 Hz
Electric current: _A; _kA=1000 A; _mA=.001 A; _μA=1e-6 A
Charge: _coul=1 A s
Potential: _kV=1000 V; _mV=.001 V; _V=1 W A-1; _volt=1 V
Resistance: _kΩ=1000 Ω; _MΩ=1e6 Ω; _ohm=1 Ω; _Ω=1 V A-1
Conductance: _mho=1 siemens; _mmho=.001 siemens; _siemens=1 A V-1; _μmho=1e-6 siemens
Capacitance: _F=1 coul V-1; _nF=1e-9 F; _pF=1e-12 F; _μF=1e-6 F
Magnetic field strength: _Oe=79.577471545948 A m-1
Magnetic flux density: _Gs=1e-4 T; _T=1 Wb m-2
Magnetic flux: _Wb=1 V s
Inductance: _henry=1 Wb A-1; _mH=.001 henry; _nH=1e-9 henry; _μH=1e-6 henry
"""
_CONSTANTS = """
_c=299792458 m s-1; _Cc=8987551787.3682 m F-1; _Fc=96485.33289 coul mol-1; _g=9.80665 m s-2;
_Gc=6.67408e-11 m3 kg-1 s-2; _h=6.62607004e-34 J s; _k=1.38064852e-23 J °K-1;
_μ0=1.2566370614359e-6 N A-2; _μb=9.274009994e-24 J m2 Wb-1; _Me=9.10938356e-31 kg;
_Mμ=1.883531594e-28 kg; _Mn=1.674927471e-27 kg; _Mp=1.672621898e-27 kg;
_Na=6.022140857e23 mol-1; _q=1.6021766208e-19 coul; _Rb=5.2917721067e-11 m;
_Rc=8.3144598 J mol-1 °K-1; _Rdb=10973731.568508 m-1; _Re=2.8179403227e-15 m;
_u=1.66053904e-27 kg; _Vm=.022413962 m3 mol-1; _ε0=8.8541878176204e-12 F m-1;
_σ=5.670367e-8 W m-2 °K-4; _ϕ0=2.067833831e-15 Wb
"""
CONSTANT_NAMES = MappingProxyType(
    {
        "_c": "Speed of light",
        "_Cc": "Coulomb constant",
        "_Fc": "Faraday constant",
        "_g": "Acceleration due to gravity",
        "_Gc": "Gravitational constant",
        "_h": "Planck constant",
        "_k": "Boltzmann constant",
        "_μ0": "Magnetic constant",
        "_μb": "Bohr magneton",
        "_Me": "Mass of an electron",
        "_Mμ": "Mass of a muon",
        "_Mn": "Mass of a neutron",
        "_Mp": "Mass of a proton",
        "_Na": "Avogadro constant",
        "_q": "Charge of an electron",
        "_Rb": "Bohr radius",
        "_Rc": "Gas constant",
        "_Rdb": "Rydberg constant",
        "_Re": "Electron radius",
        "_u": "Atomic mass unit",
        "_Vm": "Molar volume",
        "_ε0": "Electric constant",
        "_σ": "Stefan–Boltzmann constant",
        "_ϕ0": "Magnetic flux quantum",
    }
)
# The units a result is shown in when it fits one exactly
_NAMED = ("_N", "_J", "_W", "_Pa", "_coul", "_V", "_Ω", "_siemens", "_F", "_Wb", "_T", "_henry")


def _factor(text: str, known: dict[str, Unit]) -> Unit | None:
    """`m2` or `s-1`: a unit, and its power if it has one."""
    if (whole := known.get(f"_{text}")) is not None:
        return whole
    name = text.rstrip("0123456789").removesuffix("-")
    unit = known.get(f"_{name}")
    if unit is None or name == text:
        return None
    power = int(text[len(name) :])
    return Unit(unit.size**power, tuple(each * power for each in unit.powers))


def _entries(text: str) -> dict[str, str]:
    """Each name of a line, and its definition: "" for a base unit or a temperature."""
    parts = (" ".join(entry.split()).partition("=") for entry in text.split(";"))
    return {name: definition for name, _, definition in parts}


def _table() -> tuple[dict[str, Unit], dict[str, tuple[str, ...]]]:
    known = {
        name: Unit(Fraction(1), tuple(int(at == place) for at in range(len(BASE))))
        for place, name in enumerate(BASE)
    }
    kinds: dict[str, tuple[str, ...]] = {}
    waiting: dict[str, str] = {}
    for line in _KINDS.replace("\n  ", " ").strip().splitlines():
        kind, _, text = line.partition(": ")
        entries = _entries(text)
        kinds[kind] = tuple(entries)
        waiting |= entries
    waiting |= _entries(_CONSTANTS)
    waiting = {name: definition for name, definition in waiting.items() if definition}
    while waiting:  # the device's order names some units before those they are made of
        found = {name: unit for name, text in waiting.items() if (unit := _unit(text, known))}
        if not found:
            raise ValueError(f"Units without a definition: {', '.join(waiting)}")
        known |= found
        waiting = {name: text for name, text in waiting.items() if name not in found}
    known["_Φ0"] = known["_ϕ0"]  # as CASSim wrote it at first, for documents that have it
    return known, kinds


def _unit(definition: str, known: dict[str, Unit]) -> Unit | None:
    """The unit defined, or None while one it is made of is not known yet."""
    number, *factors = definition.split()
    size, powers = Fraction(number), (0,) * len(BASE)
    for text in factors:
        factor = _factor(text, known)
        if factor is None:
            return None
        size *= factor.size
        powers = tuple(a + b for a, b in zip(powers, factor.powers, strict=True))
    return Unit(size, powers)


_units, _kinds = _table()
UNITS = MappingProxyType(_units)
KINDS = MappingProxyType(_kinds)
NAMED = MappingProxyType({UNITS[name].powers: name for name in _NAMED})

# Eng/US: what stands for an SI unit in a result. Only the ones with a customary unit of their own
# change; which units the calculator picks is a guess (emulator rows BX1 to BX4).
US_UNITS = MappingProxyType(
    {"_m": "_ft", "_kg": "_lb", "_N": "_lbf", "_J": "_Btu", "_W": "_hp", "_Pa": "_psi"}
)


def spelled_like(name: str) -> list[str]:
    """The units and constants whose names differ from `name` in capitals alone; none for a
    name that is one of them."""
    if name in UNITS or name in TEMPERATURES:
        return []
    folded = name.casefold()
    return [known for known in (*UNITS, *TEMPERATURES) if known.casefold() == folded]


def converted_temperature(value: Fraction, start: str, end: str, *, difference: bool) -> Fraction:
    """A temperature on one scale, or a `difference` between two, as the `end` scale has it."""
    (size, zero), (new_size, new_zero) = TEMPERATURES[start], TEMPERATURES[end]
    if difference:
        return value / size * new_size
    return (value / size + zero - new_zero) * new_size
