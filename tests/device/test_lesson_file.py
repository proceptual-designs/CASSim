# Requirements traced here: FR-FX-TUT-007, FR-FX-TUT-008, FR-FX-TUT-010
"""Tutorial files (decision 0050): the codec, its located errors, and the published schema."""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest

from cassim import devices
from cassim.device import lesson_file as F
from cassim.device.lessons import (
    OTHER,
    TOPICS,
    Challenge,
    Did,
    Entry,
    Fill,
    Holds,
    Key,
    Lesson,
    Menu,
    Point,
    Result,
    Soft,
    Start,
    Step,
    Tap,
    Type,
)
from cassim.devices.classpad import lessons as classpad_lessons
from cassim.devices.nspire import lessons as nspire_lessons

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = json.loads((ROOT / "docs" / "wiki" / F.SCHEMA_NAME).read_text(encoding="utf-8"))
BUILT_IN = {"nspire": nspire_lessons.LESSONS, "classpad": classpad_lessons.LESSONS}

# Every act and every outcome, once each
EVERYTHING = Lesson(
    id="everything",
    title="Every act",
    topic="Algebra",
    course=("methods", "general"),
    problem="Do it all.",
    start=Start("specialist", ("graphs", "calculator"), (("f1", "x^2"),), (-4, 8.5, -12, 10)),
    steps=(
        Step("Press [enter].", (Key("enter"),)),
        Step("Soft.", (Soft("Math1", "√"),), Entry("√("), why="Why.", expect="E"),
        Step("Menu.", (Menu(("Algebra", "Solve")), Type("solve(x=1,x)")), Result("x=1")),
        Step("Dialog.", (Fill("x min", "-4"), Tap("OK")), Holds("window=-4,8,-12,10")),
        Step("Graph.", (Point(1.5, -2),), Did()),
    ),
    challenge=Challenge("Again.", "ans=1", (Type("1"), Key("enter")), hint="Hint."),
    checked="emulator 2026-12-04",
)


def minimal(**lesson: object) -> dict[str, object]:
    """A small valid file, with the lesson's fields changed as given (None removes one)."""
    base: dict[str, object] = {
        "id": "add",
        "title": "Add",
        "topic": "Getting started",
        "course": ["methods"],
        "problem": "Add.",
        "steps": [{"say": "Type 1+1.", "do": [{"type": "1+1"}], "done": {"entry": "1+1"}}],
        "challenge": {"problem": "Add 2 and 2.", "check": "ans=4", "answer": [{"type": "2+2"}]},
    }
    for name, value in lesson.items():
        if value is None:
            base.pop(name)
        else:
            base[name] = value
    return {"format": F.FORMAT, "version": 1, "device": "nspire", "lessons": [base]}


def test_every_act_and_outcome_round_trip() -> None:
    text = F.dumps("nspire", [EVERYTHING])
    assert F.loads(text).lessons == (EVERYTHING,)
    data = json.loads(text)
    acts = [act for step in data["lessons"][0]["steps"] for act in step["do"]]
    assert {next(iter(act)) for act in acts} == set(F.ACTS)
    assert acts[0] == {"key": "enter"}
    assert "done" not in data["lessons"][0]["steps"][0]  # Did is the default, left out
    jsonschema.validate(data, SCHEMA)


@pytest.mark.parametrize("device", sorted(BUILT_IN))
def test_every_built_in_lesson_round_trips_and_fits_the_schema(device: str) -> None:
    """FR-FX-TUT-010: the built-in lessons are in the same format as a teacher's."""
    lessons = BUILT_IN[device]
    text = F.dumps(device, lessons)
    assert F.loads(text, device, most=F.MAX_BUILTIN).lessons == lessons
    data = json.loads(text)
    for at in range(0, len(lessons), F.MAX_LESSONS):  # a teacher's file holds 50 at most
        jsonschema.validate({**data, "lessons": data["lessons"][at : at + F.MAX_LESSONS]}, SCHEMA)
    shipped = ROOT / "src" / "cassim" / "devices" / device / "lessons.json"
    assert json.loads(shipped.read_text(encoding="utf-8")) == data


def test_a_built_in_file_may_hold_more_lessons_than_a_teachers() -> None:
    """A device's own lessons.json is read with a larger limit; an imported file keeps 50."""
    data = minimal()
    lessons = data["lessons"]
    assert isinstance(lessons, list)
    data["lessons"] = [{**lessons[0], "id": f"lesson-{n}"} for n in range(F.MAX_LESSONS + 1)]
    text = json.dumps(data)
    with pytest.raises(F.TutorialFileError, match=f"more than {F.MAX_LESSONS} items"):
        F.loads(text)
    assert len(F.load_builtin(text, str(data["device"]))) == F.MAX_LESSONS + 1


def test_a_did_outcome_may_be_written_and_a_file_may_name_itself() -> None:
    data = minimal(steps=[{"say": "Go.", "do": [{"key": "enter"}], "done": {"did": True}}])
    data["title"], data["author"] = "Year 12 basics", "Ms Lee"
    jsonschema.validate(data, SCHEMA)
    read = F.from_json(data)
    assert read.lessons[0].steps[0].done == Did()
    assert (read.title, read.author) == ("Year 12 basics", "Ms Lee")


def test_a_tutorial_is_told_from_a_document_by_its_format() -> None:
    assert F.is_tutorial(json.dumps(minimal()))
    assert F.is_tutorial('{"format": "cassim-tutorial"}')  # badly formed, but meant as one
    assert not F.is_tutorial('{"format": "cassim-document", "device": "nspire"}')
    assert not F.is_tutorial("not json")


BAD = [
    ({"steps": [{"say": "Go.", "do": [{"kye": "enter"}]}]}, "lesson 1 (add), step 1, act 1: "
     "unknown act 'kye' (an act is one of key, soft, menu, type, tap, fill, point)"),
    ({"steps": [{"say": "A.", "do": [{"key": "a"}]},
                {"say": "B.", "do": [{"key": "b", "tap": "x"}]}]},
     "lesson 1 (add), step 2, act 1: one act at a time, not key and tap"),
    ({"steps": [{"say": "Go.", "do": [{"fill": "x"}]}]}, "a 'fill' act needs 'text'"),
    ({"steps": [{"say": "Go.", "do": [{"key": "a"}], "done": {"reslut": "2"}}]},
     "step 1: unknown outcome 'reslut' ('done' is one of did, entry, result, holds)"),
    ({"steps": [{"sya": "Go.", "do": []}]}, "lesson 1 (add), step 1: unknown field 'sya'"),
    ({"steps": [{"say": "Go.", "do": []}]}, "step 1: 'do' is empty"),
    ({"steps": [{"say": "", "do": [{"key": "a"}]}]}, "step 1: 'say' is empty"),
    ({"id": "Add It"}, "lesson 1: the id 'Add It' should be lower-case letters"),
    ({"course": ["maths"]}, "unknown course 'maths'"),
    ({"topic": "Methods"}, "lesson 1 (add): unknown topic 'Methods' (one of Getting started, "),
    ({"challenge": None}, "lesson 1 (add): 'challenge' is missing"),
    ({"start": {"window": [1, 0, 0, 1]}}, "start: 'window' needs x min < x max"),
    ({"start": {"pages": "graphs"}}, "start: 'pages' should be a list"),
    ({"steps": [{"say": "Go.", "do": [{"point": [1, "y"]}]}]}, "act 1: y should be a number"),
    ({"problem": "x" * (F.MAX_TEXT + 1)}, f"'problem' is longer than {F.MAX_TEXT} characters"),
    ({"steps": [{"say": "Go.", "do": [{"key": "a"}]}] * (F.MAX_STEPS + 1)},
     f"'steps' has more than {F.MAX_STEPS} items"),
]  # fmt: skip


@pytest.mark.parametrize(("change", "message"), BAD, ids=[m for _, m in BAD])
def test_a_bad_lesson_is_refused_with_where_and_why(
    change: dict[str, object], message: str
) -> None:
    """FR-FX-TUT-008: the message names the lesson, the step and the act."""
    data = minimal(**change)
    with pytest.raises(F.TutorialFileError) as caught:
        F.from_json(data)
    assert message in str(caught.value)
    if "window" not in message:  # the order of a window's numbers is beyond a schema
        with pytest.raises(jsonschema.ValidationError):  # the schema refuses it too
            jsonschema.validate(data, SCHEMA)


def test_a_bad_file_is_refused_with_why() -> None:
    def refused(text: str) -> str:
        with pytest.raises(F.TutorialFileError) as caught:
            F.loads(text, "nspire", devices.NAMES)
        return str(caught.value)

    assert "line 1" in refused("{not json")
    assert "not a tutorial file" in refused('{"format": "cassim-document"}')
    newer = {**minimal(), "version": 2}
    assert refused(json.dumps(newer)) == (
        "this tutorial was written for a newer CASSim (format version 2); this CASSim reads "
        "version 1. Update CASSim and try again."
    )
    assert "'version' should be a whole number" in refused(
        json.dumps({**minimal(), "version": "1"})
    )
    assert "unknown field 'lesson'" in refused(json.dumps({**minimal(), "lesson": []}))
    twice = minimal()
    twice["lessons"] = [*twice["lessons"], *twice["lessons"]]  # ty: ignore[not-iterable]
    assert refused(json.dumps(twice)) == "lesson 2: the id 'add' is used twice"
    assert "larger than" in refused(" " * (F.MAX_BYTES + 1))


def test_a_file_for_another_app_is_refused_by_its_name() -> None:
    cauchy = json.dumps({**minimal(), "device": "classpad"})
    with pytest.raises(F.TutorialFileError, match=r"^this tutorial is for Cauchy, not Noether$"):
        F.loads(cauchy, "nspire", devices.NAMES)
    assert F.loads(cauchy, "classpad", devices.NAMES).device == "classpad"


def test_the_schema_and_the_codec_agree_on_names_and_limits() -> None:
    defs = SCHEMA["$defs"]
    acts = [set(option["required"]) for option in defs["act"]["oneOf"]]
    assert [next(iter(names - {"tab", "text"})) for names in acts] == list(F.ACTS)
    for kind, names in zip(F.ACTS, acts, strict=True):
        assert names == set(F._ACT_FIELDS[kind])
    assert [option["required"][0] for option in defs["done"]["oneOf"]] == list(F.DONES)
    assert set(SCHEMA["properties"]) == F._FILE_FIELDS
    assert set(defs["lesson"]["properties"]) == F._LESSON_FIELDS
    assert set(defs["step"]["properties"]) == F._STEP_FIELDS
    assert set(defs["start"]["properties"]) == F._START_FIELDS
    assert set(defs["challenge"]["properties"]) == F._CHALLENGE_FIELDS
    assert SCHEMA["properties"]["format"]["const"] == F.FORMAT
    assert SCHEMA["properties"]["version"]["const"] == F.VERSION
    assert SCHEMA["properties"]["lessons"]["maxItems"] == F.MAX_LESSONS
    assert defs["lesson"]["properties"]["steps"]["maxItems"] == F.MAX_STEPS
    assert defs["step"]["properties"]["do"]["maxItems"] == F.MAX_ACTS
    assert defs["text"]["maxLength"] == F.MAX_TEXT
    assert defs["short"]["maxLength"] == F.MAX_SHORT
    assert defs["lesson"]["properties"]["id"]["pattern"] == f"^{F.ID.pattern}$"
    assert defs["lesson"]["properties"]["course"]["items"]["enum"] == list(F.COURSES)
    assert defs["lesson"]["properties"]["topic"]["enum"] == list(TOPICS)
    assert set(SCHEMA["properties"]["device"]["enum"]) == set(BUILT_IN)
    assert set(BUILT_IN) <= set(devices.NAMES)


def test_deep_nesting_and_huge_numbers_are_refused_not_crashes() -> None:
    """Batch review: a file nested past the decoder's depth is not a tutorial (Import goes on to
    the document check), and a whole number too large for a float is refused with where."""
    assert not F.is_tutorial("[" * 100000)
    data = minimal(start={"window": [-(10**400), 10, -10, 10]})
    with pytest.raises(F.TutorialFileError, match="finite number"):
        F.from_json(data)


# ---- topics (Simon, 2026-12-16) ----------------------------------------------------------------


@pytest.mark.parametrize("device", sorted(BUILT_IN))
def test_every_built_in_lesson_has_a_topic_from_the_list(device: str) -> None:
    """Every built-in lesson is filed under one of the fixed topics, and its file says which."""
    lessons = BUILT_IN[device]
    assert all(lesson.topic in TOPICS and lesson.topic != OTHER for lesson in lessons)
    shipped = json.loads(
        (ROOT / "src" / "cassim" / "devices" / device / "lessons.json").read_text(encoding="utf-8")
    )
    assert all("topic" in item and "category" not in item for item in shipped["lessons"])


def test_a_file_writes_its_topic() -> None:
    data = json.loads(F.dumps("nspire", [EVERYTHING]))
    assert data["lessons"][0]["topic"] == "Algebra"
    assert "category" not in data["lessons"][0]


def test_an_older_file_without_topics_still_reads() -> None:
    """Files written before topics gave each lesson a `category`: it is read as a topic when it
    names one (or an older group, such as Graphs); else a title written "Topic: Title" gives the
    topic; else the lesson is under Other. Such a file still fits the schema."""
    old = minimal(topic=None, category="Graphs")
    jsonschema.validate(old, SCHEMA)
    assert F.from_json(old).lessons[0].topic == "Functions and graphs"
    named = minimal(topic=None, category="Year 9 revision", title="Calculus: Find a gradient")
    jsonschema.validate(named, SCHEMA)
    lesson = F.from_json(named).lessons[0]
    assert (lesson.topic, lesson.title) == ("Calculus", "Find a gradient")
    plain = minimal(topic=None, title="Add two numbers")
    jsonschema.validate(plain, SCHEMA)
    lesson = F.from_json(plain).lessons[0]
    assert (lesson.topic, lesson.title) == (OTHER, "Add two numbers")
    both = minimal(category="Graphs")  # a topic wins over a category
    assert F.from_json(both).lessons[0].topic == "Getting started"
    # Written again, the lesson has its topic and no category
    again = json.loads(F.dumps("nspire", F.from_json(old).lessons))
    assert again["lessons"][0]["topic"] == "Functions and graphs"
    assert "category" not in again["lessons"][0]
