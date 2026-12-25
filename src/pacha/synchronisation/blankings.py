"""The blanking of the records whose text a coordinator's act took away (UC-10 V7, V8; D-953).

A saved record never changes, except that a coordinator's signed act may take its body. The
following acts name records, and each act reaches every computer as any other record does:

- An ``Answer`` record marked blanked, which Annotation writes for each earlier answer of a
  restricted field (UC-43 V7.4, D-957), names the answer and its later versions.
- A ``MessageErasure`` record names one message (UC-45 V7, D-957).
- A ``RecordBlanking`` record, which this module writes, names the ``Station`` records that hold a
  protected station's position at about 1 km (UC-10 V8, D-998), and the ``AnswerCopy`` records
  that carry a restricted answer in a folder with wider readers than its field.

Each computer blanks its own copies once the act arrived and counts, so the act always goes before
the copies (D-987). A coordinator's computer then writes its blanked copies over the store's ones
(``repairs``). The following two rules keep an answer that its readers may still read:

- An answer goes only from a folder with wider readers than its field has now, so an answer whose
  field was opened again stays.
- A coordinator's computer blanks a counted answer only once it holds a counted copy of the answer
  in a folder of the field's readers, whichever of the act and the copy arrived first.

An act may stop counting after it blanked a record, since a late file may change the order of the
arrivals (D-694). The text stays lost then, and the other records of the file must not follow it,
so this computer remembers each line that an act took while the act counted (``held_files``).

A computer that never synchronises again, and a backup made before the act, keep the text.
"""

import datetime as dt
import json
import sqlite3
import uuid
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Protocol

from pydantic import JsonValue

from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.enumerations import FieldReaders, FolderKind
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import ObservationFieldId, PersonId, RecordId, StationId
from pacha.shared_kernel.records import Record, Verdict, make_record
from pacha.shared_kernel.services import RecordOutbox, TrustedClock
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.answer_copies import ANSWER_COPY
from pacha.synchronisation.blanking_rows import keep_blanking_rows, targets_of
from pacha.synchronisation.exchange_store import (
    ExchangeStore,
    ReadRecord,
    ReceivedFile,
)
from pacha.synchronisation.misplaced_copies import has_wider_readers
from pacha.synchronisation.records import (
    MESSAGE,
    MESSAGE_ERASURE,
    RECORD_BLANKING,
    STATION,
    VERSION,
    RecordBlankingBody,
    RecordMaker,
)
from pacha.synchronisation.restricted_fields import ANSWER, FOLDER_OF_READERS
from pacha.synchronisation.witnesses import CoordinatorRoles

_COUNTS: Final = Verdict.COUNTS.value
WAITS_FOR_ACT: Final = dt.timedelta(days=1)
"""How long a file with a blanked line waits for the act that took its body (D-987)."""

# Each act takes the body of its own types of record alone, so an act on a message, for example,
# can never blank an answer.
_TAKEN_BY: Final[Mapping[str, frozenset[str]]] = {
    ANSWER: frozenset({ANSWER}),
    MESSAGE_ERASURE: frozenset({MESSAGE}),
    RECORD_BLANKING: frozenset({STATION, ANSWER_COPY}),
}
_ACTS: Final = (
    "SELECT act.type, act.author, act.arrived_at, blanking.target"
    " FROM blanking JOIN record AS act ON act.id = blanking.act AND act.verdict = ?"
)
_ACTS_OF_ANY_VERDICT: Final = (
    "SELECT act.type, blanking.target FROM blanking JOIN record AS act ON act.id = blanking.act"
)
# An act of this computer has no row in ``record`` until its own file arrives.
_WAITING_TO_ARRIVE: Final = "SELECT target FROM blanking WHERE act NOT IN (SELECT id FROM record)"
_COPIES_OF_LINE: Final = (
    "SELECT received_file.folder FROM carried_answer AS carried"
    " JOIN record AS copy ON copy.id = carried.copy AND copy.verdict = ?"
    " JOIN received_file ON received_file.fingerprint = copy.file WHERE carried.line = ?"
)
_CARRIED_IN: Final = (
    "SELECT carried.copy, carried.line, carried.body, received_file.folder"
    " FROM carried_answer AS carried"
    " JOIN record AS copy ON copy.id = carried.copy AND copy.verdict = ?1"
    " JOIN received_file ON received_file.fingerprint = copy.file"
    " WHERE (carried.identifier IN (SELECT value FROM json_each(?2))"
    " OR carried.superseded_record IN (SELECT value FROM json_each(?2)))"
)
_STATIONS: Final = (
    "SELECT record.id, record.body, record.verdict FROM record WHERE record.type = ?"
    " AND record.line NOT IN (SELECT line FROM blanked_record)"
    " ORDER BY record.arrived_at, record.id"
)


class FieldFolders(Protocol):
    """Says who reads a field now, as Annotation's ``FieldView`` does (C12 of D-1066)."""

    def readers_of(self, field: ObservationFieldId) -> FieldReaders | None:
        """Name who may read a field's answers, or None for a field not held here."""


class ProtectedStations(Protocol):
    """Names the stations that a sensitive species protects, as the Field register derives them."""

    def protected(self) -> frozenset[StationId]:
        """List the stations whose position every member but a coordinator sees at about 11 km."""


type Coarsener = Callable[[Mapping[str, JsonValue]], dict[str, JsonValue] | None]
"""Gives a Station record's body at about 11 km, or None for a body that is as coarse already."""


@dataclass(frozen=True, slots=True)
class StationTexts:
    """What the blanking of a protected station's records needs of the Field register (D-998).

    Attributes:
        stations: The protected stations.
        coarser: The Field register's own function, so both modules write one body (C14 of D-1066).
    """

    stations: ProtectedStations
    coarser: Coarsener


@dataclass(frozen=True)
class NamedRecords:
    """The records that some acts name, by the type of record that each act may blank.

    Attributes:
        targets: The named records of each record type.
        leaves: Tells whether an answer must leave a folder, given its body and the folder.
    """

    targets: Mapping[str, frozenset[RecordId]]
    leaves: Callable[[Mapping[str, JsonValue], str], bool]

    def names(self, record: Record) -> bool:
        """Tell whether an act names a record."""
        named = self.of_type(record.type)
        # A later version of an answer holds the whole answer again, so the act on the answer
        # takes the body of each version too. An act on any other type names each record itself.
        return record.identifier in named or (
            record.type == ANSWER and record.superseded_record in named
        )

    def of_type(self, kind: str) -> frozenset[RecordId]:
        """List the named records of one record type."""
        return self.targets.get(kind, frozenset())

    def account_for(self, blanked: Iterable[ReadRecord]) -> bool:
        """Tell whether an act names every blanked record of a file."""
        return all(self.names(read.record) for read in blanked)

    def takes(self, record: Record, folder: str) -> bool:
        """Tell whether a record that still holds its body must lose it in a folder."""
        # The act on an answer is an Answer record too. It supersedes the answer's first record, so
        # its own act names it, and it holds no text.
        if record.body.get("blanked") is not None or not self.names(record):
            return False
        return record.type != ANSWER or self.leaves(record.body, folder)


@dataclass(frozen=True, slots=True)
class _TakenRecords:
    """The arrived records that the acts take and that still hold their body on this computer.

    Attributes:
        going: The records that must lose their body now.
        needed: The answers that a coordinator's computer keeps until a copy of each one counts.
    """

    going: frozenset[RecordId]
    needed: frozenset[RecordId]


@dataclass(frozen=True)
class Blankings:  # pylint: disable=too-many-instance-attributes  # One field per service that the blanking uses.
    """Blanks what the counted acts name on this computer, and writes this module's own act.

    Attributes:
        own: The module's own file.
        roles: Who held the coordinator role, and when.
        clock: The trusted clock.
        maker: The maker of this computer's records.
        outbox: The outbox, which takes the act.
        bus: The bus, which hands the act to the modules at once (D-577).
        kinds: The kind of each of the organisation's folders, by the folder's name.
        fields: Who reads each field, or None on a computer that moves no answer.
        stations: The protected stations, or None on a computer that blanks no position.
    """

    own: OwnFile
    roles: CoordinatorRoles
    clock: TrustedClock
    maker: RecordMaker
    outbox: RecordOutbox
    bus: RecordBus
    kinds: Mapping[str, FolderKind] = MappingProxyType({})
    fields: FieldFolders | None = None
    stations: StationTexts | None = None

    def is_coordinator(self, member: PersonId) -> bool:
        """Tell whether this computer's person holds the coordinator role now."""
        return self.roles.is_coordinator(member, self.clock.now())

    def named(self) -> NamedRecords:
        """List the records that the acts name, once each act arrived and counts.

        The arrival check refuses a ``RecordBlanking`` or a ``MessageErasure`` whose author was no
        coordinator (D-190). Every member may write an ``Answer``, so an answer's blanking counts
        only when its author was a coordinator at the act's arrival.
        """
        return self._named(
            (str(kind), str(target))
            for kind, author, arrived_at, target in self._connection.execute(_ACTS, (_COUNTS,))
            if kind != ANSWER
            or self.roles.is_coordinator(
                PersonId(uuid.UUID(str(author))), dt.datetime.fromisoformat(str(arrived_at))
            )
        )

    def claimed(self, unapplied: Iterable[Record]) -> NamedRecords:
        """List the records that every act here names, whether or not the act counts.

        An act may count only once a file that waits for that very act applies, such as the file
        that grants the act's author her role. ``Incoming`` finds these files with this list.

        Args:
            unapplied: The records of the files that wait, whose acts have no row yet.
        """
        rows = self._connection.execute(_ACTS_OF_ANY_VERDICT).fetchall()
        waiting = [(record.type, target) for record in unapplied for target in targets_of(record)]
        return self._named([*((str(kind), str(target)) for kind, target in rows), *waiting])

    def _named(self, acts: Iterable[tuple[str, str]]) -> NamedRecords:
        """Sort what acts name by record type, given the type and one target of each act."""
        targets: dict[str, set[RecordId]] = {}
        for kind, target in acts:
            named = _record_id(target)
            if named is not None:
                for taken in _TAKEN_BY[kind]:
                    targets.setdefault(taken, set()).add(named)
        return NamedRecords(
            targets={kind: frozenset(names) for kind, names in targets.items()},
            leaves=self._leaves,
        )

    def apply(self, member: PersonId) -> int:
        """Blank each named record in this computer's copies and rows.

        A second call finds nothing left to blank, so an act handed twice changes nothing, and a
        call that a power cut stopped goes on at the next exchange (C52 of D-1079, D-577).

        This computer keeps a named body in a file that waits, and in an answer that it still
        needs. Each call therefore also gives the backups those files without the bodies
        (``ExchangeStore.blank_for_backups``).

        Args:
            member: The person of this computer.

        Returns:
            The number of records that lost their body.
        """
        named = self.named()
        store = ExchangeStore(self.own)
        taken = self._taken(named, holds_answers=self.is_coordinator(member))
        count = store.blank(taken.going, named.takes) if taken.going else 0
        # The versions for the backups come last, because ``blank`` writes the row of a file anew
        # and the new row holds none.
        store.blank_for_backups(named.takes, taken.needed)
        return count

    def files_without_act(self) -> list[ReceivedFile]:
        """List the accepted files that hold a blanked line which no act that counts took."""
        blanked = ExchangeStore(self.own).newly_blanked_files()
        named = self.named()
        return [file for file, records in blanked if not named.account_for(records)]

    def remember_taken(self) -> None:
        """Remember every blanked line of the accepted files as one that an act took.

        ``Incoming`` calls this once ``files_without_act`` lists no file, so an act that counts
        names each line. The line stays taken from then on, whatever a later judgement says of the
        act (UC-10 V7.4, D-694).
        """
        store = ExchangeStore(self.own)
        for _, records in store.newly_blanked_files():
            store.held.remember_taken(read.fingerprint for read in records)

    def write_act(self, member: PersonId) -> bool:
        """Sign the act on the records that no act names yet, on a coordinator's computer.

        The first coordinator's computer to synchronise after a station became protected signs the
        act (UC-10 V8.1, D-998). The station's new record at about 11 km goes in the same file,
        before the act, so no computer blanks the old position before it holds the new one.

        Args:
            member: The person of this computer.

        Returns:
            True when an act now waits in the outbox, which leaves at once.
        """
        if not self.is_coordinator(member):
            return False
        named = self.named()
        waiting = frozenset(
            RecordId(uuid.UUID(str(target)))
            for (target,) in self._connection.execute(_WAITING_TO_ARRIVE)
        )
        # An act that the arrival check refused blanks nothing, so it holds no later act back.
        records, replacements = self._fine_positions(member, named.of_type(STATION) | waiting)
        records += self._copies_left_behind(named, waiting)
        if not records:
            return False
        act = self.maker.make(
            RECORD_BLANKING, RecordBlankingBody(records=tuple(records)), author=member
        )
        # The outbox takes the act first. A power cut before the rows costs at worst a second act
        # on the same records, which changes nothing (D-577, C52 of D-1079).
        self.outbox.append(*replacements, act)
        with self.own.transaction() as connection:
            # The rows stop a second act on the same records while this one waits for its arrival.
            keep_blanking_rows(connection, act)
        self.bus.hand_on_waiting([*replacements, act])
        return True

    @property
    def _connection(self) -> sqlite3.Connection:
        return self.own.connection

    def _taken(self, named: NamedRecords, *, holds_answers: bool) -> _TakenRecords:
        """Sort the named records that still hold their body into those that go and those needed."""
        targets = frozenset[RecordId]().union(*named.targets.values())
        found = ExchangeStore(self.own).records_with_body(targets, named.targets.keys())
        going: set[RecordId] = set()
        needed: set[RecordId] = set()
        for record, line, folder in found:
            if named.takes(record, folder):
                waits = holds_answers and self._waits_for_copy(record, line)
                (needed if waits else going).add(record.identifier)
        return _TakenRecords(going=frozenset(going), needed=frozenset(needed))

    def _waits_for_copy(self, record: Record, line: Fingerprint) -> bool:
        """Tell whether a coordinator's computer still keeps an answer for want of a copy (BL4)."""
        counts = record.type == ANSWER and record.verdict is Verdict.COUNTS
        return counts and not self._is_copied(record.body, line)

    def _folder_kind_of(self, body: Mapping[str, JsonValue]) -> FolderKind | None:
        """Give the kind of the folder that an answer's field files its answers in now."""
        named = body.get("field")
        if self.fields is None or not isinstance(named, str):
            return None
        readers = self.fields.readers_of(ObservationFieldId(uuid.UUID(named)))
        return None if readers is None else FOLDER_OF_READERS[readers]

    def _leaves(self, body: Mapping[str, JsonValue], folder: str) -> bool:
        """Tell whether a folder has wider readers than an answer's field has now."""
        kept, lies = self._folder_kind_of(body), self.kinds.get(folder)
        return kept is not None and lies is not None and has_wider_readers(lies, kept)

    def _is_copied(self, body: Mapping[str, JsonValue], line: Fingerprint) -> bool:
        """Tell whether a counted copy of an answer lies in a folder of its field's readers."""
        rows = self._connection.execute(_COPIES_OF_LINE, (_COUNTS, line)).fetchall()
        return any(not self._leaves(body, str(folder)) for (folder,) in rows)

    def _copies_left_behind(
        self, named: NamedRecords, waiting: frozenset[RecordId]
    ) -> list[RecordId]:
        """Name the answer copies that lie where a field's readers no longer are.

        A field that was opened and restricted again leaves copies of its answers in the wider
        folder (UC-43 V7). Annotation's act names the answer, so this module names the copies.

        Args:
            named: The records that the acts which count name.
            waiting: The records that an act of this computer names until it arrives.
        """
        answers = json.dumps(sorted(str(answer) for answer in named.of_type(ANSWER)))
        rows = self._connection.execute(_CARRIED_IN, (_COUNTS, answers)).fetchall()
        left = {
            RecordId(uuid.UUID(str(copy)))
            for copy, line, text, folder in rows
            if self._leaves(json.loads(text), str(folder))
            and self._is_copied(json.loads(text), Fingerprint(str(line)))
        }
        return sorted(left - named.of_type(ANSWER_COPY) - waiting)

    def _fine_positions(
        self, member: PersonId, named: frozenset[RecordId]
    ) -> tuple[list[RecordId], list[Record]]:
        """Name each protected station's records at about 1 km, and write its coarser record.

        A record that counts for nothing, such as one sent after its author's role ended, holds
        the position too, so the act names it with the others (UC-10 V8.1, E9).

        Args:
            member: The coordinator who signs the act.
            named: The records that an act names already.

        Returns:
            The records to blank, and one new record for each station whose last record is fine.
        """
        if self.stations is None:
            return [], []
        protected = {str(station) for station in self.stations.stations.protected()}
        if not protected:
            return [], []
        fine: list[RecordId] = []
        last: dict[str, tuple[RecordId, dict[str, JsonValue] | None]] = {}
        for identifier, text, verdict in self._connection.execute(_STATIONS, (STATION,)).fetchall():
            body = json.loads(text)
            if str(body.get("id")) not in protected:
                continue
            record = RecordId(uuid.UUID(str(identifier)))
            coarser = self.stations.coarser(body)
            if verdict == _COUNTS:
                last[str(body["id"])] = (record, coarser)
            if coarser is not None and record not in named:
                fine.append(record)
        replacements = [
            make_record(
                self.clock,
                record_type=STATION,
                version=VERSION,
                author=member,
                key=self.maker.key,
                body=body,
                superseded_record=record,
            )
            for record, body in last.values()
            if body is not None and record in fine
        ]
        return fine, replacements


def _record_id(text: str) -> RecordId | None:
    # An act's body may name anything, and a text that is no identifier names no record.
    try:
        return RecordId(uuid.UUID(text))
    except ValueError:
        return None
