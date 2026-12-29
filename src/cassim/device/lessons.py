"""Tutorial lessons for the CAS devices, and the session that runs one (SDD-17 sections 5 to 7).

A lesson is data: steps, each with the route Show me takes (`do`) and the outcome that finishes it
(`done`). The two are separate, so a student who takes another correct route still finishes the
step. A `Session` is asked about every key, menu choice and tap before it acts (the gate), says
what should glow next, and knows the route to replay for Back. It is pure Python with no Flet and
no device: what it needs to know about the calculator it asks through `Calculator`, which each
device implements.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

# ---- key names in a lesson's words --------------------------------------------------------------

# A lesson's words mark a key name in square brackets ("press [ctrl] then [esc]"), and the panel
# draws it as a keycap (SDD-17 section 3.4). They mark code to type in backticks ("type
# `total ← 0`"), and the panel draws it as the device's code editor shows code (Simon,
# 2026-12-20: monospaced and in colour, so the student sees exactly what to type). A bracket or
# backtick meant as itself is written `\[`, `\]` or `\``, as the session's hints write what is
# to be typed or put in a box.
_MARKUP = re.compile(r"\\([\[\]\\`])|\[([^\[\]\\\n]+)\]|`([^`\n]+)`")


@dataclass(frozen=True)
class Run:
    """A piece of a lesson's words: plain text, a key's name, or code to type."""

    text: str
    key: bool = False
    code: bool = False


def marked(text: str) -> tuple[Run, ...]:
    """`text` in runs: the key names its square brackets mark, the code its backticks mark, and
    the words between them."""
    runs: list[Run] = []
    words = ""
    at = 0
    for found in _MARKUP.finditer(text):
        words += text[at : found.start()]
        at = found.end()
        if found.group(1) is not None:
            words += found.group(1)
            continue
        if words:
            runs.append(Run(words))
            words = ""
        if found.group(2) is not None:
            runs.append(Run(found.group(2), key=True))
        else:
            runs.append(Run(found.group(3), code=True))
    words += text[at:]
    if words:
        runs.append(Run(words))
    return tuple(runs)


def unmarked(text: str) -> str:
    """`text` as words alone, the brackets gone: for a screen reader and for comparisons."""
    return "".join(run.text for run in marked(text))


def literal(text: str) -> str:
    """`text` with its brackets and backticks kept as themselves, not read as a key's name or
    as code."""
    return re.sub(r"([\[\]\\`])", r"\\\1", text)


def key_parts(name: str) -> list[str]:
    """The keys of a lesson's key name, in the order they are pressed: `ctrl+right` is two,
    `+` alone (the plus key) one."""
    parts = name.split("+")
    return [name] if len(parts) == 1 or not all(parts) else parts


def key_marks(name: str, face: Callable[[str], str] | None = None) -> str:
    """A key's name marked as one ("[enter]"); a chord such as `ctrl+enter` is pressed one key
    then the other, as on the handheld ("[ctrl] then [enter]"). `face` gives the face each key
    shows on the keypad (`right` is `▶`), so the words name the key the student sees."""
    return " then ".join(f"[{literal(face(part) if face else part)}]" for part in key_parts(name))


# ---- what a step may ask for --------------------------------------------------------------------


@dataclass(frozen=True)
class Key:
    """Press one hard or keypad key, by the device's own name for it."""

    name: str


@dataclass(frozen=True)
class Soft:
    """Press a soft-keyboard key, showing its tab first (the ClassPad)."""

    tab: str
    label: str


@dataclass(frozen=True)
class Menu:
    """Choose from a menu by its labels: `Menu(("Algebra", "Solve"))`. The device looks up the
    numbers, so a lesson cannot name an item that is not there."""

    path: tuple[str, ...]


@dataclass(frozen=True)
class Type:
    """Build this text in the entry line or the focused field, by any keys."""

    text: str


@dataclass(frozen=True)
class Tap:
    """Tap a named place: a toolbar button, a page tab, an application icon, a status word."""

    target: str


@dataclass(frozen=True)
class Fill:
    """Put text in a dialog's field."""

    field: str
    text: str


@dataclass(frozen=True)
class Point:
    """Tap or drag at graph coordinates."""

    x: float
    y: float


type Act = Key | Soft | Menu | Type | Tap | Fill | Point

# ---- when a step is finished --------------------------------------------------------------------


@dataclass(frozen=True)
class Did:
    """The route's last act has been done."""


@dataclass(frozen=True)
class Entry:
    """The entry line holds this text (spaces ignored)."""

    text: str


@dataclass(frozen=True)
class Result:
    """The last result equals this, by the device's symbolic or numeric comparison."""

    text: str


@dataclass(frozen=True)
class Holds:
    """A named check on the document passes (a variable has a value, a function is drawn)."""

    check: str


type Done = Did | Entry | Result | Holds

# ---- lessons ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Start:
    """The document a lesson begins in: the course whose settings it uses, the pages it holds
    and any data in them. The device builds a document from it; nothing is keyed in unseen."""

    course: str = "methods"
    pages: tuple[str, ...] = ("calculator",)
    data: tuple[tuple[str, str], ...] = ()  # (name, value) pairs: variables, columns, functions
    window: tuple[float, float, float, float] | None = None  # a graph's: x min, x max, y min, y max


@dataclass(frozen=True)
class Step:
    say: str  # the instruction
    do: tuple[Act, ...]  # the route Show me takes, and the targets that glow in Guide me
    done: Done = field(default_factory=Did)
    why: str = ""
    expect: str = ""  # what the screen should then show, in the device's output text


@dataclass(frozen=True)
class Challenge:
    """The Test me problem: a task, the named check that passes when it is done, and a model
    answer (the tests run it to prove the check can be passed)."""

    problem: str
    check: str
    answer: tuple[Act, ...] = ()
    hint: str = ""


@dataclass(frozen=True)
class Lesson:
    id: str
    title: str
    topic: str  # one of `TOPICS`
    course: tuple[str, ...]
    problem: str
    start: Start
    steps: tuple[Step, ...]
    challenge: Challenge
    checked: str = ""  # where the route was run on the maker's software, if it has been


# ---- topics -------------------------------------------------------------------------------------

# Every lesson in every app has one of these topics, and the Tutorials box can list one topic's
# lessons (Simon, 2026-12-16). They name mathematics, not a course: CASSim is not tied to the VCE.
# The order is the order the topic choice lists them in.
TOPICS = (
    "Getting started",
    "Number",
    "Algebra",
    "Functions and graphs",
    "Programs",
    "Trigonometry",
    "Calculus",
    "Complex numbers",
    "Matrices and vectors",
    "Sequences",
    "Finance",
    "Probability",
    "Statistics",
    "Other",
)
OTHER = "Other"  # a lesson whose file names no topic CASSim knows
ALL_TOPICS = "All topics"  # the topic choice's first item, which lists every lesson
# The categories older tutorial files gave (decision 0050, before topics), and other words a
# teacher may write, as topics; a topic's own name is found whatever its case
_TOPIC_WORDS = {
    "graphs": "Functions and graphs",
    "functions": "Functions and graphs",
    "vectors": "Matrices and vectors",
    "matrices": "Matrices and vectors",
    "complex": "Complex numbers",
    "trig": "Trigonometry",
    "recursion": "Sequences",
    "recursion and finance": "Finance",
    "bivariate data": "Statistics",
    "memory": "Getting started",
    "settings": "Getting started",
}


def topic_named(text: str) -> str | None:
    """The topic `text` names ("algebra", "Graphs"), or None when it names none."""
    word = " ".join(text.split()).casefold()
    by_name = {topic.casefold(): topic for topic in TOPICS}
    return by_name.get(word) or _TOPIC_WORDS.get(word)


def topic_from_title(title: str) -> tuple[str, str]:
    """A lesson's topic and title from a title written "Topic: Title", as lessons were listed
    before they had topics; `(OTHER, title)` when the title starts with no topic."""
    head, colon, rest = title.partition(":")
    topic = topic_named(head) if colon and rest.strip() else None
    return (topic, rest.strip()) if topic is not None else (OTHER, title)


class Topical(Protocol):
    """A lesson of any app, as the topic choice sees it."""

    @property
    def topic(self) -> str: ...


def topics_in[T: Topical](lessons: Sequence[T]) -> tuple[str, ...]:
    """The topics that have lessons in `lessons`, in the order of `TOPICS`."""
    have = {lesson.topic for lesson in lessons}
    return tuple(topic for topic in TOPICS if topic in have) + tuple(sorted(have - set(TOPICS)))


def in_topic[T: Topical](lessons: Sequence[T], topic: str) -> tuple[T, ...]:
    """The lessons the list shows for the topic chosen: every lesson for "" (All topics), and
    every lesson too when no lesson has that topic (a remembered topic that another calculator
    has no lessons in)."""
    chosen = tuple(lesson for lesson in lessons if lesson.topic == topic)
    return chosen or tuple(lessons)


def route(lesson: Lesson, before: int | None = None) -> list[Act]:
    """Every act of the lesson's route in order, or of the steps before step `before`: what
    Back replays, without drawing, on a document rebuilt from `Start`."""
    steps = lesson.steps if before is None else lesson.steps[:before]
    return [act for step in steps for act in step.do]


# ---- the calculator, as the session sees it -----------------------------------------------------


class Calculator(Protocol):
    """What a session asks of the device. The device answers from its own state."""

    def entry(self) -> str:
        """The text in the entry line or the focused field."""
        ...

    def same_entry(self, got: str, wanted: str) -> bool:
        """Whether two entries are the same entry (`2x` and `2*x`, `a^2` and `a^(2)`). The
        plain rule is `same_entry` below; a device may also read both and compare."""
        ...

    def after_cursor(self) -> str:
        """The part of `entry()` after the cursor ("" at the end): `)` in `solve(|)`."""
        ...

    def typed_so_far(self, got: str, wanted: str, after: str) -> int | None:
        """How far along `wanted` (read by `plain`) the entry is, or None when it has left the
        route. The plain rule is `typed_so_far` below; a device whose templates write their
        own brackets reads past them."""
        ...

    def result(self) -> str | None:
        """The last result's text, or None while the engine is still working it out."""
        ...

    def same_value(self, got: str, expected: str) -> bool:
        """Whether two results are equal, symbolically or numerically."""
        ...

    def holds(self, check: str) -> bool:
        """Whether the named check on the document passes."""
        ...

    def harmless(self, act: Act) -> bool:
        """Whether this act changes nothing a lesson cares about: a caret move, a scroll."""
        ...

    def types(self, act: Act) -> bool:
        """Whether this act types into or edits the entry line (a character key, a template,
        backspace), which a typing step lets through whatever route the student takes."""
        ...


# ---- the session --------------------------------------------------------------------------------


class Mode(StrEnum):
    GUIDE = "guide"  # the student does each step; other acts are refused with a hint
    SHOW = "show"  # the app performs the route
    TEST = "test"  # the gate is open; a check decides


class Verdict(StrEnum):
    NEXT = "next"  # the step's next act: it runs
    HARMLESS = "harmless"  # it runs and the step waits
    REFUSED = "refused"  # it does not run; the session's hint says what to do


class Waiting(StrEnum):
    ACT = "act"  # for the student's next act
    RESULT = "result"  # the route is done; the engine has not answered
    DIFFERS = "differs"  # the engine answered something else: the lesson's fault, not theirs
    FINISHED = "finished"  # every step is done


ESCAPE = "esc"  # the key that is never refused: it closes what is open, as on the device
BACKSPACE = "backspace"
# Store, `:=`, is one key on the handheld (ctrl, then the templates key), so a typing step's
# next character is the pair, not `:` then `=`; a computer keyboard still types it in two.
ASSIGN = ":="


_KEYS = str.maketrans(
    "÷×−·", "/*-*"
)  # what the keypad's operator keys type, as a lesson writes them


def plain(text: str) -> str:
    """An entry as lessons compare it: no spaces, and the keypad's ÷ × − as / * -."""
    return "".join(text.split()).translate(_KEYS)


# Between the statements of a TI-Basic program written on one line, not in `:=` or a text
_SEPARATOR = re.compile(r'"[^"]*"|(:)(?!=)')


@dataclass(frozen=True)
class ProgramLine:
    text: str
    start: int  # where it starts in `plain` of the whole


def program_lines(text: str) -> tuple[ProgramLine, ...]:
    """A program that a step types, as its lines; none for an entry of one line."""
    if "\n" in text:
        ends = [found.start() for found in re.finditer("\n", text)]
    elif re.search(r"=(Func|Prgm):", text):
        ends = [found.start(1) for found in _SEPARATOR.finditer(text) if found[1]]
    else:
        return ()
    starts = [0, *(end + 1 for end in ends)]
    lines = zip(starts, [*ends, len(text)], strict=True)
    return tuple(
        ProgramLine(text[a:b], len(plain(text[:a]))) for a, b in lines if text[a:b].strip()
    )


def same_entry(got: str, wanted: str) -> bool:
    """An entry compared with what the step wants: spaces and the keys' own signs aside."""
    return plain(got) == plain(wanted)


def typed_so_far(got: str, wanted: str, after: str = "") -> int | None:
    """How many of `wanted`'s characters are already before the cursor, spaces aside, or None
    when `got` has left the route. `after` is what `got` has after the cursor: a closing
    bracket a command came with stays where it is while the rest is typed before it."""
    have, want, tail = (plain(text) for text in (got, wanted, after))
    if tail and have.endswith(tail) and len(want) >= len(have):
        before = have[: len(have) - len(tail)]
        if want.startswith(before) and in_order(tail, want[len(before) :]):
            return len(before)  # `[|]` on the way to `[2,-1,2]⇒a`: its `]` comes later
    return len(have) if want.startswith(have) else None


def in_order(part: str, text: str) -> bool:
    """Whether `part`'s characters are all in `text`, in the same order."""
    rest = iter(text)
    return all(char in rest for char in part)


@dataclass(frozen=True)
class Target:
    """What should glow: the route's next act, or for a typing step the next character still
    missing (`char`; `:=` whole), or backspace when the entry has left the route."""

    act: Act
    char: str = ""


class Session:
    """One lesson being worked through. The device asks `allow` before every act, calls `acted`
    after one has run and `settled` when a result arrives or the document changes."""

    def __init__(self, lesson: Lesson, calculator: Calculator, mode: Mode = Mode.GUIDE) -> None:
        self.lesson = lesson
        self.calculator = calculator
        self.mode = mode
        self.step = 0  # the step being done; len(steps) when finished
        self.done_acts = 0  # how far along the step's route
        self.hint = ""
        self.passed: bool | None = None  # Test me: the last Check's answer
        self._differs = False
        self._took_route = False  # the act let through by `took_route` has not yet run
        # Told of every act the gate judges, with its verdict: the Tutorials box over a phone's
        # screen tucks itself away at a key (SDD-17 section 3.3)
        self.on_act: Callable[[Act, Verdict], None] | None = None
        # The face a key shows on the device's keypad, for the hints' words: a lesson names the
        # Nspire's ▶ `right` (SDD-17 section 3.4); a device whose names are its faces leaves it
        self.key_face: Callable[[str], str] | None = None

    # -- where it is ----------------------------------------------------------------------------

    @property
    def finished(self) -> bool:
        return self.step >= len(self.lesson.steps)

    @property
    def current(self) -> Step | None:
        return None if self.finished else self.lesson.steps[self.step]

    @property
    def next_act(self) -> Act | None:
        step = self.current
        if step is None or self.done_acts >= len(step.do):
            return None
        return step.do[self.done_acts]

    @property
    def waiting(self) -> Waiting:
        if self.finished:
            return Waiting.FINISHED
        if self._differs:
            return Waiting.DIFFERS
        return Waiting.ACT if self.next_act is not None else Waiting.RESULT

    def program(self) -> tuple[tuple[str, ...], int]:
        """The program that the step types, as lines, and which is being typed now (-1 when none
        is). None when the step's own words have it all."""
        step = self.current
        typed = [act for act in step.do if isinstance(act, Type)] if step is not None else []
        act = self.next_act if isinstance(self.next_act, Type) else typed[-1] if typed else None
        lines = program_lines(act.text) if act is not None else ()
        if step is None or act is None or all(line.text in unmarked(step.say) for line in lines):
            return (), -1
        now = -1
        if act is self.next_act:
            calculator = self.calculator
            have = calculator.typed_so_far(calculator.entry(), act.text, calculator.after_cursor())
            if have is not None:
                now = sum(line.start <= have for line in lines) - 1
        return tuple(line.text for line in lines), now

    def target(self) -> Target | None:
        """What glows now (Guide me only): nothing while a result is awaited or in Test me."""
        act = self.next_act
        if act is None or self.mode is Mode.TEST:
            return None
        if isinstance(act, Type):
            calculator = self.calculator
            have = calculator.typed_so_far(calculator.entry(), act.text, calculator.after_cursor())
            if have is None:
                return Target(Key(BACKSPACE))
            rest = plain(act.text)[have:]
            if rest.startswith(ASSIGN):  # one key types it on the handheld: ctrl, then ▦
                return Target(act, ASSIGN)
            return Target(act, rest[:1])
        return Target(act)

    # -- the gate -------------------------------------------------------------------------------

    def allow(self, act: Act) -> Verdict:
        """Whether `act` may run. A refusal leaves the calculator as it was and sets `hint`.
        `on_act`, when set, hears of it."""
        verdict = self._allow(act)
        if self.on_act is not None:
            self.on_act(act, verdict)
        return verdict

    def _allow(self, act: Act) -> Verdict:
        self.hint = ""
        if self.mode is Mode.TEST or self.finished:
            return Verdict.HARMLESS
        if act == Key(ESCAPE):
            return Verdict.HARMLESS
        wanted = self.next_act
        if wanted is not None and act == wanted:
            return Verdict.NEXT
        if isinstance(wanted, Type) and self.calculator.types(act):
            return Verdict.HARMLESS  # any route to the same entry
        if self.calculator.harmless(act):
            return Verdict.HARMLESS
        self.hint = self._hint_for(wanted)
        return Verdict.REFUSED

    def took_route(self, act: Act) -> Verdict:
        """`act` does what the rest of the step's route does, by another way the device has
        judged (a tap on the spreadsheet cell the step's arrows lead to): it runs, and when it
        has (`acted`) the route is done. `on_act` hears of it as the step's next act."""
        self.hint = ""
        self._took_route = True
        if self.on_act is not None:
            self.on_act(act, Verdict.NEXT)
        return Verdict.NEXT

    def _hint_for(self, wanted: Act | None) -> str:
        hint = "Wait for the answer."
        match wanted:
            case Key(name):
                hint = f"Press {key_marks(name, self.key_face)}."
            case Soft(tab, label):
                hint = f"On the {tab} keyboard, press {key_marks(label, self.key_face)}."
            case Menu(path):
                hint = "Choose " + literal(" ▸ ".join(path)) + " from the menu."
            case Type(text):
                hint = f"Type {literal(text)}"
            case Tap(target):
                hint = f"Tap {literal(target)}."
            case Fill(name, text):
                hint = f"Put {literal(text)} in {literal(name)}."
            case Point(x, y):
                hint = f"Tap the graph near ({x:g}, {y:g})."
            case None:
                pass
        return hint

    def acted(self, act: Act, verdict: Verdict) -> None:
        """`act` has run. Esc returns to the start of the step; the step's next act moves the
        route on; then the step is finished if its outcome holds."""
        if self.mode is Mode.TEST or self.finished:
            return
        took, self._took_route = self._took_route, False
        if act == Key(ESCAPE) and verdict is not Verdict.NEXT:
            self.done_acts = 0
            return
        step = self.lesson.steps[self.step]
        if verdict is Verdict.NEXT and took:
            self.done_acts = len(step.do)
        elif verdict is Verdict.NEXT and not isinstance(act, Type):
            self.done_acts += 1
        self.settled()

    def settled(self) -> None:
        """The calculator has changed (an act ran, a result arrived): finish what is finished.
        A typing act is done when the entry reads as it asks, by whatever keys."""
        while not self.finished:
            step = self.lesson.steps[self.step]
            act = self.next_act
            if isinstance(act, Type) and self.calculator.same_entry(
                self.calculator.entry(), act.text
            ):
                self.done_acts += 1
                continue
            if not self._outcome(step):
                return
            self.step, self.done_acts, self._differs = self.step + 1, 0, False

    def _outcome(self, step: Step) -> bool:
        route_done = self.done_acts >= len(step.do)
        match step.done:
            case Did():
                return route_done
            case Entry(text):
                return self.calculator.same_entry(self.calculator.entry(), text)
            case Holds(check):
                return self.calculator.holds(check)
            case Result(text):
                got = self.calculator.result()
                if not route_done or got is None:
                    return False
                if self.calculator.same_value(got, text):
                    return True
                self._differs = True  # the route was followed and the engine disagreed
                return False

    def go_on(self) -> None:
        """After "CASSim gave a different answer here": the student moves on regardless."""
        if self.waiting is Waiting.DIFFERS:
            self.step, self.done_acts, self._differs = self.step + 1, 0, False
            self.settled()

    # -- Back, Restart, Test me -----------------------------------------------------------------

    def back(self) -> list[Act]:
        """Back: to the start of this step, or of the one before when already there. Returns the
        acts to replay, without drawing, on a document rebuilt from the lesson's `Start`."""
        if self.done_acts == 0 and self.step > 0:
            self.step -= 1
        self.step = min(self.step, len(self.lesson.steps) - 1)
        self.done_acts, self._differs, self.hint = 0, False, ""
        return route(self.lesson, self.step)

    def restart(self) -> None:
        self.step, self.done_acts, self._differs, self.hint, self.passed = 0, 0, False, "", None

    def check(self) -> bool:
        """Test me's Check: whether the challenge's check passes on the document as it is."""
        self.passed = self.calculator.holds(self.lesson.challenge.check)
        return self.passed


# ---- progress -----------------------------------------------------------------------------------


@dataclass
class Progress:
    """What is kept between visits, in the device's own storage and nowhere else."""

    finished: set[str] = field(default_factory=set)  # lesson ids
    lesson: str = ""  # the open lesson
    step: int = 0
    mode: Mode = Mode.GUIDE
    speed: float = 1.0  # Show me's, 0.5 to 2
    topic: str = ""  # the topic the list shows; "" for All topics

    def to_dict(self) -> dict[str, object]:
        return {
            "finished": sorted(self.finished),
            "lesson": self.lesson,
            "step": self.step,
            "mode": self.mode.value,
            "speed": self.speed,
            "topic": self.topic,
        }

    @classmethod
    def from_dict(cls, data: object) -> Progress:
        """Stored progress read back; anything unreadable is left at its default."""
        out = cls()
        if not isinstance(data, dict):
            return out
        finished = data.get("finished")
        if isinstance(finished, list):
            out.finished = {item for item in finished if isinstance(item, str)}
        lesson, step, mode, speed = (data.get(k) for k in ("lesson", "step", "mode", "speed"))
        if isinstance(lesson, str):
            out.lesson = lesson
        if isinstance(step, int) and not isinstance(step, bool) and step >= 0:
            out.step = step
        if isinstance(mode, str) and mode in set(Mode):
            out.mode = Mode(mode)
        if isinstance(speed, (int, float)) and not isinstance(speed, bool):
            out.speed = min(2.0, max(0.5, float(speed)))
        topic = data.get("topic")
        if isinstance(topic, str) and topic in TOPICS:
            out.topic = topic
        return out
