"""A fake of the people view's coordinators, for the lift of the mark not public (UC-11 V5)."""

from dataclasses import dataclass, field

from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.values import ArrivalKey


@dataclass
class FakeCoordinators:
    """Fakes the people view's coordinators: who held the role when each record arrived.

    Attributes:
        coordinators: The people who are coordinators at every arrival; a world holds no one
            else, so a person that the test did not give is no coordinator.
    """

    coordinators: set[PersonId] = field(default_factory=set)

    def held_by(self, person: PersonId, arrival: ArrivalKey) -> bool:
        """Tell whether the test gave the person the coordinator role.

        Args:
            person: The author of the record.
            arrival: The record's arrival key, which the fake does not read.

        Returns:
            True when the test named her among the coordinators.
        """
        del arrival
        return person in self.coordinators
