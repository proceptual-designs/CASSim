"""Devices: each calculator is a plug-in package here (decision 0032, PLAN.md section 15).

A device package exposes one `Device` as `DEVICE`. It depends on the shared layers (`core`,
`device`, `doc`, `runtime`) and never on another device (FR-PROF-008), and it must import without
Flet, because the engine worker, the CLI and the headless tests load it. Its Flet views are named
by `Device.ui` and imported only by the shell.
"""

from __future__ import annotations

from dataclasses import dataclass
from importlib import import_module
from typing import TYPE_CHECKING

from cassim.sites import Site, device_site

if TYPE_CHECKING:
    from cassim.device.profile import Profile
    from cassim.doc.document import PageTypes


@dataclass(frozen=True)
class Engine:
    """What a device's worker runs: the module that handles its ops, and the Pyodide packages
    unpacked beside it."""

    module: str
    packages: tuple[str, ...] = ()
    dialect: str = "nspire"  # the name of its CAS dialect (`cassim.core.dialect`)


@dataclass(frozen=True)
class Device:
    id: str  # the name in code, files and share links
    title: str  # what the switcher and the title bar call it
    profile: Profile  # keymaps, keypad layouts, menus, wizards and the status line
    pages: PageTypes  # its page types; the first is a new document's page
    engine: Engine | None = None  # None for a device with no worker
    ui: str = ""  # the dotted name of its Flet UI module; "" until it has one
    storage: str = ""  # the prefix of its keys in browser storage
    help: str = ""  # its section of the help site
    # Python packages its views need beyond Flet, unpacked into the app archive only when a
    # bundle holds this device (the Nspire's spreadsheet reads and writes XLSX with openpyxl)
    packages: tuple[str, ...] = ()


# Where each device is published alone (`cassim.sites`; PLAN.md section 15.1): every device,
# built or not. The shell names the right site for a document whose device is not in its bundle
# (FR-PROF-009), so this table cannot live in the device packages. `bundle` is the short name
# `tools.publish --bundle` knows it by.
SITES: dict[str, Site] = {
    "nspire": device_site("noether", "tin", "CASSim Noether"),
    "pseudocode": device_site("pseudo", "pseudo", "CASSim-pseudo"),
    "scientific": device_site("scientific", "sci", "CASSim-Sci"),
    "classpad": device_site("cauchy", "cp", "CASSim Cauchy"),
    "prime": device_site("pascal", "prime", "CASSim Pascal"),
}

# What CASSim calls each device's app (decision 0048): its own name, never the maker's product
# name, which is used only to say which calculator an app follows (`STYLES`). The ids stay as
# they are, since saved documents and share links carry them.
NAMES: dict[str, str] = {
    "nspire": "Noether",
    "classpad": "Cauchy",
    "prime": "Pascal",
    "pseudocode": "Pseudocode & Python",
    "scientific": "Scientific",
}
# The letter in an exported calculator document's name, `homework.n.cassim` (decision 0049).
# Pseudocode & Python exports code (`.pseudo`, `.py`), never a `.cassim` document.
LETTERS: dict[str, str] = {
    "nspire": "n",
    "classpad": "c",
    "scientific": "s",
    "prime": "p",
}
DOCUMENT_ENDING = ".cassim"  # the same as `cassim.doc.serialize.SUFFIX`
# The calculator each CAS app follows, as Home's hint and the help pages describe it
STYLES: dict[str, str] = {
    "nspire": "TI-Nspire CX CAS-style",
    "classpad": "Casio ClassPad II-style",
    "prime": "HP Prime-style",
}
# Other spellings `load` accepts, as in the `#/app/<id>` and `#/<id>` links
ALIASES: dict[str, str] = {
    "sci": "scientific",
    "fx": "scientific",
    "noether": "nspire",
    "cauchy": "classpad",
    "pascal": "prime",
}


def app_name(device_id: object) -> str:
    """What CASSim calls the app for this device id, as a message names it; an id it does not
    know (from a file) is shown as it is."""
    return NAMES.get(str(device_id), str(device_id))


def document_suffix(device_id: str) -> str:
    """The ending of an exported document of this device: `.n.cassim` for Noether, and plain
    `.cassim` for a device with no letter (decision 0049)."""
    letter = LETTERS.get(device_id)
    return f".{letter}{DOCUMENT_ENDING}" if letter else DOCUMENT_ENDING


def export_name(name: str, device_id: str) -> str:
    """The file name Export suggests for a document called `name`: `homework.n.cassim`."""
    return f"{name}{document_suffix(device_id)}"


def load(device_id: str) -> Device:
    """The device with this id. Its package is imported here, by name, and nowhere else in the
    shell, so a bundle holds only the devices it lists (`cassim.bundle`)."""
    device_id = ALIASES.get(device_id, device_id)
    if device_id not in SITES:
        msg = f"{device_id!r} is not a device"
        raise ValueError(msg)
    return import_module(f"cassim.devices.{device_id}").DEVICE
