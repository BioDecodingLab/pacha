"""The changes of each medium's file, kept from the records, and what follows from them.

Every record that gives a file a state writes a row of ``file_state_change``. The state that Media
shows then follows from all of them by the rule of ``pacha.shared_kernel.file_standing``, whatever
the order in which they arrived: an erasure is final, and a copy of an earlier state undoes no
later act (GF9 in docs/design/media.md; D-694, D-956). A medium in «Papelera» or erased also keeps
a row of ``gone_medium``, with the state that a restore gives back.

The functions read and write inside ``own.bound()`` or the subscriber's transaction.
"""

import datetime as dt
import uuid
from collections.abc import Iterable

import peewee
from pydantic import JsonValue

from pacha.media.tables import (
    FileStateChangeRow,
    GoneMediumRow,
    MediaRow,
    RowRecordRow,
    StoreRemovalRow,
)
from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.file_standing import FileChange, FileStanding, NamedAct, change_in
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import ComputerKeyId, MediaId
from pacha.shared_kernel.records import Record


def keep(record: Record, *, counts: bool) -> None:
    """Keep the change that a medium's record makes to its file, if it makes one.

    The record of an import that kept a whole file keeps no row, since one row for each file of a
    season would double the table; ``standing_of`` reads its time from the records behind the
    medium instead.

    Args:
        record: The CardMedium record, whose body the handler has checked.
        counts: Whether the record arrived and the arrival check counted it (D-370).

    Raises:
        ValueError: When a time of the body is no instant in UTC or its act is unknown.
    """
    change = change_in(record)
    if change is None or change == _whole_at(record.time):
        return
    # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
    FileStateChangeRow.insert(
        record=str(record.identifier),
        media=str(record.body["id"]),
        file_state=change.state.value,
        file_state_reason=change.reason,
        file_state_since=to_column(change.since),
        changed_at=to_column(change.at),
        act=None if change.act is None else change.act.value,
        is_import=change.is_import,
        computer=str(record.key),
        counts=counts,
    ).on_conflict(
        conflict_target=[FileStateChangeRow.record],
        update={FileStateChangeRow.counts: counts},
    ).execute()


def erases(record: Record) -> bool:
    """Tell whether a medium's record erases its file, as ``erased_media`` reads the erasures.

    Any member may sign a repair, which copies the state that its writer saw, so a record that
    names an act erases nothing (D-190).

    Args:
        record: The CardMedium record, whose body the handler has checked.

    Returns:
        True for «Borrar el archivo» and for the emptying of «Papelera».
    """
    change = change_in(record)
    return change is not None and change.state is FileState.ERASED and change.act is None


def brought_a_file() -> peewee.Expression:
    """Select, among the rows of ``row_record``, the counted records that brought a file.

    An erasure keeps its medium's row too, yet the computer that signs it imported nothing (MI38
    in docs/design/media.md). A reader that asks which computer imported a medium leaves the
    erasures out, so the list of imports names the importer (UC-52 V1).

    Returns:
        The condition, for a query over ``row_record``.
    """
    erasures = FileStateChangeRow.select(FileStateChangeRow.record).where(
        FileStateChangeRow.file_state == FileState.ERASED.value
    )
    kept: peewee.Expression = RowRecordRow.keeps_row & ~RowRecordRow.discarded
    return kept & RowRecordRow.record.not_in(erasures)


def standing_of(medium: MediaId) -> FileStanding:
    """Walk the changes of a medium's file and give its standing.

    Args:
        medium: The medium, of which at least one recording counts.

    Returns:
        The standing.
    """
    # An import that a person cancelled no longer counts, so neither do its changes (D-570).
    counted = (RowRecordRow.row == str(medium)) & ~RowRecordRow.discarded
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    records = {str(row.record): row for row in RowRecordRow.select().where(counted)}
    changes = {
        str(row.record): _change_of(row)
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        for row in FileStateChangeRow.select().where(FileStateChangeRow.media == str(medium))
        if row.record in records
    }
    for record, row in records.items():
        if row.keeps_row and record not in changes:
            changes[record] = _whole_at(dt.datetime.fromisoformat(str(row.recorded_at)))
    standing = FileStanding()
    # Two changes of one instant follow their records' identifiers, the order that every computer
    # shares (D-1091), except that the recording of an import comes before any act on its file.
    for _, change in sorted(
        changes.items(), key=lambda each: (each[1].at, not each[1].is_import, each[0])
    ):
        standing = standing.after(change)
    return standing


def columns_of(standing: FileStanding) -> dict[str, JsonValue]:
    """Give the three columns of the table «media» that show a standing.

    Args:
        standing: The standing.

    Returns:
        The state, its reason and its time, as a record's body writes them.
    """
    since = to_column(standing.since)
    return {
        "file_state": standing.state.value,
        "file_state_reason": standing.reason,
        "file_state_since": None if since is None else str(since),
    }


def note_gone(medium: MediaId, standing: FileStanding) -> None:
    """Keep the row of a medium in «Papelera» or erased, and drop that of any other medium.

    Args:
        medium: The medium.
        standing: The medium's standing.
    """
    if not standing.is_gone:
        peewee.ModelDelete(GoneMediumRow).where(GoneMediumRow.media == str(medium)).execute()
        return
    # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
    GoneMediumRow.insert(
        media=str(medium), state_before_bin=standing.before_bin.value, left_out=standing.left_out
    ).on_conflict_replace().execute()


def is_left_out(medium: MediaId) -> bool:
    """Tell whether a coordinator had a gone medium's sequence answered without it (D-302).

    Args:
        medium: The medium.

    Returns:
        True from her decision until the file comes back from «Papelera».
    """
    row = GoneMediumRow.get_or_none(GoneMediumRow.media == str(medium))
    return row is not None and bool(row.left_out)


def state_before_bin(medium: MediaId) -> FileState:
    """Give the state that a file in «Papelera» had before a coordinator sent it there.

    Args:
        medium: The medium.

    Returns:
        The state that a restore gives back (Q1 of change_file_state).
    """
    return FileState(GoneMediumRow.get(GoneMediumRow.media == str(medium)).state_before_bin)


def in_the_bin() -> dict[MediaId, dt.datetime]:
    """Give each medium in «Papelera» with the time that it entered.

    Returns:
        The time that each file's days count from (D-968).
    """
    rows = MediaRow.select(MediaRow.id, MediaRow.file_state_since).where(
        (MediaRow.file_state == FileState.IN_THE_RECYCLE_BIN.value)
        & MediaRow.file_state_since.is_null(is_null=False)
    )
    return {
        MediaId(uuid.UUID(row.id)): dt.datetime.fromisoformat(str(row.file_state_since))
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        for row in rows
    }


def erased_media() -> frozenset[MediaId]:
    """Name the media whose erasure arrived and counts, so their files may go.

    An erasure that still waits for its arrival check deletes nothing, since the check may refuse
    it (D-190, D-896).

    Returns:
        The erased media, whichever computer signed each erasure.
    """
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    return frozenset(MediaId(uuid.UUID(row.media)) for row in _erasures())


def retained_media(key: ComputerKeyId | None = None) -> frozenset[MediaId]:
    """Name the media that a coordinator marked «retener», once the mark passed the arrival check.

    A mark that still waits for its check moves nothing, since the check may refuse it (D-190).

    Args:
        key: The key of the computer that signed the mark, or None for every computer's.

    Returns:
        The retained media. No act undoes the mark, so none ever leaves (GF2 in
        docs/design/media.md).
    """
    retained = FileStateChangeRow.file_state == FileState.RETAINED.value
    retained &= FileStateChangeRow.counts & FileStateChangeRow.act.is_null()
    if key is not None:
        retained &= FileStateChangeRow.computer == str(key)
    query = FileStateChangeRow.select(FileStateChangeRow.media).where(retained)
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    return frozenset(MediaId(uuid.UUID(row.media)) for row in query)


def owed_removals(key: ComputerKeyId) -> dict[MediaId, str | None]:
    """Give the media whose files this computer still has to delete from the cloud store.

    Args:
        key: This computer's key.

    Returns:
        The media that it erased and whose removal it has not finished, each with the reason of
        the erasure; an emptied bin gives none (GF4 in docs/design/media.md; UC-10 V7.2, D-896).
    """
    done = known_gone()
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    signed = {MediaId(uuid.UUID(row.media)): row.file_state_reason for row in _erasures(key)}
    return {medium: reason for medium, reason in signed.items() if medium not in done}


def known_gone() -> frozenset[MediaId]:
    """Name the erased media whose files this computer knew gone from the cloud store.

    Returns:
        The media whose files it removed, or whose files a check of its own found gone.
    """
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    return frozenset(MediaId(uuid.UUID(row.media)) for row in StoreRemovalRow.select())


def note_gone_from_store(media: Iterable[MediaId], known_at: dt.datetime) -> None:
    """Keep that the files of some erased media are gone from the cloud store.

    Args:
        media: The media.
        known_at: When this computer knew it.
    """
    for medium in media:
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
        StoreRemovalRow.insert(
            media=str(medium), removed_at=to_column(known_at)
        ).on_conflict_ignore().execute()


def _erasures(key: ComputerKeyId | None = None) -> "peewee.ModelSelect[FileStateChangeRow]":
    """Select the counted acts that erased a file, those of one computer's key or of every one.

    Any member may sign a repair, and a repair copies the state that its writer saw, so a named
    act that says «erased» is no erasure (D-190).
    """
    erased = FileStateChangeRow.file_state == FileState.ERASED.value
    erased &= FileStateChangeRow.counts & FileStateChangeRow.act.is_null()
    if key is not None:
        erased &= FileStateChangeRow.computer == str(key)
    return FileStateChangeRow.select(
        FileStateChangeRow.media, FileStateChangeRow.file_state_reason
    ).where(erased)


def _whole_at(recorded: dt.datetime) -> FileChange:
    """Give the change of an import that kept a whole file, which the record's own time dates."""
    return FileChange(FileState.AVAILABLE, None, None, recorded, is_import=True)


def _change_of(row: FileStateChangeRow) -> FileChange:
    return FileChange(
        state=FileState(row.file_state),
        reason=None if row.file_state_reason is None else str(row.file_state_reason),
        since=(
            None
            if row.file_state_since is None
            else dt.datetime.fromisoformat(str(row.file_state_since))
        ),
        at=dt.datetime.fromisoformat(str(row.changed_at)),
        act=None if row.act is None else NamedAct(row.act),
        is_import=bool(row.is_import),
    )
