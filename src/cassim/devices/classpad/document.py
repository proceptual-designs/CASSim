"""A ClassPad document as a file (decision 0033, FR-DOC-003, FR-DOC-010; slice 8e).

The same envelope as every CASSim file (`doc/serialize.py`): `format`, `schema`, `device` and
`name`. The ClassPad's part holds the Basic Format settings and the history's entries as typed,
not their results: opening one calculates the entries again in order, so every result and
variable comes from the engine and a file never holds a stale answer. Nothing here imports Flet.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from cassim.devices.classpad.dialect import settings as basic_format
from cassim.devices.classpad.main import LIMIT
from cassim.doc.serialize import FORMAT, DocumentFileError

if TYPE_CHECKING:
    from cassim.core.settings import Settings

SCHEMA = 1
DEVICE_ID = "classpad"
UNTITLED = "Untitled"


@dataclass(frozen=True)
class Saved:
    """What a file holds: its name, the settings, and the entries in order."""

    name: str
    settings: Settings
    entries: tuple[str, ...]


def dumps(name: str, settings: Settings, entries: list[str], *, compact: bool = False) -> str:
    document = {
        "format": FORMAT,
        "schema": SCHEMA,
        "device": DEVICE_ID,
        "name": name or UNTITLED,
        "main": {"basic_format": basic_format.basic_format(settings), "entries": entries},
    }
    if compact:
        return json.dumps(document, ensure_ascii=False, separators=(",", ":"))
    return json.dumps(document, ensure_ascii=False, indent=1)


def loads(text: str) -> Saved:
    """The file's contents. Raises DocumentFileError, naming the app that opens it when it
    belongs to another device (FR-PROF-009)."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        msg = f"the file is not valid JSON: {error}"
        raise DocumentFileError(msg) from error
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        msg = "this is not a CASSim document"
        raise DocumentFileError(msg)
    device = data.get("device", "nspire")
    if device != DEVICE_ID:
        msg = f"this document is for the {device} app, not the ClassPad"
        raise DocumentFileError(msg)
    schema = data.get("schema")
    if not isinstance(schema, int) or schema > SCHEMA:
        msg = "this document was saved by a newer CASSim"
        raise DocumentFileError(msg)
    main = data.get("main")
    if not isinstance(main, dict):
        msg = "the document has no Main history"
        raise DocumentFileError(msg)
    return Saved(_name(data.get("name")), _settings(main.get("basic_format")), _entries(main))


def _name(name: object) -> str:
    return name if isinstance(name, str) and name.strip() else UNTITLED


def _settings(values: object) -> Settings:
    start = basic_format.default_settings()
    if values is None:
        return start
    if not isinstance(values, dict) or not all(isinstance(v, str) for v in values.values()):
        msg = "the Basic Format settings are damaged"
        raise DocumentFileError(msg)
    try:
        return basic_format.from_basic_format(values, start)
    except (KeyError, ValueError) as error:
        msg = f"the Basic Format settings are damaged: {error}"
        raise DocumentFileError(msg) from error


def _entries(main: dict[str, Any]) -> tuple[str, ...]:
    entries = main.get("entries", [])
    if not isinstance(entries, list) or not all(isinstance(e, str) for e in entries):
        msg = "the history's entries are damaged"
        raise DocumentFileError(msg)
    return tuple(entries[-LIMIT:])
