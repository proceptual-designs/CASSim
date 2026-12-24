"""NFR-REL-003: work the browser refuses to keep is reported, once, and Export is offered."""

import asyncio
from types import SimpleNamespace
from typing import Any, cast

import flet as ft

from cassim.app.my_tutorials import STORAGE_KEY, MyTutorials
from cassim.app.saved import SavedDocuments
from cassim.app.shell import Shell
from cassim.doc.library import DOC_PREFIX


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


def _saved(shell: Any, page: Page, document: list[str]) -> tuple[SavedDocuments, list[str]]:
    said: list[str] = []

    def load(text: str, _: str) -> None:
        document[0] = text

    saved = SavedDocuments(
        cast("ft.Page", page), shell, dump=lambda _: document[0], load=load, said=said.append
    )
    return saved, said


def test_work_typed_while_a_save_is_written_stays_unsaved() -> None:
    async def run() -> None:
        shell, page, _ = _shell()
        document = ["one"]
        saved, _ = _saved(shell, page, document)
        await saved.start()
        saving = asyncio.create_task(saved.store_as("work"))
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        document[0] = "one and two"
        await saving
        assert saved.current.stored == "work"
        assert saved.dirty()
        document[0] = "one"
        assert not saved.dirty()

    asyncio.run(run())


def test_a_document_opened_during_a_save_does_not_take_its_name() -> None:
    async def run() -> None:
        shell, page, texts = _shell()
        document = ["one"]
        saved, _ = _saved(shell, page, document)
        await saved.start()
        saving = asyncio.create_task(saved.store_as("work"))
        await asyncio.sleep(0)
        document[0] = "another"
        saved.unsaved()
        await saving
        assert saved.current.stored is None
        assert texts.kept["t." + DOC_PREFIX + "work"] == "one"

    asyncio.run(run())


def test_after_a_refusal_each_save_says_how_it_went() -> None:
    async def run() -> None:
        shell, page, texts = _shell()
        document: list[str] = ["x" * 5000]
        saved, said = _saved(shell, page, document)
        await saved.start()
        texts.room = 1000
        await saved.store_as("Big")
        assert (len(page.dialogs), said) == (1, [])
        await saved.store_as("Big")  # refused again, and said again
        assert (len(page.dialogs), said) == (2, [])
        document[0] = "small"
        await saved.store_as("Small")  # Big's refusal is not Small's
        assert said == ["Saved “Small” in this app."]
        assert not saved.dirty()

    asyncio.run(run())


def test_an_index_that_cannot_be_read_is_never_written_over() -> None:
    async def run() -> None:
        shell, page, texts = _shell()
        saved, _ = _saved(shell, page, ["one"])
        await saved.start()
        await saved.store_as("first")
        assert await shell.written()
        index = dict(texts.kept)

        again, said = _saved(shell, page, ["two"])
        texts.full = True  # reads fail at start-up
        await again.start()
        await again.store_as("second")
        assert said == []
        assert len(page.dialogs) == 1
        again.open()
        await page.task
        assert _title(page.dialogs[-1]) == "Cannot read the saved documents"
        assert {key: texts.kept[key] for key in index} == index
        texts.full = False  # and then work
        await again.store_as("second")
        names = [item.name for item in (await again.store.index()).items]
        assert sorted(names) == ["first", "second"]

    asyncio.run(run())


def test_kept_work_that_could_not_be_read_is_never_written_over() -> None:
    async def run() -> None:
        shell, page, texts = _shell()
        texts.kept.update({"t.autosave": "work", "t.current": "its name"})
        texts.full = True  # storage fails at start-up
        assert await shell.read_kept("autosave", "current") is None
        assert [_title(dialog) for dialog in page.dialogs] == ["Cannot read your last work"]
        texts.full = False  # and then works
        shell.write("autosave", "an empty document")
        shell.write("current", "none")
        shell.write("prefs", "dark")
        await shell.written()
        assert texts.kept == {"t.autosave": "work", "t.current": "its name", "t.prefs": "dark"}
        assert await shell.read_kept("autosave", "current") == "work"  # opened again
        shell.write("autosave", "more work")
        await shell.written()
        assert texts.kept["t.autosave"] == "more work"
        assert len(page.dialogs) == 1

    asyncio.run(run())


def test_with_nothing_kept_a_failed_read_only_delays_the_autosave() -> None:
    async def run() -> None:
        shell, _, texts = _shell()
        texts.full = True
        assert await shell.read_kept("autosave", "current") is None
        shell.write("autosave", "a")
        await shell.written()
        assert texts.kept == {}
        texts.full = False
        shell.write("current", "b")
        shell.write("autosave", "c")
        await shell.written()
        assert texts.kept == {"t.current": "b", "t.autosave": "c"}

    asyncio.run(run())


def test_save_as_asks_before_replacing_when_the_index_was_not_read_at_first() -> None:
    async def run() -> None:
        shell, page, texts = _shell()
        saved, _ = _saved(shell, page, ["old"])
        await saved.start()
        await saved.store_as("work")
        kept = texts.kept[f"t.{DOC_PREFIX}work"]
        again, _ = _saved(shell, page, ["new"])
        texts.full = True
        await again.start()
        texts.full = False
        page.dialogs.clear()
        again.save_as()
        dialog = page.dialogs[-1]
        dialog.content.controls[1].value = "Work"
        dialog.actions[1].on_click(None)
        await page.task
        assert [_title(each) for each in page.dialogs] == ["Replace saved document?"]
        assert texts.kept[f"t.{DOC_PREFIX}work"] == kept

    asyncio.run(run())


def test_a_document_that_cannot_be_read_is_not_said_to_be_gone() -> None:
    async def run() -> None:
        shell, page, texts = _shell()
        saved, _ = _saved(shell, page, ["one"])
        await saved.start()
        await saved.store_as("work")
        again, _ = _saved(shell, page, ["two"])
        await again.start()
        texts.full = True
        await again.open_saved("work")
        assert "Nothing has been deleted" in page.dialogs[-1].content.value
        texts.full = False
        await again.open_saved("gone")
        assert "no longer" in page.dialogs[-1].content.value

    asyncio.run(run())


def test_my_tutorials_that_cannot_be_read_are_not_written_over() -> None:
    async def run() -> None:
        shell, page, texts = _shell()
        texts.kept[f"t.{STORAGE_KEY}"] = "tutorials"
        texts.full = True
        mine = MyTutorials(shell, "nspire", lambda _: [], lambda _: None)
        await mine.load()
        texts.full = False
        mine._keep(())
        await shell.written()
        assert _title(page.dialogs[-1]) == "Cannot import that tutorial"
        assert texts.kept[f"t.{STORAGE_KEY}"] == "tutorials"

    asyncio.run(run())
