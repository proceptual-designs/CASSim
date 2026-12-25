"""Tutorials in the ClassPad app (SDD-17 sections 3, 6, 7 and 8.2): the run of a lesson on the
app (its gate, and the session's view of the calculator), the panel beside the device, the
lesson's own document with the student's put aside, Show me's playback, and stored progress.

The lessons are `cassim.devices.classpad.lessons`; the panel is the shared
`cassim.app.tutorials_panel`.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import math
from typing import TYPE_CHECKING

import flet as ft

from cassim.app import sizes
from cassim.app import tutorials_panel as panel
from cassim.app.math_canvas import draw
from cassim.app.my_tutorials import MyTutorials
from cassim.core.settings import PRESETS
from cassim.device.editor_ast import result_row
from cassim.device.lessons import (
    ESCAPE,
    Act,
    Fill,
    Key,
    Lesson,
    Menu,
    Mode,
    Progress,
    Session,
    Soft,
    Tap,
    Target,
    Type,
    Verdict,
    Waiting,
    literal,
    plain,
    same_entry,
    typed_so_far,
)
from cassim.devices.classpad import document, gsolve, lessons, number_table, spreadsheet
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad.dialect import CLASSPAD
from cassim.devices.classpad.dialect import settings as basic_format
from cassim.devices.classpad.entry import TEMPLATES
from cassim.devices.classpad.statistics import box_text
from cassim.devices.classpad.ui.box_view import BoxView
from cassim.devices.classpad.ui.eactivity_view import EActivityView
from cassim.devices.classpad.ui.verify_view import VerifyView

if TYPE_CHECKING:
    from collections.abc import Callable

    from cassim.devices.classpad import menus
    from cassim.devices.classpad.ui.app import ClassPadApp, OtherView
    from cassim.devices.classpad.ui.eactivity_view import NotesView

PROGRESS_KEY = "tutorials"  # under the ClassPad's own storage prefix
BESIDE_MIN = 760  # px of window width from which the panel sits beside the device
GAP = panel.GAP
EXPECTED_SIZE = 22  # px: the maths of a step's expected screen, as the history draws it
STEP_SECONDS = 0.9  # Show me's pause before each act, at 1×

# Keys that edit the entry line (a typing step lets them through), and keys that change nothing
# a lesson cares about
_EDITS = frozenset({kb.BACKSPACE, kb.PASTE, kb.CLEAR, kb.CUT, kb.UNDO})
_HARMLESS = frozenset({kb.LEFT, kb.RIGHT, kb.KEYBOARD, kb.CAPS, kb.COPY, kb.LINE, kb.SHIFT})
_MOVES = ("Arrow", "Home", "End", "shift+Arrow", "shift+Home", "shift+End", "ctrl+c", "ctrl+a")
# The session reads an entry with the computer's operators; the keys and the panel show the
# device's. The device shows / for ÷ (ClassPad tutorials check, CT1 and CT4).
_DEVICE_CHARS = {"*": "×", "-": "−"}
# Keys that change nothing on the screen, which leave the lesson's box where it is over the
# device (SDD-17 section 3.3): capitals and the soft keyboard shown or hidden. Shift and the
# keyboard's tabs never reach the gate.
_QUIET = frozenset({Key("CAPS"), Key("Keyboard")})
_KEY_LABELS = {"backspace": "⌫"}  # a lesson's key names that the device labels otherwise


def key_text(name: str) -> str:
    """A lesson's key name as the Next chip and the hints say it: the key's face (Cauchy's
    lessons name most keys by their faces already: EXE, ▶)."""
    return _KEY_LABELS.get(name, name)


# The soft keyboards Guide me looks on for a typing step's next character or word, in order
# (the Catalog is a list, not keys)
_BOARDS = tuple(
    (name, capitals)
    for name in kb.NAMES
    if name != kb.CATALOG
    for capitals in ((False, True) if name in ("Var", "abc") else (False,))
)


def _typed(key: kb.Key) -> str:
    """What `key` types before the caret, as a lesson's text is compared ("" for a key that
    types nothing): `{ }` types `{`, its `}` waiting after the caret."""
    if key.action or not key.enabled:
        return ""
    return plain(key.text[: len(key.text) - key.back])


def _fits(key: kb.Key, rest: str) -> int:
    """How much of what `key` leaves after the caret (a matrix's `,][,]]`) the rest of the text
    goes on to have, in order: the 2 × 2 matrix key, not the row's, for `[[2,3][1,-1]]`."""
    tail = plain(key.text[len(key.text) - key.back :]) if key.back else ""
    left = iter(rest[len(_typed(key)) :])
    return len(tail) if all(char in left for char in tail) else -1


def typing_key(  # noqa: PLR0913 (what the screen shows, all of it)
    rest: str, before: str, board: str, capitals: bool, after: str = "", *, two_d: bool = False
) -> tuple[str, str]:
    """For the start of `rest`, the plain text a typing step still lacks: what glows (a key on
    the keypad, else the keyboard showing, else the tab whose keyboard has it, or CAPS) and the
    key's label. A key that types a word (`solve(` on Math1, `sin(` on Trig, `ans`) is taken
    over spelling it at the start of a word, as the lessons' words say; `before` is what is
    typed already. In the 2D line a key that puts in a template (d/d■, a matrix) is taken
    only when no other key types the next character: its boxes are not filled in the order
    the text is written, so the letters are spelt (`diff(`) and brackets typed instead."""
    if rest[:1] and not rest[0].isalnum() and plain(after).startswith(rest[0]):
        return "▶", "▶"  # a closer or a box's edge the key or template put there: step past
    showing = () if board == kb.CATALOG else kb.keyboard(board, capitals=capitals).rows
    places = [("", kb.KEYPAD.rows), ("", showing)]
    places += [(name, kb.keyboard(name, capitals=caps).rows) for name, caps in _BOARDS]
    found, best, where = "", (False, 0, 0), ""
    for tab, rows in places:
        for key in (key for row in rows for key in row):
            text = _typed(key)
            if not text or not rest.startswith(text):
                continue
            if len(text) > 1 and text[0].isalpha() and before[-1:].isalpha():
                continue  # in the middle of a word: its letters, not a word's key
            plain_key = not (two_d and key.label in TEMPLATES)
            score = (plain_key, len(text), _fits(key, rest) if len(text) > 1 else 0)
            if score > best:
                found, best, where = key.label, score, tab
    if not found or not where:
        return found, found
    if where == board:  # on the keyboard showing, with the other case
        return "CAPS", found
    return where, found


# The applications, by `ClassPadApp.app_name` (`ui.app.MAIN_APP`, `GRAPH_APP`), and those
# with a view of their own (`ClassPadApp._other_view`), as `Start.pages` names them
MAIN, GRAPH = "main", "graph"
OTHERS = frozenset(
    {
        "statistics",
        "financial",
        "sequence",
        "spreadsheet",
        "numsolve",
        "diffeq",
        "verify",
        "conics",
        "eactivity",
    }
)
# The icon panel's keys that leave another application: refused unless the step wants them
_LEAVES = frozenset({kb.MENU, kb.MAIN, kb.SETTINGS})
# A dialog's buttons that go ahead as OK does (a wizard's Next >>)
_GO_AHEAD = ("OK", "Next >>")
# The taps that open a dialog a lesson fills in
_OPENERS = frozenset({"View Window", "Table input"})


def _kept(text: str) -> list[bool]:
    """Which characters of `plain(text)` a loose comparison keeps: not the brackets a 2D
    template writes (`((1)/(3))`, `x^(3)`), nor a `*` the parser puts before a letter or a
    bracket (`2x` read back as `2*x`)."""
    return [
        char not in "()"
        and not (char == "*" and text[at + 1 : at + 2].isalpha())
        and not (char == "*" and text[at + 1 : at + 2] == "(")
        for at, char in enumerate(text)
    ]


def _bare(text: str) -> str:
    """An entry as a loose comparison reads it (`_kept`)."""
    text = plain(text)
    return "".join(char for char, keep in zip(text, _kept(text), strict=True) if keep)


# A dialog's field as the panel names it, where the dialog's own label is shared (View Window
# has a `max` for x and one for y)
_SHOWN_FIELDS = {
    "xmax": "x max",
    "xscale": "x scale",
    "xdot": "x dot",
    "ymax": "y max",
    "yscale": "y scale",
    "ydot": "y dot",
    "tθmax": "tθ max",
    "tθstep": "tθ step",
}


def field_name(field: str) -> str:
    """A dialog's field, as the panel names it."""
    return _SHOWN_FIELDS.get(field, field)


def _same_field(values: dict[str, str], wanted: Fill) -> bool:
    """Whether a field holds what the step wants: the same text, or the same number (`-5.0`
    for `-5`), the (−) key's sign read as a minus."""
    if wanted.field not in values:
        return False
    got, text = plain(values[wanted.field]), plain(wanted.text)
    if got == text:
        return True
    try:
        return math.isclose(float(got), float(text), abs_tol=1e-12)
    except ValueError:
        return False


def _close(numbers: tuple[float, ...], text: str) -> bool:
    """Whether `numbers` are the comma-separated numbers in `text`."""
    wanted = [float(part) for part in text.split(",")]
    return len(wanted) == len(numbers) and all(
        math.isclose(got, want, abs_tol=1e-9) for got, want in zip(numbers, wanted, strict=True)
    )


def to_places(got: str, wanted: str) -> bool:
    """Whether `got` is `wanted`, as text or as a number rounded to the decimal places
    `wanted` is written to (`-1876.04` for -1876.040439): the checks on another application's
    numbers, which show ten figures."""
    got, wanted = plain(got), plain(wanted)
    if got == wanted:
        return True
    try:
        have = float(got.replace("ᴇ", "e").replace("−", "-"))
        want = float(wanted.replace("ᴇ", "e").replace("−", "-"))
    except ValueError:
        return False
    places = len(wanted.partition(".")[2]) if "e" not in wanted.lower() else 12
    return abs(have - want) <= 0.5 * 10.0**-places + 1e-12 * max(1.0, abs(want))


def _solutions(text: str) -> list[tuple[str, float]] | None:
    """`{x=1,x=-1.5}` as sorted (name, value) pairs; None unless every part is a number."""
    if not (text.startswith("{") and text.endswith("}")):
        return None
    found: list[tuple[str, float]] = []
    for part in text[1:-1].split(","):
        name, equals, value = part.partition("=")
        top, _, bottom = value.partition("/")
        try:
            number = float(top) / float(bottom) if bottom else float(top)
        except ValueError:
            return None
        if not equals:
            return None
        found.append((name, number))
    return sorted(found)


def _same_solutions(got: str, expected: str) -> bool:
    """The same solutions in any order, exact or decimal: Decimal mode gives `{x=1,x=-1.5}`
    for `{x=-3/2,x=1}` (tutorials check CT23)."""
    a, b = _solutions(got), _solutions(expected)
    if a is None or b is None or len(a) != len(b):
        return False
    return all(
        n1 == n2 and math.isclose(v1, v2, rel_tol=1e-9, abs_tol=1e-12)
        for (n1, v1), (n2, v2) in zip(a, b, strict=True)
    )


def _safe_update(control: ft.Control) -> None:
    with contextlib.suppress(RuntimeError, AssertionError):  # not on a page yet
        control.update()


def find_key(app: ClassPadApp, label: str) -> kb.Key | None:
    """The key labelled `label`: on the soft keyboard showing, else the keypad or a hard key."""
    board = kb.keyboard(app.keyboard_name, capitals=app.capitals)
    rows = (*board.rows, *kb.KEYPAD.rows, kb.HARD_KEYS, kb.ICON_PANEL)
    return next((key for row in rows for key in row if key.label == label), None)


def _first_app(pages: tuple[str, ...]) -> str:
    """The application a lesson starts in: another application `Start.pages` names, else
    Graph & Table for `graph`, else Main."""
    other = next((page for page in pages if page in OTHERS), None)
    if other is not None:
        return other
    return GRAPH if lessons.GRAPH_PAGE in pages else MAIN


class LessonRun:
    """One lesson open on the app: the app's gate, and the session's view of the calculator."""

    def __init__(self, app: ClassPadApp, lesson: Lesson, mode: Mode = Mode.GUIDE) -> None:
        self.app = app
        self.session = Session(lesson, self, mode)
        self.session.key_face = key_text  # the hints name a key by its face, as the chip does
        self._act: Act = Key(ESCAPE)
        self._verdict = Verdict.HARMLESS
        self._types = False
        self._harmless = False
        self._chosen: Menu | None = None  # the step's menu item, chosen: its key runs next
        self._pending = False  # an act let through has not finished running
        self._filled: list[Fill] = []  # the open dialog's fields done, checked again at OK

    # -- the gate (the app asks before a key or a menu item runs) -------------------------------

    def _judge(self, act: Act, *, types: bool, harmless: bool) -> bool:
        if self._chosen is not None:
            act, self._chosen = self._chosen, None
        self._act, self._types, self._harmless = act, types, harmless
        self._verdict = self.session.allow(act)
        self._pending = self._verdict is not Verdict.REFUSED
        return self._pending

    def allow(self, key: kb.Key) -> bool:
        """A soft, keypad or hard key. A soft key the step names by its keyboard is that
        `Soft` act when its keyboard is showing."""
        act: Act = Key(ESCAPE) if key.action == kb.ESC else Key(key.label)
        wanted = self.session.next_act
        if (
            isinstance(wanted, Soft)
            and key.label == wanted.label
            and self.app.keyboard_name == wanted.tab
        ):
            act = wanted
        types = not key.action or key.action in _EDITS
        harmless = key.action in _HARMLESS
        if self.app.app_name in OTHERS:  # another application's keys move, type and store
            harmless = key.action not in _LEAVES
        return self._judge(act, types=types, harmless=harmless)

    def allow_computer(self, name: str) -> bool:
        """A computer's key, by its name (`Enter`, `ArrowLeft`, `a`, `ctrl+v`)."""
        if name == "Enter":
            return self._judge(Key(lessons.EXE), types=False, harmless=False)
        if name == "Escape":
            return self._judge(Key(ESCAPE), types=False, harmless=True)
        moves = name.startswith(_MOVES)
        return self._judge(Key(name), types=not moves, harmless=moves)

    def choice(self, item: menus.Item) -> bool:
        """An Action menu item chosen. The step's own item runs; in a typing step any item
        does (it types); anything else does not run."""
        session = self.session
        wanted = session.next_act
        if session.mode is Mode.TEST or session.finished or isinstance(wanted, Type):
            return True
        if isinstance(wanted, Menu) and item is lessons.menu_item(wanted.path):
            self._chosen = wanted
            return True
        self._types = self._harmless = False
        session.allow(Menu(("another item",)))  # refused: sets the hint
        return False

    def other(self) -> bool:
        """Something that is not a key or an Action item (Interactive, another application, a
        new document): only Test me and a finished lesson let it run."""
        session = self.session
        if session.mode is Mode.TEST or session.finished:
            return True
        self._types = self._harmless = False
        session.allow(Menu(("something else",)))
        return False

    def tap(self, name: str) -> bool:
        """A tap on a named place: a toolbar button, a status bar word, an application."""
        if name in _OPENERS:
            self._filled = []
        return self._judge(Tap(name), types=False, harmless=False)

    def chose(self, path: tuple[str, ...], *, types: bool = False) -> bool:
        """An item of the Graph window's menus, by its path (`Analysis`, `G-Solve`, `Root`), or
        of another application's (`Calc`, `One-Variable`); one that types (`n,aₙ`, `aₙ`) is
        typing."""
        self._filled = []  # a dialog it opens starts with none of its fields done
        return self._judge(Menu(path), types=types, harmless=False)

    def filled(self, values: dict[str, str]) -> None:
        """A field of the open dialog changed: each field the route wants next that now
        holds its text is done, in the route's order."""
        session = self.session
        while session.mode is not Mode.TEST and not session.finished:
            wanted = session.next_act
            if not isinstance(wanted, Fill) or not _same_field(values, wanted):
                return
            session.allow(wanted)
            session.acted(wanted, Verdict.NEXT)
            self._filled.append(wanted)

    def confirm(self, values: dict[str, str]) -> bool:
        """OK in the open dialog: it closes only when every field the route wants holds its
        text and OK is the route's next act."""
        session = self.session
        if session.mode is not Mode.TEST and not session.finished:
            self.filled(values)
            wanted = session.next_act
            undone = next((f for f in self._filled if not _same_field(values, f)), None)
            missing = undone or (wanted if isinstance(wanted, Fill) else None)
            if missing is not None:
                session.hint = (
                    f"Put {literal(missing.text)} in {literal(field_name(missing.field))}."
                )
                return False
        wanted = session.next_act
        act = wanted if isinstance(wanted, Tap) and wanted.target in _GO_AHEAD else Tap("OK")
        allowed = self._judge(act, types=False, harmless=False)
        if allowed:
            self._filled = []  # the next dialog (a wizard's next page) starts afresh
        return allowed

    def cancelled(self) -> None:
        """Cancel in the open dialog, as Esc: back to the step that opened it."""
        session = self.session
        self._filled = []
        if session.mode is Mode.TEST or session.finished:
            return
        session.acted(Key(ESCAPE), Verdict.HARMLESS)
        while session.step > 0 and isinstance(session.lesson.steps[session.step].do[0], Fill):
            session.step -= 1
        session.done_acts = 0

    def ran(self) -> None:
        self._pending = False
        self.session.acted(self._act, self._verdict)

    def settled(self) -> None:
        """A result has arrived, or the entry changed without a key: see what is finished
        (not while an act let through is still running: it finishes when it has run)."""
        if not self._pending:
            self.session.settled()

    # -- the calculator, as the session sees it -------------------------------------------------

    def entry(self) -> str:
        """The entry line as EXE would send it: an operator first works on `ans`."""
        if self.app.app_name == GRAPH:  # the Graph Editor's selected line
            return self.app.field.value or ""
        if (view := self._view()) is not None:  # the box or line it types in
            return view.lesson_entry()
        text = self.app.entry_text()
        if text[:1] and text[0] in CLASSPAD.syntax.ans_before:
            return "ans" + text
        return text

    def same_entry(self, got: str, wanted: str) -> bool:
        """The same text, read loosely (`_kept`): the 2D line's fraction writes `((1)/(3))`."""
        return same_entry(got, wanted) or same_entry(_bare(got), _bare(wanted))

    def typed_so_far(self, got: str, wanted: str, after: str) -> int | None:
        """The plain rule; when a template's brackets or a `*` the parser added break it, the
        texts read loosely (`_kept`)."""
        have = typed_so_far(got, wanted, after)
        if have is not None:
            return have
        bare = typed_so_far(_bare(got), _bare(wanted), _bare(after))
        if bare is None:
            return None
        at = 0  # `bare` characters of `wanted`, counted in `wanted` with its brackets
        text = plain(wanted)
        for at, keep in enumerate(_kept(text)):
            if bare == 0 and keep:
                return at
            bare -= keep
        return at + 1

    def after_cursor(self) -> str:
        app = self.app
        if app.app_name in OTHERS:
            return ""  # another application types at the end of its box
        if app.line_input or app.app_name == GRAPH:
            return (app.field.value or "")[max(app.selection) :]
        return app.entry2d.around_selection()[2]

    def result(self) -> str | None:
        app = self.app
        if app.busy:
            return None
        if not app.area.pairs:
            return ""
        last = app.area.pairs[-1]
        return last.error or last.text

    def same_value(self, got: str, expected: str) -> bool:
        """The engine writes a value one way, so the texts are compared, spaces and the
        multiplication sign's spelling aside (the device draws `6·x`, the engine writes
        `6*x`); the lessons' tests prove each expected text against the engine."""
        return plain(got) == plain(expected) or _same_solutions(plain(got), plain(expected))

    def holds(self, check: str) -> bool:
        """Checks on the document, joined by `;` (the `lessons` module lists them)."""
        # each part as the checker reads it, spaces round it aside (review)
        return all(self._holds(*part.strip().partition("=")[::2]) for part in check.split(";"))

    def _holds(self, name: str, value: str) -> bool:  # noqa: PLR0911 (one answer a check)
        app = self.app
        if name == "ans":
            return self.same_value(self.result() or "", value)
        if name == "history":
            return len(app.area.pairs) == int(value)
        if name == "status":
            return " ".join(basic_format.status_words(app.calculator.settings)[1:]) == value
        if name == "line":
            return app.app_name == GRAPH and app.graph_line == value
        if name == "drawn":  # on the graph as last drawn: EXE alone does not draw (CT17)
            return value in dict(app.graph.shown())
        if name == "window":
            w = app.graph.window
            return _close((w.x_min, w.x_max, w.y_min, w.y_max), value)
        if name == "table":
            t = app.table_input
            return app.lower == "table" and _close((t.start, t.end, t.step), value)
        if name == "cell":
            return app.lower == "table" and self._cell() == value
        if name == "readout":
            return plain(self._readout()) == plain(value)
        if name in {function.name for function in app.graph.functions}:
            return same_entry(app.graph.named(name).expression, value)
        others: dict[str, Callable[[str], bool]] = {
            "stat": self._report_row,
            "plot": self._plot,
            "box": self._box,
            "term": self._term,
            "sheet": self._sheet,
            "slider": self._slider,
            "modify": self._modified,
            "verify": self._verified,
            "row": self._row,
        }
        if name in others:
            return others[name](value)
        if lessons.LIST.fullmatch(name):
            return self._list(name) == plain(value)
        msg = f"no check named {name!r}"
        raise LookupError(msg)

    # -- the other applications' checks (`lessons` lists them) ----------------------------------

    def _view(self) -> OtherView | None:
        return self.app._other_view()

    def _inner(self) -> OtherView | NotesView | None:
        """The application showing, or the one in the strip open on an eActivity page."""
        view = self._view()
        if isinstance(view, EActivityView) and view.strip is not None:
            return view.strip
        return view

    def _slider(self, value: str) -> bool:
        """`a=2`: Dynamic Graph's bar for a is at 2."""
        name, _, wanted = value.partition("=")
        found = next((s for s in self.app.sliders if s.name == name.strip()), None)
        return found is not None and to_places(repr(found.value), wanted)

    def _modified(self, value: str) -> bool:
        """`x^2-3`: the formula as Modify has changed it."""
        analysis = self.app.analysis
        edit = analysis.edit if analysis is not None else None
        return edit is not None and same_entry(edit.text, value)

    def _verified(self, value: str) -> bool:
        """`2=right`: Verify's mark on its line 2 (`right`, `wrong` or `unsure`)."""
        line, _, mark = value.partition("=")
        view = self._inner()
        if not isinstance(view, VerifyView) or not line.strip().isdecimal():
            return False
        found = view.verdicts.get(int(line) - 1)
        return found is not None and found.mark == mark.strip()

    def _row(self, value: str) -> bool:
        """`3=7`: the result of row 3 on the eActivity page, or its error."""
        at, _, wanted = value.partition("=")
        rows = self.app.eact.page.rows
        if self.app.app_name != "eactivity" or not at.strip().isdecimal():
            return False
        result = rows[int(at) - 1].result if 1 <= int(at) <= len(rows) else None
        return result is not None and self.same_value(result.error or result.text, wanted)

    def _list(self, name: str) -> str:
        """A Stat Editor list's items as `{1,2,3}`, as the engine keeps them."""
        items = self.app.stat.editor.column_items(name)
        return plain("{" + ",".join(items) + "}")

    def _report_row(self, value: str) -> bool:
        """`x̄=24`: a row of the results showing, the Stat Editor's or the Spreadsheet's."""
        label, _, wanted = value.partition("=")
        app = self.app
        report = app.sheet.report if app.app_name == "spreadsheet" else app.stat.report
        if report is None:
            return False
        rows = dict(report.rows)
        return label.strip() in rows and to_places(rows[label.strip()], wanted)

    def _plot(self, value: str) -> bool:
        """A graph drawn in the application showing, of this kind: a StatGraph's type
        (`Histogram`, `MedBox`), the Sequence graph's (`connect`, `plot`) or a Spreadsheet
        chart's (`Scatter`)."""
        app, wanted = self.app, value.strip()
        if app.app_name == "statistics":
            plot = app.stat.plot
            drawn = getattr(plot, "drawn", None) or []
            return any(item.graph.kind == wanted for item in drawn)
        if app.app_name == "sequence":
            if app.seq.cobweb is not None:
                return app.seq.graph_on and wanted == "cobweb"
            return app.seq.graph_on and app.seq.graph.style == wanted
        if app.app_name == "spreadsheet":
            return app.sheet.plot is not None and app.sheet.kind == wanted
        view = self._inner()
        return isinstance(view, BoxView) and view.lesson_plot() == wanted

    def _box(self, value: str) -> bool:
        """`PMT=-1876.04`: a box on the Financial page showing, or of an application of boxes
        (NumSolve's `x=16.8`), to the places written."""
        name, _, wanted = value.partition("=")
        view = self._inner()
        if isinstance(view, BoxView):
            boxes = {view.label(each): box.value or "" for each, box in view.boxes.items()}
            return to_places(boxes.get(name.strip(), ""), wanted)
        page = self.app.fin.book.page
        return page is not None and to_places(page.values.get(name.strip(), ""), wanted)

    def _term(self, value: str) -> bool:
        """`a5=1276.28` (or `Σa5=...`): line a's term (or sum) at n=5 in the Sequence table
        made, to the places written."""
        app = self.app
        where, _, wanted = value.partition("=")
        found = lessons.TERM.fullmatch(where.strip())
        if found is None or not app.seq.table_on:
            return False
        sigma, letter, n = found.group(1), found.group(2), int(found.group(3))
        columns = {column.name: column for column in app.seq.editor.columns()}
        ns = columns.get("n")
        column = columns.get(f"{sigma}{letter}ₙ") or columns.get(f"{sigma}{letter}ₙE")
        if ns is None or column is None or float(n) not in ns.values:
            return False
        got = column.values[ns.values.index(float(n))]
        return got is not None and to_places(repr(got), wanted)

    def _sheet(self, value: str) -> bool:
        """`B3=21675`: a Spreadsheet cell as it shows, to the places written."""
        name, _, wanted = value.partition("=")
        key = spreadsheet.parse_cell(name.strip())
        if key is None:
            return False
        return to_places(self.app.sheet.sheet.cell(key).shown, wanted)

    def _cell(self) -> str:
        """The table's selected value in full, as its foot line shows it."""
        app = self.app
        columns, cursor = app._table_columns(), app.table_cursor
        if not 0 <= cursor.column < len(columns):
            return ""
        values = columns[cursor.column].values
        return number_table.full_text(values[cursor.row]) if cursor.row < len(values) else ""

    def _readout(self) -> str:
        """The line under the graph while G-Solve shows an answer ("" when none shows), Conics'
        and DiffEq-Graph's own, or the cobweb diagram's pointer."""
        view = self._inner()
        if isinstance(view, BoxView):
            return view.lesson_readout()
        if self.app.app_name == "sequence" and self.app.seq.cobweb is not None:
            x, y = self.app.seq.cobweb.path()[-1]
            return f"xc={box_text(x)} yc={box_text(y)}"
        analysis = self.app.analysis
        if analysis is None or not analysis.found:
            return ""
        return gsolve.readout(analysis.action, analysis.found[analysis.index])

    def harmless(self, act: Act) -> bool:
        return self._harmless

    def types(self, act: Act) -> bool:
        return self._types

    # -- Show me, and Back's replay -------------------------------------------------------------

    def perform(self, act: Act) -> None:  # noqa: PLR0912 (one way to do each act)
        """Do `act` through the gate, as the student's own: a key pressed, a menu item chosen,
        or the entry line made to read as a typing act asks."""
        app = self.app
        match act:
            case Key(name):
                key = find_key(app, name)
                if key is None:
                    msg = f"no key labelled {name!r}"
                    raise LookupError(msg)
                app.press(key)
            case Soft(tab, label):
                app.show_keyboard(tab)
                key = find_key(app, label)
                if key is None:
                    msg = f"no key labelled {label!r} on {tab}"
                    raise LookupError(msg)
                app.press(key)
            case Menu(path) if app.app_name in OTHERS:  # Conics has an Analysis of its own
                app.choose_other(path)
            case Menu(lessons.MODIFY_PATH):
                app.choose_modify()
            case Menu(path) if path[:1] == (lessons.ANALYSIS,):
                app.choose_gsolve(lessons.graph_action(path))
            case Menu(path):
                app.insert_command(lessons.menu_item(path))
            case Type(text) if (view := self._view()) is not None:
                view.lesson_type(text)
                self.session.settled()
            case Type(text):
                app.set_entry_text(text)
                self.session.settled()
            case Tap("OK"):
                app.dialog_ok()
            case Tap(name) if app.dialog_button(name):
                pass  # a button of the open dialog (View Window's Default)
            case Tap(name):
                app.tap_tool(name)
            case Fill(name, text):
                app.fill_field(name, text)
            case _:
                msg = f"the ClassPad's lessons have no act {act!r}"
                raise LookupError(msg)


class Tutorials:
    """The Tutorials panel's state in the app: whether it is on, the lesson open, and the
    student's document while it is put aside."""

    def __init__(self, app: ClassPadApp) -> None:
        self.app = app
        self.on = False
        self.shown = panel.Shown(lessons.LESSONS, Progress())
        self.mine = MyTutorials(
            app.shell, lessons.DEVICE_ID, lessons.check_tutorial, self._imported
        )
        self.run: LessonRun | None = None
        self.stash: str | None = None  # the student's document, during a lesson
        self.stash_name = ""
        self.stash_app = MAIN  # the application the student was in
        self.view_before: str | None = None  # the view to return to when Tutorials goes off
        self.playing = 0  # bumped to stop a Show me playback
        self.frame = panel.Frame(on_resized=self.app.relayout)
        self.actions = panel.Actions(
            pick=self.pick,
            mode=self.set_mode,
            speed=self.set_speed,
            start=self.start,
            stop=self.stop,
            back=self.back,
            restart=self.restart,
            check=self.check,
            go_on=self.go_on,
            close=self.toggle,
            tuck=lambda: self.frame.reveal(False),
            import_tutorial=self.import_tutorial,
            remove=self.remove,
            topic=self.set_topic,
        )

    # -- on and off -----------------------------------------------------------------------------

    @property
    def box(self) -> ft.Container:
        """The panel's box, beside or over the device."""
        return self.frame.box

    @property
    def beside(self) -> bool:
        """Whether there is room for the panel beside the device (else it goes over it). With
        the screen and the keys apart (a fold, a phone on its side) it goes over the screen."""
        page = self.app.page
        roomy = not sizes.page_is_phone(page) and (page.width or 0) >= BESIDE_MIN
        return roomy and self.app.split is None

    def toggle(self) -> None:
        """CASSim > Tutorials. On: the Handheld view, with the lesson beside it. Off: the view
        the student was in, and their own document if a lesson was open."""
        app = self.app
        if app.busy:
            return
        if self.on:
            if self.run is not None:
                self.stop()
            self.on = False
            self.frame.visible = False
            if self.view_before is not None:
                app.view = self.view_before
        else:
            self.on = True
            self.frame.visible = True
            self.view_before = app.view
            app.view = sizes.HANDHELD
        app.relayout()

    async def load(self) -> None:
        """Stored progress and My tutorials, read once when the app starts."""
        text = await self.app.shell.read(PROGRESS_KEY)
        if text:
            with contextlib.suppress(ValueError):
                self.shown.progress = Progress.from_dict(json.loads(text))
        await self.mine.load()
        self.shown.lessons = (*lessons.LESSONS, *self.mine.lessons)

    def _save(self) -> None:
        self.app.shell.write(PROGRESS_KEY, json.dumps(self.shown.progress.to_dict()))

    # -- drawing --------------------------------------------------------------------------------

    def draw(self) -> None:
        """Draw the panel for what is shown now (called with every refresh of the app)."""
        if not self.on:
            return
        run = self.run
        if run is not None:
            run.settled()  # an answer may have arrived from the engine
            session = run.session
            if session.finished and session.mode is not Mode.TEST:
                self._finished()
        self.frame.follow(self.shown.session)
        # Over the device the lesson steps aside while a dialog is on its screen
        self.frame.screen_busy(self.app.screen_form is not None)
        theme = self.app.theme
        look = panel.Look(
            theme,
            "Cauchy",
            self.target_text,
            expected=self.expected,
            width=self.frame.width,
            compact=not self.frame.beside,
        )
        self.frame.fill(
            panel.build(self.shown, self.actions, look), theme, panel.strip(self.shown, look)
        )
        self.app.shell.watch_menus(self.frame.box)  # its ⋯ menu, which Back closes

    def expected(self, text: str) -> ft.Control | None:
        """A step's expected screen drawn as the history draws a result (fractions stacked,
        powers raised), or None when the text is not maths the history would draw."""
        row = result_row(text, CLASSPAD.name)
        return None if row is None else draw(list(row), self.app.theme, EXPECTED_SIZE)

    def target_text(self, target: Target) -> str:
        """What the panel's Next box says: the key, the menu's path, or the next character."""
        match target.act:
            case Menu(path):  # only the next item to choose: the menus open so far are passed
                return panel.short_label(path[min(self.app.menus_open, len(path) - 1)])
            case Type():
                label = self._typing(target)[1]
                return label if len(label) > 1 else _DEVICE_CHARS.get(target.char, target.char)
            case Key(name) | Tap(name):  # a key by its face, as the keypad shows it (⌫)
                return key_text(name)
            case Soft(tab, label):
                return f"{tab} ▸ {label}"
            case Fill(name, text):
                # a Conics form is cut short: the step says all of it
                return panel.short_label(f"{field_name(name)}: {text}")
            case _:
                return str(target.act)

    def glowing(self) -> str:
        """The label of the key that should glow now ("" for none: a menu item, or a character
        no key showing types)."""
        run = self.run
        target = run.session.target() if run is not None else None
        if target is None:
            return ""
        match target.act:
            case Key(name) | Tap(name):
                return _KEY_LABELS.get(name, name)
            case Soft(tab, label):  # its keyboard's tab, then the key
                return label if self.app.keyboard_name == tab else tab
            case Type():
                return self._typing(target)[0]
            case _:
                return ""

    def form_glow(self) -> str:
        """What glows on a dialog on the screen: the box a `Fill` wants, or OK ("" for none)."""
        run = self.run
        target = run.session.target() if run is not None else None
        if target is None:
            return ""
        match target.act:
            case Fill(name, _):
                return name
            case Tap("OK"):
                return "OK"
            case _:
                return ""

    def _typing(self, target: Target) -> tuple[str, str]:
        """What glows for a typing step's next character, and the label of the key that types
        it (`typing_key`): ("", "") when no key does."""
        run, app = self.run, self.app
        act = run.session.next_act if run is not None else None
        if run is None or not isinstance(act, Type):
            return "", ""
        after = run.after_cursor()
        have = run.typed_so_far(run.entry(), act.text, after)
        if have is None:
            return "", ""
        want = plain(act.text)
        return typing_key(
            want[have:], want[:have], app.keyboard_name, app.capitals, after, two_d=app.two_d
        )

    # -- My tutorials (decision 0050) -----------------------------------------------------------

    def import_tutorial(self) -> None:
        """The panel's Import tutorial…: a file picked, checked and kept."""
        if self.run is None:
            self.app.page.run_task(self.mine.pick)

    async def import_text(self, text: str) -> None:
        """A tutorial file opened with Doc > Import file…."""
        if self.run is None:
            await self.mine.add(text)

    def _imported(self, new: tuple[str, ...]) -> None:
        """My tutorials has changed: the list again, and after an import the first new lesson
        picked, with the panel on to show it."""
        self.shown.lessons = (*lessons.LESSONS, *self.mine.lessons)
        if new:
            panel.show_lesson(self.shown, new[0])
            self.shown.feedback_ok = True
            self.shown.feedback = (
                f"{self.mine.title(new[0])} is now in My tutorials."
                if len(new) == 1
                else f"{len(new)} tutorials are now in My tutorials."
            )
            self._save()
            if not self.on:
                self.toggle()
        self.draw()
        self.app.refresh()

    def remove(self, lesson_id: str) -> None:
        """The panel's Remove this tutorial, after asking."""
        if self.run is None:
            self.mine.ask_remove(lesson_id, self._removed)

    def _removed(self, lesson_id: str) -> None:
        progress = self.shown.progress
        progress.finished.discard(lesson_id)
        if progress.lesson == lesson_id:
            progress.lesson = ""
        self.shown.feedback = ""
        self._save()

    # -- the panel's actions --------------------------------------------------------------------

    def pick(self, lesson_id: str) -> None:
        self.shown.progress.lesson = lesson_id
        self._changed()

    def set_topic(self, topic: str) -> None:
        """The topic choice: the list shows that topic's lessons, kept with the progress."""
        panel.choose_topic(self.shown, topic)
        self._changed()

    def set_mode(self, mode: Mode) -> None:
        self.shown.progress.mode = mode
        self._changed()

    def set_speed(self, speed: float) -> None:
        self.shown.progress.speed = speed
        self._changed()

    def _changed(self) -> None:
        self.shown.feedback = ""
        self._save()
        self.draw()
        _safe_update(self.box)

    async def _open(self, lesson: Lesson) -> None:
        """Put the lesson's start on the calculator (its course's settings, an empty Main),
        with the gate on."""
        app = self.app
        lines = {function.name for function in app.graph.functions}
        data = lesson.start.data
        if any(name not in lines and not lessons.LIST.fullmatch(name) for name, _ in data):
            return  # refused before anything of the student's is replaced (review)
        app.gate = None
        app.close_screen_form()  # a dialog of the lesson's, open at Back or Restart
        settings = basic_format.from_core(PRESETS[lesson.start.course])
        graphs = tuple(document.Graph(name, value) for name, value in data if name in lines)
        lists = {name: lessons.items(value) for name, value in data if name not in lines}
        await app.open_document(
            document.Saved(
                document.UNTITLED,
                settings,
                (),
                graphs=graphs,
                statistics={"lists": lists} if lists else {},
            )
        )
        app.lower, app.table_active, app.editor_focused = "graph", False, False
        app.graph_line = "y1"
        stat, sheet = app.stat, app.sheet  # what another application had open goes
        stat.report = stat.region = stat.previous_curve = None
        stat.regression = stat.previous_reg = False
        sheet.report, sheet.plot, sheet.kind = None, None, ""
        app.show_app(_first_app(lesson.start.pages))
        # The window the first act is in (the challenge's, in Test me): its menus and buttons
        # show. Set here, since Back and Restart open Graph & Table over itself, which would
        # leave the last step's
        first = lesson.steps[0].do[0]
        if self.shown.progress.mode is Mode.TEST and lesson.challenge.answer:
            first = lesson.challenge.answer[0]
        app.editor_focused = app.app_name == GRAPH and not (
            graphs and isinstance(first, Menu | Tap)
        )
        self.run = LessonRun(app, lesson, self.shown.progress.mode)
        self.shown.session = self.run.session
        self.run.session.on_act = self._acted
        app.gate = self.run

    def _acted(self, act: Act, verdict: Verdict) -> None:
        """The gate judged a key, a menu choice or a tap of the student's: over the device the
        box tucks itself away (SDD-17 section 3.3), except at a key that changes nothing on the
        screen. Show me's own keys are its playback's (`_play`)."""
        run = self.run
        if run is None or run.session.mode is Mode.SHOW or act in _QUIET:
            return
        wrong = verdict is Verdict.REFUSED
        self.frame.pressed(
            panel.refused(run.session.target(), self.target_text) if wrong else ("", "")
        )

    def start(self) -> None:
        """Start, Play or Start test: the student's document is put aside until the end."""
        app = self.app
        lesson = panel.lesson_shown(self.shown)
        if app.busy or self.run is not None or lesson is None:
            return
        app.page.run_task(self._start, lesson)

    async def _start(self, lesson: Lesson) -> None:
        app = self.app
        app.keep_now()  # the student's work as it is, before the lesson takes the screen
        self.stash, self.stash_name = app.dump_document(), app.doc_name
        self.stash_app = app.app_name
        self.shown.progress.lesson = lesson.id
        self.shown.feedback = ""
        await self._open(lesson)
        self._save()
        app.refresh()
        if self.shown.progress.mode is Mode.SHOW:
            self.playing += 1
            await self._play(self.playing)

    def stop(self) -> None:
        """End (and Tutorials off): the gate goes, a dialog the lesson opened closes, and the
        student's own document comes back."""
        app = self.app
        self.playing += 1
        app.gate = None
        app.close_screen_form()  # View Window or Table Input, open for the lesson
        self.run = None
        self.shown.session = None
        self.shown.feedback = ""
        stash, self.stash = self.stash, None
        if stash is not None:
            app.page.run_task(self._restore, stash, self.stash_name, self.stash_app)
        app.refresh()

    async def _restore(self, stash: str, name: str, app_name: str = MAIN) -> None:
        app = self.app
        while app.busy:  # a calculation of the lesson's, still running
            await asyncio.sleep(0.05)
        await app.open_document(document.loads(stash))
        app.doc_name = name
        app.show_app(app_name)  # the application the student was in

    def _finished(self) -> None:
        run = self.run
        if run is None or run.session.lesson.id in self.shown.progress.finished:
            return
        self.shown.progress.finished.add(run.session.lesson.id)
        self._save()

    def back(self) -> None:
        """Back: the lesson's start is built again and the earlier steps replayed unseen."""
        if self.run is None or self.app.busy:
            return
        self.playing += 1
        self.app.page.run_task(self._back)

    async def _back(self) -> None:
        run, app = self.run, self.app
        if run is None:
            return
        todo = run.session.back()
        step = run.session.step
        await self._open(run.session.lesson)
        new = self.run
        assert new is not None
        app.gate = None  # the replay is not the student's: nothing is judged
        await self._settled()  # the application reads its lists as it opens
        for act in todo:
            asks = app.app_name == GRAPH and app.analysis is not None  # G-Solve's EXE
            if act == Key(lessons.EXE) and app.app_name not in OTHERS and not asks:
                await app.exe_now()
            else:  # another application's EXE is its own (it stores a cell, a box, a rule)
                new.perform(act)
                await self._settled()
        app.gate = new
        new.session.step, new.session.done_acts, new.session.hint = step, 0, ""
        app.refresh()

    async def _settled(self) -> None:
        """What the last act started (a cell stored, a graph drawn) begins, and is waited for."""
        app = self.app
        await asyncio.sleep(0.02)
        while app.busy or app.calculator.busy:
            await asyncio.sleep(0.02)

    def restart(self) -> None:
        run = self.run
        if run is None or self.app.busy:
            return
        self.playing += 1
        self.app.page.run_task(self._restart, run.session.lesson, self.playing)

    async def _restart(self, lesson: Lesson, token: int) -> None:
        await self._open(lesson)
        self.app.refresh()
        if self.shown.progress.mode is Mode.SHOW:
            await self._play(token)

    def check(self) -> None:
        run = self.run
        if run is None:
            return
        passed = run.session.check()
        self.shown.feedback_ok = passed
        self.shown.feedback = (
            "That is right. Well done."
            if passed
            else "Not yet. " + (run.session.lesson.challenge.hint or "Check your working.")
        )
        if passed:
            self._finished()
        self.app.refresh()

    def go_on(self) -> None:
        if self.run is not None:
            self.run.session.go_on()
            self.app.refresh()

    async def _play(self, token: int) -> None:
        """Show me: the route's acts one at a time, each after a pause, waiting for answers.
        Over the device the box tucks itself away as the first act runs, so the screen is seen;
        the student brings it back at the tab, and it stays."""
        first = True
        while token == self.playing and self.run is not None:
            run, app = self.run, self.app
            session = run.session
            if session.waiting is Waiting.FINISHED:
                self.shown.feedback, self.shown.feedback_ok = (
                    "That is the whole lesson. Try Guide me next.",
                    True,
                )
                app.refresh()
                return
            await asyncio.sleep(STEP_SECONDS / self.shown.progress.speed)
            if token != self.playing or self.run is not run:
                return
            if app.busy or app.calculator.busy or session.waiting is Waiting.RESULT:
                continue  # the engine has not answered yet (another application's EXE too)
            if session.waiting is Waiting.DIFFERS:
                session.go_on()
            act = session.next_act
            if act is None:
                run.settled()
            else:
                if first:
                    self.frame.pressed()
                    first = False
                run.perform(act)
            app.refresh()
