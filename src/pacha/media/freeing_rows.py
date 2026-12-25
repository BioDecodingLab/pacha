"""The notes that a freeing of space keeps in Media's own file, and the result they give (UC-41).

The progress of a freeing is a record kept in the core, so that PACHA shows it again after the
computer went off (UC-41 E6.1; CE-2, D-577). Only Media knows which files a freeing removed, so
each run notes its files here, one row each. The notes stay on this computer: freeing space
writes no record, since the cloud store keeps every file (UC-41 post; TC-1, D-225, D-370).
Writes run inside ``own.transaction()`` and reads inside ``own.bound()``.
"""

import dataclasses
import enum
import uuid
from collections.abc import Callable, Collection, Sequence
from typing import Final, NewType, cast

import peewee

from pacha.media.tables import CardMediumRow, FreeingFileRow, FreeingRunRow, MediaRow
from pacha.shared_kernel.dtos import FreeSpaceResult, KeptFile
from pacha.shared_kernel.enumerations import FreeSpaceInterruption, KeptReason
from pacha.shared_kernel.identifiers import DeploymentId, MediaId, TaskId

FreeingRunId = NewType("FreeingRunId", uuid.UUID)
"""The identifier of one run of free_space, which no other module reads."""

_CHUNK: Final = 500
"""How many rows one statement writes, under SQLite's cap on the parameters of one statement."""

type HeldAmong = Callable[[Collection[MediaId]], frozenset[MediaId]]
"""Names which of some media lie on this computer, as MediaStore.held_among does.

A freeing asks about many files in one call, since one call for each of the 16,412 files of UC-41
kept the coordinator waiting (QF7 in docs/design/media.md; D-1114).
"""


class FreedOutcome(enum.StrEnum):
    """What became of one file that a freeing took in hand."""

    WAITING = "Waiting"
    REMOVED = "Removed"
    KEPT = "Kept"


@dataclasses.dataclass(frozen=True)
class _NotedFile:
    """One file of a run as the notes keep it, with the facts the result needs."""

    medium: MediaId
    outcome: FreedOutcome
    reason: str | None
    name: str
    size: int


def begin(task: TaskId, files: Sequence[MediaId]) -> FreeingRunId:
    """Note a run that starts, with each file it will take in hand, none removed yet.

    The result shows the latest run only, so a new freeing shows what it did itself (UC-41
    main.4). Write it inside ``own.transaction()``.

    Args:
        task: The task of the list of background work that shows the run.
        files: The media whose local files the run frees, in the order it takes them.

    Returns:
        The run's identifier.
    """
    run = FreeingRunId(uuid.uuid4())
    # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
    FreeingRunRow.insert(id=str(run), task=str(task), ended=False, interrupted_by=None).execute()
    _insert_waiting(run, files)
    return run


def _insert_waiting(run: FreeingRunId, files: Sequence[MediaId]) -> None:
    """Note each file as waiting with no reason, whatever the run noted for it before."""
    for start in range(0, len(files), _CHUNK):
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
        FreeingFileRow.insert_many(
            [
                {
                    "run": str(run),
                    "media": str(medium),
                    "outcome": FreedOutcome.WAITING.value,
                    "reason": None,
                }
                for medium in files[start : start + _CHUNK]
            ]
        ).on_conflict_replace().execute()


def find_cut_runs(
    deployments: set[DeploymentId], held_among: HeldAmong
) -> list[tuple[FreeingRunId, TaskId]]:
    """Give the cut runs that a call for these deployments can take up, the latest first.

    Only a computer that went off leaves a run that never ended. A call can take such a run up
    when it names a deployment of the run, so a freeing of other deployments leaves the run alone.
    The call must also name each deployment whose files of the run still lie here. A deployment
    with no file of the run left here needs no name, since P4 of free_space admits only
    deployments with files here (UC-41 E4.1, E6.2). Read it inside ``own.bound()``.

    Args:
        deployments: The deployments that the call names.
        held_among: Names the media whose file lies on this computer, asked once for each unended
            run that holds files of a deployment of the call.

    Returns:
        Each such run with its task.
    """
    unended = (
        FreeingRunRow.select().where(FreeingRunRow.ended == 0).order_by(peewee.SQL("rowid").desc())
    )
    cuts: list[tuple[FreeingRunId, TaskId]] = []
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    for row in unended:
        run = FreeingRunId(uuid.UUID(row.id))
        noted = _deployment_of_each(run)
        if deployments.isdisjoint(noted.values()):
            continue
        elsewhere = [
            medium for medium, deployment in noted.items() if deployment not in deployments
        ]
        if not held_among(elsewhere):
            cuts.append((run, TaskId(uuid.UUID(row.task))))
    return cuts


def continue_run(
    run: FreeingRunId,
    task: TaskId,
    files: Sequence[MediaId],
    held_among: HeldAmong,
) -> int:
    """Take a cut run in hand again, with each file of this call waiting once more.

    Write it inside ``own.transaction()``. A new «Liberar espacio» tries every file that lies here,
    so a file kept before the cut waits again, and so does a removed file that came back (UC-41
    E6.2, E8.2). A noted file that lies here no more counts as removed, whatever the run noted,
    since the power may go off between a removal and its note. The run becomes the latest one,
    which is the one that the result shows.

    Args:
        run: The cut run.
        task: The task of the list of background work that shows the run.
        files: The media whose local files this call frees, each of them on this computer.
        held_among: Names the media whose file lies on this computer, asked once for the files
            that the run noted.

    Returns:
        The count of files that the run noted, which are the units of its task.
    """
    noted = _noted(run)
    here = held_among(noted)
    _settle(run, [medium for medium in noted if medium not in here], FreedOutcome.REMOVED, None)
    _insert_waiting(run, files)
    # Another freeing may have run since the cut. SQLite gives a replaced row a new rowid, so this
    # run is the latest one again (UC-41 main.4).
    # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
    FreeingRunRow.insert(
        id=str(run), task=str(task), ended=False, interrupted_by=None
    ).on_conflict_replace().execute()
    return len(_noted(run))


def _noted(run: FreeingRunId) -> list[MediaId]:
    """Give the media that a run took in hand."""
    rows = FreeingFileRow.select(FreeingFileRow.media).where(FreeingFileRow.run == str(run))
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    return [MediaId(uuid.UUID(row.media)) for row in rows]


def _deployment_of_each(run: FreeingRunId) -> dict[MediaId, DeploymentId]:
    """Give the deployment of each medium that a run took in hand."""
    rows = (
        CardMediumRow.select(CardMediumRow.id, CardMediumRow.deployment)
        .join(FreeingFileRow, on=FreeingFileRow.media == CardMediumRow.id)
        .where(FreeingFileRow.run == str(run))
    )
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    return {MediaId(uuid.UUID(row.id)): DeploymentId(uuid.UUID(row.deployment)) for row in rows}


def note_removed(run: FreeingRunId, medium: MediaId) -> None:
    """Note that a run removed a medium's local file."""
    _settle(run, [medium], FreedOutcome.REMOVED, None)


def note_kept(run: FreeingRunId, medium: MediaId, reason: KeptReason) -> None:
    """Note that a run kept a medium's local file, with the reason it stays (UC-41 E8.1)."""
    _settle(run, [medium], FreedOutcome.KEPT, reason)


def _settle(
    run: FreeingRunId,
    media: Sequence[MediaId],
    outcome: FreedOutcome,
    reason: KeptReason | None,
) -> None:
    """Note one outcome for some files of a run, in updates of up to _CHUNK files."""
    for start in range(0, len(media), _CHUNK):
        chunk = [str(medium) for medium in media[start : start + _CHUNK]]
        # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
        FreeingFileRow.update(
            outcome=outcome.value, reason=None if reason is None else reason.value
        ).where((FreeingFileRow.run == str(run)) & FreeingFileRow.media.in_(chunk)).execute()


def end(run: FreeingRunId, interrupted_by: FreeSpaceInterruption | None) -> None:
    """Note that a run came to its end, and why it did not finish when it did not.

    A run that the connection cut keeps each file it did not reach, with the reason «no
    connection», since the files stay on this computer for that reason (UC-41 E7.1).

    Args:
        run: The run.
        interrupted_by: The connection's drop, or None when the run reached its last file.
    """
    if interrupted_by is FreeSpaceInterruption.CONNECTION_DROPPED:
        # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
        FreeingFileRow.update(
            outcome=FreedOutcome.KEPT.value, reason=KeptReason.NO_CONNECTION.value
        ).where(
            (FreeingFileRow.run == str(run))
            & (FreeingFileRow.outcome == FreedOutcome.WAITING.value)
        ).execute()
    # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
    FreeingRunRow.update(
        ended=True, interrupted_by=None if interrupted_by is None else interrupted_by.value
    ).where(FreeingRunRow.id == str(run)).execute()


def find_result(held_among: HeldAmong) -> FreeSpaceResult:
    """Give what the latest run removed and kept, as the result of freeing space shows it.

    A run that never ended was cut short, and the only thing that cuts a run short without a word
    is the computer going off (UC-41 E6.1). That cut may fall between the removal of a file and its
    note, so a file noted as waiting that lies here no more counts as removed. Read it inside
    ``own.bound()``.

    Args:
        held_among: Names the media whose file lies on this computer, asked once for the files
            noted as waiting.

    Returns:
        The result; every count is 0 when no run happened on this computer.
    """
    run = FreeingRunRow.select().order_by(peewee.SQL("rowid").desc()).limit(1).get_or_none()
    if run is None:
        return FreeSpaceResult(
            removed_files=0, files_still_here=0, space_freed=0, kept_files=(), interrupted_by=None
        )
    files = _files_of(run.id)
    here = held_among([file.medium for file in files if file.outcome is FreedOutcome.WAITING])
    removed = [
        file.size
        for file in files
        if file.outcome is FreedOutcome.REMOVED
        or (file.outcome is FreedOutcome.WAITING and file.medium not in here)
    ]
    kept = tuple(
        KeptFile(file_name=file.name, reason=KeptReason(str(file.reason)))
        for file in files
        if file.outcome is FreedOutcome.KEPT
    )
    interrupted = (
        FreeSpaceInterruption.COMPUTER_WENT_OFF
        if not run.ended
        else None
        if run.interrupted_by is None
        else FreeSpaceInterruption(run.interrupted_by)
    )
    return FreeSpaceResult(
        removed_files=len(removed),
        files_still_here=len(files) - len(removed),
        space_freed=sum(removed),
        kept_files=kept,
        interrupted_by=interrupted,
    )


def _files_of(run: str) -> list[_NotedFile]:
    """Give each file of a run as the notes keep it, in the order of the files' names."""
    rows = (
        FreeingFileRow.select(
            FreeingFileRow.media,
            FreeingFileRow.outcome,
            FreeingFileRow.reason,
            CardMediumRow.file_name,
            MediaRow.size_bytes,
        )
        .join(CardMediumRow, on=CardMediumRow.id == FreeingFileRow.media)
        .join(MediaRow, on=MediaRow.id == FreeingFileRow.media)
        .where(FreeingFileRow.run == run)
        .order_by(CardMediumRow.file_name, FreeingFileRow.media)
        .tuples()
    )
    # peewee's tuples() yields plain tuples, which its stubs type as rows of the model.
    found = cast("list[tuple[str, str, str | None, str, int]]", list(rows))
    return [
        _NotedFile(
            medium=MediaId(uuid.UUID(str(medium))),
            outcome=FreedOutcome(str(outcome)),
            reason=None if reason is None else str(reason),
            name=str(name),
            size=int(size),
        )
        for medium, outcome, reason, name, size in found
    ]
