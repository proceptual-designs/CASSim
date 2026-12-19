"""Corpus progress summary, shown after the replay run."""

from typing import Any

import pytest
from tools.replay import load_cases

from cassim.core.catalog import random_numbers


@pytest.fixture(autouse=True)
def same_random_numbers_each_run() -> None:
    """Start each case from `RandSeed 0`, so a random case cannot fail by chance.

    One in about 5,000 runs, 50 draws of randInt(1,6) missed a 6 (local_ci, 2026-12-19).
    """
    random_numbers._generator.seed(0)


def pytest_terminal_summary(terminalreporter: Any) -> None:
    counts: dict[tuple[str, int, str], int] = {}
    for case in load_cases():
        key = (case["course"], case["tier"], case.get("status", "pending"))
        counts[key] = counts.get(key, 0) + 1
    terminalreporter.section("corpus status (course, tier, status: cases)")
    for (course, tier, status), n in sorted(counts.items()):
        terminalreporter.line(f"{course:<11} tier {tier}  {status:<8} {n}")
