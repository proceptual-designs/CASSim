# Requirements traced here: FR-CAT-004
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
        "Algebra",
        "Calculus",
        "Probability",
        "Statistics",
        "Matrix & vector",
        "Finance",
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
