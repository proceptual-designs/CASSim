"""Pseudocode & Python's tutorials (SDD-17; Simon, 2026-12-18): the shared lesson model on the
Code view. A step asks for a Doc > Examples choice (`Menu`), a button (`Tap`: Run, Step, Back,
First, Last, Trace, Pseudocode, Python) or a line of code (`Type`, done when any line of the
code reads as it asks, spaces aside, so the student types it in their own way); `Holds` names a
check on the app, one of `CHECKS` (or `output:` and the text a line of the Console shows).

Pure Python, no Flet: the app runs the lessons (`cassim.devices.pseudocode.ui.tutorials`).
"""

from __future__ import annotations

from cassim.device.lessons import Challenge, Holds, Lesson, Menu, Start, Step, Tap, Type
from cassim.devices.pseudocode.examples import example

DEVICE_ID = "pseudocode"
# The buttons a step may tap, as the lessons name them
BUTTONS = ("Run", "Step", "Back", "First", "Last", "Trace", "Pseudocode", "Python")
# What a `Holds` may name: "ran" (a run's trace is showing), "first" and "last" (the trace at
# its start or end), "horizontal" and "vertical" (the trace layout), "pseudocode" and "python"
# (the language shown); `and` joins two
CHECKS = ("ran", "first", "last", "horizontal", "vertical", "pseudocode", "python")
OUTPUT = "output:"  # `output:15`: a line of the Console reads 15
LOOP = ("Doc", "Examples", "Intro", "Loop (Fibonacci)")
GCD = ("Doc", "Examples", "Number theory", "GCD and LCM")
EMPTY = Start(course="", pages=("code",))  # the Code pane empty, in Pseudocode

TRACE_A_LOOP = Lesson(
    id="pseudocode.trace-a-loop",
    title="Trace a loop",
    topic="Getting started",
    course=(),
    problem="Load an example, run it, and step through its trace table, in both layouts.",
    start=EMPTY,
    steps=(
        Step(
            "Load the Loop example: choose Doc ▸ Examples ▸ Intro ▸ Loop (Fibonacci).",
            (Menu(LOOP),),
            why="The examples are short programs to try. This one works out Fibonacci numbers.",
        ),
        Step(
            "Press Run.",
            (Tap("Run"),),
            Holds("ran"),
            why="Run runs the whole program at once and keeps every step, so you can go through "
            "them afterwards without running it again. Its output, 89, is in the Console.",
        ),
        Step(
            "Press Step three times.",
            (Tap("Step"), Tap("Step"), Tap("Step")),
            why="Each Step adds a row to the trace table: the line that ran, and the value of "
            "any variable it changed. The line is lit up in the code.",
        ),
        Step(
            "Press Back.",
            (Tap("Back"),),
            why="Back goes one step back: nothing is run again, so the values are the same.",
        ),
        Step(
            "Press Last.",
            (Tap("Last"),),
            Holds("last"),
            why="Last shows the whole table. Look down the b column: 1, 1, 2, 3, 5, 8, ... "
            "each the sum of the two before it.",
        ),
        Step(
            "Press the Trace button in the Trace Table's title.",
            (Tap("Trace"),),
            Holds("horizontal"),
            why="The horizontal layout gives each pass of the loop a column, as a desk check "
            "on paper does: the pattern from pass to pass is easier to see.",
        ),
        Step(
            "Press First, then press Step seven times, until the Loop 1 column is full.",
            (Tap("First"), *(Tap("Step"),) * 7),
            why="The same steps fill the table in the other layout: the first three set up the "
            "variables, the next four are the loop's first pass. Press the Trace button again "
            "to choose another layout.",
        ),
    ),
    challenge=Challenge(
        "Load Doc ▸ Examples ▸ Number theory ▸ GCD and LCM, run it, and show the end of its trace.",
        "ran and last",
        answer=(Menu(GCD), Tap("Run"), Tap("Last")),
        hint="Choose the example from the Doc menu, press Run, then Last.",
    ),
)

WRITE_AND_TRANSLATE = Lesson(
    id="pseudocode.write-and-translate",
    title="Write an algorithm, then see it in Python",
    topic="Getting started",
    course=(),
    problem="Write a short algorithm that adds the numbers 1 to 5, run it, and translate it "
    "into Python and back.",
    start=EMPTY,
    steps=(
        Step(
            "In the Code pane, type `total ← 0`",
            (Type("total ← 0"),),
            why="← stores a value in a variable: total starts at 0. To type ←, type `<-` and it "
            "becomes `←`, or choose ← from the symbol palette (√π).",
        ),
        Step(
            "Start a new line and type `for i from 1 to 5`",
            (Type("for i from 1 to 5"),),
            why="The loop runs its body once for each i: 1, 2, 3, 4 and 5.",
        ),
        Step(
            "On the next line, type `total ← total + i` "
            "(indent it, to show it is part of the loop).",
            (Type("total ← total + i"),),
            why="Each pass adds i to the total so far.",
        ),
        Step(
            "On the next line, type `end for`",
            (Type("end for"),),
            why="`end for` closes the loop: the lines between `for` and `end for` are its body.",
        ),
        Step(
            "On the last line, type `print total`",
            (Type("print total"),),
            why="`print` shows a value in the Console.",
        ),
        Step(
            "Press Run.",
            (Tap("Run"),),
            Holds(OUTPUT + "15"),
            why="1 + 2 + 3 + 4 + 5 = 15. If CASSim reports an error, check the line it names.",
            expect="15",
        ),
        Step(
            "Press Python, at the top of the Code pane.",
            (Tap("Python"),),
            Holds("python"),
            why="The same algorithm in Python: ← is `=`, the loop is `for i in range(1, 6):`, "
            "and the indent marks the loop's body instead of `end for`.",
        ),
        Step(
            "Press Run.",
            (Tap("Run"),),
            Holds(OUTPUT + "15"),
            why="The Python gives the same output and the same trace table.",
            expect="15",
        ),
        Step(
            "Press Pseudocode to go back.",
            (Tap("Pseudocode"),),
            Holds("pseudocode"),
            why="Each translation can be undone: the pseudocode comes back from the Python.",
        ),
    ),
    challenge=Challenge(
        "Write an algorithm that adds the squares 1² to 5² and prints the total, 55. Run it.",
        OUTPUT + "55",
        answer=(
            Type("total ← 0"),
            Type("for i from 1 to 5"),
            Type("total ← total + i^2"),
            Type("end for"),
            Type("print total"),
            Tap("Run"),
        ),
        hint="Change the line that adds i so that it adds `i^2` (or `i²`), then press Run.",
    ),
)

LESSONS: tuple[Lesson, ...] = (TRACE_A_LOOP, WRITE_AND_TRANSLATE)


def example_at(path: tuple[str, ...]) -> str | None:
    """The program a `Menu` path (Doc, Examples, group, label) loads, or None for none."""
    if len(path) != 4 or path[:2] != ("Doc", "Examples"):  # noqa: PLR2004 (the path's shape)
        return None
    return example(path[2], path[3])


def check_parts(check: str) -> list[str]:
    """A check's parts: `ran and last` is two."""
    return [part.strip() for part in check.split(" and ")]


def known_check(check: str) -> bool:
    return all(part in CHECKS or part.startswith(OUTPUT) for part in check_parts(check))
