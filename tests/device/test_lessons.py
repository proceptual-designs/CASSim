# Requirements traced here: FR-TUT-003, FR-TUT-005, FR-TUT-006
"""The shared lesson model and session (SDD-17 sections 5 to 7), on a toy calculator."""

from __future__ import annotations

from dataclasses import dataclass, field

from cassim.device import lessons as L
from cassim.device.lessons import (
    Key,
    Menu,
    Mode,
    Session,
    Step,
    Type,
    Verdict,
    Waiting,
    program_lines,
)


@dataclass
class Toy:
    """An entry line, an Enter key that adds up `a+b`, and a store of named values."""

    line: str = ""
    answer: str | None = ""
    values: dict[str, str] = field(default_factory=dict)
    busy: bool = False

    def entry(self) -> str:
        return self.line

    def same_entry(self, got: str, wanted: str) -> bool:
        return L.same_entry(got, wanted)

    def after_cursor(self) -> str:
        return ""

    def typed_so_far(self, got: str, wanted: str, after: str) -> int | None:
        return L.typed_so_far(got, wanted, after)

    def result(self) -> str | None:
        return None if self.busy else self.answer

    def same_value(self, got: str, expected: str) -> bool:
        return float(got) == float(expected)

    def holds(self, check: str) -> bool:
        name, _, value = check.partition("=")
        return self.values.get(name) == value

    def harmless(self, act: L.Act) -> bool:
        return act in (Key("left"), Key("right"))

    def types(self, act: L.Act) -> bool:
        one_key = isinstance(act, Key) and (len(act.name) == 1 or act.name == L.BACKSPACE)
        return isinstance(act, Type) or one_key

    def run(self, act: L.Act) -> None:
        match act:
            case Key("enter"):
                self.answer = str(sum(float(part) for part in self.line.split("+")))
                self.line = ""
            case Key("esc"):
                self.line = ""
            case Key(L.BACKSPACE):
                self.line = self.line[:-1]
            case Key(name) if len(name) == 1:
                self.line += name
            case Type(text):
                self.line = text
            case Menu(("Store", name)):
                self.values[name] = self.answer or ""
            case _:
                pass


LESSON = L.Lesson(
    id="toy-add",
    title="Add two numbers",
    topic="Getting started",
    course=("methods",),
    problem="Work out 1 + 2 and store it.",
    start=L.Start(),
    steps=(
        Step("Type the sum.", (Type("1 + 2"),), L.Entry("1+2")),
        Step("Press enter.", (Key("enter"),), L.Result("3"), expect="3"),
        Step("Store it as a.", (Menu(("Store", "a")),), L.Holds("a=3.0")),
    ),
    challenge=L.Challenge(
        "Store 2 + 5 as b.",
        "b=7.0",
        answer=(Type("2+5"), Key("enter"), Menu(("Store", "b"))),
    ),
)


def do(session: Session, toy: Toy, act: L.Act) -> Verdict:
    """What a device does with every act: ask, run it unless refused, tell the session."""
    verdict = session.allow(act)
    if verdict is not Verdict.REFUSED:
        toy.run(act)
        session.acted(act, verdict)
    return verdict


def test_the_route_runs_from_start_to_finish() -> None:
    toy = Toy()
    session = Session(LESSON, toy)
    for act in L.route(LESSON):
        assert do(session, toy, act) is Verdict.NEXT
    assert session.finished
    assert session.waiting is Waiting.FINISHED
    assert session.target() is None


def test_another_act_is_refused_with_a_hint_and_changes_nothing() -> None:
    """FR-TUT-003's rule, for a CAS: an act that is not the step's does not run."""
    toy = Toy(line="1+2")
    session = Session(LESSON, toy)
    session.settled()
    assert session.step == 1
    assert do(session, toy, Menu(("Store", "a"))) is Verdict.REFUSED
    assert session.hint == "Press [enter]."
    assert toy.values == {}
    assert do(session, toy, Key("left")) is Verdict.HARMLESS  # a caret move runs; the step waits
    assert session.step == 1
    assert do(session, toy, Key("enter")) is Verdict.NEXT
    assert session.step == 2
    assert do(session, toy, Key("7")) is Verdict.REFUSED
    assert session.hint == "Choose Store ▸ a from the menu."


def test_a_typing_step_takes_any_route_to_the_entry() -> None:
    """Typing is free (SDD-17 section 14 item 3): key by key, with a mistake and a correction."""
    toy = Toy()
    session = Session(LESSON, toy)
    assert session.target() == L.Target(Type("1 + 2"), "1")
    for name in ("1", "-"):
        assert do(session, toy, Key(name)) is Verdict.HARMLESS
    assert session.target() == L.Target(Key(L.BACKSPACE))  # the entry has left the route
    assert do(session, toy, Key(L.BACKSPACE)) is Verdict.HARMLESS
    assert session.target() == L.Target(Type("1 + 2"), "+")
    do(session, toy, Key("+"))
    assert session.step == 0
    do(session, toy, Key("2"))
    assert session.step == 1  # the entry reads 1+2: the step is finished, spaces aside
    assert session.target() == L.Target(Key("enter"))


def test_a_result_is_waited_for_and_a_different_one_is_not_the_students_mistake() -> None:
    toy = Toy(line="1+2")
    session = Session(LESSON, toy)
    session.settled()
    toy.busy = True
    do(session, toy, Key("enter"))
    assert session.waiting is Waiting.RESULT
    assert session.target() is None
    assert do(session, toy, Key("7")) is Verdict.REFUSED
    assert session.hint == "Wait for the answer."
    toy.busy, toy.answer = False, "4"  # the engine disagrees with the lesson
    session.settled()
    assert session.waiting is Waiting.DIFFERS
    assert session.step == 1
    session.go_on()
    assert session.step == 2
    assert session.waiting is Waiting.ACT


def test_escape_is_never_refused_and_returns_to_the_start_of_the_step() -> None:
    two_keys = L.Lesson(
        "toy-keys",
        "Two keys",
        "Getting started",
        ("methods",),
        "",
        L.Start(),
        (Step("Open the menu, then choose.", (Key("menu"), Menu(("Store", "a")))),),
        L.Challenge("", "a="),
    )
    toy = Toy()
    session = Session(two_keys, toy)
    assert do(session, toy, Key("menu")) is Verdict.NEXT
    assert session.next_act == Menu(("Store", "a"))
    assert do(session, toy, Key(L.ESCAPE)) is Verdict.HARMLESS
    assert session.next_act == Key("menu")


def test_back_goes_to_the_start_of_the_step_then_the_one_before() -> None:
    toy = Toy()
    session = Session(LESSON, toy)
    for act in L.route(LESSON, 2):
        do(session, toy, act)
    assert session.step == 2
    assert session.back() == L.route(LESSON, 1)  # already at the step's start: the one before
    assert session.step == 1
    session.restart()
    assert (session.step, session.back()) == (0, [])
    for act in L.route(LESSON):
        do(session, toy, act)
    assert session.back() == L.route(LESSON, 2)  # from the end: the last step again


def test_test_me_opens_the_gate_and_the_check_decides() -> None:
    """FR-TUT-005: nothing glows or is refused; the check fails at the start and passes
    after the model answer."""
    toy = Toy()
    session = Session(LESSON, toy, Mode.TEST)
    assert session.target() is None
    assert not session.check()
    for act in LESSON.challenge.answer:
        assert do(session, toy, act) is Verdict.HARMLESS
    assert session.check()
    assert session.passed is True
    assert session.step == 0  # the steps are not followed in Test me


def test_progress_is_local_data_and_survives_what_it_cannot_read() -> None:
    """FR-TUT-006: progress is a plain dictionary for the device's own storage."""
    progress = L.Progress({"toy-add"}, "toy-add", 2, Mode.SHOW, 1.5, "Algebra")
    assert L.Progress.from_dict(progress.to_dict()) == progress  # the topic chosen is kept
    assert L.Progress.from_dict("nonsense") == L.Progress()
    odd = L.Progress.from_dict(
        {
            "finished": ["a", 3],
            "step": -1,
            "mode": "other",
            "speed": 9,
            "lesson": 4,
            "topic": "Methods",
        }
    )
    assert odd == L.Progress({"a"}, "", 0, Mode.GUIDE, 2.0)  # not a topic: All topics
    older = {"finished": [], "lesson": "toy-add", "step": 0, "mode": "guide", "speed": 1.0}
    assert L.Progress.from_dict(older).topic == ""  # kept before topics: All topics


def test_topics_are_a_short_course_neutral_list() -> None:
    """Simon, 2026-12-16: a filter by topic, never by course."""
    assert len(L.TOPICS) == len(set(L.TOPICS)) <= 15
    assert L.TOPICS[0] == "Getting started"
    assert L.TOPICS[-1] == L.OTHER
    assert not {"Methods", "Specialist", "General", "Further"} & {t.split()[0] for t in L.TOPICS}
    assert all(t[0].isupper() and t[1:] == t[1:].lower() for t in L.TOPICS)  # sentence case


def test_a_topic_is_found_from_a_name_an_older_category_or_a_title() -> None:
    assert L.topic_named("algebra") == "Algebra"
    assert L.topic_named(" Functions  and graphs ") == "Functions and graphs"
    assert L.topic_named("Graphs") == "Functions and graphs"
    assert L.topic_named("Recursion and finance") == "Finance"
    assert L.topic_named("Vectors") == "Matrices and vectors"
    assert L.topic_named("Year 9 revision") is None
    assert L.topic_from_title("Calculus: Find a gradient") == ("Calculus", "Find a gradient")
    assert L.topic_from_title("Ratio: Share 30 in 2:3") == (L.OTHER, "Ratio: Share 30 in 2:3")
    assert L.topic_from_title("Add two numbers") == (L.OTHER, "Add two numbers")


def test_topics_in_and_in_topic() -> None:
    @dataclass(frozen=True)
    class Item:
        id: str
        topic: str

    items = (Item("a", "Statistics"), Item("b", "Algebra"), Item("c", "Statistics"))
    assert L.topics_in(items) == ("Algebra", "Statistics")  # in the fixed order
    assert L.in_topic(items, "Statistics") == (items[0], items[2])
    assert L.in_topic(items, "") == items
    assert L.in_topic(items, "Calculus") == items  # no lessons in it: every lesson


def test_entries_compare_without_their_spaces() -> None:
    assert L.same_entry("solve( x^2=4 , x)", "solve(x^2=4,x)")
    assert not L.same_entry("solve(x^2=4)", "solve(x^2=4,x)")
    assert L.typed_so_far("sol ve(", "solve(x)") == 6
    assert L.typed_so_far("solvw", "solve(x)") is None
    assert L.same_entry("1÷3 − 2×x", "1/3-2*x")  # the keypad's own signs
    assert L.typed_so_far("solve()", "solve(x^2=9,x)", ")") == 6  # the cursor is in the brackets
    assert L.typed_so_far("solve(x^2)", "solve(x^2=9,x)", ")") == 9
    assert L.typed_so_far("solve(y)", "solve(x^2=9,x)", ")") is None
    # a bracket pair's closer that comes later than the end: `[|]` on the way to `[2,1]⇒a`
    assert L.typed_so_far("[2]", "[2,1]⇒a", "]") == 2
    assert L.typed_so_far("[2]", "[2,1]⇒a", "}") is None


def test_a_hint_names_each_kind_of_target() -> None:
    def hint(act: L.Act) -> str:
        lesson = L.Lesson("h", "H", "", (), "", L.Start(), (Step("", (act,)),), L.Challenge("", ""))
        session = Session(lesson, Toy())
        assert session.allow(Key("9")) is Verdict.REFUSED
        return session.hint

    assert hint(L.Soft("Math1", "solve(")) == "On the Math1 keyboard, press [solve(]."
    assert hint(L.Key("ctrl+enter")) == "Press [ctrl] then [enter]."  # one key, then the other
    assert hint(L.Key("+")) == "Press [+]."
    assert hint(L.Tap("Graph & Table")) == "Tap Graph & Table."
    assert hint(L.Fill("Lower", "0")) == "Put 0 in Lower."
    assert hint(L.Fill("a", "[1,2]")) == r"Put \[1,2\] in a."  # a typed bracket is no key
    assert L.unmarked(hint(L.Fill("a", "[1,2]"))) == "Put [1,2] in a."
    assert hint(L.Point(1, 2.5)) == "Tap the graph near (1, 2.5)."


def test_a_lessons_words_mark_key_names_in_square_brackets() -> None:
    r"""SDD-17 section 3.4: `[ctrl]` is a key; `\[` is a bracket."""
    runs = L.marked("A wrong key? [ctrl] then [esc] undoes it.")
    assert runs == (
        L.Run("A wrong key? "),
        L.Run("ctrl", key=True),
        L.Run(" then "),
        L.Run("esc", key=True),
        L.Run(" undoes it."),
    )
    assert L.marked("Press [EXE]") == (L.Run("Press "), L.Run("EXE", key=True))
    assert L.marked(r"Type \[1,2\] then [enter].") == (
        L.Run("Type [1,2] then "),
        L.Run("enter", key=True),
        L.Run("."),
    )
    assert L.marked("No keys here.") == (L.Run("No keys here."),)
    assert L.marked("") == ()
    assert L.unmarked("[ctrl] then [esc]") == "ctrl then esc"
    assert L.literal(r"a[1]\b") == r"a\[1\]\\b"
    assert L.unmarked(L.literal(r"a[1]\b")) == r"a[1]\b"
    assert L.key_marks("ctrl+esc") == "[ctrl] then [esc]"


def test_backticks_mark_code_to_type() -> None:
    """Simon, 2026-12-20: code a lesson asks for is marked, so the panel draws it as code."""
    assert L.marked("Type `total ← 0` then [enter].") == (
        L.Run("Type "),
        L.Run("total ← 0", code=True),
        L.Run(" then "),
        L.Run("enter", key=True),
        L.Run("."),
    )
    assert L.unmarked("Type `print total`") == "Type print total"
    assert L.unmarked(L.literal("a`b")) == "a`b"  # a backtick meant as itself


def test_a_program_to_type_is_split_into_its_lines() -> None:
    """FR-TUT-003: the panel shows it whole (Simon, 2026-12-29)."""
    lines = program_lines('Define g(n)=Func:s:=0:Return "a:b":EndFunc')
    assert [line.text for line in lines] == ["Define g(n)=Func", "s:=0", 'Return "a:b"', "EndFunc"]
    typed = program_lines("0⇒s\nFor 1⇒k To 5\nNext")
    assert [(line.text, line.start) for line in typed] == [
        ("0⇒s", 0),
        ("For 1⇒k To 5", 3),
        ("Next", 12),
    ]
    assert program_lines("solve(x^2=4,x)") == program_lines("f(x):=x^2") == ()
