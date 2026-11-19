"""What each person last read of each object, so that a change refuses a stale version.

A change of a camera, a deployment or a survey fails when someone else changed the object after
the version that the coordinator read (UC-12 E5, CE-5). The operation receives no version, so
the service keeps, while the core runs, the record at which each person last read or changed
each object. A query that shows an object notes its current record here, and a command that
changes it notes the record that it made (the planner's ruling of 18 November 2026 under D-1114).
"""

import dataclasses
import uuid

from pacha.shared_kernel.identifiers import PersonId, RecordId


@dataclasses.dataclass
class ReadRecords:
    """The record of each object that each person last read or changed.

    The notes live in memory only, so a change made after the core restarts, before the person
    reads the object again, meets no check.
    """

    _seen: dict[tuple[PersonId, uuid.UUID], RecordId | None] = dataclasses.field(
        default_factory=dict
    )

    def note(self, person: PersonId, thing: uuid.UUID, record: RecordId | None) -> None:
        """Note the record at which a person read or changed an object.

        Args:
            person: The person.
            thing: The object's identifier, such as a CameraId.
            record: The object's current record, or None when no shared record wrote it.
        """
        self._seen[person, thing] = record

    def changed_since(self, person: PersonId, thing: uuid.UUID, current: RecordId | None) -> bool:
        """Tell whether the object changed after the version that the person last read.

        Args:
            person: The person who makes a change.
            thing: The object's identifier.
            current: The object's current record.

        Returns:
            True when the person read another record of the object; False when she read the
            current one or never read the object, since then she saw no earlier version.
        """
        key = (person, thing)
        return key in self._seen and self._seen[key] != current
