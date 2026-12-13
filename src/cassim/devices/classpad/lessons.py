"""The ClassPad's tutorial lessons (SDD-17 sections 8.2 and 12), by the ClassPad's own keys,
menus and taps, in Main and in Graph & Table.

A lesson names a key by its label (`EXE`, `▲`), a menu item by its path from the menu bar
(`Action`, `Advanced`, `solve`; `Analysis`, `G-Solve`, `Root`), a tap by the name of the place
(`View Window`, the status bar's `Rad`), and a dialog's field by its label (View Window's two
`max` fields are `xmax` and `ymax`). The run of a lesson on the app is in `ui/tutorials.py`.
The lessons are data in `lessons.json` beside this module, in the tutorial file format
(decision 0050); `VOCABULARY` is what the checker holds a lesson's names against.

`Holds` checks, joined by `;`:

- `ans=text`: the last result; `history=n`: Main holds n entries;
- `status=Standard Real Rad`: the status bar's words after Alg;
- `line=y2`: the Graph Editor's selected line; `drawn=y1`: y1 is on the graph as last drawn;
  `y1=x^2-4`: y1's expression;
- `window=xmin,xmax,ymin,ymax`: the View Window; `table=start,end,step`: Table Input, with the
  table showing; `cell=0`: the table's selected value, as its foot line shows it;
- `readout=xc=1 yc=-4`: the line under the graph while G-Solve shows an answer.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

from cassim.device.lesson_file import load_builtin
from cassim.device.lessons import Lesson, Start
from cassim.device.tutorial_check import Vocabulary
from cassim.device.tutorial_check import check_tutorial as check
from cassim.devices.classpad import gsolve, menus
from cassim.devices.classpad import keyboards as kb

if TYPE_CHECKING:
    from collections.abc import Sequence

EXE = "EXE"
ACTION = "Action"  # the menu a `Menu` act's path starts at
ANALYSIS = "Analysis"  # the Graph window's menu with G-Solve
GRAPH_PAGE = "graph"  # a lesson whose `Start.pages` has it begins in Graph & Table
UP, DOWN, RIGHT = "▲", "▼", "▶"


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


def graph_action(path: tuple[str, ...]) -> str:
    """The G-Solve action at `path` (`Analysis`, `G-Solve`, then its items' labels)."""
    gsolve_label = next(c.label for c in menus.ANALYSIS if c.action == "gsolve")
    if path[:2] != (ANALYSIS, gsolve_label):
        msg = f"not a G-Solve path: {path!r}"
        raise LookupError(msg)
    items: tuple[gsolve.MenuItem, ...] = gsolve.MENU
    action = ""
    for label in path[2:]:
        found = next((item for item in items if label in (item[0], item[1])), None)
        if found is None or action:
            msg = f"no G-Solve item {label!r} in {path!r}"
            raise LookupError(msg)
        first, second = found
        if isinstance(second, tuple):
            items = second
        elif not first:
            msg = f"not built: {path!r}"
            raise LookupError(msg)
        else:
            action = first
    if not action:
        msg = f"not a command: {path!r}"
        raise LookupError(msg)
    return action


def gsolve_path(action: str) -> tuple[str, ...]:
    """The menu path of a G-Solve action (`root` is `Analysis`, `G-Solve`, `Root`)."""
    gsolve_label = next(c.label for c in menus.ANALYSIS if c.action == "gsolve")
    for first, second in gsolve.MENU:
        if isinstance(second, tuple):
            for inner, label in second:
                if inner == action:
                    return (ANALYSIS, gsolve_label, first, label)
        elif first == action:
            return (ANALYSIS, gsolve_label, second)
    msg = f"no G-Solve item {action!r}"
    raise LookupError(msg)


# ---- the lessons --------------------------------------------------------------------------------

# The lessons are data in the tutorial file format (decision 0050), in this package's
# `lessons.json`, in the order the picker lists them; an imported tutorial is read the same way.
DEVICE_ID = "classpad"  # the device a tutorial file for this app names
LESSONS: tuple[Lesson, ...] = load_builtin(
    (Path(__file__).parent / "lessons.json").read_text(encoding="utf-8"), DEVICE_ID
)
_BY_ID = {lesson.id: lesson for lesson in LESSONS}

FIRST_CALCULATION = _BY_ID["first-calculation"]
LAST_ANSWER = _BY_ID["last-answer"]
STORE_A_VALUE = _BY_ID["store-a-value"]
SOLVE_FROM_THE_MENU = _BY_ID["solve-from-the-menu"]
SET_UP = _BY_ID["set-up-for-your-course"]
FIX_A_MISTAKE = _BY_ID["fix-a-mistake"]
SOLVE_AN_EQUATION = _BY_ID["solve-an-equation"]
DEFINE_A_FUNCTION = _BY_ID["define-a-function-and-use-it"]
EXPAND_AND_FACTORISE = _BY_ID["expand-and-factorise"]
DIFFERENTIATE = _BY_ID["differentiate-and-find-a-gradient"]
DEFINITE_INTEGRAL = _BY_ID["a-definite-integral"]
GRAPH_AND_WINDOW = _BY_ID["graph-a-function-and-set-the-window"]
TURNING_POINT = _BY_ID["find-a-turning-point-and-the-intercepts"]
WHERE_GRAPHS_MEET = _BY_ID["where-two-graphs-meet"]
TABLE_OF_VALUES = _BY_ID["a-table-of-values"]
DISTRIBUTIONS = _BY_ID["normal-and-binomial-probabilities"]
SIMULTANEOUS = _BY_ID["solve-simultaneous-equations"]
COMPLEX_SOLUTIONS = _BY_ID["complex-solutions"]


# ---- the checker's view of the ClassPad (decision 0050) -----------------------------------------

# The named checks `LessonRun.holds` answers, `name=value` joined by `;`, and a Graph Editor
# line's expression by its name (`y1=x^2-4`)
CHECKS = ("ans", "history", "status", "line", "drawn", "window", "table", "cell", "readout")
CHECK_JOIN = ";"
_LINE = re.compile(r"y([1-9]|1[0-9]|20)")  # the Graph Editor's lines, y1 to y20
_NUMBERS = {"window": 4, "table": 3}  # how many numbers these checks take, comma-separated
# What `Start.pages` may hold: the calculator page is Main; `graph` starts in Graph & Table
PAGES = frozenset({"calculator", GRAPH_PAGE})


def _labels(*boards: kb.Keyboard) -> set[str]:
    return {key.label for board in boards for row in board.rows for key in row}


def _soft_keys(tab: str) -> set[str]:
    if tab == kb.CATALOG:
        return set()
    return _labels(kb.keyboard(tab), kb.keyboard(tab, capitals=True))


def _key_problem(name: str) -> str:
    fixed = _labels(kb.KEYPAD) | {key.label for key in (*kb.HARD_KEYS, *kb.ICON_PANEL)}
    soft = set().union(*(_soft_keys(tab) for tab in kb.NAMES))
    return "" if name in fixed | soft else f"Cauchy has no key labelled {name!r}"


def _soft_problem(tab: str, label: str) -> str:
    if tab not in kb.NAMES or tab == kb.CATALOG:
        tabs = ", ".join(name for name in kb.NAMES if name != kb.CATALOG)
        return f"Cauchy has no soft keyboard {tab!r} (one of {tabs})"
    return "" if label in _soft_keys(tab) else f"the {tab} keyboard has no key {label!r}"


def _menu_problem(path: tuple[str, ...], start: Start) -> str:
    try:
        if path[:1] == (ANALYSIS,):
            graph_action(path)
        elif not menus.enabled(menu_item(path)):
            return f"{' ▸ '.join(path)!r} is not built yet"
    except LookupError as error:
        return str(error)
    return ""


def _check_problem(check: str) -> str:
    for part in check.split(CHECK_JOIN):
        name, equals, value = part.strip().partition("=")
        if not equals or not value:
            return f"the check {part.strip()!r} needs a value after '='"
        if name not in CHECKS and not _LINE.fullmatch(name):
            known = ", ".join([*CHECKS, "y1 to y20"])
            return f"there is no check {name!r} (checks are {known}, joined by ';')"
        if name == "history" and not value.isdigit():
            return f"'history' takes a whole number of entries, not {value!r}"
        if name in _NUMBERS and not _numbers_problem(value, _NUMBERS[name]):
            return f"'{name}' takes {_NUMBERS[name]} numbers joined by ',', not {value!r}"
    return ""


def _numbers_problem(value: str, count: int) -> bool:
    """Whether `value` is `count` numbers joined by commas (True when it is)."""
    parts = value.split(",")
    try:
        [float(part) for part in parts]
    except ValueError:
        return False
    return len(parts) == count


def _data_problem(data: tuple[tuple[str, str], ...]) -> str:
    """`start.data` names Graph Editor lines, y1 to y20 (Noether's are f1, f2, ...)."""
    for name, _ in data:
        if not _LINE.fullmatch(name):
            return f"{name!r} is not a Graph Editor line of Cauchy's (y1 to y20)"
    return ""


VOCABULARY = Vocabulary(
    app="Cauchy",
    key=_key_problem,
    menu=_menu_problem,
    check=_check_problem,
    pages=PAGES,
    soft=_soft_problem,
    data=_data_problem,
)


def check_tutorial(lessons: Sequence[Lesson]) -> list[str]:
    """What is wrong with `lessons` as Cauchy's (decision 0050): the names they use. Their
    routes are played with the app's views (`ui.tutorials.play`)."""
    return check(lessons, VOCABULARY)
