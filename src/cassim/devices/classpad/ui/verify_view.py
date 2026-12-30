"""Verify's screen, from Main's toolbar (UG 2-10): an expression, then lines of working that must
each equal the line above.

EXE checks the line the cursor is in: a right one gets ✓ and a new line opens; a wrong one gets
✗, and values where the two differ. Complex, Real and Positive say what the letters stand for.
The comparison is `cassim.devices.classpad.verify`.
"""

from __future__ import annotations

import contextlib
import dataclasses
from typing import TYPE_CHECKING

import flet as ft

from cassim.app.code_text import keep_cursor
from cassim.core.compat.math_source import ARGUMENTS, compile_many_source
from cassim.core.settings import Domain
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad import statistics as stats
from cassim.devices.classpad import verify as model
from cassim.devices.classpad.dynamic import called_letters, letters
from cassim.devices.classpad.menus import Choice, MenuBar

if TYPE_CHECKING:
    from collections.abc import Callable

    from cassim.core.results import Result
    from cassim.devices.classpad.ui.app import ClassPadApp, Tool

CHECK_ALL = "Check every line"
CHECK_LINE = "Check this line"
_NAME = "seq97"  # the engine's name while a line is compiled; nothing stays defined
_PARTS = 4  # a complex comparison's: each line's real and imaginary parts


def menu_bar() -> tuple[tuple[str, tuple[Choice, ...]], ...]:
    """The menus after ⚙ (UG p. 92); greyed: not built (the document keeps the lines)."""
    return (
        ("File", (Choice("New", "clear_all"), Choice("Open"), Choice("Save"))),
        (
            "Edit",
            (
                Choice("Cut", "cut"),
                Choice("Copy", "copy"),
                Choice("Paste", "paste"),
                Choice("Delete", "delete_line"),
                Choice("Clear All", "clear_all", rule=True),
            ),
        ),
    )


class VerifyView:
    """Verify in a `ClassPadApp`: its part of the screen, its menus and toolbar, and what its
    keys do."""

    def __init__(self, host: ClassPadApp) -> None:
        self.host = host
        self.calculator = host.calculator  # Main's, or in a strip the page's
        self.sheet = model.Sheet()
        self.verdicts: dict[int, model.Verdict] = {}
        self.focus = 0  # the line the cursor is in
        self.clip = ""
        self.boxes: list[ft.TextField] = []
        self.toolbar = ft.Row(spacing=6, wrap=True)  # Computer view's buttons
        self.body = ft.Column(spacing=2, scroll=ft.ScrollMode.AUTO, expand=True)
        self.part = ft.Column([self.toolbar, self.body], spacing=4, expand=True)
        self.menus: list[ft.SubmenuButton] = []
        for label, choices in menu_bar():
            menu = ft.SubmenuButton(content=label, controls=host.menu_choices(choices, self.menu))
            menu.on_open = lambda _: host.menu_shown(1)
            menu.on_close = lambda _: host.menu_shown(-1)
            host.device_menus[menu] = label  # styled for the screen with the others
            self.menus.append(menu)
        self._make_boxes()

    def _make_boxes(self) -> None:
        self.boxes = [
            ft.TextField(
                value=text,
                dense=True,
                expand=True,
                content_padding=ft.Padding.symmetric(horizontal=4, vertical=2),
                on_focus=lambda _, at=at: self._focused(at),
                on_change=lambda event, at=at: self._typed(at, event.control.value),
                on_submit=lambda _: self.exe(),
                on_selection_change=keep_cursor,
            )
            for at, text in enumerate(self.sheet.lines)
        ]
        self.focus = min(self.focus, len(self.boxes) - 1)

    # ---- drawing ------------------------------------------------------------------------------

    def tools(self) -> list[Tool]:
        from cassim.devices.classpad.ui.app import Tool  # noqa: PLC0415 (the app imports this)

        chosen = self.sheet.domain
        return [
            Tool(CHECK_ALL, self.check_all, text="✓ All"),
            Tool(CHECK_LINE, self.exe, text="✓"),
            *(
                Tool(label, lambda name=name: self.use(name), text=f"● {label}")
                if name == chosen
                else Tool(label, lambda name=name: self.use(name), text=label)
                for name, label in model.DOMAINS.items()
            ),
            Tool("Main", lambda: self.host.show_app("main"), text="√α"),
        ]

    def draw(self) -> None:
        host, theme = self.host, self.host.theme
        px = host.plan.px if host.device else (lambda value: value)
        size = px(13)
        self.toolbar.visible = not host.device  # on the device, the toolbar shows tools()
        if not host.device:
            self.toolbar.controls = [
                ft.OutlinedButton(
                    content=t.text if t.label in model.DOMAINS.values() else t.label,
                    on_click=lambda _, act=t.act: act and act(),
                )
                for t in self.tools()
            ]
        keyboard = host.keyboard_type()
        rows: list[ft.Control] = []
        for at, box in enumerate(self.boxes):
            box.keyboard_type = keyboard
            box.text_size, box.color = size, theme.screen_text
            verdict = self.verdicts.get(at)
            mark = model.MARKS[verdict.mark] if verdict else ""
            rows.append(
                ft.Row(
                    [
                        ft.Container(
                            ft.Text("=" if at else "", size=size, color=theme.screen_text),
                            width=size,
                        ),
                        box,
                        ft.Container(
                            ft.Text(
                                mark,
                                size=size * 1.2,
                                color=theme.screen_text,
                                semantics_label=verdict.mark if verdict else None,
                            ),
                            width=size * 1.6,
                        ),
                    ],
                    spacing=4,
                )
            )
            if verdict and verdict.note:
                rows.append(
                    ft.Container(
                        ft.Text(verdict.note, size=px(11), color=theme.screen_text),
                        padding=ft.Padding.only(left=size * 1.5),
                    )
                )
        self.body.controls = rows

    # ---- typing -------------------------------------------------------------------------------

    def _focused(self, at: int) -> None:
        self.focus = at

    def _typed(self, at: int, text: str | None) -> None:
        self.sheet.lines[at] = text or ""
        if any(line >= at for line in self.verdicts):  # no longer known
            self._forget(at)
            self.host.refresh()
        self.host.lesson_moved()

    def _forget(self, at: int) -> None:
        self.verdicts = {line: found for line, found in self.verdicts.items() if line < at}

    def _put(self, at: int, text: str) -> None:
        self.boxes[at].value = text
        self._typed(at, text)

    def press(self, key: kb.Key) -> bool:
        """A device key in the application; False for one it leaves to the app."""
        action, text = key.action, self.boxes[self.focus].value or ""
        if action in (kb.UP, kb.DOWN):
            self._go(self.focus + (-1 if action == kb.UP else 1))
        elif action == kb.EXE:
            self.exe()
        elif action in (kb.BACKSPACE, kb.CLEAR):
            self._put(self.focus, "" if action == kb.CLEAR else text[:-1])
            self.host.refresh()
        elif not action:
            typed, _ = kb.typed(text, len(text), len(text), key, ans=False)
            self._put(self.focus, typed)
            self._go(self.focus)
        else:
            return False
        return True

    def _go(self, at: int) -> None:
        self.focus = min(max(at, 0), len(self.boxes) - 1)
        self.host.refresh()
        self.host.page.run_task(_focus, self.boxes[self.focus])

    def computer_key(self, name: str) -> bool:
        """A computer's typing goes into the boxes."""
        del name
        return False

    def close_window(self) -> bool:
        """Back (SDD-15 section 8.5): to Main, which Verify opens from."""
        self.host.show_app("main")
        return True

    # ---- a lesson open (`ui.tutorials`) --------------------------------------------------------

    def menu_model(self) -> MenuBar:
        return menu_bar()

    def lesson_entry(self) -> str:
        return self.boxes[self.focus].value or ""

    def lesson_type(self, text: str) -> None:
        self._put(self.focus, text)
        self.host.refresh()

    def fill(self, name: str, text: str) -> None:
        """Line `name` (from 1) filled in, if it is there."""
        if name.isdecimal() and 1 <= int(name) <= len(self.boxes):
            self.focus = int(name) - 1
            self.lesson_type(text)

    def lesson_taps(self) -> dict[str, Callable[[], object]]:
        return {}

    # ---- the menus ------------------------------------------------------------------------------

    def use(self, domain: str) -> None:
        """Complex, Real or Positive: what was checked must be checked again."""
        self.sheet.domain = domain
        self.verdicts = {}
        self.host.refresh()

    def menu(self, action: str) -> None:
        text = self.boxes[self.focus].value or ""
        if action == "clear_all":
            self.sheet = model.Sheet(domain=self.sheet.domain)
            self.verdicts, self.focus = {}, 0
            self._make_boxes()
        elif action == "delete_line":
            del self.sheet.lines[self.focus]
            self.sheet.lines = self.sheet.lines or [""]
            self._forget(self.focus)
            self._make_boxes()
        if action in {"cut", "copy"}:
            self.clip = text
            self.host.shell.copy(text)
        if action in {"cut", "paste"}:
            self._put(self.focus, "" if action == "cut" else text + self.clip)
        self.host.refresh()

    # ---- checking -------------------------------------------------------------------------------

    def exe(self) -> None:
        """EXE: this line against the one above."""
        if not self.calculator.busy:
            self.host.page.run_task(self.check, self.focus)

    def check_all(self) -> None:
        if not self.calculator.busy:
            self.host.page.run_task(self.check_lines)

    async def check_lines(self) -> bool:
        """Every line from the first, as far as one that is not right; blank ones are left out."""
        self.verdicts = {}
        lines = [at for at, line in enumerate(self.sheet.lines) if line.strip()]
        if not lines:
            return False
        for at in lines:
            if not await self.check(at, opens=at == lines[-1]):
                return False
        return True

    async def check(self, at: int, *, opens: bool = True) -> bool:
        """Line `at` checked against the last one above that is not blank, and marked; if it is
        right, the cursor goes to the next line, a new one after the last (when `opens`)."""
        lines = self.sheet.lines
        above = next((line for line in reversed(lines[:at]) if line.strip()), None)
        text, before = lines[at], lines[: at + 1]
        if not text.strip():
            return False
        try:
            if above is None:
                verdict = await self._first(text)
            else:
                verdict = await self._compared(above, text)
        except ValueError as error:
            verdict = model.Verdict(model.UNSURE, str(error))
        if lines is not self.sheet.lines or lines[: at + 1] != before:
            return False  # changed while it was worked out
        self._forget(at)
        if verdict is not None:
            self.verdicts[at] = verdict
            if verdict.mark != model.RIGHT:
                self._go(at)
                return False
        if opens:
            if at == len(lines) - 1 and len(lines) < model.MOST_LINES:
                lines.append("")
                self._make_boxes()
            self._go(at + 1)
        return True

    async def _first(self, text: str) -> model.Verdict | None:
        """The first line has nothing to equal: only an entry that will not do is marked."""
        text = model.expression(text)
        self._refuse_products(text)
        result = await self._worked_out(text)
        return model.Verdict(model.UNSURE, result.error) if result.error else None

    async def _compared(self, above: str, below: str) -> model.Verdict:
        left, right = model.expression(above), model.expression(below)
        self._refuse_products(right)
        names = list(dict.fromkeys(letters(left, every=True) + letters(right, every=True)))
        result = await self._worked_out(right)
        if result.error:
            return model.Verdict(model.UNSURE, result.error)
        proved = await self._proved(left, right, names)
        found: model.Verdict | None = None
        if self.sheet.domain == model.COMPLEX:
            found = await self._complex(left, right, names, proved=proved)
        else:
            lines = [await self._line(text, names) for text in (left, right)]
            if lines[0] is not None and lines[1] is not None:
                found = model.compare(lines[0], lines[1], names, self.sheet.domain, proved=proved)
        if found is not None:
            return found
        return model.Verdict(model.RIGHT) if proved else model.Verdict(model.UNSURE, model.CANNOT)

    def _refuse_products(self, text: str) -> None:
        """`x(x+1)` is a function of x+1, not a product: said, unless Main has that function."""
        for name in called_letters(text):
            if not self.calculator.session.is_defined(name):
                raise ValueError(model.PRODUCT.format(name=name))

    async def _proved(self, left: str, right: str, names: list[str]) -> bool:
        """Whether the engine simplifies the difference to 0. A letter that has a value in Main
        would stand for that value alone, so nothing is proved then."""
        if any(self.calculator.session.is_defined(name) for name in names):
            return False
        result = await self._worked_out(f"simplify(({left})-({right}))")
        return result.error is None and result.text == "0"

    async def _worked_out(self, text: str) -> Result:
        """`text` worked out over the numbers chosen here, whatever the status bar says."""
        calculator = self.calculator
        kept = calculator.settings
        domain = Domain.RECTANGULAR if self.sheet.domain == model.COMPLEX else Domain.REAL
        calculator.settings = dataclasses.replace(kept, domain=domain)
        try:
            return await calculator.evaluate(text, keep_ans=True)
        finally:
            calculator.settings = kept

    async def _line(self, text: str, names: list[str]) -> model.Line | None:
        """A line as a function of its letters' values; None if it cannot be one."""
        order = ["x", *(name for name in names if name != "x")]
        if len(order) == 1:
            order.append("y" if "y" not in names else "z")
        if len(order) > len(ARGUMENTS):
            return None
        source, _ = await self.calculator.define_graph(_NAME, text, "x", ",".join(order[1:]))
        if source is None:
            return None
        compiled = compile_many_source(source, len(order))

        def line(place: tuple[float, ...]) -> float | None:
            given = dict(zip(names, place, strict=True))
            try:
                return model.value(compiled(*(given.get(name, 0.0) for name in order)))
            except ArithmeticError, TypeError, ValueError:
                return None

        return line

    async def _complex(
        self, left: str, right: str, names: list[str], *, proved: bool
    ) -> model.Verdict | None:
        """The lines compared at complex values, by the engine; None if none gave numbers."""
        agreed = 0
        points = model.COMPLEX_POINTS if names else ("",)
        for at in range(len(points)):
            place = [f"{n}={points[(at + 2 * k) % len(points)]}" for k, n in enumerate(names)]
            given = "|" + " and ".join(place) if place else ""
            parts = f"re({left}),im({left}),re({right}),im({right})"
            result = await self._worked_out(f"approx({{{parts}}}{given})")
            items = stats.items_of(result.full or result.text) if result.error is None else None
            values = [stats.number(item) for item in items or ()]
            if len(values) != _PARTS or any(value is None for value in values):
                continue
            a, b, c, d = (float(value or 0) for value in values)
            if model.differ(a, c) or model.differ(b, d):
                where = f" They differ at {', '.join(place)}." if place else ""
                return model.Verdict(model.WRONG, model.NOT_EQUAL + where)
            agreed += 1
        if not agreed:
            return None
        return model.Verdict(model.RIGHT) if proved else model.Verdict(model.UNSURE, model.CLOSE)

    # ---- the document ---------------------------------------------------------------------------

    def dump(self) -> dict[str, object]:
        return self.sheet.to_dict()

    async def load(self, raw: object) -> None:
        self.sheet = model.Sheet.from_dict(raw)
        self.verdicts, self.focus = {}, 0
        self._make_boxes()
        self.host.refresh()


async def _focus(box: ft.TextField) -> None:
    """The cursor into `box`, at the end of its text."""
    with contextlib.suppress(RuntimeError, AssertionError):  # not on a page (a test)
        await box.focus()
        end = len(box.value or "")
        box.selection = ft.TextSelection(base_offset=end, extent_offset=end)
        box.update()
