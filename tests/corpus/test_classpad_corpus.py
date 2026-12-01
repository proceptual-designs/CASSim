# Requirements traced here: FR-CPD-002
"""The ClassPad corpus (SDD-16 section 2, slice 8c): loaded apart from the Nspire's, every case
pending until the ClassPad dialect runs it, and its provenance reported."""

from tools import corpus_report
from tools.replay import load_app_cases, load_cases

CASES = list(load_cases("classpad"))
APP_CASES = list(load_app_cases("classpad"))


def test_the_classpad_corpus_is_loaded_apart_from_the_nspires() -> None:
    assert len(CASES) >= 100
    assert len(APP_CASES) >= 20
    assert all(case["device"] == "classpad" for case in [*CASES, *APP_CASES])
    assert not any(case.get("device") == "classpad" for case in load_cases())  # the Nspire's
    assert {case["id"] for case in CASES}.isdisjoint({case["id"] for case in load_cases()})


def test_every_case_is_pending_with_its_provenance_and_confidence() -> None:
    """Until slice 8d runs them; nothing is captured from an emulator yet."""
    for case in [*CASES, *APP_CASES]:
        assert case["status"] == "pending", case["id"]
        assert case["provenance"]["source"] in {"inferred", "manual"}, case["id"]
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
