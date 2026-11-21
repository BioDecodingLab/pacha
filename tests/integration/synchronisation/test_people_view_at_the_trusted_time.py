"""The people view over Synchronisation's real SQLite file reads roles at the trusted time.

A coordinator grants a specialist role that ends on 30 June 2030, through ``update_person``, so
the module's handler writes the grant's row. The view then reads that row at instants of a fake
trusted clock, and through a clock that states no time (D-278, D-371, D-1057).
"""

import datetime as dt
from pathlib import Path
from typing import Final

import pytest

from pacha.local_api.no_trusted_time import NoTrustedTime
from pacha.shared_kernel.dtos import PersonChanges
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.services import TrustedClock
from pacha.shared_kernel.views import OwnerFile, PeopleView
from pacha.synchronisation.domain import last_instant_of
from pacha.synchronisation.ports import TimeSourceError
from tests.support.clock import FakeClock
from tests.support.founding import FoundingWorld
from tests.support.people import (
    NUNO,
    RODENTS,
    add_person,
    founded_world,
    no_changes,
    specialist_grant_of,
)

LAST: Final = last_instant_of(dt.date(2030, 6, 30))
"""The last instant of the specialist grant of ``specialist_grant_of``, which still holds."""

OPEN_ROLES: Final = frozenset({Role.ANNOTATOR, Role.EXPERT})
"""The roles that ``NUNO`` holds without an end date."""
WITH_SPECIALIST: Final = OPEN_ROLES | {Role.SPECIALIST}


def _changes(**fields: object) -> PersonChanges:
    return PersonChanges.model_validate({**no_changes(), **fields})


def _people(world: FoundingWorld, clock: TrustedClock) -> PeopleView:
    return PeopleView(OwnerFile.of(world.folder, Module.SYNCHRONISATION), clock)


def _grant_specialist(world: FoundingWorld, coordinator: PersonId, person: PersonId) -> None:
    specialist = specialist_grant_of(frozenset({RODENTS}))
    world.service.update_person(coordinator, person, _changes(roles_to_grant=(specialist,)))


def test_the_view_gives_a_specialist_her_role_on_her_last_instant_and_not_after(
    tmp_path: Path,
) -> None:
    trusted = FakeClock(LAST)
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        _grant_specialist(world, founder, nuno)
        people = _people(world, trusted)

        on_the_last = (
            frozenset(people.roles_in_force(nuno)),
            people.get_person(nuno).roles_in_force,
        )
        trusted.advance(dt.timedelta(microseconds=1))
        after = (frozenset(people.roles_in_force(nuno)), people.get_person(nuno).roles_in_force)

    assert on_the_last == (WITH_SPECIALIST, WITH_SPECIALIST)
    assert after == (OPEN_ROLES, OPEN_ROLES)


def test_a_view_whose_clock_states_no_time_still_reads_a_person_whose_grants_stay_open(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        people = _people(world, NoTrustedTime())

        roles = (frozenset(people.roles_in_force(founder)), people.get_person(nuno).roles_in_force)

    assert roles == (frozenset({Role.COORDINATOR}), OPEN_ROLES)


def test_a_view_whose_clock_states_no_time_cannot_read_a_dated_grant(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        _grant_specialist(world, founder, nuno)
        people = _people(world, NoTrustedTime())

        with pytest.raises(TimeSourceError):
            people.roles_in_force(nuno)
        with pytest.raises(TimeSourceError):
            people.get_person(nuno)


def test_a_removed_dated_grant_needs_no_time_to_count_no_more(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        _grant_specialist(world, founder, nuno)
        world.clock.advance(dt.timedelta(days=1))
        removal = _changes(roles_to_remove=frozenset({Role.SPECIALIST}))
        world.service.update_person(founder, nuno, removal)
        people = _people(world, NoTrustedTime())

        roles = people.roles_in_force(nuno)

    assert roles == OPEN_ROLES
