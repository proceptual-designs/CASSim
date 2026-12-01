# Requirements traced here: FR-CPD-002
"""The ClassPad corpus (SDD-16 section 2, slices 8c and 8d): loaded apart from the Nspire's, each
case held to its result once it is reviewed (`pass` or `xfail`), and its provenance reported."""

import pytest
from tools import corpus_report
from tools.replay import load_app_cases, load_cases, run_case

CASES = list(load_cases("classpad"))
APP_CASES = list(load_app_cases("classpad"))


def test_the_classpad_corpus_is_loaded_apart_from_the_nspires() -> None:
    assert len(CASES) >= 100
    assert len(APP_CASES) >= 20
    assert all(case["device"] == "classpad" for case in [*CASES, *APP_CASES])
    assert not any(case.get("device") == "classpad" for case in load_cases())  # the Nspire's
    assert {case["id"] for case in CASES}.isdisjoint({case["id"] for case in load_cases()})


def test_every_case_has_its_provenance_and_confidence() -> None:
    """A case seen on the ClassPad emulator (check 1, from 2026-12-02) is `simulator`, with the
    screenshots that show it; the rest say where their form comes from."""
    for case in [*CASES, *APP_CASES]:
        assert case["status"] in {"pending", "pass", "xfail"}, case["id"]
        provenance = case["provenance"]
        assert provenance["source"] in {"inferred", "manual", "video", "simulator"}, case["id"]
        if provenance["source"] == "simulator":
            assert provenance["evidence"], case["id"]
            assert provenance["captured"], case["id"]
        assert case["confidence"] in {"high", "medium", "low"}, case["id"]
        assert case["source_ref"], case["id"]


def test_the_report_counts_emulator_verified_cases_apart() -> None:
    counts = corpus_report.report(
        [
            {"status": "pass", "provenance": {"source": "simulator"}},
            {"status": "pending", "provenance": {"source": "inferred"}, "confidence": "low"},
            {"status": "pending", "provenance": {"source": "manual"}, "confidence": "high"},
        ]
    )
    assert counts["verified"] == {"emulator": 1, "not by the emulator": 2}
    assert counts["source"] == {"simulator": 1, "inferred": 1, "manual": 1}
    assert counts["status"] == {"pass": 1, "pending": 2}
    assert corpus_report.lines("classpad")[0].startswith("classpad: ")


REVIEWED = {case["id"]: case for case in CASES if case["status"] != "pending"}


@pytest.mark.corpus
@pytest.mark.parametrize("case_id", REVIEWED)
def test_reviewed_classpad_case(request: pytest.FixtureRequest, case_id: str) -> None:
    """A ClassPad case runs in the ClassPad's dialect and settings (slice 8d)."""
    case = REVIEWED[case_id]
    if case["status"] == "xfail":
        request.applymarker(pytest.mark.xfail(reason=case["xfail_reason"], strict=True))
    outcome = run_case(case)
    assert outcome.passed, outcome.reason
