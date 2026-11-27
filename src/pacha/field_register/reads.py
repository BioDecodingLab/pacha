"""What each person last read of each object, so that a change refuses a stale version.

A change of a camera, a deployment or a survey fails when someone else changed the object after
the version that the coordinator read (UC-12 E5, CE-5). The operation receives no version, so
the service keeps, while the core runs, the record at which each person last read or changed
each object. A query that shows an object notes its current record here, and a command that
changes it notes the record that it made (the planner's ruling of 18 November 2026 under D-1114).
"""

import dataclasses

from pacha.shared_kernel.identifiers import CameraId, DeploymentId, PersonId, RecordId, SurveyId

type EditedObject = CameraId | DeploymentId | SurveyId
"""The identifier of an object that a coordinator reads and then changes.

Each kind keeps its own type (C7 of D-1066), so a deployment's note never answers for a camera.
"""


@dataclasses.dataclass
class ReadRecords:
    """The record of each object that each person last read or changed.

    The notes live in memory only, so a change made after the core restarts, before the person
    reads the object again, meets no check.
    """

    _seen: dict[tuple[PersonId, EditedObject], RecordId | None] = dataclasses.field(
        default_factory=dict
    )

    def note(self, person: PersonId, edited: EditedObject, record: RecordId | None) -> None:
        """Note the record at which a person read or changed an object.

        Args:
            person: Whoever saw this version; only her own next change compares with it.
            edited: The camera, deployment or survey that she saw.
            record: The version she saw, by the shared record that last wrote the object; None
                for an object that no shared record has written on this computer.
        """
        self._seen[person, edited] = record

    def changed_since(
        self, person: PersonId, edited: EditedObject, current: RecordId | None
    ) -> bool:
        """Tell whether the object changed after the version that the person last read.

        Args:
            person: The coordinator whose change waits to be saved.
            edited: The camera, deployment or survey that her change names.
            current: The version on this computer now, by the shared record that last wrote the
                object.

        Returns:
            True when she read another record of the object; False when she read the current
            one or never read the object, since then she saw no earlier version.
        """
        key = (person, edited)
        return key in self._seen and self._seen[key] != current


@dataclasses.dataclass
class TableRegistrations:
    """The identifiers that each coordinator's last table registration registered (UC-12 V3.2).

    create_cameras returns nothing, so the window asks list_registration_outcomes which rows it
    registered. A camera that the table registered and one that held the identifier before look
    alike in the register, so the service keeps, while the core runs, the identifiers that each
    coordinator's last table registered. After a restart the outcomes read every live holder as
    refused, which only the screen just after the act shows (row QFR2-8 of the design page).
    """

    _last: dict[PersonId, frozenset[str]] = dataclasses.field(default_factory=dict)

    def note(self, coordinator: PersonId, identifiers: frozenset[str]) -> None:
        """Note the identifiers that a coordinator's table registration registered.

        Args:
            coordinator: Whoever registered the table.
            identifiers: The identifiers of the cameras that it created.
        """
        self._last[coordinator] = identifiers

    def registered_by(self, coordinator: PersonId) -> frozenset[str]:
        """Give the identifiers that a coordinator's last table registered.

        Args:
            coordinator: Whoever registered the table.

        Returns:
            Those identifiers; empty before her first table since the core started.
        """
        return self._last.get(coordinator, frozenset())
