"""What an exchange keeps in the module's own file: received files, arrived records and its log.

The record files are the truth, and this file is a read model that PACHA rebuilds from them
(D-265, D-1057). Three tables hold what the design leaves to the code (D-583, D-694):

- ``received_file`` holds each file that this computer listed in the cloud store, with its place
  in its key's series and its state: accepted, rejected, or waiting for its stamps or for its
  key. A waiting file keeps its lines, so a later exchange applies it without a download.
- ``record`` holds each record that arrived, with the verdict of its arrival check, the later
  stamp of the file that carried it and the fingerprint of its line in that file (D-1092). The
  shared kernel's bus reads these rows in arrival order (D-1091).
- ``exchange_log`` holds one row for each exchange, which tells when this computer last sent.

The bytes of each accepted file live in a file of their own, which no update rebuilds
(``held_files``, D-267).

A record that came in two files keeps the copy with the earlier stamp, whichever file this
computer read first, since the copy with the earliest stamp counts (D-601, UC-10 E12).
"""

import datetime as dt
import json
import sqlite3
import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Final, Self

from pacha.shared_kernel.bus import Arrival, ArrivedRecords, WaitingRecord, WaitingRecords
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import SynchronisationScope, SynchronisationTrigger
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId, RecordId
from pacha.shared_kernel.records import Record, Verdict, decode_record, fingerprint_of
from pacha.shared_kernel.services import RecordOutbox
from pacha.shared_kernel.values import ArrivalKey, Fingerprint
from pacha.synchronisation.act_check import ActCheck, ArrivedAct
from pacha.synchronisation.file_parts import record_lines_of, store_name_matches
from pacha.synchronisation.held_files import HeldFile, HeldFiles
from pacha.synchronisation.records import FILE_STAMPS


class FileState(StrEnum):
    """Where a received file stands.

    A file counts only once its signed last line has arrived whole (D-590), its signature and
    place in its series check out (D-581), and two notaries' stamps fix its arrival (D-371). A
    byte-for-byte copy of an accepted file stays marked repeated and adds nothing (D-601).
    """

    ACCEPTED = "accepted"
    REJECTED = "rejected"
    REPEATED = "repeated"
    WAITING_FOR_STAMPS = "waiting for stamps"
    WAITING_FOR_KEY = "waiting for key"


class ExchangeOutcome(StrEnum):
    """How an exchange ended, which the report of the last exchange reads (UC-10 E1 to E3)."""

    COMPLETED = "completed"
    UNREACHABLE = "unreachable"
    REFUSED = "refused"
    FULL = "full"
    STOPPED = "stopped"


@dataclass(frozen=True, slots=True)
class ReceivedFile:  # pylint: disable=too-many-instance-attributes  # One field per column of the row.
    """One file of the cloud store as this computer saw it.

    Attributes:
        path: The file's path in the cloud store.
        key: The computer's key that its first line names, or None when the line does not read.
        folder: The folder that its first line names, or None when the line does not read.
        number: Its place in its key's series, or None when the line does not read.
        fingerprint: Its own fingerprint, once the check passed it.
        state: Where the file stands.
        reason: Why the file was rejected or waits, or None for an accepted file.
        arrived_at: The later stamp of the file, once two stamps check out.
        seen_at: When this computer first saw the file, by the trusted clock.
        content: The file's bytes while it waits; None otherwise.
    """

    path: str
    key: ComputerKeyId | None
    folder: str | None
    number: int | None
    fingerprint: Fingerprint | None
    state: FileState
    reason: str | None
    arrived_at: dt.datetime | None
    seen_at: dt.datetime
    content: bytes | None


@dataclass(frozen=True, slots=True)
class ExchangeEntry:  # pylint: disable=too-many-instance-attributes  # One field per column of the row.
    """One row of the exchange log.

    Attributes:
        key: This computer's key.
        started_at: When the exchange began, by the trusted clock.
        finished_at: When it ended.
        trigger: What started it.
        scope: Whether it carried media too.
        sent_files: The record files it sent.
        sent_records: The records in those files.
        received_files: The record files it received and judged.
        received_records: The records of those files that arrived.
        outcome: How it ended.
        reason: Why it stopped, or None when it completed.
    """

    key: ComputerKeyId
    started_at: dt.datetime
    finished_at: dt.datetime
    trigger: SynchronisationTrigger
    scope: SynchronisationScope
    sent_files: int
    sent_records: int
    received_files: int
    received_records: int
    outcome: ExchangeOutcome
    reason: str | None


# The reason of a kept record until the arrival check of acts judges it. Its verdict reads not
# counted meanwhile, so an act never counts unjudged (D-370).
_UNJUDGED: Final = "the arrival check of acts has not judged it yet"
_COUNTS: Final = Verdict.COUNTS.value
_NOT_COUNTED: Final = Verdict.NOT_COUNTED.value

# The statements are whole literals, with no text joined in, so that no outside value can reach
# them; every value travels as a parameter.
_FILES_IN_STATE: Final = (
    "SELECT path, file_key, folder, number, fingerprint, state, reason, arrived_at, seen_at,"
    " content FROM received_file WHERE state = ? ORDER BY path"
)
_FILE_AT_PATH: Final = (
    "SELECT path, file_key, folder, number, fingerprint, state, reason, arrived_at, seen_at,"
    " content FROM received_file WHERE path = ?"
)
_WAITING_WITH_FINGERPRINT: Final = (
    "SELECT path, file_key, folder, number, fingerprint, state, reason, arrived_at, seen_at,"
    " content FROM received_file WHERE fingerprint = ? AND state = ? ORDER BY path"
)
_ACCEPTED_WITH_FINGERPRINT: Final = (
    "SELECT path, file_key, folder, number, fingerprint, state, reason, arrived_at, seen_at,"
    " content FROM received_file WHERE fingerprint = ? AND state = ?"
    " ORDER BY arrived_at, path LIMIT 1"
)
# A FileStamps record counts for a file only from a file of that file's own key: the envelope's
# key is the sender's own text, and anyone may ask a notary to stamp any fingerprint (D-597).
_CARRIED_STAMPS: Final = (
    "SELECT record.body FROM record JOIN received_file ON received_file.fingerprint = record.file"
    " AND received_file.state = ? WHERE record.type = ? AND received_file.file_key = ?"
    " AND json_extract(record.body, '$.file') = ? ORDER BY record.arrived_at, record.identifier"
)
# A held file's paths are those of the rows that hold it whole: the accepted file and each copy
# marked repeated. A rejected row shows a file withdrawn from its series (UC-10 E14.2, D-581).
_HELD_FILES: Final = (
    "SELECT held_file.fingerprint, held_file.folder, length(held_file.content),"
    " held_file.missing, received_file.path, received_file.state FROM held.held_file AS held_file"
    " LEFT JOIN received_file ON received_file.fingerprint = held_file.fingerprint"
    " AND received_file.state IN (?, ?, ?) ORDER BY held_file.fingerprint, received_file.path"
)
_REPLACE_FILE: Final = (
    "INSERT OR REPLACE INTO received_file (path, file_key, folder, number, fingerprint, state,"
    " reason, arrived_at, seen_at, content) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
)
# The bus reads the records before the first one that the arrival check of acts has still to
# judge, so no module handles a verdict that a later judgement changes (D-370, C52 of D-1079).
_ALL_RECORDS: Final = (
    "SELECT identifier, type, version, author, key, time, superseded_record, body, verdict,"
    " reason, arrived_at, line FROM record WHERE ?1 IS NULL OR arrived_at < ?1"
    " ORDER BY arrived_at, identifier"
)
_RECORDS_AFTER: Final = (
    "SELECT identifier, type, version, author, key, time, superseded_record, body, verdict,"
    " reason, arrived_at, line FROM record WHERE (arrived_at, identifier) > (?1, ?2)"
    " AND (?3 IS NULL OR arrived_at < ?3) ORDER BY arrived_at, identifier"
)
_UNJUDGED_FROM: Final = "SELECT MIN(arrived_at) FROM record WHERE verdict = ? AND reason = ?"
_RECORDS_BEFORE: Final = (
    "SELECT identifier, type, version, author, key, time, superseded_record, body, verdict,"
    " reason, arrived_at, line, file FROM record WHERE arrived_at < ? AND verdict = ?"
    " AND type IN (SELECT value FROM json_each(?)) ORDER BY arrived_at, identifier"
)
_RECORDS_FROM: Final = (
    "SELECT identifier, type, version, author, key, time, superseded_record, body, verdict,"
    " reason, arrived_at, line, file FROM record WHERE arrived_at >= ?"
    " ORDER BY arrived_at, identifier"
)
_SIGNING_KEYS: Final = (
    "SELECT fingerprint, file_key FROM received_file WHERE state = ?"
    " AND fingerprint IS NOT NULL AND file_key IS NOT NULL"
)
_REPLACE_RECORD: Final = (
    "INSERT OR REPLACE INTO record (id, identifier, type, version, author, key, time,"
    " superseded_record, body, verdict, reason, arrived_at, file, line)"
    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
)


@dataclass(frozen=True, slots=True)
class ReadRecord:
    """A record read from its line of a record file, with the fingerprint of that line.

    The fingerprint is the SHA-256 of the bytes that the file holds, so a line that another
    writer made keeps its own fingerprint, whatever form ``encode_record`` gives the record
    (D-1092, D-1093).

    Attributes:
        record: The record; it carries the verdict of its arrival check once judged.
        fingerprint: The SHA-256 of the record's line as the file holds it.
    """

    record: Record
    fingerprint: Fingerprint

    @classmethod
    def read(cls, line: bytes) -> Self:
        """Read a record from its line, and keep the fingerprint of the line.

        Args:
            line: The record's line as the file holds it, without the line end.

        Returns:
            The record with the fingerprint of its line, with no verdict yet.

        Raises:
            ValueError: When the line does not read as a record.
        """
        return cls(decode_record(line), fingerprint_of(line))


# pylint: disable-next=too-many-public-methods  # One method per question the exchange asks.
class ExchangeStore:
    """Reads and writes the exchange's rows in the module's own file.

    Every call runs on the thread that opened the file, which PACHA's start chooses, because
    Python's sqlite3 lets a connection serve only that thread.
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file.

        Args:
            own: The module's own file, open for writing.
        """
        self._own = own

    def known_paths(self) -> set[str]:
        """List the paths of every file that this computer judged or keeps waiting.

        Returns:
            The paths.
        """
        rows = self._own.connection.execute("SELECT path FROM received_file").fetchall()
        return {str(path) for (path,) in rows}

    def files_in(self, state: FileState) -> list[ReceivedFile]:
        """List the files in one state, ordered by path.

        Args:
            state: The state to list.

        Returns:
            The files.
        """
        rows = self._own.connection.execute(
            _FILES_IN_STATE,
            (to_column(state),),
        ).fetchall()
        return [_received(row) for row in rows]

    def file_at(self, path: str) -> ReceivedFile | None:
        """Read the row of one file.

        Args:
            path: The file's path in the cloud store.

        Returns:
            The file, or None when this computer never saw it.
        """
        row = self._own.connection.execute(
            _FILE_AT_PATH,
            (path,),
        ).fetchone()
        return None if row is None else _received(row)

    def waiting_with(self, fingerprint: Fingerprint) -> list[ReceivedFile]:
        """List the files that wait for their stamps and have this fingerprint.

        A copy of a file under another path has the same fingerprint, so the stamps of one
        release every copy (D-597).

        Args:
            fingerprint: The file's fingerprint.

        Returns:
            The files, ordered by path.
        """
        rows = self._own.connection.execute(
            _WAITING_WITH_FINGERPRINT,
            (fingerprint, to_column(FileState.WAITING_FOR_STAMPS)),
        ).fetchall()
        return [_received(row) for row in rows]

    def accepted_with(self, fingerprint: Fingerprint) -> ReceivedFile | None:
        """Give the first accepted file with this fingerprint, if this computer has one.

        Args:
            fingerprint: The file's fingerprint.

        Returns:
            That file, or None when no file with this fingerprint was accepted.
        """
        row = self._own.connection.execute(
            _ACCEPTED_WITH_FINGERPRINT,
            (fingerprint, to_column(FileState.ACCEPTED)),
        ).fetchone()
        return None if row is None else _received(row)

    def carried_stamps(self, fingerprint: Fingerprint, key: ComputerKeyId) -> list[list[str]]:
        """Give the stamps that the accepted files of a file's own key carry for that file.

        A file that went up without two stamps counts once its author's next file carries them
        (D-597), and that next file may reach a computer first. Only a file that the same key
        signed may carry them, whatever key a record's envelope names.

        Args:
            fingerprint: The file's fingerprint.
            key: The key that the file's first line names.

        Returns:
            The stamps of each such record, in arrival order.
        """
        rows = self._own.connection.execute(
            _CARRIED_STAMPS, (to_column(FileState.ACCEPTED), FILE_STAMPS, key, fingerprint)
        ).fetchall()
        carried: list[list[str]] = []
        for (body,) in rows:
            stamps = json.loads(str(body)).get("stamps")
            if isinstance(stamps, list):
                carried.append([text for text in stamps if isinstance(text, str)])
        return carried

    def previous_in_series(
        self, key: ComputerKeyId, folder: str, number: int
    ) -> Fingerprint | None:
        """Give the fingerprint of the file before a file in its key's series, if held.

        Args:
            key: The computer's key.
            folder: The folder of the series.
            number: The place of the file whose predecessor is wanted.

        Returns:
            The predecessor's fingerprint, or None when the predecessor has not arrived; the check
            then skips the rule of the series, and a later task checks the file again when the
            predecessor arrives (UC-10 E14).
        """
        row = self._own.connection.execute(
            "SELECT fingerprint FROM received_file"
            " WHERE file_key = ? AND folder = ? AND number = ? AND fingerprint IS NOT NULL"
            " AND state IN (?, ?) ORDER BY path LIMIT 1",
            (
                key,
                folder,
                number - 1,
                to_column(FileState.ACCEPTED),
                to_column(FileState.WAITING_FOR_STAMPS),
            ),
        ).fetchone()
        return None if row is None else Fingerprint(str(row[0]))

    def note_file(self, file: ReceivedFile) -> None:
        """Write the row of a file, replacing an earlier row of the same path.

        Args:
            file: The file as it stands now.
        """
        with self._own.transaction() as connection:
            connection.execute(_REPLACE_FILE, _file_row(file))

    def settle(
        self,
        file: ReceivedFile,
        records: Sequence[ReadRecord],
        arrived_at: dt.datetime,
        replaced: ReceivedFile | None = None,
    ) -> int:
        """Accept a file and keep its records as arrived, in one transaction.

        The rows of the file and of its records change together, so a power cut leaves the file
        waiting or accepted with every record, never half of them (D-577, D-590). Each record
        that arrives, or arrives earlier than before, counts for nothing until ``judge_acts``
        judges it.

        Args:
            file: The file as it stands, whatever its state was.
            records: The file's records with the fingerprints of their lines.
            arrived_at: The later stamp of the file, which orders its records (D-694).
            replaced: The new row of an accepted copy that this file replaces, since this file's
                stamps give the earlier arrival (D-601); None when it replaces none.

        Returns:
            The number of records that arrived for the first time.
        """
        accepted = ReceivedFile(
            path=file.path,
            key=file.key,
            folder=file.folder,
            number=file.number,
            fingerprint=file.fingerprint,
            state=FileState.ACCEPTED,
            reason=None,
            arrived_at=arrived_at,
            seen_at=file.seen_at,
            content=None,
        )
        fingerprint = accepted.fingerprint
        if fingerprint is None:
            message = "a file settles only after its check gave it a fingerprint"
            raise ValueError(message)
        fresh = 0
        stamp = str(to_column(arrived_at))
        first = _named_by(file)
        if file.content is not None and first is not None:
            # The copy goes first, in its own transaction, so a power cut leaves no accepted file
            # without its copy (D-577, D-267).
            self.held.hold(fingerprint, first, file.content)
        with self._own.transaction() as connection:
            connection.execute(_REPLACE_FILE, _file_row(accepted))
            if replaced is not None:
                connection.execute(_REPLACE_FILE, _file_row(replaced))
            for read in records:
                fresh += _keep_record(connection, read, stamp, fingerprint)
        return fresh

    @property
    def held(self) -> HeldFiles:
        """The bytes of the files that this computer accepted, which no update rebuilds (D-267)."""
        return HeldFiles(self._own)

    def held_files(self) -> list[HeldFile]:
        """List the files that this computer keeps and that still count, each with its whole copies.

        Returns:
            The files, ordered by fingerprint. A file accepted before PACHA kept the bytes of
            accepted files is not among them, nor is a file withdrawn from its series.
        """
        rows = (
            self.held.connection()
            .execute(
                _HELD_FILES,
                (
                    to_column(FileState.ACCEPTED),
                    to_column(FileState.REPEATED),
                    to_column(FileState.REJECTED),
                ),
            )
            .fetchall()
        )
        grouped: dict[str, list[tuple[object, ...]]] = {}
        for row in rows:
            grouped.setdefault(str(row[0]), []).append(tuple(row))
        held: list[HeldFile] = []
        for fingerprint, group in grouped.items():
            _, folder, size, missing, _, _ = group[0]
            kept = [(str(path), FileState(str(state))) for *_, path, state in group if path]
            accepted = tuple(path for path, state in kept if state is FileState.ACCEPTED)
            # A file counts while a row accepts it. An update rebuilds the module's file from the
            # store (S2 of D-1061), so a lost file has no row, and its copy is all that is left.
            if kept and not accepted:
                continue
            held.append(
                HeldFile(
                    fingerprint=Fingerprint(fingerprint),
                    folder=str(folder),
                    size=int(str(size)),
                    paths=tuple(path for path, state in kept if state is not FileState.REJECTED),
                    accepted=accepted,
                    missing=bool(missing),
                )
            )
        return held

    def accept_copy(self, fingerprint: Fingerprint, path: str, seen_at: dt.datetime) -> None:
        """Count a held file's records from a whole copy, before its altered copy is judged again.

        The altered copy loses its accepted row once it is judged, and a record counts only by
        the key of a file that a row accepts (``key_trust``). The whole copy therefore takes an
        accepted row first, with the file's arrival (UC-10 E13.1, E16.1).

        Args:
            fingerprint: The held file's own fingerprint.
            path: The path of the whole copy: one marked repeated, or the repair's upload.
            seen_at: When this computer saw the copy, for an upload that has no row yet.
        """
        with self._own.transaction() as connection:
            row = connection.execute(
                _ACCEPTED_WITH_FINGERPRINT, (fingerprint, to_column(FileState.ACCEPTED))
            ).fetchone()
            if row is None:
                return
            known = connection.execute(_FILE_AT_PATH, (path,)).fetchone()
            seen = seen_at if known is None else _received(known).seen_at
            connection.execute(
                _REPLACE_FILE, _file_row(replace(_received(row), path=path, seen_at=seen))
            )

    def successor_of(self, file: ReceivedFile) -> ReceivedFile | None:
        """Give the accepted file that follows a file in its key's series, if one arrived.

        Args:
            file: A file whose first line was read.

        Returns:
            The accepted file with the next number of the same key and folder, or None.
        """
        if file.key is None or file.folder is None or file.number is None:
            return None
        row = self._own.connection.execute(
            "SELECT path, file_key, folder, number, fingerprint, state, reason, arrived_at,"
            " seen_at, content FROM received_file WHERE file_key = ? AND folder = ?"
            " AND number = ? AND state = ? ORDER BY path LIMIT 1",
            (file.key, file.folder, file.number + 1, to_column(FileState.ACCEPTED)),
        ).fetchone()
        return None if row is None else _received(row)

    def withdraw(self, file: ReceivedFile, reason: str) -> None:
        """Reject an accepted file and take back its records, in one transaction.

        A file that arrived before its predecessor counted without the rule of its series, and
        fails it once the predecessor arrives (UC-10 E14, D-581). A computer that read the two
        files in order rejected it at once, so this one withdraws what the file brought. The
        first record after the file then waits for the arrival check of acts, which judges
        every later record again, since a withdrawn act may have allowed them (D-370, D-694).
        The history's count changes with it, so every module replays (``ArrivalHistory``).

        Args:
            file: The accepted file.
            reason: Why it fails its series.

        Raises:
            ValueError: When the file has no fingerprint or arrival, as no accepted file lacks.
        """
        if file.fingerprint is None or file.arrived_at is None:
            message = "only an accepted file, with its fingerprint and arrival, is withdrawn"
            raise ValueError(message)
        rejected = replace(file, state=FileState.REJECTED, reason=reason, content=None)
        # SQLite commits two files apart, so the count of the records goes first and the copy
        # last: a power cut never takes the records away without the count that replays the
        # modules, and leaves at most a copy that a rejected row names (D-577, C52 of D-1079).
        self.held.note_withdrawn(file.fingerprint)
        with self._own.transaction() as connection:
            connection.execute(_REPLACE_FILE, _file_row(rejected))
            connection.execute(
                "DELETE FROM refused_act WHERE id IN (SELECT id FROM record WHERE file = ?)",
                (file.fingerprint,),
            )
            connection.execute("DELETE FROM record WHERE file = ?", (file.fingerprint,))
            _judge_again_from(connection, str(to_column(file.arrived_at)))
        self.held.forget(file.fingerprint)

    def arrived_among(self, identifiers: Sequence[RecordId]) -> set[RecordId]:
        """Tell which of some records already arrived on this computer, in any file.

        Args:
            identifiers: The records' identifiers.

        Returns:
            The identifiers of those that the record table holds.
        """
        connection = self._own.connection
        return {
            identifier
            for identifier in identifiers
            if connection.execute(
                'SELECT 1 FROM "record" WHERE "id" = ?', (str(identifier),)
            ).fetchone()
            is not None
        }

    def judge_acts(self, acts: ActCheck, holders: Mapping[ComputerKeyId, PersonId]) -> int:
        """Judge every act from the earliest record that waits for its judgement, in one pass.

        The acts after a record may count or not by that record, so the pass judges each later
        record again in arrival order (D-370, D-694). One pass per exchange keeps a first
        exchange linear in its records, whatever order its files came in (QA-4). The verdicts
        change in one transaction, so a power cut leaves every record waiting, never half judged.

        Args:
            acts: The arrival check of each act.
            holders: The holder of each key that the chain of trust names (D-954).

        Returns:
            The number of records whose verdict changed.
        """
        with self._own.transaction() as connection:
            (since,) = connection.execute(_UNJUDGED_FROM, (_NOT_COUNTED, _UNJUDGED)).fetchone()
            if since is None:
                return 0
            return _judge_acts(connection, acts, str(since), holders)

    def missing_files(self) -> list[tuple[ComputerKeyId, str, int]]:
        """Name each file missing from a series: a number below the last one that no file holds.

        A computer names the missing file by its key and number and applies everything else
        (UC-10 E14, D-581).

        Returns:
            The key, the folder and the number of each missing file, in that order.
        """
        rows = self._own.connection.execute(
            "SELECT file_key, folder, number FROM received_file WHERE number IS NOT NULL"
            " AND state IN (?, ?) ORDER BY file_key, folder, number",
            (to_column(FileState.ACCEPTED), to_column(FileState.WAITING_FOR_STAMPS)),
        ).fetchall()
        held: dict[tuple[ComputerKeyId, str], set[int]] = {}
        for key, folder, number in rows:
            held.setdefault((ComputerKeyId(str(key)), str(folder)), set()).add(int(str(number)))
        gaps = [
            (key, folder, number)
            for (key, folder), numbers in held.items()
            for number in range(1, max(numbers))
            if number not in numbers
        ]
        # A file that this computer holds and no longer finds in the store is missing too, the
        # last file of a series included, which no later file names (UC-10 E14.1).
        return sorted(set(gaps) | set(self.held.missing()))

    def misnamed_files(self) -> list[ReceivedFile]:
        """List the accepted files whose name or folder no longer matches their first line.

        PACHA applies such a file in its place by its signed first line, and tells the
        coordinators which files they are (UC-10 E21, D-582).

        Returns:
            The files, ordered by path.
        """
        return [
            file
            for file in self.files_in(FileState.ACCEPTED)
            if file.key is not None
            and file.folder is not None
            and file.number is not None
            and not store_name_matches(file.path, file.folder, file.key, file.number)
        ]

    def log(self, entry: ExchangeEntry) -> None:
        """Add one row to the exchange log.

        Args:
            entry: The exchange that ended.
        """
        with self._own.transaction() as connection:
            connection.execute(
                "INSERT INTO exchange_log (id, computer_key, started_at, finished_at, trigger,"
                " scope, sent_files, sent_records, received_files, received_records, outcome,"
                " reason) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    str(uuid.uuid4()),
                    entry.key,
                    to_column(entry.started_at),
                    to_column(entry.finished_at),
                    to_column(entry.trigger),
                    to_column(entry.scope),
                    entry.sent_files,
                    entry.sent_records,
                    entry.received_files,
                    entry.received_records,
                    to_column(entry.outcome),
                    entry.reason,
                ),
            )

    def last_send(self, key: ComputerKeyId) -> dt.datetime | None:
        """Give the time of the last exchange of this computer that sent a record file.

        The fifteen minutes between two sends count from the start of an exchange, so an upload
        that takes 20 seconds still lets the clock exchange at 10:10 send after one at 9:55
        (UC-10 V1, D-583).

        Args:
            key: This computer's key.

        Returns:
            When that exchange began, or None before this computer's first send.
        """
        row = self._own.connection.execute(
            "SELECT MAX(started_at) FROM exchange_log WHERE computer_key = ? AND sent_files > 0",
            (key,),
        ).fetchone()
        return None if row is None or row[0] is None else dt.datetime.fromisoformat(str(row[0]))

    def last_outcome(self, key: ComputerKeyId) -> ExchangeOutcome | None:
        """Give how this computer's last exchange ended.

        Args:
            key: This computer's key.

        Returns:
            The outcome of the exchange that started last, or None before the first.
        """
        row = self._own.connection.execute(
            "SELECT outcome FROM exchange_log WHERE computer_key = ?"
            " ORDER BY started_at DESC, finished_at DESC LIMIT 1",
            (key,),
        ).fetchone()
        return None if row is None else ExchangeOutcome(str(row[0]))


class ArrivalHistory(ArrivedRecords):
    """The records that arrived on this computer, in arrival order, for the bus (D-694, D-1091)."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file.

        Args:
            own: The module's own file.
        """
        self._own = own

    def after(self, checkpoint: ArrivalKey | None) -> Iterable[Arrival]:
        """List the records that arrived after a checkpoint, in arrival order.

        Args:
            checkpoint: The arrival key to start after, or None to start from the first record.

        Returns:
            The arrived records, each key greater than the one before, up to the first record
            that waits for the arrival check of acts.
        """
        connection = self._own.connection
        (unjudged,) = connection.execute(_UNJUDGED_FROM, (_NOT_COUNTED, _UNJUDGED)).fetchone()
        if checkpoint is None:
            rows = connection.execute(_ALL_RECORDS, (unjudged,)).fetchall()
        else:
            after = (to_column(checkpoint.stamp), str(checkpoint.record), unjudged)
            rows = connection.execute(_RECORDS_AFTER, after).fetchall()
        return [_arrival(row) for row in rows]

    def count_through(self, checkpoint: ArrivalKey) -> int:
        """Count the records that arrived up to a checkpoint, the checkpoint's record included.

        Each record that a withdrawn file took out of the history adds two to every count, so
        every withdrawal raises the count at every checkpoint and every module replays (UC-10
        E14.2, D-585). One per record would only cancel a record that left before the checkpoint.
        For example, file 2 leaves with its one record and nothing lands before a checkpoint at
        10:40: the records alone count 119 where they counted 120, one per record gives 120
        again and no module replays, while two give 121.

        Args:
            checkpoint: The arrival key to count up to.

        Returns:
            The number of arrived records whose key is at most the checkpoint, plus two for each
            withdrawn record.
        """
        row = self._own.connection.execute(
            "SELECT COUNT(*) FROM record WHERE (arrived_at, identifier) <= (?, ?)",
            (to_column(checkpoint.stamp), str(checkpoint.record)),
        ).fetchone()
        return int(row[0]) + 2 * HeldFiles(self._own).withdrawn_records()


class OwnWaitingRecords(WaitingRecords):
    """The records made on this computer that have not arrived yet (D-1091).

    They wait in the outbox, or they went up in a file that still waits for its stamps (D-597).
    """

    def __init__(
        self,
        store: ExchangeStore,
        outbox: RecordOutbox,
        folders: Iterable[SharedFolder],
        key: ComputerKeyId,
    ) -> None:
        """Say where this computer's waiting records are.

        Args:
            store: The exchange's rows.
            outbox: The outbox, which holds the records not yet sent.
            folders: The folders that this computer writes.
            key: This computer's key.
        """
        self._store = store
        self._outbox = outbox
        self._folders = tuple(folders)
        self._key = key

    def waiting(self) -> Iterable[WaitingRecord]:
        """List the waiting records, in the order this computer made them.

        Each record takes the fingerprint of the line that the outbox stored, or of its line in
        the file that waits, never of a line written again (D-1092).

        Returns:
            The records, each without a verdict.
        """
        found: dict[RecordId, WaitingRecord] = {}
        for folder in self._folders:
            for line in self._outbox.lines_for(folder):
                read = ReadRecord.read(line)
                found[read.record.identifier] = WaitingRecord(read.record, read.fingerprint)
        for file in self._store.files_in(FileState.WAITING_FOR_STAMPS):
            if file.key == self._key and file.content is not None:
                for line in record_lines_of(file.content):
                    read = ReadRecord.read(line)
                    found.setdefault(
                        read.record.identifier, WaitingRecord(read.record, read.fingerprint)
                    )
        return sorted(found.values(), key=lambda item: (item.record.time, item.record.identifier))


def _keep_record(
    connection: sqlite3.Connection, read: ReadRecord, stamp: str, file: Fingerprint
) -> int:
    # The copy with the earliest stamp counts (D-601, UC-10 E12), so a later copy changes nothing
    # and an earlier one replaces the row. The row counts for nothing until the arrival check of
    # acts judges it, so a power cut before the judgement lets no act count unjudged (D-577).
    record = read.record
    identifier = str(record.identifier)
    before = connection.execute(
        "SELECT arrived_at FROM record WHERE id = ?", (identifier,)
    ).fetchone()
    if before is not None and str(before[0]) <= stamp:
        return 0
    connection.execute(
        _REPLACE_RECORD,
        (
            identifier,
            identifier,
            record.type,
            record.version,
            str(record.author),
            record.key,
            to_column(record.time),
            None if record.superseded_record is None else str(record.superseded_record),
            # The body keeps the JSON values and the key order of the record's line, so the
            # record reads back as its line (D-1092). A column form would write a boolean as 0
            # and sort the keys, and the strict body models would then refuse a replayed
            # founding whose «join_code» reads 0 in place of false (D-1091).
            json.dumps(record.body, separators=(",", ":"), ensure_ascii=False),
            _NOT_COUNTED,
            _UNJUDGED,
            stamp,
            file,
            # The line's own fingerprint goes with the record, since the bus hands it to the
            # handlers that keep it and a replay reads it from here (D-1092, D-1091).
            read.fingerprint,
        ),
    )
    if before is None:
        return 1
    connection.execute("DELETE FROM refused_act WHERE id = ?", (identifier,))
    return 0


def _named_by(file: ReceivedFile) -> tuple[ComputerKeyId, str, int] | None:
    """Give the key, the folder and the number that a file's first line names, if it was read."""
    if file.key is None or file.folder is None or file.number is None:
        return None
    return (file.key, file.folder, file.number)


def _judge_again_from(connection: sqlite3.Connection, stamp: str) -> None:
    # The pass of the arrival check of acts starts at the first record that waits for it and
    # judges every later one, so one such record suffices (D-370). Its refused act goes with its
    # verdict, as when a record arrives again (_keep_record).
    row = connection.execute(
        "SELECT id FROM record WHERE arrived_at >= ? ORDER BY arrived_at, identifier LIMIT 1",
        (stamp,),
    ).fetchone()
    if row is None:
        return
    connection.execute("DELETE FROM refused_act WHERE id = ?", (row[0],))
    connection.execute(
        "UPDATE record SET verdict = ?, reason = ? WHERE id = ?", (_NOT_COUNTED, _UNJUDGED, row[0])
    )


def _judge_acts(
    connection: sqlite3.Connection,
    acts: ActCheck,
    since: str,
    holders: Mapping[ComputerKeyId, PersonId],
) -> int:
    # The key that signed each record's file judges the record, never the key that its
    # envelope names (UC-10 E15, E18). Settling writes a file's row with its records, so the
    # file that carried each record is accepted.
    signers = {
        str(fingerprint): ComputerKeyId(str(key))
        for fingerprint, key in connection.execute(
            _SIGNING_KEYS, (to_column(FileState.ACCEPTED),)
        ).fetchall()
    }
    # The membership that the acts read comes from the counted records that arrived before the
    # earliest record to judge, and each later record is judged in arrival order (D-370, D-694).
    # The rows stream from SQLite's sort, so a season never sits in memory whole (QA-4).
    types = json.dumps(sorted(acts.types))
    earlier = [
        ArrivedAct(_arrival(row[:-1]), signers[str(row[-1])])
        for row in connection.execute(_RECORDS_BEFORE, (since, _COUNTS, types)).fetchall()
    ]
    # Each row passed the record's checks when its line was read (ReadRecord.read), so the pass
    # builds it again unchecked; a second check of every row would double the pass (QA-4).
    arriving = (
        ArrivedAct(_arrival(row[:-1], checked=False), signers[str(row[-1])])
        for row in connection.execute(_RECORDS_FROM, (since,))
    )
    changed = 0
    for act, refusal in acts.judge(earlier, arriving, holders):
        record = act.arrival.record
        words = None if refusal is None else refusal.words
        verdict = Verdict.COUNTS if refusal is None else Verdict.NOT_COUNTED
        if (record.verdict, record.reason) == (verdict, words):
            continue
        changed += 1
        identifier = str(record.identifier)
        connection.execute(
            "UPDATE record SET verdict = ?, reason = ? WHERE id = ?",
            (_COUNTS if refusal is None else _NOT_COUNTED, words, identifier),
        )
        # The refused act keeps its cause, which the coordinators' list shows apart from the
        # acts that they may count (UC-10 E18, E23). Only a judged record that did not count
        # has such a row, since keeping a record removes its row.
        if record.verdict is Verdict.NOT_COUNTED and record.reason != _UNJUDGED:
            connection.execute("DELETE FROM refused_act WHERE id = ?", (identifier,))
        if refusal is not None:
            connection.execute(
                "INSERT INTO refused_act (id, record, reason) VALUES (?, ?, ?)",
                (identifier, identifier, refusal.reason.value),
            )
    return changed


def _file_row(file: ReceivedFile) -> tuple[object, ...]:
    return (
        file.path,
        file.key,
        file.folder,
        file.number,
        file.fingerprint,
        to_column(file.state),
        file.reason,
        None if file.arrived_at is None else to_column(file.arrived_at),
        to_column(file.seen_at),
        None if file.content is None else file.content.decode("utf-8"),
    )


def _received(row: Sequence[object]) -> ReceivedFile:
    (path, key, folder, number, fingerprint, state, reason, arrived, seen, content) = row
    return ReceivedFile(
        path=str(path),
        key=None if key is None else ComputerKeyId(str(key)),
        folder=None if folder is None else str(folder),
        number=None if number is None else int(str(number)),
        fingerprint=None if fingerprint is None else Fingerprint(str(fingerprint)),
        state=FileState(str(state)),
        reason=None if reason is None else str(reason),
        arrived_at=None if arrived is None else dt.datetime.fromisoformat(str(arrived)),
        seen_at=dt.datetime.fromisoformat(str(seen)),
        content=None if content is None else str(content).encode("utf-8"),
    )


def _arrival(row: Sequence[object], *, checked: bool = True) -> Arrival:
    record = _stored_record(row[:10], checked=checked)
    stamp = dt.datetime.fromisoformat(str(row[10]))
    return Arrival(ArrivalKey(stamp, record.identifier), record, Fingerprint(str(row[11])))


def _stored_record(row: Sequence[object], *, checked: bool) -> Record:
    (identifier, kind, version, author, key, time, superseded, body, verdict, reason) = row
    make = Record if checked else Record.model_construct
    return make(
        identifier=RecordId(uuid.UUID(str(identifier))),
        type=str(kind),
        version=int(str(version)),
        author=PersonId(uuid.UUID(str(author))),
        key=ComputerKeyId(str(key)),
        time=dt.datetime.fromisoformat(str(time)),
        superseded_record=None if superseded is None else RecordId(uuid.UUID(str(superseded))),
        body=json.loads(str(body)),
        verdict=Verdict(str(verdict)),
        reason=None if reason is None else str(reason),
    )
