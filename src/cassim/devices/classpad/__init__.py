"""The Casio ClassPad II (fx-CP400): M8, SDD-16.

- `dialect/`: its CAS dialect (slice 8d): syntax, catalogue, settings, writing and errors.
- `main`: the Main application's model, a history of entries and results (slice 8e).
- `ui/`: its Flet views, imported only by the shell.

It is being built (`cassim.bundle.PREVIEW`): the testing site holds it (release 1 there,
2026-12-03), `uv run cassim --app classpad` opens it in development, and the stable sites show
it as coming soon until it is released (FR-PROF-013).
"""

from __future__ import annotations

from cassim.device.profile import Profile
from cassim.devices import Device, Engine
from cassim.devices.classpad.dialect import settings as basic_format
from cassim.doc.document import PageType, PageTypes

HELP_PAGE = "ClassPad.html"  # [TBC] its help section, with release 1


def status(settings: object) -> str:
    """The status bar's text: `Alg Standard Real Rad` (SDD-16 section 4.2)."""
    return " ".join(basic_format.status_words(settings))  # ty: ignore[invalid-argument-type]


PROFILE = Profile(
    name="ClassPad",
    handheld={},
    computer={},
    modifiers=(),
    keypad=(),
    status=status,
    menus={},
)

PAGES = PageTypes("classpad", (PageType("main", "Main"),))

DEVICE = Device(
    id="classpad",
    title="ClassPad",
    profile=PROFILE,
    pages=PAGES,
    engine=Engine("cassim.device.engine", ("sympy", "mpmath"), dialect="classpad"),
    ui="cassim.devices.classpad.ui",
    storage="classpad.",
    help=HELP_PAGE,
)
