# Requirements traced here: FR-PROF-001, FR-PROF-002, FR-PROF-008
"""The device registry (decision 0032)."""

import importlib.util
import subprocess
import sys

import pytest

from cassim import bundle, devices


def test_every_device_in_the_bundle_loads_and_names_itself() -> None:
    for device_id in bundle.DEVICES:
        device = devices.load(device_id)
        assert device.id == device_id
        assert device.pages.device == device_id
        assert device.pages.default.new is not None


def test_the_nspire_is_the_first_device() -> None:
    """FR-PROF-002."""
    nspire = devices.load("nspire")
    assert nspire.title == "Noether"  # CASSim's own name (decision 0048)
    assert nspire.profile.name == "TI-Nspire CX CAS"  # the calculator it follows
    assert str(nspire.pages.default.kind) == "calculator"
    assert nspire.engine is not None
    assert importlib.util.find_spec(nspire.engine.module) is not None
    assert nspire.storage == "cassim."


@pytest.mark.parametrize(
    ("name", "device_id"),
    [("noether", "nspire"), ("cauchy", "classpad"), ("sci", "scientific"), ("nspire", "nspire")],
)
def test_a_device_loads_by_its_apps_name_too(name: str, device_id: str) -> None:
    """Decision 0048: an app's own name is an alias of its device id."""
    assert devices.load(name).id == device_id
    assert devices.app_name(device_id) == devices.NAMES[device_id]
    assert devices.app_name("abacus") == "abacus"


def test_an_unknown_device_is_refused() -> None:
    with pytest.raises(ValueError, match="abacus"):
        devices.load("abacus")


def test_every_device_has_a_site() -> None:
    """FR-PROF-008: each device can be published alone, on its own site."""
    assert set(bundle.DEVICES) <= set(devices.SITES)
    for site in devices.SITES.values():
        assert site.url == f"https://{site.worker.removeprefix('cassim-')}.cassim.app/"
    assert devices.SITES["pseudocode"].url == "https://pseudo.cassim.app/"


def test_a_device_imports_without_flet() -> None:
    """The engine worker and the CLI load a device where Flet is not installed."""
    code = (
        "import sys; sys.modules['flet'] = None\n"
        "from cassim import bundle, devices\n"
        "for name in bundle.DEVICES: devices.load(name)\n"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr


@pytest.mark.parametrize(
    ("device_id", "name"),
    [
        ("nspire", "homework.n.cassim"),
        ("classpad", "homework.c.cassim"),
        ("scientific", "homework.s.cassim"),
        ("prime", "homework.p.cassim"),
        ("pseudocode", "homework.cassim"),  # it exports code, not documents
    ],
)
def test_an_exported_document_names_its_app_with_a_letter(device_id: str, name: str) -> None:
    """Decision 0049 (FR-DOC-010): `.cassim`, with the app's letter before it."""
    assert devices.export_name("homework", device_id) == name


def test_each_app_has_its_own_letter() -> None:
    letters = list(devices.LETTERS.values())
    assert len(set(letters)) == len(letters)
    assert set(devices.LETTERS) <= set(devices.NAMES)
    from cassim.doc.serialize import SUFFIX  # noqa: PLC0415

    assert devices.DOCUMENT_ENDING == SUFFIX
