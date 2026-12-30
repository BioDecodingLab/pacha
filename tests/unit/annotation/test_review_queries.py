"""What the review queries show an expert: the next doubtful field, her lock, the escalation.

Each test reads one rule that shapes a result, over the review batch of tests/support/
review_queries.py: three doubtful fields in three sequences, the first the least certain
(UC-16, UC-19). The file is the module's own SQLite file, opened by the test.
"""

import datetime as dt
import uuid
from pathlib import Path
from typing import Final

import pytest

from pacha.annotation.consensus.rule import Rule
from pacha.annotation.defaults import DEFAULT_RULE
from pacha.annotation.errors import AnswerLocked, AssignmentNoLongerOpen
from pacha.shared_kernel.dtos import (
    BatchPosition,
    Doubt,
    HeightBand,
    PeopleAndVehicles,
    UnsavedWork,
)
from pacha.shared_kernel.enumerations import (
    AssignmentState,
    Direction,
    FieldState,
    MediaFileStatus,
    RefusalReason,
    ReviewReason,
    Role,
    Severity,
    WaitsFor,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import database_digest, to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    MediaId,
    ModelId,
    PersonId,
    SequenceId,
)
from tests.support.annotation import PartitionWorld
from tests.support.review_queries import ReviewQueue
from tests.support.review_votes import ReviewVotes

_RULE = Rule.of(DEFAULT_RULE)


@pytest.fixture(name="queue")
def _queue(tmp_path: Path) -> object:
    with PartitionWorld.open(tmp_path) as world:
        yield ReviewQueue.take(world)


# The next field.


def test_the_next_field_is_the_least_certain_with_its_reason_and_who_flagged_it(
    queue: ReviewQueue,
) -> None:
    scene = queue.scene

    shown = queue.world.service.get_next_doubtful_field(
        scene.expert, scene.assignment, local_media_only=False
    )

    assert shown is not None
    assert shown.sequence == scene.sequence
    assert [(each.field, each.reasons) for each in shown.fields] == [
        (scene.field, frozenset({ReviewReason.FLAG}))
    ]
    assert shown.fields[0].flagged_by == str(queue.flagger)
    assert shown.fields[0].animal == scene.track


def test_a_review_batch_shows_no_field_before_the_take_arrives(queue: ReviewQueue) -> None:
    # The assignment shows only once the take counts (UC-01 main.4, E9.1).
    service, taker = queue.world.service, queue.scene.another_expert()
    service.take_batch(taker, queue.scene.offer.batch)

    while_the_take_waits = service.get_next_doubtful_field(taker, None, local_media_only=False)
    queue.land()
    once_it_arrived = service.get_next_doubtful_field(taker, None, local_media_only=False)

    assert while_the_take_waits is None
    assert once_it_arrived is not None
    assert once_it_arrived.batch == queue.scene.offer.batch


def test_a_field_whose_only_answer_of_hers_was_discarded_is_left_for_her_again(
    queue: ReviewQueue,
) -> None:
    scene = queue.scene
    queue.answer()
    queue.discard_answers_of(scene.expert)
    queue.queue(scene.field, ReviewReason.ANSWERS_DISAGREE)

    shown = queue.world.service.get_next_doubtful_field(scene.expert, None, local_media_only=False)

    assert shown is not None
    assert {shown.sequence, *shown.sequences_left} == set(scene.offer.sequences)


def test_a_flagged_answer_of_hers_that_was_discarded_no_longer_sets_the_field_aside(
    queue: ReviewQueue,
) -> None:
    scene = queue.scene
    queue.answer()
    with queue.world.own.transaction() as connection:
        connection.execute(
            "UPDATE answer SET flagged = 1 WHERE classified_by = ?", (str(scene.expert),)
        )
    queue.discard_answers_of(scene.expert)
    queue.queue(scene.field, ReviewReason.ANSWERS_DISAGREE)

    shown = queue.world.service.get_next_doubtful_field(scene.expert, None, local_media_only=False)

    assert shown is not None
    assert {shown.sequence, *shown.sequences_left} == set(scene.offer.sequences)


def test_the_next_field_of_a_named_escalation_is_the_escalated_one(queue: ReviewQueue) -> None:
    # She holds a review batch of three fields and one field that another expert escalated to
    # her, and the screen of the escalation asks for that assignment alone (UC-16 V13).
    scene = queue.scene
    escalation = scene.escalate_to(scene.expert, scene.fields[1])

    shown = queue.world.service.get_next_doubtful_field(
        scene.expert, escalation, local_media_only=False
    )

    assert shown is not None
    assert (shown.assignment, shown.batch, shown.sequence) == (
        escalation,
        None,
        scene.offer.sequences[1],
    )


def test_the_next_field_names_its_place_in_the_batch_and_the_sequences_left(
    queue: ReviewQueue,
) -> None:
    scene = queue.scene

    shown = queue.world.service.get_next_doubtful_field(scene.expert, None, local_media_only=False)

    assert shown is not None
    assert shown.position == BatchPosition(position=1, total=3)
    assert shown.sequences_left == tuple(scene.offer.sequences[1:])
    assert shown.batch == scene.offer.batch


def test_the_next_field_shows_the_place_and_the_media_of_its_sequence(queue: ReviewQueue) -> None:
    scene = queue.scene
    queue.world.media.statuses[scene.media[0]] = MediaFileStatus.IN_RECYCLE_BIN

    shown = queue.world.service.get_next_doubtful_field(scene.expert, None, local_media_only=False)

    assert shown is not None
    assert (shown.place.station, shown.place.date) == ("INV01", dt.date(2030, 1, 7))
    assert [(each.medium, each.status) for each in shown.media] == [
        (scene.media[0], MediaFileStatus.IN_RECYCLE_BIN),
        (scene.media[1], None),
    ]
    assert [each.track for each in shown.tracks] == [scene.track]


def test_a_station_with_no_altitude_shows_no_height_band(queue: ReviewQueue) -> None:
    scene = queue.scene

    shown = queue.world.service.get_next_doubtful_field(scene.expert, None, local_media_only=False)

    assert shown is not None
    assert shown.place.height_band is None


def test_a_station_with_an_altitude_shows_its_band_of_500_metres(queue: ReviewQueue) -> None:
    scene = queue.scene
    deployment = queue.world.reads.facts[scene.sequence].deployment
    band = HeightBand(from_metres=3500, to_metres=4000)
    queue.world.reads.bands[deployment] = band

    shown = queue.world.service.get_next_doubtful_field(scene.expert, None, local_media_only=False)

    assert shown is not None
    assert shown.place.height_band == band


def test_the_next_field_keeps_every_earlier_answer_and_the_conversation_hidden(
    queue: ReviewQueue,
) -> None:
    scene = queue.scene
    annotator = queue.other_answer()
    queue.propose(ModelId(uuid.uuid4()), 0.54)
    queue.write_message(annotator, "tigrillo or margay, the tail looks long")

    shown = queue.world.service.get_next_doubtful_field(scene.expert, None, local_media_only=False)

    assert shown is not None
    text = str(shown.model_dump())
    for hidden in (str(annotator), str(scene.values[0]), "tigrillo", "0.54"):
        assert hidden not in text


def test_an_escalated_field_comes_before_the_review_batchs_own_fields(queue: ReviewQueue) -> None:
    scene = queue.scene
    escalation = scene.escalate_to(scene.expert, scene.fields[2])

    shown = queue.world.service.get_next_doubtful_field(scene.expert, None, local_media_only=False)

    assert shown is not None
    assert (shown.sequence, shown.assignment, shown.batch) == (
        scene.offer.sequences[2],
        escalation,
        None,
    )


def test_a_field_she_answered_leaves_her_fields_and_the_next_comes(queue: ReviewQueue) -> None:
    scene = queue.scene
    queue.answer()

    shown = queue.world.service.get_next_doubtful_field(scene.expert, None, local_media_only=False)

    assert shown is not None
    assert shown.sequence == scene.offer.sequences[1]
    assert shown.position == BatchPosition(position=2, total=3)


def test_a_field_she_flagged_as_an_annotator_is_left_for_another_expert(
    queue: ReviewQueue,
) -> None:
    scene = queue.scene
    with queue.world.own.transaction() as connection:
        connection.execute(
            "UPDATE review_queue_entry SET raised_by = ? WHERE field_of_a_sequence = ?",
            (str(scene.expert), str(scene.field)),
        )

    shown = queue.world.service.get_next_doubtful_field(scene.expert, None, local_media_only=False)

    assert shown is not None
    assert shown.sequence == scene.offer.sequences[1]


def test_a_field_whose_answers_she_showed_as_a_coordinator_is_left_for_another_expert(
    queue: ReviewQueue,
) -> None:
    scene = queue.scene
    scene.another_expert()
    queue.world.service.open_field_answers(scene.expert, {scene.field})

    shown = queue.world.service.get_next_doubtful_field(scene.expert, None, local_media_only=False)

    assert shown is not None
    assert shown.sequence == scene.offer.sequences[1]


def test_the_only_active_expert_gets_back_a_field_whose_answers_she_showed_marked_not_blind(
    queue: ReviewQueue,
) -> None:
    # The specialist beside her is no other expert (UC-16 E9.2).
    scene = queue.scene
    scene.another_expert(Role.SPECIALIST)
    queue.world.service.open_field_answers(scene.expert, {scene.field})

    shown = queue.world.service.get_next_doubtful_field(scene.expert, None, local_media_only=False)

    assert shown is not None
    assert [(each.field, each.not_blind) for each in shown.fields] == [(scene.field, True)]


def test_a_field_that_no_queue_entry_waits_for_is_no_longer_doubtful(queue: ReviewQueue) -> None:
    scene = queue.scene
    with queue.world.own.transaction() as connection:
        connection.execute("UPDATE review_queue_entry SET waiting = 0")

    assert (
        queue.world.service.get_next_doubtful_field(scene.expert, None, local_media_only=False)
        is None
    )


def test_a_field_she_set_aside_comes_back_after_the_others(queue: ReviewQueue) -> None:
    scene = queue.scene
    work = UnsavedWork(tracks=(), track_answers=(), chosen_value=str(scene.values[0]))
    queue.world.service.set_aside_field(scene.expert, scene.field, work)

    shown = queue.world.service.get_next_doubtful_field(
        scene.expert, scene.assignment, local_media_only=False
    )

    assert shown is not None
    assert shown.sequence == scene.offer.sequences[1]


def _return_from_repair(
    queue: ReviewQueue, sequence: SequenceId, *, minutes_after: int, of: AssignmentId
) -> None:
    """Write that a sequence left repair some minutes after an assignment was issued."""
    ((issued,),) = queue.world.rows("SELECT issued_at FROM assignment WHERE id = ?", str(of))
    returned = dt.datetime.fromisoformat(str(issued)) + dt.timedelta(minutes=minutes_after)
    with queue.world.own.transaction() as connection:
        connection.execute(
            "INSERT OR REPLACE INTO sequence_repair (sequence, in_repair, returned_at)"
            " VALUES (?, 0, ?)",
            (str(sequence), to_column(returned)),
        )


@pytest.mark.parametrize(
    ("minutes", "next_up"), [(0, 0), (1, 1)], ids=["at the issue", "after the issue"]
)
def test_a_field_comes_last_when_its_sequence_came_back_after_her_assignment_was_issued(
    queue: ReviewQueue, minutes: int, next_up: int
) -> None:
    scene = queue.scene
    _return_from_repair(queue, scene.offer.sequences[0], minutes_after=minutes, of=scene.assignment)

    shown = queue.world.service.get_next_doubtful_field(
        scene.expert, scene.assignment, local_media_only=False
    )

    assert shown is not None
    assert shown.sequence == scene.offer.sequences[next_up]


# The escalation reaches her this many minutes after the review batch was issued.
_MINUTES_TO_ESCALATION: Final = 10


@pytest.mark.parametrize(
    ("minutes", "next_up"),
    [
        (_MINUTES_TO_ESCALATION - 5, 2),
        (_MINUTES_TO_ESCALATION, 2),
        (_MINUTES_TO_ESCALATION + 1, 0),
    ],
    ids=["between the two issues", "at the issue of the escalation", "after both issues"],
)
def test_an_escalated_field_is_judged_by_the_issue_of_its_escalation(
    queue: ReviewQueue, minutes: int, next_up: int
) -> None:
    # The batch was issued first and the escalation of its third field ten minutes later, and the
    # sequence of that field came back `minutes` after the batch. A return between the two issues
    # puts the batch row last, since it came during the batch, but not the escalated row, which
    # reached her after the return. A return at the escalation's own issue changes nothing, and
    # only one after it puts the escalated row last too (UC-16 main.1, E1.2).
    scene = queue.scene
    queue.world.clock.advance(dt.timedelta(minutes=_MINUTES_TO_ESCALATION))
    scene.escalate_to(scene.expert, scene.fields[2])
    _return_from_repair(queue, scene.offer.sequences[2], minutes_after=minutes, of=scene.assignment)

    shown = queue.world.service.get_next_doubtful_field(scene.expert, None, local_media_only=False)

    assert shown is not None
    assert shown.sequence == scene.offer.sequences[next_up]


def test_without_the_cloud_store_only_a_field_whose_media_are_here_comes(
    queue: ReviewQueue,
) -> None:
    scene = queue.scene
    queue.world.media.here.add(scene.offer.sequences[1])

    shown = queue.world.service.get_next_doubtful_field(scene.expert, None, local_media_only=True)

    assert shown is not None
    assert shown.sequence == scene.offer.sequences[1]
    assert shown.sequences_left == ()


def test_without_the_cloud_store_and_without_media_here_no_field_comes(
    queue: ReviewQueue,
) -> None:
    scene = queue.scene

    assert (
        queue.world.service.get_next_doubtful_field(scene.expert, None, local_media_only=True)
        is None
    )


@pytest.mark.parametrize(
    "state",
    [AssignmentState.REASSIGNED, AssignmentState.HANDED_BACK, AssignmentState.CANCELLED],
)
def test_an_assignment_closed_meanwhile_is_refused_with_its_reason(
    queue: ReviewQueue, state: AssignmentState
) -> None:
    scene = queue.scene
    scene.close(scene.assignment, state.value)

    with pytest.raises(AssignmentNoLongerOpen):
        queue.world.service.get_next_doubtful_field(
            scene.expert, scene.assignment, local_media_only=False
        )


def test_a_complete_assignment_has_nothing_left_and_is_no_error(queue: ReviewQueue) -> None:
    scene = queue.scene
    scene.close(scene.assignment, AssignmentState.COMPLETE.value)

    assert (
        queue.world.service.get_next_doubtful_field(
            scene.expert, scene.assignment, local_media_only=False
        )
        is None
    )


def test_an_assignment_that_does_not_exist_names_nothing(queue: ReviewQueue) -> None:
    with pytest.raises(UnknownIdentifierError):
        queue.world.service.get_next_doubtful_field(
            queue.scene.expert,
            AssignmentId(uuid.uuid4()),
            local_media_only=False,
        )


# The neighbours of a field.


def test_the_neighbour_shows_all_the_doubtful_fields_of_its_batch_even_answered_ones(
    queue: ReviewQueue,
) -> None:
    scene = queue.scene
    queue.answer(row=scene.fields[1])

    shown = queue.world.service.get_adjacent_doubtful_field(
        scene.expert, scene.fields[0], Direction.NEXT
    )

    assert shown.sequence == scene.offer.sequences[1]
    assert shown.position == BatchPosition(position=2, total=3)
    assert shown.sequences_left == (scene.offer.sequences[0], scene.offer.sequences[2])


def test_the_previous_field_of_the_second_is_the_first(queue: ReviewQueue) -> None:
    scene = queue.scene

    shown = queue.world.service.get_adjacent_doubtful_field(
        scene.expert, scene.fields[1], Direction.PREVIOUS
    )

    assert shown.sequence == scene.sequence


def test_the_neighbour_of_an_escalated_field_reads_the_escalation_and_not_the_batch(
    queue: ReviewQueue,
) -> None:
    # Another expert escalated to her a field of the first sequence that no batch holds and the
    # second field of her batch. The screen of that escalation asks for the field after the first
    # one, which is in the escalation and not in her batch (UC-16 V11.1, V13).
    scene = queue.scene
    (extra, _) = ReviewVotes(queue).add_list_field(held=False)
    queue.queue(extra, ReviewReason.ANSWERS_DISAGREE)
    escalation = scene.escalate_to(scene.expert, extra, scene.fields[1])

    shown = queue.world.service.get_adjacent_doubtful_field(scene.expert, extra, Direction.NEXT)

    assert (shown.assignment, shown.batch, shown.sequence) == (
        escalation,
        None,
        scene.offer.sequences[1],
    )


def test_the_first_field_has_no_previous_one(queue: ReviewQueue) -> None:
    scene = queue.scene

    with pytest.raises(UnknownIdentifierError):
        queue.world.service.get_adjacent_doubtful_field(
            scene.expert, scene.fields[0], Direction.PREVIOUS
        )


def test_a_field_she_does_not_hold_has_no_neighbour(queue: ReviewQueue) -> None:
    other = queue.scene.another_expert()

    with pytest.raises(UnknownIdentifierError):
        queue.world.service.get_adjacent_doubtful_field(
            other, queue.scene.fields[0], Direction.NEXT
        )


# The lock of her answer.


def test_before_she_answers_nothing_is_locked_and_she_may_escalate(queue: ReviewQueue) -> None:
    lock = queue.world.service.get_answer_lock(queue.scene.expert, queue.scene.field)

    assert (lock.locked, lock.may_add_comment, lock.may_escalate) == (False, False, True)


def test_once_she_saved_her_answer_it_is_locked_and_takes_a_comment(queue: ReviewQueue) -> None:
    queue.answer()

    lock = queue.world.service.get_answer_lock(queue.scene.expert, queue.scene.field)

    assert (lock.locked, lock.may_add_comment, lock.may_escalate) == (True, True, True)


def test_her_saved_answer_is_locked_while_its_record_waits_and_a_second_answer_is_refused(
    queue: ReviewQueue,
) -> None:
    # The record waits in the outbox, up to a day offline, and she already sees the earlier
    # answers, so a changed answer would count their evidence twice (D-737, UC-16 main.4, QA-2).
    scene = queue.scene
    queue.world.service.record_answer(scene.expert, scene.field, scene.value_answer())
    before = database_digest(queue.world.own.connection)

    lock = queue.world.service.get_answer_lock(scene.expert, scene.field)
    with pytest.raises(AnswerLocked):
        queue.world.service.record_answer(
            scene.expert, scene.field, scene.value_answer(value=scene.values[1])
        )

    assert lock.locked is True
    assert database_digest(queue.world.own.connection) == before


def test_a_final_field_may_not_be_escalated(queue: ReviewQueue) -> None:
    with queue.world.own.transaction() as connection:
        connection.execute(
            "UPDATE field_of_a_sequence SET state = ? WHERE id = ?",
            (FieldState.FINAL.value, str(queue.scene.field)),
        )

    lock = queue.world.service.get_answer_lock(queue.scene.expert, queue.scene.field)

    assert lock.may_escalate is False


def test_a_specialist_never_escalates(queue: ReviewQueue) -> None:
    specialist = queue.scene.another_expert(Role.SPECIALIST)

    lock = queue.world.service.get_answer_lock(specialist, queue.scene.field)

    assert lock.may_escalate is False


# The escalation she issued.


def _escalate(queue: ReviewQueue, *rows: FieldOfASequenceId, to: PersonId | None) -> None:
    queue.world.service.escalate_fields(
        queue.scene.expert, set(rows), Doubt(reason=None, text="the head is hidden by a branch"), to
    )


def test_a_field_escalated_to_a_named_person_waits_for_her(queue: ReviewQueue) -> None:
    holder = queue.scene.another_expert()
    queue.world.people.names[holder] = "Freya"
    _escalate(queue, queue.scene.field, to=holder)

    outcome = queue.world.service.get_escalation_outcome(queue.scene.expert, {queue.scene.field})

    assert outcome.holder == "Freya"
    assert outcome.assignment is not None
    assert [(each.field, each.waits_for) for each in outcome.escalated] == [
        (queue.scene.field, WaitsFor.NAMED_PERSON)
    ]
    assert (outcome.refused, outcome.escalated_count) == ((), 1)


@pytest.mark.parametrize(
    ("needs_another_expert", "waits_for"),
    [(False, WaitsFor.NEXT_REVIEW_BATCH), (True, WaitsFor.COORDINATORS_LIST)],
)
def test_a_field_whose_named_person_gave_it_back_no_longer_waits_for_her(
    queue: ReviewQueue, *, needs_another_expert: bool, waits_for: WaitsFor
) -> None:
    # UC-16 V13.2, UC-19 E8: the person she named handed the escalation back, so the field waits
    # on the coordinators' list or for the next review batch, and no person holds it.
    field = queue.scene.field
    holder = queue.scene.another_expert()
    _escalate(queue, field, to=holder)
    queue.land()
    held = queue.world.service.get_escalation_outcome(queue.scene.expert, {field})
    assert held.assignment is not None
    # Giving a field back is a command that no task has built yet, so the test closes the
    # escalation as that command will, which leaves the person holding nothing.
    with queue.world.own.transaction() as connection:
        connection.execute(
            "UPDATE assignment SET state = ? WHERE id = ?",
            (AssignmentState.HANDED_BACK.value, str(held.assignment)),
        )
        connection.execute(
            "UPDATE field_of_a_sequence SET needs_another_expert = ? WHERE id = ?",
            (int(needs_another_expert), str(field)),
        )

    outcome = queue.world.service.get_escalation_outcome(queue.scene.expert, {field})

    assert [(each.field, each.waits_for) for each in outcome.escalated] == [(field, waits_for)]


def test_a_field_escalated_to_nobody_waits_for_the_next_review_batch(queue: ReviewQueue) -> None:
    _escalate(queue, queue.scene.field, to=None)

    outcome = queue.world.service.get_escalation_outcome(queue.scene.expert, {queue.scene.field})

    assert (outcome.assignment, outcome.holder) == (None, None)
    assert [each.waits_for for each in outcome.escalated] == [WaitsFor.NEXT_REVIEW_BATCH]


def test_a_field_escalated_to_nobody_that_needs_another_expert_waits_on_the_coordinators_list(
    queue: ReviewQueue,
) -> None:
    _escalate(queue, queue.scene.field, to=None)
    with queue.world.own.transaction() as connection:
        connection.execute(
            "UPDATE field_of_a_sequence SET needs_another_expert = 1 WHERE id = ?",
            (str(queue.scene.field),),
        )

    outcome = queue.world.service.get_escalation_outcome(queue.scene.expert, {queue.scene.field})

    assert [each.waits_for for each in outcome.escalated] == [WaitsFor.COORDINATORS_LIST]


def test_a_field_the_person_named_cannot_receive_stays_with_her_and_gives_the_reason(
    queue: ReviewQueue,
) -> None:
    holder = queue.scene.another_expert()
    queue.scene.scene.seed_answer(
        holder, queue.scene.offer.sequences[1], queue.scene.observation_field
    )
    _escalate(queue, queue.scene.fields[0], queue.scene.fields[1], to=holder)

    outcome = queue.world.service.get_escalation_outcome(
        queue.scene.expert, {queue.scene.fields[0], queue.scene.fields[1]}
    )

    assert [each.field for each in outcome.escalated] == [queue.scene.fields[0]]
    assert [(each.field, each.reason) for each in outcome.refused] == [
        (queue.scene.fields[1], RefusalReason.ALREADY_ANSWERED)
    ]
    assert outcome.escalated_count == 1


def test_the_outcome_of_a_field_that_does_not_exist_names_nothing_for_an_escalation(
    queue: ReviewQueue,
) -> None:
    with pytest.raises(UnknownIdentifierError):
        queue.world.service.get_escalation_outcome(
            queue.scene.expert, {FieldOfASequenceId(uuid.uuid4())}
        )


# The review's progress, its blanks and its assignments.


def test_the_progress_counts_the_fields_she_answered_and_those_she_escalated(
    queue: ReviewQueue,
) -> None:
    scene = queue.scene
    queue.answer()
    _escalate(queue, scene.fields[1], to=scene.another_expert())

    progress = queue.world.service.get_review_progress(scene.expert, scene.assignment)

    assert (progress.assignment, progress.answered, progress.escalated) == (scene.assignment, 1, 1)


def test_the_progress_leaves_out_a_field_that_another_expert_escalated(
    queue: ReviewQueue,
) -> None:
    # Another expert who also held the field sent it on, so it is no field that she escalated.
    scene = queue.scene
    scene.escalate_to(scene.another_expert(), scene.fields[1])

    progress = queue.world.service.get_review_progress(scene.expert, scene.assignment)

    assert (progress.answered, progress.escalated) == (0, 0)


def test_the_progress_leaves_out_an_answer_that_a_coordinator_discarded(
    queue: ReviewQueue,
) -> None:
    scene = queue.scene
    queue.answer()
    queue.discard_answers_of(scene.expert)

    progress = queue.world.service.get_review_progress(scene.expert, scene.assignment)

    assert progress.answered == 0


def test_the_progress_of_an_assignment_that_does_not_exist_names_nothing(
    queue: ReviewQueue,
) -> None:
    with pytest.raises(UnknownIdentifierError):
        queue.world.service.get_review_progress(queue.scene.expert, AssignmentId(uuid.uuid4()))


def test_the_sweep_shows_the_least_certain_blank_with_the_detectors_surest_box_first(
    queue: ReviewQueue,
) -> None:
    scene = queue.scene
    queue.queue(scene.fields[2], ReviewReason.BLANK_DRAWN_FOR_THE_AUDIT)
    queue.queue(scene.fields[1], ReviewReason.DISPUTED_BLANK)
    with queue.world.own.transaction() as connection:
        connection.execute(
            "UPDATE bounding_box SET kind = 'detected', score = ? WHERE medium = ?",
            (0.41, str(scene.media[0])),
        )
        connection.execute(
            "UPDATE bounding_box SET kind = 'detected', score = ? WHERE medium = ?",
            (0.77, str(scene.media[1])),
        )
    queue.set_lead(scene.fields[2], 0.5)

    blank = queue.world.service.get_next_blank(scene.expert)

    assert blank is not None
    assert blank.field == scene.fields[2]
    assert blank.sequence == scene.offer.sequences[2]
    assert queue.world.service.get_next_blank(scene.expert) == blank


def test_the_sweep_leaves_a_blank_she_answered_and_ends_with_none(queue: ReviewQueue) -> None:
    scene = queue.scene
    queue.queue(scene.fields[0], ReviewReason.DISPUTED_BLANK)
    queue.answer()

    assert queue.world.service.get_next_blank(scene.expert) is None


def test_the_sweep_lists_the_overridden_boxes_with_the_highest_probability_first(
    queue: ReviewQueue,
) -> None:
    scene = queue.scene
    queue.queue(scene.fields[0], ReviewReason.DISPUTED_BLANK)
    with queue.world.own.transaction() as connection:
        connection.execute(
            "UPDATE bounding_box SET kind = 'detected', score = ? WHERE medium = ?",
            (0.41, str(scene.media[0])),
        )
        connection.execute(
            "UPDATE bounding_box SET kind = 'detected', score = ? WHERE medium = ?",
            (0.77, str(scene.media[1])),
        )

    blank = queue.world.service.get_next_blank(scene.expert)

    assert blank is not None
    assert [(each.media, each.probability) for each in blank.overridden_proposals] == [
        (scene.media[1], 0.77),
        (scene.media[0], 0.41),
    ]


def test_a_specialist_lists_her_open_review_and_escalation_assignments_with_their_limits(
    queue: ReviewQueue,
) -> None:
    scene = queue.scene
    specialist = scene.another_expert(Role.SPECIALIST)
    queue.world.time_limits.days[specialist] = 5
    queue.world.people.names[scene.expert] = "Greta"
    escalation = scene.escalate_to(specialist, scene.field, time_limit=dt.timedelta(days=5))

    listed = queue.world.service.list_review_assignments(specialist)

    assert [(each.assignment, each.batch, each.field) for each in listed] == [
        (escalation, None, scene.field)
    ]
    assert listed[0].time_limit == dt.date(2030, 1, 12)
    assert listed[0].assigned_by is not None


def test_a_closed_assignment_is_no_longer_listed_for_a_specialist(queue: ReviewQueue) -> None:
    scene = queue.scene
    specialist = scene.another_expert(Role.SPECIALIST)
    escalation = scene.escalate_to(specialist, scene.field)
    scene.close(escalation, AssignmentState.CANCELLED.value)

    assert queue.world.service.list_review_assignments(specialist) == []


# The consistency rules of her answer, and the people in the sequence.


def test_a_count_of_zero_blocks_her_answer(queue: ReviewQueue) -> None:
    scene = queue.scene
    answer = queue.counted_answer(0)

    found = queue.world.service.list_broken_consistency_rules(scene.expert, scene.field, answer)

    assert [(each.severity, each.part) for each in found] == [
        (Severity.ERROR, scene.observation_field)
    ]


def test_a_count_above_the_animals_of_the_sequence_asks_for_a_second_look(
    queue: ReviewQueue,
) -> None:
    scene = queue.scene
    answer = queue.counted_answer(2)

    found = queue.world.service.list_broken_consistency_rules(scene.expert, scene.field, answer)

    assert [each.severity for each in found] == [Severity.WARNING]


def test_the_people_and_vehicles_of_a_sequence_count_by_track_kind_and_list_unlifted_marks(
    queue: ReviewQueue,
) -> None:
    scene = queue.scene
    with queue.world.own.transaction() as connection:
        for number, kind in ((2, "person"), (3, "person"), (4, "vehicle")):
            connection.execute(
                "INSERT INTO track (id, number, kind, origin, sequence, individual)"
                " VALUES (?, ?, ?, 'drawn', ?, NULL)",
                (str(uuid.uuid4()), number, kind, str(scene.sequence)),
            )
        for lifted, medium in ((0, scene.media[0]), (1, scene.media[1])):
            connection.execute(
                "INSERT INTO not_public_mark (id, lifted, medium, lifted_by, set_by)"
                " VALUES (?, ?, ?, NULL, NULL)",
                (str(uuid.uuid4()), lifted, str(medium)),
            )
    queue.world.media.orders[scene.sequence] = scene.media

    found = queue.world.service.get_people_and_vehicles(scene.expert, scene.field)

    assert found == PeopleAndVehicles(
        people=2, vehicles=1, media_not_public=(MediaId(scene.media[0]),)
    )


# Rules that the first probe of the change found untested.


def test_an_escalation_that_a_coordinator_cancelled_holds_no_field_for_the_specialist(
    queue: ReviewQueue,
) -> None:
    scene = queue.scene
    specialist = scene.another_expert(Role.SPECIALIST)
    escalation = scene.escalate_to(specialist, scene.field)
    assert queue.world.service.get_next_doubtful_field(specialist, None, local_media_only=False)

    scene.close(escalation, AssignmentState.CANCELLED.value)

    assert (
        queue.world.service.get_next_doubtful_field(specialist, None, local_media_only=False)
        is None
    )


def test_the_newest_escalation_of_a_field_names_the_person_who_holds_it(
    queue: ReviewQueue,
) -> None:
    scene = queue.scene
    first, second = scene.another_expert(), scene.another_expert()
    queue.world.people.names[first], queue.world.people.names[second] = "Freya", "Hanna"
    queue.world.arrive(scene.escalation_record(first, scene.field, sender=scene.expert))
    queue.world.clock.advance(dt.timedelta(days=1))
    queue.world.arrive(scene.escalation_record(second, scene.field, sender=scene.expert))

    outcome = queue.world.service.get_escalation_outcome(scene.expert, {scene.field})

    assert outcome.holder == "Hanna"


def test_an_answer_that_a_coordinator_discarded_is_no_earlier_answer(queue: ReviewQueue) -> None:
    annotator = queue.other_answer()
    ((answer,),) = queue.world.rows("SELECT id FROM answer WHERE classified_by = ?", str(annotator))
    with queue.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO discard_discarded_answers (discard, answer) VALUES (?, ?)",
            (str(uuid.uuid4()), str(answer)),
        )
    queue.answer()

    shown = queue.world.service.get_answered_field(queue.scene.expert, queue.scene.field)

    assert shown.earlier_answers == ()


def test_the_author_of_a_message_addressed_to_someone_else_still_reads_it(
    queue: ReviewQueue,
) -> None:
    queue.write_message(queue.scene.expert, "for Nadia only", addressed_to=queue.flagger)
    queue.answer()

    shown = queue.world.service.get_answered_field(queue.scene.expert, queue.scene.field)

    assert [(each.text, each.addressed_to_me) for each in shown.conversation] == [
        ("for Nadia only", False)
    ]


def test_a_track_that_a_give_or_a_join_ended_shows_no_person(queue: ReviewQueue) -> None:
    scene = queue.scene
    ended = str(uuid.uuid4())
    with queue.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO track (id, number, kind, origin, sequence, individual)"
            " VALUES (?, 2, 'person', 'drawn', ?, NULL)",
            (ended, str(scene.sequence)),
        )
        connection.execute(
            "INSERT INTO removal_record (id, removed, arrived_at) VALUES (?, ?, NULL)",
            (str(uuid.uuid4()), ended),
        )
    queue.world.media.orders[scene.sequence] = scene.media

    found = queue.world.service.get_people_and_vehicles(scene.expert, scene.field)

    assert found.people == 0


def test_the_proposals_come_with_the_surest_first(queue: ReviewQueue) -> None:
    unsure, sure = ModelId(uuid.uuid4()), ModelId(uuid.uuid4())
    queue.propose(unsure, 0.3)
    queue.propose(sure, 0.9)
    queue.answer()

    shown = queue.world.service.get_answered_field(queue.scene.expert, queue.scene.field)

    assert [each.model for each in shown.proposals] == [sure, unsure]


def test_a_reason_that_no_longer_waits_is_no_reason_why_the_field_is_there(
    queue: ReviewQueue,
) -> None:
    scene = queue.scene
    queue.queue(scene.field, ReviewReason.ANSWERS_DISAGREE, waiting=False)

    shown = queue.world.service.get_next_doubtful_field(scene.expert, None, local_media_only=False)

    assert shown is not None
    assert shown.fields[0].reasons == frozenset({ReviewReason.FLAG})


def test_a_flag_that_no_longer_waits_names_nobody_as_the_one_who_flagged(
    queue: ReviewQueue,
) -> None:
    scene = queue.scene
    queue.queue(scene.field, ReviewReason.ANSWERS_DISAGREE)
    with queue.world.own.transaction() as connection:
        connection.execute(
            "UPDATE review_queue_entry SET waiting = 0"
            " WHERE field_of_a_sequence = ? AND reason = ?",
            (str(scene.field), ReviewReason.FLAG.value),
        )

    shown = queue.world.service.get_next_doubtful_field(scene.expert, None, local_media_only=False)

    assert shown is not None
    assert shown.fields[0].flagged_by is None
