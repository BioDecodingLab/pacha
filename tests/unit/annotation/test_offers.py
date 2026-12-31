"""Unit tests of the offer's pure rules: the filters, the medians and the recommendation."""

import datetime as dt
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.offers import (
    Candidate,
    KindScores,
    OfferTimes,
    Recommendation,
    SequenceTimes,
    TimedSequence,
    duration_terms,
    expected_duration,
    held_here,
    in_recommendation_order,
    is_batch_with_proposals,
    is_night_batch,
    matches,
    median_time,
    offer_times,
    recommend,
    sort_alphabetically,
)
from pacha.shared_kernel.dtos import DurationTerm
from pacha.shared_kernel.enumerations import BatchFilter, RecommendationCriterion
from pacha.shared_kernel.identifiers import BatchCode, BatchId, PersonId


def _seconds(*values: float) -> tuple[dt.timedelta, ...]:
    return tuple(dt.timedelta(seconds=v) for v in values)


def _candidate(
    code: str, *, priority: int | None = None, night: bool = False, minutes: int = 10
) -> Candidate:
    return Candidate(
        BatchId(uuid.uuid4()), BatchCode(code), priority, night, dt.timedelta(minutes=minutes)
    )


def test_a_batch_of_exactly_half_night_media_is_a_day_batch() -> None:
    assert not is_night_batch(0.5)
    assert is_night_batch(0.51)
    assert not is_batch_with_proposals(0.5)
    assert is_batch_with_proposals(0.75)


def test_each_filter_keeps_only_its_kind_of_batch() -> None:
    night_with = {"night": True, "with_proposals": True}
    day_without = {"night": False, "with_proposals": False}
    assert matches(BatchFilter.ALL, **night_with)
    assert matches(BatchFilter.ALL, **day_without)
    assert matches(BatchFilter.NIGHT, **night_with)
    assert not matches(BatchFilter.NIGHT, **day_without)
    assert matches(BatchFilter.DAY, **day_without)
    assert not matches(BatchFilter.DAY, **night_with)
    assert matches(BatchFilter.WITH_PROPOSALS, **night_with)
    assert not matches(BatchFilter.WITH_PROPOSALS, **day_without)
    assert matches(BatchFilter.WITHOUT_PROPOSALS, **day_without)
    assert not matches(BatchFilter.WITHOUT_PROPOSALS, **night_with)


def test_her_own_median_counts_from_her_thirtieth_sequence_of_the_kind() -> None:
    organisation = _seconds(*([90.0] * 100))
    assert median_time(_seconds(*([44.0] * 29)), organisation) == dt.timedelta(seconds=90)
    assert median_time(_seconds(*([44.0] * 30)), organisation) == dt.timedelta(seconds=44)


def test_a_kind_that_nobody_timed_takes_no_time() -> None:
    assert median_time((), ()) == dt.timedelta(0)


def test_an_even_count_takes_the_midpoint_rounded_to_the_microsecond() -> None:
    times = (dt.timedelta(microseconds=1), dt.timedelta(microseconds=4))
    assert median_time((), times) == dt.timedelta(microseconds=2)


def test_the_expected_duration_multiplies_each_kind_by_its_median() -> None:
    times = OfferTimes(mine=SequenceTimes(_seconds(*([44.0] * 31)), _seconds(*([50.0] * 31))))
    assert expected_duration(duration_terms(88, 0, times)) == dt.timedelta(seconds=3872)
    assert expected_duration(duration_terms(0, 24, times)) == dt.timedelta(minutes=20)
    assert expected_duration(duration_terms(1, 1, times)) == dt.timedelta(seconds=94)


def test_the_terms_hold_her_sequences_and_median_apart_for_each_kind() -> None:
    times = OfferTimes(mine=SequenceTimes(with_proposals=_seconds(*([44.0] * 30))))

    terms = duration_terms(88, 0, times)

    assert terms.with_proposals == DurationTerm(
        sequences=88, median_time=dt.timedelta(seconds=44), own_median=True
    )
    assert terms.without_proposals == DurationTerm(sequences=0, median_time=None, own_median=False)
    assert expected_duration(terms) == dt.timedelta(hours=1, minutes=4, seconds=32)


@pytest.mark.parametrize(("answered", "median", "hers"), [(29, 90, False), (30, 44, True)])
def test_a_term_takes_her_median_from_her_thirtieth_sequence_of_the_kind(
    answered: int, median: int, *, hers: bool
) -> None:
    mine = SequenceTimes(without_proposals=_seconds(*([44.0] * answered)))
    everyone = SequenceTimes(without_proposals=_seconds(*([90.0] * 100)))

    term = duration_terms(0, 5, OfferTimes(mine=mine, organisation=everyone)).without_proposals

    assert term == DurationTerm(
        sequences=5, median_time=dt.timedelta(seconds=median), own_median=hers
    )


def test_a_kind_that_nobody_timed_has_no_median_and_adds_no_time() -> None:
    terms = duration_terms(3, 4, OfferTimes())

    assert (terms.with_proposals.median_time, terms.without_proposals.median_time) == (None, None)
    assert expected_duration(terms) == dt.timedelta(0)


def test_the_offer_orders_a_ranked_batch_first_then_rank_one_before_rank_two() -> None:
    unranked, second, first = (
        _candidate("A", minutes=1),
        _candidate("B", priority=2, minutes=1),
        _candidate("C", priority=1, minutes=60),
    )

    ordered = in_recommendation_order([unranked, second, first], KindScores())

    assert ordered == [first, second, unranked]


def test_within_one_rank_the_best_kind_comes_first_then_the_shorter_time_then_the_code() -> None:
    scores = KindScores(day=0.7, night=0.9, day_count=30, night_count=30)
    short_day = _candidate("D", minutes=1)
    night_later = _candidate("C", night=True, minutes=9)
    night_first = _candidate("A", night=True, minutes=5)
    night_tie = _candidate("B", night=True, minutes=5)

    ordered = in_recommendation_order([short_day, night_later, night_tie, night_first], scores)

    assert ordered == [night_first, night_tie, night_later, short_day]


def test_her_times_are_hers_and_the_organisations_hold_everyones() -> None:
    ada, bea = PersonId(uuid.uuid4()), PersonId(uuid.uuid4())
    timed = [
        TimedSequence(ada, with_proposal=True, taken=dt.timedelta(seconds=40)),
        TimedSequence(bea, with_proposal=True, taken=dt.timedelta(seconds=60)),
        TimedSequence(bea, with_proposal=False, taken=dt.timedelta(seconds=70)),
    ]
    times = offer_times(timed, ada)
    assert times.mine == SequenceTimes(_seconds(40.0), ())
    assert times.organisation == SequenceTimes(_seconds(40.0, 60.0), _seconds(70.0))


def test_the_highest_priority_wins_first() -> None:
    first = _candidate("B", priority=1, minutes=90)
    picked = recommend([_candidate("A", priority=2, minutes=5), first], KindScores())
    assert picked == Recommendation(first.batch, RecommendationCriterion.HIGHEST_PRIORITY)


def test_a_batch_without_priority_loses_to_one_with_a_priority() -> None:
    ranked = _candidate("B", priority=9, minutes=90)
    picked = recommend([_candidate("A", minutes=5), ranked], KindScores())
    assert picked == Recommendation(ranked.batch, RecommendationCriterion.HIGHEST_PRIORITY)


def test_among_equal_priorities_the_kind_she_answers_best_wins() -> None:
    scores = KindScores(day=0.7, night=0.9, day_count=30, night_count=30)
    night = _candidate("B", priority=1, night=True, minutes=90)
    picked = recommend([_candidate("A", priority=1, minutes=5), night], scores)
    assert picked == Recommendation(night.batch, RecommendationCriterion.BEST_KIND)


def test_the_kind_counts_only_after_thirty_answers_of_each_kind() -> None:
    scores = KindScores(day=0.7, night=0.9, day_count=30, night_count=29)
    short = _candidate("A", minutes=5)
    picked = recommend([short, _candidate("B", night=True, minutes=90)], scores)
    assert picked == Recommendation(short.batch, RecommendationCriterion.SHORTEST_TIME)


def test_equal_scores_leave_the_choice_to_the_time() -> None:
    scores = KindScores(day=0.8, night=0.8, day_count=40, night_count=40)
    assert scores.best_kind_is_night() is None


def test_a_best_kind_that_no_batch_has_leaves_every_batch_in() -> None:
    scores = KindScores(day=0.7, night=0.9, day_count=30, night_count=30)
    short = _candidate("B", minutes=5)
    picked = recommend([_candidate("A", minutes=9), short], scores)
    assert picked == Recommendation(short.batch, RecommendationCriterion.SHORTEST_TIME)


def test_two_night_batches_go_on_to_the_time() -> None:
    scores = KindScores(day=0.7, night=0.9, day_count=30, night_count=30)
    short = _candidate("C", night=True, minutes=5)
    batches = [_candidate("A", minutes=1), _candidate("B", night=True, minutes=9), short]
    assert recommend(batches, scores) == Recommendation(
        short.batch, RecommendationCriterion.SHORTEST_TIME
    )


def test_nothing_on_offer_gives_no_recommendation() -> None:
    assert recommend([], KindScores()) is None


def test_a_lone_batch_is_recommended_by_the_time() -> None:
    lone = _candidate("A", priority=1)
    assert recommend([lone], KindScores()) == Recommendation(
        lone.batch, RecommendationCriterion.SHORTEST_TIME
    )


@given(
    st.lists(
        st.tuples(st.integers(1, 3) | st.none(), st.booleans(), st.integers(1, 60)),
        min_size=1,
        max_size=8,
    ),
    st.integers(0, 60),
    st.integers(0, 60),
)
def test_the_pick_never_loses_an_earlier_criterion_and_ignores_the_order_given(
    parts: list[tuple[int | None, bool, int]], day_count: int, night_count: int
) -> None:
    batches = [
        _candidate(f"C{n:02}", priority=p, night=k, minutes=m) for n, (p, k, m) in enumerate(parts)
    ]
    scores = KindScores(day=0.6, night=0.8, day_count=day_count, night_count=night_count)
    picked = recommend(batches, scores)
    assert picked is not None
    assert recommend([*reversed(batches)], scores) == picked
    assert picked.batch == in_recommendation_order(batches, scores)[0].batch
    chosen = next(c for c in batches if c.batch == picked.batch)
    priorities = [c.priority for c in batches if c.priority is not None]
    top = min(priorities) if priorities else None
    assert chosen.priority == top
    best_night = scores.best_kind_is_night()
    if best_night is not None and any(c.night is best_night for c in batches if c.priority == top):
        assert chosen.night is best_night


def test_a_batch_whose_every_medium_lies_here_is_held_here() -> None:
    assert held_here(1_800_000_000, 1_800_000_000)


def test_a_batch_short_of_one_byte_is_not_held_here() -> None:
    assert not held_here(1_800_000_000, 1_799_999_999)


def test_a_batch_without_media_is_never_held_here() -> None:
    assert not held_here(0, 0)


# A season's video reaches a few gigabytes per medium, so sizes up to 1 TiB cover every batch.
@given(st.integers(min_value=1, max_value=2**40), st.integers(min_value=1, max_value=2**40))
def test_a_batch_with_media_is_held_here_only_once_no_byte_is_missing(
    total: int, missing: int
) -> None:
    assert held_here(total, total)
    assert not held_here(total, max(total - missing, 0))


def test_codes_come_in_alphabetical_order_whatever_their_case_and_accents() -> None:
    codes = ["ST10 CAM 2", "st09 CAM 7", "ÁB01 CAM 1", "ST09 CAM 7", "AB02 CAM 1"]

    # «ÁB01» sorts as «ab01», and two codes that differ only in case keep a fixed order.
    assert sort_alphabetically(codes) == (
        "ÁB01 CAM 1",
        "AB02 CAM 1",
        "ST09 CAM 7",
        "st09 CAM 7",
        "ST10 CAM 2",
    )
