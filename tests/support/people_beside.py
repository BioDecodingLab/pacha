"""The people of Synchronisation and membership beside an Annotation world.

Annotation reads its people through the read-only view of Synchronisation and membership (D-1057),
and its tests fake that view (tests/support/fake_people.py). A step that changes a person through
``update_person`` needs the real module, so this helper keeps the two worlds side by side: the
person is admitted and changed on the real computer, and the fake view then says what the view of
that computer's file would say after the change.
"""

from dataclasses import dataclass
from typing import Self

from pacha.shared_kernel.dtos import PersonChanges, PersonData
from pacha.shared_kernel.enumerations import PersonStatus, Role
from pacha.shared_kernel.identifiers import PersonId
from tests.support.annotation import PartitionWorld
from tests.support.founding import FoundingWorld
from tests.support.people import add_person, no_changes


@dataclass
class PeopleBeside:
    """A founded computer of Synchronisation and membership beside an Annotation world.

    Attributes:
        sync: The founded computer, whose founder acts as the coordinator.
        world: The Annotation world, whose fake people view follows the computer's people.
        coordinator: The founder of the organisation.
    """

    sync: FoundingWorld
    world: PartitionWorld
    coordinator: PersonId

    @classmethod
    def over(cls, sync: FoundingWorld, world: PartitionWorld, coordinator: PersonId) -> Self:
        """Join a founded computer to an Annotation world and give the coordinator her roles.

        Args:
            sync: The founded computer.
            world: The Annotation world.
            coordinator: The founder, who holds the coordinator role.

        Returns:
            The pair of worlds.
        """
        world.people.give(coordinator, Role.COORDINATOR)
        return cls(sync, world, coordinator)

    def admit(self, name: str, *roles: Role) -> PersonId:
        """Record a person on the computer, as the coordinator does, and show her to Annotation.

        Args:
            name: Her full name, which also gives her address.
            *roles: The roles that the coordinator grants her.

        Returns:
            The new person.
        """
        data = PersonData(
            full_name=name,
            contact=f"{name.lower().replace(' ', '.')}@correo.example",
            roles=frozenset(roles),
            specialty=frozenset(),
        )
        person = add_person(self.sync, self.coordinator, data)
        self.world.people.give(person, *roles)
        self.world.people.names[person] = name
        return person

    def change(self, person: PersonId, **changes: object) -> None:
        """Change a person through ``update_person`` and let Annotation's view follow the result.

        Args:
            person: The person to change.
            **changes: The fields of ``PersonChanges`` that differ from no change, such as
                ``status``.
        """
        update = PersonChanges.model_validate({**no_changes(), **changes})
        self.sync.service.update_person(self.coordinator, person, update)
        held = self.sync.service.get_person(self.coordinator, person)
        self.world.people.give(person, *(each.role for each in held.roles), status=held.status)

    def set_inactive(self, person: PersonId) -> None:
        """Set a person inactive through ``update_person``, which withdraws her work (D-769).

        Args:
            person: The person.
        """
        self.change(person, status=PersonStatus.INACTIVE)
