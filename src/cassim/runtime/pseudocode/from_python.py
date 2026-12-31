"""Translate the supported Python AST subset into a pseudocode program tree."""

import ast
import re

from cassim.runtime.pseudocode import comments
from cassim.runtime.pseudocode.printer import print_program
from cassim.runtime.pseudocode.syntax import DEFAULT, Syntax
from cassim.runtime.pseudocode.to_python import (
    CHOOSING_IMPORTS,
    CMATH_IMPORTS,
    COUNTING_IMPORTS,
    MATH_IMPORTS,
    RANDOM_IMPORTS,
)
from cassim.runtime.pseudocode.translation_error import TranslationError
from cassim.runtime.pseudocode.tree import (
    Append,
    Assign,
    AssignAll,
    Binary,
    Break,
    Call,
    Compare,
    Constant,
    Continue,
    Define,
    Expr,
    ExprStmt,
    For,
    ForEach,
    If,
    Index,
    Input,
    ListLit,
    Name,
    Num,
    Param,
    Print,
    Program,
    RepeatTimes,
    RepeatUntil,
    Return,
    Stmt,
    Str,
    Unary,
    While,
)

_MARKER = "# CASSim pseudocode translation"
_RENAME = re.compile(
    r"^# CASSim: renamed pseudocode identifier '(?P<old>[^']+)' as '(?P<new>[^']+)'\.$"
)


_ALLOWED_IMPORTS = {
    "math": MATH_IMPORTS | COUNTING_IMPORTS | {"radians", "degrees"} | {"pi", "e"},
    "cmath": CMATH_IMPORTS | {"pi", "e"},
    "random": RANDOM_IMPORTS | CHOOSING_IMPORTS,
}


# A list's own functions, and how many values each takes
_METHODS = {"sort": (0, 0), "pop": (0, 1), "insert": (2, 2), "remove": (1, 1)}
_OF_RANGE = frozenset({"list", "sorted", "sum", "len", "min", "max", "choice"})  # of range(...)
_RENAME_YOURS = "give yours another name"
_IN_A_LOOP = "start with an empty list and append in a loop"
# Python's names for the pseudocode's functions: the natural log, and the argument of a
# complex number; a number's `.real` and `.imag`.
_FUNCTIONS = {"log": "ln", "phase": "arg"}
_PARTS = {"real": "re", "imag": "im"}
_CONSTANTS = {"pi": "π", "e": "ⅇ"}  # math's constants as the pseudocode writes them

# What a student calls each thing that is not in CASSim's Python, and what to write instead: by
# the names of Python's syntax tree, which mean nothing to them.
_FIRST = "work it out first, in a variable of its own"
_ON_ITS_OWN = "give each variable its value on a line of its own"
_COMPREHENSION = ("a list made in one line", "start with an empty list and append in a loop")
_WORDS: dict[str, tuple[str, str]] = {
    "JoinedStr": ("an f-string", 'separate what to print with commas: print("x =", x)'),
    "ListComp": _COMPREHENSION,
    "GeneratorExp": _COMPREHENSION,
    "SetComp": _COMPREHENSION,
    "DictComp": _COMPREHENSION,
    "Tuple": ("a tuple", "make a list, with [ ]"),
    "Dict": ("a dictionary", "use lists"),
    "Set": ("a set", "make a list, with [ ]"),
    "IfExp": ("if and else inside a line", "use an if block"),
    "Lambda": ("lambda", "define the function with def"),
    "NamedExpr": (":=", _ON_ITS_OWN),
    "Starred": ("* before a name", ""),
    "Attribute": ("a name after a dot", ""),
    "NoneType": ("None", ""),
    "bytes": ("b before text", ""),
    "ellipsis": ("...", "use pass for a block with nothing in it"),
    "Is": ("is", "use =="),
    "IsNot": ("is not", "use !="),
    "MatMult": ("@", ""),
    "BitAnd": ("&", "use and"),
    "BitOr": ("|", "use or"),
    "BitXor": ("^", "use ** for a power"),
    "LShift": ("<<", ""),
    "RShift": (">>", ""),
    "Invert": ("~", "use not"),
    "Global": ("global", "return the new value from the function"),
    "Nonlocal": ("nonlocal", "return the new value from the function"),
    "Assert": ("assert", "use an if block"),
    "Delete": ("del", ""),
    "With": ("with", ""),
    "Raise": ("raise", ""),
    "Match": ("match", "use if, elif and else"),
    "ClassDef": ("a class definition", ""),
    "Try": ("try", ""),
    "TryStar": ("try", ""),
}


_ELSE = re.compile(r"\s*else\b")


def _named_modules(module: ast.Module, bound: set[str]) -> dict[str, str]:
    """What the program calls `math`, `cmath` and `random`: `import math as m` makes `m` math.
    They need no import, as `sqrt` needs none, unless the program uses the name itself."""
    found = {name: name for name in _ALLOWED_IMPORTS}
    for node in ast.walk(module):
        if isinstance(node, ast.Import):
            found |= {a.asname or a.name: a.name for a in node.names if a.name in _ALLOWED_IMPORTS}
    return {name: each for name, each in found.items() if name not in bound}


def _imported_constants(nodes: list[ast.stmt]) -> dict[str, str]:
    """math's `pi` and `e`, where these statements import them: name -> π or ⅇ."""
    return {
        name: _CONSTANTS[name]
        for node in nodes
        if isinstance(node, ast.ImportFrom) and node.module in ("math", "cmath")
        for alias in node.names
        if alias.asname is None
        for name in (_CONSTANTS if alias.name == "*" else (alias.name,))
        if name in _CONSTANTS
    }


def _builtin_import(node: ast.ImportFrom) -> bool:
    """Whether `from math import ...` or `from random import ...` brings only names the
    pseudocode has as built-ins, unaliased: what Translate writes. Anything else is refused."""
    allowed = _ALLOWED_IMPORTS.get(node.module or "")
    return allowed is not None and all(
        alias.asname is None and (alias.name in allowed or alias.name == "*")
        for alias in node.names
    )


# Python's words for lines that do not line up, for students
_PLAINER = {
    "unindent does not match any outer indentation level": (
        "the spaces at the start do not line up with any line above"
    ),
    "unexpected indent": "more spaces at the start than the line above it",
}


class _Translator:
    def __init__(self, renames: dict[str, str], *, degree: bool = False) -> None:
        self.renames = renames
        self.degree = degree  # angles are in degrees: `radians` and `degrees` change nothing
        self.modules: dict[str, str] = {}  # what the program calls math, cmath and random
        self.defined: set[str] = set()  # the program's own functions, by their Python names
        self.inside: set[str] = set()  # every name used in the program's functions
        # The tree is to be written as pseudocode, whose lists count from 1 and which has no words
        # for some of what runs; else it is to be run, and is the Python as it stands.
        self.written = False
        self.prompts = False  # the words of `input("Radius")` are printed first
        # Comments to write before a statement: its line -> placeholder numbers.
        self.comments_before: dict[int, list[int]] = {}
        # Every comment's text by placeholder number, when comments are kept: a function's
        # docstring joins them, as comments above its `define`.
        self.comment_texts: list[str | None] | None = None
        # Loop variables read 1-based: the Python `i` is the pseudocode's `i - 1`.
        self.unshifted: set[str] = set()
        # `pi` and `e` imported from math: the pseudocode's π and ⅇ, unless the program
        # binds the name itself (`bound`): then it is a variable.
        self.constants: dict[str, str] = {}
        self.bound: set[str] = set()
        self.taken: set[str] = set()  # every name in the program, and those made for it
        # The module's or the current function's body, to see where else a name is used.
        self.scopes: list[list[ast.stmt]] = []
        self.lines: list[str] = []  # the Python, for the `else:` that its tree does not place

    def fail(self, node: ast.AST | None, construct: str, detail: str = "") -> TranslationError:
        line = getattr(node, "lineno", 0) or 1
        words, instead = _WORDS.get(construct, (construct, ""))
        return TranslationError(line, words, detail or instead)

    def of_module(self, node: ast.expr) -> tuple[str, str] | None:
        """`math.sqrt` as ("math", "sqrt"), or None for anything else."""
        if not (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)):
            return None
        module = self.modules.get(node.value.id)
        if module is None:
            return None
        if node.attr not in _ALLOWED_IMPORTS[module]:
            raise self.fail(node, f"{module}.{node.attr}")
        return module, node.attr

    def name(self, value: str) -> str:
        return self.renames.get(value, value)

    def literal(self, value: object, node: ast.Constant) -> Expr:
        if isinstance(value, bool):
            return Name("true" if value else "false", node.lineno)
        if isinstance(value, int):
            return Num(str(value), node.lineno)
        if isinstance(value, float):
            return Num(_decimal(value), node.lineno)
        if isinstance(value, complex):  # Python writes 2ⅈ as 2j: only the imaginary part
            imaginary = Constant("ⅈ", node.lineno)
            if value.imag == 1:
                return imaginary
            size = str(int(value.imag)) if value.imag.is_integer() else _decimal(value.imag)
            return Binary("*", Num(size, node.lineno), imaginary, node.lineno, implicit=True)
        if isinstance(value, str):
            return Str(value, node.lineno)
        raise self.fail(node, type(value).__name__)

    def expression(self, node: ast.expr) -> Expr:  # noqa: PLR0911, PLR0912
        if isinstance(node, ast.Constant):
            return self.literal(node.value, node)
        if isinstance(node, ast.Name):
            if node.id in self.constants and node.id not in self.bound:
                return Constant(self.constants[node.id], node.lineno)
            if node.id in self.unshifted:
                return Binary("-", Name(self.name(node.id), node.lineno), Num("1"), node.lineno)
            return Name(self.name(node.id), node.lineno)
        if isinstance(node, ast.BinOp):
            supported = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow)
            if isinstance(node.op, supported):
                if self.written and isinstance(node.op, ast.Mult):
                    self.check_repeated(node)
                left = self.expression(node.left)
                right = self.expression(node.right)
                made = Binary(_binary_op(node.op, self, node), left, right, node.lineno)
                return _fold(made) if self.unshifted else made
            raise self.fail(node, type(node.op).__name__)
        if isinstance(node, ast.BoolOp):
            if isinstance(node.op, ast.And | ast.Or):
                values = [self.expression(value) for value in node.values]
                result = values[0]
                op = "and" if isinstance(node.op, ast.And) else "or"
                for value in values[1:]:
                    result = Binary(op, result, value, node.lineno)
                return result
            raise self.fail(node, type(node.op).__name__)
        if isinstance(node, ast.UnaryOp):
            if isinstance(node.op, ast.Not):
                return Unary("not", self.expression(node.operand), node.lineno)
            if isinstance(node.op, ast.USub):
                return Unary("-", self.expression(node.operand), node.lineno)
            if isinstance(node.op, ast.UAdd):
                return self.expression(node.operand)
            raise self.fail(node, type(node.op).__name__)
        if isinstance(node, ast.Compare):
            first = self.expression(node.left)
            ops = tuple(_comparison_op(op, self, node) for op in node.ops)
            return Compare(
                first,
                ops,
                tuple(self.expression(value) for value in node.comparators),
                node.lineno,
            )
        if isinstance(node, ast.Call):
            return self.call(node)
        if (member := self.of_module(node)) is not None:
            if member[1] in _CONSTANTS:
                return Constant(_CONSTANTS[member[1]], node.lineno)
            return Name(_FUNCTIONS.get(member[1], member[1]), node.lineno)  # given to a function
        if isinstance(node, ast.Attribute) and node.attr in _PARTS:
            return Call(_PARTS[node.attr], (self.expression(node.value),), node.lineno)
        if isinstance(node, ast.Subscript):
            if isinstance(node.slice, ast.Slice):
                return self.part(node, node.slice)
            return Index(
                self.expression(node.value),
                self.python_index(node.slice, node.value),
                node.lineno,
            )
        if isinstance(node, ast.List):
            return ListLit(tuple(self.expression(item) for item in node.elts), node.lineno)
        raise self.fail(node, type(node).__name__)

    def part(self, node: ast.Subscript, ends: ast.Slice) -> Expr:
        """`L[1:4]`, which only Python has."""
        if self.written:
            raise self.fail(node, "part of a list (a slice)", "use a loop")
        given = (ends.lower, ends.upper, ends.step)
        places = (Str("", node.lineno) if end is None else self.expression(end) for end in given)
        return Call("slice", (self.expression(node.value), *places), node.lineno, builtin=True)

    def of_a_list(self, node: ast.Call) -> Expr | None:
        """`L.sort()` as sort(L), `sorted(L)`, and `list(range(5))`; None for any other call."""
        line = node.lineno
        if isinstance(node.func, ast.Attribute) and node.func.attr in _METHODS:
            if self.of_module(node.func) is not None:
                return None
            name, of = node.func.attr, node.func.value
            fewest, most = _METHODS[name]
            if not fewest <= len(node.args) <= most:
                return None
            if self.written and name in self.defined | self.bound:
                raise self.fail(node, f"a list's {name} beside your own {name}", _RENAME_YOURS)
            if name in ("pop", "insert") and node.args:
                place, *rest = node.args
                given = (self.python_index(place, of), *map(self.expression, rest))
            else:
                given = tuple(map(self.expression, node.args))
            given = (self.expression(of), *given, *self.reverse(node, name))
            return Call(name, given, line, builtin=not self.written)
        if not isinstance(node.func, ast.Name) or node.func.id in self.defined | self.bound:
            return None
        name = node.func.id
        if name == "range":
            raise self.fail(node, "range outside a for loop", "write list(range(...))")
        if name not in _OF_RANGE:
            return None
        if self.written and name == "list":
            raise self.fail(node, "list()", _IN_A_LOOP)
        given = tuple(self.numbers(arg) or self.expression(arg) for arg in node.args)
        own = name == "list"  # the others may be a calculator's too
        return Call(name, (*given, *self.reverse(node, name)), line, builtin=own)

    def numbers(self, node: ast.expr) -> Expr | None:
        """`range(...)` where a list goes."""
        if not (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "range"
            and "range" not in self.defined | self.bound
        ):
            return None
        if self.written:
            raise self.fail(node, "a list made with range", _IN_A_LOOP)
        ends = tuple(self.expression(arg) for arg in node.args)
        return Call("range", ends, node.lineno, builtin=True)

    def reverse(self, node: ast.Call, name: str) -> tuple[Expr, ...]:
        """`reverse=True`, the one value given by name."""
        if not node.keywords:
            return ()
        (first, *more) = node.keywords
        if name not in ("sort", "sorted") or more or first.arg != "reverse":
            self.check_in_order(node)
        if self.written:
            raise self.fail(node, "reverse=", "sort it, then go through it from the end")
        return (self.expression(first.value),)

    def python_index(self, node: ast.expr, of: ast.expr) -> Expr:
        if not self.written:
            return self.expression(node)
        if _constant_sign(node) == -1:  # L[-1] is L[len(L)], counting from 1
            if not isinstance(of, ast.Name):
                raise self.fail(
                    node,
                    "counting back from the end of a list with no name",
                    "give the list a name first",
                )
            length = Call("len", (self.expression(of),), node.lineno)
            one = Num("1", node.lineno)
            return _fold(Binary("+", Binary("+", length, self.expression(node)), one, node.lineno))
        if (
            isinstance(node, ast.BinOp)
            and isinstance(node.op, ast.Sub)
            and isinstance(node.right, ast.Constant)
            and node.right.value == 1
        ):
            return self.expression(node.left)
        return _fold(Binary("+", self.expression(node), Num("1", node.lineno), node.lineno))

    def call(self, node: ast.Call) -> Expr:  # noqa: PLR0911
        if (found := self.of_a_list(node)) is not None:
            return found
        self.check_in_order(node)
        member = self.of_module(node.func)
        if member is None and isinstance(node.func, ast.Name):
            name = node.func.id
            if name in {"radians", "degrees"} and name not in self.defined | self.bound:
                member = ("math", name)
        if member is not None:
            return self.module_call(node, member[1])
        if (
            isinstance(node.func, ast.Name)
            and self.written
            and node.func.id in _ASKS
            and node.func.id not in self.defined | self.bound
        ):
            raise self.fail(
                node,
                "input inside a calculation",
                "put it on a line of its own: x = float(input())",
            )
        if isinstance(node.func, ast.Name) and node.func.id == "Fraction" and len(node.args) == 1:
            arg = node.args[0]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                return Num(arg.value, node.lineno)
            return self.expression(arg)
        if isinstance(node.func, ast.Attribute) and node.func.attr == "conjugate" and not node.args:
            return Call("conj", (self.expression(node.func.value),), node.lineno)
        if not isinstance(node.func, ast.Name):
            method = node.func.attr if isinstance(node.func, ast.Attribute) else ""
            raise self.fail(node, f".{method}()" if method else "a call of something with no name")
        # from random import random: unless the program has a `random` of its own
        if node.func.id == "random" and not node.args and "random" not in self.defined:
            return Call("rand", (), node.lineno)
        known = _FUNCTIONS.get(node.func.id)
        if known is not None and node.func.id not in self.defined | self.bound:
            return Call(known, tuple(self.expression(a) for a in node.args), node.lineno)
        return Call(
            self.name(node.func.id),
            tuple(self.expression(a) for a in node.args),
            node.lineno,
        )

    def check_in_order(self, node: ast.Call) -> None:
        if not node.keywords:
            return
        if isinstance(node.func, ast.Name) and node.func.id == "print":
            raise self.fail(node, f"{node.keywords[0].arg or '**'}= in print")
        raise self.fail(
            node, "an argument given by name", "give the values in order, without names"
        )

    def module_call(self, node: ast.Call, name: str) -> Expr:
        """A call of one of math's, cmath's or random's functions, by its name there."""
        args = tuple(self.expression(a) for a in node.args)
        if name in {"radians", "degrees"} and self.degree and len(args) == 1:
            return args[0]
        if name in COUNTING_IMPORTS | CHOOSING_IMPORTS and name in self.defined | self.bound:
            raise self.fail(node, f"the module's {name} beside your own {name}", _RENAME_YOURS)
        return Call({"random": "rand"}.get(name, _FUNCTIONS.get(name, name)), args, node.lineno)

    def changed_in_place(self, node: ast.AugAssign) -> list[Stmt]:
        """`x += 1`, as x ← x + 1. Items added to a list go into that list, as in Python."""
        if isinstance(node.op, ast.Add) and isinstance(node.value, ast.List):
            self._check_items(node, node.value.elts)
            into = self.expression(node.target)
            return [Append(self.expression(item), into, node.lineno) for item in node.value.elts]
        if any(isinstance(part, ast.Call) for part in ast.walk(node.target)):
            # it would be called twice, and randint could give two different places
            raise self.fail(
                node, "a function call in the brackets of a line such as L[f(x)] += 1", _ON_ITS_OWN
            )
        worked = ast.copy_location(ast.BinOp(node.target, node.op, node.value), node)
        return [Assign(self.assignment_target(node.target), self.expression(worked), node.lineno)]

    def check_repeated(self, node: ast.BinOp) -> None:
        """`[a + 1] * 3`: pseudocode takes such brackets for a slip, as a textbook groups with
        them."""
        for side in (node.left, node.right):
            if isinstance(side, ast.List) and len(side.elts) == 1:
                (item,) = side.elts
                if isinstance(item, ast.BinOp):
                    raise self.fail(node, "a list of one calculation, repeated", _FIRST)

    def _check_items(self, node: ast.AugAssign, items: list[ast.expr]) -> None:
        """Python works all the items out before it adds any; here they go in one by one. That is
        the same unless a later one depends on the list, or the list is found by a call."""
        if len(items) < 2:  # noqa: PLR2004
            return
        target = list(ast.walk(node.target))
        lists = {part.id for part in target if isinstance(part, ast.Name)}
        later = [part for item in items[1:] for part in ast.walk(item)]
        named = {part.id for part in later if isinstance(part, ast.Name)}
        through_a_function = named & self.defined and lists & self.inside
        if named & lists or through_a_function or any(isinstance(p, ast.Call) for p in target):
            raise self.fail(
                node,
                "adding several items that depend on the list",
                "work each one out first, in a variable of its own",
            )

    def assignment_target(self, node: ast.expr) -> Name | Index:
        if isinstance(node, ast.Name):
            return Name(self.name(node.id), node.lineno)
        if isinstance(node, ast.Subscript) and not isinstance(node.slice, ast.Slice):
            return Index(
                self.expression(node.value), self.python_index(node.slice, node.value), node.lineno
            )
        if isinstance(node, ast.Subscript):
            raise self.fail(node, "part of a list (a slice)", "use a loop")
        if isinstance(node, ast.Tuple | ast.List):
            raise self.fail(
                node, "giving several variables the items of one thing", "use L[0], L[1] and so on"
            )
        raise self.fail(node, "giving a value to this")

    def statements(self, body: list[ast.stmt]) -> list[Stmt]:
        out: list[Stmt] = []
        for node in body:
            numbers = self.comments_before.pop(node.lineno, [])
            numbers += self.docstring(node)
            out.extend(
                ExprStmt(Name(comments.PLACEHOLDER.format(number), node.lineno), node.lineno)
                for number in numbers
            )
            out.extend(self.statement(node))
        return out

    def statement(self, node: ast.stmt) -> list[Stmt]:  # noqa: PLR0911, PLR0912
        if isinstance(node, ast.Assign):
            return self.given(node)
        if isinstance(node, ast.AnnAssign):
            raise self.fail(node, "a type after a colon", "leave the type out")
        if isinstance(node, ast.AugAssign):
            return self.changed_in_place(node)
        if isinstance(node, ast.Expr):
            if (
                isinstance(node.value, ast.Call)
                and isinstance(node.value.func, ast.Attribute)
                and node.value.func.attr == "append"
                and not node.value.keywords
                and len(node.value.args) == 1
            ):
                return [
                    Append(
                        self.expression(node.value.args[0]),
                        self.expression(node.value.func.value),
                        node.lineno,
                    )
                ]
            expression = self.expression(node.value)
            if not isinstance(expression, Call):
                raise self.fail(
                    node.value,
                    "a value on a line of its own",
                    "print it, or store it in a variable",
                )
            if expression.name == "print":
                return self.print_statement(node.value)
            return [ExprStmt(expression, node.lineno)]
        if isinstance(node, ast.If):
            return [self.if_statement(node)]
        if isinstance(node, ast.While):
            repeated = self.repeat_until(node)
            return (
                [repeated]
                if repeated is not None
                else [While(self.expression(node.test), self.statements(node.body), node.lineno)]
            )
        if isinstance(node, ast.For):
            return [self.for_statement(node)]
        if isinstance(node, ast.FunctionDef):
            return [self.function(node)]
        if isinstance(node, ast.Return):
            value = None if node.value is None else self.expression(node.value)
            return [Return(value, node.lineno)]
        if isinstance(node, ast.Break):
            return [Break(node.lineno)]
        if isinstance(node, ast.Continue):
            return [Continue(node.lineno)]
        if isinstance(node, ast.Pass):
            return []  # pseudocode's `end` words let a block be empty
        if isinstance(node, ast.Import) and all(a.name in _ALLOWED_IMPORTS for a in node.names):
            return []
        if isinstance(node, ast.ImportFrom) and _builtin_import(node):
            self.constants.update(_imported_constants([node]))
            return []  # the names Translate imports are the pseudocode's own built-ins
        if isinstance(node, ast.Import | ast.ImportFrom):
            raise self.fail(node, _refused_import(node), _IMPORTS_SAID)
        raise self.fail(node, type(node).__name__)

    def given(self, node: ast.Assign) -> list[Stmt]:
        """`x = 1`, `a = b = 1` and `a, b = b, a`."""
        (first, *others), value = node.targets, node.value
        if isinstance(first, ast.Tuple | ast.List):
            if others:
                raise self.fail(node, "a second = after several variables", _ON_ITS_OWN)
            return self.given_together(node, first.elts)
        out = self.given_one(first, value)
        source = first
        for target in others:  # in Python's order, and all of them the same list
            shared = value if isinstance(value, ast.Constant) else source
            out.append(Assign(self.assignment_target(target), self.expression(shared), node.lineno))
            source = target if isinstance(target, ast.Name) else source
        return out

    def given_one(self, target: ast.expr, value: ast.expr) -> list[Stmt]:
        line = target.lineno
        read = _input_read(value, loosely=self.written)
        named = {part.id for part in ast.walk(value) if isinstance(part, ast.Name)}
        if not read or named & (self.defined | self.bound):
            return [Assign(self.assignment_target(target), self.expression(value), line)]
        place, asked = self.assignment_target(target), _prompt(value)
        if self.prompts and asked.strip():
            return [Print([Str(asked)], line), Input(place, line, read=read)]
        return [Input(place, line, asked, read)]

    def given_together(self, node: ast.Assign, targets: list[ast.expr]) -> list[Stmt]:
        value = node.value
        if not isinstance(value, ast.Tuple | ast.List) or len(value.elts) != len(targets):
            raise self.fail(
                node, "giving several variables values from one thing", "use L[0], L[1] and so on"
            )
        line = node.lineno
        places = [self.assignment_target(target) for target in targets]
        values = [self.expression(each) for each in value.elts]
        if not self.written:
            return [AssignAll(places, values, line)]
        # One line each, so a value that a line above changes is kept first
        out: list[Stmt] = []
        for number, place in enumerate(places):
            later = [*value.elts[number + 1 :], *targets[number + 1 :]]
            read = {n.id for each in later for n in ast.walk(each) if isinstance(n, ast.Name)}
            target = targets[number]
            called = any(isinstance(n, ast.Call) for each in later for n in ast.walk(each))
            changed = {n.id for n in ast.walk(target) if isinstance(n, ast.Name)}
            # A function called later may read what this gives a value to
            seen = not isinstance(target, ast.Name) or target.id in self.inside
            if changed & read or (called and seen):
                return self.kept_first(places, values, line)
            out.append(Assign(place, values[number], line))
        return out

    def kept_first(self, places: list[Name | Index], values: list[Expr], line: int) -> list[Stmt]:
        """`a, b = b, a` as `new_a ← b`, `b ← a` and `a ← new_a`. The last value needs no keeping
        where it is given straight away, which it is unless its place depends on the others."""
        out: list[Stmt] = []
        given: list[Expr] = []
        names = {place.name for place in places if isinstance(place, Name)}
        last = places[-1] if len(names) == len(places) else None
        for number, (place, value) in enumerate(zip(places, values, strict=True), 1):
            if place is last:
                out.append(Assign(place, value, line))
                break
            if isinstance(value, Num | Str):
                given.append(value)
                continue
            name = f"new_{place.name}" if isinstance(place, Name) else f"new_{number}"
            while name in self.taken:
                name += "_"
            self.taken.add(name)
            out.append(Assign(Name(name, line), value, line))
            given.append(Name(name, line))
        kept = zip(places, given, strict=last is None)
        return [*out, *(Assign(place, value, line) for place, value in kept)]

    def print_statement(self, node: ast.expr) -> list[Stmt]:
        if not isinstance(node, ast.Call):
            raise self.fail(node, "print here")
        return [Print([self.expression(a) for a in node.args], node.lineno)]

    def if_statement(self, node: ast.If) -> If:
        branches: list[tuple[Expr, list[Stmt], int]] = [
            (self.expression(node.test), self.statements(node.body), node.lineno)
        ]
        orelse: list[Stmt] | None = None
        rest, last = node.orelse, node.body[-1]
        while len(rest) == 1 and isinstance(rest[0], ast.If):
            nested = rest[0]
            branches.append(
                (self.expression(nested.test), self.statements(nested.body), nested.lineno)
            )
            rest, last = nested.orelse, nested.body[-1]
        if rest:
            orelse = self.statements(rest)
        return If(branches, orelse, node.lineno, self.else_line(last, rest[0]) if rest else 0)

    def else_line(self, before: ast.stmt, after: ast.stmt) -> int:
        """Where the `else:` between these two is."""
        ends = before.end_lineno or before.lineno
        for number in range(after.lineno, ends, -1):
            if _ELSE.match(self.lines[number - 1]):
                return number
        return after.lineno

    def repeat_until(self, node: ast.While) -> RepeatUntil | None:
        """`while True` that ends with `if …: break`; any other stays `while true`."""
        if node.orelse:
            raise self.fail(node, "else after a while loop")
        if not (isinstance(node.test, ast.Constant) and node.test.value is True):
            return None
        last = node.body[-1]
        if (
            not isinstance(last, ast.If)
            or last.orelse
            or len(last.body) != 1
            or not isinstance(last.body[0], ast.Break)
            or _continues(node.body)  # Python's goes to the top, not to the test at the end
        ):
            return None
        return RepeatUntil(
            self.statements(node.body[:-1]),
            self.expression(last.test),
            node.lineno,
            last.lineno,
        )

    def scoped(self, body: list[ast.stmt]) -> list[Stmt]:
        self.scopes.append(body)
        try:
            return self.statements(body)
        finally:
            self.scopes.pop()

    def can_unshift(self, node: ast.For, var: str) -> bool:
        """A plain `range` loop whose variable indexes a list, is not set inside the loop and is
        not used anywhere else in its function: it reads as a 1-based pseudocode loop."""
        call = node.iter
        assert isinstance(call, ast.Call)
        outside = _python_names(self.scopes[-1] if self.scopes else [], skip=node)
        return (
            self.written
            and len(call.args) in {1, 2}
            and var not in self.unshifted
            and _python_indexes_with(node.body, var)
            and not _python_sets(node.body, var)
            and var not in outside
        )

    def unshifted_for(self, node: ast.For, var: str) -> For:
        """`for i in range(n)` indexing lists as `L[i]` becomes `for i from 1 to n` with `L[i]`;
        the pseudocode `i` is one more, so other uses read `i - 1`, folded where they can be."""
        call = node.iter
        assert isinstance(call, ast.Call)
        args = call.args
        start: Expr = (
            Num("1", node.lineno)
            if len(args) == 1
            else _fold(Binary("+", self.expression(args[0]), Num("1"), node.lineno))
        )
        stop = self.expression(args[-1])
        self.unshifted.add(var)
        try:
            body = self.statements(node.body)
        finally:
            self.unshifted.discard(var)
        return For(self.name(var), start, stop, None, body, node.lineno)

    def for_statement(self, node: ast.For) -> For | ForEach | RepeatTimes:  # noqa: PLR0912
        if node.orelse:
            raise self.fail(node, "else after a for loop")
        if not isinstance(node.target, ast.Name):
            raise self.fail(node.target, "two variables in a for loop", "use one, with range")
        if not (
            isinstance(node.iter, ast.Call)
            and isinstance(node.iter.func, ast.Name)
            and node.iter.func.id in {"range", "_inclusive_range"}
        ):  # `for coeff in coeffs`: a loop over the items
            return ForEach(
                self.name(node.target.id),
                self.expression(node.iter),
                self.statements(node.body),
                node.lineno,
            )
        if node.iter.keywords:
            raise self.fail(node.iter, "for iterable", "range() takes no keywords here")
        if node.iter.func.id == "range" and self.can_unshift(node, node.target.id):
            return self.unshifted_for(node, node.target.id)
        args = node.iter.args
        inclusive = node.iter.func.id == "_inclusive_range"
        if inclusive:
            if len(args) not in {2, 3}:
                raise self.fail(node.iter, "inclusive range arguments")
            return For(
                self.name(node.target.id),
                self.expression(args[0]),
                self.expression(args[1]),
                self.expression(args[2]) if len(args) == 3 else None,  # noqa: PLR2004
                self.statements(node.body),
                node.lineno,
            )
        if len(args) == 1:
            start: Expr = Num("0", node.lineno)
            if node.target.id == "_":
                return RepeatTimes(
                    self.expression(args[0]), self.statements(node.body), node.lineno
                )
            stop = self.minus_one(args[0], 1)
            step: Expr | None = None
        elif len(args) in {2, 3}:
            start = self.expression(args[0])
            if len(args) == 3:  # noqa: PLR2004
                step = self.expression(args[2])
                if _generated_dynamic_stop(args[1], args[2]):
                    assert isinstance(args[1], ast.BinOp)
                    stop = self.expression(args[1].left)
                else:
                    sign = _constant_sign(args[2])
                    if sign == 0:
                        raise self.fail(args[2], "range step", "zero is not supported")
                    if sign is None:
                        raise self.fail(
                            args[2], "range step", "step must have a known constant sign"
                        )
                    stop = self.exclusive_stop(args[1], sign)
            else:
                step = None
                stop = self.exclusive_stop(args[1], 1)
        else:
            raise self.fail(node.iter, "range arguments", "expected one to three arguments")
        return For(
            self.name(node.target.id),
            start,
            stop,
            step,
            self.statements(node.body),
            node.lineno,
        )

    def exclusive_stop(self, node: ast.expr, sign: int) -> Expr:
        if (
            isinstance(node, ast.BinOp)
            and isinstance(node.op, ast.Add)
            and isinstance(node.right, ast.Constant)
            and node.right.value in {1, -1}
            and node.right.value == sign
        ):
            return self.expression(node.left)
        return self.minus_one(node, sign)

    def minus_one(self, node: ast.expr, sign: int) -> Expr:
        # Folded: `range(1, 9)` ends at 8, not `9 - 1`.
        return _fold(Binary("-", self.expression(node), Num(str(sign), node.lineno), node.lineno))

    def docstring(self, node: ast.stmt) -> list[int]:
        """A function's docstring, as comment lines above it (placeholder numbers)."""
        texts = self.comment_texts
        if texts is None or not isinstance(node, ast.FunctionDef):
            return []
        doc = ast.get_docstring(node)
        if doc is None:
            return []
        start = len(texts)
        texts.extend(" " + line if line.strip() else "" for line in doc.splitlines())
        return list(range(start, len(texts)))

    def function(self, node: ast.FunctionDef) -> Define:
        if node.decorator_list:
            raise self.fail(node, "@ above a function")
        if node.returns is not None:
            raise self.fail(node.returns, "a type after ->", "leave the type out")
        if node.args.posonlyargs or node.args.kwonlyargs or node.args.vararg or node.args.kwarg:
            raise self.fail(node, "* or / among a function's inputs", "name each input")
        args = node.args.args
        default_offset = len(args) - len(node.args.defaults)
        params: list[Param] = []
        for index, arg in enumerate(args):
            if arg.annotation is not None:
                raise self.fail(arg.annotation, "a type after a colon", "leave the type out")
            default = (
                self.expression(node.args.defaults[index - default_offset])
                if index >= default_offset
                else None
            )
            params.append(Param(self.name(arg.arg), default=default))
        body = node.body
        if ast.get_docstring(node) is not None:
            body = body[1:]  # a comment above it now
        return Define(self.name(node.name), tuple(params), self.scoped(body), node.lineno)


_IMPORTS_SAID = "only math, cmath and random, and what they need has no import at all"


def _refused_import(node: ast.Import | ast.ImportFrom) -> str:
    if isinstance(node, ast.Import):
        return "import " + next(a.name for a in node.names if a.name not in _ALLOWED_IMPORTS)
    allowed = _ALLOWED_IMPORTS.get(node.module or "", frozenset())
    name = next((a.name for a in node.names if a.name not in allowed), node.names[0].name)
    return f"from {node.module or '.'} import {name}"


def _continues(body: list[ast.stmt]) -> bool:
    """Whether a loop with this inside has a `continue` of its own, not an inner loop's."""
    stack: list[ast.AST] = list(body)
    while stack:
        node = stack.pop()
        if isinstance(node, ast.Continue):
            return True
        if not isinstance(node, ast.For | ast.While | ast.FunctionDef):
            stack.extend(ast.iter_child_nodes(node))
    return False


def _bound_names(module: ast.Module) -> set[str]:
    """Every name the program binds: assigned, a loop variable, a parameter or a function."""
    found: set[str] = set()
    for node in ast.walk(module):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            found.add(node.id)
        elif isinstance(node, ast.arg):
            found.add(node.arg)
        elif isinstance(node, ast.FunctionDef):
            found.add(node.name)
    return found


def _shadowing_renames(
    module: ast.Module, bound: set[str], renames: dict[str, str], modules: dict[str, str]
) -> dict[str, str]:
    """New names for variables that would hide a built-in the translation calls. Python's
    `re = z.real` would become `re ← re(z)`, and every later `re(w)` a product with `re`."""
    called: set[str] = set()
    for node in ast.walk(module):
        if (
            isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name)
            and node.value.id in modules
        ):
            called.add({"random": "rand"}.get(node.attr, _FUNCTIONS.get(node.attr, node.attr)))
        elif isinstance(node, ast.Attribute) and node.attr in _PARTS:
            called.add(_PARTS[node.attr])
        elif isinstance(node, ast.Attribute) and node.attr == "conjugate":
            called.add("conj")
        elif isinstance(node, ast.Name) and node.id in _FUNCTIONS and node.id not in bound:
            called.add(_FUNCTIONS[node.id])
    taken = {node.id for node in ast.walk(module) if isinstance(node, ast.Name)}
    taken |= bound | set(renames.values())
    found: dict[str, str] = {}
    for name in sorted(bound):
        if renames.get(name, name) in called:
            new = f"{renames.get(name, name)}_"
            while new in taken:
                new += "_"
            taken.add(new)
            found[name] = new
    return found


def _decimal(value: float) -> str:
    """1E20 for 1e+20: in pseudocode `e` is Euler's number, so that would be 1·e + 20."""
    digits, exponent, power = repr(value).partition("e")
    return f"{digits}E{int(power)}" if exponent else digits


def _python_names(body: list[ast.stmt], *, skip: ast.AST) -> set[str]:
    """Every name used in `body`, leaving out the subtree `skip`."""
    found: set[str] = set()
    stack: list[ast.AST] = list(body)
    while stack:
        node = stack.pop()
        if node is skip:
            continue
        if isinstance(node, ast.Name):
            found.add(node.id)
        stack.extend(ast.iter_child_nodes(node))
    return found


def _python_indexes_with(body: list[ast.stmt], var: str) -> bool:
    """Whether `L[var]` (the bare loop variable as an index) appears in `body`."""
    return any(
        isinstance(node, ast.Subscript)
        and isinstance(node.slice, ast.Name)
        and node.slice.id == var
        for stmt in body
        for node in ast.walk(stmt)
    )


def _python_sets(body: list[ast.stmt], var: str) -> bool:
    """Whether `body` assigns to `var` (so the loop cannot be renumbered)."""
    return any(
        isinstance(node, ast.Name) and node.id == var and isinstance(node.ctx, ast.Store)
        for stmt in body
        for node in ast.walk(stmt)
    )


def _whole(expr: Expr) -> int | None:
    """A whole-number literal's value, including one written with a sign (`-1` for a step)."""
    if isinstance(expr, Num) and expr.text.removeprefix("-").isdigit():
        return int(expr.text)
    if isinstance(expr, Unary) and expr.op == "-" and (value := _whole(expr.operand)) is not None:
        return -value
    return None


def _fold(expr: Expr) -> Expr:
    """Fold the whole-number constants of a pseudocode sum: `(i - 1) + 1` is `i` and
    `n - (i - 1)` is `n - i + 1`. Other terms keep their order."""
    if not (isinstance(expr, Binary) and expr.op in {"+", "-"}):
        return expr
    terms: list[tuple[int, Expr]] = []
    constant = 0

    def walk(part: Expr, sign: int) -> None:
        nonlocal constant
        if isinstance(part, Binary) and part.op in {"+", "-"} and not part.implicit:
            walk(part.left, sign)
            walk(part.right, sign if part.op == "+" else -sign)
        elif (number := _whole(part)) is not None:
            constant += sign * number
        else:
            terms.append((sign, part))

    walk(expr, 1)
    line = expr.line
    if not terms:
        return Num(str(constant), line) if constant >= 0 else Unary("-", Num(str(-constant)), line)
    first_sign, first = terms[0]
    result: Expr = first if first_sign > 0 else Unary("-", first, line)
    for sign, term in terms[1:]:
        result = Binary("+" if sign > 0 else "-", result, term, line)
    if constant:
        result = Binary("+" if constant > 0 else "-", result, Num(str(abs(constant))), line)
    return result


def _constant_sign(node: ast.expr) -> int | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, int | float) and node.value != 0:
        return 1 if node.value > 0 else -1
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        value = _constant_sign(node.operand)
        return None if value is None else -value
    return None


def _binary_op(op: ast.operator, translator: _Translator, node: ast.expr) -> str:
    names = (
        (ast.Add, "+"),
        (ast.Sub, "-"),
        (ast.Mult, "*"),
        (ast.Div, "/"),
        (ast.FloorDiv, "div"),
        (ast.Mod, "mod"),
        (ast.Pow, "^"),
    )
    for kind, name in names:
        if isinstance(op, kind):
            return name
    raise translator.fail(node, type(op).__name__)


def _comparison_op(op: ast.cmpop, translator: _Translator, node: ast.expr) -> str:
    names = (
        (ast.Eq, "="),
        (ast.NotEq, "≠"),
        (ast.Lt, "<"),
        (ast.LtE, "≤"),
        (ast.Gt, ">"),
        (ast.GtE, "≥"),
        (ast.In, "in"),
        (ast.NotIn, "not in"),
    )
    for kind, name in names:
        if isinstance(op, kind):
            return name
    raise translator.fail(node, type(op).__name__)


def _generated_dynamic_stop(stop: ast.expr, step: ast.expr) -> bool:
    if not (
        isinstance(stop, ast.BinOp)
        and isinstance(stop.op, ast.Add)
        and isinstance(stop.right, ast.IfExp)
    ):
        return False
    test = stop.right.test
    return (
        isinstance(test, ast.Compare)
        and isinstance(test.left, type(step))
        and ast.dump(test.left) == ast.dump(step)
        and len(test.ops) == 1
        and isinstance(test.ops[0], ast.Gt)
        and len(test.comparators) == 1
        and isinstance(test.comparators[0], ast.Constant)
        and test.comparators[0].value == 0
    )


_ASKS = frozenset({"input", "input_num"})


def _input_read(node: ast.expr, *, loosely: bool) -> str:
    """What `x = float(input("…"))` makes of what is typed (`Input.read`), or "" where the value
    is anything else. `loosely`: also for `int(float(input()))`, which pseudocode just reads."""
    if not isinstance(node, ast.Call) or node.keywords or not isinstance(node.func, ast.Name):
        return ""
    name, args = node.func.id, node.args
    if name == "read_value":
        return "" if args else "num"
    if name in _ASKS:  # with or without a prompt
        said = [arg.value for arg in args if isinstance(arg, ast.Constant)]
        plain = len(args) <= 1 and len(said) == len(args) and all(isinstance(s, str) for s in said)
        return ("text" if name == "input" else "num") if plain else ""
    if name not in ("int", "float") or len(args) != 1:
        return ""
    inner = _input_read(args[0], loosely=loosely)
    return name if inner == "text" or (inner and loosely) else ""


def _prompt(node: ast.expr) -> str:
    """The prompt in `float(input("x = "))`, if it has one."""
    while isinstance(node, ast.Call) and node.args:
        node = node.args[0]
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else ""


def python_to_program(source: str) -> Program:
    """Parse supported Python and build the shared pseudocode tree."""
    return _python_program(source)[0]


def _python_program(
    source: str, *, written: bool = False, degree: bool = False, prompts: bool = False
) -> tuple[Program, list[str | None], list[int]]:
    """The tree: to be run or, with `written`, to be printed as pseudocode, with the comment
    placeholders in it (see `comments`)."""
    lines = source.splitlines()
    renames: dict[str, str] = {}
    original_lines = lines
    header: list[ast.stmt] = []
    for line in lines:
        match = _RENAME.fullmatch(line.strip())
        if match:
            renames[match.group("new")] = match.group("old")
    if _MARKER in lines:
        marker_line = lines.index(_MARKER)
        try:  # Translate's imports, above the marker: math's pi and e are π and ⅇ
            header = ast.parse("\n".join(lines[:marker_line])).body
        except SyntaxError:
            header = []
        lines = lines[marker_line + 1 :]
        source = "\n".join(lines) + "\n"
    else:
        source = "\n".join(original_lines) + "\n"
    try:
        module = ast.parse(source)
    except SyntaxError as error:
        line = error.lineno or 1
        raise TranslationError(line, "syntax", _PLAINER.get(error.msg, error.msg)) from error
    translator = _Translator(renames, degree=degree)
    translator.prompts, translator.written = prompts, written
    translator.lines = source.splitlines()
    translator.taken = {n.id for n in ast.walk(module) if isinstance(n, ast.Name)}
    translator.constants = _imported_constants(header)
    translator.defined = {n.name for n in ast.walk(module) if isinstance(n, ast.FunctionDef)}
    translator.inside = {
        part.id
        for function in ast.walk(module)
        if isinstance(function, ast.FunctionDef)
        for part in ast.walk(function)
        if isinstance(part, ast.Name)
    }
    translator.bound = _bound_names(module)
    translator.modules = _named_modules(module, translator.bound)
    renames.update(_shadowing_renames(module, translator.bound, renames, translator.modules))
    texts: list[str | None] = []
    trailing: list[int] = []
    if written:
        lines = [node.lineno for node in ast.walk(module) if isinstance(node, ast.stmt)]
        translator.comments_before, texts, trailing = comments.anchor(
            comments.python_comments(source), lines
        )
        translator.comment_texts = texts
    body = translator.scoped(module.body)
    return Program(body, source.splitlines(), python=not written), texts, trailing


def python_to_pseudocode(
    source: str, syntax: Syntax = DEFAULT, indent: int | None = None, *, degree: bool = False
) -> str:
    """Translate Python to pseudocode using the selected syntax's emit style; `indent`, the
    app's Indent setting, as Autoformat's (Simon, 2026-12-21). With `degree`, `sin(radians(x))`
    is the pseudocode's `sin(x)`."""
    return pseudocode_and_tree(source, syntax, indent, degree=degree)[0]


def pseudocode_and_tree(
    source: str,
    syntax: Syntax = DEFAULT,
    indent: int | None = None,
    *,
    degree: bool = False,
    prompts: bool = False,
) -> tuple[str, Program]:
    """`python_to_pseudocode`, with the tree it is printed from, whose lines are the Python's.
    With `prompts`, the words of `input("Radius")` are printed first: `input` there has none."""
    program, texts, trailing = _python_program(source, written=True, degree=degree, prompts=prompts)
    # `//` is the pseudocode's own comment (Simon, 2026-12-20); `#` only where `//` is refused
    marker = "//" if syntax.comments.get("//", "no") != "no" else "#"
    text = comments.restore(print_program(program, syntax, indent), texts, trailing, marker)
    return text, program


translate_to_pseudocode = python_to_pseudocode
