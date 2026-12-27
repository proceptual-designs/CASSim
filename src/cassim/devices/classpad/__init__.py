"""Cauchy, CASSim's Casio ClassPad-style (fx-CP400) app: M8, SDD-16.

- `dialect/`: its CAS dialect (slice 8d): syntax, catalogue, settings, writing and errors.
- `main`: the Main application's model, a history of entries and results (slice 8e).
- `ui/`: its Flet views, imported only by the shell.

It is in the all-in-one bundle (`cassim.bundle.DEVICES`) from 0.3.0: Home opens it on the
testing and stable sites (FR-PROF-013), and it has a site of its own, cauchy.cassim.app
(`cassim.sites`, decision 0043).
"""

from __future__ import annotations

from cassim.device.profile import Profile
from cassim.devices import Device, Engine
from cassim.devices.classpad.dialect import settings as basic_format
from cassim.devices.classpad.entry import KEYMAP
from cassim.doc.document import PageType, PageTypes

HELP_PAGE = "Cauchy.html"  # docs/wiki/Cauchy.md


def status(settings: object) -> str:
    """The status bar's text: `Alg Standard Real Rad` (SDD-16 section 4.2)."""
    return " ".join(filter(None, basic_format.status_words(settings)))  # ty: ignore[invalid-argument-type]


PROFILE = Profile(
    name="ClassPad",
    handheld={},
    # The 2D entry line's keys: the published page keeps the browser from acting on them too
    # (Tab moved the browser's focus as well as the cursor: Simon, 2026-12-04)
    computer=KEYMAP,
    modifiers=(),
    keypad=(),
    status=status,
    menus={},
)

PAGES = PageTypes("classpad", (PageType("main", "Main"),))

DEVICE = Device(
    id="classpad",
    title="Cauchy",  # CASSim's own name (decision 0048)
    profile=PROFILE,
    pages=PAGES,
    engine=Engine("cassim.device.engine", ("sympy", "mpmath"), dialect="classpad"),
    ui="cassim.devices.classpad.ui",
    storage="classpad.",
    help=HELP_PAGE,
)
