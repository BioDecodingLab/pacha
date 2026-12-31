"""The rows that the restore, a lost medium and a freeing read from Media's own file.

Each function reads inside ``own.bound()`` and changes nothing. The restore reads, for each
medium, the places whose copy of it counts; a lost mark reads the medium's rows and the states
of the media of its sequence (UC-14 V5, E13; D-302, D-913). A freeing reads which media of its
deployments a restore could bring back (UC-41).
"""

import uuid
from collections.abc import Collection
from typing import TYPE_CHECKING, cast

import peewee

from pacha.media.restores import RestoreMedium, RestoreRun
from pacha.media.tables import (
    BackupPlaceRow,
    CardMediumRow,
    CardRow,
    MediaRow,
    RestoredFileRow,
    RestoreFailureRow,
    RestoreRunRow,
    SequenceRow,
    VerifiedCopyRow,
)
from pacha.shared_kernel.dtos import MediaSelection, RestoreRequest
from pacha.shared_kernel.enumerations import FileState, FolderKind
from pacha.shared_kernel.identifiers import BackupPlaceId, DeploymentId, MediaId, TaskId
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


def find_selected(selection: MediaSelection) -> list[tuple[CardMediumRow, MediaRow]]:
    """Load the rows of the media that one act names: some media, a card or a deployment.

    Read it inside ``own.bound()``.

    Args:
        selection: The media of the act.

    Returns:
        The two rows of each medium, in the order of their identifiers; an empty list when the
        selection names a medium that no card brought, since the act then changes nothing.
    """
    if selection.media is not None:
        found = [find_medium(medium) for medium in sorted(selection.media, key=str)]
        known = [rows for rows in found if rows is not None]
        return known if len(known) == len(found) else []
    wanted = (
        CardMediumRow.card == str(selection.card)
        if selection.card is not None
        else CardMediumRow.deployment == str(selection.deployment)
    )
    media = CardMediumRow.select().where(wanted).order_by(CardMediumRow.id)
    rows = MediaRow.select().where(
        MediaRow.id.in_(CardMediumRow.select(CardMediumRow.id).where(wanted))
    )
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    by_medium = {row.id: row for row in rows}
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    return [(card_medium, by_medium[card_medium.id]) for card_medium in media]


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


def backed_up_in(deployments: Collection[DeploymentId]) -> frozenset[MediaId]:
    """Name the media of some deployments that have a copy which counts as verified.

    Read it inside ``own.bound()``. It asks counted_places once for them all, so a freeing does
    not ask about each file (QF7 in docs/design/media.md; D-1114).

    Args:
        deployments: The deployments.

    Returns:
        The media of those deployments that a restore could bring back.
    """
    wanted = CardMediumRow.select(CardMediumRow.id).where(
        CardMediumRow.deployment.in_([str(deployment) for deployment in deployments])
    )
    return frozenset(MediaId(uuid.UUID(medium)) for medium in counted_places(wanted))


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
            CardMediumRow.deployment,
            CardRow.label,
            MediaRow.fingerprint,
            MediaRow.size_bytes,
            MediaRow.file_state,
            MediaRow.file_state_reason,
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
            deployment=DeploymentId(uuid.UUID(str(row["deployment"]))),
            card=str(row["label"]),
            file_state_reason=None
            if row["file_state_reason"] is None
            else str(row["file_state_reason"]),
        )
        for row in found
    ]


def _fingerprint_or_none(value: object) -> Fingerprint | None:
    return None if value is None else Fingerprint(str(value))


def _named(request: RestoreRequest) -> peewee.Expression:
    """Select the runs of a request, which match it on the place and the deployment it names.

    A request that names no place or no deployment matches only the runs that named none, so a
    run for one deployment never answers the request for everything (UC-14 V5.1, UC-15 V5.1).
    """
    return _equal(RestoreRunRow.backup_place, request.backup) & _equal(
        RestoreRunRow.deployment, request.deployment
    )


def _equal(
    column: peewee.TextField, value: BackupPlaceId | DeploymentId | None
) -> peewee.Expression:
    """Select the rows whose column holds the identifier, or holds none when the value is None."""
    return column.is_null() if value is None else column == str(value)


def start_restore_run(task: TaskId, request: RestoreRequest, *, part_opened: bool) -> None:
    """Note a restore run that starts, and drop what the earlier run of its request restored.

    Write it inside ``own.transaction()``. The result of a request shows its latest run only,
    so a second run replaces the first one's account. A retry lists only the files it restored
    itself, since the cloud store already holds the others (UC-15 E3.2; RQ4 in
    docs/design/media.md).

    Args:
        task: The task of the list of background work that runs the restore.
        request: The request that the run serves.
        part_opened: Whether the run starts with the coordinators' part open: she gave a password
            and the run has no file to read from that part. Each file read from it opens it later.
    """
    earlier = RestoreRunRow.select(RestoreRunRow.task).where(_named(request))
    peewee.ModelDelete(RestoredFileRow).where(RestoredFileRow.task.in_(earlier)).execute()
    peewee.ModelDelete(RestoreFailureRow).where(RestoreFailureRow.task.in_(earlier)).execute()
    peewee.ModelDelete(RestoreRunRow).where(_named(request)).execute()
    # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
    RestoreRunRow.insert(
        task=str(task),
        backup_place=None if request.backup is None else str(request.backup),
        deployment=None if request.deployment is None else str(request.deployment),
        coordinators_part_opened=part_opened,
    ).execute()


def note_restored(task: TaskId, medium: MediaId, folder: FolderKind, *, opened_part: bool) -> None:
    """Note that a restore run restored a medium's file and verified it.

    Write it inside ``own.transaction()``.

    Args:
        task: The task that runs the restore.
        medium: The medium whose file returned.
        folder: The folder of the cloud store that the file returned to.
        opened_part: Whether the run read the file from the coordinators' part of the backup,
            which shows that the password opened that part (UC-15 E6.3).
    """
    # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
    RestoredFileRow.insert(
        task=str(task), media=str(medium), folder=folder.value
    ).on_conflict_replace().execute()
    if opened_part:
        # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
        RestoreRunRow.update(coordinators_part_opened=True).where(
            RestoreRunRow.task == str(task)
        ).execute()


def note_failed(task: TaskId, medium: MediaId) -> None:
    """Note that a restore run failed to restore a medium's file.

    Write it inside ``own.transaction()``. A healthy photo takes no new state when its restore
    fails, so only this note shows that the run failed it (UC-15 V5.4, B1; RQ6 in
    docs/design/media.md).

    Args:
        task: The task that runs the restore.
        medium: The medium whose file failed its check or that no password or place gave.
    """
    # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
    RestoreFailureRow.insert(task=str(task), media=str(medium)).on_conflict_replace().execute()


def find_restore_run(request: RestoreRequest) -> RestoreRun | None:
    """Load what the latest run of a request restored.

    Read it inside ``own.bound()``.

    Args:
        request: The request whose result is read.

    Returns:
        The run, or None when no run served the request, so its result lists nothing restored.
    """
    run = RestoreRunRow.get_or_none(_named(request))
    if run is None:
        return None
    files = RestoredFileRow.select().where(RestoredFileRow.task == run.task)
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    restored = {MediaId(uuid.UUID(file.media)): FolderKind(file.folder) for file in files}
    failures = RestoreFailureRow.select().where(RestoreFailureRow.task == run.task)
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    failed = frozenset(MediaId(uuid.UUID(failure.media)) for failure in failures)
    return RestoreRun(
        restored=restored,
        failed=failed,
        coordinators_part_opened=bool(run.coordinators_part_opened),
    )


def find_sequence_withdrawn(sequence: str) -> bool:
    """Tell whether a sequence left annotation, so a lost medium leaves it withdrawn (D-302).

    Read it inside ``own.bound()``.

    Args:
        sequence: The sequence's identifier.

    Returns:
        The sequence's withdrawn flag; False for a sequence that no row holds.
    """
    row = SequenceRow.get_or_none(SequenceRow.id == sequence)
    return row is not None and bool(row.withdrawn)
