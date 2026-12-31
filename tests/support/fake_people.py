"""Fakes the people view for the tests of Annotation (UC-07, UC-01).

The fake answers what the module asks of Synchronisation and membership through its read-only
view (D-1038):

- the status and the roles of a person, her organisation and her key;
- the people of an organisation who held a role when a record arrived;
- the active people, with their specialties, the end of their access and their time limits.
"""

import datetime as dt
import uuid
from dataclasses import dataclass, field

from pacha.shared_kernel.enumerations import PersonStatus, Role
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import (
    ComputerKeyId,
    OrganisationId,
    PersonId,
    TaxonomicGroupId,
)
from pacha.shared_kernel.values import ActivePerson, ArrivalKey, PersonReading, RoleHolder


@dataclass
class FakePeople:  # pylint: disable=too-many-instance-attributes  # One table for each read of the view.
    """Fakes the people view: the status and the roles of each person the test names.

    Attributes:
        readings: The reading of each person; a person the test did not give is unknown.
        organisation: The organisation of every person the test gives.
        keys: The person of each computer's key; a key the test did not give has none yet.
        names: The display name of each person whom the test named.
        specialties: The taxonomic groups of each person's specialties.
        access_ends: The last day of each specialist's access.
        time_limits: The days that each specialist has for a review batch.
        lost_access: The people whose specialist grant ended.
        removals: The arrival of the record that removed a role from a person, by both.
    """

    readings: dict[PersonId, PersonReading] = field(default_factory=dict)
    organisation: OrganisationId = field(default_factory=lambda: OrganisationId(uuid.uuid4()))
    keys: dict[ComputerKeyId, PersonId] = field(default_factory=dict)
    names: dict[PersonId, str] = field(default_factory=dict)
    specialties: dict[PersonId, frozenset[TaxonomicGroupId]] = field(default_factory=dict)
    access_ends: dict[PersonId, dt.date] = field(default_factory=dict)
    time_limits: dict[PersonId, dt.timedelta] = field(default_factory=dict)
    lost_access: set[PersonId] = field(default_factory=set)
    removals: dict[tuple[PersonId, Role], ArrivalKey] = field(default_factory=dict)

    def give(
        self, person: PersonId, *roles: Role, status: PersonStatus = PersonStatus.ACTIVE
    ) -> PersonId:
        """Make a person exist with the roles she holds now.

        Args:
            person: The person.
            *roles: Her roles in force.
            status: Whether she is active.

        Returns:
            The person, for a test that chains the call.
        """
        self.readings[person] = PersonReading(status=status, roles_in_force=frozenset(roles))
        return person

    def display_name_of(self, person: PersonId) -> str:
        """Give the name that the test gave the person, or her identifier when it gave none.

        Args:
            person: The person.

        Returns:
            Her display name.

        Raises:
            UnknownIdentifierError: When the test did not give the person, as the real view
                refuses an identifier that Synchronisation's file lacks.
        """
        self.get_person(person)
        return self.names.get(person, str(person))

    def get_person(self, person: PersonId) -> PersonReading:
        """Give the reading of a person.

        Args:
            person: The person.

        Returns:
            Her reading.

        Raises:
            UnknownIdentifierError: When the test did not give the person, as the real view
                refuses an identifier that Synchronisation's file lacks.
        """
        if person not in self.readings:
            message = f"no person {person} exists"
            raise UnknownIdentifierError(message)
        return self.readings[person]

    def roles_in_force(self, person: PersonId) -> set[Role]:
        """Give the roles that the test gave a person, as the enforcement point reads them.

        Args:
            person: The person.

        Returns:
            Her roles in force.
        """
        return set(self.get_person(person).roles_in_force)

    def organisation_of(self, person: PersonId) -> OrganisationId:
        """Give the organisation of a person the test gave.

        Args:
            person: The person.

        Returns:
            The one organisation of this world.
        """
        self.get_person(person)  # A person the test did not give fails, as the view would.
        return self.organisation

    def organisation_on_record(self, person: PersonId) -> OrganisationId | None:
        """Give the organisation of a person, or None for one whom the test did not give.

        Args:
            person: The person.

        Returns:
            The one organisation of this world, or None.
        """
        return self.organisation if person in self.readings else None

    def with_role_on_arrival(
        self, organisation: OrganisationId, role: Role, arrival: ArrivalKey
    ) -> frozenset[PersonId]:
        """Give the people of this world's organisation who held the role at an arrival.

        A role in ``removals`` counts from the start until the arrival kept there, whatever the
        person holds now, and any other role counts at every arrival while she holds it.
        """
        given = self.readings.items() if organisation == self.organisation else ()
        return frozenset(
            person
            for person, reading in given
            if (
                arrival < self.removals[person, role]
                if (person, role) in self.removals
                else role in reading.roles_in_force
            )
        )

    def with_role_on_arrival_or_before(
        self, organisation: OrganisationId, role: Role, arrival: ArrivalKey
    ) -> frozenset[PersonId]:
        """Give the people of this world's organisation who held the role by an arrival.

        Every role of the world counts from the start, so a role in ``removals`` counts too.
        """
        del arrival
        given = self.readings.items() if organisation == self.organisation else ()
        return frozenset(
            person
            for person, reading in given
            if role in reading.roles_in_force or (person, role) in self.removals
        )

    def person_of(self, key: ComputerKeyId) -> PersonId | None:
        """Give the person whom the test gave the key, or None for a key it did not give.

        Args:
            key: The computer's key.

        Returns:
            The person, or None.
        """
        return self.keys.get(key)

    def active_holders(self, roles: frozenset[Role]) -> list[RoleHolder]:
        """Give the active people the test gave, one entry for each of their roles asked.

        Args:
            roles: The roles that make a person a candidate.

        Returns:
            The holders in the order of their display names, then identifiers.
        """
        holders = [
            RoleHolder(person=person, display_name=self.names.get(person, ""), role=role)
            for person, reading in self.readings.items()
            if reading.status is PersonStatus.ACTIVE
            for role in reading.roles_in_force & roles
        ]
        return sorted(
            holders, key=lambda each: (each.display_name, str(each.person), each.role.value)
        )

    def get_active_people(self) -> list[ActivePerson]:
        """Give each active person the test gave, in the order of her identifier.

        Returns:
            The active people with the specialties, access end and time limit the test set.
        """
        return [
            ActivePerson(
                person=person,
                roles_in_force=reading.roles_in_force,
                specialties=self.specialties.get(person, frozenset()),
                access_end=self.access_ends.get(person),
                time_limit=self.time_limits.get(person),
            )
            for person, reading in sorted(self.readings.items(), key=lambda item: str(item[0]))
            if reading.status is PersonStatus.ACTIVE
        ]

    def has_lost_specialist_access(self, person: PersonId) -> bool:
        """Tell whether the test gave the person a specialist grant that ended.

        Args:
            person: The person.

        Returns:
            True when the test listed her in ``lost_access``.
        """
        return person in self.lost_access
