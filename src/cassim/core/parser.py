"""Pratt parser: tokens to AST.

Precedence comes from the EOS table in the Reference Guide (see `Prec`). The grammar choices the
guide does not settle are recorded in docs/decisions/0007-parser-grammar.md.
"""

from collections.abc import Collection
from dataclasses import replace

from cassim.core.ast import (
    BINARY_PREC,
    COMPARE_OPS,
    POSTFIX_OPS,
    RIGHT_ASSOCIATIVE,
    UNARY_OPERAND_PREC,
    Assign,
    Binary,
    Call,
    Code,
    Command,
    Compare,
    Convert,
    Define,
    Dms,
    Expr,
    For,
    If,
    Index,
    Jump,
    Line,
    ListLit,
    Matrix,
    Name,
    Number,
    Postfix,
    Prec,
    Program,
    Repeat,
    Return,
    Step,
    Stmt,
    Store,
    String,
    Switch,
    Try,
    Unary,
)
from cassim.core.code import LANGUAGES, unquoted
from cassim.core.dialect import default_dialect
from cassim.core.errors import (
    MISSING_CLOSE_BRACE,
    MISSING_CLOSE_BRACKET,
    MISSING_CLOSE_PAREN,
    MISSING_OPEN_PAREN,
    OUTSIDE_PROGRAM,
    SYNTAX,
    TISyntaxError,
)
from cassim.core.lexer import Kind, Token, tokenize
from cassim.core.syntax import Syntax

# A budget on how deep a tree may be, so that the parser and every later recursive walk stay well
# inside Python's stack, including under Pyodide. Nesting costs more than one more term in a chain
# because each level of nesting takes several parser frames. Long lists are wide, not deep, so
# they are not limited. Allows about 80 levels of parentheses, or a sum of about 240 terms.
MAX_DEPTH = 240
_NESTING_COST = 3

_DEFINE = "define"
_VISIBILITY = {"libpub": "LibPub", "libpriv": "LibPriv"}
_NEEDS_PARENS = frozenset("√∫∏∑")
_PRIMARY_OPENERS = frozenset({"(", "{", "[", "#"})
_ASSIGNABLE = (Name, Call, Index)
_OPERATORS = POSTFIX_OPS | COMPARE_OPS | BINARY_PREC.keys() | {"[", "▶"}
_LITERALS: dict[Kind, type[Number | Dms | String | Name]] = {
    Kind.NUMBER: Number,
    Kind.DMS: Dms,
    Kind.STRING: String,
    Kind.NAME: Name,
}


def _infix_prec(op: str) -> int:
    if op == "▶":
        return Prec.CONVERT
    return Prec.COMPARE if op in COMPARE_OPS else BINARY_PREC[op]


class _Parser:
    def __init__(
        self,
        text: str,
        *,
        display: bool = False,
        syntax: Syntax | None = None,
        functions: Collection[str] = (),
    ) -> None:
        syntax = syntax if syntax is not None else default_dialect().syntax
        self._commands = syntax.commands
        self._prefix_roots = syntax.prefix_roots
        self._units = syntax.units
        self._string_escapes = syntax.string_escapes
        self._adjacent_rows = syntax.adjacent_matrix_rows
        self._listed_conditions = syntax.listed_conditions
        self._matrices = 0  # how many matrix literals the parser is inside
        self._text = text
        self._tokens = tokenize(text, syntax)
        self._i = 0
        self._depth = 0
        self._polar = False  # straight inside round brackets, where ∠ divides the whole
        # A displayed result separates matrix elements with spaces (`[√(2) ∠π/4 1]`); a typed
        # entry never does: `[1 2 3]` is `[6]` on the handheld (emulator check 6, A4).
        self._display = display
        # True directly inside [ ] of a displayed result, where a space separates elements.
        self._in_row = False
        self._programs, self._code_read = syntax.programs, syntax.code
        self._form = syntax.form
        self._word_operators = syntax.word_operators
        self._stops = syntax.form.stops
        # The letters whose brackets multiply here. A displayed result says what it means.
        self._products = frozenset() if display else syntax.product_letters - set(functions)
        self._calling = ""  # the function whose arguments are being read
        self._loops = 0  # and how many of them a `Break` can leave
        self._blocks = 0  # how many of a program's blocks the parser is inside
        self._places: list[int] = []  # where the statements of the one being read start

    @property
    def _tok(self) -> Token:
        return self._tokens[self._i]

    def _advance(self) -> Token:
        token = self._tok
        self._i += 1
        return token

    def _at(self, op: str) -> bool:
        return self._tok.kind is Kind.OP and self._tok.text == op

    def _accept(self, op: str) -> bool:
        found = self._at(op)
        if found:
            self._i += 1
        return found

    def _expect(self, op: str, code: int = SYNTAX) -> None:
        if not self._accept(op):
            hint = f"{op} is expected; {self._where()}" if code == SYNTAX else ""
            raise TISyntaxError(code, self._tok.pos, hint=hint)

    def _syntax_error(self) -> TISyntaxError:
        return TISyntaxError(SYNTAX, self._tok.pos, hint=self._where())

    def _where(self) -> str:
        """What the parser stopped at, for an error's hint."""
        if self._tok.kind is Kind.EOF:
            return "something is missing at the end"
        return f"{self._tok.text} is not expected here"

    def _trailing_error(self) -> TISyntaxError:
        """Report text left over after a complete statement."""
        code = MISSING_OPEN_PAREN if self._at(")") else SYNTAX
        return TISyntaxError(code, self._tok.pos, hint="" if code != SYNTAX else self._where())

    # Statements

    def line(self) -> Line:
        statements: list[Stmt] = []
        while self._tok.kind is not Kind.EOF:
            if self._accept(":"):
                continue
            statements.append(self._statement())
            if self._tok.kind is not Kind.EOF and not self._at(":"):
                raise self._trailing_error()
        return Line(tuple(statements))

    def only_expression(self) -> Expr:
        expr = self._expr(0)
        if self._tok.kind is not Kind.EOF:
            raise self._trailing_error()
        return expr

    def _statement(self) -> Stmt:
        token = self._tok
        if token.kind is Kind.NAME:
            word = token.text.casefold()
            if word == _DEFINE:
                return self._define()
            if self._programs and not self._blocks and word in self._form.outside:
                self._refuse_outside(token)
            if self._command_name(word):
                return self._command()
        expr = self._expr(0)
        if self._accept(":="):
            self._check_target(expr, token)
            return Assign(expr, self._body())
        if self._accept("→"):
            at = self._tok
            target = self._target()
            self._check_target(target, at)
            return Store(expr, target)
        return expr

    def _command_name(self, word: str) -> str:
        """How the command `word` is spelled, if it is one here: some are only in a program."""
        inside = self._form.commands.get(word, "") if self._blocks else ""
        return inside or self._commands.get(word, "")

    def _target(self) -> Expr:
        """What a value or a definition is stored to: `x(t)` is a function there."""
        products, self._products = self._products, frozenset()
        target = self._expr(Prec.POST)
        self._products = products
        return target

    def _multiplies(self, token: Token) -> bool:
        """Whether the bracket after this name multiplies it: `x(x+1)`, but not `x(t):=…`, nor
        a condition of dSolve (`dSolve(y'=y,x,y,y(0)=2)`)."""
        if token.text not in self._products or not self._at("("):
            return False
        at, depth = self._i, 0
        while at < len(self._tokens) - 1:
            text = self._tokens[at].text if self._tokens[at].kind is Kind.OP else ""
            depth += (text == "(") - (text == ")")
            at += 1
            if not depth:
                break
            if depth == 1 and text == ",":  # two arguments are a function's
                return False
        after = self._tokens[at].text
        first = self._i >= 2 and self._tokens[self._i - 2].text == ","  # noqa: PLR2004
        return after != ":=" and not (after == "=" and first and self._calling == "dsolve")

    def _check_target(self, target: Expr, token: Token) -> None:
        if not isinstance(target, _ASSIGNABLE):
            raise TISyntaxError(
                SYNTAX, token.pos, hint="a value is stored to a name, such as a or f(x)"
            )

    def _define(self) -> Define:
        self._advance()
        visibility = None
        if self._tok.kind is Kind.NAME and self._tok.text.casefold() in _VISIBILITY:
            visibility = _VISIBILITY[self._advance().text.casefold()]
        at = self._tok
        target = self._target()
        self._check_target(target, at)
        if isinstance(target, Call):
            self._products -= {target.func}
        self._expect("=")
        return Define(target, self._body(), visibility)

    # Functions and programs of several lines

    def _word(self) -> str:
        """The name the parser is at, in lower case, or nothing."""
        return self._tok.text.casefold() if self._tok.kind is Kind.NAME else ""

    def _refuse_outside(self, token: Token) -> None:
        """`Local a` on its own line; but `if:=3` is only a variable with an unlucky name."""
        after = self._tokens[self._i + 1]
        if after.kind is not Kind.OP or after.text in {"(", ":", "-", "{", "["}:
            raise TISyntaxError(OUTSIDE_PROGRAM, token.pos)

    def _body(self) -> Expr | Program | Code:
        """What a definition defines: an expression, or `Func…EndFunc` or `Prgm…EndPrgm`,
        which may start on the next line, as the Program Editor sets it out."""
        reads_blocks = self._programs or self._code_read
        while reads_blocks and self._at(":") and self._text[self._tok.pos] == "\n":
            self._advance()
        word = self._word()
        if self._code_read and word in LANGUAGES and (code := self._code(word)) is not None:
            return code
        if not self._programs or word not in self._form.bodies:
            return self._expr(0)
        start = self._advance().pos
        outer, self._places = self._places, []
        body = self._block(f"end{word}")
        places, self._places = tuple(self._places), outer
        end = self._advance()
        return Program(word == "func", body, self._text[start : end.pos + len(end.text)], places)

    def _code(self, language: str) -> Code | None:
        """`Python "…"` or `Python Prgm "…"`; None where the word is only a name."""
        after = self._tokens[self._i + 1]
        program = after.kind is Kind.NAME and after.text.casefold() == "prgm"
        if program:
            after = self._tokens[self._i + 2]
        if after.kind is not Kind.STRING:
            return None
        for _ in range(3 if program else 2):
            self._advance()
        return Code(language, not program, unquoted(after.text))

    def _loop_block(self, *ends: str) -> tuple[Step, ...]:
        """A block that ClassPad Basic's `Break` leaves."""
        self._loops += 1
        body = self._block(*ends)
        self._loops -= 1
        return body

    def _block(self, *ends: str) -> tuple[Step, ...]:
        """The statements up to one of the words in `ends`, which is left to be read."""
        self._blocks += 1
        self._deepen(_NESTING_COST)
        found: list[Step] = []
        while True:
            while self._accept(":"):
                pass
            if self._word() in ends:
                break
            if self._tok.kind is Kind.EOF or self._word() in self._stops:
                hint = f"{self._stops[ends[-1]]} is missing"
                raise TISyntaxError(SYNTAX, self._tok.pos, hint=hint)
            found.append(self._program_statement())
            if not self._at(":") and self._word() not in self._stops:
                hint = f"{self._stops[ends[-1]]} is missing" if self._tok.kind is Kind.EOF else ""
                raise TISyntaxError(SYNTAX, self._tok.pos, hint=hint or self._where())
        self._depth -= _NESTING_COST
        self._blocks -= 1
        return tuple(found)

    def _program_statement(self) -> Step:
        self._places.append(self._tok.pos)
        method = self._form.statements.get(self._word())
        if method is not None:
            return getattr(self, method)()
        if self._form.strict_names and self._unknown_command():
            name = self._advance().text
            return Command(name, self._command_args())
        return self._statement()

    def _unknown_command(self) -> bool:
        """`Prnt 3`: a word with a value after it and no sign between, which is no product
        here. Running it is the error, as on the ClassPad (check 8, CR6)."""
        word, after = self._word(), self._tokens[self._i + 1]
        if len(word) < 2 or word == _DEFINE or self._command_name(word):  # noqa: PLR2004
            return False
        if after.kind is Kind.OP:
            return after.text in ("{", "[") and after.space_before
        joins = {*self._stops, *self._word_operators}
        return after.kind is not Kind.EOF and after.text.casefold() not in joins

    def _then(self) -> Expr:
        """The condition after `ElseIf`, up to `Then`."""
        condition = self._expr(0)
        if self._word() != "then":
            raise TISyntaxError(SYNTAX, self._tok.pos, hint="Then is missing")
        self._advance()
        return condition

    def _if(self) -> If:
        self._advance()
        condition = self._expr(0)
        if self._word() != "then":  # `If x<0:Return 1`: the next statement alone
            while self._accept(":"):
                pass
            if self._tok.kind is Kind.EOF or self._word() in self._stops:
                raise self._syntax_error()
            return If(((condition, (self._program_statement(),)),), short=True)
        self._advance()
        branches = [(condition, self._block("elseif", "else", "endif"))]
        while self._word() == "elseif":
            self._places.append(self._advance().pos)
            condition = self._then()
            branches.append((condition, self._block("elseif", "else", "endif")))
        otherwise = None
        if self._advance().text.casefold() == "else":
            otherwise = self._block("endif")
            self._advance()
        return If(tuple(branches), otherwise)

    def _for(self) -> For:
        self._advance()
        if self._tok.kind is not Kind.NAME:
            raise self._syntax_error()
        values: list[Expr] = [Name(self._advance().text)]
        while self._accept(","):
            values.append(self._expr(0))
        if len(values) not in (3, 4):
            raise TISyntaxError(
                SYNTAX, self._tok.pos, hint="For needs a variable, a start and an end"
            )
        body = self._block("endfor")
        self._advance()
        variable, low, high, *step = values
        assert isinstance(variable, Name)
        return For(variable, low, high, step[0] if step else None, body)

    # ClassPad Basic's blocks (`Syntax.form`), where they are not TI-Basic's

    def _starts_then(self) -> None:
        """`Then`, which starts the next line."""
        apart = self._at(":")
        while self._accept(":"):
            pass
        if self._word() != "then":
            raise TISyntaxError(SYNTAX, self._tok.pos, hint="Then is missing")
        if self._form.lines_apart and not apart:
            raise TISyntaxError(SYNTAX, self._tok.pos, hint="put Then on the next line")
        self._advance()

    def _if_then(self) -> If:
        """`If c:Then:…:ElseIf c:Then:…:Else:…:IfEnd`."""
        branches: list[tuple[Expr, tuple[Step, ...]]] = []
        while True:
            if branches:
                self._places.append(self._tok.pos)
            self._advance()
            condition = self._expr(0)
            self._starts_then()
            branches.append((condition, self._block("elseif", "else", "ifend")))
            if self._word() != "elseif":
                break
        otherwise = None
        if self._advance().text.casefold() == "else":
            otherwise = self._block("ifend")
            self._advance()
        return If(tuple(branches), otherwise)

    def _for_to(self) -> For:
        """`For 1⇒k To 10 Step 2:…:Next`."""
        self._advance()
        low = self._expr(0)
        self._expect("→")
        if self._tok.kind is not Kind.NAME:
            raise self._syntax_error()
        variable = Name(self._advance().text)
        if self._word() != "to":
            raise TISyntaxError(SYNTAX, self._tok.pos, hint="To is missing")
        self._advance()
        high, step = self._expr(0), None
        if self._word() == "step":
            self._advance()
            step = self._expr(0)
        body = self._loop_block("next")
        self._advance()
        return For(variable, low, high, step, body)

    def _while_end(self) -> Repeat:
        self._advance()
        condition = self._expr(0)
        body = self._loop_block("whileend")
        self._advance()
        return Repeat(condition, body)

    def _do(self) -> Repeat:
        """`Do:…:LpWhile c`: the test comes after each pass."""
        self._advance()
        body = self._loop_block("lpwhile")
        self._places.append(self._advance().pos)
        return Repeat(self._expr(0), body, after=True)

    def _switch(self) -> Switch:
        """`Switch n:Case 1:…:Break:Default:…:SwitchEnd`."""
        self._advance()
        subject = self._expr(0)
        while self._accept(":"):
            pass
        if self._word() not in ("case", "default", "switchend"):
            raise TISyntaxError(SYNTAX, self._tok.pos, hint="Case is missing")
        cases: list[tuple[Expr | None, tuple[Step, ...]]] = []
        while (word := self._word()) != "switchend":
            self._places.append(self._advance().pos)
            value = self._expr(0) if word == "case" else None
            cases.append((value, self._loop_block("case", "default", "switchend")))
        self._advance()
        return Switch(subject, tuple(cases))

    def _leaves(self) -> Jump:
        """`Break`, `Skip` and the rest, by the names the shared runner has for them."""
        word = self._word()
        if word not in ("break", "skip"):
            return self._jump()
        if word == "break" and not self._loops:  # refused when saved (check 8, CR27)
            hint = "Break leaves a loop or a Switch, and this is in neither"
            raise TISyntaxError(SYNTAX, self._tok.pos, hint=hint)
        self._advance()
        return Jump({"break": "Exit", "skip": "Cycle"}[word])

    def _while(self) -> Repeat:
        self._advance()
        condition = self._expr(0)
        body = self._block("endwhile")
        self._advance()
        return Repeat(condition, body)

    def _loop(self) -> Repeat:
        self._advance()
        body = self._block("endloop")
        self._advance()
        return Repeat(None, body)

    def _try(self) -> Try:
        self._advance()
        body = self._block("else")
        self._advance()
        handler = self._block("endtry")
        self._advance()
        return Try(body, handler)

    def _return(self) -> Return:
        self._advance()
        alone = self._at(":") or self._tok.kind is Kind.EOF or self._word() in self._stops
        return Return(None if alone else self._expr(0))

    def _jump(self) -> Jump:
        word = self._advance().text.capitalize()
        if word not in ("Goto", "Lbl"):
            return Jump(word)
        if self._tok.kind is not Kind.NAME:
            raise TISyntaxError(SYNTAX, self._tok.pos, hint=f"{word} needs a label's name")
        return Jump(word, self._advance().text)

    def _command(self) -> Command:
        name = self._command_name(self._advance().text.casefold())
        return Command(name, self._command_args())

    def _command_args(self) -> tuple[Expr, ...]:
        args: list[Expr] = []
        ended = self._blocks and self._word() in self._stops
        if self._tok.kind is not Kind.EOF and not self._at(":") and not ended:
            args.append(self._expr(0))
            while self._accept(","):
                args.append(self._expr(0))
        return tuple(args)

    # Expressions

    def _expr(self, minimum: int) -> Expr:
        start = self._depth
        self._deepen(_NESTING_COST)
        left = self._prefix()
        while (extended := self._extend(left, minimum)) is not None:
            left = extended
            self._deepen(1)
        self._depth = start
        return left

    def _deepen(self, cost: int) -> None:
        self._depth += cost
        if self._depth > MAX_DEPTH:
            raise TISyntaxError(SYNTAX, self._tok.pos, "Expression is too complex")

    def _prefix(self) -> Expr:
        token = self._tok
        if token.kind is Kind.OP and token.text in UNARY_OPERAND_PREC:
            self._advance()
            return Unary(token.text, self._expr(UNARY_OPERAND_PREC[token.text]))
        return self._primary()

    def _extend(self, left: Expr, minimum: int) -> Expr | None:
        """Absorb one more operator into `left`, or return None if `left` is complete."""
        if self._starts_next_element(self._tok):
            return None
        if self._at_operator():
            return self._operator(left, minimum)
        return self._implicit_product(left, minimum)

    def _at_operator(self) -> bool:
        token = self._tok
        if token.kind is not Kind.OP:
            return False
        if token.text == "[":  # after a number, `[` starts a factor: `2[1,2]`
            if self._next_row():
                return False
            return self._tokens[self._i - 1].kind is not Kind.NUMBER
        return token.text in _OPERATORS

    def _operator(self, left: Expr, minimum: int) -> Expr | None:
        op = self._tok.text
        if op in POSTFIX_OPS:
            self._advance()
            name = _primed_name(left) if op == "'" else ""
            if name and self._accept("("):
                return self._primed_call(left, name + op)
            return Postfix(op, left)
        if op == "[":
            return self._index(left)
        if _infix_prec(op) < minimum or (op == "∠" and self._polar):
            return None
        if op == "▶":
            return self._convert(left)
        return self._compare(left) if op in COMPARE_OPS else self._binary(left)

    def _primed_call(self, left: Expr, name: str) -> Expr:
        """`y'(0)`, deSolve's second condition. But `y'(x+1)^2` is y' times (x+1)^2: the power
        is the bracket's."""
        items = self._items(")", MISSING_CLOSE_PAREN)
        if len(items) != 1 or not self._binds_tightly():
            return Call(name, items)
        factor = items[0]
        while (extended := self._extend(factor, Prec.MUL + 1)) is not None:
            factor = extended
        return Binary("*", Postfix("'", left), factor)

    def _binds_tightly(self) -> bool:
        """Whether a power or a postfix operator follows, which goes with what is just before."""
        if self._tok.kind is not Kind.OP or self._starts_next_element(self._tok):
            return False
        op = self._tok.text
        return op in POSTFIX_OPS or op in {"^", ".^"}

    def _binary(self, left: Expr) -> Binary:
        op = self._advance().text
        prec = BINARY_PREC[op]
        right = self._expr(prec if op in RIGHT_ASSOCIATIVE else prec + 1)
        if op == "|" and self._listed_conditions and isinstance(right, ListLit):
            right = _all_of(right) or right
        return Binary(op, left, right)

    def _compare(self, first: Expr) -> Compare:
        rest: list[tuple[str, Expr]] = []
        while self._tok.kind is Kind.OP and self._tok.text in COMPARE_OPS:
            op = self._advance().text
            rest.append((op, self._expr(Prec.COMPARE + 1)))
        return Compare(first, tuple(rest))

    def _convert(self, value: Expr) -> Convert:
        self._advance()
        if self._tok.kind is not Kind.NAME:
            raise self._syntax_error()
        unit = self._units and self._tok.text.startswith("_")
        if unit:
            target = self._expr(Prec.MUL)  # `▶_km/_hr`
        else:
            name = self._advance().text
            target = Name(name)
        if not unit and self._accept("("):
            target = Call(name, self._items(")", MISSING_CLOSE_PAREN))
        # A conversion ends the entry: `2+3▶Rad+4` is a syntax error (emulator check 6, A9).
        token = self._tok
        if token.kind is Kind.OP and token.text in BINARY_PREC.keys() | COMPARE_OPS:
            raise self._syntax_error()
        return Convert(value, target)

    def _index(self, base: Expr) -> Index:
        self._advance()
        subscripts = self._items("]", MISSING_CLOSE_BRACKET)
        if not subscripts:
            raise self._syntax_error()
        return Index(base, subscripts)

    def _implicit_product(self, left: Expr, minimum: int) -> Expr | None:
        if self._units and self._tok.kind is Kind.NAME and self._tok.text.startswith("_"):
            # `1_km/2_hr` divides by two hours, where the device divides by 2 and multiplies by
            # the hour (Simon, 2026-12-27; emulator run 14, CE1)
            if minimum > Prec.UNIT:
                return None
            return Binary("*", left, self._expr(Prec.UNIT + 1), quantity=True)
        if minimum > Prec.MUL or not self._starts_factor(self._tok):
            return None
        if self._at("[") and self._next_row():  # `[1,2][3,4]` inside a matrix: two rows
            return None
        return Binary("*", left, self._expr(Prec.MUL + 1))

    def _starts_factor(self, token: Token) -> bool:
        if token.kind is Kind.NUMBER:  # `x 3`, `(x)3` and, with a space, `2 3` are products
            return self._tokens[self._i - 1].kind is not Kind.NUMBER or token.space_before
        if self._blocks and token.kind is Kind.NAME and token.text.casefold() in self._stops:
            return False
        if token.kind in (Kind.DMS, Kind.NAME):
            return True
        return token.kind is Kind.OP and token.text in _PRIMARY_OPENERS

    def _starts_next_element(self, token: Token) -> bool:
        """True at a space-separated element, as in the display form `[√(2) ∠π/4 1]`."""
        if not (self._in_row and token.space_before):
            return False
        return token.kind in (Kind.NUMBER, Kind.DMS, Kind.STRING, Kind.NAME) or (
            token.kind is Kind.OP and (token.text in _PRIMARY_OPENERS or token.text == "∠")
        )

    def _primary(self) -> Expr:
        token = self._tok
        if token.kind is Kind.OP and token.text in _PRIMARY_OPENERS:
            self._advance()
            return self._bracketed(token.text)
        if token.kind not in _LITERALS:
            raise self._syntax_error()
        self._advance()
        if token.kind is Kind.STRING:
            return String(token.text, self._string_escapes)
        return self._name(token) if token.kind is Kind.NAME else _LITERALS[token.kind](token.text)

    def _name(self, token: Token) -> Expr:
        word = token.text.casefold()
        if self._command_name(word) or word == _DEFINE:
            raise TISyntaxError(SYNTAX, token.pos)
        call_allowed = not (self._in_row and self._tok.space_before)
        if call_allowed and not self._multiplies(token) and self._accept("("):
            outer, self._calling = self._calling, word
            items = self._items(")", MISSING_CLOSE_PAREN, gaps=True)
            self._calling = outer
            return Call(token.text, items)
        if token.text == "√" and self._prefix_roots:
            # `√3`, `√2/2`: the root takes the next operand, its powers included (`√x^2`)
            return Call("√", (self._expr(BINARY_PREC["^"]),))
        if token.text in _NEEDS_PARENS:
            raise TISyntaxError(MISSING_OPEN_PAREN, self._tok.pos)
        return Name(token.text)

    def _next_row(self) -> bool:
        """Inside a matrix, whether a `[` straight after `]` starts the next row: the ClassPad's
        `[[1,2][3,4]]`, where the Nspire would read an index."""
        return (
            self._adjacent_rows
            and self._matrices > 0
            and self._tokens[self._i - 1].kind is Kind.OP
            and self._tokens[self._i - 1].text == "]"
        )

    def _bracketed(self, opener: str) -> Expr:
        if opener == "#":
            self._deepen(_NESTING_COST)
            operand = self._primary()
            self._depth -= _NESTING_COST
            return Unary("#", operand)
        if opener == "{":
            return ListLit(self._items("}", MISSING_CLOSE_BRACE))
        if opener == "[":
            return self._matrix()
        in_row, self._in_row = self._in_row, False
        polar, self._polar = self._polar, True
        expr = self._expr(0)
        if self._accept("∠"):  # `(2∠π/4+1)`: all that follows is the angle (check 6)
            expr = Binary("∠", expr, self._expr(0))
        if isinstance(expr, Binary) and expr.quantity:  # `1_km/(2_hr)` says it for itself
            expr = replace(expr, quantity=False)
        self._polar = polar
        self._expect(")", MISSING_CLOSE_PAREN)
        self._in_row = in_row
        return expr

    def _items(self, closer: str, code: int, *, gaps: bool = False) -> tuple[Expr, ...]:
        """Parse comma-separated expressions up to `closer`, which may come straight away. With
        `gaps` (a call's arguments), a left-out argument is the empty element `_`, as in
        `amortTbl(3,12,5,5000,,0)`."""
        in_row, self._in_row = self._in_row, False
        polar, self._polar = self._polar, False

        def item() -> Expr:
            if gaps and self._at(","):
                return Name("_")
            return self._expr(0)

        items: list[Expr] = []
        if not self._at(closer):
            items.append(item())
            while self._accept(","):
                items.append(item())
        self._expect(closer, code)
        self._in_row, self._polar = in_row, polar
        return tuple(items)

    def _matrix(self) -> Matrix:
        in_row, self._in_row = self._in_row, self._display
        polar, self._polar = self._polar, False
        self._matrices += 1
        rows: list[tuple[Expr, ...]] = []
        row: list[Expr] = [self._expr(0)]
        while not self._accept("]"):
            if self._accept(";"):
                rows.append(tuple(row))
                row = [self._expr(0)]
                continue
            next_row = self._at("[") and self._next_row()
            if not next_row and not self._accept(",") and not self._starts_next_element(self._tok):
                raise TISyntaxError(MISSING_CLOSE_BRACKET, self._tok.pos)
            row.append(self._expr(0))
        rows.append(tuple(row))
        self._in_row, self._polar = in_row, polar
        self._matrices -= 1
        return _flatten_nested(Matrix(tuple(rows)))


def _primed_name(node: Expr) -> str:
    """`y'` for y', `y` for y; nothing for anything but a name and its primes."""
    primes = ""
    while isinstance(node, Postfix) and node.op == "'":
        node, primes = node.operand, primes + "'"
    return node.text + primes if isinstance(node, Name) else ""


def _flatten_nested(matrix: Matrix) -> Matrix:
    """Turn the nested spelling `[[1,2],[3,4]]` into `[1,2;3,4]`."""
    if len(matrix.rows) != 1:
        return matrix
    inner: list[tuple[Expr, ...]] = []
    for element in matrix.rows[0]:
        if not isinstance(element, Matrix) or len(element.rows) != 1:
            return matrix
        inner.append(element.rows[0])
    return Matrix(tuple(inner))


def parse(text: str, syntax: Syntax | None = None, functions: Collection[str] = ()) -> Line:
    """Parse one entry line in `syntax` (the Nspire's unless named). Raises TISyntaxError if it
    cannot be read. `functions` are the stored ones among the syntax's `product_letters`."""
    if syntax is not None and syntax.closes_brackets:
        text = _closed(text, syntax)
    return _Parser(text, syntax=syntax, functions=functions).line()


def _closed(text: str, syntax: Syntax) -> str:
    """`text` with the round brackets it leaves open closed at the end: `(2` is `(2)`."""
    try:
        tokens = tokenize(text, syntax)
    except TISyntaxError:
        return text  # the parser reports it
    depth = 0
    for token in tokens:
        if token.kind is Kind.OP and token.text in "()":
            depth += 1 if token.text == "(" else -1
    return text + ")" * depth if depth > 0 else text


def parse_expression(text: str, syntax: Syntax | None = None) -> Expr:
    """Parse text that must be a single expression, such as a displayed result."""
    return _Parser(text, display=True, syntax=syntax).only_expression()


def _all_of(items: ListLit) -> Expr | None:
    """`{a=2,b=5}` after `|` as `a=2 and b=5`, where every item is a condition."""
    if not items.items or not all(isinstance(item, Compare) for item in items.items):
        return None
    joined = items.items[0]
    for item in items.items[1:]:
        joined = Binary("and", joined, item)
    return joined
