"""The ClassPad's Financial application and its Action ▸ Financial commands (UG ch. 11).

The figures are worked by hand from the guide's formulas (section 11-3) and standard loan
tables; none is from the emulator yet (the evidence repo's ClassPad check list has rows).
FR-FIN-001 is the Nspire's Finance Solver: these are the ClassPad's equivalent.
"""

from __future__ import annotations

import asyncio
import datetime
import json
from typing import Any

import flet as ft
import pytest
from tests.devices.classpad.test_classpad_main import started

from cassim.core.session import Session
from cassim.devices.classpad import document
from cassim.devices.classpad import financial as model
from cassim.devices.classpad.dialect import CLASSPAD
from cassim.devices.classpad.menus import READY
from cassim.devices.classpad.ui.app import APP_LABELS, FIN_APP, ClassPadApp

LOAN_PMT = -386.65603058855714  # $20000 over 5 years at 6% a year, monthly


def page(kind: str) -> model.Page:
    found = model.Page(kind)
    found.clear()
    return found


# ---- the formulas -------------------------------------------------------------------------------


def test_simple_interest_and_its_future_value() -> None:
    """FR-FIN-001: SI = -(Days/365 × PV × I%); SFV = -(PV + SI')."""
    values: dict[str, model.Value] = {"Days": 730.0, "I%": 5.0, "PV": -3000.0}
    assert model.solve(page(model.SIMPLE), "SI", values) == pytest.approx(300)
    assert model.solve(page(model.SIMPLE), "SFV", values) == pytest.approx(3300)
    days_360 = page(model.SIMPLE)
    days_360.settings[model.DAYS] = "360"
    assert model.solve(days_360, "SI", values) == pytest.approx(304.1666667)


def test_compound_interest_solves_each_of_its_five_boxes() -> None:
    """FR-FIN-001: a monthly loan; each box worked out from the other four gives it back."""
    known: dict[str, model.Value] = {
        "N": 60.0,
        "I%": 6.0,
        "PV": 20000.0,
        "PMT": LOAN_PMT,
        "FV": 0.0,
        "P/Y": 12.0,
        "C/Y": 12.0,
    }
    for name in ("N", "I%", "PV", "PMT", "FV"):
        answer = model.solve(page(model.COMPOUND), name, known)
        assert answer == pytest.approx(known[name], abs=1e-6), name


def test_payments_at_the_beginning_of_each_period_are_smaller() -> None:
    begin = page(model.COMPOUND)
    begin.settings[model.PAYMENT] = "Begin"
    known: dict[str, model.Value] = {
        "N": 60.0, "I%": 6.0, "PV": 20000.0, "FV": 0.0, "P/Y": 12.0, "C/Y": 12.0
    }  # fmt: skip
    assert model.solve(begin, "PMT", known) == pytest.approx(LOAN_PMT / 1.005)


def test_cash_flow_npv_irr_payback_and_nfv() -> None:
    values: dict[str, model.Value] = {"I%": 5.0, "Cash": [-1000.0, 500.0, 600.0]}
    cash = page(model.CASH)
    assert model.solve(cash, "NPV", values) == pytest.approx(-1000 + 500 / 1.05 + 600 / 1.05**2)
    assert model.solve(cash, "NFV", values) == pytest.approx(22.5)
    assert model.solve(cash, "IRR", values) == pytest.approx(6.394102980)
    assert model.solve(cash, "PBP", values) == pytest.approx(1.9625)
    with pytest.raises(model.FinanceError, match=model.BOX_ERROR):  # never paid back at 10%
        model.solve(cash, "PBP", values | {"I%": 10.0})


def test_amortization_of_the_first_year_of_a_loan() -> None:
    values: dict[str, model.Value] = {
        "PM1": 1.0,
        "PM2": 12.0,
        "I%": 6.0,
        "PV": 20000.0,
        "PMT": LOAN_PMT,
        "P/Y": 12.0,
        "C/Y": 12.0,
    }
    loan = page(model.AMORTIZATION)
    assert model.solve(loan, "INT", values) == pytest.approx(-100)  # 0.5% of 20000
    assert model.solve(loan, "PRN", values) == pytest.approx(LOAN_PMT + 100)
    assert model.solve(loan, "BAL", values) == pytest.approx(16463.93666, abs=1e-4)
    total = model.solve(loan, "ΣINT", values) + model.solve(loan, "ΣPRN", values)  # ty: ignore[unsupported-operator]
    assert total == pytest.approx(12 * LOAN_PMT)
    assert model.solve(loan, "ΣPRN", values) == pytest.approx(16463.93666 - 20000, abs=1e-4)


def test_interest_conversion_both_ways() -> None:
    conversion = page(model.CONVERSION)
    assert model.solve(conversion, "EFF", {"N": 4.0, "APR": 12.0}) == pytest.approx(12.550881)
    assert model.solve(conversion, "APR", {"N": 4.0, "EFF": 12.550881}) == pytest.approx(12)


def test_cost_sell_and_margin() -> None:
    cost = page(model.COST)
    assert model.solve(cost, "Sell", {"Cost": 60.0, "Margin": 40.0}) == pytest.approx(100)
    assert model.solve(cost, "Cost", {"Sell": 100.0, "Margin": 40.0}) == pytest.approx(60)
    assert model.solve(cost, "Margin", {"Cost": 60.0, "Sell": 100.0}) == pytest.approx(40)
    with pytest.raises(model.FinanceError, match=model.UNDEFINED):
        model.solve(cost, "Sell", {"Cost": 60.0, "Margin": 100.0})


def test_day_count_and_a_date_from_a_count() -> None:
    days = page(model.DAY_COUNT)
    first, second = datetime.date(2026, 1, 1), datetime.date(2026, 12, 25)
    assert model.solve(days, "Days", {"d1": first, "d2": second}) == 358
    assert model.solve(days, "d2", {"d1": first, "Days": 358.0}) == second
    assert model.solve(days, "d1", {"d2": second, "Days": 358.0}) == first
    days.settings[model.DAYS] = "360"  # 30-day months
    assert model.solve(days, "Days", {"d1": first, "d2": second}) == 354


def test_dates_are_typed_in_the_date_format() -> None:
    assert model.parse_date("12/25/2026", "MM/DD/YYYY") == datetime.date(2026, 12, 25)
    assert model.parse_date("25/12/2026", "DD/MM/YYYY") == datetime.date(2026, 12, 25)
    assert model.show_date(datetime.date(2026, 1, 2), "YYYY/MM/DD") == "2026/01/02"
    for wrong in ("13/01/2026", "1/1/1800", "1/1"):
        with pytest.raises(model.FinanceError):
            model.parse_date(wrong, "MM/DD/YYYY")


def test_depreciation_by_each_method() -> None:
    values: dict[str, model.Value] = {
        "N": 5.0, "I%": 25.0, "PV": 10000.0, "FV": 0.0, "j": 2.0, "YR1": 12.0
    }  # fmt: skip
    asset = page(model.DEPRECIATION)
    assert model.solve(asset, "SL", values) == pytest.approx(2000)
    assert model.solve(asset, "RDV", values) == pytest.approx(6000)  # after the SL just done
    assert model.solve(asset, "SYD", values) == pytest.approx(10000 * 4 / 15)
    assert model.solve(asset, "FP", values) == pytest.approx(7500 * 0.25)
    assert model.solve(asset, "RDV", values) == pytest.approx(10000 - 2500 - 1875)
    assert model.solve(asset, "DB", values) == pytest.approx(9500 * 0.05)  # 25%/N each year
    part_year = values | {"YR1": 6.0, "j": 1.0}
    assert model.solve(asset, "SL", part_year) == pytest.approx(1000)


def test_break_even_by_amount_and_by_ratio() -> None:
    values: dict[str, model.Value] = {"PRC": 50.0, "VCU": 30.0, "FC": 2000.0, "PRF": 1000.0}
    even = page(model.BREAK_EVEN)
    assert model.solve(even, "QBE", values) == pytest.approx(150)
    assert model.solve(even, "SBE", values) == pytest.approx(7500)
    even.settings[model.PROFIT] = "Ratio"
    assert model.solve(even, "QBE", values | {"PRF": 10.0}) == pytest.approx(2000 / 15)


def test_the_calc_2_ratios() -> None:
    assert model.solve(page(model.SAFETY), "MOS", {"SAL": 10000.0, "SBE": 7500.0}) == 0.25
    sales: dict[str, model.Value] = {"SAL": 10000.0, "VC": 6000.0, "FC": 2000.0, "INT": 1000.0}
    assert model.solve(page(model.OPERATING), "DOL", sales) == pytest.approx(2)
    assert model.solve(page(model.COMBINED), "DCL", sales) == pytest.approx(4)
    assert model.solve(page(model.FINANCIAL), "DFL", {"EBIT": 2000.0, "INT": 1000.0}) == 2
    units = page(model.QUANTITY)
    assert model.solve(units, "SAL", {"PRC": 50.0, "QTY": 20.0}) == 1000
    assert model.solve(units, "QTY", {"SAL": 1000.0, "PRC": 50.0}) == 20
    assert model.solve(units, "VCU", {"VC": 600.0, "QTY₂": 20.0}) == 30


def test_an_empty_box_is_an_error() -> None:
    with pytest.raises(model.FinanceError, match=model.REQUIRED):
        model.solve(page(model.SIMPLE), "SI", {"Days": 30.0, "I%": None, "PV": 100.0})
    with pytest.raises(model.FinanceError, match=model.REQUIRED):
        model.solve(page(model.COMPOUND), "PMT", {"N": 60.0, "P/Y": 1.0, "C/Y": 1.0})
    with pytest.raises(model.FinanceError, match=model.ERROR):
        model.solve(page(model.SIMPLE), "SI", {"Days": 30.0, "I%": model.INVALID, "PV": 1.0})


def test_answers_show_ten_digits() -> None:
    assert model.shown(-386.65603058855714) == "-386.6560306"
    assert model.shown(-0.0) == "0"
    assert model.shown(2.5e-12) == "2.5ᴇ-12"


# ---- pages ------------------------------------------------------------------------------------


def test_a_new_page_copies_the_boxes_it_shares_and_drops_later_pages() -> None:
    """UG p. 180: a calculation chosen on page 3 of 5 becomes page 4 of 4."""
    book = model.Book()
    first = book.add(model.COMPOUND)
    first.values["I%"], first.values["PV"] = "6", "20000"
    first.settings[model.PAYMENT] = "Begin"
    second = book.add(model.AMORTIZATION)
    assert second.values["I%"] == "6"
    assert second.values["PV"] == "20000"
    assert second.values["PM1"] == ""
    assert second.setting(model.PAYMENT) == "Begin"
    for kind in (model.COST, model.CASH, model.SIMPLE):
        book.add(kind)
    book.step(-1)
    book.step(-1)
    assert (book.at, len(book.pages)) == (2, 5)
    book.add(model.CONVERSION)
    assert (book.at, len(book.pages)) == (3, 4)
    assert not book.step(1)


def test_copying_common_boxes_can_be_turned_off() -> None:
    book = model.Book()
    book.defaults[model.COPY] = "0"
    book.add(model.SIMPLE).values["I%"] = "5"
    assert book.add(model.COMPOUND).values["I%"] == ""


def test_deleting_the_last_page_leaves_the_menu_window() -> None:
    book = model.Book()
    book.add(model.SIMPLE)
    book.add(model.COST)
    book.delete()
    assert book.page is not None
    assert book.page.kind == model.SIMPLE
    book.delete()
    assert book.page is None


def test_the_pages_go_through_a_document_and_back() -> None:
    book = model.Book()
    book.add(model.CASH).values["Cash"] = "{-100,60,60}"
    book.add(model.DAY_COUNT).settings[model.DAYS] = "360"
    book.defaults[model.DATE_FORMAT] = "DD/MM/YYYY"
    again = model.Book.from_dict(json.loads(json.dumps(book.to_dict())))
    assert again.to_dict() == book.to_dict()
    assert model.Book.from_dict({"pages": [{"kind": "nonsense"}], "at": 7}).pages == []


# ---- Action ▸ Financial ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "value"),
    [
        ("simpInt(730,5,-3000)", 300),
        ("simpFV(730,5,-3000)", 3300),
        ("cmpdPmt(60,6,20000,0,12,12)", LOAN_PMT),
        ("cmpdFV(10,5,-100,0)", 162.8894627),
        ("cmpdIR(60,20000,-386.656030589,0,12,12)", 6),
        ("cmpdN(6,20000,-386.656030589,0,12,12)", 60),
        ("cmpdPV(60,6,-386.656030589,0,12,12)", 20000),
        ("cashNPV(5,{-1000,500,600})", 20.40816327),
        ("cashIRR({-1000,500,600})", 6.39410298),
        ("cashPBP(5,{-1000,500,600})", 1.9625),
        ("cashNFV(5,{-1000,500,600})", 22.5),
        ("amortBal(1,12,6,20000,-386.656030589,12,12)", 16463.93666),
        ("amortInt(1,12,6,20000,-386.656030589,12,12)", -100),
        ("amortSumInt(1,12,6,20000,-386.656030589,12,12)", -1103.809022),
        ("convEff(4,12)", 12.550881),
        ("convNom(4,12.550881)", 12),
        ("priceSell(60,40)", 100),
        ("priceCost(100,40)", 60),
        ("priceMargin(60,100)", 40),
        ("dayCount(1,1,2026,12,25,2026)", 358),
    ],
)
def test_the_main_commands(line: str, value: float) -> None:
    """FR-FIN-001: the Financial calculations as Main commands (UG 11-4)."""
    shown = Session(dialect=CLASSPAD).eval(line).text
    assert float(shown) == pytest.approx(value, rel=1e-7)


def test_the_main_commands_are_ready_on_the_menu() -> None:
    for name in (
        "simpInt",
        "cmpdN",
        "cashIRR",
        "amortSumPrn",
        "convNom",
        "dayCount",
        "bondPriceDate",
    ):
        assert name in READY


def test_a_bad_argument_gives_an_error() -> None:
    assert Session(dialect=CLASSPAD).eval("priceSell(60,100)").error
    assert Session(dialect=CLASSPAD).eval("dayCount(2,30,2026,1,1,2027)").error


# ---- the app ----------------------------------------------------------------------------------


def run(app: ClassPadApp) -> None:
    page_: Any = app.page
    page_.run_tasks()


def opened() -> ClassPadApp:
    app = started()
    app.show_app(FIN_APP)
    run(app)
    return app


def test_the_financial_app_starts_with_its_menu_window() -> None:
    assert APP_LABELS[FIN_APP] == "Financial"
    app = opened()
    assert app.fin.part is app.body.content
    labels = [c.content for c in app.fin.body.controls if isinstance(c, ft.TextButton)]
    assert "Compound Interest" in labels
    assert "Quantity Conversion" in labels


def test_compound_interest_starts_with_one_payment_a_year() -> None:
    """FR-FIN-001, ClassPad check 5 AO2: P/Y and C/Y start at 1, the other boxes empty."""
    app = opened()
    app.fin.add(model.COMPOUND)
    page_ = app.fin.book.page
    assert page_ is not None
    assert (page_.values["P/Y"], page_.values["C/Y"]) == ("1", "1")
    assert page_.values["N"] == page_.values["PMT"] == ""
    for name, text in (("N", "60"), ("I%", "6"), ("PV", "20000"), ("FV", "0")):
        app.fin._typed(name, text)
    assert asyncio.run(app.fin.work_out("PMT"))
    assert app.fin.boxes["PMT"].value == "-1237.51443"  # as the emulator showed with 1 and 1


def test_a_box_button_works_out_its_value() -> None:
    app = opened()
    app.fin.add(model.COMPOUND)
    for name, text in (("N", "60"), ("I%", "6"), ("PV", "20000"), ("FV", "0"), ("P/Y", "12"),
                       ("C/Y", "12")):  # fmt: skip
        app.fin.boxes[name].value = text
        app.fin._typed(name, text)
    assert asyncio.run(app.fin.work_out("PMT"))
    assert app.fin.boxes["PMT"].value == "-386.6560306"


def test_a_box_may_hold_an_expression() -> None:
    app = opened()
    app.fin.add(model.COST)
    app.fin._typed("Cost", "120/2")
    app.fin._typed("Margin", "√(1600)")
    assert asyncio.run(app.fin.work_out("Sell"))
    assert app.fin.boxes["Sell"].value == "100"


def test_cash_flows_from_a_list() -> None:
    app = opened()
    app.fin.add(model.CASH)
    app.fin._typed("I%", "5")
    app.fin._typed("Cash", "{-1000,500,600}")
    assert asyncio.run(app.fin.work_out("NPV"))
    assert app.fin.boxes["NPV"].value == "20.40816327"


def test_an_empty_box_needed_is_said_in_help_with_no_dialog() -> None:
    """FR-FIN-001, ClassPad check 5 AO9: SI on an empty page gives no dialog; the Help pane
    says the boxes it needs are not filled in."""
    app = opened()
    app.fin.add(model.SIMPLE)
    shell: Any = app.shell
    before = len(shell.notices)
    assert not asyncio.run(app.fin.work_out("SI"))
    assert len(shell.notices) == before
    assert model.REQUIRED in texts(app)
    app.fin._typed("Days", "30")
    assert model.REQUIRED not in texts(app)


def texts(app: ClassPadApp) -> list[str]:
    """The lines of text on the Financial page, as drawn."""
    app.fin.draw()
    return [str(c.value) for c in app.fin.body.controls if isinstance(c, ft.Text)]


def test_undefined_and_error_go_in_the_box_with_no_dialog() -> None:
    """FR-FIN-001, ClassPad check 5 AO9: Sell at Margin 100 is `Undefined`; AO5: a payback
    period never reached is `Error`; neither shows a dialog."""
    app = opened()
    shell: Any = app.shell
    before = len(shell.notices)
    app.fin.add(model.COST)
    app.fin._typed("Cost", "50")
    app.fin._typed("Margin", "100")
    assert not asyncio.run(app.fin.work_out("Sell"))
    assert app.fin.boxes["Sell"].value == "Undefined"
    app.fin._typed("Margin", "50")
    assert asyncio.run(app.fin.work_out("Sell"))  # the word in the box is not read
    assert app.fin.boxes["Sell"].value == "100"
    assert asyncio.run(app.fin.work_out("Cost"))  # nor is a box it does not need
    app.fin.add(model.CASH)
    app.fin._typed("I%", "10")
    app.fin._typed("Cash", "{-1000,500,600}")
    assert not asyncio.run(app.fin.work_out("PBP"))
    assert app.fin.boxes["PBP"].value == "Error"
    assert len(shell.notices) == before


def test_the_toolbar_arrows_go_between_pages() -> None:
    app = opened()
    app.fin.add(model.SIMPLE)
    app.fin.add(model.COST)
    tools = {tool.label: tool for tool in app.fin.tools()}
    assert tools["Next page"].act is None
    assert tools["Previous page"].act is not None
    tools["Previous page"].act()
    assert app.fin.book.at == 0


def test_the_pages_are_saved_with_the_document() -> None:
    """FR-DOC-010: a document keeps the Financial app's pages."""
    app = opened()
    app.fin.add(model.SIMPLE)
    app.fin._typed("Days", "30")
    saved = document.loads(app._dump("Loan"))
    assert saved.financial["pages"][0]["values"]["Days"] == "30"


# ---- the review's cases (2026-12-15) -----------------------------------------------------------


def test_no_interest_is_zero_not_a_rate_near_it() -> None:
    known: dict[str, model.Value] = {
        "N": 10.0, "PV": 1000.0, "PMT": -100.0, "FV": 0.0, "P/Y": 1.0, "C/Y": 1.0
    }  # fmt: skip
    assert model.solve(page(model.COMPOUND), "I%", known) == 0


def test_a_rate_too_big_to_work_out_is_an_error_not_a_crash() -> None:
    """With a sign slip (PV and FV both positive) and a long term, (1+i)^N overflows."""
    known: dict[str, model.Value] = {
        "N": 480.0, "PV": 10000.0, "PMT": 0.0, "FV": 20000.0, "P/Y": 12.0, "C/Y": 12.0
    }  # fmt: skip
    with pytest.raises(model.FinanceError, match=model.NO_SOLUTION):
        model.solve(page(model.COMPOUND), "I%", known)


def test_a_huge_last_payment_is_refused_rather_than_worked_through() -> None:
    """ClassPad check 5 AO14: PM2 9999 is taken; 10000 is refused with a dialog saying the
    range."""
    values: dict[str, model.Value] = {
        "PM1": 1.0, "PM2": 1e9, "I%": 6.0, "PV": 20000.0, "PMT": LOAN_PMT, "P/Y": 12.0,
        "C/Y": 12.0,
    }  # fmt: skip
    for last in (1e9, 10000.0):
        with pytest.raises(model.FinanceError, match=model.PAYMENT_RANGE):
            model.solve(page(model.AMORTIZATION), "BAL", values | {"PM2": last})
    assert model.solve(page(model.AMORTIZATION), "BAL", values | {"PM2": 9999.0})


def test_working_a_box_out_leaves_mains_ans_alone() -> None:
    from tests.devices.classpad.test_classpad_main import type_entry  # noqa: PLC0415

    app = started()
    type_entry(app, "2+3")
    app.show_app(FIN_APP)
    run(app)
    app.fin.add(model.CASH)
    app.fin._typed("I%", "5")
    app.fin._typed("Cash", "{-1000,500,600}")
    assert asyncio.run(app.fin.work_out("NPV"))
    app.show_app("main")
    run(app)
    type_entry(app, "ans+1")
    assert app.area.pairs[-1].text == "6"


def test_computer_view_has_the_page_buttons() -> None:
    app = opened()
    assert not app.device
    app.fin.add(model.SIMPLE)
    app.fin.add(model.COST)
    app.fin.draw()
    labels = {b.content: b for b in app.fin.toolbar.controls if isinstance(b, ft.OutlinedButton)}
    assert not labels["Previous page"].disabled
    assert labels["Next page"].disabled


def test_help_is_one_line_for_the_box_the_cursor_is_in() -> None:
    """ClassPad check 5 AO10: Help shows a line for the selected box, not every box."""
    app = opened()
    app.fin.add(model.BREAK_EVEN)
    app.fin._focused("SBE")
    app.fin.show_tab("help")
    lines = texts(app)
    assert lines[-1] == "SBE: " + model.KINDS[model.BREAK_EVEN].box("SBE").help
    assert not any(line.startswith("QBE") for line in lines)


def test_delete_page_shows_the_next_page_and_clear_all_asks_first() -> None:
    """ClassPad check 5 AO11: Delete Page on a middle page shows the next one, and on the only
    page the menu window; Clear All asks, then goes back to the menu window."""
    app = opened()
    for kind in (model.SIMPLE, model.COST, model.CASH):
        app.fin.add(kind)
    app.fin.step(-1)
    app.fin.menu("delete")
    assert app.fin.book.page is not None
    assert app.fin.book.page.kind == model.CASH
    assert {t.label: t.act for t in app.fin.tools()}["Next page"] is None
    app.fin.menu("clear_all")
    page_: Any = app.page
    dialog = page_.dialogs[-1]
    assert (dialog.title.value, dialog.content.value) == ("Clear All", "Are you sure?")
    assert len(app.fin.book.pages) == 2  # nothing goes until OK
    dialog.actions[-1].on_click(None)  # OK
    assert app.fin.book.page is None
    app.fin.add(model.SIMPLE)
    app.fin.menu("delete")
    assert app.fin.book.page is None
    labels = [c.content for c in app.fin.body.controls if isinstance(c, ft.TextButton)]
    assert "Compound Interest" in labels  # the menu window


def test_mains_commands_do_not_follow_the_apps_days_in_year() -> None:
    """FR-FIN-001, ClassPad check 5 AO12: with 360 days in the Financial app's Format, Main
    still counts 358 days and `simpInt(730,5,-3000)` is still +300."""
    from tests.devices.classpad.test_classpad_main import type_entry  # noqa: PLC0415

    app = opened()
    app.fin.book.defaults[model.DAYS] = "360"
    app.fin.add(model.DAY_COUNT)
    app.show_app("main")
    run(app)
    type_entry(app, "simpInt(730,5,-3000)")
    type_entry(app, "dayCount(1,1,2026,12,25,2026)")
    assert [pair.text for pair in app.area.pairs[-2:]] == ["300", "358"]


def test_mains_commands_do_not_follow_the_apps_payment_date() -> None:
    """FR-FIN-001, ClassPad check 5 AO12: with Payment Date Beginning in the Financial app
    (its own PMT is then -384.7323687), Main's `cmpdPmt` still gives the End value."""
    from tests.devices.classpad.test_classpad_main import type_entry  # noqa: PLC0415

    app = opened()
    app.fin.book.defaults[model.PAYMENT] = "Begin"
    app.fin.add(model.COMPOUND)
    begin = app.fin.book.page
    assert begin is not None
    values: dict[str, model.Value] = {
        "N": 60.0, "I%": 6.0, "PV": 20000.0, "FV": 0.0, "P/Y": 12.0, "C/Y": 12.0,
    }  # fmt: skip
    assert model.solve(begin, "PMT", values) == pytest.approx(-384.7323687)
    app.show_app("main")
    run(app)
    type_entry(app, "cmpdPmt(60,6,20000,0,12,12)")
    assert app.area.pairs[-1].text == "-386.6560306"


def test_format_pane_settings_are_the_devices() -> None:
    """ClassPad check 5 AO10: Compound Interest's Format pane is Odd Period then Payment Date,
    Break-Even Point's is Profit Amount/Ratio then Break-Even Value (Quantity first), and a
    calculation with no settings (Cash Flow) shows an empty pane."""
    assert model.KINDS[model.COMPOUND].settings == (model.ODD, model.PAYMENT)
    assert model.KINDS[model.BREAK_EVEN].settings == (model.PROFIT, model.BREAK_VALUE)
    assert model.DEFAULTS[model.BREAK_VALUE] == "Quantity"
    app = opened()
    app.fin.add(model.BREAK_EVEN)
    app.fin.show_tab("format")
    assert [line for line in texts(app)][-2:] == ["Profit Amount/Ratio", "Break-Even Value"]
    app.fin.add(model.CASH)
    app.fin.show_tab("format")
    app.fin.draw()
    assert len(app.fin.body.controls) == 1  # the tabs' row only


def test_help_keeps_the_page_befores_line_until_a_box_is_selected() -> None:
    """ClassPad check 5 AO10: after a new page opens, Help still shows the last page's line;
    selecting a box there shows that box's."""
    app = opened()
    app.fin.add(model.BREAK_EVEN)
    app.fin._focused("VCU")
    vcu = "VCU: " + model.KINDS[model.BREAK_EVEN].box("VCU").help
    app.fin.add(model.SIMPLE)
    app.fin.show_tab("help")
    assert texts(app)[-1] == vcu
    app.fin._focused("PV")
    assert texts(app)[-1] == "PV: " + model.KINDS[model.SIMPLE].box("PV").help


def test_menu_window_edit_menu_and_reopening_on_the_last_page() -> None:
    """ClassPad check 5 AO1: the menu window lists the 15 calculations with ◁ ▷ greyed and
    the Help and Format tabs below; Edit is Cut, Copy, Paste, Delete, Delete Page, Clear Page,
    Clear All; the app reopens on the last page used."""
    from cassim.devices.classpad.ui.financial_view import menu_bar  # noqa: PLC0415

    app = opened()
    app.fin.draw()
    labels = [c.content for c in app.fin.body.controls if isinstance(c, ft.TextButton)]
    assert len(labels) == 15
    assert {t.label: t.act for t in app.fin.tools()}["Previous page"] is None
    assert {t.label: t.act for t in app.fin.tools()}["Next page"] is None
    tabs = app.fin.body.controls[-1]
    assert isinstance(tabs, ft.Row)
    tab_texts = [c.content for c in tabs.controls if isinstance(c, ft.Container)]
    assert [t.value for t in tab_texts if isinstance(t, ft.Text)] == ["Help", "Format"]
    edit = dict(menu_bar())["Edit"]
    assert [c.label for c in edit] == [
        "Cut", "Copy", "Paste", "Delete", "Delete Page", "Clear Page", "Clear All",
    ]  # fmt: skip
    assert all(c.action for c in edit)  # none greyed
    app.fin.add(model.SIMPLE)
    app.fin.add(model.COST)
    app.fin.step(-1)
    app.show_app("main")
    run(app)
    app.show_app(FIN_APP)
    run(app)
    assert app.fin.book.page is not None
    assert app.fin.book.page.kind == model.SIMPLE


def test_edit_cut_copy_paste_act_on_the_box() -> None:
    """ClassPad check 5 AO1: Edit's Cut, Copy, Paste and Delete work on the box the cursor is
    in (its whole value: CASSim keeps no selection there)."""
    app = opened()
    app.fin.add(model.SIMPLE)
    app.fin._put("Days", "730")
    app.fin.menu("copy")
    app.fin._focused("PV")
    app.fin.menu("paste")
    app.fin.menu("erase")
    page_ = app.fin.book.page
    assert page_ is not None
    assert page_.values["PV"] == "73"
    app.fin.menu("cut")
    assert page_.values["PV"] == ""
    assert app.fin.clip == "73"
