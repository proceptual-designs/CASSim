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
  `summary=y1`: the Summary Table of y1 shows, and `cell` is then its foot line;
- `readout=xc=1 yc=-4`: the line under the graph while G-Solve shows an answer.

In the other applications (a lesson whose `Start.pages` names one, as `OTHER_APPS`
lists them, begins in it; `start.data` may fill Stat Editor lists, `list1`), a number is right
when it rounds to the one written, to its decimal places:

- `list1={12,15,9}`: a Stat Editor list's items;
- `stat=x̄=24`: a row of the results showing (Stat Calculation, a wizard's, the Spreadsheet's);
- `plot=Histogram`: a graph drawn there of this kind (a StatGraph's type, the Sequence graph's
  `connect` or `plot`, a Spreadsheet chart's);
- `box=PMT=-1876.04`: a box on the Financial page showing;
- `term=a5=1276.28`, `term=Σa5=...`: line a's term, or its sum, at n=5 in the Sequence table;
- `sheet=B3=21675`: a Spreadsheet cell as it shows;
- `slider=a=2`: Dynamic Graph's bar for a; `modify=x^2-3`: the formula as Modify has it;
- `verify=2=right`: Verify's mark on line 2 (`right`, `wrong`, `unsure`), in a strip too;
- `row=3=7`: the result of an eActivity page's third row;
- `output=55`: the last line in the Program Output window; `language=python`: what the file in the
  Program Editor is written in. A program is typed in one act, its lines ended by EXE.

NumSolve, DiffEq-Graph and Conics take `box` (`box=x=16.8`), `plot` (DiffEq-Graph's `field 2`, a
field and two curves; a conic's kind, `circle`; Sequence's `cobweb`) and `readout` too. Their
boxes are filled by the letter in front of them, and a strip is opened by its button (`▶ Verify`).
A bar is moved by a tap on its arrow (`a ▶`), or by any other way the student likes.

Another application's menus are named by their labels from its menu bar (`Calc`,
`Regression`, `Linear Reg`); its toolbar buttons and a Financial page's buttons (`PMT`,
`Solve`) are taps; its dialogs' and a Financial page's boxes are filled by name.
"""

from __future__ import annotations

import importlib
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
MODIFY_PATH = (ANALYSIS, "Modify")  # the Graph window's item besides G-Solve's a lesson takes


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
# The other applications' (General and Methods, 2026-12-15)
LOAN_REPAYMENTS = _BY_ID["loan-repayments-with-the-financial-app"]
AMORTISATION = _BY_ID["an-amortisation-table"]
SIMPLE_INTEREST = _BY_ID["simple-interest-and-days-between-dates"]
SUMMARY_STATISTICS = _BY_ID["summary-statistics-in-the-stat-editor"]
LEAST_SQUARES = _BY_ID["a-least-squares-line"]
EXPONENTIAL_MODEL = _BY_ID["fit-an-exponential-model"]
HISTOGRAM_AND_BOX_PLOT = _BY_ID["a-histogram-and-a-box-plot"]
DISTRIBUTION_WIZARD = _BY_ID["probabilities-from-the-distribution-wizard"]
PROPORTION_INTERVAL = _BY_ID["a-confidence-interval-for-a-proportion"]
SEQUENCE_RECURRENCE = _BY_ID["a-recurrence-relation-in-the-sequence-app"]
SEQUENCE_SUMS = _BY_ID["sums-of-a-sequence"]
SPREADSHEET = _BY_ID["spreadsheet-formulas-and-a-graph"]


# ---- the checker's view of the ClassPad (decision 0050) -----------------------------------------

# The named checks `LessonRun.holds` answers, `name=value` joined by `;`, and a Graph Editor
# line's expression by its name (`y1=x^2-4`) and a Stat Editor list's by its (`list1={1,2}`)
CHECKS = ("ans", "history", "status", "line", "drawn", "window", "table", "cell", "readout")
CHECKS += ("stat", "plot", "box", "term", "sheet")  # the other applications'
CHECKS += ("slider", "modify", "verify", "row")  # Dynamic Graph, Modify, Verify and eActivity
CHECKS += ("summary",)  # the Summary Table
CHECKS += ("output", "language")  # the Program application
CHECK_JOIN = ";"
_LINE = re.compile(r"y([1-9]|1[0-9]|20)")  # the Graph Editor's lines, y1 to y20
LIST = re.compile(r"list[1-6]")  # the Stat Editor's lists
TERM = re.compile(r"(Σ?)([abc])(\d+)")  # a Sequence table's term: `a5`, `Σa5`
_NUMBERS = {"window": 4, "table": 3}  # how many numbers these checks take, comma-separated
# These take `name=value`
_NAMED = frozenset({"stat", "box", "term", "sheet", "slider", "verify", "row"})
# The applications with menus, toolbars and boxes of their own, as `Start.pages` names them
OTHER_APPS = ("statistics", "financial", "sequence", "spreadsheet")
OTHER_APPS += ("numsolve", "diffeq", "verify", "conics", "eactivity", "program")
# What `Start.pages` may hold: the calculator page is Main; `graph` starts in Graph & Table;
# another application's name starts in it
PAGES = frozenset({"calculator", GRAPH_PAGE, *OTHER_APPS})


def items(value: str) -> list[str]:
    """A list's items from `start.data` (`{12,15,9}`), as the Stat Editor keeps them."""
    inside = value.strip().removeprefix("{").removesuffix("}")
    return [item.strip() for item in inside.split(",") if item.strip()]


def other_menus(app: str) -> menus.MenuBar:
    """Another application's menu bar, as the lesson's checker reads its paths."""
    # the applications' views hold their menus; they are imported only to check a lesson
    if app == "statistics":
        from cassim.devices.classpad import statistics  # noqa: PLC0415

        return statistics.MENUS
    if app == "financial":
        from cassim.devices.classpad.ui import financial_view  # noqa: PLC0415

        return financial_view.menu_bar()
    if app == "sequence":
        from cassim.devices.classpad import sequence_editor  # noqa: PLC0415
        from cassim.devices.classpad.ui import sequence_view  # noqa: PLC0415

        return sequence_view.menu_bar(sequence_editor.KINDS[0])
    if app in {"numsolve", "diffeq", "verify", "conics", "eactivity"}:
        view = importlib.import_module(f"cassim.devices.classpad.ui.{app}_view")
        bar: menus.MenuBar = view.menu_bar()
        return bar
    if app == "program":  # both its windows' menus: a lesson goes from one to the other
        from cassim.devices.classpad import program_menus  # noqa: PLC0415

        both: dict[str, tuple[menus.Choice, ...]] = {}
        for label, choices in (*program_menus.EDITOR_MENUS, *program_menus.LOADER_MENUS):
            both[label] = both.get(label, ()) + choices
        return tuple(both.items())
    from cassim.devices.classpad.ui import spreadsheet_view  # noqa: PLC0415

    return spreadsheet_view.MENUS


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
    other = next((page for page in start.pages if page in OTHER_APPS), None)
    try:
        if other is not None and path[:1] != (ACTION,):
            menus.action_at(other_menus(other), path)
        elif path == MODIFY_PATH:
            return ""
        elif path[:1] == (ANALYSIS,):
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
        if name not in CHECKS and not _LINE.fullmatch(name) and not LIST.fullmatch(name):
            known = ", ".join([*CHECKS, "y1 to y20", "list1 to list6"])
            return f"there is no check {name!r} (checks are {known}, joined by ';')"
        if name in _NAMED and not value.partition("=")[2]:
            return f"'{name}' takes a name, '=' and a value, not {value!r}"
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
    """`start.data` names Graph Editor lines, y1 to y20 (Noether's are f1, f2, ...), and Stat
    Editor lists, list1 to list6."""
    for name, _ in data:
        if not _LINE.fullmatch(name) and not LIST.fullmatch(name):
            return (
                f"{name!r} is not a Graph Editor line (y1 to y20) or a list (list1 to list6)"
                " of Cauchy's"
            )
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
