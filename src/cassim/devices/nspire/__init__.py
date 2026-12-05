"""The TI-Nspire CX CAS device (FR-PROF-002)."""

from cassim.devices import Device, Engine
from cassim.devices.nspire import dialect as dialect  # registers the Nspire's dialect
from cassim.devices.nspire.keymap import PROFILE
from cassim.devices.nspire.pages import DEVICE as ID
from cassim.devices.nspire.pages import PAGES

DEVICE = Device(
    id=ID,
    title="Noether",  # CASSim's own name; PROFILE.name says which calculator it follows
    profile=PROFILE,
    pages=PAGES,
    # The CAS engine is `core/` as it stands (decision 0032 item 7); SymPy needs mpmath.
    engine=Engine("cassim.device.engine", ("sympy", "mpmath"), dialect="nspire"),
    ui="cassim.devices.nspire.ui",
    storage="cassim.",  # today's keys (`cassim.autosave`), so saved documents are kept
    packages=("openpyxl", "et_xmlfile"),  # XLSX Import and Export on the spreadsheet
)
