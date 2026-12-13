"""The interactive tutorials (FR-FX-TUT-001 to -006).

The lessons follow docs/design/tutorials-catalog-fx.md.

A lesson is a list of steps; a step is one or more keypad keys with an instruction and the reason
for it. The student presses every key (Guide Me), watches it played (Show Me), or is given a new
problem and checked on the answer (Test Me). What the screen should show after each step is not
written by hand: `expected_screens` runs the lesson on a headless calculator, so it always matches
what the calculator really does. The lesson answers are checked the same way in the tests.

Pure Python: no Flet. Progress is kept by the view in browser storage; nothing leaves the device.
"""

from __future__ import annotations

import dataclasses
import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

from cassim.devices.scientific import keys as k
from cassim.devices.scientific import layouts, ti, ti_table
from cassim.devices.scientific import values as v
from cassim.devices.scientific.state import ScientificState

TutorialMode = Literal["guide", "show", "test"]
SPEEDS = (0.5, 1.0, 1.5, 2.0)


@dataclass(frozen=True)
class Step:
    keys: tuple[str, ...]
    instruction: str
    why: str = ""


@dataclass(frozen=True)
class Challenge:
    """Test Me: a new problem, and how to tell the student's calculator has the answer."""

    prompt: str
    check: Callable[[ScientificState], bool]
    answer: str  # shown after a wrong check: what the calculator should end with, not the keys
    start: tuple[str, ...] | None = None  # keys pressed (unseen) after a reset; None: the lesson's


@dataclass(frozen=True)
class Lesson:
    id: str
    title: str
    category: str
    problem: str
    steps: tuple[Step, ...]
    answer: str  # the answer line after the last step, as `Display.text` shows it
    challenge: Challenge
    start: tuple[str, ...] = ()  # keys pressed (unseen) after a reset, before step 1
    needs_mode: str = ""  # a mode beyond COMP and STAT that the lesson uses
    dialect: layouts.Dialect = "casio"  # whose key sequences the steps are (layouts.Dialect)

    @property
    def key(self) -> str:
        """Its name in the list of finished lessons: the same lesson on another calculator's
        keys is a different lesson."""
        return self.id if self.dialect in ("casio", "sx2") else f"{self.dialect}.{self.id}"

    @property
    def key_count(self) -> int:
        return sum(len(step.keys) for step in self.steps)

    def prepare(self, state: ScientificState, *, test: bool = False) -> None:
        """Reset the calculator and set it up for step 1 (or for the Test me problem)."""
        state.reset()
        start = self.challenge.start if test and self.challenge.start is not None else self.start
        for key in start:
            state.press(key)


def _ans_close(target: float, rel: float = 1e-6) -> Callable[[ScientificState], bool]:
    def check(state: ScientificState) -> bool:
        if state.result is None or isinstance(state.result, (bool,)):
            return False
        try:
            value = float(v.check(state.variables["Ans"]))
        except v.CalcError:
            return False
        return math.isclose(value, target, rel_tol=rel, abs_tol=1e-9)

    return check


def _answer_is(text: str) -> Callable[[ScientificState], bool]:
    def check(state: ScientificState) -> bool:
        return state.screen == "calc" and state.answer_text() == text

    return check


def _is_number(value: object, target: float) -> bool:
    return isinstance(value, (v.Exact, float, int)) and math.isclose(float(value), target)


def _value_is(target: float) -> Callable[[ScientificState], bool]:
    """The last answer has this value, whatever form the display shows it in (a natural display
    shows 1/2 where a linear one shows 0.5)."""
    return _ans_close(target, rel=1e-9)


def _fixed_to(places: int, value: float) -> Callable[[ScientificState], bool]:
    def check(state: ScientificState) -> bool:
        fixed = state.setup.disp == "Fix" and state.setup.digits == places
        return fixed and _ans_close(value)(state)

    return check


def _angle_then(angle: str, value: float) -> Callable[[ScientificState], bool]:
    return lambda state: state.setup.angle == angle and _ans_close(value)(state)


def _settings_reset_memories_kept(state: ScientificState) -> bool:
    """Judged on the calculator, not the keys: SETUP is back to this calculator's defaults (a
    linear-display calculator's default is LineIO), the mode is COMP, and A and M still hold the
    values stored before the test."""
    return (
        state.setup == state.default_setup()
        and state.mode == "COMP"
        and float(state.variables["A"]) == 5  # noqa: PLR2004
        and float(state.variables["M"]) == 7  # noqa: PLR2004
    )


# Test me for "reset": a different mess (degrees, Fix 2, A = 5, M = 7, STAT data) and a different
# clear (the setup only), so it is like the lesson but not the same.
MESSY = (
    *(k.SHIFT, k.MODE, "3"),  # Deg
    *(k.SHIFT, k.MODE, "6", "2"),  # Fix 2
    *("5", k.SHIFT, k.RCL, k.NEG),  # 5 → A
    *("7", k.SHIFT, k.RCL, k.MPLUS),  # 7 → M
    *(k.MODE, "2", "1", "4", k.EQ, k.AC),  # STAT data
)


def _entries(*numbers: str) -> tuple[Step, ...]:
    """One step per data value: type it, then =."""
    return tuple(
        Step(
            (*tuple(number), k.EQ),
            f"Type {number} and press {{EQ}}.",
            "= stores the value and moves down a row.",
        )
        for number in numbers
    )


def _keys(text: str) -> tuple[str, ...]:
    """Digits and a decimal point as keys."""
    return tuple(k.DOT if ch == "." else ch for ch in text)


def _stat_steps(
    menu: str, item: str, what: str, why: str = "", *, two: bool = False
) -> tuple[Step, ...]:
    names = {"3": "Sum", "4": "Var", "5": "Reg" if two else "MinMax", "6": "MinMax"}
    return (
        Step((k.SHIFT, "1"), "Press {SHIFT 1} to open the STAT menu.", why),
        Step((menu,), f"Press {menu} for {names[menu]}."),
        Step((item, k.EQ), f"Press {item} for {what}, then {{EQ}} to calculate it."),
    )


OPEN_1VAR = (
    Step((k.MODE,), "Press {MODE} to see the calculation modes."),
    Step(("2",), "Press 2 for STAT.", "STAT mode works with lists of data."),
    Step(("1",), "Press 1 for 1-VAR.", "One variable: a single list of numbers."),
)
FREQ_ON = (k.SHIFT, k.MODE, k.DOWN, "3", "1")

LESSONS: tuple[Lesson, ...] = (
    Lesson(
        id="reset",
        title="Resetting the calculator",
        category="Getting started",
        problem="Clear every setting and memory before a test.",
        start=(k.SHIFT, k.MODE, "4", "7", k.MPLUS, k.MODE, "2", "1"),
        steps=(
            Step((k.SHIFT, "9"), "Press {SHIFT 9} to open CLR."),
            Step(("3",), "Press 3 for All.", "All resets the settings and clears every memory."),
            Step((k.EQ,), "Press {EQ} to confirm.", "{AC} would cancel instead."),
            Step((k.AC,), "Press {AC} to go back to the calculation screen."),
        ),
        answer="",
        challenge=Challenge(
            "Someone has changed the settings and left 5 in A and 7 in M. Put the settings back "
            "to their defaults but keep the memories.",
            _settings_reset_memories_kept,
            "the settings reset (COMP mode, default SETUP) with A = 5 and M = 7 kept",
            start=MESSY,
        ),
    ),
    Lesson(
        id="freq",
        title="Turning on the frequency column",
        category="Getting started",
        problem="Switch on the FREQ column for frequency tables.",
        steps=(
            Step((k.SHIFT, k.MODE), "Press {SHIFT MODE} to open SETUP."),
            Step((k.DOWN,), "Press ▼ to see the second page of settings."),
            Step(("3",), "Press 3 for STAT."),
            Step(("1",), "Press 1 for ON.", "Each data row now has a frequency."),
        ),
        answer="",
        challenge=Challenge(
            "The frequency column is on. Turn it off.",
            lambda state: not state.setup.frequency,
            "STAT's frequency setting OFF",
            start=FREQ_ON,
        ),
        start=(),
    ),
    Lesson(
        id="stddev",
        title="Mean and standard deviation (sx and σx)",
        category="Statistics",
        problem="Find the mean and the sample standard deviation of 12, 15, 18, 22, 25.",
        steps=(
            *OPEN_1VAR,
            *_entries("12", "15", "18", "22", "25"),
            Step(
                (k.AC,),
                "Press {AC} to leave the table.",
                "The data stays in memory: STAT stays lit.",
            ),
            *_stat_steps("4", "2", "x̄ (the mean)"),
            *_stat_steps(
                "4",
                "4",
                "sx (the sample standard deviation)",
                "sx divides by n−1; σx, item 3, divides by n.",
            ),
        ),
        answer="5.224940191",
        challenge=Challenge(
            "Find sx for the scores 3, 8, 10, 15.",
            _ans_close(4.966554809),
            "4.966554809",
        ),
    ),
    Lesson(
        id="fivenum",
        title="Five-number summary",
        category="Statistics",
        problem="Find min, Q1, median, Q3 and max of 4, 7, 9, 12, 14, 18, 21, 25.",
        steps=(
            *OPEN_1VAR,
            *_entries("4", "7", "9", "12", "14", "18", "21", "25"),
            Step((k.AC,), "Press {AC} to leave the table."),
            *_stat_steps("5", "1", "minX"),
            *_stat_steps("5", "3", "Q1", "Q1 is the median of the lower half."),
            *_stat_steps("5", "4", "med (the median)"),
            *_stat_steps("5", "5", "Q3", "Q3 is the median of the upper half."),
            *_stat_steps("5", "2", "maxX"),
        ),
        answer="25",
        challenge=Challenge(
            "Find Q1 of 2, 5, 6, 9, 11, 14, 20. (The median is left out of both halves.)",
            _ans_close(5.0),
            "5",
        ),
    ),
    Lesson(
        id="freqtable",
        title="Statistics from a frequency table",
        category="Statistics",
        problem="Scores 1, 2, 3, 4 occur 5, 12, 8 and 3 times. Find n and the mean.",
        start=FREQ_ON,
        steps=(
            *OPEN_1VAR,
            *_entries("1", "2", "3", "4"),
            Step((k.UP,) * 4, "Press ▲ four times to go back to the first row."),
            Step((k.RIGHT,), "Press ▶ to move to the FREQ column."),
            *_entries("5", "12", "8", "3"),
            Step((k.AC,), "Press {AC} to leave the table."),
            *_stat_steps("4", "1", "n, the number of scores"),
            *_stat_steps("4", "2", "x̄, the mean"),
        ),
        answer="2.321428571",
        challenge=Challenge(
            "Scores 0, 1, 2 occur 4, 10 and 6 times. Find the mean.",
            _ans_close(1.1),
            "1.1",
        ),
    ),
    Lesson(
        id="linreg",
        title="Correlation and the regression line",
        category="Bivariate data",
        problem=(
            "Fit y = A + Bx to (2, 5), (4, 9), (6, 12), (8, 17), (10, 20); find r and ŷ at x = 7."
        ),
        steps=(
            Step((k.MODE, "2"), "Press {MODE} then 2 for STAT."),
            Step(("2",), "Press 2 for A+BX, the straight line.", "Two columns: X and Y."),
            *_entries("2", "4", "6", "8", "10"),
            Step((k.UP,) * 5, "Press ▲ five times to go back to the first row."),
            Step((k.RIGHT,), "Press ▶ to move to the Y column."),
            *_entries("5", "9", "12", "17", "20"),
            Step((k.AC,), "Press {AC} to leave the table."),
            *_stat_steps(
                "5",
                "3",
                "r, the correlation coefficient",
                "Reg appears for two-variable data.",
                two=True,
            ),
            *_stat_steps("5", "1", "A, the intercept", two=True),
            *_stat_steps("5", "2", "B, the slope", two=True),
            Step(("7",), "Type 7, the x value to predict from."),
            *_stat_steps("5", "5", "ŷ, the predicted y", two=True),
        ),
        answer="14.5",
        challenge=Challenge(
            "For (1, 3), (2, 5), (3, 8), (4, 9), find the slope B.",
            _ans_close(2.1),
            "2.1",
        ),
    ),
    Lesson(
        id="fractions",
        title="Fractions and S⇔D",
        category="Number",
        problem="Work out 2/3 + 3/4 as a fraction, a decimal and a mixed number.",
        steps=(
            Step(
                (k.FRAC,), "Press {FRAC}, the fraction key.", "The cursor goes into the numerator."
            ),
            Step(("2",), "Type 2."),
            Step((k.DOWN,), "Press ▼ to move to the denominator."),
            Step(("3",), "Type 3."),
            Step((k.RIGHT,), "Press ▶ to leave the fraction."),
            Step((k.ADD,), "Press {ADD}."),
            Step((k.FRAC, "3", k.DOWN, "4"), "Enter 3/4 the same way: fraction, 3, ▼, 4."),
            Step((k.EQ,), "Press {EQ}.", "The answer is a fraction."),
            Step((k.SD,), "Press {SD} to see it as a decimal."),
            Step((k.SHIFT, k.SD), "Press {SHIFT SD} for a mixed number."),
        ),
        answer="1 5⌟12",
        challenge=Challenge("Work out 5/6 − 1/4 as a fraction.", _answer_is("7⌟12"), "7/12"),
    ),
    Lesson(
        id="trig",
        title="Trigonometry",
        category="Trigonometry",
        problem="Find sin 30° as a fraction, then the angle whose sine is 0.5.",
        steps=(
            Step((k.SIN, "3", "0", k.RPAREN), "Press {SIN}, type 30 and close the bracket."),
            Step((k.EQ,), "Press {EQ}.", "The answer is 0.5."),
            Step((k.SD,), "Press {SD} to see it as a fraction: 1/2."),
            Step((k.SHIFT, k.SIN), "Press {SHIFT SIN} for sin⁻¹."),
            Step(("0", k.DOT, "5", k.RPAREN), "Type 0.5 and close the bracket."),
            Step((k.EQ,), "Press {EQ}.", "The angle is in degrees."),
        ),
        answer="30",
        challenge=Challenge("Find cos 60°.", _value_is(0.5), "1/2"),
    ),
    Lesson(
        id="percent",
        title="Percentage increase",
        category="Number",
        problem="Increase $250 by 15%.",
        steps=(
            Step(
                ("2", "5", "0", k.ADD, "2", "5", "0", k.MUL, "1", "5"),
                "Type 250 + 250 × 15.",
                "The increase is 15% of 250, added to 250.",
            ),
            Step((k.SHIFT, k.LPAREN), "Press {SHIFT LPAREN} for %.", "% divides by 100."),
            Step((k.EQ,), "Press {EQ}.", "The new amount is $287.50."),
        ),
        answer="287.5",
        challenge=Challenge("Decrease $80 by 25%.", _ans_close(60.0), "60"),
    ),
    Lesson(
        id="memory",
        title="Storing a value in a variable",
        category="Memory",
        problem="Store 12 × 3 in A, then work out 2A.",
        steps=(
            Step(("1", "2", k.MUL, "3", k.EQ), "Work out 12 × 3."),
            Step((k.SHIFT, k.RCL), "Press {SHIFT RCL} for STO.", "STO lights up."),
            Step((k.NEG,), "Press {NEG}, which has A above it.", "36 is now in A."),
            Step(("2", k.ALPHA, k.NEG), "Type 2, then {ALPHA NEG} to type A."),
            Step((k.EQ,), "Press {EQ}."),
        ),
        answer="72",
        challenge=Challenge("Store 7 in B, then work out B².", _ans_close(49.0), "49"),
    ),
    Lesson(
        id="fix",
        title="Rounding to decimal places (Fix)",
        category="Settings",
        problem="Show 100 ÷ 7 to three decimal places.",
        steps=(
            Step((k.SHIFT, k.MODE), "Press {SHIFT MODE} for SETUP."),
            Step(("6",), "Press 6 for Fix.", "Fix shows every answer to the same places."),
            Step(("3",), "Press 3 for three decimal places.", "FIX lights at the top."),
            Step(("1", "0", "0", k.DIV, "7", k.EQ), "Type 100 ÷ 7 and press {EQ}."),
        ),
        answer="14.286",
        challenge=Challenge(
            "Show 22 ÷ 7 to two decimal places.", _fixed_to(2, 22 / 7), "3.14 in Fix 2"
        ),
    ),
    Lesson(
        id="angle",
        title="Changing the angle unit",
        category="Trigonometry",
        problem="Find sin(π/6) with the angle in radians.",
        steps=(
            Step((k.SHIFT, k.MODE), "Press {SHIFT MODE} for SETUP."),
            Step(("4",), "Press 4 for Rad.", "R lights at the top: angles are in radians."),
            Step(
                (k.SIN, k.SHIFT, k.EXP, k.DIV, "6", k.EQ),
                "Press {SIN}, then {SHIFT EXP} for π, ÷ 6, and {EQ}.",
            ),
        ),
        answer="0.5",
        challenge=Challenge(
            "The calculator is in radians. Change it to degrees and find cos 60°.",
            _angle_then("DEG", 0.5),
            "0.5 with the angle unit in degrees",
            start=(k.SHIFT, k.MODE, "4"),
        ),
    ),
    Lesson(
        id="prime",
        title="Prime factorisation (FACT)",
        category="Number",
        problem="Write 1050 as a product of primes.",
        steps=(
            Step(("1", "0", "5", "0", k.EQ), "Type 1050 and press {EQ}."),
            Step((k.SHIFT, k.DMS), "Press {SHIFT DMS} for FACT."),
        ),
        answer="2×3×5²×7",
        challenge=Challenge("Factorise 360.", _answer_is("2³×3²×5"), "2³×3²×5"),
    ),
    Lesson(
        id="table",
        needs_mode="TABLE",
        title="A table of values",
        category="Functions",
        problem="Tabulate f(x) = x² − 3 for x = 1 to 5.",
        steps=(
            Step((k.MODE, "4"), "Press {MODE} then 4 for TABLE (a CASSim extra mode)."),
            Step((k.ALPHA, k.RPAREN), "Press {ALPHA RPAREN} to type X."),
            Step((k.X2, k.SUB, "3"), "Press {X2}, then {SUB} 3."),
            Step((k.EQ,), "Press {EQ}. The calculator asks for the start."),
            Step(("1", k.EQ), "Type 1 and press {EQ} (start)."),
            Step(("5", k.EQ), "Type 5 and press {EQ} (end)."),
            Step(("1", k.EQ), "Type 1 and press {EQ} (step)."),
            Step((k.DOWN, k.DOWN, k.DOWN), "Press ▼ to scroll down the table."),
        ),
        answer="",
        challenge=Challenge(
            "Make a table of 2X + 1 from 0 to 4 and stop on X = 4.",
            lambda state: (
                state.screen == "table"
                and bool(state.table_rows)
                and float(state.table_rows[state.table_cursor[0]][0]) == 4  # noqa: PLR2004
                and _is_number(state.table_rows[state.table_cursor[0]][1], 9)
            ),
            "the table of 2X + 1 (start 0, end 4, step 1) with the row X = 4 selected",
        ),
    ),
)

LESSONS_BY_ID: dict[str, Lesson] = {lesson.id: lesson for lesson in LESSONS}

# ---- the HP 10s (fx-82MS family) and the Sharp EL-531: the same problems in their own keys ----

DT = "DATA"  # M+ in SD and REG mode (DT), and in STAT mode on the EL-531 (DATA)


def _ms_clear_stats() -> Step:
    return Step(
        (k.SHIFT, k.MODE, "1", k.EQ),
        "Press {SHIFT MODE} (CLR), 1 (Scl) and {EQ} to clear old data.",
        "Always clear the statistics memory before typing new data.",
    )


def _data(*values: str, how: str = "", key: str = "DT") -> tuple[Step, ...]:
    """One step per value (or x,f or x,y pair, written with the key between): type it, then DT."""
    steps = []
    for value in values:
        typed: list[str] = []
        for part in value.split(" "):
            typed.extend(SEPARATORS.get(part, _keys(part)))
        shown = value.replace("STOXY", "(x,y)").replace("TOK:;", ";").replace("COMMA", ",")
        steps.append(
            Step(
                (*typed, DT),
                f"Type {shown} and press {{{DT}}} ({key}).",
                how or "The value is stored; the screen counts the data so far.",
            )
        )
    return tuple(steps)


SEPARATORS: dict[str, tuple[str, ...]] = {
    "STOXY": ("STOXY",),
    "TOK:;": ("TOK:;",),
    "COMMA": (k.SHIFT, k.RPAREN),
}


def _sharp_data(*values: str, how: str = "") -> tuple[Step, ...]:
    return _data(*values, how=how, key="DATA")


def _ms_var(*pages_then_item: str, what: str, why: str = "") -> tuple[Step, ...]:
    """SHIFT S-VAR (or S-SUM), ▶ to the right page, the item, then =."""
    *rights, item = pages_then_item
    menu = "1" if rights and rights[0] == "sum" else "2"
    rights = [r for r in rights if r != "sum"]
    name = "S-SUM" if menu == "1" else "S-VAR"
    steps = [Step((k.SHIFT, menu), f"Press {{SHIFT {menu}}} for {name}.", why)]
    if rights:
        steps.append(
            Step((k.RIGHT,) * len(rights), f"Press ▶ {len(rights)} times for the next page.")
        )
    steps.append(Step((item, k.EQ), f"Press {item} for {what}, then {{EQ}}."))
    return tuple(steps)


def _sharp_recall(token: str, what: str, why: str = "") -> Step:
    return Step(
        (k.RCL, f"TOK:{token}"),
        f"Press {{RCL TOK:{token}}} for {what}.",
        why or "RCL and a statistics key show its value straight away.",
    )


def _same(lesson_id: str, dialect: layouts.Dialect, **changes: object) -> Lesson:
    return dataclasses.replace(LESSONS_BY_ID[lesson_id], dialect=dialect, **changes)


FRACTIONS_LINEAR = (
    Step(("2", k.FRAC, "3"), "Type 2, press {FRAC}, then 3.", "a b/c marks a fraction: 2⌟3."),
    Step((k.ADD, "3", k.FRAC, "4"), "Press {ADD}, then 3 {FRAC} 4."),
    Step((k.EQ,), "Press {EQ}.", "1⌟5⌟12 is the mixed number 1 5/12."),
    Step((k.FRAC,), "Press {FRAC} to see it as a decimal.", "Press it again to go back."),
    Step((k.SHIFT, k.SD), "Press {SHIFT SD} (d/c) for an improper fraction."),
)
TRIG_LINEAR = (
    Step(
        (k.SIN, "3", "0", k.EQ), "Press {SIN}, type 30 and press {EQ}.", "The angle is in degrees."
    ),
    Step((k.SHIFT, k.SIN), "Press {SHIFT SIN} for sin⁻¹."),
    Step(("0", k.DOT, "5", k.EQ), "Type 0.5 and press {EQ}.", "The angle whose sine is 0.5."),
)
MS_MESSY = (
    *(k.MODE, k.MODE, "2"),  # Rad
    *(k.MODE, k.MODE, k.MODE, "1", "2"),  # Fix 2
    *("5", k.SHIFT, k.RCL, k.NEG),  # 5 → A
    *("7", k.SHIFT, k.RCL, k.MPLUS),  # 7 → M
    *(k.MODE, "2", "4", DT),  # SD with data
)
SHARP_MESSY = (
    *(k.SHIFT, k.MODE, "0", "0"),  # FIX
    *("5", "STOXY", k.NEG),  # 5 → A
    *("7", "STOXY", k.MPLUS),  # 7 → M
)


def _memories_cleared_fix_kept(state: ScientificState) -> bool:
    return state.setup.disp == "Fix" and all(
        float(state.variables[name]) == 0 for name in ("A", "M")
    )


MS_LESSONS: tuple[Lesson, ...] = (
    Lesson(
        id="reset",
        title="Resetting the calculator",
        category="Getting started",
        problem="Clear every mode, setting and memory before a test.",
        dialect="ms",
        start=(k.MODE, k.MODE, "2", "7", DT, k.MODE, "2"),
        steps=(
            Step((k.SHIFT, k.MODE), "Press {SHIFT MODE} to open CLR."),
            Step(
                ("3",),
                "Press 3 for All.",
                "All resets the modes and settings and clears every memory.",
            ),
            Step((k.EQ,), "Press {EQ} to confirm.", "{AC} would cancel instead."),
        ),
        answer="",
        challenge=Challenge(
            "Someone has changed the modes and left 5 in A and 7 in M. Put the modes and "
            "settings back but keep the memories.",
            _settings_reset_memories_kept,
            "the modes reset (COMP, default settings) with A = 5 and M = 7 kept",
            start=MS_MESSY,
        ),
    ),
    Lesson(
        id="stddev",
        title="Mean and standard deviation (xσn-1 and xσn)",
        category="Statistics",
        problem="Find the mean and the sample standard deviation of 12, 15, 18, 22, 25.",
        dialect="ms",
        steps=(
            Step((k.MODE,), "Press {MODE} to see the calculation modes."),
            Step(("2",), "Press 2 for SD.", "SD mode works with a list of data."),
            _ms_clear_stats(),
            *_data("12", "15", "18", "22", "25"),
            *_ms_var("1", what="x̄ (the mean)"),
            *_ms_var(
                "3",
                what="xσn-1 (the sample standard deviation, sx)",
                why="xσn-1 divides by n−1; xσn, item 2, divides by n.",
            ),
        ),
        answer="5.224940191",
        challenge=LESSONS_BY_ID["stddev"].challenge,
    ),
    Lesson(
        id="freqtable",
        title="Statistics from a frequency table",
        category="Statistics",
        problem="Scores 1, 2, 3, 4 occur 5, 12, 8 and 3 times. Find n and the mean.",
        dialect="ms",
        steps=(
            Step((k.MODE, "2"), "Press {MODE} then 2 for SD."),
            _ms_clear_stats(),
            *_data(
                "1 TOK:; 5",
                "2 TOK:; 12",
                "3 TOK:; 8",
                "4 TOK:; 3",
                how="{TOK:;} (;) gives the score how many times it occurs.",
            ),
            *_ms_var("sum", "3", what="n, the number of scores"),
            *_ms_var("1", what="x̄, the mean"),
        ),
        answer="2.321428571",
        challenge=LESSONS_BY_ID["freqtable"].challenge,
    ),
    Lesson(
        id="linreg",
        title="Correlation and the regression line",
        category="Bivariate data",
        problem=LESSONS_BY_ID["linreg"].problem,
        dialect="ms",
        steps=(
            Step((k.MODE, "3"), "Press {MODE} then 3 for REG."),
            Step(("1",), "Press 1 for Lin, the straight line y = A + Bx."),
            _ms_clear_stats(),
            *_data(
                "2 COMMA 5",
                "4 COMMA 9",
                "6 COMMA 12",
                "8 COMMA 17",
                "10 COMMA 20",
                how="x , y then DT stores the pair.",
            ),
            *_ms_var(">", ">", "3", what="r, the correlation coefficient"),
            *_ms_var(">", ">", "1", what="A, the intercept"),
            *_ms_var(">", ">", "2", what="B, the slope"),
            Step(("7",), "Type 7, the x value to predict from."),
            *_ms_var(">", ">", ">", "2", what="ŷ, the predicted y"),
        ),
        answer="14.5",
        challenge=LESSONS_BY_ID["linreg"].challenge,
    ),
    Lesson(
        id="fractions",
        title="Fractions and a b/c",
        category="Number",
        problem=LESSONS_BY_ID["fractions"].problem,
        dialect="ms",
        steps=FRACTIONS_LINEAR,
        answer="17⌟12",
        challenge=LESSONS_BY_ID["fractions"].challenge,
    ),
    Lesson(
        id="trig",
        title="Trigonometry in degrees",
        category="Trigonometry",
        problem="Find sin 30°, then the angle whose sine is 0.5.",
        dialect="ms",
        steps=TRIG_LINEAR,
        answer="30",
        challenge=LESSONS_BY_ID["trig"].challenge,
    ),
    Lesson(
        id="percent",
        title="Percentage increase",
        category="Number",
        problem="Increase $250 by 15%.",
        dialect="ms",
        steps=(
            Step(("2", "5", "0", k.MUL, "1", "5"), "Type 250 × 15."),
            Step(
                (k.SHIFT, k.LPAREN, k.EQ), "Press {SHIFT LPAREN EQ} for %.", "15% of 250 is 37.5."
            ),
            Step((k.ADD,), "Press {ADD} to add it on.", "250 + 37.5 = 287.5."),
        ),
        answer="287.5",
        challenge=LESSONS_BY_ID["percent"].challenge,
    ),
    _same("memory", "ms"),
)

SHARP_LESSONS: tuple[Lesson, ...] = (
    Lesson(
        id="reset",
        title="Clearing the memories and settings",
        category="Getting started",
        problem="Clear every memory and setting before a test.",
        dialect="sharp",
        start=(k.SHIFT, k.MODE, "0", "0", "7", "STOXY", k.MPLUS),
        steps=(
            Step(
                ("MCLR",), "Press {MCLR} (M-CLR).", "It offers 0 (the memories) or 1 (everything)."
            ),
            Step(("1",), "Press 1 for RESET."),
            Step((k.EQ,), "Press {EQ} to confirm.", "{AC} would cancel instead."),
        ),
        answer="",
        challenge=Challenge(
            "FIX is on and 5 is in A and 7 in M. Clear the memories but keep FIX.",
            _memories_cleared_fix_kept,
            "A = 0 and M = 0, with FIX still on",
            start=SHARP_MESSY,
        ),
    ),
    Lesson(
        id="stddev",
        title="Mean and standard deviation (sx and σx)",
        category="Statistics",
        problem="Find the mean and the sample standard deviation of 12, 15, 18, 22, 25.",
        dialect="sharp",
        steps=(
            Step((k.MODE,), "Press {MODE}.", "0 is NORMAL and 1 is STAT."),
            Step(("1", "0"), "Press 1 for STAT, then 0 for SD.", "SD works with a list of data."),
            *_sharp_data("12", "15", "18", "22", "25"),
            _sharp_recall("x̄", "x̄, the mean"),
            _sharp_recall("sx", "sx, the sample standard deviation", "σx divides by n; sx by n−1."),
        ),
        answer="5.224940191",
        challenge=LESSONS_BY_ID["stddev"].challenge,
    ),
    Lesson(
        id="freqtable",
        title="Statistics from a frequency table",
        category="Statistics",
        problem="Scores 1, 2, 3, 4 occur 5, 12, 8 and 3 times. Find n and the mean.",
        dialect="sharp",
        steps=(
            Step((k.MODE, "1", "0"), "Press {MODE}, 1 (STAT), 0 (SD)."),
            *_sharp_data(
                "1 STOXY 5",
                "2 STOXY 12",
                "3 STOXY 8",
                "4 STOXY 3",
                how="In STAT mode {STOXY} is (x,y): the score, then how many times it occurs.",
            ),
            _sharp_recall("n", "n, the number of scores"),
            _sharp_recall("x̄", "x̄, the mean"),
        ),
        answer="2.321428571",
        challenge=LESSONS_BY_ID["freqtable"].challenge,
    ),
    Lesson(
        id="linreg",
        title="Correlation and the regression line",
        category="Bivariate data",
        problem=LESSONS_BY_ID["linreg"].problem,
        dialect="sharp",
        steps=(
            Step((k.MODE, "1", "1"), "Press {MODE}, 1 (STAT), 1 (LINE).", "LINE is y = a + bx."),
            *_sharp_data(
                "2 STOXY 5",
                "4 STOXY 9",
                "6 STOXY 12",
                "8 STOXY 17",
                "10 STOXY 20",
                how="x, then {STOXY} (x,y), then y.",
            ),
            _sharp_recall("r", "r, the correlation coefficient"),
            _sharp_recall("regA", "a, the intercept"),
            _sharp_recall("regB", "b, the slope"),
            Step(
                ("7", "TOK:ŷ", k.EQ),
                "Type 7, press {TOK:ŷ} (y′), then {EQ}.",  # noqa: RUF001
                "y′ is ŷ, the predicted y.",  # noqa: RUF001
            ),
        ),
        answer="14.5",
        challenge=LESSONS_BY_ID["linreg"].challenge,
    ),
    Lesson(
        id="fractions",
        title="Fractions and a b/c",
        category="Number",
        problem=LESSONS_BY_ID["fractions"].problem,
        dialect="sharp",
        steps=FRACTIONS_LINEAR,
        answer="17⌟12",
        challenge=LESSONS_BY_ID["fractions"].challenge,
    ),
    Lesson(
        id="trig",
        title="Trigonometry in degrees",
        category="Trigonometry",
        problem="Find sin 30°, then the angle whose sine is 0.5.",
        dialect="sharp",
        steps=TRIG_LINEAR,
        answer="30",
        challenge=LESSONS_BY_ID["trig"].challenge,
    ),
    Lesson(
        id="percent",
        title="Percentage increase",
        category="Number",
        problem="Increase $250 by 15%.",
        dialect="sharp",
        steps=(
            Step(("2", "5", "0", k.ADD, "1", "5"), "Type 250 + 15."),
            Step(
                (k.SHIFT, k.LPAREN, k.EQ),
                "Press {SHIFT LPAREN EQ} for %.",
                "+ 15% adds 15% of 250.",
            ),
        ),
        answer="287.5",
        challenge=LESSONS_BY_ID["percent"].challenge,
    ),
    Lesson(
        id="memory",
        title="Storing a value in a variable",
        category="Memory",
        problem="Store 12 × 3 in A, then work out 2A.",
        dialect="sharp",
        steps=(
            Step(("1", "2", k.MUL, "3", k.EQ), "Work out 12 × 3."),
            Step(
                ("STOXY", k.NEG),
                "Press {STOXY NEG}: STO, then the key with A above it.",
                "36 is now in A.",
            ),
            Step(("2", k.ALPHA, k.NEG), "Type 2, then {ALPHA NEG} to type A."),
            Step((k.EQ,), "Press {EQ}."),
        ),
        answer="72",
        challenge=LESSONS_BY_ID["memory"].challenge,
    ),
)


PI_OVER_6 = (k.SIN, k.SHIFT, k.EXP, k.DIV, "6", k.EQ)  # sin(π÷6

MS_EXTRA: tuple[Lesson, ...] = (
    Lesson(
        id="fix",
        title="Rounding to decimal places (Fix)",
        category="Settings",
        problem="Show 100 ÷ 7 to three decimal places.",
        dialect="ms",
        steps=(
            Step(
                (k.MODE, k.MODE, k.MODE),
                "Press {MODE} three times.",
                "Each press shows the next page: modes, angle units, then Fix, Sci and Norm.",
            ),
            Step(("1",), "Press 1 for Fix."),
            Step(("3",), "Press 3 for three decimal places.", "FIX lights at the top."),
            Step(("1", "0", "0", k.DIV, "7", k.EQ), "Type 100 ÷ 7 and press {EQ}."),
        ),
        answer="14.286",
        challenge=Challenge(
            "Show 22 ÷ 7 to two decimal places.", _fixed_to(2, 22 / 7), "3.14 in Fix 2"
        ),
    ),
    Lesson(
        id="angle",
        title="Changing the angle unit",
        category="Trigonometry",
        problem="Find sin(π/6) with the angle in radians.",
        dialect="ms",
        steps=(
            Step((k.MODE, k.MODE), "Press {MODE} twice for the angle units."),
            Step(("2",), "Press 2 for Rad.", "R lights at the top."),
            Step(PI_OVER_6, "Press {SIN}, then π ({SHIFT EXP}) ÷ 6, and {EQ}."),
        ),
        answer="0.5",
        challenge=Challenge(
            "The calculator is in radians. Change it to degrees and find cos 60°.",
            _angle_then("DEG", 0.5),
            "0.5 with the angle unit in degrees",
            start=(k.MODE, k.MODE, "2"),
        ),
    ),
    Lesson(
        id="pctchange",
        title="Percentage change",
        category="Number",
        problem="A price rose from $60 to $66. By what percentage did it rise?",
        dialect="ms",
        steps=(
            Step(("6", "6", k.SUB, "6", "0"), "Type 66 − 60: the new price minus the old."),
            Step(
                (k.SHIFT, k.LPAREN, k.EQ),
                "Press {SHIFT LPAREN EQ} for %.",
                "The change as a percentage of the old price.",
            ),
        ),
        answer="10",
        challenge=Challenge(
            "A price fell from $80 to $60. What is the percentage change?",
            _ans_close(-25.0),
            "−25",
        ),
    ),
)

SHARP_EXTRA: tuple[Lesson, ...] = (
    Lesson(
        id="fix",
        title="Rounding to decimal places (FIX and TAB)",
        category="Settings",
        problem="Show 100 ÷ 7 to three decimal places.",
        dialect="sharp",
        steps=(
            Step(
                (k.SHIFT, k.MODE, "0", "0"), "Press {SHIFT MODE}, 0 (FSE), 0 (FIX).", "FIX lights."
            ),
            Step(
                (k.SHIFT, k.MODE, "1", "3"),
                "Press {SHIFT MODE}, 1 (TAB), 3.",
                "TAB is the number of places.",
            ),
            Step(("1", "0", "0", k.DIV, "7", k.EQ), "Type 100 ÷ 7 and press {EQ}."),
        ),
        answer="14.286",
        challenge=Challenge(
            "Show 22 ÷ 7 to two decimal places.", _fixed_to(2, 22 / 7), "3.14 in FIX, TAB 2"
        ),
    ),
    Lesson(
        id="angle",
        title="Changing the angle unit with DRG",
        category="Trigonometry",
        problem="Find sin(π/6) with the angle in radians.",
        dialect="sharp",
        steps=(
            Step(("DRG",), "Press {DRG} once.", "DEG changes to RAD at the top of the screen."),
            Step(PI_OVER_6, "Press {SIN}, then {SHIFT EXP} ÷ 6, and {EQ}."),
        ),
        answer="0.5",
        challenge=Challenge(
            "The calculator is in radians. Change it to degrees and find cos 60°.",
            _angle_then("DEG", 0.5),
            "0.5 with the angle unit in degrees",
            start=("DRG",),
        ),
    ),
    Lesson(
        id="drgconv",
        title="Converting degrees to radians",
        category="Trigonometry",
        problem="Convert 90° to radians.",
        dialect="sharp",
        steps=(
            Step(("9", "0"), "Type 90 (in degrees, DEG at the top)."),
            Step(("DRGCONV",), "Press {DRGCONV} (DRG▸).", "90° is π/2 radians, and RAD is now on."),
        ),
        answer="1.570796327",
        challenge=Challenge(
            "Convert 180° to radians.",
            _angle_then("RAD", math.pi),
            "3.141592654 (π), with the angle unit in radians",
        ),
    ),
)


# ---- the TI-30XS and TI-34 MultiView: lists L1 to L3 and 2nd stat (Simon, 2026-12-13) ----------
# No statistics mode: data goes in the lists ([data]), and 2nd stat works it out from the Home
# screen. The results are a list (StatVars): ▼ to an item, enter pastes it, enter again works it
# out. The model is y = ax + b, so a is the slope: the other way round from the Casio's A + Bx.

TI_DATA, TI_STAT, TI_QUIT = "TI_DATA", "TI_STAT", "TI_QUIT"


def _ti_list(*values: str, column: str = "L1") -> tuple[Step, ...]:
    return tuple(
        Step(
            (*_keys(value), k.EQ),
            f"Type {value} and press {{EQ}}.",
            f"enter stores it in {column} and moves down a row." if i == 0 else "",
        )
        for i, value in enumerate(values)
    )


def _ti_pick(item: str, downs: int, what: str, why: str = "") -> tuple[Step, ...]:
    """▼ to a StatVars item, enter to paste it, enter to work it out."""
    moves = (Step((k.DOWN,) * downs, f"Press ▼ {downs} times to {item}.", why),) if downs else ()
    return (
        *moves,
        Step((k.EQ,), f"Press {{EQ}} to paste {item} ({what}) on the Home screen."),
        Step((k.EQ,), "Press {EQ} to work it out."),
    )


TI_CLEAR = (
    Step((TI_DATA,), "Press {TI_DATA} to open the lists L1, L2 and L3."),
    Step(
        (TI_DATA, "4"),
        "Press {TI_DATA} again, then 4 for Clear ALL.",
        "Old data stays in the lists until you clear it.",
    ),
)
TI_STATS_1VAR = (
    Step((TI_STAT,), "Press {TI_STAT} for the STATS menu."),
    Step(("1",), "Press 1 for 1-Var Stats.", "One variable: a single list of numbers."),
)

TI_LESSONS: tuple[Lesson, ...] = (
    Lesson(
        id="stddev",
        title="Mean and standard deviation (Sx and σx)",
        category="Statistics",
        problem="Find the mean and the sample standard deviation of 12, 15, 18, 22, 25.",
        dialect="ti",
        steps=(
            *TI_CLEAR,
            *_ti_list("12", "15", "18", "22", "25"),
            *TI_STATS_1VAR,
            Step(
                (k.DOWN, k.DOWN),
                "Press ▼ twice to CALC.",
                "DATA: L1 is the list; FRQ: ONE counts each value once.",
            ),
            Step((k.EQ,), "Press {EQ} to calculate.", "The results are a list: n, x̄, Sx, σx…"),
            *_ti_pick("Sx", 2, "the sample standard deviation", "Sx divides by n−1; σx by n."),
        ),
        answer="5.224940191",
        challenge=Challenge(
            "Find Sx for the scores 3, 8, 10, 15.",
            _ans_close(4.966554809),
            "4.966554809",
        ),
    ),
    Lesson(
        id="freqtable",
        title="Statistics from a frequency table",
        category="Statistics",
        problem="Scores 1, 2, 3, 4 occur 5, 12, 8 and 3 times. Find n and the mean.",
        dialect="ti",
        steps=(
            *TI_CLEAR,
            *_ti_list("1", "2", "3", "4"),
            Step((k.RIGHT,) + (k.UP,) * 4, "Press ▶, then ▲ four times, to the top of L2."),
            *_ti_list("5", "12", "8", "3", column="L2"),
            *TI_STATS_1VAR,
            Step((k.DOWN,), "Press ▼ to the FRQ row."),
            Step(
                (k.RIGHT, k.RIGHT, k.EQ),
                "Press ▶ twice to L2, then {EQ} to choose it.",
                "FRQ: L2 counts each score as often as L2 says. Left on ONE, the counts are "
                "ignored.",
            ),
            Step((k.EQ,), "Press {EQ} on CALC."),
            *_ti_pick("n", 0, "the number of scores"),
            Step((TI_STAT, "3"), "Press {TI_STAT}, then 3 for StatVars, the results again."),
            *_ti_pick("x̄", 1, "the mean"),
        ),
        answer="2.321428571",
        challenge=Challenge(
            "Scores 0, 1, 2 occur 4, 10 and 6 times. Find the mean.",
            _ans_close(1.1),
            "1.1",
        ),
    ),
    Lesson(
        id="linreg",
        title="Correlation and the regression line",
        category="Bivariate data",
        problem=(
            "Fit y = ax + b to (2, 5), (4, 9), (6, 12), (8, 17), (10, 20); find r and ŷ at x = 7."
        ),
        dialect="ti",
        steps=(
            *TI_CLEAR,
            *_ti_list("2", "4", "6", "8", "10"),
            Step((k.RIGHT,) + (k.UP,) * 5, "Press ▶, then ▲ five times, to the top of L2."),
            *_ti_list("5", "9", "12", "17", "20", column="L2"),
            Step((TI_STAT,), "Press {TI_STAT} for the STATS menu."),
            Step(("2",), "Press 2 for 2-Var Stats.", "xDATA: L1 and yDATA: L2 are already chosen."),
            Step((k.DOWN, k.DOWN, k.EQ), "Press ▼ twice to CALC, then {EQ}."),
            *_ti_pick(
                "a",
                12,
                "the slope",
                "On the TI the line is y = ax + b: a is the slope, b the intercept.",
            ),
            Step((TI_STAT,), "Press {TI_STAT} again.", "3:StatVars shows the results again."),
            Step(("3",), "Press 3 for StatVars."),
            *_ti_pick("r", 14, "the correlation coefficient"),
            Step((TI_STAT, "3"), "Press {TI_STAT}, then 3 for StatVars."),
            Step((k.DOWN,) * 16, "Press ▼ 16 times to y′, the predicted y.", "y′ is ŷ."),  # noqa: RUF001
            Step((k.EQ,), "Press {EQ}: y′( is pasted."),  # noqa: RUF001
            Step(("7", k.RPAREN, k.EQ), "Type 7, press {RPAREN} and {EQ}.", "y′(7) is ŷ at x = 7."),  # noqa: RUF001
        ),
        answer="14.5",
        challenge=Challenge(
            "For (1, 3), (2, 5), (3, 8), (4, 9), find the slope a.",
            _ans_close(2.1),
            "2.1",
        ),
    ),
)


def _ti_table_at(x: float, y: float) -> Callable[[ScientificState], bool]:
    """The TI-30XS's table on screen with the row x = `x` highlighted, where y is `y`."""

    def check(state: ScientificState) -> bool:
        if state.screen != "ti_table":
            return False
        row = state.ti_table_cursor[0]
        found = ti_table.row_values(state, row)
        return found == (x, y)

    return check


TI30_TABLE = Lesson(
    id="table",
    title="A table of values",
    category="Functions",
    problem="Tabulate y = x² − 3 for x = 1 to 5.",
    dialect="ti",
    steps=(
        Step(("TI_TABLE",), "Press {TI_TABLE}.", "y= shows the last function, if there was one."),
        Step(("TI_VAR", k.X2, k.SUB, "3"), "Press {TI_VAR} for x, then {X2}, {SUB} 3."),
        Step((k.EQ,), "Press {EQ}.", "TABLE SETUP asks where to start and how far to step."),
        Step(("1", k.DOWN), "Type 1 for Start and press ▼."),
        Step((k.DOWN, k.DOWN), "Step is already 1 and Auto is chosen: press ▼ twice to OK."),
        Step((k.EQ,), "Press {EQ}.", "x and y in two columns, three rows at a time."),
        Step(
            (k.DOWN,) * 4,
            "Press ▼ to scroll down to x = 5.",
            "The bottom line shows the highlighted value in full.",
        ),
    ),
    answer="",
    challenge=Challenge(
        "Make a table of 2x + 1 from 0 and stop on x = 4.",
        _ti_table_at(4.0, 9.0),
        "the table of 2x + 1 (Start 0, Step 1) with the row x = 4 highlighted",
    ),
)


def _ti34_trig() -> dict[str, Lesson]:
    """The TI-34 has no sin key: sin( and sin⁻¹( are in its trig menu (2nd π)."""
    by_id = {lesson.id: lesson for lesson in TI_CORE}
    trig, angle = by_id["trig"], by_id["angle"]
    return {
        "trig": dataclasses.replace(
            trig,
            steps=(
                Step(("TI_TRIG", "1"), "Press {TI_TRIG} (2nd π) for TRIG, then 1 for sin(."),
                Step(("3", "0", k.RPAREN), "Type 30 and close the bracket."),
                trig.steps[1],
                Step(("TI_TRIG", "4"), "Press {TI_TRIG}, then 4 for sin⁻¹(."),
                trig.steps[3],
            ),
        ),
        "angle": dataclasses.replace(
            angle,
            steps=(
                *angle.steps[:3],
                Step(
                    ("TI_TRIG", "1", k.SHIFT, k.EXP, k.DIV, "6", k.RPAREN, k.EQ),
                    "Press {TI_TRIG}, 1 for sin(, then π, ÷ 6, close the bracket and {EQ}.",
                ),
            ),
        ),
    }


# The TI-30XS only: the TI-34's 1-Var Stats has no quartiles (its guidebook lists none)
TI30_EXTRA: tuple[Lesson, ...] = (
    Lesson(
        id="fivenum",
        title="Five-number summary",
        category="Statistics",
        problem="Find min, Q1, median, Q3 and max of 4, 7, 9, 12, 14, 18, 21, 25.",
        dialect="ti",
        steps=(
            *TI_CLEAR,
            *_ti_list("4", "7", "9", "12", "14", "18", "21", "25"),
            *TI_STATS_1VAR,
            Step((k.DOWN, k.DOWN, k.EQ), "Press ▼ twice to CALC, then {EQ}."),
            Step((k.DOWN,) * 6, "Press ▼ six times to minX, the smallest: 4."),
            Step((k.DOWN,), "Press ▼ for Q1, the median of the lower half: 8."),
            Step((k.DOWN,), "Press ▼ for Med, the median: 13."),
            Step((k.DOWN,), "Press ▼ for Q3, the median of the upper half: 19.5."),
            Step((k.DOWN,), "Press ▼ for maxX, the largest: 25."),
            Step((k.EQ, k.EQ), "Press {EQ} twice to paste maxX and work it out."),
        ),
        answer="25",
        challenge=Challenge(
            "Find Q1 of 2, 5, 6, 9, 11, 14, 20. (The median is left out of both halves.)",
            _ans_close(5.0),
            "5",
        ),
    ),
)


def _ti_defaults_x_kept(state: ScientificState) -> bool:
    """The TI's mode screen back to its defaults (DEG, NORM, FLOAT, MATHPRINT), and x still
    5: put back by hand, not by a reset."""
    defaults = state.setup == state.default_setup() and state.ti_settings == ti.TiSettings()
    return defaults and float(state.variables["x"]) == 5  # noqa: PLR2004


TI_MESSY = (k.MODE, k.RIGHT, k.EQ, k.DOWN, k.DOWN, k.RIGHT, k.RIGHT, k.RIGHT, k.EQ, TI_QUIT)
TI_MODE_FIX3 = (
    Step((k.MODE,), "Press {MODE} for the settings screen.", "Each row is one setting."),
    Step((k.DOWN, k.DOWN), "Press ▼ twice to the FLOAT row."),
    Step(
        (k.RIGHT,) * 4,
        "Press ▶ four times to 3.",
        "FLOAT shows the digits an answer needs; a number fixes the places.",
    ),
    Step((k.EQ,), "Press {EQ} to choose it.", "The brackets move to [3]."),
    Step((TI_QUIT,), "Press {TI_QUIT} to go back to the Home screen."),
)

TI_CORE: tuple[Lesson, ...] = (
    Lesson(
        id="reset",
        title="Resetting the calculator",
        category="Getting started",
        problem="Clear every setting, list and memory before a test.",
        dialect="ti",
        start=TI_MESSY,
        steps=(
            Step(("TI_RESET",), "Press {TI_RESET} (2nd, then 0).", "RESET asks to be sure."),
            Step(("2",), "Press 2 for Yes.", "Settings, lists and variables all go back."),
        ),
        answer="",
        challenge=Challenge(
            "Someone has set RAD and 2 decimal places and stored 5 in x. Put the settings back "
            "on the mode screen, keeping x.",
            _ti_defaults_x_kept,
            "DEG and FLOAT again, with x still 5",
            start=(*TI_MESSY, "5", "TI_STO", "TI_VAR", k.EQ, k.AC),
        ),
    ),
    Lesson(
        id="fractions",
        title="Fractions and f◂▸d",
        category="Number",
        problem="Work out 2/3 + 3/4 as a fraction and as a decimal.",
        dialect="ti",
        steps=(
            Step(("2",), "Type 2."),
            Step(("FRAC",), "Press {FRAC} (n/d).", "The cursor moves to the denominator."),
            Step(("3", k.RIGHT), "Type 3, then ▶ to leave the fraction."),
            Step((k.ADD, "3", "FRAC", "4", k.RIGHT), "Press {ADD}, then 3 n/d 4 the same way."),
            Step(
                (k.EQ,),
                "Press {EQ}.",
                "A fraction: 17/12, or 1 5/12 where mixed numbers are set (TI-34 Un/d).",
            ),
            Step(("TI_FD", k.EQ), "Press {TI_FD} (f◂▸d), then {EQ}, for the decimal."),
        ),
        answer="1.416666667",
        challenge=Challenge("Work out 5/6 − 1/4.", _value_is(7 / 12), "7/12 (0.5833333333)"),
    ),
    Lesson(
        id="trig",
        title="Trigonometry",
        category="Trigonometry",
        problem="Find sin 30°, then the angle whose sine is 0.5.",
        dialect="ti",
        steps=(
            Step((k.SIN, "3", "0", k.RPAREN), "Press {SIN}, type 30 and close the bracket."),
            Step((k.EQ,), "Press {EQ}.", "DEG at the top: the angle is in degrees. sin 30° is ½."),
            Step((k.SHIFT, k.SIN), "Press {SHIFT SIN} for sin⁻¹."),
            Step(("0", k.DOT, "5", k.RPAREN, k.EQ), "Type 0.5, close the bracket, {EQ}."),
        ),
        answer="30",
        challenge=Challenge("Find cos 60°.", _value_is(0.5), "1/2 (0.5)"),
    ),
    Lesson(
        id="percent",
        title="Percentage increase",
        category="Number",
        problem="Increase $250 by 15%.",
        dialect="ti",
        steps=(
            Step(
                ("2", "5", "0", k.ADD, "2", "5", "0", k.MUL, "1", "5"),
                "Type 250 + 250 × 15.",
                "The increase is 15% of 250, added to 250.",
            ),
            Step((k.SHIFT, k.LPAREN), "Press {SHIFT LPAREN} for %.", "% divides by 100."),
            Step((k.EQ,), "Press {EQ}.", "The new amount is $287.50."),
        ),
        answer="287.5",
        challenge=Challenge("Decrease $80 by 25%.", _ans_close(60.0), "60"),
    ),
    Lesson(
        id="memory",
        title="Storing a value in a variable",
        category="Memory",
        problem="Store 12 × 3 in x, then work out 2x.",
        dialect="ti",
        steps=(
            Step(("1", "2", k.MUL, "3"), "Type 12 × 3."),
            Step(("TI_STO",), "Press {TI_STO} (sto▸).", "An arrow → appears."),
            Step(
                ("TI_VAR", k.EQ),
                "Press {TI_VAR} for x, then {EQ}.",
                "Press it again for y, z, t, a, b, c.",
            ),
            Step(("2", "TI_VAR", k.EQ), "Type 2, press {TI_VAR} for x, then {EQ}."),
        ),
        answer="72",
        challenge=Challenge(
            "Store 7 in y, then work out y².",
            _ans_close(49.0),
            "49",
        ),
    ),
    Lesson(
        id="fix",
        title="Rounding to decimal places",
        category="Settings",
        problem="Show 100 ÷ 7 to three decimal places.",
        dialect="ti",
        steps=(*TI_MODE_FIX3, Step(("1", "0", "0", k.DIV, "7", k.EQ), "Type 100 ÷ 7, {EQ}.")),
        answer="14.286",
        challenge=Challenge(
            "Show 22 ÷ 7 to two decimal places.", _fixed_to(2, 22 / 7), "3.14 with 2 places"
        ),
    ),
    Lesson(
        id="angle",
        title="Changing the angle unit",
        category="Trigonometry",
        problem="Find sin(π/6) with the angle in radians.",
        dialect="ti",
        steps=(
            Step((k.MODE,), "Press {MODE} for the settings screen."),
            Step((k.RIGHT, k.EQ), "Press ▶ to RAD, then {EQ} to choose it."),
            Step((TI_QUIT,), "Press {TI_QUIT} for the Home screen.", "RAD shows at the top."),
            Step(
                (k.SIN, k.SHIFT, k.EXP, k.DIV, "6", k.RPAREN, k.EQ),
                "Press {SIN}, then π ({SHIFT EXP}), ÷ 6, close the bracket and {EQ}.",
            ),
        ),
        answer="0.5",
        challenge=Challenge(
            "The calculator is in radians. Change it to degrees and find cos 60°.",
            _angle_then("DEG", 0.5),
            "0.5 with the angle unit in degrees",
            start=(k.MODE, k.RIGHT, k.EQ, TI_QUIT),
        ),
    ),
)


TI34_TRIG = _ti34_trig()


def lessons_for(layout: layouts.Layout, *, table: bool = False) -> tuple[Lesson, ...]:
    """The lessons for a calculator, in its own keys. A lesson for something it does not have
    (TABLE unless that extra is on, quartiles, FACT, the FREQ setting) is not offered."""
    modes = layouts.modes_for(layout, table=table)
    match layout.dialect:
        case "ms":
            return MS_LESSONS + MS_EXTRA
        case "sharp":
            return SHARP_LESSONS + SHARP_EXTRA
        case "ti":
            lessons = TI_CORE[:1] + TI_LESSONS + TI_CORE[1:]  # Simon, 2026-12-13
            if layout.id == ti.TI34:
                return tuple(TI34_TRIG.get(lesson.id, lesson) for lesson in lessons)
            lessons = lessons[:4] + TI30_EXTRA + lessons[4:] + (TI30_TABLE,)
            # The TI-30XS answers 250 + 250 × 15% as 575/2: f◂▸d shows the dollars
            return tuple(
                dataclasses.replace(
                    lesson,
                    steps=(
                        *lesson.steps,
                        Step(("TI_FD", k.EQ), "Press {TI_FD} (f◂▸d), then {EQ}, for $287.50."),
                    ),
                )
                if lesson.id == "percent"
                else lesson
                for lesson in lessons
            )
    return tuple(
        lesson for lesson in LESSONS if not lesson.needs_mode or lesson.needs_mode in modes
    )


def layout_state(layout: layouts.Layout, *, table: bool = False) -> ScientificState:
    """A fresh calculator behind this layout's keys (with the TABLE extra when `table`)."""
    state = ScientificState()
    modes = layouts.modes_for(layout, table=table)
    state.use_layout(modes, linear=layout.linear, dialect=layout.dialect, model=layout.id)
    state.reset()
    return state


def expected_screens(lesson: Lesson, layout: layouts.Layout = layouts.DEFAULT) -> list[str]:
    """What the screen shows after each step, found by running the lesson on that layout."""
    state = layout_state(layout, table=lesson.needs_mode == "TABLE")
    lesson.prepare(state)
    screens = []
    for step in lesson.steps:
        for key in step.keys:
            state.press(key)
        screens.append(state.display().text())
    return screens


def run_lesson(lesson: Lesson, layout: layouts.Layout = layouts.DEFAULT) -> ScientificState:
    """The calculator after every step of a lesson (for tests and Show Me)."""
    state = layout_state(layout, table=lesson.needs_mode == "TABLE")
    lesson.prepare(state)
    for step in lesson.steps:
        for key in step.keys:
            state.press(key)
    return state


_PLACEHOLDER = re.compile(r"\{([^{}]+)\}")


def wording(text: str, layout: layouts.Layout) -> str:
    """Lesson text with each {KEY KEY...} named by that layout's keys ('{SHIFT 9}' is 'SHIFT then
    9' on one calculator and '2nd then 9' on another)."""
    return _PLACEHOLDER.sub(lambda m: layouts.describe(layout, m.group(1).split()), text)


def key_label(key: str) -> str:
    spec = k.KEYS_BY_ID.get(key)
    return spec.label if spec is not None else key


@dataclass
class TutorialSession:
    """Where a student is in a lesson."""

    lesson: Lesson
    mode: TutorialMode = "guide"
    step_index: int = 0
    key_index: int = 0
    history: list[str] = field(default_factory=list)
    wrong: int = 0
    _screens: list[str] | None = None

    @property
    def is_complete(self) -> bool:
        return self.step_index >= len(self.lesson.steps)

    @property
    def current_step(self) -> Step | None:
        return None if self.is_complete else self.lesson.steps[self.step_index]

    @property
    def target_key(self) -> str | None:
        """The key to press next (the one that glows)."""
        step = self.current_step
        return None if step is None else step.keys[self.key_index]

    def expected_screen(self) -> str:
        if self._screens is None:
            self._screens = expected_screens(self.lesson)
        if self.is_complete:
            return self._screens[-1] if self._screens else ""
        return self._screens[self.step_index]

    def press(self, key: str) -> bool:
        """A key the student pressed. True when it was the one asked for (and the lesson moves
        on); False otherwise, and the lesson waits (FR-FX-TUT-003)."""
        target = self.target_key
        if target is None:
            return False
        if key != target:
            self.wrong += 1
            return False
        self.history.append(key_label(key))
        self.wrong = 0
        self.key_index += 1
        step = self.current_step
        assert step is not None
        if self.key_index >= len(step.keys):
            self.step_index += 1
            self.key_index = 0
        return True

    def hint(self) -> str:
        target = self.target_key
        if target is None:
            return ""
        spec = k.KEYS_BY_ID.get(target)
        label = key_label(target)
        spoken = spec.spoken if spec is not None else label
        where = f" ({spoken})" if spoken.lower() != label.lower() else ""
        if self.wrong > 1 and target == k.SHIFT:
            return f"Press SHIFT{where} first: the labels above the keys are its functions."
        return f"Not that one. Press [{label}]{where} to continue, or use Show me."

    def keys_done(self) -> list[str]:
        """Every key the lesson has pressed so far (to rebuild the calculator after Back)."""
        done = [key for step in self.lesson.steps[: self.step_index] for key in step.keys]
        step = self.current_step
        if step is not None:
            done.extend(step.keys[: self.key_index])
        return done

    def remaining_keys(self) -> list[str]:
        step = self.current_step
        if step is None:
            return []
        rest = list(step.keys[self.key_index :])
        rest.extend(key for later in self.lesson.steps[self.step_index + 1 :] for key in later.keys)
        return rest

    def back(self) -> None:
        """Go back to the start of this step, or of the step before if this one has not begun."""
        if self.key_index > 0:
            self.key_index = 0
        elif self.step_index > 0:
            self.step_index -= 1
        self.history = [key_label(key) for key in self.keys_done()]

    def restart(self) -> None:
        self.step_index = 0
        self.key_index = 0
        self.history = []
        self.wrong = 0
