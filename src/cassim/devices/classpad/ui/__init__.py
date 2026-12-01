"""The ClassPad's Flet UI (SDD-16 section 4.3; slice 8e)."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from cassim.app.shell import Shell
    from cassim.devices.classpad.ui.app import ClassPadApp


def mount(shell: Shell) -> ClassPadApp:
    from cassim.devices.classpad.ui import app  # noqa: PLC0415

    return app.mount(shell)
