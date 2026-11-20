"""The rows that the restore and a lost medium read from Media's own file (UC-14 V5, E13).

Each function reads inside ``own.bound()`` and changes nothing. The restore reads, for each
medium, the places whose copy of it counts; a lost mark reads the medium's rows and the states
of the media of its sequence (D-302, D-913).
"""

import uuid
from typing import TYPE_CHECKING, cast

import peewee

from pacha.media.restores import RestoreMedium
from pacha.media.tables import BackupPlaceRow, CardMediumRow, CardRow, MediaRow, VerifiedCopyRow
from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.identifiers import BackupPlaceId, DeploymentId, MediaId
from pacha.shared_kernel.values import Fingerprint

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping


def find_medium(medium: MediaId) -> tuple[CardMediumRow, MediaRow] | None:
    """Load a medium's two rows.

    Read it inside ``own.bound()``.

    Args:
        medium: The medium.

    Returns:
        Its rows of the tables «card_medium» and «media», or None when no record made it.
    """
    card_medium = CardMediumRow.get_or_none(CardMediumRow.id == str(medium))
    row = MediaRow.get_or_none(MediaRow.id == str(medium))
    return None if card_medium is None or row is None else (card_medium, row)


def sequence_file_states(sequence: str) -> list[FileState]:
    """Give the state of each medium of a sequence.

    Read it inside ``own.bound()``.

    Args:
        sequence: The sequence's identifier.

    Returns:
        One state per medium, in the order of the media's identifiers.
    """
    rows = (
        MediaRow.select(MediaRow.file_state)
        .join(CardMediumRow, on=CardMediumRow.id == MediaRow.id)
        .where(CardMediumRow.sequence == sequence)
        .order_by(MediaRow.id)
    )
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    return [FileState(row.file_state) for row in rows]


def held_anywhere(medium: MediaId) -> bool:
    """Tell whether a place not lost holds a copy of a medium that counts as verified.

    Args:
        medium: The medium.

    Returns:
        True when a restore could bring the medium's file back (P3 of mark_medium_lost).
    """
    wanted = CardMediumRow.select(CardMediumRow.id).where(CardMediumRow.id == str(medium))
    return bool(counted_places(wanted))


def counted_places(media: peewee.SelectQuery) -> dict[str, tuple[BackupPlaceId, ...]]:
    """Give, for each medium, the places not lost whose copy of it counts as verified, by name.

    Read it inside ``own.bound()``. A lost place's copies stop counting (D-913), as do copies
    that failed a check again or that a run dropped (MB4 in docs/design/media.md).

    Args:
        media: A query that selects the identifiers of the media.

    Returns:
        The places of each medium that has any, by the medium's identifier.
    """
    rows = (
        VerifiedCopyRow.select(VerifiedCopyRow.media, VerifiedCopyRow.backup_place)
        .join(BackupPlaceRow, on=BackupPlaceRow.id == VerifiedCopyRow.backup_place)
        .where(
            VerifiedCopyRow.counts_as_verified
            & ~BackupPlaceRow.lost
            & VerifiedCopyRow.media.in_(media)
        )
        .order_by(BackupPlaceRow.name, BackupPlaceRow.id)
    )
    places: dict[str, list[BackupPlaceId]] = {}
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    for row in rows:
        places.setdefault(str(row.media), []).append(BackupPlaceId(uuid.UUID(row.backup_place)))
    return {medium: tuple(found) for medium, found in places.items()}


def find_restore_media(deployment: DeploymentId | None) -> list[RestoreMedium]:
    """Load the media that a restore may bring back, each with the places that hold it.

    Read it inside ``own.bound()``. The media come in the order of their cards and file names,
    so a restore that stops leaves whole cards behind it, as a backup run does (UC-15 E3.2).

    Args:
        deployment: The deployment to restore, or None for every medium (UC-15 V5.1).

    Returns:
        Each medium of the request.
    """
    wanted = CardMediumRow.select(CardMediumRow.id)
    if deployment is not None:
        wanted = wanted.where(CardMediumRow.deployment == str(deployment))
    places = counted_places(wanted)
    rows = (
        CardMediumRow.select(
            CardMediumRow.id,
            CardMediumRow.carries_gps,
            CardMediumRow.shared_copy_fingerprint,
            CardMediumRow.file_name,
            MediaRow.fingerprint,
            MediaRow.size_bytes,
            MediaRow.file_state,
        )
        .join(MediaRow, on=MediaRow.id == CardMediumRow.id)
        .switch(CardMediumRow)
        .join(CardRow, on=CardRow.id == CardMediumRow.card)
        .where(CardMediumRow.id.in_(wanted))
        .order_by(CardRow.label, CardMediumRow.file_name, CardMediumRow.id)
        .dicts()
    )
    # Peewee's stubs type a query of dictionaries as a query of rows, so the cast says what
    # .dicts() gives.
    found = cast("Iterable[Mapping[str, object]]", rows)
    return [
        RestoreMedium(
            id=MediaId(uuid.UUID(str(row["id"]))),
            fingerprint=Fingerprint(str(row["fingerprint"])),
            size_bytes=int(str(row["size_bytes"])),
            file_state=FileState(str(row["file_state"])),
            carries_gps=bool(row["carries_gps"]),
            shared_copy_fingerprint=_fingerprint_or_none(row["shared_copy_fingerprint"]),
            file_name=str(row["file_name"]),
            places=places.get(str(row["id"]), ()),
        )
        for row in found
    ]


def _fingerprint_or_none(value: object) -> Fingerprint | None:
    return None if value is None else Fingerprint(str(value))
