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
from dataclasses import dataclass

from cassim.device.wizard import Field, Wizard

__all__ = [
    "ACTION",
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


# Labels that differ from the command typed: the product is drawn ∏ (book p. 18)
_LABELS = {"Π": "∏"}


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
    _menu("Statistics", *_commands("min max mean median mode Q1 Q3 percentile stdDev variance")),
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
# Interactive's own Assistant ends with apply (book p. 51). apply works on part of a displayed
# result, which needs 2D selection: it is greyed until then.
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
_FINANCIAL = _menu(
    "Financial",
    *_commands(
        "simpInt simpFV cmpdFV cmpdIR cmpdN cmpdPmt cmpdPV cashIRR cashNFV cashNPV cashPBP "
        "amortBal amortInt amortPrn amortSumInt amortSumPrn convEff convNom "
        "priceCost priceSell priceMargin dayCount "
        "bondPriceDate bondPriceTerm bondYieldDate bondYieldTerm"
    ),
)
_BEFORE = (_TRANSFORMATION, _ADVANCED, _CALCULATION, _COMPLEX, _LIST, _MATRIX, _VECTOR, _EQUATION)
_AFTER = (_DISTRIBUTION, _FINANCIAL)

ACTION = (
    *_BEFORE,
    _ASSISTANT,
    *_AFTER,
    _menu(
        "Command",
        _c("Define", "Define "),
        *_commands("DispStat Clear_a_z DelVar"),
    ),
)
# Interactive has the same submenus, its own Assistant, and Define (a dialog) last (book p. 24).
INTERACTIVE = (*_BEFORE, _INTERACTIVE_ASSISTANT, *_AFTER, _c("Define"))

# Commands the menus offer that are words of the language, not catalog functions.
WORDS = frozenset({"and", "or", "xor", "not", "Define"})
# The menus' commands the ClassPad dialect has. Kept here, not read from the catalog, because
# loading the catalog loads SymPy, which the UI leaves to the engine; a test keeps it in step.
READY = frozenset(
    [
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
        "dotP",
        "eigVc",
        "eigVl",
        "expand",
        "fCDf",
        "fMax",
        "fMin",
        "fPDf",
        "factor",
        "gcd",
        "im",
        "impDiff",
        "invNormCDf",
        "lcm",
        "lim",
        "max",
        "mean",
        "median",
        "min",
        "mod",
        "norm",
        "normCDf",
        "normPDf",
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
    ]
)


def enabled(item: Item) -> bool:
    """Whether the item can be chosen: a submenu always; a command when the dialect has it."""
    return bool(item.items) or item.command in WORDS or item.command in READY


# ---- the Edit and Settings menus ---------------------------------------------------------------


@dataclass(frozen=True)
class Choice:
    """An item of the Edit or Settings menu: `action` names what the app does; an item with no
    action is greyed (not built). `rule` draws a line above it, as the device groups them."""

    label: str
    action: str = ""
    rule: bool = False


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
# The ⚙ (Settings) menu, seen on the emulator (classpad-shots/B3-settings-menu.png). Only Basic
# Format, Default Setup and Keyboard are built; the rest keep their places, greyed.
SETTINGS = (
    Choice("Variable Manager"),
    Choice("View Window"),
    Choice("Basic Format", "basic_format", rule=True),
    Choice("Graph Format"),
    Choice("Geometry Format"),
    Choice("Advanced Format"),
    Choice("Financial Format"),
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
    if values["kind"] == "definite":
        return f"∫({expression},{variable},{values['lower']},{values['upper']})"
    return f"∫({expression},{variable})"


def _integral_check(values: Mapping[str, str]) -> list[str]:
    if values.get("kind") == "definite":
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


def _numbers(*fields: tuple[str, str, str]) -> tuple[Field, ...]:
    return tuple(Field(name, label, default) for name, label, default in fields)


_POINT = (_EXPRESSION, _VARIABLE, Field("point", "Point"))
_RELATION = (
    Field("expression", "Equation"),
    Field("variable", "Independent variable", "x"),
    Field("dependent", "Dependent variable", "y"),
)
_SPREAD = (("sd", "σ", "1"), ("mean", "μ", "0"))
_TRIALS = (("n", "Numtrial", ""), ("p", "pos", ""))  # the device's labels (book p. 98)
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
                # The device also offers Numeric (book p. 77); what it enters is not shown.
                choices=(("indefinite", "Indefinite integral"), ("definite", "Definite")),
            ),
            _EXPRESSION,
            _VARIABLE,
            Field("lower", "Lower"),
            Field("upper", "Upper"),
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
    # Start and End are filled with -∞ and ∞ (2024 Methods Yh4wqI1PojY 2:50, Chajgm1wP-8 5:45).
    # The device also offers "fMax numerically"; what it enters is not seen.
    "fMin": _wizard("fMin", _ends("Start", "End", ("-∞", "∞"))),
    "fMax": _wizard("fMax", _ends("Start", "End", ("-∞", "∞"))),
    "arcLen": _wizard("arcLen", _ends("Start", "End"), required=("lower", "upper")),
    "taylor": _wizard(
        "taylor",
        (
            _EXPRESSION,
            _VARIABLE,
            Field("order", "Order", "3", whole=(0, 20)),
            Field("centre", "Centre"),
        ),
    ),
    "impDiff": _wizard("impDiff", _RELATION),
    "dSolve": _wizard("dSolve", (*_RELATION, Field("conditions", "Conditions (such as x=0,y=1)"))),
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
