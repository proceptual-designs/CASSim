"""Mends Flet event classes whose fields the web client sends under another name.

Flet 1.0.5's `LongPressMoveUpdateEvent` reads the global offset from the origin as `of`, but its
own client sends `ofo` (with `lofo` for the local one), so every long-press move, a finger held
for half a second and then moved, failed to build its event and Flet replaced the whole app with
"Error running app" (Pixel 6, 2026-12-17: a slider's thumb held and dragged on a Graphs page).
`mend()` points the field at the key the client sends and gives every offset a default, so a key
missing in some later client cannot take the app down either. It is called when this module is
imported, by the shell and by the views that use the event.

`guard_invoke_results()` mends a second fault. A method invoked on a control (a `scroll_to`)
waits for the client's reply, and Flet 1.0.5 raises when the reply names a control the app has
removed in the meantime (a redraw replaced it). The error is raised in the loop that reads every
message from the client, so that loop died and the whole app froze (Pixel 6, 2026-12-17: the
Noether's regression and complex-number lessons, at their start). The guard hands the reply to
its waiting call by its call id, which is unique, and logs it, instead of raising. Both are
applied when this module is imported.
"""

from __future__ import annotations

import dataclasses
import logging
import types
from typing import Any

import flet as ft
from flet.messaging.session import Session

# The fields the client may leave out, by event class, with the key it sends them under
_RENAMED: dict[Any, dict[str, str]] = {
    ft.LongPressMoveUpdateEvent: {"offset_from_origin": "ofo"},
}
_ORIGIN = ft.Offset(0, 0)
_LOG = logging.getLogger(__name__)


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


def guard_invoke_results() -> None:
    """Make a reply to an invoked method whose control has gone resolve its call, not raise in
    the loop that reads the client's messages (see the module's note). Applied once."""
    handle: Any = Session.handle_invoke_method_results
    if getattr(handle, "cassim_guarded", False):
        return

    def guarded(
        self: Session, control_id: int, call_id: str, result: object, error: str | None
    ) -> None:
        if control_id in self.index:
            handle(self, control_id, call_id, result, error)
            return
        _LOG.warning("CASSIM: a reply for control %s, which has gone, is ignored", control_id)
        # Flet keeps the waiting calls in private fields; a later Flet that renames them
        # leaves the call waiting, as before, but the app still answers
        calls = getattr(self, "_Session__method_calls", None)
        results = getattr(self, "_Session__method_call_results", None)
        if not isinstance(calls, dict) or not isinstance(results, dict):
            return
        waiting = calls.pop(call_id, None)
        if waiting is not None:
            results[waiting] = (result, error)
            waiting.set()

    guarded.cassim_guarded = True  # ty: ignore[unresolved-attribute]
    Session.handle_invoke_method_results = guarded


mend()
guard_invoke_results()
