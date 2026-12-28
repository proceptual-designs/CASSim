# Requirements traced here: FR-TUT-003, FR-TUT-004, FR-TUT-005
"""The Nspire's lessons run on the engine from start to end, and its gate (SDD-17 section 10)."""

from __future__ import annotations

import pytest

from cassim.device import lessons as L
from cassim.device.keys import Binding
from cassim.device.lessons import Fill, Key, Menu, Mode, Tap, Type
from cassim.devices.nspire import lessons as N
from cassim.devices.nspire.keymap import HANDHELD
from cassim.devices.nspire.ui.state import AppState


def opened(lesson: L.Lesson, mode: Mode = Mode.GUIDE) -> tuple[AppState, N.LessonRun]:
    state = AppState()
    state.replace_document(N.start_document(state, lesson.start))
    run = N.LessonRun(state, lesson, mode)
    state.gate = run
    return state, run


def resolves(act: L.Act, state: AppState) -> None:
    """The act names what the device has, as it is at that moment: a key on the keypad, a
    menu item that can be chosen (with its numbers), a box of the open dialog."""
    match act:
        case Menu(path):
            assert N.menu_numbers(state, path)
            assert N.bindings(act, state)
        case Fill(field):
            assert state.form is not None
            assert state.form.field(field)
        case Tap(target) if target in N.PAGE_TAPS:
            assert N.bindings(act, state)  # the page has a slider, or a trace, to step
        case Tap(target):
            assert state.form is not None
            assert target == "OK"
        case _:
            assert N.bindings(act, state)


@pytest.mark.parametrize("lesson", N.LESSONS, ids=lambda lesson: lesson.id)
def test_every_lessons_route_runs_and_gives_what_it_says(lesson: L.Lesson) -> None:
    """The lessons are true: each act names something the device has, each step finishes on
    its route, and each stated screen is the engine's own answer."""
    state, run = opened(lesson)
    for number, step in enumerate(lesson.steps):
        assert run.session.step == number, step.say
        for act in step.do:
            if not isinstance(act, Menu):  # a menu's items are looked up once it is open
                resolves(act, state)
            run.perform(act)
        if isinstance(step.done, L.Result):
            assert run.same_value(run.result() or "", step.expect), step.say
    assert run.session.finished
    assert run.session.waiting is L.Waiting.FINISHED


@pytest.mark.parametrize("lesson", N.LESSONS, ids=lambda lesson: lesson.id)
def test_every_menu_path_resolves_where_the_route_uses_it(lesson: L.Lesson) -> None:
    state, run = opened(lesson, Mode.TEST)
    for act in L.route(lesson):
        resolves(act, state)
        run.perform(act)


@pytest.mark.parametrize("lesson", N.LESSONS, ids=lambda lesson: lesson.id)
def test_every_challenge_can_be_passed_and_is_not_passed_at_the_start(lesson: L.Lesson) -> None:
    _, run = opened(lesson, Mode.TEST)
    assert not run.session.check()  # not passed by doing nothing
    for act in lesson.challenge.answer:
        run.perform(act)
    assert run.session.check()


def test_lessons_are_short_and_tagged() -> None:
    """SDD-17 section 12: three to seven steps, at most about four results, and a course."""
    ids = [lesson.id for lesson in N.LESSONS]
    assert len(ids) == len(set(ids))
    for lesson in N.LESSONS:
        assert 3 <= len(lesson.steps) <= 7, lesson.id
        assert sum(isinstance(step.done, L.Result) for step in lesson.steps) <= 4, lesson.id
        assert lesson.course
        assert set(lesson.course) <= {"methods", "specialist", "general"}


def test_another_key_does_not_run_and_the_wanted_one_does() -> None:
    state, run = opened(N.SOLVE_FROM_THE_MENU)
    state.run(HANDHELD["enter"])
    assert run.session.hint == "Press [menu]."
    assert state.menu is None
    state.run(HANDHELD["menu"])
    assert state.menu is not None
    assert run.session.next_act == Menu(("Algebra", "Solve"))
    assert N.menu_numbers(state, ("Algebra", "Solve")) == ["3", "1"]


def test_another_key_that_does_the_same_is_the_steps_key() -> None:
    """ctrl+K twice and ctrl then tab both go to the next pane of a split page."""
    for key, ctrl in (("k", True), ("tab", False)):
        lesson = next(item for item in N.LESSONS if item.id == "two-applications-on-a-page")
        state, run = opened(lesson)
        for act in lesson.steps[0].do:
            run.perform(act)
        if ctrl:
            state.key_event(key, ctrl=True)  # marks the application in use
            state.key_event(key, ctrl=True)
        else:
            state.press_keypad("ctrl")
            state.press_keypad(key)
        assert run.session.step == 2


def test_the_menu_is_free_to_move_in_but_only_the_steps_item_runs() -> None:
    state, run = opened(N.SOLVE_FROM_THE_MENU)
    state.run(HANDHELD["menu"])
    state.run(HANDHELD["down"])  # moving in the menu is harmless
    assert state.menu is not None
    for key in ("4", "1"):  # Calculus, Derivative: not the step's item
        state.press_keypad(key)
    assert state.menu is None
    assert run.entry() == ""  # it did not run
    assert run.session.hint == "Choose Algebra ▸ Solve from the menu."
    assert run.session.next_act == Menu(("Algebra", "Solve"))  # the menu may be opened again
    for key in ("menu", "3", "1"):
        state.press_keypad(key)
    assert run.entry() == "solve()"
    assert run.session.step == 2
    assert run.session.target() == L.Target(Type("solve(x+5=2,x)"), "x")


def test_typing_is_free_key_by_key() -> None:
    state, run = opened(N.FIRST_CALCULATION)
    for key in ("1", "div", "3", "+", "1", "div", "6"):
        state.press_keypad(key)
    assert run.session.step == 1
    state.run(HANDHELD["enter"])
    assert run.session.step == 2


def test_a_power_typed_key_by_key_stays_on_the_route() -> None:
    """The line writes a power as `x^(2)`: its brackets are the template's, so the lesson
    reads past them, and asks for ▶ while the cursor is still up in the exponent."""
    state, run = opened(N.SOLVE_AN_EQUATION)
    for key in ("menu", "3", "1", "x", "pow", "2"):
        state.press_keypad(key)
    assert run.entry() == "solve(x^(2))"
    assert run.typed_so_far(run.entry(), "solve(x^2-x-6=0,x)", run.after_cursor()) == 9
    assert run.nested()
    state.press_keypad("right")
    assert not run.nested()
    for key in ("minus", "x", "minus", "6", "=", "0", ",", "x", ")"):
        state.press_keypad(key)
    assert run.session.step == 2  # the typed ) stepped over the pasted one


def test_the_doc_menu_is_found_by_its_labels() -> None:
    state, run = opened(N.SET_UP)
    run.perform(Type("1/3"))
    state.run(HANDHELD["enter"])
    assert N.menu_key(state, ("Settings & status", "Document settings…")) == "doc"
    state.run(HANDHELD["menu"])  # not this step's key
    assert run.session.hint == "Press [doc]."
    for key in ("doc", "7", "2"):
        state.press_keypad(key)
    assert state.form is not None
    assert state.form.title == "Document settings"
    assert run.session.step == 2


def test_a_dialog_with_the_wrong_value_stays_open_with_a_hint() -> None:
    """SDD-17 section 6.1 for a dialog: OK goes ahead only with the step's values; a box the
    step does not name keeps the dialog's own value."""
    state, run = opened(N.DISTRIBUTIONS)
    run.perform(Key("menu"))
    run.perform(Menu(("Probability", "Distributions", "Normal Cdf…")))
    form = state.form
    assert form is not None
    values = {**form.defaults(), "lower": "-1", "upper": "2"}
    assert state.finish_form(values) == ["Put 1 in Upper Bound."]
    assert state.form is form  # still open
    assert run.result() == ""
    values["upper"], values["sigma"] = "1", "2"
    assert state.finish_form(values) == ["Put 1 in σ."]
    values["sigma"] = "1"
    assert state.finish_form(values) == []
    assert state.form is None
    assert run.result() == "0.68268949"
    assert run.session.step == 2


def test_a_dialog_refusal_in_test_me_is_never_made() -> None:
    state, _ = opened(N.DISTRIBUTIONS, Mode.TEST)
    state.run(HANDHELD["menu"])
    state.press_keypad("5")
    state.press_keypad("5")
    state.press_keypad("2")
    assert state.form is not None
    assert state.finish_form({**state.form.defaults(), "upper": "3"}) == []


def test_typing_into_a_template_box_is_judged_box_by_box() -> None:
    """A derivative's boxes are filled one at a time: the lesson reads the box the cursor is
    in, and tab moves on."""
    state, run = opened(N.DIFFERENTIATE)
    for key in ("menu", "4", "1"):
        state.press_keypad(key)
    assert run.session.step == 1
    state.press_keypad("x")
    assert run.entry() == "x"
    assert run.session.next_act == Key("tab")
    state.press_keypad("enter")  # not yet
    assert run.session.hint == "Press [tab]."
    state.press_keypad("tab")
    assert run.entry() == ""
    assert run.session.target() == L.Target(Type("x^3-2x"), "x")


def test_a_graphs_page_lesson_starts_with_its_graphs_drawn() -> None:
    state, run = opened(N.WHERE_GRAPHS_MEET)
    graphs = state.graphs
    assert graphs is not None
    assert [entry.expression for entry in graphs.functions if entry.expression] == ["x^2", "x+2"]
    assert run.holds("graph:f1 & graph:f2")
    assert not run.holds("point=(2,4)")
    with pytest.raises(LookupError):
        run.holds("colour=red")


def test_a_dialog_closed_without_ok_takes_the_lesson_back_to_where_it_opened() -> None:
    state, run = opened(N.DISTRIBUTIONS)
    run.perform(Key("menu"))
    run.perform(Menu(("Probability", "Distributions", "Normal Cdf…")))
    assert run.session.step == 1  # the dialog is open: fill it in
    state.close_form()  # Cancel
    assert run.session.step == 0
    assert run.session.next_act == Key("menu")
    state.run(HANDHELD["menu"])
    assert run.session.next_act == Menu(("Probability", "Distributions", "Normal Cdf…"))


def test_the_turning_point_lesson_starts_with_the_minimum_and_intercepts_in_view() -> None:
    """Simon, 2026-12-05: the standard window cut off the minimum (2, -9). The lesson's start
    window shows it and the intercepts at x = -1 and 5 and y = -5, with room round them."""
    state, _ = opened(N.TURNING_POINT)
    graphs = state.graphs
    assert graphs is not None
    window = graphs.window
    for x, y in ((2, -9), (-1, 0), (5, 0), (0, -5)):
        assert window.x_min < x < window.x_max
        assert window.y_min < y < window.y_max
        assert min(y - window.y_min, window.y_max - y) >= 1  # not on the edge


def test_the_turning_point_bounds_can_be_set_by_clicking_the_graph() -> None:
    """The step says the pointer works too (the two-click picker, decision 0034 item 11): a
    click or tap on the graph either side of the minimum passes the gate and finishes it."""
    lesson = N.TURNING_POINT
    state, run = opened(lesson)
    assert "click or tap the graph" in lesson.steps[1].why
    for act in lesson.steps[0].do:
        run.perform(act)
    assert run.session.step == 1
    graphs = state.graphs
    assert graphs is not None
    width, height = 400.0, 300.0
    graphs.scene(width, height)
    for x in (0.5, 3.5):  # left of the turning point, then right of it
        px, py = graphs.window.to_screen(x, x * x - 4 * x - 5, width, height)
        state.run_action("graphs", f"tap:{px:.17g},{py:.17g}")
        assert run.session.hint == ""  # not refused
    assert run.session.step == 2  # the minimum is marked: the step is done
    assert run.holds("point=(2,-9)")


def _by_id(lesson_id: str) -> L.Lesson:
    return next(lesson for lesson in N.LESSONS if lesson.id == lesson_id)


def test_a_slider_dragged_to_the_value_finishes_the_step() -> None:
    """Dragging the slider's track is free, like typing: the step's check reads the value, so
    the drag finishes the step as the ▶ that Show me taps does (FR-TUT-003)."""
    lesson = _by_id("slider-family")
    state, run = opened(lesson)
    for act in (*lesson.steps[0].do, *lesson.steps[1].do):
        run.perform(act)
    assert run.session.step == 2
    assert run.holds("slider:a=1")
    state.run_action("graphs", "slider_value:a:1.4")  # part way: it snaps back to 1
    assert (run.session.step, run.session.hint) == (2, "")
    state.run_action("graphs", "slider_value:a:2")
    assert run.session.step == 3
    state.run(HANDHELD["enter"])  # another key is still refused
    assert run.session.hint


@pytest.mark.parametrize("mode", [Mode.GUIDE, Mode.SHOW])
def test_the_slider_leaves_a_value_in_a_until_delvar_deletes_it(mode: Mode) -> None:
    """The slider lesson's last steps: a Calculator page added by the doc menu's keys shares
    the Problem's variables, so 2*a+1 is the slider's -1 until DelVar a (FR-FX-TUT-003)."""
    lesson = _by_id("slider-family")
    state, run = opened(lesson, mode)
    for step in lesson.steps[:4]:
        for act in step.do:
            run.perform(act)
    assert run.session.step == 4
    for key in ("doc", "4", "3"):  # Insert, Calculator by the menu's numbers
        state.press_keypad(key)
    assert run.holds("page=calculator")
    assert run.session.step == 5
    for act in lesson.steps[5].do:
        run.perform(act)
    assert run.result() == "-1"
    for act in lesson.steps[6].do:
        run.perform(act)
    assert run.result() == "2*a+1"
    assert run.session.finished


def test_a_list_menu_opened_from_a_menu_is_walked_by_its_numbers() -> None:
    """Add X variable opens a second menu, the Problem's lists: the lesson's path goes on in it,
    the keys choose it as on the device, and another list does not run."""
    lesson = _by_id("box-plot-and-histogram")
    state, run = opened(lesson)
    state.press_keypad("ctrl")
    state.press_keypad("right")
    assert run.session.step == 1
    path = ("Plot properties", "Add X variable", "time")
    state.prepare()
    assert N.menu_numbers(state, path) == ["2", "5", "2"]
    for key in ("menu", "2", "5", "up", "enter"):  # (none), not time
        state.press_keypad(key)
    assert run.session.step == 1
    assert run.session.hint == "Choose Plot properties ▸ Add X variable ▸ time from the menu."
    for key in ("menu", "2", "5", "enter"):  # the list menu opens on the first list
        state.press_keypad(key)
    assert run.session.step == 2
    assert run.holds("plot:x=time & plot:type=Dot Plot")


def test_a_lesson_starts_with_its_lists_in_the_spreadsheet() -> None:
    lesson = _by_id("linear-regression")
    state, run = opened(lesson)
    sheet = state.sheet
    assert sheet is not None
    assert [name for name, _, _ in sheet.columns[:3]] == ["hours", "score", None]
    state.prepare()
    assert run.holds("page=spreadsheet & cell:A1=1. & cell:B6=77.")
    assert not run.holds("page=calculator")
    assert not run.holds("cell:A1=2.")
    assert not run.holds("plot:x=hours")  # not a Data & Statistics page


def test_the_checker_knows_the_new_checks_and_lists() -> None:
    """Decision 0050: a tutorial file's checks and start lists are read against Noether."""
    check, data = N.VOCABULARY.check, N.VOCABULARY.data
    assert data is not None
    for good in ("cell:D3=4.84", "page=statistics", "plot:type=Box Plot", "slider:a=-1"):
        assert check(good) == "", good
    assert "cell such as D3" in check("cell:3D=1")
    assert "there is no check" in check("plot:colour=red")
    assert data((("hours", "{1,2}"), ("score", "{3,4}"))) == ""
    assert "plain name" in data((("f1", "{1,2}"),))
    assert "f1, f2" in data((("f2", "x^2"),))


def _played(lesson: L.Lesson, steps: int) -> tuple[AppState, N.LessonRun]:
    """The lesson opened in Guide me and its first `steps` steps done by Show me's route."""
    state, run = opened(lesson)
    for act in L.route(lesson, steps):
        run.perform(act)
    assert run.session.step == steps
    return state, run


def test_a_product_typed_without_its_times_sign_stays_on_the_route() -> None:
    """FR-TUT-002 (Pixel 6, 2026-12-17): Modulus, conjugate and reciprocal says "type 1-2ⅈ",
    but its route has `1-2*ⅈ`, and ⅈ typed straight after 2 was refused ("try del")."""
    lesson = _by_id("complex-arithmetic")
    for typed in ("z:=1-2ⅈ", "z:=1-2*ⅈ"):
        state, run = opened(lesson)
        for char in typed:
            state.run(Binding("insert", char))
            assert run.session.target() != L.Target(Key("backspace")), (typed, char)
        assert run.session.hint == ""
        state.run(HANDHELD["enter"])
        assert run.session.step == 1, typed


def test_a_times_sign_the_route_leaves_out_may_be_typed() -> None:
    """FR-TUT-002: `2*ⅈ` typed for a route's `2ⅈ` reads along it, and `2*3` does not."""
    assert N.read_along("(1-2*", "(1-2ⅈ)^2") == 4
    assert N.read_along("(1-2*ⅈ)^2", "(1-2ⅈ)^2") == 8
    assert N.read_along("(1-2*3", "(1-2ⅈ)^2") is None
    assert N.read_along("z:=1-23", "z:=1-2*ⅈ") is None


def test_a_times_sign_after_a_name_ending_in_a_digit_is_not_left_out() -> None:
    """FR-TUT-002: `f1*(6)` is f1 times 6, not the call `f1(6)`, so neither reads as the other;
    a number's `×` still may be left out (`2*(3)`, `1.5*π`, `(2)*ⅈ`)."""
    assert N.without_implied("f1*(6)") == "f1*(6)"
    assert N.without_implied("a2*π") == "a2*π"
    assert N.without_implied("x_1*ⅈ") == "x_1*ⅈ"
    assert N.without_implied("2*(3)") == "2(3)"
    assert N.without_implied("1-1.5*π") == "1-1.5π"
    assert N.without_implied("(2)*ⅈ") == "(2)ⅈ"
    assert N.without_implied("2*3") == "2*3"
    assert N.read_along("f1*", "f1(6)") is None
    assert N.read_along("2(", "2*(6)") == 3
    run = N.LessonRun.__new__(N.LessonRun)
    assert not run.same_entry("f1*(6)", "f1(6)")
    assert run.same_entry("1-2ⅈ", "1-2*ⅈ")


def test_a_closing_bracket_typed_over_the_lines_own_is_let_through() -> None:
    """FR-TUT-002 (Pixel 6, 2026-12-17): in Fit a line to two lists, `)` typed after `f1(6`
    over the bracket the line already had was refused ("Not that key: try enter")."""
    lesson = _by_id("linear-regression")
    step = next(n for n, step in enumerate(lesson.steps) if step.do[0] == Type("f1(6)"))
    state, run = _played(lesson, step)
    for key in ("f", "1", "(", "6"):
        state.press_keypad(key)
    assert run.entry() == "f1(6)"
    state.press_keypad(")")
    assert run.session.hint == ""
    assert run.entry() == "f1(6)"
    state.run(HANDHELD["enter"])
    assert run.session.step > step


def test_guide_me_points_past_a_times_sign_that_may_be_left_out() -> None:
    """FR-TUT-002 (Pixel 6, 2026-12-17): after `1−2` the tab's Next showed `*`, though the words
    say "type 1-2ⅈ" and ⅈ is taken without it: Next is ⅈ's key, as after `1−2×`."""
    lesson = _by_id("complex-arithmetic")
    state, run = opened(lesson)
    for char in "z:=1-2*":
        state.run(Binding("insert", char))
    after_times = run.press()
    assert after_times is not None
    state, run = opened(lesson)
    for char in "z:=1-2":
        state.run(Binding("insert", char))
    assert run.press() == after_times
    assert "×" not in (after_times.label or "")
    assert "*" not in (after_times.label or "")


def test_a_page_of_code_is_typed_in_any_order_and_judged_whole() -> None:
    """SDD-17: a Program Editor page has a text box, whose keys never reach the gate one by one."""
    lesson = _by_id("function-in-python")
    state, run = _played(lesson, 2)
    assert state.document.current.kind == "program"
    assert run.session.target() is not None
    state.run(Binding("box_text", "def turning(f, x):\n    return 0"))
    assert run.session.step == 2
    typed = "def turning(f,x):\n    return solve(derivative(f, x)==0, x)\n"
    state.run(Binding("box_text", typed))
    assert run.session.step == 3
    assert not run.holds("program=turning")
    state.run(Binding("box_caret", "3:3"))  # looking round the page is free
    state.run(Binding("program", "store"))
    assert run.session.step == 4


@pytest.mark.parametrize(
    ("code", "step"),
    [
        ("def f(|):\n    return ", "x"),
        ("def f(x|):\n    return ", "down"),  # over what is there already
        ("def f(x|):\n    ret", "down"),
        ("def f(x|):", "right"),
        ("def f(x):\n    return |", "="),
        ("def f(x):\n    return ==  |", "x"),  # spaces do not count inside a line
        ("def f():\n    return |", "left"),  # back to what was left out
        ("def f(y|):\n    return ", "del"),
        ("def f(x):\n  |", " "),  # but they do at its start
        ("def f(x):\n    return == x|)", "right"),
    ],
)
def test_the_next_key_for_a_page_of_code_is_found_from_its_cursor(code: str, step: str) -> None:
    """FR-TUT-003"""
    wanted = "def f(x):\n    return == x"
    before, _, after = code.partition("|")
    found = N.code_step(before + after, len(before), wanted)
    assert (found if isinstance(found, str) else wanted[found]) == step
