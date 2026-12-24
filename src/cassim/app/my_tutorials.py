"""My tutorials: the tutorial files a teacher or student imports into Noether or Cauchy (decision
0050, FR-TUT-011, FR-TUT-012).

An imported file is read, checked against the device and kept in the app's own storage (IndexedDB
in the browser), as a tutorial file again. Its lessons are listed after the built-in ones under
"My tutorials", with ids of their own (`mine/` and the file's id), so they never clash with a
built-in lesson's and progress is kept for them as for any other. Nothing in a file runs when it
is imported: its acts run only when a lesson is started, through the same gate as the built-in
lessons'.

Each device's `Tutorials` holds one `MyTutorials` and draws what it lists; this module holds no
Flet control.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, Protocol

from cassim import devices
from cassim.device import lesson_file
from cassim.doc.serialize import OPEN_EXTENSIONS

if TYPE_CHECKING:
    from collections.abc import Callable, Coroutine, Sequence
    from typing import Any

    from cassim.device.lessons import Lesson

STORAGE_KEY = "tutorials-mine"  # under the device's own storage prefix, beside its progress
MINE = "mine/"  # the start of an imported lesson's id in the app
GROUP = "My tutorials"
TITLE = "Cannot import that tutorial"
MAX_SHOWN = 8  # problems listed in the refusal; the rest are counted


class Storage(Protocol):
    """What `MyTutorials` asks of the shell."""

    async def read(self, key: str) -> str | None: ...

    def read_failed(self, key: str) -> bool: ...

    def write(self, key: str, text: str) -> None: ...

    def notice(self, title: str, message: str) -> None: ...

    def confirm(
        self, title: str, message: str, action: str, accept: Callable[[], Coroutine[Any, Any, None]]
    ) -> None: ...

    async def pick_file(self, extensions: tuple[str, ...], title: str = "") -> str | None: ...


def is_mine(lesson_id: str) -> bool:
    """Whether a lesson id is an imported lesson's."""
    return lesson_id.startswith(MINE)


def refusal(problems: Sequence[str]) -> str:
    """The checker's messages, as the refusal lists them."""
    shown = list(problems[:MAX_SHOWN])
    if len(problems) > MAX_SHOWN:
        shown.append(f"… and {len(problems) - MAX_SHOWN} more.")
    return "\n".join(shown)


class MyTutorials:
    """The imported lessons of one app, kept in its storage."""

    def __init__(
        self,
        shell: Storage,
        device: str,
        check: Callable[[Sequence[Lesson]], list[str]],
        changed: Callable[[tuple[str, ...]], None],
    ) -> None:
        self.shell = shell
        self.device = device  # "nspire", "classpad"
        self.check = check  # the device's checker (`lessons.check_tutorial`)
        self.changed = changed  # called with the ids of the lessons just imported (or ())
        self.kept: tuple[Lesson, ...] = ()  # as the files had them, with their own ids
        self.unreadable = False  # kept text that did not read: never saved over (review)

    @property
    def lessons(self) -> tuple[Lesson, ...]:
        """The kept lessons as the app lists them: their ids in the `mine/` namespace."""
        return tuple(replace(lesson, id=MINE + lesson.id) for lesson in self.kept)

    def title(self, lesson_id: str) -> str:
        return next((x.title for x in self.lessons if x.id == lesson_id), lesson_id)

    async def load(self) -> None:
        """The kept lessons, read once when the app starts. Text that no longer reads (a later
        CASSim's, say), or that the browser will not read, is left in storage untouched and
        nothing is listed."""
        text = await self.shell.read(STORAGE_KEY)
        self.unreadable = self.shell.read_failed(STORAGE_KEY)
        if text:
            try:
                self.kept = lesson_file.loads(text, self.device).lessons
            except lesson_file.TutorialFileError:
                self.unreadable = True

    def _save(self) -> None:
        """The kept lessons as a tutorial file; nothing at all when none is kept."""
        text = lesson_file.dumps(self.device, self.kept) if self.kept else ""
        self.shell.write(STORAGE_KEY, text)

    # -- Import tutorial… ----------------------------------------------------------------------

    async def pick(self) -> None:
        """Import tutorial…: the file picker, then `add`."""
        try:
            text = await self.shell.pick_file(OPEN_EXTENSIONS, "Import tutorial")
        except UnicodeDecodeError:
            self.shell.notice(TITLE, "That file is not a tutorial file.")
            return
        if text is not None:
            await self.add(text)

    async def add(self, text: str) -> None:
        """A tutorial file's text: read and checked, refused with the reasons, or kept (asking
        first when it would replace lessons already kept)."""
        try:
            read = lesson_file.loads(text, self.device, devices.NAMES)
        except lesson_file.TutorialFileError as error:
            message = str(error).rstrip(".")
            self.shell.notice(TITLE, message[:1].upper() + message[1:] + ".")
            return
        problems = self.check(read.lessons)
        if problems:
            self.shell.notice(TITLE, refusal(problems))
            return
        new = {lesson.id for lesson in read.lessons}
        clashes = [lesson.title for lesson in self.kept if lesson.id in new]
        if not clashes:
            self._keep(read.lessons)
            return
        named = ", ".join(clashes)
        many = len(clashes) > 1

        async def accept() -> None:
            self._keep(read.lessons)

        self.shell.confirm(
            "Replace tutorials" if many else "Replace tutorial",
            f"My tutorials already has {named}. Replace "
            f"{'them with the ones' if many else 'it with the one'} in this file?",
            "Replace",
            accept,
        )

    def _keep(self, lessons: Sequence[Lesson]) -> None:
        if self.unreadable:
            self.shell.notice(
                TITLE,
                "My tutorials could not be read, so nothing more can be added to it. Your "
                "tutorials there are kept as they were.",
            )
            return
        new = {lesson.id for lesson in lessons}
        kept = (*(x for x in self.kept if x.id not in new), *lessons)
        size = len(lesson_file.dumps(self.device, kept).encode("utf-8"))
        if len(kept) > lesson_file.MAX_LESSONS or size > lesson_file.MAX_BYTES:
            # what is kept must read back as one tutorial file (review)
            self.shell.notice(
                TITLE,
                f"My tutorials holds up to {lesson_file.MAX_LESSONS} lessons "
                f"({lesson_file.MAX_BYTES // 1000} KB). Remove some to make room for these.",
            )
            return
        self.kept = kept
        self._save()
        self.changed(tuple(MINE + lesson.id for lesson in lessons))

    # -- Remove this tutorial ------------------------------------------------------------------

    def ask_remove(self, lesson_id: str, removed: Callable[[str], None]) -> None:
        """Remove this tutorial, after asking; `removed` is told the id once it has gone."""
        if not is_mine(lesson_id):
            return

        async def accept() -> None:
            own = lesson_id.removeprefix(MINE)
            self.kept = tuple(x for x in self.kept if x.id != own)
            self._save()
            removed(lesson_id)
            self.changed(())

        self.shell.confirm(
            "Remove tutorial",
            f"Remove {self.title(lesson_id)} from My tutorials? Your progress in it goes too. "
            "The file it came from is not changed.",
            "Remove",
            accept,
        )
