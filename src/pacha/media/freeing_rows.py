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
from collections.abc import Callable, Sequence
from typing import Final, NewType, cast

import peewee

from pacha.media.tables import CardMediumRow, FreeingFileRow, FreeingRunRow, MediaRow
from pacha.shared_kernel.dtos import FreeSpaceResult, KeptFile
from pacha.shared_kernel.enumerations import FreeSpaceInterruption, KeptReason
from pacha.shared_kernel.identifiers import MediaId, TaskId

FreeingRunId = NewType("FreeingRunId", uuid.UUID)
"""The identifier of one run of free_space, which no other module reads."""

_CHUNK: Final = 500
"""How many rows one statement writes, under SQLite's cap on the parameters of one statement."""


class FreedOutcome(enum.StrEnum):
    """What became of one file that a freeing took in hand."""

    WAITING = "Waiting"
    REMOVED = "Removed"
    KEPT = "Kept"


@dataclasses.dataclass(frozen=True)
class ContinuedRun:
    """What a cut run still has to do once a retry takes it up again.

    Attributes:
        settled: The files of the run that no longer wait, removed or kept.
        waiting: The files of the run that wait, each of them still on this computer.
    """

    settled: int
    waiting: frozenset[MediaId]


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

    The result shows the latest run only, so a retry after a power cut shows what it did itself
    (UC-41 E6). Write it inside ``own.transaction()``.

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
    """Note each file as waiting; a file that the run already holds keeps its outcome."""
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
        ).on_conflict_ignore().execute()


def find_cut_run() -> tuple[FreeingRunId, TaskId] | None:
    """Give the latest run if it never ended, which only a computer that went off leaves.

    Read it inside ``own.bound()``.

    Returns:
        The run and its task, or None when the latest run ended or no run happened.
    """
    run = FreeingRunRow.select().order_by(peewee.SQL("rowid").desc()).limit(1).get_or_none()
    if run is None or run.ended:
        return None
    return FreeingRunId(uuid.UUID(run.id)), TaskId(uuid.UUID(run.task))


def continue_run(
    run: FreeingRunId, files: Sequence[MediaId], holds: Callable[[MediaId], bool]
) -> ContinuedRun:
    """Take a cut run in hand again, with the files that still lie on this computer.

    Write it inside ``own.transaction()``. The power may go off between the removal of a file and
    its note, so the run notes as removed each file that waits and lies here no more. The run
    keeps the outcome of each file it noted, a file added since waits, and a file kept before the
    cut stays kept, so a retry counts each file once (UC-41 E6; QF2 in docs/design/media.md).

    Args:
        run: The cut run.
        files: The media whose local files the run still frees.
        holds: Tells whether a medium's file lies on this computer, as MediaStore.holds does.

    Returns:
        The count of settled files and the media that wait.
    """
    for medium, outcome in _outcomes_of(run):
        if outcome is FreedOutcome.WAITING and not holds(medium):
            note_removed(run, medium)
    _insert_waiting(run, files)
    outcomes = _outcomes_of(run)
    return ContinuedRun(
        settled=sum(1 for _, outcome in outcomes if outcome is not FreedOutcome.WAITING),
        waiting=frozenset(
            medium for medium, outcome in outcomes if outcome is FreedOutcome.WAITING
        ),
    )


def _outcomes_of(run: FreeingRunId) -> list[tuple[MediaId, FreedOutcome]]:
    """Give the outcome that the notes keep for each file of a run."""
    rows = FreeingFileRow.select(FreeingFileRow.media, FreeingFileRow.outcome).where(
        FreeingFileRow.run == str(run)
    )
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    return [(MediaId(uuid.UUID(row.media)), FreedOutcome(row.outcome)) for row in rows]


def note_removed(run: FreeingRunId, medium: MediaId) -> None:
    """Note that a run removed a medium's local file."""
    _settle(run, medium, FreedOutcome.REMOVED, None)


def note_kept(run: FreeingRunId, medium: MediaId, reason: KeptReason) -> None:
    """Note that a run kept a medium's local file, with the reason it stays (UC-41 E8.1)."""
    _settle(run, medium, FreedOutcome.KEPT, reason)


def _settle(
    run: FreeingRunId, medium: MediaId, outcome: FreedOutcome, reason: KeptReason | None
) -> None:
    # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
    FreeingFileRow.update(
        outcome=outcome.value, reason=None if reason is None else reason.value
    ).where((FreeingFileRow.run == str(run)) & (FreeingFileRow.media == str(medium))).execute()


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


def find_result(holds: Callable[[MediaId], bool]) -> FreeSpaceResult:
    """Give what the latest run removed and kept, as the result of freeing space shows it.

    A run that never ended was cut short, and the only thing that cuts a run short without a word
    is the computer going off (UC-41 E6.1). That cut may fall between the removal of a file and its
    note, so a file noted as waiting that lies here no more counts as removed. Read it inside
    ``own.bound()``.

    Args:
        holds: Tells whether a medium's file lies on this computer, as MediaStore.holds does.

    Returns:
        The result; every count is 0 when no run happened on this computer.
    """
    run = FreeingRunRow.select().order_by(peewee.SQL("rowid").desc()).limit(1).get_or_none()
    if run is None:
        return FreeSpaceResult(
            removed_files=0, files_still_here=0, space_freed=0, kept_files=(), interrupted_by=None
        )
    files = _files_of(run.id)
    removed = [
        file.size
        for file in files
        if file.outcome is FreedOutcome.REMOVED
        or (file.outcome is FreedOutcome.WAITING and not holds(file.medium))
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
