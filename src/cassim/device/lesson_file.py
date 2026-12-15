"""Tutorial files: lessons as JSON a teacher can write by hand, share and import (decision 0050,
FR-FX-TUT-007, FR-FX-TUT-008).

A file names its format, its version and the one app it is for, and holds one or more lessons:

    {"format": "cassim-tutorial", "version": 1, "device": "nspire", "lessons": [...]}

It is data only. An act is one of the device's fixed kinds (`key`, `soft`, `menu`, `type`, `tap`,
`fill`, `point`), a step's outcome one of `entry`, `result` or `holds` (or nothing: the route's
last act), and every text is shown as it is, a key's name in square brackets drawn as a keycap.
Nothing in a file is run when it is read. The built-in lessons are kept in this format too
(`lessons.json` in each device's package), so the two cannot drift apart.

`loads` refuses a file with a message that says where the fault is ("lesson 2, step 3: unknown
act 'kye'"); `dumps` writes lessons back in the same form, readable and one act to a line.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from cassim.device.lessons import (
    TOPICS,
    Act,
    Challenge,
    Did,
    Done,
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
    topic_from_title,
    topic_named,
)

FORMAT = "cassim-tutorial"
VERSION = 1  # the newest this CASSim reads; a file with a later one is refused, not guessed at
SCHEMA_NAME = "cassim-tutorial.schema.json"  # published with the help pages

# What a file may hold. A built-in lesson has three to seven steps; a teacher's may run longer.
MAX_BYTES = 256_000
MAX_LESSONS = 50
MAX_BUILTIN = 200  # a device's own lessons.json, which CASSim writes and the tests read
MAX_STEPS = 30
MAX_ACTS = 40  # in one step's route, or a challenge's answer
MAX_TEXT = 1000  # characters in a lesson's words: its problem, a step's say, why or expect
MAX_SHORT = 200  # characters in a name: a title, a key, a menu label, a check
MAX_PATH = 8  # labels in a menu path
MAX_DATA = 20  # names a lesson's start gives values to
_PAIR, _WINDOW = 2, 4  # numbers in a point, and in a graph's window
ID = re.compile(r"[a-z0-9][a-z0-9-]{0,59}")
COURSES = ("methods", "specialist", "general")
START_COURSES = (*COURSES, "none")  # the settings a lesson starts in (`core.settings.PRESETS`)

# The names a file uses, which the schema lists too (a test holds them together)
ACTS = ("key", "soft", "menu", "type", "tap", "fill", "point")
DONES = ("did", "entry", "result", "holds")
_ACT_FIELDS: dict[str, frozenset[str]] = {
    "key": frozenset({"key"}),
    "soft": frozenset({"soft", "tab"}),
    "menu": frozenset({"menu"}),
    "type": frozenset({"type"}),
    "tap": frozenset({"tap"}),
    "fill": frozenset({"fill", "text"}),
    "point": frozenset({"point"}),
}
# `$schema` names the published schema, for an editor that checks a file as it is written
_FILE_FIELDS = frozenset({"$schema", "format", "version", "device", "lessons", "title", "author"})
_LESSON_FIELDS = frozenset(
    {
        "id",
        "title",
        "topic",
        "category",  # a file's older name for its lessons' groups, read as a topic
        "course",
        "problem",
        "start",
        "steps",
        "challenge",
        "checked",
    }
)
_START_FIELDS = frozenset({"course", "pages", "data", "window"})
_STEP_FIELDS = frozenset({"say", "do", "done", "why", "expect"})
_CHALLENGE_FIELDS = frozenset({"problem", "check", "answer", "hint"})


class TutorialFileError(ValueError):
    """A file that is not a tutorial CASSim can read; the message says where and why."""


@dataclass(frozen=True)
class TutorialFile:
    device: str  # the device id: "nspire", "classpad"
    lessons: tuple[Lesson, ...]
    title: str = ""  # the file's own name for its lessons, if it gives one
    author: str = ""


# ---- telling a tutorial from a document ---------------------------------------------------------


def is_tutorial(text: str) -> bool:
    """Whether `text` is meant as a tutorial file (by its `format`), well formed or not: Import
    file… hands it to the Tutorials panel rather than reading it as a document."""
    try:
        data = json.loads(text)
    except ValueError, RecursionError:  # deep nesting overflows the decoder (batch review)
        return False
    return isinstance(data, dict) and data.get("format") == FORMAT


# ---- writing ------------------------------------------------------------------------------------


def act_to_json(act: Act) -> dict[str, object]:  # noqa: PLR0911 (one return per act)
    match act:
        case Key(name):
            return {"key": name}
        case Soft(tab, label):
            return {"soft": label, "tab": tab}
        case Menu(path):
            return {"menu": list(path)}
        case Type(text):
            return {"type": text}
        case Tap(target):
            return {"tap": target}
        case Fill(field, text):
            return {"fill": field, "text": text}
        case Point(x, y):
            return {"point": [_number(x), _number(y)]}


def done_to_json(done: Done) -> dict[str, object] | None:
    """A step's outcome, or None for `Did` (the default, left out of the file)."""
    match done:
        case Did():
            return None
        case Entry(text):
            return {"entry": text}
        case Result(text):
            return {"result": text}
        case Holds(check):
            return {"holds": check}


def _number(value: float) -> int | float:
    """A whole number written without its `.0`, as a person would."""
    return int(value) if float(value).is_integer() else value


def start_to_json(start: Start) -> dict[str, object]:
    """A lesson's start, with what is as the default left out."""
    default = Start()
    out: dict[str, object] = {}
    if start.course != default.course:
        out["course"] = start.course
    if start.pages != default.pages:
        out["pages"] = list(start.pages)
    if start.data:
        out["data"] = dict(start.data)
    if start.window is not None:
        out["window"] = [_number(value) for value in start.window]
    return out


def step_to_json(step: Step) -> dict[str, object]:
    out: dict[str, object] = {"say": step.say, "do": [act_to_json(act) for act in step.do]}
    done = done_to_json(step.done)
    if done is not None:
        out["done"] = done
    if step.why:
        out["why"] = step.why
    if step.expect:
        out["expect"] = step.expect
    return out


def lesson_to_json(lesson: Lesson) -> dict[str, object]:
    out: dict[str, object] = {
        "id": lesson.id,
        "title": lesson.title,
        "topic": lesson.topic,
        "course": list(lesson.course),
        "problem": lesson.problem,
    }
    start = start_to_json(lesson.start)
    if start:
        out["start"] = start
    if lesson.checked:
        out["checked"] = lesson.checked
    out["steps"] = [step_to_json(step) for step in lesson.steps]
    challenge: dict[str, object] = {
        "problem": lesson.challenge.problem,
        "check": lesson.challenge.check,
        "answer": [act_to_json(act) for act in lesson.challenge.answer],
    }
    if lesson.challenge.hint:
        challenge["hint"] = lesson.challenge.hint
    out["challenge"] = challenge
    return out


def to_json(device: str, lessons: Sequence[Lesson], title: str = "") -> dict[str, object]:
    out: dict[str, object] = {"format": FORMAT, "version": VERSION, "device": device}
    if title:
        out["title"] = title
    out["lessons"] = [lesson_to_json(lesson) for lesson in lessons]
    return out


def dumps(device: str, lessons: Sequence[Lesson], title: str = "") -> str:
    """The file's text: indented, with each act, and anything else short, on one line."""
    return pretty(to_json(device, lessons, title)) + "\n"


def pretty(value: object, indent: int = 0, width: int = 100) -> str:
    """JSON with what fits in `width` on one line and the rest spread over lines."""
    flat = json.dumps(value, ensure_ascii=False)
    if not isinstance(value, (dict, list)) or indent + len(flat) <= width or not value:
        return flat
    inner = " " * (indent + 2)
    if isinstance(value, dict):
        items = [
            f"{inner}{json.dumps(key, ensure_ascii=False)}: {pretty(item, indent + 2, width)}"
            for key, item in value.items()
        ]
        return "{\n" + ",\n".join(items) + "\n" + " " * indent + "}"
    items = [f"{inner}{pretty(item, indent + 2, width)}" for item in value]
    return "[\n" + ",\n".join(items) + "\n" + " " * indent + "]"


# ---- reading ------------------------------------------------------------------------------------


def _fail(where: str, message: str) -> TutorialFileError:
    return TutorialFileError(f"{where}: {message}" if where else message)


def _object(value: object, where: str, allowed: frozenset[str]) -> dict[str, object]:
    if not isinstance(value, dict):
        raise _fail(where, "expected an object { }")
    unknown = sorted(str(key) for key in value if key not in allowed)
    if unknown:
        raise _fail(where, f"unknown field {unknown[0]!r}")
    return {str(key): item for key, item in value.items()}


def _text(
    data: Mapping[str, object],
    name: str,
    where: str,
    *,
    limit: int = MAX_TEXT,
    required: bool = True,
) -> str:
    if name not in data:
        if required:
            raise _fail(where, f"{name!r} is missing")
        return ""
    value = data[name]
    if not isinstance(value, str):
        raise _fail(where, f"{name!r} should be text")
    if not value.strip() and required:
        raise _fail(where, f"{name!r} is empty")
    if len(value) > limit:
        raise _fail(where, f"{name!r} is longer than {limit} characters")
    return value


def _list(value: object, where: str, name: str, limit: int, *, empty: bool = False) -> list[object]:
    if not isinstance(value, list):
        raise _fail(where, f"{name!r} should be a list [ ]")
    if not value and not empty:
        raise _fail(where, f"{name!r} is empty")
    if len(value) > limit:
        raise _fail(where, f"{name!r} has more than {limit} items")
    return list(value)


def _short(value: object, where: str, what: str) -> str:
    if not isinstance(value, str) or not value:
        raise _fail(where, f"{what} should be text")
    if len(value) > MAX_SHORT:
        raise _fail(where, f"{what} is longer than {MAX_SHORT} characters")
    return value


def _real(value: object, where: str, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise _fail(where, f"{what} should be a number")
    try:
        finite = math.isfinite(value)
    except OverflowError:  # a whole number too large for a float (batch review)
        finite = False
    if not finite:
        raise _fail(where, f"{what} should be a finite number")
    return float(value) if isinstance(value, float) else value


def act_from_json(value: object, where: str) -> Act:
    if not isinstance(value, dict):
        raise _fail(where, 'an act should be an object such as {"key": "enter"}')
    kinds = [name for name in ACTS if name in value]
    if not kinds:
        names = sorted(str(key) for key in value)
        unknown = f"unknown act {names[0]!r}" if names else "an empty act"
        raise _fail(where, f"{unknown} (an act is one of {', '.join(ACTS)})")
    if len(kinds) > 1:
        raise _fail(where, f"one act at a time, not {' and '.join(kinds)}")
    kind = kinds[0]
    data = _object(value, where, _ACT_FIELDS[kind])
    missing = sorted(_ACT_FIELDS[kind] - set(data))
    if missing:
        raise _fail(where, f"a {kind!r} act needs {missing[0]!r}")
    return _ACT_READERS[kind](data, where)


def _read_menu(data: Mapping[str, object], where: str) -> Act:
    path = _list(data["menu"], where, "menu", MAX_PATH)
    return Menu(tuple(_short(label, where, "a menu label") for label in path))


def _read_fill(data: Mapping[str, object], where: str) -> Act:
    text = data["text"]
    if not isinstance(text, str) or len(text) > MAX_SHORT:
        raise _fail(where, "a fill's text should be short text")
    return Fill(_short(data["fill"], where, "a field's name"), text)


def _read_point(data: Mapping[str, object], where: str) -> Act:
    point = _list(data["point"], where, "point", _PAIR)
    if len(point) != _PAIR:
        raise _fail(where, "a point is [x, y]")
    return Point(_real(point[0], where, "x"), _real(point[1], where, "y"))


_ACT_READERS: dict[str, Callable[[Mapping[str, object], str], Act]] = {
    "key": lambda data, where: Key(_short(data["key"], where, "a key's name")),
    "soft": lambda data, where: Soft(
        _short(data["tab"], where, "a tab"), _short(data["soft"], where, "a key's label")
    ),
    "menu": _read_menu,
    "type": lambda data, where: Type(_short(data["type"], where, "what to type")),
    "tap": lambda data, where: Tap(_short(data["tap"], where, "what to tap")),
    "fill": _read_fill,
    "point": _read_point,
}


def done_from_json(value: object, where: str) -> Done:
    if not isinstance(value, dict):
        raise _fail(where, '\'done\' should be an object such as {"result": "1/2"}')
    kinds = [name for name in DONES if name in value]
    if len(kinds) != 1 or len(value) != 1:
        names = sorted(str(key) for key in value)
        unknown = [name for name in names if name not in DONES]
        reason = f"unknown outcome {unknown[0]!r}" if unknown else "one outcome at a time"
        raise _fail(where, f"{reason} ('done' is one of {', '.join(DONES)})")
    kind = kinds[0]
    item = value[kind]
    if kind == "did":
        if item is not True:
            raise _fail(where, "'did' is written true")
        return Did()
    text = _short(item, where, f"{kind!r}") if kind != "result" else _result(item, where)
    return {"entry": Entry, "result": Result, "holds": Holds}[kind](text)


def _result(value: object, where: str) -> str:
    if not isinstance(value, str) or not value or len(value) > MAX_TEXT:
        raise _fail(where, "'result' should be text")
    return value


def start_from_json(value: object, where: str) -> Start:
    data = _object(value, where, _START_FIELDS)
    default = Start()
    course = data.get("course", default.course)
    if course not in START_COURSES:
        raise _fail(where, f"unknown course {course!r} (one of {', '.join(START_COURSES)})")
    pages = default.pages
    if "pages" in data:
        items = _list(data["pages"], where, "pages", 10)
        pages = tuple(_short(page, where, "a page") for page in items)
    pairs: tuple[tuple[str, str], ...] = ()
    if "data" in data:
        table = data["data"]
        if not isinstance(table, dict) or len(table) > MAX_DATA:
            raise _fail(where, "'data' should be an object of names and values, such as "
                        "{\"f1\": \"x^2\"}")  # fmt: skip
        pairs = tuple(
            (_short(name, where, "a name"), _short(item, where, f"{name!r}'s value"))
            for name, item in table.items()
        )
    window = None
    if "window" in data:
        numbers = _list(data["window"], where, "window", _WINDOW)
        if len(numbers) != _WINDOW:
            raise _fail(where, "'window' is [x min, x max, y min, y max]")
        x_min, x_max, y_min, y_max = (_real(n, where, "a window's value") for n in numbers)
        if not (x_min < x_max and y_min < y_max):
            raise _fail(where, "'window' needs x min < x max and y min < y max")
        window = (x_min, x_max, y_min, y_max)
    return Start(str(course), pages, pairs, window)


def step_from_json(value: object, where: str) -> Step:
    data = _object(value, where, _STEP_FIELDS)
    say = _text(data, "say", where)
    if "do" not in data:
        raise _fail(where, "'do' is missing")
    acts = _list(data["do"], where, "do", MAX_ACTS)
    do = tuple(act_from_json(act, f"{where}, act {n}") for n, act in enumerate(acts, 1))
    done = done_from_json(data["done"], where) if "done" in data else Did()
    why = _text(data, "why", where, required=False)
    expect = _text(data, "expect", where, required=False)
    return Step(say, do, done, why=why, expect=expect)


def challenge_from_json(value: object, where: str) -> Challenge:
    data = _object(value, where, _CHALLENGE_FIELDS)
    problem = _text(data, "problem", where)
    check = _text(data, "check", where, limit=MAX_SHORT)
    answer: tuple[Act, ...] = ()
    if "answer" in data:
        acts = _list(data["answer"], where, "answer", MAX_ACTS, empty=True)
        answer = tuple(
            act_from_json(act, f"{where}, answer act {n}") for n, act in enumerate(acts, 1)
        )
    hint = _text(data, "hint", where, required=False)
    return Challenge(problem, check, answer, hint)


def lesson_from_json(value: object, where: str) -> Lesson:
    data = _object(value, where, _LESSON_FIELDS)
    lesson_id = _text(data, "id", where, limit=60)
    if not ID.fullmatch(lesson_id):
        raise _fail(where, f"the id {lesson_id!r} should be lower-case letters, digits and "
                    "hyphens, such as \"solve-a-quadratic\"")  # fmt: skip
    where = f"{where} ({lesson_id})"
    title = _text(data, "title", where, limit=MAX_SHORT)
    topic, title = _topic(data, title, where)
    courses = _list(data.get("course"), where, "course", len(COURSES))
    for course in courses:
        if course not in COURSES:
            raise _fail(where, f"unknown course {course!r} (one of {', '.join(COURSES)})")
    if len(set(courses)) != len(courses):
        raise _fail(where, "a course is named twice")
    problem = _text(data, "problem", where)
    start = start_from_json(data["start"], f"{where}, start") if "start" in data else Start()
    if "steps" not in data:
        raise _fail(where, "'steps' is missing")
    items = _list(data["steps"], where, "steps", MAX_STEPS)
    steps = tuple(step_from_json(step, f"{where}, step {n}") for n, step in enumerate(items, 1))
    if "challenge" not in data:
        raise _fail(where, "'challenge' is missing (Test me's problem)")
    challenge = challenge_from_json(data["challenge"], f"{where}, challenge")
    checked = _text(data, "checked", where, limit=MAX_SHORT, required=False)
    return Lesson(
        id=lesson_id,
        title=title,
        topic=topic,
        course=tuple(str(course) for course in courses),
        problem=problem,
        start=start,
        steps=steps,
        challenge=challenge,
        checked=checked,
    )


def _topic(data: Mapping[str, object], title: str, where: str) -> tuple[str, str]:
    """A lesson's topic, and its title. `topic` must be one of `TOPICS`. A file without one
    (written before topics) has its `category` read as a topic, else a title written
    "Topic: Title" gives it; a lesson none of them places is under Other."""
    if "topic" in data:
        topic = _text(data, "topic", where, limit=MAX_SHORT)
        if topic not in TOPICS:
            raise _fail(where, f"unknown topic {topic!r} (one of {', '.join(TOPICS)})")
        return topic, title
    category = _text(data, "category", where, limit=MAX_SHORT, required=False)
    named = topic_named(category) if category else None
    if named is not None:
        return named, title
    return topic_from_title(title)


def from_json(data: object, *, most: int = MAX_LESSONS) -> TutorialFile:
    """A tutorial file's lessons, from its parsed JSON: at most `most` of them."""
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise TutorialFileError(f'this is not a tutorial file (it needs "format": "{FORMAT}")')
    version = data.get("version")
    if isinstance(version, bool) or not isinstance(version, int) or version < 1:
        raise TutorialFileError("'version' should be a whole number, such as 1")
    if version > VERSION:
        raise TutorialFileError(
            f"this tutorial was written for a newer CASSim (format version {version}); this "
            f"CASSim reads version {VERSION}. Update CASSim and try again."
        )
    fields = _object(data, "", _FILE_FIELDS)
    device = fields.get("device")
    if not isinstance(device, str) or not device:
        raise TutorialFileError("'device' is missing: the app the tutorial is for, such as "
                                "\"nspire\" or \"classpad\"")  # fmt: skip
    if "lessons" not in fields:
        raise TutorialFileError("'lessons' is missing")
    items = _list(fields["lessons"], "", "lessons", most)
    lessons = tuple(lesson_from_json(item, f"lesson {n}") for n, item in enumerate(items, 1))
    seen: set[str] = set()
    for n, lesson in enumerate(lessons, 1):
        if lesson.id in seen:
            raise TutorialFileError(f"lesson {n}: the id {lesson.id!r} is used twice")
        seen.add(lesson.id)
    title = _text(fields, "title", "", limit=MAX_SHORT, required=False)
    author = _text(fields, "author", "", limit=MAX_SHORT, required=False)
    return TutorialFile(device, lessons, title, author)


def loads(
    text: str,
    device: str | None = None,
    names: Mapping[str, str] | None = None,
    *,
    most: int = MAX_LESSONS,
) -> TutorialFile:
    """The tutorial in a file's text. With `device`, a file for another app is refused by the
    apps' names from `names` ("this tutorial is for Cauchy, not Noether")."""
    if len(text.encode("utf-8")) > MAX_BYTES:
        raise TutorialFileError(f"the file is larger than {MAX_BYTES // 1000} KB")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise TutorialFileError(
            f"the file is not JSON (line {error.lineno}, column {error.colno}: {error.msg})"
        ) from None
    except RecursionError:
        raise TutorialFileError("the file is nested too deeply") from None
    if device is not None and isinstance(data, dict) and data.get("format") == FORMAT:
        there = data.get("device")
        if isinstance(there, str) and there and there != device:
            known = names or {}
            here_name, there_name = known.get(device, device), known.get(there, there)
            raise TutorialFileError(f"this tutorial is for {there_name}, not {here_name}")
    return from_json(data, most=most)


def load_builtin(text: str, device: str) -> tuple[Lesson, ...]:
    """A device's own lessons, from the `lessons.json` in its package. A fault there is CASSim's
    and is raised as it is (the tests read every built-in file). It may hold more lessons than
    a file a teacher imports."""
    return loads(text, device, most=MAX_BUILTIN).lessons
