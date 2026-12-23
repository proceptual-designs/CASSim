"""The settings line at the top of an exported program (decision 0049, FR-EDT-003).

Export writes the program's CASSim settings as the file's first line, a comment in the file's
own language, and Import reads them back and takes the line off, so the editor never shows it
and it is never run or translated:

    # cassim: angle=radian domain=real language=python number=approx version=1
    // cassim: angle=degree domain=complex language=pseudocode number=exact version=1

Pseudocode uses `//`, the comment every syntax preset accepts (Strict refuses `#`). The keys are
sorted, one `key=value` each. A file with no such line opens with the default settings; a key
CASSim does not know is ignored, and a value it does not accept falls back to the default, so
an odd line never stops a file opening. Reading a file never runs it (decision 0040).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal, cast

from cassim.runtime.pseudocode.settings import AngleMode, DomainMode, NumberMode

type Language = Literal["pseudocode", "python"]

VERSION = "1"
MARKS: dict[str, str] = {"python": "#", "pseudocode": "//"}
_LINE = re.compile(r"^(#|//)\s*cassim:(.*)$", re.IGNORECASE)
_NUMBERS = ("approx", "auto", "exact")
_ANGLES = ("radian", "degree")
_DOMAINS = ("real", "complex")


@dataclass(frozen=True)
class FileSettings:
    """The settings a program's file carries."""

    language: Language = "pseudocode"
    number: NumberMode = "approx"
    angle: AngleMode = "radian"
    domain: DomainMode = "real"


def header(settings: FileSettings) -> str:
    """The settings line for a file in `settings.language`."""
    values = {
        "angle": settings.angle,
        "domain": settings.domain,
        "language": settings.language,
        "number": settings.number,
        "version": VERSION,
    }
    pairs = " ".join(f"{key}={values[key]}" for key in sorted(values))
    return f"{MARKS[settings.language]} cassim: {pairs}"


def with_header(text: str, settings: FileSettings) -> str:
    """The file Export writes: the settings line, then the program."""
    return f"{header(settings)}\n{text}"


def read_header(text: str) -> tuple[FileSettings | None, str]:
    """The settings in a file's first line and the program without that line; None and the text
    unchanged when the file has no settings line."""
    first, newline, rest = text.removeprefix("﻿").partition("\n")
    found = _LINE.match(first.strip())
    if found is None:
        return None, text
    mark, body = found.groups()
    values: dict[str, str] = {}
    for item in body.split():
        key, equals, value = item.partition("=")
        if equals:
            values[key.lower()] = value.lower()
    if not values.keys() & {"angle", "domain", "language", "number", "version"}:
        return None, text  # an ordinary comment that starts `# cassim:` (batch review)
    marked: Language = "python" if mark == "#" else "pseudocode"
    language = values.get("language")
    number = values.get("number")
    angle = values.get("angle")
    domain = values.get("domain")
    settings = FileSettings(
        language=cast("Language", language) if language in MARKS else marked,
        number=number if number in _NUMBERS else "approx",
        angle=angle if angle in _ANGLES else "radian",
        domain=domain if domain in _DOMAINS else "real",
    )
    return settings, rest if newline else ""
