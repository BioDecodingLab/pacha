"""The command take_batch, run through the service over a real file, bus and outbox.

Each test opens a world in its own folder, cuts the batch it needs through the commands of UC-06,
makes one call and asserts what the module wrote or refused (C18 of D-1066). The rules come from
UC-01: the exceptions E2, E4, E5 and E7, the room of D-593, the roles of D-413 and D-955, and
D-370 for the record that the take writes.
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation import errors
from pacha.annotation.domain import ROOM_FLOOR_BYTES, BatchAssignment
from pacha.annotation.service import Annotation
from pacha.shared_kernel.enumerations import (
    BatchKind,
    FieldReaders,
    PersonStatus,
    Role,
)
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import BatchId, PartitionLockId, PersonId, SequenceId
from pacha.shared_kernel.records import new_record_id
from tests.support.annotation import KEY, PartitionWorld, station_scope
from tests.support.take import Offer, Scene

_GIB = 1024**3
_ELEVEN_MINUTES = dt.timedelta(minutes=11)


@pytest.fixture(name="scene")
def _scene(tmp_path: Path) -> Iterator[Scene]:
    with PartitionWorld.open(tmp_path) as opened:
        yield Scene(opened)


def _taken(scene: Scene) -> int:
    return len(scene.world.outbox.appended)


def _refused(
    scene: Scene, error: type[Exception], holder: PersonId, batch: BatchId
) -> pytest.ExceptionInfo[Exception]:
    """Call take_batch, expect the error, and check that the refusal changed nothing."""
    before = (database_digest(scene.world.own.connection), _taken(scene))
    with pytest.raises(error) as raised:
        scene.world.service.take_batch(holder, batch)
    assert raised.type is error
    assert (database_digest(scene.world.own.connection), _taken(scene)) == before
    return raised


def _assignments(scene: Scene, holder: PersonId) -> list[tuple[object, ...]]:
    return scene.world.rows(
        "SELECT a.kind, a.state, a.opened_at, a.assigned_by, b.batch FROM assignment a"
        " JOIN batch_assignment b ON b.id = a.id WHERE a.holder = ? ORDER BY a.id",
        str(holder),
    )


def _update(scene: Scene, statement: str, *parameters: str) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute(statement, parameters)


def test_a_take_writes_one_record_that_names_her_three_times_and_shows_its_row_at_once(
    scene: Scene,
) -> None:
    nadia = scene.person("nadia", Role.ANNOTATOR)
    offer = scene.annotation_batch(sequences=3)

    scene.world.service.take_batch(nadia, offer.batch)

    (record,) = scene.world.outbox.appended[-1]
    assert (record.type, record.author, record.key, record.time) == (
        "BatchAssignment",
        nadia,
        KEY,
        scene.world.clock.now(),
    )
    assert record.body == {
        "batch": str(offer.batch),
        "holder": str(nadia),
        "assigned_by": str(nadia),
        "issued_at": "2030-01-07T09:30:00.000000+00:00",
        "time_limit": None,
        "covered_sequences": sorted(str(sequence) for sequence in offer.sequences),
    }
    assert _assignments(scene, nadia) == [
        ("annotation", "Issued", None, str(nadia), str(offer.batch))
    ]


def test_the_row_of_a_take_has_no_arrival_until_its_record_arrives(scene: Scene) -> None:
    nadia = scene.person("nadia", Role.ANNOTATOR)
    offer = scene.annotation_batch()
    scene.world.service.take_batch(nadia, offer.batch)
    (record,) = scene.world.outbox.appended[-1]
    column = "SELECT covered_sequences FROM batch_assignment WHERE id = ?"

    _, waiting = BatchAssignment.read_column(
        str(scene.world.rows(column, str(record.identifier))[0][0])
    )
    scene.world.arrive(record)
    _, arrived = BatchAssignment.read_column(
        str(scene.world.rows(column, str(record.identifier))[0][0])
    )

    assert waiting is None
    assert arrived is not None
    assert arrived.record == record.identifier


def test_a_take_of_a_review_batch_covers_the_sequences_of_its_doubtful_fields(
    scene: Scene,
) -> None:
    olga = scene.person("olga", Role.EXPERT)
    offer = scene.review_batch(doubts=3)

    scene.world.service.take_batch(olga, offer.batch)

    (record,) = scene.world.outbox.appended[-1]
    assert record.body["covered_sequences"] == sorted(str(s) for s in offer.sequences)
    assert [row[0] for row in _assignments(scene, olga)] == ["review"]


def test_an_expert_takes_a_review_batch_while_she_holds_an_annotation_batch(scene: Scene) -> None:
    olga = scene.person("olga", Role.EXPERT, Role.ANNOTATOR)
    annotation = scene.annotation_batch()
    review = scene.review_batch()
    scene.world.service.take_batch(olga, annotation.batch)

    scene.world.service.take_batch(olga, review.batch)

    assert sorted(str(row[0]) for row in _assignments(scene, olga)) == ["annotation", "review"]


def test_the_take_leaves_the_rule_of_one_open_assignment_to_the_list_of_batches(
    scene: Scene,
) -> None:
    # P3 is a precondition, which the list of offered batches checks (UC-01 E1.1); the sequence
    # diagram of the take does not test it.
    nadia = scene.person("nadia", Role.ANNOTATOR)
    first, second = scene.annotation_batch(), scene.annotation_batch()
    scene.world.service.take_batch(nadia, first.batch)

    scene.world.service.take_batch(nadia, second.batch)

    assert len(_assignments(scene, nadia)) == 2


def test_nothing_is_left_for_a_person_who_answered_every_field_of_the_batch(scene: Scene) -> None:
    nadia = scene.person("nadia", Role.ANNOTATOR)
    offer = scene.annotation_batch(sequences=2)
    for sequence in offer.sequences:
        scene.seed_answer(nadia, sequence, offer.fields[0])

    _refused(scene, errors.BatchNothingLeftForHolder, nadia, offer.batch)


def test_one_sequence_she_has_not_answered_leaves_the_batch_open_to_her(scene: Scene) -> None:
    nadia = scene.person("nadia", Role.ANNOTATOR)
    offer = scene.annotation_batch(sequences=2)
    scene.seed_answer(nadia, offer.sequences[0], offer.fields[0])

    scene.world.service.take_batch(nadia, offer.batch)

    assert len(_assignments(scene, nadia)) == 1


def test_nothing_is_left_when_every_field_of_the_batch_is_final(scene: Scene) -> None:
    nadia = scene.person("nadia", Role.ANNOTATOR)
    offer = scene.annotation_batch(sequences=2)
    for sequence in offer.sequences:
        scene.finalise(sequence, offer.fields[0])

    _refused(scene, errors.BatchNothingLeftForHolder, nadia, offer.batch)


def test_nothing_is_left_in_a_review_batch_whose_doubtful_fields_became_final(
    scene: Scene,
) -> None:
    olga = scene.person("olga", Role.EXPERT)
    offer = scene.review_batch(doubts=2)
    for sequence in offer.sequences:
        scene.finalise(sequence, offer.fields[0])

    _refused(scene, errors.BatchNothingLeftForHolder, olga, offer.batch)


def _withdraw(scene: Scene, offer: Offer, sequence: SequenceId) -> None:
    # A sequence withdrawn from annotation leaves the batch that holds it, and its row stays with
    # held set to 0 (UC-01 main.2).
    if offer.kind is BatchKind.ANNOTATION:
        _update(
            scene,
            "UPDATE batch_membership SET held = 0 WHERE batch = ? AND sequence = ?",
            str(offer.batch),
            str(sequence),
        )
    else:
        _update(
            scene,
            "UPDATE held_field SET held = 0 WHERE review_batch = ? AND field_of_a_sequence IN"
            " (SELECT id FROM field_of_a_sequence WHERE sequence = ?)",
            str(offer.batch),
            str(sequence),
        )


def _two_sequences(scene: Scene, kind: BatchKind) -> Offer:
    if kind is BatchKind.ANNOTATION:
        return scene.annotation_batch(sequences=2)
    return scene.review_batch(doubts=2)


@pytest.mark.parametrize("kind", [BatchKind.ANNOTATION, BatchKind.REVIEW])
def test_a_take_covers_no_sequence_that_left_the_batch(scene: Scene, kind: BatchKind) -> None:
    olga = scene.person("olga", Role.ANNOTATOR, Role.EXPERT)
    offer = _two_sequences(scene, kind)
    _withdraw(scene, offer, offer.sequences[1])

    scene.world.service.take_batch(olga, offer.batch)

    (record,) = scene.world.outbox.appended[-1]
    assert record.body["covered_sequences"] == [str(offer.sequences[0])]


@pytest.mark.parametrize("kind", [BatchKind.ANNOTATION, BatchKind.REVIEW])
def test_a_sequence_that_left_the_batch_is_no_work_in_it(scene: Scene, kind: BatchKind) -> None:
    olga = scene.person("olga", Role.ANNOTATOR, Role.EXPERT)
    offer = _two_sequences(scene, kind)
    scene.finalise(offer.sequences[0], offer.fields[0])
    _withdraw(scene, offer, offer.sequences[1])

    _refused(scene, errors.BatchNothingLeftForHolder, olga, offer.batch)


def test_a_field_with_one_final_row_and_one_open_row_still_waits_for_an_answer(
    scene: Scene,
) -> None:
    nadia = scene.person("nadia", Role.ANNOTATOR)
    offer = scene.annotation_batch(sequences=1)
    scene.finalise(offer.sequences[0], offer.fields[0])
    # A field answered for each animal has one row for each track, and the second track is open.
    scene.world.give_field_of_a_sequence(offer.sequences[0], offer.fields[0])

    scene.world.service.take_batch(nadia, offer.batch)

    assert len(_assignments(scene, nadia)) == 1


def test_an_answer_that_a_coordinator_discarded_counts_as_no_answer(scene: Scene) -> None:
    nadia = scene.person("nadia", Role.ANNOTATOR)
    offer = scene.annotation_batch(sequences=1)
    answer = scene.seed_answer(nadia, offer.sequences[0], offer.fields[0])
    discard = str(uuid.uuid4())
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO discard (id, discarded_at, reason) VALUES (?, ?, ?)",
            (discard, "2030-01-07T09:00:00.000000+00:00", "a wrong camera clock"),
        )
        connection.execute(
            "INSERT INTO discard_discarded_answers (discard, answer) VALUES (?, ?)",
            (discard, answer),
        )

    scene.world.service.take_batch(nadia, offer.batch)

    assert len(_assignments(scene, nadia)) == 1


def test_an_answer_that_a_newer_one_replaced_counts_as_no_answer(scene: Scene) -> None:
    nadia = scene.person("nadia", Role.ANNOTATOR)
    offer = scene.annotation_batch(sequences=1)
    scene.seed_answer(nadia, offer.sequences[0], offer.fields[0], state="Superseded")

    scene.world.service.take_batch(nadia, offer.batch)

    assert len(_assignments(scene, nadia)) == 1


@pytest.mark.parametrize("change", ["off the offer", "held off after a hand-back"])
def test_a_batch_that_is_not_on_offer_has_nothing_for_her(scene: Scene, change: str) -> None:
    nadia = scene.person("nadia", Role.ANNOTATOR)
    offer = scene.annotation_batch()
    if change == "off the offer":
        _update(scene, "UPDATE batch SET on_offer = 0 WHERE id = ?", str(offer.batch))
    else:
        _update(
            scene, "UPDATE annotation_batch SET held_off_offer = 1 WHERE id = ?", str(offer.batch)
        )

    _refused(scene, errors.BatchNothingLeftForHolder, nadia, offer.batch)


def test_a_field_kept_to_the_coordinators_is_no_work_for_an_annotator_alone(scene: Scene) -> None:
    nadia = scene.person("nadia", Role.ANNOTATOR)
    offer = scene.annotation_batch(readers=FieldReaders.COORDINATORS_ONLY)

    _refused(scene, errors.BatchNothingLeftForHolder, nadia, offer.batch)


def test_a_coordinator_who_holds_the_annotator_role_takes_a_batch_of_restricted_fields(
    scene: Scene,
) -> None:
    greta = scene.person("greta", Role.ANNOTATOR, Role.COORDINATOR)
    offer = scene.annotation_batch(readers=FieldReaders.COORDINATORS_ONLY)

    scene.world.service.take_batch(greta, offer.batch)

    assert len(_assignments(scene, greta)) == 1


def test_a_restricted_field_that_the_experts_may_answer_is_work_for_an_expert(scene: Scene) -> None:
    olga = scene.person("olga", Role.EXPERT)
    offer = scene.review_batch(readers=FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS)

    scene.world.service.take_batch(olga, offer.batch)

    assert len(_assignments(scene, olga)) == 1


def test_an_inactive_person_may_not_take_a_batch(scene: Scene) -> None:
    nadia = scene.person("nadia", Role.ANNOTATOR)
    offer = scene.annotation_batch()
    scene.world.people.give(nadia, Role.ANNOTATOR, status=PersonStatus.INACTIVE)

    _refused(scene, errors.HolderMayNotTake, nadia, offer.batch)


@pytest.mark.parametrize(
    ("roles", "kind"),
    [
        ((Role.EXPERT,), "annotation"),
        ((Role.COORDINATOR,), "annotation"),
        ((Role.ANNOTATOR,), "review"),
        ((Role.ANNOTATOR, Role.COORDINATOR), "review"),
    ],
)
def test_a_person_without_the_role_the_batch_needs_may_not_take_it(
    scene: Scene, roles: tuple[Role, ...], kind: str
) -> None:
    person = scene.person("person", *roles)
    offer = scene.annotation_batch() if kind == "annotation" else scene.review_batch()

    _refused(scene, errors.HolderMayNotTake, person, offer.batch)


@pytest.mark.parametrize(
    ("free", "media", "fits"),
    [
        (ROOM_FLOOR_BYTES + _GIB, _GIB, True),
        (ROOM_FLOOR_BYTES + _GIB, _GIB + 1, False),
        (ROOM_FLOOR_BYTES, 0, True),
        (ROOM_FLOOR_BYTES, 1, False),
        (ROOM_FLOOR_BYTES - 1, 1, False),
    ],
)
def test_a_batch_is_taken_only_when_its_media_fit_in_the_room_above_the_floor(
    scene: Scene, *, free: int, media: int, fits: bool
) -> None:
    nadia = scene.person("nadia", Role.ANNOTATOR)
    offer = scene.annotation_batch()
    scene.world.media.sizes[offer.batch] = media
    scene.world.store.free = free

    if fits:
        scene.world.service.take_batch(nadia, offer.batch)
        assert len(_assignments(scene, nadia)) == 1
    else:
        _refused(scene, errors.NoRoomForBatchMedia, nadia, offer.batch)


@pytest.mark.parametrize("state", ["Cancelled", "Deleted"])
def test_a_batch_that_a_coordinator_cancelled_or_deleted_is_no_longer_on_offer(
    scene: Scene, state: str
) -> None:
    nadia = scene.person("nadia", Role.ANNOTATOR)
    offer = scene.annotation_batch()
    _update(scene, "UPDATE batch SET state = ? WHERE id = ?", state, str(offer.batch))

    _refused(scene, errors.BatchNoLongerOnOffer, nadia, offer.batch)


def _lock_level(scene: Scene, offer: Offer, *, review: bool = False) -> PartitionLockId:
    kind = BatchKind.REVIEW if review else BatchKind.ANNOTATION
    scope = station_scope(offer.station, kind=kind)
    scene.world.cover(scope, *offer.sequences)
    lock = PartitionLockId(new_record_id(scene.world.clock.now()))
    scene.world.service.lock_partition(PersonId(uuid.uuid4()), lock, scope)
    return lock


def test_a_batch_under_a_coordinators_lock_is_no_longer_on_offer(scene: Scene) -> None:
    nadia = scene.person("nadia", Role.ANNOTATOR)
    offer = scene.annotation_batch()
    _lock_level(scene, offer)

    _refused(scene, errors.BatchNoLongerOnOffer, nadia, offer.batch)


def test_a_review_batch_under_a_lock_of_review_batches_is_no_longer_on_offer(
    scene: Scene,
) -> None:
    olga = scene.person("olga", Role.EXPERT)
    offer = scene.review_batch()
    _lock_level(scene, offer, review=True)

    _refused(scene, errors.BatchNoLongerOnOffer, olga, offer.batch)


def test_a_lock_of_annotation_batches_leaves_a_review_batch_on_offer(scene: Scene) -> None:
    # A lock covers only batches of its own kind, because an annotation request never blocks
    # the doubtful fields that review batches hold (UC-06 V5 step 3, D-516).
    olga = scene.person("olga", Role.EXPERT)
    offer = scene.review_batch()
    _lock_level(scene, offer)

    scene.world.service.take_batch(olga, offer.batch)

    assert len(_assignments(scene, olga)) == 1


def test_a_lock_that_lapsed_leaves_the_batch_on_offer(scene: Scene) -> None:
    nadia = scene.person("nadia", Role.ANNOTATOR)
    offer = scene.annotation_batch()
    _lock_level(scene, offer)
    scene.world.clock.advance(_ELEVEN_MINUTES)

    scene.world.service.take_batch(nadia, offer.batch)

    assert len(_assignments(scene, nadia)) == 1


def test_a_lock_that_its_holder_ended_leaves_the_batch_on_offer(scene: Scene) -> None:
    nadia = scene.person("nadia", Role.ANNOTATOR)
    offer = scene.annotation_batch()
    holder = PersonId(uuid.uuid4())
    scope = station_scope(offer.station)
    scene.world.cover(scope, *offer.sequences)
    lock = PartitionLockId(new_record_id(scene.world.clock.now()))
    scene.world.service.lock_partition(holder, lock, scope)
    scene.world.service.abandon_partition(holder, lock)

    scene.world.service.take_batch(nadia, offer.batch)

    assert len(_assignments(scene, nadia)) == 1


def test_a_lock_of_review_batches_leaves_an_annotation_batch_on_offer(scene: Scene) -> None:
    nadia = scene.person("nadia", Role.ANNOTATOR)
    offer = scene.annotation_batch()
    _lock_level(scene, offer, review=True)

    scene.world.service.take_batch(nadia, offer.batch)

    assert len(_assignments(scene, nadia)) == 1


def test_a_lock_over_other_sequences_leaves_the_batch_on_offer(scene: Scene) -> None:
    nadia = scene.person("nadia", Role.ANNOTATOR)
    offer = scene.annotation_batch()
    elsewhere = station_scope(offer.station)
    scene.world.cover(elsewhere, SequenceId(uuid.uuid4()))
    lock = PartitionLockId(new_record_id(scene.world.clock.now()))
    scene.world.service.lock_partition(PersonId(uuid.uuid4()), lock, elsewhere)

    scene.world.service.take_batch(nadia, offer.batch)

    assert len(_assignments(scene, nadia)) == 1


def _break(scene: Scene, nadia: PersonId, offer: Offer, lane: str) -> None:
    # Each lane of fragment F1 in the sequence diagram, made true for one batch.
    if lane == "X2":
        scene.world.people.give(nadia, Role.ANNOTATOR, status=PersonStatus.INACTIVE)
    elif lane == "X4":
        _update(scene, "UPDATE batch SET state = 'Cancelled' WHERE id = ?", str(offer.batch))
    elif lane == "X1":
        for sequence in offer.sequences:
            scene.finalise(sequence, offer.fields[0])
    else:
        scene.world.store.free = ROOM_FLOOR_BYTES


@pytest.mark.parametrize(
    ("first", "second", "error"),
    [
        ("X2", "X4", errors.HolderMayNotTake),
        ("X4", "X1", errors.BatchNoLongerOnOffer),
        ("X1", "X3", errors.BatchNothingLeftForHolder),
    ],
)
def test_the_checks_raise_in_the_order_of_the_sequence_diagram(
    scene: Scene, *, first: str, second: str, error: type[Exception]
) -> None:
    # Fragment F1 of take_batch checks its lanes in the order X2, X4, X1 and X3, so a take that
    # breaks two of them hears of the earlier lane.
    nadia = scene.person("nadia", Role.ANNOTATOR)
    offer = scene.annotation_batch()
    scene.world.media.sizes[offer.batch] = 1
    _break(scene, nadia, offer, first)
    _break(scene, nadia, offer, second)

    _refused(scene, error, nadia, offer.batch)


def test_a_batch_that_has_the_people_its_rule_needs_has_nothing_left_for_another(
    scene: Scene,
) -> None:
    nadia = scene.person("nadia", Role.ANNOTATOR)
    kurt = scene.person("kurt", Role.ANNOTATOR)
    offer = scene.annotation_batch()
    scene.world.limits.allowed[offer.batch] = 1
    scene.world.service.take_batch(kurt, offer.batch)

    _refused(scene, errors.BatchNothingLeftForHolder, nadia, offer.batch)


def test_a_batch_with_a_place_left_is_taken_by_another_person(scene: Scene) -> None:
    nadia = scene.person("nadia", Role.ANNOTATOR)
    kurt = scene.person("kurt", Role.ANNOTATOR)
    offer = scene.annotation_batch()
    scene.world.limits.allowed[offer.batch] = 2
    scene.world.service.take_batch(kurt, offer.batch)

    scene.world.service.take_batch(nadia, offer.batch)

    assert len(_assignments(scene, nadia)) == 1


@pytest.mark.parametrize("state", ["Being worked", "Complete"])
def test_a_person_who_works_or_finished_the_batch_keeps_her_place(scene: Scene, state: str) -> None:
    nadia = scene.person("nadia", Role.ANNOTATOR)
    kurt = scene.person("kurt", Role.ANNOTATOR)
    offer = scene.annotation_batch()
    scene.world.limits.allowed[offer.batch] = 1
    scene.world.service.take_batch(kurt, offer.batch)
    _update(scene, "UPDATE assignment SET state = ? WHERE holder = ?", state, str(kurt))

    _refused(scene, errors.BatchNothingLeftForHolder, nadia, offer.batch)


def test_a_person_who_handed_the_batch_back_gives_her_place_to_another(scene: Scene) -> None:
    nadia = scene.person("nadia", Role.ANNOTATOR)
    kurt = scene.person("kurt", Role.ANNOTATOR)
    offer = scene.annotation_batch()
    scene.world.limits.allowed[offer.batch] = 1
    scene.world.service.take_batch(kurt, offer.batch)
    _update(scene, "UPDATE assignment SET state = 'Handed back' WHERE holder = ?", str(kurt))

    scene.world.service.take_batch(nadia, offer.batch)

    assert len(_assignments(scene, nadia)) == 1


def test_a_batch_whose_limit_is_unknown_refuses_no_take(scene: Scene) -> None:
    people = [scene.person(name, Role.ANNOTATOR) for name in ("a", "b", "c", "d")]
    offer = scene.annotation_batch()
    scene.world.limits.default = None

    for person in people:
        scene.world.service.take_batch(person, offer.batch)

    assert sum(len(_assignments(scene, person)) for person in people) == 4


def test_a_batch_that_does_not_exist_is_a_broken_precondition(scene: Scene) -> None:
    nadia = scene.person("nadia", Role.ANNOTATOR)

    with pytest.raises(LookupError, match="no batch"):
        scene.world.service.take_batch(nadia, BatchId(uuid.uuid4()))


@pytest.mark.parametrize(
    ("missing", "message"),
    [("people", "the people view"), ("media", "the media view"), ("store", "the local store")],
)
def test_a_take_names_the_outside_part_that_no_adapter_serves_yet(
    scene: Scene, missing: str, message: str
) -> None:
    nadia = scene.person("nadia", Role.ANNOTATOR)
    offer = scene.annotation_batch()
    world = scene.world
    service = Annotation(
        world.own,
        outbox=world.outbox,
        clock=world.clock,
        key=KEY,
        reads=world.reads,
        heartbeats=world.heartbeats,
        work=world.work,
        people=None if missing == "people" else world.people,
        media=None if missing == "media" else world.media,
        store=None if missing == "store" else world.store,
    )

    with pytest.raises(NotImplementedError, match=message):
        service.take_batch(nadia, offer.batch)
