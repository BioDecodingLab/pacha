"""A coordinator's change of a person that PACHA took back, which she makes again (UC-01 E6, CE-5).

The change never reached the cloud store. Nobody else changed the person, so her second try is
saved. A change by another coordinator that arrives between the two is still refused (UC-36 E8).
"""

from pathlib import Path

import pytest

from pacha.shared_kernel.dtos import PersonChanges
from pacha.shared_kernel.enumerations import PersonStatus
from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation import errors, records
from tests.support.founding import FoundingWorld
from tests.support.people import (
    NUNO,
    RODENTS,
    add_person,
    founded_world,
    hand_in,
    no_changes,
    organisation_of,
    person_row,
)
from tests.support.taken_back import take_back_from_outbox

_reads_first = pytest.mark.parametrize("reads_first", [True, False], ids=["read", "never read"])


def _set_inactive(world: FoundingWorld, coordinator: PersonId, person: PersonId) -> None:
    changes = PersonChanges.model_validate({**no_changes(), "status": PersonStatus.INACTIVE})
    world.service.update_person(coordinator, person, changes)


def _nuno(world: FoundingWorld, coordinator: PersonId, *, reads_first: bool) -> PersonId:
    # Nuno, whom the coordinator sets inactive in vain, since PACHA takes the change back.
    nuno = add_person(world, coordinator, NUNO)
    if reads_first:
        world.service._note_read(coordinator, nuno)  # noqa: SLF001  # pylint: disable=protected-access  # Stands in for get_person.
    before = person_row(world, nuno)
    take_back_from_outbox(world.outbox, world.bus, lambda: _set_inactive(world, coordinator, nuno))
    assert person_row(world, nuno) == before
    return nuno


def _status(world: FoundingWorld, person: PersonId) -> object:
    row = person_row(world, person)
    assert row is not None
    return row["status"]


@_reads_first
def test_a_change_that_went_back_is_saved_when_she_makes_it_again(
    tmp_path: Path, *, reads_first: bool
) -> None:
    with founded_world(tmp_path) as (world, coordinator):
        nuno = _nuno(world, coordinator, reads_first=reads_first)

        _set_inactive(world, coordinator, nuno)

        assert _status(world, nuno) == PersonStatus.INACTIVE.value


@_reads_first
def test_a_change_by_another_coordinator_after_hers_went_back_still_refuses_hers(
    tmp_path: Path, *, reads_first: bool
) -> None:
    with founded_world(tmp_path) as (world, coordinator):
        nuno = _nuno(world, coordinator, reads_first=reads_first)
        # This record stands in for the one that another coordinator's computer sent meanwhile.
        specialty = records.PersonBody(
            person=nuno, organisation=organisation_of(world), specialties=frozenset({RODENTS})
        )
        hand_in(world, coordinator, records.PERSON, specialty)

        with pytest.raises(errors.PersonChangedMeanwhile):
            _set_inactive(world, coordinator, nuno)

        assert _status(world, nuno) == PersonStatus.ACTIVE.value
