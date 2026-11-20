"""The reads of Media's own file that the backup screens' queries need (UC-15).

Each read runs inside ``own.bound()`` and changes nothing. A copy counts only when it matched the
SHA-256 of the import (D-584), its file was not erased (D-956) and its place is not recorded lost
(D-913). Each read takes its media as a subquery, since a place can hold a season and SQLite binds
at most 32,766 values.
"""

import datetime as dt
import uuid
from collections.abc import Iterable, Mapping, Sequence
from typing import cast

import peewee

from pacha.media import domain
from pacha.media.backup_queries import ErasedCopy, PlacedMedium
from pacha.media.tables import (
    BackupPlaceRow,
    BackupRunRow,
    CardMediumRow,
    CardRow,
    MediaRow,
    RowRecordRow,
    VerifiedCopyRow,
)
from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import BackupPlaceId, CardId, DeploymentId


def _instant(text: object) -> dt.datetime | None:
    return None if text is None else dt.datetime.fromisoformat(str(text))


def _counting_copies() -> "peewee.ModelSelect[VerifiedCopyRow]":
    """Select the media that hold a copy that counts as verified on a place not recorded lost."""
    return (
        VerifiedCopyRow.select(VerifiedCopyRow.media)
        .join(BackupPlaceRow, on=BackupPlaceRow.id == VerifiedCopyRow.backup_place)
        .where(VerifiedCopyRow.counts_as_verified & ~BackupPlaceRow.lost)
    )


def find_verified_figures(
    deployments: Sequence[DeploymentId],
) -> dict[tuple[BackupPlaceId, DeploymentId], tuple[int, dt.date]]:
    """Count the verified copies of each deployment on each place not recorded lost.

    Read it inside ``own.bound()``. A copy counts when it passed its last check against the
    SHA-256 of the import (D-584), its place is not lost (D-913) and its file was not erased.

    Args:
        deployments: The deployments to count.

    Returns:
        For each place and deployment with a counting copy, the number of files verified and the
        day of the latest check.
    """
    names = sorted(str(deployment) for deployment in deployments)
    rows = (
        VerifiedCopyRow.select(
            VerifiedCopyRow.backup_place,
            CardMediumRow.deployment,
            peewee.fn.COUNT(VerifiedCopyRow.id).alias("files"),
            peewee.fn.MAX(VerifiedCopyRow.verified_at).alias("latest"),
        )
        .join(BackupPlaceRow, on=BackupPlaceRow.id == VerifiedCopyRow.backup_place)
        .switch(VerifiedCopyRow)
        .join(CardMediumRow, on=CardMediumRow.id == VerifiedCopyRow.media)
        .join(MediaRow, on=MediaRow.id == CardMediumRow.id)
        .where(
            VerifiedCopyRow.counts_as_verified
            & ~BackupPlaceRow.lost
            & (MediaRow.file_state != FileState.ERASED.value)
            & CardMediumRow.deployment.in_(names)
        )
        .group_by(VerifiedCopyRow.backup_place, CardMediumRow.deployment)
        .dicts()
    )
    found: Iterable[Mapping[str, object]] = cast("Iterable[Mapping[str, object]]", rows)
    return {
        (
            BackupPlaceId(uuid.UUID(str(row["backup_place"]))),
            DeploymentId(uuid.UUID(str(row["deployment"]))),
        ): (int(str(row["files"])), dt.datetime.fromisoformat(str(row["latest"])).date())
        for row in found
    }


def find_erased_copies() -> list[ErasedCopy]:
    """Load every copy, on any place, of a file that a coordinator erased.

    Read it inside ``own.bound()``. A drop leaves the copy's row, which then no longer counts
    (MB4), so whether the place still holds the file follows from its last run
    (backup_queries.holds_erased).

    Returns:
        The copies, by place and file name.
    """
    rows = (
        VerifiedCopyRow.select(
            VerifiedCopyRow.backup_place, CardMediumRow.file_name, MediaRow.file_state_since
        )
        .join(MediaRow, on=MediaRow.id == VerifiedCopyRow.media)
        .join(CardMediumRow, on=CardMediumRow.id == MediaRow.id)
        .where(MediaRow.file_state == FileState.ERASED.value)
        .order_by(VerifiedCopyRow.backup_place, CardMediumRow.file_name)
        .dicts()
    )
    found: Iterable[Mapping[str, object]] = cast("Iterable[Mapping[str, object]]", rows)
    return [
        ErasedCopy(
            place=BackupPlaceId(uuid.UUID(str(row["backup_place"]))),
            file_name=str(row["file_name"]),
            erased_at=_instant(row["file_state_since"]),
        )
        for row in found
    ]


def find_placed_media(place: domain.BackupPlace) -> list[PlacedMedium]:
    """Load every file that still exists of the deployments with a counting copy on a place.

    Read it inside ``own.bound()``. Each file says whether the place holds a counting copy of it
    and whether another place not lost does, which decides what the loss of the place undoes
    (UC-15 V6.2; D-913). Each query takes its media as a subquery, since a place can hold a
    season and SQLite binds at most 32,766 values.

    Args:
        place: The place that may be lost.

    Returns:
        The files.
    """
    here = VerifiedCopyRow.select(VerifiedCopyRow.media).where(
        VerifiedCopyRow.counts_as_verified & (VerifiedCopyRow.backup_place == str(place.id))
    )
    elsewhere = _counting_copies().where(VerifiedCopyRow.backup_place != str(place.id))
    touched = CardMediumRow.select(CardMediumRow.deployment).where(CardMediumRow.id.in_(here))
    rows = (
        CardMediumRow.select(
            CardMediumRow.card,
            CardMediumRow.deployment,
            CardMediumRow.id.in_(here).alias("on_place"),
            CardMediumRow.id.in_(elsewhere).alias("held_elsewhere"),
        )
        .join(MediaRow, on=MediaRow.id == CardMediumRow.id)
        .where(
            CardMediumRow.deployment.in_(touched) & (MediaRow.file_state != FileState.ERASED.value)
        )
        .dicts()
    )
    found: Iterable[Mapping[str, object]] = cast("Iterable[Mapping[str, object]]", rows)
    return [
        PlacedMedium(
            card=CardId(uuid.UUID(str(row["card"]))),
            deployment=DeploymentId(uuid.UUID(str(row["deployment"]))),
            on_place=bool(row["on_place"]),
            held_elsewhere=bool(row["held_elsewhere"]),
        )
        for row in found
    ]


def find_media_without_counting_copy(deployment: DeploymentId) -> list[tuple[str, str]]:
    """Load the files of a deployment that no place not lost holds a counting copy of.

    Read it inside ``own.bound()``. An erased file needs no copy, so it never shows (D-956).

    Args:
        deployment: The deployment.

    Returns:
        Each file's name with its card's label, by card and name (UC-15 E8.1).
    """
    rows = (
        CardMediumRow.select(CardMediumRow.file_name, CardRow.label)
        .join(MediaRow, on=MediaRow.id == CardMediumRow.id)
        .switch(CardMediumRow)
        .join(CardRow, on=CardRow.id == CardMediumRow.card)
        .where(
            (CardMediumRow.deployment == str(deployment))
            & (MediaRow.file_state != FileState.ERASED.value)
            & CardMediumRow.id.not_in(_counting_copies())
        )
        .order_by(CardRow.label, CardMediumRow.file_name, CardMediumRow.id)
        .tuples()
    )
    return [
        (str(name), str(label)) for name, label in cast("Iterable[tuple[object, object]]", rows)
    ]


def find_card_labels(cards: Iterable[CardId]) -> dict[CardId, str]:
    """Load the labels of some cards, such as «ST07_R3».

    Read it inside ``own.bound()``.

    Args:
        cards: The cards.

    Returns:
        Each card's label, by card.
    """
    names = sorted({str(card) for card in cards})
    rows = CardRow.select(CardRow.id, CardRow.label).where(CardRow.id.in_(names)).tuples()
    return {
        CardId(uuid.UUID(str(card))): str(label)
        for card, label in cast("Iterable[tuple[object, object]]", rows)
    }


def find_run_times(place: domain.BackupPlace) -> tuple[list[dt.datetime], dt.datetime | None]:
    """Load when each finished run on a place recorded itself, and when its latest copy passed.

    Read it inside ``own.bound()``. A run's row keeps no time, so its record's time dates it
    (MB18). Any copy counts here, even one whose check failed, since it shows that a run wrote.

    Args:
        place: The place.

    Returns:
        The times of the place's finished runs, and the time of its latest copy or None.
    """
    runs = (
        RowRecordRow.select(RowRecordRow.recorded_at)
        .join(BackupRunRow, on=BackupRunRow.id == RowRecordRow.row)
        .where(
            (RowRecordRow.record_type == "BackupRun")
            & ~RowRecordRow.discarded
            & RowRecordRow.recorded_at.is_null(is_null=False)
            & (BackupRunRow.backup_place == str(place.id))
        )
        .tuples()
    )
    latest = (
        VerifiedCopyRow.select(peewee.fn.MAX(VerifiedCopyRow.verified_at))
        .where(VerifiedCopyRow.backup_place == str(place.id))
        .scalar()
    )
    ends = [dt.datetime.fromisoformat(str(at)) for (at,) in cast("Iterable[tuple[object]]", runs)]
    return ends, _instant(latest)


def cards_copied_after(
    place: domain.BackupPlace, since: dt.datetime | None
) -> "peewee.ModelSelect[CardMediumRow]":
    """Select the cards with a counting copy on a place verified after an instant.

    The query runs as a subquery of another read, so a place that holds a season binds no long
    list of identifiers.

    Args:
        place: The place.
        since: The instant, or None for every counting copy on the place.

    Returns:
        The query of the cards' identifiers.
    """
    copied = VerifiedCopyRow.select(VerifiedCopyRow.media).where(
        VerifiedCopyRow.counts_as_verified & (VerifiedCopyRow.backup_place == str(place.id))
    )
    if since is not None:
        copied = copied.where(VerifiedCopyRow.verified_at > to_column(since))
    return CardMediumRow.select(CardMediumRow.card).where(CardMediumRow.id.in_(copied))


def find_cards_backed_up(deployments: Iterable[DeploymentId]) -> frozenset[CardId]:
    """Load the cards of some deployments that count as backed up (D-863, MB5).

    Read it inside ``own.bound()``.

    Args:
        deployments: The deployments.

    Returns:
        Their cards whose files all hold a counting copy, which may now be erased.
    """
    names = sorted(str(deployment) for deployment in deployments)
    rows = (
        CardRow.select(CardRow.id).where(CardRow.deployment.in_(names) & CardRow.backed_up).tuples()
    )
    return frozenset(
        CardId(uuid.UUID(str(card))) for (card,) in cast("Iterable[tuple[object]]", rows)
    )
