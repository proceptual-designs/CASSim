"""The all-in-one Home shell.

FR-PROF-010, FR-PROF-011, FR-PROF-012, FR-PROF-013, FR-PROF-014, FR-PROF-015,
FR-PROF-016, FR-PROF-017, FR-PROF-018, NFR-PERF-007.
"""

from __future__ import annotations

import asyncio
import base64
import json
import zlib
from types import SimpleNamespace
from typing import Any, cast

import flet as ft
import pytest
from tests.devices.nspire.test_splitter_drag import handheld_app

from cassim.app import main as app_main
from cassim.app.appearance import Appearance
from cassim.app.home import WELCOME, Home, HomeChoice, home_choices, welcome_fits
from cassim.app.main import Application, shared_device, startup_device
from cassim.app.shell import BrowserOffers
from cassim.app.theme import DARK, LIGHT
from cassim.devices.nspire.ui.app import cassim_items, nspire_menu
from cassim.devices.nspire.ui.state import Mode


def fragment(device: str) -> str:
    raw = json.dumps({"device": device, "name": "Shared"}).encode()
    return "/" + "doc=" + base64.urlsafe_b64encode(zlib.compress(raw)).decode().rstrip("=")


def test_home_lists_all_choices_and_only_enables_bundled_apps() -> None:
    choices = home_choices(("nspire", "pseudocode"))
    assert [choice.title for choice in choices] == [
        "Noether",
        "Cauchy",
        "Pascal",
        "Pseudocode & Python",
        "Scientific",
        "Advanced scientific",
    ]
    assert [choice.available for choice in choices] == [True, False, False, True, False, False]


def test_home_names_each_cas_app_by_its_own_name_and_the_calculator_it_follows() -> None:
    """NFR-LEG-002, decision 0048: a CAS app's tile has CASSim's own name; the maker's product
    name is only in its hint, which says the app is in that calculator's style."""
    choices = {choice.id: choice for choice in home_choices(("nspire", "classpad"))}
    expected = {
        "nspire": ("Noether", "TI-Nspire CAS-style"),
        "classpad": ("Cauchy", "Casio ClassPad-style"),
        "prime": ("Pascal", "HP Prime-style"),
    }
    for device_id, (name, hint) in expected.items():
        assert (choices[device_id].title, choices[device_id].hint) == (name, hint)
        assert hint.endswith("-style")
    for choice in choices.values():
        for maker_name in ("Nspire", "ClassPad", "Classpad", "Prime", "TI-", "Casio", "HP "):
            assert maker_name not in choice.title
    assert "Six calculator models" in choices["scientific"].hint


def test_home_uses_the_published_app_icon() -> None:
    """FR-PWA-001: Home and the installed app use the same bundle-specific icon artwork."""
    mark = Home._mark()
    assert isinstance(mark, ft.Image)
    assert mark.src == "icons/icon-192.png"
    assert (app_main.ASSETS / mark.src).is_file()  # a local run draws it too


def test_desktop_window_gets_the_cassim_icon(monkeypatch: pytest.MonkeyPatch) -> None:
    """FR-PWA-001: the desktop window shows CASSim's icon, not Flet's; a browser tab takes
    favicon.png from the assets instead."""
    started: list[Any] = []
    monkeypatch.setattr(app_main.ft, "run", lambda start, **_: started.append(start))

    async def no_app(_page: object, **_options: object) -> None:
        return None

    monkeypatch.setattr(app_main, "main", no_app)
    assert (app_main.ASSETS / app_main.WINDOW_ICON).is_file()
    assert (app_main.ASSETS / "favicon.png").is_file()

    for web, expected in ((False, app_main.WINDOW_ICON), (True, None)):
        page = SimpleNamespace(window=SimpleNamespace(icon=None))
        app_main.run(web=web)
        asyncio.run(started.pop()(page))
        assert page.window.icon == expected


def test_light_home_cards_are_not_coloured_like_dark_keypad_keys() -> None:
    """FR-PROF-011/017: the Home cards follow the shell theme instead of the keypad."""
    shell = FakeShell()
    home = Home(cast(Any, shell), lambda _item: None)
    home.card_width = 560
    choice = HomeChoice("nspire", "Noether", "TI-Nspire CAS-style", True)

    home.appearance = Appearance("Dark")
    dark = cast(ft.Button, home._card(choice))
    home.appearance = Appearance("Light")
    light = cast(ft.Button, home._card(choice))

    assert dark.style is not None
    assert light.style is not None
    assert dark.style.bgcolor == DARK.home_card
    assert light.style.bgcolor == LIGHT.home_card
    assert light.style.bgcolor != DARK.key
    assert WELCOME == "Hi! Choose a CAS Calculator or other tool to start"


def test_a_normal_launch_of_the_all_bundle_always_opens_home() -> None:
    assert startup_device("/", "all", ("nspire", "pseudocode")) is None
    assert startup_device("/removed", "all", ("nspire", "pseudocode")) is None


def test_single_device_bundles_bypass_home() -> None:
    assert startup_device("/", "tin", ("nspire",)) == "nspire"
    assert startup_device("/classpad", "tin", ("nspire",)) == "nspire"


@pytest.mark.parametrize("route", ["/pseudocode", "/app/pseudocode"])
def test_direct_app_route_opens_that_device(route: str) -> None:
    assert startup_device(route, "all", ("nspire", "pseudocode")) == "pseudocode"


@pytest.mark.parametrize(
    ("route", "device_id"),
    [
        ("/app/noether", "nspire"),
        ("/noether", "nspire"),
        ("/app/nspire", "nspire"),
        ("/nspire", "nspire"),
        ("/app/cauchy", "classpad"),
        ("/cauchy", "classpad"),
        ("/app/classpad", "classpad"),
        ("/classpad", "classpad"),
        ("/app/sci", "scientific"),
    ],
)
def test_an_app_link_takes_the_apps_name_or_its_id(route: str, device_id: str) -> None:
    """Decision 0048: `#/app/noether` and `#/cauchy` open the app, and the old links still do."""
    available = ("nspire", "classpad", "scientific")
    assert startup_device(route, "all", available) == device_id


def test_the_app_option_takes_the_apps_name_too() -> None:
    assert startup_device("/", "all", ("nspire", "classpad"), "cauchy") == "classpad"


def test_direct_app_option_opens_that_device() -> None:
    assert startup_device("/", "all", ("nspire", "pseudocode"), "pseudocode") == "pseudocode"


def test_share_link_opens_its_device() -> None:
    route = fragment("pseudocode")
    assert shared_device(route) == "pseudocode"
    assert startup_device(route, "all", ("nspire", "pseudocode")) == "pseudocode"


def test_debug_route_still_opens_the_first_device_for_existing_e2e_flows() -> None:
    assert startup_device("/debug", "all", ("nspire",)) == "nspire"


class FakePage(SimpleNamespace):
    def __init__(self) -> None:
        super().__init__(controls=[])

    def run_task(self, handler: Any, *args: object) -> None:
        asyncio.run(handler(*args))


class FakeShell:
    def __init__(self) -> None:
        self.writes: list[tuple[str, str]] = []
        self.route = "/"
        self.page: ft.Page = cast("ft.Page", FakePage())
        self.available_devices: tuple[str, ...] = ()
        self.home: Any = None
        self.device: object | None = None
        self.appearance = Appearance()

    async def read_global(self, key: str) -> str | None:
        pytest.fail(f"startup read {key}")

    def write_global(self, key: str, value: str) -> None:
        self.writes.append((key, value))

    def select(self, device: object) -> None:
        self.device = device

    async def text_toolbar(self, wanted: bool) -> None:
        self.toolbar = wanted


class FakeHome:
    started = 0

    def __init__(self, shell: FakeShell, choose: Any) -> None:
        self.shell = shell
        self.choose = choose

    async def start(self) -> None:
        FakeHome.started += 1


class FakeMounted:
    def __init__(self) -> None:
        self.options: dict[str, object] | None = None
        self.unmounted = 0

    async def start(self, **options: object) -> None:
        self.options = options

    def unmount(self) -> None:
        self.unmounted += 1


def test_first_visit_draws_home_without_loading_a_device(monkeypatch: pytest.MonkeyPatch) -> None:
    shell = FakeShell()
    monkeypatch.setattr("cassim.app.main.Home", FakeHome)
    monkeypatch.setattr("cassim.app.main.devices.load", lambda _: pytest.fail("device loaded"))
    monkeypatch.setattr("cassim.app.main.import_module", lambda _: pytest.fail("UI imported"))
    app = Application(shell.page, shell=cast(Any, shell), available=("nspire",))
    FakeHome.started = 0

    asyncio.run(app.start())

    assert FakeHome.started == 1
    assert app.active is None


def test_selecting_an_app_loads_only_its_ui_and_records_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    shell = FakeShell()
    mounted = FakeMounted()
    device = SimpleNamespace(id="nspire", ui="cassim.devices.nspire.ui")
    monkeypatch.setattr("cassim.app.main.devices.load", lambda item: device)
    monkeypatch.setattr(
        "cassim.app.main.import_module",
        lambda name: SimpleNamespace(mount=lambda selected: mounted),
    )
    app = Application(shell.page, options={"view": "computer"}, shell=cast(Any, shell))

    asyncio.run(app.open_device("nspire"))

    assert shell.device is device
    assert mounted.options == {"view": "computer"}
    assert shell.writes == []


def test_unset_command_line_options_still_open_home(monkeypatch: pytest.MonkeyPatch) -> None:
    """`cassim --web` passes app=None, view=None and settings=None. They are not options: Home
    opens (it used to open the Nspire, whose start() then refused the `app` keyword)."""
    shell = FakeShell()
    monkeypatch.setattr("cassim.app.main.Home", FakeHome)
    monkeypatch.setattr("cassim.app.main.devices.load", lambda _: pytest.fail("device loaded"))
    app = Application(
        shell.page,
        options={"app": None, "view": None, "settings": None},
        shell=cast(Any, shell),
        available=("nspire", "scientific"),
    )
    FakeHome.started = 0
    asyncio.run(app.start())
    assert FakeHome.started == 1


def test_the_app_option_chooses_the_device_but_is_not_passed_to_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`cassim --app scientific`: the device opens and its start() gets only view options."""
    shell = FakeShell()
    mounted = FakeMounted()
    device = SimpleNamespace(id="scientific", ui="cassim.devices.scientific.ui")
    monkeypatch.setattr("cassim.app.main.devices.load", lambda _item: device)
    monkeypatch.setattr(
        "cassim.app.main.import_module",
        lambda name: SimpleNamespace(mount=lambda selected: mounted),
    )
    app = Application(
        shell.page,
        options={"app": "scientific", "view": None},
        shell=cast(Any, shell),
        available=("nspire", "scientific"),
    )
    asyncio.run(app.start())
    assert shell.device is device
    assert mounted.options == {}


def test_a_direct_debug_launch_is_not_remembered(monkeypatch: pytest.MonkeyPatch) -> None:
    shell = FakeShell()
    shell.route = "/debug"
    mounted = FakeMounted()
    device = SimpleNamespace(id="nspire", ui="cassim.devices.nspire.ui")
    monkeypatch.setattr("cassim.app.main.devices.load", lambda _item: device)
    monkeypatch.setattr(
        "cassim.app.main.import_module",
        lambda _name: SimpleNamespace(mount=lambda _shell: mounted),
    )
    app = Application(shell.page, shell=cast(Any, shell), available=("nspire",))

    asyncio.run(app.start())

    assert app.active is mounted
    assert shell.writes == []


def test_home_menu_action_is_only_added_for_the_all_in_one_app() -> None:
    regular = cassim_items(BrowserOffers(), nspire_menu(view=Mode.HANDHELD))
    with_home = cassim_items(BrowserOffers(), nspire_menu(view=Mode.HANDHELD, home=True))
    assert all(item.arg != "home" for item in regular)
    assert with_home[0].label == "Home"
    assert with_home[0].arg == "home"


def test_single_device_controller_does_not_offer_home() -> None:
    shell = FakeShell()
    app = Application(
        shell.page,
        shell=cast(Any, shell),
        bundle_name="tin",
        available=("nspire",),
    )
    assert shell.home is None
    assert app.bundle_name == "tin"


def test_nspire_dispatches_home_without_importing_app_selection() -> None:
    app, _ = handheld_app()
    selected: list[bool] = []
    app.shell.home = lambda: selected.append(True)

    app.show_dialog("home")

    assert selected == [True]


def test_home_menu_offers_appearance_for_every_app() -> None:
    """SDD-15 section 4.1: Home's CASSim menu has Appearance… (the shared theme), and no
    Settings that wrote another app's settings."""
    shell = FakeShell()
    cast(Any, shell).update_label = "Check for updates"
    home = Home(cast(Any, shell), lambda _item: None)
    labels = [
        item.content
        for item in home.refresh_cassim_menu().controls
        if isinstance(item, ft.MenuItemButton)
    ]
    assert labels == [
        "Appearance…",
        "Install CASSim…",
        "Check for updates",
        "Offline: unknown",
        "Help (wiki)…",
        "About CASSim…",
    ]


def test_the_welcome_line_is_left_out_of_a_window_too_short_for_every_choice() -> None:
    """FR-PROF-011, FR-PROF-012: with six choices the last was cut off in a window 700 px
    high. The icon and the Choose an app row stay (Simon, 2026-11-30)."""
    assert welcome_fits(411, 784, 6)  # a phone, upright: two lines of welcome, and all six
    assert not welcome_fits(1100, 700, 6)  # a laptop's browser window
    assert welcome_fits(1100, 800, 6)
    assert welcome_fits(1100, 760, 6)  # one line of welcome in a wide window: it just fits
    assert welcome_fits(1100, 700, 5)
    assert not welcome_fits(844, 390, 6)  # a phone on its side


def test_opening_a_device_stops_home_redrawing_on_a_resize(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review 2026-12-01: Home's resize handler must not redraw Home while a device starts."""
    shell = FakeShell()
    mounted = FakeMounted()
    device = SimpleNamespace(id="nspire", ui="cassim.devices.nspire.ui")
    monkeypatch.setattr("cassim.app.main.devices.load", lambda item: device)
    monkeypatch.setattr(
        "cassim.app.main.import_module",
        lambda name: SimpleNamespace(mount=lambda selected: mounted),
    )
    monkeypatch.setattr(shell, "select", lambda selected: None, raising=False)
    app = Application(shell.page, options={}, shell=cast(Any, shell))
    app.available = ("nspire",)
    shell.page.on_resize = lambda _: pytest.fail("Home redrawn")
    asyncio.run(app.open_device("nspire"))
    assert shell.page.on_resize is None


def test_home_is_centred_in_the_window() -> None:
    """FR-PROF-011: the column centres its own children, so the frame around it must centre
    the column (Simon, 2026-12-01: Home sat at the left of a wide window)."""
    shell = FakeShell()
    page = shell.page
    page.width, page.height = 1600, 900
    page.add = page.controls.append  # ty: ignore[invalid-assignment]
    page.update = lambda: None  # ty: ignore[invalid-assignment]
    home = Home(cast(Any, shell), lambda _item: None)
    home.draw()
    frame = cast(ft.Container, home.control)
    assert frame.alignment == ft.Alignment.TOP_CENTER
    assert frame.expand


def test_home_shows_the_exact_build(monkeypatch: pytest.MonkeyPatch) -> None:
    """Home ends with the version, build date and commit, as About shows them, so a report can
    name the build (release structure, decision 0043)."""
    monkeypatch.setattr(
        "cassim.app.about.bundle.VERSIONS", {"CASSim": "0.3.0", "Build": "2026-12-03 · 1e6ba40"}
    )
    shell = FakeShell()
    page = shell.page
    page.width, page.height = 1600, 900
    page.add = page.controls.append  # ty: ignore[invalid-assignment]
    page.update = lambda: None  # ty: ignore[invalid-assignment]
    home = Home(cast(Any, shell), lambda _item: None)
    home.draw()
    column = cast(ft.Column, cast(ft.Container, home.control).content)
    last = cast(ft.Text, column.controls[-1])
    assert last.value.endswith("0.3.0 · 2026-12-03 · 1e6ba40")


def test_a_coming_soon_tile_keeps_its_hint() -> None:
    """Decision 0048 (Simon, 2026-12-07): Pascal's tile says which calculator it will follow,
    "HP Prime-style – coming soon", not just "Coming soon"."""
    home = Home(cast(Any, FakeShell()), lambda _item: None)
    home.card_width = 320
    card = home._card(HomeChoice("prime", "Pascal", "HP Prime-style", False))
    texts: list[str] = []

    def walk(control: object) -> None:
        if isinstance(control, ft.Text) and isinstance(control.value, str):
            texts.append(control.value)
        for name in ("content", "controls"):
            child = getattr(control, name, None)
            for item in child if isinstance(child, list) else [child]:
                if item is not None and not isinstance(item, str):
                    walk(item)

    walk(card)
    assert "HP Prime-style – coming soon" in texts
