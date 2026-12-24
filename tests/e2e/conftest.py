"""Fixtures for browser tests: build a Flet static site, serve it, drive Edge/Chromium."""

import functools
import gzip
import http
import http.server
import json
import os
import threading
from collections.abc import Callable, Iterator
from contextlib import ExitStack
from pathlib import Path
from typing import Any, ClassVar
from unittest.mock import patch
from urllib.parse import urlparse

import pytest
from filelock import FileLock
from playwright.sync_api import Browser, BrowserContext, Error, Page, sync_playwright
from tools import publish, webharness

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session")
def _session_browser() -> Iterator[Browser]:
    """Use the installed Edge (no download), else Playwright's Chromium, else skip."""
    with sync_playwright() as p:
        for channel in ("msedge", "chrome", None):
            try:
                b = p.chromium.launch(headless=True, channel=channel)
            except Error:
                continue
            try:
                yield b
            finally:
                b.close()
            return
    if os.environ.get("CI"):
        pytest.fail("no Chromium-family browser available")
    pytest.skip("no Chromium-family browser available")


# Any Flet slider adds an empty, full-window node to Flutter's accessibility tree that takes
# pointer events (a bare Flet page with a button and a slider shows it; without the slider it
# is gone). A person's click still reaches the app, but Playwright's actionability check sees
# the node "intercept" every click. Every test page gets this script, which lets such a node
# pass clicks through: only an empty node with no role, label or tap handler that covers the
# whole window. A sheet's canvas is also an empty node, but it covers only its pane and takes
# the right-clicks and long presses the sheet tests make, so a wider rule broke them.
# Found 2026-12-01 with the Pseudocode trace slider; see docs/accessibility.md.
PASS_THROUGH_EMPTY_SEMANTICS = """
(() => {
  const passThrough = () => {
    for (const node of document.querySelectorAll("flt-semantics")) {
      if (node.childElementCount || node.textContent || node.hasAttribute("role")
          || node.hasAttribute("aria-label") || node.hasAttribute("flt-tappable")) continue;
      const box = node.getBoundingClientRect();
      if (box.width < innerWidth - 1 || box.height < innerHeight - 1) continue;
      if (node.style.getPropertyValue("pointer-events") !== "none") {
        node.style.setProperty("pointer-events", "none", "important");
      }
    }
  };
  new MutationObserver(passThrough).observe(document, {
    subtree: true, childList: true, attributes: true, attributeFilter: ["style"],
  });
})();
"""


@pytest.fixture
def browser(_session_browser: Browser) -> Iterator[Browser]:
    """Close each test's contexts, including those created by browser.new_page(); every page
    gets `PASS_THROUGH_EMPTY_SEMANTICS`."""
    new_context, new_page = _session_browser.new_context, _session_browser.new_page

    def context_with_rule(*args: Any, **kwargs: Any) -> BrowserContext:
        context = new_context(*args, **kwargs)
        context.add_init_script(PASS_THROUGH_EMPTY_SEMANTICS)
        return context

    def page_with_rule(*args: Any, **kwargs: Any) -> Page:
        page = new_page(*args, **kwargs)
        page.add_init_script(PASS_THROUGH_EMPTY_SEMANTICS)
        return page

    try:
        with (
            patch.object(_session_browser, "new_context", context_with_rule),
            patch.object(_session_browser, "new_page", page_with_rule),
        ):
            yield _session_browser
    finally:
        with ExitStack() as stack:
            for context in _session_browser.contexts:
                stack.callback(context.close)


@pytest.fixture(scope="session")
def build(tmp_path_factory: pytest.TempPathFactory) -> Callable[[str], Path]:
    """Return a function that publishes a spike app once per session and serves it."""
    cache: dict[str, Path] = {}

    def _build(name: str) -> Path:
        if name not in cache:
            dist = tmp_path_factory.mktemp(f"dist-{name}")
            webharness.publish(ROOT / "spikes" / name, dist)
            cache[name] = dist
        return cache[name]

    return _build


BASE = "CASSim"
TYPES = {
    ".mjs": "text/javascript",
    ".js": "text/javascript",
    ".wasm": "application/wasm",
    ".webmanifest": "application/manifest+json",
}


class PagesHandler(http.server.SimpleHTTPRequestHandler):
    missing_fonts: ClassVar[list[str]] = []  # asked for and not there, by any site

    def translate_path(self, path: str) -> str:
        p = urlparse(path).path
        if not p.startswith(f"/{BASE}/") and p != f"/{BASE}":
            return str(Path(self.directory) / "__missing__")
        return super().translate_path("/" + p.removeprefix(f"/{BASE}").lstrip("/"))

    def guess_type(self, path: str | os.PathLike[str]) -> str:
        return TYPES.get(Path(path).suffix, super().guess_type(path))

    def log_message(self, format: str, *args: object) -> None:
        pass

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        if code == http.HTTPStatus.NOT_FOUND and "/fonts/" in self.path:
            self.missing_fonts.append(self.path)
        super().send_error(code, message, explain)


@pytest.fixture(autouse=True)
def _no_missing_font() -> Iterator[None]:
    """FR-PWA-002: a glyph our fonts lack makes Flutter ask for one of Google's, which draws as a
    box when the site does not ship it. A new Flutter can ask for others than the last did."""
    PagesHandler.missing_fonts.clear()
    yield
    assert PagesHandler.missing_fonts == [], "ship it (`tools/fallback_fonts`) or name a font"


def _published(factory: pytest.TempPathFactory, name: str, base: str) -> Path:
    """The site built once for the run. With several workers (`-n 2`, pytest-xdist) the first
    to ask builds it and the others wait for it and share it: two builds at once collided in
    Flet's Pyodide cache (2026-12-02). No test writes to it; each worker serves it itself."""
    if os.environ.get("PYTEST_XDIST_WORKER") is None:
        shared = factory.mktemp(name)
    else:
        shared = factory.getbasetemp().parent / name
    done = shared / "built"
    with FileLock(f"{shared}.lock"):
        if not done.exists():
            shared.mkdir(parents=True, exist_ok=True)
            with patch.object(publish, "STAGE", shared / "stage" / "app"):
                testing = publish.with_preview(publish.bundles()["all"])  # as the testing site
                publish.build(shared / "dist", base, testing)
            done.write_text("ok", encoding="utf-8")
    return shared / "dist"


@pytest.fixture(scope="session")
def site(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[Path, str]]:
    dist = _published(tmp_path_factory, "pwa", BASE)
    handler = functools.partial(PagesHandler, directory=str(dist))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield dist, f"http://127.0.0.1:{server.server_address[1]}/{BASE}/"
    server.shutdown()


@pytest.fixture(scope="session")
def root_site(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[Path, str]]:
    dist = _published(tmp_path_factory, "pwa-root", "")

    class RootHandler(PagesHandler):
        def translate_path(self, path: str) -> str:
            return http.server.SimpleHTTPRequestHandler.translate_path(self, path)

    handler = functools.partial(RootHandler, directory=str(dist))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield dist, f"http://127.0.0.1:{server.server_address[1]}/"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.fixture(params=["root_site", "site"], ids=["root", "subpath"])
def redirecting_site(request: pytest.FixtureRequest) -> Iterator[str]:
    """Serve the site with Cloudflare Pages' index.html-to-directory redirect."""
    dist, _ = request.getfixturevalue(request.param)
    prefix = "" if request.param == "root_site" else f"{BASE}/"

    class Handler(PagesHandler):
        def translate_path(self, path: str) -> str:
            if not prefix:
                return http.server.SimpleHTTPRequestHandler.translate_path(self, path)
            return super().translate_path(path)

        def do_GET(self) -> None:
            if urlparse(self.path).path == f"/{prefix}index.html":
                self.send_response(308)
                self.send_header("Location", f"/{prefix}")
                self.end_headers()
            elif urlparse(self.path).path == f"/{prefix}":
                content = gzip.compress((dist / "index.html").read_bytes())
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)
            else:
                super().do_GET()

    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Handler, directory=str(dist))
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/{prefix}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.fixture
def failing_site(site: tuple[Path, str]) -> Iterator[tuple[str, list[str], Callable[[str], None]]]:
    """Serve the site, then simulate an outage, network filter or new worker."""
    dist, _ = site
    requests: list[str] = []
    failure = ""

    class Handler(PagesHandler):
        def do_GET(self) -> None:
            requests.append(urlparse(self.path).path)
            if failure == "error":
                self.send_error(503)
            elif failure == "block":
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(b"Blocked by the network")
            elif failure in {"update", "update-broken", "update-interrupted"} and urlparse(
                self.path
            ).path.endswith("/flutter_service_worker.js"):
                self.send_response(200)
                self.send_header("Content-Type", "text/javascript")
                self.end_headers()
                original = (dist / "flutter_service_worker.js").read_text(encoding="utf-8")
                version = json.loads((dist / "version.json").read_text(encoding="utf-8"))["version"]
                self.wfile.write(
                    original.replace(
                        f'CACHE_PREFIX + "{version}"', 'CACHE_PREFIX + "test-update"'
                    ).encode()
                )
            elif failure in {
                "install-broken",
                "update-broken",
                "install-interrupted",
                "update-interrupted",
            } and urlparse(self.path).path.endswith("/pyodide/package.json"):
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                if failure.endswith("interrupted"):
                    self.send_header("Content-Length", "4096")
                self.end_headers()
                self.wfile.write(b"incorrect content")
                self.close_connection = True
            else:
                super().do_GET()

    def fail(mode: str) -> None:
        nonlocal failure
        failure = mode

    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Handler, directory=str(dist))
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/{BASE}/", requests, fail
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
