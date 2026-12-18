"""Tests of how a calibration learns each person's reliability (D-708, D-714, D-722, D-738, D-960).

The scenarios of UC-47 give the figures: Martín's 9 of 10 random checks and 11 of 15 escalated
ones mix to 0.83, and his life stage to 0.71. Property tests state the rules for every count.
"""

import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.consensus.audit_models import PeerGroup
from pacha.annotation.consensus.learning import (
    MIN_STRENGTH,
    RANGES,
    CellRecord,
    Pull,
    Tally,
    flagged_annotators,
    learn,
    role_pull,
)
from pacha.shared_kernel.identifiers import PersonId

ANNOTATORS = RANGES[PeerGroup.ANNOTATORS]
EXPERTS = RANGES[PeerGroup.EXPERTS]
PULL = Pull(average=0.80, easy_average=0.81, hard_average=0.70, strength=20)


@st.composite
def tallies(draw: st.DrawFn, most: int = 60) -> Tally:
    checked = draw(st.integers(0, most))
    return Tally(draw(st.integers(0, checked)), checked)


@st.composite
def records(draw: st.DrawFn) -> CellRecord:
    return CellRecord(
        draw(tallies()), draw(tallies()), draw(st.integers(0, 500)), draw(st.integers(0, 500))
    )


@pytest.mark.parametrize(
    ("record", "expected"),
    [
        (CellRecord(Tally(9, 10), Tally(11, 15), 400, 40), 0.83),
        (CellRecord(Tally(11, 18), Tally(4, 8), 149, 15), 0.71),
        (CellRecord(Tally(11, 19), Tally(3, 8), 149, 18), 0.69),
    ],
)
def test_the_two_scores_mix_by_her_share_of_each_kind_of_work(
    record: CellRecord, expected: float
) -> None:
    assert round(learn(record, PULL, ANNOTATORS).value, 2) == expected


def test_a_value_beyond_the_experts_bound_is_held_at_it_and_marked() -> None:
    learned = learn(CellRecord(Tally(400, 400)), Pull(0.97, 0.97, 0.97, 13.8), EXPERTS)

    assert (learned.value, learned.at_bound) == (0.995, True)
    assert learned.easy_score > 0.995


@pytest.mark.parametrize(
    ("value", "held"),
    [(0.99, (0.99, False)), (0.9901, (0.99, True)), (0.51, (0.51, False)), (0.5099, (0.51, True))],
)
def test_a_value_on_a_bound_stays_unmarked_and_one_beyond_it_is_held(
    value: float, held: tuple[float, bool]
) -> None:
    assert ANNOTATORS.hold(value) == held


def test_a_tally_refuses_more_right_answers_than_checked_ones() -> None:
    with pytest.raises(ValueError, match="no tally"):
        Tally(3, 2)


@given(records(), records())
def test_two_records_add_each_kind_of_work_on_its_own_side(
    first: CellRecord, second: CellRecord
) -> None:
    """D-738: her record on a group sums her fields' records, easy with easy and hard with hard."""
    total = first + second

    assert (total.easy, total.hard) == (first.easy + second.easy, first.hard + second.hard)
    assert (total.easy_fields, total.hard_fields) == (
        first.easy_fields + second.easy_fields,
        first.hard_fields + second.hard_fields,
    )


def test_a_role_without_checks_keeps_the_starting_value_and_the_weakest_safe_pull() -> None:
    pull = role_pull([CellRecord(easy_fields=40)], starting=0.80)

    assert (pull.average, pull.easy_average, pull.hard_average) == (0.80, 0.80, 0.80)
    assert pull.strength == pytest.approx(0.80 * 0.20 / 0.02**2 - 1)


def test_people_who_differ_more_than_chance_pull_less_than_people_who_agree() -> None:
    alike = [CellRecord(Tally(40, 50)), CellRecord(Tally(41, 50)), CellRecord(Tally(39, 50))]
    apart = [CellRecord(Tally(48, 50)), CellRecord(Tally(30, 50)), CellRecord(Tally(42, 50))]

    assert role_pull(apart, 0.80).strength < role_pull(alike, 0.80).strength


def test_the_easy_and_hard_averages_come_from_their_own_checks() -> None:
    pull = role_pull([CellRecord(Tally(8, 10), Tally(3, 5)), CellRecord(Tally(9, 10))], 0.80)

    assert (pull.easy_average, pull.hard_average, pull.average) == (0.85, 0.6, 0.8)


@given(records(), st.floats(0.5, 0.99), st.floats(0.5, 0.99), st.floats(MIN_STRENGTH, 500))
def test_a_learned_value_stays_inside_its_range_and_between_its_scores(
    record: CellRecord, easy: float, hard: float, strength: float
) -> None:
    learned = learn(record, Pull(0.8, easy, hard, strength), ANNOTATORS)

    assert ANNOTATORS.low <= learned.value <= ANNOTATORS.high
    low, high = sorted((learned.easy_score, learned.hard_score))
    assert learned.at_bound or low - 1e-12 <= learned.value <= high + 1e-12


@given(tallies(), st.floats(0.51, 0.99), st.floats(MIN_STRENGTH, 500))
def test_a_score_moves_toward_her_record_and_never_reaches_it(
    tally: Tally, average: float, strength: float
) -> None:
    score = tally.pulled(average, strength)

    if tally.checked == 0:
        assert score == pytest.approx(average)
    else:
        share = tally.right / tally.checked
        assert min(share, average) - 1e-12 <= score <= max(share, average) + 1e-12
        assert share == average or score != pytest.approx(share, abs=1e-15)


@given(st.lists(records(), max_size=6), st.floats(0.51, 0.99))
def test_the_pull_is_never_total_and_never_under_one_answer(
    people: list[CellRecord], starting: float
) -> None:
    pull = role_pull(people, starting)

    assert MIN_STRENGTH <= pull.strength < float("inf")


def test_an_annotator_who_agrees_far_beyond_the_others_is_flagged_and_the_others_are_not() -> None:
    felipe, others = PersonId(uuid.uuid4()), [PersonId(uuid.uuid4()) for _ in range(4)]
    records = {felipe: Tally(39, 40)}
    records.update(
        zip(others, (Tally(28, 40), Tally(31, 40), Tally(34, 40), Tally(32, 40)), strict=True)
    )

    assert flagged_annotators(records) == {felipe}


def test_one_annotator_alone_is_never_flagged() -> None:
    assert flagged_annotators({PersonId(uuid.uuid4()): Tally(40, 40)}) == frozenset()


@given(st.lists(tallies(40), min_size=2, max_size=6))
def test_the_flags_follow_the_people_and_not_their_order(people: list[Tally]) -> None:
    named = {PersonId(uuid.UUID(int=index + 1)): tally for index, tally in enumerate(people)}
    reordered = dict(reversed(list(named.items())))

    assert flagged_annotators(named) == flagged_annotators(reordered)


def test_the_strength_nets_the_spread_that_chance_alone_gives() -> None:
    """D-722, worked by hand: 8 and 4 right of 10 each give K = 0.24 / 0.056 - 1, near 3.29.

    The average is 0.6, so chance alone spreads each share by 0.6 x 0.4 = 0.24. Between the two
    people, 10 x 0.2² + 10 x 0.2² = 0.8, less the chance term 0.24 x (2 - 1), over the effective
    count 20 - (10² + 10²) / 20 = 10, gives a spread² of 0.056.
    """
    pull = role_pull([CellRecord(Tally(8, 10)), CellRecord(Tally(4, 10))], 0.80)

    assert pull.strength == pytest.approx(0.24 / 0.056 - 1)


@pytest.mark.parametrize(
    ("right", "others", "flagged"),
    [(10, Tally(7, 10), True), (9, Tally(7, 10), False), (10, Tally(15, 20), False)],
)
def test_an_annotator_is_flagged_against_the_others_share_and_never_her_own(
    right: int, others: Tally, *, flagged: bool
) -> None:
    """D-960, at the boundary of 5%: against the other's 70%, 10 of 10 has a chance of 0.028.

    Nine of ten or more has a chance of 0.149, and 10 of 10 against 75% has 0.056, so neither
    is flagged. Pooled with her own answers, the share would rise to 85% and leave 10 of 10
    against 70% unflagged too.
    """
    felipe, other = PersonId(uuid.uuid4()), PersonId(uuid.uuid4())

    found = flagged_annotators({felipe: Tally(right, 10), other: others})

    assert found == ({felipe} if flagged else set())


def test_a_record_without_fields_weighs_its_two_scores_the_same() -> None:
    learned = learn(CellRecord(), PULL, ANNOTATORS)

    assert learned.value == pytest.approx((0.81 + 0.70) / 2)
