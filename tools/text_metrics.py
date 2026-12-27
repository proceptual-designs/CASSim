"""Write `src/cassim/device/text_metrics.json`: how wide the app's own text font (Roboto, as Flet
ships it) sets each character, so that a page can be laid out before it is drawn.

    uv run python -m tools.text_metrics

`device/text_flow.py` reads it. Run this again when Flet is upgraded: a test compares the file
with the font installed. The file holds the font's ascent and descent and, by character code, its
advance, all in ems.
"""

from __future__ import annotations

import json
import sys
from importlib.util import find_spec
from pathlib import Path
from typing import Any

from fontTools.ttLib import TTFont

OUT = Path(__file__).resolve().parents[1] / "src" / "cassim" / "device" / "text_metrics.json"
FONT_IN_FLET = "web/assets/fonts/roboto.woff2"


def font_file() -> Path | None:
    """The installed Flet's Roboto, or None without `flet_web`."""
    spec = find_spec("flet_web")
    if spec is None or spec.origin is None:
        return None
    path = Path(spec.origin).parent / FONT_IN_FLET
    return path if path.is_file() else None


def metrics(path: Path) -> dict[str, Any]:
    font: Any = TTFont(path)  # fontTools' tables are typed too loosely to check
    units, hhea, advances = font["head"].unitsPerEm, font["hhea"], font["hmtx"]
    return {
        "ascent": round(hhea.ascent / units, 5),
        "descent": round(-hhea.descent / units, 5),
        "advances": {
            str(code): round(advances[name][0] / units, 5)
            for code, name in sorted(font.getBestCmap().items())
        },
    }


def text(data: dict[str, Any]) -> str:
    return json.dumps(data, separators=(",", ":")) + "\n"


def main() -> int:
    path = font_file()
    if path is None:
        print("flet_web is not installed: uv sync --group web", file=sys.stderr)
        return 1
    OUT.write_text(text(metrics(path)), encoding="utf-8", newline="\n")
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
