"""What a review batch still needs when its doubtful field is answered for several animals.

A doubt names a sequence and a field, and the batch keeps one row of that field, while each animal
has a row of its own (UC-16 V4). Each scene starts with a Final row that the batch keeps, so a read
of that row alone would find nothing left while another animal waits.
"""

import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation.assignment_reports import AssignmentReads
from pacha.annotation.consult_reads import ConsultRows
from pacha.annotation.doubt_reads import DoubtRows, WorkOnDoubt
from pacha.annotation.errors import ReviewBatchNothingLeft
from pacha.annotation.sequence_fields import field_identifier
from pacha.shared_kernel.dtos import BatchNaming, FinalityWarning
from pacha.shared_kernel.enumerations import AssignmentKind, FieldProgress, ReviewReason, Role
from pacha.shared_kernel.identifiers import (
    BatchId,
    FieldOfASequenceId,
    ObservationFieldId,
    PartitionLockId,
    PersonId,
    SequenceId,
    TrackId,
)
from tests.support.annotation import SEEDED_ARRIVAL, PartitionWorld
from tests.support.answers import insert_row
from tests.support.offer_scene import OfferScene
from tests.support.review_queries import ReviewQueue


@pytest.fixture(name="review")
def _review(tmp_path: Path) -> Iterator[ReviewQueue]:
    """A review batch that an expert took, which keeps the Final row of the first animal."""
    with PartitionWorld.open(tmp_path) as world:
        review = ReviewQueue.take(world, doubts=1)
        OfferScene(review.scene.scene).describe(review.scene.offer.sequences)
        _make_every_row_final(review)
        yield review


@pytest.fixture(name="waiting")
def _waiting(review: ReviewQueue) -> FieldOfASequenceId:
    """The row of a second animal, which still needs two answers."""
    return _add_animal(review, needed=2)


@pytest.fixture(name="coordinator")
def _coordinator(review: ReviewQueue) -> PersonId:
    return review.scene.another_expert(Role.COORDINATOR)


def _change(review: ReviewQueue, statement: str, *values: str | int | None) -> None:
    with review.world.own.transaction() as connection:
        connection.execute(statement, values)


def _make_every_row_final(review: ReviewQueue) -> None:
    """Make every row Final and end its doubt, as the rule does when it judges a row (D-731)."""
    _change(review, "UPDATE field_of_a_sequence SET state = 'Final', answers_still_needed = 0")
    _change(review, "UPDATE review_queue_entry SET waiting = 0")


def _reopen_the_kept_row(review: ReviewQueue) -> None:
    """Take the row that the batch keeps out of Final, so that its doubt waits again."""
    kept = str(review.scene.field)
    _change(review, "UPDATE field_of_a_sequence SET state = 'Open' WHERE id = ?", kept)
    _change(review, "UPDATE review_queue_entry SET waiting = 1 WHERE field_of_a_sequence = ?", kept)


def _add_animal(
    review: ReviewQueue,
    *,
    needed: int,
    waits: bool = True,
    reason: ReviewReason = ReviewReason.SENSITIVE_SPECIES,
) -> FieldOfASequenceId:
    """Add an animal that someone doubted, whose entry of the review queue waits or ended."""
    row = review.scene.add_animal()
    review.queue(row, reason, waiting=waits)
    _need(review, row, needed)
    return row


def _need(review: ReviewQueue, row: FieldOfASequenceId, answers: int) -> None:
    _change(
        review,
        "UPDATE field_of_a_sequence SET answers_still_needed = ? WHERE id = ?",
        answers,
        str(row),
    )


def _keep(review: ReviewQueue, *rows: FieldOfASequenceId) -> None:
    """Let the batch keep these rows too, as that of an experts' check keeps each (UC-47 V6)."""
    for row in rows:
        _change(
            review,
            "INSERT INTO held_field (id, period, held, review_batch, field_of_a_sequence)"
            " SELECT ?, period, held, review_batch, ? FROM held_field LIMIT 1",
            str(uuid.uuid4()),
            str(row),
        )


def _rows_elsewhere(review: ReviewQueue) -> tuple[FieldOfASequenceId, FieldOfASequenceId]:
    """Add two other doubts.

    One is another field of the scene's sequence, the other the scene's field in another sequence.
    """
    scene = review.scene
    return (
        scene.add_row(ObservationFieldId(uuid.uuid4()), scene.track),
        insert_row(scene.world, SequenceId(uuid.uuid4()), scene.observation_field, None),
    )


def _remove(
    review: ReviewQueue, row: FieldOfASequenceId, *, arrived: str | None = SEEDED_ARRIVAL
) -> None:
    """Remove the track of an animal, with a record that arrived or still waits."""
    _change(
        review,
        "INSERT INTO removal_record (id, removed, arrived_at)"
        " SELECT ?, track, ? FROM field_of_a_sequence WHERE id = ?",
        str(uuid.uuid4()),
        arrived,
        str(row),
    )


def _answer(
    review: ReviewQueue,
    row: FieldOfASequenceId,
    person: PersonId,
    *,
    role: Role = Role.EXPERT,
    state: str = "Current",
) -> str:
    """Let a person answer one animal in a role, land her answer and give its identifier."""
    scene = review.scene
    answer = scene.scene.seed_answer(person, scene.sequence, scene.observation_field, state=state)
    _change(
        review,
        "UPDATE observation SET field_of_a_sequence = ?, arrived_at = ? WHERE id = ?",
        str(row),
        SEEDED_ARRIVAL,
        answer,
    )
    _change(review, "UPDATE answer SET author_role = ? WHERE id = ?", role.value, answer)
    return answer


_FIRST, _SECOND = (FieldOfASequenceId(uuid.UUID(int=number)) for number in (1, 2))


@pytest.mark.parametrize(
    ("answered", "escalated", "shown", "finished"),
    [
        (set(), {_FIRST}, set(), None),
        ({_FIRST}, {_SECOND}, set(), "escalated_by"),
        (set(), {_FIRST, _SECOND}, set(), "escalated_by"),
        ({_FIRST, _SECOND}, {_SECOND}, set(), "answered_by"),
        (set(), set(), {_FIRST}, None),
        ({_FIRST}, set(), {_SECOND}, "shown_by"),
        (set(), {_FIRST}, {_SECOND}, "shown_by"),
        ({_FIRST, _SECOND}, set(), {_SECOND}, "answered_by"),
        (set(), {_FIRST, _SECOND}, {_SECOND}, "escalated_by"),
    ],
    ids=[
        "one escalated",
        "one answered, one escalated",
        "both escalated",
        "both answered",
        "one shown",
        "one answered, one shown",
        "one escalated, one shown",
        "both answered, one shown too",
        "both escalated, one shown too",
    ],
)
def test_an_escalation_or_a_show_ends_her_work_on_the_rows_that_it_names_alone(
    answered: set[FieldOfASequenceId],
    escalated: set[FieldOfASequenceId],
    shown: set[FieldOfASequenceId],
    finished: str | None,
) -> None:
    her = PersonId(uuid.uuid4())

    work = WorkOnDoubt(
        waiting=frozenset({_FIRST, _SECOND}),
        answers=frozenset((row, her) for row in answered),
        escalations=frozenset((row, her) for row in escalated),
        shows=frozenset((row, her) for row in shown),
    )

    people = {
        "answered_by": work.answered_by,
        "escalated_by": work.escalated_by,
        "shown_by": work.shown_by,
    }
    named = {name for name, finishers in people.items() if finishers == {her}}
    assert named == ({finished} if finished else set())


def _held_rows(review: ReviewQueue) -> list[FieldOfASequenceId]:
    held = DoubtRows(review.world.own.connection).held_by(review.scene.offer.batch)
    return [row.identifier for row in held]


def test_the_needs_of_a_review_batch_name_the_row_of_every_animal(
    review: ReviewQueue, waiting: FieldOfASequenceId, coordinator: PersonId
) -> None:
    needs = review.world.service.list_batch_field_needs(coordinator, review.scene.offer.batch)

    assert {each.sequence_field: each.agreeing_answers_needed for each in needs} == {
        review.scene.field: 0,
        waiting: 2,
    }


def test_the_finality_warnings_name_the_final_row_of_every_animal(
    review: ReviewQueue, waiting: FieldOfASequenceId, coordinator: PersonId
) -> None:
    another = _add_animal(review, needed=0, waits=False)
    _change(
        review,
        "UPDATE field_of_a_sequence SET state = 'Final', needs_another_expert = 1 WHERE id = ?",
        str(another),
    )

    warnings = review.world.service.list_finality_warnings(
        coordinator, BatchNaming(batch=review.scene.offer.batch, people=frozenset())
    )

    assert waiting not in {each.sequence_field for each in warnings}
    assert sorted(warnings, key=lambda each: each.waits_on_coordinators_list) == [
        FinalityWarning(sequence_field=review.scene.field, waits_on_coordinators_list=False),
        FinalityWarning(sequence_field=another, waits_on_coordinators_list=True),
    ]


def test_an_offer_shows_one_doubtful_field_with_the_need_of_its_neediest_animal(
    review: ReviewQueue,
) -> None:
    # The neediest animal stands between the others by identifier, so neither end gives its need.
    rows = sorted((_add_animal(review, needed=1) for _ in range(3)), key=str)
    _need(review, rows[1], 2)

    (offer,) = review.world.service.list_offered_review_batches(
        review.scene.another_expert(), local_media_only=False
    )

    assert offer.fields_left == 1
    assert [each.answers_still_needed for each in offer.doubtful_fields] == [2]


def _offered_after_an_answer(
    review: ReviewQueue, *, state: str = "Current", discarded: bool = False
) -> list[BatchId]:
    """Let an expert answer the row that the batch keeps, and give the batches she is offered."""
    expert = review.scene.another_expert()
    answer = _answer(review, review.scene.field, expert, state=state)
    if discarded:
        review.scene.scene.seed_discard(answer)
    offers = review.world.service.list_offered_review_batches(expert, local_media_only=False)
    return [each.batch for each in offers]


@pytest.mark.parametrize(
    ("state", "discarded"),
    [("Superseded", False), ("Current", True)],
    ids=["replaced", "discarded"],
)
def test_a_field_stays_offered_to_an_expert_whose_answer_no_longer_stands(
    review: ReviewQueue,
    state: str,
    discarded: bool,  # noqa: FBT001  # pytest passes each parametrized value by keyword.
) -> None:
    _reopen_the_kept_row(review)

    assert _offered_after_an_answer(review, state=state, discarded=discarded) == [
        review.scene.offer.batch
    ]


@pytest.mark.parametrize("waits", [True, False], ids=["still waits", "ended"])
def test_an_animal_waits_for_an_expert_while_its_entry_of_the_queue_does(
    review: ReviewQueue,
    waits: bool,  # noqa: FBT001  # pytest passes each parametrized value by keyword.
) -> None:
    _add_animal(review, needed=2, waits=waits)

    assert _offered_after_an_answer(review) == ([review.scene.offer.batch] if waits else [])


def test_the_kept_row_stays_on_offer_after_its_entry_of_the_queue_ended(
    review: ReviewQueue,
) -> None:
    # A sensitive species stops waiting at the first expert who agrees, yet may need a second one.
    _change(review, "UPDATE field_of_a_sequence SET state = 'Open', answers_still_needed = 1")
    _change(
        review,
        "UPDATE review_queue_entry SET waiting = 0, reason = ?",
        ReviewReason.SENSITIVE_SPECIES.value,
    )
    _answer(review, review.scene.field, review.scene.another_expert())

    offers = review.world.service.list_offered_review_batches(
        review.scene.another_expert(), local_media_only=False
    )

    assert [(each.batch, each.fields_left) for each in offers] == [(review.scene.offer.batch, 1)]


@pytest.mark.parametrize("role", [Role.EXPERT, Role.SPECIALIST])
@pytest.mark.parametrize(
    "reason",
    [
        ReviewReason.SENSITIVE_SPECIES,
        ReviewReason.RANDOM_CHECK,
        ReviewReason.BLANK_DRAWN_FOR_THE_AUDIT,
    ],
)
def test_an_animal_that_an_expert_left_open_stays_in_the_batch(
    review: ReviewQueue, reason: ReviewReason, role: Role
) -> None:
    animal = _add_animal(review, needed=1, waits=False, reason=reason)
    _answer(review, animal, review.scene.another_expert(), role=role)

    assert _held_rows(review) == sorted((review.scene.field, animal), key=str)


@pytest.mark.parametrize("reason", [ReviewReason.FLAG, ReviewReason.ANSWERS_DISAGREE])
def test_an_animal_whose_doubt_ended_leaves_the_batch_although_an_expert_answered_it(
    review: ReviewQueue, reason: ReviewReason
) -> None:
    # The draw took the Final animal beside it, whose entry tells nothing about this one.
    _change(review, "UPDATE review_queue_entry SET reason = ?", ReviewReason.RANDOM_CHECK.value)
    animal = _add_animal(review, needed=1, waits=False, reason=reason)
    _answer(review, animal, review.scene.another_expert())

    assert _held_rows(review) == [review.scene.field]


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE answer SET author_role = 'annotator' WHERE id = ?",
        "UPDATE answer SET counted = 0 WHERE id = ?",
        "UPDATE observation SET arrived_at = NULL WHERE id = ?",
        "UPDATE answer SET state = 'Superseded' WHERE id = ?",
        "INSERT INTO discard_discarded_answers (discard, answer) VALUES ('a discard', ?)",
    ],
    ids=["an annotator's", "not counted", "waits", "replaced", "discarded"],
)
def test_an_animal_leaves_the_batch_when_no_expert_s_answer_on_it_stands(
    review: ReviewQueue, change: str
) -> None:
    animal = _add_animal(review, needed=1, waits=False)
    answer = _answer(review, animal, review.scene.another_expert())

    _change(review, change, answer)

    assert _held_rows(review) == [review.scene.field]


@pytest.mark.parametrize("answered_later", [True, False], ids=["answer later", "audit later"])
def test_an_answer_in_the_file_of_the_audit_ends_its_wait_when_it_sorts_after_the_audit(
    review: ReviewQueue,
    answered_later: bool,  # noqa: FBT001  # pytest passes each parametrized value by keyword.
) -> None:
    """The records of one file share a stamp, so their identifiers order them (D-1091)."""
    answer = uuid.UUID(_answer(review, review.scene.field, review.scene.another_expert()))
    audit = uuid.UUID(int=answer.int + (-1 if answered_later else 1))
    _change(
        review,
        "UPDATE review_queue_entry SET reason = ?, entered_queue_at = ?, entered_queue_record = ?",
        ReviewReason.DISAGREEMENT_OF_THE_AUDIT.value,
        SEEDED_ARRIVAL,
        str(audit),
    )

    (row,) = DoubtRows(review.world.own.connection).held_by(review.scene.offer.batch)

    assert row.waits_in_queue is not answered_later


def test_the_kept_row_leaves_the_batch_once_its_flag_was_withdrawn(review: ReviewQueue) -> None:
    _reopen_the_kept_row(review)

    _change(review, "UPDATE review_queue_entry SET waiting = 0")

    assert not _held_rows(review)


def _keep_an_animal_that_nobody_doubted(review: ReviewQueue) -> None:
    _change(review, "UPDATE field_of_a_sequence SET state = 'Open'")
    _change(review, "DELETE FROM review_queue_entry")


@pytest.mark.parametrize(
    ("experts_check", "doubted_removed"),
    [(False, False), (False, True), (True, False)],
    ids=["review batch", "doubted animal removed", "experts' check"],
)
def test_the_kept_row_of_an_animal_that_nobody_doubted_counts_in_an_experts_check_alone(
    review: ReviewQueue,
    experts_check: bool,  # noqa: FBT001  # pytest passes each parametrized value by keyword.
    doubted_removed: bool,  # noqa: FBT001  # pytest passes each parametrized value by keyword.
) -> None:
    _keep_an_animal_that_nobody_doubted(review)
    doubted = _add_animal(review, needed=0, waits=False)
    if doubted_removed:
        _remove(review, doubted)
    _change(review, "UPDATE review_batch SET is_experts_check = ?", int(experts_check))

    # The check keeps this row alone, so the animal beside it counts in neither batch.
    assert _held_rows(review) == ([review.scene.field] if experts_check else [])


@pytest.mark.parametrize("holds_them", [True, False], ids=["held too", "not held"])
def test_a_doubt_of_another_field_or_sequence_leaves_the_kept_row_in_the_batch(
    review: ReviewQueue,
    holds_them: bool,  # noqa: FBT001  # pytest passes each parametrized value by keyword.
) -> None:
    _keep_an_animal_that_nobody_doubted(review)
    elsewhere = _rows_elsewhere(review)
    if holds_them:
        _keep(review, *elsewhere)
    for row in elsewhere:
        review.queue(row, ReviewReason.FLAG)

    # The batch reads the entries of every doubt that it holds, and of no other one.
    assert set(_held_rows(review)) == {review.scene.field, *(elsewhere if holds_them else ())}


def test_the_figures_of_a_review_batch_count_a_field_as_final_once_every_animal_is(
    review: ReviewQueue, coordinator: PersonId
) -> None:
    _keep(review, *(_add_animal(review, needed=needed) for needed in (2, 1)))
    batch = review.scene.offer.batch
    ((lock,),) = review.world.rows("SELECT partition_lock FROM batch WHERE id = ?", str(batch))

    def figures() -> tuple[object, ...]:
        service = review.world.service
        progress = service.get_batch_progress(coordinator, batch)
        (summary,) = service.list_created_batches(
            coordinator, PartitionLockId(uuid.UUID(str(lock)))
        )
        ((final, asked),) = [(each.final, each.asked) for each in summary.progress]
        # A review batch with nothing left waits for nobody, so it leaves the list.
        listed = service.list_batches_to_distribute(coordinator)
        assert summary.share_complete == progress.share_complete
        assert summary.answers_still_needed == sum(each.answers_needed for each in listed)
        return progress.field_progress, final, asked, summary.answers_still_needed

    before = figures()
    _make_every_row_final(review)

    # One doubtful field counts once, whatever the rows. Two of its animals wait, one for two
    # answers and the other for one.
    assert before == ((FieldProgress.ANSWERED,), 0, 1, 3)
    assert figures() == ((FieldProgress.DONE,), 1, 1, 0)


def test_the_queue_names_the_review_batch_of_an_animal_whose_row_it_does_not_keep(
    review: ReviewQueue, waiting: FieldOfASequenceId
) -> None:
    _reopen_the_kept_row(review)
    elsewhere = _rows_elsewhere(review)
    for row in elsewhere:
        review.queue(row, ReviewReason.ANSWERS_DISAGREE)

    queue = ConsultRows(review.world.own.connection).waiting_queue()

    assert {entry.row: entry.review_batch for entry in queue} == {
        review.scene.field: review.scene.offer.batch,
        waiting: review.scene.offer.batch,
        **dict.fromkeys(elsewhere),
    }


def test_an_escalation_of_another_animal_names_the_review_batch_that_the_field_left(
    review: ReviewQueue, waiting: FieldOfASequenceId
) -> None:
    elsewhere = _rows_elsewhere(review)
    held, *others = [
        review.scene.escalate_to(review.scene.another_expert(), row)
        for row in (waiting, *elsewhere)
    ]

    lines = AssignmentReads(review.world.own.connection).lines(None, None)

    assert {
        each.assignment: each.batch for each in lines if each.kind is AssignmentKind.ESCALATION
    } == {held: review.scene.offer.batch, **dict.fromkeys(others)}


def test_a_row_that_waits_for_its_arrival_leaves_nothing_in_a_review_batch(
    review: ReviewQueue, waiting: FieldOfASequenceId, coordinator: PersonId
) -> None:
    _change(review, "UPDATE field_of_a_sequence SET arrived_at = NULL WHERE id = ?", str(waiting))

    with pytest.raises(ReviewBatchNothingLeft):
        review.world.service.list_batch_field_needs(coordinator, review.scene.offer.batch)


@pytest.mark.parametrize("arrived", [SEEDED_ARRIVAL, None], ids=["arrived", "waits"])
def test_a_removal_that_arrived_takes_the_row_of_its_track_out_of_a_review_batch(
    review: ReviewQueue, waiting: FieldOfASequenceId, arrived: str | None
) -> None:
    _remove(review, waiting, arrived=arrived)

    assert (waiting in _held_rows(review)) is (arrived is None)


def test_a_review_batch_whose_only_animal_a_join_ended_has_nothing_left(
    review: ReviewQueue, coordinator: PersonId
) -> None:
    _remove(review, review.scene.field)

    with pytest.raises(ReviewBatchNothingLeft):
        review.world.service.list_batch_field_needs(coordinator, review.scene.offer.batch)


def _two_rows_of_each_doubt() -> list[tuple[SequenceId, ObservationFieldId, TrackId]]:
    """Draw two animals for each of two fields on each of two sequences.

    Returns:
        The rows in the order of their sequence, field and identifier. The order of the identifiers
        alone, or below either of the other two, is another one.
    """
    while True:
        sequences, fields = ([uuid.uuid4() for _ in range(2)] for _ in range(2))
        rows = [
            (SequenceId(sequence), ObservationFieldId(field), TrackId(uuid.uuid4()))
            for sequence in sequences
            for field in fields
            for _ in range(2)
        ]
        ordered = sorted(rows, key=lambda row: (str(row[0]), str(row[1]), str(_row_of(row))))
        others = (
            sorted(rows, key=lambda row: str(_row_of(row))),
            sorted(rows, key=lambda row: (str(row[0]), str(_row_of(row)))),
            sorted(rows, key=lambda row: (str(row[1]), str(_row_of(row)))),
        )
        if ordered not in others:
            return ordered


def _row_of(parts: tuple[SequenceId, ObservationFieldId, TrackId]) -> FieldOfASequenceId:
    return field_identifier(*parts)


def test_a_batch_that_keeps_several_rows_of_a_field_gives_each_once_by_sequence_and_field(
    review: ReviewQueue,
) -> None:
    _change(review, "DELETE FROM field_of_a_sequence")
    ordered = _two_rows_of_each_doubt()
    for parts in reversed(ordered):
        _keep(review, insert_row(review.world, *parts))
    _rows_elsewhere(review)

    assert _held_rows(review) == [_row_of(parts) for parts in ordered]


@pytest.mark.parametrize(
    ("change", "arrived", "needed"),
    [("removal", SEEDED_ARRIVAL, 1), ("removal", None, 3), ("row", None, 1)],
    ids=["track ended", "removal waits", "row waits"],
)
def test_every_list_of_a_coordinator_gives_one_need_for_a_review_batch(
    review: ReviewQueue, coordinator: PersonId, change: str, arrived: str | None, needed: int
) -> None:
    changed, _ = _add_animal(review, needed=2), _add_animal(review, needed=1)
    if change == "row":
        _change(
            review, "UPDATE field_of_a_sequence SET arrived_at = NULL WHERE id = ?", str(changed)
        )
    else:
        _remove(review, changed, arrived=arrived)
    batch, service = review.scene.offer.batch, review.world.service
    ((lock,),) = review.world.rows("SELECT partition_lock FROM batch WHERE id = ?", str(batch))

    (created,) = service.list_created_batches(coordinator, PartitionLockId(uuid.UUID(str(lock))))
    (listed,) = service.list_batches_to_distribute(coordinator)

    assert (created.answers_still_needed, listed.answers_needed) == (needed, needed)
    assert (changed in listed.short_fields) is (needed == 3)
