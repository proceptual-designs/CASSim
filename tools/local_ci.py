"""Run the CI checks locally, record a pass, and check pushes against it.

`uv run python -m tools.local_ci` runs exactly what GitHub CI runs: the `python` group (Ruff,
Ty, pytest with coverage, the coverage floors and the traceability check) and the `browser` group
(the Playwright tests CI selects). CI calls this module too, so the two cannot drift apart.

When every group passes on a clean working tree, the commit's tree hash is recorded in the git
directory. The pre-push hook (`--verify-push`, installed by `uv run pre-commit install`) refuses
to push a commit whose tree has not passed. Merging or rebasing to the same content keeps the
pass, since the tree is the same.

    uv run python -m tools.local_ci                 # both groups, then record the pass
    uv run python -m tools.local_ci python          # one group (CI runs one group a job)
    uv run python -m tools.local_ci --full-e2e      # the whole browser suite, not CI's list
    uv run python -m tools.local_ci --status        # has HEAD's tree passed?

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
    "tests/e2e/test_classpad_browser.py",
    "tests/e2e/test_sheet_browser.py::test_right_click_context_menus",
    "tests/e2e/test_sheet_browser.py::test_long_press_still_opens_the_cell_menu",
)

GROUPS = ("python", "browser")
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


def _passed_trees() -> set[str]:
    try:
        lines = _stamp_file().read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return set()
    return {line.split()[0] for line in lines if line.strip()}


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


def run_groups(groups: tuple[str, ...], *, full_e2e: bool, scope: str = "ci") -> bool:
    for group in groups:
        if group == "browser" and scope == "none":
            continue
        if group == "browser" and not os.environ.get("CI"):
            wait_for_memory()  # the browser suite is the heaviest part: start it with room
        full = full_e2e or scope == "full"
        steps = PYTHON_STEPS if group == "python" else browser_steps(full=full)
        if not _run(steps):
            return False
    return True


# The browser suite runs a browser with CASSim's Python engine in it. Started while memory is
# short (other agents, browsers, the emulator), it was stopped by the machine running out, so a
# run waits for this much free memory first, as it waits for the lock, and starts anyway after
# `MEMORY_WAIT_LIMIT` rather than never.
MIN_FREE_MEMORY = 4 * 2**30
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


def record_pass() -> str:
    tree = _tree("HEAD")
    if tree not in _passed_trees():
        with _stamp_file().open("a", encoding="utf-8") as stamp:
            stamp.write(f"{tree} {_git('rev-parse', 'HEAD')}\n")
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tools.local_ci", description=__doc__)
    parser.add_argument("groups", nargs="*", choices=GROUPS, help="default: both")
    parser.add_argument("--full-e2e", action="store_true", help="run the whole browser suite")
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
        if os.environ.get(SKIP_VARIABLE):
            print(f"local_ci: {SKIP_VARIABLE} is set; push not checked", file=sys.stderr)
            return 0
        missing = verify_push(_push_lines())
        for commit in missing:
            print(
                f"local_ci: {commit[:12]} has not passed `uv run python -m tools.local_ci`",
                file=sys.stderr,
            )
        return 1 if missing else 0
    if args.status:
        passed = _tree("HEAD") in _passed_trees()
        print("HEAD has passed local CI" if passed else "HEAD has not passed local CI")
        return 0 if passed else 1

    groups = tuple(args.groups) or GROUPS
    scope = "ci"
    if not args.groups and not args.full_e2e:
        against = base()
        changed = changed_since(against)
        scope, reason = (
            ("ci", f"cannot compare with {against}") if changed is None else browser_scope(changed)
        )
        tests = {"none": "no browser tests", "ci": "CI's browser list", "full": "the whole suite"}
        print(f"local_ci: {tests[scope]} ({reason})", flush=True)
    with machine_lock(lock_file()):
        head, clean_before = _git("rev-parse", "HEAD"), _clean()
        if not run_groups(groups, full_e2e=args.full_e2e, scope=scope):
            return 1
        if set(groups) != set(GROUPS):
            print("\nlocal_ci: passed (one group only, so no pass is recorded)")
        elif not (clean_before and _clean() and _git("rev-parse", "HEAD") == head):
            print("\nlocal_ci: passed, but the working tree has changes, so no pass is recorded")
        else:
            print(f"\nlocal_ci: passed; recorded tree {record_pass()[:12]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
