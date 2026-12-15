# Requirements traced here: FR-FX-TUT-008, FR-FX-TUT-009
"""My tutorials (decision 0050): a tutorial file imported into Cauchy and Noether, refused with
its reasons, kept in the app's storage, listed, played and removed."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import flet as ft
import pytest
from tests.devices.classpad.test_classpad_lessons import do, run_of
from tests.devices.classpad.test_classpad_main import started
from tests.devices.nspire.test_splitter_drag import handheld_app

from cassim.app import my_tutorials
from cassim.app import tutorials_panel as panel
from cassim.device import lesson_file
from cassim.device.lessons import Mode
from cassim.devices.classpad import lessons as classpad_lessons
from cassim.devices.classpad.ui.app import ClassPadApp
from cassim.devices.nspire import lessons as nspire_lessons


def tutorial(device: str = "classpad", lesson_id: str = "add-two", **change: object) -> str:
    """A small tutorial file: one lesson with a guided step or two and a challenge."""
    key = "EXE" if device == "classpad" else "enter"
    lesson: dict[str, object] = {
        "id": lesson_id,
        "title": "Add two numbers",
        "category": "Getting started",
        "course": ["methods"],
        "problem": "Work out 1+1.",
        "steps": [
            {"say": "Type 1+1.", "do": [{"type": "1+1"}], "done": {"entry": "1+1"}},
            {
                "say": f"Press [{key}].",
                "do": [{"key": key}],
                "done": {"result": "2"},
                "expect": "2",
            },
        ],
        "challenge": {
            "problem": "Work out 2+2.",
            "check": "ans=4",
            "answer": [{"type": "2+2"}, {"key": key}],
        },
        **change,
    }
    return json.dumps(
        {"format": "cassim-tutorial", "version": 1, "device": device, "lessons": [lesson]}
    )


def settle(app: ClassPadApp) -> None:
    page: Any = app.page
    page.run_tasks()


def imported(app: ClassPadApp, text: str) -> None:
    """The panel's Import tutorial…, with `text` the file picked."""
    shell: Any = app.shell
    shell.picked = text
    app.tutorials.import_tutorial()
    settle(app)


def ids(app: Any) -> list[str]:
    return [lesson.id for lesson in app.tutorials.shown.lessons]


def test_an_imported_tutorial_is_kept_listed_and_played() -> None:
    store: dict[str, str] = {}
    app = started(store)
    imported(app, tutorial())
    shell: Any = app.shell
    assert shell.notices == []
    assert ids(app)[: len(classpad_lessons.LESSONS)] == [x.id for x in classpad_lessons.LESSONS]
    assert ids(app)[-1] == "mine/add-two"  # after the built-in lessons, in its own namespace
    shown = app.tutorials.shown
    assert app.tutorials.on  # the panel opens on the new lesson
    assert shown.progress.lesson == "mine/add-two"
    assert shown.feedback == "Add two numbers is now in My tutorials."
    assert lesson_file.loads(store[my_tutorials.STORAGE_KEY]).lessons[0].id == "add-two"
    lesson = shown.lessons[-1]
    assert (
        panel.option_text(lesson, finished=False)
        == "My tutorials · Getting started: Add two numbers"
    )
    # Played as a built-in lesson is: the gate, the steps, progress kept under its id
    app.tutorials.set_mode(Mode.GUIDE)
    asyncio.run(app.tutorials._start(lesson))
    run = run_of(app)
    for step in lesson.steps:
        for act in step.do:
            do(app, act)
    assert run.session.finished
    assert "mine/add-two" in shown.progress.finished
    # Kept through a reload
    again = started(store)
    assert ids(again)[-1] == "mine/add-two"
    assert "mine/add-two" in again.tutorials.shown.progress.finished


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (tutorial("nspire"), "This tutorial is for Noether, not Cauchy."),
        (
            "{oops",
            "The file is not JSON (line 1, column 2: Expecting property name enclosed in "
            "double quotes).",
        ),
        (
            tutorial(steps=[{"say": "Go.", "do": [{"kye": "EXE"}]}]),
            "Lesson 1 (add-two), step 1, act 1: unknown act 'kye' (an act is one of key, soft, "
            "menu, type, tap, fill, point).",
        ),
        (
            tutorial(steps=[{"say": "Go.", "do": [{"key": "ENTER"}]}]),
            "Lesson 1 (Add two numbers), step 1: Cauchy has no key labelled 'ENTER'",
        ),
        (
            json.loads(tutorial()) | {"version": 2},
            "This tutorial was written for a newer CASSim (format version 2); this CASSim reads "
            "version 1. Update CASSim and try again.",
        ),
    ],
    ids=["another app", "not json", "unknown act", "unknown key", "newer version"],
)
def test_a_tutorial_that_does_not_fit_is_refused_with_its_reasons(text: Any, message: str) -> None:
    """FR-FX-TUT-008: nothing is kept, and the message says why."""
    store: dict[str, str] = {}
    app = started(store)
    imported(app, text if isinstance(text, str) else json.dumps(text))
    shell: Any = app.shell
    assert shell.notices == [(my_tutorials.TITLE, message)]
    assert my_tutorials.STORAGE_KEY not in store
    assert not any(my_tutorials.is_mine(x) for x in ids(app))


def test_importing_a_lesson_again_asks_before_replacing_it() -> None:
    store: dict[str, str] = {}
    app = started(store)
    imported(app, tutorial())
    imported(app, tutorial(title="Add two numbers again"))
    shell: Any = app.shell
    assert shell.notices == [
        (
            "Replace tutorial",
            "My tutorials already has Add two numbers. Replace it with the one in this file?",
        )
    ]  # the fake shell accepts at once
    mine = [x for x in app.tutorials.shown.lessons if my_tutorials.is_mine(x.id)]
    assert [x.title for x in mine] == ["Add two numbers again"]


def test_a_built_in_lessons_id_does_not_clash_with_an_imported_one() -> None:
    app = started({})
    imported(app, tutorial(lesson_id="first-calculation"))
    assert ids(app).count("first-calculation") == 1
    assert "mine/first-calculation" in ids(app)


def test_remove_asks_then_forgets_the_lesson_and_its_progress() -> None:
    store: dict[str, str] = {}
    app = started(store)
    imported(app, tutorial())
    progress = app.tutorials.shown.progress
    progress.finished.add("mine/add-two")
    app.tutorials.remove("first-calculation")  # a built-in lesson cannot be removed
    app.tutorials.remove("mine/add-two")
    settle(app)
    shell: Any = app.shell
    assert shell.notices == [
        (
            "Remove tutorial",
            "Remove Add two numbers from My tutorials? Your progress in it goes too. The file "
            "it came from is not changed.",
        )
    ]
    assert "mine/add-two" not in ids(app)
    assert "mine/add-two" not in progress.finished
    assert progress.lesson == ""
    assert store[my_tutorials.STORAGE_KEY] == ""  # nothing kept


def menu_items(app: Any) -> dict[str, bool]:
    """The panel's ⋯ menu: each item's label and whether it can be chosen."""
    look = panel.Look(app.theme, "Cauchy", str)
    built = panel.build(app.tutorials.shown, app.tutorials.actions, look)
    found = []

    def walk(control: object) -> None:
        if isinstance(control, ft.SubmenuButton):
            found.append(control)
            return
        for name in ("content", "controls"):
            child = getattr(control, name, None)
            for item in child if isinstance(child, list) else [child] if child else []:
                walk(item)

    walk(built)
    (more,) = found
    return {item.content.value: item.on_click is not None for item in more.controls}


def test_the_more_menu_imports_and_removes_only_an_imported_tutorial() -> None:
    """SDD-15: an item that cannot be chosen is greyed, not hidden."""
    app = started({})
    app.tutorials.toggle()
    assert menu_items(app) == {"Import tutorial…": True, "Remove this tutorial": False}
    imported(app, tutorial())
    assert menu_items(app) == {"Import tutorial…": True, "Remove this tutorial": True}
    asyncio.run(app.tutorials._start(app.tutorials.shown.lessons[-1]))
    assert menu_items(app) == {"Import tutorial…": False, "Remove this tutorial": False}


def test_doc_import_file_hands_a_tutorial_to_my_tutorials() -> None:
    app = started({})
    entries = list(app.area.pairs)
    shell: Any = app.shell
    shell.picked = tutorial()
    asyncio.run(app._import_file())
    settle(app)
    assert "mine/add-two" in ids(app)
    assert app.area.pairs == entries  # the open document is as it was


# ---- Noether --------------------------------------------------------------------------------


def noether(monkeypatch: pytest.MonkeyPatch, picked: str) -> tuple[Any, dict[str, str], list]:
    app, _ = handheld_app(1200, 800)
    store: dict[str, str] = {}
    notices: list[tuple[str, str]] = []

    async def pick_file(extensions: object, title: str = "") -> str:
        return picked

    async def read(key: str) -> str | None:
        return store.get(key)

    monkeypatch.setattr(app.shell, "pick_file", pick_file)
    monkeypatch.setattr(app.shell, "read", read)
    monkeypatch.setattr(app.shell, "write", store.__setitem__)
    monkeypatch.setattr(app.shell, "notice", lambda title, text: notices.append((title, text)))
    return app, store, notices


def test_noether_imports_from_the_panel_and_from_doc_import(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app, store, notices = noether(monkeypatch, tutorial("nspire"))
    app.tutorials.import_tutorial()
    app.page.run_queued()
    assert notices == []
    assert ids(app)[-1] == "mine/add-two"
    assert len(ids(app)) == len(nspire_lessons.LESSONS) + 1
    assert my_tutorials.STORAGE_KEY in store
    other, _, _ = noether(monkeypatch, tutorial("nspire", "add-again"))
    before = other.state.document
    asyncio.run(other.import_file())  # Doc > Import file…
    assert ids(other)[-1] == "mine/add-again"
    assert other.state.document is before  # the open document is as it was


def test_noether_refuses_a_cauchy_tutorial_by_name(monkeypatch: pytest.MonkeyPatch) -> None:
    app, store, notices = noether(monkeypatch, tutorial("classpad"))
    asyncio.run(app.import_file())
    assert notices == [(my_tutorials.TITLE, "This tutorial is for Cauchy, not Noether.")]
    assert store == {}


def many(prefix: str, count: int) -> str:
    """A tutorial file of `count` copies of the small lesson, with ids prefix0, prefix1, ..."""
    one = json.loads(tutorial())["lessons"][0]
    lessons = [{**one, "id": f"{prefix}{n}", "title": f"Lesson {prefix}{n}"} for n in range(count)]
    return json.dumps(
        {"format": "cassim-tutorial", "version": 1, "device": "classpad", "lessons": lessons}
    )


def test_my_tutorials_holds_no_more_than_one_file_can() -> None:
    """Batch review: 30 lessons, then 30 more, would not read back as one file: the second
    import is refused with a reason, and the first 30 stay, after a reload too."""
    store: dict[str, str] = {}
    app = started(store)
    imported(app, many("a", 30))
    imported(app, many("b", 30))
    shell: Any = app.shell
    assert "up to 50 lessons" in shell.notices[-1][1]
    assert len(app.tutorials.mine.kept) == 30
    again = started(store)
    assert len(again.tutorials.mine.kept) == 30


def test_unreadable_kept_tutorials_are_never_saved_over() -> None:
    """Batch review: kept text that no longer reads stays in storage as it was."""
    store = {my_tutorials.STORAGE_KEY: "not a tutorial file"}
    app = started(store)
    imported(app, tutorial())
    shell: Any = app.shell
    assert "could not be read" in shell.notices[-1][1]
    assert store[my_tutorials.STORAGE_KEY] == "not a tutorial file"


# ---- topics (Simon, 2026-12-16) -----------------------------------------------------------------


def test_cauchy_filters_by_topic_imported_lessons_too_and_remembers_the_topic() -> None:
    """The topic choice narrows the list, an imported lesson's topic with it, and the topic
    chosen is kept in the app's own storage with the rest of the progress."""
    store: dict[str, str] = {}
    app = started(store)
    imported(app, tutorial())  # an older file: a category, no topic
    imported(app, tutorial(lesson_id="area", title="My area", topic="Calculus"))
    shown = app.tutorials.shown
    app.tutorials.pick("solve-an-equation")
    app.tutorials.set_topic("Calculus")
    listed = [lesson.id for lesson in panel.listed(shown)]
    assert listed[-1] == "mine/area"
    assert all(lesson.topic == "Calculus" for lesson in panel.listed(shown))
    assert shown.progress.lesson == listed[0]  # Solve an equation is not calculus
    app.tutorials.set_topic("Getting started")  # the older file's category, read as a topic
    assert "mine/add-two" in [lesson.id for lesson in panel.listed(shown)]
    again = started(store)
    assert again.tutorials.shown.progress.topic == "Getting started"
    assert len(panel.listed(again.tutorials.shown)) == 7  # six built in, one imported


def test_noether_filters_by_topic_and_an_import_shows_its_lesson(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app, store, _ = noether(monkeypatch, tutorial("nspire", topic="Finance"))
    app.show_dialog("panel:tutorials")
    app.tutorials.set_topic("Statistics")
    shown = app.tutorials.shown
    assert {lesson.topic for lesson in panel.listed(shown)} == {"Statistics"}
    assert json.loads(store["tutorials"])["topic"] == "Statistics"
    app.tutorials.import_tutorial()  # a Finance lesson: the list goes back to All topics
    app.page.run_queued()
    assert (shown.progress.topic, shown.progress.lesson) == ("", "mine/add-two")
    app.tutorials.set_topic("Finance")
    assert panel.listed(shown)[-1].id == "mine/add-two"
