"""The media of an export's scope that this computer's files do not hold (UC-11 E5.1).

The export's screen asks Media which files a package with its files would lack, so the
coordinator can say that only their references go in. Media's own rows say which media belong to
the deployments of the scope, and the local store says which files lie on this computer. The
module reads rows inside ``own.bound()`` and changes nothing.
"""

import datetime as dt
from collections.abc import Mapping
from uuid import UUID

from pacha.media.tables import CardMediumRow, MediaRow
from pacha.shared_kernel.dtos import Period
from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.identifiers import DeploymentId, MediaId
from pacha.shared_kernel.periods import period_window


def find_media_in(
    offsets: Mapping[DeploymentId, dt.timedelta], days: Period | None
) -> list[MediaId]:
    """Find the media of some deployments that a package may name, in the period when one is set.

    A medium in «Papelera» or erased goes into no package, so it is not missed (D-956, D-968). The
    period cuts each deployment at the midnights of its own clock (D-764).

    Read it inside ``own.bound()``.

    Args:
        offsets: The deployments of the scope, each with the offset from UTC of its clock.
        days: The export's period, or None for no period.

    Returns:
        The media in the order of their moments, and of their identifiers for the same moment.
    """
    rows = (
        CardMediumRow.select(CardMediumRow.id, CardMediumRow.deployment, CardMediumRow.timestamp)
        .join(MediaRow, on=MediaRow.id == CardMediumRow.id)
        .where(
            CardMediumRow.deployment.in_([str(deployment) for deployment in offsets])
            & MediaRow.file_state.not_in(
                [FileState.IN_THE_RECYCLE_BIN.value, FileState.ERASED.value]
            )
        )
    )
    found: list[tuple[dt.datetime, str]] = []
    for row in rows:
        taken = dt.datetime.fromisoformat(str(row.timestamp))
        if days is not None:
            first, last = period_window(days, offsets[DeploymentId(UUID(str(row.deployment)))])
            if not first <= taken <= last:
                continue
        found.append((taken, str(row.id)))
    return [MediaId(UUID(medium)) for _, medium in sorted(found)]
