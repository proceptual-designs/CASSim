# Requirements traced here: FR-CAT-002, FR-CAT-004
"""The Catalog's Math functions tab."""

from cassim.device.menu import MenuItem
from cassim.devices.nspire.menus import CATALOG

TAB = CATALOG.items[1]


def leaves(item: MenuItem) -> list[MenuItem]:
    if not item.items:
        return [item]
    return [leaf for each in item.items for leaf in leaves(each)]


def test_the_functions_are_by_topic() -> None:
    assert [item.label for item in TAB.items] == [
        "Number",
        "Angle",
        "List",
        "Matrix",
        "Algebra",
        "Trigonometry",
        "Hyperbolic",
        "Calculus",
        "Probability",
        "Statistics",
        "Finance",
        "Test",
        "Base",
        "Functions & programs",
        "String",
        "Math operators",
    ]  # emulator run 14, R14-BQ5a


def test_a_topic_is_in_the_devices_order() -> None:
    topics = {item.label: [each.label for each in item.items] for item in TAB.items}
    assert topics["Calculus"][:3] == ["Derivative", "Derivative at a point", "Integral"]
    assert topics["Calculus"][-3:] == [
        "Differential equation solver",
        "Implicit differentiation",
        "Numerical calculations",
    ]
    assert topics["Algebra"][5:8] == [
        "Numerical solve",
        "Solve system of equations",
        "Polynomial tools",
    ]
    assert topics["Hyperbolic"][0] == "Hyperbolic sine"
    assert topics["Hyperbolic"][-1] == "Inverse hyperbolic cotangent"
    assert topics["Probability"][-1] == "Distributions"
    assert topics["Statistics"] == [
        "Stat calculations",
        "List math",
        "List operations",
        "Distributions",
        "Confidence intervals",
        "Stat tests",
    ]


def test_the_units_are_in_the_devices_order() -> None:
    """Emulator run 14, R14-BQ5."""
    units = CATALOG.items[2].items
    assert [item.label for item in units[:4]] == [
        "Conversion assistant",
        "Conversion symbol (▶)",
        "Constants",
        "Length",
    ]
    assert [item.label for item in units[3].items][:3] == ["_Ang", "_au", "_cm"]
    (temperature,) = (item for item in units if item.label == "Temperature")
    assert [item.label for item in temperature.items] == [
        "tmpCnv(",
        "ΔtmpCnv(",
        "_°C",
        "_°F",
        "_°K",
        "_°R",
    ]


def test_every_item_types_something() -> None:
    """So each works on every page: a wizard or a command belongs to one page's menu."""
    for item in leaves(TAB):
        assert item.enabled, item.label
        assert item.action in ("insert", "insert_linear", "template"), item.label
        assert item.arg, item.label


def test_digits_still_switch_tabs() -> None:
    assert [item.key for item in CATALOG.items] == ["1", "2", "3", "4", "5", "6"]
    assert not any(item.key for item in TAB.items)
