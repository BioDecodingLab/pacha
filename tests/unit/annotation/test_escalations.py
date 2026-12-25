"""The rules of an expert's escalation of doubtful fields and of her work set aside (UC-19).

Each test arranges a review batch that an expert took (tests/support/review_answers.py), acts
once, and asserts on the rows, the records or the refusal; the world's folder goes with the test.
"""

import datetime as dt
import itertools
import json
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation import errors
from pacha.annotation.domain import Escalation, HeldField
from pacha.annotation.subscriber import HeldFieldHandler
from pacha.shared_kernel.dtos import Doubt, UnsavedWork
from pacha.shared_kernel.enumerations import FieldReaders, PersonStatus, Role
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldOfASequenceId,
    MediaId,
    ObservationFieldId,
    PersonId,
    RecordId,
    TrackId,
)
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import Interval
from tests.support.annotation import KEY, PartitionWorld
from tests.support.review_answers import ReviewScene

_DOUBT = Doubt(reason=None, text="la cola parece demasiado larga")


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[ReviewScene]:
    """Open a world with a review batch that an expert took, and close it after the test."""
    with PartitionWorld.open(tmp_path) as world:
        yield ReviewScene.take(world)


def _escalate(
    scene: ReviewScene,
    fields: set[FieldOfASequenceId],
    holder: PersonId | None,
    doubt: Doubt = _DOUBT,
) -> None:
    scene.world.service.escalate_fields(scene.expert, fields, doubt, holder)


def _last_act(scene: ReviewScene) -> list[Record]:
    return list(scene.world.outbox.appended[-1])


def _held(scene: ReviewScene) -> dict[str, int]:
    rows = scene.world.rows("SELECT field_of_a_sequence, held FROM held_field")
    return {str(row[0]): int(str(row[1])) for row in rows}


def test_a_field_that_the_person_named_answered_stays_in_her_batch(scene: ReviewScene) -> None:
    holder = scene.another_expert()
    scene.scene.seed_answer(holder, scene.offer.sequences[1], scene.observation_field)

    _escalate(scene, set(scene.fields), holder)

    held = _held(scene)
    assert held[str(scene.fields[0])] == 0
    assert held[str(scene.fields[1])] == 1
    (escalation,) = [r for r in _last_act(scene) if r.type == "Escalation"]
    assert escalation.body["escalated_fields"] == [str(scene.fields[0])]
    messages = [r for r in _last_act(scene) if r.type == "Message"]
    assert [m.body["field_of_a_sequence"] for m in messages] == [str(scene.fields[0])]


def test_a_field_that_the_person_named_flagged_cannot_go_back_to_her(scene: ReviewScene) -> None:
    holder = scene.another_expert()
    flagged = scene.scene.seed_answer(holder, scene.offer.sequences[0], scene.observation_field)
    with scene.world.own.transaction() as connection:
        connection.execute("UPDATE answer SET flagged = 1 WHERE id = ?", (flagged,))
    before = len(scene.world.outbox.appended)

    with pytest.raises(errors.RecipientCannotReceive):
        _escalate(scene, {scene.fields[0]}, holder)

    assert len(scene.world.outbox.appended) == before


@pytest.mark.parametrize(
    ("roles", "status"),
    [
        ((Role.COORDINATOR,), PersonStatus.ACTIVE),
        ((Role.EXPERT,), PersonStatus.INACTIVE),
        ((), PersonStatus.ACTIVE),
    ],
)
def test_a_person_who_lacks_the_roles_or_is_inactive_receives_nothing(
    scene: ReviewScene, roles: tuple[Role, ...], status: PersonStatus
) -> None:
    holder = scene.another_expert()
    scene.world.people.give(holder, *roles, status=status)

    with pytest.raises(errors.RecipientCannotReceive):
        _escalate(scene, set(scene.fields), holder)

    assert not scene.world.rows("SELECT 1 FROM escalation")


def test_a_field_kept_to_coordinators_reaches_only_a_coordinator(scene: ReviewScene) -> None:
    holder = scene.another_expert()
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation_field SET readers = 'coordinators only' WHERE id = ?",
            (str(scene.observation_field),),
        )

    with pytest.raises(errors.RecipientCannotReceive):
        _escalate(scene, {scene.fields[0]}, holder)

    scene.world.people.give(holder, Role.EXPERT, Role.COORDINATOR)
    _escalate(scene, {scene.fields[0]}, holder)
    assert len(scene.world.rows("SELECT 1 FROM escalation")) == 1


def test_a_field_that_she_does_not_hold_is_left_where_it_is(scene: ReviewScene) -> None:
    holder = scene.another_expert()
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE held_field SET held = 0 WHERE field_of_a_sequence = ?",
            (str(scene.fields[1]),),
        )

    _escalate(scene, set(scene.fields), holder)

    (escalation,) = [r for r in _last_act(scene) if r.type == "Escalation"]
    assert escalation.body["escalated_fields"] == [str(scene.fields[0])]


def test_a_person_named_who_can_receive_only_fields_she_does_not_hold_is_refused(
    scene: ReviewScene,
) -> None:
    holder = scene.another_expert()
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE held_field SET held = 0 WHERE field_of_a_sequence = ?",
            (str(scene.fields[1]),),
        )
    scene.scene.seed_answer(holder, scene.offer.sequences[0], scene.observation_field)
    before = len(scene.world.outbox.appended)

    with pytest.raises(errors.RecipientCannotReceive):
        _escalate(scene, set(scene.fields), holder)

    assert len(scene.world.outbox.appended) == before


def test_naming_nobody_returns_the_fields_with_her_doubt_and_no_escalation(
    scene: ReviewScene,
) -> None:
    _escalate(scene, set(scene.fields), None)

    kinds = sorted(record.type for record in _last_act(scene))
    assert kinds == ["HeldField", "HeldField", "Message", "Message"]
    assert not scene.world.rows("SELECT 1 FROM escalation")
    assert {row[0] for row in scene.world.rows("SELECT escalation FROM message")} == {None}
    assert set(_held(scene).values()) == {0}


def test_a_doubt_without_words_leaves_the_message_without_text(scene: ReviewScene) -> None:
    _escalate(scene, {scene.fields[0]}, None, Doubt(reason=None, text=None))

    assert scene.world.rows("SELECT text FROM message") == [(None,)]


def test_an_expert_receives_an_escalation_without_a_time_limit(scene: ReviewScene) -> None:
    holder = scene.another_expert()

    _escalate(scene, {scene.fields[0]}, holder)

    (escalation,) = [r for r in _last_act(scene) if r.type == "Escalation"]
    assert escalation.body["time_limit"] is None


def test_the_field_that_was_escalated_to_her_leaves_no_holding_to_end(scene: ReviewScene) -> None:
    scene.world.clock.advance(dt.timedelta(minutes=1))
    scene.escalate_to(scene.expert, scene.fields[0])
    scene.close(scene.assignment, "Handed back")
    holder = scene.another_expert()

    _escalate(scene, {scene.fields[0]}, holder)

    assert sorted(record.type for record in _last_act(scene)) == ["Escalation", "Message"]


def test_an_escalation_of_the_fields_she_holds_by_both_ways_ends_only_the_batch_holding(
    scene: ReviewScene,
) -> None:
    scene.world.clock.advance(dt.timedelta(minutes=1))
    scene.escalate_to(scene.expert, scene.fields[0])
    holder = scene.another_expert()

    _escalate(scene, {scene.fields[0]}, holder)

    assert sorted(record.type for record in _last_act(scene)) == [
        "Escalation",
        "HeldField",
        "Message",
    ]


def test_the_ending_of_a_holding_supersedes_the_holding_it_ends(scene: ReviewScene) -> None:
    first = scene.world.rows(
        "SELECT id FROM held_field WHERE field_of_a_sequence = ?", str(scene.fields[0])
    )[0][0]

    _escalate(scene, {scene.fields[0]}, None)

    (ended,) = [r for r in _last_act(scene) if r.type == "HeldField"]
    assert str(ended.superseded_record) == first
    assert ended.identifier != ended.superseded_record


def test_a_field_that_the_file_lacks_is_refused_before_anything_is_written(
    scene: ReviewScene,
) -> None:
    before = len(scene.world.outbox.appended)

    with pytest.raises(UnknownIdentifierError):
        _escalate(scene, {scene.fields[0], FieldOfASequenceId(uuid.uuid4())}, None)

    assert len(scene.world.outbox.appended) == before


def test_an_escalation_refuses_to_hold_no_field_or_a_limit_of_no_time() -> None:
    now = dt.datetime(2030, 1, 7, 9, 30, tzinfo=dt.UTC)
    person = PersonId(uuid.uuid4())

    with pytest.raises(ValueError, match="no field"):
        Escalation(AssignmentId(uuid.uuid4()), person, person, now, escalated_fields=frozenset())
    with pytest.raises(ValueError, match="not a positive"):
        Escalation(
            AssignmentId(uuid.uuid4()),
            person,
            person,
            now,
            escalated_fields=frozenset({FieldOfASequenceId(uuid.uuid4())}),
            time_limit=dt.timedelta(0),
        )


def test_the_work_she_sets_aside_names_only_tracks_of_the_fields_sequence(
    scene: ReviewScene,
) -> None:
    work = UnsavedWork(
        tracks=(scene.drawn(track=TrackId(uuid.uuid4())),), track_answers=(), chosen_value=None
    )

    with pytest.raises(UnknownIdentifierError):
        scene.world.service.set_aside_field(scene.expert, scene.field, work)

    assert not scene.world.work.field_work


def test_the_work_she_sets_aside_names_only_media_of_the_sequence(scene: ReviewScene) -> None:
    edit = scene.drawn()
    stray = edit.boxes[0].model_copy(update={"media": MediaId(uuid.uuid4())})
    work = UnsavedWork(
        tracks=(edit.model_copy(update={"boxes": (stray,)}),), track_answers=(), chosen_value=None
    )

    with pytest.raises(InvalidInputError):
        scene.world.service.set_aside_field(scene.expert, scene.field, work)

    assert not scene.world.work.field_work


def test_a_field_set_aside_twice_opens_the_assignment_once(scene: ReviewScene) -> None:
    work = UnsavedWork(tracks=(scene.drawn(),), track_answers=(), chosen_value=None)
    scene.world.service.set_aside_field(scene.expert, scene.field, work)
    scene.world.clock.advance(dt.timedelta(minutes=1))
    later = UnsavedWork(tracks=(), track_answers=(), chosen_value=str(scene.values[1]))

    scene.world.service.set_aside_field(scene.expert, scene.fields[1], later)

    records = [record for act in scene.world.outbox.appended for record in act]
    assert len([r for r in records if r.superseded_record is not None]) == 1
    assert len(scene.world.work.field_work) == 2


def test_the_field_that_was_escalated_to_her_is_set_aside_through_the_escalation(
    scene: ReviewScene,
) -> None:
    scene.world.clock.advance(dt.timedelta(minutes=1))
    escalation = scene.escalate_to(scene.expert, scene.fields[0])
    scene.close(scene.assignment, "Handed back")

    scene.world.service.set_aside_field(
        scene.expert,
        scene.field,
        UnsavedWork(tracks=(), track_answers=(), chosen_value=None),
    )

    (opening,) = _last_act(scene)
    assert (opening.type, str(opening.superseded_record)) == ("EscalationChange", str(escalation))


def test_another_persons_open_assignment_does_not_hold_the_field_for_her(
    scene: ReviewScene,
) -> None:
    other = scene.another_expert()
    scene.world.clock.advance(dt.timedelta(minutes=1))
    scene.escalate_to(other, scene.fields[0])
    scene.close(scene.assignment, "Cancelled")

    with pytest.raises(errors.AssignmentNoLongerOpen):
        scene.world.service.set_aside_field(
            scene.expert, scene.field, UnsavedWork(tracks=(), track_answers=(), chosen_value=None)
        )


def test_an_escalation_whose_record_does_not_count_leaves_no_row(scene: ReviewScene) -> None:
    holder = scene.another_expert()
    _escalate(scene, {scene.fields[0]}, holder)
    (escalation,) = [r for r in _last_act(scene) if r.type == "Escalation"]

    scene.world.arrive(escalation, verdict=Verdict.NOT_COUNTED)

    assert not scene.world.rows("SELECT 1 FROM escalation")
    assert not scene.world.rows("SELECT 1 FROM escalation_escalated_fields")
    assert not scene.world.rows("SELECT 1 FROM assignment WHERE kind = 'escalation'")


def test_an_escalation_body_that_names_no_field_changes_no_row(scene: ReviewScene) -> None:
    holder = scene.another_expert()
    _escalate(scene, {scene.fields[0]}, holder)
    (escalation,) = [r for r in _last_act(scene) if r.type == "Escalation"]
    emptied = escalation.model_copy(
        update={
            "identifier": RecordId(uuid.uuid4()),
            "body": {**escalation.body, "escalated_fields": []},
        }
    )

    scene.world.arrive(emptied)

    assert scene.world.rows("SELECT id FROM escalation") == [(str(escalation.identifier),)]


def test_the_end_of_a_holding_that_arrives_first_still_ends_it(scene: ReviewScene) -> None:
    _escalate(scene, {scene.fields[0]}, None)
    (ended,) = [r for r in _last_act(scene) if r.type == "HeldField"]
    with scene.world.own.transaction() as connection:
        connection.execute("DELETE FROM held_field WHERE id = ?", (str(ended.superseded_record),))

    scene.world.arrive(ended)

    assert _held(scene)[str(scene.fields[0])] == 0


def _holdings(scene: ReviewScene) -> list[tuple[object, ...]]:
    return scene.world.rows("SELECT id, period, held FROM held_field ORDER BY id")


def _ended_version(scene: ReviewScene, row: FieldOfASequenceId, minutes: int = 1) -> Record:
    # The version that ends the holding of the field, as the author's act writes it.
    (first,) = scene.world.rows(
        "SELECT id, period, review_batch FROM held_field WHERE field_of_a_sequence = ?", str(row)
    )
    start = json.loads(str(first[1]))["start"]
    holding = HeldField(
        RecordId(uuid.UUID(str(first[0]))),
        BatchId(uuid.UUID(str(first[2]))),
        scene.sequence,
        scene.observation_field,
        Interval(dt.datetime.fromisoformat(start), None),
    )
    ended = holding.ended(scene.world.clock.now() + dt.timedelta(minutes=minutes))
    return Record(
        identifier=ended.id,
        type=HeldField.record_type,
        version=1,
        author=scene.expert,
        key=KEY,
        time=scene.world.clock.now(),
        superseded_record=ended.supersedes,
        body=ended.body(),
    )


def test_the_end_of_a_holding_that_does_not_count_returns_the_holding_to_the_author(
    scene: ReviewScene,
) -> None:
    before = _holdings(scene)
    _escalate(scene, {scene.fields[0]}, None)
    (ended,) = [r for r in _last_act(scene) if r.type == "HeldField"]
    assert _held(scene)[str(scene.fields[0])] == 0

    scene.world.arrive(ended, verdict=Verdict.NOT_COUNTED)

    assert _holdings(scene) == before


def test_the_end_of_a_holding_that_does_not_count_changes_nothing_when_it_arrives_alone(
    scene: ReviewScene,
) -> None:
    before = _holdings(scene)

    scene.world.arrive(_ended_version(scene, scene.fields[0]), verdict=Verdict.NOT_COUNTED)

    assert _holdings(scene) == before


def test_a_refused_end_returns_only_the_holding_that_it_ended(scene: ReviewScene) -> None:
    refused = _ended_version(scene, scene.fields[0])
    counted = _ended_version(scene, scene.fields[0], minutes=2)
    scene.world.arrive(counted)
    ended_by_another = _holdings(scene)

    scene.world.arrive(refused, verdict=Verdict.NOT_COUNTED)

    assert _holdings(scene) == ended_by_another


def test_a_review_batch_kept_to_coordinators_is_kept_again_when_the_end_of_its_holding_is_refused(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        kept = ReviewScene.take(world, readers=FieldReaders.COORDINATORS_ONLY)
        kept.world.service.escalate_fields(kept.expert, set(kept.fields), _DOUBT, None)
        assert world.rows("SELECT coordinators_only FROM batch") == [(0,)]
        (ended, _) = [r for r in kept.world.outbox.appended[-1] if r.type == "HeldField"]
        refused = ended.model_copy(update={"verdict": Verdict.NOT_COUNTED})

        # The handler alone, since the bus hands the holdings that still wait again after an
        # arrival, and each of those handings refreshes the batch too.
        with world.own.transaction():
            HeldFieldHandler(world.own).handle(refused, None)

        assert world.rows("SELECT coordinators_only FROM batch") == [(1,)]


def test_a_person_who_cannot_receive_is_refused_first_even_when_she_holds_nothing(
    scene: ReviewScene,
) -> None:
    holder = scene.another_expert()
    scene.world.people.give(holder, Role.EXPERT, status=PersonStatus.INACTIVE)
    scene.close(scene.assignment, "Handed back")

    with pytest.raises(errors.RecipientCannotReceive):
        _escalate(scene, set(scene.fields), holder)


_CLOSED = ["Complete", "Handed back", "Reassigned", "Cancelled"]


@pytest.mark.parametrize("closed", _CLOSED)
def test_a_closed_escalation_holds_no_field_for_her(scene: ReviewScene, closed: str) -> None:
    scene.world.clock.advance(dt.timedelta(minutes=1))
    escalation = scene.escalate_to(scene.expert, scene.fields[0])
    scene.close(scene.assignment, "Handed back")
    scene.close(escalation, closed)

    with pytest.raises(errors.FieldNoLongerHeld):
        _escalate(scene, {scene.fields[0]}, None)


@pytest.mark.parametrize("closed", _CLOSED)
def test_a_closed_review_assignment_holds_no_field_for_her(scene: ReviewScene, closed: str) -> None:
    scene.close(scene.assignment, closed)

    with pytest.raises(errors.FieldNoLongerHeld):
        _escalate(scene, {scene.fields[0]}, None)


def _another_field_of_the_sequence(scene: ReviewScene) -> FieldOfASequenceId:
    another = ObservationFieldId(uuid.uuid4())
    scene.world.give_field(another, FieldReaders.EVERY_MEMBER)
    scene.world.give_field_of_a_sequence(scene.sequence, another)
    (row,) = scene.world.rows(
        "SELECT id FROM field_of_a_sequence WHERE sequence = ? AND field = ?",
        str(scene.sequence),
        str(another),
    )
    return FieldOfASequenceId(uuid.UUID(str(row[0])))


def test_a_doubt_on_another_field_of_the_sequence_holds_nothing_of_this_one_for_an_escalation(
    scene: ReviewScene,
) -> None:
    row = _another_field_of_the_sequence(scene)

    with pytest.raises(errors.FieldNoLongerHeld):
        _escalate(scene, {row}, None)


def test_a_doubt_on_another_field_of_the_sequence_holds_nothing_of_this_one_for_a_set_aside(
    scene: ReviewScene,
) -> None:
    row = _another_field_of_the_sequence(scene)

    with pytest.raises(errors.AssignmentNoLongerOpen):
        scene.world.service.set_aside_field(
            scene.expert, row, UnsavedWork(tracks=(), track_answers=(), chosen_value=None)
        )


def test_the_review_batch_leaves_no_row_of_the_field_in_her_batch_once_she_escalates_one(
    scene: ReviewScene,
) -> None:
    second = scene.add_animal()

    _escalate(scene, {second}, None)

    assert _held(scene)[str(scene.fields[0])] == 0
    (ended,) = [r for r in _last_act(scene) if r.type == "HeldField"]
    assert ended.body["field"] == str(scene.observation_field)


def test_an_answer_through_an_escalation_opens_it_once_and_keeps_its_time_limit(
    scene: ReviewScene,
) -> None:
    scene.world.clock.advance(dt.timedelta(minutes=1))
    limit = dt.timedelta(days=14)
    escalation = scene.escalate_to(scene.expert, scene.fields[0], scene.fields[1], time_limit=limit)
    scene.close(scene.assignment, "Handed back")
    answer = scene.value_answer()

    scene.world.service.record_answer(scene.expert, scene.fields[0], answer)
    scene.world.clock.advance(dt.timedelta(minutes=1))
    scene.world.service.record_answer(scene.expert, scene.fields[1], answer)

    records = [record for act in scene.world.outbox.appended for record in act]
    (opening,) = [r for r in records if r.type == "EscalationChange"]
    assert str(opening.superseded_record) == str(escalation)
    assert opening.body["time_limit"] == limit // dt.timedelta(microseconds=1)
    (sender, issued) = scene.world.rows(
        "SELECT assigned_by, issued_at FROM assignment WHERE id = ?", str(escalation)
    )[0]
    assert (opening.body["holder"], opening.body["assigned_by"]) == (str(scene.expert), sender)
    assert opening.body["issued_at"] == issued
    assert opening.body["escalated_fields"] == sorted(str(each) for each in scene.fields)


def test_an_answer_through_no_open_assignment_is_refused_when_the_escalation_closed_too(
    scene: ReviewScene,
) -> None:
    scene.world.clock.advance(dt.timedelta(minutes=1))
    escalation = scene.escalate_to(scene.expert, scene.fields[0])
    scene.close(scene.assignment, "Handed back")
    scene.close(escalation, "Cancelled")

    with pytest.raises(errors.AssignmentNoLongerOpen):
        scene.world.service.record_answer(scene.expert, scene.field, scene.value_answer())

    assert not scene.rows_of_answers()


def test_the_end_of_a_holding_of_a_field_that_the_file_lacks_ends_nothing(
    scene: ReviewScene,
) -> None:
    _escalate(scene, {scene.fields[0]}, None)
    (ended,) = [r for r in _last_act(scene) if r.type == "HeldField"]
    with scene.world.own.transaction() as connection:
        connection.execute("DELETE FROM held_field WHERE id = ?", (str(ended.superseded_record),))
        connection.execute("DELETE FROM field_of_a_sequence WHERE id = ?", (str(scene.fields[0]),))

    scene.world.arrive(ended)

    assert not scene.world.rows(
        "SELECT 1 FROM held_field WHERE id = ?", str(ended.superseded_record)
    )


def test_a_review_batch_kept_to_coordinators_is_offered_to_everyone_once_it_holds_none_of_them(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        kept = ReviewScene.take(world, readers=FieldReaders.COORDINATORS_ONLY)
        assert world.rows("SELECT coordinators_only FROM batch") == [(1,)]

        kept.world.service.escalate_fields(kept.expert, {kept.fields[0]}, _DOUBT, None)
        assert world.rows("SELECT coordinators_only FROM batch") == [(1,)]

        kept.world.service.escalate_fields(kept.expert, {kept.fields[1]}, _DOUBT, None)
        assert world.rows("SELECT coordinators_only FROM batch") == [(0,)]


def _escalation_state(scene: ReviewScene, escalation: AssignmentId) -> tuple[object, object]:
    (row,) = scene.world.rows(
        "SELECT state, completed_at FROM assignment WHERE id = ?", str(escalation)
    )
    return (row[0], row[1])


def _issued_at(scene: ReviewScene, assignment: str) -> object:
    return scene.world.rows("SELECT issued_at FROM assignment WHERE id = ?", assignment)[0][0]


def _hers_only_by_escalation(scene: ReviewScene, *fields: FieldOfASequenceId) -> AssignmentId:
    # Another expert escalates the fields to her, and her review assignment is handed back.
    scene.world.clock.advance(dt.timedelta(minutes=1))
    escalation = scene.escalate_to(scene.expert, *fields)
    scene.close(scene.assignment, "Handed back")
    scene.world.clock.advance(dt.timedelta(minutes=1))
    return escalation


def test_a_field_that_she_escalates_on_leaves_the_fields_escalated_to_her(
    scene: ReviewScene,
) -> None:
    escalation = _hers_only_by_escalation(scene, scene.fields[0])
    _escalate(scene, {scene.fields[0]}, scene.another_expert())
    (new,) = [r for r in _last_act(scene) if r.type == "Escalation"]
    # Her computer holds nothing she handed on, and the state waits for the arrival of the record
    # that took the field, as every other computer's does (C52 of D-1079).
    assert _escalation_state(scene, escalation) == ("Issued", None)

    scene.world.arrive(new)
    state, completed_at = _escalation_state(scene, escalation)

    assert state == "Complete"
    assert completed_at == _issued_at(scene, str(new.identifier))
    with pytest.raises(errors.FieldNoLongerHeld):
        _escalate(scene, {scene.fields[0]}, scene.another_expert())
    with pytest.raises(errors.AssignmentNoLongerOpen):
        scene.world.service.record_answer(scene.expert, scene.field, scene.value_answer())
    assert not scene.rows_of_answers()


def test_a_field_that_she_escalated_on_is_no_longer_hers_to_set_aside(
    scene: ReviewScene,
) -> None:
    _hers_only_by_escalation(scene, scene.fields[0])
    _escalate(scene, {scene.fields[0]}, scene.another_expert())
    work = UnsavedWork(tracks=(scene.drawn(),), track_answers=(), chosen_value=None)

    with pytest.raises(errors.AssignmentNoLongerOpen):
        scene.world.service.set_aside_field(scene.expert, scene.field, work)

    assert not scene.world.work.field_work


def test_an_escalation_that_loses_one_of_two_fields_stays_open_for_the_other(
    scene: ReviewScene,
) -> None:
    escalation = _hers_only_by_escalation(scene, scene.fields[0], scene.fields[1])

    _escalate(scene, {scene.fields[0]}, scene.another_expert())
    (first,) = [r for r in _last_act(scene) if r.type == "Escalation"]
    scene.world.arrive(first)

    assert _escalation_state(scene, escalation) == ("Issued", None)
    with pytest.raises(errors.AssignmentNoLongerOpen):
        scene.world.service.record_answer(scene.expert, scene.fields[0], scene.value_answer())
    scene.world.service.record_answer(scene.expert, scene.fields[1], scene.value_answer())
    (row,) = scene.rows_of_answers()
    assert row[3] == str(escalation)
    scene.world.clock.advance(dt.timedelta(minutes=1))
    _escalate(scene, {scene.fields[1]}, scene.another_expert())
    (second,) = [r for r in _last_act(scene) if r.type == "Escalation"]
    scene.world.arrive(second)
    assert _escalation_state(scene, escalation) == (
        "Complete",
        _issued_at(scene, str(second.identifier)),
    )


def test_an_escalation_that_a_review_batch_hold_also_names_leaves_both_when_she_escalates(
    scene: ReviewScene,
) -> None:
    scene.world.clock.advance(dt.timedelta(minutes=1))
    escalation = scene.escalate_to(scene.expert, scene.fields[0])
    scene.world.clock.advance(dt.timedelta(minutes=1))

    _escalate(scene, {scene.fields[0]}, scene.another_expert())
    (new,) = [r for r in _last_act(scene) if r.type == "Escalation"]
    scene.world.arrive(new)

    assert _held(scene)[str(scene.fields[0])] == 0
    assert _escalation_state(scene, escalation)[0] == "Complete"
    with pytest.raises(errors.FieldNoLongerHeld):
        _escalate(scene, {scene.fields[0]}, None)


@pytest.mark.parametrize("escalation_arrives_last", [False, True])
def test_the_field_leaves_the_escalation_in_whichever_order_the_records_arrive(
    scene: ReviewScene, *, escalation_arrives_last: bool
) -> None:
    scene.world.clock.advance(dt.timedelta(minutes=1))
    received = scene.escalation_record(scene.expert, scene.fields[0])
    scene.world.clock.advance(dt.timedelta(minutes=1))
    if not escalation_arrives_last:
        scene.world.arrive(received)

    _escalate(scene, {scene.fields[0]}, scene.another_expert())
    (new,) = [r for r in _last_act(scene) if r.type == "Escalation"]
    scene.world.arrive(*((new, received) if escalation_arrives_last else (new,)))

    assert _escalation_state(scene, AssignmentId(received.identifier)) == (
        "Complete",
        _issued_at(scene, str(new.identifier)),
    )


def test_a_refused_escalation_gives_the_field_back_to_the_escalation_it_took_it_from(
    scene: ReviewScene,
) -> None:
    escalation = _hers_only_by_escalation(scene, scene.fields[0])
    _escalate(scene, {scene.fields[0]}, scene.another_expert())
    (new,) = [r for r in _last_act(scene) if r.type == "Escalation"]
    with pytest.raises(errors.AssignmentNoLongerOpen):
        scene.world.service.record_answer(scene.expert, scene.field, scene.value_answer())

    scene.world.arrive(new, verdict=Verdict.NOT_COUNTED)
    # The scene closes her review assignment without a record, so the replay opened it again.
    scene.close(scene.assignment, "Handed back")

    assert _escalation_state(scene, escalation) == ("Issued", None)
    scene.world.service.record_answer(scene.expert, scene.field, scene.value_answer())
    (row,) = scene.rows_of_answers()
    assert row[3] == str(escalation)


@pytest.mark.parametrize("opened", [False, True])
def test_an_escalation_that_waits_moves_no_state_of_the_escalation_it_takes_the_field_from(
    scene: ReviewScene, *, opened: bool
) -> None:
    """Her computer holds nothing she handed on; the state waits until her escalation counts."""
    escalation = _hers_only_by_escalation(scene, scene.fields[0])
    if opened:
        scene.world.service.record_answer(scene.expert, scene.fields[0], scene.value_answer())
        scene.world.clock.advance(dt.timedelta(minutes=1))
    before = _escalation_state(scene, escalation)

    _escalate(scene, {scene.fields[0]}, scene.another_expert())

    assert _escalation_state(scene, escalation) == before
    assert before[0] == ("Being worked" if opened else "Issued")


def test_an_expert_who_holds_a_field_only_by_escalation_ends_no_holding_of_another_expert(
    scene: ReviewScene,
) -> None:
    other = scene.another_expert()
    scene.world.service.take_batch(other, scene.offer.batch)
    _hers_only_by_escalation(scene, scene.fields[0])

    _escalate(scene, {scene.fields[0]}, scene.another_expert())

    assert sorted(record.type for record in _last_act(scene)) == ["Escalation", "Message"]


def test_a_review_batch_that_a_coordinator_cancelled_holds_no_field_for_her_escalation(
    scene: ReviewScene,
) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute("UPDATE batch SET state = 'Cancelled'")
    before = len(scene.world.outbox.appended)

    with pytest.raises(errors.FieldNoLongerHeld):
        _escalate(scene, {scene.fields[0]}, None)

    assert len(scene.world.outbox.appended) == before


def test_a_record_that_opens_an_escalation_and_supersedes_nothing_changes_no_row(
    scene: ReviewScene,
) -> None:
    issued = scene.escalation_record(scene.expert, scene.fields[0])
    forged = issued.model_copy(update={"type": Escalation.change_record_type})

    scene.world.arrive(forged)

    assert not scene.world.rows("SELECT 1 FROM escalation")


def test_an_escalation_of_one_field_holds_no_other_field_of_the_sequence_for_her(
    scene: ReviewScene,
) -> None:
    _hers_only_by_escalation(scene, scene.fields[0])
    row = _another_field_of_the_sequence(scene)

    with pytest.raises(errors.FieldNoLongerHeld):
        _escalate(scene, {row}, None)


# The escalation that another expert issued to her at t1, and what her own escalations of the field
# at later and earlier instants do to it, whichever order the records arrive in (UC-19 main.2).
_ORDERS = [(0, 1, 2), (2, 1, 0), (1, 0, 2), (1, 2, 0), (0, 2, 1), (2, 0, 1)]


def _after_minutes(scene: ReviewScene, minutes: int) -> None:
    scene.world.clock.advance(dt.timedelta(minutes=minutes))


@pytest.mark.parametrize("order", _ORDERS)
def test_an_escalation_completes_at_the_first_escalation_that_took_its_field(
    scene: ReviewScene, order: tuple[int, int, int]
) -> None:
    _after_minutes(scene, 1)
    received = scene.escalation_record(scene.expert, scene.fields[0])
    _after_minutes(scene, 1)
    first = scene.escalation_record(scene.another_expert(), scene.fields[0], sender=scene.expert)
    _after_minutes(scene, 1)
    second = scene.escalation_record(scene.another_expert(), scene.fields[0], sender=scene.expert)
    records = (received, first, second)

    for each in order:
        scene.world.arrive(records[each])

    # Nothing was left in the received escalation from the first one on (UC-19 E4), so the
    # second one, which she wrote on another computer, moves nothing.
    assert _escalation_state(scene, AssignmentId(received.identifier)) == (
        "Complete",
        _issued_at(scene, str(first.identifier)),
    )


@pytest.mark.parametrize("order", list(itertools.permutations(range(4))))
def test_a_field_that_comes_back_to_her_and_goes_on_again_moves_no_completion(
    scene: ReviewScene, order: tuple[int, int, int, int]
) -> None:
    # UC-19 E3: the expert who received the field escalates it back to its sender, who sends it
    # to her again, and she escalates it to a third expert.
    sender = scene.another_expert()
    _after_minutes(scene, 1)
    received = scene.escalation_record(scene.expert, scene.fields[0], sender=sender)
    _after_minutes(scene, 1)
    back = scene.escalation_record(sender, scene.fields[0], sender=scene.expert)
    _after_minutes(scene, 1)
    again = scene.escalation_record(scene.expert, scene.fields[0], sender=sender)
    _after_minutes(scene, 1)
    on = scene.escalation_record(scene.another_expert(), scene.fields[0], sender=scene.expert)
    records = (received, back, again, on)

    for each in order:
        scene.world.arrive(records[each])

    assert _escalation_state(scene, AssignmentId(received.identifier)) == (
        "Complete",
        _issued_at(scene, str(back.identifier)),
    )
    assert _escalation_state(scene, AssignmentId(again.identifier)) == (
        "Complete",
        _issued_at(scene, str(on.identifier)),
    )


@pytest.mark.parametrize("order", _ORDERS)
def test_an_escalation_of_hers_before_the_one_she_received_does_not_complete_it(
    scene: ReviewScene, order: tuple[int, int, int]
) -> None:
    # UC-19 E3: she escalates the field to an expert, who escalates it back to her, and she
    # escalates it on. Only the last of her escalations took the field from the one she received.
    other = scene.another_expert()
    _after_minutes(scene, 1)
    before = scene.escalation_record(other, scene.fields[0], sender=scene.expert)
    _after_minutes(scene, 1)
    received = scene.escalation_record(scene.expert, scene.fields[0], sender=other)
    _after_minutes(scene, 1)
    on = scene.escalation_record(scene.another_expert(), scene.fields[0], sender=scene.expert)
    records = (before, received, on)

    for each in order:
        scene.world.arrive(records[each])

    assert _escalation_state(scene, AssignmentId(received.identifier)) == (
        "Complete",
        _issued_at(scene, str(on.identifier)),
    )


@pytest.mark.parametrize("closed", ["Handed back", "Reassigned", "Cancelled"])
def test_a_closed_escalation_stays_closed_when_her_escalation_of_its_field_arrives_or_is_refused(
    scene: ReviewScene, closed: str
) -> None:
    # The received escalation closes by her hand-back or by a coordinator's reassignment or
    # cancellation, and then her escalation of its field arrives and later does not count.
    _after_minutes(scene, 1)
    received = scene.escalation_record(scene.expert, scene.fields[0])
    scene.world.arrive(received)
    scene.close(AssignmentId(received.identifier), closed)
    _after_minutes(scene, 1)
    on = scene.escalation_record(scene.another_expert(), scene.fields[0], sender=scene.expert)

    scene.world.arrive(on)
    after_arrival = _escalation_state(scene, AssignmentId(received.identifier))
    scene.world.arrive(on, verdict=Verdict.NOT_COUNTED)
    after_refusal = _escalation_state(scene, AssignmentId(received.identifier))

    assert (after_arrival, after_refusal) == ((closed, None), (closed, None))


@pytest.mark.parametrize("order", list(itertools.permutations(range(4))))
def test_only_her_own_later_escalation_of_the_field_completes_her_escalation(
    scene: ReviewScene, order: tuple[int, int, int, int]
) -> None:
    _after_minutes(scene, 1)
    received = scene.escalation_record(scene.expert, scene.fields[0])
    _after_minutes(scene, 1)
    anothers = scene.escalation_record(scene.another_expert(), scene.fields[0])
    _after_minutes(scene, 1)
    hers = scene.escalation_record(scene.another_expert(), scene.fields[0], sender=scene.expert)
    _after_minutes(scene, 1)
    elsewhere = scene.escalation_record(
        scene.another_expert(), scene.fields[1], sender=scene.expert
    )
    records = (received, anothers, hers, elsewhere)

    for each in order:
        scene.world.arrive(records[each])

    # The escalation of another expert and her escalation of another field took nothing from
    # hers, so neither completes it nor sets its time, whatever arrived first.
    assert _escalation_state(scene, AssignmentId(received.identifier)) == (
        "Complete",
        _issued_at(scene, str(hers.identifier)),
    )


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
def test_an_escalation_of_hers_that_was_issued_before_she_received_the_field_takes_nothing(
    scene: ReviewScene, order: tuple[int, int]
) -> None:
    _after_minutes(scene, 1)
    earlier = scene.escalation_record(scene.another_expert(), scene.fields[0], sender=scene.expert)
    _after_minutes(scene, 1)
    received = scene.escalation_record(scene.expert, scene.fields[0])
    records = (earlier, received)

    for each in order:
        scene.world.arrive(records[each])

    assert _escalation_state(scene, AssignmentId(received.identifier)) == ("Issued", None)


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
def test_an_escalation_that_another_expert_issued_takes_nothing_from_her_escalation(
    scene: ReviewScene, order: tuple[int, int]
) -> None:
    _after_minutes(scene, 1)
    received = scene.escalation_record(scene.expert, scene.fields[0])
    _after_minutes(scene, 1)
    anothers = scene.escalation_record(scene.another_expert(), scene.fields[0])
    records = (received, anothers)

    for each in order:
        scene.world.arrive(records[each])

    assert _escalation_state(scene, AssignmentId(received.identifier)) == ("Issued", None)
