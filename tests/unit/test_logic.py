"""FR-EVAL-001: conditions joined by `and`, `or`, `not`, `xor`, `nand`, `nor`, `⇒` and `⇔`."""

import pytest

from cassim.core.session import Session


@pytest.mark.parametrize(
    ("line", "answer"),
    [
        ("a<=>b", "not a and not b or a and b"),  # emulator run 8, D1 F2
        ("a=>b", "not a or b"),
        ("a xor b", "not a and b or a and not b"),  # the order is by the rule of ⇔: BR2
        ("a nand b", "not a or not b"),
        ("not (a or b)", "not a and not b"),
        ("(a or b) and c", "(a or b) and c"),
        ("a<=>a", "true"),
        ("true=>false", "false"),
        ("5=>3", "-5"),
        ("5<=>3", "-7"),
        ("{true,false}=>false", "{false,true}"),
        ("not {true,false}", "{false,true}"),
    ],
)
def test_logic_is_written_with_and_or_and_not(line: str, answer: str) -> None:
    assert Session().eval(line).text == answer


@pytest.mark.parametrize(
    ("line", "answer"),
    [
        ("x>=3 and x>=4", "x≥4"),  # emulator run 9, F
        ("x>=3 or x>=4", "x≥3"),
        ("x>=3 nand x>=4", "x<4"),
        ("x>=3 nor x>=4", "x<3"),
        ("x>3 and x>=3", "x>3"),
        ("x>3 or x>=3", "x≥3"),
        ("3<x and 5<x", "5<x"),
        ("x>1 and x<4 and x<3", "1<x<3"),
        ("x>2 and x<1", "false"),
        ("x>1 or x<2", "true"),
        ("x>1 or x<1", "x>1 or x<1"),
        ("x>a and x>2", "x>2 and x>a"),  # which is further is not known
        ("x>3 xor x<5", "x≤3 or x≥5"),
    ],
)
def test_only_the_bound_that_settles_a_condition_is_kept(line: str, answer: str) -> None:
    assert Session().eval(line).text == answer
