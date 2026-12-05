"""The ClassPad's tutorial lessons (SDD-17 sections 8.2 and 12), by the ClassPad's own keys,
menus and taps, in Main and in Graph & Table.

A lesson names a key by its label (`EXE`, `▲`), a menu item by its path from the menu bar
(`Action`, `Advanced`, `solve`; `Analysis`, `G-Solve`, `Root`), a tap by the name of the place
(`View Window`, the status bar's `Rad`), and a dialog's field by its label (View Window's two
`max` fields are `xmax` and `ymax`). The run of a lesson on the app is in `ui/tutorials.py`.

`Holds` checks, joined by `;`:

- `ans=text`: the last result; `history=n`: Main holds n entries;
- `status=Standard Real Rad`: the status bar's words after Alg;
- `line=y2`: the Graph Editor's selected line; `drawn=y1`: y1 is ticked and drawn;
  `y1=x^2-4`: y1's expression;
- `window=xmin,xmax,ymin,ymax`: the View Window; `table=start,end,step`: Table Input, with the
  table showing; `cell=0`: the table's selected value, as its foot line shows it;
- `readout=xc=1 yc=-4`: the line under the graph while G-Solve shows an answer.
"""

from __future__ import annotations

from cassim.device.lessons import (
    Challenge,
    Entry,
    Fill,
    Holds,
    Key,
    Lesson,
    Menu,
    Result,
    Soft,
    Start,
    Step,
    Tap,
    Type,
)
from cassim.devices.classpad import gsolve, menus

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
            why="The [÷] key types /, as the calculator shows it; Math1's fraction key stacks it.",
        ),
        Step(
            "Press [EXE].",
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
        Step("Press [EXE].", (Key(EXE),), Result("0.5"), expect="0.5"),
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
        Step("Press [EXE].", (Key(EXE),), Result("180"), expect="180"),
        Step(
            "Press [÷], then [9]. The calculator writes ans/ for you: ans is the last answer.",
            (Type("ans/9"),),
            Entry("ans/9"),
            why="An operator key on an empty line writes ans in front of itself, − too.",
        ),
        Step("Press [EXE].", (Key(EXE),), Result("20"), expect="20"),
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
            why="[⇒] (on Math1) stores what is on its left in the name on its right.",
        ),
        Step("Press [EXE].", (Key(EXE),), Result("5"), expect="5"),
        Step("Type 2×a+1.", (Type("2×a+1"),), Entry("2×a+1")),
        Step("Press [EXE].", (Key(EXE),), Result("11"), expect="11"),
        Step(
            "Choose Action, Command, then DelVar.",
            (Menu((ACTION, "Command", "DelVar")),),
            Entry("DelVar "),
            why="A stored value stays until it is deleted, and changes later answers.",
        ),
        Step("Type a.", (Type("DelVar a"),), Entry("DelVar a")),
        Step("Press [EXE].", (Key(EXE),), Result("done"), expect="done"),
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
        Step("Press [EXE].", (Key(EXE),), Result("{x=-3}"), expect="{x=-3}"),
    ),
    challenge=Challenge(
        "Solve 2x + 1 = 7 for x.",
        "ans={x=3}",
        answer=(Type("solve(2×x+1=7,x)"), Key(EXE)),
    ),
)

SET_UP = Lesson(
    id="set-up-for-your-course",
    title="Set up for your course",
    category="Getting started",
    course=("methods", "specialist", "general"),
    problem="Read the settings on the status bar, and change them with a tap.",
    start=_START,
    steps=(
        Step(
            "Tap Standard on the status bar. It changes to Decimal.",
            (Tap("Standard"),),
            why="Standard gives exact answers such as 1/3; Decimal gives decimals.",
        ),
        Step("Type 1/3.", (Type("1/3"),), Entry("1/3")),
        Step("Press [EXE].", (Key(EXE),), Result("0.3333333333"), expect="0.3333333333"),
        Step(
            "Tap Decimal to go back to Standard.",
            (Tap("Decimal"),),
            why="Methods and Specialist work exactly, so keep Standard there.",
        ),
        Step(
            "Tap Rad. It changes to Deg: angles are now in degrees.",
            (Tap("Rad"),),
            why="Each tap gives the next of Rad, Deg and Gra. The word before it, Real or Cplx, "
            "says whether answers may be complex.",
        ),
        Step("Type sin(30).", (Type("sin(30)"),), Entry("sin(30)")),
        Step("Press [EXE].", (Key(EXE),), Result("1/2"), expect="1/2"),
    ),
    challenge=Challenge(
        "Set the calculator up for General Maths: decimal answers and angles in degrees.",
        "status=Decimal Real Deg",
        answer=(Tap("Standard"), Tap("Rad")),
        hint="Tap the words on the status bar.",
    ),
)

FIX_A_MISTAKE = Lesson(
    id="fix-a-mistake",
    title="Fix a mistake",
    category="Getting started",
    course=("methods", "specialist", "general"),
    problem="Work out 15×12, then change it to 15×13 without typing it all again.",
    start=_START,
    steps=(
        Step("Type 15×12.", (Type("15×12"),), Entry("15×12")),
        Step("Press [EXE].", (Key(EXE),), Result("180"), expect="180"),
        Step(
            "Press [▲]. The entry comes back into the entry line, to be changed.",
            (Key(UP),),
            Entry("15×12"),
            why="Tapping the entry in the history does the same.",
        ),
        Step("Delete the 2 with [⌫] and type 3.", (Type("15×13"),), Entry("15×13")),
        Step(
            "Press [EXE].",
            (Key(EXE),),
            Result("195"),
            why="The entry is worked out again in its place: the history still has one line.",
            expect="195",
        ),
    ),
    challenge=Challenge(
        "Work out 7×8, then change it to 7×9 in its place, so the history has one line.",
        "ans=63;history=1",
        answer=(Type("7×8"), Key(EXE), Key(UP), Type("7×9"), Key(EXE)),
        hint="[▲] brings the last entry back to be changed.",
    ),
)

SOLVE_AN_EQUATION = Lesson(
    id="solve-an-equation",
    title="Solve an equation",
    category="Algebra",
    course=("methods", "specialist"),
    problem="Solve x² − x − 6 = 0, then keep only the positive solution.",
    start=_START,
    steps=(
        Step(
            "Choose Action, Equation/Inequality, then solve.",
            (Menu((ACTION, "Equation/Inequality", "solve")),),
            Entry("solve("),
            why="solve is in Advanced too, and Math1 has a solve( key.",
        ),
        Step(
            "Type the equation, a comma, the variable and the bracket: x^2-x-6=0,x)",
            (Type("solve(x^2-x-6=0,x)"),),
            Entry("solve(x^2-x-6=0,x)"),
        ),
        Step("Press [EXE].", (Key(EXE),), Result("{x=-2,x=3}"), expect="{x=-2,x=3}"),
        Step(
            "Type the same again with |x>0 at the end.",
            (Type("solve(x^2-x-6=0,x)|x>0"),),
            Entry("solve(x^2-x-6=0,x)|x>0"),
            why="[|] (with, on Math3) adds a condition: only solutions with x>0 are kept.",
        ),
        Step("Press [EXE].", (Key(EXE),), Result("{x=3}"), expect="{x=3}"),
    ),
    challenge=Challenge(
        "Solve 2x² + x − 3 = 0 for x.",
        "ans={x=-3/2,x=1}",
        answer=(Type("solve(2x^2+x-3=0,x)"), Key(EXE)),
    ),
)

DEFINE_A_FUNCTION = Lesson(
    id="define-a-function-and-use-it",
    title="Define a function and use it",
    category="Algebra",
    course=("methods", "specialist"),
    problem="Define f(x) = x² − 3x, then work out f(2) and solve f(x) = 4.",
    start=_START,
    steps=(
        Step(
            "Show the Math3 keyboard and press [Define].",
            (Soft("Math3", "Define"),),
            Entry("Define "),
        ),
        Step(
            "Type f(x)=x^2-3x. The [f] key is on Math3 too. The [(] key puts in both brackets, so "
            "press [▶] to leave them before you type =.",
            (Type("Define f(x)=x^2-3x"),),
            Entry("Define f(x)=x^2-3x"),
        ),
        Step(
            "Press [EXE].",
            (Key(EXE),),
            Result("done"),
            why="f stays defined, for every later entry, until it is deleted.",
            expect="done",
        ),
        Step("Type f(2) and press [EXE].", (Type("f(2)"), Key(EXE)), Result("-2"), expect="-2"),
        Step(
            "Type solve(f(x)=4,x), pressing [▶] to leave f's brackets after its x.",
            (Type("solve(f(x)=4,x)"),),
            Entry("solve(f(x)=4,x)"),
        ),
        Step("Press [EXE].", (Key(EXE),), Result("{x=-1,x=4}"), expect="{x=-1,x=4}"),
    ),
    challenge=Challenge(
        "Define p(x) = 2x + 1, then work out p(5).",
        "ans=11",
        answer=(Type("Define p(x)=2x+1"), Key(EXE), Type("p(5)"), Key(EXE)),
    ),
)

EXPAND_AND_FACTORISE = Lesson(
    id="expand-and-factorise",
    title="Expand and factorise",
    category="Algebra",
    course=("methods", "specialist"),
    problem="Expand (x + 3)², then factorise x² − x − 6.",
    start=_START,
    steps=(
        Step(
            "Choose Action, Transformation, then expand.",
            (Menu((ACTION, "Transformation", "expand")),),
            Entry("expand("),
        ),
        Step("Type (x+3)^2)", (Type("expand((x+3)^2)"),), Entry("expand((x+3)^2)")),
        Step("Press [EXE].", (Key(EXE),), Result("x^2+6·x+9"), expect="x^2+6·x+9"),
        Step(
            "Choose Action, Transformation, factor, then factor.",
            (Menu((ACTION, "Transformation", "factor", "factor")),),
            Entry("factor("),
            why="factor has a submenu: rFactor factorises over the reals, with surds.",
        ),
        Step("Type x^2-x-6)", (Type("factor(x^2-x-6)"),), Entry("factor(x^2-x-6)")),
        Step("Press [EXE].", (Key(EXE),), Result("(x+2)·(x-3)"), expect="(x+2)·(x-3)"),
    ),
    challenge=Challenge(
        "Expand (x − 2)(x + 5).",
        "ans=x^2+3·x-10",
        answer=(Type("expand((x-2)(x+5))"), Key(EXE)),
    ),
)

DIFFERENTIATE = Lesson(
    id="differentiate-and-find-a-gradient",
    title="Differentiate and find a gradient",
    category="Calculus",
    course=("methods", "specialist"),
    problem="Differentiate x³ − 2x, then find the gradient where x = 2.",
    start=_START,
    steps=(
        Step(
            "Choose Action, Calculation, then diff.",
            (Menu((ACTION, "Calculation", "diff")),),
            Entry("diff("),
            why="Math2's [d/d■] key gives the same as a template.",
        ),
        Step(
            "Type the expression, a comma, the variable and the bracket: x^3-2x,x)",
            (Type("diff(x^3-2x,x)"),),
            Entry("diff(x^3-2x,x)"),
        ),
        Step("Press [EXE].", (Key(EXE),), Result("3·x^2-2"), expect="3·x^2-2"),
        Step(
            "Type ans|x=2.",
            (Type("ans|x=2"),),
            Entry("ans|x=2"),
            why="[|] (with, on Math3) puts x=2 into the derivative: the gradient at x=2.",
        ),
        Step("Press [EXE].", (Key(EXE),), Result("10"), expect="10"),
    ),
    challenge=Challenge(
        "Find the gradient of y = x² + 4x where x = 1.",
        "ans=6",
        answer=(Type("diff(x^2+4x,x)|x=1"), Key(EXE)),
    ),
)

DEFINITE_INTEGRAL = Lesson(
    id="a-definite-integral",
    title="A definite integral",
    category="Calculus",
    course=("methods", "specialist"),
    problem="Integrate 1/x from 1 to 2: the exact value, then a decimal.",
    start=_START,
    steps=(
        Step(
            "Choose Action, Calculation, then ∫.",
            (Menu((ACTION, "Calculation", "∫")),),
            why="Math2's [∫] key gives the same.",
        ),
        Step(
            "Fill it in: the expression 1/x, the variable x, then the bounds 1 and 2. "
            "In 2D input, [▲] and [▼] go to the upper and lower bounds, or tap a bound's box.",
            (Type("∫(1/x,x,1,2)"),),
            Entry("∫(1/x,x,1,2)"),
        ),
        Step("Press [EXE].", (Key(EXE),), Result("ln(2)"), expect="ln(2)"),
        Step(
            "Choose Action, Transformation, then approx.",
            (Menu((ACTION, "Transformation", "approx")),),
            Entry("approx("),
        ),
        Step("Type ans and close the bracket: ans)", (Type("approx(ans)"),), Entry("approx(ans)")),
        Step("Press [EXE].", (Key(EXE),), Result("0.6931471806"), expect="0.6931471806"),
    ),
    challenge=Challenge(
        "Find the exact value of the integral of x² from 0 to 3.",
        "ans=9",
        answer=(Type("∫(x^2,x,0,3)"), Key(EXE)),
    ),
)

_ON_THE_GRAPH = Start(pages=(GRAPH_PAGE,), data=(("y1", "x^2-2x-3"),))  # drawn

GRAPH_AND_WINDOW = Lesson(
    id="graph-a-function-and-set-the-window",
    title="Graph a function and set the window",
    category="Graphs",
    course=("methods", "specialist"),
    problem="Draw y = x² − 4, then set the window to x from −5 to 5 and y from −5 to 10.",
    start=_START,
    steps=(
        Step(
            "Press [Menu], then tap Graph & Table.",
            (Key("Menu"), Tap("Graph & Table")),
            why="The Graph Editor is above, the graph below.",
        ),
        Step("y1's line is selected. Type x^2-4.", (Type("x^2-4"),), Entry("x^2-4")),
        Step(
            "Press [EXE]. y1 is stored, ticked and drawn.",
            (Key(EXE),),
            Holds("drawn=y1"),
            why="A ticked line is drawn; tap its box to hide it.",
        ),
        Step(
            "Tap View Window (the toolbar's button with sliders). Set xmin to −5 and max to 5.",
            (Tap("View Window"), Fill("xmin", "-5"), Fill("xmax", "5")),
            why="⚙ ▸ View Window opens it too.",
        ),
        Step(
            "Set ymin to −5 and max to 10, then tap OK.",
            (Fill("ymin", "-5"), Fill("ymax", "10"), Tap("OK")),
            Holds("window=-5,5,-5,10"),
            why="The graph is drawn again in the new window.",
        ),
    ),
    challenge=Challenge(
        "Draw y = x³ − 3x as y1, in a window with x from −3 to 3 and y from −5 to 5.",
        "y1=x^3-3x;drawn=y1;window=-3,3,-5,5",
        answer=(
            Key("Menu"),
            Tap("Graph & Table"),
            Type("x^3-3x"),
            Key(EXE),
            Tap("View Window"),
            Fill("xmin", "-3"),
            Fill("xmax", "3"),
            Fill("ymin", "-5"),
            Fill("ymax", "5"),
            Tap("OK"),
        ),
    ),
)

TURNING_POINT = Lesson(
    id="find-a-turning-point-and-the-intercepts",
    title="Find a turning point and the intercepts",
    category="Graphs",
    course=("methods", "specialist"),
    problem="y1 = x² − 2x − 3 is drawn. Find its turning point, its x-intercepts and its "
    "y-intercept.",
    start=_ON_THE_GRAPH,
    steps=(
        Step(
            "Choose Analysis, G-Solve, then Min.",
            (Menu(gsolve_path("min")),),
            Holds("readout=xc=1 yc=-4"),
            why="The turning point is a minimum. The answer is under the graph.",
            expect="xc=1   yc=-4",
        ),
        Step(
            "Choose Analysis, G-Solve, then Root.",
            (Menu(gsolve_path("root")),),
            Holds("readout=xc=-1 yc=0"),
            why="A root is an x-intercept. The leftmost in the window comes first.",
            expect="xc=-1   yc=0",
        ),
        Step(
            "Press [▶] for the next root.",
            (Key(RIGHT),),
            Holds("readout=xc=3 yc=0"),
            why="[◀] goes back to the one before.",
            expect="xc=3   yc=0",
        ),
        Step(
            "Choose Analysis, G-Solve, then y-Intercept.",
            (Menu(gsolve_path("y_intercept")),),
            Holds("readout=xc=0 yc=-3"),
            expect="xc=0   yc=-3",
        ),
    ),
    challenge=Challenge(
        "Change y1 to x² − 6x + 5 and find its turning point.",
        "readout=xc=3 yc=-4",
        answer=(Type("x^2-6x+5"), Key(EXE), Menu(gsolve_path("min"))),
        hint="Type the new rule in y1's line and press [EXE] first.",
    ),
)

WHERE_GRAPHS_MEET = Lesson(
    id="where-two-graphs-meet",
    title="Where two graphs meet",
    category="Graphs",
    course=("methods", "specialist"),
    problem="y1 = x² − 2 is drawn. Draw y = x as well and find where the two meet.",
    start=Start(pages=(GRAPH_PAGE,), data=(("y1", "x^2-2"),)),
    steps=(
        Step(
            "Press [▼] to select y2's line.",
            (Key(DOWN),),
            Holds("line=y2"),
            why="Tapping the line does the same.",
        ),
        Step("Type x.", (Type("x"),), Entry("x")),
        Step("Press [EXE].", (Key(EXE),), Holds("drawn=y2")),
        Step(
            "Choose Analysis, G-Solve, then Intersection.",
            (Menu(gsolve_path("intersection")),),
            Holds("readout=xc=-1 yc=-1"),
            why="With two graphs drawn it asks nothing; with more it asks which two.",
            expect="xc=-1   yc=-1",
        ),
        Step(
            "Press [▶] for the next point.",
            (Key(RIGHT),),
            Holds("readout=xc=2 yc=2"),
            expect="xc=2   yc=2",
        ),
    ),
    challenge=Challenge(
        "Draw y = −x as y2 and find the point where it meets y1 on the left.",
        "y2=-x;readout=xc=-2 yc=2",
        answer=(Key(DOWN), Type("-x"), Key(EXE), Menu(gsolve_path("intersection"))),
    ),
)

TABLE_OF_VALUES = Lesson(
    id="a-table-of-values",
    title="A table of values",
    category="Graphs",
    course=("methods", "specialist"),
    problem="y1 = x² − 2x − 3 is drawn. Make a table of it from x = 0 to 5, and read y1 at x = 3.",
    start=_ON_THE_GRAPH,
    steps=(
        Step(
            "Tap Table input (the toolbar's ✎ button; over the graph it is on the second page, "
            "after ▶). Set Start to 0 and End to 5, keep Step 1, and tap OK.",
            (
                Tap("Table input"),
                Fill("Start", "0"),
                Fill("End", "5"),
                Fill("Step", "1"),
                Tap("OK"),
            ),
            Holds("table=0,5,1"),
            why="The table shows in place of the graph; its first button draws the graph.",
        ),
        Step(
            "y1's first value is selected. Press [▼] to x = 1.",
            (Key(DOWN),),
            Holds("cell=-4"),
            why="The selected value is written in full under the table. y1 is least at x = 1: "
            "the turning point.",
            expect="-4",
        ),
        Step(
            "Press [▼] twice more, to x = 3.",
            (Key(DOWN), Key(DOWN)),
            Holds("cell=0"),
            why="y1 is 0 at x = 3: an x-intercept.",
            expect="0",
        ),
    ),
    challenge=Challenge(
        "Make a table of y1 from x = −3 to 3 in steps of 0.5.",
        "table=-3,3,0.5",
        answer=(
            Tap("Table input"),
            Fill("Start", "-3"),
            Fill("End", "3"),
            Fill("Step", "0.5"),
            Tap("OK"),
        ),
    ),
)

DISTRIBUTIONS = Lesson(
    id="normal-and-binomial-probabilities",
    title="Normal and binomial probabilities",
    category="Probability",
    course=("methods", "specialist"),
    problem="X is normal with mean 100 and standard deviation 15: find Pr(90 < X < 110). Then "
    "Y is binomial with 10 trials and p = 0.2: find Pr(Y ≤ 3).",
    start=_START,
    steps=(
        Step(
            "Choose Action, Distribution/Inv. Dist, Continuous, then normCDf.",
            (Menu((ACTION, "Distribution/Inv. Dist", "Continuous", "normCDf")),),
            Entry("normCDf("),
        ),
        Step(
            "Type 90,110,15,100)",
            (Type("normCDf(90,110,15,100)"),),
            Entry("normCDf(90,110,15,100)"),
            why="The lower bound, the upper bound, then σ before μ.",
        ),
        Step("Press [EXE].", (Key(EXE),), Result("0.4950149249"), expect="0.4950149249"),
        Step(
            "Choose Action, Distribution/Inv. Dist, Discrete, then binomialCDf.",
            (Menu((ACTION, "Distribution/Inv. Dist", "Discrete", "binomialCDf")),),
            Entry("binomialCDf("),
        ),
        Step(
            "Type 0,3,10,0.2)",
            (Type("binomialCDf(0,3,10,0.2)"),),
            Entry("binomialCDf(0,3,10,0.2)"),
            why="From 0 to 3 successes, then the number of trials and the probability.",
        ),
        Step("Press [EXE].", (Key(EXE),), Result("0.8791261184"), expect="0.8791261184"),
    ),
    challenge=Challenge(
        "Y is binomial with 20 trials and p = 0.3. Find Pr(Y = 5).",
        "ans=0.1788630506",
        answer=(Type("binomialPDf(5,20,0.3)"), Key(EXE)),
        hint="binomialPDf gives the chance of exactly one value.",
    ),
)

SIMULTANEOUS = Lesson(
    id="solve-simultaneous-equations",
    title="Solve simultaneous equations",
    category="Algebra",
    course=("methods", "specialist"),
    problem="Solve 2x + y = 7 and x − y = 2 together.",
    start=_START,
    steps=(
        Step(
            "Choose Action, Advanced, then solve.",
            (Menu((ACTION, "Advanced", "solve")),),
            Entry("solve("),
        ),
        Step(
            "Type the equations in { } with a comma between, then the variables in { }: "
            "{2x+y=7,x-y=2},{x,y})",
            (Type("solve({2x+y=7,x-y=2},{x,y})"),),
            Entry("solve({2x+y=7,x-y=2},{x,y})"),
            why="Each equation needs its own = sign. Math3 has the [{ }] key.",
        ),
        Step("Press [EXE].", (Key(EXE),), Result("{x=3,y=1}"), expect="{x=3,y=1}"),
    ),
    challenge=Challenge(
        "Solve x + y = 5 and x − y = 1 together.",
        "ans={x=3,y=2}",
        answer=(Type("solve({x+y=5,x-y=1},{x,y})"), Key(EXE)),
    ),
)

COMPLEX_SOLUTIONS = Lesson(
    id="complex-solutions",
    title="Complex solutions",
    category="Algebra",
    course=("specialist",),
    problem="Solve x² + 2x + 5 = 0 in Real mode, then in Complex mode.",
    start=_START,  # Real, so that the student changes it
    steps=(
        Step(
            "Type solve(x^2+2x+5=0,x).",
            (Type("solve(x^2+2x+5=0,x)"),),
            Entry("solve(x^2+2x+5=0,x)"),
        ),
        Step(
            "Press [EXE].",
            (Key(EXE),),
            Result("No Solution"),
            why="In Real mode only real solutions are given, and there are none.",
            expect="No Solution",
        ),
        Step(
            "Tap Real on the status bar. It changes to Cplx.",
            (Tap("Real"),),
            why="Cplx lets answers be complex. The [i] key is on Math2.",
        ),
        Step("Press [▲] to bring the entry back.", (Key(UP),), Entry("solve(x^2+2x+5=0,x)")),
        Step(
            "Press [EXE].",
            (Key(EXE),),
            Result("{x=-1-2·ⅈ,x=-1+2·ⅈ}"),
            why="The entry is worked out again, now in Complex mode.",
            expect="{x=-1-2·ⅈ,x=-1+2·ⅈ}",
        ),
    ),
    challenge=Challenge(
        "Solve z² + 4 = 0 over the complex numbers.",
        "ans={z=-2·ⅈ,z=2·ⅈ}",
        answer=(Tap("Real"), Type("solve(z^2+4=0,z)"), Key(EXE)),
        hint="Answers can be complex only in Cplx mode.",
    ),
)

LESSONS: tuple[Lesson, ...] = (
    SET_UP,
    FIRST_CALCULATION,
    LAST_ANSWER,
    FIX_A_MISTAKE,
    STORE_A_VALUE,
    SOLVE_FROM_THE_MENU,
    SOLVE_AN_EQUATION,
    DEFINE_A_FUNCTION,
    EXPAND_AND_FACTORISE,
    SIMULTANEOUS,
    DIFFERENTIATE,
    DEFINITE_INTEGRAL,
    GRAPH_AND_WINDOW,
    TURNING_POINT,
    WHERE_GRAPHS_MEET,
    TABLE_OF_VALUES,
    DISTRIBUTIONS,
    COMPLEX_SOLUTIONS,
)
