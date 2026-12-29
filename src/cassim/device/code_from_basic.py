"""A TI-Basic function or program written as pseudocode, and so as Python too (SDD-19 part 6,
FR-RUN-011). Both languages run on the same Problem with the calculator's own commands, so what
pseudocode has no words for, such as `n!`, is handed to the calculator as text: `cas("n!")`. What
cannot be said at all (`Goto`, `Try`) is refused, with its line.
"""

from __future__ import annotations

from dataclasses import fields, is_dataclass
from typing import TYPE_CHECKING, TypeGuard

from cassim.core import ast
from cassim.core.tracing import numbered
from cassim.device.code_text import CodeMistake
from cassim.runtime.pseudocode import comments, tree
from cassim.runtime.pseudocode.parser import parse
from cassim.runtime.pseudocode.printer import PrintError, print_program, shape

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Sequence

_CONSTANTS = {"pi": "π", "π": "π", "ⅇ": "ⅇ", "ⅈ": "ⅈ"}
_CALLS = {
    "sin⁻¹": "asin", "cos⁻¹": "acos", "tan⁻¹": "atan", "arcsin": "asin", "arccos": "acos",
    "arctan": "atan", "ceiling": "ceil", "real": "re", "imag": "im", "angle": "arg",
    "randint": "randint", "getkey": "getKey",
}  # fmt: skip
# Commands whose arguments are not all worked out first: the calculator is given the text
_AS_TEXT = frozenset({"seq", "sumseq", "piecewise", "when", "ifn", "∑", "∏", "∫", "randint"})
_BINARY = {"+": "+", "-": "-", "*": "*", "/": "÷", "^": "^", "&": "+", "and": "and", "or": "or"}
_RANDINT_ARGS = 2
# What gives a list, and what a name is given to only if it is one
_GIVE_LISTS = frozenset({
    "augment", "seq", "newlist", "list▶mat", "mat▶list", "cumulativesum", "δlist", "zeros",
    "identity", "newmat", "randmat", "submat", "rref", "ref", "crossp", "unitv", "freqtable▶list",
})  # fmt: skip
_TAKE_LISTS = frozenset({"dim", "sum", "mean", "median", "product", "cumulativesum", "δlist"})


def to_pseudocode(
    name: str,
    function: ast.Call,
    body: ast.Expr | ast.Program,
    text: str,
    notes: list[str],
) -> tuple[str, tree.Program]:
    """`Define function=body`, whose whole text is `text`, on the page called `name`: the
    pseudocode, and its tree, whose lines are those of `text`. `notes` is given what a person
    should know of it."""
    reader = _Reader(function, body, text)
    program = reader.program(name)
    try:
        written = print_program(program)
        same = shape(parse(written).body, parens=False) == shape(program.body, parens=False)
    except (PrintError, ValueError) as error:
        raise CodeMistake(0, str(error)) from None
    if not same:  # a name that is a word of the language, such as `step`
        raise CodeMistake(_first_difference(program), "a name here means something else")
    remarks: list[tuple[int, str | None]] = []
    for number, line in enumerate(text.split("\n"), 1):
        if (at := _remark(line)) >= 0:
            # one after a statement goes over it: a comment is for the statement after its line
            remarks.append((number - 1 if line[:at].strip() else number, line[at + 1 :]))
    before, texts, trailing = comments.anchor(remarks, comments.statement_lines(program.body))
    marked = tree.Program(_with_marks(program.body, before), [])
    notes += reader.notes
    return comments.restore(print_program(marked), texts, trailing, "//"), marked


def _remark(line: str) -> int:
    """Where a line's remark starts, or -1: a © in text is a letter of it."""
    quoted = False
    for at, letter in enumerate(line):
        if letter == '"':
            quoted = not quoted
        elif letter == "©" and not quoted:
            return at
    return -1


def _first_difference(program: tree.Program) -> int:
    """The line of the first statement that does not come back as it was written."""
    for stmt in _statements(program.body):
        try:
            again = parse(print_program([stmt])).body
        except PrintError, ValueError:
            return stmt.line
        if shape(again, parens=False) != shape([stmt], parens=False) and not _blocks(stmt):
            return stmt.line
    return 0


def _blocks(stmt: tree.Stmt) -> list[list[tree.Stmt]]:
    if isinstance(stmt, tree.If):
        return [body for _, body, _ in stmt.branches] + ([stmt.orelse] if stmt.orelse else [])
    return [stmt.body] if isinstance(stmt, tree.While | tree.For | tree.Define) else []


def _statements(body: Sequence[tree.Stmt]) -> Iterator[tree.Stmt]:
    for stmt in body:
        yield stmt
        for block in _blocks(stmt):
            yield from _statements(block)


def _with_marks(body: list[tree.Stmt], before: dict[int, list[int]]) -> list[tree.Stmt]:
    """A line for each remark ahead of its statement, which `comments.restore` makes a comment."""
    found: list[tree.Stmt] = []
    for stmt in body:
        for number in before.pop(stmt.line, ()):
            mark = tree.Name(comments.PLACEHOLDER.format(number))
            found.append(tree.ExprStmt(mark, stmt.line))
        for block in _blocks(stmt):
            block[:] = _with_marks(block, before)
        found.append(stmt)
    return found


class _Reader:
    def __init__(self, function: ast.Call, body: ast.Expr | ast.Program, text: str) -> None:
        self.function, self.body, self.text = function, body, text
        self.names: dict[str, str] = {}  # a name in small letters, as it was first written
        self.bound: set[str] = set()  # given a value here
        self.lists: set[str] = set()  # known to hold a list or a matrix
        self.notes: list[str] = []
        self.lines: dict[tuple[int, int], int] = {}
        if isinstance(body, ast.Program):
            keys = list(numbered(body.body))
            places = [text.count("\n", 0, at) + 1 for at in body.places]
            if len(keys) == len(places):
                self.lines = dict(zip(keys, places, strict=True))
        self.line = 1

    def program(self, page: str) -> tree.Program:
        params = tuple(tree.Param(self.name(a)) for a in self.function.args if _is_name(a))
        if len(params) != len(self.function.args):
            raise CodeMistake(1, "an argument that is not a name")
        self.bound = {param.name.casefold() for param in params}
        for step in _steps(self.body):
            self.bound |= {name.casefold() for name in _given(step)}
        self.find_lists()
        body: list[tree.Stmt]
        if not isinstance(self.body, ast.Program):
            body = [tree.Return(self.expr(self.body), 1)]
        elif self.body.is_function:
            body = self.returned(self.body.body)
        else:
            steps = list(self.body.body)
            if steps and steps[-1] in (ast.Return(), ast.Jump("Stop")):
                steps.pop()
            body = self.block(steps)
            if not params and self.function.func.casefold() == page.casefold():
                self.say_locals()
                return tree.Program(body, [])
            self.refuse_stores({param.name.casefold() for param in params})
            if any(isinstance(stmt, tree.Input) for stmt in _statements(body)):
                raise CodeMistake(0, "a program with arguments that also asks for a value")
        if not body:
            raise CodeMistake(0, "there is nothing in it")
        return tree.Program([tree.Define(self.function.func, params, body, 1)], [])

    def locals(self) -> list[str]:
        return [name for step in _steps(self.body) if _is_local(step) for name in _given(step)]

    def say_locals(self) -> None:
        """A program's lines have no names of their own in pseudocode or Python."""
        if names := list(dict.fromkeys(map(self.spelled, self.locals()))):
            are = "is not" if len(names) == 1 else "are not"
            self.notes.append(f"{', '.join(names)} {are} local now: a run changes the Problem's")

    def refuse_stores(self, params: set[str]) -> None:
        """A program with arguments is a function in code, which changes nothing outside it."""
        own = params | {name.casefold() for name in self.locals()}
        for step in reversed(list(_steps(self.body))):
            for name in (*_given(step), *_given_part(step)):
                if name.casefold() not in own:
                    self.at(step)
                    raise self.fail(f"a program with arguments that stores {name} in the Problem")

    def find_lists(self) -> None:
        steps = list(_steps(self.body))
        for node in _nodes(self.body):
            match node:
                case ast.Index(base=ast.Name(text=name)):
                    self.lists.add(name.casefold())
                case ast.Call(func=func, args=(ast.Name(text=name), *_)) if (
                    func.casefold() in _TAKE_LISTS
                ):
                    self.lists.add(name.casefold())
        while True:  # until no more are found: one can be given to another before it
            before = len(self.lists)
            for step in steps:
                match step:
                    case (
                        ast.Assign(target=ast.Name(text=name), value=value)
                        | ast.Store(target=ast.Name(text=name), value=value)
                    ) if not isinstance(value, ast.Program | ast.Code) and self.is_list(value):
                        self.lists.add(name.casefold())
            if len(self.lists) == before:
                return

    def is_list(self, node: ast.Expr) -> bool:
        match node:
            case ast.ListLit() | ast.Matrix():
                return True
            case ast.Name(text=text):
                return text.casefold() in self.lists
            case ast.Call(func=func):
                return func.casefold() in _GIVE_LISTS
            case ast.Binary(op=op, left=left, right=right) if op in "+-*/^":
                return self.is_list(left) or self.is_list(right)
            case ast.Unary(operand=operand):
                return self.is_list(operand)
        return False

    # ---- statements -------------------------------------------------------------------------

    def fail(self, what: str) -> CodeMistake:
        return CodeMistake(self.line, what)

    def at(self, step: ast.Step, branch: int = 0) -> int:
        self.line = self.lines.get((id(step), branch), self.line)
        return self.line

    def block(self, steps: Sequence[ast.Step]) -> list[tree.Stmt]:
        return [stmt for step in steps for stmt in self.statement(step)]

    def returned(self, steps: Sequence[ast.Step]) -> list[tree.Stmt]:
        """A function's statements: the value of the last one is what it gives."""
        if not steps:
            return []
        *most, last = steps
        body = self.block(most)
        if isinstance(last, ast.If):
            return [*body, self.if_block(last, self.returned)]
        if isinstance(last, ast.Assign | ast.Store) and _is_name(last.target):
            line = self.at(last)
            return [*body, *self.statement(last), tree.Return(self.expr(last.target), line)]
        found = self.statement(last)
        if found and isinstance(found[-1], tree.ExprStmt):
            found[-1] = tree.Return(found[-1].expr, found[-1].line)
        return body + found

    def if_block(self, step: ast.If, inside: Callable[..., list[tree.Stmt]]) -> tree.If:
        line, branches = self.at(step), []
        for number, (test, steps) in enumerate(step.branches):
            here = self.at(step, number)
            branches.append((self.expr(test), inside(steps), here))
        orelse = inside(step.otherwise) if step.otherwise else None
        return tree.If(branches, orelse, line)

    def statement(self, step: ast.Step) -> list[tree.Stmt]:  # noqa: PLR0911
        line = self.at(step)
        match step:
            case ast.Assign(target=target, value=value) if not isinstance(
                value, ast.Program | ast.Code
            ):
                return [self.assign(target, value, line)]
            case ast.Store(value=value, target=target):
                return [self.assign(target, value, line)]
            case ast.If():
                return [self.if_block(step, self.block)]
            case ast.For(variable=variable, low=low, high=high, step=by, body=body):
                ends = self.expr(low, number=True), self.expr(high, number=True)
                stride = None if by is None else self.expr(by)
                name = self.name(variable)
                return [tree.For(name, *ends, stride, self.block(body), line)]
            case ast.Repeat(condition=condition, body=body):
                test = tree.Name("true", line) if condition is None else self.expr(condition)
                return [tree.While(test, self.block(body), line)]
            case ast.Return(value=value) if value is not None:
                return [tree.Return(self.expr(value), line)]
            case ast.Jump(word=word) if word in ("Exit", "Cycle"):
                return [tree.Break(line) if word == "Exit" else tree.Continue(line)]
            case ast.Command():
                return self.command(step, line)
            case ast.Return() | ast.Jump() | ast.Try() | ast.Define() | ast.Assign() | ast.Switch():
                raise self.fail(f"{str(step).partition(':')[0]} has no equal in pseudocode")
        return [tree.ExprStmt(self.expr(step), line)]

    def assign(self, target: ast.Expr, value: ast.Expr, line: int) -> tree.Stmt:
        if isinstance(target, ast.Call) and all(map(_is_name, target.args)):
            names = tuple(self.name(a) for a in target.args if _is_name(a))
            return tree.FuncAssign(self.spelled(target.func), names, self.expr(value), line)
        place = self.expr(target)
        if not isinstance(place, tree.Name | tree.Index):
            raise self.fail(f"a value stored to {target}")
        match value:
            case ast.Call(func=func, args=(ast.Name(text=name), ast.ListLit(items=(item,)))) if (
                func.casefold() == "augment"
                and isinstance(place, tree.Name)
                and self.spelled(name) == place.name
            ):
                return tree.Append(self.expr(item), place, line)
        return tree.Assign(place, self.expr(value), line)

    def command(self, step: ast.Command, line: int) -> list[tree.Stmt]:
        match step.name.casefold(), step.args:
            case "local", _:  # a function's names are its own in any case
                return []
            case "disp", args if args:
                return [tree.Print([self.expr(arg) for arg in args], line)]
            case "request", (ast.String(value=asked), ast.Name() as name, *_):
                said: list[tree.Stmt] = [tree.Print([tree.Str(asked)], line)]
                return [*(said if asked.strip() else []), tree.Input(self.variable(name), line)]
            case "return", (value,):
                return [tree.Return(self.expr(value), line)]
        raise self.fail(f"{step.name} has no equal in pseudocode")

    # ---- expressions ------------------------------------------------------------------------

    def spelled(self, name: str) -> str:
        """One spelling: capitals are not told apart in TI-Basic, and are in pseudocode."""
        return self.names.setdefault(name.casefold(), name)

    def name(self, node: ast.Name) -> str:
        return self.spelled(node.text)

    def variable(self, node: ast.Name) -> tree.Name:
        return tree.Name(self.name(node), self.line)

    def text_of(self, node: ast.Expr) -> tree.Expr:
        """The calculator's own spelling, for the calculator to read."""
        if '"' in str(node):
            raise self.fail(f"{node} has no equal in pseudocode")
        return tree.Call("cas", (tree.Str(str(node)),), self.line)

    def expr(self, node: ast.Expr, *, number: bool = False) -> tree.Expr:  # noqa: PLR0911, PLR0912
        """`number`: a number is wanted here, so that `dim(l)` is a list's length."""
        line = self.line
        match node:
            case ast.Number(text=text):
                return tree.Num(text.replace("ᴇ", "E"), line)
            case ast.String(value=value):
                return tree.Str(value, line)
            case ast.Name(text=text):
                if text in _CONSTANTS:
                    return tree.Constant(_CONSTANTS[text], line)
                if text == "∞":
                    return tree.Name(text, line)
                if text.casefold() in ("true", "false"):
                    return tree.Name(text.casefold(), line)
                if text.casefold() == "e" and "e" not in self.bound:
                    return self.text_of(node)  # a letter here, and Euler's number there
                if not text.replace("_", "a").isalnum() or text.startswith("_"):
                    return self.text_of(node)
                return self.variable(node)
            case ast.Unary(op="-" | "not" as op, operand=operand):
                return tree.Unary(op, self.expr(operand), line)
            case ast.Binary(op=op) if op in "+-*/^" and self.is_list(node):
                return self.text_of(node)  # item by item there, and `+` joins two lists here
            case ast.Binary(op=op, left=left, right=right) if op in _BINARY and not node.quantity:
                sides = self.expr(left, number=True), self.expr(right, number=True)
                return tree.Binary(_BINARY[op], *sides, line)
            case ast.Compare(first=first, rest=rest):
                ops = tuple(op for op, _ in rest)
                others = tuple(self.expr(term, number=True) for _, term in rest)
                return tree.Compare(self.expr(first, number=True), ops, others, line)
            case ast.ListLit(items=items):
                return tree.ListLit(tuple(self.expr(item) for item in items), line)
            case ast.Matrix(rows=rows):
                each = (tree.ListLit(tuple(self.expr(v) for v in row), line) for row in rows)
                return tree.ListLit(tuple(each), line)
            case ast.Index(base=ast.Name() as base, subscripts=subscripts):
                found: tree.Expr = self.variable(base)
                for place in subscripts:
                    found = tree.Index(found, self.expr(place), line)
                return found
            case ast.Call():
                return self.call(node, number=number)
        return self.text_of(node)

    def call(self, node: ast.Call, *, number: bool) -> tree.Expr:  # noqa: PLR0911
        name, line = node.func.casefold(), self.line
        if name in self.names and name in self.bound:
            return tree.Call(self.spelled(name), tuple(map(self.expr, node.args)), line)
        if name in _AS_TEXT and not (name == "randint" and len(node.args) == _RANDINT_ARGS):
            return self.text_of(node)
        args = tuple(self.expr(arg) for arg in node.args)
        match name, args:
            case "√" | "sqrt", (inside,):
                return tree.Call("sqrt", (inside,), line)
            case "mod", (left, right):
                return tree.Binary("mod", left, right, line)
            case "log", (value,):
                return tree.Call("log10", (value,), line)
            case "log", (value, base):
                top, bottom = (tree.Call("ln", (each,), line) for each in (value, base))
                return tree.Binary("÷", top, bottom, line)
            case "round", (value,):  # to 12 places on the calculator, to a whole number in code
                return tree.Call("round", (value, tree.Num("12", line)), line)
            case "dim", (value,) if number:
                return tree.Call("len", (value,), line)
        if name not in _CALLS and not node.func.replace("_", "a").isalnum():
            return self.text_of(node)
        return tree.Call(_CALLS.get(name, node.func), args, line)


def _is_name(node: ast.Expr) -> TypeGuard[ast.Name]:
    return isinstance(node, ast.Name)


def _steps(body: ast.Expr | ast.Program) -> Iterator[ast.Step]:
    if not isinstance(body, ast.Program):
        return
    due: list[ast.Step] = list(body.body)
    while due:
        step = due.pop()
        yield step
        match step:
            case ast.If():
                due += [each for _, inside in step.branches for each in inside]
                due += step.otherwise or ()
            case ast.For() | ast.Repeat():
                due += step.body


def _is_local(step: ast.Step) -> bool:
    return isinstance(step, ast.Command) and step.name.casefold() == "local"


def _nodes(node: object) -> Iterator[object]:
    """Every part of a definition's body."""
    due = [node]
    while due:
        node = due.pop()
        yield node
        if isinstance(node, tuple):
            due += node
        elif is_dataclass(node) and not isinstance(node, type):
            due += [getattr(node, each.name) for each in fields(node)]


def _given_part(step: ast.Step) -> Iterator[str]:
    """The list or matrix a statement gives a new item."""
    match step:
        case (
            ast.Assign(target=ast.Index(base=ast.Name(text=name)))
            | ast.Store(target=ast.Index(base=ast.Name(text=name)))
        ):
            yield name


def _given(step: ast.Step) -> Iterator[str]:
    """The names a statement gives a value."""
    match step:
        case ast.Assign(target=target) | ast.Store(target=target):
            if isinstance(target, ast.Name):
                yield target.text
            elif isinstance(target, ast.Call):
                yield target.func
        case ast.For(variable=variable):
            yield variable.text
        case ast.Command(args=args) if step.name.casefold() in ("local", "request"):
            yield from (arg.text for arg in args if isinstance(arg, ast.Name))
