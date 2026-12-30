"""Run settings (docs/pseudocode/dialect.md section 8; SRS FR-SET-*)."""

from dataclasses import dataclass, replace
from typing import Literal

type NumberMode = Literal["approx", "auto", "exact"]
type AngleMode = Literal["radian", "degree"]
type DomainMode = Literal["real", "complex"]  # complex_domain, as the app and its files name it


@dataclass(frozen=True, slots=True)
class Settings:
    number: NumberMode = "approx"
    angle: AngleMode = "radian"
    display: int | Literal["full"] = 6  # significant digits, or full precision
    complex_domain: bool = False  # Real by default
    euler_e: bool = True  # an unassigned `e` is Euler's number (FR-SET-008)
    index_base: int = 1
    seed: int | None = None
    python: bool = False  # values are shown as Python shows them: True, 3.0 (FR-XLT-004)
    max_iterations: int = 100_000  # passes of any one loop run (FR-SET-009)
    max_work: int = 300_000  # passes and calls of a whole run: loops in loops end too
    max_depth: int = 100  # recursion depth
    max_events: int = 20_000  # recorded steps: the run goes on without a trace, and says so


def updated(base: Settings, changes: dict[str, object]) -> Settings:
    """`base` with the entries of `changes` applied (the corpus `settings:` blocks)."""
    return replace(base, **changes)  # type: ignore[arg-type]
