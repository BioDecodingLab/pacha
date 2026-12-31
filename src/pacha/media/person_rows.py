"""The reads of Media's own file for what a person keeps and has not sent (UC-36 V9, V10).

Each read runs inside ``own.bound()`` and changes nothing.
"""

import uuid
from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING, cast

from pacha.media.restore_queries import ImportedMedium
from pacha.media.tables import CardMediumRow, CardRow, MediaRow
from pacha.shared_kernel.backup_holdings import DEPLOYMENTS_HELD, deployments_by_place
from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.files import OwnRows
from pacha.shared_kernel.identifiers import BackupPlaceId, DeploymentId, MediaId, PersonId
from pacha.shared_kernel.views import identifier_list

if TYPE_CHECKING:
    from collections.abc import Callable

    from pacha.shared_kernel.files import ColumnValue

_NEVER_IN_THE_CLOUD = (FileState.LOST.value, FileState.ERASED.value)
"""The states of a medium whose file the cloud store will never hold, so it is never unsent."""


def find_deployments_held(
    own: OwnRows, places: Iterable[BackupPlaceId]
) -> Mapping[BackupPlaceId, frozenset[DeploymentId]]:
    """Find, for each place, the deployments whose media have a copy that counts on it.

    Read it inside ``own.bound()``. The kernel holds the rule, because ``BackupView`` lists what a
    place holds by the same one (C14 of D-1066).

    Args:
        own: The module's own file.
        places: The places to read.

    Returns:
        The deployments of each place that holds any; a place without any is absent.
    """
    # Peewee's stubs leave execute_sql untyped, so the cast names what it returns.
    run = cast(
        "Callable[[str, tuple[ColumnValue, ...]], Iterable[tuple[ColumnValue, ...]]]",
        own.database.execute_sql,
    )
    return deployments_by_place(
        run(DEPLOYMENTS_HELD, (FileState.ERASED.value, identifier_list(places)))
    )


def find_media_imported_by(person: PersonId) -> list[ImportedMedium]:
    """Find the media that a person imported and whose file the cloud store may still lack.

    Read it inside ``own.bound()``. A lost or erased medium has no file to send.

    Args:
        person: The person who imported the media.

    Returns:
        Each medium with the label of its card and its state, in the order of the labels and the
        identifiers.
    """
    rows = (
        MediaRow.select(MediaRow.id, CardRow.label, MediaRow.file_state)
        .join(CardMediumRow, on=CardMediumRow.id == MediaRow.id)
        .join(CardRow, on=CardRow.id == CardMediumRow.card)
        .where(
            (MediaRow.imported_by == str(person)) & ~MediaRow.file_state.in_(_NEVER_IN_THE_CLOUD)
        )
        .order_by(CardRow.label, MediaRow.id)
        .dicts()
    )
    found = cast("Iterable[Mapping[str, object]]", rows)
    return [
        ImportedMedium(
            id=MediaId(uuid.UUID(str(row["id"]))),
            card=str(row["label"]),
            file_state=FileState(str(row["file_state"])),
        )
        for row in found
    ]
