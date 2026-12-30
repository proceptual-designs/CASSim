"""Test set-up shared by every test: the Nspire's dialect is the default (SDD-16 3.1 stage 3),
as in the app, so a test that makes a session without naming a dialect gets it."""

from typing import Any

import cassim.devices.nspire.dialect  # noqa: F401  (registers the dialect)


def pytest_terminal_summary(terminalreporter: Any) -> None:
    """The corpus's progress after a run that replayed it. Here and not in `tests/corpus`: with
    workers, the process that writes the summary never loads that folder's conftest."""
    reports = (one for some in terminalreporter.stats.values() for one in some)
    if not any(getattr(one, "nodeid", "").startswith("tests/corpus/") for one in reports):
        return
    from tools.replay import load_cases  # noqa: PLC0415 (only after a replay)

    counts: dict[tuple[str, int, str], int] = {}
    for case in load_cases():
        key = (case["course"], case["tier"], case.get("status", "pending"))
        counts[key] = counts.get(key, 0) + 1
    terminalreporter.section("corpus status (course, tier, status: cases)")
    for (course, tier, status), n in sorted(counts.items()):
        terminalreporter.line(f"{course:<11} tier {tier}  {status:<8} {n}")
