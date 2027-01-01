"""Measure how long a page switch takes in the published site (NFR-PERF-006).

    python -m tools.switchtime [--dist DIR] [--build] [--switches 20] [--entries 15] [--slow 4]

Opens the site in Chromium with `#/debug/computer`, fills two Calculator pages and a spreadsheet
with a 30-value column and a dependent formula column, and adds a Data & Statistics page. It
measures each page switch to the app's `CASSIM: PAGE p.q` line, and each recalculation from Enter
to the updated dependent cell's debug line. These are observed times, not pass/fail thresholds.

`--slow N` applies Chromium's CPU throttle as a rough stand-in for a phone. Whether it also slows
the Python worker is not known (spike A), so a real phone run is still needed.

Graphs joins the cycle when it is built (4b).
"""

from __future__ import annotations

import argparse
import functools
import http.server
import statistics
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path

from playwright.sync_api import ConsoleMessage, Page, sync_playwright

from tools import publish
from tools.flows import SHIFTED
from tools.loadtime import BASE, _Handler, launch

READY = "CASSIM: READY"


class Console:
    def __init__(self, page: Page) -> None:
        self.lines: list[tuple[float, str]] = []
        page.on("console", self._on)

    def _on(self, message: ConsoleMessage) -> None:
        if message.text.startswith("CASSIM:"):
            self.lines.append((time.perf_counter(), message.text))

    def wait(self, page: Page, done: Callable[[], bool], what: str, seconds: float = 180) -> None:
        end = time.perf_counter() + seconds
        while not done() and time.perf_counter() < end:
            page.wait_for_timeout(20)
        if not done():
            recent = "\n".join(line for _, line in self.lines[-10:])
            raise SystemExit(f"timed out waiting for {what}; recent app messages:\n{recent}")

    def count(self, text: str) -> int:
        return sum(text in line for _, line in self.lines)


def enter(page: Page, console: Console, text: str) -> None:
    before = console.count("CASSIM: RESULT")
    page.keyboard.type(text, delay=10)
    page.keyboard.press("Enter")
    console.wait(page, lambda: console.count("CASSIM: RESULT") > before, f"the result of {text}")


def fill(page: Page, console: Console, entries: int, offset: int) -> None:
    for i in range(entries):
        enter(page, console, f"expand((x+{i + offset})^3)")


def sheet(page: Page, console: Console) -> None:
    """Create a named list and a formula column depending on it."""
    for key in ("F4", "4", "6"):
        page.keyboard.press(key)
        page.wait_for_timeout(100)
    page.keyboard.press("ArrowUp")  # A1 to the formula row
    for piece in "=seq(n^2,n,1,30)":  # Flutter reads keys: shifted symbols go as Shift and a key
        page.keyboard.press("Shift+" + SHIFTED[piece] if piece in SHIFTED else piece)
        page.wait_for_timeout(20)
    page.keyboard.press("Enter")
    console.wait(page, lambda: console.count("CASSIM: SHEET A1 1") > 0, "the sheet's column")
    page.keyboard.press("ArrowUp")
    page.keyboard.press("ArrowUp")
    page.keyboard.type("scores", delay=20)
    page.keyboard.press("Enter")
    page.keyboard.press("ArrowRight")
    type_sheet(page, "=a[]*2")
    page.keyboard.press("Enter")
    console.wait(page, lambda: console.count("CASSIM: SHEET B1 2") > 0, "the dependent column")


def type_sheet(page: Page, text: str) -> None:
    for piece in text:
        page.keyboard.press("Shift+" + SHIFTED[piece] if piece in SHIFTED else piece)
        page.wait_for_timeout(20)


def recalculate(page: Page, console: Console, count: int) -> list[float]:
    """Time a changed 30-row formula until its dependent B1 value is displayed."""
    times = []
    for n in range(count):
        page.keyboard.press("ArrowLeft")
        page.keyboard.press("ArrowUp")
        type_sheet(page, f"=seq(n^2+{1 if n % 2 == 0 else 0},n,1,30)")
        expected = f"CASSIM: SHEET B1 {4 if n % 2 == 0 else 2}"
        before = console.count(expected)
        start = time.perf_counter()
        page.keyboard.press("Enter")
        page.keyboard.press("ArrowRight")
        console.wait(page, lambda text=expected, n=before: console.count(text) > n, expected)
        times.append((time.perf_counter() - start) * 1000)
    return times


type Times = dict[str, list[tuple[float, float, float]]]  # page: (total, build, send) in ms


def switch(page: Page, console: Console, key: str) -> tuple[str, float, float, float]:
    """Press `key`; return the page it reached, the seconds until its PAGE line, and the app's own
    split of that time in ms: making the controls (`build=`) and `page.update` (`send=`)."""
    before = len(console.lines)
    start = time.perf_counter()
    page.keyboard.press(key)

    def arrived() -> bool:
        return any("CASSIM: PAGE" in line for _, line in console.lines[before:])

    console.wait(page, arrived, f"the page after {key}")
    when, line = next((t, x) for t, x in console.lines[before:] if "CASSIM: PAGE" in x)
    name, *parts = line.removeprefix("CASSIM: PAGE ").split()
    split = dict(part.split("=") for part in parts)
    return name, when - start, float(split["build"]), float(split["send"])


def measure(
    url: str, *, switches: int, entries: int, slow: float, recalculations: int
) -> tuple[Times, list[float]]:
    with sync_playwright() as p:
        browser = launch(p)
        page = browser.new_context(viewport={"width": 1100, "height": 700}).new_page()
        console = Console(page)
        page.goto(url + "#/debug/computer", wait_until="load")
        console.wait(page, lambda: console.count(READY) > 0, "the app")
        console.wait(page, lambda: console.count("ENGINE READY") > 0, "the engine")
        page.mouse.click(600, 150)  # focus the calculator
        fill(page, console, entries, 0)
        for key in ("F4", "4", "3"):  # Doc > Insert > Calculator
            page.keyboard.press(key)
            page.wait_for_timeout(100)
        console.wait(page, lambda: console.count("CASSIM: PAGE 1.2") > 0, "the second Calculator")
        fill(page, console, entries, 100)
        sheet(page, console)  # a third: a Lists & Spreadsheet page with a column of 30
        if slow != 1.0:
            cdp = page.context.new_cdp_session(page)
            cdp.send("Emulation.setCPUThrottlingRate", {"rate": slow})
        recalc_times = recalculate(page, console, recalculations)
        for key in ("F4", "4", "7"):  # Data & Statistics on the same list
            page.keyboard.press(key)
            page.wait_for_timeout(100)
        console.wait(page, lambda: console.count("CASSIM: PAGE 1.4") > 0, "the statistics page")
        page.wait_for_timeout(500)
        times: Times = defaultdict(list)
        keys = ["Alt+ArrowLeft", "Alt+ArrowLeft", "Alt+ArrowRight", "Alt+ArrowRight"]
        for n in range(switches):
            reached, seconds, build, send = switch(page, console, keys[n % len(keys)])
            times[reached].append((seconds * 1000, build, send))
            page.wait_for_timeout(200)
        browser.close()
    return times, recalc_times


def report(times: Times) -> str:
    """Median and max of the whole switch, and medians of the app's build and send parts."""
    head = f"{'to page':<10}{'switches':>9}{'median ms':>11}{'max ms':>9}{'build':>8}{'send':>8}"
    rows = {name: times[name] for name in sorted(times)}
    rows["all"] = [value for values in times.values() for value in values]
    lines = [head]
    for name, values in rows.items():
        total = [value[0] for value in values]
        lines.append(
            f"{name:<10}{len(values):>9}{statistics.median(total):>11.0f}{max(total):>9.0f}"
            f"{statistics.median(value[1] for value in values):>8.0f}"
            f"{statistics.median(value[2] for value in values):>8.0f}"
        )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", maxsplit=1)[0])
    parser.add_argument("--dist", type=Path, default=publish.DEFAULT_DIST)
    parser.add_argument("--build", action="store_true", help="run tools.publish first")
    parser.add_argument("--switches", type=int, default=20)
    parser.add_argument("--entries", type=int, default=15, help="entries on each full page")
    parser.add_argument("--recalculations", type=int, default=10)
    parser.add_argument("--slow", type=float, default=1.0, help="CPU throttle factor")
    args = parser.parse_args()
    if args.build:
        publish.build(args.dist, BASE)
    handler = functools.partial(_Handler, directory=str(args.dist))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}{BASE}"
        times, recalc_times = measure(
            url,
            switches=args.switches,
            entries=args.entries,
            slow=args.slow,
            recalculations=args.recalculations,
        )
    finally:
        server.shutdown()
    print(report(times))
    if recalc_times:
        print(
            f"Recalculation to dependent B1: n={len(recalc_times)}, "
            f"median={statistics.median(recalc_times):.0f} ms, max={max(recalc_times):.0f} ms"
        )


if __name__ == "__main__":
    main()
