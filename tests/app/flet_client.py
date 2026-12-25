"""A stand-in for Flet's client in the browser: it applies each message to its own copy of the
page, so a test can see an update the real one could not apply.

The real client raises in the browser, where no unit test looks: the part of the screen in the
message is left as it was, or empty.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

import msgpack
from flet.controls.base_control import BaseControl
from flet.messaging.protocol import (
    MessageAction,
    configure_encode_object_for_msgpack,
    decode_ext_from_msgpack,
)
from flet.messaging.session import Session

if TYPE_CHECKING:
    import flet as ft
    from flet.messaging.protocol import Message

_REPLACE, _ADD, _REMOVE, _MOVE = range(4)


class FletClient:
    """The connection a `Session` sends to, and the page as the browser would have it."""

    pubsubhub = None
    page_url = "https://cassim.test/"

    def __init__(self) -> None:
        self.controls: dict[int, dict[str, Any]] = {}
        self.session = Session(cast("Any", self))
        self.page: ft.Page = self.session.page
        self._index(self._wire(self.session.get_page_patch()))  # as the browser's first message

    @staticmethod
    def _wire(value: object) -> Any:
        packed = msgpack.packb(value, default=configure_encode_object_for_msgpack(BaseControl))
        return msgpack.unpackb(packed, ext_hook=decode_ext_from_msgpack, strict_map_key=False)

    def _index(self, value: Any) -> None:
        if isinstance(value, dict):
            if "_i" in value:
                self.controls[value["_i"]] = value
            for item in value.values():
                self._index(item)
        elif isinstance(value, list):
            for item in value:
                self._index(item)

    def send_message(self, message: Message) -> None:
        # Always encoded, as the real connection does: it is what Flet compares with next time
        body = self._wire(message.body)
        if message.action is not MessageAction.PATCH_CONTROL:
            return
        paths, *changes = body["patch"]
        places: dict[int, list[Any]] = {}

        def read(node: list[Any], place: list[Any]) -> None:
            places[node[0]] = place
            for key, child in (node[1] if len(node) > 1 else {}).items():
                read(child, [*place, key])

        def at_place(number: int) -> Any:
            """Found as each change is made, so after those before it, as the client does."""
            holder: Any = self.controls[body["id"]]
            for key in places[number]:
                holder = holder[key]
            return holder

        read(paths, [])
        for kind, at, key, *rest in changes:
            holder = at_place(at)
            if kind == _REMOVE:
                assert not isinstance(holder, list) or key < len(holder), (
                    f"item {key} removed from a list of {len(holder)}"
                )
                del holder[key]
            elif kind == _MOVE:
                moved = holder.pop(key)
                at_place(rest[0]).insert(rest[1], moved)
            else:
                (value,) = rest
                self._index(value)
                if kind == _ADD and isinstance(holder, list):
                    holder.insert(key, value)
                else:
                    holder[key] = value

    def shown(self, control: ft.Control) -> dict[str, Any]:
        """A control as the browser has it."""
        return self.controls[control._i]

    def check(self, control: ft.Control) -> None:
        """The browser's copy of a control, and all in it, is what the app has now."""
        self.compare(self.shown(control), self._wire(control))

    def compare(self, seen: Any, meant: Any, where: str = "") -> None:
        if isinstance(meant, dict) and isinstance(seen, dict):
            for key in {*meant, *seen}:
                # what is left out is a default; an empty list or None is one too
                self.compare(seen.get(key), meant.get(key), f"{where}/{key}")
        elif isinstance(meant, list) and isinstance(seen, list):
            assert len(seen) == len(meant), f"{where}: {len(seen)} shown, {len(meant)} meant"
            for at, (one, other) in enumerate(zip(seen, meant, strict=True)):
                self.compare(one, other, f"{where}/{at}")
        elif meant or seen:
            if meant is None or seen is None:
                return  # a default sent by name on one side only
            assert seen == meant, f"{where}: {seen!r} shown, {meant!r} meant"
