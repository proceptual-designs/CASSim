"""The Program application's menus, as data (user's guide pp. 189-190 and 12-4, which gives each
command's menu). The Program Editor's Ctrl, I/O and Misc type a command at the cursor; one that
Cauchy's programs do not have yet keeps its place, greyed.
"""

from __future__ import annotations

from cassim.core.code import LANGUAGES
from cassim.device.code_typing import BLOCKS, INDENTS
from cassim.devices.classpad.dialect.syntax import LATER, PROGRAM
from cassim.devices.classpad.menus import Choice, MenuBar

NEW, OPEN, SAVE, SAVE_AS, CLOSE = "new", "open", "save", "save_as", "close"
# The device's own names for its windows, dialogs and items
NEW_FILE, OPEN_FILE, CLOSE_FILE, SAVE_FILE_AS = "New File", "Open File", "Close File", "Save As"
MODE_CHANGE, RUN_PROGRAM, CLEAR_ALL = "Mode Change", "Run Program", "Clear All"
PROGRAM_LOADER, PROGRAM_EDITOR = "Program Loader", "Program Editor"
PROGRAM_OUTPUT, TEXT_CONTENTS = "Program Output", "Text File Contents"
RUN, TRACE, EDITOR, LOADER = "run", "trace", "editor", "loader"
_NO_SPACE = """
Break Pause Skip Stop Default Then Else IfEnd WhileEnd Next Do SwitchEnd ClrText DispText
SetStandard SetDecimal SetReal SetComplex SetDegree SetRadian SetGrad
"""  # these take nothing after them
_ALONE = frozenset(_NO_SPACE.split())
_BUILT = (
    frozenset({*PROGRAM.commands, *PROGRAM.statements, *PROGRAM.stops})
    - {name.casefold() for name in LATER}
) | {"strtoexp(", "define", "delvar"}


def _command(name: str) -> Choice:
    if name.casefold() not in _BUILT:
        return Choice(name)
    space = "" if name in _ALONE or name.endswith("(") else " "
    return Choice(name, f"insert:{name}{space}")


def _menu(label: str, names: str) -> Choice:
    return Choice(label, items=tuple(_command(name) for name in names.split()))


def _signs(label: str, signs: str) -> Choice:
    return Choice(label, items=tuple(Choice(sign, f"insert:{sign}") for sign in signs.split()))


_LOGIC = Choice(
    "Logic",
    items=(
        *(Choice(sign, f"insert:{sign}") for sign in ("=", "≠", "<", ">", "≤", "≥")),
        *(Choice(word, f"insert: {word} ") for word in ("and", "or", "xor")),
        Choice("not", "insert:not "),
    ),
)
OWN = "ClassPad Basic"
LANGUAGE_CHOICES = (("", OWN), *((key, f"{name} (CASSim)") for key, name in LANGUAGES.items()))


def _marked(label: str, action: str, *, on: bool) -> Choice:
    return Choice(f"● {label}" if on else label, action)


def _languages(language: str) -> Choice:
    """The file in another language: CASSim's own (SDD-19 part 6)."""
    names = {"": OWN, **LANGUAGES}
    choices = (_marked(name, f"language:{key}", on=key == language) for key, name in names.items())
    return Choice("Language", items=tuple(choices), extra=True)


_FILES = (Choice(NEW_FILE, NEW), Choice(OPEN_FILE, OPEN))
LOADER_MENUS: MenuBar = (
    ("Edit", (*_FILES, Choice("Open Editor", EDITOR, rule=True))),
    ("Run", (Choice(RUN_PROGRAM, RUN), Choice("Trace Program", TRACE, extra=True))),
)
_EDIT = (
    *_FILES,
    Choice(CLOSE_FILE, CLOSE),
    Choice("Save File", items=(Choice("Save", SAVE), Choice(SAVE_FILE_AS, SAVE_AS))),
    Choice(MODE_CHANGE, items=(Choice("'Normal", "mode:normal"), Choice("'Text", "mode:text"))),
    Choice("Compress"),
    Choice(
        "Search",
        items=(
            Choice("New Search", "search"),
            Choice("Search Next", "search_next"),
            Choice("Jump to Top", "top"),
            Choice("Jump to Bottom", "bottom"),
        ),
    ),
    Choice("Cut", "cut", rule=True),
    Choice("Copy", "copy"),
    Choice("Paste", "paste"),
    Choice("Select All", "select_all"),
)
_CTRL = (
    Choice("⇒", "insert:⇒"),
    Choice(":", "insert::"),
    Choice(
        "Misc",
        items=(
            Choice("'", "insert:'"),
            Choice('"', 'insert:"'),
            _command("Define"),
        ),
    ),
    _menu("Control", "Break Pause Return Skip Stop Wait"),
    _LOGIC,
    _menu("If", "If Then ElseIf Else IfEnd"),
    _menu("For", "For To Step Next"),
    _menu("While", "While WhileEnd"),
    _menu("Do", "Do LpWhile"),
    _menu("Switch", "Switch Case Default SwitchEnd"),
    _menu("Jump", "Goto Lbl"),
)
_IO = (
    _menu("Input", "GetKey GetPen Input InputFunc InputStr"),
    _menu("Output", "Locate Message Print PrintNatural"),
    _menu(
        "Display",
        "DispDfrTbl DispDQTbl DispFibTbl DispFTable DispListEditor DispQutTbl DispSeqTbl "
        "DispSmryTbl DispStat DispText",
    ),
    _menu("Clear", "ClrGraph ClrText Cls"),
    _menu(
        "Draw",
        "DrawConics DrawFTGCon DrawFTGPlot DrawGraph DrawSeqCon DrawSeqPlt DrawSeqEtrCon "
        "DrawSeqEtrPlt DrawShade DrawStat",
    ),
    _menu("Sketch", "Circle Distance Horizontal Inverse Line NormalLine TangentLine Text Vertical"),
)
_MISC = (
    _menu("String(1)", "ChrToNum ExpToStr NumToChr NumToStr StrCmp StrInv StrJoin StrLeft StrLen"),
    _menu("String(2)", "StrLwr StrMid StrRight StrRotate StrShift StrSrc strToExp( StrUpr"),
    _menu(
        "Setup(1)",
        "DefaultSetup SetComplex SetDecimal SetDegree SetGrad SetRadian SetReal SetStandard",
    ),
    _menu("Setup(2)", "SetFix SetNormal SetSci"),
    _menu("Variable", "CopyVar DelVar GetType Local Lock MoveVar Rename Unlock"),
    _menu("Graph&Table", "GraphType GTSelOff GTSelOn ViewWindow ZAuto ZFactor"),
)
EDITOR_MENUS: MenuBar = (
    ("Edit", (*_EDIT, _languages(""))),
    ("Ctrl", _CTRL),
    ("I/O", _IO),
    ("Misc", _MISC),
)


def code_menus(language: str, indent: int) -> MenuBar:
    """The editor's for pseudocode or Python: their own blocks in place of the commands."""
    kept = tuple(Choice(c.label, rule=c.rule) if c.label == MODE_CHANGE else c for c in _EDIT)
    blocks = tuple(Choice(label, f"block:{at}") for at, (label, _) in enumerate(BLOCKS[language]))
    widths = (_marked(f"{n} spaces", f"indent:{n}", on=n == indent) for n in INDENTS)
    return (
        ("Edit", (*kept, _languages(language), Choice("Indent", items=tuple(widths), extra=True))),
        ("Insert", blocks),
    )
