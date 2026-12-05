"""A dialog drawn on the device's own screen (SDD-15 section 9.6, decision 0047).

In Handheld and Tablet views a calculator's dialog (a command's dialog, Document settings,
Window settings) opens over the page inside the device's screen, as on the handheld, and its
boxes are CASSim's own: the device's keypad, or the computer's keyboard, types into the box that
has the focus. No text field of the browser takes the focus, so a phone or tablet does not open
its on-screen keyboard unless the person asks for it (`keyboard`).

`ScreenForm` is that dialog as data: its boxes (`Field`s, as a `Wizard` has), their values, the
focus and the text cursor, and the message of a box that will not do. Keys arrive as the
device's own `Binding`s; what the buttons do is the owner's (`on_press`). Nothing here knows
which device it belongs to, and nothing draws: `cassim.app.screen_form` draws it.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from cassim.device.editor import MARK
from cassim.device.keys import Binding
from cassim.device.wizard import Field

__all__ = ["CALCULATE", "CANCEL", "ESCAPE", "OK", "ScreenForm"]

OK, CANCEL, CALCULATE = "OK", "Cancel", "Calculate"
ESCAPE = "escape"  # what `on_press` hears for Esc: Cancel, or back to the dialog before
# The templates a dialog's one-line box can take, as the text they type (the cursor at MARK).
# Any other template key types nothing in a box.
_TEMPLATE_TEXT = {
    "fraction": "/",
    "root": f"√({MARK})",
    "nth_root": f"root({MARK})",
    "log": f"log({MARK})",
}


def _typed(text: str) -> tuple[str, int]:
    """Text a key types into a box, and where the cursor goes in it (after it, or at MARK)."""
    at = text.find(MARK)
    clean = text.replace(MARK, "")
    return clean, len(clean) if at < 0 else at


@dataclass
class ScreenForm:
    """An on-screen dialog: a box per field, then the buttons (`OK`, `Cancel`; a live dialog
    has `Calculate` first). Tab and shift+Tab go round the boxes and the buttons; the focused
    text box shows a cursor, and its text is selected when the focus comes to it, so typing
    replaces it. ▲ and ▼ change a choice box (and move between text boxes); Enter is OK (on a
    button, that button; in a live dialog's box, Calculate); Esc is `ESCAPE`."""

    title: str
    fields: tuple[Field, ...]
    on_press: Callable[[str], None]  # OK, Cancel, Calculate or ESCAPE
    buttons: tuple[str, ...] = (OK, CANCEL)
    hint: str = ""  # a line above the boxes ("Press ENTER in a box to calculate it.")
    live: bool = False  # Enter in a box presses Calculate (the Finance Solver)
    copies: Sequence[tuple[str, str]] = ()  # (source, target): typing in source sets target
    on_change: Callable[[dict[str, str]], None] | None = None  # after a box's value changes
    values: dict[str, str] = field(default_factory=dict)
    focus: int = 0  # a box (0 .. len(fields) - 1), then the buttons
    cursor: int = 0  # in the focused text box
    selected: bool = False  # the focused box's text is selected: typing replaces it
    listing: bool = False  # the focused choice box's list is open
    problems: str = ""  # why OK did not go ahead, shown in the dialog
    keyboard: bool = False  # the system keyboard types into the focused box (its button)
    calculated: str = ""  # the live box Calculate works out: the one the focus was in last

    def __post_init__(self) -> None:
        for box in self.fields:
            self.values.setdefault(box.name, box.default)
        first = next((n for n, box in enumerate(self.fields) if self._is_text(box)), 0)
        self.focus_on(first if self.fields else len(self.fields))

    # -- where the focus is --------------------------------------------------------------------

    @property
    def stops(self) -> int:
        """The places Tab goes: every box, then every button."""
        return len(self.fields) + len(self.buttons)

    @property
    def box(self) -> Field | None:
        """The focused box, or None when a button has the focus."""
        return self.fields[self.focus] if self.focus < len(self.fields) else None

    @property
    def button(self) -> str | None:
        index = self.focus - len(self.fields)
        return self.buttons[index] if 0 <= index < len(self.buttons) else None

    @staticmethod
    def _is_text(box: Field) -> bool:
        return not box.choices and not box.toggle

    def focus_on(self, index: int) -> None:
        """Move the focus; a text box's text is selected, with the cursor at its end."""
        self.focus = index % self.stops if self.stops else 0
        self.listing = False
        box = self.box
        self.selected = box is not None and self._is_text(box)
        self.cursor = len(self.values.get(box.name, "")) if box is not None else 0
        if box is not None and self._is_text(box):
            self.calculated = box.name

    def focus_field(self, name: str) -> None:
        index = next((n for n, box in enumerate(self.fields) if box.name == name), None)
        if index is not None:
            self.focus_on(index)

    # -- values ---------------------------------------------------------------------------------

    def value(self, name: str) -> str:
        return self.values.get(name, "")

    def set(self, name: str, value: str, *, focus: bool = False) -> None:
        """Put `value` in a box (Show me, a live dialog's answer), with its copies."""
        if focus:
            self.focus_field(name)
        self._store(name, value)
        if self.box is not None and self.box.name == name:
            self.cursor = len(value)

    def _store(self, name: str, value: str) -> None:
        self.values[name] = value
        for source, target in self.copies:
            if source == name:
                self.values[target] = value
        if self.on_change is not None:
            self.on_change(dict(self.values))

    def _choose(self, step: int) -> None:
        """A choice box to the option before or after its own, or a toggle flipped."""
        box = self.box
        if box is None:
            return
        if box.toggle:
            self._store(box.name, "0" if self.value(box.name) == "1" else "1")
            return
        options = [value for value, _ in box.choices]
        if not options:
            return
        here = options.index(self.value(box.name)) if self.value(box.name) in options else 0
        self._store(box.name, options[(here + step) % len(options)])

    def choice_label(self, box: Field) -> str:
        """What a choice box shows: its option's label."""
        value = self.value(box.name)
        return next((label for choice, label in box.choices if choice == value), value)

    # -- keys -----------------------------------------------------------------------------------

    def press(self, name: str) -> None:
        """A button, or Esc: the owner acts (OK may leave the dialog open with `problems`)."""
        self.listing = False
        if name == CALCULATE and not self.calculated:
            self.problems = "Put the cursor in the box to calculate first."
            return
        self.on_press(name)

    def key(self, binding: Binding) -> None:  # noqa: PLR0912 (one branch per key)
        """A key of the device's keypad or the computer's keyboard, or a tap's action
        (`form`: `tap:<n>`, `pick:<value>`, `press:<button>`, `keyboard`, `text:<value>`)."""
        action, arg = binding.action, binding.arg
        if action == "form":
            self._form_action(arg)
            return
        box = self.box
        if action == "escape":
            if self.listing:
                self.listing = False
            else:
                self.press(ESCAPE)
        elif action in ("tab", "shift_tab"):
            self.focus_on(self.focus + (1 if action == "tab" else -1))
        elif action in ("enter", "approximate"):
            if self.listing:
                self.listing = False
            elif self.button is not None:
                self.press(self.button)
            elif self.live and box is not None and self._is_text(box):
                self.press(CALCULATE)
            else:
                self.press(OK)
        elif box is None:  # a button: the arrows go along the buttons
            if action in ("left", "up", "right", "down"):
                self.focus_on(self.focus + (1 if action in ("right", "down") else -1))
        elif not self._is_text(box):
            toggled = action == "insert" and arg == " " and box.toggle
            if action in ("up", "left"):
                self._choose(-1)
            elif action in ("down", "right") or toggled:
                self._choose(1)
        else:
            self._text_key(box, action, arg)

    def _form_action(self, arg: str) -> None:
        verb, _, rest = arg.partition(":")
        if verb == "tap" and rest.isdigit():
            index = int(rest)
            again = index == self.focus
            self.focus_on(index)
            box = self.box
            if box is not None and box.toggle:
                self._choose(1)
            elif box is not None and box.choices:
                self.listing = not again or not self.listing
            elif box is not None:
                self.selected = not again  # a second tap puts the cursor at the end
            elif self.button is not None:
                self.press(self.button)
        elif verb == "pick" and self.box is not None:
            self._store(self.box.name, rest)
            self.listing = False
        elif verb == "press":
            self.press(rest)
        elif verb == "keyboard":
            self.keyboard = not self.keyboard
        elif verb == "text" and self.box is not None:
            self._store(self.box.name, rest)  # typed with the system keyboard
            self.cursor, self.selected = len(rest), False

    def _text_key(self, box: Field, action: str, arg: str) -> None:  # noqa: PLR0912 (one branch per key)
        text = self.value(box.name)
        if action in ("insert", "insert_linear", "paste", "power", "template"):
            if action == "power":
                arg = "^" + arg
            elif action == "template":
                arg = _TEMPLATE_TEXT.get(arg, "")
            elif action == "paste":
                arg = arg.splitlines()[0] if arg else ""
            typed, at = _typed(arg)
            if not typed:
                return
            if self.selected:
                text, self.cursor = "", 0
            self._store(box.name, text[: self.cursor] + typed + text[self.cursor :])
            self.cursor += at
            self.selected = False
        elif action == "backspace":
            if self.selected:
                self._store(box.name, "")
                self.cursor = 0
            elif self.cursor:
                self._store(box.name, text[: self.cursor - 1] + text[self.cursor :])
                self.cursor -= 1
            self.selected = False
        elif action == "delete":
            if self.selected:
                self._store(box.name, "")
                self.cursor = 0
            elif self.cursor < len(text):
                self._store(box.name, text[: self.cursor] + text[self.cursor + 1 :])
            self.selected = False
        elif action == "clear":
            self._store(box.name, "")
            self.cursor, self.selected = 0, False
        elif action in ("left", "right"):
            if self.selected:  # off a selection: to its start or its end
                self.cursor = 0 if action == "left" else len(text)
            else:
                step = -1 if action == "left" else 1
                self.cursor = max(0, min(len(text), self.cursor + step))
            self.selected = False
        elif action in ("home", "end"):
            self.cursor, self.selected = (0 if action == "home" else len(text)), False
        elif action in ("up", "down"):  # to the box above or below
            boxes = len(self.fields)
            self.focus_on((self.focus + (1 if action == "down" else -1)) % boxes)
        elif action == "select_all":
            self.selected, self.cursor = True, len(text)
