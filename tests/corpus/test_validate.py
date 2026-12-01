"""The calculator corpus files match corpus/schema.json (corpus/validate.py)."""

import importlib.util
from pathlib import Path

import pytest

pytest.importorskip("jsonschema")

VALIDATE = Path(__file__).resolve().parents[2] / "corpus" / "validate.py"


def test_seed_corpus_matches_the_schema(capsys: pytest.CaptureFixture[str]) -> None:
    spec = importlib.util.spec_from_file_location("corpus_validate", VALIDATE)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.main([]) == 0, capsys.readouterr().out


def test_a_case_s_settings_are_its_own_devices_kind() -> None:
    """SDD-16 2.1: the schema allows either device's settings; the validator checks the case's."""
    spec = importlib.util.spec_from_file_location("corpus_validate", VALIDATE)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    classpad = {"device": "classpad", "settings": {"angle": "rad", "format": "decimal"}}
    assert module._device_settings_problems(classpad) == []
    wrong = {"device": "classpad", "settings": {"angle": "radian"}}
    assert module._device_settings_problems(wrong)
    nspire = {"settings": {"angle": "deg"}, "steps": [{"set": {"calc": "auto"}}]}
    assert module._device_settings_problems(nspire)  # `deg` is the ClassPad's spelling
