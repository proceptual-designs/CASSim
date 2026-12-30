"""Run the CI checks locally, record a pass, and check pushes against it.

`uv run python -m tools.local_ci` runs exactly what GitHub CI runs: the `python` group (Ruff,
Ty, pytest with coverage, the coverage floors and the traceability check) and the `browser` group
(the Playwright tests CI selects). CI calls this module too, so the two cannot drift apart.

When every group passes on a clean working tree, the commit's tree hash is recorded in the git
directory. The pre-push hook (`--verify-push`, installed by `uv run pre-commit install`) refuses
to push a commit whose tree has not passed. Merging or rebasing to the same content keeps the
pass, since the tree is the same.

    uv run python -m tools.local_ci                 # what the change needs, then record the pass
    uv run python -m tools.local_ci --full          # every check, whatever changed
    uv run python -m tools.local_ci python          # one group (CI runs one group a job)
    uv run python -m tools.local_ci --full-e2e      # the whole browser suite, not CI's list
    uv run python -m tools.local_ci --thorough      # everything there is: before a stable release
    uv run python -m tools.local_ci --status        # has HEAD's tree passed, and how?
    uv run python -m tools.local_ci --again         # rerun a tree that has passed already

A run on a clean tree that has passed already (every check, or a scoped pass where a scoped run
would do) says so and stops, so a `--no-ff` merge of a branch made from `main`'s tip, which has
the branch's tree, is not checked twice.

On a feature branch whose changes are all inside one device plug-in (Nspire, ClassPad,
Scientific or Pseudocode; `DEVICES`), with or without docs and with test files elsewhere that
use that device only (`owner_of_test`), a run is scoped (2026-12-04): the
quick checks,
then only the tests that use that device and the ones that read the whole repository, and that
device's browser tests. Devices never import each other (`tests/test_architecture.py`), so a
change inside one cannot break another. Anything else changed (the core, the shared device
and app code, the tools, the dependencies) runs every check, as does `main`, a
named group, and `--full`. A scoped pass is recorded as such: it lets a branch merge into local
`main`, but the pre-push hook wants a full pass of the tree being pushed, so GitHub never gets
a batch that only had scoped checks. Coverage is measured in full runs only.

The quick checks (Ruff, Ty, traceability) run before pytest, so a slip in them fails a run in
seconds, not after ten minutes of tests. With no group named, the browser group follows what the
branch changes since the `main` it merges into (`main` since
`origin/main`; `browser_scope`): none when CI would skip it (only docs, the
corpus, non-browser tests or the UI-free engine packages, CI's own rule, which CI reads from
here), the whole suite when the shell, startup, PWA, worker, publishing or dependencies change,
and CI's list otherwise. Naming a group or `--full-e2e` overrides it.

Only one run of the checks goes at a time on a machine, whichever worktree or clone it starts
from: two at once compete for the CPU and make the time-based tests fail. A run takes a lock in
the user's own folder and a second run waits for it. The operating system drops the lock when
the process ends, so a killed run cannot block the next one.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import IO, TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Generator

# CI installs the locked environment with the web group (Flet) first; a fresh worktree needs it
SYNC = ("uv", "sync", "--locked", "--group", "web")

PYTHON_STEPS: tuple[tuple[str, ...], ...] = (
    SYNC,
    ("uv", "run", "ruff", "format", "--check"),
    ("uv", "run", "ruff", "check"),
    ("uv", "run", "ty", "check"),
    # Reads the tests and the SRS only, so it runs before pytest: it fails in seconds
    ("uv", "run", "python", "-m", "tools.traceability", "--check"),
    (
        "uv",
        "run",
        "pytest",
        "-m",
        "not e2e and not slow",
        "--cov=cassim",
        "--cov-branch",
        "--cov-report=json",
    ),
    ("uv", "run", "python", "-m", "tools.coverage_check"),
)

# Paths whose changes CI tests without a browser: its `changes` job asks `--browser-needed`.
BROWSER_FREE = re.compile(
    r"^(docs/|corpus/|spikes/|tests/(unit|corpus|runtime)/"
    r"|src/cassim/(core|stats|runtime|basic)/|[^/]+\.md$|LICENSE$)"
)
# Paths whose changes need the whole browser suite (AGENTS.md: shell, startup, PWA, worker,
# publishing), and the dependencies, which the browser loads.
WHOLE_SUITE = re.compile(
    r"^(src/cassim/app/(main|shell|web|worker_script|home|saved)\.py|src/cassim/app/assets/"
    r"|src/cassim/bundle\.py|src/cassim/device/engine\.py|tools/publish\.py"
    r"|tests/e2e/|pyproject\.toml|uv\.lock)"
)


def base() -> str:
    """What a run compares with: a branch with the `main` it merges into; `main` itself with
    `origin/main`, which it is pushed to."""
    branch = _git("rev-parse", "--abbrev-ref", "HEAD")
    return "origin/main" if branch == "main" else "main"


# The browser tests CI runs. Keep fresh installs, broken caches and touch contexts separate
# (TESTING.md); the whole suite is `--full-e2e`.
BROWSER_TESTS: tuple[str, ...] = (
    "tests/e2e/test_pwa.py::test_loads_and_works_offline",
    "tests/e2e/test_pwa.py::test_root_hosted_site_works_offline",
    "tests/e2e/test_pwa.py::test_redirected_index_allows_online_and_offline_launch",
    "tests/e2e/test_pwa.py::test_cas_after_host_failure_and_offline",
    "tests/e2e/test_pwa.py::test_cached_navigation_offers_and_applies_update",
    "tests/e2e/test_pwa.py::test_failed_precache_is_reported_and_can_be_retried",
    "tests/e2e/test_pwa.py::test_incomplete_update_leaves_working_cache",
    "tests/e2e/test_pwa.py::test_missing_cached_file_is_reported_and_repaired",
    "tests/e2e/test_theme_browser.py::test_saved_custom_theme_is_applied_after_reload",
    "tests/e2e/test_autosave_browser.py::test_the_document_comes_back_after_a_reload",
    "tests/e2e/test_key_repeat_browser.py",
    "tests/e2e/test_lessons_browser.py",
    "tests/e2e/test_classpad_browser.py",
    "tests/e2e/test_scientific_browser.py",
    "tests/e2e/test_sheet_browser.py::test_right_click_context_menus",
    "tests/e2e/test_sheet_browser.py::test_long_press_still_opens_the_cell_menu",
)

GROUPS = ("python", "browser")
SCOPED = "scoped"  # the mark on a recorded pass that ran only one device's tests


@dataclass(frozen=True)
class Device:
    """A device plug-in a run can be scoped to: the paths that are its alone, how tests name
    it, and its browser tests."""

    name: str
    own: re.Pattern[str]
    used: re.Pattern[str]  # found in a test file that exercises it
    browser: tuple[str, ...]


def _device(name: str, *more_own: str, browser: tuple[str, ...]) -> Device:
    files = [test.partition("::")[0] for test in browser if "::" not in test]  # its own files
    own = [rf"src/cassim/devices/{name}/", rf"tests/devices/{name}/", *more_own, *files]
    return Device(
        name,
        re.compile("^(" + "|".join(own) + ")"),
        re.compile(rf"cassim\.devices(\.| import .*\b){name}\b"),
        browser,
    )


# The Nspire is the device most tests of the shared code use, so its scoped run is still most
# of the suite; its browser tests are the Nspire ones of CI's list.
DEVICES: tuple[Device, ...] = (
    _device(
        "nspire",
        browser=(
            "tests/e2e/test_autosave_browser.py::test_the_document_comes_back_after_a_reload",
            "tests/e2e/test_key_repeat_browser.py",
            "tests/e2e/test_lessons_browser.py",
            "tests/e2e/test_sheet_browser.py::test_right_click_context_menus",
            "tests/e2e/test_sheet_browser.py::test_long_press_still_opens_the_cell_menu",
        ),
    ),
    _device(
        "classpad",
        r"tests/unit/test_classpad_dialect\.py$",
        browser=("tests/e2e/test_classpad_browser.py",),
    ),
    _device("scientific", browser=("tests/e2e/test_scientific_browser.py",)),
    _device("pseudocode", browser=("tests/e2e/test_pseudocode_workspace_browser.py",)),
)
# Changes that go with any scope: prose. The tests that read it are added to a scoped run.
PROSE = re.compile(r"^(docs/|[^/]+\.md$|LICENSE$)")
READS_PROSE = re.compile(r"""["'/]docs["'/ ]|\.md["']""")  # a path in the test's own code
# Tests of the whole repository (its layout, its interface rules, its bundles), in every run
ALWAYS = ("tests/test_architecture.py", "tests/test_interface_rules.py")
# Tests that reach every device without naming its package: the device registry
# (`devices.load()`, `SITES`), the bundles and sites, and the Home shell. Whole-repository
# tests too, so every scoped run has them.
REGISTRY = re.compile(
    r"from cassim import [^\n]*\b(bundle|devices|sites)\b"
    r"|from tools import [^\n]*\bpublish\b"
    r"|from cassim\.app(\.home import| import [^\n]*\bhome\b)"
)
QUICK_STEPS = 5  # of PYTHON_STEPS: sync, Ruff twice, Ty, traceability


@dataclass(frozen=True)
class Scope:
    """A scoped run: the devices it covers, and the tests it runs."""

    devices: tuple[str, ...]
    tests: tuple[str, ...]
    browser: tuple[str, ...]


def owner_of_test(name: str, root: Path | None = None) -> Device | None:
    """The device a test file outside `tests/devices/` belongs to: the one device it uses, when
    it reaches no other device and not the registry (2026-12-13; an Nspire fix whose tests are
    in `tests/device/` was given every check). A deleted file, or one using none or several,
    has no owner."""
    if not (name.startswith("tests/") and name.endswith(".py")) or name.startswith("tests/e2e/"):
        return None
    path = (root or Path.cwd()) / name
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    if REGISTRY.search(text):
        return None
    users = [device for device in DEVICES if device.used.search(text)]
    return users[0] if len(users) == 1 else None


def device_scope(changed: list[str], root: Path | None = None) -> Scope | None:
    """The scoped run a change allows, or None when it needs every check: something changed
    outside the device plug-ins (and prose), or nothing a device owns changed at all."""
    devices = []
    for name in changed:
        if PROSE.match(name):
            continue
        owner = next((device for device in DEVICES if device.own.match(name)), None)
        if owner is None:
            owner = owner_of_test(name, root)
        if owner is None:
            return None
        if owner not in devices:
            devices.append(owner)
    if not devices:
        return None  # prose alone: the python group as before (it is what reads prose)
    prose = any(PROSE.match(name) for name in changed)
    tests = list(ALWAYS)
    folder = (root or Path.cwd()) / "tests"
    for path in sorted(folder.rglob("test_*.py")):
        name = path.relative_to(folder.parent).as_posix()
        if name.startswith("tests/e2e/") or name in tests:
            continue
        text = path.read_text(encoding="utf-8")
        if (
            REGISTRY.search(text)
            or any(d.used.search(text) or d.own.match(name) for d in devices)
            or (prose and READS_PROSE.search(text))
        ):
            tests.append(name)
    browser = tuple(test for device in devices for test in device.browser)
    return Scope(tuple(device.name for device in devices), tuple(tests), browser)


def scoped_steps(scope: Scope) -> tuple[tuple[tuple[str, ...], ...], tuple[tuple[str, ...], ...]]:
    """The python and the browser steps of a scoped run: the quick checks, the scope's tests
    with no coverage (a part of the tests cannot meet the floors), and its browser tests."""
    python = (
        *PYTHON_STEPS[:QUICK_STEPS],
        ("uv", "run", "pytest", *python_workers(), "-m", "not e2e and not slow", *scope.tests),
    )
    browser = (("uv", "run", "pytest", "-m", "e2e", *browser_workers(), *scope.browser),)
    return python, browser if scope.browser else ()


STAMP_NAME = "cassim-local-ci"
LOCK_NAME = "local_ci.lock"
SKIP_VARIABLE = "CASSIM_SKIP_LOCAL_CI"


def browser_workers() -> tuple[str, ...]:
    """Run the browser tests on two workers on this machine, a test file to each at a time:
    the whole suite took 16.6 minutes against about 40 on one (2026-12-02). Not on GitHub
    Actions, whose runners are smaller and where this has not been tried; one worker where
    there are fewer than four cores. `CASSIM_E2E_WORKERS` overrides it."""
    chosen = os.environ.get("CASSIM_E2E_WORKERS", "")
    if chosen.isdigit():
        count = int(chosen)
    elif os.environ.get("GITHUB_ACTIONS") or (os.cpu_count() or 1) < 4:
        count = 1
    else:
        count = 2
    return ("-n", str(count), "--dist", "loadfile") if count > 1 else ()


def python_workers() -> tuple[str, ...]:
    """Run the other tests side by side: on GitHub Actions one worker a processor (four; the job
    took 27 minutes on one, 2026-12-30), and here four with room for them, else two, as the
    emulators and a browser may be open. `CASSIM_TEST_WORKERS` overrides it."""
    chosen = os.environ.get("CASSIM_TEST_WORKERS", "")
    cores = os.cpu_count() or 1
    if chosen.isdigit():
        count = int(chosen)
    elif os.environ.get("GITHUB_ACTIONS"):
        count = cores
    else:
        free = free_memory()
        roomy = free is None or free >= ROOM_FOR_FOUR
        count = min(4 if roomy else 2, max(cores // 2, 1))
    return ("-n", str(count)) if count > 1 else ()


def python_steps(*, thorough: bool = False) -> tuple[tuple[str, ...], ...]:
    """`PYTHON_STEPS` with its workers; `thorough` adds the tests marked slow, without coverage
    and two at a time, as a long simulation keeps a long trace in memory."""
    pytest = ("uv", "run", "pytest")
    steps = tuple(
        (*pytest, *python_workers(), *step[3:]) if step[:3] == pytest else step
        for step in PYTHON_STEPS
    )
    return (*steps, (*pytest, "-n", "2", "-m", "slow")) if thorough else steps


def browser_steps(*, full: bool) -> tuple[tuple[str, ...], ...]:
    tests = ("tests/e2e",) if full else BROWSER_TESTS
    return (SYNC, ("uv", "run", "pytest", "-m", "e2e", *browser_workers(), *tests))


def browser_scope(changed: list[str]) -> tuple[str, str]:
    """Which browser tests a change needs, and why: ("none" | "ci" | "full", a reason)."""
    whole = [name for name in changed if WHOLE_SUITE.match(name)]
    if whole:
        return "full", f"{whole[0]} changed"
    browser = [name for name in changed if not BROWSER_FREE.match(name)]
    if browser:
        return "ci", f"{browser[0]} changed"
    return "none", "only docs, the corpus, non-browser tests or the engine changed"


def changed_since(base: str) -> list[str] | None:
    """The files the branch changes since it left `base`, or None if git cannot tell: its
    commits, and also what is not committed yet (edited or new), so a run on an unclean tree
    does not skip the browser tests a change to the shell needs (review, 2026-12-02)."""
    try:
        found = [
            *_git("diff", "--name-only", f"{base}...HEAD").splitlines(),
            *_git("diff", "--name-only", "HEAD").splitlines(),
            *_git("ls-files", "--others", "--exclude-standard").splitlines(),
        ]
    except subprocess.CalledProcessError:
        return None
    return list(dict.fromkeys(name for name in found if name))


def _git(*args: str) -> str:
    return subprocess.run(("git", *args), check=True, capture_output=True, text=True).stdout.strip()


def _stamp_file() -> Path:
    return Path(_git("rev-parse", "--path-format=absolute", "--git-common-dir")) / STAMP_NAME


def _passed_trees(*, scoped: bool = False) -> set[str]:
    """The trees that have passed every check; with `scoped`, those with a scoped pass too."""
    try:
        lines = _stamp_file().read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return set()
    fields = [line.split() for line in lines if line.strip()]
    return {parts[0] for parts in fields if scoped or SCOPED not in parts[2:]}


def _tree(commit: str) -> str:
    return _git("rev-parse", f"{commit}^{{tree}}")


def _clean() -> bool:
    return not _git("status", "--porcelain", "--untracked-files=no")


def _run(steps: tuple[tuple[str, ...], ...]) -> bool:
    for step in steps:
        print(f"\n$ {' '.join(step)}", flush=True)
        if subprocess.run(step, check=False).returncode != 0:
            print(f"\nlocal_ci: failed: {' '.join(step)}", file=sys.stderr)
            return False
    return True


def run_groups(
    groups: tuple[str, ...], *, full_e2e: bool, scope: str = "ci", thorough: bool = False
) -> bool:
    for group in groups:
        if group == "browser" and scope == "none":
            continue
        if group == "browser" and not os.environ.get("CI"):
            wait_for_memory()  # the browser suite is the heaviest part: start it with room
        full = full_e2e or scope == "full"
        python = group == "python"
        steps = python_steps(thorough=thorough) if python else browser_steps(full=full)
        if not _run(steps):
            return False
    return True


# The browser suite runs a browser with CASSim's Python engine in it. Started while memory is
# short (other agents, browsers, the emulator), it was stopped by the machine running out, so a
# run waits for this much free memory first, as it waits for the lock, and starts anyway after
# `MEMORY_WAIT_LIMIT` rather than never.
MIN_FREE_MEMORY = 4 * 2**30
ROOM_FOR_FOUR = 6 * 2**30  # free memory for four workers of the other tests
MEMORY_POLL = 30.0
MEMORY_WAIT_LIMIT = 30 * 60.0


def free_memory() -> int | None:
    """Bytes of physical memory free now, or None where this cannot be read."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class _Status(ctypes.Structure):
            _fields_ = (
                ("dwLength", wintypes.DWORD),
                ("dwMemoryLoad", wintypes.DWORD),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            )

        status = _Status()
        status.dwLength = ctypes.sizeof(_Status)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return None
        return int(status.ullAvailPhys)
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) * 1024
    except OSError:
        return None
    return None


def wait_for_memory(  # noqa: PLR0913
    need: int = MIN_FREE_MEMORY,
    *,
    poll: float = MEMORY_POLL,
    limit: float = MEMORY_WAIT_LIMIT,
    free: Callable[[], int | None] = free_memory,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> bool:
    """Wait until `need` bytes are free (True), or `limit` seconds have passed (False)."""
    end = clock() + limit
    told = False
    while (now := free()) is not None and now < need:
        if clock() >= end:
            print("local_ci: still short of memory; starting the browser tests anyway", flush=True)
            return False
        if not told:
            print(
                f"local_ci: waiting for {need / 2**30:.1f} GB of free memory before the browser"
                f" tests ({now / 2**30:.1f} GB free now)",
                flush=True,
            )
            told = True
        sleep(poll)
    return True


def lock_file() -> Path:
    """The lock every worktree and clone on this machine shares (it is outside all of them)."""
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_STATE_HOME")
    folder = Path(base) if base else Path.home() / ".local" / "state"
    return folder / "CASSim" / LOCK_NAME


if sys.platform == "win32":
    import msvcrt

    def _try_lock(handle: IO[bytes]) -> bool:
        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return False
        return True

    def _unlock(handle: IO[bytes]) -> None:
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)

else:
    import fcntl

    def _try_lock(handle: IO[bytes]) -> bool:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return False
        return True

    def _unlock(handle: IO[bytes]) -> None:
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _holder(path: Path) -> str:
    # the note sits beside the lock: Windows will not let another process read a locked file
    try:
        return path.with_suffix(".holder").read_text(encoding="utf-8").strip()
    except OSError:
        return ""


@contextlib.contextmanager
def machine_lock(
    path: Path, *, poll: float = 5.0, sleep: Callable[[float], None] = time.sleep
) -> Generator[None]:
    """Hold the lock at `path`, waiting first for any other run that holds it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        told = False
        while not _try_lock(handle):
            if not told:
                holder = _holder(path) or "another run"
                print(f"local_ci: waiting for {holder} to finish", flush=True)
                told = True
            sleep(poll)
        started = datetime.now().astimezone().strftime("%H:%M")
        note = f"the run in {Path.cwd()} (process {os.getpid()}, started {started})"
        path.with_suffix(".holder").write_text(note + "\n", encoding="utf-8")
        try:
            yield
        finally:
            _unlock(handle)


def record_pass(*, scoped: bool = False) -> str:
    tree = _tree("HEAD")
    if tree not in _passed_trees(scoped=scoped):
        with _stamp_file().open("a", encoding="utf-8") as stamp:
            stamp.write(f"{tree} {_git('rev-parse', 'HEAD')}{' ' + SCOPED if scoped else ''}\n")
    return tree


def verify_push(lines: list[str]) -> list[str]:
    """Return the local commits being pushed whose trees have not passed.

    `lines` are git's pre-push lines, `<local ref> <local sha> <remote ref> <remote sha>`.
    """
    passed = _passed_trees()
    missing = []
    for line in lines:
        parts = line.split()
        if len(parts) != 4 or set(parts[1]) == {"0"}:
            continue  # a malformed line, or a deleted ref
        if _tree(parts[1]) not in passed:
            missing.append(parts[1])
    return missing


def _push_lines() -> list[str]:
    # pre-commit passes the refs in variables; a plain git hook passes them on stdin
    local = os.environ.get("PRE_COMMIT_TO_REF")
    if local:
        remote = os.environ.get("PRE_COMMIT_REMOTE_BRANCH", "unknown")
        return [f"local {local} {remote} {'0' * 40}"]
    return sys.stdin.read().splitlines()


def _check_push() -> int:
    if os.environ.get(SKIP_VARIABLE):
        print(f"local_ci: {SKIP_VARIABLE} is set; push not checked", file=sys.stderr)
        return 0
    missing = verify_push(_push_lines())
    for commit in missing:
        print(
            f"local_ci: {commit[:12]} has not passed every check: run"
            " `uv run python -m tools.local_ci` on main (a scoped pass does not count)",
            file=sys.stderr,
        )
    return 1 if missing else 0


def _status() -> int:
    tree = _tree("HEAD")
    if tree in _passed_trees():
        print("HEAD has passed local CI")
        return 0
    if tree in _passed_trees(scoped=True):
        print("HEAD has a scoped pass of local CI: it can merge into main, not be pushed")
        return 0
    print("HEAD has not passed local CI")
    return 1


def _already_passed(*, full: bool) -> bool:
    """Whether a run would only repeat a recorded pass: the working tree is clean and HEAD's
    tree has passed every check, or, where a scoped run would do, a scoped pass (2026-12-13;
    a `--no-ff` merge of a branch made from `main`'s tip has the branch's tree)."""
    if not _clean():
        return False
    tree = _tree("HEAD")
    if tree in _passed_trees():
        print(f"local_ci: tree {tree[:12]} has passed every check already; `--again` reruns")
        return True
    if full or tree not in _passed_trees(scoped=True):
        return False
    changed = changed_since(base())
    if base() == "main" and changed is not None and device_scope(changed) is not None:
        print(f"local_ci: tree {tree[:12]} has a scoped pass already; `--again` reruns")
        return True
    return False


def _plan(*, full: bool) -> tuple[Scope | None, str]:
    """What an unnamed run does: a scoped run on a branch that allows one, else every python
    check and the browser tests the change needs. Says which, and why."""
    against = base()
    changed = changed_since(against)
    narrow = None
    if changed is not None and against == "main" and not full:
        narrow = device_scope(changed)  # a branch only: main is what gets pushed
    scope, reason = (
        ("ci", f"cannot compare with {against}") if changed is None else browser_scope(changed)
    )
    tests = {"none": "no browser tests", "ci": "CI's browser list", "full": "the whole suite"}
    if narrow is None:
        print(f"local_ci: every python check; {tests[scope]} ({reason})", flush=True)
    else:
        print(
            f"local_ci: scoped to {', '.join(narrow.devices)} (nothing else changed but"
            f" prose): {len(narrow.tests)} test files, {len(narrow.browser)} browser test"
            " files; `--full` runs everything",
            flush=True,
        )
    return narrow, scope


def _run_scoped(narrow: Scope) -> bool:
    python, browser = scoped_steps(narrow)
    if not _run(python):
        return False
    if browser:
        wait_for_memory()
    return _run(browser)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tools.local_ci", description=__doc__)
    parser.add_argument("groups", nargs="*", choices=GROUPS, help="default: both")
    parser.add_argument("--full-e2e", action="store_true", help="run the whole browser suite")
    parser.add_argument(
        "--thorough",
        action="store_true",
        help="every check, the tests marked slow and the whole browser suite",
    )
    parser.add_argument(
        "--full", action="store_true", help="every check, even when a scoped run would do"
    )
    parser.add_argument(
        "--again", action="store_true", help="run even when this tree has passed already"
    )
    parser.add_argument("--status", action="store_true", help="say whether HEAD has passed")
    parser.add_argument(
        "--verify-push", action="store_true", help="pre-push hook: refuse untested commits"
    )
    parser.add_argument(
        "--browser-needed",
        metavar="BASE",
        help="print true or false: does the change since BASE need the browser tests? (CI)",
    )
    args = parser.parse_args(argv)

    if args.browser_needed:
        changed = changed_since(args.browser_needed)
        print("true" if changed is None or browser_scope(changed)[0] != "none" else "false")
        return 0
    if args.verify_push:
        return _check_push()
    if args.status:
        return _status()

    groups = tuple(args.groups) or GROUPS
    whole_browser = args.full_e2e or args.thorough
    if not (args.again or args.groups or whole_browser) and _already_passed(full=args.full):
        return 0
    narrow, scope = (None, "ci") if args.groups or whole_browser else _plan(full=args.full)
    with machine_lock(lock_file()):
        head, clean_before = _git("rev-parse", "HEAD"), _clean()
        passed = (
            _run_scoped(narrow)
            if narrow is not None
            else run_groups(groups, full_e2e=whole_browser, scope=scope, thorough=args.thorough)
        )
        if not passed:
            return 1
        if set(groups) != set(GROUPS):
            print("\nlocal_ci: passed (one group only, so no pass is recorded)")
        elif not (clean_before and _clean() and _git("rev-parse", "HEAD") == head):
            print("\nlocal_ci: passed, but the working tree has changes, so no pass is recorded")
        elif narrow is not None:
            tree = record_pass(scoped=True)[:12]
            print(f"\nlocal_ci: passed (scoped); recorded tree {tree}: it can merge, not be pushed")
        else:
            print(f"\nlocal_ci: passed; recorded tree {record_pass()[:12]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
