"""What the Field register's service keeps in memory of what each person saw or did.

A change of a camera, a deployment or a survey fails when someone else changed the object after
the version that the coordinator read (UC-12 E5, CE-5). ``EditedObject`` names those objects in the
notes of ``pacha.shared_kernel.seen_versions``, where a version is the shared record that last wrote
the object. A query that shows an object notes its current record there, and a command that changes
it notes the record that it made (the planner's ruling of 18 November 2026 under D-1114).
"""

import dataclasses

from pacha.shared_kernel.identifiers import CameraId, DeploymentId, PersonId, SurveyId

type EditedObject = CameraId | DeploymentId | SurveyId
"""The identifier of an object that a coordinator reads and then changes.

Each kind keeps its own type (C7 of D-1066), so a deployment's note never answers for a camera.
"""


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
