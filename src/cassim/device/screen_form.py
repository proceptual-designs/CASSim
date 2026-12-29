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
    replaces it. ▲ and ▼ change a choice box (and move between text boxes). With `arrow_focus`
    (the Nspire's, emulator run 9, R9-I4, R9-I5, R9-I7) ▲ and ▼ go round the boxes and the
    buttons instead, the first press in a box whose text is selected only dropping the
    selection; ▶ (or a tap) opens a choice box's list, where ▲ and ▼ show each option in the
    box, Enter keeps it and Esc puts the old one back; ◀ off a selection lands one before its
    end, clear deletes what is before the cursor, and Enter in a box being edited (a cursor, not
    a selection) only selects its text, the focus staying (run 10, R10-B2). Enter is otherwise
    OK (on a button, that button; in a live dialog's box, Calculate); Esc is `ESCAPE`. With
    `required`, OK with an empty box (one whose label does not say it is optional) opens a
    second dialog over this one (`alert`) instead (R9-I6).
    With `variables`, a text box's list is the Problem's variables, a tap on its ▸ opening it
    and a choice putting the name in the box (R9-FU-I-c); a box with `suggestions` lists those
    instead, and a text box with neither has no ▸ (`has_list`; run 10, R10-B3). A choice box's
    greyed options (`Field.greyed`) are in its list, but the arrows pass over them and a tap on
    one does nothing."""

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
    arrow_focus: bool = False  # the arrows' and clear's rules above (the Nspire's)
    required: bool = False  # OK with an empty box opens `alert` (the Nspire's command dialogs)
    variables: Callable[[], tuple[str, ...]] | None = None  # a text box's list (its ▸)
    alert: tuple[str, ...] = ()  # a second dialog over this one: its title, then its lines
    var_list: tuple[str, ...] = ()  # the focused text box's open list of variables
    _alert_box: int = 0  # the box the alert's OK goes back to
    _list_start: str | None = None  # the box's value when its list opened (Esc puts it back)

    def __post_init__(self) -> None:
        for box in self.fields:
            self.values.setdefault(box.name, box.default)
        first = next((n for n, box in enumerate(self.fields) if self._is_text(box)), 0)
        self.focus_on(first if self.fields else len(self.fields))
        if self.box is not None and self.box.cursor is not None:
            self.cursor, self.selected = min(self.box.cursor, self.cursor), False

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
        self.var_list = ()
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
        options = [value for value, _ in box.choices if value not in box.greyed]
        if not options:
            return
        here = options.index(self.value(box.name)) if self.value(box.name) in options else 0
        self._store(box.name, options[(here + step) % len(options)])

    def options(self) -> tuple[tuple[str, str], ...]:
        """The open list's options as (value, label): a choice box's, or the variables."""
        box = self.box
        if box is None:
            return ()
        if self.var_list:
            return tuple((name, name) for name in self.var_list)
        return box.choices

    def greyed(self, value: str) -> bool:
        """Whether the open list's option `value` is greyed: listed, but not to be chosen."""
        box = self.box
        return box is not None and not self.var_list and value in box.greyed

    def has_list(self, box: Field) -> bool:
        """Whether a text box has a ▸: the variables, or its own suggestions (R10-B3)."""
        return self._is_text(box) and (self.variables is not None or bool(box.suggestions))

    def _open_list(self, variables: bool = False) -> None:
        """Open the focused box's list: its choices, or (`variables`) its ▸'s list, its
        suggestions or the Problem's variables, one empty row when there are none (R9-FU-I-c)."""
        box = self.box
        if box is None:
            return
        if variables:
            if not self.has_list(box):
                return
            found = box.suggestions or (self.variables() if self.variables is not None else ())
            self.var_list = found or ("",)
        elif not box.choices:
            return
        self.listing = True
        self._list_start = self.value(box.name)

    def _step_list(self, step: int) -> None:
        """▲ or ▼ in an open list: the next option shows in the box at once (R9-I7), over any
        greyed one."""
        box = self.box
        options = [value for value, _ in self.options() if not self.greyed(value)]
        if box is None or not options:
            return
        value = self.value(box.name)
        here = options.index(value) if value in options else -1 if step > 0 else len(options)
        self._store(box.name, options[max(0, min(len(options) - 1, here + step))])
        self.cursor = len(self.value(box.name))

    def _close_list(self, *, keep: bool) -> None:
        """Close the open list, keeping what it shows or (Esc) putting the old value back."""
        box = self.box
        restore = self.arrow_focus or self.var_list
        if box is not None and not keep and restore and self._list_start is not None:
            self._store(box.name, self._list_start)
        if box is not None and self._is_text(box):  # the name put in is selected
            self.cursor, self.selected = len(self.value(box.name)), True
        self.listing, self.var_list, self._list_start = False, (), None

    def _empty_boxes(self) -> list[int]:
        """The boxes OK needs that are empty, in order, if `required`."""
        if not self.required:
            return []
        return [
            index
            for index, box in enumerate(self.fields)
            if self._is_text(box)
            and not box.optional
            and "optional" not in box.label.casefold()
            and not self.value(box.name).strip()
        ]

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
        empty = self._empty_boxes() if name == OK else []
        if empty:  # a second dialog names every empty box (R9-I6; CASSim lists them all)
            self._alert_box = empty[0]
            lead = "This box needs a value:" if len(empty) == 1 else "These boxes need a value:"
            names = (f"• {self.fields[index].label}" for index in empty)
            self.alert = ("Input error", lead, *names)
            return
        self.on_press(name)

    def key(self, binding: Binding) -> None:  # noqa: PLR0912 (one branch per key)
        """A key of the device's keypad or the computer's keyboard, or a tap's action
        (`form`: `tap:<n>`, `pick:<value>`, `press:<button>`, `keyboard`, `text:<value>`)."""
        action, arg = binding.action, binding.arg
        if self.alert:  # only its OK: Enter, Esc or a tap, back to the empty box
            if action in ("enter", "approximate", "escape") or (action, arg) == ("form", "alert"):
                self.alert = ()
                self.focus_on(self._alert_box)
                self.selected = False
            return
        if action == "form":
            self._form_action(arg)
            return
        if self.listing and self._list_key(action):
            return
        box = self.box
        if action == "escape":
            self.press(ESCAPE)
        elif action in ("tab", "shift_tab"):
            self.focus_on(self.focus + (1 if action == "tab" else -1))
        elif action in ("enter", "approximate"):
            if self.button is not None:
                self.press(self.button)
            elif self.live and box is not None and self._is_text(box):
                self.press(CALCULATE)
            elif self.arrow_focus and box is not None and self._is_text(box) and not self.selected:
                # a box being edited: Enter only selects its text; the next is OK (R10-B2)
                self.selected, self.cursor = True, len(self.value(box.name))
            else:
                self.press(OK)
        elif box is None:  # a button: the arrows go along the buttons
            if action in ("left", "up", "right", "down"):
                self.focus_on(self.focus + (1 if action in ("right", "down") else -1))
        elif not self.arrow_focus and not self._is_text(box):
            toggled = action == "insert" and arg == " " and box.toggle
            if action in ("up", "left"):
                self._choose(-1)
            elif action in ("down", "right") or toggled:
                self._choose(1)
        elif self.arrow_focus and action in ("up", "down") and not self.selected:
            self.focus_on(self.focus + (1 if action == "down" else -1))  # round, buttons too
        elif box.toggle:
            if action in ("left", "right") or (action == "insert" and arg == " "):
                self._choose(1)
        elif box.choices:
            if action == "right":  # ▶ opens the list (R9-I7)
                self._open_list()
        else:
            self._text_key(box, action, arg)

    def _list_key(self, action: str) -> bool:
        """A key in an open list; False for one that closes it and goes on as usual."""
        if action in ("up", "down"):
            self._step_list(1 if action == "down" else -1)
        elif action == "escape":
            self._close_list(keep=False)
        elif action in ("enter", "approximate", "select"):
            self._close_list(keep=True)
        else:
            self._close_list(keep=True)
            return False
        return True

    def _form_action(self, arg: str) -> None:
        verb, _, rest = arg.partition(":")
        if verb == "tap" and rest.isdigit():
            index = int(rest)
            again = index == self.focus
            was_open = self.listing
            self.focus_on(index)
            box = self.box
            if box is not None and box.toggle:
                self._choose(1)
            elif box is not None and box.choices:
                if not (again and was_open):  # one tap opens it (R9-I7)
                    self._open_list()
            elif box is not None:
                self.selected = not again  # a second tap puts the cursor at the end
            elif self.button is not None:
                self.press(self.button)
        elif verb == "vars" and rest.isdigit():  # a text box's ▸: the variables (R9-FU-I-c)
            self.focus_on(int(rest))
            if self.box is not None and self._is_text(self.box):
                self._open_list(variables=True)
        elif verb == "pick" and self.box is not None and not self.greyed(rest):
            self._store(self.box.name, rest)
            self._list_start = None
            self._close_list(keep=True)
        elif verb == "press":
            self.press(rest)
        elif verb == "keyboard":
            self.keyboard = not self.keyboard
        elif verb == "text" and self.box is not None:
            self._store(self.box.name, rest)  # typed with the system keyboard
            self.cursor, self.selected = len(rest), False

    def _move_key(self, text: str, action: str) -> None:
        """An arrow, Home or End in a text box."""
        if action in ("left", "right"):
            if self.selected:  # off a selection: to its start (one before its end, R9-I4) or end
                start = max(0, len(text) - 1) if self.arrow_focus else 0
                self.cursor = start if action == "left" else len(text)
            else:
                step = -1 if action == "left" else 1
                self.cursor = max(0, min(len(text), self.cursor + step))
            self.selected = False
        elif action in ("home", "end"):
            self.cursor, self.selected = (0 if action == "home" else len(text)), False
        elif self.arrow_focus:  # ▲ or ▼ off a selection only (R9-I5)
            self.cursor, self.selected = len(text), False
        else:  # to the box above or below
            boxes = len(self.fields)
            self.focus_on((self.focus + (1 if action == "down" else -1)) % boxes)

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
        elif action == "clear":  # with `arrow_focus`, only what is before the cursor (R9-I4)
            kept = text[self.cursor :] if self.arrow_focus and not self.selected else ""
            self._store(box.name, kept)
            self.cursor, self.selected = 0, False
        elif action in ("left", "right", "up", "down", "home", "end"):
            self._move_key(text, action)
        elif action == "select_all":
            self.selected, self.cursor = True, len(text)
