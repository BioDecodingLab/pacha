"""The consensus rule reads the experts on hand at an arrival from Synchronisation's real file.

A coordinator adds a person who holds the expert role, grants her a specialist role that ends on
30 June 2030, and later removes her expert role, sets her inactive or deletes her, each through the
service, so the module's handler writes the grants' rows (UC-36). The exchange then keeps the
records as arrived and counted, at a stamp that each test chooses. The people view counts a person,
a grant, its removal and a deletion only once their records arrived, and reads the grants' instants
at the arrival's stamp (D-273, D-947, D-1091).
"""

import datetime as dt
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Final

import pytest

from pacha.annotation.adapters import ExpertsInForceView
from pacha.annotation.consensus.experts import ExpertsOnHand
from pacha.shared_kernel.dtos import PersonChanges
from pacha.shared_kernel.enumerations import PersonStatus, Role
from pacha.shared_kernel.files import Module, to_column
from pacha.shared_kernel.identifiers import OrganisationId, PersonId, RecordId
from pacha.shared_kernel.records import Verdict
from pacha.shared_kernel.values import ArrivalKey
from pacha.shared_kernel.views import OwnerFile, PeopleView
from pacha.synchronisation.domain import last_instant_of
from tests.support.clock import START, FakeClock
from tests.support.founding import FoundingWorld
from tests.support.people import (
    NUNO,
    RODENTS,
    SELMA,
    add_person,
    founded_world,
    grant_of,
    land_waiting,
    no_changes,
    specialist_grant_of,
)

LAST: Final = last_instant_of(dt.date(2030, 6, 30))
"""The last instant of the specialist grant of ``specialist_grant_of``."""

LANDED: Final = START + dt.timedelta(hours=2)
"""When the grants' records arrive, two hours after the coordinator gave them."""

NOBODY: Final = ExpertsOnHand(frozenset(), frozenset())
_OLMO: Final = NUNO.model_copy(
    update={"full_name": "Olmo Vega", "contact": "olmo.vega@example.org"}
)


def _changes(**fields: object) -> PersonChanges:
    return PersonChanges.model_validate({**no_changes(), **fields})


def _after_every_record_of(stamp: dt.datetime) -> ArrivalKey:
    # The greatest identifier comes after every record that arrived with the same stamp.
    return ArrivalKey(stamp, RecordId(uuid.UUID(int=(1 << 128) - 1)))


def test_a_grant_counts_from_its_records_arrival_until_its_last_instant(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        land_waiting(world, LANDED)
        specialist = specialist_grant_of(frozenset({RODENTS}))
        world.service.update_person(founder, nuno, _changes(roles_to_grant=(specialist,)))
        granted = LANDED + dt.timedelta(hours=1)
        land_waiting(world, granted)
        people = PeopleView(OwnerFile.of(world.folder, Module.SYNCHRONISATION), FakeClock())
        organisation = people.organisation_of(founder)
        experts = ExpertsInForceView(people)

        readings = [
            experts.experts_at(organisation, _after_every_record_of(at))
            for at in (
                LANDED - dt.timedelta(seconds=1),
                LANDED,
                granted,
                LAST,
                LAST + dt.timedelta(microseconds=1),
            )
        ]

    # Both grants start before their records arrive, yet count only from that arrival.
    assert readings == [
        NOBODY,
        ExpertsOnHand(frozenset({nuno}), frozenset()),
        ExpertsOnHand(frozenset({nuno}), frozenset({nuno})),
        ExpertsOnHand(frozenset({nuno}), frozenset({nuno})),
        ExpertsOnHand(frozenset({nuno}), frozenset()),
    ]


def test_a_removal_counts_from_its_records_arrival(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        land_waiting(world, LANDED)
        world.clock.advance(dt.timedelta(hours=3))
        world.service.update_person(
            founder, nuno, _changes(roles_to_remove=frozenset({Role.EXPERT}))
        )
        removed = LANDED + dt.timedelta(hours=2)
        land_waiting(world, removed)
        people = PeopleView(OwnerFile.of(world.folder, Module.SYNCHRONISATION), FakeClock())
        organisation = people.organisation_of(founder)

        readings = [
            people.with_role_on_arrival(organisation, Role.EXPERT, _after_every_record_of(at))
            for at in (removed - dt.timedelta(seconds=1), removed)
        ]

    # The removal happened at 12:30 and its record arrived at 13:30, so a record that arrived
    # at 13:29:59 still finds her an expert.
    assert readings == [frozenset({nuno}), frozenset()]


def _remove_the_expert_role(world: FoundingWorld, founder: PersonId, person: PersonId) -> None:
    world.service.update_person(founder, person, _changes(roles_to_remove=frozenset({Role.EXPERT})))


def _set_inactive(world: FoundingWorld, founder: PersonId, person: PersonId) -> None:
    world.service.update_person(founder, person, _changes(status=PersonStatus.INACTIVE))


def _delete(world: FoundingWorld, founder: PersonId, person: PersonId) -> None:
    world.service.delete_person(founder, person)


@pytest.mark.parametrize("end_access", [_remove_the_expert_role, _set_inactive, _delete])
def test_a_person_whose_expert_role_or_access_ended_was_an_expert_before(
    tmp_path: Path, end_access: Callable[[FoundingWorld, PersonId, PersonId], None]
) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        land_waiting(world, LANDED)
        world.clock.advance(dt.timedelta(hours=3))
        end_access(world, founder, nuno)
        ended = LANDED + dt.timedelta(hours=2)
        land_waiting(world, ended)
        people = PeopleView(OwnerFile.of(world.folder, Module.SYNCHRONISATION), FakeClock())
        organisation = people.organisation_of(founder)
        experts = ExpertsInForceView(people)

        was_expert = [
            experts.was_expert_at_or_before(nuno, _after_every_record_of(at))
            for at in (LANDED - dt.timedelta(seconds=1), LANDED, ended)
        ]
        active = experts.active_experts_at(organisation, _after_every_record_of(ended))

    # The grant's record had not arrived at the first key, and the access ended by the last one.
    assert was_expert == [False, True, True]
    assert active == NOBODY


def test_an_annotator_never_was_an_expert_even_after_a_deletion(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        annotator = NUNO.model_copy(update={"roles": frozenset({Role.ANNOTATOR})})
        nuno = add_person(world, founder, annotator)
        land_waiting(world, LANDED)
        world.service.delete_person(founder, nuno)
        deleted = LANDED + dt.timedelta(hours=2)
        land_waiting(world, deleted)
        people = PeopleView(OwnerFile.of(world.folder, Module.SYNCHRONISATION), FakeClock())
        experts = ExpertsInForceView(people)

        was_expert = [
            experts.was_expert_at_or_before(nuno, _after_every_record_of(at))
            for at in (LANDED, deleted)
        ]

    assert was_expert == [False, False]


def test_a_specialist_whose_end_date_passed_held_the_role_before(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        specialist = specialist_grant_of(frozenset({RODENTS}))
        world.service.update_person(founder, nuno, _changes(roles_to_grant=(specialist,)))
        land_waiting(world, LANDED)
        people = PeopleView(OwnerFile.of(world.folder, Module.SYNCHRONISATION), FakeClock())
        organisation = people.organisation_of(founder)
        after_her_end_date = _after_every_record_of(LAST + dt.timedelta(microseconds=1))

        held_now = people.with_role_on_arrival(organisation, Role.SPECIALIST, after_her_end_date)
        held_before = people.with_role_on_arrival_or_before(
            organisation, Role.SPECIALIST, after_her_end_date
        )

    assert (held_now, held_before) == (frozenset(), frozenset({nuno}))


def test_a_grant_whose_removal_arrived_before_it_began_never_gave_its_role(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        # The coordinator's clock runs an hour ahead of the stamps, so each grant begins an hour
        # after its record arrives. Nuno's grant is removed within that hour, and Selma's stays.
        world.clock.advance(dt.timedelta(hours=3))
        nuno = add_person(world, founder, NUNO)
        selma = add_person(world, founder, SELMA)
        world.service.update_person(
            founder, selma, _changes(roles_to_grant=(grant_of(Role.EXPERT),))
        )
        _remove_the_expert_role(world, founder, nuno)
        land_waiting(world, LANDED)
        people = PeopleView(OwnerFile.of(world.folder, Module.SYNCHRONISATION), FakeClock())
        organisation = people.organisation_of(founder)

        held = [
            people.with_role_on_arrival_or_before(
                organisation, Role.EXPERT, _after_every_record_of(at)
            )
            for at in (LANDED, LANDED + dt.timedelta(days=1))
        ]

    assert held == [frozenset(), frozenset({selma})]


def test_a_grant_whose_record_does_not_count_never_counts(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        land_waiting(world, LANDED)
        people = PeopleView(OwnerFile.of(world.folder, Module.SYNCHRONISATION), FakeClock())
        organisation = people.organisation_of(founder)
        key = _after_every_record_of(LANDED)
        counted = people.with_role_on_arrival(organisation, Role.EXPERT, key)
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE record SET verdict = ? WHERE type = 'RoleGrant'", (Verdict.NOT_COUNTED,)
            )

        refused = people.with_role_on_arrival(organisation, Role.EXPERT, key)

    assert (counted, refused) == (frozenset({nuno}), frozenset())


def test_a_deletion_counts_from_its_records_arrival_while_the_record_counts(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        land_waiting(world, LANDED)
        people = PeopleView(OwnerFile.of(world.folder, Module.SYNCHRONISATION), FakeClock())
        organisation = people.organisation_of(founder)
        world.clock.advance(dt.timedelta(hours=3))
        world.service.delete_person(founder, nuno)
        deleted = LANDED + dt.timedelta(hours=2)
        land_waiting(world, deleted)
        keys = [_after_every_record_of(at) for at in (deleted - dt.timedelta(seconds=1), deleted)]

        counted = [people.with_role_on_arrival(organisation, Role.EXPERT, key) for key in keys]
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE record SET verdict = ? WHERE type = 'PersonRemoval'",
                (Verdict.NOT_COUNTED,),
            )
        refused = people.with_role_on_arrival(organisation, Role.EXPERT, keys[1])

    # Her row went with the deletion, and her records still say that she was an expert before it.
    assert counted == [frozenset({nuno}), frozenset()]
    assert refused == frozenset({nuno})


def test_a_grant_counts_only_with_a_counted_record_of_its_person_in_the_organisation(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        land_waiting(world, LANDED)
        people = PeopleView(OwnerFile.of(world.folder, Module.SYNCHRONISATION), FakeClock())
        organisation = people.organisation_of(founder)
        key = _after_every_record_of(LANDED)
        elsewhere = people.with_role_on_arrival(OrganisationId(uuid.UUID(int=4)), Role.EXPERT, key)

        readings = []
        for column, value in (
            ("arrived_at", to_column(LANDED + dt.timedelta(minutes=1))),
            ("arrived_at", to_column(LANDED)),
            ("verdict", Verdict.NOT_COUNTED.value),
        ):
            with world.own.transaction() as connection:
                connection.execute(
                    f"UPDATE record SET {column} = ? WHERE type = 'Person'",  # noqa: S608  # The two names above.
                    (value,),
                )
            readings.append(people.with_role_on_arrival(organisation, Role.EXPERT, key))

    assert elsewhere == frozenset()
    # Her person's record arrives a minute later than the key, then with it, then does not count.
    assert readings == [frozenset(), frozenset({nuno}), frozenset()]


def test_an_inactive_status_counts_from_its_records_arrival_while_the_record_counts(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        specialist = specialist_grant_of(frozenset({RODENTS}))
        world.service.update_person(founder, nuno, _changes(roles_to_grant=(specialist,)))
        land_waiting(world, LANDED)
        world.clock.advance(dt.timedelta(hours=3))
        world.service.update_person(founder, nuno, _changes(status=PersonStatus.INACTIVE))
        left = LANDED + dt.timedelta(hours=2)
        land_waiting(world, left)
        people = PeopleView(OwnerFile.of(world.folder, Module.SYNCHRONISATION), FakeClock())
        keys = [_after_every_record_of(at) for at in (left - dt.timedelta(seconds=1), left)]

        organisation = people.organisation_of(founder)
        counted = [people.inactive_on_arrival(key) for key in keys]
        active = ExpertsInForceView(people).active_experts_at(organisation, keys[1])
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE record SET verdict = ? WHERE type = 'Person'", (Verdict.NOT_COUNTED,)
            )
        refused = people.inactive_on_arrival(keys[1])

    assert counted == [frozenset(), frozenset({nuno})]
    assert refused == frozenset()
    # The grants stand, yet an inactive expert or specialist takes part in no check (D-742).
    assert active == NOBODY


def test_a_coordinator_counts_once_the_record_of_her_grant_arrived(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        land_waiting(world, LANDED)
        world.service.update_person(
            founder, nuno, _changes(roles_to_grant=(grant_of(Role.COORDINATOR),))
        )
        granted = LANDED + dt.timedelta(hours=1)
        land_waiting(world, granted)
        people = PeopleView(OwnerFile.of(world.folder, Module.SYNCHRONISATION), FakeClock())
        organisation = people.organisation_of(founder)
        experts = ExpertsInForceView(people)

        readings = [
            experts.coordinators_at(organisation, _after_every_record_of(at))
            for at in (granted - dt.timedelta(seconds=1), granted)
        ]

    # Nuno is an expert from the start, and the founder is the first coordinator.
    assert readings == [frozenset({founder}), frozenset({founder, nuno})]
