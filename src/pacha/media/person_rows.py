"""The reads of Media's own file for what a person keeps and has not sent (UC-36 V9, V10).

Each read runs inside ``own.bound()`` and changes nothing. A copy counts only when it matched
the SHA-256 of the import (D-584), its file was not erased (D-956) and its place is not
recorded lost (D-913), as in ``backup_rows.py``.
"""

import uuid
from collections.abc import Iterable
from typing import TYPE_CHECKING, cast

from pacha.media.tables import (
    BackupPlaceRow,
    CardMediumRow,
    CardRow,
    MediaRow,
    VerifiedCopyRow,
)
from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.identifiers import BackupPlaceId, DeploymentId, MediaId, PersonId

if TYPE_CHECKING:
    from collections.abc import Mapping

_NEVER_IN_THE_CLOUD = (FileState.LOST.value, FileState.ERASED.value)
"""The states of a medium whose file the cloud store will never hold, so it is never unsent."""


def find_deployments_held(
    places: Iterable[BackupPlaceId],
) -> dict[BackupPlaceId, set[DeploymentId]]:
    """Find, for each place, the deployments whose media have a copy that counts on it.

    Read it inside ``own.bound()``.

    Args:
        places: The places to read.

    Returns:
        The deployments of each place that holds any; a place without any is absent.
    """
    wanted = [str(place) for place in places]
    rows = (
        VerifiedCopyRow.select(VerifiedCopyRow.backup_place, CardMediumRow.deployment)
        .join(CardMediumRow, on=CardMediumRow.id == VerifiedCopyRow.media)
        .join(MediaRow, on=MediaRow.id == VerifiedCopyRow.media)
        .join(BackupPlaceRow, on=BackupPlaceRow.id == VerifiedCopyRow.backup_place)
        .where(
            VerifiedCopyRow.counts_as_verified
            & ~BackupPlaceRow.lost
            & (MediaRow.file_state != FileState.ERASED.value)
            & VerifiedCopyRow.backup_place.in_(wanted)
        )
        .distinct()
        .dicts()
    )
    held: dict[BackupPlaceId, set[DeploymentId]] = {}
    # Peewee's stubs type a query of dictionaries as a query of rows, so the cast says what
    # .dicts() gives.
    for row in cast("Iterable[Mapping[str, object]]", rows):
        place = BackupPlaceId(uuid.UUID(str(row["backup_place"])))
        held.setdefault(place, set()).add(DeploymentId(uuid.UUID(str(row["deployment"]))))
    return held


def find_media_imported_by(person: PersonId) -> list[tuple[MediaId, str]]:
    """Find the media that a person imported and whose file the cloud store may still lack.

    Read it inside ``own.bound()``. A lost or erased medium has no file to send.

    Args:
        person: The person who imported the media.

    Returns:
        Each medium with the label of its card, in the order of the labels and the identifiers.
    """
    rows = (
        MediaRow.select(MediaRow.id, CardRow.label)
        .join(CardMediumRow, on=CardMediumRow.id == MediaRow.id)
        .join(CardRow, on=CardRow.id == CardMediumRow.card)
        .where(
            (MediaRow.imported_by == str(person)) & ~MediaRow.file_state.in_(_NEVER_IN_THE_CLOUD)
        )
        .order_by(CardRow.label, MediaRow.id)
        .dicts()
    )
    found = cast("Iterable[Mapping[str, object]]", rows)
    return [(MediaId(uuid.UUID(str(row["id"]))), str(row["label"])) for row in found]
