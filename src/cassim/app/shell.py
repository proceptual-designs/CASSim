"""The shell: what belongs to the browser and the window, not to a calculator (decision 0032).

A device's UI is given one `Shell` when it is mounted and reaches the page, browser storage,
files, the clipboard, share links, notices, the About dialog, what the browser offers (install,
full screen) and its engine worker through it. The shell knows a device by its `Device` object
only; it never imports a device's package by name.
"""

from __future__ import annotations

import asyncio
import contextlib
import sys
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import flet as ft

from cassim import bundle
from cassim.app import about
from cassim.app.appearance import APPEARANCE_KEY, Appearance, flet_theme, load_appearance
from cassim.app.back import without_guard
from cassim.app.cutout import CUTOUT_KEY, read_avoid
from cassim.app.orientation import OFF, ON, TURN_KEY, TurnField, read_turn, unavailable_reason
from cassim.app.sizes import page_is_phone
from cassim.app.spare_engine import POLICY, SPARE_ENGINE_KEY, SpareChoice, SpareField, read_choice
from cassim.app.theme import DARK

if TYPE_CHECKING:
    from cassim.app.back import BackButton
    from cassim.app.web import Bridge, TextStore
    from cassim.device.engine import Engine
    from cassim.devices import Device


@dataclass(frozen=True)
class BrowserOffers:
    """What the page reports the browser can do."""

    installable: bool = False
    can_fullscreen: bool = False
    standalone: bool = False  # already installed, or fullscreen
    in_fullscreen: bool = False
    installed: bool = False  # running as the installed app (not a fullscreen tab)
    fullscreen_display: bool = False  # the installed app, fullscreen: the bars come and go
    touch: bool = False  # the main pointer is a finger: typing needs the on-screen keyboard
    # Which Apple browser the page is in ("iphone", "ipad", "ios-other", "mac-safari"; "" in any
    # other): Safari never offers an install prompt, so Install shows its steps (`INSTALL_STEPS`)
    apple_browser: str = ""
    safe_area: tuple[float, float, float, float] = (0, 0, 0, 0)  # top, right, bottom, left
    # A foldable's parts either side of its fold (x, y, width, height; none elsewhere) and its
    # posture, from the Viewport Segments and Device Posture APIs (`cassim.app.fold`)
    segments: tuple[tuple[float, float, float, float], ...] = ()
    posture: str = ""
    offline_state: str = "unsupported"
    offline_message: str = "Offline status is unavailable."
    offline_retry: bool = False
    update_ready: bool = False
    update_fetching: bool = False

    @property
    def update_label(self) -> str:
        if self.update_ready:
            return "Reload to update"
        if self.update_fetching:
            return "Fetching update…"
        return "Check for updates"

    @property
    def needs_attention(self) -> bool:
        return self.offline_state in ("unavailable", "update_failed") or self.update_ready

    @property
    def install_steps(self) -> str:
        """The steps Install shows where the browser installs from its own menu (Safari on an
        iPhone, iPad or Mac, and the other browsers of an iPhone or iPad), with {product} to
        fill in; "" where the browser offers its own prompt, or offers no install, or this
        already is the installed app."""
        if self.installable or self.standalone:
            return ""
        return INSTALL_STEPS.get(self.apple_browser, "")

    @property
    def can_install(self) -> bool:
        """CASSim > Install is enabled: the browser's prompt is ready, or there are steps."""
        return self.installable or bool(self.install_steps)


# Safari has no install prompt (no `beforeinstallprompt`): it installs from its own Share
# button or File menu, so Install says how (FR-PWA-001). An iPad's Safari says it is a Mac; the
# page tells it apart by its touch points (`appleBrowser` in tools/publish.py).
_HOME_SCREEN_STEPS = (
    "{share}\n"
    "2. Tap Add to Home Screen (scroll down the list if you do not see it).\n"
    "3. Leave Open as Web App on, if it is shown, and tap Add.\n\n"
    "{{product}} then opens from its icon on the Home Screen, in its own window, and works "
    "offline."
)
INSTALL_STEPS = {
    "iphone": _HOME_SCREEN_STEPS.format(
        share="1. Tap the Share button (a square with an arrow pointing up) in the bar at the "
        "bottom of Safari. If the bar shows ⋯ instead, tap ⋯ and then Share."
    ),
    "ipad": _HOME_SCREEN_STEPS.format(
        share="1. Tap the Share button (a square with an arrow pointing up) at the top of "
        "Safari, beside the address. If it is not there, tap ⋯ and then Share."
    ),
    "ios-other": _HOME_SCREEN_STEPS.format(
        share="1. Tap the browser's Share button (a square with an arrow pointing up), in the "
        "address bar or the browser's menu."
    )
    + "\n\nIf this browser has no Add to Home Screen, open this page in Safari and choose "
    "Install {product}… there.",
    "mac-safari": (
        "In Safari's menu bar, choose File, then Add to Dock, then Add.\n\n"
        "{product} then opens in its own window from the Dock or Launchpad, and works offline. "
        "This needs Safari 17 or later (macOS Sonoma)."
    ),
}


# A web app cannot remove itself: the browser or the system does it, so Uninstall says how.
UNINSTALL_STEPS = (
    "A web app cannot remove itself; your device does it. Your saved documents stay in this "
    "browser until you clear the site's data.\n\n"
    "• Android: touch and hold the {product} icon, then Uninstall (or App info, Uninstall).\n"
    "• Chrome or Edge on a computer: in the {product} window, open the ⋮ menu, then Uninstall "
    "{product}.\n"
    "• Chromebook: right-click {product} in the launcher, then Uninstall.\n"
    "• iPhone or iPad: touch and hold the {product} icon, then Remove App.\n"
    "• Mac (added from Safari): drag {product} from the Applications folder in your home "
    "folder to the Bin."
)

# CASSim > Check for updates: what the page found, by its answer (see `checkUpdate` in
# tools/publish.py).
UPDATE_TITLE = "Check for updates"
OFFLINE_TITLE = "Offline status"
LINK_PRIVACY = "It stays in the link and is never sent to a server."
UPDATE_MESSAGES = {
    "downloading": (
        "A new version is downloading. Reload to update will appear in the {product} menu."
    ),
    "ready": "A new version is ready. Choose Reload to update in the {product} menu to use it.",
    "offline": "{product} could not reach its site. Check the connection and try again.",
    "unsupported": "This copy of {product} cannot check for updates.",
}


# File types the picker of every browser knows by their extension. Safari on an iPhone or iPad
# greys out a file whose extension it does not know (`.cassim`, `.pseudo`) when the picker filters
# by extension, so it is not asked to filter for those (decision 0049): the app checks what it
# reads anyway. An iPad's Safari says it is a Mac, so Macs are treated the same way.
# An Android phone can hold the clipboard read for a prompt it never shows (Pixel, 2026-12-21).
# Elsewhere the browser asks and the user needs time to answer (Chrome's prompt, Safari's Paste).
PASTE_TIMEOUT = 1.5
PASTE_ANSWER_TIMEOUT = 30.0
KNOWN_EXTENSIONS = frozenset({"csv", "xlsx", "json", "txt"})
APPLE_PLATFORMS = (ft.PagePlatform.IOS, ft.PagePlatform.MACOS)
HANDHELD_PLATFORMS = (ft.PagePlatform.ANDROID, ft.PagePlatform.IOS)


def picker_filter(
    extensions: tuple[str, ...], platform: object, web: bool
) -> tuple[ft.FilePickerFileType, list[str] | None]:
    """The file type and extensions to give the browser's file picker for `extensions`: every
    file in Safari on Apple devices when one of them is a type it may not know, else a filter."""
    if web and platform in APPLE_PLATFORMS and not set(extensions) <= KNOWN_EXTENSIONS:
        return ft.FilePickerFileType.ANY, None
    return ft.FilePickerFileType.CUSTOM, list(extensions)


def update_message(result: str) -> str:
    if result == "current":
        version = about.bundle.VERSIONS.get("CASSim") or about.version_line({})
        return f"{about.installed_name()} {version} from {about.bundle.SOURCE} is up to date."
    return UPDATE_MESSAGES.get(result, UPDATE_MESSAGES["offline"]).format(
        product=about.installed_name()
    )


def about_dialog(page: ft.Page) -> None:
    """About CASSim: which edition this is, the disclaimer, privacy, licence, help, notices and
    versions (NFR-LEG-002, -003)."""

    def heading(text: str) -> ft.Text:
        return ft.Text(text, weight=ft.FontWeight.BOLD)

    notices = [ft.Text(f"{n.name} ({n.licence}): {n.use}", size=12) for n in about.notices()]
    body = ft.Column(
        [
            ft.Text(about.SUMMARY, weight=ft.FontWeight.BOLD),
            ft.Text(about.edition(), selectable=True, weight=ft.FontWeight.BOLD),
            ft.Text(about.DISCLAIMER),
            heading("Privacy"),
            ft.Text(about.PRIVACY),
            heading("Licence"),
            ft.Text(about.LICENCE),
            heading("Help"),
            ft.Text(about.HELP, selectable=True),
            ft.Text(about.CONTACT, selectable=True),
            heading("Third-party software and fonts"),
            *notices,
            heading("Version"),
            ft.Text(about.build_info(), selectable=True, size=12),
        ],
        tight=True,
        spacing=8,
        scroll=ft.ScrollMode.AUTO,
        width=420,
    )
    page.show_dialog(
        ft.AlertDialog(
            title=ft.Text(f"About {about.installed_name()}"),
            content=body,
            actions=[ft.TextButton("OK", on_click=lambda _: page.pop_dialog())],
        )
    )


def make_bridge(changed: Callable[[], None]) -> Bridge | None:
    """The channel to the page, in the browser only."""
    if sys.platform != "emscripten":
        return None
    from cassim.app.web import Bridge  # noqa: PLC0415

    return Bridge(changed)


def make_text_store() -> TextStore | None:
    """IndexedDB, in the browser only."""
    if sys.platform != "emscripten":
        return None
    from cassim.app.web import TextStore  # noqa: PLC0415

    return TextStore()


class Shell:
    """The browser's services for one mounted device."""

    def __init__(self, page: ft.Page, device: Device | None = None) -> None:
        self.page = page
        page.theme = page.dark_theme = flet_theme()
        self.device = device
        self.available_devices: tuple[str, ...] = tuple(bundle.DEVICES)
        self.home: Callable[[], None] | None = None
        self.open_device_callback: Callable[[str], object] | None = None
        self.theme = DARK
        self.appearance = Appearance()  # the shared theme choice; `load_appearance` reads it
        self.appearance_saved = False  # a theme was saved in this browser
        # Set by the device's UI: called when what the browser offers changes (Install appears).
        self.changed: Callable[[], None] = lambda: None
        # Set by the device's UI: whether its work has changes not saved, so Reload asks first.
        self.has_unsaved: Callable[[], bool] = lambda: False
        # Set by the device's UI: its Export, offered when the storage refuses its work
        self.export_work: Callable[[], Coroutine[Any, Any, None]] | None = None
        self._writing = 0  # texts on their way to the storage
        self._refused: set[str] = set()  # keys whose last write the storage refused
        self._reports = 0  # how many times the person has been told so
        self._unread: set[str] = set()  # keys the storage would not read, saved or not
        # Keys never written over, by the key of the kept work that could not be read
        self._held: dict[str, str] = {}
        # Set by the device's UI (and Home): close the topmost thing it has open (a dialog on its
        # screen, a device menu, a panel over it, its keyboard) for Back; False if none is open.
        self.close_topmost: Callable[[], bool] = lambda: False
        self.back: BackButton | None = None  # the page's Back (`cassim.app.back`), from main
        self.toolbar_applied = (False, False)  # (wanted, touch) when `text_toolbar` last ran
        self.bridge = make_bridge(self._offers_changed)
        if self.bridge is not None:  # the spare engine follows what the page reports
            POLICY.memory = lambda: self.bridge.memory if self.bridge is not None else None
            POLICY.handheld = self.handheld
        self.clipboard = ft.Clipboard()
        self.files = ft.FilePicker()
        self.prefs = ft.SharedPreferences()
        self.launcher = ft.UrlLauncher()
        self.context_menu = ft.BrowserContextMenu()
        page.services.extend(
            [self.clipboard, self.files, self.prefs, self.launcher, self.context_menu]
        )
        self.texts = make_text_store()  # IndexedDB in the browser; None on the desktop
        # "Turn with the phone" (`cassim.app.orientation`): off keeps the installed app upright
        self.turn_with_phone = False
        # "Avoid cutout" (`cassim.app.cutout`): off draws an installed phone's app under the
        # camera cutout; read with the appearance, which every app loads before it lays out
        self.avoid_cutout = False
        if self.bridge is not None:  # the page locks the orientation: tell it the choice
            page.run_task(self.load_turn_with_phone)

    @property
    def active_device(self) -> Device:
        """The selected device; Home and shell services do not need one."""
        if self.device is None:
            msg = "no device is mounted"
            raise RuntimeError(msg)
        return self.device

    def select(self, device: Device) -> None:
        """Mount `device`'s storage namespace and engine behind this shell."""
        self.device = device

    def _offers_changed(self) -> None:
        self.changed()  # looked up when called: the device's UI sets it after the shell is made
        touch = self.bridge is not None and self.bridge.touch
        if touch != self.toolbar_applied[1]:  # the page reports touch after the app has opened
            self.page.run_task(self.text_toolbar, self.toolbar_applied[0])

    def run_task(self, handler: Callable[..., Coroutine[Any, Any, Any]], *args: object) -> None:
        self.page.run_task(handler, *args)

    # ---- storage: texts by key, each device under its own prefix (FR-PROF-004) ---------------

    async def read(self, key: str) -> str | None:
        """The text saved under `key`. In the browser it is in IndexedDB; a text saved by an
        earlier build is still in localStorage and is read from there until it is next written."""
        return await self.read_global(self.active_device.storage + key)

    async def read_global(self, full: str) -> str | None:
        """Read a shell-wide storage key without adding a device namespace."""
        if self.texts is not None:
            found = await self._found(self.texts, full)
            if found is not None:
                return found
        saved = await self.prefs.get(full)
        return saved if isinstance(saved, str) else None

    async def _found(self, texts: TextStore, full: str) -> str | None:
        """The stored text, or None. A read that fails is tried again, as the fault may pass,
        unless others have failed for good; `read_failed` then tells it from a missing text."""
        waits = (0.0,) if self._unread else (0.05, 0.2, 0.0)
        for wait in waits:
            try:
                found = await texts.get(full)
            except Exception as error:
                print(f"CASSIM: STORAGE read {error}", flush=True)
                await asyncio.sleep(wait)
            else:
                self._unread.discard(full)
                return found
        self._unread.add(full)
        return None

    def read_failed(self, key: str) -> bool:
        """Whether the last `read` of `key` failed, so that its None does not mean "nothing
        saved"."""
        return self.active_device.storage + key in self._unread

    async def read_kept(self, key: str, *also: str) -> str | None:
        """The open work kept under `key` for a reload. If the storage will not read it, the
        user is told, and neither it nor what goes with it (`also`) is written over: only once
        it is read, and there is nothing in it, are writes to those keys kept again
        (NFR-REL-003)."""
        text = await self.read(key)
        prefix = self.active_device.storage
        self._release(prefix + key)
        if not self.read_failed(key):
            return text
        self._held.update(dict.fromkeys((prefix + key, *(prefix + k for k in also)), prefix + key))
        self.notice(
            "Cannot read your last work",
            "This browser did not let CASSim read the work kept from last time. It has not been "
            "deleted: reload the page to try again. Until then, what you do here is not kept "
            "for next time unless you save or export it.",
        )
        return None

    def _release(self, kept: str) -> None:
        self._held = {key: by for key, by in self._held.items() if by != kept}

    async def _is_held(self, full: str) -> bool:
        """Whether writing `full` could lose kept work that has not been read."""
        kept = self._held.get(full)
        if kept is None or self.texts is None:
            return False
        if await self._found(self.texts, kept) is not None or kept in self._unread:
            return True
        self._release(kept)
        return False

    def write(self, key: str, text: str) -> None:
        self.write_global(self.active_device.storage + key, text)

    def write_global(self, full: str, text: str) -> None:
        """Write a shell-wide storage key without adding a device namespace. A write the
        browser refuses is reported (NFR-REL-003)."""

        async def put() -> None:
            try:
                if await self._is_held(full):
                    return
                if self.texts is None:
                    await self.prefs.set(full, text)
                else:
                    await self.texts.put(full, text)
                    await self.prefs.remove(full)  # an earlier build's copy, in localStorage
            except Exception as error:
                print(f"CASSIM: STORAGE write {error}", flush=True)
                self._report_storage(full)
            else:
                self._refused.discard(full)
            finally:
                self._writing -= 1

        self._writing += 1
        self.page.run_task(put)

    async def written(self, *keys: str) -> bool:
        """Wait for the writes on their way; whether these `keys` are kept (all, if none is
        named). A refusal of one of them is said again if nothing was said meanwhile: a Save
        that fails is never silent."""
        reports = self._reports
        while self._writing:
            await asyncio.sleep(0.02)
        if not keys:
            return not self._refused
        kept = self._refused.isdisjoint(self.active_device.storage + key for key in keys)
        if not kept and self._reports == reports:
            self.say_not_saved()
        return kept

    def _report_storage(self, full: str) -> None:
        """Say once, until what was refused is kept after all, that work is being lost."""
        told = bool(self._refused)
        self._refused.add(full)
        if not told:
            self.say_not_saved()

    def say_not_saved(self) -> None:
        """Say that work is being lost, and offer Export."""
        self._reports += 1
        message = (
            "This browser refused to save your work in CASSim: its storage may be full, or "
            "turned off (a private window, for example). Anything you do now is lost when "
            "this page closes."
        )
        if self.export_work is None:
            self.notice("Your work is not being saved", message)
        else:
            self.confirm(
                "Your work is not being saved",
                message + " Export keeps it in a file.",
                "Export",
                self.export_work,
            )

    def remove(self, key: str) -> None:
        """Forget the text saved under `key` (a deleted document)."""
        self.remove_global(self.active_device.storage + key)

    def remove_global(self, full: str) -> None:
        """Forget a shell-wide storage key."""
        self._refused.discard(full)  # nothing is lost by it any more

        async def drop() -> None:
            if self.texts is not None:
                await self.texts.delete(full)
            await self.prefs.remove(full)

        self.page.run_task(drop)

    async def remove_global_async(self, full: str) -> None:
        """Forget a shell-wide storage key and wait until it is persisted."""
        if self.texts is not None:
            await self.texts.delete(full)
        await self.prefs.remove(full)

    # ---- the shared theme (SDD-15 section 7) ----------------------------------------------------

    async def load_appearance(self) -> str:
        """Read the theme every app shares into `appearance`. Returns a message for the person
        when the saved theme was unreadable (Dark is used), else an empty string."""
        loaded = await load_appearance(self.read_global)
        self.avoid_cutout = read_avoid(await self.read_global(CUTOUT_KEY))
        self.appearance, self.appearance_saved = loaded.appearance, loaded.saved
        if loaded.migrated:
            # The Nspire's settings no longer hold the theme, so its next write would drop it.
            self.write_global(APPEARANCE_KEY, loaded.appearance.dumps())
        return loaded.error

    def save_appearance(self, appearance: Appearance) -> None:
        """Keep `appearance` as the theme for Home and every app."""
        self.appearance = appearance
        self.appearance_saved = True
        self.write_global(APPEARANCE_KEY, appearance.dumps())

    def toggle_avoid_cutout(self) -> bool:
        """CASSim > Avoid cutout: the other choice, kept for every app. Returns it; the app
        that asked lays itself out again (`cassim.app.cutout.insets`)."""
        self.avoid_cutout = not self.avoid_cutout
        self.write_global(CUTOUT_KEY, "on" if self.avoid_cutout else "off")
        return self.avoid_cutout

    # ---- the system clipboard -----------------------------------------------------------------

    def copy(self, text: str) -> None:
        self.page.run_task(self.clipboard.set, text)

    async def text_toolbar(self, wanted: bool) -> None:
        """On a touch screen, a long-press in a text field shows Flutter's own Cut, Copy and
        Paste toolbar where `wanted` (Pseudocode, Home): the browser's menu never shows over
        Flutter's fields there. The calculators keep the browser's, so their device-typed
        fields offer no Paste of their own (they paste through the device's keys)."""
        touch = self.bridge is not None and self.bridge.touch
        self.toolbar_applied = (wanted, touch)
        if not touch:
            return
        with contextlib.suppress(RuntimeError, TimeoutError):
            if wanted:
                await self.context_menu.disable()
            else:
                await self.context_menu.enable()

    async def pasted(self) -> str:
        """The system clipboard's text, or "" when the browser refuses or never answers (a
        phone may hold the read for a permission prompt that does not show): the caller then
        pastes from the device's own clipboard, so ctrl+v never hangs."""
        android = getattr(self.page, "platform", None) == ft.PagePlatform.ANDROID
        limit = PASTE_TIMEOUT if android else PASTE_ANSWER_TIMEOUT
        try:
            return await asyncio.wait_for(self.clipboard.get(), limit) or ""
        except TimeoutError, RuntimeError, ValueError:
            return ""

    # ---- files --------------------------------------------------------------------------------

    async def save_file(self, name: str, text: str, title: str = "Save document") -> None:
        """Download `text` as a file (FR-DOC-004)."""
        await self.save_bytes_file(name, text.encode("utf-8"), title)

    async def save_bytes_file(self, name: str, data: bytes, title: str) -> None:
        """Download a binary file through the platform's file picker."""
        await self.files.save_file(dialog_title=title, file_name=name, src_bytes=data)

    async def pick_file(
        self, extensions: tuple[str, ...], title: str = "Open document"
    ) -> str | None:
        """The text of a file the user picks, or None when nothing is picked. A file that is not
        text raises UnicodeDecodeError."""
        picked = await self.pick_file_bytes(extensions, title)
        return picked.decode("utf-8") if picked is not None else None

    async def pick_file_bytes(
        self, extensions: tuple[str, ...], title: str = "Open file"
    ) -> bytes | None:
        """The bytes of a file the user picks, or None when nothing is picked. The picker
        offers only `extensions`, except where a browser would grey out the files
        (`picker_filter`)."""
        file_type, allowed = picker_filter(
            extensions, getattr(self.page, "platform", None), bool(getattr(self.page, "web", False))
        )
        picked = await self.files.pick_files(
            dialog_title=title,
            file_type=file_type,
            allowed_extensions=allowed,
            with_data=True,
        )
        if not picked or picked[0].bytes is None:
            return None
        return picked[0].bytes

    # ---- links --------------------------------------------------------------------------------

    @property
    def route(self) -> str:
        """The route the app was opened at: the address's fragment (`#/doc=...`, a share link),
        else the page's route without Back's guard (`cassim.app.back`). The published site
        keeps Flet's path strategy, so the fragment is never the page's route there: it is read
        from the address the page was opened at, which `page.url` keeps."""
        url = getattr(self.page, "url", "") or ""
        if "#" in url:
            return url.partition("#")[2]
        return without_guard(self.page.route or "")

    def link(self, fragment: str) -> str:
        """The address of this page with `fragment`, for a share link (FR-DOC-007)."""
        # the dev server reports a socket URL
        base = (self.page.url or "").partition("#")[0].replace("ws", "http", 1)
        base = without_guard(base)  # a page reloaded at Back's guard has `?back=1`
        return f"{base.rstrip('/')}/#/{fragment}"

    def help(self, page: str = "") -> None:
        """Open the help site at `page` (an app's own page, or the help home)."""
        self.page.run_task(self.launcher.launch_url, about.WIKI_URL + page)

    # ---- Back (`cassim.app.back`) ------------------------------------------------------------

    def watch_menus(self, root: ft.Control | None = None) -> None:
        """Let Back close the Flet menus now on the page, or under `root`: an app calls it when
        it has drawn new menus (Back looks again at every press too, but a menu must be watched
        before it opens for the guards to wait while it is open: `BackButton.activated`)."""
        if self.back is not None:
            self.back.menus.watch(self.page if root is None else root)

    def say(self, text: str) -> None:
        """A short message at the foot of the window, which goes by itself."""
        self.page.show_dialog(
            ft.SnackBar(ft.Text(text), duration=ft.Duration(seconds=3), show_close_icon=False)
        )

    # ---- dialogs ------------------------------------------------------------------------------

    def notice(self, title: str, message: str, closed: Callable[[], None] | None = None) -> None:
        """Tell the user something; `closed` runs when the dialog goes, by OK or a tap outside."""
        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text(title),
                content=ft.Text(message),
                actions=[ft.TextButton("OK", on_click=lambda _: self.page.pop_dialog())],
                on_dismiss=(lambda _: closed()) if closed is not None else None,
            )
        )

    def cannot_translate(
        self, message: str, page: str, closed: Callable[[], None] | None = None
    ) -> None:
        """A program that has no equal in the other language: why, with the help site's `page`
        on what can be, and how to get in touch. The program itself goes nowhere."""

        def link(label: str, to: str) -> ft.TextButton:
            return ft.TextButton(label, on_click=lambda _: self.help(to))

        links: list[ft.Control] = [
            link("What can be translated", page),
            link("Report a problem", "Reporting-a-problem.html"),
        ]
        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text("Cannot translate this"),
                content=ft.Column(
                    [
                        ft.Text(message[:1].upper() + message[1:]),
                        ft.Text(
                            "Your program has not changed. If you think CASSim should translate "
                            "it, tell us."
                        ),
                        ft.Row(links, wrap=True, spacing=0),
                    ],
                    tight=True,
                ),
                scrollable=True,
                actions=[ft.TextButton("OK", on_click=lambda _: self.page.pop_dialog())],
                on_dismiss=(lambda _: closed()) if closed is not None else None,
            )
        )

    def confirm(
        self, title: str, message: str, action: str, accept: Callable[[], Coroutine[Any, Any, None]]
    ) -> None:
        """Ask before doing `accept`; Cancel does nothing."""

        async def accepted() -> None:
            self.page.pop_dialog()
            await accept()

        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text(title),
                content=ft.Text(message),
                actions=[
                    ft.TextButton("Cancel", on_click=lambda _: self.page.pop_dialog()),
                    ft.TextButton(action, on_click=lambda _: self.page.run_task(accepted)),
                ],
            )
        )

    def about(self) -> None:
        about_dialog(self.page)

    def share_link(self, url: str, what: str, width: float = 420) -> None:
        """Doc > Share link…: the link, with what it holds (`what`), and Copy link."""

        def copy(_: object) -> None:
            self.copy(url)
            self.page.pop_dialog()

        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text("Share link"),
                content=ft.Column(
                    [
                        ft.Text(f"{what} {LINK_PRIVACY}", size=13),
                        ft.TextField(value=url, read_only=True, dense=True, multiline=True),
                    ],
                    tight=True,
                    width=width,
                ),
                actions=[
                    ft.TextButton("Close", on_click=lambda _: self.page.pop_dialog()),
                    ft.TextButton("Copy link", on_click=copy),
                ],
            )
        )

    # ---- what the browser offers --------------------------------------------------------------

    @property
    def caps_lock(self) -> bool | None:
        """Whether the computer's caps lock is on, or None where the page has not said (and on
        the desktop, where there is no page to say)."""
        return getattr(self.bridge, "caps_lock", None)

    @property
    def offers(self) -> BrowserOffers:
        bridge = self.bridge
        if bridge is None:
            return BrowserOffers()
        return BrowserOffers(
            installable=bridge.installable,
            can_fullscreen=bridge.can_fullscreen,
            standalone=bridge.standalone,
            in_fullscreen=bridge.in_fullscreen,
            installed=bridge.installed,
            fullscreen_display=getattr(bridge, "fullscreen_display", False),
            touch=bridge.touch,
            apple_browser=getattr(bridge, "apple_browser", ""),
            safe_area=bridge.safe_area,
            segments=getattr(bridge, "segments", ()),
            posture=getattr(bridge, "posture", ""),
            offline_state=bridge.offline_state,
            offline_message=bridge.offline_message,
            offline_retry=bridge.offline_retry,
            update_ready=bridge.update_ready,
            update_fetching=getattr(bridge, "update_fetching", False),
        )

    @property
    def update_label(self) -> str:
        return self.offers.update_label

    def install(self) -> None:
        """CASSim > Install: the browser's own prompt where it offers one; in Safari (which has
        none) the steps to install from its Share button or File menu."""
        offers = self.offers
        if offers.installable and self.bridge is not None:
            self.bridge.install()
        elif steps := offers.install_steps:
            product = about.installed_name()
            self.notice(f"Install {product}", steps.format(product=product))

    def retry_offline(self) -> None:
        if self.bridge is not None:
            self.bridge.retry_offline()

    def reload_update(self) -> None:
        if self.bridge is not None:
            self.bridge.reload_update()

    def uninstall(self) -> None:
        """CASSim > Uninstall: asks first, then shows how (no web API removes the app)."""

        async def show_steps() -> None:
            self.notice(
                f"Uninstall {about.installed_name()}",
                UNINSTALL_STEPS.format(product=about.installed_name()),
            )

        self.confirm(
            f"Uninstall {about.installed_name()}?",
            f"{about.installed_name()} stays usable in the browser at the same address.",
            "Continue",
            show_steps,
        )

    def menu_action(self, action: str, help_page: str = "") -> bool:
        """Do a CASSim menu item every app shares (`cassim_menu.SHELL_ACTIONS`); False when
        `action` is the app's own. `help_page` is the app's page on the help site."""
        handlers: dict[str, Callable[[], None]] = {
            "fullscreen": self.toggle_fullscreen,
            "install": self.install,
            "uninstall": self.uninstall,
            "update": self.activate_update,
            "offline_status": self.show_offline_status,
            "help": lambda: self.help(help_page),
            "about": self.about,
        }
        handler = handlers.get(action)
        if handler is None:
            return False
        handler()
        return True

    def show_offline_status(self) -> None:
        """CASSim > Offline status: what the page reports; when setup failed, a Retry."""
        offers = self.offers
        if offers.offline_retry and offers.offline_state != "update_failed":

            async def retry() -> None:
                self.retry_offline()

            self.confirm(OFFLINE_TITLE, offers.offline_message, "Retry", retry)
            return
        self.notice(OFFLINE_TITLE, offers.offline_message)

    def check_for_updates(self) -> None:
        """Ask the server for a newer version and show the result."""
        bridge = self.bridge
        if bridge is None:
            self.notice(UPDATE_TITLE, update_message("unsupported"))
            return
        bridge.on_update = lambda result: self.notice(UPDATE_TITLE, update_message(result))
        bridge.check_update()

    def activate_update(self) -> None:
        """The update item: check for an update, or reload when one is waiting, asking first
        when the app has work that is not saved (SDD-15 section 5)."""
        if not self.offers.update_ready:
            self.check_for_updates()
            return
        if not self.has_unsaved():
            self.reload_update()
            return

        async def reload() -> None:
            self.reload_update()

        product = about.installed_name()
        self.confirm(
            f"Reload {product}?",
            "Your work has changes that are not saved. Reloading may lose them.",
            "Reload",
            reload,
        )

    def toggle_fullscreen(self) -> None:
        """Fullscreen, or back out of it while the page is fullscreen."""
        if self.bridge is not None:
            if self.bridge.in_fullscreen:
                self.bridge.exit_fullscreen()
            else:
                self.bridge.fullscreen()

    # ---- turning a phone (decision 0054) ---------------------------------------------------

    async def load_turn_with_phone(self) -> None:
        """Read "Turn with the phone", shared by every app, and tell the page, which locks a
        phone's installed app upright unless it is on (`cassim.app.orientation`)."""
        self.turn_with_phone = read_turn(await self.read_global(TURN_KEY))
        if self.bridge is not None:
            self.bridge.orientation(turn=self.turn_with_phone)

    def save_turn_with_phone(self, turn: bool) -> None:
        """Keep `turn` for every app; the page locks or unlocks at once."""
        if turn == self.turn_with_phone:
            return
        self.turn_with_phone = turn
        self.write_global(TURN_KEY, ON if turn else OFF)
        if self.bridge is not None:
            self.bridge.orientation(turn=turn)

    def turn_field(self) -> TurnField:
        """The "Turn with the phone" switch for the bottom of CASSim's Settings dialog: greyed
        on the desktop and where the window is not phone-sized, where it changes nothing."""
        reason = unavailable_reason(browser=self.bridge is not None, phone=page_is_phone(self.page))
        return TurnField(self.turn_with_phone, reason, self.save_turn_with_phone)

    # ---- the engine ---------------------------------------------------------------------------

    def handheld(self) -> bool:
        """A phone or tablet, for the spare engine's Automatic choice: the page's main pointer is
        a finger, or the page says it is Android or iOS (an iPad says it is a Mac, but its
        pointer is a finger)."""
        touch = self.bridge is not None and self.bridge.touch
        return touch or getattr(self.page, "platform", None) in HANDHELD_PLATFORMS

    async def load_spare_choice(self) -> None:
        """Read the Spare engine choice every app shares (decision 0053) into the policy."""
        POLICY.set_choice(read_choice(await self.read_global(SPARE_ENGINE_KEY)))

    def save_spare_choice(self, choice: SpareChoice) -> None:
        """Keep `choice` for every app; engines start or end their spare at once."""
        if choice is POLICY.choice:
            return
        POLICY.set_choice(choice)
        self.write_global(SPARE_ENGINE_KEY, choice.value)

    def spare_field(self) -> SpareField:
        """The Spare engine choice for the bottom of CASSim's Settings dialog: greyed on the
        desktop, where the engine runs in this process and there is no worker to spare."""
        return SpareField(
            POLICY.choice, self.bridge is not None, POLICY.automatic(), self.save_spare_choice
        )

    def engine(self) -> Engine | None:
        """The device's engine in its own worker, in the browser (so Cancel can end it). None on
        the desktop, where the device runs its engine in this process."""
        spec = self.active_device.engine
        if spec is None or sys.platform != "emscripten":
            return None
        from cassim.app.web import WorkerEngine  # noqa: PLC0415

        engine = WorkerEngine(spec.module, spec.dialect)
        self.page.run_task(self.load_spare_choice)  # read before the spare is due (3 s)
        return engine
