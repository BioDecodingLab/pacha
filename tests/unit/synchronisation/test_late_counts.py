"""Tests of which decision counts a late act, and from when (CE-7, UC-10 E18).

The store's tests hold that any order of the files gives one reading. These tests hold which
reading that is, when several decisions name one act or name each other.
"""

from pacha.synchronisation.late_counts import LateCount, counted_from


def test_an_act_counts_from_the_first_counted_decision_that_names_it() -> None:
    counted = counted_from(
        counting={"second": "10:20", "first": "10:10"},
        named={"second": {"answer"}, "first": {"answer", "message"}},
        late={"answer": "09:00", "message": "10:30"},
    )

    # The message arrived after the decision that names it, so it counts from its own arrival.
    assert counted == {
        "answer": LateCount("10:10", "first"),
        "message": LateCount("10:30", "first"),
    }


def test_a_refused_decision_counts_its_acts_once_another_decision_counts_it() -> None:
    counted = counted_from(
        counting={"by a coordinator": "10:20"},
        named={"by a coordinator": {"too late"}, "too late": {"answer"}},
        late={"too late": "10:10", "answer": "09:00"},
    )

    assert counted == {
        "too late": LateCount("10:20", "by a coordinator"),
        "answer": LateCount("10:20", "too late"),
    }


def test_no_act_counts_by_a_refused_decision_or_without_the_mark_of_the_arrival_check() -> None:
    counted = counted_from(
        counting={"by a coordinator": "10:20"},
        named={"by a coordinator": {"from a revoked key"}, "too late": {"answer"}},
        late={"too late": "10:10", "answer": "09:00"},
    )

    assert not counted
