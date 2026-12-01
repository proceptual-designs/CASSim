"""How each device's corpus stands: cases by status, provenance source and confidence.

    python -m tools.corpus_report

SDD-16 2.1: emulator-verified cases (`simulator`) are counted apart from those from a user's
guide (`manual`), from the shape of the usage only (`inferred`) and the rest, so a reader can see
how much of a corpus rests on the device itself.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable

from tools.replay import CORPORA, Case, load_app_cases, load_cases

VERIFIED = "simulator"


def report(cases: Iterable[Case]) -> dict[str, Counter[str]]:
    """Counts of the cases by status, provenance source, confidence and how they are checked."""
    counts: dict[str, Counter[str]] = {
        "status": Counter(),
        "source": Counter(),
        "confidence": Counter(),
        "verified": Counter(),
    }
    for case in cases:
        source = case.get("provenance", {}).get("source", "none")
        counts["status"][case.get("status", "none")] += 1
        counts["source"][source] += 1
        counts["confidence"][case.get("confidence", "not given")] += 1
        counts["verified"]["emulator" if source == VERIFIED else "not by the emulator"] += 1
    return counts


def lines(device: str) -> list[str]:
    cases = [*load_cases(device), *load_app_cases(device)]
    out = [f"{device}: {len(cases)} cases"]
    for name, counter in report(cases).items():
        parts = ", ".join(f"{key} {count}" for key, count in sorted(counter.items()))
        out.append(f"  {name:<11} {parts}")
    return out


def main() -> None:
    for device in CORPORA:
        print("\n".join(lines(device)))


if __name__ == "__main__":
    main()
