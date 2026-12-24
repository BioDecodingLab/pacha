"""The rules that shape a proposal: the bands, the causes left out, the cut and the adjustments.

Each rule is a pure function of the facts that Media and the Field register give, so these tests
run with no file (UC-06 main flow, V1 and E1; D-500, D-981, D-328).
"""

import datetime as dt
import uuid
from collections.abc import Callable
from contextlib import nullcontext

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.domain import (
    NIGHT_MEDIA,
    SET_BY_COORDINATOR,
    UNCERTAIN_MODELS,
    MediumFacts,
    SequenceFacts,
    adjust_proposal,
    confidence_band,
    count_left_out,
    day_or_night,
    difficulty_of_sequence,
    estimate_difficulty,
    left_out_reason,
    night_share,
    passes_filters,
    propose_batches,
    refuse_unjudgeable_filters,
)
from pacha.shared_kernel.dtos import (
    PartitionProposal,
    PartitionRequest,
    Period,
    ProposalAdjustment,
    ProposedBatch,
)
from pacha.shared_kernel.enumerations import (
    AdjustmentKind,
    BatchDifficulty,
    BatchKind,
    ConfidenceBand,
    DayOrNight,
    FileState,
    LeftOutReason,
    PartitionCriterion,
    ScopeLevel,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import (
    CameraId,
    CardId,
    DeploymentId,
    ObservationFieldId,
    PartitionLockId,
    SequenceId,
    StationId,
    SurveyId,
)
from tests.support.annotation import station_scope
from tests.support.partition_data import FIRST_DAY, filters_of, named, request_of

_LOCK = PartitionLockId(uuid.UUID(int=7))
_SPECIES = ObservationFieldId(uuid.UUID(int=1))
_MEDIUM_DAY = MediumFacts(FileState.AVAILABLE, is_night=False)
_MEDIUM_NIGHT = MediumFacts(FileState.AVAILABLE, is_night=True)
_MEDIUM_NO_TIME = MediumFacts(FileState.AVAILABLE, is_night=None)


def _facts(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A sequence has these parts.
    number: int,
    *,
    card: str = "C1",
    station: str = "S1",
    camera: int = 1,
    minutes: int | None = None,
    media: tuple[MediumFacts, ...] = (_MEDIUM_DAY,),
    confidence: float | None = None,
    withdrawn: bool = False,
    rank: int | None = None,
) -> SequenceFacts:
    return SequenceFacts(
        sequence=SequenceId(uuid.UUID(int=1000 + number)),
        survey=SurveyId(uuid.UUID(int=26)),
        station=StationId(named("station", station)),
        station_code=station,
        deployment=DeploymentId(named("deployment", station)),
        camera=CameraId(uuid.UUID(int=camera)),
        card=card,
        card_id=CardId(named("card", card)),
        captured_at=FIRST_DAY + dt.timedelta(minutes=number if minutes is None else minutes),
        media=media,
        withdrawn=withdrawn,
        confidence=confidence,
        rank=rank,
    )


def _request(
    *,
    size: int = 100,
    criterion: PartitionCriterion = PartitionCriterion.BY_CARD,
    blind: bool = False,
) -> PartitionRequest:
    return request_of(
        station_scope(StationId(named("station", "S1"))),
        frozenset({_SPECIES}),
        size=size,
        criterion=criterion,
        blind=blind,
    )


def _asked(sequences: list[SequenceFacts]) -> dict[SequenceId, frozenset[ObservationFieldId]]:
    return {f.sequence: frozenset({_SPECIES}) for f in sequences}


def _cut(
    sequences: list[SequenceFacts], request: PartitionRequest | None = None
) -> list[ProposedBatch]:
    return propose_batches(request or _request(), sequences, lock=_LOCK, asked_in=_asked(sequences))


@pytest.mark.parametrize(
    ("confidence", "band"),
    [
        (None, ConfidenceBand.WITHOUT_PROPOSAL),
        (0.0, ConfidenceBand.VERY_UNSURE),
        (0.49, ConfidenceBand.VERY_UNSURE),
        (0.5, ConfidenceBand.UNSURE),
        (0.79, ConfidenceBand.UNSURE),
        (0.8, ConfidenceBand.SURE),
        (1.0, ConfidenceBand.SURE),
    ],
)
def test_confidence_falls_in_the_band_of_its_edges(
    confidence: float | None, band: ConfidenceBand
) -> None:
    """A confidence of 0 is very unsure, and only a sequence with none is without a proposal."""
    assert confidence_band(confidence) is band


def test_a_medium_with_no_usable_time_counts_as_neither_day_nor_night() -> None:
    """The night share leaves such media out, so 20 night media of 88 timed give 20 over 88."""
    timed = [_facts(n, media=(_MEDIUM_NIGHT if n < 20 else _MEDIUM_DAY,)) for n in range(88)]
    untimed = [_facts(100 + n, media=(_MEDIUM_NO_TIME,)) for n in range(12)]
    assert night_share([*timed, *untimed]) == pytest.approx(20 / 88)
    assert day_or_night(untimed[0]) is None


def test_a_sequence_is_night_when_half_of_its_timed_media_are() -> None:
    """Two night media and two day media make a night sequence; one in three does not."""
    half = _facts(1, media=(_MEDIUM_NIGHT, _MEDIUM_NIGHT, _MEDIUM_DAY, _MEDIUM_DAY))
    third = _facts(2, media=(_MEDIUM_NIGHT, _MEDIUM_DAY, _MEDIUM_DAY))
    assert day_or_night(half) is DayOrNight.NIGHT
    assert day_or_night(third) is DayOrNight.DAY


def test_difficulty_is_the_mean_of_the_night_share_and_the_unsure_share() -> None:
    """A batch of night media that no model doubts weighs by night alone, and says why."""
    night = [_facts(n, media=(_MEDIUM_NIGHT,), confidence=0.9) for n in range(4)]
    share, reasons = estimate_difficulty(night)
    assert share == pytest.approx(0.5)
    assert reasons == {NIGHT_MEDIA}
    unsure = [_facts(n, confidence=0.1) for n in range(4)]
    share, reasons = estimate_difficulty(unsure)
    assert share == pytest.approx(0.5)
    assert reasons == {UNCERTAIN_MODELS}


def test_a_reason_shows_once_its_share_reaches_exactly_one_half() -> None:
    """Two night media of four, or two very unsure sequences of four, name the cause."""
    half_night = [_facts(n, media=(_MEDIUM_NIGHT if n < 2 else _MEDIUM_DAY,)) for n in range(4)]
    share, reasons = estimate_difficulty(half_night)
    assert share == pytest.approx(0.25)
    assert reasons == {NIGHT_MEDIA}
    half_unsure = [_facts(n, confidence=0.1 if n < 2 else 0.9) for n in range(4)]
    share, reasons = estimate_difficulty(half_unsure)
    assert share == pytest.approx(0.25)
    assert reasons == {UNCERTAIN_MODELS}
    below = [_facts(n, media=(_MEDIUM_NIGHT if n < 1 else _MEDIUM_DAY,)) for n in range(4)]
    assert estimate_difficulty(below)[1] == frozenset()


@pytest.mark.parametrize(
    ("changes", "cause"),
    [
        ({"passes": False}, LeftOutReason.FILTERS_LEAVE_OUT),
        ({"held": True}, LeftOutReason.HELD_BY_OPEN_BATCH),
        ({"needs_answers": False}, LeftOutReason.EVERY_FIELD_FINAL_OR_WAITING_FOR_EXPERTS),
    ],
)
def test_a_sequence_stays_out_for_its_first_cause(
    changes: dict[str, bool], cause: LeftOutReason
) -> None:
    """Each flag alone gives its own cause."""
    arguments = {"passes": True, "held": False, "needs_answers": True} | changes
    assert left_out_reason(_facts(1), **arguments) is cause


@pytest.mark.parametrize(
    ("state", "cause"),
    [
        (FileState.UNVERIFIED, LeftOutReason.MEDIUM_UNVERIFIED_OR_UNREADABLE),
        (FileState.UNREADABLE, LeftOutReason.MEDIUM_UNVERIFIED_OR_UNREADABLE),
        (FileState.IN_THE_RECYCLE_BIN, LeftOutReason.EVERY_MEDIUM_IN_PAPELERA_OR_ERASED),
        (FileState.ERASED, LeftOutReason.EVERY_MEDIUM_IN_PAPELERA_OR_ERASED),
    ],
)
def test_the_state_of_the_media_decides_the_cause(state: FileState, cause: LeftOutReason) -> None:
    """One failed medium keeps its sequence out; so does a sequence whose every medium is gone."""
    sequence = _facts(1, media=(MediumFacts(state, is_night=False),))
    assert left_out_reason(sequence, passes=True, held=False, needs_answers=True) is cause


def test_a_lost_medium_does_not_keep_its_sequence_out() -> None:
    """A sequence annotated from its remaining media enters again (UC-06 E5)."""
    media = (MediumFacts(FileState.LOST, is_night=False), _MEDIUM_DAY)
    assert (
        left_out_reason(_facts(1, media=media), passes=True, held=False, needs_answers=True) is None
    )


def test_a_withdrawn_sequence_never_enters() -> None:
    """A coordinator's withdrawal keeps the sequence out of every partition."""
    withdrawn = _facts(1, withdrawn=True)
    assert left_out_reason(withdrawn, passes=True, held=False, needs_answers=True) is (
        LeftOutReason.WITHDRAWN
    )


def test_the_causes_come_first_to_last_and_each_sequence_counts_once() -> None:
    """A held sequence with a failed medium counts under the earlier cause only."""
    both = _facts(1, media=(MediumFacts(FileState.UNVERIFIED, is_night=False),))
    cause = left_out_reason(both, passes=True, held=True, needs_answers=True)
    groups = count_left_out([cause, LeftOutReason.WITHDRAWN, cause, None])
    assert [(g.reason, g.count) for g in groups] == [
        (LeftOutReason.HELD_BY_OPEN_BATCH, 2),
        (LeftOutReason.WITHDRAWN, 1),
    ]


def test_a_sequence_gives_each_cause_in_turn_as_the_causes_before_it_leave() -> None:
    """The docs page orders the causes: filters, held, failed medium, Papelera, withdrawn, Final.

    The sequence meets every cause except «Papelera»: its unverified medium rules out «every
    medium in Papelera or erased», because a medium has one state. Steps 1 to 3 show the
    filters, the hold and the failed medium, each once the cause before it left. Step 4 leaves
    the sequence one medium, in «Papelera», and each later step removes the cause that showed,
    so the next must show. A swap of two neighbouring causes changes one answer, except the
    failed medium and «Papelera», which no sequence meets together.
    """
    failed = MediumFacts(FileState.UNVERIFIED, is_night=False)
    gone = MediumFacts(FileState.IN_THE_RECYCLE_BIN, is_night=False)
    sequence = _facts(1, media=(failed, gone), withdrawn=True)
    steps = [
        (sequence, False, True, False, LeftOutReason.FILTERS_LEAVE_OUT),
        (sequence, True, True, False, LeftOutReason.HELD_BY_OPEN_BATCH),
        (sequence, True, False, False, LeftOutReason.MEDIUM_UNVERIFIED_OR_UNREADABLE),
        (
            _facts(1, media=(gone,), withdrawn=True),
            True,
            False,
            False,
            LeftOutReason.EVERY_MEDIUM_IN_PAPELERA_OR_ERASED,
        ),
        (_facts(1, withdrawn=True), True, False, False, LeftOutReason.WITHDRAWN),
        (_facts(1), True, False, False, LeftOutReason.EVERY_FIELD_FINAL_OR_WAITING_FOR_EXPERTS),
        (_facts(1), True, False, True, None),
    ]
    got = [
        left_out_reason(facts, passes=passes, held=held, needs_answers=needs)
        for facts, passes, held, needs, _ in steps
    ]
    assert got == [expected for *_, expected in steps]


def test_the_period_and_the_filters_narrow_the_sequences() -> None:
    """A sequence outside the period, or in another band, does not pass."""
    sure = _facts(1, confidence=0.9)
    narrow = Period(start=dt.date(2025, 1, 1), end=dt.date(2025, 12, 31))
    assert not passes_filters(sure, narrow, None)
    filters = filters_of(band=ConfidenceBand.UNSURE)
    assert not passes_filters(sure, None, filters)
    assert passes_filters(_facts(2, confidence=0.6), None, filters)


@pytest.mark.parametrize(
    ("night_marks", "confidence", "expected"),
    [
        ((False,), None, BatchDifficulty.EASY),
        ((None,), None, BatchDifficulty.EASY),
        ((False,), 0.50, BatchDifficulty.EASY),
        ((False,), 0.49, BatchDifficulty.MEDIUM),
        ((True, False, False), None, BatchDifficulty.EASY),
        ((True, True, False), None, BatchDifficulty.MEDIUM),
        ((True,), 0.50, BatchDifficulty.MEDIUM),
        ((True,), 0.49, BatchDifficulty.HARD),
    ],
)
def test_one_sequence_weighs_its_night_share_and_the_doubt_of_the_model(
    night_marks: tuple[bool | None, ...], confidence: float | None, expected: BatchDifficulty
) -> None:
    assert difficulty_of_sequence(night_marks, confidence) is expected


def test_the_difficulty_filter_keeps_the_sequences_of_its_class() -> None:
    night = _facts(1, media=(_MEDIUM_NIGHT,))
    easy = filters_of().model_copy(update={"difficulty": 1 / 6})
    medium = filters_of().model_copy(update={"difficulty": 1 / 2})

    assert not passes_filters(night, None, easy)
    assert passes_filters(night, None, medium)


def test_the_difficulty_filter_counts_the_doubt_of_the_model() -> None:
    doubted = _facts(1, media=(_MEDIUM_DAY,), confidence=0.1)
    easy = filters_of().model_copy(update={"difficulty": 1 / 6})
    medium = filters_of().model_copy(update={"difficulty": 1 / 2})

    assert not passes_filters(doubted, None, easy)
    assert passes_filters(doubted, None, medium)


@pytest.mark.parametrize(
    ("share", "refused"), [(-0.01, True), (0.0, False), (1.0, False), (1.01, True)]
)
def test_a_difficulty_filter_is_a_share_from_0_to_1(share: float, *, refused: bool) -> None:
    filters = filters_of().model_copy(update={"difficulty": share})

    with pytest.raises(InvalidInputError) if refused else nullcontext():
        refuse_unjudgeable_filters(filters)


def test_a_filter_that_waits_for_the_answers_is_refused_not_ignored() -> None:
    """The species filter needs the answers' tasks, so the partition stops on it."""
    with pytest.raises(NotImplementedError, match="species"):
        refuse_unjudgeable_filters(filters_of(species="deer"))


def test_two_hundred_sixty_sequences_at_a_size_of_one_hundred_give_100_100_60() -> None:
    """The last batch of a card keeps what is left, in the camera's order (UC-06 main.2)."""
    sequences = [_facts(n) for n in range(260)]
    batches = _cut(sequences)
    assert [len(b.sequences) for b in batches] == [100, 100, 60]
    assert [b.card_or_station for b in batches] == ["C1", "C1", "C1"]
    assert batches[0].period.end <= batches[1].period.start


def test_a_cut_by_card_keeps_each_card_apart_and_a_cut_by_station_joins_the_cameras() -> None:
    """Two cards give two batches by card, and one batch by station, in time order."""
    first = [_facts(n, card="C1", camera=1, minutes=2 * n) for n in range(5)]
    second = [_facts(10 + n, card="C2", camera=2, minutes=2 * n + 1) for n in range(5)]
    by_card = _cut([*first, *second])
    by_station = _cut([*first, *second], _request(criterion=PartitionCriterion.BY_STATION))
    assert [b.card_or_station for b in by_card] == ["C1", "C2"]
    assert [len(b.sequences) for b in by_station] == [10]
    assert len(by_station[0].cameras) == 2
    stamps = [FIRST_DAY + dt.timedelta(minutes=m) for m in range(10)]
    assert stamps == sorted(stamps)


def test_a_cut_at_random_gives_the_same_batches_every_time() -> None:
    """The order comes from the lock and the sequence, so a second read shows the same cut."""
    sequences = [_facts(n) for n in range(30)]
    request = _request(size=10, criterion=PartitionCriterion.AT_RANDOM)
    assert _cut(sequences, request) == _cut(sequences, request)
    assert [f.sequence for f in sequences] != [
        s for b in _cut(sequences, request) for s in b.sequences
    ]


def test_a_released_set_is_cut_in_rank_order_with_the_best_rank_as_priority() -> None:
    """The first batch holds the ranks 1 to 100 and takes priority 1; the fifth takes 401."""
    ranked = [_facts(n, card=f"C{n % 7}", rank=500 - n) for n in range(500)]
    scope = _request().scope.model_copy(
        update={
            "level": ScopeLevel.PRIORITISED_SET,
            "stations": frozenset(),
            "prioritised_set": named("set", "x"),
        }
    )
    request = _request().model_copy(update={"scope": scope})
    batches = _cut(ranked, request)
    assert [b.priority for b in batches] == [1, 101, 201, 301, 401]
    assert all(len(b.sequences) == 100 for b in batches)


def test_a_blind_batch_carries_no_proposals_and_a_batch_the_model_never_ran_on_has_none() -> None:
    """Blindness hides the proposals; with no confidence anywhere there is nothing to show."""
    run = [_facts(n, confidence=0.9) for n in range(3)]
    assert _cut(run)[0].carries_proposals
    assert not _cut(run, _request(blind=True))[0].carries_proposals
    assert not _cut([_facts(1)])[0].carries_proposals


def test_a_criterion_that_cuts_no_annotation_batches_is_refused() -> None:
    """Review batches are cut by species group, never an annotation partition."""
    with pytest.raises(ValueError, match="by card"):
        _cut([_facts(1)], _request(criterion=PartitionCriterion.BY_SPECIES_GROUP))


@given(count=st.integers(0, 120), size=st.integers(1, 40))
def test_a_cut_holds_every_sequence_once_and_no_batch_over_the_size(count: int, size: int) -> None:
    """Whatever the count and the size, the batches partition the sequences that enter."""
    sequences = [_facts(n) for n in range(count)]
    batches = _cut(sequences, _request(size=size))
    held = [s for b in batches for s in b.sequences]
    assert sorted(held, key=str) == sorted((f.sequence for f in sequences), key=str)
    assert all(0 < len(b.sequences) <= size for b in batches)


def _rising(index: int, total: int) -> int:
    del total  # The first sequence of the proposal holds rank 1.
    return index + 1


def _falling(index: int, total: int) -> int:
    return total - index  # The last sequence of the proposal holds rank 1, against the time order.


def _proposal_on_days(
    *days: tuple[int, ...], ranks: Callable[[int, int], int] | None = None
) -> tuple[PartitionProposal, dict[SequenceId, SequenceFacts]]:
    """Build a proposal of batches b0, b1 and so on, each sequence on the day that its batch lists.

    With ``ranks``, the sequence at position ``index`` of ``total`` in the order of the batches
    takes the rank that the function gives, as the sequences of a released set do.
    """
    total = sum(len(batch_days) for batch_days in days)
    sequences: list[SequenceFacts] = []
    batches = []
    for index, batch_days in enumerate(days):
        members = [
            _facts(
                1000 * index + n,
                card=f"C{index}",
                minutes=24 * 60 * day + n,
                rank=None if ranks is None else ranks(len(sequences) + n, total),
            )
            for n, day in enumerate(batch_days)
        ]
        sequences.extend(members)
        batches.append(
            _cut(members, _request(size=len(members)))[0].model_copy(update={"key": f"b{index}"})
        )
    proposal = PartitionProposal(
        batches=tuple(batches), sequences_entering=len(sequences), left_out=(), model_unproven=False
    )
    return proposal, {f.sequence: f for f in sequences}


def _proposal(
    sizes: tuple[int, ...], *, minutes: tuple[int, ...] | None = None, ranked: bool = False
) -> tuple[PartitionProposal, dict[SequenceId, SequenceFacts]]:
    starts = minutes or tuple(range(0, 1000, 10))[: len(sizes)]
    return _proposal_on_days(
        *(tuple(range(start, start + size)) for start, size in zip(starts, sizes, strict=True)),
        ranks=_rising if ranked else None,
    )


def _adjustment(
    kind: AdjustmentKind,
    *keys: str,
    sequences: tuple[SequenceId, ...] = (),
    difficulty: float | None = None,
    confirmed: bool = False,
) -> ProposalAdjustment:
    return ProposalAdjustment(
        kind=kind,
        batches=keys,
        sequences=sequences,
        difficulty=difficulty,
        warning_confirmed=confirmed,
    )


def test_two_batches_that_ask_the_same_fields_merge_into_one() -> None:
    """Merging 60 and 60 gives 120 sequences in time order (UC-06 V1.1)."""
    proposal, facts = _proposal((60, 60))
    merged = adjust_proposal(proposal, _adjustment(AdjustmentKind.MERGE, "b0", "b1"), facts)
    assert [len(b.sequences) for b in merged.batches] == [120]
    stamps = [facts[s].captured_at for s in merged.batches[0].sequences]
    assert stamps == sorted(stamps)


def test_batches_that_differ_in_fields_or_blindness_do_not_merge() -> None:
    """A mix of blind and open batches is refused with its reason (D-513)."""
    proposal, facts = _proposal((3, 3))
    blind = proposal.batches[1].model_copy(update={"blind": True})
    mixed = proposal.model_copy(update={"batches": (proposal.batches[0], blind)})
    with pytest.raises(InvalidInputError, match="both blind or both not"):
        adjust_proposal(mixed, _adjustment(AdjustmentKind.MERGE, "b0", "b1"), facts)


def test_a_difficulty_of_her_own_survives_a_later_move() -> None:
    """The reasons carry her mark, so a move recalculates every figure but the difficulty."""
    proposal, facts = _proposal((6, 6), minutes=(0, 10))
    set_hard = adjust_proposal(
        proposal, _adjustment(AdjustmentKind.OVERRIDE_DIFFICULTY, "b0", difficulty=0.9), facts
    )
    assert set_hard.batches[0].difficulty_reasons == {SET_BY_COORDINATOR}
    moving = set_hard.batches[0].sequences[:2]
    moved = adjust_proposal(
        set_hard,
        _adjustment(AdjustmentKind.MOVE, "b0", "b1", sequences=moving, confirmed=True),
        facts,
    )
    assert moved.batches[0].difficulty == 0.9
    assert [len(b.sequences) for b in moved.batches] == [4, 8]


def test_a_move_that_crosses_the_days_waits_for_her_confirmation() -> None:
    """Unconfirmed, the proposal comes back unchanged; confirmed, the move applies."""
    proposal, facts = _proposal((10, 10), minutes=(0, 10))
    moving = proposal.batches[0].sequences[:2]
    asked = _adjustment(AdjustmentKind.MOVE, "b0", "b1", sequences=moving)
    assert adjust_proposal(proposal, asked, facts) == proposal
    confirmed = _adjustment(AdjustmentKind.MOVE, "b0", "b1", sequences=moving, confirmed=True)
    moved = adjust_proposal(proposal, confirmed, facts)
    assert [len(b.sequences) for b in moved.batches] == [8, 12]


def test_a_move_never_empties_a_batch_and_names_only_its_own_sequences() -> None:
    """Moving every sequence, or a sequence of another batch, is refused."""
    proposal, facts = _proposal((3, 3))
    everything = _adjustment(
        AdjustmentKind.MOVE, "b0", "b1", sequences=proposal.batches[0].sequences, confirmed=True
    )
    with pytest.raises(InvalidInputError, match="never leaves a batch empty"):
        adjust_proposal(proposal, everything, facts)
    foreign = _adjustment(
        AdjustmentKind.MOVE, "b0", "b1", sequences=proposal.batches[1].sequences[:1], confirmed=True
    )
    with pytest.raises(InvalidInputError, match="sequences of the batch they leave"):
        adjust_proposal(proposal, foreign, facts)


def test_a_split_makes_two_batches_and_a_batch_the_proposal_lacks_is_refused() -> None:
    """A split names a part of the batch; a key that is not in the proposal fails."""
    proposal, facts = _proposal((6,))
    part = proposal.batches[0].sequences[:2]
    split = adjust_proposal(
        proposal, _adjustment(AdjustmentKind.SPLIT, "b0", sequences=part), facts
    )
    assert [len(b.sequences) for b in split.batches] == [4, 2]
    with pytest.raises(InvalidInputError, match="lacks"):
        adjust_proposal(proposal, _adjustment(AdjustmentKind.MERGE, "b0", "nope"), facts)
    with pytest.raises(InvalidInputError, match="a part of the batch"):
        adjust_proposal(
            proposal,
            _adjustment(AdjustmentKind.SPLIT, "b0", sequences=proposal.batches[0].sequences),
            facts,
        )


@pytest.mark.parametrize("named", [(), ("b0", "nope")], ids=["no batch", "a key it lacks"])
def test_a_refused_adjustment_names_its_input_without_the_refused_key(
    named: tuple[str, ...],
) -> None:
    proposal, facts = _proposal((6,))

    with pytest.raises(InvalidInputError) as refused:
        adjust_proposal(proposal, _adjustment(AdjustmentKind.MERGE, *named), facts)

    assert refused.value.location == "adjustment"
    assert "nope" not in str(refused.value)


def test_a_move_gives_each_batch_the_best_rank_among_its_sequences() -> None:
    """Ranks 1 to 20 cut by 10: moving rank 1 makes the priorities 2 and 1 in place of 1 and 11."""
    proposal, facts = _proposal((10, 10), ranked=True)
    assert [b.priority for b in proposal.batches] == [1, 11]
    moving = proposal.batches[0].sequences[:1]
    moved = adjust_proposal(
        proposal,
        _adjustment(AdjustmentKind.MOVE, "b0", "b1", sequences=moving, confirmed=True),
        facts,
    )
    assert [b.priority for b in moved.batches] == [2, 1]


def test_a_split_gives_the_offcut_and_the_rest_the_best_rank_of_their_own() -> None:
    """Ranks 1 to 3 split from ranks 1 to 10 take priority 1; the seven left take 4 (UC-06 V1.2)."""
    proposal, facts = _proposal((10, 10), ranked=True)
    part = proposal.batches[0].sequences[:3]
    split = adjust_proposal(
        proposal, _adjustment(AdjustmentKind.SPLIT, "b0", sequences=part), facts
    )
    assert [(b.key, b.priority) for b in split.batches] == [("b0", 4), ("b0-split", 1), ("b1", 11)]


def test_a_merge_gives_the_batch_the_best_rank_whichever_batch_is_named_first() -> None:
    """Merging the batch of ranks 11 to 20 into the one of ranks 1 to 10 gives priority 1."""
    proposal, facts = _proposal((10, 10), ranked=True)
    merged = adjust_proposal(proposal, _adjustment(AdjustmentKind.MERGE, "b1", "b0"), facts)
    assert [b.priority for b in merged.batches] == [1]


def test_a_batch_cut_from_no_released_set_keeps_no_priority_through_an_adjustment() -> None:
    """Without ranks, a move leaves the priority empty in both batches."""
    proposal, facts = _proposal((6, 6), minutes=(0, 10))
    moving = proposal.batches[0].sequences[:2]
    moved = adjust_proposal(
        proposal,
        _adjustment(AdjustmentKind.MOVE, "b0", "b1", sequences=moving, confirmed=True),
        facts,
    )
    assert [b.priority for b in moved.batches] == [None, None]


def test_two_batches_that_share_one_end_day_after_a_move_do_not_cross() -> None:
    """The first ends on day 1 and the second starts on day 1: no reach into the other's days."""
    proposal, facts = _proposal_on_days((0, 1, 1), (2, 3))
    moving = proposal.batches[0].sequences[-1:]
    moved = adjust_proposal(
        proposal, _adjustment(AdjustmentKind.MOVE, "b0", "b1", sequences=moving), facts
    )
    assert [len(b.sequences) for b in moved.batches] == [2, 3]


def test_a_move_between_batches_that_already_cross_needs_no_warning() -> None:
    """Days 0 to 9 and 5 to 14 crossed before the move, so she confirms nothing new."""
    proposal, facts = _proposal_on_days(tuple(range(10)), tuple(range(5, 15)))
    moving = proposal.batches[0].sequences[:1]
    moved = adjust_proposal(
        proposal, _adjustment(AdjustmentKind.MOVE, "b0", "b1", sequences=moving), facts
    )
    assert [len(b.sequences) for b in moved.batches] == [9, 11]


@pytest.mark.parametrize("difficulty", [None, -0.01, 1.01])
def test_a_difficulty_of_her_own_outside_zero_to_one_is_refused(difficulty: float | None) -> None:
    """A share below 0 or above 1, or none at all, names no difficulty."""
    proposal, facts = _proposal((3,))
    with pytest.raises(InvalidInputError, match="from 0 to 1"):
        adjust_proposal(
            proposal,
            _adjustment(AdjustmentKind.OVERRIDE_DIFFICULTY, "b0", difficulty=difficulty),
            facts,
        )


@pytest.mark.parametrize("difficulty", [0.0, 1.0])
def test_a_difficulty_of_her_own_at_either_edge_is_kept(difficulty: float) -> None:
    """The edges 0 and 1 are shares, and the batch keeps the figure she set."""
    proposal, facts = _proposal((3,))
    set_edge = adjust_proposal(
        proposal,
        _adjustment(AdjustmentKind.OVERRIDE_DIFFICULTY, "b0", difficulty=difficulty),
        facts,
    )
    assert set_edge.batches[0].difficulty == difficulty


def test_two_splits_of_one_batch_keep_every_key_unique_and_every_sequence_once() -> None:
    """The second offcut takes a key that no batch holds, so naming it reaches that batch alone."""
    proposal, facts = _proposal((6,))
    first = adjust_proposal(
        proposal,
        _adjustment(AdjustmentKind.SPLIT, "b0", sequences=proposal.batches[0].sequences[:2]),
        facts,
    )
    second = adjust_proposal(
        first,
        _adjustment(AdjustmentKind.SPLIT, "b0", sequences=first.batches[0].sequences[:1]),
        facts,
    )
    assert [b.key for b in second.batches] == ["b0", "b0-split-2", "b0-split"]
    overridden = adjust_proposal(
        second,
        _adjustment(AdjustmentKind.OVERRIDE_DIFFICULTY, "b0-split", difficulty=0.9),
        facts,
    )
    held = [s for b in overridden.batches for s in b.sequences]
    assert sorted(held, key=str) == sorted(facts, key=str)
    assert [b.difficulty_reasons == {SET_BY_COORDINATOR} for b in overridden.batches] == [
        False,
        False,
        True,
    ]


@given(
    steps=st.lists(
        st.tuples(
            st.sampled_from(list(AdjustmentKind)),
            st.integers(0, 9),
            st.integers(0, 9),
            st.integers(0, 9),
        ),
        max_size=14,
    )
)
def test_a_chain_of_adjustments_keeps_every_key_unique_and_every_sequence_once(
    steps: list[tuple[AdjustmentKind, int, int, int]],
) -> None:
    """Whatever the merges, moves, splits and difficulties she chains, no key repeats.

    The ranks fall as the days rise, so the best rank of a batch is never its first sequence's.
    """
    proposal, facts = _proposal_on_days(
        (0, 1, 2, 3, 4, 5), (0, 1, 2, 3, 4, 5), (2, 3, 4, 5, 6, 7), ranks=_falling
    )
    for kind, first, second, count in steps:
        batches = proposal.batches
        one = batches[first % len(batches)]
        other = batches[(first + 1 + second % max(len(batches) - 1, 1)) % len(batches)]
        part = one.sequences[: 1 + count % max(len(one.sequences) - 1, 1)]
        try:
            proposal = adjust_proposal(
                proposal,
                _adjustment(
                    kind,
                    *(
                        (one.key, other.key)
                        if kind in {AdjustmentKind.MERGE, AdjustmentKind.MOVE}
                        else (one.key,)
                    ),
                    sequences=part if kind in {AdjustmentKind.MOVE, AdjustmentKind.SPLIT} else (),
                    difficulty=count / 9,
                    confirmed=True,
                ),
                facts,
            )
        except ValueError:
            # A step that the rules refuse leaves the proposal as it was; the rest of the chain
            # still has to hold (UC-06 V1.1).
            continue
        keys = [b.key for b in proposal.batches]
        held = [s for b in proposal.batches for s in b.sequences]
        assert len(set(keys)) == len(keys)
        assert sorted(held, key=str) == sorted(facts, key=str)
        assert [b.priority for b in proposal.batches] == [
            min(facts[s].rank or 0 for s in b.sequences) for b in proposal.batches
        ]


@given(moved=st.integers(1, 5))
def test_a_move_keeps_every_sequence_in_one_batch(moved: int) -> None:
    """Whatever number moves, the proposal still holds each sequence once."""
    proposal, facts = _proposal((6, 6), minutes=(0, 10))
    moving = proposal.batches[0].sequences[:moved]
    result = adjust_proposal(
        proposal,
        _adjustment(AdjustmentKind.MOVE, "b0", "b1", sequences=moving, confirmed=True),
        facts,
    )
    held = [s for b in result.batches for s in b.sequences]
    assert sorted(held, key=str) == sorted(facts, key=str)


def test_an_annotation_kind_marks_every_proposed_batch() -> None:
    """The cut proposes annotation batches only, with no doubtful field."""
    batches = _cut([_facts(1)])
    assert [b.kind for b in batches] == [BatchKind.ANNOTATION]
    assert batches[0].doubtful_fields == ()
