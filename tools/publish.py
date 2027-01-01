"""Build the installable, offline static site (FR-PWA-001 to FR-PWA-004).

    python -m tools.publish --site WORKER [--dist DIR]
    python -m tools.publish --list-sites stable|testing
    python -m tools.publish [--bundle all|tin] [--source NAME] [--dist DIR]
                            [--base-url SUBPATH] [--cdn]

Steps (decisions 0002, 0016, 0018, 0027): stage the app, `flet publish --no-cdn`, patch
`index.html`, vendor the Pyodide packages loaded at run time, rebuild the app archive with Flet
inside it and the engine archive with SymPy inside it (both as bytecode), write the web manifest
and icons, and replace Flutter's self-unregistering service worker with a versioned precaching
one. `index.html` gets a loading screen and a browser-status bridge.

A bundle (decision 0032 item 8) is the shell and a list of devices: `all` holds every built
device (cassim.app and beta.cassim.app), and each device's short name (`tin`) builds that device
alone for its own site. The build writes its own `cassim/bundle.py`, copies only the listed
devices, unpacks only the engine packages they name, and reports the download size.

`--site` builds one of the sites in `cassim.sites` (a Cloudflare Worker, decision 0043) into
`build/<worker>`, with the Worker's `wrangler.json`, ready for `wrangler deploy --config`.
`--list-sites` prints the Workers a stable or testing deploy builds, one per line, for the Deploy
workflow: every site comes from that one table.
"""

from __future__ import annotations

import argparse
import compileall
import functools
import hashlib
import io
import json
import py_compile
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import tomllib
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from importlib.metadata import version as package_version
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from fontTools.ttLib import TTFont
    from PIL.Image import Image as PILImage
    from PIL.ImageDraw import ImageDraw as PILDraw
    from PIL.ImageFont import FreeTypeFont
    from PIL.ImageFont import ImageFont as PILFont

    from cassim.sites import Site

ROOT = Path(__file__).resolve().parents[1]
# Outside the repo: Flet honours .gitignore, and build/ is ignored.
STAGE = Path(tempfile.gettempdir()) / "cassim_web_app"
DEFAULT_DIST = ROOT / "build" / "web"
# Third-party wheels are downloaded once and kept here between builds.
WHEELS = Path(tempfile.gettempdir()) / "cassim_wheels"
# Loaded by Pyodide at run time, so served from dist/pyodide: Flet's worker loads msgpack; pyyaml
# is for the pseudocode pages (M7), which nothing in the browser imports yet.
RUNTIME_PACKAGES = ["msgpack", "pyyaml"]
REPATH_VERSION = "0.9.0"  # Flet's one pure-Python dependency that Pyodide does not ship
THEME = "#1e1e1e"
ACCENT = "#6aa9ff"
DESCRIPTION = "Free calculator and programming apps for school mathematics, in the browser."
# A single-app site's own description, by its device (decision 0048)
DESCRIPTIONS = {
    "nspire": "CASSim Noether, a TI-Nspire CX CAS-style calculator for VCE mathematics, in the "
    "browser.",
    "classpad": "CASSim Cauchy, a Casio ClassPad II-style calculator for VCE mathematics, in the "
    "browser.",
    "prime": "CASSim Pascal, an HP Prime-style calculator for VCE mathematics, in the browser.",
    "pseudocode": "CASSim Pseudocode & Python: write, run and trace algorithms, in the browser.",
    "scientific": "CASSim Scientific: the scientific calculators schools use, in the browser.",
}
ALWAYS_BLOCK_BROWSER_SHORTCUTS = frozenset(
    {
        "ctrl+g",
        "ctrl+l",
        "ctrl+n",
        "ctrl+o",
        "ctrl+r",
        "ctrl+s",
        "alt+ArrowLeft",
        "alt+ArrowRight",
        "F1",
        "shift+F10",
    }
)


@dataclass(frozen=True)
class Bundle:
    name: str  # `all`, or a device's short name (`tin`)
    product: str  # the app's name: the title, the manifest and the installed icon's label
    devices: tuple[str, ...]  # device ids, in the order the shell offers them
    source: str = "Development"

    @property
    def engine_packages(self) -> list[str]:
        """The Pyodide packages the devices' engines need, unpacked into cassim.zip."""
        from cassim import devices

        found: list[str] = []
        for device_id in self.devices:
            engine = devices.load(device_id).engine
            for package in engine.packages if engine else ():
                if package not in found:
                    found.append(package)
        return found

    @property
    def app_packages(self) -> list[str]:
        """The PyPI packages the devices' views need beyond Flet (`Device.packages`), unpacked
        into app.tar.gz: none for a bundle without the Nspire."""
        from cassim import devices

        found: list[str] = []
        for device_id in self.devices:
            for package in devices.load(device_id).packages:
                if package not in found:
                    found.append(package)
        return found


def product_for_site(bundle: Bundle, source: str) -> str:
    """Distinguish the all-in-one testing site without changing stable product names."""
    return "CASSimᵝ" if bundle.name == "all" and source == TESTING_SOURCE else bundle.product


TESTING_SOURCE = "CASSim-calc"  # the testing site: it also holds the devices being built


def with_preview(bundle: Bundle) -> Bundle:
    """The all-in-one bundle with the devices being built (`cassim.bundle.PREVIEW`) added, as
    the testing site has it; a single-device bundle is unchanged."""
    from cassim import bundle as repo_bundle

    if bundle.name != "all":
        return bundle
    extra = tuple(d for d in getattr(repo_bundle, "PREVIEW", ()) if d not in bundle.devices)
    return Bundle(bundle.name, bundle.product, (*bundle.devices, *extra), bundle.source)


def bundles() -> dict[str, Bundle]:
    """`all` (every device in the repo's `cassim/bundle.py`) and one bundle per built device."""
    from cassim import bundle, devices

    found = {"all": Bundle("all", "CASSim", tuple(bundle.DEVICES))}
    for device_id in bundle.DEVICES:
        site = devices.SITES[device_id]
        found[site.bundle] = Bundle(site.bundle, site.product, (device_id,), site.product)
    return found


def computer_shortcuts(bundle: Bundle) -> list[str]:
    """The shortcuts all selected devices own on a physical keyboard."""
    from cassim import devices

    shortcuts: set[str] = set()
    for device_id in bundle.devices:
        profile = devices.load(device_id).profile
        shortcuts.update(profile.computer)
        shortcuts.update(profile.page_shortcuts)
    return sorted(shortcuts)


BUNDLE_PY = '''"""Which devices this build holds (written by tools/publish.py)."""

NAME = {name!r}
DEVICES = {devices!r}
SOURCE = {source!r}
VERSIONS: dict[str, str] = {versions!r}
'''

MAIN_PY = '''"""Entry point for the static build (generated by tools/publish.py)."""

import flet as ft


async def main(page: ft.Page) -> None:
    # This worker draws the UI and never imports SymPy: the engine worker loads it (0027).
    print("CASSIM: MAIN", flush=True)
    from cassim.app.main import main as app_main

    await app_main(page)


ft.run(main, route_url_strategy=ft.RouteUrlStrategy.HASH)
'''

STAGE_PYPROJECT = """[project]
name = "cassim-web"
version = "{version}"
requires-python = ">=3.14"
dependencies = ["flet>={flet}"]
"""

SERVICE_WORKER = """// CASSim service worker (generated by tools/publish.py). Version {version}.
const CACHE_PREFIX = "cassim-" +
  encodeURIComponent(new URL(self.registration.scope).pathname) + "-";
const CACHE = CACHE_PREFIX + "{version}";
const MANIFEST = /*CASSIM_MANIFEST*/;
const HASHES = Object.fromEntries(Object.entries(MANIFEST).map(
  ([path, hash]) => [new URL(path, self.registration.scope).href, hash]));
function navigationResponse(response) {{
  // A followed index.html redirect cannot be returned directly to a navigation request.
  return response.redirected
    ? new Response(response.body, {{
        status: response.status, statusText: response.statusText, headers: response.headers
      }})
    : response;
}}
async function verify(response, expected, path) {{
  if (!response.ok || response.type === "opaque") throw new Error("Cannot cache " + path);
  const bytes = await response.clone().arrayBuffer();
  const hash = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)),
    b => b.toString(16).padStart(2, "0")).join("");
  if (hash !== expected) throw new Error("Incorrect content for " + path);
}}
async function downloadFiles(cache, missingOnly) {{
  const entries = Object.entries(MANIFEST);
  let next = 0;
  async function download() {{
    while (next < entries.length) {{
      const [path, expected] = entries[next++];
      if (missingOnly && await cache.match(path)) continue;
      const response = await fetch(path, {{cache: "no-store"}});
      await verify(response, expected, path);
      await cache.put(path, response);
    }}
  }}
  const results = await Promise.allSettled(Array.from({{length: 4}}, download));
  const failure = results.find(result => result.status === "rejected");
  if (failure) throw failure.reason;
}}
self.addEventListener("install", (event) => {{
  event.waitUntil((async () => {{
    // Keep the version that works on an iPhone this one cannot run on (OLD_IOS_SCRIPT).
    if (/OS 18_[0-5][^0-9]/.test(navigator.userAgent)) throw new Error("Needs iOS 18.6");
    const cache = await caches.open(CACHE);
    try {{
      await downloadFiles(cache, false);
    }} catch (error) {{
      await caches.delete(CACHE);
      throw error;
    }}
  }})());
}});
self.addEventListener("message", (event) => {{
  if (event.data === "skipWaiting") self.skipWaiting();
  if (event.data === "offline-status" && event.ports[0]) {{
    event.waitUntil((async () => {{
      const cache = await caches.open(CACHE);
      const present = await Promise.all(Object.keys(MANIFEST).map(path => cache.match(path)));
      event.ports[0].postMessage({{ready: present.every(Boolean), version: CACHE}});
    }})());
  }}
  if (event.data === "offline-repair" && event.ports[0]) {{
    event.waitUntil((async () => {{
      try {{
        await downloadFiles(await caches.open(CACHE), true);
        event.ports[0].postMessage({{ready: true}});
      }} catch (error) {{
        console.error("Offline repair failed:", error);
        event.ports[0].postMessage({{ready: false}});
      }}
    }})());
  }}
}});
self.addEventListener("activate", (event) => {{
  event.waitUntil((async () => {{
    for (const key of await caches.keys())
      if (key.startsWith(CACHE_PREFIX) && key !== CACHE) await caches.delete(key);
    await self.clients.claim();
  }})());
}});
self.addEventListener("fetch", (event) => {{
  const req = event.request;
  if (req.method !== "GET" || new URL(req.url).origin !== location.origin) return;
  const isPage = req.mode === "navigate";
  event.respondWith((async () => {{
    const cache = await caches.open(CACHE);
    if (isPage) {{
      const hit = await cache.match("index.html", {{ignoreSearch: true}});
      if (hit) return navigationResponse(hit);
      const response = await fetch("index.html", {{cache: "no-store"}});
      await verify(response, MANIFEST["index.html"], "index.html");
      await cache.put("index.html", response.clone());
      return navigationResponse(response);
    }}
    const hit = await cache.match(req, {{ignoreSearch: true}});
    if (hit) return hit;
    const res = await fetch(req);
    const url = new URL(req.url);
    url.search = "";
    const expected = HASHES[url.href];
    if (expected) {{
      await verify(res, expected, req.url);
      await cache.put(req, res.clone());
    }} else if (res.ok) {{
      await cache.put(req, res.clone());
    }}
    return res;
  }})());
}});
"""

# overscroll-behavior-x: a sideways swipe on a touchpad with nothing left to scroll, such as past
# the start of the horizontal trace, went back in the browser's history and so left the app.
# Pyodide 314.0.8 does not start on iOS and iPadOS 18.0 to 18.5 (agreed 2027-01-01): say so, rather
# than load for ever. An iPad's Safari says it is a Mac, and its touch points tell it apart.
OLD_IOS_SCRIPT = """<script>
(function () {
  var ua = navigator.userAgent || "";
  var ipad = /Macintosh/.test(ua) && navigator.maxTouchPoints > 1;
  if (!/OS 18_[0-5][^0-9]/.test(ua) && !(ipad && /Version[/]18[.][0-5][^0-9]/.test(ua))) return;
  window.stop();
  document.documentElement.innerHTML = '<body style="font: 18px sans-serif; margin: 15vh 24px">' +
    "<h1>Update to iOS 18.6 or later</h1><p>A fault in iOS and iPadOS 18.0 to 18.5 stops CASSim " +
    "from starting. Update in Settings, General, Software Update, then open CASSim again.</p>";
})();
</script>"""
HEAD_TAGS = f"""{OLD_IOS_SCRIPT}
<link rel="manifest" href="manifest.webmanifest">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="{THEME}">
<link rel="apple-touch-icon" href="icons/icon-192.png">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<style>
html,body{{overscroll-behavior-x:none}}
#cassim-splash{{position:fixed;inset:0;z-index:9;display:flex;flex-direction:column;align-items:center;
justify-content:center;gap:16px;background:{THEME};color:#e8e8e8;font:16px system-ui,sans-serif}}
#cassim-splash progress{{width:min(320px,70vw);height:8px}}
#cassim-safe-area{{position:fixed;visibility:hidden;pointer-events:none;
padding:env(safe-area-inset-top) env(safe-area-inset-right)
env(safe-area-inset-bottom) env(safe-area-inset-left)}}
</style>"""

# A phone's installed app, and a fullscreen tab, stay upright unless "Turn with the phone" is on
# (cassim.app.orientation, decision 0054). Chrome on Android lets a page lock its orientation only
# there: a browser tab's lock is refused (silently) and the tab turns, with Tablet view on its
# side. A phone is a screen whose shorter side is under cassim.app.sizes.PHONE_SIDE: the screen,
# not the window, so a tablet's on-screen keyboard (which makes the window short) does not lock
# it; decided again on every resize, as a foldable is a phone folded and a tablet unfolded. The
# app sends the setting ({op: "orientation", turn}); the page keeps a copy, so the next start is
# upright before the app has loaded. `window.cassimOrientation` is for the page's message
# handler and the tests.
ORIENTATION_SCRIPT = """(function () {
  var PHONE_SIDE = 600;
  var KEY = "cassim-turn-with-phone";
  var turn = false;
  try { turn = localStorage.getItem(KEY) === "on"; } catch (e) {}
  var locked = false;
  function appMode() {
    return !!(document.fullscreenElement || document.webkitFullscreenElement) ||
      navigator.standalone === true ||
      ["standalone", "fullscreen", "minimal-ui"].some(function (m) {
        return window.matchMedia("(display-mode: " + m + ")").matches;
      });
  }
  function phone() {
    var side = Math.min(screen.width || window.innerWidth, screen.height || window.innerHeight);
    return side > 0 && side < PHONE_SIDE;
  }
  function wanted() { return phone() && appMode() && !turn; }
  function apply() {
    var o = screen.orientation;
    if (!o || !o.lock) return;
    if (wanted()) {
      if (locked) return;
      locked = true;
      try {
        var r = o.lock("portrait");
        if (r && r.catch) r.catch(function () { locked = false; });
      } catch (e) { locked = false; }
    } else if (locked) {
      locked = false;
      try { o.unlock(); } catch (e) {}
    }
  }
  window.cassimOrientation = {
    apply: apply,
    wanted: wanted,
    setTurn: function (value) {
      turn = !!value;
      try { localStorage.setItem(KEY, turn ? "on" : "off"); } catch (e) {}
      apply();
    }
  };
  window.addEventListener("resize", apply);
  document.addEventListener("fullscreenchange", apply);
  apply();
})();"""

# Alt+= and Alt+− are Larger and Smaller text, but ChromeOS keeps them for its windows. A page
# that is fullscreen may ask for those two keys (the Keyboard Lock API), so in fullscreen, and in
# an installed app where the browser allows it, the app gets them (Simon, 2026-12-20). Every other
# key, and every key once the page is not fullscreen, stays the system's. A browser without the
# API, or one that refuses, changes nothing.
KEYS_SCRIPT = """(function () {
  var kb = navigator.keyboard;
  if (!kb || !kb.lock) return;
  var held = false;
  function apply() {
    var full = !!(document.fullscreenElement || document.webkitFullscreenElement) ||
      window.matchMedia("(display-mode: standalone)").matches ||
      window.matchMedia("(display-mode: fullscreen)").matches;
    if (full && !held) {
      held = true;
      try {
        var r = kb.lock(["Equal", "Minus"]);
        if (r && r.catch) r.catch(function () { held = false; });
      } catch (e) { held = false; }
    } else if (!full && held) {
      held = false;
      try { kb.unlock(); } catch (e) {}
    }
  }
  window.cassimKeys = { apply: apply, held: function () { return held; } };
  document.addEventListener("fullscreenchange", apply);
  apply();
})();"""

# A key pressed by software (a remote-control app, Android's own `input`) has no place on a
# keyboard: its `code` is empty. Flutter 3.50 drops such a key (Pixel 6,
# 2027-01-01), so the page names the place the key has on a US keyboard, as `cassim.app.keyboard`
# reads it. Heard first, before Flutter's own listeners. Keys a phone's keyboard composes (229) are
# left alone: they arrive as text.
CODE_SCRIPT = r"""(function () {
  var plain = {" ": "Space", "-": "Minus", "=": "Equal", "[": "BracketLeft", "]": "BracketRight",
    "\\": "Backslash", ";": "Semicolon", "'": "Quote", "`": "Backquote", ",": "Comma",
    ".": "Period", "/": "Slash"};
  var shifted = {"_": "Minus", "+": "Equal", "{": "BracketLeft", "}": "BracketRight",
    "|": "Backslash", ":": "Semicolon", "\"": "Quote", "~": "Backquote", "<": "Comma",
    ">": "Period", "?": "Slash"};
  ")!@#$%^&*(".split("").forEach(function (c, digit) { shifted[c] = "Digit" + digit; });
  var named = /^(Arrow|Page|F[0-9])|^(Enter|Tab|Escape|Backspace|Delete|Insert|Home|End)$/;
  function place(key, shift) {
    if (/^[a-z]$/i.test(key)) return "Key" + key.toUpperCase();
    if (/^[0-9]$/.test(key)) return "Digit" + key;
    if (/^(Shift|Control|Alt|Meta)$/.test(key)) return key + "Left";
    if (named.test(key) || key === "ContextMenu" || key === "CapsLock") return key;
    if (Array.from(key).length !== 1) return "";
    // A character sent without the Shift it needs, or not on that keyboard: the extra key
    // of a European keyboard, whose character Flutter takes as it is (Digit8 would type 8 for *).
    return (shift ? shifted : plain)[key] || "IntlBackslash";
  }
  function name(e) {
    if (e.code || !e.key || e.isComposing || e.keyCode === 229) return;
    var code = place(e.key, e.shiftKey);
    if (code) Object.defineProperty(e, "code", {value: code});
  }
  window.addEventListener("keydown", name, true);
  window.addEventListener("keyup", name, true);
})();"""

# The installed app is drawn under a phone's camera cutout (`viewport-fit=cover`). Coming back to
# it from another app, Chrome on Android can forget that, though the page still asks: the page
# stays shorter by the cutout's strip, under a black band, until it is closed (Pixel 6, Chrome
# 159, 2027-01-01: each time with the gesture along the bottom edge, now and then from the icon).
# Asking for `auto` and then `cover` again brings it back. Looked at a few times, as the system
# bars show for about 3 s on the way back; only where a strip was seen before, so a phone with no
# cutout is left alone.
COVER_SCRIPT = """(function () {
  var seen = false;
  var timers = [];
  function strip() {
    var area = document.getElementById("cassim-safe-area");
    if (!area) return false;
    var s = getComputedStyle(area);
    return [s.paddingTop, s.paddingRight, s.paddingBottom, s.paddingLeft].some(function (p) {
      return parseFloat(p) > 0;
    });
  }
  function ask(from, to) {
    document.querySelectorAll('meta[name="viewport"]').forEach(function (m) {
      m.content = m.content.replace("viewport-fit=" + from, "viewport-fit=" + to);
    });
  }
  function look() {
    if (document.visibilityState !== "visible" || document.fullscreenElement ||
        !window.matchMedia("(display-mode: fullscreen)").matches) return;
    if (strip()) { seen = true; return; }
    if (!seen) return;
    ask("cover", "auto");
    setTimeout(function () { ask("auto", "cover"); }, 100);
  }
  function later() {
    timers.forEach(clearTimeout);
    timers = [300, 1200, 4000].map(function (ms) { return setTimeout(look, ms); });
  }
  // Noted early: the switching gesture takes the strip away before the page is hidden, and a page
  // that starts at its full size is never resized.
  function note() { if (strip()) seen = true; }
  ["resize", "pointerdown", "keydown"].forEach(function (kind) {
    window.addEventListener(kind, note, true);
  });
  [1000, 4000, 12000].forEach(function (ms) { setTimeout(note, ms); });
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "visible") later();
    else note();
  });
})();"""

BODY_TAGS = """<div id="cassim-safe-area" aria-hidden="true"></div>
<div id="cassim-splash" role="status">
<div>CASSim <span id="cassim-version"></span></div>
<progress id="cassim-progress" max="100"></progress>
<div id="cassim-status">Loading the calculator (first load can take a while)...</div>
</div>
<div id="cassim-offline" hidden data-state="checking">
<span>Checking offline availability...</span>
</div>
<script>/*CASSIM_ORIENTATION*/</script>
<script>
(function () {
  var offlineSupported = /*CASSIM_OFFLINE_SUPPORTED*/;
  var status = document.getElementById("cassim-status");
  var bar = document.getElementById("cassim-progress");
  function done() { var s = document.getElementById("cassim-splash"); if (s) s.remove(); }
  // Let full screen and the installed app draw under a phone's camera cutout. Flutter writes its
  // own viewport tag when it starts, so the setting is added back whenever the tag changes.
  function cover() {
    document.querySelectorAll('meta[name="viewport"]').forEach(function (m) {
      if (m.content.indexOf("viewport-fit") < 0) m.content += ", viewport-fit=cover";
    });
  }
  cover();
  new MutationObserver(cover).observe(document.head,
    {childList: true, subtree: true, attributes: true, attributeFilter: ["content"]});
  new MutationObserver(function (_, obs) {
    if (document.querySelector("flt-glass-pane, flutter-view")) {
      setTimeout(done, 400);
      obs.disconnect();
    }
  }).observe(document.documentElement, {childList: true, subtree: true});
  window.cassimProgress = function (pct, text) {
    bar.value = pct;
    if (text) status.textContent = text;
  };
  // Flutter marks its context-menu hit regions with this cursor. Decide on pointerdown, before
  // the worker opens a menu and changes the cursor; cancelling later from Python is too late.
  // What a drag moves on a Graphs page shows a move or resize cursor instead, and has a CASSim
  // menu too (a splitter shows one as well, and has no menu of the browser's worth keeping).
  var contextCursors = new Set(["context-menu", "move", "nesw-resize", "ew-resize", "grab",
    "alias"]);
  var contextClick = null;
  window.addEventListener("pointerdown", function (e) {
    contextClick = null;
    if (e.button !== 2 || !e.composedPath().some(function (n) {
      return n instanceof Element && n.tagName === "FLUTTER-VIEW";
    })) return;
    contextClick = {custom: contextCursors.has(getComputedStyle(e.target).cursor),
      browser: e.ctrlKey};
    // The physical Ctrl+right-click is for the browser, not the calculator.
    if (contextClick.browser) e.stopPropagation();
  }, true);
  window.addEventListener("contextmenu", function (e) {
    if (e.button === 2 && contextClick && contextClick.custom && !contextClick.browser) {
      e.preventDefault();
    }
    contextClick = null;
  }, true);
  window.addEventListener("blur", function () { contextClick = null; });
  // Flet receives key events after the page. Cancel app-owned defaults here, before the browser
  // can open its own Save/Open/reload/help behaviour. Text fields keep native editing shortcuts.
  var appShortcuts = new Set(/*CASSIM_APP_SHORTCUTS*/);
  var browserShortcuts = new Set(/*CASSIM_BROWSER_SHORTCUTS*/);
  function shortcut(event) {
    var parts = [];
    var command = event.ctrlKey || event.metaKey;
    if (command) parts.push("ctrl");
    if (event.altKey) parts.push("alt");
    var key = event.key;
    var shiftedLetter = event.shiftKey && key.length === 1 && /[a-z]/i.test(key);
    if (event.shiftKey && !(command && shiftedLetter && !event.altKey)) parts.push("shift");
    if ((command || event.altKey) && key.length === 1)
      key = key.toLowerCase();
    parts.push(key);
    return parts.join("+");
  }
  function editable(event) {
    return event.composedPath().some(function (node) {
      return node instanceof Element &&
        (node.matches("input, textarea, select") || node.isContentEditable);
    });
  }
  window.addEventListener("keydown", function (event) {
    var name = shortcut(event);
    if (browserShortcuts.has(name) || (appShortcuts.has(name) && !editable(event))) {
      event.preventDefault();
    }
  }, true);
  fetch("version.json").then(function (r) { return r.json(); }).then(function (v) {
    document.getElementById("cassim-version").textContent = "v" + v.version;
    window.cassimVersion = v.version;
  }).catch(function () {});
  // The Python app runs in a Web Worker and cannot touch the page, so install and fullscreen go
  // through a BroadcastChannel: the app asks, the page does it and reports what the browser offers.
  var bus = new BroadcastChannel("cassim");
  var waitingUpdate = null;
  var offline = document.getElementById("cassim-offline");
  var offlineText = offline.querySelector("span");
  var offlineRetry = false;
  function tellStatus() {
    bus.postMessage({op: "status", state: offline.dataset.state,
      message: offlineText.textContent, retry: offlineRetry, updateReady: !!waitingUpdate});
  }
  // Safari never offers an install prompt, so the app's Install shows the steps for the Apple
  // browser this is (shell.INSTALL_STEPS). An iPad's Safari says it is a Mac: its touch points
  // tell it apart. The other browsers of an iPhone or iPad name themselves (CriOS, FxiOS...).
  function appleBrowser() {
    var ua = navigator.userAgent || "";
    var mac = /Macintosh/.test(ua);
    var ipad = /iPad/.test(ua) || (mac && navigator.maxTouchPoints > 1);
    var other = /CriOS|FxiOS|EdgiOS|OPiOS|DuckDuckGo|YaBrowser/.test(ua) ||
      ua.indexOf("GSA/") >= 0 || ua.indexOf("OPT/") >= 0;
    if (/iPhone|iPod/.test(ua)) return other ? "ios-other" : "iphone";
    if (ipad) return other ? "ios-other" : "ipad";
    if (mac && ua.indexOf("Version/") >= 0 && ua.indexOf("Safari/") >= 0 &&
        !/Chrome|Chromium|Edg|Firefox|OPR/.test(ua)) return "mac-safari";
    return "";
  }
  function tell() {
    bus.postMessage({op: "installable", value: !!window.cassimInstallEvent});
    var d = document.documentElement;
    var inFullscreen = !!(document.fullscreenElement || document.webkitFullscreenElement);
    var appMode = ["standalone", "fullscreen", "minimal-ui"].some(function (m) {
      return window.matchMedia("(display-mode: " + m + ")").matches;
    }) || navigator.standalone === true;
    // A tab made fullscreen also matches display-mode: fullscreen, so it is not "installed".
    var installed = appMode && !inFullscreen;
    // The installed app shown fullscreen by the manifest: a swipe shows the system bars for a
    // moment, and the app does not lay itself out again for them (cassim.app.system_bars).
    var fullscreenDisplay = installed &&
      window.matchMedia("(display-mode: fullscreen)").matches;
    var inset = getComputedStyle(document.getElementById("cassim-safe-area"));
    // A foldable's parts either side of its fold (the Viewport Segments API, Chrome 138) and
    // its posture (the Device Posture API, Chrome 132): a calculator draws its screen in one
    // part and its keys in the other (cassim.app.fold, SDD-15 section 8.7).
    var segments = [];
    try {
      var found = window.viewport && window.viewport.segments;
      if (found && found.length > 1) {
        for (var i = 0; i < found.length; i++) {
          var r = found[i];
          segments.push({x: r.x, y: r.y, width: r.width, height: r.height});
        }
      }
    } catch (e) {}
    var posture = navigator.devicePosture ? String(navigator.devicePosture.type || "") : "";
    bus.postMessage({op: "env", standalone: appMode || inFullscreen, inFullscreen: inFullscreen,
      installed: installed, fullscreenDisplay: fullscreenDisplay,
      fullscreen: !!(d.requestFullscreen || d.webkitRequestFullscreen),
      touch: window.matchMedia("(pointer: coarse)").matches, apple: appleBrowser(),
      memory: navigator.deviceMemory || 0, segments: segments, posture: posture,
      safeArea: {top: parseFloat(inset.paddingTop), right: parseFloat(inset.paddingRight),
        bottom: parseFloat(inset.paddingBottom), left: parseFloat(inset.paddingLeft)}});
    tellStatus();
  }
  // requestFullscreen needs a recent tap. The app's answer comes back from a worker and a slow
  // phone can take longer than the browser allows, so a refusal arms the next tap instead.
  var fullscreenArmed = false;
  function goFullscreen() {
    var d = document.documentElement;
    var ask = d.requestFullscreen || d.webkitRequestFullscreen;
    if (!ask) return;
    try {
      var r = ask.call(d);
      if (r && r.catch) r.catch(function () { fullscreenArmed = true; });
    } catch (e) { fullscreenArmed = true; }
  }
  function exitFullscreen() {
    var leave = document.exitFullscreen || document.webkitExitFullscreen;
    if (leave) try { leave.call(document); } catch (e) {}
  }
  document.addEventListener("pointerup", function () {
    if (fullscreenArmed) { fullscreenArmed = false; goFullscreen(); }
  }, true);
  // Back (cassim.app.back): the app keeps history entries above its own, and Chrome skips those
  // a page adds after a Back without a tap or a key since. So the first tap or key after a Back
  // tells the app it may push them again; history_go takes the history back past them.
  var backTopUp = true;
  var lastPop = 0;
  window.addEventListener("popstate", function () { backTopUp = true; lastPop = Date.now(); });
  function activated(event) {
    if (!backTopUp || (event.type === "keydown" && event.key === "Escape")) return;
    backTopUp = false;
    bus.postMessage({op: "activated"});
  }
  document.addEventListener("pointerup", activated, true);
  window.addEventListener("keydown", activated, true);
  // Caps lock (decision 0024): Flet's key events do not say whether it is on. Told with the first
  // key or tap, before Flet has the key, and when it changes; and again after the window was left,
  // as it may have been changed elsewhere (or another tab's page may have told this one's app).
  var capsLock = null;
  function tellCaps(event) {
    if (!event.getModifierState) return;  // autofill sends key events that are not
    var on = event.getModifierState("CapsLock");
    if (on === capsLock) return;
    capsLock = on;
    bus.postMessage({op: "caps", on: on});
  }
  ["keydown", "keyup", "pointerdown"].forEach(function (type) {
    window.addEventListener(type, tellCaps, true);
  });
  window.addEventListener("blur", function () { capsLock = null; });
  document.addEventListener("fullscreenchange", tell);
  window.addEventListener("resize", function () { requestAnimationFrame(tell); });
  // A fold can change the segments without a resize (measured with DevTools' emulation): the
  // media features change, and the posture
  ["horizontal", "vertical"].forEach(function (axis) {
    try {
      window.matchMedia("(" + axis + "-viewport-segments: 2)").addEventListener("change",
        function () { requestAnimationFrame(tell); });
    } catch (e) {}
  });
  if (navigator.devicePosture && navigator.devicePosture.addEventListener) {
    navigator.devicePosture.addEventListener("change", function () {
      requestAnimationFrame(tell);
    });
  }
  window.addEventListener("beforeinstallprompt", function (e) {
    e.preventDefault();
    window.cassimInstallEvent = e;
    tell();
  });
  window.addEventListener("appinstalled", function () {
    window.cassimInstallEvent = null;
    tell();
  });
  bus.onmessage = function (m) {
    var op = m.data && m.data.op;
    if (op === "hello") { capsLock = null; tell(); }
    else if (op === "install" && window.cassimInstallEvent) {
      var e = window.cassimInstallEvent;
      window.cassimInstallEvent = null;
      e.prompt();
      tell();
    } else if (op === "fullscreen") goFullscreen();
    else if (op === "exit_fullscreen") exitFullscreen();
    else if (op === "orientation") window.cassimOrientation.setTurn(m.data.turn);
    // Only the tab whose Back it answers: the channel reaches every tab of the site.
    else if (op === "history_go" && document.visibilityState === "visible" &&
             Date.now() - lastPop < 5000) history.go(m.data.delta);
    else if (op === "check_update") checkUpdate();
    else if (op === "retry_offline") retryOffline();
    else if (op === "reload_update" && waitingUpdate) {
      window.cassimUpdateRequested = true;
      waitingUpdate.postMessage("skipWaiting");
    }
  };
  // Keep the waiting worker until the user chooses Reload in the CASSim menu.
  function offer(worker) {
    waitingUpdate = worker;
    tellStatus();
  }
  // Ask the server for a newer service worker now, rather than at the browser's next check.
  function checkUpdate() {
    function answer(result) { bus.postMessage({op: "update", result: result}); }
    if (!("serviceWorker" in navigator)) { answer("unsupported"); return; }
    navigator.serviceWorker.getRegistration().then(function (reg) {
      if (!reg) { answer("unsupported"); return; }
      if (reg.waiting) { offer(reg.waiting); answer("ready"); return; }
      return reg.update().then(function () {
        answer(reg.installing ? "downloading" : reg.waiting ? "ready" : "current");
        if (reg.waiting) offer(reg.waiting);
      });
    }).catch(function () { answer("offline"); });
  }
  var statusSupported = false;
  function offlineStatus(state, text, canRetry) {
    offline.dataset.state = state;
    offlineText.textContent = text;
    offlineRetry = canRetry;
    tellStatus();
  }
  if (!("serviceWorker" in navigator)) {
    offlineStatus("unavailable", "Offline unavailable in this browser.", false);
    return;
  }
  function checkOffline() {
    if (!offlineSupported) {
      offlineStatus("unavailable", "This CDN build requires a network connection.", false);
      return;
    }
    var worker = navigator.serviceWorker.controller;
    if (!worker) return;
    var channel = new MessageChannel();
    var timeout = setTimeout(function () {
      offlineStatus("unavailable", "Offline availability could not be verified.", true);
      channel.port1.close();
    }, 5000);
    channel.port1.onmessage = function (event) {
      clearTimeout(timeout);
      channel.port1.close();
      statusSupported = true;
      if (!event.data || !event.data.ready) {
        offlineStatus("unavailable", "Offline files are incomplete. Reconnect and retry.", true);
        return;
      }
      offlineStatus("ready", "Ready for offline use.", false);
      if (navigator.storage && navigator.storage.persist)
        navigator.storage.persist().catch(function (error) {
          console.warn("Persistent storage request failed:", error);
        });
    };
    worker.postMessage("offline-status", [channel.port2]);
  }
  var reloading = false;
  navigator.serviceWorker.addEventListener("controllerchange", function () {
    if (!reloading && window.cassimUpdateRequested) { reloading = true; location.reload(); }
    else checkOffline();
  });
  function register() {
    offlineStatus("checking", "Preparing offline files...", false);
    navigator.serviceWorker.register("flutter_service_worker.js").then(function (reg) {
    function watch(worker) {
      function changed() {
        if (worker.state === "installed" && navigator.serviceWorker.controller) offer(worker);
        if (worker.state === "redundant" && waitingUpdate === worker) {
          waitingUpdate = null;
          tellStatus();
        }
        if (worker.state === "redundant" && !navigator.serviceWorker.controller)
          offlineStatus("unavailable", "Offline installation failed. Reconnect and retry.", true);
        else if (worker.state === "redundant" && offline.dataset.state === "ready") {
          offlineStatus("update_failed", "Update failed. Current version is ready offline.", true);
        }
      }
      worker.addEventListener("statechange", changed);
      changed();
    }
    if (reg.waiting && navigator.serviceWorker.controller) offer(reg.waiting);
    if (reg.installing) watch(reg.installing);
    reg.addEventListener("updatefound", function () { watch(reg.installing); });
    if (navigator.serviceWorker.controller) checkOffline();
    else if (!reg.installing)
      offlineStatus("unavailable", "Offline availability could not be verified.", true);
    }).catch(function (error) {
      console.error("Offline registration failed:", error);
      offlineStatus("unavailable", "Offline installation failed. Reconnect and retry.", true);
    });
  }
  function retryOffline() {
    if (offline.dataset.state === "update_failed") {
      offlineStatus("checking", "Checking for an update...", false);
      navigator.serviceWorker.getRegistration().then(function (reg) {
        return reg.update();
      }).then(checkOffline).catch(function (error) {
        console.error("Update retry failed:", error);
        offlineStatus("update_failed", "Update failed. Current version is ready offline.", true);
      });
      return;
    }
    var worker = navigator.serviceWorker.controller;
    if (!worker) { register(); return; }
    if (!statusSupported) {
      offlineStatus("checking", "Checking for an offline update...", false);
      navigator.serviceWorker.getRegistration().then(function (reg) {
        return reg.update();
      }).then(register).catch(function (error) {
        console.error("Offline update check failed:", error);
        offlineStatus("unavailable", "Offline update failed. Reconnect and retry.", true);
      });
      return;
    }
    offlineStatus("checking", "Repairing offline files...", false);
    var channel = new MessageChannel();
    var timer = setTimeout(function () {
      offlineStatus("unavailable", "Offline repair timed out. Reconnect and retry.", true);
      channel.port1.close();
    }, 180000);
    channel.port1.onmessage = function (event) {
      clearTimeout(timer);
      channel.port1.close();
      if (event.data && event.data.ready) checkOffline();
      else offlineStatus("unavailable", "Offline repair failed. Reconnect and retry.", true);
    };
    worker.postMessage("offline-repair", [channel.port2]);
  }
  register();
})();
</script>"""


def project_version() -> str:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return data["project"]["version"]


def flet_version() -> str:
    import flet.version

    return flet.version.flet_version


def run(*cmd: str, cwd: Path = ROOT) -> None:
    done = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False)
    if done.returncode:
        raise SystemExit(f"{' '.join(cmd)} failed:\n{done.stdout}\n{done.stderr}")


def pyodide_version(dist: Path) -> str:
    return json.loads((dist / "pyodide" / "package.json").read_text(encoding="utf-8"))["version"]


def shipped_versions(lock: dict[str, Any], pyodide: str, bundle: Bundle) -> dict[str, str]:
    """The versions the About box shows for a build: CASSim, Pyodide, Flet and the engine's
    packages (SymPy, mpmath) as Pyodide's lock file pins them."""
    found = {"CASSim": project_version(), "Pyodide": pyodide, "Flet": flet_version()}
    names = {"sympy": "SymPy", "mpmath": "mpmath"}
    for package in bundle.engine_packages:
        found[names.get(package, package)] = str(lock["packages"][package]["version"])
    return found


def copy_package(
    target: Path,
    bundle: Bundle,
    *,
    ui: bool,
    source: str | None = None,
    versions: dict[str, str] | None = None,
) -> None:
    """Copy the `cassim` package into `target`: only the bundle's devices, with or without the
    Flet views, and its own `bundle.py` (with the shipped `versions` and source)."""
    devices = ROOT / "src" / "cassim" / "devices"

    def ignore(folder: str, names: list[str]) -> set[str]:
        skip = {"__pycache__", "assets", *([] if ui else ["app", "ui"])}
        if Path(folder) == devices:  # the devices this bundle does not hold
            skip |= {n for n in names if (devices / n).is_dir() and n not in bundle.devices}
        return {n for n in names if n in skip or n.endswith(".pyc")}

    shutil.copytree(ROOT / "src" / "cassim", target / "cassim", ignore=ignore)
    (target / "cassim" / "bundle.py").write_text(
        BUNDLE_PY.format(
            name=bundle.name,
            devices=bundle.devices,
            source=source or bundle.source,
            versions=versions or {},
        ),
        encoding="utf-8",
    )


def stage(version: str, bundle: Bundle) -> None:
    """A throwaway app folder: main.py, the cassim package and a pyproject for Flet."""
    if STAGE.exists():
        shutil.rmtree(STAGE)
    (STAGE / "src").mkdir(parents=True)
    (STAGE / "src" / "main.py").write_text(MAIN_PY, encoding="utf-8")
    copy_package(STAGE / "src", bundle, ui=True)
    # Flet copies src/assets into the site root (decision 0016), so fonts/... is served at fonts/...
    # The window icon is for the desktop app only; `write_icons` redraws the other icons.
    shutil.copytree(
        ROOT / "src" / "cassim" / "app" / "assets",
        STAGE / "src" / "assets",
        ignore=shutil.ignore_patterns("*.ico"),
    )
    (STAGE / "pyproject.toml").write_text(
        STAGE_PYPROJECT.format(version=version, flet=flet_version()), encoding="utf-8"
    )


def lock_file(dist: Path) -> dict[str, Any]:
    return json.loads((dist / "pyodide" / "pyodide-lock.json").read_text(encoding="utf-8"))


def download_pyodide(url: str) -> bytes:
    """Retry transient CDN failures; keep the final failure visible to the caller."""
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            if attempt == 2 or (error.code != 429 and error.code < 500):
                raise
        except urllib.error.URLError, TimeoutError:
            if attempt == 2:
                raise
        print(f"Pyodide download failed; retrying {url}", file=sys.stderr)
        time.sleep(2**attempt)
    raise RuntimeError("Pyodide download exhausted its retries")


def verified(data: bytes, sha256: str, file_name: str) -> bytes:
    """`data` if its SHA-256 is the expected one. A wheel that fails is never put in a site."""
    found = hashlib.sha256(data).hexdigest()
    if found != sha256:
        raise RuntimeError(f"{file_name}: SHA-256 is {found}, expected {sha256}; not used")
    return data


def locked_wheel_sha256(file_name: str) -> str:
    """The SHA-256 that `uv.lock` records for a wheel, so a download is checked against the lock."""
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    for package in lock["package"]:
        for wheel in package.get("wheels", []):
            if wheel["url"].rsplit("/", 1)[-1] == file_name:
                return wheel["hash"].removeprefix("sha256:")
    raise RuntimeError(f"{file_name} is not in uv.lock, so its download cannot be checked")


def pyodide_wheel(dist: Path, name: str) -> Path:
    """A package from Pyodide's own distribution, downloaded once into `WHEELS`.

    Checked against the SHA-256 in the Pyodide lock file that Flet ships, on every use.
    """
    package = lock_file(dist)["packages"][name]
    file_name = package["file_name"]
    version = pyodide_version(dist)
    target = WHEELS / file_name
    if not target.exists():
        WHEELS.mkdir(parents=True, exist_ok=True)
        url = f"https://cdn.jsdelivr.net/pyodide/v{version}/full/{file_name}"
        target.write_bytes(verified(download_pyodide(url), package["sha256"], file_name))
    verified(target.read_bytes(), package["sha256"], file_name)
    return target


def pypi_wheel(name: str, version: str) -> Path:
    """A pure-Python wheel from PyPI, downloaded once into `WHEELS`.

    Checked against the SHA-256 in `uv.lock`, on every use.
    """
    found = sorted(WHEELS.glob(f"{name}-{version}-*.whl"))
    if found:
        verified(found[0].read_bytes(), locked_wheel_sha256(found[0].name), found[0].name)
        return found[0]
    WHEELS.mkdir(parents=True, exist_ok=True)
    meta = json.loads(urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json").read())
    wheel = next(u for u in meta["urls"] if u["packagetype"] == "bdist_wheel")
    file_name = wheel["filename"]
    data = urllib.request.urlopen(wheel["url"]).read()
    target = WHEELS / file_name
    target.write_bytes(verified(data, locked_wheel_sha256(file_name), file_name))
    return target


def vendor_pyodide(dist: Path) -> None:
    """Copy the packages Pyodide loads at run time (`RUNTIME_PACKAGES`) into dist/pyodide."""
    for name in RUNTIME_PACKAGES:
        wheel = pyodide_wheel(dist, name)
        shutil.copyfile(wheel, dist / "pyodide" / wheel.name)


def same_python(dist: Path) -> bool:
    """Whether this Python writes bytecode that the site's Pyodide can load."""
    theirs = lock_file(dist)["info"]["python"].split(".")[:2]
    return theirs == [str(sys.version_info.major), str(sys.version_info.minor)]


def compile_tree(root: Path, runs_at: str, *, keep_source: bool) -> None:
    """Compile every module below `root`, so the browser does not have to at each start.

    Pyodide's file system is in memory, so nothing it compiles is kept: without this every start
    compiles every imported module again (SymPy alone is several seconds). `runs_at` is the folder
    the tree is unpacked to, for tracebacks. With `keep_source` the bytecode sits in `__pycache__`
    and is loaded unchecked; without it only the `.pyc` files are left, which halves the archive.
    """
    compileall.compile_dir(
        str(root),
        quiet=2,
        ddir=runs_at,
        legacy=not keep_source,
        invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH,
        workers=0,
    )
    if not keep_source:
        for source in root.rglob("*.py"):
            if source.with_suffix(".pyc").exists():
                source.unlink()


def unpack_wheels(dist: Path, wheels: list[Path], target: Path, runs_at: str) -> None:
    """Unpack third-party wheels into `target`, as bytecode when this Python matches Pyodide's."""
    for wheel in wheels:
        with zipfile.ZipFile(wheel) as archive:
            archive.extractall(target)
    if same_python(dist):
        compile_tree(target, runs_at, keep_source=False)


@functools.cache  # one stamp for the whole build: the UI and the engine archives agree
def build_stamp() -> str:
    """The build's date (UTC) and commit, `2026-12-03 · 1e6ba40`, shown after the version on
    Home and in About, so a report can name the exact build; the date alone outside Git."""
    date = time.strftime("%Y-%m-%d", time.gmtime())
    done = subprocess.run(
        ("git", "rev-parse", "--short=7", "HEAD"),
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    commit = done.stdout.strip() if done.returncode == 0 else ""
    changed = subprocess.run(
        ("git", "status", "--porcelain", "--untracked-files=no"),
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    if commit and changed:  # a preview of uncommitted work is not that commit
        commit += "+dirty"
    return f"{date} · {commit}" if commit else date


def copy_cassim(target: Path, dist: Path, runs_at: str, bundle: Bundle, *, ui: bool) -> None:
    """Copy the bundle's `cassim` package (with or without the UI) into `target` and compile it."""
    versions = shipped_versions(lock_file(dist), pyodide_version(dist), bundle)
    versions["Build"] = build_stamp()
    copy_package(target, bundle, ui=ui, versions=versions)
    if same_python(dist):
        compile_tree(target / "cassim", f"{runs_at}/cassim", keep_source=True)


def write_app_archive(dist: Path, bundle: Bundle) -> None:
    """`app.tar.gz`, which Flet's worker unpacks and runs: `main.py`, the `cassim` package, and
    Flet with its two pure-Python dependencies in `__pypackages__` (decision 0027).

    `flet publish` writes an archive whose `requirements.txt` makes the worker load micropip and
    install the Flet wheel at every start. With the packages already inside, it does neither.
    """
    home = "/home/pyodide"  # where Pyodide starts, and so where the archive is unpacked
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        shutil.copyfile(STAGE / "src" / "main.py", root / "main.py")
        shutil.copyfile(LICENCE, root / "LICENSE")
        copy_cassim(root, dist, home, bundle, ui=True)
        wheels = [
            pypi_wheel("flet", flet_version()),
            pypi_wheel("repath", REPATH_VERSION),
            pyodide_wheel(dist, "six"),
            *(pypi_wheel(name, package_version(name)) for name in bundle.app_packages),
        ]
        unpack_wheels(dist, wheels, root / "__pypackages__", f"{home}/__pypackages__")
        with tarfile.open(dist / "app.tar.gz", "w:gz") as archive:
            for file in sorted(f for f in root.rglob("*") if f.is_file()):
                archive.add(file, file.relative_to(root).as_posix())


# Fonts Flutter fetches for glyphs the bundled ones lack. They are committed under
# `tools/fallback_fonts/`, in the path Google's server uses, so a build needs no network for them.
# Each is served under the version this Flutter asks for (`vendor_fallback_fonts`).
# The offline e2e test fails on any other 404: if it names a new font, download it from
# https://fonts.gstatic.com/s/<path> into that folder. All are Noto fonts, SIL OFL 1.1.
FALLBACK_FONTS = ROOT / "tools" / "fallback_fonts"
# The icon's font: Noto Sans Bold cut down to the glyphs the icon draws (C, A, S, I, M and β), so
# icons look the same on every machine. Used at build time only; the licence is beside it.
ICON_FONT = ROOT / "tools" / "icon_font" / "NotoSans-Bold-icon.ttf"


# CASSim's licence (decision 0042): the site serves it as LICENSE.txt, and both archives carry it
# as LICENSE.
LICENCE = ROOT / "LICENSE"


def write_licence(dist: Path) -> None:
    shutil.copyfile(LICENCE, dist / "LICENSE.txt")


def vendor_fallback_fonts(dist: Path) -> None:
    """Put each fallback font where the build's Flutter asks for it: a new Flutter names a later
    version of the same file (`notosans/v37/...` became `v42` in Flutter 3.50), and a font it
    does not find is drawn as boxes."""
    engine = (dist / "main.dart.js").read_text(encoding="utf-8")
    for font in sorted(FALLBACK_FONTS.rglob("*.woff2")):
        family, _, name = font.relative_to(FALLBACK_FONTS).parts
        asked = re.search(rf'"({family}/v\d+/{re.escape(name)})"', engine)
        if asked is None:
            raise SystemExit(f"Flutter no longer asks for {family}/{name}; see FALLBACK_FONTS")
        target = dist / "assets" / "fonts" / asked[1]
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(font, target)


def write_engine_zip(dist: Path, bundle: Bundle) -> None:
    """`cassim.zip`: everything the engine worker imports (it boots its own Pyodide): the `cassim`
    package without the UI, and SymPy with mpmath."""
    lib = "/cassim_lib"  # where `ENGINE_JS` in cassim.app.worker_script unpacks it
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        shutil.copyfile(LICENCE, root / "LICENSE")
        copy_cassim(root, dist, lib, bundle, ui=False)
        wheels = [pyodide_wheel(dist, name) for name in bundle.engine_packages]
        unpack_wheels(dist, wheels, root, lib)
        with zipfile.ZipFile(dist / "cassim.zip", "w", zipfile.ZIP_DEFLATED) as archive:
            for file in sorted(f for f in root.rglob("*") if f.is_file()):
                archive.write(file, file.relative_to(root).as_posix())


ICON_INK = "#e8e8e8"
# A single-app site's icon carries its Home symbol where the testing icon carries β: the
# double-struck N for the Nspire, a double-struck C for the ClassPad, < > for Pseudocode & Python
# and a flask for Scientific
# (`cassim.app.home`). Drawn in strokes, so the icon font needs no more glyphs.
ICON_MARKS = ("nspire", "classpad", "pseudocode", "scientific")


def draw_mark(draw: PILDraw, kind: str, cx: float, cy: float, h: float) -> None:
    """A Home symbol about `h` high, centred on (cx, cy)."""
    w = max(2, round(h * 0.19))  # the stroke
    top, bottom = cy - h / 2, cy + h / 2
    if kind == "nspire":  # a double-struck N: the left stem is split by a thin line
        left, right = cx - h * 0.38, cx + h * 0.38
        draw.line((left, bottom, left, top), fill=ICON_INK, width=w)
        split = left + w * 1.25
        draw.line(
            (split, bottom - w * 0.5, split, top + w * 1.4),
            fill=THEME,
            width=max(1, round(w * 0.35)),
        )
        draw.line((left, top, right, bottom), fill=ICON_INK, width=w)
        draw.line((right, bottom, right, top), fill=ICON_INK, width=w)
    elif kind == "classpad":  # a double-struck C: an open ring, its left side split by a thin line
        r = h * 0.46
        box = (cx - r, cy - r, cx + r, cy + r)
        draw.arc(box, start=50, end=310, fill=ICON_INK, width=w)
        split = cx - r + w * 0.5  # inside the stroke (PIL draws it inwards from the radius)
        draw.line(
            (split, cy - r * 0.55, split, cy + r * 0.55),
            fill=THEME,
            width=max(1, round(w * 0.35)),
        )
    elif kind == "pseudocode":  # < >
        for sign in (-1, 1):
            tip, back = cx + sign * h * 0.5, cx + sign * h * 0.14
            points = (back, top + h * 0.1, tip, cy, back, bottom - h * 0.1)
            draw.line(points, fill=ICON_INK, width=w, joint="curve")
    elif kind == "scientific":  # a flask: a neck with a lip, sloping sides, a liquid line
        neck, base, shoulder = h * 0.16, h * 0.46, top + h * 0.34
        outline = [
            (cx - neck, top),
            (cx - neck, shoulder),
            (cx - base, bottom),
            (cx + base, bottom),
            (cx + neck, shoulder),
            (cx + neck, top),
        ]
        draw.line(outline, fill=ICON_INK, width=w, joint="curve")
        draw.line((cx - neck * 1.7, top, cx + neck * 1.7, top), fill=ICON_INK, width=w)
        level = top + h * 0.68
        half = neck + (base - neck) * (level - shoulder) / (bottom - shoulder)
        draw.line((cx - half + w, level, cx + half - w, level), fill=ICON_INK, width=max(1, w // 2))


def draw_icon(size: int, *, beta: bool = False, mark: str = "") -> PILImage:
    """The app icon, CASSim's own artwork: CAS over a blue SIM bar, in a rounded square. The
    testing site adds β after SIM; a single-app site adds its Home symbol there (`mark`)."""
    from PIL import Image, ImageDraw, ImageFont

    def bold(px: float) -> FreeTypeFont | PILFont:
        return ImageFont.truetype(ICON_FONT, int(px))

    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((0, 0, size - 1, size - 1), radius=size // 5, fill=THEME)
    draw.rounded_rectangle(
        (0, 0, size - 1, size - 1), radius=size // 6, outline=ACCENT, width=max(2, size // 32)
    )
    draw.text((size / 2, size * 0.36), "CAS", fill=ICON_INK, font=bold(size * 0.36), anchor="mm")
    sim, gap = bold(size * 0.21), size * 0.015
    widths = [draw.textlength(c, font=sim) for c in "SIM"]
    text_w = sum(widths) + 2 * gap
    bar_w, bar_h, mid = text_w + size * 0.12, size * 0.26, size * 0.69
    draw.rounded_rectangle(
        (size / 2 - bar_w / 2, mid - bar_h / 2, size / 2 + bar_w / 2, mid + bar_h / 2),
        radius=size // 28,
        fill=ACCENT,
    )
    x = size / 2 - text_w / 2
    for letter, width in zip("SIM", widths, strict=True):
        draw.text((x, mid), letter, fill=THEME, font=sim, anchor="lm")
        x += width + gap
    if mark:
        draw_mark(draw, mark, x - gap + size * 0.13, mid - size * 0.075, size * 0.15)
    elif beta:
        draw.text(
            (x - gap + size * 0.115, mid - size * 0.09),
            "β",
            fill=ICON_INK,
            font=bold(size * 0.18),
            anchor="mm",
        )
    return img


def write_icons(dist: Path, bundle: Bundle) -> None:
    """App icons and the favicon (all the same artwork; no TI artwork). The testing site's carry
    β; a single-app site's carry that app's Home symbol."""
    from PIL import Image

    beta = bundle.product == "CASSimᵝ"
    single = bundle.devices[0] if bundle.name != "all" and len(bundle.devices) == 1 else ""
    mark = single if single in ICON_MARKS else ""

    def icon(size: int) -> PILImage:
        return draw_icon(size, beta=beta, mark=mark)

    out = dist / "icons"
    out.mkdir(exist_ok=True)
    icon(192).save(out / "icon-192.png")
    icon(512).save(out / "icon-512.png")
    # Maskable: the launcher crops to its own shape, so keep the artwork inside the safe zone.
    maskable = Image.new("RGBA", (512, 512), THEME)
    inner = icon(512).resize((360, 360), Image.Resampling.LANCZOS)
    maskable.paste(inner, (76, 76), inner)
    maskable.save(out / "icon-maskable-512.png")
    icon(64).save(dist / "favicon.png")  # Flet's index.html links this file
    # Flet's web client ships its own artwork under these names and its index.html uses them, so
    # each is replaced: none of Flet's icons is left in a site or in a local run.
    maskable.resize((192, 192), Image.Resampling.LANCZOS).save(out / "icon-maskable-192.png")
    touch = Image.new("RGBA", (192, 192), THEME)  # iOS paints transparent corners black
    touch.paste(icon(192), (0, 0), icon(192))
    touch.save(out / "apple-touch-icon-192.png")
    icon(192).save(out / "loading-animation.png")


APP_ASSETS = ROOT / "src" / "cassim" / "app" / "assets"
WINDOW_ICON = "icons/cassim.ico"  # the desktop window's icon (`cassim.app.main.WINDOW_ICON`)
WINDOW_ICON_SIZES = (16, 24, 32, 48, 64, 256)


def write_dev_icons(assets: Path = APP_ASSETS) -> None:
    """The icons a local run shows (`cassim`, `cassim --web`, `flet run`): the plain CASSim
    artwork, committed in the app's assets because nothing draws icons when the app starts. A
    build copies them into the site and then `write_icons` replaces them with its bundle's own.
    Run `python -m tools.publish --dev-icons` after changing the artwork."""
    write_icons(assets, bundles()["all"])
    draw_icon(256).save(
        assets / WINDOW_ICON, format="ICO", sizes=[(size, size) for size in WINDOW_ICON_SIZES]
    )


def description(bundle: Bundle) -> str:
    """The site's description: a single-app site's own, else the shared one."""
    if bundle.name != "all" and len(bundle.devices) == 1:
        return DESCRIPTIONS.get(bundle.devices[0], DESCRIPTION)
    return DESCRIPTION


def write_manifest(dist: Path, bundle: Bundle) -> None:
    manifest = {
        "name": bundle.product,
        "short_name": bundle.product,
        "description": description(bundle),
        "start_url": "./",
        "scope": "./",
        "display": "standalone",
        "display_override": ["fullscreen", "standalone"],  # a phone hides its status bar too
        "background_color": THEME,
        "theme_color": THEME,
        "icons": [
            {"src": "icons/icon-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": "icons/icon-512.png", "sizes": "512x512", "type": "image/png"},
            {
                "src": "icons/icon-maskable-512.png",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "maskable",
            },
        ],
    }
    (dist / "manifest.webmanifest").write_text(json.dumps(manifest, indent=1), encoding="utf-8")


def patch_index(dist: Path, bundle: Bundle, *, cdn: bool) -> None:
    index = dist / "index.html"
    text = index.read_text(encoding="utf-8")
    if not cdn:
        text = text.replace(
            'pyodideUrl="pyodide/pyodide.mjs"', 'pyodideUrl="./pyodide/pyodide.mjs"'
        )
    # Flet's own metadata names the app "src"; the browser would use its manifest.json first.
    text = re.sub(r'<link rel="manifest" href="manifest\.json">\s*', "", text)
    text = re.sub(
        r"<title>.*?</title>", f"<title>{bundle.product}</title>", text, count=1, flags=re.S
    )
    text = re.sub(
        r'(<meta name="apple-mobile-web-app-title" content=")[^"]*"',
        rf'\g<1>{bundle.product}"',
        text,
    )
    text = re.sub(
        r'(<meta name="description" content=")[^"]*"',
        rf'\g<1>{description(bundle)}"',
        text,
        count=1,
    )
    (dist / "manifest.json").unlink(missing_ok=True)
    # `replace`, not `re.sub`, which takes the backslashes of a script for its own
    text = text.replace("</head>", HEAD_TAGS + "\n</head>", 1)
    body = BODY_TAGS.replace("/*CASSIM_OFFLINE_SUPPORTED*/", "false" if cdn else "true")
    scripts = ORIENTATION_SCRIPT + "\n" + KEYS_SCRIPT + "\n" + CODE_SCRIPT + "\n" + COVER_SCRIPT
    body = body.replace("/*CASSIM_ORIENTATION*/", scripts)
    body = body.replace(
        "/*CASSIM_APP_SHORTCUTS*/", json.dumps(computer_shortcuts(bundle), separators=(",", ":"))
    )
    body = body.replace(
        "/*CASSIM_BROWSER_SHORTCUTS*/",
        json.dumps(sorted(ALWAYS_BLOCK_BROWSER_SHORTCUTS), separators=(",", ":")),
    )
    text = text.replace("</body>", body + "\n</body>", 1)
    # Flutter's loader would register `flutter_service_worker.js?v=...` as well, which the browser
    # treats as a new version of ours; the registration in BODY_TAGS is the only one.
    bootstrap = dist / "flutter_bootstrap.js"
    boot = bootstrap.read_text(encoding="utf-8")
    boot, n = re.subn(r"serviceWorkerSettings:\s*\{.*?\},\s*", "", boot, count=1, flags=re.S)
    if n != 1:
        raise SystemExit("flutter_bootstrap.js has no serviceWorkerSettings block to remove")
    bootstrap.write_text(boot, encoding="utf-8")
    index.write_text(text, encoding="utf-8")


def add_home_font(dist: Path) -> None:
    """Home's app letters (cassim.app.home.HOME_FONT): Noto Sans Math cut to just those letters,
    listed in Flutter's font manifest, whose fonts are loaded before the first frame. Registered
    by the app instead, the font came after Home was drawn, and the letters flashed as boxes."""
    from fontTools import subset  # only a build needs it

    from cassim.app.home import APP_GLYPHS, HOME_FONT, HOME_FONT_FILE

    asset = "fonts/cassim-home.ttf"  # under `assets/`, as the manifest's paths are
    options = subset.Options()
    options.name_IDs = [0, 1, 2, 3, 4, 5, 6, 13, 14]  # its names, copyright and licence
    font = subset.load_font(str(APP_ASSETS / HOME_FONT_FILE), options)
    cutter = subset.Subsetter(options)
    cutter.populate(text="".join(APP_GLYPHS.values()))
    cutter.subset(font)
    (dist / "assets" / "fonts").mkdir(parents=True, exist_ok=True)
    subset.save_font(font, str(dist / "assets" / asset), options)
    manifest = dist / "assets" / "FontManifest.json"
    families = [
        f for f in json.loads(manifest.read_text(encoding="utf-8")) if f["family"] != HOME_FONT
    ]
    families.append({"family": HOME_FONT, "fonts": [{"asset": asset}]})
    manifest.write_text(json.dumps(families, indent=2), encoding="utf-8")


def copy_glyph(target: TTFont, source: TTFont, code: int) -> None:
    """Copy the glyph for `code` from the font `source` into `target` (fontTools fonts with
    outlines in `glyf`), scaled to the target's units, at its own width, under its character."""
    from fontTools.pens.recordingPen import DecomposingRecordingPen  # only a build needs them
    from fontTools.pens.transformPen import TransformPen
    from fontTools.pens.ttGlyphPen import TTGlyphPen

    found = (source.getBestCmap() or {})[code]
    scale = target["head"].unitsPerEm / source["head"].unitsPerEm  # ty: ignore[missing-attribute]
    outline = DecomposingRecordingPen(source.getGlyphSet())
    source.getGlyphSet()[found].draw(outline)
    pen = TTGlyphPen(None)
    outline.replay(TransformPen(pen, (scale, 0, 0, scale, 0, 0)))
    name = f"uni{code:04X}" if code <= 0xFFFF else f"u{code:05X}"
    glyph = pen.glyph()
    glyf = target["glyf"]
    glyf[name] = glyph
    glyph.recalcBounds(glyf)
    target["hmtx"][name] = (round(source["hmtx"][found][0] * scale), glyph.xMin)
    for table in target["cmap"].tables:
        if table.isUnicode() and (code <= 0xFFFF or table.format == 12):
            table.cmap[code] = name


def add_code_font(dist: Path) -> None:
    """The Pseudocode & Python code font (cassim.app.code_text.CODE_FONT_FILE):
    Roboto Mono with every character of CODE_FONT_RANGES it lacks copied in from Noto Sans
    Math, Noto Sans Symbols 2 or Noto Sans, so the code's text field and the code in colour
    under it draw each character from the same font, at the same width and height."""
    from fontTools.ttLib import TTFont  # only a build needs it

    from cassim.app.code_text import CODE_FONT_FILE, CODE_FONT_SOURCE
    from cassim.devices.pseudocode.ui.app import CODE_FONT_RANGES

    code_font = TTFont(APP_ASSETS / CODE_FONT_SOURCE)
    sources = [
        TTFont(APP_ASSETS / "fonts" / "NotoSansMath-Regular.ttf"),
        TTFont(APP_ASSETS / "fonts" / "NotoSansSymbols2-Regular.ttf"),
        *(TTFont(path) for path in sorted((FALLBACK_FONTS / "notosans").rglob("*.woff2"))),
    ]
    have = set(code_font.getBestCmap() or {})
    for low, high in CODE_FONT_RANGES:
        for code in range(low, high + 1):
            if code in have:
                continue
            source = next((f for f in sources if code in (f.getBestCmap() or {})), None)
            if source is not None:
                copy_glyph(code_font, source, code)
                have.add(code)
    if "hdmx" in code_font:
        del code_font["hdmx"]  # device widths per glyph, optional; the new glyphs have none
    code_font["maxp"].numGlyphs = len(code_font.getGlyphOrder())
    target = dist / CODE_FONT_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    code_font.save(target)


# Symbols in ordinary text that Roboto lacks and a colour emoji font has: left to its own font
# fallback, Flutter 3.47 asks for that font, which the site does not ship, and draws a box.
TEXT_SYMBOLS = "↔▶◀☑⚙✔"


def add_text_glyphs(dist: Path) -> None:
    """Copy the testing site's mark (cassim.app.about.BETA_MARK) and `TEXT_SYMBOLS` into Roboto,
    the text font Flutter loads before its first frame, from the Noto fonts that have them. For
    the mark, Flutter fetched its Noto Sans slice when it first met it and drew a box until it
    came. Each glyph is scaled to Roboto's units and added with its width and character."""
    from fontTools.ttLib import TTFont  # only a build needs it

    from cassim.app.about import BETA_MARK

    roboto_file = dist / "assets" / "fonts" / "roboto.woff2"
    roboto = TTFont(roboto_file)
    have = roboto.getBestCmap() or {}
    wanted = [code for code in map(ord, BETA_MARK + TEXT_SYMBOLS) if code not in have]
    if not wanted:
        return  # a later Roboto has them, or this build has them already
    sources = [
        *(TTFont(path) for path in sorted((FALLBACK_FONTS / "notosans").rglob("*.woff2"))),
        TTFont(APP_ASSETS / "fonts" / "NotoSansSymbols2-Regular.ttf"),
        TTFont(APP_ASSETS / "fonts" / "NotoSansMath-Regular.ttf"),
        *(TTFont(path) for path in sorted((FALLBACK_FONTS / "notosanssymbols").rglob("*.woff2"))),
    ]
    for code in wanted:
        copy_glyph(roboto, next(f for f in sources if code in (f.getBestCmap() or {})), code)
    if "hdmx" in roboto:
        del roboto["hdmx"]  # device widths per glyph, optional; the new glyphs have none
    roboto.save(roboto_file)


def load_maths_fonts_first(dist: Path) -> None:
    """List the KaTeX fonts with those Flutter loads before its first frame. Flet 1.1 loads them
    when a Markdown control first draws LaTeX, but our own maths (cassim.app.math_canvas) names
    them on a canvas, which loads nothing: it would be drawn in Roboto, at KaTeX's widths."""
    assets = dist / "assets"
    manifest = assets / "FontManifest.json"
    families = json.loads(manifest.read_text(encoding="utf-8"))
    later = json.loads((assets / "DeferredFontManifest.json").read_text(encoding="utf-8"))
    listed = {f["family"] for f in families}
    families += [f for f in later if "/KaTeX_" in f["family"] and f["family"] not in listed]
    if not any("/KaTeX_" in f["family"] for f in families):
        raise SystemExit("Flet's KaTeX fonts have moved; our own maths needs them")
    manifest.write_text(json.dumps(families, indent=2), encoding="utf-8")


def check_renderer(dist: Path) -> None:
    """Fail the build unless it uses CanvasKit, the one renderer `remove_unused_files` keeps."""
    if 'flet.webRenderer="canvaskit"' not in (dist / "index.html").read_text(encoding="utf-8"):
        raise SystemExit("The build must use the CanvasKit renderer; the others are removed")


# Files `flet publish` writes that a CanvasKit build never loads, yet the service worker would
# download at install: Flutter's other renderers (skwasm with the WebAssembly build of the app,
# wimp, the web paragraph CanvasKit), every debug symbol file, and Pyodide's
# command-line launchers and TypeScript declarations. About 35 MB of every site (2026-12-03).
UNUSED_FILES = (
    "main.dart.wasm",
    "main.dart.mjs",
    "canvaskit/skwasm*",
    "canvaskit/wimp*",
    "**/*.symbols",
    "pyodide/python",
    "pyodide/python.bat",
    "pyodide/python.exe",
    "pyodide/python_cli_entry.mjs",
    "pyodide/*.d.ts",
)
UNUSED_FOLDERS = (  # removed with all they hold
    "canvaskit/webparagraph",
    # Flet's shadcn components, which CASSim has none of: fonts fetched only when one is shown
    "assets/packages/lucide_icons_flutter",
    "assets/packages/shadcn_ui",
    # The same for its Windows-style icons and its Rive animations (Flet 1.2, 7.3 MB)
    "assets/packages/flet_fluent_ui",
    "rive_native",
)
SKWASM_BUILD = (
    '{"compileTarget":"dart2wasm","renderer":"skwasm","mainWasmPath":"main.dart.wasm",'
    '"jsSupportRuntimePath":"main.dart.mjs"},'
)


def remove_unused_files(dist: Path) -> float:
    """Delete `UNUSED_FILES`, `UNUSED_FOLDERS` and the skwasm build from Flutter's build list,
    so the loader can never ask for them; return the MB removed. CanvasKit is forced
    (`check_renderer` checks), and keeps both of its variants: chromium for Chrome and
    Edge, full for the rest."""
    bootstrap = dist / "flutter_bootstrap.js"
    boot = bootstrap.read_text(encoding="utf-8")
    if boot.count(SKWASM_BUILD) != 1:
        raise SystemExit("Flutter's build list changed; review UNUSED_FILES before publishing")
    bootstrap.write_text(boot.replace(SKWASM_BUILD, ""), encoding="utf-8", newline="")
    removed = 0
    for pattern in UNUSED_FILES:
        for file in dist.glob(pattern):
            if file.is_file():
                removed += file.stat().st_size
                file.unlink()
    for folder in (dist / name for name in UNUSED_FOLDERS):
        if folder.is_dir():
            removed += sum(f.stat().st_size for f in folder.rglob("*") if f.is_file())
            shutil.rmtree(folder)
    return removed / 1e6


def compress_stdlib(dist: Path) -> None:
    """Compress Python's standard library. Flet 1.1 ships it precompiled, which starts faster,
    but stored as it is: 10.6 MB to download where 4 will do."""
    path = dist / "pyodide" / "python_stdlib.zip"
    with zipfile.ZipFile(path) as archive:
        files = [(info, archive.read(info)) for info in archive.infolist()]
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for info, data in files:
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data)


def precache_files(dist: Path) -> list[str]:
    return sorted(
        f.relative_to(dist).as_posix()
        for f in dist.rglob("*")
        if f.is_file()
        and f.suffix != ".map"
        and f.name not in {"precache.json", "flutter_service_worker.js"}
    )


def content_hash(dist: Path) -> str:
    digest = hashlib.sha256()
    digest.update(SERVICE_WORKER.encode())
    digest.update(json.dumps([f for f in precache_files(dist) if f != "version.json"]).encode())
    for f in sorted(dist.rglob("*")):
        if f.is_file() and f.name not in {
            "precache.json",
            "flutter_service_worker.js",
            "version.json",
        }:
            digest.update(f.relative_to(dist).as_posix().encode())
            digest.update(f.read_bytes())
    return digest.hexdigest()[:10]


def add_offline_cache(dist: Path, version: str) -> int:
    """Write `version.json`, `precache.json` and the service worker; return the file count."""
    build = f"{version}+{content_hash(dist)}"
    (dist / "version.json").write_text(json.dumps({"version": build}), encoding="utf-8")
    files = precache_files(dist)
    manifest = {f: hashlib.sha256((dist / f).read_bytes()).hexdigest() for f in files}
    (dist / "precache.json").write_text(json.dumps(files), encoding="utf-8")
    (dist / "flutter_service_worker.js").write_text(
        SERVICE_WORKER.format(version=build).replace("/*CASSIM_MANIFEST*/", json.dumps(manifest)),
        encoding="utf-8",
    )
    return len(files)


def check_offline_assets(dist: Path) -> None:
    required = (
        "index.html",
        "flutter_bootstrap.js",
        "flutter.js",
        "main.dart.js",
        "python-worker.js",
        "python.js",
        "app.tar.gz",
        "cassim.zip",
        "pyodide/pyodide.mjs",
        "pyodide/pyodide.asm.wasm",
        "pyodide/python_stdlib.zip",
    )
    missing = [path for path in required if not (dist / path).is_file()]
    if missing:
        raise SystemExit(f"Offline build is missing required assets: {', '.join(missing)}")


def tree_size(root: Path) -> float:
    return sum(f.stat().st_size for f in root.rglob("*") if f.is_file()) / 1e6


def size_report(dist: Path, bundle: Bundle) -> str:
    """What a first visit downloads, in MB: the whole site and its largest parts."""
    parts = {
        "app archive (Flet, the shell, the UI)": dist / "app.tar.gz",
        "engine archive (the devices' engines)": dist / "cassim.zip",
        "Pyodide": dist / "pyodide",
        "Flutter (main.dart.*, canvaskit)": None,
    }
    lines = [f"bundle {bundle.name} ({bundle.product}: {', '.join(bundle.devices)})"]
    flutter = sum(
        f.stat().st_size
        for f in dist.rglob("*")
        if f.is_file() and (f.name.startswith("main.dart") or "canvaskit" in f.parts)
    )
    for label, path in parts.items():
        if path is None:
            size = flutter / 1e6
        elif path.is_dir():
            size = tree_size(path)
        else:
            size = path.stat().st_size / 1e6 if path.exists() else 0.0
        lines.append(f"  {label:40} {size:6.1f} MB")
    lines.append(f"  {'whole site':40} {tree_size(dist):6.1f} MB")
    return "\n".join(lines)


def build(
    dist: Path,
    base_url: str,
    bundle: Bundle | None = None,
    *,
    cdn: bool = False,
    source: str | None = None,
) -> None:
    """Build `bundle` (default: `all`) from `source` into `dist`. The testing site's build
    also holds the devices being built (`with_preview`)."""
    bundle = bundle or bundles()["all"]
    source = source or bundle.source
    if source == TESTING_SOURCE:
        bundle = with_preview(bundle)
    bundle = Bundle(bundle.name, product_for_site(bundle, source), bundle.devices, source)
    version = project_version()
    stage(version, bundle)
    if dist.exists():
        shutil.rmtree(dist)
    flet = Path(sys.executable).with_name("flet.exe" if sys.platform == "win32" else "flet")
    cmd = [str(flet), "publish", "src/main.py", "--distpath", str(dist)]
    if base_url:
        cmd += ["--base-url", base_url]
    if not cdn:
        cmd.append("--no-cdn")
    run(*cmd, cwd=STAGE)
    patch_index(dist, bundle, cdn=cdn)
    add_home_font(dist)
    load_maths_fonts_first(dist)
    add_text_glyphs(dist)
    add_code_font(dist)
    check_renderer(dist)
    print(f"removed {remove_unused_files(dist):.1f} MB that a CanvasKit build never loads")
    if not cdn:
        compress_stdlib(dist)
        vendor_pyodide(dist)
        vendor_fallback_fonts(dist)
    write_licence(dist)
    write_app_archive(dist, bundle)
    write_engine_zip(dist, bundle)
    write_icons(dist, bundle)
    write_manifest(dist, bundle)
    if not cdn:
        check_offline_assets(dist)
    count = add_offline_cache(dist, version)
    print(f"built {dist} : {count} precached files")
    print(size_report(dist, bundle))


def deployed_sites(target: str) -> list[Site]:
    """The sites a deploy builds: testing is the beta site; stable is the all-in-one site and
    one site for each device in the bundle (the help pages deploy on their own)."""
    from cassim import bundle, devices, sites

    if target == "testing":
        return [sites.BETA]
    return [sites.STABLE, *(devices.SITES[device_id] for device_id in bundle.DEVICES)]


def site_named(worker: str) -> Site:
    from cassim import devices, sites

    for site in (sites.STABLE, sites.BETA, *devices.SITES.values()):
        if site.worker == worker:
            if site.bundle not in bundles():
                msg = f"{worker!r} is the site of a device not in the bundle yet"
                raise ValueError(msg)
            return site
    if worker == sites.HELP.worker:
        msg = f"{worker!r} is built by python -m tools.wiki_site"
        raise ValueError(msg)
    msg = f"{worker!r} is not a CASSim site"
    raise ValueError(msg)


def write_worker_config(dist: Path, site: Site) -> None:
    """The Worker's `wrangler.json` beside the site's files, and `.assetsignore` keeping it out
    of the upload. Written after the offline cache, so neither is precached."""
    from cassim import sites

    config = json.dumps(sites.worker_config(site), indent=2) + "\n"
    (dist / sites.CONFIG).write_text(config, encoding="utf-8", newline="\n")
    (dist / ".assetsignore").write_text(sites.ASSETS_IGNORE, encoding="utf-8", newline="\n")


def build_site(site: Site, dist: Path | None = None) -> Path:
    """Build `site` into `dist` (default `build/<worker>`) with its Worker config."""
    dist = (dist or ROOT / "build" / site.worker).resolve()
    build(dist, "", bundles()[site.bundle], source=site.source)
    write_worker_config(dist, site)
    return dist


def utf8_output() -> None:
    """Print UTF-8 whatever the console's code page: the size report names products such as
    `CASSimᵝ`, which a Windows console's cp1252 cannot encode."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="replace")


def main() -> None:
    utf8_output()
    parser = argparse.ArgumentParser(description=__doc__)
    known = bundles()
    parser.add_argument("--site", help="build this site's Worker (cassim.sites) into build/<it>")
    parser.add_argument(
        "--list-sites", choices=("stable", "testing"), help="print a deploy's Workers and stop"
    )
    parser.add_argument("--bundle", choices=sorted(known), default="all")
    parser.add_argument("--source", help="site name shown in About and update status")
    parser.add_argument("--dist", type=Path, default=DEFAULT_DIST)
    parser.add_argument(
        "--base-url",
        default="",
        help="sub-path on the host, for example CASSim; '' (default) for the root",
    )
    parser.add_argument("--cdn", action="store_true", help="leave Pyodide and CanvasKit on the CDN")
    parser.add_argument(
        "--dev-icons",
        action="store_true",
        help="redraw the icons a local run shows (src/cassim/app/assets) and stop",
    )
    args = parser.parse_args()
    if args.dev_icons:
        write_dev_icons()
        return
    if args.list_sites:
        print("\n".join(site.worker for site in deployed_sites(args.list_sites)))
        return
    if args.site:
        dist = None if args.dist == DEFAULT_DIST else args.dist
        build_site(site_named(args.site), dist)
        return
    build(
        args.dist.resolve(),
        args.base_url,
        known[args.bundle],
        cdn=args.cdn,
        source=args.source,
    )


if __name__ == "__main__":
    main()
