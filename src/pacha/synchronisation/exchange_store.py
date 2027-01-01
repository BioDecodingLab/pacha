"""What an exchange keeps in the module's own file: received files, arrived records and its log.

The record files are the truth, and this file is a read model that PACHA rebuilds from them
(D-265, D-1057). Four tables hold what the design leaves to the code (D-583, D-694):

- ``received_file`` holds each file that this computer listed in the cloud store, with its place
  in its key's series and its state: accepted, rejected, waiting for its stamps or for its key, or
  left unread for its format. A waiting file keeps its lines, so a later exchange applies it
  without a download. A file left unread keeps its path and its format number alone.
- ``record`` holds each record that arrived, with the verdict of its arrival check, the later
  stamp of the file that carried it and the fingerprint of its line in that file (D-1092). The
  shared kernel's bus reads these rows in arrival order (D-1091).
- ``exchange_log`` holds one row for each exchange, which tells when this computer last sent.
- ``brought_file`` names the exchange that brought each accepted file. Annotation asks it for the
  exchange of a record, so that the report lists the fields that the exchange changed (D-1114).

The bytes of each accepted file live in a file of their own, which no update rebuilds
(``held_files``, D-267).

A record that came in two files keeps the copy with the earlier stamp, whichever file this
computer read first, since the copy with the earliest stamp counts (D-601, UC-10 E12). A copy
with other content under the same identifier goes to ``reused_record``, marked as a reused
identifier, and the bus hands it only to the shell's notices (D-583, UC-10 E17). A copy that
loses the count, or moves to an earlier stamp, leaves a row in ``vacated_place`` at its former
place. The count of arrivals up to every later checkpoint then grows, so each subscriber that
went past the copy replays and counts what a computer that read the files in another order
counts (C52 of D-1079).

A version of an observation field may arrive before the version that it replaces. The arrival
check of acts then lets it wait (UC-10 E5), and the history lists it as a place that no handler
hears. Once the replaced version is judged, a vacated place makes each subscriber that went past
the waiting one replay and hear it.

A refused act that a coordinator's decision counts also leaves its place vacant, and the history
lists it at the arrival of the decision (``late_counts``, CE-7).

An answer copy brings the answer that it carries into the history, at the place where the answer
itself arrived, or at the arrival of the decision that counted a late one (``answer_copies``). The
answer counts from its original while this computer holds one, and otherwise from the first copy
that counts. A later record that reuses the answer's identifier with other content loses to that
copy, as it loses to the original on a computer that holds it (UC-10 E17.2, ``overtaken_records``).
A record that a coordinator's act blanked leaves the history, so a carried answer then counts from
its copy (``blankings``, D-953).

A record's row names one file, and ``resent_record`` names each other accepted file that holds the
record with a text. An act judges each file by its own folder, so a line may lose its body in one
file while the record's own file keeps the text, its place in the history and its vote.
``blanked_record`` therefore names a line together with its file, and the statements of the history
read both. Each row holds the body that its own file holds.
"""

# pylint: disable=too-many-lines  # One transaction writes several tables of the exchange, so their statements stay together (D-577).

import datetime as dt
import hashlib
import heapq
import json
import sqlite3
import uuid
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, field, replace
from enum import Enum, StrEnum, auto
from typing import Final, Self

from pacha.shared_kernel.bus import (
    Arrival,
    ArrivedRecords,
    ReusedCopy,
    WaitingRecord,
    WaitingRecords,
)
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import SynchronisationScope, SynchronisationTrigger
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId, RecordId
from pacha.shared_kernel.records import Record, Verdict, decode_record, fingerprint_of
from pacha.shared_kernel.services import RecordOutbox
from pacha.shared_kernel.values import ArrivalKey, Fingerprint
from pacha.synchronisation.act_check import AWAITS_VERSION, ActCheck, ActRefusal, ArrivedAct
from pacha.synchronisation.answer_copies import (
    forget_answer_rows,
    keep_answer_rows,
    note_answered_fields,
    note_fields_of_decisions,
)
from pacha.synchronisation.blanked_lines import (
    ListedLine,
    blank_records,
    blank_unchecked,
    listed_lines_of,
)
from pacha.synchronisation.blanking_rows import (
    forget_resent_row,
    keep_blanked_row,
    keep_blanking_rows,
    keep_resent_row,
)
from pacha.synchronisation.file_parts import (
    first_line_of,
    last_line_of,
    record_lines_of,
    store_name_matches,
)
from pacha.synchronisation.held_files import HeldFile, HeldFiles
from pacha.synchronisation.late_counts import count_decided, refuse_again
from pacha.synchronisation.records import COMPUTER_KEY_REVOCATION, FILE_STAMPS, WITNESS_RECORD
from pacha.synchronisation.restricted_fields import OBSERVATION_FIELD


class FileState(StrEnum):
    """Where a received file stands.

    A file counts only once its signed last line has arrived whole (D-590), its signature and
    place in its series check out (D-581), and a proof fixes its arrival: two notaries' stamps
    (D-371), one stamp until the second comes (UC-10 E11.2), or a coordinator's valid witness
    (D-908). A file without a proof waits for its stamps. A byte-for-byte copy of an accepted
    file stays marked repeated and adds nothing (D-601). A file with a record that lost its body
    waits for the act that took it (UC-10 V7.5, D-987). A file in a format of a newer version of
    PACHA has no verdict and stays left unread until the update (UC-10 E6, D-592).
    """

    ACCEPTED = "accepted"
    REJECTED = "rejected"
    REPEATED = "repeated"
    WAITING_FOR_STAMPS = "waiting for stamps"
    WAITING_FOR_KEY = "waiting for key"
    WAITING_FOR_ACT = "waiting for act"
    LEFT_UNREAD = "left unread"


class Dating(StrEnum):
    """What dates an accepted file when two stamps alone do not (UC-10 E11.2, E11.4, D-908).

    The row keeps the mark in its reason. Each exchange checks again the witness of a file marked
    ``WITNESSED`` or ``WITNESS_BEFORE_STAMPS``, so a file whose witness stops counting, or leaves
    with the file that carried it, falls back to its stamps or waits again (D-694). The lone
    stamp of a file marked ``ONE_STAMP`` sits in the file's own bytes and cannot leave. A file
    marked ``WITNESSED`` or ``ONE_STAMP`` counts provisionally: its author still obtains the
    stamps, its next file carries them (D-597), and every coordinator hears of it after a day
    (D-599).
    """

    WITNESSED = "the file counts from a coordinator's witness, without its stamps"
    ONE_STAMP = "the file counts provisionally from its one stamp, marked stamp pending"
    WITNESS_BEFORE_STAMPS = "the file counts from a coordinator's witness made before its stamps"


# A file that waits for its stamps or for an act passed its own check, so it holds its place in the
# series of its key (UC-10 E11.1, E14.2).
_IN_SERIES: Final = (
    FileState.ACCEPTED.value,
    FileState.WAITING_FOR_STAMPS.value,
    FileState.WAITING_FOR_ACT.value,
)
_BY_WITNESS: Final = (Dating.WITNESSED, Dating.WITNESS_BEFORE_STAMPS)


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
        path: The file's path from «PACHA · name».
        key: The computer's key that its first line names, or None when the line does not read.
        folder: The folder that its first line names, or None when the line does not read.
        number: Its place in its key's series, or None when the line does not read.
        fingerprint: Its own fingerprint, once the check passed it.
        state: Where the file stands.
        reason: Why the file was rejected, waits or is left unread. An accepted file has none,
            unless something other than two stamps dates it (``Dating``).
        arrived_at: When the file counts from: the later of two stamps, an earlier valid
            witness, or a lone stamp (D-908, UC-10 E11.2); None while the file has no proof.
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

    @property
    def dating(self) -> Dating | None:
        """What dates an accepted file besides two stamps, or None for any other file."""
        if self.state is not FileState.ACCEPTED or self.reason is None:
            return None
        try:
            return Dating(self.reason)
        except ValueError:
            return None

    @property
    def provisional(self) -> Dating | None:
        """Why an accepted file counts before two stamps prove it, or None once they do."""
        dating = self.dating
        return None if dating is Dating.WITNESS_BEFORE_STAMPS else dating


@dataclass(frozen=True, slots=True)
class UnstampedRecord:
    """A record in a file that waits for its stamps, with the key that signed the file.

    Whoever writes a record chooses the author and the key that its envelope names. Only the file's
    key tells who signed it (D-954).

    Attributes:
        signed_by: The key that signed the file.
        record: The record.
    """

    signed_by: ComputerKeyId
    record: Record


@dataclass(frozen=True, slots=True)
class CarriedWitness:
    """A witness record as a received file carries it (D-908).

    Attributes:
        author: The person whose computer signed the witness.
        key: The key that the record's envelope names.
        body: The record's body, which ``witnesses.SignedWitness`` reads.
        signed_by: The key that signed the file that carries the record.
        witnessed_by: The key that signed the witnessed file, or None when this computer holds
            no such file.
        counts: Whether the record itself counts: the arrival check of acts passed it, or its
            file waits for its stamps and no counted revocation names that file's key (D-603).
    """

    author: PersonId
    key: ComputerKeyId
    body: Mapping[str, object]
    signed_by: ComputerKeyId
    witnessed_by: ComputerKeyId | None
    counts: bool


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
        identifier: The row's identifier, which the row keeps when the exchange writes it again.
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
    identifier: uuid.UUID = field(default_factory=uuid.uuid4)

    @classmethod
    def begun(
        cls,
        key: ComputerKeyId,
        started_at: dt.datetime,
        trigger: SynchronisationTrigger,
        scope: SynchronisationScope,
    ) -> Self:
        """Give the row of an exchange that has not ended, which reads as stopped.

        A power cut or an error of the database lets an exchange write no end. This row then tells
        the next exchange that some files may not have arrived here (D-577, QA-0).

        Args:
            key: This computer's key.
            started_at: When the exchange began, by the trusted clock.
            trigger: What started it.
            scope: Whether it carries media too.

        Returns:
            The row, which counts no file and no record yet.
        """
        return cls(
            key=key,
            started_at=started_at,
            finished_at=started_at,
            trigger=trigger,
            scope=scope,
            sent_files=0,
            sent_records=0,
            received_files=0,
            received_records=0,
            outcome=ExchangeOutcome.STOPPED,
            reason=_NO_END,
        )


# The reason of a kept record until the arrival check of acts judges it. Its verdict reads not
# counted meanwhile, so an act never counts unjudged (D-370).
UNJUDGED: Final = "the arrival check of acts has not judged it yet"
"""The reason of a record that arrived and waits for the arrival check of acts (D-370)."""
# The reason of a misplaced copy, which a coordinator's computer removes when the copy lies in a
# folder with wider readers than its own (UC-10 E22.1, D-970).
OTHER_FOLDER: Final = "the file's first line names another folder than the one that holds it"
# The reason of a further copy that kept a text which an act took from its record. A coordinator's
# computer removes it from any folder (UC-10 E17.3, D-987).
HOLDS_TAKEN_TEXT: Final = "the copy holds the text of a record that a coordinator's act took away"
COPY_LEAVES: Final = frozenset({OTHER_FOLDER, HOLDS_TAKEN_TEXT})
"""The reasons of the rejected copies that a coordinator's computer may remove (UC-10 E17, E22)."""
# The reason that the log keeps of an exchange that wrote no end (``ExchangeEntry.begun``).
_NO_END: Final = "a power cut or an error ended the exchange before it logged its end"
_UNJUDGED: Final = UNJUDGED
_COUNTS: Final = Verdict.COUNTS.value
_NOT_COUNTED: Final = Verdict.NOT_COUNTED.value

# The statements are whole literals, with no text joined in, so that no outside value can reach
# them; every value travels as a parameter.
_FILES_IN_STATE: Final = (
    "SELECT path, file_key, folder, number, fingerprint, state, reason, arrived_at, seen_at,"
    " content FROM received_file WHERE state = ? ORDER BY path"
)
_FILES_BY_WITNESS: Final = (
    "SELECT path, file_key, folder, number, fingerprint, state, reason, arrived_at, seen_at,"
    " content FROM received_file WHERE state = ? AND reason IN (?, ?) ORDER BY path"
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
# The witness records of the accepted files, with the key that signed each file, the key that
# signed the witnessed file and the record's verdict (D-908, D-603).
_ACCEPTED_WITNESSES: Final = (
    "SELECT record.author, record.key, record.body, received_file.file_key,"
    " (SELECT witnessed.file_key FROM received_file AS witnessed"
    " WHERE witnessed.fingerprint = json_extract(record.body, '$.file')"
    " AND witnessed.file_key IS NOT NULL LIMIT 1), record.verdict = ?"
    " FROM record JOIN received_file ON received_file.fingerprint = record.file"
    " AND received_file.state = ? WHERE record.type = ?"
    " ORDER BY record.arrived_at, record.identifier"
)
_KEY_OF_FILE: Final = (
    "SELECT file_key FROM received_file WHERE fingerprint = ? AND file_key IS NOT NULL LIMIT 1"
)
_REVOKED_KEY: Final = (
    "SELECT 1 FROM record WHERE type = ? AND verdict = ?"
    " AND json_extract(body, '$.computer_key') = ? LIMIT 1"
)
# The records of a type in the files that carry one mark, such as that of a lone stamp. Only an
# accepted file carries one (``Dating``).
_BODIES_IN_FILES_MARKED: Final = (
    "SELECT record.body FROM record JOIN received_file ON received_file.fingerprint = record.file"
    " WHERE record.type = ? AND received_file.reason = ?"
)
# A held file's paths are those of the rows that hold it whole: the accepted file and each copy
# marked repeated. A rejected row of the same fingerprint holds no whole copy. Such a row shows a
# file withdrawn from its series (UC-10 E14.2, D-581), or a copy whose stamps were removed or
# give a later arrival, so that its records would count later (UC-10 E16, D-601).
_HELD_FILES: Final = (
    "SELECT held_file.fingerprint, held_file.folder, length(held_file.content),"
    " held_file.missing, received_file.path, received_file.state FROM held.held_file AS held_file"
    " LEFT JOIN received_file ON received_file.fingerprint = held_file.fingerprint"
    " AND received_file.state IN (?, ?, ?) ORDER BY held_file.fingerprint, received_file.path"
)
# The statement names no «unread_format», so the row that replaces a file left unread holds none.
# A judged file that kept the number would pass for one left unread, and every later exchange would
# read it again and judge it anew (UC-10 E6.2).
_REPLACE_FILE: Final = (
    "INSERT OR REPLACE INTO received_file (path, file_key, folder, number, fingerprint, state,"
    " reason, arrived_at, seen_at, content, content_sha256)"
    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
)
# An exchange writes its row before it receives a file, so the row written last is the exchange that
# accepts the file now. A file accepted again stays with the exchange that brought it first, and a
# store with no exchange logged notes nothing.
_NOTE_BROUGHT: Final = (
    "INSERT OR IGNORE INTO brought_file (file, exchange)"
    " SELECT ?, id FROM exchange_log ORDER BY rowid DESC LIMIT 1"
)
# What a backup copies of each file that waits (``held_files.HeldCopyReader``). The text comes as
# bytes, since one that the disk damaged may not read as UTF-8.
_WAITING_FOR_BACKUPS: Final = (
    "SELECT path, folder, CAST(COALESCE(blanked_content, content) AS BLOB), content_sha256"
    " FROM received_file WHERE content_sha256 IS NOT NULL"
)
_BLANK_WAITING: Final = (
    "UPDATE received_file SET blanked_content = CAST(? AS TEXT), content_sha256 = ? WHERE path = ?"
)
# What a backup copies of each accepted file.
_ACCEPTED_FOR_BACKUPS: Final = (
    "SELECT fingerprint, folder, COALESCE(blanked_content, content), content_sha256"
    " FROM held.held_file"
)
# Every line that arrived under the identifiers of some records. Another text may have come under
# one of them (UC-10 E17.2), and an act on the record takes that text too.
_LINES_UNDER: Final = (
    "SELECT line FROM record WHERE id IN (SELECT value FROM json_each(?1))"
    " UNION SELECT line FROM reused_record WHERE identifier IN (SELECT value FROM json_each(?1))"
)
_BLANK_ACCEPTED: Final = (
    "UPDATE held.held_file SET blanked_content = ?, content_sha256 = ? WHERE fingerprint = ?"
)
_LEAVE_UNREAD: Final = (
    "INSERT OR REPLACE INTO received_file (path, state, reason, seen_at, unread_format)"
    " VALUES (?, ?, ?, ?, ?)"
)
_LEFT_UNREAD_IN: Final = (
    "SELECT path FROM received_file WHERE unread_format IN (SELECT value FROM json_each(?))"
)
_NEWER_FORMAT: Final = (
    "a newer version of PACHA wrote the file in a format that this one cannot read"
)
# The bus reads the records before the first one that the arrival check of acts has still to
# judge, so no module handles a verdict that a later judgement changes (D-370, C52 of D-1079).
_ALL_RECORDS: Final = (
    "SELECT identifier, type, version, author, key, time, superseded_record, body, verdict,"
    " reason, arrived_at, line FROM record WHERE (?1 IS NULL OR arrived_at < ?1)"
    " AND (line, file) NOT IN (SELECT line, file FROM blanked_record)"
    " ORDER BY arrived_at, identifier"
)
_RECORDS_AFTER: Final = (
    "SELECT identifier, type, version, author, key, time, superseded_record, body, verdict,"
    " reason, arrived_at, line FROM record WHERE (arrived_at, identifier) > (?1, ?2)"
    " AND (?3 IS NULL OR arrived_at < ?3)"
    " AND (line, file) NOT IN (SELECT line, file FROM blanked_record)"
    " ORDER BY arrived_at, identifier"
)
_UNJUDGED_FROM: Final = "SELECT MIN(arrived_at) FROM record WHERE verdict = ? AND reason = ?"
# A row without a fingerprint never matches a sent file, and a file that waits for the act on a
# blanked record gives its records to neither list (``ExchangeStore.read_back``, UC-10 V7.5).
_NOT_READ_BACK: Final = (
    "SELECT 1 FROM json_each(?) WHERE value NOT IN (SELECT fingerprint FROM received_file"
    " WHERE fingerprint IS NOT NULL AND state <> ?) LIMIT 1"
)
# The versions of a field that arrived before an instant and before the version that each one
# replaces, with the arrival of both, the latest first.
_OVERTAKING_VERSIONS: Final = (
    "SELECT version.arrived_at, replaced.arrived_at FROM record AS version"
    " JOIN record AS replaced ON replaced.id = version.superseded_record"
    " WHERE version.type = ? AND version.arrived_at < ?"
    " AND replaced.arrived_at > version.arrived_at ORDER BY version.arrived_at DESC"
)
# The refused versions of a field come too, since a version that builds on a refused one does not
# wait for it. A version that waits stays out, as if it had not arrived. A late act comes marked,
# since a decision among the acts to judge may count it (CE-7).
_RECORDS_BEFORE: Final = (
    "SELECT identifier, type, version, author, key, time, superseded_record, body, verdict,"
    " reason, arrived_at, line, file, EXISTS (SELECT 1 FROM refused_act"
    " WHERE refused_act.id = record.id AND refused_act.coordinator_may_count = 1) AS late"
    " FROM record WHERE arrived_at < ?1 AND type IN (SELECT value FROM json_each(?3))"
    " AND (verdict = ?2 OR (type = ?4 AND reason <> ?5) OR late) ORDER BY arrived_at, identifier"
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
_ADD_REUSED: Final = (
    "INSERT INTO reused_record (line, identifier, type, version, author, key, time,"
    " superseded_record, body, arrived_at, file) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
)
_MOVE_TO_REUSED: Final = (
    "INSERT OR REPLACE INTO reused_record (line, identifier, type, version, author, key, time,"
    " superseded_record, body, arrived_at, file) SELECT line, identifier, type, version, author,"
    " key, time, superseded_record, body, arrived_at, file FROM record WHERE id = ?"
)
# Each reused copy names the file of the copy that counts and its own file by their paths in the
# cloud store, an accepted file first, so a coordinator finds both (UC-10 E17).
_REUSED_AFTER: Final = (
    "SELECT reused.identifier, reused.type, reused.version, reused.author, reused.key,"
    " reused.time, reused.superseded_record, reused.body, ?4, ?5, reused.arrived_at, reused.line,"
    " COALESCE((SELECT path FROM received_file WHERE fingerprint = record.file"
    " ORDER BY state <> ?6, path LIMIT 1), record.file),"
    " COALESCE((SELECT path FROM received_file WHERE fingerprint = reused.file"
    " ORDER BY state <> ?6, path LIMIT 1), reused.file)"
    " FROM reused_record AS reused JOIN record ON record.id = reused.identifier"
    " WHERE (?1 IS NULL OR (reused.arrived_at, reused.identifier) > (?1, ?2))"
    " AND (?3 IS NULL OR reused.arrived_at < ?3)"
    " ORDER BY reused.arrived_at, reused.identifier, reused.line"
)
# A vacated place carries the record that counts now under its identifier, which no handler hears.
_VACATED_AFTER: Final = (
    "SELECT record.identifier, record.type, record.version, record.author, record.key,"
    " record.time, record.superseded_record, record.body, record.verdict, record.reason,"
    " place.arrived_at, record.line"
    " FROM vacated_place AS place JOIN record ON record.id = place.identifier"
    " WHERE (?1 IS NULL OR (place.arrived_at, place.identifier) > (?1, ?2))"
    " AND (?3 IS NULL OR place.arrived_at < ?3)"
    " ORDER BY place.arrived_at, place.identifier, place.number"
)
# The bus reads a copy's answer once the arrival check judged the copy, so no module hears an answer
# that the check has still to refuse (D-370). Every carried row gives one arrival at the answer's
# own place, or at the arrival of the decision that counted a late answer. No handler hears it when
# the copy does not count, when another copy comes first or when the record table holds the
# identifier in a record that no copy overtakes. Of the copies of one line, the last to arrive
# speaks among those that state the arrival of a decision, since its writer knew the most decisions
# (``answer_moves``). A copy gains or loses the count only when some record lands before it or
# leaves, or when a copy that states another arrival lands, which vacates its place. A module that
# finished its last pass lies past the copy, so each case changes the count of its arrivals and the
# module replays (C52 of D-1079). The replay rests on a copy that states its answer's true place,
# which comes before its own. A false copy that states a later one may gain the count while a
# stopped module lies before that place, and the module then hears the answer there with no replay.
_CARRIED_AFTER: Final = (
    "SELECT carried.identifier, carried.type, carried.version, carried.author, carried.key,"
    " carried.time, carried.superseded_record, carried.body, ?4, NULL,"
    " COALESCE(carried.counted_from, carried.arrived_at),"
    " carried.line, carried.counted_from IS NOT NULL, copy.verdict <> ?4"
    " OR EXISTS (SELECT 1 FROM record AS original WHERE original.id = carried.identifier"
    " AND (original.line, original.file) NOT IN (SELECT line, file FROM blanked_record)"
    " AND original.id NOT IN (SELECT value FROM json_each(?5)))"
    " OR EXISTS (SELECT 1 FROM carried_answer AS other"
    " JOIN record AS twin ON twin.id = other.copy AND twin.verdict = ?4"
    " WHERE other.identifier = carried.identifier"
    " AND ((other.arrived_at, other.line) < (carried.arrived_at, carried.line)"
    " OR (other.arrived_at, other.line) = (carried.arrived_at, carried.line)"
    " AND (other.counted_from IS NOT NULL, twin.arrived_at, twin.id)"
    " > (carried.counted_from IS NOT NULL, copy.arrived_at, copy.id))) AS silent"
    " FROM carried_answer AS carried JOIN record AS copy ON copy.id = carried.copy"
    " WHERE (?1 IS NULL"
    " OR (COALESCE(carried.counted_from, carried.arrived_at), carried.identifier) > (?1, ?2))"
    " AND (?3 IS NULL OR (copy.arrived_at < ?3"
    " AND COALESCE(carried.counted_from, carried.arrived_at) < ?3))"
    " ORDER BY COALESCE(carried.counted_from, carried.arrived_at), carried.identifier, silent,"
    " carried.line, carried.copy"
)
# Of two records with one identifier and other content, the one that arrived first counts, and two
# with one stamp count by their lines (UC-10 E17.2, ``_keep_record``). The first copy that counts
# gives the answer's line and arrival here. A record with the answer's own line is the original,
# which no copy overtakes, whatever arrival it has. The two files are those of the copy and of the
# overtaken record, which the coordinators' notice names.
_OVERTAKEN: Final = (
    "SELECT record.id,"
    " (SELECT MIN(path) FROM received_file WHERE fingerprint = copy.file AND state = ?3),"
    " (SELECT MIN(path) FROM received_file WHERE fingerprint = record.file AND state = ?3)"
    " FROM carried_answer AS carried"
    " JOIN record AS copy ON copy.id = carried.copy AND copy.verdict = ?1"
    " JOIN record ON record.id = carried.identifier"
    " WHERE record.line <> carried.line"
    " AND (carried.arrived_at, carried.line) < (record.arrived_at, record.line)"
    " AND (?2 IS NULL OR copy.arrived_at < ?2)"
    " AND NOT EXISTS (SELECT 1 FROM carried_answer AS other"
    " JOIN record AS twin ON twin.id = other.copy AND twin.verdict = ?1"
    " WHERE other.identifier = carried.identifier AND (other.arrived_at, other.line, other.copy)"
    " < (carried.arrived_at, carried.line, carried.copy))"
)
# A late act that a coordinator counted stands at the arrival of her decision. No handler hears it
# there when another copy of the record comes first (``_OVERTAKEN``).
_LATE_AFTER: Final = (
    "SELECT record.identifier, record.type, record.version, record.author, record.key,"
    " record.time, record.superseded_record, record.body, record.verdict, record.reason,"
    " late_count.counted_from, record.line"
    " FROM late_count JOIN record ON record.id = late_count.id"
    " WHERE (?1 IS NULL OR (late_count.counted_from, late_count.id) > (?1, ?2))"
    " AND (?3 IS NULL OR late_count.counted_from < ?3)"
    " AND (record.line, record.file) NOT IN (SELECT line, file FROM blanked_record)"
    " ORDER BY late_count.counted_from, late_count.id"
)
_VACATE: Final = "INSERT INTO vacated_place (arrived_at, identifier) VALUES (?, ?)"
# The count takes a carried answer once its copy is judged, as the list above does.
_COUNT_THROUGH: Final = (
    "SELECT (SELECT COUNT(*) FROM record WHERE (arrived_at, identifier) <= (?1, ?2)"
    " AND (line, file) NOT IN (SELECT line, file FROM blanked_record))"
    " + (SELECT COUNT(*) FROM reused_record WHERE (arrived_at, identifier) <= (?1, ?2))"
    " + (SELECT COUNT(*) FROM vacated_place WHERE (arrived_at, identifier) <= (?1, ?2))"
    " + (SELECT COUNT(*) FROM carried_answer AS carried"
    " JOIN record AS copy ON copy.id = carried.copy"
    " WHERE (COALESCE(carried.counted_from, carried.arrived_at), carried.identifier) <= (?1, ?2)"
    " AND (?3 IS NULL OR copy.arrived_at < ?3))"
    " + (SELECT COUNT(*) FROM late_count JOIN record ON record.id = late_count.id"
    " WHERE (late_count.counted_from, late_count.id) <= (?1, ?2)"
    " AND (record.line, record.file) NOT IN (SELECT line, file FROM blanked_record))"
)
_LATE_COUNTED: Final = "SELECT id FROM late_count"
_LATE_AMONG: Final = (
    "SELECT COUNT(*) FROM late_count JOIN record ON record.id = late_count.id"
    " WHERE record.line IN (SELECT value FROM json_each(?))"
)
# A withdrawal takes out the copies that its file brought and every vacated place of their
# identifiers, so no vacated place stays without the record that the history lists it with.
_BROUGHT_BY: Final = (
    "SELECT id FROM record WHERE file = ?1 UNION SELECT identifier FROM reused_record"
    " WHERE file = ?1"
)
_LEAVING: Final = (
    "SELECT (SELECT COUNT(*) FROM record WHERE file = ?1)"
    " + (SELECT COUNT(*) FROM reused_record WHERE file = ?1)"
    " + (SELECT COUNT(*) FROM vacated_place WHERE identifier IN (SELECT value FROM json_each(?2)))"
    " + (SELECT COUNT(*) FROM carried_answer WHERE copy IN (SELECT id FROM record"
    " WHERE file = ?1))"
)
_KEPT_ACCEPTED: Final = (
    "SELECT held_file.fingerprint, held_file.content, MIN(received_file.arrived_at)"
    " FROM held.held_file AS held_file JOIN received_file"
    " ON received_file.fingerprint = held_file.fingerprint AND received_file.state = ?"
    " WHERE held_file.fingerprint <> ? GROUP BY held_file.fingerprint"
)
_MOVE_TO_RECORD: Final = (
    "INSERT INTO record (id, identifier, type, version, author, key, time, superseded_record,"
    " body, verdict, reason, arrived_at, file, line) SELECT identifier, identifier, type,"
    " version, author, key, time, superseded_record, body, ?, ?, arrived_at, file, line"
    " FROM reused_record WHERE line = ?"
)
_RECORD_WITH: Final = (
    "SELECT identifier, type, version, author, key, time, superseded_record, body, verdict,"
    " reason FROM record WHERE id = ?"
)
_HOLDS_LINE: Final = (
    "SELECT EXISTS (SELECT 1 FROM record WHERE id = ?1 AND line = ?2)"
    " OR EXISTS (SELECT 1 FROM reused_record WHERE line = ?2)"
)
_NEWLY_BLANKED: Final = (
    "SELECT DISTINCT file FROM blanked_record"
    " WHERE line NOT IN (SELECT line FROM held.taken_line) ORDER BY file"
)
_WITH_BODY: Final = (
    "SELECT DISTINCT record.identifier, record.type, record.version, record.author, record.key,"
    " record.time, record.superseded_record, record.body, record.verdict, record.reason,"
    " record.line, record.file, received_file.folder FROM record"
    " JOIN received_file ON received_file.fingerprint = record.file"
    " WHERE (record.id IN (SELECT value FROM json_each(?1))"
    " OR record.superseded_record IN (SELECT value FROM json_each(?1)))"
    " AND record.type IN (SELECT value FROM json_each(?2))"
    " AND (record.line, record.file) NOT IN (SELECT line, file FROM blanked_record)"
)
# The key alone ties a rejected copy to a blanked file, since an edit may have changed the copy's
# number or folder and left its texts (UC-10 E13, E21).
# A copy that does not read as a record file names no key, and the record of a removal must name
# the file (D-970), so such a copy stays for the coordinators to look at.
_REJECTED_OF_BLANKED: Final = (
    "SELECT path, file_key, folder, number, fingerprint, state, reason, arrived_at, seen_at,"
    " content FROM received_file WHERE state = ?1 AND reason <> ?2 AND file_key IN"
    " (SELECT kept.file_key FROM received_file AS kept"
    " JOIN blanked_record AS blanked ON blanked.file = kept.fingerprint) ORDER BY path"
)
_FORGET_SIGHT: Final = (
    "DELETE FROM unvouched_copy WHERE path = ?1 AND NOT EXISTS"
    " (SELECT 1 FROM received_file WHERE path = ?1 AND state = ?2)"
)
# A lift copies a blanked answer back, so the mark that this computer copied it into the folder
# goes with the copy that the act took away (UC-43 V7.4).
_FORGET_COPIED: Final = (
    "DELETE FROM copied_answer WHERE folder = ?2 AND line IN (SELECT carried.line"
    " FROM carried_answer AS carried JOIN record AS copy ON copy.id = carried.copy"
    " WHERE copy.line = ?1)"
)
_FORGET_CARRIED_OF: Final = (
    "DELETE FROM carried_answer WHERE copy IN (SELECT id FROM record WHERE line = ?)"
)
# The reason that a reused copy carries when the bus hands it on. It says no more than the
# order, since the first copy may itself fail its arrival check (D-601).
_REUSED: Final = "another copy of this record, with other content, comes first in arrival order"


@dataclass(frozen=True, slots=True)
class ReadRecord:
    """A record read from its line of a record file, with the fingerprint of that line.

    The fingerprint is the SHA-256 of the bytes that the file holds, so a line that another
    writer made keeps its own fingerprint, whatever form ``encode_record`` gives the record
    (D-1092, D-1093).

    Attributes:
        record: The record; it carries the verdict of its arrival check once judged.
        fingerprint: The SHA-256 of the record's line as its author signed it.
        blanked: Whether the file holds the record without its body (D-953).
    """

    record: Record
    fingerprint: Fingerprint
    blanked: bool = False

    @classmethod
    def of(cls, listed: ListedLine) -> Self:
        """Read a record from a file's line, with the fingerprint that the file lists for it.

        Args:
            listed: The line, which matches its fingerprint or is blanked.

        Returns:
            The record; a blanked one keeps the fingerprint that its author signed (D-953).

        Raises:
            ValueError: When the line does not read as a record.
        """
        return cls(decode_record(listed.line), listed.fingerprint, listed.is_blanked)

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


@dataclass(frozen=True, slots=True)
class HeldText:
    """A record's counted copy that still holds its body on this computer.

    Attributes:
        record: The record, with the verdict of its arrival check.
        line: The fingerprint of its line.
        file: The fingerprint of its file.
        folder: The folder of its file.
    """

    record: Record
    line: Fingerprint
    file: Fingerprint
    folder: str


@dataclass(frozen=True, slots=True)
class _KeptCopy:
    """A copy of a record in the kept bytes of a file that still counts.

    Attributes:
        read: The record with the fingerprint of its line.
        stamp: The arrival of its file, in the form that the record table writes.
        file: The fingerprint of its file.
    """

    read: ReadRecord
    stamp: str
    file: Fingerprint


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
        """List the paths of every file that this computer judged, keeps waiting or left unread.

        Returns:
            The paths.
        """
        rows = self._own.connection.execute("SELECT path FROM received_file").fetchall()
        return {str(path) for (path,) in rows}

    def leave_unread(self, path: str, file_format: int, seen_at: dt.datetime) -> None:
        """Note a file of a newer format, in place of any earlier row of the same path (UC-10 E6).

        The row keeps none of the file's bytes. This version cannot tell which folder the file
        names, so a copy of the coordinators' folder would otherwise leave their lines on a
        computer that may not hold them (UC-10 E22, D-354).

        Args:
            path: The file's path from «PACHA · name».
            file_format: The format number that the file's first line names.
            seen_at: When this computer saw the file, by the trusted clock.
        """
        with self._own.transaction() as connection:
            connection.execute(
                _LEAVE_UNREAD,
                (
                    path,
                    to_column(FileState.LEFT_UNREAD),
                    _NEWER_FORMAT,
                    to_column(seen_at),
                    file_format,
                ),
            )

    def left_unread_in(self, formats: Collection[int]) -> set[str]:
        """List the paths of the files left unread whose format is one of these.

        Args:
            formats: The format numbers that this version of PACHA reads.

        Returns:
            The paths of the files that an update made readable.
        """
        rows = self._own.connection.execute(
            _LEFT_UNREAD_IN, (json.dumps(sorted(formats)),)
        ).fetchall()
        return {str(path) for (path,) in rows}

    def files_by_witness(self) -> list[ReceivedFile]:
        """List the accepted files that count from a coordinator's witness, ordered by path.

        Each exchange checks their witness again, even after the file that carried it left
        (D-908, D-694).

        Returns:
            The files marked ``Dating.WITNESSED`` or ``Dating.WITNESS_BEFORE_STAMPS``.
        """
        rows = self._own.connection.execute(
            _FILES_BY_WITNESS, (to_column(FileState.ACCEPTED), *_BY_WITNESS)
        ).fetchall()
        return [_received(row) for row in rows]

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
            path: The file's path from «PACHA · name».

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

    def records_of_file(self, fingerprint: Fingerprint) -> list[Record]:
        """Read the records of a file that waits for its stamps or that this computer accepted.

        Args:
            fingerprint: The file's fingerprint.

        Returns:
            The records in the file's order, none for a file whose bytes this computer lacks.
        """
        waiting = [file.content for file in self.waiting_with(fingerprint)]
        content = next(filter(None, waiting), None) or self.held.content_of(fingerprint)
        return [] if content is None else [decode_record(line) for line in record_lines_of(content)]

    def records_awaiting_stamps(self, record_types: Collection[str]) -> list[UnstampedRecord]:
        """Read the records of some types in the files that wait for their stamps.

        Such a file passed the check of its signature and of its place in its series, so its key
        did sign these records. None of them counts yet (D-597).

        Args:
            record_types: The types of the records.

        Returns:
            The records, file by file in the order of the paths.
        """
        return [
            UnstampedRecord(file.key, record)
            for file in self.files_in(FileState.WAITING_FOR_STAMPS)
            if file.key is not None and file.content is not None
            for record in map(decode_record, record_lines_of(file.content))
            if record.type in record_types
        ]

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

    def carried_witnesses(self) -> list["CarriedWitness"]:
        """Give the witness records carried by the files that passed the arrival check.

        A coordinator's computer witnesses a file while no notary answers, and its own file may
        wait for its stamps too, so a witness may come from a waiting file as well as from an
        accepted one (D-908). A waiting file passed the check of its signature and of its place
        in its series, and a rejected file carries no witness. Each record says whether it
        counts, as ``CarriedWitness.counts`` defines it.

        Returns:
            The witnesses of the accepted files in arrival order, then those of the waiting
            files, each with the key that signed its file.
        """
        connection = self._own.connection
        rows = connection.execute(
            _ACCEPTED_WITNESSES, (_COUNTS, to_column(FileState.ACCEPTED), WITNESS_RECORD)
        ).fetchall()
        carried = [
            CarriedWitness(
                author=PersonId(uuid.UUID(str(author))),
                key=ComputerKeyId(str(key)),
                body=json.loads(str(body)),
                signed_by=ComputerKeyId(str(signed_by)),
                witnessed_by=None if witnessed_by is None else ComputerKeyId(str(witnessed_by)),
                counts=bool(counts),
            )
            for author, key, body, signed_by, witnessed_by, counts in rows
        ]
        for file in self.files_in(FileState.WAITING_FOR_STAMPS):
            if file.content is None or file.key is None:
                continue
            # A waiting file has no arrival yet, so once a revocation of its key counts, none of
            # its records counts, its witnesses included, until a proof dates it (D-603, TC-9).
            revoked = connection.execute(
                _REVOKED_KEY, (COMPUTER_KEY_REVOCATION, _COUNTS, file.key)
            ).fetchone()
            for line in record_lines_of(file.content):
                record = decode_record(line)
                if record.type == WITNESS_RECORD:
                    witnessed = connection.execute(
                        _KEY_OF_FILE, (str(record.body.get("file")),)
                    ).fetchone()
                    carried.append(
                        CarriedWitness(
                            author=record.author,
                            key=record.key,
                            body=record.body,
                            signed_by=file.key,
                            witnessed_by=None if witnessed is None else ComputerKeyId(witnessed[0]),
                            counts=revoked is None,
                        )
                    )
        return carried

    def bodies_without_proof(self, record_type: str) -> list[Mapping[str, object]]:
        """Give the bodies of a type's records in the files whose place in the order may change.

        A file waits until a stamp or a valid witness comes, and it counts provisionally from one
        stamp until the second comes (UC-10 E11.1, E11.2). Two stamps or a valid witness prove
        its place, so a file marked ``Dating.WITNESSED`` is left out (D-908).

        Args:
            record_type: The type of the records.

        Returns:
            The bodies from the files that wait for their stamps, then those from the files that
            count from one stamp.
        """
        waiting = [each.record.body for each in self.records_awaiting_stamps({record_type})]
        one_stamp = self._own.connection.execute(
            _BODIES_IN_FILES_MARKED, (record_type, Dating.ONE_STAMP.value)
        ).fetchall()
        return [*waiting, *(json.loads(str(body)) for (body,) in one_stamp)]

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
            then skips the rule of the series, and ``Incoming._check_successor`` checks the file
            again when the predecessor arrives (UC-10 E14).
        """
        row = self._own.connection.execute(
            "SELECT fingerprint FROM received_file"
            " WHERE file_key = ? AND folder = ? AND number = ? AND fingerprint IS NOT NULL"
            " AND state IN (?, ?, ?) ORDER BY path LIMIT 1",
            (key, folder, number - 1, *_IN_SERIES),
        ).fetchone()
        return None if row is None else Fingerprint(str(row[0]))

    def forget_removable(self, paths: Collection[str]) -> None:
        """Delete the rows of the copies that ``COPY_LEAVES`` rejects, in one transaction.

        Args:
            paths: The copies' paths from «PACHA · name»; an empty collection writes nothing. A
                file of these paths that was rejected for another reason keeps its row.
        """
        if paths:
            with self._own.transaction() as connection:
                connection.executemany(
                    "DELETE FROM received_file WHERE path = ? AND state = ? AND reason = ?",
                    [
                        (path, to_column(FileState.REJECTED), reason)
                        for path in paths
                        for reason in COPY_LEAVES
                    ],
                )

    def forget_unread(self, paths: Collection[str]) -> None:
        """Delete the rows of files left unread, in one transaction; rows in other states stay.

        Args:
            paths: The files' paths from «PACHA · name»; an empty collection writes nothing.
        """
        if paths:
            with self._own.transaction() as connection:
                connection.executemany(
                    "DELETE FROM received_file WHERE path = ? AND state = ?",
                    [(path, to_column(FileState.LEFT_UNREAD)) for path in paths],
                )

    def reject_copy(self, path: str, reason: str) -> None:
        """Mark a copy of a counted file rejected; the file goes on counting from its own path.

        Args:
            path: The copy's path from «PACHA · name»; a path without a row changes nothing.
            reason: Why the copy must not stay.
        """
        copy = self.file_at(path)
        if copy is not None:
            self.note_file(replace(copy, state=FileState.REJECTED, reason=reason, content=None))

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
        mark: Dating | None = None,
    ) -> int:
        """Accept a file and keep its records as arrived, in one transaction.

        The rows of the file and of its records change together, so a power cut leaves the file
        waiting or accepted with every record, never half of them (D-577, D-590). Each record
        that arrives, or arrives earlier than before, counts for nothing until ``judge_acts``
        judges it.

        Args:
            file: The file as it stands, whatever its state was.
            records: The file's records with the fingerprints of their lines.
            arrived_at: The time that the file counts from, which orders its records (D-694).
            replaced: The new row of an accepted copy that this file replaces, since this file's
                stamps give the earlier arrival (D-601); None when it replaces none.
            mark: What dates the file besides two stamps; None when two stamps do.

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
            reason=mark,
            arrived_at=arrived_at,
            seen_at=file.seen_at,
            content=None,
        )
        fingerprint = accepted.fingerprint
        if fingerprint is None:
            message = "a file settles only after its check gave it a fingerprint"
            raise ValueError(message)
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
            connection.execute(_NOTE_BROUGHT, (fingerprint,))
            return _keep_records(connection, records, stamp, fingerprint)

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

    def successors_of(self, file: ReceivedFile) -> list[ReceivedFile]:
        """List the files that follow a file in its key's series and passed their check.

        A file that waits for its stamps is listed too, since its witness records may already
        date other files (D-908), and so is one that waits for the act that took a body.

        Args:
            file: A file whose first line was read.

        Returns:
            The accepted files and those that wait for their stamps or for an act, with the next
            number of the same key and folder, ordered by path.
        """
        if file.key is None or file.folder is None or file.number is None:
            return []
        rows = self._own.connection.execute(
            "SELECT path, file_key, folder, number, fingerprint, state, reason, arrived_at,"
            " seen_at, content FROM received_file WHERE file_key = ? AND folder = ?"
            " AND number = ? AND state IN (?, ?, ?) ORDER BY path",
            (file.key, file.folder, file.number + 1, *_IN_SERIES),
        ).fetchall()
        return [_received(row) for row in rows]

    def withdraw(self, file: ReceivedFile, reason: str) -> None:
        """Reject an accepted file and leave the history of a computer that never accepted it.

        A file that arrived before its predecessor counted without the rule of its series, and
        fails it once the predecessor arrives (UC-10 E14, D-581). A computer that read the two
        files in order rejected it at once, so this one keeps what that computer keeps: the
        file's records leave as ``_take_out`` describes, and none comes back.

        Args:
            file: The accepted file.
            reason: Why it fails its series.

        Raises:
            ValueError: When the file has no fingerprint or arrival, as no accepted file lacks.
        """
        rejected = replace(file, state=FileState.REJECTED, reason=reason, content=None)
        self._take_out(file, rejected, ())
        self.held.forget(_counted(file)[0])

    def move(self, file: ReceivedFile, row: ReceivedFile, records: Sequence[ReadRecord]) -> None:
        """Count an accepted file from another arrival, or let it wait again (D-694, D-908).

        A proof that comes or goes changes when a file arrived: a witness earlier than the
        stamps, a second stamp later than the first, or a witness that no longer counts. The
        file's records leave their places and come back at the new arrival in one transaction,
        as a late record moves, and the acts from the earlier of the two times are judged again
        (D-370). A file that waits again keeps its bytes in its row, as any waiting file does.

        Args:
            file: The accepted file as it stands.
            row: Its new row: accepted with the new arrival, or waiting with its bytes.
            records: The file's records, which come back only when the new row is accepted.

        Raises:
            ValueError: When the file has no fingerprint or arrival, as no accepted file lacks.
        """
        self._take_out(file, row, records if row.state is FileState.ACCEPTED else ())
        if row.state is not FileState.ACCEPTED:
            self.held.forget(_counted(file)[0])

    def _take_out(
        self, file: ReceivedFile, row: ReceivedFile, records: Sequence[ReadRecord]
    ) -> None:
        """Take out the records that a counted file brought, write its new row, keep ``records``.

        The records and reused copies that the file brought leave, with every vacated place of their
        identifiers and every answer that its answer copies carry. Each record whose counted copy
        left counts from its earliest copy in a file that still counts, at that copy's stamp, and
        each line that lost its reused copy takes its earliest one there (D-601, UC-10 E17.1).
        ``records`` then come back at the arrival of the new row, unjudged. The arrival check of
        acts judges again every record from the earlier of the two arrivals on, since an act that
        moved may allow or refuse them: the first record at the old arrival waits for the check, and
        the records that come back wait too (D-370, D-694). The history adds two to every count for
        each arrival that left, so every module replays (``ArrivalHistory``).
        """
        fingerprint, arrived_at = _counted(file)
        connection = self.held.connection()
        identifiers = [str(row[0]) for row in connection.execute(_BROUGHT_BY, (fingerprint,))]
        brought = json.dumps(identifiers)
        (leaving,) = connection.execute(_LEAVING, (fingerprint, brought)).fetchone()
        copies = self._kept_copies(set(identifiers), fingerprint)
        # SQLite commits two files apart, so the count of the arrivals goes first and the copy
        # last: a power cut never takes the arrivals away without the count that replays the
        # modules, and leaves at most a copy that a rejected row names (D-577, C52 of D-1079).
        self.held.note_withdrawn(fingerprint, int(leaving))
        with self._own.transaction() as connection:
            refuse_again(connection)
            connection.execute(_REPLACE_FILE, _file_row(row))
            connection.execute(
                "DELETE FROM refused_act WHERE id IN (SELECT id FROM record WHERE file = ?)",
                (fingerprint,),
            )
            connection.execute(
                "DELETE FROM carried_answer WHERE copy IN (SELECT id FROM record WHERE file = ?)",
                (fingerprint,),
            )
            connection.execute("DELETE FROM blanked_record WHERE file = ?", (fingerprint,))
            connection.execute("DELETE FROM resent_record WHERE file = ?", (fingerprint,))
            # Only an act of this computer that still waits to arrive has rows and no record, so
            # the rows of an act go with its record (``Blankings.write_act``).
            connection.execute(
                "DELETE FROM blanking WHERE act IN (SELECT id FROM record WHERE file = ?)",
                (fingerprint,),
            )
            connection.execute("DELETE FROM record WHERE file = ?", (fingerprint,))
            connection.execute("DELETE FROM reused_record WHERE file = ?", (fingerprint,))
            connection.execute(
                "DELETE FROM vacated_place WHERE identifier IN (SELECT value FROM json_each(?))",
                (brought,),
            )
            for identifier in identifiers:
                _count_again(connection, identifier, copies.get(identifier, []))
            if records and row.arrived_at is not None:
                _keep_records(connection, records, str(to_column(row.arrived_at)), fingerprint)
            _judge_again_from(connection, str(to_column(arrived_at)), brought)
            # No pass of the check may follow, as when the file of a decision was the last to
            # arrive, so the acts that this decision counted lose their count here.
            count_decided(connection)

    def blank(
        self,
        going: Mapping[Fingerprint, AbstractSet[RecordId]],
        goes: Callable[[Record, str], bool],
    ) -> int:
        """Take the body of some records out of the files that hold them and out of their rows.

        The count of the arrivals goes first, then the file's bytes, then the rows. A power cut
        between two of them leaves rows that still hold the body, so the next exchange names the
        same records again and finishes (D-577). The count makes every module replay, so each one
        derives what a computer that receives the blanked file derives (C52 of D-1079).

        Args:
            going: The records to blank in each accepted file, by the file's fingerprint. No other
                file is read, since a season's files take about a second.
            goes: Tells whether a record must lose its body in the folder of a file.

        Returns:
            The number of record lines that lost their body.
        """
        count = 0
        for fingerprint, records in sorted(going.items()):
            kept = self.held.content_of(fingerprint)
            if kept is None:
                continue
            content, lines = _blanked_file(kept, records, goes)
            if not lines:
                continue
            first = first_line_of(content)
            (late,) = (
                self.held.connection().execute(_LATE_AMONG, (json.dumps(sorted(lines)),)).fetchone()
            )
            self.held.note_withdrawn(fingerprint, len(lines) + int(late))
            self.held.remember_taken(lines)
            self.held.hold(fingerprint, (first.key, first.folder, first.number), content)
            with self._own.transaction() as connection:
                for line in lines:
                    _forget_body(connection, line, fingerprint, first.folder)
            count += len(lines)
        return count

    def blank_for_backups(
        self, goes: Callable[[Record, str], bool], needed: AbstractSet[RecordId]
    ) -> None:
        """Give the backups each kept file without the bodies that the acts took.

        No backup made after an act may hold a text that the act took (UC-15, D-953, D-957).
        ``blank`` leaves such a text in two kinds of file:

        - A file that waits.
        - An accepted file with an answer that a coordinator's computer still needs.

        The row of such a file keeps a blanked version for the backups beside the file's own bytes,
        which this computer goes on using. The version has another hash, so a backup also replaces
        the copy that it made before the act (UC-15 V7.1).

        A new row starts from the file's own bytes again, so each exchange that completes takes this
        step. One that stops takes the step before the modules learn who reads each field now, and
        one that is cut off may skip it, so the backups may get a text until another completes.

        Args:
            goes: Tells whether a record must lose its body in the folder of a file.
            needed: The records of accepted files that this computer keeps although an act took
                them.
        """
        connection = self.held.connection()
        waiting = _versions_without(connection.execute(_WAITING_FOR_BACKUPS).fetchall(), goes)
        accepted = _versions_without(self._accepted_files_holding(needed), goes)
        if waiting or accepted:
            with self._own.transaction():
                connection.executemany(_BLANK_WAITING, waiting)
                connection.executemany(_BLANK_ACCEPTED, accepted)

    def _accepted_files_holding(
        self, records: AbstractSet[RecordId]
    ) -> Iterator[tuple[str, str, bytes, str]]:
        """Read every accepted file that holds one of some records, as the backups get the file.

        A record's own row names one file, so the signed list in the last line of each file tells
        which files hold the record (UC-10 E17.1). One pass reads the files one at a time, because
        those of a season take hundreds of megabytes.

        Args:
            records: The records to look for. With none, no file is read, since most exchanges need
                no answer and the pass over a season takes about a second.

        Yields:
            The file's fingerprint, its folder, its bytes for the backups and their SHA-256.
        """
        if not records:
            return
        connection = self.held.connection()
        named = json.dumps(sorted(str(record) for record in records))
        lines = {str(line) for (line,) in connection.execute(_LINES_UNDER, (named,))}
        for fingerprint, folder, content, sha256 in connection.execute(_ACCEPTED_FOR_BACKUPS):
            if _lists_any(content, lines):
                yield fingerprint, folder, content, sha256

    def newly_blanked_files(self) -> list[tuple[ReceivedFile, list[ReadRecord]]]:
        """List the accepted files that hold a blanked line which no act that counts took here yet.

        Returns:
            Each file with every blanked record that it holds.
        """
        fingerprints = self.held.connection().execute(_NEWLY_BLANKED).fetchall()
        found: list[tuple[ReceivedFile, list[ReadRecord]]] = []
        for (fingerprint,) in fingerprints:
            file = self.accepted_with(Fingerprint(str(fingerprint)))
            content = self.held.content_of(Fingerprint(str(fingerprint)))
            if file is not None and content is not None:
                found.append((file, blanked_records_of(content)))
        return found

    def records_with_body(
        self, identifiers: AbstractSet[RecordId], kinds: Collection[str]
    ) -> list[HeldText]:
        """List the counted copies that still hold the body of a named record or of its version.

        ``blanking_rows.resent_records_of`` lists the other files that hold such a record.

        Args:
            identifiers: The named records.
            kinds: The types of record to read.

        Returns:
            One entry for each record, with the file that its row names.
        """
        named = json.dumps(sorted(str(identifier) for identifier in identifiers))
        rows = self._own.connection.execute(_WITH_BODY, (named, json.dumps(sorted(kinds))))
        return [
            HeldText(
                record=_stored_record(columns, checked=False),
                line=Fingerprint(str(line)),
                file=Fingerprint(str(file)),
                folder=str(folder),
            )
            for *columns, line, file, folder in rows.fetchall()
        ]

    def rejected_copies_of_blanked_files(self) -> list[ReceivedFile]:
        """List the rejected copies that name a key whose files lost a record's body here.

        Returns:
            The copies, ordered by path, without those that already leave for their text.
        """
        rows = self._own.connection.execute(
            _REJECTED_OF_BLANKED, (to_column(FileState.REJECTED), HOLDS_TAKEN_TEXT)
        )
        return [_received(row) for row in rows.fetchall()]

    def blanked_counts(self) -> dict[str, int]:
        """Count the blanked records of each file that holds one, by the file's fingerprint."""
        rows = self._own.connection.execute(
            "SELECT file, COUNT(*) FROM blanked_record GROUP BY file"
        )
        return {str(file): int(count) for file, count in rows}

    def first_seen_blanked(self, path: str, now: dt.datetime) -> dt.datetime:
        """Give when this computer first saw a copy blanked without an act, which is now or before.

        Args:
            path: The copy's path from «PACHA · name».
            now: The trusted time.

        Returns:
            The instant of the first sight, kept from this call on.
        """
        with self._own.transaction() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO unvouched_copy (path, seen_at) VALUES (?, ?)",
                (path, to_column(now)),
            )
            (seen,) = connection.execute(
                "SELECT seen_at FROM unvouched_copy WHERE path = ?", (path,)
            ).fetchone()
        return dt.datetime.fromisoformat(str(seen))

    def copies_seen_blanked(self) -> frozenset[str]:
        """Name the paths whose copy waits, or waited, for the act that took a body."""
        rows = self._own.connection.execute("SELECT path FROM unvouched_copy")
        return frozenset(str(path) for (path,) in rows)

    def forget_first_sight(self, paths: Collection[str]) -> None:
        """Forget when this computer first saw some copies blanked, so a later blanking waits anew.

        Args:
            paths: The copies' paths. A file that still waits for its act keeps its first sight.
        """
        if paths:
            waits = to_column(FileState.WAITING_FOR_ACT)
            with self._own.transaction() as connection:
                connection.executemany(_FORGET_SIGHT, [(path, waits) for path in paths])

    def _kept_copies(
        self, identifiers: AbstractSet[str], withdrawn: Fingerprint
    ) -> dict[str, list[_KeptCopy]]:
        """Find the copies of some records in the kept bytes of every other accepted file.

        A later file may hold the same line as the counted copy or as a reused copy. Its row in
        ``resent_record`` keeps no text, so the record comes from the file's bytes (UC-10 E17.1).
        One pass over the kept files finds every such copy, whatever the number of records. A file
        accepted before PACHA kept the bytes of accepted files gives none.

        Args:
            identifiers: The records' identifiers, as the record table writes them.
            withdrawn: The fingerprint of the withdrawn file, whose copies do not count.

        Returns:
            The copies of each record, by identifier.
        """
        copies: dict[str, list[_KeptCopy]] = {}
        kept = self.held.connection().execute(
            _KEPT_ACCEPTED, (to_column(FileState.ACCEPTED), withdrawn)
        )
        for fingerprint, content, stamp in kept:
            for place, line in enumerate(record_lines_of(bytes(content))):
                if _identifier_of(line) in identifiers:
                    read = ReadRecord.read(line)
                    if not read.record.body:
                        # Only a blanked line needs the file's list, which gives the fingerprint
                        # that the author signed for it (D-953).
                        read = ReadRecord.of(listed_lines_of(bytes(content))[place])
                    copy = _KeptCopy(read, str(stamp), Fingerprint(str(fingerprint)))
                    copies.setdefault(str(read.record.identifier), []).append(copy)
        return copies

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

    def still_waiting(self, lines: Iterable[bytes]) -> list[WaitingRecord]:
        """Read this computer's records that wait, as ``waiting_records_of`` does.

        Args:
            lines: The records' lines as stored, in the order that ``waiting_records_of`` asks.

        Returns:
            Each record whose line has not arrived, once, in the order this computer made them.
        """
        return waiting_records_of(lines, self._own.connection)

    def judge_acts(self, acts: ActCheck, holders: Mapping[ComputerKeyId, PersonId]) -> int:
        """Judge every act from the earliest record that waits for its judgement, in one pass.

        The acts after a record may count or not by that record, so the pass judges each later
        record again in arrival order (D-370, D-694). A version of a field may also count by the
        version that it replaces and that arrived later, so the pass starts at the first version
        that one of its records decides (UC-10 E5). One pass per exchange keeps a first exchange
        linear in its records, whatever order its files came in (QA-4). The verdicts change in
        one transaction, so a power cut leaves every record waiting, never half judged.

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
            refuse_again(connection)
            first = _first_decided(connection, str(since))
            changed = _judge_acts(connection, acts, first, holders)
            count_decided(connection)
            note_fields_of_decisions(connection, first)
            return changed

    def every_act_judged(self) -> bool:
        """Tell whether the arrival check of acts judged every record that arrived.

        Returns:
            False while a record waits for ``judge_acts``. The history then ends before it
            (``ArrivalHistory.after``).
        """
        (since,) = self._own.connection.execute(
            _UNJUDGED_FROM, (_NOT_COUNTED, _UNJUDGED)
        ).fetchone()
        return since is None

    def read_back(self, sent: Collection[Fingerprint]) -> bool:
        """Tell whether this computer read back each of the files that it sent.

        Args:
            sent: The files' own fingerprints, as ``RecordOutbox.sent_files`` lists them.

        Returns:
            True when the row of each file holds the file's fingerprint and waits for no act. A
            file in one of the following states is not back, although the store lists it:

            - The file waits for an act. None of its records counts before the act arrives
              (UC-10 V7.5).
            - The file waits for its key. The check reads it, and its row gets the fingerprint,
              only once the key arrived (UC-10 V6).
            - Someone edited the file in the store before this computer read it, so the check
              rejected it (UC-10 E13). Its row never gets the fingerprint, and the answer stays no.
              The rows that no record gives then stay too. That side is the safe one, because no
              record could give a person's full name back (D-770).
        """
        waits = to_column(FileState.WAITING_FOR_ACT)
        found = self._own.connection.execute(_NOT_READ_BACK, (json.dumps(list(sent)), waits))
        return found.fetchone() is None

    def missing_files(self) -> list[tuple[ComputerKeyId, str, int]]:
        """Name each file missing from a series: a number below the last one that no file holds.

        A computer names the missing file by its key and number and applies everything else
        (UC-10 E14, D-581).

        Returns:
            The key, the folder and the number of each missing file, in that order.
        """
        gaps = {
            (key, folder, number)
            for (key, folder), numbers in self.numbers_in_series().items()
            for number in range(1, max(numbers))
            if number not in numbers
        }
        # A file that this computer holds and no longer finds in the store is missing too, the
        # last file of a series included, which no later file names (UC-10 E14.1).
        return sorted(gaps | set(self.held.missing()))

    def numbers_in_series(self) -> dict[tuple[ComputerKeyId, str], set[int]]:
        """Give the numbers of the files that hold a place in each series (D-581).

        Returns:
            The numbers by the key and the folder that the files' signed first lines name.
        """
        rows = self._own.connection.execute(
            "SELECT file_key, folder, number FROM received_file WHERE number IS NOT NULL"
            " AND state IN (?, ?, ?) ORDER BY file_key, folder, number",
            _IN_SERIES,
        ).fetchall()
        held: dict[tuple[ComputerKeyId, str], set[int]] = {}
        for key, folder, number in rows:
            held.setdefault((ComputerKeyId(str(key)), str(folder)), set()).add(int(str(number)))
        return held

    def misnamed_files(self) -> list[ReceivedFile]:
        """List the files kept whose name or folder no longer matches their first line.

        PACHA applies such a file in its place by its signed first line, and tells the
        coordinators which files they are (UC-10 E21, D-582).

        Returns:
            The files, ordered by path.
        """
        # A computer that held a file before someone renamed it keeps the new path as a repeated
        # copy of the accepted row, while a computer that sees only the new path accepts it
        # there. Both states count, and the order by path puts the same name of a file first on
        # every computer, whichever name it accepted (D-370).
        kept = self.files_in(FileState.ACCEPTED) + self.files_in(FileState.REPEATED)
        return [
            file
            for file in sorted(kept, key=lambda file: file.path)
            if file.key is not None
            and file.folder is not None
            and file.number is not None
            and not store_name_matches(file.path, file.folder, file.key, file.number)
        ]

    def log(self, entry: ExchangeEntry) -> None:
        """Write the row of one exchange in the exchange log.

        An exchange writes its row before it receives a file and again at its end. The second row
        takes the place of the first, so the log holds one row for each exchange.

        Args:
            entry: The exchange, as it stands now.
        """
        with self._own.transaction() as connection:
            connection.execute(
                "INSERT OR REPLACE INTO exchange_log (id, computer_key, started_at, finished_at,"
                " trigger, scope, sent_files, sent_records, received_files, received_records,"
                " outcome, reason) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    str(entry.identifier),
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
            The outcome of the exchange that started last, or None before the first. An exchange
            that never logged its end gives ``STOPPED`` (``ExchangeEntry.begun``).
        """
        row = self._own.connection.execute(
            "SELECT outcome FROM exchange_log WHERE computer_key = ?"
            " ORDER BY started_at DESC, finished_at DESC LIMIT 1",
            (key,),
        ).fetchone()
        return None if row is None else ExchangeOutcome(str(row[0]))


def overtaken_records(connection: sqlite3.Connection) -> dict[RecordId, ReusedCopy]:
    """Name the records that reuse the identifier of a copied answer and arrived after it.

    A computer that holds only the copy keeps such a record in its record table, where a computer
    that holds the original keeps it among the reused copies. The history marks the record as
    reused on both, so both count the same answer (UC-10 E17.2, D-694).

    Args:
        connection: The connection of the module's own file.

    Returns:
        The files of the copy that counts and of the record, by the record's identifier.
    """
    (unjudged,) = connection.execute(_UNJUDGED_FROM, (_NOT_COUNTED, _UNJUDGED)).fetchone()
    rows = connection.execute(_OVERTAKEN, (_COUNTS, unjudged, to_column(FileState.ACCEPTED)))
    return {
        RecordId(uuid.UUID(str(record))): ReusedCopy(counted_in=str(copy), kept_in=str(kept))
        for record, copy, kept in rows
    }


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
            The arrived records, up to the first record that waits for the arrival check of
            acts, with the reused copies, the vacated places and the answers of the answer
            copies among them. A version that waits for another version is a place that no handler
            hears. Each key is no smaller than the one before: a reused copy or a vacated place
            shares the key of the counted copy when both came with one stamp, and follows it.
        """
        connection = self._own.connection
        (unjudged,) = connection.execute(_UNJUDGED_FROM, (_NOT_COUNTED, _UNJUDGED)).fetchone()
        if checkpoint is None:
            stamp, identifier = None, None
            rows = connection.execute(_ALL_RECORDS, (unjudged,)).fetchall()
        else:
            stamp, identifier = to_column(checkpoint.stamp), str(checkpoint.record)
            rows = connection.execute(_RECORDS_AFTER, (stamp, identifier, unjudged)).fetchall()
        reused = connection.execute(
            _REUSED_AFTER,
            (stamp, identifier, unjudged, _NOT_COUNTED, _REUSED, to_column(FileState.ACCEPTED)),
        ).fetchall()
        vacated = connection.execute(_VACATED_AFTER, (stamp, identifier, unjudged)).fetchall()
        overtaken = overtaken_records(connection)
        named = json.dumps([str(record) for record in overtaken])
        carried = connection.execute(
            _CARRIED_AFTER, (stamp, identifier, unjudged, _COUNTS, named)
        ).fetchall()
        late = connection.execute(_LATE_AFTER, (stamp, identifier, unjudged)).fetchall()
        counted_late = {
            RecordId(uuid.UUID(str(act))) for (act,) in connection.execute(_LATE_COUNTED)
        }
        return list(
            heapq.merge(
                (_marked(_arrival(row), overtaken, counted_late) for row in rows),
                (_late_arrival(row, overtaken) for row in late),
                (_reused_arrival(row) for row in reused),
                (_vacated_arrival(row) for row in vacated),
                (_carried_arrival(row) for row in carried),
                key=_arrival_order,
            )
        )

    def count_through(self, checkpoint: ArrivalKey) -> int:
        """Count the records that arrived up to a checkpoint, the checkpoint's record included.

        A withdrawal takes out the records and reused copies of its file, the vacated places of
        their identifiers and the answers of its answer copies (``ExchangeStore.withdraw``). Each
        such arrival adds two to every count, so every withdrawal raises the count at every
        checkpoint and every module replays (UC-10 E14.2, D-585). One per arrival would only cancel
        an arrival that left before the checkpoint. For example, file 2 leaves with its one record
        and nothing lands before a checkpoint at 10:40: the records alone count 119 where they
        counted 120, one per arrival gives 120 again and no module replays, while two give 121. A
        copy that counts again after a withdrawal joins as any arrival does, and adds one where it
        lands.

        Args:
            checkpoint: The arrival key to count up to.

        Returns:
            The number of arrived records whose key is at most the checkpoint, the reused copies,
            the vacated places and the carried answers included, plus two for each arrival that a
            withdrawal took out. ``after`` lists each arrival that the first term counts. A cut
            between two arrivals with one key therefore leaves a count that the checkpoint does not
            hold, and the subscriber replays.
        """
        connection = self._own.connection
        (unjudged,) = connection.execute(_UNJUDGED_FROM, (_NOT_COUNTED, _UNJUDGED)).fetchone()
        row = connection.execute(
            _COUNT_THROUGH, (to_column(checkpoint.stamp), str(checkpoint.record), unjudged)
        ).fetchone()
        return int(row[0]) + 2 * HeldFiles(self._own).withdrawn_arrivals()


class OwnWaitingRecords(WaitingRecords):
    """The records made on this computer that have not arrived yet (D-1091).

    They wait in the outbox, or they went up in a file that still waits for its stamps (D-597).
    The outbox tells which files are this computer's, since the module's rows may not: a replay
    clears them, and the registration of a new key may itself wait for its stamps (UC-10 E12.3).
    Without that registration, the computer would find no key and exchange nothing any more.
    """

    def __init__(
        self, store: ExchangeStore, outbox: RecordOutbox, folders: Iterable[SharedFolder]
    ) -> None:
        """Say where this computer's waiting records are.

        Args:
            store: The exchange's rows.
            outbox: The outbox, which holds the records not yet sent and remembers every key of
                this computer.
            folders: The folders that this computer writes.
        """
        self._store = store
        self._outbox = outbox
        self._folders = tuple(folders)

    def waiting(self) -> Iterable[WaitingRecord]:
        """List the waiting records, in the order this computer made them.

        Returns:
            The records, each without a verdict.
        """
        lines: list[bytes] = []
        for file in self._store.files_in(FileState.WAITING_FOR_STAMPS):
            if file.content is None or file.key is None:
                continue
            if self._outbox.remembers_key(file.key):
                lines += record_lines_of(file.content)
        for folder in self._folders:
            lines += self._outbox.lines_for(folder)
        return self._store.still_waiting(lines)

    def completes_history(self) -> bool:
        """Tell whether the waiting list and the history together hold every record.

        The answer leaves out a record that waits for a folder which this computer no longer
        writes. Only a person's row depends on the answer, and her records go to the shared
        folder, which every member writes (D-354).

        Returns:
            False while a file that this computer sent has not come back, or while a record that
            arrived waits for the arrival check of acts.
        """
        return self._store.every_act_judged() and self._store.read_back(self._outbox.sent_files())


def waiting_records_of(lines: Iterable[bytes], own: sqlite3.Connection) -> list[WaitingRecord]:
    """Read the records of this computer that wait, in the order it made them.

    The exchange finds the lines through its open stores, and a person's home through files opened
    read-only (D-1057). Both read them here, so both hold the same records in the same order.

    The outbox lets a record go only once its upload has ended. PACHA can stop right after the
    cloud store took the file, and a store that is full by the next start holds the file back
    (D-891), while the exchange reads that same file from the store. Its records arrived although
    the outbox still holds them, so the list leaves them out. An act that arrived not counted would
    otherwise take effect here once more (D-370).

    Args:
        lines: The records' lines as stored, those of the files that wait before those of the
            outbox. The last line of a record counts, so the outbox's own copy does.
        own: A connection to the module's own file, which holds the lines that arrived.

    Returns:
        Each record whose line has not arrived, once and without a verdict. Its fingerprint is that
        of its line as stored, never of a line written again (D-1092).
    """
    found = {read.record.identifier: read for read in map(ReadRecord.read, lines)}
    return sorted(
        (
            WaitingRecord(read.record, read.fingerprint)
            for read in found.values()
            if not _line_arrived(own, read)
        ),
        key=lambda item: (item.record.time, item.record.identifier),
    )


def _line_arrived(own: sqlite3.Connection, read: ReadRecord) -> bool:
    # Another copy may have arrived under the same identifier with other content, and this line may
    # be the copy that does not count, so the line answers and the identifier does not (UC-10 E17).
    (held,) = own.execute(_HOLDS_LINE, (str(read.record.identifier), read.fingerprint)).fetchone()
    return bool(held)


def _counted(file: ReceivedFile) -> tuple[Fingerprint, dt.datetime]:
    if file.fingerprint is None or file.arrived_at is None:
        message = "only an accepted file, with its fingerprint and arrival, leaves its place"
        raise ValueError(message)
    return file.fingerprint, file.arrived_at


class _Kept(Enum):
    """What the history did with the copy of a record that a file brought."""

    FIRST = auto()
    """The history took the copy of a record that it did not hold."""
    EARLIER = auto()
    """The history took the copy in place of the one that it held, because this one sorts first."""
    LEFT_OUT = auto()
    """The history kept the copy that it held, because that one sorts first."""


def _keep_records(
    connection: sqlite3.Connection,
    records: Iterable[ReadRecord],
    stamp: str,
    file: Fingerprint,
) -> int:
    """Keep the records that a file brought, and note the fields of the answers among them.

    An answer that the history already held from another file notes no field, because each noted
    field makes the computer of the coordinator who changed its readers look through all the
    answers again (UC-43 V7.4).

    Args:
        connection: The connection of the module's own file, inside a transaction.
        records: The file's records with the fingerprints of their lines.
        stamp: The arrival of the file, as the module's own file holds it.
        file: The fingerprint of the file.

    Returns:
        The number of records that arrived for the first time.
    """
    kept = [(read.record, _keep_record(connection, read, stamp, file)) for read in records]
    note_answered_fields(connection, [each for each, how in kept if how is not _Kept.LEFT_OUT])
    return sum(how is _Kept.FIRST for _, how in kept)


def _keep_record(
    connection: sqlite3.Connection, read: ReadRecord, stamp: str, file: Fingerprint
) -> _Kept:
    # The copy with the earliest stamp counts (D-601, UC-10 E12, E17), so a later copy changes
    # nothing and an earlier one replaces the row. Two copies with one stamp count by their
    # lines' fingerprints, then by their files', so every computer counts the same copy from the
    # same file whatever order its files came in. The copy that does not count stays in
    # reused_record when its content differs (D-583); the mark adds no refused_act row (the
    # planner's ruling of 2 December 2026). A copy that loses the count leaves a vacated place,
    # so every subscriber that went past the copy replays (C52 of D-1079).
    # The row names the file of the copy that counts, so each other file that holds a text under the
    # identifier leaves a row of its own, which an act on the record reads (UC-10 E17.3). When the
    # row takes such a file, both rows name it, and an act takes its text once all the same.
    record = read.record
    identifier = str(record.identifier)
    if read.blanked:
        # Every computer keeps this row for each blanked line of each file, whether it blanked the
        # line itself or received it blanked. A bundle compares the counts of a file (BL8).
        keep_blanked_row(connection, read.fingerprint, file)
    before = connection.execute(
        "SELECT arrived_at, line, file FROM record WHERE id = ?", (identifier,)
    ).fetchone()
    if before is None:
        _put_record(connection, read, stamp, file)
        return _Kept.FIRST
    held_stamp, held_line, held_file = (str(value) for value in before)
    if (stamp, str(read.fingerprint), str(file)) >= (held_stamp, held_line, held_file):
        keep_resent_row(connection, record, read.fingerprint, file)
        if read.fingerprint != held_line:
            _keep_reused(connection, read, stamp, file)
        return _Kept.LEFT_OUT
    held = connection.execute(_RECORD_WITH, (identifier,)).fetchone()
    displaced = _stored_record(held, checked=False)
    keep_resent_row(connection, displaced, Fingerprint(held_line), Fingerprint(held_file))
    connection.execute(_VACATE, (held_stamp, identifier))
    if read.fingerprint != held_line:
        connection.execute(_MOVE_TO_REUSED, (identifier,))
        _vacate_reused(connection, read.fingerprint, identifier)
        connection.execute("DELETE FROM reused_record WHERE line = ?", (read.fingerprint,))
    forget_answer_rows(connection, record.identifier)
    _put_record(connection, read, stamp, file)
    connection.execute("DELETE FROM refused_act WHERE id = ?", (identifier,))
    return _Kept.EARLIER


def _keep_reused(
    connection: sqlite3.Connection, read: ReadRecord, stamp: str, file: Fingerprint
) -> None:
    # A copy that came in two files keeps the earlier of its two stamps, as a counted record does,
    # and the file whose fingerprint sorts first when the stamps are equal. A copy that moves
    # earlier names another file in its notice, so it leaves a vacated place (C52 of D-1079). It
    # takes that file's body too, since an act may have blanked the line in one of the two files,
    # and the row counts with its body once the counted copy is withdrawn (``_count_again``).
    kept = connection.execute(
        "SELECT arrived_at, file FROM reused_record WHERE line = ?", (read.fingerprint,)
    ).fetchone()
    if kept is None:
        connection.execute(_ADD_REUSED, _reused_row(read, stamp, file))
        return
    if (stamp, str(file)) < (str(kept[0]), str(kept[1])):
        _vacate_reused(connection, read.fingerprint, str(read.record.identifier))
        connection.execute(
            "UPDATE reused_record SET arrived_at = ?, file = ?, body = ? WHERE line = ?",
            (stamp, file, _body_text(read.record), read.fingerprint),
        )


def _vacate_reused(connection: sqlite3.Connection, line: Fingerprint, identifier: str) -> None:
    # A reused copy that moves to an earlier stamp, or that starts to count, leaves its former
    # place in the arrival order. The vacated row makes every subscriber past that place replay,
    # and the SELECT adds no row when the table holds no copy of this line (C52 of D-1079).
    connection.execute(
        "INSERT INTO vacated_place (arrived_at, identifier)"
        " SELECT arrived_at, ? FROM reused_record WHERE line = ?",
        (identifier, line),
    )


def _count_again(
    connection: sqlite3.Connection, identifier: str, copies: Sequence[_KeptCopy]
) -> None:
    # A computer that never accepted the withdrawn file holds, for each line of this record, the
    # copy with the earliest stamp and file, and counts the copy that sorts first by stamp, line
    # and file (_keep_record, D-601). Every row that another file brought holds such a copy
    # already, since each accepted file went through _keep_record. The kept copies give the
    # lines whose rows the withdrawn file held, such as the same line in a later file (UC-10
    # E17.1). A copy that starts to count waits for the arrival check of acts (D-370).
    earliest: dict[str, _KeptCopy] = {}
    for copy in sorted(copies, key=lambda copy: (copy.stamp, copy.file)):
        earliest.setdefault(str(copy.read.fingerprint), copy)
    reused = {
        str(line): (str(stamp), str(file))
        for line, stamp, file in connection.execute(
            "SELECT line, arrived_at, file FROM reused_record WHERE identifier = ?", (identifier,)
        )
    }
    row = connection.execute("SELECT line FROM record WHERE id = ?", (identifier,)).fetchone()
    if row is None:
        options = [(stamp, line, file) for line, (stamp, file) in reused.items()]
        options += [(copy.stamp, line, str(copy.file)) for line, copy in earliest.items()]
        if not options:
            return
        _, counted, _ = min(options)
        if counted in reused:
            connection.execute(_MOVE_TO_RECORD, (_NOT_COUNTED, _UNJUDGED, counted))
            connection.execute("DELETE FROM reused_record WHERE line = ?", (counted,))
            moved = connection.execute(_RECORD_WITH, (identifier,)).fetchone()
            record = _stored_record(moved, checked=False)
            keep_answer_rows(connection, record)
        else:
            copy = earliest[counted]
            record = copy.read.record
            _put_record(connection, copy.read, copy.stamp, copy.file)
        note_answered_fields(connection, [record])
    else:
        counted = str(row[0])
    for line, copy in earliest.items():
        if line != counted and line not in reused:
            connection.execute(_ADD_REUSED, _reused_row(copy.read, copy.stamp, copy.file))


def blanked_records_of(content: bytes) -> list[ReadRecord]:
    """List the records of a file that hold no body.

    Args:
        content: The bytes of a file that passed its check.

    Returns:
        The blanked records, in the file's order.
    """
    read = (ReadRecord.of(line) for line in listed_lines_of(content))
    return [each for each in read if each.blanked]


def _versions_without(
    rows: Iterable[tuple[str, str, bytes, str]], goes: Callable[[Record, str], bool]
) -> list[tuple[bytes, str, str]]:
    """Give each file that holds a body which must go a version without that body.

    Args:
        rows: For each file the key of its row, its folder, its bytes for the backups and their
            SHA-256.
        goes: Tells whether a record must lose its body in the folder of a file.

    Returns:
        The new bytes, their SHA-256 and the key of the row, for each file that changes.
    """
    versions: list[tuple[bytes, str, str]] = []
    for key, folder, stored, sha256 in rows:
        without = _without_taken(stored, folder, goes)
        # Bytes that the disk changed stay as they are, since a new hash would hide the damage from
        # the backup (``HeldCopyDamagedError``).
        if without != stored and hashlib.sha256(stored).hexdigest() == sha256:
            versions.append((without, hashlib.sha256(without).hexdigest(), key))
    return versions


def _lists_any(content: bytes, lines: AbstractSet[str]) -> bool:
    """Tell whether the signed list of a kept file names one of some lines."""
    try:
        listed = last_line_of(content).fingerprints
    except ValueError:
        # The disk damaged the last line, so the file's entry stays as it is, as any damaged file's
        # does (``_versions_without``). An error here would stop every exchange for as long as this
        # computer needs an answer.
        return False
    return not lines.isdisjoint(listed)


def _without_taken(content: bytes, folder: str, goes: Callable[[Record, str], bool]) -> bytes:
    """Give a file of a folder without the bodies that go there."""
    return blank_unchecked(content, lambda record: goes(record, folder))


def _identifier_of(line: bytes) -> str | None:
    # A withdrawal reads every kept line, and parsing the JSON alone skips the checks of a whole
    # record, which only the copies of the withdrawn records then pass (ReadRecord.read).
    fields = json.loads(line)
    value = fields.get("identifier") if isinstance(fields, dict) else None
    return str(uuid.UUID(value)) if isinstance(value, str) else None


def _blanked_file(
    content: bytes, identifiers: AbstractSet[RecordId], goes: Callable[[Record, str], bool]
) -> tuple[bytes, list[Fingerprint]]:
    """Give a file without the bodies that go, and the fingerprint of each line that lost one.

    A line that lost its body already is listed again, since a power cut may have left its row
    with the body (D-577). A file that holds none of the records gives no bytes and no line.
    """
    folder = first_line_of(content).folder
    named = frozenset(map(str, identifiers))
    going = [
        read
        for listed in listed_lines_of(content)
        if _identifier_of(listed.line) in named
        for read in (ReadRecord.of(listed),)
        if read.blanked or goes(read.record, folder)
    ]
    if not going:
        return b"", []
    gone = {read.record.identifier for read in going}
    without = blank_records(content, lambda record: record.identifier in gone)
    return without, [read.fingerprint for read in going]


def _forget_body(
    connection: sqlite3.Connection, line: Fingerprint, file: Fingerprint, folder: str
) -> None:
    """Take the body that a file lost out of the rows, and the answer that the record carried.

    A row that names another file with the same line keeps its body, since each file is judged by
    its own folder (UC-10 E17.3). That holds for a reused copy too, because the copy counts with
    this body once the file of the counted copy leaves its series (E14.2).
    """
    connection.execute(_FORGET_COPIED, (line, folder))
    connection.execute(_FORGET_CARRIED_OF, (line,))
    connection.execute("UPDATE record SET body = '{}' WHERE line = ? AND file = ?", (line, file))
    connection.execute(
        "UPDATE reused_record SET body = '{}' WHERE line = ? AND file = ?", (line, file)
    )
    forget_resent_row(connection, line, file)
    keep_blanked_row(connection, line, file)


def _body_text(record: Record) -> str:
    # The body keeps the JSON values and the key order of the record's line, so the record reads
    # back as its line (D-1092). A column form would write a boolean as 0 and sort the keys, and the
    # strict body models would then refuse a replayed founding whose «join_code» reads 0 in place
    # of false (D-1091).
    return json.dumps(record.body, separators=(",", ":"), ensure_ascii=False)


def _put_record(
    connection: sqlite3.Connection, read: ReadRecord, stamp: str, file: Fingerprint
) -> None:
    # The row counts for nothing until the arrival check of acts judges it, so a power cut before
    # the judgement lets no act count unjudged (D-577).
    record = read.record
    identifier = str(record.identifier)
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
            _body_text(record),
            _NOT_COUNTED,
            _UNJUDGED,
            stamp,
            file,
            # The line's own fingerprint goes with the record, since the bus hands it to the
            # handlers that keep it and a replay reads it from here (D-1092, D-1091).
            read.fingerprint,
        ),
    )
    if read.blanked:
        # A blanked record says nothing about an answer, so it only leaves the history (D-953).
        return
    keep_answer_rows(connection, record)
    keep_blanking_rows(connection, record)


def _reused_row(read: ReadRecord, stamp: str, file: Fingerprint) -> tuple[object, ...]:
    record = read.record
    return (
        read.fingerprint,
        str(record.identifier),
        record.type,
        record.version,
        str(record.author),
        record.key,
        to_column(record.time),
        None if record.superseded_record is None else str(record.superseded_record),
        _body_text(record),
        stamp,
        file,
    )


def _named_by(file: ReceivedFile) -> tuple[ComputerKeyId, str, int] | None:
    """Give the key, the folder and the number that a file's first line names, if it was read."""
    if file.key is None or file.folder is None or file.number is None:
        return None
    return (file.key, file.folder, file.number)


def _judge_again_from(connection: sqlite3.Connection, stamp: str, left: str) -> None:
    # The pass of the arrival check of acts starts at the first record that waits for it and
    # judges every later one, so one such record suffices (D-370). A version of a field that
    # replaces one of the records that left waits for it again, wherever it arrived (UC-10 E5).
    # The refused act of the record goes with its verdict, as when a record arrives again
    # (_keep_record).
    row = connection.execute(
        "SELECT id FROM record WHERE arrived_at >= ?1 OR (type = ?2"
        " AND superseded_record IN (SELECT value FROM json_each(?3)))"
        " ORDER BY arrived_at, identifier LIMIT 1",
        (stamp, OBSERVATION_FIELD, left),
    ).fetchone()
    if row is None:
        return
    connection.execute("DELETE FROM refused_act WHERE id = ?", (row[0],))
    connection.execute(
        "UPDATE record SET verdict = ?, reason = ? WHERE id = ?", (_NOT_COUNTED, _UNJUDGED, row[0])
    )


def _first_decided(connection: sqlite3.Connection, since: str) -> str:
    # A pass that judges a version also decides the one that replaces it and arrived first, which
    # may itself decide an earlier one. Each step only goes back, so one walk finds them all.
    overtaking = connection.execute(_OVERTAKING_VERSIONS, (OBSERVATION_FIELD, since)).fetchall()
    for arrived_at, replaced_at in overtaking:
        if str(replaced_at) >= since:
            since = str(arrived_at)
    return since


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
        ArrivedAct(_arrival(row[:-2]), signers[str(row[-2])], coordinator_may_count=bool(row[-1]))
        for row in connection.execute(
            _RECORDS_BEFORE, (since, _COUNTS, types, OBSERVATION_FIELD, AWAITS_VERSION.words)
        ).fetchall()
    ]
    # Each row passed the record's checks when its line was read (ReadRecord.read), so the pass
    # builds it again unchecked; a second check of every row would double the pass (QA-4).
    arriving = (
        ArrivedAct(_arrival(row[:-1], checked=False), signers[str(row[-1])])
        for row in connection.execute(_RECORDS_FROM, (since,))
    )
    changed = 0
    for act, judgement in acts.judge(earlier, arriving, holders):
        record = act.arrival.record
        words = None if judgement is None else judgement.words
        verdict = Verdict.COUNTS if judgement is None else Verdict.NOT_COUNTED
        if (record.verdict, record.reason) == (verdict, words):
            continue
        changed += 1
        identifier = str(record.identifier)
        connection.execute(
            "UPDATE record SET verdict = ?, reason = ? WHERE id = ?",
            (verdict.value, words, identifier),
        )
        # A version's judgement may change by a later arrival, which no subscriber between the two
        # places would replay for. The vacated place makes each one past the version replay (C52
        # of D-1079).
        if record.type == OBSERVATION_FIELD and record.reason != _UNJUDGED:
            connection.execute(_VACATE, (to_column(act.arrival.key.stamp), identifier))
        # The refused act keeps its cause and whether a coordinator may count it, since the
        # coordinators' list shows only the acts that nobody can count (UC-10 E9, E18, E23). Only
        # a judged record that did not count has such a row, since keeping a record removes its
        # row. An act that waits for another one is no refused act, so it has none (UC-10 E5).
        if record.verdict is Verdict.NOT_COUNTED and record.reason != _UNJUDGED:
            connection.execute("DELETE FROM refused_act WHERE id = ?", (identifier,))
        if isinstance(judgement, ActRefusal):
            connection.execute(
                "INSERT INTO refused_act (id, record, reason, coordinator_may_count)"
                " VALUES (?, ?, ?, ?)",
                (
                    identifier,
                    identifier,
                    judgement.reason.value,
                    to_column(judgement.coordinator_may_count),
                ),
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
        # A backup finds a file that waits by this hash (``held_files.HeldCopyReader``, D-972).
        None if file.content is None else hashlib.sha256(file.content).hexdigest(),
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


def _reused_arrival(row: Sequence[object]) -> Arrival:
    arrival = _arrival(row[:12])
    files = ReusedCopy(counted_in=str(row[12]), kept_in=str(row[13]))
    return Arrival(arrival.key, arrival.record, arrival.fingerprint, files)


def _marked(
    arrival: Arrival,
    overtaken: Mapping[RecordId, ReusedCopy],
    counted_late: AbstractSet[RecordId],
) -> Arrival:
    """Mark a record that a copied answer overtakes as reused, and one that waits as unheard.

    A late act that a coordinator counted is unheard here too, since the history lists it again at
    the arrival of her decision (CE-7).
    """
    files = overtaken.get(arrival.key.record)
    if files is None:
        if arrival.key.record in counted_late:
            return replace(arrival, vacated=True)
        # PACHA keeps such a version waiting, so it neither applies it nor tells anyone that it
        # was refused (UC-10 E5.1).
        waits = arrival.record.reason == AWAITS_VERSION.words
        return replace(arrival, vacated=True) if waits else arrival
    marks = {"verdict": Verdict.NOT_COUNTED, "reason": _REUSED}
    record = arrival.record.model_copy(update=marks)
    return Arrival(arrival.key, record, arrival.fingerprint, files)


def _vacated_arrival(row: Sequence[object]) -> Arrival:
    arrival = _arrival(row)
    return Arrival(arrival.key, arrival.record, arrival.fingerprint, vacated=True)


def _late_arrival(row: Sequence[object], overtaken: Mapping[RecordId, ReusedCopy]) -> Arrival:
    arrival = _by_decision(_arrival(row))
    return replace(arrival, vacated=arrival.key.record in overtaken)


def _carried_arrival(row: Sequence[object]) -> Arrival:
    *stored, by_decision, silent = row
    arrival = _by_decision(_arrival(stored)) if by_decision else _arrival(stored)
    return replace(arrival, vacated=bool(silent))


def _by_decision(arrival: Arrival) -> Arrival:
    """Mark a record that counts only because a coordinator decided so (CE-7)."""
    return replace(arrival, record=arrival.record.model_copy(update={"counted_by_decision": True}))


def _arrival_order(arrival: Arrival) -> tuple[str, str, int, str]:
    # The order of the SQL queries: the stamp's and the identifier's texts, then the counted copy,
    # the reused copies by their lines and the vacated places of the same key (D-1091). Vacated
    # places of one key tie here, and the merge keeps the order of their query.
    key = arrival.key
    rank = 2 if arrival.vacated else int(arrival.reused is not None)
    return (str(to_column(key.stamp)), str(key.record), rank, arrival.fingerprint)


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
