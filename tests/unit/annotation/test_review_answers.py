"""The rules of an expert's answer to a doubtful field of her review batch (UC-16 main.3, E6 to E9).

Each test arranges a review batch that an expert took (tests/support/review_answers.py), acts
once, and asserts on the rows, the records or the refusal; the world's folder goes with the test.
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation import errors
from pacha.shared_kernel.dtos import Answer, BoxSummary, TrackEdit
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    BoxOrigin,
    PersonStatus,
    Role,
    TaxonRank,
    TrackKind,
)
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import MediaId, TrackId
from tests.support.annotation import PartitionWorld
from tests.support.consensus import land_waiting, queue_as_disagreeing
from tests.support.review_answers import ReviewScene


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[ReviewScene]:
    """Open a world with a review batch that an expert took, and close it after the test."""
    with PartitionWorld.open(tmp_path) as world:
        yield ReviewScene.take(world)


def _answer(scene: ReviewScene, answer: Answer) -> None:
    scene.world.service.record_answer(scene.expert, scene.field, answer)


def _acts(scene: ReviewScene) -> int:
    return len(scene.world.outbox.appended)


def _refused(
    scene: ReviewScene, error: type[Exception], answer: Answer, *, because: str | None = None
) -> None:
    before = _acts(scene)
    with pytest.raises(error, match=because):
        _answer(scene, answer)
    assert _acts(scene) == before
    assert not scene.rows_of_answers()


def test_a_specialist_answers_a_field_that_is_not_final(scene: ReviewScene) -> None:
    scene.world.people.give(scene.expert, Role.SPECIALIST)

    _answer(scene, scene.value_answer())

    assert len(scene.rows_of_answers()) == 1


def test_a_specialist_answers_nothing_once_the_field_is_final(scene: ReviewScene) -> None:
    scene.world.people.give(scene.expert, Role.SPECIALIST)
    scene.scene.finalise(scene.sequence, scene.observation_field)

    _refused(scene, errors.AnswererLostRole, scene.value_answer())


def test_an_expert_answers_a_field_that_became_final_while_she_reviewed(
    scene: ReviewScene,
) -> None:
    # The field stays Final and her answer counts, since the consensus rule reopens it (UC-16 E6).
    scene.scene.finalise(scene.sequence, scene.observation_field)

    _answer(scene, scene.value_answer())

    assert len(scene.rows_of_answers()) == 1


def test_an_inactive_expert_answers_nothing(scene: ReviewScene) -> None:
    scene.world.people.give(scene.expert, Role.EXPERT, status=PersonStatus.INACTIVE)

    _refused(scene, errors.AnswererLostRole, scene.value_answer())


def test_only_her_own_locked_answer_locks_her(scene: ReviewScene) -> None:
    other = scene.another_expert()
    earlier = scene.scene.seed_answer(other, scene.sequence, scene.observation_field)
    with scene.world.own.transaction() as connection:
        connection.execute("UPDATE answer SET locked = 1 WHERE id = ?", (earlier,))

    _answer(scene, scene.value_answer())

    assert len(scene.rows_of_answers()) == 2


def test_a_person_who_lost_her_role_is_told_so_before_her_assignment_is_checked(
    scene: ReviewScene,
) -> None:
    scene.world.people.give(scene.expert, Role.EXPERT, status=PersonStatus.INACTIVE)
    scene.close(scene.assignment, "Cancelled")

    _refused(scene, errors.AnswererLostRole, scene.value_answer())


def test_a_closed_assignment_is_told_before_a_locked_answer(scene: ReviewScene) -> None:
    earlier = scene.scene.seed_answer(scene.expert, scene.sequence, scene.observation_field)
    with scene.world.own.transaction() as connection:
        connection.execute("UPDATE answer SET locked = 1 WHERE id = ?", (earlier,))
    scene.close(scene.assignment, "Handed back")

    with pytest.raises(errors.AssignmentNoLongerOpen):
        _answer(scene, scene.value_answer())


def test_a_complete_assignment_still_takes_her_answer(scene: ReviewScene) -> None:
    # Exception X3 names only Reassigned, Handed back and Cancelled, and an answer that arrives
    # after the assignment became Complete counts as one more vote (UC-19 E7).
    scene.close(scene.assignment, "Complete")

    _answer(scene, scene.value_answer())

    (row,) = scene.rows_of_answers()
    assert row[3] == str(scene.assignment)


def test_a_review_batch_that_a_coordinator_cancelled_holds_no_open_assignment(
    scene: ReviewScene,
) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute("UPDATE batch SET state = 'Cancelled'")

    with pytest.raises(errors.AssignmentNoLongerOpen):
        _answer(scene, scene.value_answer())


def test_an_answer_of_hers_that_is_not_locked_does_not_lock_her(scene: ReviewScene) -> None:
    scene.scene.seed_answer(scene.expert, scene.sequence, scene.observation_field)

    _answer(scene, scene.value_answer())

    assert len(scene.rows_of_answers()) == 2


def test_the_lock_leaves_a_field_open_to_her_while_her_review_batch_asks_it(
    scene: ReviewScene,
) -> None:
    scene.scene.seed_answer(scene.expert, scene.sequence, scene.observation_field)

    lock = scene.world.service.get_answer_lock(scene.expert, scene.field)

    assert not lock.locked


def test_an_answer_that_a_coordinator_discarded_locks_nobody(scene: ReviewScene) -> None:
    earlier = scene.scene.seed_answer(scene.expert, scene.sequence, scene.observation_field)
    with scene.world.own.transaction() as connection:
        connection.execute("UPDATE answer SET locked = 1 WHERE id = ?", (earlier,))
    scene.scene.seed_discard(earlier)

    _answer(scene, scene.value_answer())

    assert len(scene.rows_of_answers()) == 2


def test_her_answer_goes_through_the_escalation_when_her_review_assignment_closed(
    scene: ReviewScene,
) -> None:
    scene.world.clock.advance(dt.timedelta(minutes=1))
    escalation = scene.escalate_to(scene.expert)
    scene.close(scene.assignment, "Handed back")

    _answer(scene, scene.value_answer())

    (row,) = scene.rows_of_answers()
    assert row[3] == str(escalation)
    (opening,) = scene.world.outbox.appended[-1][-1:]
    assert (opening.type, str(opening.superseded_record)) == ("EscalationChange", str(escalation))


def test_her_answer_goes_through_the_earliest_assignment_that_is_open(scene: ReviewScene) -> None:
    scene.world.clock.advance(dt.timedelta(minutes=1))
    scene.escalate_to(scene.expert)

    _answer(scene, scene.value_answer())

    (row,) = scene.rows_of_answers()
    assert row[3] == str(scene.assignment)


def test_her_answer_goes_through_the_assignment_that_was_issued_first_whatever_the_identifiers(
    scene: ReviewScene,
) -> None:
    scene.world.clock.advance(dt.timedelta(minutes=1))
    escalation = scene.escalate_to(scene.expert)
    # The take's identifier is the smaller one, but its issue time is later than the escalation's.
    later = to_column(scene.world.clock.now() + dt.timedelta(minutes=2))
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE assignment SET issued_at = ? WHERE id = ?", (later, str(scene.assignment))
        )

    _answer(scene, scene.value_answer())

    (row,) = scene.rows_of_answers()
    assert row[3] == str(escalation)


def test_an_unheld_field_that_is_neither_final_nor_waiting_takes_no_answer(
    scene: ReviewScene,
) -> None:
    other_batch_field = scene.fields[1]
    with scene.world.own.transaction() as connection:
        connection.execute("UPDATE held_field SET held = 0")
        connection.execute("UPDATE review_queue_entry SET waiting = 0")

    with pytest.raises(InvalidInputError):
        scene.world.service.record_answer(scene.expert, other_batch_field, scene.value_answer())

    assert not scene.rows_of_answers()


def test_a_review_batch_takes_no_answer_before_the_take_arrives(scene: ReviewScene) -> None:
    # PACHA may take back a take that waits, and her answer would then never count (UC-01 E9).
    # The field waits in the review queue, so an expert with no take of it could correct it (I-19).
    queue_as_disagreeing(scene.world, [scene.field])
    taker = scene.another_expert()
    scene.world.service.take_batch(taker, scene.offer.batch)
    before = _acts(scene)

    with pytest.raises(InvalidInputError):
        scene.world.service.record_answer(taker, scene.field, scene.value_answer())
    saved_while_the_take_waits = _acts(scene) - before
    land_waiting(scene.world)
    scene.world.service.record_answer(taker, scene.field, scene.value_answer())

    assert saved_while_the_take_waits == 0
    assert [row[1] for row in scene.rows_of_answers()] == [str(taker)]


def test_the_first_answer_opens_the_assignment_and_the_second_does_not_open_it_again(
    scene: ReviewScene,
) -> None:
    _answer(scene, scene.value_answer())
    scene.world.clock.advance(dt.timedelta(minutes=1))
    scene.world.service.record_answer(scene.expert, scene.fields[1], scene.value_answer())

    records = [record for act in scene.world.outbox.appended for record in act]
    changes = [r for r in records if r.type == "BatchAssignment" and r.superseded_record]
    assert len(changes) == 1


@pytest.mark.parametrize(
    "given",
    [
        {"value": None},
        {"count": 2},
    ],
)
def test_a_list_field_takes_one_value_and_no_count(
    scene: ReviewScene, given: dict[str, object]
) -> None:
    answer = scene.value_answer().model_copy(update=given)

    _refused(scene, InvalidInputError, answer, because="takes a value and no other part")


@pytest.mark.parametrize(
    "given",
    [
        {"count": None},
        {"value": "3"},
    ],
)
def test_a_number_field_takes_a_count_and_no_value(
    scene: ReviewScene, given: dict[str, object]
) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation_field SET kind = 'number' WHERE id = ?",
            (str(scene.observation_field),),
        )
    answer = scene.value_answer().model_copy(update={"value": None, "count": 2, **given})

    _refused(scene, InvalidInputError, answer, because="takes a count and no other part")


def test_a_value_that_the_field_does_not_list_is_refused(scene: ReviewScene) -> None:
    answer = scene.value_answer().model_copy(update={"value": str(uuid.uuid4())})

    _refused(scene, UnknownIdentifierError, answer)


def test_a_rank_that_the_value_does_not_have_is_refused(scene: ReviewScene) -> None:
    answer = scene.value_answer().model_copy(update={"rank": TaxonRank.GENUS})

    _refused(scene, InvalidInputError, answer)


def _species_of_rank(scene: ReviewScene, rank: str) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO species (id, scientific_name, rank, feeding_guild, sensitive,"
            ' identified_individually, taxonomic_group, "group")'
            " VALUES (?, 'Tapirus pinchaque', ?, NULL, 0, 0, NULL, NULL)",
            (str(scene.values[0]), rank),
        )


def test_a_rank_that_the_species_value_has_is_taken(scene: ReviewScene) -> None:
    _species_of_rank(scene, "genus")
    answer = scene.value_answer().model_copy(update={"rank": TaxonRank.GENUS})

    _answer(scene, answer)

    assert len(scene.rows_of_answers()) == 1


def test_a_rank_that_the_species_value_lacks_is_refused(scene: ReviewScene) -> None:
    _species_of_rank(scene, "species")
    answer = scene.value_answer().model_copy(update={"rank": TaxonRank.GENUS})

    _refused(scene, InvalidInputError, answer, because="is not a value of the rank genus")


def test_an_unknown_answer_names_no_value_so_its_rank_checks_nothing(scene: ReviewScene) -> None:
    answer = scene.kind_answer(AnswerKind.UNKNOWN).model_copy(update={"rank": TaxonRank.GENUS})

    _answer(scene, answer)

    assert len(scene.rows_of_answers()) == 1


def test_a_track_of_another_sequence_is_refused(scene: ReviewScene) -> None:
    edit = scene.drawn(track=TrackId(uuid.uuid4()))

    _refused(scene, UnknownIdentifierError, scene.value_answer(tracks=(edit,)))


def test_a_box_on_a_medium_outside_the_sequence_is_refused(scene: ReviewScene) -> None:
    edit = scene.drawn()
    stray = edit.boxes[0].model_copy(update={"media": MediaId(uuid.uuid4())})
    edit = edit.model_copy(update={"boxes": (stray,)})

    _refused(scene, InvalidInputError, scene.value_answer(tracks=(edit,)))


def test_a_box_that_belongs_to_another_animal_is_refused(scene: ReviewScene) -> None:
    another = TrackId(uuid.uuid4())
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO track (id, number, kind, origin, sequence, individual)"
            " VALUES (?, 2, 'animal', 'drawn', ?, NULL)",
            (str(another), str(scene.sequence)),
        )

    _refused(scene, InvalidInputError, scene.value_answer(tracks=(scene.drawn(track=another),)))


def test_a_box_that_the_detector_proposed_is_no_box_that_she_fixed(scene: ReviewScene) -> None:
    edit = scene.drawn()
    detected = edit.boxes[0].model_copy(update={"origin": BoxOrigin.PROPOSED_BY_DETECTOR})

    _refused(
        scene,
        InvalidInputError,
        scene.value_answer(tracks=(edit.model_copy(update={"boxes": (detected,)}),)),
    )


def test_a_box_that_pacha_filled_keeps_its_kind(scene: ReviewScene) -> None:
    edit = scene.drawn()
    filled = [box.model_copy(update={"origin": BoxOrigin.FILLED_BY_PACHA}) for box in edit.boxes]

    _answer(scene, scene.value_answer(tracks=(edit.model_copy(update={"boxes": tuple(filled)}),)))

    kinds = scene.world.rows(
        "SELECT kind FROM bounding_box WHERE observation IN (SELECT id FROM answer)"
    )
    assert {row[0] for row in kinds} == {"filled"}


def test_the_annotators_boxes_stay_as_they_were(scene: ReviewScene) -> None:
    before = scene.world.rows("SELECT id, box, kind FROM bounding_box ORDER BY id")

    _answer(scene, scene.value_answer(tracks=(scene.drawn(),)))

    after = scene.world.rows("SELECT id, box, kind FROM bounding_box ORDER BY id")
    assert set(before) <= set(after)
    assert len(after) == len(before) + 2


def test_a_person_value_marks_the_media_of_the_track_not_public(scene: ReviewScene) -> None:
    answer = scene.value_answer().model_copy(update={"value": str(scene.person)})

    _answer(scene, answer)

    marks = scene.world.rows("SELECT medium FROM not_public_mark ORDER BY medium")
    assert {row[0] for row in marks} == {str(medium) for medium in scene.media}


def test_a_vehicle_track_marks_the_media_of_its_boxes_whatever_the_value_is(
    scene: ReviewScene,
) -> None:
    _answer(scene, scene.value_answer(tracks=(scene.drawn(TrackKind.VEHICLE),)))

    marks = scene.world.rows("SELECT medium FROM not_public_mark ORDER BY medium")
    assert [row[0] for row in marks] == sorted(str(medium) for medium in scene.media)


def test_a_person_value_on_a_vehicle_track_marks_each_medium_once(scene: ReviewScene) -> None:
    answer = scene.value_answer(tracks=(scene.drawn(TrackKind.VEHICLE),))
    answer = answer.model_copy(update={"value": str(scene.person)})

    _answer(scene, answer)

    marks = scene.world.rows("SELECT medium FROM not_public_mark")
    assert len(marks) == len(scene.media)


def test_an_animal_answer_marks_no_medium(scene: ReviewScene) -> None:
    _answer(scene, scene.value_answer(tracks=(scene.drawn(),)))

    assert not scene.world.rows("SELECT 1 FROM not_public_mark")


def test_her_unknown_is_a_vote_and_writes_no_doubt(scene: ReviewScene) -> None:
    _answer(scene, scene.kind_answer(AnswerKind.UNKNOWN))

    assert not scene.world.rows("SELECT 1 FROM message")
    (row,) = scene.rows_of_answers()
    assert row[5] == "unknown"


def test_an_answer_that_waits_in_the_outbox_counts_once_its_assignment_is_open(
    scene: ReviewScene,
) -> None:
    _answer(scene, scene.value_answer(tracks=(scene.drawn(),)))
    records = [record for act in scene.world.outbox.appended[-1:] for record in act]

    scene.world.arrive(*records)

    assert scene.world.rows("SELECT counted FROM answer") == [(1,)]
    assert (
        len(
            scene.world.rows(
                "SELECT 1 FROM bounding_box WHERE observation IN (SELECT id FROM answer)"
            )
        )
        == 2
    )


def test_an_answer_through_a_closed_assignment_does_not_count_on_arrival(
    scene: ReviewScene,
) -> None:
    _answer(scene, scene.value_answer())
    records = [record for act in scene.world.outbox.appended[-1:] for record in act]
    scene.close(scene.assignment, "Cancelled")

    scene.world.arrive(*records)

    assert scene.world.rows("SELECT counted FROM answer") == [(0,)]


def test_an_answer_through_an_escalation_counts_on_arrival(scene: ReviewScene) -> None:
    scene.world.clock.advance(dt.timedelta(minutes=1))
    scene.escalate_to(scene.expert)
    scene.close(scene.assignment, "Handed back")
    _answer(scene, scene.value_answer(tracks=(scene.drawn(),)))
    records = [record for act in scene.world.outbox.appended[-1:] for record in act]

    scene.world.arrive(*records)

    assert scene.world.rows("SELECT counted FROM answer") == [(1,)]
    assert (
        len(
            scene.world.rows(
                "SELECT 1 FROM bounding_box WHERE observation IN (SELECT id FROM answer)"
            )
        )
        == 2
    )
    # Her answer to the only field of the escalation leaves no field to answer (UC-19 E8.2).
    assert scene.world.rows("SELECT state FROM assignment WHERE kind = 'escalation'") == [
        ("Complete",)
    ]


def test_a_box_edit_of_no_track_belongs_to_the_answer_on_the_field(scene: ReviewScene) -> None:
    edit = TrackEdit(
        track=None,
        kind=TrackKind.ANIMAL,
        boxes=(
            BoxSummary(
                media=scene.media[0],
                bbox_x=0.1,
                bbox_y=0.1,
                bbox_width=0.2,
                bbox_height=0.2,
                origin=BoxOrigin.PLACED_BY_PERSON,
            ),
        ),
    )

    _answer(scene, scene.value_answer(tracks=(edit,)))

    rows = scene.world.rows(
        "SELECT track FROM bounding_box WHERE observation IN (SELECT id FROM answer)"
    )
    assert rows == [(str(scene.track),)]


def test_the_review_batch_holds_the_rows_of_every_animal_of_its_doubtful_field(
    scene: ReviewScene,
) -> None:
    second = scene.add_animal()

    scene.world.service.record_answer(scene.expert, second, scene.value_answer())

    (row,) = scene.rows_of_answers()
    assert (row[2], row[3]) == (str(second), str(scene.assignment))
