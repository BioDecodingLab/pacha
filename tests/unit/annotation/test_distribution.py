"""Unit tests of the rules that shape what a coordinator reads when she assigns batches (UC-07)."""

import datetime as dt
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.distribution import (
    AnswerKey,
    Tally,
    answered_within,
    leading_answer,
    match_tallies,
    people_allowed,
    readable,
    silent_since,
    suggestion_for,
    time_per_answer,
)
from pacha.shared_kernel.enumerations import AnswerKind, DiscardSuggestion
from pacha.shared_kernel.identifiers import FieldValueId, PersonId

NOW = dt.datetime(2030, 10, 12, 9, 0, tzinfo=dt.UTC)
"""The day that the use case's scene reaches: 14 days after 28 September."""

TAPIR: AnswerKey = (AnswerKind.VALUE, (FieldValueId(uuid.UUID(int=101)),), None)
DEER: AnswerKey = (AnswerKind.VALUE, (FieldValueId(uuid.UUID(int=102)),), None)


def _person(number: int) -> PersonId:
    return PersonId(uuid.UUID(int=number))


# --- The suggestion to keep or discard a person's answers (UC-07 V1.1, D-549, D-967)


def test_a_match_share_far_below_the_others_suggests_discarding() -> None:
    # The counts of V5: 58% of 50 sequences against the others' 92%.
    assert suggestion_for(Tally(29, 50), Tally(92, 100)) is DiscardSuggestion.DISCARD


def test_a_match_share_close_to_the_others_suggests_keeping() -> None:
    # The species of V5: 90% against 92%.
    assert suggestion_for(Tally(45, 50), Tally(92, 100)) is DiscardSuggestion.KEEP


def test_a_person_who_matches_more_than_the_others_is_kept() -> None:
    assert suggestion_for(Tally(50, 50), Tally(80, 100)) is DiscardSuggestion.KEEP


@pytest.mark.parametrize(
    ("person", "others"),
    [
        (Tally(0, 5), Tally(0, 0)),
        (Tally(0, 0), Tally(4, 4)),
        (Tally(0, 1), Tally(1, 1)),
        (Tally(0, 5), Tally(0, 4)),
    ],
    ids=[
        "nobody else answered",
        "she answered nothing",
        "one comparison",
        "the others never match",
    ],
)
def test_too_few_answers_of_the_others_cannot_be_judged_yet(person: Tally, others: Tally) -> None:
    # Even a person who matched none of them would not differ by more than chance explains.
    assert suggestion_for(person, others) is DiscardSuggestion.CANNOT_JUDGE_YET


def test_the_test_of_five_percent_sits_between_two_neighbouring_figures() -> None:
    # Against 40 of 40 answers of the others, 37 of 40 lies 1.8 standard errors below and 38 of 40
    # lies 1.4 below; the one-sided limit of the test is 1.645, so only the first is more than
    # chance.
    assert suggestion_for(Tally(37, 40), Tally(40, 40)) is DiscardSuggestion.DISCARD
    assert suggestion_for(Tally(38, 40), Tally(40, 40)) is DiscardSuggestion.KEEP


@given(
    total=st.integers(min_value=1, max_value=200),
    others_total=st.integers(min_value=1, max_value=200),
    data=st.data(),
)
def test_matching_more_never_turns_a_keep_into_a_discard(
    total: int, others_total: int, data: st.DataObject
) -> None:
    hits = data.draw(st.integers(min_value=0, max_value=total))
    others_hits = data.draw(st.integers(min_value=0, max_value=others_total))
    more = data.draw(st.integers(min_value=hits, max_value=total))
    others = Tally(others_hits, others_total)

    before = suggestion_for(Tally(hits, total), others)
    after = suggestion_for(Tally(more, total), others)

    assert not (before is DiscardSuggestion.KEEP and after is DiscardSuggestion.DISCARD), (
        "more matches cannot make the same answers look worse"
    )


@given(
    total=st.integers(min_value=1, max_value=100),
    others_total=st.integers(min_value=1, max_value=100),
)
def test_a_person_never_judged_below_the_others_when_both_match_everything(
    total: int, others_total: int
) -> None:
    suggestion = suggestion_for(Tally(total, total), Tally(others_total, others_total))

    assert suggestion is not DiscardSuggestion.DISCARD


# --- The leading answer and the tallies of one sequence's answers


def test_the_leading_answer_is_the_one_that_most_people_gave() -> None:
    assert leading_answer([TAPIR, DEER, TAPIR]) == TAPIR


@pytest.mark.parametrize("votes", [[], [TAPIR, DEER]], ids=["no answer", "a tie"])
def test_no_answer_leads_without_a_majority(votes: list[AnswerKey]) -> None:
    assert leading_answer(votes) is None


def test_the_tallies_compare_her_answer_with_the_leading_answer_of_the_others() -> None:
    ana, bea, cal = _person(1), _person(2), _person(3)

    tallies = match_tallies({ana: TAPIR, bea: TAPIR, cal: DEER}, cal)

    # Her deer misses the others' tapir; Ana and Bea each meet the other's tapir.
    assert tallies == (0, 1, 2, 2)


def test_the_others_meet_each_other_only_where_the_rest_of_them_have_a_leading_answer() -> None:
    ana, bea, cal, dee = _person(1), _person(2), _person(3), _person(4)

    tallies = match_tallies({ana: TAPIR, bea: TAPIR, cal: DEER, dee: TAPIR}, dee)

    # Dee's tapir meets the others' leading tapir. Ana and Bea each face a tie of tapir and deer
    # and compare nothing, and Cal's deer misses the tapir that Ana and Bea lead with.
    assert tallies == (1, 1, 0, 1)


def test_a_person_with_no_other_answer_compares_nothing() -> None:
    assert match_tallies({_person(1): TAPIR}, _person(1)) == (0, 0, 0, 0)


def test_a_person_who_gave_no_answer_compares_nothing() -> None:
    assert match_tallies({_person(1): TAPIR, _person(2): TAPIR}, _person(3)) == (0, 0, 0, 0)


# --- The time of one answer (UC-07 main.1, D-414)


def test_each_answer_of_a_sequence_counts_once_in_the_median_time_of_an_answer() -> None:
    # Three answers shared 30 seconds, 10 seconds each, and two more took 40 seconds each.
    half_minute, forty = dt.timedelta(seconds=30), dt.timedelta(seconds=40)
    taken = [(half_minute, 3), (forty, 1), (forty, 1)]

    assert time_per_answer(taken) == dt.timedelta(seconds=10)


# --- The notice of a silent assignment (UC-07 V6, V7)


def test_an_assignment_with_no_answer_is_silent_from_the_last_day_of_the_notice() -> None:
    issued = dt.datetime(2030, 9, 28, 9, 0, tzinfo=dt.UTC)

    assert silent_since(None, issued, NOW, 14) == dt.date(2030, 9, 28)


def test_an_assignment_is_not_silent_before_the_days_pass() -> None:
    issued = dt.datetime(2030, 9, 28, 9, 0, tzinfo=dt.UTC)

    assert silent_since(None, issued, NOW - dt.timedelta(seconds=1), 14) is None


def test_the_days_count_from_the_last_answer_when_there_is_one() -> None:
    issued = dt.datetime(2030, 9, 1, 9, 0, tzinfo=dt.UTC)
    answered = dt.datetime(2030, 10, 2, 9, 0, tzinfo=dt.UTC)

    assert silent_since(answered, issued, NOW, 14) is None
    assert silent_since(answered, issued, NOW, 10) == dt.date(2030, 10, 2)


def test_the_day_of_a_silence_is_the_day_in_utc() -> None:
    late = dt.datetime(2030, 9, 28, 23, 30, tzinfo=dt.timezone(dt.timedelta(hours=-5)))

    assert silent_since(late, late, NOW, 1) == dt.date(2030, 9, 29)


@pytest.mark.parametrize(
    ("answered", "within"),
    [
        (dt.datetime(2030, 10, 12, 8, 59, tzinfo=dt.UTC), True),
        (dt.datetime(2030, 9, 28, 9, 1, tzinfo=dt.UTC), True),
        (dt.datetime(2030, 9, 28, 9, 0, tzinfo=dt.UTC), False),
        (None, False),
    ],
    ids=["a minute ago", "just inside 14 days", "exactly 14 days", "never"],
)
def test_a_person_answered_within_the_notice_when_less_than_its_days_have_passed(
    answered: dt.datetime | None, *, within: bool
) -> None:
    assert answered_within(answered, NOW, 14) is within


# --- The answers that a coordinator reads (UC-52 step 4, D-744, D-1018)


@pytest.mark.parametrize(
    ("kept", "reads"),
    [
        ({}, True),
        ({"is_expert": True}, False),
        ({"still_to_answer": True}, False),
        ({"is_expert": True, "still_to_answer": True}, False),
        ({"is_expert": True, "final": True}, True),
        ({"is_expert": True, "shown_by_her": True}, True),
        ({"still_to_answer": True, "shown_by_her": True}, True),
        ({"is_expert": True, "own": True}, True),
    ],
    ids=[
        "an ordinary coordinator",
        "an expert before the field is Final",
        "a sequence still to answer",
        "both",
        "an expert after the field is Final",
        "an expert who showed the field",
        "a sequence shown on purpose",
        "her own answer",
    ],
)
def test_a_coordinator_reads_an_answer_unless_a_decision_hides_it(
    kept: dict[str, bool], *, reads: bool
) -> None:
    flags = {
        "own": False,
        "final": False,
        "shown_by_her": False,
        "is_expert": False,
        "still_to_answer": False,
    }

    assert readable(**{**flags, **kept}) is reads


# --- The people that a batch takes (UC-07 step 2, D-541, D-901)


def test_a_batch_takes_the_people_of_its_neediest_field() -> None:
    first, second, third = _person(1), _person(2), _person(3)

    # One field takes 2 who answered and 1 more; the other takes 1 who answered and 3 more.
    assert people_allowed([{first, second}, {third}], [1, 3]) == 4


def test_a_batch_with_no_open_field_takes_nobody() -> None:
    assert people_allowed([], []) == 0
