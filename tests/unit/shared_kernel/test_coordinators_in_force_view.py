"""The adapter that tells whether a person was a coordinator when a record arrived (UC-11 V5).

A stand-in for the people view keeps what the adapter asks, so each test checks the organisation,
the role and the arrival that the adapter passes, and what it answers for each person.
"""

import datetime as dt
import uuid
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, cast

from pacha.shared_kernel.coordinators import CoordinatorsInForceView
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import OrganisationId, PersonId, RecordId
from pacha.shared_kernel.values import ArrivalKey

if TYPE_CHECKING:
    from pacha.shared_kernel.views import PeopleView

_ORGANISATION = OrganisationId(uuid.uuid4())
_ARRIVAL = ArrivalKey(dt.datetime(2030, 1, 7, 9, 30, tzinfo=dt.UTC), RecordId(uuid.uuid4()))


@dataclass
class _People:
    """Stands in for the people view: one organisation, with the coordinators it names."""

    coordinators: frozenset[PersonId]
    known: frozenset[PersonId]
    asked: list[tuple[OrganisationId, Role, ArrivalKey]] = field(default_factory=list)

    def organisation_of(self, person: PersonId) -> OrganisationId:
        if person not in self.known:
            message = f"no person {person} exists"
            raise UnknownIdentifierError(message)
        return _ORGANISATION

    def with_role_on_arrival(
        self, organisation: OrganisationId, role: Role, arrival: ArrivalKey
    ) -> frozenset[PersonId]:
        self.asked.append((organisation, role, arrival))
        return self.coordinators


def _view(people: _People) -> CoordinatorsInForceView:
    return CoordinatorsInForceView(cast("PeopleView", people))


def test_a_person_whose_coordinator_grant_counted_at_the_arrival_is_one() -> None:
    coordinator, annotator = PersonId(uuid.uuid4()), PersonId(uuid.uuid4())
    people = _People(frozenset({coordinator}), frozenset({coordinator, annotator}))

    assert _view(people).held_by(coordinator, _ARRIVAL)
    assert not _view(people).held_by(annotator, _ARRIVAL)


def test_the_adapter_asks_for_the_coordinators_of_her_organisation_at_that_arrival() -> None:
    person = PersonId(uuid.uuid4())
    people = _People(frozenset(), frozenset({person}))

    _view(people).held_by(person, _ARRIVAL)

    assert people.asked == [(_ORGANISATION, Role.COORDINATOR, _ARRIVAL)]


def test_a_person_whom_the_people_file_lacks_is_no_coordinator() -> None:
    stranger = PersonId(uuid.uuid4())
    people = _People(frozenset({stranger}), frozenset())

    assert not _view(people).held_by(stranger, _ARRIVAL)
    assert not people.asked
