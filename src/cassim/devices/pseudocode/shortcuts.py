"""Pseudocode & Python's keyboard shortcuts (Simon, 2026-12-18): one table for the keys, the
buttons' hover hints and CASSim > Keyboard shortcuts…, so the three always agree.

Keys a browser keeps for itself are not used: F5 reloads the page and Alt+Home opens the home
page, so Run is Ctrl+Enter. Step and Back are Alt+→ and Alt+←, as Noether's page keys are, so the
arrows still move the caret in the code; First and Last are Alt+Shift+← and Alt+Shift+→, which a
Chromebook has (it has no Page Up or Page Down: Simon, 2026-12-20), and Alt+Page Up and Alt+Page
Down still work. On a Mac, Command counts as Ctrl and Option is Alt (Cmd+arrows move to the ends
of a line, so they are not used).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Shortcut:
    action: str  # what the app does (`CodeApp.shortcut`)
    keys: tuple[str, ...]  # as `cassim.app.keyboard.key_name` spells them
    shown: str  # the keys as a person reads them
    what: str  # what it does, for the dialog


SHORTCUTS: tuple[Shortcut, ...] = (
    # Doc's standard keys (Simon, 2026-12-20), shown beside their items in Computer view. Not
    # Ctrl+N: a browser tab opens a new window on it, whatever the page asks.
    Shortcut("open", ("ctrl+o",), "Ctrl+O", "Open a saved program"),
    Shortcut("save", ("ctrl+s",), "Ctrl+S", "Save the program"),
    Shortcut("help", ("F1",), "F1", "This app's help page"),
    Shortcut("run", ("ctrl+Enter",), "Ctrl+Enter", "Run the program"),
    Shortcut("step", ("alt+ArrowRight",), "Alt+→", "Step: the next line of the trace"),
    Shortcut("back", ("alt+ArrowLeft",), "Alt+←", "Back: the line before"),
    Shortcut(
        "first",
        ("alt+shift+ArrowLeft", "alt+PageUp"),
        "Alt+Shift+←",
        "First: the start of the trace (or Alt+Page Up)",
    ),
    Shortcut(
        "last",
        ("alt+shift+ArrowRight", "alt+PageDown"),
        "Alt+Shift+→",
        "Last: the end of the trace (or Alt+Page Down)",
    ),
    Shortcut("language", ("alt+p",), "Alt+P", "Switch between Pseudocode and Python"),
    Shortcut("layout", ("alt+t",), "Alt+T", "The next trace layout"),
    Shortcut("comment", ("ctrl+/",), "Ctrl+/", "Comment or uncomment the lines selected"),
    Shortcut(
        "autoformat", ("alt+shift+f",), "Alt+Shift+F", "Autoformat: tidy the indenting and spacing"
    ),
    Shortcut("console", ("alt+c",), "Alt+C", "Open or close the Console"),
    Shortcut("symbols", ("alt+s",), "Alt+S", "Symbols and templates (√π)"),
    Shortcut("larger", ("alt+=",), "Alt+=", "Larger text"),
    Shortcut("smaller", ("alt+-",), "Alt+−", "Smaller text"),
)
BY_KEY: dict[str, str] = {key: s.action for s in SHORTCUTS for key in s.keys}
BY_ACTION: dict[str, Shortcut] = {s.action: s for s in SHORTCUTS}
# Alt+arrows: on a Mac or iPad, in text they move by a word, so there they edit the text
TRACE_KEYS = frozenset({"step", "back", "first", "last"})
NOTE = "Hover over a button to see its shortcut. Alt+Shift+C, T and H choose the view."


def hint(action: str, label: str) -> str:
    """A button's hover hint: what it does and its shortcut, such as "Run (Ctrl+Enter)"."""
    return f"{label} ({BY_ACTION[action].shown})"


def toggle_comment(lines: list[str], marker: str) -> list[str]:
    """Ctrl+/: comment the lines out, after their indent, or, when every line with text is a
    comment already, take the marker (and one space after it) off again."""
    filled = [line for line in lines if line.strip()]
    if filled and all(line.lstrip().startswith(marker) for line in filled):
        out = []
        for line in lines:
            body = line.lstrip()
            indent = line[: len(line) - len(body)]
            uncommented = indent + body[len(marker) :].removeprefix(" ")
            out.append(uncommented if body.startswith(marker) else line)
        return out
    return [
        line[: len(line) - len(line.lstrip())] + f"{marker} " + line.lstrip()
        if line.strip()
        else line
        for line in lines
    ]
