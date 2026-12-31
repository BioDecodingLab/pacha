"""Moves a field's earlier answers when a coordinator changes who may read the field.

A restriction, a change of readers and a lift each send the field's answers to another folder:
the coordinators' folder, the third folder or the shared folder (UC-43 V5.2, V7.4; D-955). The
answers saved before the act already lie in uploaded record files, which never change, so the
computer that signed the act writes a signed copy of each one (``answer_copies``). The following
parts make the move:

- ``FieldVersionHandler`` keeps the readers that each version of a field gives and notes the
  field, since the bus lets no handler write records (``shared_kernel.bus``).
- ``readers_acts`` names the act that gave the field its readers, and the acts that wait after it.
- ``AnswerMover`` writes the copies that a noted field lacks before each send packs a record file.
- ``AnswerMover`` also names the records that must wait in the outbox: her later answers while
  her restriction waits, an act whose third folder the store refuses, and every act on readers
  while Annotation has still to judge a decision on late acts.

The following five rules decide when the copies and her later answers go up:

- An act that takes readers away sends its copies before it leaves, because the blankings that she
  saved with it leave at the same time (UC-10 V7). A rival may still win over the act (UC-43 E10),
  so it copies only the answers that lie where more people read them already. Of two acts that wait
  together, each one compares its readers with those of the version before it.
- An act that adds readers copies nothing before it arrived and counts: a lift, and a change that
  admits experts and specialists to a field that only coordinators read. A folder never takes back a
  value that wider readers could read in it (QA-0).
- An answer that she gives under a restriction waits until the restriction arrived. The computer of
  another coordinator, whose earlier act admits more people, would otherwise read the answer first
  and copy it for them (UC-43 V5.2, QA-0). An exchange that did not complete may bring an answer
  without its restriction too, so no act that counts copies anything until one completes. A file
  left unread for its newer format may hold a restriction as well, and it holds the copies back
  until the update reads it (UC-10 E6).
- No act that counts copies anything while a version of the field lies in a file without proof of
  its place: two stamps or a coordinator's valid witness. A late stamp may still change which
  version counts (UC-10 E11.1), and no folder gives a copy back (QA-0).
- No copy leaves, and every act on readers waits, while Annotation has still to judge a decision on
  late acts that arrived. A copy states the instant from which a coordinator's decision counts its
  answer, because the new readers may not hold the decision (CE-7, D-694).

An answer that arrives after the act, such as one of a computer that was offline, notes its field
again, so the next exchange of the same computer copies that answer too. A decision on late acts
notes every field again (``answer_copies.note_fields_of_decisions``). A coordinator may count an
answer after its copy left, and the mover then writes another copy, which states the instant.
"""

import datetime as dt
import json
import logging
import sqlite3
import uuid
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Protocol

from pydantic import BaseModel, ConfigDict, ValidationError

from pacha.shared_kernel.bus import AnyHandlerFactory, ArrivedRecords, reaction_name
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import FieldReaders, FolderKind
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import ComputerKeyId, ObservationFieldId, PersonId, RecordId
from pacha.shared_kernel.records import Record, Verdict, fingerprint_of
from pacha.shared_kernel.services import RecordOutbox
from pacha.shared_kernel.values import ArrivalKey, Fingerprint
from pacha.synchronisation.answer_copies import ANSWER_COPY, AnswerCopyBody
from pacha.synchronisation.exchange_store import (
    ArrivalHistory,
    ExchangeStore,
    overtaken_records,
)
from pacha.synchronisation.file_parts import record_lines_of
from pacha.synchronisation.held_files import HeldFiles
from pacha.synchronisation.records import LATE_ACTS_DECISION, RecordMaker
from pacha.synchronisation.restricted_fields import (
    ANSWER,
    FOLDER_OF_READERS,
    OBSERVATION_FIELD,
    FieldVersionsSource,
    ThirdFolderHandler,
)

_LOG: Final = logging.getLogger(__name__)
_COUNTS: Final = Verdict.COUNTS.value
# The readers of a field from the fewest people to the most: experts and specialists join the
# coordinators, and every member includes them all (D-354, D-955).
_FROM_FEWEST: Final = (
    FieldReaders.COORDINATORS_ONLY,
    FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS,
    FieldReaders.EVERY_MEMBER,
)

# A version handed again while it waits keeps the arrival that it already has, so handing a record
# twice leaves the rows of one arrival (C52 of D-1079).
_KEEP_VERSION: Final = (
    "INSERT INTO field_readers (record, field, readers, number, author, computer_key,"
    " arrival_stamp) VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (record) DO UPDATE"
    " SET arrival_stamp = COALESCE(excluded.arrival_stamp, arrival_stamp)"
)
_FORGET_VERSION: Final = "DELETE FROM field_readers WHERE record = ?"
_NOTE_FIELD: Final = "INSERT OR IGNORE INTO field_to_move (field) VALUES (?)"
_NOTED_FIELDS: Final = "SELECT field FROM field_to_move ORDER BY field"
_FORGET_FIELD: Final = "DELETE FROM field_to_move WHERE field = ?"
_VERSIONS: Final = (
    "SELECT record, readers, number, author, computer_key, arrival_stamp FROM field_readers"
    " WHERE field = ? ORDER BY number, record"
)
_LAST_ARRIVAL: Final = (
    "SELECT arrival_stamp, record FROM field_readers WHERE field = ? AND arrival_stamp IS NOT NULL"
    " ORDER BY arrival_stamp DESC, record DESC LIMIT 1"
)
_LAST_DECISION: Final = (
    "SELECT arrived_at, id FROM record WHERE type = ? ORDER BY arrived_at DESC, id DESC LIMIT 1"
)
_WAITING_FIELDS: Final = (
    "SELECT DISTINCT field FROM field_readers WHERE arrival_stamp IS NULL ORDER BY field"
)
_WAITING_VERSIONS: Final = (
    "SELECT field, record FROM field_readers WHERE arrival_stamp IS NULL"
    " AND readers IN (SELECT value FROM json_each(?)) ORDER BY number, record"
)


class _VersionBody(BaseModel):
    """The keys of a field version's body that the move reads; the other keys stay unread."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    field: ObservationFieldId
    version: int = 1
    # A deletion names no readers.
    readers: FieldReaders | None = None


class FieldVersionHandler:
    """Keeps the readers that each version of a field gives, and notes the field to move."""

    def __init__(self, own: OwnFile) -> None:
        """Make the handler over the module's file.

        Args:
            own: The module's own file, open for writing.
        """
        self._own = own
        # One handler serves each record type, so this one hands the act on to the handler that
        # names the maker of the third folder (C11 of D-1066).
        self._third = ThirdFolderHandler(own)

    @property
    def reaction(self) -> str:
        """This handler's name with the name of the handler that it composes.

        A version that replaces ``ThirdFolderHandler`` thereby changes the declaration of the
        subscriber's reactions, and the module replays every record (``shared_kernel.bus``).
        """
        kind = type(self)
        return f"{kind.__module__}.{kind.__qualname__}({reaction_name(self._third)})"

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep a version, waiting or arrived, and note its field for the next exchange.

        A coordinator's own act that takes readers away moves the answers from the moment she
        saves it, because its copies must reach the store before the act does (UC-10 V7). A
        version that the arrival check refuses keeps no row, so it moves nothing (D-370).

        Args:
            record: The ObservationField record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        self._third.handle(record, arrival)
        connection = self._own.connection
        try:
            body = _VersionBody.model_validate_json(json.dumps(record.body))
        except ValidationError:
            # Annotation keeps no row of such a version either, and a handler that raised on it
            # would hold back every later record of the module.
            return
        if record.verdict is Verdict.NOT_COUNTED:
            connection.execute(_FORGET_VERSION, (str(record.identifier),))
        else:
            connection.execute(
                _KEEP_VERSION,
                (
                    str(record.identifier),
                    str(body.field),
                    None if body.readers is None else body.readers.value,
                    body.version,
                    str(record.author),
                    record.key,
                    None if arrival is None else to_column(arrival.stamp),
                ),
            )
        connection.execute(_NOTE_FIELD, (str(body.field),))


HANDLERS: Final[Mapping[str, AnyHandlerFactory[OwnFile]]] = MappingProxyType(
    {OBSERVATION_FIELD: FieldVersionHandler}
)
"""The handler of Annotation's field versions, which may change who reads a field."""


@dataclass(frozen=True, slots=True)
class ReadersAct:
    """A version of a field that changed who may read it.

    Attributes:
        record: The version's record.
        readers: The readers that it gave the field.
        author: The coordinator who signed it.
        key: The key of the computer where she signed it, which writes the copies.
        waits: Whether the version waits on this computer, which signed it, so that a rival may
            still win over it.
        takes_readers_away: Whether fewer people read the field under the version than under the
            version before it.
    """

    record: RecordId
    readers: FieldReaders
    author: PersonId
    key: ComputerKeyId
    waits: bool
    takes_readers_away: bool


@dataclass(frozen=True, slots=True)
class _Version:
    """One kept version; ``readers`` is None for a deletion, which names none."""

    record: RecordId
    readers: FieldReaders | None
    number: int
    author: PersonId
    key: ComputerKeyId
    arrived: bool

    @classmethod
    def read(cls, row: Sequence[object]) -> "_Version":
        """Read a row of ``field_readers``, in the order of ``_VERSIONS``."""
        record, readers, number, author, key, stamp = row
        return cls(
            record=RecordId(uuid.UUID(str(record))),
            readers=None if readers is None else FieldReaders(str(readers)),
            number=int(str(number)),
            author=PersonId(uuid.UUID(str(author))),
            key=ComputerKeyId(str(key)),
            arrived=stamp is not None,
        )


def readers_acts(
    connection: sqlite3.Connection, fields: FieldVersionsSource, field: ObservationFieldId
) -> list[ReadersAct]:
    """List the acts that changed who reads a field, the arrived ones first and then her own.

    A version that only renames the field repeats its readers and moves no answer, so it is no
    act. Annotation alone judges which arrived version counts (QA-5, UC-43 E10). A version of this
    computer that still waits counts for its author (D-577), unless a rival with its number, or a
    later one, already arrived and counts: that rival replaced the same version first, so the
    waiting one will lose (D-370).

    Args:
        connection: The connection of the module's own file.
        fields: Which versions of a field Annotation counts.
        field: The field.

    Returns:
        The acts in the order of their versions. The last one gave the field the readers that it
        has now on this computer; without any, the field has the readers that it began with, which
        are every member.
    """
    versions = [_Version.read(row) for row in connection.execute(_VERSIONS, (str(field),))]
    counted = [each for each in versions if each.arrived and fields.version_counts(each.record)]
    last = max((each.number for each in counted), default=0)
    waiting = [each for each in versions if not each.arrived and each.number > last]
    acts: list[ReadersAct] = []
    before = FieldReaders.EVERY_MEMBER
    for each in (*counted, *waiting):
        if each.readers is None or each.readers is before:
            continue
        fewer = _FROM_FEWEST.index(each.readers) < _FROM_FEWEST.index(before)
        acts.append(
            ReadersAct(
                record=each.record,
                readers=each.readers,
                author=each.author,
                key=each.key,
                waits=not each.arrived,
                takes_readers_away=fewer,
            )
        )
        before = each.readers
    return acts


def _folders_read_by_more(readers: FieldReaders) -> frozenset[FolderKind]:
    """Name the folders that these readers read together with other people."""
    wider = _FROM_FEWEST[_FROM_FEWEST.index(readers) + 1 :]
    return frozenset(FOLDER_OF_READERS[each] for each in wider)


def _states_the_instant(answer: str, stated: str) -> str:
    """Give the SQL condition that a copy states the instant from which a decision counts an answer.

    ?6 maps each answer that a decision counted to that instant. Any copy will do for an answer that
    this computer knows no decision of, since the copy of another computer may know one.

    Args:
        answer: The column of the answer's identifier.
        stated: The column of the instant that the copy states.
    """
    return (
        "NOT EXISTS (SELECT 1 FROM json_each(?6) AS decided"  # noqa: S608  # nosec B608  # Fixed columns, no value.
        f" WHERE decided.key = {answer} AND decided.value IS NOT {stated})"
    )


def _copy_lies(answer: str, line: str, folder: str, also: str = "TRUE") -> str:
    """Give the SQL condition that a copy which counts brings an answer's line into a folder.

    A line names one record, so the identifier beside it only lets SQLite use the table's index.

    Args:
        answer: The column of the answer's identifier.
        line: The column of its line's fingerprint.
        folder: The comparison that the copy's folder has to pass.
        also: A further condition on the copy's row, ``other``.
    """
    return (
        "EXISTS (SELECT 1 FROM carried_answer AS other"  # noqa: S608  # nosec B608  # Fixed columns, no value.
        " JOIN record AS twin ON twin.id = other.copy AND twin.verdict = ?1"
        " JOIN received_file AS place ON place.fingerprint = twin.file"
        f" WHERE other.identifier = {answer} AND other.line = {line} AND place.folder {folder}"
        f" AND {also})"
    )


def _has_its_copy(answer: str, line: str) -> str:
    """Give the SQL condition that the folder ?3 needs no copy of an answer's line from here.

    This computer wrote the copy already, or a copy that counts lies there, and it states the
    instant from which a decision counts the answer.

    Args:
        answer: The column of the answer's identifier.
        line: The column of its line's fingerprint.
    """
    stated_there = _states_the_instant(answer, "other.counted_from")
    return (
        "(EXISTS (SELECT 1 FROM copied_answer AS done"  # noqa: S608  # nosec B608  # Fixed columns, no value.
        f" WHERE done.line = {line} AND done.folder = ?3"
        f" AND {_states_the_instant(answer, 'done.counted_from')})"
        f" OR {_copy_lies(answer, line, '= ?3', stated_there)})"
    )


_IN_SOURCES: Final = "IN (SELECT value FROM json_each(?5))"

# The answers that this computer holds as originals outside the folder, without a copy in it that
# states the instant from which a decision counts the answer (``_states_the_instant``). A
# blanking carries the type «Answer» too and holds no value, so it takes no copy (D-953). A copy
# that another computer wrote into the folder serves its readers as well as one of this computer.
# The file has a row for each path where the store holds its bytes, so DISTINCT takes an answer
# once. ?4 lists the records that a copied answer overtakes, which give no answer (UC-10 E17.2). ?5
# lists the folders that the act may copy from, where the answer has to lie as the original or as a
# copy that counts. A waiting act names fewer of them than an act that counts (``_moved``).
_ORIGINALS_LACKING: Final = (
    "SELECT DISTINCT record.id,"  # noqa: S608  # nosec B608  # Fixed columns, no value.
    " record.line, record.arrived_at, record.file FROM record"
    " JOIN received_file ON received_file.fingerprint = record.file"
    " WHERE record.type = ?7 AND record.verdict = ?1 AND received_file.folder <> ?3"
    " AND json_extract(record.body, '$.field') = ?2"
    " AND json_extract(record.body, '$.blanked') IS NULL"
    " AND record.id NOT IN (SELECT value FROM json_each(?4))"
    f" AND NOT {_has_its_copy('record.id', 'record.line')}"
    f" AND (received_file.folder {_IN_SOURCES}"
    f" OR {_copy_lies('record.id', 'record.line', _IN_SOURCES)})"
)
# The same for the answers that this computer holds only through a copy. The first copy that
# counts gives the answer here, as in the history, so its line and arrival travel on.
_CARRIED_LACKING: Final = (
    "SELECT carried.identifier,"  # noqa: S608  # nosec B608  # Fixed columns, no value.
    " carried.line, carried.arrived_at,"
    " json_extract(copy.body, '$.line') FROM carried_answer AS carried"
    " JOIN record AS copy ON copy.id = carried.copy AND copy.verdict = ?1"
    " WHERE json_extract(carried.body, '$.field') = ?2"
    " AND NOT EXISTS (SELECT 1 FROM record AS original WHERE original.id = carried.identifier"
    " AND (original.line, original.file) NOT IN (SELECT line, file FROM blanked_record)"
    " AND original.id NOT IN (SELECT value FROM json_each(?4)))"
    " AND NOT EXISTS (SELECT 1 FROM carried_answer AS other"
    " JOIN record AS twin ON twin.id = other.copy AND twin.verdict = ?1"
    " WHERE other.identifier = carried.identifier AND (other.arrived_at, other.line, other.copy)"
    " < (carried.arrived_at, carried.line, carried.copy))"
    f" AND NOT {_has_its_copy('carried.identifier', 'carried.line')}"
    f" AND {_copy_lies('carried.identifier', 'carried.line', _IN_SOURCES)}"
)
_NOTE_COPIED: Final = (
    "INSERT INTO copied_answer (line, folder, counted_from) VALUES (?, ?, ?)"
    " ON CONFLICT (line, folder) DO UPDATE SET counted_from = excluded.counted_from"
)


class MovedFields(FieldVersionsSource, Protocol):
    """What the move and the blanking read of a field, as ``FieldView`` gives it (C12 of D-1066)."""

    def readers_of(self, field: ObservationFieldId) -> FieldReaders | None:
        """Name who may read a field's answers now, or None for a field not held here."""

    def has_reached(self, arrival: ArrivalKey, history: ArrivedRecords) -> bool:
        """Tell whether Annotation handled every record that arrived up to a place in the history.

        Args:
            arrival: The arrival key of the last record that the caller asks about.
            history: The records that arrived on this computer.

        Returns:
            False while Annotation has still to judge a record up to that place.
        """
        raise NotImplementedError

    def counted_by_decision(self, field: ObservationFieldId) -> Mapping[RecordId, dt.datetime]:
        """Give the answers to a field that a coordinator's decision counted (CE-7).

        Args:
            field: The field.

        Returns:
            Each such answer with the instant from which it counts.
        """
        raise NotImplementedError


@dataclass(frozen=True, slots=True)
class AnswerMover:
    """Writes the answer copies of the fields whose readers this computer's person changed.

    Attributes:
        own: The module's own file.
        fields: The versions that count and how far Annotation judged them, from its file.
        folders: The organisation's three folders by kind, whether or not the store holds each.
        held: Gives the folders among them that the store holds now, which can take the copies.
        outbox: The outbox, which takes the copies and remembers every key of this computer.
        maker: Makes this computer's records, signed by its key.
    """

    own: OwnFile
    fields: MovedFields
    folders: Mapping[FolderKind, SharedFolder]
    held: Callable[[], Mapping[FolderKind, SharedFolder]]
    outbox: RecordOutbox
    maker: RecordMaker

    def write(self, *, holds_every_file: bool) -> frozenset[RecordId]:
        """Write the copies that each noted field lacks, on the computer that signed its act.

        A field stays noted for the next exchange while any of the following holds:

        - An act of this computer's person on the field waits.
        - Annotation has still to judge a version of the field or a decision on late acts.
        - The store lacks the folder of the field's copies.
        - A file of the store may be missing here.
        - A version of the field lies in a file without proof of its place.

        Args:
            holds_every_file: Whether the last exchange received and applied every file that it
                found in the store. Otherwise this computer may hold an answer without the
                restriction that another coordinator gave it under, so an act that counts copies
                nothing.

        Returns:
            The records that must wait in the outbox during this send (``held_back``).
        """
        noted = self.own.connection.execute(_NOTED_FIELDS).fetchall()
        # The look reads every line of the files that wait, so one look serves all the noted fields,
        # and a send that meets none skips it.
        versions = ExchangeStore(self.own).bodies_without_proof(OBSERVATION_FIELD) if noted else []
        unproven = {str(version.get("field")) for version in versions}
        for (text,) in noted:
            field = ObservationFieldId(uuid.UUID(str(text)))
            if self._moved(field, may_change=not holds_every_file or str(text) in unproven):
                with self.own.transaction() as connection:
                    connection.execute(_FORGET_FIELD, (str(text),))
        return self.held_back()

    def _moved(self, field: ObservationFieldId, *, may_change: bool) -> bool:
        """Write the copies that a field lacks now, and tell whether the move is complete.

        A waiting act copies only from the folders that more people read, since a rival may still
        win over it and nobody may then read an answer for the first time (QA-0). The field stays
        noted, and the other answers move once the act arrived and counts. An act that counts copies
        from every folder. Neither rule asks whether the store holds the third folder now: once an
        act that admitted experts and specialists lost, no act names that folder any more, and an
        answer given under the lost act still lies there (UC-43 E10).

        Args:
            field: The field.
            may_change: Whether a file that is missing here, or one without proof of its place, may
                still change which version of the field counts. An act that counts then copies
                nothing, since no folder gives a copy back (QA-0, UC-10 E11.1).

        Returns:
            Whether the field needs no further look before its next version or answer.
        """
        acts = readers_acts(self.own.connection, self.fields, field)
        waiting = [act for act in acts if act.waits]
        if waiting:
            # A copy made now could lack the instant of a decision that Annotation has still to
            # judge, so the act waits for its copies (``_behind_its_copies``).
            if self._decisions_judged():
                for act in waiting:
                    if act.takes_readers_away:
                        self._copy(field, act, _folders_read_by_more(act.readers))
            return False
        if may_change or not self._annotation_judged(field):
            return False
        # The act keeps naming the key that signed it after this computer took a new one, such as
        # after a restore from a backup, so the outbox tells whether the key was ever its own
        # (UC-10 E12.3).
        if not acts or not self.outbox.remembers_key(acts[-1].key):
            return True
        return self._copy(field, acts[-1], FolderKind)

    def _annotation_judged(self, field: ObservationFieldId) -> bool:
        """Tell whether Annotation judged every version of a field and every decision on late acts.

        A version that Annotation has still to judge counts for nothing yet, so an earlier act of
        another computer would seem in force, and this computer would forget the field for good.
        A copy of a late answer states the instant from which a decision counts it, and no folder
        gives a copy back, so Annotation has to know every decision first (CE-7).
        """
        return self._judged_last(_LAST_ARRIVAL, str(field)) and self._decisions_judged()

    def _decisions_judged(self) -> bool:
        """Tell whether Annotation judged every decision on late acts that arrived (CE-7)."""
        return self._judged_last(_LAST_DECISION, LATE_ACTS_DECISION)

    def _judged_last(self, query: str, parameter: str) -> bool:
        """Tell whether Annotation judged the record that a query gives as the last to arrive."""
        row = self.own.connection.execute(query, (parameter,)).fetchone()
        if row is None:
            return True
        last = ArrivalKey(dt.datetime.fromisoformat(str(row[0])), RecordId(uuid.UUID(str(row[1]))))
        return self.fields.has_reached(last, ArrivalHistory(self.own))

    def held_back(self) -> frozenset[RecordId]:
        """Name the records that no file may carry now, as this computer holds its acts.

        Returns:
            Her answers behind a restriction that waits, and the records of an act whose copies
            this computer cannot write yet.
        """
        return self._behind_a_restriction() | self._behind_its_copies()

    def _behind_a_restriction(self) -> frozenset[RecordId]:
        """Name her answers to each field from which a waiting act of hers takes readers away.

        Only the coordinators' folder and the third folder hold answers that she gave under such
        an act. The act's blankings lie in the shared folder and leave with it (UC-10 V7.4). An
        act whose file lacks its stamps still waits, since no other computer counts it yet. The
        rule compares no times, so an answer that she gave before the act, under an earlier one,
        waits with the others and leaves once the act arrived.
        """
        connection = self.own.connection
        restricted = {
            str(field)
            for (field,) in connection.execute(_WAITING_FIELDS).fetchall()
            if any(
                act.waits and act.takes_readers_away
                for act in readers_acts(
                    connection, self.fields, ObservationFieldId(uuid.UUID(str(field)))
                )
            )
        }
        # Most sends meet no such act, and reading the outbox costs each one a pass over it.
        if not restricted:
            return frozenset()
        return frozenset(
            record.identifier
            for kind in (FolderKind.COORDINATORS_FOLDER, FolderKind.THIRD_FOLDER)
            for record in self.outbox.records_for(self.folders[kind])
            if record.type == ANSWER and str(record.body.get("field")) in restricted
        )

    def _behind_its_copies(self) -> frozenset[RecordId]:
        """Name the records of each act whose copies this computer cannot write yet.

        An act that admits experts and specialists waits while the store refuses the third folder,
        since every computer takes that folder as made once such an act arrived and counts
        (``ThirdFolder``). Every act waits while Annotation has still to judge a decision on late
        acts, whose instant the copies state (CE-7). Every later record that names the act's field
        waits too: the setting and the blankings that she saved with the act, since a blanking must
        not leave before the copies (UC-10 V7), and any later version of the field, since it
        replaces the act's version.

        Returns:
            The records that no file of this exchange may carry.
        """
        held = self.held()
        if not self._decisions_judged():
            waiting = list(FieldReaders)
        elif FolderKind.THIRD_FOLDER not in held:
            waiting = [FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS]
        else:
            return frozenset()
        readers = json.dumps([each.value for each in waiting])
        first: dict[str, str] = {}
        for field, act in self.own.connection.execute(_WAITING_VERSIONS, (readers,)):
            first.setdefault(str(field), str(act))
        waits: set[RecordId] = set()
        begun: set[str] = set()
        # The outbox lists the records in the order she saved them, the act before its others.
        for record in self.outbox.records_for(held[FolderKind.SHARED_FOLDER]):
            field = str(record.body.get("field"))
            if first.get(field) == str(record.identifier):
                begun.add(field)
            if field in begun:
                waits.add(record.identifier)
        return frozenset(waits)

    def _copy(
        self, field: ObservationFieldId, act: ReadersAct, lying_in: Iterable[FolderKind]
    ) -> bool:
        """Write the copies that the folder of an act's readers lacks.

        Args:
            field: The field whose answers move.
            act: The act that names the folder and the copies' author.
            lying_in: The folders that the act may copy from.

        Returns:
            False while the store holds no folder for the readers, so the copies have to wait.
        """
        folder = self.held().get(FOLDER_OF_READERS[act.readers])
        if folder is None:
            return False
        sources = json.dumps([self.folders[kind].folder for kind in lying_in])
        # Whoever reads the new folder may read no folder that holds the decision, so the copy
        # states the instant from which the decision counts the answer (CE-7, D-694).
        decided = self.fields.counted_by_decision(field)
        asked = self._asked(folder, field, sources, decided)
        bodies = [
            body.model_copy(update={"counted_from": decided.get(body.answer)})
            for body in (*self._originals(field, asked), *self._carried(asked))
        ]
        if not bodies:
            return True
        # The folder rule knows no copies, so ``append`` would file each one in the shared folder,
        # where every member could read the restricted value (D-955). ``append_to`` must therefore
        # always name the folder of the act.
        self.outbox.append_to(
            folder, *(self.maker.make(ANSWER_COPY, body, author=act.author) for body in bodies)
        )
        # The outbox keeps a file of its own, so a power cut between the two writes can only make
        # the next exchange copy these answers again; each still counts once (D-577).
        with self.own.transaction() as connection:
            connection.executemany(
                _NOTE_COPIED,
                [
                    (body.fingerprint, folder.folder, to_column(body.counted_from))
                    for body in bodies
                ],
            )
        return True

    def _originals(self, field: ObservationFieldId, asked: tuple[str, ...]) -> list[AnswerCopyBody]:
        rows = self.own.connection.execute(_ORIGINALS_LACKING, (*asked, ANSWER)).fetchall()
        # One pass over each held file gives the lines of all its answers.
        lines: dict[str, bytes] = {}
        held = HeldFiles(self.own)
        for file in dict.fromkeys(str(row[3]) for row in rows):
            content = held.content_of(Fingerprint(file))
            if content is None:
                # A file accepted before PACHA kept the bytes of accepted files has no line to
                # copy, and the field is forgotten afterwards, so the log alone tells of it.
                _LOG.warning("file %s has no kept bytes; field %s lacks its answers", file, field)
                continue
            lines |= {str(fingerprint_of(line)): line for line in record_lines_of(content)}
        return [
            _body(answer, named, lines[str(named)].decode(), stamp)
            for answer, named, stamp, _ in rows
            if str(named) in lines
        ]

    def _carried(self, asked: tuple[str, ...]) -> list[AnswerCopyBody]:
        rows = self.own.connection.execute(_CARRIED_LACKING, asked).fetchall()
        return [_body(answer, named, str(line), stamp) for answer, named, stamp, line in rows]

    def _asked(
        self,
        folder: SharedFolder,
        field: ObservationFieldId,
        sources: str,
        decided: Mapping[RecordId, dt.datetime],
    ) -> tuple[str, ...]:
        """Give the parameters ?1 to ?6, which both queries read."""
        overtaken = [str(record) for record in overtaken_records(self.own.connection)]
        instants = {str(answer): to_column(since) for answer, since in decided.items()}
        return (
            _COUNTS,
            str(field),
            folder.folder,
            json.dumps(overtaken),
            sources,
            json.dumps(instants),
        )


def _body(answer: object, fingerprint: object, line: str, stamp: object) -> AnswerCopyBody:
    return AnswerCopyBody(
        answer=RecordId(uuid.UUID(str(answer))),
        fingerprint=Fingerprint(str(fingerprint)),
        line=line,
        arrived_at=dt.datetime.fromisoformat(str(stamp)),
    )
