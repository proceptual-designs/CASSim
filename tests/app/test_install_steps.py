# Requirements traced here: FR-PWA-001
"""CASSim > Install in Safari, which never offers an install prompt (Simon's iPad, 2026-12-17):
the item is enabled there and shows the steps to install from Safari's own Share button or File
menu, in every app (SDD-15 section 5)."""

from types import SimpleNamespace
from typing import cast

import pytest

from cassim.app import about
from cassim.app.cassim_menu import AppMenu, Item, cassim_sections
from cassim.app.shell import BrowserOffers, Shell

APP = AppMenu()


def install_item(offers: BrowserOffers) -> Item:
    (item,) = [
        i for s in cassim_sections(offers, APP) for i in s if i.action in ("install", "uninstall")
    ]
    return item


class FakeShell(SimpleNamespace):
    def __init__(self, offers: BrowserOffers) -> None:
        prompted: list[str] = []
        super().__init__(
            offers=offers,
            done=[],
            prompted=prompted,
            bridge=SimpleNamespace(install=lambda: prompted.append("install")),
        )

    def notice(self, title: str, message: str) -> None:
        self.done.append((title, message))


def install(offers: BrowserOffers) -> FakeShell:
    shell = FakeShell(offers)
    Shell.install(cast("Shell", shell))
    return shell


@pytest.mark.parametrize("apple", ["iphone", "ipad", "ios-other", "mac-safari"])
def test_safari_enables_install_without_a_prompt(apple: str) -> None:
    """FR-PWA-001: an iPhone, an iPad (which says it is a Mac, told apart by its touch points),
    another browser on an iPhone or iPad, and Safari on a Mac have Install enabled."""
    item = install_item(BrowserOffers(apple_browser=apple))
    assert (item.label, item.action, item.enabled) == ("Install CASSim…", "install", True)


def test_no_install_anywhere_stays_greyed() -> None:
    """Desktop Firefox (no prompt, not Apple): greyed as before."""
    item = install_item(BrowserOffers())
    assert (item.action, item.enabled) == ("install", False)


def test_the_installed_app_still_offers_uninstall() -> None:
    offers = BrowserOffers(apple_browser="ipad", installed=True, standalone=True)
    item = install_item(offers)
    assert (item.label, item.action, item.enabled) == ("Uninstall CASSim…", "uninstall", True)
    assert offers.install_steps == ""


def test_a_fullscreen_tab_is_not_offered_the_steps() -> None:
    """Standalone without installed (a fullscreen tab) greys Install, as it did."""
    assert not install_item(BrowserOffers(apple_browser="iphone", standalone=True)).enabled


def test_the_browser_prompt_wins_where_there_is_one() -> None:
    """Chrome or Edge offers its own prompt: Install uses it, with no steps shown."""
    shell = install(BrowserOffers(installable=True, apple_browser="mac-safari"))
    assert (shell.prompted, shell.done) == (["install"], [])


def test_the_ipad_steps() -> None:
    """FR-PWA-001: the iPad's Share button is at the top of Safari."""
    shell = install(BrowserOffers(apple_browser="ipad"))
    assert shell.prompted == []
    [(title, message)] = shell.done
    assert title == "Install CASSim"
    assert "at the top of Safari" in message
    assert "Add to Home Screen" in message
    assert "Open as Web App" in message
    assert "CASSim then opens from its icon on the Home Screen" in message
    assert "{" not in message


def test_the_iphone_steps() -> None:
    [(_, message)] = install(BrowserOffers(apple_browser="iphone")).done
    assert "in the bar at the bottom of Safari" in message
    assert "tap ⋯ and then Share" in message
    assert "Add to Home Screen" in message


def test_another_browser_on_an_iphone_or_ipad() -> None:
    """Chrome, Firefox or Edge on iOS: their own Share button, or Safari."""
    [(_, message)] = install(BrowserOffers(apple_browser="ios-other")).done
    assert "the browser's Share button" in message
    assert "open this page in Safari and choose Install CASSim… there" in message


def test_mac_safari_adds_to_the_dock() -> None:
    [(title, message)] = install(BrowserOffers(apple_browser="mac-safari")).done
    assert title == "Install CASSim"
    assert message.startswith("In Safari's menu bar, choose File, then Add to Dock, then Add.")
    assert "{" not in message


def test_nothing_happens_where_nothing_installs() -> None:
    shell = install(BrowserOffers())
    assert (shell.prompted, shell.done) == ([], [])


@pytest.mark.parametrize(
    ("bundle_name", "product"),
    [("tin", "CASSim Noether"), ("sci", "CASSim-Sci")],
)
def test_a_single_app_site_uses_its_own_name(
    monkeypatch: pytest.MonkeyPatch, bundle_name: str, product: str
) -> None:
    monkeypatch.setattr(about.bundle, "NAME", bundle_name)
    monkeypatch.setattr(about.bundle, "SOURCE", product)
    offers = BrowserOffers(apple_browser="ios-other")
    assert install_item(offers).label == f"Install {product}…"
    [(title, message)] = install(offers).done
    assert title == f"Install {product}"
    assert f"choose Install {product}… there" in message
    assert f"{product} then opens" in message
