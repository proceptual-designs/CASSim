"""Nspire documents: the shared document model with the Nspire's page types filled in."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from cassim import devices
from cassim.device.engine import RemoteSession, local_session
from cassim.devices.nspire.pages import PAGES, PageKind
from cassim.doc import document, serialize, share

if TYPE_CHECKING:
    from collections.abc import Callable

    from cassim.core.session import Session
    from cassim.core.settings import Settings

__all__ = ["Document", "PageKind", "check_app", "decode", "loads"]


class Document(document.Document):
    """A document whose pages are the Nspire's."""

    def __init__(
        self,
        name: str = "Untitled",
        settings: Settings | None = None,
        sessions: Callable[[Settings], Session | RemoteSession] = local_session,
    ) -> None:
        super().__init__(PAGES, name, settings, sessions)


def check_app(text: str) -> None:
    """Refuse another app's document by that app's name ("this document is for Cauchy, not
    Noether"; decision 0048). The shared loader cannot name the apps (`cassim.doc` does not
    import the devices), so Noether asks first; text that is not a document is left for the
    loader to report."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return
    if not isinstance(data, dict):
        return
    device = data.get("device", PAGES.device)
    if device != PAGES.device:
        here, there = devices.app_name(PAGES.device), devices.app_name(device)
        msg = f"this document is for {there}, not {here}"
        raise serialize.DocumentFileError(msg)


def loads(text: str) -> document.Document:
    """The Nspire document in a file's text, loaded in this process."""
    check_app(text)
    return serialize.loads(text, PAGES)


def decode(fragment: str) -> document.Document | None:
    """The Nspire document in a share link's fragment, or None for a non-link."""
    return share.decode(fragment, PAGES)
