"""The Numeric Solver's screen, NumSolve on the application menu (UG ch. 9): the equation, its
letters with a button and a box each, Lower and Upper, and the convergence range at the foot.

EXE in the equation lists its letters; EXE in another box moves to the next. The toolbar's Solve
(Solve ▸ Execute) works the chosen letter out and shows Result with `Left-Right`
(`cassim.devices.classpad.numsolve`).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import flet as ft

from cassim.core.compat.math_source import compile_many_source
from cassim.device.wizard import Field
from cassim.devices.classpad import gsolve
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad import numsolve as model
from cassim.devices.classpad import statistics as stats
from cassim.devices.classpad.menus import Choice
from cassim.devices.classpad.ui.box_view import INVALID, BoxView
from cassim.devices.classpad.ui.statistics_view import computer_dialog

if TYPE_CHECKING:
    from collections.abc import Callable

    from cassim.devices.classpad.ui.app import ClassPadApp, Tool

EQUATION, LOWER, UPPER = "equation", "lower", "upper"  # the boxes besides the letters' (`=x`)
EXECUTE = "Execute"  # the toolbar button's name, as the menu item's: Solve is the menu
CONVERGENCE = "Convergence"
_NAME = "seq99"  # the engine's name while the equation is compiled; nothing stays defined


def menu_bar() -> tuple[tuple[str, tuple[Choice, ...]], ...]:
    """The menus after ⚙ (UG p. 171); greyed: not built."""
    return (
        (
            "Edit",
            (
                Choice("Cut", "cut"),
                Choice("Copy", "copy"),
                Choice("Paste", "paste"),
                Choice("Clear All", "clear_all", rule=True),
            ),
        ),
        ("Solve", (Choice("Execute", "execute"),)),
        (
            "◆",
            (
                Choice("Clear a-z"),
                Choice("Initialize Bound", "bounds"),
                Choice(CONVERGENCE, "convergence"),
            ),
        ),
    )


class NumSolveView(BoxView):
    """The Numeric Solver in a `ClassPadApp`: its part of the screen, its menus and toolbar,
    and what its keys do."""

    def __init__(self, host: ClassPadApp) -> None:
        super().__init__(host, menu_bar())
        self.solver = model.Solver()
        self.focus = EQUATION
        self.result = ""  # the last Result, for a test or a lesson
        self.part = ft.Column([self.toolbar, self.body], spacing=4, expand=True)
        self._make_boxes()

    # ---- drawing ------------------------------------------------------------------------------

    def tools(self) -> list[Tool]:
        from cassim.devices.classpad.ui.app import Tool  # noqa: PLC0415 (the app imports this)

        return [
            Tool(EXECUTE, self.execute, text="Solve"),
            Tool("Main", lambda: self.host.show_app("main"), text="√α"),
        ]

    def names(self) -> list[str]:
        """The boxes shown, in order; a letter's is `=` and the letter."""
        if not self.solver.names:
            return [EQUATION]
        return [EQUATION, *(f"={name}" for name in self.solver.names), LOWER, UPPER]

    def label(self, name: str) -> str:
        return name[1:] if name.startswith("=") else name.capitalize()

    def _text(self, box: str) -> str:
        """What the window holds for a box."""
        if box.startswith("="):
            return self.solver.values.get(box[1:], "")
        return str(getattr(self.solver, box))

    def _make_boxes(self) -> None:
        typed = self.boxes[EQUATION].value if EQUATION in self.boxes else self.solver.equation
        self.boxes = {
            name: self.box(name, (typed or "") if name == EQUATION else self._text(name))
            for name in self.names()
        }

    def draw(self) -> None:
        host, theme = self.host, self.host.theme
        px = host.plan.px if host.device else (lambda value: value)
        size = px(13)
        self.toolbar.visible = not host.device  # on the device, the toolbar shows tools()
        if not host.device:
            self.toolbar.controls = [
                ft.OutlinedButton(content=t.label, on_click=lambda _, act=t.act: act and act())
                for t in self.tools()
            ]
        keyboard = host.keyboard_type()
        for box in self.boxes.values():
            box.keyboard_type = keyboard
            box.text_size, box.color = size, theme.screen_text

        def words(text: str) -> ft.Text:
            return ft.Text(text, size=size, color=theme.screen_text)

        rows: list[ft.Control] = [words("Equation:"), ft.Row([self.boxes[EQUATION]])]
        for name in self.solver.names:
            chosen = name == self.solver.chosen
            rows.append(
                ft.Row(
                    [
                        ft.TextButton(
                            f"{'●' if chosen else '○'} {name}=",
                            tooltip=f"Solve for {name}",
                            on_click=lambda _, name=name: self.host.tap_tool(f"{name}="),
                            width=size * 6,
                            style=ft.ButtonStyle(
                                color=theme.screen_text, padding=ft.Padding.all(px(2))
                            ),
                        ),
                        self.boxes[f"={name}"],
                    ],
                    spacing=4,
                )
            )
        if self.solver.names:
            for name, label in ((LOWER, "Lower="), (UPPER, "Upper=")):
                row: list[ft.Control] = [
                    ft.Container(words(label), width=size * 6),
                    self.boxes[name],
                ]
                rows.append(ft.Row(row, spacing=4))
        rows.append(words(f"{CONVERGENCE}: 1ᴇ-{self.solver.digits}"))
        self.body.controls = rows

    # ---- typing -------------------------------------------------------------------------------

    def _typed(self, name: str, text: str | None) -> None:
        if name.startswith("="):
            self.solver.values[name[1:]] = text or ""
        elif name != EQUATION:  # the equation is stored by EXE
            setattr(self.solver, name, text or "")
        self.host.lesson_moved()

    def choose(self, name: str) -> None:
        """A letter's button: the one to solve for."""
        self.solver.chosen = name
        self.host.refresh()

    def exe(self) -> None:
        """EXE: the equation stored and its letters listed, or the cursor to the next box."""
        if self.focus == EQUATION and not self.store():
            return
        self._step_focus(1)

    def store(self) -> bool:
        """The equation as it stands; False, with a message, if it will not do."""
        text = (self.boxes[EQUATION].value or "").strip()
        if text and text == self.solver.equation:
            return True
        try:
            self.solver.store(text, self._known())
        except ValueError as error:
            self.host.shell.notice(gsolve.ERROR_TITLE, str(error))
            return False
        self._make_boxes()
        self.host.refresh()
        return True

    def _known(self) -> dict[str, str]:
        """Main's variables that hold a number: where a new letter starts."""
        rows = self.calculator.session.variables()
        return {
            row.name: row.text
            for row in rows
            if not row.is_function and stats.number(row.text) is not None
        }

    def press(self, key: kb.Key) -> bool:
        if self.focus not in self.boxes:
            self.focus = EQUATION
        return super().press(key)

    # ---- a lesson open (`ui.tutorials`) --------------------------------------------------------

    def lesson_taps(self) -> dict[str, Callable[[], object]]:
        """The letters' buttons."""
        return {f"{n}=": lambda n=n: self.choose(n) for n in self.solver.names}

    # ---- the menus ------------------------------------------------------------------------------

    def menu(self, action: str) -> None:
        if action == "execute":
            self.execute()
            return
        if action == "convergence":
            self.open_convergence()
            return
        if action == "clear_all":
            self.solver = model.Solver()
            self.focus, self.boxes = EQUATION, {}
            self._make_boxes()
        elif action == "bounds":
            self.solver.lower, self.solver.upper = model.LOWER, model.UPPER
            self._make_boxes()
        else:
            self.edit(action)
        self.host.refresh()

    def open_convergence(self) -> object:
        """◆ ▸ Convergence: n of the range 1ᴇ-n, from 1 to 13 (UG p. 172)."""
        fields = (Field("digits", "1ᴇ-n, n", str(self.solver.digits)),)

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            text = values["digits"].strip()
            digits = int(text) if text.isdecimal() else 0
            if not model.LEAST_DIGITS <= digits <= model.MOST_DIGITS:
                return f"A whole number from {model.LEAST_DIGITS} to {model.MOST_DIGITS}"

            def use() -> None:
                self.solver.digits = digits
                self.host.refresh()

            return use

        if self.host.device:
            return self.host.open_screen(
                CONVERGENCE, fields, check, elsewhere=lambda _: self.open_convergence()
            )
        return computer_dialog(self.host, CONVERGENCE, fields, check)

    # ---- working out ----------------------------------------------------------------------------

    def execute(self) -> None:
        """Solve: an equation typed but not stored is stored first."""
        if not self.calculator.busy and self.store():
            self.host.page.run_task(self.work_out)

    async def work_out(self) -> bool:
        """The chosen letter worked out, shown and put in its box; False (a message shown) if
        it cannot be."""
        solver, chosen = self.solver, self.solver.chosen
        try:
            texts = {name: solver.values[name] for name in solver.names}
            texts[chosen] = texts[chosen].strip() or "0"  # only where the search starts
            given = {name: await self._value(text) for name, text in texts.items()}
            low = model.bound(await self._number(solver.lower), solver.lower)
            high = model.bound(await self._number(solver.upper), solver.upper)
            if low is None or high is None:
                raise ValueError(INVALID)
            residual = await self._residual(given)
            root = model.solve(residual, given[chosen], low, high, solver.digits)
        except ValueError as error:
            self.host.shell.notice(gsolve.ERROR_TITLE, str(error))
            self.host.refresh()
            return False
        text = f"{root:.15g}".replace("e+", "ᴇ").replace("e", "ᴇ")
        self._put(f"={chosen}", text)
        self.result = f"{chosen}={stats.shown(root)}\nLeft-Right={stats.shown(residual(root))}"
        kept = await self._keep(texts | {chosen: text})
        self.result += f"\nNow in Main: {kept}" if kept else ""
        self.host.show_answer("Result", self.result)
        self.host.refresh()
        return True

    async def _keep(self, texts: dict[str, str]) -> str:
        """The letters are Main's own variables (a strip's are its page's), as on the device
        (check 7, BE2); those that changed are named under the answer, since x then has a value
        everywhere."""
        before, changed = self._known(), list[str]()
        for name, text in texts.items():
            if before.get(name) == text:
                continue
            await self.host.store_variable(name, text, self.calculator)
            if (now := self._known().get(name)) != before.get(name):
                changed.append(f"{name}={now}")
        return ", ".join(changed)

    async def _residual(self, given: dict[str, float]) -> model.Residual:
        """Left - Right as a function of the chosen letter, the others at their values."""
        others = [name for name in self.solver.names if name != "x"]
        source, error = await self.calculator.define_graph(
            _NAME, model.residual(self.solver.equation), "x", ",".join(others) or "y"
        )
        if source is None:
            raise ValueError(error or INVALID)
        order = ["x", *(others or ["y"])]
        compiled = compile_many_source(source, len(order))
        values = [given.get(name, 0.0) for name in order]
        at = order.index(self.solver.chosen)

        def residual(value: float) -> float:
            return float(compiled(*values[:at], value, *values[at + 1 :]))

        return residual

    async def _value(self, text: str) -> float:
        found = await self._number(text)
        if found is None:
            raise ValueError(INVALID)
        return found

    async def _number(self, text: str) -> float | None:
        """A box's number; None for a bound beyond every number (`9ᴇ999`) too."""
        return None if model.bound(None, text) is not None else await self.number(text)

    # ---- the document ---------------------------------------------------------------------------

    def dump(self) -> dict[str, object]:
        return self.solver.to_dict()

    async def load(self, raw: object) -> None:
        self.solver = model.Solver.from_dict(raw)
        self.focus, self.boxes = EQUATION, {}
        self._make_boxes()
        self.host.refresh()
