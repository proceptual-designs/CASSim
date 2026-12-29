"""The Main application's Action and Interactive menus, as data (SDD-16 section 4.3; slice 8e).

**Action** inserts a command's text at the caret, such as `solve(`. **Interactive** puts the
command in place of the selected part of the entry line, asking in a dialog for its other
arguments, and runs the line at once. With nothing selected the dialog asks for everything and the
command goes in at the caret (How Do I book pp. 18, 24, 34, 89, 100: cp-howto-notes.md 2 and 3).
A command that needs nothing more (`factor`) runs on a selection without a dialog.

The menus' order and the dialogs' fields are as the How Do I book shows them where it does
(cp-howto-notes.md 1 and 2): the top levels, most submenus, and the lim, solve, diff, ∫, expand,
Define, invert and distribution dialogs. Advanced, List and Action's Assistant follow the user's
guide's order (digest 3.5); the fMin, fMax, tanLine, normal, Σ, ∏, arcLen, taylor, impDiff and
dSolve dialogs are our reading of their arguments, as the book shows none of them.

An item whose command the ClassPad dialect does not know yet is greyed, keeping its place
(SDD-15: unavailable items greyed, not hidden).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace

from cassim.device.editor import is_catalog_name
from cassim.device.wizard import Field, Wizard

__all__ = [
    "ACTION",
    "CLEAR_VARIABLES",
    "EDIT",
    "EXPRESSION_FIELD",
    "INTERACTIVE",
    "SETTINGS",
    "Choice",
    "Item",
    "applied",
    "built",
    "dialog",
    "enabled",
    "placed",
]


@dataclass(frozen=True)
class Item:
    """A menu entry. A leaf has a `command` (the catalog name) and inserts `text`; an item
    with `items` opens a submenu."""

    label: str
    command: str = ""
    text: str = ""
    items: tuple[Item, ...] = ()


# Labels that differ from the command typed: the product is drawn ∏ (book p. 18); the
# quartiles and the list differences as the emulator writes them (check 2, G7e)
_LABELS = {"Π": "∏", "ΔList": "⊿list"}


def _c(name: str, text: str = "") -> Item:
    return Item(_LABELS.get(name, name), command=name, text=text or f"{name}(")


def _commands(names: str) -> tuple[Item, ...]:
    return tuple(_c(name) for name in names.split())


def _menu(label: str, *items: Item) -> Item:
    return Item(label, items=items)


_TRANSFORMATION = _menu(
    "Transformation",
    *_commands("approx simplify expand"),
    _menu("factor", *_commands("factor rFactor factorOut")),
    *_commands("combine collect tExpand tCollect expToTrig trigToExp"),
    _menu("Fraction", *_commands("toFrac propFrac")),
    _menu("DMS", *_commands("dms toDMS")),
)
_ADVANCED = _menu(
    "Advanced", *_commands("solve dSolve taylor laplace invLaplace fourier invFourier FFT IFFT")
)
_CALCULATION = _menu(
    "Calculation",
    *_commands("diff impDiff ∫ lim Σ Π rangeAppoint mod"),
    _menu("line", *_commands("tanLine normal arcLen")),
    _menu("fMin/fMax", *_commands("fMin fMax")),
    _menu("gcd/lcm", *_commands("gcd lcm")),
    _menu("fraction", *_commands("denominator numerator")),
)
_COMPLEX = _menu("Complex", *_commands("arg conjg re im cExpand compToPol compToTrig compToRect"))
_LIST = _menu(
    "List",
    _menu(
        "Create",
        *_commands("seq augment fill subList shift rotate sortA sortD listToMat matToList"),
    ),
    _menu("Statistics", *_commands("min max mean median mode Q₁ Q₃ percentile stdDev variance")),
    _menu("Calculation", *_commands("dim sum prod cuml ΔList percent polyEval sequence sumSeq")),
)
_MATRIX = _menu(
    "Matrix",
    _menu("Create", *_commands("trn augment ident fill subMat diag listToMat matToList")),
    _menu("Calculation", *_commands("dim det norm rank ref rref eigVl eigVc LU QR")),
    _menu(
        "Row&Column",
        *_commands("swap mRow mRowAdd rowAdd rowDim rowNorm colDim colNorm"),
    ),
)
_VECTOR = _menu(
    "Vector",
    *_commands("augment fill dim unitV angle norm crossP dotP toRect toPol toSph toCyl"),
)
_EQUATION = _menu(
    "Equation/Inequality",
    *_commands("solve dSolve rewrite exchange eliminate absExpand andConnect getRight getLeft"),
    _menu(
        "Logic",
        _c("and", " and "),
        _c("or", " or "),
        _c("xor", " xor "),
        _c("not"),
    ),
)
_ASSISTANT = _menu("Assistant", *_commands("arrange replace invert Clear_a_z"))  # the guide's
# Interactive's own Assistant ends with apply (book p. 51; check 7, BK6)
_INTERACTIVE_ASSISTANT = _menu("Assistant", *_commands("arrange replace invert apply"))
_DISTRIBUTION = _menu(
    "Distribution/Inv. Dist",
    _menu("Continuous", *_commands("normPDf normCDf tPDf tCDf chiPDf chiCDf fPDf fCDf")),
    _menu(
        "Discrete",
        *_commands(
            "binomialPDf binomialCDf poissonPDf poissonCDf geoPDf geoCDf hypergeoPDf hypergeoCDf"
        ),
    ),
    _menu(
        "Inverse",
        *_commands(
            "invNormCDf invTCDf invChiCDf invFCDf "
            "invBinomialCDf invPoissonCDf invGeoCDf invHypergeoCDf"
        ),
    ),
)
# The submenus and their commands in the emulator's order (check 1, C0; check 2, G7k and H8)
_FINANCIAL = _menu(
    "Financial",
    _menu("Simple Interest", *_commands("simpInt simpFV")),
    _menu("Compound Interest", *_commands("cmpdN cmpdIR cmpdPV cmpdPmt cmpdFV")),
    _menu("Cash Flow", *_commands("cashNPV cashIRR cashPBP cashNFV")),
    _menu("Amortization", *_commands("amortBal amortInt amortPrn amortSumInt amortSumPrn")),
    _menu("Interest Conversion", *_commands("convEff convNom")),
    _menu("Cost/Sell/Margin", *_commands("priceCost priceSell priceMargin")),
    _c("dayCount"),
    _menu(
        "Bond Calculation", *_commands("bondPriceDate bondYieldDate bondPriceTerm bondYieldTerm")
    ),
)
CLEAR_VARIABLES = "Clear All Variables"  # an item that does Edit's, not a command it types
_BEFORE = (_TRANSFORMATION, _ADVANCED, _CALCULATION, _COMPLEX, _LIST, _MATRIX, _VECTOR, _EQUATION)
_AFTER = (_DISTRIBUTION, _FINANCIAL)

ACTION = (
    *_BEFORE,
    _ASSISTANT,
    *_AFTER,
    _menu(
        "Command",
        _c("Define", "Define "),
        *_commands("DispStat Clear_a_z"),
        _c("DelVar", "DelVar "),  # a command, not a function: a space, as Define
        # Edit's Clear All Variables, at the end of the list (check 2, G7l)
        Item(CLEAR_VARIABLES, command=CLEAR_VARIABLES),
    ),
)
# Interactive has the same submenus, its own Assistant, and Define (a dialog) last (book p. 24).
INTERACTIVE = (*_BEFORE, _INTERACTIVE_ASSISTANT, *_AFTER, _c("Define"))

# Commands the menus offer that are words of the language, not catalog functions.
WORDS = frozenset({"and", "or", "xor", "not", "Define", "DelVar", CLEAR_VARIABLES})
# The menus' commands the ClassPad dialect has. Kept here, not read from the catalog, because
# loading the catalog loads SymPy, which the UI leaves to the engine; a test keeps it in step.
READY = frozenset(
    [
        "simpInt",  # the Financial app's formulas (2026-12-15; UG 11-4)
        "simpFV",  # the Financial app's formulas (2026-12-15; UG 11-4)
        "cmpdN",  # the Financial app's formulas (2026-12-15; UG 11-4)
        "cmpdIR",  # the Financial app's formulas (2026-12-15; UG 11-4)
        "cmpdPV",  # the Financial app's formulas (2026-12-15; UG 11-4)
        "cmpdPmt",  # the Financial app's formulas (2026-12-15; UG 11-4)
        "cmpdFV",  # the Financial app's formulas (2026-12-15; UG 11-4)
        "cashNPV",  # the Financial app's formulas (2026-12-15; UG 11-4)
        "cashIRR",  # the Financial app's formulas (2026-12-15; UG 11-4)
        "cashPBP",  # the Financial app's formulas (2026-12-15; UG 11-4)
        "cashNFV",  # the Financial app's formulas (2026-12-15; UG 11-4)
        "amortBal",  # the Financial app's formulas (2026-12-15; UG 11-4)
        "amortInt",  # the Financial app's formulas (2026-12-15; UG 11-4)
        "amortPrn",  # the Financial app's formulas (2026-12-15; UG 11-4)
        "amortSumInt",  # the Financial app's formulas (2026-12-15; UG 11-4)
        "amortSumPrn",  # the Financial app's formulas (2026-12-15; UG 11-4)
        "convEff",  # the Financial app's formulas (2026-12-15; UG 11-4)
        "convNom",  # the Financial app's formulas (2026-12-15; UG 11-4)
        "priceCost",  # the Financial app's formulas (2026-12-15; UG 11-4)
        "priceSell",  # the Financial app's formulas (2026-12-15; UG 11-4)
        "priceMargin",  # the Financial app's formulas (2026-12-15; UG 11-4)
        "dayCount",  # the Financial app's formulas (2026-12-15; UG 11-4)
        "bondPriceDate",  # the Financial app's formulas (UG 11-4)
        "bondYieldDate",  # the Financial app's formulas (UG 11-4)
        "bondPriceTerm",  # the Financial app's formulas (UG 11-4)
        "bondYieldTerm",  # the Financial app's formulas (UG 11-4)
        "ΔList",  # the Nspire's, filed under its own name since run 12 (AN8)
        "colDim",  # shared with the Nspire (2026-12-14; UG p. 74-75)
        "colNorm",  # shared with the Nspire (2026-12-14; UG p. 74-75)
        "diag",  # shared with the Nspire (2026-12-14; UG p. 74-75)
        "mRow",  # shared with the Nspire (2026-12-14; UG p. 74-75)
        "mRowAdd",  # shared with the Nspire (2026-12-14; UG p. 74-75)
        "ref",  # its own: no largest-entry pivot (check 5 AN9)
        "rowAdd",  # shared with the Nspire (2026-12-14; UG p. 74-75)
        "rowDim",  # shared with the Nspire (2026-12-14; UG p. 74-75)
        "rowNorm",  # shared with the Nspire (2026-12-14; UG p. 74-75)
        "absExpand",
        "angle",
        "approx",
        "arcLen",
        "arg",
        "augment",
        "binomialCDf",
        "binomialPDf",
        "cExpand",
        "combine",
        "compToPol",
        "compToTrig",
        "conjg",
        "crossP",
        "dSolve",
        "det",
        "diff",
        "dim",
        "dms",
        "dotP",
        "eigVc",
        "eigVl",
        "expand",
        "fCDf",
        "fMax",
        "fMin",
        "fPDf",
        "fourier",
        "factor",
        "gcd",
        "im",
        "impDiff",
        "invNormCDf",
        "invPoissonCDf",
        "lcm",
        "lim",
        "max",
        "mean",
        "median",
        "min",
        "mod",
        "norm",
        "normCDf",
        "normal",
        "normPDf",
        "poissonCDf",
        "poissonPDf",
        "polyEval",
        "propFrac",
        "re",
        "rref",
        "seq",
        "simplify",
        "solve",
        "sortA",
        "sortD",
        "stdDev",
        "subMat",
        "sum",
        "sumSeq",
        "tCDf",
        "tCollect",
        "tExpand",
        "tPDf",
        "tanLine",
        "taylor",
        "toFrac",
        "toPol",
        "trn",
        "unitV",
        "variance",
        "Π",
        "Σ",
        "∫",
        # `dialect.action`, from ClassPad check 6 (2026-12-25)
        *[
            "rFactor",
            "factorOut",
            "collect",
            "expToTrig",
            "trigToExp",
            "toDMS",
            "laplace",
            "invLaplace",
            "invFourier",
            "FFT",
            "IFFT",
            "rangeAppoint",
            "denominator",
            "numerator",
            "compToRect",
            "fill",
            "subList",
            "shift",
            "rotate",
            "listToMat",
            "matToList",
            "mode",
            "Q₁",
            "Q₃",
            "percentile",
            "prod",
            "cuml",
            "percent",
            "sequence",
            "ident",
            "rank",
            "LU",
            "QR",
            "swap",
            "toRect",
            "toSph",
            "toCyl",
            "rewrite",
            "exchange",
            "eliminate",
            "andConnect",
            "getRight",
            "getLeft",
            "apply",
            "arrange",
            "replace",
            "invert",
            "chiPDf",
            "chiCDf",
            "geoPDf",
            "geoCDf",
            "hypergeoPDf",
            "hypergeoCDf",
            "invTCDf",
            "invChiCDf",
            "invFCDf",
            "invBinomialCDf",
            "invGeoCDf",
            "invHypergeoCDf",
        ],
    ]
)


def is_command(name: str) -> bool:
    """Whether `name` is drawn upright, as one of the ClassPad's commands or functions."""
    return name in READY or is_catalog_name(name)


def enabled(item: Item) -> bool:
    """Whether the item can be chosen: a submenu always; a command when the dialect has it."""
    return bool(item.items) or item.command in WORDS or item.command in READY


# ---- the Edit and Settings menus ---------------------------------------------------------------


@dataclass(frozen=True)
class Choice:
    """An item of the Edit or Settings menu: `action` names what the app does; an item with no
    action is greyed (not built). `rule` draws a line above it, as the device groups them; an
    item with `items` opens a submenu. `extra`: a CASSim extra, which the device does not have."""

    label: str
    action: str = ""
    rule: bool = False
    items: tuple[Choice, ...] = ()
    extra: bool = False


# Another application's menu bar (Statistics, Financial, ...): each menu's label and its items
type MenuBar = tuple[tuple[str, tuple[Choice, ...]], ...]


def path_of(bar: MenuBar, action: str) -> tuple[str, ...]:
    """The labels from the menu bar down to the item that does `action` (`Calc`,
    `Regression`, `Linear Reg`), as a lesson names it; `(action,)` when no item does."""

    def inside(choices: tuple[Choice, ...]) -> tuple[str, ...] | None:
        for choice in choices:
            if choice.action == action and not choice.items:
                return (choice.label,)
            found = inside(choice.items)
            if found is not None:
                return (choice.label, *found)
        return None

    for label, choices in bar:
        found = inside(choices)
        if found is not None:
            return (label, *found)
    return (action,)


def action_at(bar: MenuBar, path: tuple[str, ...]) -> str:
    """The action of the item at `path` on the menu bar; LookupError when there is none, or
    it is greyed (not built) or opens a submenu."""
    choices = next((items for label, items in bar if path[:1] == (label,)), None)
    found: Choice | None = None
    for label in path[1:]:
        found = next((c for c in choices or () if c.label == label), None)
        if found is None:
            msg = f"no menu item {label!r} in {path!r}"
            raise LookupError(msg)
        choices = found.items
    if found is None or found.items or not found.action:
        msg = f"not a command: {path!r}" if found is None or found.items else f"not built: {path!r}"
        raise LookupError(msg)
    return found.action


# Main's Edit menu, seen on the emulator (classpad-shots/B2-edit-menu-nonempty.png) and in a
# video (rvtpXN9m2R8 0:24).
EDIT = (
    Choice("Undo/Redo", "undo"),
    Choice("Cut", "cut"),
    Choice("Copy", "copy"),
    Choice("Paste", "paste"),
    Choice("Select All", "select_all"),
    Choice("Delete", "delete"),
    Choice("Clear All Variables", "clear_variables", rule=True),
    Choice("Clear All", "clear_all"),
)
# The Graph window's Zoom and Analysis menus (digest, Graph & Table, pp. 96 and 103-105; the
# emulator's order, check 2, rows I1, I12 and I15); the items not built yet keep their places,
# greyed. The Quick items sit in a Quick submenu at the end of Zoom (`QUICK_MENU`).
QUICK_MENU = "Quick"
ZOOM = (  # `classpad.zooms`
    Choice("Box", "box"),
    Choice("Factor", "factor"),
    Choice("Zoom In", "zoom_in"),
    Choice("Zoom Out", "zoom_out"),
    Choice("Auto", "auto"),
    Choice("Original", "original"),
    Choice("Square", "square"),
    Choice("Round", "round"),
    Choice("Integer", "integer"),
    Choice("Previous", "previous"),
    Choice("Initialize", "initialize"),
    Choice("Quick Trig", "quick_trig"),
    Choice("Quick log(x)", "quick_log"),
    Choice("Quick e^x", "quick_exp"),
    Choice("Quick x^2", "quick_x2"),
    Choice("Quick -x^2", "quick_minus_x2"),
    Choice("Quick Standard", "quick_standard"),
)
ANALYSIS = (  # Sketch and G-Solve open their items (`sketch.MENU`, `gsolve.MENU`)
    Choice("Trace", "trace"),
    Choice("Sketch", "sketch"),
    Choice("G-Solve", "gsolve"),
    Choice("Modify", "modify"),
)

# Graph & Table's menu bar is that of its active window, after ⚙ (the user's guide, "Graph &
# Table Application-Specific Menus and Buttons", pp. 95-96; the emulator's bars in check 2:
# `⚙ File Edit Type ◆` over the Graph Editor, `⚙ Edit Zoom Analysis ◆` over the graph and
# `⚙ Edit T-Fact Graph ◆` over the table). Each window's Edit menu is Cut, Copy, Paste, Select
# All and Clear All, with no Undo/Redo, and the graph's ◆ has no Built-In (check 3, O10, O12).
MORE = "◆"  # the menu at the end of the bar
CLEAR_ALL = "Clear All"  # Edit's last item, and the title of the question it asks
EDITOR_WINDOW, GRAPH_WINDOW, TABLE_WINDOW = "editor", "graph", "table"
SUMMARY_WINDOW = "summary"
_INEQUALITIES = tuple(
    Choice(f"{side}{sign}Type", f"type:{side}{sign}")
    for side in ("y", "x")
    for sign in (">", "<", "≥", "≤")
)
# The Graph Editor's ▼ beside `y=`: a palette of the line types, three to a row, in the device's
# order (check 3, O7); `y◆` shades between two functions (`shade`; check 6, AV8)
GRAPH_TYPES = ("y=", "y>", "x>", "xt=", "y<", "x<", "r=", "y≥", "x≥", "x=", "y≤", "x≤", "y◆")
BUILT_TYPES = frozenset(GRAPH_TYPES)
# ◆ ▸ Built-In types one of these at the cursor, for Dynamic Graph and Modify (check 6 AV12)
BUILT_IN = (
    "a·x+b",
    "a·x^2+b·x+c",
    "a·x^3+b·x^2+c·x+d",
    *(f"a·{name}(b·x+c)+d" for name in ("sin", "cos", "tan", "log", "ln", "ⅇ^")),
    "a^(b·x+c)+d",
    "a/(b·x+c)+d",
)
_BUILT_IN = tuple(Choice(f"y={form}", f"built_in:{form}") for form in BUILT_IN)
CLEAR_SHEET = "Clear Sheet"  # an item, and the title of its question
DELETE_TABLE = "Delete Table"  # an item, and the title of its question
GRAPH_MENUS: dict[str, tuple[tuple[str, tuple[Choice, ...]], ...]] = {
    EDITOR_WINDOW: (
        (
            "File",
            (
                Choice("Open Graph Memory", "open_memory"),
                Choice("Save Graph Memory", "save_memory"),
            ),
        ),
        (
            "Edit",
            (
                Choice("Cut", "cut"),
                Choice("Copy", "copy"),
                Choice("Paste", "paste"),
                Choice("Select All", "select_all"),
                Choice("Clear All", "clear_editor", rule=True),
            ),
        ),
        (
            "Type",
            (
                Choice("y=Type", "type:y="),
                Choice("r=Type", "type:r="),
                Choice("ParamType", "type:xt="),
                Choice("x=Type", "type:x="),
                Choice("Inequality", items=_INEQUALITIES),
                Choice("ShadeType", "type:y◆"),
            ),
        ),
        (
            MORE,
            (
                Choice("Dynamic Graph", "dynamic"),
                Choice("Draw Shade", "draw_shade"),
                Choice("Built-In", items=_BUILT_IN),
                Choice(
                    "Sheet",
                    items=(
                        Choice(CLEAR_SHEET, "clear_sheet"),
                        Choice("Default Name", "default_name"),
                    ),
                ),
            ),
        ),
    ),
    GRAPH_WINDOW: (
        (
            "Edit",
            (
                Choice("Cut"),
                Choice("Copy"),
                Choice("Paste"),
                Choice("Select All"),
                Choice("Clear All", "clear_graph", rule=True),
            ),
        ),
        ("Zoom", ()),  # `ZOOM`, with its Quick submenu
        ("Analysis", ()),  # `ANALYSIS`, with Sketch's and G-Solve's submenus
        (
            MORE,
            (
                Choice("Open Picture"),
                Choice("Save Picture"),
                Choice("Clear Picture"),
                Choice("Fade I/O"),
                Choice("Dynamic Graph", "dynamic"),
                Choice("Draw Shade", "draw_shade"),
                Choice("ReDraw", "redraw"),
            ),
        ),
    ),
    TABLE_WINDOW: (
        (
            "Edit",
            (
                Choice("Cut"),
                Choice("Copy"),
                Choice("Paste"),
                Choice("Select All"),
                Choice("Clear All", "delete_table", rule=True),
            ),
        ),
        (
            "T-Fact",
            (
                Choice("Delete", "row:delete"),
                Choice("Insert", "row:insert"),
                Choice("Add", "row:add"),
            ),
        ),
        ("Graph", (Choice("G-Connect", "g_connect"), Choice("G-Plot", "g_plot"))),
        (
            MORE,
            (
                Choice("Table to List", "table_to_list"),
                Choice("ReTable", "retable"),
                Choice(DELETE_TABLE, "delete_table"),
                Choice("Link", "link"),
            ),
        ),
    ),
    SUMMARY_WINDOW: (
        (
            "Edit",
            (
                Choice("Cut"),
                Choice("Copy"),
                Choice("Paste"),
                Choice("Select All"),
                Choice("Clear All", "delete_table", rule=True),
            ),
        ),
        ("Graph", (Choice("G-Connect", "g_connect"), Choice("G-Plot", "g_plot"))),
        (
            MORE,
            (
                Choice("ReTable", "retable"),
                Choice(DELETE_TABLE, "delete_table"),
                Choice("Link", "link"),
            ),
        ),
    ),
}
# Graph Format (⚙; user's guide p. 36): Axes, Grid and Labels are built, as the device starts
# them (Number, Line, on: check 3, O14); its other settings are not
GRAPH_FORMAT = "Graph Format"
LABELS = "Labels"
AXES, GRID = "Axes", "Grid"
AXES_CHOICES = (("on", "On"), ("off", "Off"), ("number", "Number"))
GRID_CHOICES = (("on", "On"), ("off", "Off"), ("line", "Line"))
INEQUALITY_PLOT = "Inequality Plot"
INEQUALITY_CHOICES = (("union", "Union"), ("intersection", "Intersection"))
# The Style Settings dialog a tap on a Graph Editor line's style area opens (user's guide p. 98)
STYLE_SETTINGS = "Style Settings"
GRAPH_PLOT = "Graph Plot"
LINE_COLOR = "Line Color"
CHARACTER_COLOR = "Character Color"  # greyed for a y= line (check 3, O1)
AREA_COLOR = "Area Color"  # greyed for a y= line
# The ⚙ (Settings) menu, seen on the emulator (classpad-shots/B3-settings-menu.png). View
# Window, Basic Format, Graph Format (Labels only), Default Setup and Keyboard are built; the
# rest keep their places, greyed.
SETTINGS = (
    Choice("Variable Manager"),
    Choice("View Window", "view_window"),
    Choice("Basic Format", "basic_format", rule=True),
    Choice("Graph Format", "graph_format"),
    Choice("Geometry Format"),
    Choice("Advanced Format"),
    Choice("Financial Format", "financial_format"),
    Choice("Default Setup", "default_setup"),
    Choice("Main", rule=True),
    Choice("Keyboard", "keyboard", rule=True),
    Choice("Close", rule=True),
)


# ---- Interactive dialogs ------------------------------------------------------------------------

_EXPRESSION = Field("expression", "Expression")
_VARIABLE = Field("variable", "Variable", "x")


def _args(*parts: str) -> str:
    """`a,b,c` without the empty optional parts at the end."""
    kept = list(parts)
    while kept and not kept[-1]:
        kept.pop()
    return ",".join(kept)


def _call(name: str, *fields: str) -> Callable[[Mapping[str, str]], str]:
    return lambda values: f"{name}({_args(*(values[field] for field in fields))})"


def _wizard(
    title: str,
    fields: tuple[Field, ...],
    build: Callable[[Mapping[str, str]], str] | None = None,
    *,
    required: tuple[str, ...] = (),
) -> Wizard:
    """A dialog that builds `title(...)` from its fields in order (or `build`), and will not
    close while a `required` field is empty."""
    labels = {field.name: field.label for field in fields}

    def check(values: Mapping[str, str]) -> list[str]:
        return [f"{labels[name]}: enter a value" for name in required if not values.get(name)]

    return Wizard(
        title,
        fields,
        build=build or _call(title, *(field.name for field in fields)),
        check=check if required else None,
    )


def _diff(values: Mapping[str, str]) -> str:
    expression, variable, order = values["expression"], values["variable"], values["order"]
    if values["kind"] == "value":
        return f"diff({expression},{variable},{order},{values['value']})"
    return f"diff({_args(expression, variable, '' if order == '1' else order)})"


def _diff_check(values: Mapping[str, str]) -> list[str]:
    if values.get("kind") == "value" and not values.get("value"):
        return ["Value: enter the value of the variable"]
    return []


def _solve(values: Mapping[str, str]) -> str:
    equation, variable = values["expression"], values["variable"]
    if values["kind"] == "numeric":  # book p. 133: solve(E,x,0,−∞,∞)
        rest = f"{values['value']},{values['lower']},{values['upper']}"
        return f"solve({equation},{variable},{rest})"
    return f"solve({equation},{variable})"


def _expand(values: Mapping[str, str]) -> str:
    if values["kind"] == "partial":  # book p. 33: expand(E,x) gives partial fractions
        return f"expand({values['expression']},{values['variable']})"
    return f"expand({values['expression']})"


def _integral(values: Mapping[str, str]) -> str:
    expression, variable = values["expression"], values["variable"]
    if values["kind"] == "numeric":  # emulator check 1, C2c: ∫(x^3-2·x,x,0,2,1ᴇ-5)
        ends = f"{values['lower']},{values['upper']},{values['tolerance']}"
        return f"∫({expression},{variable},{ends})"
    if values["kind"] == "definite":
        return f"∫({expression},{variable},{values['lower']},{values['upper']})"
    return f"∫({expression},{variable})"


def _integral_check(values: Mapping[str, str]) -> list[str]:
    if values.get("kind") in {"definite", "numeric"}:
        return [f"{end}: enter a value" for end in ("lower", "upper") if not values.get(end)]
    return []


def _ends(first: str, second: str, defaults: tuple[str, str] = ("", "")) -> tuple[Field, ...]:
    """The expression, the variable and two ends: Σ, Π, fMin, fMax, arcLen."""
    return (
        _EXPRESSION,
        _VARIABLE,
        Field("lower", first, defaults[0]),
        Field("upper", second, defaults[1]),
    )


def _extreme(name: str) -> Wizard:
    """fMin or fMax: the exact search, or "numerically" with the precision it adds as a fifth
    argument (emulator check 1, C6: `fMax(x^2,x,-2,1,4)`)."""

    def build(values: Mapping[str, str]) -> str:
        ends = f"{values['expression']},{values['variable']},{values['lower']},{values['upper']}"
        if values["kind"] == "numeric":
            return f"{name}({ends},{values['tolerance']})"
        return f"{name}({ends})"

    kinds = ((name, name), ("numeric", f"{name} numerically"))
    fields = (Field("kind", "Kind", name, choices=kinds), *_ends("Start", "End", ("-∞", "∞")))
    return Wizard(name, (*fields, Field("tolerance", "Tolerance", "4", whole=(1, 9))), build=build)


def _d_solve(values: Mapping[str, str]) -> str:
    """dSolve, with its conditions written `y(0)=2` (emulator check 1, C11)."""
    head = f"dSolve({values['expression']},{values['variable']},{values['dependent']}"
    if values["kind"] == "conditions":
        return head + "".join(f",{values[c]}" for c in ("first", "second") if values[c]) + ")"
    return head + ")"


def _numbers(*fields: tuple[str, str, str]) -> tuple[Field, ...]:
    return tuple(Field(name, label, default) for name, label, default in fields)


_POINT = (_EXPRESSION, _VARIABLE, Field("point", "Point"))
# impDiff fills in x and y; dSolve leaves them empty (emulator check 1, C11, C12)
_RELATION = (
    Field("expression", "Equation"),
    Field("variable", "Inde var", "x"),
    Field("dependent", "Depe var", "y"),
)
_SPREAD = (("sd", "σ", "1"), ("mean", "μ", "0"))
_TRIALS = (("n", "Numtrial", ""), ("p", "pos", ""))  # the device's labels (book p. 98)
_RATE = ("rate", "λ", "")
_TAIL = Field("tail", "Tail setting", "L", choices=(("L", "Left"), ("C", "Center"), ("R", "Right")))

_DIALOGS: dict[str, Wizard] = {
    "diff": Wizard(
        "diff",
        (
            Field(
                "kind",
                "Kind",
                "diff",
                choices=(("diff", "Differentiation"), ("value", "Derivative at value")),
            ),
            _EXPRESSION,
            _VARIABLE,
            Field("order", "Order", "1", whole=(1, 4)),
            Field("value", "Value"),
        ),
        build=_diff,
        check=_diff_check,
    ),
    "∫": Wizard(
        "∫",
        (
            Field(
                "kind",
                "Kind",
                "indefinite",
                choices=(
                    ("indefinite", "Indefinite integral"),
                    ("definite", "Definite"),
                    ("numeric", "Numeric"),
                ),
            ),
            _EXPRESSION,
            _VARIABLE,
            Field("lower", "Lower"),
            Field("upper", "Upper"),
            Field("tolerance", "Tolerance", "1ᴇ-5"),  # Numeric only (emulator check 1, C2b)
        ),
        build=_integral,
        check=_integral_check,
    ),
    "solve": Wizard(
        "solve",
        (
            Field(
                "kind",
                "Kind",
                "exact",
                choices=(("exact", "Solve"), ("numeric", "Solve numerically")),
            ),
            Field("expression", "Equation"),
            _VARIABLE,
            Field("value", "Value", "0"),
            Field("lower", "Lower", "-∞"),
            Field("upper", "Upper", "∞"),
        ),
        build=_solve,
    ),
    "expand": Wizard(
        "expand",
        (
            Field(
                "kind",
                "Kind",
                "expression",
                choices=(("expression", "Expression"), ("partial", "Partial Fraction")),
            ),
            _EXPRESSION,
            _VARIABLE,
        ),
        build=_expand,
    ),
    "invert": _wizard("invert", (_EXPRESSION, _VARIABLE, Field("other", "Variable", "y"))),
    # Direction: -1 from the left, 1 from the right, 0 or empty both (book p. 71)
    "lim": _wizard("lim", (*_POINT, Field("direction", "Direction")), required=("point",)),
    "tanLine": _wizard("tanLine", _POINT, required=("point",)),
    "normal": _wizard("normal", _POINT, required=("point",)),
    "Σ": _wizard("Σ", _ends("Lower", "Upper"), required=("lower", "upper")),
    "Π": _wizard("Π", _ends("Lower", "Upper"), required=("lower", "upper")),
    # Start and End are filled with -∞ and ∞ (2024 Methods Yh4wqI1PojY 2:50; check 1, C6)
    "fMin": _extreme("fMin"),
    "fMax": _extreme("fMax"),
    "arcLen": _wizard("arcLen", _ends("Start", "End"), required=("lower", "upper")),
    "taylor": _wizard(
        "taylor",
        (
            _EXPRESSION,
            _VARIABLE,
            Field("order", "Order", "", whole=(0, 20)),  # empty; Point is 0 (check 1, C10)
            Field("centre", "Point", "0"),
        ),
        required=("order",),
    ),
    "impDiff": _wizard("impDiff", _RELATION),
    "dSolve": Wizard(
        "dSolve",
        (
            Field(
                "kind",
                "Kind",
                "none",
                choices=(("none", "No condition"), ("conditions", "Include condition")),
            ),
            Field("expression", "Equation"),
            Field("variable", "Inde var"),
            Field("dependent", "Depe var"),
            Field("first", "Condition (such as y(0)=1)"),
            Field("second", "Condition"),
        ),
        build=_d_solve,
    ),
    "Define": _wizard(
        "Define",
        (Field("name", "Func name", "f"), Field("variables", "Variable/s", "x"), _EXPRESSION),
        lambda values: f"Define {values['name']}({values['variables']})={values['expression']}",
        required=("name", "expression"),
    ),
    "normPDf": _wizard("normPDf", _numbers(("x", "x", ""), *_SPREAD), required=("x",)),
    "normCDf": _wizard(
        "normCDf",
        _numbers(("lower", "Lower", ""), ("upper", "Upper", ""), *_SPREAD),
        required=("lower", "upper"),
    ),
    "invNormCDf": _wizard(
        "invNormCDf",
        (_TAIL, *_numbers(("area", "prob", ""), *_SPREAD)),
        lambda values: (
            f'invNormCDf("{values["tail"]}",{values["area"]},{values["sd"]},{values["mean"]})'
        ),
        required=("area",),
    ),
    "binomialPDf": _wizard(
        "binomialPDf", _numbers(("x", "x", ""), *_TRIALS), required=("x", "n", "p")
    ),
    "binomialCDf": _wizard(
        "binomialCDf",
        _numbers(("lower", "Lower", ""), ("upper", "Upper", ""), *_TRIALS),
        required=("lower", "upper", "n", "p"),
    ),
    "poissonPDf": _wizard("poissonPDf", _numbers(("x", "x", ""), _RATE), required=("x", "rate")),
    "poissonCDf": _wizard(
        "poissonCDf",
        _numbers(("lower", "Lower", ""), ("upper", "Upper", ""), _RATE),
        required=("lower", "upper", "rate"),
    ),
    "invPoissonCDf": _wizard(
        "invPoissonCDf", _numbers(("area", "prob", ""), _RATE), required=("area", "rate")
    ),
}


def _boxes(command: str, *labels: str, first: str = "Expression") -> Wizard:
    """A dialog for a command whose arguments are all needed: `first`, which takes the
    Interactive expression, then a box for each label. `Variable` starts as x."""
    rest = tuple(Field(f"box{at}", label, "") for at, label in enumerate(labels, start=1))
    rest = tuple(replace(f, default="x") if f.label == "Variable" else f for f in rest)
    fields = (replace(_EXPRESSION, label=first), *rest)
    return _wizard(command, fields, required=tuple(f.name for f in fields))


def _chances(command: str, *labels: str) -> Wizard:
    """A distribution's dialog: numbers only, all needed."""
    fields = tuple(Field(f"box{at}", label, "") for at, label in enumerate(labels, start=1))
    return _wizard(command, fields, required=tuple(f.name for f in fields))


# The commands of check 6 that need more than an expression. rangeAppoint's boxes are the
# device's (AU5); the other labels are ours, in the order of the arguments [TBC].
_DIALOGS |= {
    "rangeAppoint": _boxes("rangeAppoint", "Start", "End"),
    "factorOut": _boxes("factorOut", "Factor"),
    "collect": _boxes("collect", "Variable"),
    "fourier": _boxes("fourier", "Variable", "Parameter"),
    "laplace": _boxes("laplace", "Variable", "Parameter"),
    "invLaplace": _boxes("invLaplace", "Variable", "Parameter"),
    "invFourier": _boxes("invFourier", "Variable", "Parameter"),
    "fill": _boxes("fill", "Number", first="Value"),
    "matToList": _boxes("matToList", "Column", first="Matrix"),
    "percentile": _boxes("percentile", "Percent", first="List"),
    "swap": _boxes("swap", "Row 1", "Row 2", first="Matrix"),
    "LU": _boxes("LU", "Lower", "Upper", first="Matrix"),
    "QR": _boxes("QR", "Orthogonal", "Upper", first="Matrix"),
    "eliminate": _boxes("eliminate", "Variable", "Equation 2", first="Equation 1"),
    "andConnect": _boxes("andConnect", "Inequality 2", first="Inequality 1"),
    "chiPDf": _chances("chiPDf", "x", "df"),
    "chiCDf": _chances("chiCDf", "Lower", "Upper", "df"),
    "geoPDf": _chances("geoPDf", "x", "pos"),
    "geoCDf": _chances("geoCDf", "Lower", "Upper", "pos"),
    "hypergeoPDf": _chances("hypergeoPDf", "x", "n", "M", "N"),
    "hypergeoCDf": _chances("hypergeoCDf", "Lower", "Upper", "n", "M", "N"),
    "invTCDf": _chances("invTCDf", "prob", "df"),
    "invChiCDf": _chances("invChiCDf", "prob", "df"),
    "invFCDf": _chances("invFCDf", "prob", "n:df", "d:df"),
    "invBinomialCDf": _chances("invBinomialCDf", "prob", "Numtrial", "pos"),
    "invGeoCDf": _chances("invGeoCDf", "prob", "pos"),
    "invHypergeoCDf": _chances("invHypergeoCDf", "prob", "n", "M", "N"),
}
# The fields that take the Interactive expression: the dialogs with none (the distributions)
# ignore it.
EXPRESSION_FIELD = "expression"


def dialog(command: str, expression: str) -> Wizard | None:
    """The Interactive dialog for `command` on `expression`, or None when the expression is
    all it needs (`factor` on a selection runs at once). With no expression, a command that
    has no dialog of its own asks for one."""
    found = _DIALOGS.get(command)
    if found is not None or expression.strip():
        return found
    return _wizard(command, (_EXPRESSION,), required=(EXPRESSION_FIELD,))


def applied(command: str, expression: str) -> str:
    """The command an Interactive item with no dialog makes of `expression`."""
    return f"{command}({expression.strip()})"


def placed(line: str, start: int, end: int, command: str) -> str:
    """The entry line with `command` in place of its selection `start:end`, or at the caret
    when nothing is selected (book pp. 18, 100)."""
    start, end = sorted((start, end))
    return line[:start] + command + line[end:]


def built(wizard: Wizard, values: Mapping[str, str]) -> str:
    """The entry a filled-in dialog makes. Check `wizard.problems(values)` first."""
    filled = wizard.defaults() | {name: value.strip() for name, value in values.items()}
    assert wizard.build is not None  # every dialog here builds its text
    return wizard.build(filled)
