"""Unit tests of the rules of Consult sequences: carried filters, matches, order and field views.

The rules are pure, so each test builds the few facts that its rule reads and asserts the result
(UC-52, D-744, D-1018).
"""

import datetime as dt
import uuid
from dataclasses import replace

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.consult_reads import (
    GivenAnswer,
    MembershipRow,
    ProposalRow,
    QueueRow,
    SequenceField,
)
from pacha.annotation.consulting import (
    SCOPE_ITSELF,
    Listed,
    MediumDescription,
    SequenceDescription,
    answer_text,
    answers_agree,
    best_proposal,
    doubts_of,
    field_view,
    field_views,
    fields_with_authors,
    history_of,
    holding_of,
    holdings_of,
    listed_from,
    listing_in_order,
    matches,
    merged_state,
    most_restrictive,
    narrowing_of_queue,
    proposal_summaries,
    set_filters,
    uncarried_filters,
)
from pacha.shared_kernel.dtos import FieldStateLine, FieldView, ProposalSummary
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    AnswerState,
    ConfidenceBand,
    DayOrNight,
    FieldState,
    FileState,
    HistoryEvent,
    PartitionKind,
    ReviewHolding,
    ReviewReason,
    SequenceOrder,
    SequenceWhere,
)
from pacha.shared_kernel.identifiers import (
    BatchId,
    CardId,
    FieldOfASequenceId,
    FieldValueId,
    InferenceRunId,
    MediaId,
    ModelId,
    ObservationFieldId,
    ObservationId,
    PersonId,
    SequenceId,
)
from tests.support.consult_scene import (
    CAMERA,
    CARD,
    DEPLOYMENT,
    IMPORTER,
    NO_FILTERS,
    STATION,
)

NOON = dt.datetime(2030, 1, 7, 12, 0, tzinfo=dt.UTC)
FIELD = ObservationFieldId(uuid.UUID(int=31))
COORDINATOR = PersonId(uuid.UUID(int=41))
RUN = InferenceRunId(uuid.UUID(int=71))


def _listed(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A listed sequence has these parts.
    *,
    code: str = "INV01_R1-0001",
    minute: int = 0,
    confidence: float | None = 0.9,
    night: bool = False,
    open_batch: BatchId | None = None,
    closed_batch: BatchId | None = None,
    doubtful: bool = False,
    answered_by: frozenset[PersonId] = frozenset(),
    missing: int = 0,
    state: FileState = FileState.AVAILABLE,
) -> Listed:
    description = SequenceDescription(
        sequence=SequenceId(uuid.uuid4()),
        code=code,
        station=STATION,
        camera=CAMERA,
        deployment=DEPLOYMENT,
        card=CARD,
        captured_at=NOON + dt.timedelta(minutes=minute),
        media=(MediumDescription(MediaId(uuid.uuid4()), state, is_night=night),),
        confidence=confidence,
        imported_at=NOON,
        imported_by=IMPORTER,
    )
    return Listed(
        description=description,
        best_proposal=None,
        field_states=(),
        open_batch=open_batch,
        batches=frozenset(each for each in (open_batch, closed_batch) if each is not None),
        doubtful_fields=frozenset({FIELD}) if doubtful else frozenset(),
        answered_by=answered_by,
        individually_identified=False,
        answers_missing=missing,
    )


def test_a_partition_carries_in_no_batch_for_annotation_and_doubtful_fields_for_review() -> None:
    free = NO_FILTERS.model_copy(update={"where": SequenceWhere.IN_NO_BATCH})
    doubtful = NO_FILTERS.model_copy(update={"where": SequenceWhere.WITH_DOUBTFUL_FIELDS})

    assert uncarried_filters(free, PartitionKind.ANNOTATION_BATCHES) == []
    assert uncarried_filters(free, PartitionKind.REVIEW_BATCHES) == ["where"]
    assert uncarried_filters(doubtful, PartitionKind.REVIEW_BATCHES) == []
    assert uncarried_filters(doubtful, PartitionKind.ANNOTATION_BATCHES) == ["where"]


def test_a_partition_carries_no_code_card_batch_or_person_and_names_them_in_a_fixed_order() -> None:
    filters = NO_FILTERS.model_copy(
        update={
            "answered_by": COORDINATOR,
            "batch": BatchId(uuid.uuid4()),
            "card": CARD,
            "code": "INV01_R1-0001",
            "where": SequenceWhere.IN_OPEN_ANNOTATION_BATCH,
        }
    )

    assert uncarried_filters(filters, PartitionKind.REVIEW_BATCHES) == [
        "code",
        "card",
        "batch",
        "where",
        "answered_by",
    ]
    assert uncarried_filters(NO_FILTERS, PartitionKind.REVIEW_BATCHES) == []


def _with_media(listed: Listed, *states: FileState) -> Listed:
    """Give a listed sequence one medium in each of these file states, in this order."""
    media = tuple(
        MediumDescription(MediaId(uuid.uuid4()), state, is_night=False) for state in states
    )
    return replace(listed, description=replace(listed.description, media=media))


@pytest.mark.parametrize(
    ("where", "listed", "expected"),
    [
        (SequenceWhere.IN_OPEN_ANNOTATION_BATCH, _listed(open_batch=BatchId(uuid.uuid4())), True),
        (SequenceWhere.IN_OPEN_ANNOTATION_BATCH, _listed(), False),
        (
            SequenceWhere.IN_OPEN_ANNOTATION_BATCH,
            _listed(closed_batch=BatchId(uuid.uuid4())),
            False,
        ),
        (SequenceWhere.IN_NO_BATCH, _listed(), True),
        (SequenceWhere.IN_NO_BATCH, _listed(closed_batch=BatchId(uuid.uuid4())), True),
        (SequenceWhere.IN_NO_BATCH, _listed(open_batch=BatchId(uuid.uuid4())), False),
        (SequenceWhere.WITH_DOUBTFUL_FIELDS, _listed(doubtful=True), True),
        (SequenceWhere.WITH_DOUBTFUL_FIELDS, _listed(), False),
        (SequenceWhere.WITH_MEDIUM_UNVERIFIED, _listed(state=FileState.UNVERIFIED), True),
        (
            SequenceWhere.WITH_MEDIUM_UNVERIFIED,
            _with_media(_listed(), FileState.AVAILABLE, FileState.UNVERIFIED),
            True,
        ),
        (SequenceWhere.WITH_MEDIUM_UNVERIFIED, _listed(state=FileState.UNREADABLE), True),
        (SequenceWhere.WITH_MEDIUM_UNVERIFIED, _listed(state=FileState.ERASED), False),
    ],
)
def test_where_reads_the_batch_the_queue_and_the_state_of_the_media(
    where: SequenceWhere, listed: Listed, *, expected: bool
) -> None:
    assert matches(NO_FILTERS.model_copy(update={"where": where}), listed) is expected


def test_the_other_filters_read_the_camera_the_card_the_code_the_batch_and_who_answered() -> None:
    batch = BatchId(uuid.uuid4())
    listed = replace(
        _listed(code="INV01_R1-0007", answered_by=frozenset({COORDINATOR}), night=True),
        batches=frozenset({batch}),
    )
    inner = NO_FILTERS.partition_filters

    def passes(**changes: object) -> bool:
        return matches(NO_FILTERS.model_copy(update=changes), listed)

    assert passes(code=" inv01_r1-0007 ")
    assert not passes(code="INV01_R1-0008")
    assert passes(card=CARD)
    assert not passes(card=uuid.uuid4())
    assert passes(batch=batch)
    assert not passes(batch=BatchId(uuid.uuid4()))
    assert passes(answered_by=COORDINATOR)
    assert not passes(answered_by=PersonId(uuid.uuid4()))
    assert passes(partition_filters=inner.model_copy(update={"camera": CAMERA}))
    assert not passes(partition_filters=inner.model_copy(update={"camera": uuid.uuid4()}))
    assert passes(partition_filters=inner.model_copy(update={"day_or_night": DayOrNight.NIGHT}))
    assert not passes(partition_filters=inner.model_copy(update={"day_or_night": DayOrNight.DAY}))
    assert not passes(partition_filters=inner.model_copy(update={"individually_identified": True}))


@pytest.mark.parametrize(
    ("confidence", "band"),
    [
        (0.3, ConfidenceBand.VERY_UNSURE),
        (0.5, ConfidenceBand.UNSURE),
        (0.8, ConfidenceBand.SURE),
        (None, ConfidenceBand.WITHOUT_PROPOSAL),
    ],
)
def test_the_confidence_band_filter_follows_the_bands_of_the_partition(
    confidence: float | None, band: ConfidenceBand
) -> None:
    listed = _listed(confidence=confidence)
    inner = NO_FILTERS.partition_filters

    for other in ConfidenceBand:
        filters = NO_FILTERS.model_copy(
            update={"partition_filters": inner.model_copy(update={"confidence_band": other})}
        )
        assert matches(filters, listed) is (other is band)


def test_the_filter_that_leaves_out_the_most_sequences_is_named_with_the_count_without_it() -> None:
    inner = NO_FILTERS.partition_filters
    filters = NO_FILTERS.model_copy(
        update={
            "partition_filters": inner.model_copy(update={"day_or_night": DayOrNight.NIGHT}),
            "where": SequenceWhere.IN_NO_BATCH,
        }
    )
    day = [_listed(night=False) for _ in range(3)]
    night_in_a_batch = [_listed(night=True, open_batch=BatchId(uuid.uuid4()))]

    found = most_restrictive([*day, *night_in_a_batch], filters)

    assert (found.filter_leaving_out_most, found.matches_without_it) == ("day_or_night", 3)
    assert set_filters(filters) == ["day_or_night", "where"]


def test_without_one_filter_the_most_restrictive_one_brings_back_the_most_sequences() -> None:
    inner = NO_FILTERS.partition_filters
    filters = NO_FILTERS.model_copy(
        update={
            "partition_filters": inner.model_copy(update={"day_or_night": DayOrNight.NIGHT}),
            "code": "INV01_R1-0001",
        }
    )
    night = [_listed(night=True, code=f"INV01_R1-{n:04d}") for n in range(2, 25)]

    found = most_restrictive(night, filters)

    assert (found.filter_leaving_out_most, found.matches_without_it) == ("code", 23)


def test_when_no_single_filter_brings_a_sequence_back_the_scope_itself_is_empty() -> None:
    assert most_restrictive([], NO_FILTERS).filter_leaving_out_most == SCOPE_ITSELF
    assert most_restrictive([], NO_FILTERS).matches_without_it == 0


@pytest.mark.parametrize(
    ("without_reason", "without_field", "named", "count"),
    [
        (4, 9, "field", 9),
        (9, 4, "reason", 9),
        (5, 5, "reason", 5),
        (7, 0, "reason", 7),
        (0, 6, "field", 6),
        (0, 0, SCOPE_ITSELF, 0),
    ],
)
def test_the_queue_names_the_narrowing_that_brings_back_the_most_fields(
    without_reason: int, without_field: int, named: str, count: int
) -> None:
    found = narrowing_of_queue(without_reason=without_reason, without_field=without_field)

    assert (found.filter_leaving_out_most, found.matches_without_it) == (named, count)


def test_each_order_breaks_its_ties_in_the_cameras_order() -> None:
    early = _listed(code="INV01_R1-0001", minute=0, confidence=0.4, missing=1)
    late = _listed(code="INV01_R1-0002", minute=5, confidence=0.4, missing=1)
    unknown = _listed(code="INV01_R1-0003", minute=2, confidence=None, missing=3)
    sure = _listed(code="INV01_R1-0004", minute=3, confidence=0.1, missing=0)
    every = [late, unknown, sure, early]

    def codes(order: SequenceOrder) -> list[str]:
        return [each.description.code for each in listing_in_order(order, every)]

    assert codes(SequenceOrder.CAMERA_ORDER) == [
        "INV01_R1-0001",
        "INV01_R1-0003",
        "INV01_R1-0004",
        "INV01_R1-0002",
    ]
    assert codes(SequenceOrder.MOST_RECENT_FIRST) == [
        "INV01_R1-0002",
        "INV01_R1-0004",
        "INV01_R1-0003",
        "INV01_R1-0001",
    ]
    assert codes(SequenceOrder.MODEL_CONFIDENCE_LOWEST_FIRST) == [
        "INV01_R1-0004",
        "INV01_R1-0001",
        "INV01_R1-0002",
        "INV01_R1-0003",
    ]
    assert codes(SequenceOrder.MOST_ANSWERS_MISSING_FIRST) == [
        "INV01_R1-0003",
        "INV01_R1-0001",
        "INV01_R1-0002",
        "INV01_R1-0004",
    ]


@pytest.mark.parametrize(
    ("needs_expert", "in_batch", "holding"),
    [
        (False, True, ReviewHolding.HELD_BY_OPEN_REVIEW_BATCH),
        (True, True, ReviewHolding.HELD_BY_OPEN_REVIEW_BATCH),
        (True, False, ReviewHolding.NEEDS_ANOTHER_EXPERT),
        (False, False, ReviewHolding.WAITING_OUTSIDE_BATCH),
    ],
)
def test_a_field_in_an_open_review_batch_is_held_whatever_else_it_needs(
    *, needs_expert: bool, in_batch: bool, holding: ReviewHolding
) -> None:
    found = holding_of(needs_another_expert=needs_expert, in_open_review_batch=in_batch)

    assert found is holding


def test_the_surest_proposal_wins_and_a_tie_goes_to_the_smaller_model_then_value() -> None:
    low, high = ModelId(uuid.UUID(int=1)), ModelId(uuid.UUID(int=2))
    proposals = [
        ProposalSummary(model=high, value="deer", confidence=0.7),
        ProposalSummary(model=low, value="tapir", confidence=0.7),
        ProposalSummary(model=low, value="fox", confidence=0.2),
    ]

    assert best_proposal(proposals) == proposals[1]
    assert best_proposal([]) is None


def test_a_field_view_names_the_row_of_every_animal_that_it_merges() -> None:
    rows = [_row(FieldState.OPEN, 1), _row(FieldState.FINAL, 0)]

    view = field_view(
        FIELD,
        rows,
        [],
        [],
        NAMES,
        restricted=False,
        reader_is_expert=True,
        still_to_answer=False,
        coordinator=COORDINATOR,
    )

    assert view.fields_of_a_sequence == {each.row for each in rows}


def test_a_field_with_a_row_for_each_animal_is_final_only_when_every_row_is() -> None:
    assert merged_state([FieldState.FINAL, FieldState.FINAL]) is FieldState.FINAL
    assert merged_state([FieldState.FINAL, FieldState.UNANNOTATED]) is FieldState.OPEN
    assert merged_state([FieldState.UNANNOTATED, FieldState.UNANNOTATED]) is FieldState.UNANNOTATED
    assert merged_state([FieldState.OPEN]) is FieldState.OPEN


def _answer(author: PersonId, value: FieldValueId, *, counted: bool = True) -> GivenAnswer:
    return GivenAnswer(
        answer=ObservationId(uuid.uuid4()),
        row=FieldOfASequenceId(uuid.UUID(int=51)),
        sequence=SequenceId(uuid.UUID(int=52)),
        field=FIELD,
        author=author,
        values=(value,),
        number=None,
        kind=AnswerKind.VALUE,
        written_at=NOON,
        arrived_at=NOON + dt.timedelta(minutes=1),
        counted=counted,
        not_counted_reason=None if counted else "assignment closed",
        not_blind=False,
        state=AnswerState.CURRENT,
        reply_opened_at=None,
        assignment=None,
        batch=None,
    )


TAPIR, DEER = FieldValueId(uuid.UUID(int=61)), FieldValueId(uuid.UUID(int=62))
NAMES = {TAPIR: "tapir", DEER: "deer"}


def test_answers_agree_only_among_two_or_more_that_say_the_same() -> None:
    first, second = PersonId(uuid.uuid4()), PersonId(uuid.uuid4())

    assert answers_agree([_answer(first, TAPIR)]) is None
    assert answers_agree([_answer(first, TAPIR), _answer(second, TAPIR)]) is True
    assert answers_agree([_answer(first, TAPIR), _answer(second, DEER)]) is False


def _view(
    answers: list[GivenAnswer],
    *,
    state: FieldState = FieldState.OPEN,
    expert: bool = False,
    still: bool = False,
    shown: bool = False,
) -> FieldView:
    row = SequenceField(
        row=FieldOfASequenceId(uuid.UUID(int=51)),
        sequence=SequenceId(uuid.UUID(int=52)),
        field=FIELD,
        state=state,
        still_needed=1,
        shown_by=frozenset({COORDINATOR}) if shown else frozenset(),
    )
    return field_view(
        FIELD,
        [row],
        answers,
        [],
        NAMES,
        restricted=False,
        reader_is_expert=expert,
        still_to_answer=still,
        coordinator=COORDINATOR,
    )


def test_an_expert_coordinator_sees_a_count_and_nothing_more_until_she_shows_the_answers() -> None:
    answers = [_answer(PersonId(uuid.uuid4()), TAPIR), _answer(PersonId(uuid.uuid4()), DEER)]

    hidden = _view(answers, expert=True)
    shown = _view(answers, expert=True, shown=True)
    final = _view(answers, expert=True, state=FieldState.FINAL)

    assert (hidden.answer_count, hidden.answers, hidden.answers_agree) == (2, None, None)
    assert shown.answers is not None
    assert shown.answers_agree is False
    assert final.answers is not None


def test_an_expert_coordinator_sees_if_answers_agree_on_a_final_field_she_did_not_show() -> None:
    answers = [_answer(PersonId(uuid.uuid4()), TAPIR), _answer(PersonId(uuid.uuid4()), DEER)]

    final = _view(answers, expert=True, state=FieldState.FINAL)

    assert final.answers_agree is False
    assert final.answers is not None


def test_a_coordinator_who_still_answers_the_sequence_sees_whether_answers_agree_not_who() -> None:
    answers = [_answer(PersonId(uuid.uuid4()), TAPIR), _answer(PersonId(uuid.uuid4()), DEER)]

    hidden = _view(answers, still=True)

    assert (hidden.answer_count, hidden.answers, hidden.answers_agree) == (2, None, False)
    assert _view(answers).answers is not None


def test_an_answer_that_does_not_count_shows_with_its_reason_and_stays_out_of_the_count() -> None:
    kept = _answer(PersonId(uuid.uuid4()), TAPIR)
    late = _answer(PersonId(uuid.uuid4()), DEER, counted=False)

    seen = _view([kept, late])

    assert seen.answer_count == 1
    assert [(a.value, a.counted, a.not_counted_reason) for a in seen.answers or ()] == [
        ("tapir", True, None),
        ("deer", False, "assignment closed"),
    ]


@given(
    expert=st.booleans(),
    still=st.booleans(),
    state=st.sampled_from(FieldState),
    shown=st.booleans(),
    authors=st.lists(st.uuids(), min_size=1, max_size=4, unique=True),
)
def test_no_author_leaves_a_view_that_hides_the_answers(
    *, expert: bool, still: bool, state: FieldState, shown: bool, authors: list[uuid.UUID]
) -> None:
    answers = [_answer(PersonId(author), TAPIR) for author in authors]

    seen = _view(answers, expert=expert, still=still, state=state, shown=shown)

    if seen.answers is None:
        assert not any(str(author) in seen.model_dump_json() for author in authors)


def test_the_history_runs_from_the_camera_to_the_last_answer_with_the_reason_of_a_refusal() -> None:
    sequence = SequenceId(uuid.uuid4())
    description = replace(
        _listed().description, sequence=sequence, imported_at=NOON + dt.timedelta(hours=1)
    )
    refused = replace(
        _answer(PersonId(uuid.uuid4()), DEER, counted=False),
        arrived_at=NOON + dt.timedelta(hours=5),
        reply_opened_at=NOON + dt.timedelta(hours=4),
    )

    history = history_of(description, [], [refused], [], {FIELD})

    assert [(e.event, e.not_counted_reason) for e in history] == [
        (HistoryEvent.CAMERA_TOOK_IT, None),
        (HistoryEvent.CARD_IMPORTED, None),
        (HistoryEvent.ANNOTATOR_OPENED_REPLY, None),
        (HistoryEvent.ANSWER_ARRIVED, "assignment closed"),
    ]


def test_when_two_filters_bring_back_as_many_sequences_the_first_in_the_fixed_order_is_named() -> (
    None
):
    other_card = CardId(uuid.uuid4())
    wrong_card = _listed(code="INV01_R1-0002")
    wrong_card = replace(wrong_card, description=replace(wrong_card.description, card=other_card))
    wrong_code = _listed(code="INV01_R1-0001")
    filters = NO_FILTERS.model_copy(update={"card": CARD, "code": "INV01_R1-0002"})

    forward = most_restrictive([wrong_card, wrong_code], filters)
    backward = most_restrictive([wrong_code, wrong_card], filters)

    assert forward == backward
    assert (forward.filter_leaving_out_most, forward.matches_without_it) == ("card", 1)


def test_two_proposals_as_sure_from_one_model_give_the_smaller_value_in_either_order() -> None:
    model = ModelId(uuid.UUID(int=1))
    deer = ProposalSummary(model=model, value="deer", confidence=0.5)
    tapir = ProposalSummary(model=model, value="tapir", confidence=0.5)

    assert best_proposal([tapir, deer]) == deer
    assert best_proposal([deer, tapir]) == deer


def test_sequences_taken_at_one_instant_list_by_code_then_by_identifier_in_every_order() -> None:
    low, high = SequenceId(uuid.UUID(int=1)), SequenceId(uuid.UUID(int=2))
    # The code order is the reverse of the identifier order, so an order that reads the identifier
    # first lists them the other way round.
    first = _listed(code="INV01_R1-0001", minute=3, confidence=0.4, missing=1)
    second = _listed(code="INV01_R1-0002", minute=3, confidence=0.4, missing=1)
    first = replace(first, description=replace(first.description, sequence=high))
    second = replace(second, description=replace(second.description, sequence=low))
    same_code = replace(first, description=replace(first.description, sequence=low))

    for order in SequenceOrder:
        assert listing_in_order(order, [second, first]) == [first, second]
        assert listing_in_order(order, [first, second]) == [first, second]
        assert listing_in_order(order, [first, same_code]) == [same_code, first]
        assert listing_in_order(order, [same_code, first]) == [same_code, first]


def test_an_answer_reads_as_its_values_its_number_or_its_kind() -> None:
    names = {TAPIR: "tapir", DEER: "deer"}
    answer = _answer(PersonId(uuid.uuid4()), TAPIR)

    assert answer_text(replace(answer, values=(TAPIR, DEER)), names) == "tapir, deer"
    assert answer_text(replace(answer, values=(), number=3.0), names) == "3"
    assert answer_text(replace(answer, values=(), number=2.5), names) == "2.5"
    assert answer_text(replace(answer, values=(), kind=AnswerKind.UNKNOWN), names) == "unknown"


def test_a_proposal_shows_its_value_or_its_models_category_and_no_probability_counts_as_none() -> (
    None
):
    model = ModelId(uuid.uuid4())
    sequence = SequenceId(uuid.uuid4())

    def row(value: FieldValueId | None, category: str | None, sure: float | None) -> ProposalRow:
        return ProposalRow(
            sequence=sequence,
            model=model,
            value=value,
            category=category,
            confidence=sure,
            run=RUN,
            at=NOON,
        )

    shown = proposal_summaries(
        [row(TAPIR, None, 0.7), row(None, "bird", None), row(None, None, 0.1)],
        {TAPIR: "tapir"},
    )

    assert [(p.value, p.confidence) for p in shown] == [("tapir", 0.7), ("", 0.1), ("bird", 0.0)]


def _membership(batch: BatchId, *, held: bool, opened: bool, minute: int) -> MembershipRow:
    return MembershipRow(
        sequence=SequenceId(uuid.UUID(int=52)),
        batch=batch,
        held=held,
        started_at=NOON + dt.timedelta(minutes=minute),
        open_batch=opened,
    )


def _row(state: FieldState, needed: int, field: ObservationFieldId = FIELD) -> SequenceField:
    return SequenceField(
        row=FieldOfASequenceId(uuid.uuid4()),
        sequence=SequenceId(uuid.UUID(int=52)),
        field=field,
        state=state,
        still_needed=needed,
        shown_by=frozenset(),
    )


def _waiting(field: ObservationFieldId, reason: ReviewReason) -> QueueRow:
    return QueueRow(
        reason=reason,
        entered_at=NOON,
        row=FieldOfASequenceId(uuid.uuid4()),
        sequence=SequenceId(uuid.UUID(int=52)),
        field=field,
        needs_another_expert=False,
        review_batch=None,
    )


def test_a_listed_sequence_gathers_its_batch_its_authors_its_doubts_and_its_missing_answers() -> (
    None
):
    ended, closed, current = (BatchId(uuid.uuid4()) for _ in range(3))
    author, replaced, uncounted = (PersonId(uuid.uuid4()) for _ in range(3))
    other_field = ObservationFieldId(uuid.UUID(int=32))
    queue = _waiting(FIELD, ReviewReason.FLAG)

    listed = listed_from(
        _listed().description,
        fields=[
            _row(FieldState.OPEN, 2),
            _row(FieldState.FINAL, 5),
            _row(FieldState.UNANNOTATED, 1, other_field),
        ],
        proposals=[],
        memberships=[
            _membership(ended, held=False, opened=True, minute=1),
            _membership(closed, held=True, opened=False, minute=2),
            _membership(current, held=True, opened=True, minute=3),
        ],
        queue=[queue],
        answers=[
            _answer(author, TAPIR),
            replace(_answer(replaced, TAPIR), state=AnswerState.SUPERSEDED),
            _answer(uncounted, TAPIR, counted=False),
        ],
        identified=True,
    )

    assert listed.open_batch == current
    assert listed.batches == {ended, closed, current}
    assert listed.answered_by == {author}
    assert listed.doubtful_fields == {FIELD}
    assert listed.answers_missing == 3  # The Final row asks for nothing more.
    assert listed.individually_identified
    assert listed.field_states == (
        FieldStateLine(field=FIELD, state=FieldState.OPEN),
        FieldStateLine(field=other_field, state=FieldState.UNANNOTATED),
    )


def test_answers_that_differ_only_in_their_kind_do_not_agree() -> None:
    first, second = PersonId(uuid.uuid4()), PersonId(uuid.uuid4())
    not_visible = replace(_answer(first, TAPIR), values=(), kind=AnswerKind.NOT_VISIBLE)
    unknown = replace(_answer(second, TAPIR), values=(), kind=AnswerKind.UNKNOWN)

    assert answers_agree([not_visible, unknown]) is False


def test_a_field_view_leaves_out_an_answer_that_a_newer_one_replaced() -> None:
    older = replace(_answer(PersonId(uuid.uuid4()), DEER), state=AnswerState.SUPERSEDED)
    newer = _answer(PersonId(uuid.uuid4()), TAPIR)

    seen = _view([older, newer])

    assert seen.answer_count == 1
    assert seen.answers is not None
    assert [a.value for a in seen.answers] == ["tapir"]


def test_a_field_that_a_coordinator_showed_on_one_of_two_rows_is_shown_to_her() -> None:
    answers = [_answer(PersonId(uuid.uuid4()), TAPIR), _answer(PersonId(uuid.uuid4()), DEER)]
    unshown = _row(FieldState.OPEN, 1)
    shown = replace(
        unshown, row=FieldOfASequenceId(uuid.uuid4()), shown_by=frozenset({COORDINATOR})
    )

    def view(*rows: SequenceField) -> FieldView:
        return field_view(
            FIELD,
            rows,
            answers,
            [ReviewReason.FLAG, ReviewReason.FLAG],
            NAMES,
            restricted=True,
            reader_is_expert=True,
            still_to_answer=False,
            coordinator=COORDINATOR,
        )

    assert view(unshown, unshown).answers is None
    assert view(unshown, shown).answers is not None
    assert view(unshown, shown).reasons == (ReviewReason.FLAG,)
    assert view(unshown, shown).restricted


def test_an_answer_shows_the_time_it_arrived_or_the_time_it_was_written_while_it_waits() -> None:
    arrived = _answer(PersonId(uuid.uuid4()), TAPIR)
    waiting = replace(_answer(PersonId(uuid.uuid4()), DEER), arrived_at=None)

    seen = _view([arrived, waiting])

    assert seen.answers is not None
    assert [a.arrived_at for a in seen.answers] == [arrived.arrived_at, waiting.written_at]
    assert arrived.arrived_at != arrived.written_at


def test_a_batch_that_held_a_sequence_and_holds_it_again_holds_it_now() -> None:
    again, gone = BatchId(uuid.uuid4()), BatchId(uuid.uuid4())

    holdings = holdings_of(
        [
            _membership(again, held=True, opened=True, minute=1),
            _membership(gone, held=False, opened=True, minute=2),
            _membership(again, held=False, opened=True, minute=3),
        ]
    )

    assert [(h.batch, h.holds_now) for h in holdings] == [(again, True), (gone, False)]


def test_each_doubtful_entry_of_a_sequence_shows_with_its_reason() -> None:
    def entry(reason: ReviewReason) -> QueueRow:
        return QueueRow(
            reason=reason,
            entered_at=NOON,
            row=FieldOfASequenceId(uuid.uuid4()),
            sequence=SequenceId(uuid.UUID(int=52)),
            field=FIELD,
            needs_another_expert=False,
            review_batch=None,
        )

    doubts = doubts_of([entry(ReviewReason.FLAG), entry(ReviewReason.ANSWERS_DISAGREE)])

    assert [d.reason for d in doubts] == [ReviewReason.FLAG, ReviewReason.ANSWERS_DISAGREE]


def test_a_run_of_a_model_is_dated_by_its_first_proposal() -> None:
    description = _listed().description
    proposals = [
        ProposalRow(
            sequence=description.sequence,
            model=ModelId(uuid.uuid4()),
            value=TAPIR,
            category=None,
            confidence=0.5,
            run=RUN,
            at=NOON + dt.timedelta(minutes=at),
        )
        for at in (4, 9)
    ]

    history = history_of(description, [], [], proposals, {FIELD})

    ran = [e.at for e in history if e.event is HistoryEvent.MODEL_RAN]
    assert ran == [NOON + dt.timedelta(minutes=4)]


def test_the_history_names_who_imported_the_card_and_leaves_out_an_answer_still_waiting() -> None:
    importer = PersonId(uuid.uuid4())
    description = replace(_listed().description, imported_by=importer)
    waiting = replace(_answer(PersonId(uuid.uuid4()), TAPIR), arrived_at=None)

    history = history_of(description, [], [waiting], [], {FIELD})

    assert [(e.event, e.person) for e in history] == [
        (HistoryEvent.CAMERA_TOOK_IT, None),
        (HistoryEvent.CARD_IMPORTED, importer),
    ]


def test_an_answer_that_counts_shows_no_reason_even_when_a_reason_was_kept() -> None:
    kept = replace(_answer(PersonId(uuid.uuid4()), TAPIR), not_counted_reason="assignment closed")

    history = history_of(_listed().description, [], [kept], [], {FIELD})

    assert [e.not_counted_reason for e in history if e.event is HistoryEvent.ANSWER_ARRIVED] == [
        None
    ]


def test_events_at_one_instant_keep_the_order_of_their_kinds_across_answers() -> None:
    first, second = PersonId(uuid.uuid4()), PersonId(uuid.uuid4())
    at = NOON + dt.timedelta(hours=3)
    one = replace(
        _answer(first, TAPIR), arrived_at=NOON + dt.timedelta(hours=1), reply_opened_at=at
    )
    two = replace(_answer(second, DEER), arrived_at=at)

    history = history_of(_listed().description, [], [one, two], [], {FIELD})

    assert [(e.event, e.person) for e in history if e.at == at] == [
        (HistoryEvent.ANSWER_ARRIVED, second),
        (HistoryEvent.ANNOTATOR_OPENED_REPLY, first),
    ]


def test_the_fields_whose_authors_she_reads_are_those_whose_view_shows_the_answers() -> None:
    answers = [_answer(PersonId(uuid.uuid4()), TAPIR), _answer(PersonId(uuid.uuid4()), DEER)]

    hidden = _view(answers, expert=True)
    shown = _view(answers, expert=True, shown=True)

    assert fields_with_authors([hidden]) == frozenset()
    assert fields_with_authors([shown, hidden]) == {FIELD}


def test_the_history_leaves_the_person_empty_on_a_field_whose_authors_she_may_not_read() -> None:
    other_field = ObservationFieldId(uuid.UUID(int=32))
    seen, hidden = PersonId(uuid.uuid4()), PersonId(uuid.uuid4())
    on_shown_field = replace(
        _answer(seen, TAPIR),
        arrived_at=NOON + dt.timedelta(hours=1),
        reply_opened_at=NOON + dt.timedelta(hours=2),
    )
    on_hidden_field = replace(
        _answer(hidden, DEER),
        field=other_field,
        arrived_at=NOON + dt.timedelta(hours=3),
        reply_opened_at=NOON + dt.timedelta(hours=4),
    )
    answers = [on_shown_field, on_hidden_field]

    some = history_of(_listed().description, [], answers, [], {FIELD})
    none = history_of(_listed().description, [], answers, [], set())

    answered = (HistoryEvent.ANSWER_ARRIVED, HistoryEvent.ANNOTATOR_OPENED_REPLY)
    assert [(e.event, e.person) for e in some if e.event in answered] == [
        (HistoryEvent.ANSWER_ARRIVED, seen),
        (HistoryEvent.ANNOTATOR_OPENED_REPLY, seen),
        (HistoryEvent.ANSWER_ARRIVED, None),
        (HistoryEvent.ANNOTATOR_OPENED_REPLY, None),
    ]
    assert [e.person for e in none if e.event in answered] == [None] * 4
    assert [(e.event, e.at) for e in none] == [(e.event, e.at) for e in some]


def test_the_filters_that_are_set_come_in_the_order_that_a_narrowing_tries_them() -> None:
    inner = NO_FILTERS.partition_filters.model_copy(
        update={
            "camera": CAMERA,
            "day_or_night": DayOrNight.DAY,
            "confidence_band": ConfidenceBand.SURE,
            "individually_identified": True,
        }
    )
    filters = NO_FILTERS.model_copy(
        update={
            "partition_filters": inner,
            "card": CARD,
            "batch": BatchId(uuid.uuid4()),
            "code": "INV01_R1-0001",
            "where": SequenceWhere.IN_NO_BATCH,
            "answered_by": COORDINATOR,
        }
    )

    assert set_filters(filters) == [
        "camera",
        "day_or_night",
        "confidence_band",
        "individually_identified",
        "card",
        "batch",
        "code",
        "where",
        "answered_by",
    ]


def test_each_field_view_carries_only_the_rows_answers_and_reasons_of_its_own_field() -> None:
    count_field = ObservationFieldId(uuid.UUID(int=32))
    first, second, third = (PersonId(uuid.uuid4()) for _ in range(3))
    disagreeing = [_answer(first, TAPIR), _answer(second, DEER)]
    agreeing = [
        replace(_answer(person, TAPIR), field=count_field) for person in (first, second, third)
    ]

    views = field_views(
        [_row(FieldState.OPEN, 1), _row(FieldState.FINAL, 1, count_field)],
        [*disagreeing, *agreeing],
        [_waiting(FIELD, ReviewReason.ANSWERS_DISAGREE), _waiting(count_field, ReviewReason.FLAG)],
        NAMES,
        {FIELD: True},
        reader_is_expert=False,
        still_to_answer=False,
        coordinator=COORDINATOR,
    )

    by_field = {view.field: view for view in views}
    species, count = by_field[FIELD], by_field[count_field]
    assert len(views) == len(by_field) == 2
    assert (species.state, species.answer_count, species.answers_agree) == (
        FieldState.OPEN,
        2,
        False,
    )
    assert [line.value for line in species.answers or ()] == ["tapir", "deer"]
    assert (species.reasons, species.restricted) == ((ReviewReason.ANSWERS_DISAGREE,), True)
    assert (count.state, count.answer_count, count.answers_agree) == (FieldState.FINAL, 3, True)
    assert [line.value for line in count.answers or ()] == ["tapir"] * 3
    assert (count.reasons, count.restricted) == ((ReviewReason.FLAG,), False)


def test_the_fields_of_a_listed_sequence_come_in_the_order_of_their_identifiers() -> None:
    later, earlier = ObservationFieldId(uuid.UUID(int=33)), ObservationFieldId(uuid.UUID(int=32))

    listed = listed_from(
        _listed().description,
        fields=[_row(FieldState.OPEN, 1, later), _row(FieldState.OPEN, 1, earlier)],
        proposals=[],
        memberships=[],
        queue=[],
        answers=[],
        identified=False,
    )

    assert [line.field for line in listed.field_states] == [earlier, later]


def test_answers_that_differ_only_in_their_number_do_not_agree() -> None:
    first, second = PersonId(uuid.uuid4()), PersonId(uuid.uuid4())
    two = replace(_answer(first, TAPIR), values=(), number=2.0)

    assert answers_agree([two, replace(_answer(second, TAPIR), values=(), number=3.0)]) is False
    assert answers_agree([two, replace(_answer(second, TAPIR), values=(), number=2.0)]) is True


def test_an_answer_line_says_whether_its_author_saw_other_answers_first() -> None:
    blind = _answer(PersonId(uuid.uuid4()), TAPIR)
    informed = replace(_answer(PersonId(uuid.uuid4()), DEER), not_blind=True)

    seen = _view([blind, informed])

    assert seen.answers is not None
    assert [line.not_blind for line in seen.answers] == [False, True]


def test_each_entry_into_a_batch_enters_the_history_with_its_batch_and_its_time() -> None:
    first, second = BatchId(uuid.uuid4()), BatchId(uuid.uuid4())
    memberships = [
        _membership(first, held=False, opened=True, minute=7),
        _membership(second, held=True, opened=True, minute=9),
    ]

    history = history_of(_listed().description, memberships, [], [], {FIELD})

    entered = [(e.at, e.batch, e.person) for e in history if e.event is HistoryEvent.ENTERED_BATCH]
    assert entered == [
        (NOON + dt.timedelta(minutes=7), first, None),
        (NOON + dt.timedelta(minutes=9), second, None),
    ]
