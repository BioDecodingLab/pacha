"""Tests of the reassignment of one assignment to another person (UC-07 V1).

The contract test of reassign_assignment checks its postconditions and that each exception fires;
these tests check the rules beyond them: what the act writes, which records count when another
closing arrived first, the place that the replaced person gives back in the batch's limit, and
what a refusal leaves behind (D-370, D-544, D-545, D-967).
"""

import itertools
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation import errors
from pacha.annotation.domain import BatchAssignment
from pacha.annotation.subscriber import BatchAssignmentHandler, reassignment_handler
from pacha.shared_kernel.dtos import BatchNaming, NamedPerson
from pacha.shared_kernel.enumerations import AssignmentKind, AssignmentState, PersonStatus, Role
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.files import Module, database_digest
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    ObservationFieldId,
    PersonId,
    RecordId,
)
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.views import AssignmentView, OwnerFile
from tests.support.annotation import PartitionWorld
from tests.support.assignment_acts import AssignmentActScene
from tests.support.batch_acts import REASON
from tests.support.bus import stamp_at
from tests.support.closings import ClosingScene


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[AssignmentActScene]:
    """An annotator who answered both fields of her batch and is still working it."""
    with PartitionWorld.open(tmp_path / "world") as world:
        yield AssignmentActScene.open(world)


def _types(scene: AssignmentActScene) -> list[str]:
    return sorted(record.type for record in scene.world.outbox.appended[-1])


def _written(scene: AssignmentActScene) -> tuple[bytes | str | int, int]:
    """Digest the file and count the acts, to show that a refusal wrote nothing."""
    return (database_digest(scene.world.own.connection), len(scene.world.outbox.appended))


def _new_assignments(scene: AssignmentActScene, person: PersonId) -> list[tuple[object, ...]]:
    return scene.world.rows(
        "SELECT a.id, a.state, a.kind, a.assigned_by, a.time_limit FROM assignment a"
        " WHERE a.holder = ?",
        str(person),
    )


def _record_of(records: list[Record], kind: str) -> Record:
    [record] = (record for record in records if record.type == kind)
    return record


def _with_body(record: Record, **keys: object) -> Record:
    # A record as another computer could write it, with some keys of its body changed.
    body = {**record.body, **keys}
    return record.model_copy(update={"body": body})


def _marked(take: Record, closing: object, assignment: AssignmentId) -> Record:
    # A take that carries the mark of a reassignment, which any member who writes takes can write.
    return _with_body(
        take, reassigned={"reassignment": str(closing), "assignment": str(assignment)}
    )


def _kept_rows(scene: AssignmentActScene, record: Record) -> list[tuple[object, ...]]:
    # What the file keeps of a take, waiting or counted, whether a reader can see it or not.
    return scene.world.rows("SELECT id FROM batch_assignment WHERE id = ?", str(record.identifier))


def _arrival_of(scene: AssignmentActScene, person: PersonId) -> tuple[object, object]:
    # The stamp and the record that the file kept as the arrival of the person's new assignment.
    [(column,)] = scene.world.rows(
        "SELECT b.covered_sequences FROM batch_assignment b JOIN assignment a ON a.id = b.id"
        " WHERE a.holder = ?",
        str(person),
    )
    arrival = BatchAssignment.read_column(str(column))[1]
    assert arrival is not None
    return arrival.stamp, arrival.record


def test_a_reassignment_that_keeps_every_answer_issues_a_new_assignment_and_writes_no_discard(
    scene: AssignmentActScene,
) -> None:
    other = scene.annotator("replacement")

    scene.reassign(other)
    assert _types(scene) == ["BatchAssignment", "Reassignment"]
    scene.act.land()

    assert scene.state() is AssignmentState.REASSIGNED
    assert scene.counted() == {scene.listed: True, scene.number: True}
    assert scene.world.rows("SELECT id FROM discard") == []
    [(new, state, kind, issuer, limit)] = _new_assignments(scene, other)
    assert (state, kind, issuer, limit) == (
        AssignmentState.ISSUED.value,
        AssignmentKind.ANNOTATION.value,
        str(scene.coordinator),
        None,
    )
    assert scene.world.rows("SELECT replacement FROM reassignment") == [(new,)]


def test_a_reassignment_discards_only_the_answers_on_the_fields_she_names(
    scene: AssignmentActScene,
) -> None:
    other = scene.annotator("replacement")

    scene.reassign(other, scene.listed)
    assert _types(scene) == ["BatchAssignment", "Discard", "Reassignment"]
    scene.act.land()

    assert scene.state() is AssignmentState.REASSIGNED
    assert scene.counted() == {scene.listed: False, scene.number: True}
    assert scene.world.rows("SELECT reason FROM discard") == [(REASON,)]
    assert len(_new_assignments(scene, other)) == 1


def test_only_the_mark_of_the_new_assignment_names_the_answers_that_the_act_discards(
    scene: AssignmentActScene,
) -> None:
    scene.reassign(scene.annotator("replacement"), scene.listed, scene.number)

    marks = {
        record.type: record.body["reassigned"]
        for record in scene.world.outbox.appended[-1]
        if record.type != "Reassignment"
    }
    answers = sorted(str(answer) for (answer,) in scene.world.rows("SELECT id FROM answer"))
    shared = marks["Discard"]
    assert isinstance(shared, dict)
    assert "discarded" not in shared
    # The answers come in order, so the same act always writes the same record.
    assert marks["BatchAssignment"] == {**shared, "discarded": answers}


def test_nothing_changes_until_the_records_of_the_reassignment_arrive(
    scene: AssignmentActScene,
) -> None:
    scene.reassign(scene.annotator("replacement"), scene.listed)

    assert scene.state() is AssignmentState.BEING_WORKED
    assert scene.counted() == {scene.listed: True, scene.number: True}
    assert scene.world.rows("SELECT id FROM reassignment") == []


def test_the_new_assignment_covers_every_sequence_that_the_batch_holds(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = AssignmentActScene.open(world, sequences=2)
        other = scene.annotator("replacement")

        scene.reassign(other)
        scene.act.land()

        [(new, *_)] = _new_assignments(scene, other)
        (column,) = scene.world.rows(
            "SELECT covered_sequences FROM batch_assignment WHERE id = ?", str(new)
        )[0]
        covered, _ = BatchAssignment.read_column(str(column))
        assert covered == frozenset(scene.act.offer.sequences)
        assert len(covered) == 2


def test_the_media_follow_the_reassignment(scene: AssignmentActScene) -> None:
    # Media asks Annotation's view whether each assignment still works, so the batch's media
    # leave the replaced person's computer and reach the new person's (UC-07 V1.2, D-457).
    view = AssignmentView(OwnerFile.of(scene.world.folder, Module.ANNOTATION))
    other = scene.annotator("replacement")
    batch = scene.act.offer.batch
    assert view.is_open(scene.holder, batch)
    assert not view.is_open(other, batch)

    scene.reassign(other)
    scene.act.land()

    assert not view.is_open(scene.holder, batch)
    assert view.is_open(other, batch)


def test_a_review_assignment_is_reassigned_to_another_expert_without_a_time_limit(
    tmp_path: Path,
) -> None:
    # The contract gives reassign_assignment no time limit, so a specialist's limit does not pass
    # on, and the batch's kind decides the new assignment's kind.
    with PartitionWorld.open(tmp_path) as world:
        review = ClosingScene.open(world)
        expert = review.scene.person("expert", Role.EXPERT)

        world.service.reassign_assignment(
            review.coordinator, review.assignment, expert, REASON, set()
        )
        review.land()

        old = world.rows("SELECT state FROM assignment WHERE id = ?", str(review.assignment))
        assert old == [(AssignmentState.REASSIGNED.value,)]
        new = world.rows(
            "SELECT state, kind, time_limit FROM assignment WHERE holder = ?", str(expert)
        )
        assert new == [(AssignmentState.ISSUED.value, AssignmentKind.REVIEW.value, None)]


def test_a_person_who_lacks_the_role_that_the_batch_needs_is_refused(
    scene: AssignmentActScene,
) -> None:
    expert = scene.act.scene.person("expert", Role.EXPERT)
    before = _written(scene)

    with pytest.raises(errors.PersonMayNotHoldBatch, match="lacks the role"):
        scene.reassign(expert)

    assert _written(scene) == before


def test_the_person_replaced_cannot_be_named_in_her_own_place(scene: AssignmentActScene) -> None:
    before = _written(scene)

    with pytest.raises(errors.PersonAlreadyHoldsBatch, match="already holds"):
        scene.reassign(scene.holder)

    assert _written(scene) == before


def test_a_person_with_an_answer_on_only_some_fields_has_something_left(
    scene: AssignmentActScene,
) -> None:
    other = scene.annotator("replacement")
    for sequence in scene.act.offer.sequences:
        scene.act.scene.seed_answer(other, sequence, scene.listed)

    scene.reassign(other)
    scene.act.land()

    assert len(_new_assignments(scene, other)) == 1


def test_a_batch_with_all_its_people_swaps_one_of_them(scene: AssignmentActScene) -> None:
    # The replaced person gives her place to the person named, so a batch that has as many people
    # as its rule needs can still change one of them (UC-07 V1, E7).
    scene.world.limits.allowed[scene.act.offer.batch] = 1
    other = scene.annotator("replacement")

    scene.reassign(other)
    scene.act.land()

    assert scene.state() is AssignmentState.REASSIGNED
    assert [row[1] for row in _new_assignments(scene, other)] == ["Issued"]


def test_the_replaced_person_keeps_her_place_when_a_complete_assignment_of_hers_fills_one(
    tmp_path: Path,
) -> None:
    # She finished the batch, a coordinator discarded an answer of hers and named her again, so
    # she holds two assignments. Replacing the second leaves the first filling a place (D-547).
    with PartitionWorld.open(tmp_path) as world:
        scene = AssignmentActScene.open(world, complete=True)
        scene.discard(scene.listed)
        scene.act.land()
        named = NamedPerson(person=scene.holder, time_limit=None)
        world.service.assign_batch(
            scene.coordinator,
            {BatchNaming(batch=scene.act.offer.batch, people=frozenset({named}))},
        )
        scene.act.land()
        [(again,)] = world.rows(
            "SELECT id FROM assignment WHERE holder = ? AND state = ?",
            str(scene.holder),
            AssignmentState.ISSUED.value,
        )
        second = scene.act.scene.person("second annotator", Role.ANNOTATOR)
        world.service.take_batch(second, scene.act.offer.batch)
        scene.act.land()
        replacement = scene.annotator("replacement")
        replace = world.service.reassign_assignment
        coordinator = scene.coordinator
        assignment = AssignmentId(uuid.UUID(str(again)))
        world.limits.allowed[scene.act.offer.batch] = 2

        # Her first assignment and the second person fill two places, so a third is one too many.
        with pytest.raises(errors.TooManyPeopleForBatch):
            replace(coordinator, assignment, replacement, REASON, set())
        world.limits.allowed[scene.act.offer.batch] = 3
        replace(coordinator, assignment, replacement, REASON, set())


def test_a_reassignment_ignores_a_lock_on_the_batch_that_it_replaces_a_person_on(
    scene: AssignmentActScene,
) -> None:
    # A coordinator's lock keeps a batch off the offer, and an assignment that works holds its
    # batch (D-518), so the lock does not stop her from replacing the person who holds it.
    scene.act.scene.lock_level(scene.act.offer)
    other = scene.annotator("replacement")

    scene.reassign(other)
    scene.act.land()

    assert scene.state() is AssignmentState.REASSIGNED


def test_a_field_that_the_batch_does_not_ask_is_refused_and_writes_nothing(
    scene: AssignmentActScene,
) -> None:
    before = _written(scene)

    with pytest.raises(InvalidInputError):
        scene.reassign(scene.annotator("replacement"), ObservationFieldId(uuid.uuid4()))

    assert _written(scene) == before


def test_the_reassignment_of_a_complete_assignment_is_refused_before_the_person_is_checked(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = AssignmentActScene.open(world, complete=True)
        inactive = scene.act.scene.person("inactive", Role.ANNOTATOR)
        world.people.give(inactive, Role.ANNOTATOR, status=PersonStatus.INACTIVE)
        before = _written(scene)

        with pytest.raises(ValueError, match="only an open one is closed or replaced"):
            scene.reassign(inactive, scene.listed)

        assert _written(scene) == before


def test_the_reassignment_of_an_assignment_whose_batch_is_cancelled_is_refused(
    scene: AssignmentActScene,
) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute("UPDATE batch SET state = 'Cancelled'")
    before = _written(scene)

    with pytest.raises(ValueError, match="batch is cancelled"):
        scene.reassign(scene.annotator("replacement"))

    assert _written(scene) == before


def test_a_reassignment_that_arrives_after_a_hand_back_counts_for_nothing(
    scene: AssignmentActScene,
) -> None:
    other = scene.annotator("replacement")
    records = scene.elsewhere(lambda: scene.reassign(other, scene.listed))
    scene.hand_back()
    scene.act.land()

    scene.world.arrive_in_one_file(*records)

    assert scene.state() is AssignmentState.HANDED_BACK
    assert scene.world.rows("SELECT id FROM reassignment") == []
    assert _new_assignments(scene, other) == []
    # The discard stays in the history, and the answer it named keeps counting (D-370).
    assert scene.world.rows("SELECT id FROM discard") == []
    assert scene.counted() == {scene.listed: True, scene.number: True}


def test_a_reassignment_that_arrives_after_the_assignment_is_complete_counts_for_nothing(
    scene: AssignmentActScene,
) -> None:
    other = scene.annotator("replacement")
    records = scene.elsewhere(lambda: scene.reassign(other, scene.listed))
    scene.world.service.end_batch(scene.holder, scene.assignment)
    scene.act.land()

    scene.world.arrive_in_one_file(*records)

    assert scene.state() is AssignmentState.COMPLETE
    assert _new_assignments(scene, other) == []
    assert scene.counted() == {scene.listed: True, scene.number: True}


def test_a_hand_back_that_arrives_after_a_reassignment_does_not_close_the_assignment(
    scene: AssignmentActScene,
) -> None:
    other = scene.annotator("replacement")
    hand_back = scene.elsewhere(scene.hand_back)
    scene.reassign(other, scene.listed)
    scene.act.land()

    scene.world.arrive(*hand_back)

    assert scene.state() is AssignmentState.REASSIGNED
    assert scene.world.rows("SELECT id FROM hand_back") == []
    assert len(_new_assignments(scene, other)) == 1
    assert scene.counted() == {scene.listed: False, scene.number: True}


def test_a_second_reassignment_of_the_same_assignment_counts_for_nothing(
    scene: AssignmentActScene,
) -> None:
    first = scene.annotator("first replacement")
    second = scene.annotator("second replacement")
    later = scene.elsewhere(lambda: scene.reassign(second, scene.number))
    scene.reassign(first, scene.listed)
    scene.act.land()

    scene.world.arrive_in_one_file(*later)

    assert len(_new_assignments(scene, first)) == 1
    assert _new_assignments(scene, second) == []
    assert scene.counted() == {scene.listed: False, scene.number: True}
    assert len(scene.world.rows("SELECT id FROM reassignment")) == 1


@pytest.mark.parametrize("order", list(itertools.permutations(range(3))))
def test_the_records_of_one_reassignment_give_the_same_rows_in_every_order_of_arrival(
    order: tuple[int, ...], scene: AssignmentActScene
) -> None:
    other = scene.annotator("replacement")
    records = scene.elsewhere(lambda: scene.reassign(other, scene.listed))
    assert len(records) == 3

    scene.receive(records, order)

    assert scene.state() is AssignmentState.REASSIGNED
    assert len(_new_assignments(scene, other)) == 1
    assert scene.counted() == {scene.listed: False, scene.number: True}
    assert len(scene.world.rows("SELECT id FROM reassignment")) == 1


def test_the_earlier_stamp_wins_when_a_hand_back_with_a_later_stamp_is_received_first(
    scene: AssignmentActScene,
) -> None:
    other = scene.annotator("replacement")
    reassignment = scene.elsewhere(lambda: scene.reassign(other, scene.listed))
    hand_back = scene.elsewhere(scene.hand_back)

    scene.receive([*reassignment, *hand_back], [3, 0, 1, 2])

    assert scene.state() is AssignmentState.REASSIGNED
    assert scene.world.rows("SELECT id FROM hand_back") == []
    assert len(_new_assignments(scene, other)) == 1
    assert scene.counted() == {scene.listed: False, scene.number: True}


@pytest.mark.parametrize("assignment_first", [True, False])
def test_a_new_assignment_takes_the_place_of_the_one_it_replaces_in_a_full_batch(
    scene: AssignmentActScene, *, assignment_first: bool
) -> None:
    # The batch's limit is one person. Whichever record of the act this computer handles first,
    # the replaced person's place passes to the person named.
    scene.world.limits.allowed[scene.act.offer.batch] = 1
    other = scene.annotator("replacement")
    records = scene.elsewhere(lambda: scene.reassign(other))
    new = _record_of(records, "BatchAssignment")
    closing = _record_of(records, "Reassignment")

    scene.world.arrive(*((new, closing) if assignment_first else (closing, new)))

    assert scene.state() is AssignmentState.REASSIGNED
    assert [row[1] for row in _new_assignments(scene, other)] == ["Issued"]


def test_a_new_assignment_finds_no_place_when_another_take_that_arrived_first_fills_the_limit(
    scene: AssignmentActScene,
) -> None:
    # The act was written while the batch could have two people. A take of a second person
    # arrived before it, and the limit then fell to one: the replaced person's place passes to the
    # new assignment, but the second person's place stays hers, so it stays in the history (D-901).
    batch = scene.act.offer.batch
    scene.world.limits.allowed[batch] = 2
    second = scene.annotator("second annotator")
    take = scene.act.scene.foreign_take(second, scene.act.offer)
    other = scene.annotator("replacement")
    records = scene.elsewhere(lambda: scene.reassign(other))
    scene.world.arrive(take)
    scene.world.limits.allowed[batch] = 1

    scene.world.arrive_in_one_file(*records)

    assert len(_new_assignments(scene, second)) == 1
    assert _new_assignments(scene, other) == []
    assert scene.state() is AssignmentState.REASSIGNED


def test_a_mark_that_names_nothing_readable_keeps_the_assignment_from_counting(
    scene: AssignmentActScene,
) -> None:
    other = scene.annotator("replacement")
    records = scene.elsewhere(lambda: scene.reassign(other, scene.listed))
    forged = [
        record.model_copy(update={"body": {**record.body, "reassigned": {"reassignment": "none"}}})
        if record.type in {"BatchAssignment", "Discard"}
        else record
        for record in records
    ]

    scene.world.arrive_in_one_file(*forged)

    assert scene.state() is AssignmentState.REASSIGNED
    assert _new_assignments(scene, other) == []
    assert scene.counted() == {scene.listed: True, scene.number: True}


def test_a_discard_whose_mark_names_an_assignment_that_the_file_lacks_does_not_count(
    scene: AssignmentActScene,
) -> None:
    other = scene.annotator("replacement")
    records = scene.elsewhere(lambda: scene.reassign(other, scene.listed))
    unknown = str(uuid.uuid4())
    discard = _record_of(records, "Discard")
    body = {**discard.body, "reassigned": {"reassignment": unknown, "assignment": unknown}}

    scene.world.arrive(discard.model_copy(update={"body": body}))

    assert scene.counted() == {scene.listed: True, scene.number: True}
    assert scene.world.rows("SELECT id FROM discard") == []


def test_a_reassignment_that_the_arrival_check_refused_changes_nothing(
    scene: AssignmentActScene,
) -> None:
    other = scene.annotator("replacement")
    records = scene.elsewhere(lambda: scene.reassign(other, scene.listed))

    scene.world.arrive(*records, verdict=Verdict.NOT_COUNTED)

    assert scene.state() is AssignmentState.BEING_WORKED
    assert scene.world.rows("SELECT id FROM reassignment") == []
    assert _new_assignments(scene, other) == []
    assert scene.counted() == {scene.listed: True, scene.number: True}


def test_the_records_of_a_reassignment_change_nothing_while_they_wait_for_their_arrival(
    scene: AssignmentActScene,
) -> None:
    records = scene.elsewhere(lambda: scene.reassign(scene.annotator("replacement"), scene.listed))

    for record in records:
        scene.world.bus.hand_on_waiting((record,))

    assert scene.state() is AssignmentState.BEING_WORKED
    assert scene.world.rows("SELECT id FROM reassignment") == []
    assert scene.counted() == {scene.listed: True, scene.number: True}


def test_a_hand_back_with_an_earlier_stamp_that_arrives_late_takes_the_assignment_back(
    scene: AssignmentActScene,
) -> None:
    # This computer handled the reassignment first. The hand-back that arrives late was stamped
    # earlier, so the replay lets it win, and the reassignment's three records leave no row.
    other = scene.annotator("replacement")
    hand_back = scene.elsewhere(scene.hand_back)
    reassignment = scene.elsewhere(lambda: scene.reassign(other, scene.listed))

    scene.receive([*hand_back, *reassignment], [1, 2, 3, 0])

    assert scene.state() is AssignmentState.HANDED_BACK
    assert scene.world.rows("SELECT id FROM reassignment") == []
    assert _new_assignments(scene, other) == []
    assert scene.counted() == {scene.listed: True, scene.number: True}


def test_naming_a_field_with_no_counting_answer_still_writes_the_discard(tmp_path: Path) -> None:
    # An assignment that was only issued has no answer, and Q11 asks for a discard whenever the
    # coordinator names a field, so the discard names none. The assignment is Issued, which P5
    # takes beside Being worked.
    with PartitionWorld.open(tmp_path) as world:
        scene = AssignmentActScene.open(world, answered=False)
        other = scene.annotator("replacement")
        assert scene.state() is AssignmentState.ISSUED

        scene.reassign(other, scene.listed)

        assert _types(scene) == ["BatchAssignment", "Discard", "Reassignment"]
        assert _record_of(list(world.outbox.appended[-1]), "Discard").body["answers"] == []
        scene.act.land()
        assert scene.state() is AssignmentState.REASSIGNED


def test_a_reassignment_whose_body_lacks_a_key_changes_nothing(scene: AssignmentActScene) -> None:
    # The arrival check reads the signature and the author's role, never the body, so the handler
    # reads a closing whose body lacks a key as no closing (D-370).
    records = scene.elsewhere(lambda: scene.reassign(scene.annotator("replacement")))
    closing = _record_of(records, "Reassignment")
    body = {key: value for key, value in closing.body.items() if key != "replacement"}

    scene.world.arrive(closing.model_copy(update={"body": body}))

    assert scene.state() is AssignmentState.BEING_WORKED
    assert scene.world.rows("SELECT id FROM reassignment") == []


def test_a_take_of_her_own_that_carries_a_forged_mark_gains_no_place_in_a_full_batch(
    scene: AssignmentActScene,
) -> None:
    # An annotator may write a take, so she may write a mark too. No coordinator wrote the
    # reassignment that her mark names, so the mark must not lift the batch's limit of one person
    # (UC-07 E7, RF-6 of the threat model; D-545).
    scene.world.limits.allowed[scene.act.offer.batch] = 1
    second = scene.annotator("second annotator")
    take = scene.act.scene.foreign_take(second, scene.act.offer)

    scene.world.arrive(_marked(take, uuid.uuid4(), scene.assignment))

    assert _new_assignments(scene, second) == []
    assert scene.state() is AssignmentState.BEING_WORKED


def test_a_take_that_a_counted_reassignment_does_not_name_gains_no_place(
    scene: AssignmentActScene,
) -> None:
    # The mark names a reassignment that counted, but that reassignment names another assignment as
    # its replacement, so the take is a forgery (UC-07 V1.2; D-370).
    other = scene.annotator("replacement")
    second = scene.annotator("second annotator")
    records = scene.elsewhere(lambda: scene.reassign(other))
    closing = _record_of(records, "Reassignment")
    take = scene.act.scene.foreign_take(second, scene.act.offer)

    scene.world.arrive(closing, _marked(take, closing.identifier, scene.assignment))

    assert scene.state() is AssignmentState.REASSIGNED
    assert _new_assignments(scene, second) == []


def test_a_take_that_the_reassignment_names_in_another_batch_gains_no_place(
    scene: AssignmentActScene,
) -> None:
    # The new assignment must lie in the batch of the assignment that the reassignment closed.
    elsewhere = scene.act.another_batch()
    other = scene.annotator("replacement")
    records = scene.elsewhere(lambda: scene.reassign(other))
    closing = _record_of(records, "Reassignment")
    new = _with_body(
        _record_of(records, "BatchAssignment"),
        batch=str(elsewhere.batch),
        covered_sequences=[str(sequence) for sequence in elsewhere.sequences],
    )

    scene.world.arrive(closing, new)

    assert scene.state() is AssignmentState.REASSIGNED
    assert _new_assignments(scene, other) == []


def test_a_take_that_waits_for_its_reassignment_is_refused_when_its_batch_differs(
    scene: AssignmentActScene,
) -> None:
    # The take arrived first, so it waited. The reassignment then names it, but in another batch
    # than the assignment that it closed (UC-07 V1.2).
    elsewhere = scene.act.another_batch()
    other = scene.annotator("replacement")
    records = scene.elsewhere(lambda: scene.reassign(other))
    new = _with_body(
        _record_of(records, "BatchAssignment"),
        batch=str(elsewhere.batch),
        covered_sequences=[str(sequence) for sequence in elsewhere.sequences],
    )

    scene.world.arrive(new, _record_of(records, "Reassignment"))

    assert scene.state() is AssignmentState.REASSIGNED
    assert _new_assignments(scene, other) == []
    assert _kept_rows(scene, new) == []


@pytest.mark.parametrize("take_first", [True, False])
def test_a_take_that_her_author_did_not_issue_herself_gains_no_place(
    scene: AssignmentActScene, *, take_first: bool
) -> None:
    # A person's take names herself as the one who issued it. One that names the coordinator is
    # another's work, so the reassignment that names it cannot make it hers (UC-07 V1.2).
    second = scene.annotator("second annotator")
    records = scene.elsewhere(lambda: scene.reassign(scene.annotator("replacement")))
    take = scene.act.scene.foreign_take(second, scene.act.offer)
    closing = _with_body(_record_of(records, "Reassignment"), replacement=str(take.identifier))
    forged = _with_body(
        _marked(take, closing.identifier, scene.assignment), assigned_by=str(scene.coordinator)
    )

    scene.world.arrive(*((forged, closing) if take_first else (closing, forged)))

    assert scene.state() is AssignmentState.REASSIGNED
    assert _new_assignments(scene, second) == []
    assert _kept_rows(scene, forged) == []


def test_a_take_that_waits_for_a_reassignment_by_another_author_is_refused(
    scene: AssignmentActScene,
) -> None:
    # The take arrived first and names herself as its issuer, which is true. The reassignment that
    # names it was written by a coordinator, so the person who wrote the take did not issue it
    # for her (UC-07 V1.2).
    second = scene.annotator("second annotator")
    records = scene.elsewhere(lambda: scene.reassign(scene.annotator("replacement")))
    take = scene.act.scene.foreign_take(second, scene.act.offer)
    closing = _with_body(_record_of(records, "Reassignment"), replacement=str(take.identifier))

    waiting = _marked(take, closing.identifier, scene.assignment)

    scene.world.arrive(waiting, closing)

    assert scene.state() is AssignmentState.REASSIGNED
    assert _new_assignments(scene, second) == []
    assert _kept_rows(scene, waiting) == []


@pytest.mark.parametrize("assignment_first", [True, False])
def test_a_new_assignment_whose_reassignment_the_arrival_check_refused_does_not_count(
    scene: AssignmentActScene, *, assignment_first: bool
) -> None:
    # A coordinator who lost her role before her act arrived still holds the annotator role, which
    # admits her take. The arrival check refuses her closing and her discard, and the new
    # assignment must not count alone, or the act would be half applied (D-544, D-370).
    other = scene.annotator("replacement")
    records = scene.elsewhere(lambda: scene.reassign(other, scene.listed))
    new = _record_of(records, "BatchAssignment")
    refused = [_record_of(records, "Reassignment"), _record_of(records, "Discard")]

    if assignment_first:
        scene.world.arrive(new)
    scene.world.arrive(*refused, verdict=Verdict.NOT_COUNTED)
    if not assignment_first:
        scene.world.arrive(new)

    assert scene.state() is AssignmentState.BEING_WORKED
    assert _new_assignments(scene, other) == []
    assert scene.world.rows("SELECT id FROM discard") == []
    assert scene.counted() == {scene.listed: True, scene.number: True}


def test_a_new_assignment_that_arrives_first_shows_to_nobody_until_its_reassignment_counts(
    scene: AssignmentActScene,
) -> None:
    # The take fills no place while it waits, so it needs no file row that a reader could take for
    # an assignment (UC-01 main.4, UC-07 V1.2).
    other = scene.annotator("replacement")
    records = scene.elsewhere(lambda: scene.reassign(other))

    scene.world.arrive(_record_of(records, "BatchAssignment"))

    assert _new_assignments(scene, other) == []
    view = AssignmentView(OwnerFile.of(scene.world.folder, Module.ANNOTATION))
    assert not view.is_open(other, scene.act.offer.batch)
    scene.world.arrive(_record_of(records, "Reassignment"))
    assert [row[1] for row in _new_assignments(scene, other)] == ["Issued"]


def test_a_take_of_the_same_file_does_not_fill_the_place_that_a_reassignment_freed(
    scene: AssignmentActScene,
) -> None:
    # The three records share one stamp, so their identifiers order them: the reassignment, the
    # take of another person and the new assignment. The new assignment counts where its
    # reassignment sits, so the take that lies between them came after it (D-1091).
    scene.world.limits.allowed[scene.act.offer.batch] = 1
    other = scene.annotator("replacement")
    records = scene.elsewhere(lambda: scene.reassign(other))
    closing = _record_of(records, "Reassignment")
    second, third = (RecordId(uuid.UUID(int=closing.identifier.int + step)) for step in (1, 2))
    take = scene.act.scene.foreign_take(scene.annotator("newcomer"), scene.act.offer)
    new = _record_of(records, "BatchAssignment")

    scene.world.arrive_in_one_file(
        _with_body(closing, replacement=str(third)),
        take.model_copy(update={"identifier": second}),
        new.model_copy(update={"identifier": third}),
    )

    assert [row[1] for row in _new_assignments(scene, other)] == ["Issued"]


@pytest.mark.parametrize("assignment_first", [True, False])
def test_a_new_assignment_counts_where_its_reassignment_sits_in_either_order(
    scene: AssignmentActScene, *, assignment_first: bool
) -> None:
    # The two records land one minute apart. The take counts at the later stamp, with the
    # reassignment's identifier, whichever of the two the computer handles first (D-1091).
    other = scene.annotator("replacement")
    records = scene.elsewhere(lambda: scene.reassign(other))
    new = _record_of(records, "BatchAssignment")
    closing = _record_of(records, "Reassignment")

    scene.world.arrive(*((new, closing) if assignment_first else (closing, new)))

    stamp, record = _arrival_of(scene, other)
    assert record == closing.identifier
    assert stamp == stamp_at(scene.world.minutes)


def test_a_take_that_the_author_wrote_waits_for_its_reassignment_on_her_own_computer_too(
    scene: AssignmentActScene,
) -> None:
    # The coordinator's computer holds the take's rows from the moment she acts, as for any take
    # that waits for its arrival. When the take arrives first, those rows wait for the
    # reassignment, which then gives them their arrival (UC-07 V1.2).
    other = scene.annotator("replacement")
    scene.reassign(other)
    records = list(scene.world.outbox.appended[-1])
    new = _record_of(records, "BatchAssignment")
    closing = _record_of(records, "Reassignment")

    scene.world.arrive(new)
    scene.world.arrive(closing)

    assert [row[1] for row in _new_assignments(scene, other)] == ["Issued"]
    assert _arrival_of(scene, other)[1] == closing.identifier


def test_a_take_that_its_reassignment_does_not_name_loses_the_rows_of_her_own_computer(
    scene: AssignmentActScene,
) -> None:
    # The reassignment counted but names another assignment, so the rows that the coordinator's
    # computer holds for the take go (UC-07 V1.2).
    other = scene.annotator("replacement")
    scene.reassign(other)
    records = scene.world.outbox.appended[-1]
    closing = _with_body(_record_of(list(records), "Reassignment"), replacement=str(uuid.uuid4()))
    assert len(_new_assignments(scene, other)) == 1

    scene.world.arrive(closing, _record_of(list(records), "BatchAssignment"))

    assert _new_assignments(scene, other) == []


def test_a_take_whose_mark_names_another_assignment_than_the_closed_one_gains_no_place(
    scene: AssignmentActScene,
) -> None:
    # The reassignment counted and names this take, but it closed another assignment than the
    # mark says, so the mark was not written for this act (UC-07 V1.2).
    other = scene.annotator("replacement")
    records = scene.elsewhere(lambda: scene.reassign(other))
    closing = _record_of(records, "Reassignment")
    new = _record_of(records, "BatchAssignment")

    scene.world.arrive(closing, _marked(new, closing.identifier, AssignmentId(uuid.uuid4())))

    assert scene.state() is AssignmentState.REASSIGNED
    assert _new_assignments(scene, other) == []


@pytest.mark.parametrize(
    "forged",
    [{"reassigned": {"reassignment": "none"}}, {"assigned_by": str(uuid.uuid4())}],
    ids=["a mark that names nothing readable", "a take that her author did not issue herself"],
)
def test_a_forged_take_loses_the_rows_that_the_coordinators_computer_held_for_it(
    scene: AssignmentActScene, forged: dict[str, object]
) -> None:
    other = scene.annotator("replacement")
    scene.reassign(other)
    records = list(scene.world.outbox.appended[-1])
    new = _with_body(_record_of(records, "BatchAssignment"), **forged)
    assert len(_new_assignments(scene, other)) == 1

    scene.world.arrive(new)

    assert _new_assignments(scene, other) == []
    assert _kept_rows(scene, new) == []


def test_a_reassignment_that_the_arrival_check_refused_drops_the_take_that_waits_for_it(
    scene: AssignmentActScene,
) -> None:
    # The take arrived first and waits. The reassignment that it names never counts, so nothing
    # may keep the take waiting for ever (UC-07 V1.2, D-370).
    other = scene.annotator("replacement")
    records = scene.elsewhere(lambda: scene.reassign(other))
    new = _record_of(records, "BatchAssignment")

    scene.world.arrive(new)
    assert _kept_rows(scene, new) != []
    scene.world.arrive(_record_of(records, "Reassignment"), verdict=Verdict.NOT_COUNTED)

    assert _kept_rows(scene, new) == []
    assert scene.state() is AssignmentState.BEING_WORKED


def test_a_reassignment_that_does_not_count_leaves_the_take_that_waits_for_another_one(
    scene: AssignmentActScene,
) -> None:
    # A second reassignment names the same new assignment but does not count. It takes away only
    # what waits for itself, so the take still waits for the reassignment that its mark names
    # (UC-07 V1.2, D-370).
    other = scene.annotator("replacement")
    records = scene.elsewhere(lambda: scene.reassign(other))
    new = _record_of(records, "BatchAssignment")
    closing = _record_of(records, "Reassignment")
    rival = closing.model_copy(update={"identifier": RecordId(uuid.uuid4())})

    scene.world.arrive(new)
    scene.world.arrive(rival, verdict=Verdict.NOT_COUNTED)
    assert _kept_rows(scene, new) != []
    scene.world.arrive(closing)

    assert [row[1] for row in _new_assignments(scene, other)] == ["Issued"]


@pytest.mark.parametrize("closing_first", [True, False])
def test_handing_the_records_of_a_counted_reassignment_again_changes_nothing(
    scene: AssignmentActScene, *, closing_first: bool
) -> None:
    # A second handing of the reassignment finds its assignment closed, as the first handing left
    # it, and must not take away the new assignment that the first handing issued, which its
    # holder has begun to work by now. The take finds itself counted already. Both orders of the
    # two records are tried, since one file hands them by random identifiers (C52 of D-1079,
    # D-1091).
    other = scene.annotator("replacement")
    scene.reassign(other)
    scene.act.land()
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE assignment SET state = ? WHERE holder = ?",
            (AssignmentState.BEING_WORKED.value, str(other)),
        )
    before = database_digest(scene.world.own.connection)
    act = {record.identifier for record in scene.world.outbox.appended[-1]}
    handle = {
        "Reassignment": reassignment_handler(scene.world.own, scene.world.limits).handle,
        "BatchAssignment": BatchAssignmentHandler(scene.world.own, scene.world.limits).handle,
    }
    landed = {
        judged.record.type: judged
        for judged in scene.world.history.arrivals.values()
        if judged.record.identifier in act
    }
    order = (
        ("Reassignment", "BatchAssignment")
        if closing_first
        else ("BatchAssignment", "Reassignment")
    )

    with scene.world.own.transaction():
        for kind in order:
            handle[kind](landed[kind].record, landed[kind].key)

    assert database_digest(scene.world.own.connection) == before


def test_a_reassignment_that_names_an_assignment_that_counts_already_leaves_it_alone(
    scene: AssignmentActScene,
) -> None:
    # The body of a reassignment names its replacement, whatever identifier its author wrote. One
    # that names the counted assignment of a second annotator issues nothing and takes nothing
    # from her (UC-07 V1.2, D-370).
    second = scene.second_annotator()
    records = scene.elsewhere(lambda: scene.reassign(scene.annotator("replacement")))
    closing = _with_body(_record_of(records, "Reassignment"), replacement=str(second.assignment))

    scene.world.arrive(closing)

    assert scene.state() is AssignmentState.REASSIGNED
    assert second.state() is AssignmentState.BEING_WORKED
    assert second.counted() == {scene.listed: True, scene.number: True}


def test_a_discard_that_arrives_before_its_reassignment_counts_while_the_assignment_works(
    scene: AssignmentActScene,
) -> None:
    # The discard cannot wait for its reassignment as the new assignment does, so it counts when
    # the replaced assignment still works at its arrival (UC-07 V1.2, D-370).
    records = scene.elsewhere(lambda: scene.reassign(scene.annotator("replacement"), scene.listed))

    scene.world.arrive(_record_of(records, "Discard"))

    assert scene.state() is AssignmentState.BEING_WORKED
    assert scene.counted() == {scene.listed: False, scene.number: True}
