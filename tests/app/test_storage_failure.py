"""NFR-REL-003: work the browser refuses to keep is reported, once, and Export is offered."""

import asyncio
from types import SimpleNamespace
from typing import Any, cast

import flet as ft

from cassim.app.saved import SavedDocuments
from cassim.app.shell import Shell


class Texts:
    """Storage that can be full."""

    def __init__(self) -> None:
        self.kept: dict[str, str] = {}
        self.full = False
        self.room = 10_000  # the longest text that still fits

    async def put(self, key: str, text: str) -> None:
        if self.full or len(text) > self.room:
            msg = "QuotaExceededError"
            raise OSError(msg)
        self.kept[key] = text

    async def get(self, key: str) -> str | None:
        if self.full:
            msg = "blocked"
            raise OSError(msg)
        return self.kept.get(key)


class Page:
    """A page whose tasks run on the test's loop."""

    route = "/"
    url = "http://site/"
    web = True
    width = 400

    def __init__(self) -> None:
        self.services: list[Any] = []
        self.dialogs: list[Any] = []

    def run_task(self, handler: Any, *args: object) -> None:
        self.task = asyncio.get_running_loop().create_task(handler(*args))

    def show_dialog(self, dialog: Any) -> None:
        self.dialogs.append(dialog)

    def pop_dialog(self) -> None:
        self.dialogs.pop()


async def _nothing(*_: object) -> None:
    return None


def _shell() -> tuple[Any, Page, Texts]:
    page, texts = Page(), Texts()
    shell: Any = Shell(cast("ft.Page", page))
    shell.texts = texts
    shell.prefs = SimpleNamespace(remove=_nothing, get=_nothing)
    shell.device = SimpleNamespace(storage="t.")
    return shell, page, texts


def _title(dialog: Any) -> str:
    return dialog.title.value


def test_a_refused_write_is_said_once_until_one_works() -> None:
    async def run() -> None:
        shell, page, texts = _shell()
        shell.write("autosave", "a")
        assert await shell.written()
        assert page.dialogs == []
        texts.full = True
        for text in ("b", "c"):  # each change writes; only the first refusal is said
            shell.write("autosave", text)
            assert not await shell.written()
        assert [_title(dialog) for dialog in page.dialogs] == ["Your work is not being saved"]
        texts.full = False
        shell.write("autosave", "d")
        assert await shell.written()
        assert texts.kept["t.autosave"] == "d"
        texts.full = True
        shell.write("autosave", "e")
        await shell.written()
        assert len(page.dialogs) == 2

    asyncio.run(run())


def test_the_message_offers_the_apps_own_export() -> None:
    async def run() -> None:
        shell, page, texts = _shell()
        exported: list[str] = []

        async def export() -> None:
            exported.append("file")

        shell.export_work = export
        texts.full = True
        shell.write("autosave", "a")
        await shell.written()
        cancel, button = page.dialogs[0].actions
        assert (cancel.content, button.content) == ("Cancel", "Export")
        button.on_click(None)
        await page.task
        assert exported == ["file"]
        assert page.dialogs == []

    asyncio.run(run())


def test_blocked_storage_does_not_stop_an_app_from_starting() -> None:
    async def run() -> None:
        shell, _, texts = _shell()
        texts.full = True
        assert await shell.read("autosave") is None

    asyncio.run(run())


def test_save_does_not_say_saved_when_it_was_not() -> None:
    async def run() -> None:
        shell, page, texts = _shell()
        said: list[str] = []
        saved = SavedDocuments(
            cast("ft.Page", page),
            shell,
            dump=lambda _: "text" * 200,
            load=lambda *_: None,
            said=said.append,
        )
        await saved.start()
        texts.full = True
        await saved.store_as("work")
        assert said == []
        assert saved.current.stored is None
        assert len(page.dialogs) == 1
        texts.full = False
        texts.room = 300  # the document is refused; a shorter text written after it is kept
        shell.write("autosave", "ok")
        await saved.store_as("work")
        assert said == []
        texts.room = 10_000
        await saved.store_as("work")
        assert said == ["Saved “work” in this app."]

    asyncio.run(run())
