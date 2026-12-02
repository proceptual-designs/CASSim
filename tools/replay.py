"""Replay the golden corpus against the engine.

`python -m tools.replay [--device classpad] [-v]` runs every case of a device's corpus (the
Nspire's unless named), whatever its status, and prints a summary. Only the
pytest module `tests/corpus/test_replay.py` enforces results.
"""

import io
import sys
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import yaml

import cassim.devices.nspire.dialect  # noqa: F401  (registers the Nspire's dialect)
from cassim.core.dialect import Dialect, dialect_named
from cassim.core.session import Result, Session, same_value
from cassim.core.settings import PRESETS, Calc, Settings, updated
from cassim.core.values import Void

SEED = Path(__file__).parents[1] / "corpus" / "seed"
# Each device's corpus (SDD-16 2.1): the Nspire's is `seed`, the ClassPad's `classpad`.
CORPORA = {"nspire": SEED, "classpad": Path(__file__).parents[1] / "corpus" / "classpad"}
# Eight displayed digits, so a correct value can differ by half a unit in the last place.
DEFAULT_TOLERANCE = 1.0e-7
_NOT_COMPARED = {"ignore"}
_UNSUPPORTED_COMPARE: set[str] = set()

type Case = dict[str, Any]
type Step = dict[str, Any]


@dataclass(frozen=True, slots=True)
class Outcome:
    case_id: str
    passed: bool
    reason: str = ""
    crashed: bool = False
    texts: tuple[str, ...] = ()  # the text of every result reached, for the SymPy-text check


def load_cases(device: str = "nspire") -> Iterator[Case]:
    """The calculator cases of a device's corpus (the Nspire's unless named)."""
    for path in sorted(CORPORA[device].glob("*.yaml")):
        yield from yaml.safe_load(path.read_text(encoding="utf-8"))["cases"]


def load_app_cases(device: str = "nspire") -> Iterator[Case]:
    """The app cases (setup and checks) of a device's corpus."""
    for path in sorted(CORPORA[device].glob("*.yaml")):
        yield from yaml.safe_load(path.read_text(encoding="utf-8")).get("app_cases", [])


def case_settings(case: Case) -> Settings:
    if case.get("device") == "classpad":
        from cassim.devices.classpad.dialect import settings as basic_format

        return basic_format.settings(case.get("settings", {}))
    return updated(PRESETS[case.get("course", "none")], case.get("settings", {}))


def case_dialect(case: Case) -> Dialect:
    """The dialect a case is read and written in: its device's (the Nspire's unless named)."""
    device = case.get("device", "nspire")
    if device == "classpad":
        import cassim.devices.classpad.dialect  # noqa: F401  (registers it)
    return dialect_named(device)


def _changed(session: Session, changes: dict[str, Any]) -> None:
    """A step's `set`, in the settings of the session's device."""
    if session.dialect.name == "classpad":
        from cassim.devices.classpad.dialect import settings as basic_format

        session.settings = basic_format.settings(changes, base=session.settings)
    else:
        session.set(**changes)


def _error_failure(step: Step, result: Result) -> str | None:
    if result.error is None:
        return f"{step['in']}: expected an error, got {result.text}"
    wanted = step.get("error_contains", "")
    return None if wanted in result.error else f"{step['in']}: wrong error: {result.error}"


def _result_failure(step: Step, result: Result, settings: Settings, dialect: Dialect) -> str | None:
    if result.error is not None:
        return f"{step['in']}: {result.error}"
    compare = step.get("compare", "canonical")
    if compare in _NOT_COMPARED:
        return None
    if compare in _UNSUPPORTED_COMPARE:
        return f"{step['in']}: compare mode {compare} is not implemented"
    if compare == "text":
        wanted_text = str(step["out"])
        return None if result.text == wanted_text else f"{step['in']}: got {result.text}"
    return _value_failure(step, result, settings, compare, dialect)


def _value_failure(
    step: Step, result: Result, settings: Settings, compare: str, dialect: Dialect
) -> str | None:
    expected = str(step["out"])
    if expected in {"Done", "done"}:
        return None if isinstance(result.value, Void) else f"{step['in']}: got {result.text}"
    # Expected text is read with CAS on and Auto (Standard on the ClassPad), so it means what it
    # shows, in the same dialect as the case.
    reader = Session(dialect=dialect)
    reader.settings = replace(reader.settings, angle=settings.angle)
    if settings.calc is Calc.APPROXIMATE:  # the ClassPad's Standard reads `0.5` as 1/2
        reader.settings = replace(reader.settings, calc=Calc.APPROXIMATE)
    wanted = reader.eval(expected)
    if wanted.value is None or result.value is None:
        return f"{step['in']}: cannot read expected {expected}: {wanted.error}"
    tolerance = step.get("tol", DEFAULT_TOLERANCE) if compare == "numeric" else None
    if same_value(result.value, wanted.value, tolerance):
        return None
    return f"{step['in']}: got {result.text}, expected {expected}"


def _run_step(session: Session, step: Step, texts: list[str]) -> str | None:
    if step.get("new_problem"):
        session.new_problem()
    elif "set" in step:
        _changed(session, step["set"])
    elif "in" in step:
        result = session.eval(step["in"])
        if result.error is None:
            texts.append(result.text)
        if step.get("error"):
            return _error_failure(step, result)
        return _result_failure(step, result, session.settings, session.dialect)
    return None


def run_case(case: Case) -> Outcome:
    session = Session(case_settings(case), dialect=case_dialect(case))
    texts: list[str] = []
    try:
        # Graph & Table defines y1… as functions of x on the engine before Main uses them
        for name, expression in case.get("graphs", {}).items():
            defined = session.eval(f"{name}(x):={expression}")
            if defined.error is not None:
                reason = f"the graph {name}={expression} was refused: {defined.error}"
                return Outcome(case["id"], passed=False, reason=reason)
        for step in case["steps"]:
            if failure := _run_step(session, step, texts):
                return Outcome(case["id"], passed=False, reason=failure, texts=tuple(texts))
    except Exception as error:  # a crash is a finding, reported with the rest
        reason = f"{type(error).__name__}: {error}"
        return Outcome(case["id"], False, reason, crashed=True, texts=tuple(texts))
    return Outcome(case["id"], passed=True, texts=tuple(texts))


def main() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    verbose = "-v" in sys.argv
    device = sys.argv[sys.argv.index("--device") + 1] if "--device" in sys.argv else "nspire"
    outcomes = [run_case(case) for case in load_cases(device)]
    for outcome in outcomes:
        if verbose or outcome.crashed:
            state = "pass" if outcome.passed else "FAIL"
            print(f"{state} {outcome.case_id} {outcome.reason}"[:170])
    tally = Counter("pass" if o.passed else "crash" if o.crashed else "fail" for o in outcomes)
    print(f"{len(outcomes)} cases: {dict(tally)}")


if __name__ == "__main__":
    main()
