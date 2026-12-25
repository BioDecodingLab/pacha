"""Where each act on a restricted field goes, and which computer makes the third folder.

A coordinator may keep a field's answers to the coordinators, or to the coordinators, experts and
specialists (D-360, D-955). Each answer that this computer saves from then on waits in the outbox
for the folder that the field's readers admit (UC-43 V5.2, V7.4). Annotation keeps the readers of
each field, and this module reads them through Annotation's ``FieldView`` (D-1038, D-1057). A
message about a restricted field follows the same readers, because its text can give away an answer
(UC-45 V9). The following parts make the rule:

- ``AnswerFolderRule`` files an answer or a message by its field's readers and a decision on late
  acts by the folder that it names, and hands every other record to the rule of record types (C11
  and C17 of D-1066).
- ``every_member_reads`` tells whether this computer knows that every member may read an answer or
  a behaviour span. The file of a person's unsent answers locks every other one (rule 25 of D-993,
  ``unsent_answers``).
- ``ThirdFolderHandler`` keeps each act that admits experts and specialists to a field. The
  handler of field versions calls it (``answer_moves``), since one handler serves each type.
- ``ThirdFolder`` names the first of those acts in arrival order that Annotation counts, as
  Annotation's ``FieldView`` tells, so this module copies none of Annotation's rules.
- ``ThirdFolderMaker`` makes the third folder in the cloud store at the next exchange of the
  computer that signed that act, before that exchange sends anything.

Synchronisation may not import Annotation (C14 of D-1066), so this module names Annotation's
record types and the keys of their bodies by the text that the records carry.
"""

import datetime as dt
import sqlite3
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Protocol

from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import FieldReaders, FolderKind
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import (
    ComputerKeyId,
    ObservationFieldId,
    ObservationId,
    RecordId,
)
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.services import FolderRule, KeyMemory
from pacha.shared_kernel.values import ArrivalKey
from pacha.synchronisation.domain import ORGANISATION_FOLDER, THIRD_FOLDER
from pacha.synchronisation.ports import CloudStore
from pacha.synchronisation.records import (
    LATE_ACTS_DECISION,
    MESSAGE,
    LateActsDecisionBody,
    read_body,
)

ANSWER: Final = "Answer"
"""The type of Annotation's record of a person's answer, whose body names its field in «field»."""
BEHAVIOUR_SPAN: Final = "BehaviourSpan"
"""The type of Annotation's record of a stretch of a track with a behaviour. Its body names no
field: it names the answer that holds the behaviour in «observation» (UC-02 V13.1)."""
OBSERVATION_FIELD: Final = "ObservationField"
"""The type of Annotation's record of a field's version, which names its readers in «readers»."""

FOLDER_OF_READERS: Final[Mapping[FieldReaders, FolderKind]] = MappingProxyType(
    {
        FieldReaders.EVERY_MEMBER: FolderKind.SHARED_FOLDER,
        FieldReaders.COORDINATORS_ONLY: FolderKind.COORDINATORS_FOLDER,
        FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS: FolderKind.THIRD_FOLDER,
    }
)
"""The folder that holds the answers to a field, by the field's readers (D-354, D-955)."""


class FieldReadersSource(Protocol):
    """Names who may read each field, as Annotation's ``FieldView`` does (C12 of D-1066)."""

    def readers_of(self, field: ObservationFieldId) -> FieldReaders | None:
        """Name who may read a field's answers, as this computer holds the field now.

        Args:
            field: The field that an answer names.

        Returns:
            The field's readers, or None for a field that this computer does not hold.
        """
        raise NotImplementedError


class AnsweredFieldsSource(FieldReadersSource, Protocol):
    """Names the field of an answer too, as Annotation's ``FieldView`` does (C12 of D-1066)."""

    def field_of(self, answer: ObservationId) -> ObservationFieldId | None:
        """Name the field that an answer of this computer's file answers.

        Args:
            answer: The answer, by its identifier, which a behaviour span names.

        Returns:
            The field, or None for an answer that this computer does not hold.
        """
        raise NotImplementedError


class FieldVersionsSource(Protocol):
    """Tells which versions of a field Annotation counts, as its ``FieldView`` does (C12 of D-1066).

    Annotation refuses a change of readers whose author was no coordinator at its arrival (QA-5),
    and a version that a rival overtook (UC-43 E10, D-370). Only Annotation knows those rules.
    """

    def version_counts(self, version: RecordId) -> bool:
        """Tell whether a field's version counts, together with every version before it.

        A version that arrives before the one that it replaces loses with it when a rival wins
        over that earlier one (UC-43 E10), so the version alone does not decide.

        Args:
            version: The record of the field's version.

        Returns:
            True when the version and every version before it arrived and Annotation counts each
            of them; False otherwise.
        """
        raise NotImplementedError


@dataclass(frozen=True, slots=True)
class AnswerFolderRule:
    """Sends each answer and message to the folder that its field's readers admit, once saved.

    The rule reads the readers that this computer holds when the outbox takes the answer. Another
    computer's mark counts here once it arrives, so an answer saved before that goes to the
    shared folder (UC-43 V5.2). A coordinator's own mark holds on her computer from the moment
    she saves it, so her later answers never wait for the shared folder (D-577). A field that this
    computer does not hold has no mark here, so its answers go to the shared folder too. A
    blanking of an answer carries the type «Answer» and names its field, and it must reach the
    shared folder, which holds the answer it blanks (D-953). It goes there because the outbox
    names the folder of every record of an act before it hands any of them to Annotation, so a
    restriction's own blankings meet the field still open.

    A message names the field of its conversation, as an answer names its own, so its folder never
    waits for a row that the same act creates (UC-45 V9). A message whose field or readers this
    computer cannot tell goes to the coordinators' folder, since its text may give away an answer
    of a restricted field. A decision on late acts names the folder that holds the acts, so
    whoever reads the acts reads the decision too (D-955).

    Attributes:
        folders: The organisation's three folders by kind.
        fields: The readers of each field, from Annotation's file.
        others: The rule that files every other record, such as ``TypeFolderRule``.
    """

    folders: Mapping[FolderKind, SharedFolder]
    fields: FieldReadersSource
    others: FolderRule

    def __post_init__(self) -> None:
        """Copy the folders and refuse folders that lack one of the three kinds.

        An answer whose folder is missing would otherwise fail at its act's append, long after
        the caller built the rule.

        Raises:
            ValueError: When the folders lack the shared, the coordinators' or the third folder.
        """
        # The copy keeps a caller's later change of its own mapping out of the rule.
        object.__setattr__(self, "folders", MappingProxyType(dict(self.folders)))
        missing = set(FolderKind) - set(self.folders)
        if missing:
            message = f"the organisation's folders lack {', '.join(sorted(missing))}"
            raise ValueError(message)

    def folder_of(self, record: Record) -> SharedFolder:
        """Name the folder whose record file will carry a record.

        Args:
            record: The record to file.

        Returns:
            The folder that the field's readers admit for an answer or a message, the folder that
            a decision on late acts names, and the folder of its type for any other record.
        """
        if record.type == LATE_ACTS_DECISION:
            return self.folders[read_body(LateActsDecisionBody, record).folder]
        if record.type == MESSAGE:
            return self.folders[self._folder_of_readers(record, FolderKind.COORDINATORS_FOLDER)]
        if record.type == ANSWER and _field_of(record) is not None:
            return self.folders[self._folder_of_readers(record, FolderKind.SHARED_FOLDER)]
        return self.others.folder_of(record)

    def _folder_of_readers(self, record: Record, unknown: FolderKind) -> FolderKind:
        """Name the folder of the readers of a record's field, or the one given if none is known."""
        field = _field_of(record)
        readers = None if field is None else self.fields.readers_of(field)
        return unknown if readers is None else FOLDER_OF_READERS[readers]


def every_member_reads(given: Record, fields: AnsweredFieldsSource) -> bool:
    """Tell whether this computer knows that every member may read an answer or a behaviour span.

    A field that this computer does not hold gives no such knowledge. A deletion that arrives
    erases the field's row, while an answer given under the field's restriction may still wait in
    the outbox (D-360, UC-43). The rule therefore answers True only for a field that stands open.

    Args:
        given: The record of the answer or of the span.
        fields: The readers of each field and the field of each answer, from Annotation's file.

    Returns:
        True when every member may read the field now; False when a coordinator closed it to some
        members, and when this computer does not know the field or its readers.
    """
    field = _field_of_span(given, fields) if given.type == BEHAVIOUR_SPAN else _field_of(given)
    return field is not None and fields.readers_of(field) is FieldReaders.EVERY_MEMBER


def _field_of_span(span: Record, fields: AnsweredFieldsSource) -> ObservationFieldId | None:
    """Read the field of a behaviour span, which is the field of the answer that it names."""
    answer = _identifier_in(span, "observation")
    return None if answer is None else fields.field_of(ObservationId(answer))


def _field_of(record: Record) -> ObservationFieldId | None:
    """Read the field that an answer or a message names, or None when its body holds none.

    Annotation always writes the field, so only a damaged body names none.
    """
    field = _identifier_in(record, "field")
    return None if field is None else ObservationFieldId(field)


def _identifier_in(record: Record, key: str) -> uuid.UUID | None:
    """Read the identifier that a record's body holds under a key, or None when it holds none."""
    named = record.body.get(key)
    if not isinstance(named, str):
        return None
    try:
        return uuid.UUID(named)
    except ValueError:
        return None


# One row per act that admits experts and specialists to a field, with the key that signed it, its
# arrival stamp, and whether this computer made the folder while that act named its maker.
# A replay hands an act again, at an earlier stamp once its file moved there, so the row takes the
# latest stamp and keeps «made»; this computer then makes the folder once (D-1091, C52 of D-1079).
# An act of this computer enters without a stamp while it waits, and handing it so again keeps the
# stamp that its arrival gave.
_NOTE: Final = (
    "INSERT INTO third_folder_act (record, computer_key, arrival_stamp, made) VALUES (?, ?, ?, 0)"
    " ON CONFLICT (record) DO UPDATE"
    " SET arrival_stamp = COALESCE(excluded.arrival_stamp, arrival_stamp)"
)
_ACTS: Final = "SELECT record, computer_key, arrival_stamp FROM third_folder_act"
_ANY_MADE: Final = "SELECT 1 FROM third_folder_act WHERE made = 1 LIMIT 1"
_MADE: Final = "UPDATE third_folder_act SET made = 1 WHERE record = ?"


def note_admitting_act(
    connection: sqlite3.Connection,
    record: RecordId,
    key: ComputerKeyId,
    arrival: ArrivalKey | None,
) -> None:
    """Keep an act that admits experts and specialists, beside every other such act.

    Args:
        connection: The connection of the module's own file.
        record: The act's record.
        key: The key that signed the act.
        arrival: The act's arrival key, which orders it beside the other acts; None while it
            waits on the computer that signed it.
    """
    stamp = None if arrival is None else arrival.stamp.isoformat()
    connection.execute(_NOTE, (str(record), str(key), stamp))


@dataclass(frozen=True, slots=True)
class _AdmittingAct:
    """An act that admits experts and specialists, with the key that signed it.

    ``arrival`` is None while the act waits on this computer, which signed it.
    """

    record: RecordId
    key: ComputerKeyId
    arrival: ArrivalKey | None

    @classmethod
    def read(cls, row: Sequence[object]) -> "_AdmittingAct":
        """Read a row of ``third_folder_act``, in the order of ``_ACTS``."""
        identifier, key, stamp = row
        record = RecordId(uuid.UUID(str(identifier)))
        arrival = (
            None if stamp is None else ArrivalKey(dt.datetime.fromisoformat(str(stamp)), record)
        )
        return cls(record, ComputerKeyId(str(key)), arrival)


class ThirdFolder:
    """Names the computer that makes the third folder, from the acts that this module keeps.

    Experts and specialists read the third folder, which holds the answers of the fields that
    admit them (D-955). The store holds the folder only once a field admits experts and
    specialists. The first act in arrival order that Annotation counts names the folder's
    maker, so every computer that holds the same arrived acts names the same computer (D-1091,
    D-694). An act that Annotation refuses admits nobody and names no maker. While no such act
    arrived, an act that waits on this computer names this computer, since the store must hold the
    folder before the act leaves the outbox (``answer_moves``).
    """

    def __init__(self, connection: sqlite3.Connection, fields: FieldVersionsSource) -> None:
        """Read the acts through the module's own file and their judgement through Annotation.

        Args:
            connection: The connection of the module's own file.
            fields: Which versions of a field Annotation counts.
        """
        self._connection = connection
        self._fields = fields

    def admitted(self) -> bool:
        """Tell whether the store holds the third folder, as far as this computer knows.

        Returns:
            True once an act that admits experts and specialists arrived and counts, since its
            signer made the folder before the act left her computer. True also from the moment
            this computer made the folder, even after a rival won over the act that asked for it.
            An answer that she gave under the lost act can then still leave the outbox, and the
            folder serves the change that she makes again (UC-43 E10.2).
        """
        maker = self._maker()
        return self._made() or (maker is not None and maker.arrival is not None)

    def awaited_key(self) -> ComputerKeyId | None:
        """Name the key whose computer has still to make the folder.

        Returns:
            The key that signed the act that names the maker; None when no act asks for the
            folder, and when this computer made it.
        """
        maker = self._maker()
        return None if maker is None or self._made() else maker.key

    def mark_made(self) -> None:
        """Note that this computer made the folder, so no later exchange makes it again."""
        maker = self._maker()
        if maker is not None:
            self._connection.execute(_MADE, (str(maker.record),))

    def _made(self) -> bool:
        """Tell whether this computer ever made the folder, whichever act asked for it."""
        return self._connection.execute(_ANY_MADE).fetchone() is not None

    def _maker(self) -> _AdmittingAct | None:
        """Give the first arrived act that Annotation counts, or else an act that waits here."""
        acts = [_AdmittingAct.read(row) for row in self._connection.execute(_ACTS)]
        counted = [
            (act.arrival, act)
            for act in acts
            if act.arrival is not None and self._fields.version_counts(act.record)
        ]
        if counted:
            return min(counted, key=lambda placed: placed[0])[1]
        waiting = [act for act in acts if act.arrival is None]
        return min(waiting, key=lambda act: act.record, default=None)


class ThirdFolderHandler:
    """Keeps each act that admits experts and specialists to a field (UC-43 V5.2, V7.4)."""

    def __init__(self, own: OwnFile) -> None:
        """Make the handler over the module's file.

        Args:
            own: The module's own file, open for writing.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep a field's version that admits experts and specialists, waiting or arrived.

        The computer whose key signed the first such act that counts makes the folder (the
        planner's decision of 17 December 2026 under D-1114). Annotation judges whether a
        version counts, so the handler keeps every admitting act and ``ThirdFolder`` asks
        Annotation later. A record handled twice keeps one row.

        Args:
            record: The ObservationField record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        if record.body.get("readers") != FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS:
            return
        note_admitting_act(self._own.connection, record.identifier, record.key, arrival)


@dataclass(frozen=True, slots=True)
class ThirdFolderMaker:
    """Makes the third folder in the cloud store, on the computer that ``ThirdFolder`` names.

    ``ThirdFolder`` names the key that signed the first act that admits experts and specialists
    and that Annotation counts, or the key of this computer's own act while only that act waits.
    The outbox remembers whether the key was this computer's, since an act keeps naming the key that
    signed it after a restored or copied computer took a new one (UC-10 E12.3).

    Attributes:
        own: The module's own file, which keeps the acts that admit experts and specialists.
        fields: Which versions of a field Annotation counts.
        cloud: The cloud store, which takes the folders by their names.
        keys: Every key that this computer held.
    """

    own: OwnFile
    fields: FieldVersionsSource
    cloud: CloudStore
    keys: KeyMemory

    def make(self) -> None:
        """Make the folder once if this computer signed the act that names the folder's maker.

        ``ThirdFolder`` tells which act that is. The exchange calls the maker before it sends, so
        the folder exists before any answer goes there. The store makes the folder as founding makes
        the other two, with «editors can share» off where the storage allows it, so no reader of the
        restricted answers shares them on (UC-46 main.4; D-357, D-955). Sharing the folder with
        experts and specialists waits for the task that shares a folder on a grant, since the
        storage port has no method that shares one.

        Raises:
            CloudStoreError: When the store did not make the folder; no act is marked made, so
                the next exchange makes it.
        """
        with self.own.transaction() as connection:
            key = ThirdFolder(connection, self.fields).awaited_key()
        if key is None or not self.keys.remembers_key(key):
            return
        self.cloud.make_folders(ORGANISATION_FOLDER, (THIRD_FOLDER,))
        # The mark follows the store's answer, so a folder that the store did not make stays
        # unmarked for the next exchange.
        with self.own.transaction() as connection:
            ThirdFolder(connection, self.fields).mark_made()
