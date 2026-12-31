"""The adapter that tells whether a coordinator made a record (D-190, CE-7).

A stand-in for the people view keeps what the adapter asks, so each test checks the organisation,
the role and the arrival that the adapter passes, and what it answers for each person.
"""

import datetime as dt
import uuid
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, cast

import pytest

from pacha.shared_kernel.coordinators import CoordinatorsInForceView
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.identifiers import OrganisationId, PersonId, RecordId
from pacha.shared_kernel.records import Verdict
from pacha.shared_kernel.values import ArrivalKey
from tests.support.records import sample_record

if TYPE_CHECKING:
    from pacha.shared_kernel.views import PeopleView

_ORGANISATION = OrganisationId(uuid.uuid4())
_ARRIVAL = ArrivalKey(dt.datetime(2030, 1, 7, 9, 30, tzinfo=dt.UTC), RecordId(uuid.uuid4()))


@dataclass
class _People:
    """Stands in for the people view: one organisation, with the coordinators it names."""

    coordinators: frozenset[PersonId] = frozenset()
    former: frozenset[PersonId] = frozenset()
    known: frozenset[PersonId] = frozenset()
    asked: list[tuple[OrganisationId, Role, ArrivalKey]] = field(default_factory=list)

    def organisation_on_record(self, person: PersonId) -> OrganisationId | None:
        return _ORGANISATION if person in self.known else None

    def with_role_on_arrival(
        self, organisation: OrganisationId, role: Role, arrival: ArrivalKey
    ) -> frozenset[PersonId]:
        self.asked.append((organisation, role, arrival))
        return self.coordinators

    def with_role_on_arrival_or_before(
        self, organisation: OrganisationId, role: Role, arrival: ArrivalKey
    ) -> frozenset[PersonId]:
        self.asked.append((organisation, role, arrival))
        return self.coordinators | self.former


def _made(people: _People, author: PersonId, *, counted_by_decision: bool = False) -> bool:
    record = sample_record().model_copy(
        update={
            "author": author,
            "verdict": Verdict.COUNTS,
            "counted_by_decision": counted_by_decision,
        }
    )
    return CoordinatorsInForceView(cast("PeopleView", people)).made(record, _ARRIVAL)


def test_a_record_is_a_coordinators_while_her_grant_counts_at_its_arrival() -> None:
    coordinator, annotator = PersonId(uuid.uuid4()), PersonId(uuid.uuid4())
    people = _People(frozenset({coordinator}), known=frozenset({coordinator, annotator}))

    assert _made(people, coordinator)
    assert not _made(people, annotator)


@pytest.mark.parametrize("counted_by_decision", [False, True])
def test_only_a_decision_lets_the_role_that_a_former_coordinator_held_count(
    *, counted_by_decision: bool
) -> None:
    former, annotator = PersonId(uuid.uuid4()), PersonId(uuid.uuid4())
    people = _People(former=frozenset({former}), known=frozenset({former, annotator}))

    assert _made(people, former, counted_by_decision=counted_by_decision) == counted_by_decision
    assert not _made(people, annotator, counted_by_decision=counted_by_decision)


@pytest.mark.parametrize("counted_by_decision", [False, True])
def test_the_adapter_asks_for_the_coordinators_of_her_organisation_at_that_arrival(
    *, counted_by_decision: bool
) -> None:
    person = PersonId(uuid.uuid4())
    people = _People(known=frozenset({person}))

    _made(people, person, counted_by_decision=counted_by_decision)

    assert people.asked == [(_ORGANISATION, Role.COORDINATOR, _ARRIVAL)]


def test_a_person_whom_the_people_file_lacks_is_no_coordinator() -> None:
    stranger = PersonId(uuid.uuid4())
    people = _People(frozenset({stranger}))

    assert not _made(people, stranger)
    assert not people.asked
