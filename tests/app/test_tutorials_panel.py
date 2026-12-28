# Requirements traced here: FR-TUT-001, FR-TUT-003, FR-TUT-004, FR-TUT-005
"""The shared Tutorials panel (SDD-17 section 3): what it shows for a session, and what its
buttons ask for."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from dataclasses import replace
from types import SimpleNamespace
from typing import Any

import flet as ft

from cassim.app import tutorials_panel as panel
from cassim.app.theme import DARK, THEMES
from cassim.device import lessons as L
from cassim.device.lessons import Key, Mode, Session, Step, Type
from cassim.devices.classpad import lessons as classpad_lessons
from cassim.devices.nspire import lessons as nspire_lessons


class Calc:
    line = ""
    answer: str | None = None

    def entry(self) -> str:
        return self.line

    def same_entry(self, got: str, wanted: str) -> bool:
        return L.same_entry(got, wanted)

    def after_cursor(self) -> str:
        return ""

    def typed_so_far(self, got: str, wanted: str, after: str) -> int | None:
        return L.typed_so_far(got, wanted, after)

    def result(self) -> str | None:
        return self.answer

    def same_value(self, got: str, expected: str) -> bool:
        return got == expected

    def holds(self, check: str) -> bool:
        return False

    def harmless(self, act: L.Act) -> bool:
        return False

    def types(self, act: L.Act) -> bool:
        return isinstance(act, Type)


def lesson(ident: str, title: str) -> L.Lesson:
    return L.Lesson(
        ident,
        title,
        "Getting started",
        ("methods",),
        "Work out 1 + 2.",
        L.Start(),
        (
            Step("Type the sum.", (Type("1+2"),), L.Entry("1+2"), why="It is the entry."),
            Step("Press enter.", (Key("enter"),), L.Result("3"), expect="3"),
        ),
        L.Challenge("Work out 2 + 5.", "seven"),
    )


LESSONS = (lesson("first", "A first calculation"), lesson("second", "Fix a mistake"))


def texts(control: object) -> list[str]:
    found = []
    if isinstance(control, ft.Text):  # words with keycaps are spans, read as their words
        value = control.value or control.semantics_label
        found.extend([value] if value else [])
    for name in ("content", "controls"):
        child = getattr(control, name, None)
        for item in child if isinstance(child, list) else [child] if child is not None else []:
            found.extend(texts(item))
    return found


def buttons(control: object) -> dict[str, Any]:
    """Each button by its label: the tap handler, or None for one that cannot be pressed."""
    found: dict[str, Any] = {}
    if isinstance(control, ft.Semantics) and control.button:
        inner = control.content
        found[str(control.label)] = inner.on_tap if isinstance(inner, ft.GestureDetector) else None
    for name in ("content", "controls"):
        child = getattr(control, name, None)
        for item in child if isinstance(child, list) else [child] if child is not None else []:
            found.update(buttons(item))
    return found


def built_actions(calls: list[object] | None = None) -> panel.Actions:
    log = calls if calls is not None else []

    def said(name: str) -> Any:
        return lambda *args: log.append((name, *args))

    return panel.Actions(
        pick=said("pick"),
        mode=said("mode"),
        speed=said("speed"),
        start=lambda: log.append("start"),
        stop=lambda: log.append("stop"),
        back=lambda: log.append("back"),
        restart=lambda: log.append("restart"),
        check=lambda: log.append("check"),
        go_on=lambda: log.append("go on"),
        close=lambda: log.append("close"),
    )


def built(shown: panel.Shown, calls: list[object] | None = None) -> ft.Control:
    actions = built_actions(calls)
    look = panel.Look(
        DARK,
        "Cauchy",
        lambda target: target.char or str(getattr(target.act, "name", target.act)),
    )
    return panel.build(shown, actions, look)


def test_before_a_lesson_it_offers_the_lessons_the_modes_and_a_start() -> None:
    calls: list[object] = []
    shown = panel.Shown(LESSONS, L.Progress(finished={"second"}))
    view = built(shown, calls)
    said = texts(view)
    assert said[:2] == ["Tutorials", "1 of 2 done"]
    assert said[2:5] == ["Guide me", "Show me", "Test me"]
    assert "Work out 1 + 2." in said
    assert "Start lesson" in said
    picker = next(c for c in view.controls if isinstance(c, ft.Dropdown))  # ty: ignore[missing-attribute]
    assert [option.text for option in picker.options] == [
        "Getting started: A first calculation",
        "✓ Getting started: Fix a mistake",
    ]
    found = buttons(view)
    found["Show me"](None)
    found["Start lesson"](None)
    found["Hide the tutorials"](None)
    assert calls == [("mode", Mode.SHOW), "start", "close"]


def test_show_me_has_its_speeds_and_test_me_its_own_start() -> None:
    view = built(panel.Shown(LESSONS, L.Progress(mode=Mode.SHOW, speed=1.5)))
    assert {"Speed", "0.5×", "1×", "1.5×", "2×", "Play lesson"} <= set(texts(view))
    assert "Start test" in texts(built(panel.Shown(LESSONS, L.Progress(mode=Mode.TEST))))


def test_a_step_shows_what_to_do_why_what_is_next_and_the_expected_screen() -> None:
    """FR-TUT-004, for the CAS devices."""
    calc = Calc()
    session = Session(LESSONS[0], calc)
    shown = panel.Shown(LESSONS, L.Progress(lesson="first"), session)
    said = texts(built(shown))
    assert said[5:10] == ["Step 1 of 2", "Type the sum.", "It is the entry.", "Next", "1"]
    found = buttons(built(shown))
    assert found["Show me"] is None  # the mode is fixed in a lesson
    assert found["Test me"] is None
    calc.line = "1+2"
    session.settled()
    said = texts(built(shown))
    # What is next stays under the words, which scroll above it (the expected screen too)
    assert said[5:11] == [
        "Step 2 of 2",
        "Press enter.",
        "The screen should then show",
        "3",
        "Next",
        "enter",
    ]
    session.allow(Key("9"))
    assert "Press enter." in texts(built(shown))[11:]  # the hint, under Next, its key a cap
    calls: list[object] = []
    found = buttons(built(shown, calls))
    for label in ("Back", "Restart", "End"):
        found[label](None)
    assert calls == ["back", "restart", "stop"]


def test_a_wait_a_different_answer_and_the_end_are_said() -> None:
    calc = Calc()
    calc.line = "1+2"
    session = Session(LESSONS[0], calc)
    session.settled()
    session.acted(Key("enter"), session.allow(Key("enter")))
    shown = panel.Shown(LESSONS, L.Progress(lesson="first"), session)
    assert "Calculating…" in texts(built(shown))
    calc.answer = "4"
    session.settled()
    calls: list[object] = []
    view = built(shown, calls)
    assert "CASSim gave a different answer here." in texts(view)
    buttons(view)["Go on"](None)
    assert calls == ["go on"]
    session.go_on()
    assert "Lesson complete" in texts(built(shown))


def test_test_me_shows_the_problem_and_feedback() -> None:
    """FR-TUT-005: no steps and nothing highlighted, a problem and a check."""
    session = Session(LESSONS[0], Calc(), Mode.TEST)
    shown = panel.Shown(LESSONS, L.Progress(lesson="first", mode=Mode.TEST), session)
    shown.feedback = "Not yet: the answer should be 7."
    calls: list[object] = []
    view = built(shown, calls)
    said = texts(view)
    assert "Work out 2 + 5." in said
    assert "Step 1 of 2" not in said
    assert said[-3:] == ["Not yet: the answer should be 7.", "Check my answer", "End test"]
    found = buttons(view)
    found["Check my answer"](None)
    found["End test"](None)
    assert calls == ["check", "stop"]


def test_a_device_with_no_lessons_says_so() -> None:
    said = texts(built(panel.Shown((), L.Progress())))
    assert said == ["Tutorials", "0 of 0 done", "There are no tutorials for Cauchy yet."]


def test_key_names_in_a_lessons_words_are_keycaps() -> None:
    """Simon, 2026-12-05: keys stand out in the words ("[ctrl] then [esc]"), drawn on a key's
    face from the theme, so they read in Dark, Light and High contrast alike."""
    for theme in THEMES.values():
        drawn = panel.words("A wrong key? [ctrl] then [esc] undoes it.", theme)
        assert drawn.semantics_label == "A wrong key? ctrl then esc undoes it."
        caps = [(span.text or "", span.style) for span in drawn.spans or [] if span.style]
        assert [text.strip(chr(0xA0)) for text, _ in caps] == ["ctrl", "esc"]
        fill, ink = theme.key_styles["nav"]
        assert {(style.bgcolor, style.color) for _, style in caps} == {(fill, ink)}
        assert all(style.weight == ft.FontWeight.BOLD for _, style in caps)
        assert fill not in {theme.home_card, theme.background}  # it shows on the panel
    assert panel.words("No keys.", DARK).value == "No keys."


def test_keycaps_on_neighbouring_lines_and_side_by_side_never_touch() -> None:
    """Simon, 2026-12-05: in Fix a mistake the [▲] of one line and the [enter] of the next
    almost merged. A line with keycaps is taller than a cap's face, by a ratio of the text's
    size, so the gap holds in every theme and at any text scale; two caps with nothing
    between them get a thin space."""
    for theme in THEMES.values():
        for size in (11, 13, 14, 20):
            drawn = panel.words("The first [▲] picks it; [enter] copies it.", theme, size=size)
            assert drawn.style is not None
            assert drawn.style.height == panel.KEYCAP_LINE
            caps = [span.style for span in drawn.spans or [] if span.style]
            assert caps
            assert all(style.height == 1.0 for style in caps)  # the face: one line of text
            gap = (panel.KEYCAP_LINE - 1.0) * size  # px between the faces of two lines
            assert gap >= 0.5 * size
    side = panel.words("Press [ctrl][enter].", DARK)
    texts_ = [span.text for span in side.spans or []]
    assert texts_[1:4] == [
        chr(0xA0) + "ctrl" + chr(0xA0),
        chr(0x2009),
        chr(0xA0) + "enter" + chr(0xA0),
    ]
    assert side.spans is not None
    assert side.spans[2].style is None  # the gap is not a key's face
    assert panel.words(r"Type \[1,2\]", DARK).value == "Type [1,2]"


def test_every_lessons_words_mark_their_keys_cleanly() -> None:
    """Every square bracket in a lesson's words opens or closes a key's name, and each name is
    short, as a key's is."""
    for lesson in (*nspire_lessons.LESSONS, *classpad_lessons.LESSONS):
        said = [lesson.problem, lesson.challenge.problem, lesson.challenge.hint]
        said += [part for step in lesson.steps for part in (step.say, step.why)]
        for words in said:
            assert not {"[", "]"} & set(L.unmarked(words)), (lesson.id, words)
            for run in L.marked(words):
                assert not run.key or 0 < len(run.text) <= 8, (lesson.id, run.text)
    keyed = [
        step.say
        for lesson in nspire_lessons.LESSONS
        for step in lesson.steps
        if any(run.key for run in L.marked(step.say))
    ]
    assert len(keyed) > 20  # the lessons do mark their keys


def test_an_expected_screen_is_drawn_by_the_device_when_it_is_maths() -> None:
    """The expected result is drawn as the device's history draws it; a status line or a
    message stays as words."""
    asked: list[str] = []

    def expected(text: str) -> ft.Control | None:
        asked.append(text)
        return ft.Text(f"drawn {text}")

    assert panel.drawn_as_maths("1/2")
    assert panel.drawn_as_maths("x=-2 or x=3")
    assert panel.drawn_as_maths("{x=-1-2·ⅈ,x=-1+2·ⅈ}")
    assert not panel.drawn_as_maths("RAD AUTO REAL")
    assert not panel.drawn_as_maths("No Solution")
    assert not panel.drawn_as_maths("xc=1   yc=-4")
    calc = Calc()
    calc.line = "1+2"
    session = Session(LESSONS[0], calc)
    session.settled()
    shown = panel.Shown(LESSONS, L.Progress(lesson="first"), session)
    look = panel.Look(DARK, "Cauchy", lambda target: "enter", expected=expected)
    view = panel.build(shown, built_actions(), look)
    assert asked == ["3"]
    assert "drawn 3" in texts(view)


def test_the_buttons_stay_at_the_foot_while_the_words_scroll() -> None:
    """The words are in a column that scrolls; what is next and the buttons are the last rows,
    outside it."""
    calc = Calc()
    session = Session(LESSONS[0], calc)
    shown = panel.Shown(LESSONS, L.Progress(lesson="first"), session)
    view = built(shown)
    assert isinstance(view, ft.Column)
    middle, after, foot = view.controls[-3], view.controls[-2], view.controls[-1]
    assert after.data == "next"
    assert isinstance(middle, ft.Column)
    assert middle.scroll == ft.ScrollMode.AUTO
    assert middle.expand
    assert list(buttons(foot)) == ["Back", "Restart", "End"]


def test_the_frame_keeps_its_size_within_the_room() -> None:
    resized: list[str] = []
    frame = panel.Frame(on_resized=lambda: resized.append("laid out"))
    frame.place(beside=True, width=500, height=700)
    assert (frame.width, frame.height) == (panel.WIDTH, 700)  # the column's full height
    frame.chosen_width, frame.chosen_height = 900, 300
    assert (frame.width, frame.height) == (500, 300)  # no wider than the room
    frame.chosen_width, frame.chosen_height = 10, 10
    assert (frame.width, frame.height) == (panel.MIN_WIDTH, panel.MIN_HEIGHT)
    frame.place(beside=False, width=380, height=700, cover=300)
    assert (frame.width, frame.height) == (380, 300)  # over the device: its screen
    frame.fill(ft.Text("lesson"), DARK)
    assert (frame.box.width, frame.box.height) == (380, 300)
    assert isinstance(frame.box.content, ft.Stack)
    assert frame.box.content.controls[-1] is frame.grip  # the grip in the corner
    assert frame.grip.on_pan_start is not None
    assert frame.grip.on_pan_update is not None
    assert frame.grip.on_pan_end is not None
    frame.resize_by(0, 40)
    assert frame.box.height == 340
    frame.on_resized()
    assert resized == ["laid out"]
    frame.place(beside=False, width=900, height=700, cover=100)
    assert (frame.width, frame.height) == (panel.OVER_WIDTH, 340)  # the height chosen stays
    frame.chosen_over = None
    assert frame.height == panel.MIN_OVER  # a short screen: the least height


def pan(frame: panel.Frame, path: Sequence[tuple[float, float]]) -> None:
    """A drag of the grip through `path` as Flet reports it: positions, and a `global_delta`
    that counts from the start of the drag (Flet's pan, as `call_window` found)."""
    x0, y0 = path[0]
    start: Any = frame.grip.on_pan_start
    update: Any = frame.grip.on_pan_update
    start(
        ft.DragStartEvent(
            name="pan_start", control=frame.grip, kind=ft.PointerDeviceType.MOUSE,
            local_position=ft.Offset(0, 0), global_position=ft.Offset(x0, y0),
        )
    )  # fmt: skip
    for x, y in path[1:]:
        update(
            ft.DragUpdateEvent(
                name="pan_update", control=frame.grip,
                local_position=ft.Offset(0, 0), global_position=ft.Offset(x, y),
                global_delta=ft.Offset(x - x0, y - y0), local_delta=ft.Offset(x - x0, y - y0),
            )
        )  # fmt: skip


def test_the_grip_follows_the_pointer_one_to_one() -> None:
    """Simon, 2026-12-05: the box grew about ten times faster than the mouse or a finger moved.
    Its size now comes from where the pointer is against where the drag started, however
    many updates come between, so the edge stays under the pointer."""
    frame = panel.Frame(on_resized=lambda: None)
    frame.place(beside=True, width=900, height=700)
    frame.fill(ft.Text("lesson"), DARK)
    width, height = frame.width, frame.height - 300
    frame.chosen_height = height
    steps = [(1000 + 3 * i, 500 + 2 * i) for i in range(21)]  # 60 px right, 40 px down
    pan(frame, steps)
    # Beside the device the two are centred together: the box grows at both sides, so its
    # width changes by twice the move for its right edge to follow the pointer
    assert frame.box.width == width + 2 * 60
    assert frame.box.height == height + 40  # its top stays: the bottom edge follows 1:1
    pan(frame, [(1000, 500), (990, 480), (1000, 500)])  # there and back: no drift
    assert (frame.box.width, frame.box.height) == (width + 120, height + 40)
    assert panel.resized(100, 10) == 110
    assert panel.resized(100, 10, centred=True) == 120
    over = panel.Frame(on_resized=lambda: None)
    over.place(beside=False, width=400, height=800, cover=300)
    pan(over, [(380, 290), *((380, 290 + i) for i in range(1, 51))])
    assert over.height == 350  # over the device: the height only, 1:1


def test_over_the_device_the_box_slides_out_to_a_tab_with_the_step() -> None:
    """FR-TUT-007, SDD-17 section 3.3 (Simon, 2026-12-05): on a phone the device keeps its full
    fit and the lesson slides in from the right over its screen; tucked away, a tab at the right
    edge shows the step and what to press next, and a tap brings the box back. A menu or dialog
    on the screen sends the box aside until it closes."""
    calc = Calc()
    session = Session(LESSONS[0], calc)
    shown = panel.Shown(LESSONS, L.Progress(lesson="first"), session)
    look = panel.Look(DARK, "Noether", lambda target: "enter", compact=True)
    frame = panel.Frame(on_resized=lambda: None)
    frame.place(beside=False, width=400, height=800, cover=320)
    frame.visible = True
    calls: list[object] = []
    actions = built_actions(calls)
    tucked = replace(actions, tuck=lambda: frame.reveal(False))
    frame.fill(panel.build(shown, tucked, look), DARK, panel.strip(shown, look))
    layer = frame.layered(ft.Text("device"))
    assert isinstance(layer, ft.Stack)
    assert layer.controls[1:] == [frame.box, frame.tab]
    assert (frame.box.right, frame.box.top) == (0, 0)  # at the right edge, over the screen
    assert frame.box.offset == ft.Offset(0, 0)
    assert not frame.tab.visible
    assert frame.tab.top is not None
    assert frame.tab.top + panel.TOUCH_TARGET <= 320  # the tab sits on the screen, not a key
    buttons(frame.box)["Show the calculator's screen"](None)
    assert not frame.revealed
    assert frame.box.offset is not None
    assert frame.box.offset.x > 1  # slid out past the right edge
    assert frame.tab.visible
    said = texts(frame.tab)
    assert said[:3] == ["1/2", "Next", "enter"]
    buttons(frame.tab)["Show the lesson"](None)
    assert frame.revealed
    assert not frame.tab.visible
    frame.screen_busy(True)  # a menu opens on the screen: the box goes aside
    assert not frame.revealed
    frame.screen_busy(True)
    frame.screen_busy(False)  # and comes back when it closes
    assert frame.revealed
    frame.reveal(False)
    frame.screen_busy(True)
    frame.screen_busy(False)  # the student had tucked it away: it stays away
    assert not frame.revealed
    frame.visible = False
    assert not frame.tab.visible  # Tutorials off: no tab either
    frame.visible = True
    assert frame.revealed  # on again: the lesson in view


def test_beside_the_device_the_box_never_slides_and_the_tab_says_tutorials() -> None:
    look = panel.Look(DARK, "Nspire", lambda target: "enter", compact=True)
    beside = panel.Frame(on_resized=lambda: None)
    beside.place(beside=True, width=500, height=700)
    beside.screen_busy(True)
    assert beside.shown  # beside the device it never moves
    beside.fill(ft.Text("lesson"), DARK)
    assert (beside.box.right, beside.box.top) == (None, None)
    no_lesson = panel.strip(panel.Shown(LESSONS, L.Progress()), look)
    assert texts(ft.Row(no_lesson)) == ["Tutorials"]


def test_over_the_device_only_the_title_stays_put() -> None:
    """A short box over the device (a phone): the choices scroll with the words, and in a
    lesson the locked choices give way to the lesson's name, so its step shows."""
    calc = Calc()
    session = Session(LESSONS[0], calc)
    look = panel.Look(DARK, "ClassPad", lambda target: "1", compact=True)
    shown = panel.Shown(LESSONS, L.Progress(lesson="first"), session)
    view = panel.build(shown, built_actions(), look)
    assert isinstance(view, ft.Column)
    assert len(view.controls) == 3  # the title, the scrolling words, Next with the buttons
    said = texts(view.controls[1])
    assert said[:3] == ["Getting started: A first calculation", "Step 1 of 2", "Type the sum."]
    assert "Guide me" not in texts(view)
    before = panel.build(panel.Shown(LESSONS, L.Progress()), built_actions(), look)
    assert isinstance(before, ft.Column)
    assert "Guide me" in texts(before.controls[1])  # before a lesson they scroll with it


def test_the_tab_stays_in_the_room_and_clear_of_a_dialogs_buttons() -> None:
    """Simon, 2026-12-05: on a very narrow or short window the tucked tab fell below the screen;
    and with a dialog open (the lesson stepped aside) the tab covered its Cancel button. The tab
    keeps inside the room, and while a menu or dialog is on the screen it goes to the screen's
    top, away from the buttons at a dialog's foot."""
    frame = panel.Frame(on_resized=lambda: None)
    frame.inset = (20.0, 4.0)
    frame.place(beside=False, width=320, height=200, cover=900)  # a screen taller than the room
    frame.visible = True
    frame.reveal(False)
    frame.fill(ft.Text("lesson"), DARK)
    assert frame.tab.top is not None
    assert frame.tab.top + panel.TOUCH_TARGET <= 20 + 200
    frame.place(beside=False, width=320, height=600, cover=240)
    frame.fill(ft.Text("lesson"), DARK)
    assert frame.tab.top == 20 + 240 - panel.TOUCH_TARGET - 6  # at the screen's foot
    frame.screen_busy(busy=True)  # a dialog opened
    frame.fill(ft.Text("lesson"), DARK)
    assert frame.tab.top == 20  # at the screen's top
    frame.screen_busy(busy=False)
    frame.fill(ft.Text("lesson"), DARK)
    assert frame.tab.top == 20 + 240 - panel.TOUCH_TARGET - 6


def test_the_tab_moves_only_for_a_dialog_or_a_list_that_reaches_it() -> None:
    """Simon, 2026-12-17: at a lesson's trig step the tucked tab jumped from the screen's foot
    to its top, though the trig key's list (and the template palette) stop well above it. A
    dialog still sends it up (its buttons are at its foot); a list or palette does only when
    its foot comes down to the tab."""
    frame = panel.Frame(on_resized=lambda: None)
    frame.inset = (20.0, 4.0)
    frame.place(beside=False, width=320, height=600, cover=500)
    frame.visible = True
    frame.reveal(False)
    frame.fill(ft.Text("lesson"), DARK)
    foot = 20 + 500 - panel.TOUCH_TARGET - 6
    assert frame.tab.top == foot
    frame.screen_busy(True)  # a dialog: no room is said, so the tab goes up
    assert frame.tab.top == 20
    frame.screen_busy(False)
    frame.screen_busy(True, clear=300)  # the trig list, or the template palette: short
    frame.fill(ft.Text("lesson"), DARK)
    assert frame.tab.top == foot
    frame.screen_busy(True, clear=panel.TOUCH_TARGET + 6)  # its foot just meets the tab's top
    assert frame.tab.top == foot
    frame.screen_busy(True, clear=20)  # a tall list, down past the tab's top
    assert frame.tab.top == 20
    frame.screen_busy(False)
    assert frame.tab.top == foot


# ---- the topic choice (Simon, 2026-12-16: by topic, never by course) ----------------------------

TOPICAL = (
    replace(lesson("first", "A first calculation"), topic="Getting started"),
    replace(lesson("solve", "Solve an equation"), topic="Algebra"),
    replace(lesson("expand", "Expand and factorise"), topic="Algebra"),
    replace(lesson("mean", "The mean of a list"), topic="Statistics"),
    replace(lesson("mine/area", "My area lesson"), topic="Calculus"),  # an imported lesson
)


def dropdowns(control: object) -> list[ft.Dropdown]:
    found = [control] if isinstance(control, ft.Dropdown) else []
    for name in ("content", "controls"):
        child = getattr(control, name, None)
        for item in child if isinstance(child, list) else [child] if child is not None else []:
            found.extend(dropdowns(item))
    return found


def topical_view(shown: panel.Shown, calls: list[object]) -> ft.Control:
    actions = replace(built_actions(calls), topic=lambda topic: calls.append(("topic", topic)))
    look = panel.Look(DARK, "Noether", lambda target: str(target.act))
    return panel.build(shown, actions, look)


def test_the_topic_choice_lists_all_topics_then_the_topics_with_lessons() -> None:
    """The topic choice sits above the lesson picker: All topics, then only the topics that
    have lessons here (an imported lesson's too), in the fixed order. A course is never offered."""
    calls: list[object] = []
    view = topical_view(panel.Shown(TOPICAL, L.Progress()), calls)
    topic, picker = dropdowns(view)
    assert topic.value == L.ALL_TOPICS
    assert [o.text for o in topic.options] == [
        "All topics",
        "Getting started",
        "Algebra",
        "Calculus",
        "Statistics",
    ]
    assert not {"Methods", "Specialist", "General"} & {o.text for o in topic.options}
    assert len(picker.options) == len(TOPICAL)  # All topics: every lesson
    chosen: Any = topic.on_select
    chosen(ft.Event("select", topic))
    assert calls[-1] == ("topic", "")
    topic.value = "Algebra"
    chosen(ft.Event("select", topic))
    assert calls[-1] == ("topic", "Algebra")


def test_a_topic_narrows_the_lessons_and_keeps_the_lesson_when_it_can() -> None:
    shown = panel.Shown(TOPICAL, L.Progress(lesson="expand"))
    panel.choose_topic(shown, "Algebra")  # the open lesson is in the topic: it stays
    assert (shown.progress.topic, shown.progress.lesson) == ("Algebra", "expand")
    view = topical_view(shown, [])
    topic, picker = dropdowns(view)
    assert topic.value == "Algebra"
    assert [o.text for o in picker.options] == [
        "Algebra: Solve an equation",
        "Algebra: Expand and factorise",
    ]
    assert picker.value == "expand"
    assert "0 of 2 done" in texts(view)  # the topic's lessons
    panel.choose_topic(shown, "Statistics")  # not in it: the topic's first lesson
    assert (shown.progress.topic, shown.progress.lesson) == ("Statistics", "mean")
    panel.choose_topic(shown, "")
    assert (shown.progress.topic, shown.progress.lesson) == ("", "mean")
    panel.choose_topic(shown, "Finance")  # no lessons here: All topics
    assert shown.progress.topic == ""
    assert len(panel.listed(shown)) == len(TOPICAL)


def test_imported_lessons_are_filtered_and_shown_with_their_topic() -> None:
    shown = panel.Shown(TOPICAL, L.Progress())
    panel.choose_topic(shown, "Calculus")
    assert [x.id for x in panel.listed(shown)] == ["mine/area"]
    mine = panel.listed(shown)[0]
    assert panel.option_text(mine, finished=True) == "✓ My tutorials · Calculus: My area lesson"
    # A lesson just imported is picked; a topic that hides it goes back to All topics
    panel.choose_topic(shown, "Algebra")
    panel.show_lesson(shown, "mine/area")
    assert (shown.progress.topic, shown.progress.lesson) == ("", "mine/area")
    assert panel.lesson_shown(shown) == mine
    panel.choose_topic(shown, "Calculus")
    panel.show_lesson(shown, "mine/area")  # in the topic: it stays
    assert shown.progress.topic == "Calculus"


def test_the_topic_choice_is_locked_in_a_lesson_and_absent_with_one_topic() -> None:
    session = Session(TOPICAL[1], Calc())
    view = topical_view(panel.Shown(TOPICAL, L.Progress(lesson="solve"), session), [])
    assert all(d.disabled for d in dropdowns(view))
    one = topical_view(panel.Shown(LESSONS, L.Progress()), [])
    assert len(dropdowns(one)) == 1  # every lesson Getting started: no choice to make
    no_action = panel.Shown(TOPICAL, L.Progress())
    assert panel.topic_picker(no_action, built_actions(), DARK, 300) is None  # not offered


def test_over_the_device_the_topic_choice_scrolls_with_the_lesson_picker() -> None:
    """Handheld and phone: the box is short; both choices scroll with the words."""
    actions = replace(built_actions(), topic=lambda topic: None)
    look = panel.Look(DARK, "Noether", lambda target: str(target.act), compact=True)
    view = panel.build(panel.Shown(TOPICAL, L.Progress()), actions, look)
    assert isinstance(view, ft.Column)
    assert dropdowns(view.controls[0]) == []  # the title row
    assert len(dropdowns(view.controls[1])) == 2  # the scrolling body


# ---- the box tucks itself away at a key, over the device (Simon, 2026-12-16) -------------------


def over_frame(
    session: Session | None, *, beside: bool = False
) -> tuple[panel.Frame, panel.Shown, panel.Look]:
    """A frame over (or beside) the device, Tutorials on, the box in view, `session` open."""
    shown = panel.Shown(LESSONS, L.Progress(lesson="first"), session)
    look = panel.Look(DARK, "Noether", lambda target: target.char or "enter", compact=not beside)
    frame = panel.Frame(on_resized=lambda: None)
    frame.place(beside=beside, width=400, height=800, cover=320)
    frame.visible = True
    refill(frame, shown, look)
    return frame, shown, look


def refill(frame: panel.Frame, shown: panel.Shown, look: panel.Look) -> None:
    """What a device does at each drawing."""
    frame.follow(shown.session)
    frame.fill(panel.build(shown, built_actions(), look), DARK, panel.strip(shown, look))


def test_a_key_in_a_lesson_tucks_the_box_over_the_device_and_only_the_tab_brings_it_back() -> None:
    """FR-TUT-001, SDD-17 section 3.3: on a phone the box covers the screen, so a key the
    student presses during a lesson slides it out to its tab; it never comes back by itself
    (a menu closing leaves it away), only when the student taps the tab."""
    frame, shown, look = over_frame(Session(LESSONS[0], Calc()))
    assert frame.revealed
    frame.pressed()
    assert not frame.revealed
    assert frame.tab.visible
    assert frame.box.offset is not None
    assert frame.box.offset.x > 1
    frame.screen_busy(True)
    frame.screen_busy(False)  # the menu the key opened closes: the box stays away
    refill(frame, shown, look)
    assert not frame.revealed
    assert texts(frame.tab)[:3] == ["1/2", "Next", "1"]  # the step goes on as before
    buttons(frame.tab)["Show the lesson"](None)
    assert frame.revealed
    assert not frame.tab.visible
    frame.screen_busy(True)  # a menu opened in a lesson: aside, and it stays aside
    frame.screen_busy(False)
    assert not frame.revealed


def test_a_key_with_no_lesson_open_tucks_the_box_too() -> None:
    """FR-TUT-001, SDD-17 section 3.3 (Simon, 2026-12-28): the list of lessons hid what was
    typed. In a lesson the gate decides (`pressed`), so `key` leaves the box alone."""
    idle, _, _ = over_frame(None)
    idle.key()
    assert not idle.revealed
    assert idle.tab.visible
    open_lesson, _, _ = over_frame(Session(LESSONS[0], Calc()))
    open_lesson.key()
    assert open_lesson.revealed


def test_beside_the_device_or_with_no_lesson_a_key_moves_nothing() -> None:
    beside, _, _ = over_frame(Session(LESSONS[0], Calc()), beside=True)
    beside.pressed()
    assert beside.shown
    assert not beside.tab.visible
    idle, _, _ = over_frame(None)  # Tutorials on over the device, no lesson started
    idle.pressed()
    assert idle.revealed
    beside.key()
    assert beside.shown
    idle.screen_busy(True)  # with no lesson a menu still sends it aside until it closes
    idle.screen_busy(False)
    assert idle.revealed


def test_the_tucked_tab_says_when_a_step_and_the_lesson_are_done_with_one_pulse() -> None:
    """The student cannot see the box: the tab says a step is done and the next is waiting,
    pulsing once, and goes back to the step and its key when the student presses on."""
    calc = Calc()
    session = Session(LESSONS[0], calc)
    frame, shown, look = over_frame(session)
    frame.pressed()  # the last character of step 1
    calc.line = "1+2"
    session.settled()
    refill(frame, shown, look)
    assert session.step == 1
    assert texts(frame.tab) == ["Step 1 done · tap for step 2"]
    assert frame.pulses == 1
    refill(frame, shown, look)
    assert frame.pulses == 1  # once, not at every drawing
    frame.pressed()  # on with step 2 without looking
    refill(frame, shown, look)
    assert texts(frame.tab)[:3] == ["2/2", "Next", "enter"]
    calc.answer = "3"
    session.acted(Key("enter"), session.allow(Key("enter")))
    refill(frame, shown, look)
    assert session.finished
    assert texts(frame.tab) == ["Lesson done · tap to see"]
    assert frame.pulses == 2
    buttons(frame.tab)["Show the lesson"](None)
    refill(frame, shown, look)
    assert frame.revealed
    assert "Lesson complete" in texts(frame.box)


def test_a_tab_notice_fits_a_phone_and_each_lesson_starts_with_none() -> None:
    """Sentence case and short: the tab is on a 360 dp wide phone, beside nothing else."""
    long = replace(LESSONS[0], steps=LESSONS[0].steps * 7)  # 14 steps
    session = Session(long, Calc())
    session.step = 11
    frame, shown, look = over_frame(session)
    frame.pressed()
    session.step = 12
    refill(frame, shown, look)
    (said,) = texts(frame.tab)
    assert said == "Step 12 done · tap for step 13"
    assert len(said) <= 32
    again = Session(LESSONS[0], Calc())  # Restart or Back: a new session, nothing to say
    shown.session = again
    refill(frame, shown, look)
    assert texts(frame.tab)[0] == "1/2"


def test_a_refused_key_while_tucked_shows_the_hint_on_the_tab_for_a_moment() -> None:
    """FR-TUT-003: the hint names the right key where the student can see it; then the tab
    says the step again."""
    session = Session(LESSONS[0], Calc())
    frame, shown, look = over_frame(session)
    told: list[tuple[L.Act, L.Verdict]] = []
    session.on_act = lambda act, verdict: told.append((act, verdict))
    assert session.allow(Key("menu")) is L.Verdict.REFUSED
    assert told == [(Key("menu"), L.Verdict.REFUSED)]  # the device hears each act judged
    hint = panel.refused(session.target(), look.target_text)
    assert hint == ("Not that key: try", "1")
    frame.pressed(hint)
    refill(frame, shown, look)
    assert not frame.revealed
    assert texts(frame.tab) == ["Not that key: try", "1"]
    frame.hint_over()
    assert texts(frame.tab)[:3] == ["1/2", "Next", "1"]
    menu = L.Target(L.Menu(("Algebra", "Solve")))
    assert panel.refused(menu, lambda target: "Algebra ▸ Solve")[0] == "Not that: try"
    assert panel.refused(None, look.target_text) == ("", "")
    buttons(frame.tab)["Show the lesson"](None)
    frame.pressed(hint)  # the box in view: it tucks, and the tab says the hint
    assert texts(frame.tab)[0] == "Not that key: try"


def test_tucking_the_box_again_after_seeing_the_next_step_shows_that_step() -> None:
    """FR-TUT-001, SDD-17 section 3.3 (Simon's tester, Pixel 6, 2026-12-16): after "Step 1
    done · tap for step 2" the tab was tapped, the box showed step 2, and its tuck arrow tucked it
    again: the tab still said "Step 1 done". Once the box has been seen the notice is spent,
    and the tab shows the step and its Next chip."""
    calc = Calc()
    session = Session(LESSONS[0], calc)
    shown = panel.Shown(LESSONS, L.Progress(lesson="first"), session)
    look = panel.Look(DARK, "Noether", lambda target: "enter", compact=True)
    frame = panel.Frame(on_resized=lambda: None)
    frame.place(beside=False, width=412, height=700, cover=300)
    frame.visible = True
    frame.follow(session)
    frame.fill(ft.Text("lesson"), DARK, panel.strip(shown, look))
    frame.pressed()  # a key: the box tucks away
    calc.line = "1+2"
    session.settled()  # step 1 is done while the box is tucked
    frame.fill(ft.Text("lesson"), DARK, panel.strip(shown, look))
    assert texts(frame.tab_content)[-1] == "Step 1 done · tap for step 2"
    frame.reveal(True)  # the tab tapped: the box shows step 2
    frame.reveal(False)  # its tuck arrow tucks it, with nothing drawn between
    assert texts(frame.tab_content) == ["2/2", "Next", "enter"]


def test_the_next_row_stays_in_view_under_a_long_step_on_a_phone() -> None:
    """FR-TUT-004 (Simon's tester, Pixel 6, 2026-12-16): in Fit a line to two lists, step 5's
    words and three-line why pushed the Next row out of the bottom of the box over a 412 px
    wide phone. The words scroll; Next stays under them, above Back, Restart and End."""
    regression = next(item for item in nspire_lessons.LESSONS if item.id == "linear-regression")
    session = Session(regression, Calc())
    session.step = 4
    assert "stat.r" in regression.steps[4].say
    assert regression.steps[4].why
    shown = panel.Shown((regression,), L.Progress(lesson=regression.id), session)
    look = panel.Look(DARK, "Noether", lambda target: "s", width=412, compact=True)
    view = panel.build(shown, built_actions(), look)
    assert isinstance(view, ft.Column)
    words, after = view.controls[-2:]
    assert isinstance(words, ft.Column)
    assert words.scroll == ft.ScrollMode.AUTO
    assert words.expand
    assert L.unmarked(regression.steps[4].why) in texts(words)
    # Next and the buttons share the last row over a phone (Pixel 6, 2026-12-17): the Next
    # row of its own hid what the screen should show
    assert after.data == "next"
    assert "Next" not in texts(words)
    assert texts(after)[:2] == ["Next", "s"]
    assert list(buttons(after)) == ["Back", "Restart", "End"]


# Names a lesson gives keys that are not what the keypads show on them
_KEY_IDS = frozenset(
    {"right", "left", "up", "down", "backspace", "templates", "pow", "div", "times", "minus"}
    | {"plus", "catalog", "square", "exp", "neg", "click", "punct", "pi"}
)


def _keys_named(lessons: Sequence[L.Lesson]) -> set[str]:
    return {
        act.name
        for item in lessons
        for acts in (*(step.do for step in item.steps), item.challenge.answer)
        for act in acts
        if isinstance(act, Key)
    }


def test_the_next_chip_and_the_hints_name_each_key_by_its_face() -> None:
    """FR-TUT-004, SDD-17 section 3.4 (Simon's tester, Pixel 6, 2026-12-16): the Next chip said
    "right" and "ctrl right" for ▶ and ctrl ▶. No chip in a Noether or Cauchy lesson names a
    key by its internal id; the hints' keycaps show the faces too."""
    from cassim.devices.classpad.ui.tutorials import key_text as cauchy_key_text  # noqa: PLC0415

    noether = _keys_named(nspire_lessons.LESSONS)
    assert {"right", "ctrl+right", "tab", "enter"} <= noether
    for name, chip in [(n, nspire_lessons.key_text(n)) for n in noether] + [
        (n, cauchy_key_text(n)) for n in _keys_named(classpad_lessons.LESSONS)
    ]:
        assert "+" not in chip, (name, chip)
        assert not set(chip.split()) & _KEY_IDS, (name, chip)
    faces = {n: nspire_lessons.key_text(n) for n in ("right", "left", "up", "down")}
    assert faces == {"right": "▶", "left": "◀", "up": "▲", "down": "▼"}
    assert nspire_lessons.key_text("ctrl+right") == "ctrl ▶"
    assert [nspire_lessons.key_text(n) for n in ("tab", "enter", "esc", "del", "shift")] == [
        "tab",
        "enter",
        "esc",
        "del",
        "shift",
    ]
    assert nspire_lessons.key_text("backspace") == "del"
    assert cauchy_key_text("backspace") == "⌫"
    session = Session(LESSONS[0], Calc())
    session.key_face = nspire_lessons.key_face
    session.step = 1
    session.lesson = replace(
        LESSONS[0],
        steps=(LESSONS[0].steps[0], Step("Go to the next page.", (Key("ctrl+right"),))),
    )
    session.allow(Key("9"))
    assert session.hint == "Press [ctrl] then [▶]."


def test_a_long_menu_label_is_cut_after_a_whole_word() -> None:
    """FR-TUT-004 (Pixel 6, 2026-12-17): the Next chip read "9 Complex number to…"."""
    assert panel.short_label("Complex number tools") == "Complex number…"
    assert panel.short_label("Linear regression (mx+b)") == "Linear regression…"
    assert panel.short_label("Stat calculations") == "Stat calculations"
    assert panel.short_label("Abcdefghijklmnopqrstuvwxyz") == "Abcdefghijklmnopq…"
    assert panel.short_label("Insert…") == "Insert"
    for label in ("Complex number tools", "Conversions to rectangular", "A b" + "c" * 30):
        assert len(panel.short_label(label)) <= panel.CHIP_LABEL


def test_over_the_device_each_new_step_opens_scrolled_to_its_heading() -> None:
    """FR-TUT-007: over the device on a phone a step with a long why opened with what the
    screen should show cut in half, below the box's foot, until the words were scrolled (the
    Noether's regression lesson, step 5, a Pixel 6, 2026-12-17). Each new step now opens
    scrolled to its "Step n of m", so the lesson's name gives way to the step and its screen;
    a redraw of the same step (a key pressed) leaves the words where the student put them."""
    session = Session(LESSONS[0], Calc())
    shown = panel.Shown(LESSONS, L.Progress(lesson="first"), session)
    look = panel.Look(DARK, "Noether", lambda target: "enter", compact=True)
    view = panel.build(shown, built_actions(), look)
    words = panel._words(view)
    assert words is not None
    heading = words.controls[1]
    assert texts(heading) == ["Step 1 of 2"]
    assert heading.key == panel.step_key()

    frame = panel.Frame(on_resized=lambda: None)
    frame.place(beside=False, width=400, height=800, cover=320)
    frame.visible = True
    scrolled: list[object] = []
    frame._later = lambda work, *args: scrolled.append(frame._words_now)
    followed = SimpleNamespace(step=0, finished=False, mode=Mode.GUIDE)
    frame.follow(followed)
    frame.fill(view, DARK)
    assert scrolled == [words]
    frame.fill(view, DARK)  # the same step drawn again
    assert scrolled == [words]
    followed.step = 1
    again = panel.build(shown, built_actions(), look)
    frame.fill(again, DARK)
    assert scrolled == [words, panel._words(again)]

    beside = panel.Frame(on_resized=lambda: None)
    beside.place(beside=True, width=500, height=700)
    beside._later = lambda work, *args: scrolled.append(beside._words_now)
    beside.follow(followed)
    beside.fill(view, DARK)  # beside the device the column is tall: it is left alone
    assert len(scrolled) == 2


def test_a_step_scrolls_the_words_on_the_page_not_words_a_redraw_replaced(monkeypatch) -> None:
    """FR-TUT-007: the scroll to a new step went to the words drawn with it, which the redraws
    as a lesson starts (the engine's answers) had replaced by the time the client answered, and
    Flet's error at the answer froze the app (the Noether's regression and complex-number
    lessons on a Pixel 6, 0.4.0, 2026-12-17). The scroll now waits for the redraws, goes to the
    words on the page then, never to words taken off it, and goes again if a redraw replaced
    them on the way."""
    session = Session(LESSONS[0], Calc())
    shown = panel.Shown(LESSONS, L.Progress(lesson="first"), session)
    look = panel.Look(DARK, "Noether", lambda target: "enter", compact=True)
    frame = panel.Frame(on_resized=lambda: None)
    frame.place(beside=False, width=400, height=800, cover=320)
    frame.visible = True
    later: list[tuple[int, int]] = []
    frame._later = lambda work, *args: later.append(args[0])
    frame.follow(SimpleNamespace(step=0, finished=False, mode=Mode.GUIDE))
    drawn = [panel.build(shown, built_actions(), look) for _ in range(3)]
    words = [panel._words(view) for view in drawn]
    scrolled: list[object] = []
    for each in words:
        assert each is not None

        async def scroll_to(each: ft.Column = each, **kwargs: object) -> None:
            scrolled.append(each)
            if each is words[1]:  # a redraw lands while this scroll is on its way
                frame.fill(drawn[2], DARK)

        monkeypatch.setattr(each, "scroll_to", scroll_to)
    monkeypatch.setattr(panel, "SCROLL_SETTLE", 0)
    on_page: set[int] = set()
    monkeypatch.setattr(panel, "_mounted", lambda control: id(control) in on_page)

    frame.fill(drawn[0], DARK)  # the step's start; its scroll is put off
    frame.fill(drawn[1], DARK)  # a redraw replaces the words before the scroll goes
    assert len(later) == 1
    on_page.update({id(words[1]), id(words[2])})
    asyncio.run(frame._scroll_step(later[0]))
    assert scrolled == [words[1], words[2]]  # never the replaced words[0]

    scrolled.clear()
    frame.follow(SimpleNamespace(step=1, finished=False, mode=Mode.GUIDE))
    frame.fill(drawn[0], DARK)
    on_page.clear()  # the step's words never reach the page: no scroll is sent
    asyncio.run(frame._scroll_step(later[-1]))
    assert scrolled == []
    # ... and the step is not counted as scrolled: its next redraw, on the page, scrolls it
    tries = len(later)
    frame.fill(drawn[1], DARK)
    assert len(later) == tries + 1
    on_page.add(id(words[1]))
    asyncio.run(frame._scroll_step(later[-1]))
    assert scrolled == [words[1]]


def test_code_in_a_lessons_words_is_drawn_as_code() -> None:
    """Simon, 2026-12-20: code to type is monospaced on the code editor's background, never
    bold, in the device's own colours when it gives them, so it stands out from the words."""
    for theme in THEMES.values():
        plain = panel.words("Type `print total` now.", theme, bold=True)
        assert plain.semantics_label == "Type print total now."
        code = [span for span in plain.spans or [] if span.style and span.style.font_family]
        assert "".join(span.text or "" for span in code).strip(chr(0xA0)) == "print total"
        assert {span.style.font_family for span in code if span.style} == {"monospace"}
        assert {span.style.bgcolor for span in code if span.style} == {theme.code_background}
        assert all(span.style.weight == ft.FontWeight.NORMAL for span in code if span.style)

    def colours(text: str) -> list[tuple[str, str]]:
        word, rest = text.split(" ", 1)
        return [(word, "#ff0000"), (" " + rest, "#00ff00")]

    look = panel.Look(DARK, "Pseudocode", str, code=panel.CodeLook("CASSim Code", colours))
    drawn = panel.words("Type `print total`", look)
    styled = [span for span in drawn.spans or [] if span.style and span.text != chr(0xA0)]
    assert [(span.text, span.style.color) for span in styled if span.style] == [
        ("print", "#ff0000"),
        (" total", "#00ff00"),
    ]
    assert {span.style.font_family for span in styled if span.style} == {"CASSim Code"}


def test_the_next_box_draws_code_to_type_as_code() -> None:
    box = panel.next_text("`total ← 0`", DARK, 13)
    assert box.semantics_label == "total ← 0"
    assert box.spans
    assert panel.next_text("Run", DARK, 13).value == "Run"
    assert panel.next_text("`", DARK, 13).value == "`"
