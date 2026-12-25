"""Unit tests of assign_batch, release_batch and set_assignment_idle_days (UC-07).

Each test cuts its batches through the commands of UC-06 in a world of its own, then names people,
releases a batch or changes the days of the notice. Property tests state the batch's pure rules
for every count; the service tests check each refusal of the contracts and that a refusal writes
nothing (UC-07 E2 to E7, E9).
"""

import datetime as dt
import uuid
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation import errors
from pacha.annotation.domain import Batch, BatchPeople, OpenField, OrganisationSettings
from pacha.shared_kernel.dtos import BatchNaming, NamedPerson
from pacha.shared_kernel.enumerations import (
    BatchDifficulty,
    BatchKind,
    BatchState,
    FieldReaders,
    PersonStatus,
    Role,
)
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import (
    BatchCode,
    BatchId,
    ObservationFieldId,
    OrganisationId,
    PersonId,
    SequenceId,
)
from pacha.shared_kernel.values import PersonReading
from tests.support.annotation import PartitionWorld
from tests.support.assign_contract import TIME_LIMIT, held_off, release_twice
from tests.support.take import Offer, Scene

_PEOPLE = st.builds(lambda: PersonId(uuid.uuid4()))


def _batch(kind: BatchKind = BatchKind.ANNOTATION) -> Batch:
    return Batch(
        BatchId(uuid.uuid4()), BatchCode("S26-1002-7f3a"), None, BatchDifficulty.EASY, kind=kind
    )


def _reading(*roles: Role, status: PersonStatus = PersonStatus.ACTIVE) -> PersonReading:
    return PersonReading(status=status, roles_in_force=frozenset(roles))


def _naming(offer: Offer, *people: PersonId, limit: dt.timedelta | None = None) -> set[BatchNaming]:
    named = frozenset(NamedPerson(person=person, time_limit=limit) for person in people)
    return {BatchNaming(batch=offer.batch, people=named)}


@given(
    named=st.lists(_PEOPLE, min_size=0, max_size=6, unique=True),
    allowed=st.integers(min_value=1, max_value=6),
)
def test_a_person_is_one_too_many_exactly_when_she_would_pass_the_limit(
    named: list[PersonId], allowed: int
) -> None:
    a_batch = _batch()
    a_batch.people = BatchPeople(frozenset(named))
    a_batch.people_allowed = allowed

    # A person who finished the batch needs a free place to come back, as a newcomer does. The
    # arrival of her assignment asks for one too (UC-07 V5.2, D-370).
    for person in (PersonId(uuid.uuid4()), *named):
        assert a_batch.would_exceed_people(person) is (len(named) + 1 > allowed)


def test_no_known_limit_refuses_nobody() -> None:
    a_batch = _batch()
    a_batch.people = BatchPeople(frozenset(PersonId(uuid.uuid4()) for _ in range(9)))

    assert a_batch.would_exceed_people(PersonId(uuid.uuid4())) is False


@given(answered=st.lists(st.booleans(), min_size=0, max_size=5))
def test_nothing_is_left_only_when_she_answered_every_open_field(answered: list[bool]) -> None:
    person = PersonId(uuid.uuid4())
    a_batch = _batch()
    a_batch.open_fields = tuple(
        OpenField(
            SequenceId(uuid.uuid4()),
            ObservationFieldId(uuid.uuid4()),
            FieldReaders.EVERY_MEMBER,
            frozenset({person}) if done else frozenset(),
        )
        for done in answered
    )

    assert a_batch.has_nothing_left_for(person, {Role.EXPERT}) is all(answered)


@pytest.mark.parametrize(
    ("kind", "reading", "may"),
    [
        (BatchKind.ANNOTATION, _reading(Role.ANNOTATOR), True),
        (BatchKind.ANNOTATION, _reading(Role.EXPERT), False),
        (BatchKind.ANNOTATION, _reading(Role.ANNOTATOR, status=PersonStatus.INACTIVE), False),
        (BatchKind.REVIEW, _reading(Role.EXPERT), True),
        (BatchKind.REVIEW, _reading(Role.SPECIALIST), True),
        (BatchKind.REVIEW, _reading(Role.ANNOTATOR), False),
    ],
)
def test_a_person_may_hold_a_batch_with_a_role_its_kind_takes(
    kind: BatchKind, reading: PersonReading, *, may: bool
) -> None:
    assert _batch(kind).may_be_held_by(reading) is may


@pytest.mark.parametrize("state", list(BatchState))
def test_only_a_cancelled_or_deleted_batch_is_withdrawn(state: BatchState) -> None:
    a_batch = _batch()
    a_batch.state = state

    assert a_batch.is_withdrawn() is (state in {BatchState.CANCELLED, BatchState.DELETED})


@pytest.mark.parametrize("days", [0, -1])
def test_settings_refuse_idle_days_below_one(days: int) -> None:
    with pytest.raises(ValueError, match="start at 1"):
        OrganisationSettings.starting(OrganisationId(uuid.uuid4())).change_assignment_idle_days(
            days
        )


def test_two_people_named_in_one_act_issue_two_assignments_by_the_coordinator(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = Scene(world)
        alma = scene.person("alma", Role.COORDINATOR)
        wanda, iker = scene.person("wanda", Role.ANNOTATOR), scene.person("iker", Role.ANNOTATOR)
        offer = scene.annotation_batch()

        world.service.assign_batch(alma, _naming(offer, wanda, iker))

        rows = world.rows("SELECT holder, assigned_by, state, time_limit FROM assignment")
        assert sorted(rows) == sorted(
            [(str(wanda), str(alma), "Issued", None), (str(iker), str(alma), "Issued", None)]
        )


def test_the_people_named_earlier_in_the_act_count_toward_the_limit(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = Scene(world)
        alma = scene.person("alma", Role.COORDINATOR)
        people = [scene.person(f"p{n}", Role.ANNOTATOR) for n in range(3)]
        offer = scene.annotation_batch()
        world.limits.allowed[offer.batch] = 2
        before = len(world.outbox.appended)

        with pytest.raises(errors.TooManyPeopleForBatch, match="2 people"):
            world.service.assign_batch(alma, _naming(offer, *people))

        # The third person fails, so the act records nobody, the first two included (UC-07 E7).
        assert len(world.outbox.appended) == before
        assert world.rows("SELECT id FROM assignment") == []
        world.service.assign_batch(alma, _naming(offer, *people[:2]))
        assert len(world.rows("SELECT id FROM assignment")) == 2


def test_a_batch_under_another_coordinators_lock_names_nobody(tmp_path: Path) -> None:
    # X3 refuses a batch that a coordinator is changing, as well as a cancelled one (UC-07 E5,
    # UC-06 V9), so the person named never lands on a batch whose sequences are about to move.
    with PartitionWorld.open(tmp_path) as world:
        scene = Scene(world)
        alma = scene.person("alma", Role.COORDINATOR)
        wanda = scene.person("wanda", Role.ANNOTATOR)
        offer = scene.annotation_batch()
        scene.lock_level(offer)
        before = (database_digest(world.own.connection), len(world.outbox.appended))

        with pytest.raises(errors.BatchNoLongerOnOffer, match="no longer on offer"):
            world.service.assign_batch(alma, _naming(offer, wanda))

        assert (database_digest(world.own.connection), len(world.outbox.appended)) == before
        assert world.rows("SELECT id FROM assignment") == []


def _complete(world: PartitionWorld, person: PersonId) -> None:
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE assignment SET state = 'Complete' WHERE holder = ?", (str(person),)
        )


def test_a_person_whose_assignment_is_complete_is_named_on_the_batch_again(
    tmp_path: Path,
) -> None:
    # X2 refuses only an assignment Issued or Being worked, so a Complete one leaves her free to
    # answer the fields she has left (UC-07 V5, D-518).
    with PartitionWorld.open(tmp_path) as world:
        scene = Scene(world)
        alma = scene.person("alma", Role.COORDINATOR)
        iker = scene.person("iker", Role.ANNOTATOR)
        offer = scene.annotation_batch()
        world.service.assign_batch(alma, _naming(offer, iker))
        _complete(world, iker)

        world.service.assign_batch(alma, _naming(offer, iker))

        states = world.rows("SELECT state FROM assignment WHERE holder = ?", str(iker))
        assert sorted(states) == [("Complete",), ("Issued",)]


def test_a_person_whose_assignment_is_complete_still_fills_a_place_of_the_limit(
    tmp_path: Path,
) -> None:
    # X5 counts each person who answered or may answer, so a Complete assignment keeps her
    # place and a second person would be one too many (UC-07 E7, D-541, D-901).
    with PartitionWorld.open(tmp_path) as world:
        scene = Scene(world)
        alma = scene.person("alma", Role.COORDINATOR)
        iker, olga = scene.person("iker", Role.ANNOTATOR), scene.person("olga", Role.ANNOTATOR)
        offer = scene.annotation_batch()
        world.limits.allowed[offer.batch] = 1
        world.service.assign_batch(alma, _naming(offer, iker))
        _complete(world, iker)

        with pytest.raises(errors.TooManyPeopleForBatch, match="1 people"):
            world.service.assign_batch(alma, _naming(offer, olga))

        # He comes back once an answer needs him again, which gives the batch one more place.
        world.limits.allowed[offer.batch] = 2
        world.service.assign_batch(alma, _naming(offer, iker))
        assert len(world.rows("SELECT id FROM assignment")) == 2


def test_a_person_named_twice_in_one_act_holds_the_batch_from_her_first_naming(
    tmp_path: Path,
) -> None:
    # The second naming finds the first one, which no record has reached the file yet, so the
    # refusal comes from the batch that the act builds (UC-07 E3, D-518).
    with PartitionWorld.open(tmp_path) as world:
        scene = Scene(world)
        alma = scene.person("alma", Role.COORDINATOR)
        wanda = scene.person("wanda", Role.ANNOTATOR)
        offer = scene.annotation_batch()
        twice = frozenset(
            {
                NamedPerson(person=wanda, time_limit=None),
                NamedPerson(person=wanda, time_limit=TIME_LIMIT),
            }
        )

        with pytest.raises(errors.PersonAlreadyHoldsBatch):
            world.service.assign_batch(alma, {BatchNaming(batch=offer.batch, people=twice)})

        assert world.rows("SELECT id FROM assignment") == []


def _alone(offer: Offer, person: PersonId, limit: dt.timedelta | None = None) -> BatchNaming:
    return BatchNaming(
        batch=offer.batch, people=frozenset({NamedPerson(person=person, time_limit=limit)})
    )


@pytest.mark.parametrize(
    ("again", "refusal"),
    [(True, errors.PersonAlreadyHoldsBatch), (False, errors.TooManyPeopleForBatch)],
    ids=["the same person", "a second person"],
)
def test_a_second_naming_of_a_batch_in_one_act_counts_the_people_of_the_first(
    tmp_path: Path, refusal: type[Exception], *, again: bool
) -> None:
    # The namings come as a set, so one act may name a batch twice. X2 and X5 read the batch
    # that the act builds, with the person of the first naming (UC-07 E3, E7).
    with PartitionWorld.open(tmp_path) as world:
        scene = Scene(world)
        alma = scene.person("alma", Role.COORDINATOR)
        wanda, iker = scene.person("wanda", Role.ANNOTATOR), scene.person("iker", Role.ANNOTATOR)
        offer = scene.annotation_batch()
        world.limits.allowed[offer.batch] = 1
        # Two namings of one person differ by their time limit, or the set would hold one.
        second = _alone(offer, wanda, TIME_LIMIT) if again else _alone(offer, iker)
        before = len(world.outbox.appended)

        with pytest.raises(refusal):
            world.service.assign_batch(alma, {_alone(offer, wanda), second})

        assert len(world.outbox.appended) == before
        assert world.rows("SELECT id FROM assignment") == []


def test_a_hidden_field_is_named_in_the_refusal(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = Scene(world)
        alma = scene.person("alma", Role.COORDINATOR)
        wanda = scene.person("wanda", Role.ANNOTATOR)
        offer = scene.annotation_batch(readers=FieldReaders.COORDINATORS_ONLY)

        with pytest.raises(errors.PersonMayNotHoldBatch, match=str(offer.fields[0])):
            world.service.assign_batch(alma, _naming(offer, wanda))


def test_a_second_naming_of_the_same_person_finds_her_holding_the_batch(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = Scene(world)
        alma = scene.person("alma", Role.COORDINATOR)
        wanda = scene.person("wanda", Role.ANNOTATOR)
        offer = scene.annotation_batch()
        world.service.assign_batch(alma, _naming(offer, wanda))

        with pytest.raises(errors.PersonAlreadyHoldsBatch):
            world.service.assign_batch(alma, _naming(offer, wanda))


def test_a_time_limit_stays_only_on_a_specialist(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = Scene(world)
        alma = scene.person("alma", Role.COORDINATOR)
        greta, tobias = scene.person("greta", Role.EXPERT), scene.person("tobias", Role.SPECIALIST)
        offer = scene.review_batch()

        world.service.assign_batch(alma, _naming(offer, greta, tobias, limit=TIME_LIMIT))

        rows = world.rows("SELECT holder, time_limit FROM assignment")
        limits = {str(holder): limit for holder, limit in rows}
        microseconds = TIME_LIMIT // dt.timedelta(microseconds=1)
        assert limits == {str(greta): None, str(tobias): microseconds}


def test_each_release_supersedes_the_batch_s_last_version(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = Scene(world)
        alma = scene.person("alma", Role.COORDINATOR)
        offer = scene.annotation_batch()
        first, second = release_twice(world, alma, offer)

        assert first.superseded_record == offer.batch
        assert second.superseded_record == first.identifier
        assert second.body["batch"] == str(offer.batch)
        assert held_off(world, offer) is False


@pytest.mark.parametrize(("days", "refused"), [(-1, True), (0, True), (1, False), (2, False)])
def test_the_days_of_the_notice_start_at_one(tmp_path: Path, days: int, *, refused: bool) -> None:
    with PartitionWorld.open(tmp_path) as world:
        alma = Scene(world).person("alma", Role.COORDINATOR)
        before = len(world.outbox.appended)

        if refused:
            with pytest.raises(errors.IdleDaysBelowOne, match="at least 1"):
                world.service.set_assignment_idle_days(alma, days)
        else:
            world.service.set_assignment_idle_days(alma, days)

        assert len(world.outbox.appended) == before + (0 if refused else 1)


def test_a_setting_counts_from_its_arrival_and_the_next_one_supersedes_it(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        alma = Scene(world).person("alma", Role.COORDINATOR)
        world.service.set_assignment_idle_days(alma, 30)
        (first,) = world.outbox.appended[-1]
        assert world.rows("SELECT * FROM organisation_settings") == []

        world.arrive(first)
        world.service.set_assignment_idle_days(alma, 7)
        (second,) = world.outbox.appended[-1]

        assert first.superseded_record is None
        assert second.superseded_record == first.identifier
        assert world.rows("SELECT id, assignment_idle_days FROM organisation_settings") == [
            (str(first.identifier), 30)
        ]
        # The second arrival replaces the first row, so the notice and the next change read
        # one version only, the last to arrive (UC-07 V7.2).
        world.arrive(second)
        world.service.set_assignment_idle_days(alma, 21)
        (third,) = world.outbox.appended[-1]
        assert world.rows("SELECT id, assignment_idle_days FROM organisation_settings") == [
            (str(second.identifier), 7)
        ]
        assert third.superseded_record == second.identifier
