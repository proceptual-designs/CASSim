"""The local CI runner: CI's browser list, the recorded pass and the pre-push check."""

from __future__ import annotations

import contextlib
import os
import subprocess
import sys
from pathlib import Path

import pytest
from tools import local_ci


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ("git", *args), cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Test")
    (tmp_path / "a.txt").write_text("one\n", encoding="utf-8")
    _git(tmp_path, "add", "a.txt")
    _git(tmp_path, "commit", "-q", "-m", "one")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_browser_group_runs_ci_list_or_whole_suite() -> None:
    *_, listed = local_ci.browser_steps(full=False)
    *_, whole = local_ci.browser_steps(full=True)
    assert listed[-len(local_ci.BROWSER_TESTS) :] == local_ci.BROWSER_TESTS
    assert whole[-1] == "tests/e2e"


def test_ci_workflow_calls_local_ci_for_each_group() -> None:
    workflow = Path(__file__).parents[2] / ".github" / "workflows" / "ci.yml"
    text = workflow.read_text(encoding="utf-8")
    for group in local_ci.GROUPS:
        assert f"tools.local_ci {group}" in text


def test_a_recorded_tree_lets_its_commit_be_pushed(repo: Path) -> None:
    head = _git(repo, "rev-parse", "HEAD")
    line = f"refs/heads/x {head} refs/heads/x {'0' * 40}"
    assert local_ci.verify_push([line]) == [head]
    local_ci.record_pass()
    assert local_ci.verify_push([line]) == []


def test_the_same_tree_under_a_new_commit_still_counts(repo: Path) -> None:
    local_ci.record_pass()
    _git(repo, "commit", "-q", "--allow-empty", "-m", "same tree")
    head = _git(repo, "rev-parse", "HEAD")
    assert local_ci.verify_push([f"r {head} r {'0' * 40}"]) == []


def test_changed_content_needs_a_new_pass(repo: Path) -> None:
    local_ci.record_pass()
    (repo / "a.txt").write_text("two\n", encoding="utf-8")
    _git(repo, "commit", "-q", "-am", "two")
    head = _git(repo, "rev-parse", "HEAD")
    assert local_ci.verify_push([f"r {head} r {'0' * 40}"]) == [head]


def test_a_second_run_cannot_take_the_lock_until_the_first_ends(tmp_path: Path) -> None:
    lock = tmp_path / "shared" / "local_ci.lock"
    with local_ci.machine_lock(lock), lock.open("a+b") as second:
        assert not local_ci._try_lock(second)
    with lock.open("a+b") as second:
        assert local_ci._try_lock(second)
        local_ci._unlock(second)


def test_a_waiting_run_names_the_holder_and_starts_when_it_ends(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lock = tmp_path / "local_ci.lock"
    first = contextlib.ExitStack()
    first.enter_context(local_ci.machine_lock(lock))
    naps: list[float] = []

    def first_run_ends(seconds: float) -> None:
        naps.append(seconds)
        first.close()

    with local_ci.machine_lock(lock, poll=0.01, sleep=first_run_ends):
        assert naps == [0.01]
    out = capsys.readouterr().out
    assert f"waiting for the run in {Path.cwd()}" in out
    assert f"process {os.getpid()}" in out


def test_a_run_that_dies_does_not_leave_the_lock_held(tmp_path: Path) -> None:
    lock = tmp_path / "local_ci.lock"
    script = (
        "import os, sys; from pathlib import Path; from tools import local_ci\n"
        "lock = local_ci.machine_lock(Path(sys.argv[1])); lock.__enter__(); os._exit(1)\n"
    )
    root = Path(__file__).parents[2]
    died = subprocess.run((sys.executable, "-c", script, str(lock)), cwd=root, check=False)
    assert died.returncode == 1
    with local_ci.machine_lock(lock, sleep=_no_waiting):
        pass


def _no_waiting(seconds: float) -> None:
    raise AssertionError(f"the lock was still held (asked to wait {seconds} s)")


def test_the_lock_is_outside_every_worktree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert local_ci.lock_file() == tmp_path / "CASSim" / "local_ci.lock"


def test_deleting_a_remote_branch_is_not_checked(repo: Path) -> None:
    assert local_ci.verify_push([f"(delete) {'0' * 40} refs/heads/x {'1' * 40}"]) == []


def test_the_browser_tests_wait_for_free_memory_then_start(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Started while memory was short, the browser suite was stopped by the machine running
    out: a run waits for 4 GB free first, says so once, and goes on when it is there."""
    readings = iter([1 * 2**30, 2 * 2**30, 5 * 2**30])
    naps: list[float] = []
    assert local_ci.wait_for_memory(free=lambda: next(readings), sleep=naps.append)
    assert naps == [local_ci.MEMORY_POLL] * 2
    out = capsys.readouterr().out
    assert out.count("waiting for 4.0 GB of free memory") == 1
    assert "(1.0 GB free now)" in out


def test_the_wait_for_memory_gives_up_and_starts_anyway(
    capsys: pytest.CaptureFixture[str],
) -> None:
    times = iter([0.0, 10.0, 2000.0])
    assert not local_ci.wait_for_memory(
        free=lambda: 2**30, sleep=lambda _: None, clock=lambda: next(times), limit=1800
    )
    assert "starting the browser tests anyway" in capsys.readouterr().out


def test_memory_that_cannot_be_read_does_not_hold_a_run_up() -> None:
    assert local_ci.wait_for_memory(free=lambda: None, sleep=lambda _: pytest.fail("waited"))
    free = local_ci.free_memory()
    assert free is None or free > 0


def test_a_draft_prs_check_passes_without_tests_and_a_ready_prs_requires_them() -> None:
    """A failed `check` from a draft run stayed on the commit and blocked the merge even after
    a later run passed (PR #11, 2026-12-01): a draft's `check` passes, and only a ready PR's
    (or a manual run's) requires the test jobs."""
    workflow = Path(__file__).parents[2] / ".github" / "workflows" / "ci.yml"
    check = workflow.read_text(encoding="utf-8").split("\n  check:\n", 1)[1]
    draft = "if: github.event_name == 'pull_request' && github.event.pull_request.draft"
    ready = "if: github.event_name == 'workflow_dispatch' || !github.event.pull_request.draft"
    assert draft in check
    assert ready in check
    assert check.index(ready) < check.index('[[ "$CHANGES_RESULT" == success')


def test_the_quick_checks_run_before_pytest() -> None:
    """A traceability slip failed a run after ten minutes of tests (2026-12-01)."""
    steps = [" ".join(step) for step in local_ci.PYTHON_STEPS]
    pytest_at = next(n for n, step in enumerate(steps) if step.startswith("uv run pytest"))
    for quick in ("ruff format", "ruff check", "ty check", "tools.traceability"):
        assert next(n for n, step in enumerate(steps) if quick in step) < pytest_at
    assert next(n for n, step in enumerate(steps) if "coverage_check" in step) > pytest_at


@pytest.mark.parametrize(
    ("changed", "scope"),
    [
        (["docs/SRS.md", "corpus/classpad/001_seed.yaml"], "none"),
        (["src/cassim/core/evaluator.py", "tests/unit/test_session.py"], "none"),
        (["README.md", "LICENSE"], "none"),
        (["src/cassim/devices/classpad/menus.py"], "ci"),
        (["tools/ref_matrix.py"], "ci"),
        (["docs/SRS.md", "src/cassim/device/engine.py"], "full"),
        (["src/cassim/app/web.py"], "full"),
        (["uv.lock"], "full"),
        (["tests/e2e/test_pwa.py"], "full"),
        ([], "none"),
    ],
)
def test_the_browser_tests_follow_what_changed(changed: list[str], scope: str) -> None:
    assert local_ci.browser_scope(changed)[0] == scope


def test_a_branch_is_compared_with_main_and_main_with_origin(repo: Path) -> None:
    _git(repo, "branch", "-M", "main")
    assert local_ci.base() == "origin/main"
    _git(repo, "switch", "-q", "-c", "feature")
    (repo / "docs").mkdir()
    (repo / "docs" / "x.md").write_text("x\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "docs")
    assert local_ci.base() == "main"
    assert local_ci.changed_since("main") == ["docs/x.md"]
    assert local_ci.changed_since("no-such-branch") is None
    # not committed yet, edited or new, still counts (review of batch 2026-12-02)
    (repo / "docs" / "x.md").write_text("y\n", encoding="utf-8")
    (repo / "shell.py").write_text("z\n", encoding="utf-8")
    assert local_ci.changed_since("main") == ["docs/x.md", "shell.py"]


def test_ci_asks_local_ci_whether_the_browser_tests_are_needed(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _git(repo, "branch", "-M", "main")
    _git(repo, "switch", "-q", "-c", "feature")
    (repo / "page.py").write_text("x = 1\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "code")
    assert local_ci.main(["--browser-needed", "main"]) == 0
    assert capsys.readouterr().out.strip() == "true"
    workflow = Path(__file__).parents[2] / ".github" / "workflows" / "ci.yml"
    assert "tools.local_ci --browser-needed" in workflow.read_text(encoding="utf-8")


def test_browser_tests_use_two_workers_here_and_one_on_github(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """2026-12-02: two workers cut the whole browser suite from about 40 to 16.6 minutes on
    the owner's machine; GitHub Actions keeps one until it has been tried there."""
    monkeypatch.delenv("CASSIM_E2E_WORKERS", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setattr(local_ci.os, "cpu_count", lambda: 8)
    assert local_ci.browser_workers() == ("-n", "2", "--dist", "loadfile")
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    assert local_ci.browser_workers() == ()
    monkeypatch.setenv("CASSIM_E2E_WORKERS", "3")
    assert local_ci.browser_workers() == ("-n", "3", "--dist", "loadfile")
    monkeypatch.setenv("CASSIM_E2E_WORKERS", "1")
    assert local_ci.browser_workers() == ()


def test_the_other_tests_run_side_by_side(monkeypatch: pytest.MonkeyPatch) -> None:
    """2026-12-30: on one worker GitHub's python job had grown to 27 minutes."""
    monkeypatch.delenv("CASSIM_TEST_WORKERS", raising=False)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setattr(local_ci.os, "cpu_count", lambda: 4)
    assert local_ci.python_workers() == ("-n", "4")
    monkeypatch.delenv("GITHUB_ACTIONS")
    monkeypatch.setattr(local_ci.os, "cpu_count", lambda: 8)
    monkeypatch.setattr(local_ci, "free_memory", lambda: 8 * 2**30)
    assert local_ci.python_workers() == ("-n", "4")
    monkeypatch.setattr(local_ci, "free_memory", lambda: 3 * 2**30)
    assert local_ci.python_workers() == ("-n", "2")
    monkeypatch.setenv("CASSIM_TEST_WORKERS", "1")
    assert local_ci.python_workers() == ()


def test_a_thorough_run_adds_the_slow_tests_and_the_whole_browser_suite(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ran: list[tuple[str, ...]] = []
    monkeypatch.setattr(local_ci, "_run", lambda steps: ran.extend(steps) or True)
    monkeypatch.setattr(local_ci, "wait_for_memory", lambda: None)
    monkeypatch.setenv("CASSIM_TEST_WORKERS", "1")
    assert local_ci.run_groups(local_ci.GROUPS, full_e2e=True, thorough=True)
    assert ran[: len(local_ci.PYTHON_STEPS)] == list(local_ci.PYTHON_STEPS)
    assert ran[len(local_ci.PYTHON_STEPS)] == ("uv", "run", "pytest", "-m", "slow")  # one worker
    assert ran[-1][-1] == "tests/e2e"
    assert local_ci.python_steps() == local_ci.PYTHON_STEPS


# ---- scoped runs (2026-12-04): a branch inside one device runs that device's tests only --------


@pytest.mark.parametrize(
    ("changed", "devices"),
    [
        (["src/cassim/devices/classpad/entry.py"], ("classpad",)),
        (["src/cassim/devices/classpad/entry.py", "docs/wiki/Cauchy.md"], ("classpad",)),
        (["tests/devices/scientific/test_scientific_ui.py"], ("scientific",)),
        (
            ["src/cassim/devices/classpad/ui/app.py", "src/cassim/devices/scientific/keys.py"],
            ("classpad", "scientific"),
        ),
        (["src/cassim/devices/classpad/entry.py", "src/cassim/device/editor.py"], None),
        (["src/cassim/devices/nspire/menus.py"], ("nspire",)),
        (["tests/devices/nspire/test_state.py"], ("nspire",)),
        (["tests/e2e/test_sheet_browser.py"], None),  # shared by several: every check
        (["tests/e2e/test_classpad_browser.py"], ("classpad",)),
        (["src/cassim/app/cassim_menu.py"], None),
        (["src/cassim/core/parser.py"], None),
        (["tools/local_ci.py"], None),
        (["pyproject.toml", "src/cassim/devices/classpad/entry.py"], None),
        (["docs/SRS.md"], None),  # prose alone: every python check, as before
        ([], None),
    ],
)
def test_a_change_inside_device_plug_ins_is_scoped_to_them(
    changed: list[str], devices: tuple[str, ...] | None
) -> None:
    scope = local_ci.device_scope(changed, Path(__file__).parents[2])
    assert (scope.devices if scope else None) == devices


def test_a_scoped_run_has_the_devices_tests_the_whole_repository_ones_and_its_browser_tests() -> (
    None
):
    root = Path(__file__).parents[2]
    scope = local_ci.device_scope(["src/cassim/devices/classpad/entry.py"], root)
    assert scope is not None
    assert set(local_ci.ALWAYS) <= set(scope.tests)
    assert "tests/devices/classpad/test_classpad_2d.py" in scope.tests
    assert "tests/unit/test_classpad_dialect.py" in scope.tests
    assert "tests/unit/test_parser.py" not in scope.tests
    assert not any(name.startswith("tests/e2e/") for name in scope.tests)
    assert scope.browser == ("tests/e2e/test_classpad_browser.py",)
    for name in (*scope.tests, *scope.browser):
        assert (root / name).is_file(), name
    nspire = local_ci.device_scope(["src/cassim/devices/nspire/menus.py"], root)
    assert nspire is not None
    assert "tests/devices/nspire/test_menus.py" in nspire.tests
    assert not any(name.startswith("tests/devices/scientific/") for name in nspire.tests)
    with_prose = local_ci.device_scope(
        ["src/cassim/devices/classpad/entry.py", "docs/wiki/Cauchy.md"], root
    )
    assert with_prose is not None
    assert "tests/unit/test_wiki_site.py" in with_prose.tests  # what reads the prose
    assert "tests/unit/test_wiki_site.py" not in scope.tests


@pytest.mark.parametrize("device", [device.name for device in local_ci.DEVICES])
def test_a_scoped_run_has_the_tests_of_the_device_registry_bundles_and_sites(device: str) -> None:
    """Tests that reach a device through `devices.load()`, `SITES` or the bundles (not by
    naming its package) are whole-repository tests, so every scoped run has them."""
    root = Path(__file__).parents[2]
    scope = local_ci.device_scope([f"src/cassim/devices/{device}/x.py"], root)
    assert scope is not None
    for name in (
        "tests/device/test_devices.py",
        "tests/unit/test_sites.py",
        "tests/unit/test_bundles.py",
        "tests/app/test_home.py",
    ):
        assert name in scope.tests, (device, name)


def test_a_scoped_run_keeps_the_quick_checks_and_leaves_out_coverage() -> None:
    scope = local_ci.Scope(("classpad",), ("tests/a.py",), ("tests/e2e/b.py",))
    python, browser = local_ci.scoped_steps(scope)
    assert python[:-1] == local_ci.PYTHON_STEPS[: local_ci.QUICK_STEPS]
    assert [step[2] for step in python[1:-1]] == ["ruff", "ruff", "ty", "python"]
    assert python[-1][-1] == "tests/a.py"
    assert not any(part.startswith("--cov") for part in python[-1])
    assert browser[0][-1] == "tests/e2e/b.py"
    assert local_ci.scoped_steps(local_ci.Scope(("x",), ("tests/a.py",), ()))[1] == ()


def test_every_devices_browser_tests_exist() -> None:
    root = Path(__file__).parents[2]
    for device in local_ci.DEVICES:
        assert (root / "src" / "cassim" / "devices" / device.name).is_dir()
        for name in device.browser:
            path, _, test = name.partition("::")
            assert (root / path).is_file(), name
            assert not test or f"def {test}(" in (root / path).read_text(encoding="utf-8"), name


def test_a_scoped_pass_lets_a_branch_merge_but_not_be_pushed(repo: Path) -> None:
    head = _git(repo, "rev-parse", "HEAD")
    line = f"refs/heads/x {head} refs/heads/x {'0' * 40}"
    local_ci.record_pass(scoped=True)
    assert local_ci.verify_push([line]) == [head]  # the push wants every check
    assert local_ci.main(["--status"]) == 0  # but it may merge
    local_ci.record_pass()
    assert local_ci.verify_push([line]) == []


def test_main_is_never_scoped_and_full_overrides(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    changed = ["src/cassim/devices/classpad/entry.py"]
    monkeypatch.setattr(local_ci, "changed_since", lambda _base: changed)
    monkeypatch.setattr(local_ci, "base", lambda: "main")
    narrow, _ = local_ci._plan(full=False)
    assert narrow is not None
    assert "scoped to classpad" in capsys.readouterr().out
    assert local_ci._plan(full=True)[0] is None
    monkeypatch.setattr(local_ci, "base", lambda: "origin/main")  # on main itself
    assert local_ci._plan(full=False)[0] is None
    assert "every python check" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("changed", "devices"),
    [
        (["src/cassim/devices/nspire/ui/state.py", "tests/device/test_statistics_page.py"],
         ("nspire",)),
        (["src/cassim/devices/classpad/entry.py", "tests/device/test_statistics_page.py"],
         ("classpad", "nspire")),
        (["src/cassim/devices/nspire/ui/state.py", "tests/device/test_devices.py"], None),
        (["tests/device/no_such_test.py"], None),
    ],
)  # fmt: skip
def test_a_shared_test_file_using_one_device_belongs_to_it(
    changed: list[str], devices: tuple[str, ...] | None
) -> None:
    """2026-12-13: an Nspire fix with its tests in tests/device/ is scoped to the Nspire; a test
    of the device registry, or a file that is not there, still needs every check."""
    scope = local_ci.device_scope(changed, Path(__file__).parents[2])
    assert (scope.devices if scope else None) == devices


def test_a_tree_that_has_passed_is_not_run_again(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ran: list[bool] = []
    monkeypatch.setattr(local_ci, "run_groups", lambda *_a, **_k: ran.append(True) or True)
    monkeypatch.setattr(local_ci, "lock_file", lambda: repo / ".lock")
    monkeypatch.setattr(local_ci, "base", lambda: "origin/main")
    monkeypatch.setattr(local_ci, "changed_since", lambda _base: ["src/cassim/core/x.py"])
    local_ci.record_pass(scoped=True)
    assert local_ci.main([]) == 0  # a scoped pass is not enough on main
    assert ran == [True]
    assert local_ci.main([]) == 0  # that run recorded a full pass
    assert ran == [True]
    assert "passed every check already" in capsys.readouterr().out
    assert local_ci.main(["--again"]) == 0
    assert ran == [True, True]
    (repo / "a.txt").write_text("two\n", encoding="utf-8")
    assert local_ci.main([]) == 0  # a changed working tree is checked
    assert ran == [True, True, True]
