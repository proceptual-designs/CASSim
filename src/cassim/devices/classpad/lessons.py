"""The ClassPad's tutorial lessons (SDD-17 section 8.2): the Nspire's first four, by the
ClassPad's own keys and menus.

A lesson names a key by its label (`EXE`) and a menu item by its path from the menu bar
(`Action`, `Advanced`, `solve`). The run of a lesson on the app is in `ui/tutorials.py`.
"""

from __future__ import annotations

from cassim.device.lessons import (
    Challenge,
    Entry,
    Key,
    Lesson,
    Menu,
    Result,
    Start,
    Step,
    Type,
)
from cassim.devices.classpad import menus

EXE = "EXE"
ACTION = "Action"  # the menu a `Menu` act's path starts at


def menu_item(path: tuple[str, ...]) -> menus.Item:
    """The Action menu's item at `path` (which starts with "Action")."""
    if not path or path[0] != ACTION:
        msg = f"not an Action menu path: {path!r}"
        raise LookupError(msg)
    items, found = menus.ACTION, None
    for label in path[1:]:
        found = next((item for item in items if item.label == label), None)
        if found is None:
            msg = f"no menu item {label!r} in {path!r}"
            raise LookupError(msg)
        items = found.items
    if found is None or found.items:
        msg = f"not a command: {path!r}"
        raise LookupError(msg)
    return found


_START = Start()  # Methods settings and an empty Main

FIRST_CALCULATION = Lesson(
    id="first-calculation",
    title="A first calculation",
    category="Getting started",
    course=("methods", "specialist", "general"),
    problem="Add two fractions, read the exact answer, then get its decimal form.",
    start=_START,
    steps=(
        Step(
            "Type 1/3+1/6 in the entry line.",
            (Type("1/3+1/6"),),
            Entry("1/3+1/6"),
            why="The ÷ key types /, as the calculator shows it; Math1's fraction key stacks it.",
        ),
        Step(
            "Press EXE.",
            (Key(EXE),),
            Result("1/2"),
            why="In Standard mode an exact entry gives an exact answer.",
            expect="1/2",
        ),
        Step(
            "Choose Action, Transformation, then approx.",
            (Menu((ACTION, "Transformation", "approx")),),
            Entry("approx("),
            why="approx gives a decimal whatever the mode.",
        ),
        Step(
            "Type ans and close the bracket: ans)",
            (Type("approx(ans)"),),
            Entry("approx(ans)"),
            why="ans is the last answer. It has a key on the Math1 keyboard.",
        ),
        Step("Press EXE.", (Key(EXE),), Result("0.5"), expect="0.5"),
    ),
    challenge=Challenge(
        "Work out 3/4 − 1/8 as an exact fraction.",
        "ans=5/8",
        answer=(Type("3/4-1/8"), Key(EXE)),
    ),
)

LAST_ANSWER = Lesson(
    id="last-answer",
    title="Use the last answer",
    category="Getting started",
    course=("methods", "specialist", "general"),
    problem="Work out 12×15, then divide the answer by 9 without typing it again.",
    start=_START,
    steps=(
        Step("Type 12×15.", (Type("12×15"),), Entry("12×15")),
        Step("Press EXE.", (Key(EXE),), Result("180"), expect="180"),
        Step(
            "Press ÷, then 9. The calculator writes ans/ for you: ans is the last answer.",
            (Type("ans/9"),),
            Entry("ans/9"),
            why="An operator key on an empty line writes ans in front of itself, − too.",
        ),
        Step("Press EXE.", (Key(EXE),), Result("20"), expect="20"),
    ),
    challenge=Challenge(
        "Work out 7×8, then subtract 6 from the answer. Use the last answer.",
        "ans=50",
        answer=(Type("7×8"), Key(EXE), Type("ans-6"), Key(EXE)),
    ),
)

STORE_A_VALUE = Lesson(
    id="store-a-value",
    title="Store and use a value",
    category="Getting started",
    course=("methods", "specialist", "general"),
    problem="Store 5 as a, use it, then delete it.",
    start=_START,
    steps=(
        Step(
            "Type 5⇒a.",
            (Type("5⇒a"),),
            Entry("5⇒a"),
            why="⇒ (on Math1) stores what is on its left in the name on its right.",
        ),
        Step("Press EXE.", (Key(EXE),), Result("5"), expect="5"),
        Step("Type 2×a+1.", (Type("2×a+1"),), Entry("2×a+1")),
        Step("Press EXE.", (Key(EXE),), Result("11"), expect="11"),
        Step(
            "Choose Action, Command, then DelVar.",
            (Menu((ACTION, "Command", "DelVar")),),
            Entry("DelVar "),
            why="A stored value stays until it is deleted, and changes later answers.",
        ),
        Step("Type a.", (Type("DelVar a"),), Entry("DelVar a")),
        Step("Press EXE.", (Key(EXE),), Result("done"), expect="done"),
    ),
    challenge=Challenge(
        "Store 12 as b, then work out b/4.",
        "ans=3",
        answer=(Type("12⇒b"), Key(EXE), Type("b/4"), Key(EXE)),
    ),
)

SOLVE_FROM_THE_MENU = Lesson(
    id="solve-from-the-menu",
    title="Find a command in the menu",
    category="Getting started",
    course=("methods", "specialist"),
    problem="Solve x + 5 = 2 with the solve command from the Action menu.",
    start=_START,
    steps=(
        Step(
            "Choose Action, Advanced, then solve.",
            (Menu((ACTION, "Advanced", "solve")),),
            Entry("solve("),
            why="The menu types the command, so its spelling is right.",
        ),
        Step(
            "Type the equation, a comma, the variable and the bracket: x+5=2,x)",
            (Type("solve(x+5=2,x)"),),
            Entry("solve(x+5=2,x)"),
        ),
        Step("Press EXE.", (Key(EXE),), Result("{x=-3}"), expect="{x=-3}"),
    ),
    challenge=Challenge(
        "Solve 2x + 1 = 7 for x.",
        "ans={x=3}",
        answer=(Type("solve(2×x+1=7,x)"), Key(EXE)),
    ),
)

LESSONS: tuple[Lesson, ...] = (
    FIRST_CALCULATION,
    LAST_ANSWER,
    STORE_A_VALUE,
    SOLVE_FROM_THE_MENU,
)
