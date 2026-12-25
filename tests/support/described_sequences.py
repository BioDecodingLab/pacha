"""What Media tells Annotation about a sequence, for the scenes that find or show one."""

import datetime as dt
import uuid

from pacha.annotation.consulting import MediumDescription, SequenceDescription
from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.identifiers import (
    CameraId,
    CardId,
    DeploymentId,
    MediaId,
    PersonId,
    SequenceId,
    StationId,
)


def described(
    sequence: SequenceId,
    code: str,
    seen: dt.datetime,
    *,
    station: StationId | None = None,
    deployment: DeploymentId | None = None,
) -> SequenceDescription:
    """Describe a sequence of one available photo, taken by day.

    Args:
        sequence: The sequence.
        code: Its code on the screens.
        seen: When the photo was taken and imported.
        station: Its station; an invented one when None.
        deployment: Its deployment; an invented one when None.

    Returns:
        The description.
    """
    return SequenceDescription(
        sequence=sequence,
        code=code,
        station=station or StationId(uuid.uuid4()),
        camera=CameraId(uuid.uuid4()),
        deployment=deployment or DeploymentId(uuid.uuid4()),
        card=CardId(uuid.uuid4()),
        captured_at=seen,
        media=(MediumDescription(MediaId(uuid.uuid4()), FileState.AVAILABLE, is_night=False),),
        confidence=None,
        imported_at=seen,
        imported_by=PersonId(uuid.uuid4()),
    )
