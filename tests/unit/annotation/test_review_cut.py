"""The pure rules of the review cut: its order, its parts, its group and its adjustments.

Each test arranges doubtful fields as values, cuts or adjusts them once and asserts one rule
(UC-06 V5 and V1.1, D-343, D-513, D-1021; C18 of D-1066).
"""

import dataclasses
import datetime as dt
import uuid
from collections import Counter

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.domain import (
    EnteringDoubt,
    MediumFacts,
    SequenceFacts,
    adjust_proposal,
    propose_review_batches,
    refuse_annotation_choices,
)
from pacha.shared_kernel.dtos import (
    PartitionProposal,
    PartitionRequest,
    ProposalAdjustment,
    ProposedBatch,
)
from pacha.shared_kernel.enumerations import (
    AdjustmentKind,
    BatchKind,
    FileState,
    PartitionCriterion,
    ReviewReason,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import (
    CameraId,
    CardId,
    DeploymentId,
    ObservationFieldId,
    SequenceId,
    StationId,
    SurveyId,
)
from tests.support.partition_data import filters_of
from tests.support.review_cut import SCOPE

_EPOCH = dt.datetime(2030, 1, 1, 6, tzinfo=dt.UTC)
_SPECIES = ObservationFieldId(uuid.UUID(int=101))
_COUNT = ObservationFieldId(uuid.UUID(int=102))
_NEST = ObservationFieldId(uuid.UUID(int=103))


def _sequence(number: int) -> SequenceId:
    return SequenceId(uuid.UUID(int=1000 + number))


def _facts(number: int, *, survey: int = 1) -> SequenceFacts:
    return SequenceFacts(
        sequence=_sequence(number),
        survey=SurveyId(uuid.UUID(int=survey)),
        station=StationId(uuid.UUID(int=2)),
        station_code="ST01",
        deployment=DeploymentId(uuid.UUID(int=3)),
        camera=CameraId(uuid.UUID(int=4)),
        card="ST01_R1",
        card_id=CardId(uuid.UUID(int=5)),
        captured_at=_EPOCH + dt.timedelta(days=number),
        media=(MediumFacts(FileState.AVAILABLE, is_night=False),),
        withdrawn=False,
        confidence=0.9,
    )


def _doubt(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A doubt has these parts.
    number: int,
    field: ObservationFieldId = _SPECIES,
    *,
    wait: int = 0,
    group: str | None = "birds",
    kept: bool = False,
    reason: ReviewReason = ReviewReason.FLAG,
) -> EnteringDoubt:
    """A doubt that waits ``wait`` minutes longer than one with a wait of 0."""
    return EnteringDoubt(
        sequence=_sequence(number),
        field=field,
        reason=reason,
        since=_EPOCH - dt.timedelta(minutes=wait),
        group=group,
        kept_to_coordinators=kept,
    )


def _request(
    size: int = 30, criterion: PartitionCriterion = PartitionCriterion.BY_SPECIES_GROUP
) -> PartitionRequest:
    return PartitionRequest(
        scope=SCOPE,
        period=None,
        filters=None,
        criterion=criterion,
        fields=frozenset(),
        doubt_reasons=frozenset(),
        batch_size=size,
        blind=False,
    )


def _cut(
    doubts: list[EnteringDoubt],
    facts: dict[SequenceId, SequenceFacts] | None = None,
    **request: object,
) -> list[ProposedBatch]:
    facts = facts or {doubt.sequence: _facts(doubt.sequence.int - 1000) for doubt in doubts}
    return propose_review_batches(_request().model_copy(update=request), doubts, facts)


def _sizes(batches: list[ProposedBatch]) -> list[int]:
    return [len(batch.doubtful_fields) for batch in batches]


def test_45_birds_at_a_size_of_30_give_30_and_15_with_the_longest_wait_first() -> None:
    """The doubt that waits longest leads, whatever its place in time or in the list."""
    batches = _cut([_doubt(number, wait=number) for number in range(45)])

    assert _sizes(batches) == [30, 15]
    assert batches[0].sequences[:2] == (_sequence(44), _sequence(43))
    assert batches[1].sequences[-1] == _sequence(0)


def test_a_sequence_has_waited_since_the_earliest_of_its_pairs() -> None:
    later_listed = [_doubt(2, wait=5), _doubt(1, _SPECIES), _doubt(1, _COUNT, wait=9)]

    (batch,) = _cut(later_listed)

    assert batch.sequences == (_sequence(1), _sequence(2))


def test_two_sequences_that_waited_equally_come_in_the_order_of_their_identifiers() -> None:
    (batch,) = _cut([_doubt(2), _doubt(1)])

    assert batch.sequences == (_sequence(1), _sequence(2))


def test_the_pairs_of_one_sequence_stay_together_and_close_the_batch_before_them() -> None:
    """29 sequences with one doubt and a thirtieth with two give 29 and 2 at a size of 30."""
    singles = [_doubt(number, wait=100 - number) for number in range(29)]
    pair = [_doubt(29, _SPECIES), _doubt(29, _COUNT)]

    batches = _cut(singles + pair)

    assert _sizes(batches) == [29, 2]
    assert batches[1].sequences == (_sequence(29),)
    assert batches[1].fields == {_SPECIES, _COUNT}


def test_only_a_sequence_with_more_doubts_than_the_size_is_parted() -> None:
    """Three doubts of one sequence at a size of 2 give 2 and 1, and the next one joins the 1."""
    three = [_doubt(1, field, wait=9) for field in (_SPECIES, _COUNT, _NEST)]

    parted = _cut(three, batch_size=2)
    joined = _cut([*three, _doubt(2)], batch_size=2)

    assert _sizes(parted) == [2, 1]
    assert _sizes(joined) == [2, 2]
    assert joined[1].sequences == (_sequence(1), _sequence(2))


def test_the_named_groups_come_first_then_no_group_then_the_fields_kept_to_coordinators() -> None:
    doubts = [
        _doubt(1, _NEST, kept=True, group="birds"),
        _doubt(2, group=None),
        _doubt(3, group="small mammals"),
        _doubt(4, group="birds"),
    ]

    batches = _cut(doubts)

    assert [(b.species_group, b.sequences) for b in batches] == [
        ("birds", (_sequence(4),)),
        ("small mammals", (_sequence(3),)),
        (None, (_sequence(2),)),
        ("birds", (_sequence(1),)),
    ]
    assert batches[3].fields == {_NEST}
    assert len({b.key for b in batches}) == len(batches)


def test_each_batch_keeps_to_one_survey() -> None:
    doubts = [_doubt(1), _doubt(2)]
    facts = {_sequence(1): _facts(1, survey=1), _sequence(2): _facts(2, survey=2)}

    batches = _cut(doubts, facts)

    assert [(b.survey.int, b.sequences) for b in batches] == [
        (1, (_sequence(1),)),
        (2, (_sequence(2),)),
    ]


def test_a_cut_by_survey_ignores_the_species_groups() -> None:
    (batch,) = _cut(
        [_doubt(1, group="birds"), _doubt(2, group=None)],
        criterion=PartitionCriterion.BY_SURVEY,
    )

    assert batch.species_group is None
    assert _sizes([batch]) == [2]


def test_a_review_batch_carries_no_proposal_and_takes_its_figures_from_its_sequences() -> None:
    (batch,) = _cut([_doubt(1), _doubt(2, _COUNT)])

    assert (batch.kind, batch.carries_proposals, batch.blind, batch.priority) == (
        BatchKind.REVIEW,
        False,
        False,
        None,
    )
    assert (batch.period.start, batch.period.end) == (dt.date(2030, 1, 2), dt.date(2030, 1, 3))
    assert batch.card_or_station is None


@given(
    doubts=st.lists(
        st.builds(
            _doubt,
            st.integers(0, 8),
            st.sampled_from([_SPECIES, _COUNT, _NEST]),
            wait=st.integers(0, 3),
            group=st.sampled_from(["birds", "small mammals", None]),
            kept=st.booleans(),
        ),
        unique_by=lambda doubt: (doubt.sequence, doubt.field),
        max_size=27,
    ),
    size=st.integers(1, 6),
)
def test_each_doubt_sits_in_one_batch_of_its_group_that_never_passes_the_size(
    doubts: list[EnteringDoubt], size: int
) -> None:
    batches = _cut(doubts, {_sequence(n): _facts(n) for n in range(9)}, batch_size=size)

    by_pair = {(d.sequence, d.field): d for d in doubts}
    held = [(view.sequence, view.field) for b in batches for view in b.doubtful_fields]
    assert Counter(held) == Counter(by_pair.keys())
    for batch in batches:
        inside = [by_pair[view.sequence, view.field] for view in batch.doubtful_fields]
        assert 0 < len(inside) <= size
        assert len({d.kept_to_coordinators for d in inside}) == 1
        assert len({d.field for d in inside if d.kept_to_coordinators}) <= 1
        if batch.species_group is not None:
            assert {d.group for d in inside} == {batch.species_group}


def _adjusted(
    batches: list[ProposedBatch],
    kind: AdjustmentKind,
    keys: tuple[str, ...],
    *sequences: SequenceId,
) -> tuple[ProposedBatch, ...]:
    proposal = PartitionProposal(
        batches=tuple(batches), sequences_entering=0, left_out=(), model_unproven=False
    )
    adjustment = ProposalAdjustment(
        kind=kind,
        batches=keys,
        sequences=sequences,
        difficulty=None,
        warning_confirmed=False,
    )
    facts = {_sequence(n): _facts(n) for n in range(10)}
    return adjust_proposal(proposal, adjustment, facts).batches


def _doubts_of(
    batches: tuple[ProposedBatch, ...],
) -> Counter[tuple[SequenceId, ObservationFieldId]]:
    return Counter((v.sequence, v.field) for b in batches for v in b.doubtful_fields)


def _two_groups() -> list[ProposedBatch]:
    return _cut(
        [
            _doubt(1, group="birds"),
            _doubt(2, group="birds"),
            _doubt(3, group="small mammals"),
        ]
    )


def test_a_split_of_a_review_batch_sends_each_doubt_with_its_sequence() -> None:
    before = _cut(
        [_doubt(1), _doubt(2, _COUNT), _doubt(3, group="small mammals")],
    )

    after = _adjusted(before, AdjustmentKind.SPLIT, (before[0].key,), _sequence(2))

    assert _doubts_of(after) == _doubts_of(tuple(before))
    assert [(b.sequences, b.species_group) for b in after] == [
        ((_sequence(1),), "birds"),
        ((_sequence(2),), "birds"),
        ((_sequence(3),), "small mammals"),
    ]
    assert [b.fields for b in after] == [{_SPECIES}, {_COUNT}, {_SPECIES}]
    assert not after[1].carries_proposals


def test_a_move_between_two_groups_keeps_every_doubt_and_leaves_the_target_without_group() -> None:
    before = _two_groups()

    after = _adjusted(before, AdjustmentKind.MOVE, (before[0].key, before[1].key), _sequence(1))

    assert _doubts_of(after) == _doubts_of(tuple(before))
    assert [(b.species_group, len(b.doubtful_fields)) for b in after] == [("birds", 1), (None, 2)]


def test_a_merge_of_one_group_keeps_it_and_a_merge_of_two_shows_none() -> None:
    birds = _cut([_doubt(1), _doubt(2)], batch_size=1)
    mixed = _two_groups()

    (of_birds,) = _adjusted(birds, AdjustmentKind.MERGE, tuple(b.key for b in birds))
    (of_both,) = _adjusted(mixed, AdjustmentKind.MERGE, tuple(b.key for b in mixed))

    assert (of_birds.species_group, of_both.species_group) == ("birds", None)
    assert _doubts_of((of_birds,)) == _doubts_of(tuple(birds))
    assert _doubts_of((of_both,)) == _doubts_of(tuple(mixed))


@pytest.mark.parametrize(
    ("kind", "moved"),
    [(AdjustmentKind.MERGE, ()), (AdjustmentKind.MOVE, (_sequence(1),))],
)
def test_a_sequence_that_two_joined_batches_share_is_listed_once(
    kind: AdjustmentKind, moved: tuple[SequenceId, ...]
) -> None:
    """The species of one animal and the count of another may put a sequence in two groups."""
    before = _cut(
        [
            _doubt(1, _SPECIES, group="birds"),
            _doubt(2, _COUNT, group="birds"),
            _doubt(1, _COUNT, group="small mammals"),
            _doubt(3, _SPECIES, group="small mammals"),
        ]
    )

    after = _adjusted(before, kind, (before[0].key, before[1].key), *moved)

    listed = Counter(sequence for batch in after for sequence in batch.sequences)
    assert listed == Counter({_sequence(number): 1 for number in (1, 2, 3)})
    assert _doubts_of(after) == _doubts_of(tuple(before))


def test_a_review_batch_has_no_priority_even_over_ranked_sequences() -> None:
    """Experts take review batches by what waits, so no rank of a prioritised set orders them."""
    facts = {_sequence(n): dataclasses.replace(_facts(n), rank=n) for n in (1, 2)}

    before = _cut([_doubt(1), _doubt(2)], facts, batch_size=1)
    proposal = PartitionProposal(
        batches=tuple(before), sequences_entering=2, left_out=(), model_unproven=False
    )
    merge = ProposalAdjustment(
        kind=AdjustmentKind.MERGE,
        batches=tuple(batch.key for batch in before),
        sequences=(),
        difficulty=None,
        warning_confirmed=False,
    )
    (merged,) = adjust_proposal(proposal, merge, facts).batches

    assert [batch.priority for batch in (*before, merged)] == [None, None, None]


def test_a_move_of_a_review_batch_needs_no_warning_about_days() -> None:
    """A batch cut by wait spans any days, so days that cross are no sign of a mistake."""
    before = _cut(
        [_doubt(1, wait=9), _doubt(5, wait=8), _doubt(2, wait=2), _doubt(6, wait=1)],
        batch_size=2,
    )

    after = _adjusted(before, AdjustmentKind.MOVE, (before[0].key, before[1].key), _sequence(1))

    assert after[1].sequences == (_sequence(1), _sequence(2), _sequence(6))


@pytest.mark.parametrize(
    ("change", "location"),
    [
        ({"filters": filters_of(species="deer")}, "filters"),
        ({"blind": True}, "blind"),
        ({"narrowed_to": frozenset()}, "narrowed_to"),
        ({"criterion": PartitionCriterion.BY_CARD}, "criterion"),
    ],
)
def test_a_review_request_refuses_a_choice_of_an_annotation_partition(
    change: dict[str, object], location: str
) -> None:
    with pytest.raises(InvalidInputError) as refused:
        refuse_annotation_choices(_request().model_copy(update=change))

    assert refused.value.location == location


def test_a_review_request_takes_filters_that_narrow_nothing() -> None:
    empty = filters_of()

    refuse_annotation_choices(_request().model_copy(update={"filters": empty}))
