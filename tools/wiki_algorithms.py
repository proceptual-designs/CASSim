"""The lined-up pseudocode | Python tables on the Algorithms help page.

Each sample algorithm on `docs/wiki/Pseudocode-algorithms.md` is one of the app's Examples
or a wiki-only sample (`cassim.devices.pseudocode.wiki_samples`). Its
table sits between `<!-- example: NAME -->` and `<!-- end example -->`, and is made from the
example's pseudocode and the Python that Translate writes for it, one source line per row, so
the page always shows what the app does. `tests/unit/test_wiki_algorithms.py` fails when a
table is out of date; `uv run python -m tools.wiki_algorithms` rewrites them.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from cassim.devices.pseudocode import wiki_samples
from cassim.devices.pseudocode.ui import app as examples
from cassim.runtime.pseudocode import TRANSLATION_MARKER, pseudocode_to_python

PAGE = Path(__file__).resolve().parents[1] / "docs" / "wiki" / "Pseudocode-algorithms.md"
BLOCK = re.compile(r"(<!-- example: (\w+) -->\n)(.*?)(<!-- end example -->)", re.DOTALL)
# A translation exercise shows only the Python, between `<!-- python: NAME -->` and
# `<!-- end python -->`: the student writes the pseudocode.
PYTHON_BLOCK = re.compile(r"(<!-- python: (\w+) -->\n)(.*?)(<!-- end python -->)", re.DOTALL)
# Lines in the pseudocode that close a block: Python has no line for them.
CLOSERS = re.compile(r"^(end( \w+)?|next( \w+)?)$", re.IGNORECASE)


def aligned_rows(source: str) -> list[tuple[str, str]]:
    """(pseudocode line, Python line) pairs: each statement beside its translation."""
    translated = pseudocode_to_python(source).splitlines()
    marker = translated.index(TRANSLATION_MARKER)
    # The imports have no pseudocode line: the pseudocode's built-ins need none.
    rows: list[tuple[str, str]] = [("", line) for line in translated[:marker] if line.strip()]
    python = [line for line in translated[marker + 1 :] if not line.startswith("# CASSim")]
    position = 0
    for line in source.splitlines():
        if not line.strip():
            while position < len(python) and not python[position].strip():
                position += 1
            rows.append(("", ""))
            continue
        if CLOSERS.match(line.strip()):
            rows.append((line, ""))
            continue
        while position < len(python) and not python[position].strip():
            position += 1
        if position >= len(python):
            raise ValueError(f"no Python line for {line!r}")
        rows.append((line, python[position]))
        position += 1
        if line.strip().lower().startswith("until "):  # `if ...:` then `break` in Python
            rows.append(("", python[position]))
            position += 1
    if any(line.strip() for line in python[position:]):
        raise ValueError(f"Python left over: {python[position:]}")
    return rows


def _cell(code: str) -> str:
    # The page's style keeps the spaces in a code cell (`td code { white-space: pre }`). A
    # comment starts at the left, so it has less to wrap and reads more easily when it does.
    if code.lstrip().startswith(("//", "#")):
        code = code.lstrip()
    return f"`{code}`" if code else ""


def source_of(name: str) -> str:
    return getattr(examples, name, None) or getattr(wiki_samples, name)


def python_block(name: str) -> str:
    """The Python that Translate writes for a sample, as a code block."""
    translated = pseudocode_to_python(source_of(name)).splitlines()
    lines = [line for line in translated if line != TRANSLATION_MARKER]
    # Exactly what Translate writes, so Ruff (which formats Markdown code blocks) leaves it.
    code = "\n".join(lines).strip("\n")
    return f"<!-- fmt: off -->\n```python\n{code}\n```\n<!-- fmt: on -->\n"


def table(name: str) -> str:
    rows = aligned_rows(source_of(name))
    lines = ["| Pseudocode | Python |", "|---|---|"]
    lines.extend(f"| {_cell(code)} | {_cell(python)} |" for code, python in rows)
    return "\n".join(lines) + "\n"


def refresh(text: str) -> str:
    """The page with every example table made again from the app's examples."""
    text = BLOCK.sub(lambda m: m.group(1) + table(m.group(2)) + m.group(4), text)
    return PYTHON_BLOCK.sub(lambda m: m.group(1) + python_block(m.group(2)) + m.group(4), text)


def main() -> None:
    text = PAGE.read_text(encoding="utf-8")
    new = refresh(text)
    if new != text:
        PAGE.write_text(new, encoding="utf-8", newline="\n")
        print(f"updated {PAGE.name}")
    else:
        print(f"{PAGE.name} is up to date")
    sys.exit(0)


if __name__ == "__main__":
    main()
