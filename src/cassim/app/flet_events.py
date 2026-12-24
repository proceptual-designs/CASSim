"""Mends Flet event classes whose fields the web client sends under another name.

Flet's `LongPressMoveUpdateEvent` (1.0.5, and still 1.1.4) reads the global offset from the
origin as `of`, but its own client sends `ofo` (with `lofo` for the local one), so every
long-press move, a finger held for half a second and then moved, failed to build its event and
Flet replaced the whole app with
"Error running app" (Pixel 6, 2026-12-17: a slider's thumb held and dragged on a Graphs page).
`mend()` points the field at the key the client sends and gives every offset a default, so a key
missing in some later client cannot take the app down either. It is called when this module is
imported, by the shell and by the views that use the event.
"""

from __future__ import annotations

import dataclasses
import types
from typing import Any

import flet as ft

# The fields the client may leave out, by event class, with the key it sends them under
_RENAMED: dict[Any, dict[str, str]] = {
    ft.LongPressMoveUpdateEvent: {"offset_from_origin": "ofo"},
}
_ORIGIN = ft.Offset(0, 0)


def mend() -> None:
    """Point each misnamed field at the client's key and give its offsets a default."""
    for event, renamed in _RENAMED.items():
        fields = {field.name: field for field in dataclasses.fields(event)}
        for name, key in renamed.items():
            field = fields[name]
            field.metadata = types.MappingProxyType({**field.metadata, "data_field": key})
        init: Any = event.__init__
        defaults = dict(init.__kwdefaults__ or {})
        for name, field in fields.items():
            if field.type in ("Offset", ft.Offset) and name not in defaults:
                defaults[name] = _ORIGIN
        init.__kwdefaults__ = defaults


mend()
