"""The outbox and the trusted clock, which every module uses.

Every module hands its records to the outbox of Synchronisation and membership, which files the
records of all modules (D-1056). No module trusts its computer's clock: the time comes from the
cloud store and the notaries (D-371).

The outbox keeps each record in a SQLite table as the line that its record file will carry, with
the line's fingerprint, before ``append`` returns (D-577, D-1092). SQLite runs in WAL mode and
flushes every commit to the disk, so a power cut loses no act that PACHA showed as saved (QA-4).
The outbox has a SQLite file of its own, ``OUTBOX_FILE``, which no update of PACHA rebuilds.
A record counts as sent once a record file carries it, so a cancelled act never takes back a
record that another computer may receive (UC-14 V15.2).

tools/skeletons writes the skeleton of this file from the class diagrams of every module.
"""

import datetime as dt
import sqlite3
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from types import MappingProxyType, TracebackType
from typing import Final, Protocol, Self

from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import FolderKind
from pacha.shared_kernel.identifiers import ComputerKeyId, OrganisationId
from pacha.shared_kernel.own_lock import open_file, save_locked
from pacha.shared_kernel.record_files import (
    FORMAT_VERSION,
    FirstLine,
    RecordSigner,
    write_record_file,
)
from pacha.shared_kernel.records import Record, decode_record, encode_record, fingerprint_of
from pacha.shared_kernel.values import Fingerprint, SentFile

# The outbox's own file in PACHA's data folder, beside the file of each module. An update that
# changes a module's tables rebuilds that module's file from the record files (S2 of D-1061). The
# waiting records are in no record file yet (D-577), and a memory of sent files rebuilt from the
# record files would hide a restore from a backup (UC-10 E12), so no rebuild drops this file.
OUTBOX_FILE: Final = "outbox.sqlite3"
# WAL lets the views read while the outbox writes; synchronous FULL flushes the log at every
# commit, which WAL's usual NORMAL setting skips, so a committed append survives a power cut
# (D-577, QA-4).
_PRAGMAS: Final = ("PRAGMA journal_mode = WAL", "PRAGMA synchronous = FULL")
_TABLES: Final = (
    """CREATE TABLE IF NOT EXISTS outbox_records (
        position INTEGER PRIMARY KEY AUTOINCREMENT,
        identifier TEXT NOT NULL UNIQUE,
        folder TEXT NOT NULL,
        line BLOB NOT NULL,
        fingerprint TEXT NOT NULL
    ) STRICT""",
    """CREATE TABLE IF NOT EXISTS outbox_files (
        key TEXT NOT NULL,
        folder TEXT NOT NULL,
        number INTEGER NOT NULL,
        fingerprint TEXT NOT NULL,
        PRIMARY KEY (key, folder, number)
    ) STRICT""",
    # A record that a written file carries keeps a mark here, naming the latest such file, until
    # the upload's remove takes out the record and its mark together (UC-14 V15.2). No update
    # rebuilds this file (S2 of D-1061), so the marks sit in a table of their own, which an
    # outbox file of an earlier version gains, empty, at its next opening.
    """CREATE TABLE IF NOT EXISTS outbox_carried (
        identifier TEXT PRIMARY KEY,
        key TEXT NOT NULL,
        folder TEXT NOT NULL,
        number INTEGER NOT NULL
    ) STRICT""",
    # A computer restored or copied takes a new key, while the records that it made before keep
    # naming the old one (UC-10 E12.3). Only this file outlives an update of the module's tables
    # (S2 of D-1061), so the keys sit here, and each appended record adds its key.
    """CREATE TABLE IF NOT EXISTS outbox_keys (
        key TEXT PRIMARY KEY
    ) STRICT""",
)
# An outbox file of an earlier version gains the table of keys, empty, at its next opening. Its
# record files and its waiting records then give the keys that this computer signed with before the
# update, so an act that already left is still recognised as this computer's (UC-10 E12.3). At any
# other opening the table holds these keys already, and the statement adds nothing. The line is a
# BLOB, which SQLite may read as its binary form of JSON, so the CAST tells that it holds text.
_KEYS_OF_AN_EARLIER_VERSION: Final = (
    "INSERT OR IGNORE INTO outbox_keys (key) SELECT key FROM outbox_files"
    " UNION SELECT json_extract(CAST(line AS TEXT), '$.key') FROM outbox_records"
)


class FolderRule(Protocol):
    """Names the folder that a record goes to, among the folders of the organisation.

    The design gives ``append`` the records only, so the outbox asks this rule for each record's
    folder. Each rule of where a record belongs is a class of its own (C17 of D-1066).
    """

    def folder_of(self, record: Record) -> SharedFolder:
        """Name the folder of a record.

        Args:
            record: The record to file.

        Returns:
            The folder whose record file will carry it.
        """


@dataclass(frozen=True, slots=True)
class Withdrawal:
    """What a withdrawal from the outbox found: the records it took back and those already sent.

    Attributes:
        taken_back: The records that no record file carried, which now never leave this
            computer, in the order given.
        sent: The records that a record file carried, which another computer may receive, in the
            order given.
    """

    taken_back: tuple[Record, ...]
    sent: tuple[Record, ...]


@dataclass(frozen=True, slots=True)
class OneFolder:
    """Sends every record to one folder, for a test in which the folder decides nothing.

    The core's rule is ``TypeFolderRule``, which keeps what only coordinators may read out of the
    shared folder (D-354).

    Attributes:
        folder: The folder of every record.
    """

    folder: SharedFolder

    def folder_of(self, record: Record) -> SharedFolder:
        """Name the one folder, whatever the record.

        Args:
            record: The record to file.

        Returns:
            The one folder.
        """
        del record  # Every record goes to the same folder, so the record decides nothing.
        return self.folder


@dataclass(frozen=True, slots=True)
class TypeFolderRule:
    """Sends each record type that a table lists to the folder its line names.

    The cloud store holds a shared folder for every member, a coordinators' folder and a third
    folder for restricted fields (D-354, D-955). A module lists the record types that the shared
    folder must not hold, such as the Field register's «StationForCoordinators», which carries a
    station's exact position (D-874). A record of any other type goes to the shared folder. A
    rule that reads more than a record's type is a class of its own (C17 of D-1066).

    Attributes:
        folders: The organisation's folders by kind; the shared folder is always one of them.
        table: The folder kind of each listed record type.
    """

    folders: Mapping[FolderKind, SharedFolder]
    table: Mapping[str, FolderKind]

    def __post_init__(self) -> None:
        """Copy both mappings and refuse a table whose line names a folder that is not given.

        A record whose folder is missing would otherwise fail at its act's append, long after the
        caller built the rule.

        Raises:
            ValueError: When the folders lack the shared folder or a folder that a line names.
        """
        # The copies keep a caller's later change of its own mapping out of the rule.
        object.__setattr__(self, "folders", MappingProxyType(dict(self.folders)))
        object.__setattr__(self, "table", MappingProxyType(dict(self.table)))
        missing = {FolderKind.SHARED_FOLDER, *self.table.values()} - set(self.folders)
        if missing:
            message = f"the organisation's folders lack {', '.join(sorted(missing))}"
            raise ValueError(message)

    def folder_of(self, record: Record) -> SharedFolder:
        """Name the folder of a listed type, and the shared folder for any other type.

        Args:
            record: The record to file.

        Returns:
            The folder whose record file will carry it.
        """
        return self.folders[self.table.get(record.type, FolderKind.SHARED_FOLDER)]


class KeyMemory(Protocol):
    """Remembers the keys that this computer held, as ``RecordOutbox`` does (C12 of D-1066)."""

    def remembers_key(self, key: ComputerKeyId) -> bool:
        """Say whether this computer ever made a record under a key.

        Args:
            key: The key that an act names.

        Returns:
            True for the present key and for every earlier key of this computer.
        """


class RecordOutbox:
    """Holds the records that wait to be sent, in the order they were made.

    Synchronisation and membership owns the outbox, which keeps four tables in a SQLite file of
    its own, ``OUTBOX_FILE``: the waiting records, the marks of those that a written record file
    carries, the record files written from them, and the keys that signed this computer's records.
    That file sits apart from the module's file, which an update may rebuild from the record files
    (S2 of D-1061); no rebuild drops the outbox's file, so no waiting record is lost (D-577). Use
    the outbox in a ``with`` block, which closes the file at the end (C10 of D-1066). One lock
    serialises its calls, so the local API's threads may share it.
    """

    def __init__(self, database: Path, folders: FolderRule) -> None:
        """Open the outbox's SQLite file and create its tables if they do not exist.

        Args:
            database: The outbox's own file, ``OUTBOX_FILE`` in PACHA's data folder, never the
                file of Synchronisation and membership that an update rebuilds.
            folders: The rule that names each record's folder.
        """
        self._folders = folders
        self._lock = threading.Lock()
        # The lock serialises every call, so one connection may serve the local API's threads.
        self._connection = open_file(database, isolation_level=None, check_same_thread=False)
        for statement in (*_PRAGMAS, *_TABLES, _KEYS_OF_AN_EARLIER_VERSION):
            self._connection.execute(statement)

    def __enter__(self) -> Self:
        """Give the open outbox to the ``with`` block.

        Returns:
            This outbox.
        """
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        """Close the outbox's file when the ``with`` block ends."""
        self.close()

    def close(self) -> None:
        """Close the SQLite file; every append is already on disk."""
        with self._lock:
            self._connection.close()

    def append(self, *records: Record) -> None:
        """Write records to disk, in order, before returning (D-577).

        Each record is stored as its line of the record file, with the line's fingerprint
        (D-1092). The records of one call commit together or not at all. Appending a record a
        second time, byte for byte the same, changes nothing.

        Steps that call it: create_person 6, update_person 8, anonymise_person 7, anonymise_person
        8, delete_person 9, delete_person 10, revoke_computer_key 4, disconnect_computer 4 and 121
        more.

        Args:
            *records: The records of one act.

        Raises:
            ValueError: When a record has the identifier of a waiting record with other content.
        """
        self._keep([(self._folders.folder_of(record), record) for record in records])

    def append_to(self, folder: SharedFolder, *records: Record) -> None:
        """Write records to disk as ``append`` does, for a folder that the caller names.

        A coordinator's computer copies the earlier answers of a field into the folder of the act
        that changed its readers (UC-10 V7). The rule of folders knows no such copy and would send
        each one to the shared folder, which every member reads, so the caller names the folder
        (D-955).

        Args:
            folder: The folder whose record file will carry the records.
            *records: The records of one act.

        Raises:
            ValueError: When a record has the identifier of a waiting record with other content.
        """
        self._keep([(folder, record) for record in records])

    def _keep(self, filed: list[tuple[SharedFolder, Record]]) -> None:
        rows = [
            (str(record.identifier), folder.folder, encode_record(record))
            for folder, record in filed
        ]
        keys = {record.key for _, record in filed}
        with self._transaction() as connection:
            connection.executemany(
                "INSERT OR IGNORE INTO outbox_keys (key) VALUES (?)", [(key,) for key in keys]
            )
            for identifier, folder, line in rows:
                kept = connection.execute(
                    "SELECT line FROM outbox_records WHERE identifier = ?", (identifier,)
                ).fetchone()
                if kept is None:
                    connection.execute(
                        "INSERT INTO outbox_records (identifier, folder, line, fingerprint)"
                        " VALUES (?, ?, ?, ?)",
                        (identifier, folder, line, fingerprint_of(line)),
                    )
                elif kept[0] != line:
                    message = f"the outbox already holds another record {identifier}"
                    raise ValueError(message)

    def remembers_sending(self, files: list[SentFile]) -> bool:
        """Say whether this computer wrote every one of these record files.

        A computer restored from a backup does not remember the files it wrote after the backup,
        so ``synchronise`` asks for a new key before it sends (UC-10 E12).

        Steps that call it: synchronise 3.

        Args:
            files: The record files of this computer's key that the cloud store holds.

        Returns:
            True when the outbox remembers each file by its key, folder, number and fingerprint.
        """
        with self._transaction() as connection:
            return all(
                connection.execute(
                    "SELECT 1 FROM outbox_files"
                    " WHERE key = ? AND folder = ? AND number = ? AND fingerprint = ?",
                    (file.key, file.folder, file.number, file.fingerprint),
                ).fetchone()
                is not None
                for file in files
            )

    def sent_files(self) -> list[Fingerprint]:
        """List this computer's record files that went up to the cloud store.

        A file that only waits in ``outgoing`` stays out, since the outbox still holds its records.
        ``remove`` takes out the marks of a file's records once its upload ended, so a file that no
        mark names went up.

        Returns:
            Each file's own fingerprint, in the order of its key, its folder and its number.
        """
        with self._transaction() as connection:
            rows = connection.execute(
                "SELECT fingerprint FROM outbox_files WHERE (key, folder, number)"
                " NOT IN (SELECT key, folder, number FROM outbox_carried)"
                " ORDER BY key, folder, number"
            ).fetchall()
        return [Fingerprint(str(fingerprint)) for (fingerprint,) in rows]

    def remembers_key(self, key: ComputerKeyId) -> bool:
        """Say whether this computer ever made a record under a key.

        A restored or copied computer takes a new key and forgets the private part of the old one
        (UC-10 E12.3, D-601), so the secure store no longer tells which earlier acts it signed.

        Args:
            key: The key that an act names.

        Returns:
            True for the present key and for every earlier key of this computer.
        """
        with self._transaction() as connection:
            found = connection.execute("SELECT 1 FROM outbox_keys WHERE key = ?", (key,))
            return found.fetchone() is not None

    def records_for(self, folder: SharedFolder) -> list[Record]:
        """List the records that wait for a folder, in the order they were appended.

        Steps that call it: synchronise 5.

        Args:
            folder: The folder, by its name inside «PACHA · name».

        Returns:
            The waiting records, read from their lines.
        """
        return [decode_record(line) for line in self.lines_for(folder)]

    def lines_for(self, folder: SharedFolder) -> list[bytes]:
        """List the lines of the records that wait for a folder, as stored and in append order.

        A reader that needs a waiting record's fingerprint hashes these bytes, since writing the
        record again could give other bytes than an earlier version of PACHA stored (D-1092).

        Args:
            folder: The folder, by its name inside «PACHA · name».

        Returns:
            Each line without its line end.
        """
        with self._transaction() as connection:
            rows = connection.execute(
                "SELECT line FROM outbox_records WHERE folder = ? ORDER BY position",
                (folder.folder,),
            ).fetchall()
        return [bytes(row[0]) for row in rows]

    def every_line(self) -> list[bytes]:
        """List the lines of the records that wait for any folder, as stored and in append order.

        Synchronisation and membership reads them once a person lost her access. Her roles no
        longer name the folders that her answers wait for, so no list of folders would find them
        all (D-929).

        Returns:
            Each line without its line end.
        """
        with self._transaction() as connection:
            rows = connection.execute(
                "SELECT line FROM outbox_records ORDER BY position"
            ).fetchall()
        return [bytes(row[0]) for row in rows]

    def size(self) -> int:
        """Count the records that wait in the outbox, for every folder.

        Steps that call it: get_exchange_status 3 and get_outbox_summary 2.

        Returns:
            The number of waiting records, including those that a written file carries until
            that file reaches the cloud store.
        """
        with self._transaction() as connection:
            return int(connection.execute("SELECT COUNT(*) FROM outbox_records").fetchone()[0])

    def remove(self, records: list[Record]) -> None:
        """Remove sent records and their marks from the outbox; a record no longer held is skipped.

        Steps that call it: synchronise 10.

        Args:
            records: The records whose file reached the cloud store.
        """
        identifiers = [(str(record.identifier),) for record in records]
        with self._transaction() as connection:
            connection.executemany("DELETE FROM outbox_records WHERE identifier = ?", identifiers)
            connection.executemany("DELETE FROM outbox_carried WHERE identifier = ?", identifiers)

    def withdraw(self, records: list[Record]) -> Withdrawal:
        """Take back the records that no record file carries, and report the others as sent.

        A cancelled act takes back what it made (UC-14 V15). A record that a written file carries
        may reach another computer once the file uploads, so it counts as sent and waits until
        ``remove`` takes it out after the upload (synchronise Q3). One transaction reads and
        deletes, so no record file can take a record between the two steps, and the caller
        learns exactly which records another computer may still receive (D-574, TC-15). A record
        that this outbox never held counts as sent, so pass only records that it held.

        Args:
            records: The records of one act, in the order they were made.

        Returns:
            The records taken back and the records sent, each in the order given.
        """
        taken: list[Record] = []
        sent: list[Record] = []
        with self._transaction() as connection:
            for record in records:
                gone = connection.execute(
                    "DELETE FROM outbox_records WHERE identifier = ?"
                    " AND identifier NOT IN (SELECT identifier FROM outbox_carried)",
                    (str(record.identifier),),
                ).rowcount
                (taken if gone else sent).append(record)
        return Withdrawal(taken_back=tuple(taken), sent=tuple(sent))

    def write_file(
        self,
        folder: SharedFolder,
        records: list[Record],
        organisation: OrganisationId,
        signer: RecordSigner,
        path: Path,
    ) -> SentFile | None:
        """Write the next record file of this key's series in a folder, whole, and remember it.

        The file carries exactly the records that ``records_for`` listed, each as the line that
        the outbox stored, byte for byte. ``remove`` then takes out the records that the file
        carried and no other, so an answer appended in between waits for the next file
        (synchronise 6 and 10).

        The file follows the last file that the outbox remembers for the key and folder, and the
        outbox remembers it only once it is whole on disk. A cut before that leaves the records
        waiting, and the next call writes the same file again (D-577). The design leaves to the
        code who keeps the series of a key's files (the not_set row of synchronise); the outbox
        keeps it beside the records it writes.

        The transaction that reads the records' lines also marks each record as carried by this
        file, so from then on ``withdraw`` reports it as sent (UC-14 V15.2). A cut keeps the
        marks: a cancel before the next call reports the records as sent, and the next call
        carries them, so every computer that receives them also receives the cancel's record.

        Each number of a key's series in a folder names exactly one file. The call holds the
        outbox's lock from reading the next number to remembering the file, so two exchanges of
        one key and folder, such as the clock's and an urgent act's, never take the same number.

        Args:
            folder: The folder whose record file this is.
            records: The records that ``records_for`` listed for the folder, in that order.
            organisation: The organisation that owns the folder.
            signer: This computer's key.
            path: Where the file goes on this computer; its folder must exist.

        Returns:
            The file written, or None when no record is given.

        Raises:
            ValueError: When a record no longer waits for the folder, or a record comes twice.
        """
        if not records:
            return None
        # One acquisition covers the whole call, since the lock does not re-enter and a second
        # call between the read and the insert would take the same number (D-581).
        with self._lock:
            return self._write_next_file(folder, records, organisation, signer, path)

    def _write_next_file(
        self,
        folder: SharedFolder,
        records: list[Record],
        organisation: OrganisationId,
        signer: RecordSigner,
        path: Path,
    ) -> SentFile:
        lines, number, previous = self._carry(folder, records, signer)
        first = FirstLine(
            format=FORMAT_VERSION,
            organisation=organisation,
            folder=folder.folder,
            key=signer.key,
            number=number,
            previous=previous,
        )
        written = write_record_file(first, lines, signer)
        # The file waits on this computer until it goes up, so it waits under PACHA's own lock, as
        # the records that it carries do (D-880).
        save_locked(path, written.content)
        sent = SentFile(
            key=signer.key, folder=folder.folder, number=number, fingerprint=written.fingerprint
        )
        with self._transaction(held=True) as connection:
            connection.execute(
                "INSERT INTO outbox_files (key, folder, number, fingerprint) VALUES (?, ?, ?, ?)",
                (sent.key, sent.folder, sent.number, sent.fingerprint),
            )
        return sent

    def _carry(
        self, folder: SharedFolder, records: list[Record], signer: RecordSigner
    ) -> tuple[list[bytes], int, Fingerprint | None]:
        identifiers = [str(record.identifier) for record in records]
        if len(set(identifiers)) != len(identifiers):
            message = "a record file carries each record once"
            raise ValueError(message)
        # One transaction reads the series and the lines and marks the records, so all three
        # describe the same moment, and a cancel after it reports each record as sent. A refused
        # record rolls the marks back, since no file then exists (UC-14 V15.2).
        with self._transaction(held=True) as connection:
            last = connection.execute(
                "SELECT number, fingerprint FROM outbox_files WHERE key = ? AND folder = ?"
                " ORDER BY number DESC LIMIT 1",
                (signer.key, folder.folder),
            ).fetchone()
            number = 1 if last is None else int(last[0]) + 1
            lines: list[bytes] = []
            for identifier in identifiers:
                kept = connection.execute(
                    "SELECT line FROM outbox_records WHERE identifier = ? AND folder = ?",
                    (identifier, folder.folder),
                ).fetchone()
                if kept is None:
                    message = f"record {identifier} no longer waits for folder {folder.folder}"
                    raise ValueError(message)
                lines.append(bytes(kept[0]))
                # Two exchanges of one key and folder, such as the clock's and an urgent act's,
                # may both list a waiting record (UC-10). The record then keeps one mark, which
                # names the later file.
                connection.execute(
                    "INSERT OR REPLACE INTO outbox_carried (identifier, key, folder, number)"
                    " VALUES (?, ?, ?, ?)",
                    (identifier, signer.key, folder.folder, number),
                )
        return lines, number, None if last is None else Fingerprint(str(last[1]))

    @contextmanager
    def _transaction(self, *, held: bool = False) -> Iterator[sqlite3.Connection]:
        # BEGIN IMMEDIATE takes the write lock at once, so the statements of one call commit
        # together, and a failure rolls all of them back. A caller that holds the outbox's lock
        # says so, since the lock does not re-enter.
        with nullcontext() if held else self._lock:
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                yield self._connection
            except BaseException:
                self._connection.execute("ROLLBACK")
                raise
            self._connection.execute("COMMIT")


class TimeMark(StrEnum):
    """How far PACHA trusts a time, by the source that gave it (D-371).

    The arrival time still judges every act, so a mark changes no verdict (D-370). An answer
    written with an estimated time sets ``Answer.timeEstimated`` (UC-02 E12.1).
    """

    CHECKED = "Checked"
    """A web storage or the time servers stated the time, and most sources that answered agree."""

    UNCHECKED = "Unchecked"
    """On a network with no outside source, the storage's own clock gave the time."""

    ESTIMATED = "Estimated"
    """No check has given a time since PACHA started: the computer's clock plus its kept error."""


@dataclass(frozen=True, slots=True)
class MarkedTime:
    """A time that PACHA trusts, with the mark of its source (D-371).

    Attributes:
        instant: The time, in UTC.
        mark: How far PACHA trusts it.
    """

    instant: dt.datetime
    mark: TimeMark


class TrustedClock(Protocol):
    """Gives the time that PACHA trusts, which no computer's clock decides."""

    def now(self) -> dt.datetime:
        """Asks this service for data and changes nothing.

        Steps that call it: take_batch 7.1, record_sequence_answers 8.1, record_sequence_answers
        14.1, record_sequence_answers 16.1, accept_proposals 5.1, set_aside_sequence 4.1, end_batch
        3.1, hand_back_assignment 4.1 and 99 more.
        """

    def marked_now(self) -> MarkedTime:
        """Give the time that ``now`` gives, with the mark of its source (D-371).

        ``now`` keeps its signature, so its callers stay as they are, and a module that must keep
        the mark, such as the record of an answer, asks this query instead (C13 of D-1066).
        """
