"""A fake of the reader that tells whether a coordinator made a record (D-190)."""

from dataclasses import dataclass, field

from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ArrivalKey


@dataclass
class FakeCoordinators:
    """Fakes the people view's coordinators, whatever the arrival of a record.

    Attributes:
        coordinators: The people who are coordinators at every arrival.
        former: The people whose coordinator role ended before every arrival, so that a record of
            theirs counts only once a decision counts it (CE-7).
    """

    coordinators: set[PersonId] = field(default_factory=set)
    former: set[PersonId] = field(default_factory=set)

    def made(self, record: Record, arrival: ArrivalKey) -> bool:
        """Tell whether one of the test's coordinators made the record.

        Args:
            record: The record.
            arrival: The record's arrival key, which the fake does not read.

        Returns:
            True for a coordinator's record, and for a former one's that a decision counts. A
            person that the test did not give is no coordinator.
        """
        del arrival
        held = self.coordinators | (self.former if record.counted_by_decision else set())
        return record.author in held
