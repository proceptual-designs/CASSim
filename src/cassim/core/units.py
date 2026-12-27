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


# The Catalog's Units tab: each kind of quantity, and its units as `name=size of other units`
_KINDS = """
Length: _m; _km=1000 m; _cm=.01 m; _mm=.001 m; _μm=1e-6 m; _nm=1e-9 m; _fm=1e-15 m; _Å=1e-10 m;
  _in=.0254 m; _mil=.001 in; _ft=12 in; _yd=3 ft; _fath=6 ft; _rod=16.5 ft; _mi=5280 ft;
  _Nmi=1852 m; _au=149597870700 m; _ltyr=9460730472580800 m; _pc=3.0856775814914e16 m
Area: _ha=10000 m2; _acre=4840 yd2
Volume: _l=.001 m3; _ml=.001 l; _gal=231 in3; _qt=.25 gal; _pt=.125 gal; _cup=.0625 gal;
  _floz=.125 cup; _tbsp=.5 floz; _tsp=4.92892159375 ml; _galUK=4.54609 l; _flozUK=.00625 galUK
Time: _s; _ms=.001 s; _μs=1e-6 s; _ns=1e-9 s; _min=60 s; _hr=60 min; _day=24 hr; _week=7 day;
  _yr=365.2422 day
Velocity: _kph=1 km hr-1; _mph=1 mi hr-1; _knot=1 Nmi hr-1
Temperature: _°C; _°F; _°K; _°R
Luminous intensity: _cd
Amount of substance: _mol
Mass: _kg; _gm=.001 kg; _mg=1e-6 kg; _tonne=1000 kg; _mton=1000 kg; _lb=.45359237 kg;
  _oz=.0625 lb; _ton=2000 lb; _tonUK=2240 lb; _slug=14.593902937206 kg; _amu=1.66053904e-27 kg
Force: _N=1 kg m s-2; _dyne=1e-5 N; _kgf=9.80665 N; _lbf=4.4482216152605 N; _tonf=2000 lbf
Energy: _J=1 N m; _kJ=1000 J; _cal=4.1868 J; _kcal=1000 cal; _Btu=1055.05585262 J; _erg=1e-7 J;
  _eV=1.6021766208e-19 J; _ftlb=1 ft lbf; _kWh=3600000 J; _latm=101.325 J
Power: _W=1 J s-1; _kW=1000 W; _hp=550 ftlb s-1
Pressure: _Pa=1 N m-2; _kPa=1000 Pa; _atm=101325 Pa; _bar=100000 Pa; _psi=1 lbf in-2;
  _torr=133.32236842105 Pa; _mmHg=133.322387415 Pa; _inHg=25.4 mmHg; _mmH2O=9.80665 Pa;
  _inH2O=25.4 mmH2O
Viscosity, kinematic: _St=1e-4 m2 s-1
Viscosity, dynamic: _P=.1 Pa s
Frequency: _Hz=1 s-1; _kHz=1000 Hz; _MHz=1e6 Hz; _GHz=1e9 Hz
Electric current: _A; _kA=1000 A; _mA=.001 A; _μA=1e-6 A
Charge: _coul=1 A s
Potential: _V=1 W A-1; _volt=1 V; _kV=1000 V; _mV=.001 V
Resistance: _Ω=1 V A-1; _ohm=1 Ω; _kΩ=1000 Ω; _MΩ=1e6 Ω
Conductance: _siemens=1 A V-1; _mho=1 siemens; _mmho=.001 siemens; _μmho=1e-6 siemens
Capacitance: _F=1 coul V-1; _μF=1e-6 F; _nF=1e-9 F; _pF=1e-12 F
Magnetic field strength: _Oe=79.577471545948 A m-1
Magnetic flux: _Wb=1 V s
Magnetic flux density: _T=1 Wb m-2; _Gs=1e-4 T
Inductance: _henry=1 Wb A-1; _mH=.001 henry; _μH=1e-6 henry; _nH=1e-9 henry
"""
_CONSTANTS = """
_c=299792458 m s-1; _Cc=8987551787.3682 m F-1; _Fc=96485.33289 coul mol-1; _g=9.80665 m s-2;
_Gc=6.67408e-11 m3 kg-1 s-2; _h=6.62607004e-34 J s; _k=1.38064852e-23 J °K-1;
_μ0=1.2566370614359e-6 N A-2; _μb=9.274009994e-24 J m2 Wb-1; _Me=9.10938356e-31 kg;
_Mμ=1.883531594e-28 kg; _Mn=1.674927471e-27 kg; _Mp=1.672621898e-27 kg;
_Na=6.022140857e23 mol-1; _q=1.6021766208e-19 coul; _Rb=5.2917721067e-11 m;
_Rc=8.3144598 J mol-1 °K-1; _Rdb=10973731.568508 m-1; _Re=2.8179403227e-15 m;
_u=1.66053904e-27 kg; _Vm=.022413962 m3 mol-1; _ε0=8.8541878176204e-12 F m-1;
_σ=5.670367e-8 W m-2 °K-4; _Φ0=2.067833831e-15 Wb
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
        "_Φ0": "Magnetic flux quantum",
    }
)
# The units a result is shown in when it fits one exactly
_NAMED = ("_N", "_J", "_W", "_Pa", "_coul", "_V", "_Ω", "_siemens", "_F", "_Wb", "_T", "_henry")


def _factor(text: str, known: dict[str, Unit]) -> Unit:
    """`m2` or `s-1`: a unit, and its power if it has one."""
    if (whole := known.get(f"_{text}")) is not None:
        return whole
    name = text.rstrip("0123456789").removesuffix("-")
    unit, power = known[f"_{name}"], int(text[len(name) :])
    return Unit(unit.size**power, tuple(each * power for each in unit.powers))


def _read(entries: str, known: dict[str, Unit]) -> list[str]:
    names: list[str] = []
    for entry in entries.split(";"):
        name, _, definition = " ".join(entry.split()).partition("=")
        names.append(name)
        if not definition:  # a base unit, or a temperature, already known
            continue
        number, *factors = definition.split()
        size, powers = Fraction(number), (0,) * len(BASE)
        for factor in factors:
            unit = _factor(factor, known)
            size *= unit.size
            powers = tuple(a + b for a, b in zip(powers, unit.powers, strict=True))
        known[name] = Unit(size, powers)
    return names


def _table() -> tuple[dict[str, Unit], dict[str, tuple[str, ...]]]:
    known = {
        name: Unit(Fraction(1), tuple(int(at == place) for at in range(len(BASE))))
        for place, name in enumerate(BASE)
    }
    kinds: dict[str, tuple[str, ...]] = {}
    for line in _KINDS.replace("\n  ", " ").strip().splitlines():
        kind, _, entries = line.partition(": ")
        kinds[kind] = tuple(_read(entries, known))
    _read(_CONSTANTS, known)
    return known, kinds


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
