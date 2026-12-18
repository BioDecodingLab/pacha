"""Where each new answer to a restricted field goes, and which computer makes the third folder.

A coordinator may keep a field's answers to the coordinators, or to the coordinators, experts and
specialists (D-360, D-955). Each answer that this computer saves from then on waits in the outbox
for the folder that the field's readers admit (UC-43 V5.2, V7.4). Annotation keeps the readers of
each field, and this module reads them through Annotation's ``FieldView`` (D-1038, D-1057). The
following parts make the rule:

- ``AnswerFolderRule`` files an answer by its field's readers and hands every other record to the
  rule of record types (C11 and C17 of D-1066).
- ``ThirdFolderHandler`` keeps each arrived act that admits experts and specialists to a field.
- ``ThirdFolder`` names the first of those acts in arrival order that Annotation counts, as
  Annotation's ``FieldView`` tells, so this module copies none of Annotation's rules.
- ``ThirdFolderMaker`` makes the third folder in the cloud store at the next exchange of the
  computer whose key signed that act, before that exchange sends anything.

Synchronisation may not import Annotation (C14 of D-1066), so this module names Annotation's
record types and the keys of their bodies by the text that the records carry.
"""

import datetime as dt
import sqlite3
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Protocol

from pacha.shared_kernel.bus import AnyHandlerFactory
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import FieldReaders, FolderKind
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import ComputerKeyId, ObservationFieldId, RecordId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.services import FolderRule
from pacha.shared_kernel.values import ArrivalKey
from pacha.synchronisation.domain import THIRD_FOLDER
from pacha.synchronisation.ports import CloudStore

ANSWER: Final = "Answer"
"""The type of Annotation's record of a person's answer, whose body names its field in «field»."""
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


class FieldVersionsSource(Protocol):
    """Tells which versions of a field Annotation counts, as its ``FieldView`` does (C12 of D-1066).

    Annotation refuses a change of readers whose author was no coordinator at its arrival (QA-5),
    and a version that a rival overtook (UC-43 E10, D-370). Only Annotation knows those rules.
    """

    def version_counts(self, version: RecordId) -> bool:
        """Tell whether a field's version arrived on this computer and counts.

        Args:
            version: The record of the field's version.

        Returns:
            True when the version arrived and Annotation counts it; False otherwise.
        """
        raise NotImplementedError


@dataclass(frozen=True, slots=True)
class AnswerFolderRule:
    """Sends each answer to the folder that its field's readers admit, at the moment it is saved.

    The rule reads the readers that this computer holds when the outbox takes the answer. Another
    computer's mark counts here once it arrives, so an answer saved before that goes to the
    shared folder (UC-43 V5.2). A coordinator's own mark holds on her computer from the moment
    she saves it, so her later answers never wait for the shared folder (D-577). A field that this
    computer does not hold has no mark here, so its answers go to the shared folder too. A
    blanking of an answer carries the type «Answer» and names its field, and it must reach the
    shared folder, which holds the answer it blanks (D-953). It goes there because the outbox
    names the folder of every record of an act before it hands any of them to Annotation, so a
    restriction's own blankings meet the field still open.

    Attributes:
        folders: The organisation's three folders by kind.
        fields: The readers of each field, from Annotation's file.
        others: The rule that files every record that is no answer, such as ``TypeFolderRule``.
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
        """Name the folder of an answer by its field's readers, and of any other record by type.

        Args:
            record: The record to file.

        Returns:
            The folder whose record file will carry it.
        """
        field = _field_of(record) if record.type == ANSWER else None
        if field is None:
            return self.others.folder_of(record)
        readers = self.fields.readers_of(field)
        kind = FolderKind.SHARED_FOLDER if readers is None else FOLDER_OF_READERS[readers]
        return self.folders[kind]


def _field_of(answer: Record) -> ObservationFieldId | None:
    """Read the field that an answer names, or None when its body holds no field identifier.

    Annotation always writes the field, so only a damaged body names none; the rule of record
    types then files it, since no field's readers can apply to it.
    """
    named = answer.body.get("field")
    if not isinstance(named, str):
        return None
    try:
        return ObservationFieldId(uuid.UUID(named))
    except ValueError:
        return None


# One row per arrived act that admits experts and specialists to a field, with the key that signed
# it, its arrival stamp, and whether this computer made the folder while that act named its maker.
# A replay hands an act again, at an earlier stamp once its file moved there, so the row takes the
# latest stamp and keeps «made»; this computer then makes the folder once (D-1091, C52 of D-1079).
_NOTE: Final = (
    "INSERT INTO third_folder_act (record, computer_key, arrival_stamp, made) VALUES (?, ?, ?, 0)"
    " ON CONFLICT (record) DO UPDATE SET arrival_stamp = excluded.arrival_stamp"
)
_ACTS: Final = "SELECT record, computer_key, arrival_stamp FROM third_folder_act"
_ANY_MADE: Final = "SELECT 1 FROM third_folder_act WHERE made = 1 LIMIT 1"
_MADE: Final = "UPDATE third_folder_act SET made = 1 WHERE record = ?"


def note_admitting_act(
    connection: sqlite3.Connection, record: RecordId, key: ComputerKeyId, arrival: ArrivalKey
) -> None:
    """Keep an arrived act that admits experts and specialists, beside every other such act.

    Args:
        connection: The connection of the module's own file.
        record: The act's record.
        key: The key that signed the act.
        arrival: The act's arrival key, which orders it beside the other acts.
    """
    connection.execute(_NOTE, (str(record), str(key), arrival.stamp.isoformat()))


@dataclass(frozen=True, slots=True)
class _AdmittingAct:
    """An arrived act that admits experts and specialists, with the key that signed it."""

    arrival: ArrivalKey
    key: ComputerKeyId


class ThirdFolder:
    """Names the computer that makes the third folder, from the acts that this module keeps.

    Experts and specialists read the third folder, which holds the answers of the fields that
    admit them (D-955). The store holds the folder only once a field admits experts and
    specialists. The first act in arrival order that Annotation counts names the folder's
    maker, so every computer that holds the same arrived acts names the same computer (D-1091,
    D-694). An act that Annotation refuses admits nobody and names no maker.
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
        """Tell whether an act that admits experts and specialists arrived and counts.

        Returns:
            True once such an act counts; the folder exists in the store from the next exchange
            of the computer that signed the first one.
        """
        return self._maker() is not None

    def waits_for(self, key: ComputerKeyId) -> bool:
        """Tell whether the folder waits for the computer of a key to make it.

        Args:
            key: This computer's key.

        Returns:
            True when that key signed the first counted act and this computer made no folder.
        """
        maker = self._maker()
        if maker is None or maker.key != key:
            return False
        return self._connection.execute(_ANY_MADE).fetchone() is None

    def mark_made(self) -> None:
        """Note that this computer made the folder, so no later exchange makes it again."""
        maker = self._maker()
        if maker is not None:
            self._connection.execute(_MADE, (str(maker.arrival.record),))

    def _maker(self) -> _AdmittingAct | None:
        """Give the first act in arrival order that Annotation counts, or None while none does."""
        acts = sorted(
            (
                _AdmittingAct(
                    ArrivalKey(
                        dt.datetime.fromisoformat(str(stamp)), RecordId(uuid.UUID(str(record)))
                    ),
                    ComputerKeyId(str(key)),
                )
                for record, key, stamp in self._connection.execute(_ACTS)
            ),
            key=lambda act: act.arrival,
        )
        return next((act for act in acts if self._fields.version_counts(act.arrival.record)), None)


class ThirdFolderHandler:
    """Keeps each act that admits experts and specialists to a field (UC-43 V5.2, V7.4)."""

    def __init__(self, own: OwnFile) -> None:
        """Make the handler over the module's file.

        Args:
            own: The module's own file, open for writing.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep a field's version that admits experts and specialists, once it arrived.

        The computer whose key signed the first such act that counts makes the folder (the
        planner's decision of 17 December 2026 under D-1114). Annotation judges whether a
        version counts, so the handler keeps every admitting act and ``ThirdFolder`` asks
        Annotation later. A version that waits keeps nothing, since only arrival orders the acts
        of several computers (D-1091). A record handled twice keeps one row.

        Args:
            record: The ObservationField record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        if arrival is None:
            return
        if record.body.get("readers") != FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS:
            return
        note_admitting_act(self._own.connection, record.identifier, record.key, arrival)


@dataclass(frozen=True, slots=True)
class ThirdFolderMaker:
    """Makes the third folder in the cloud store, on the computer that ``ThirdFolder`` names.

    ``ThirdFolder`` names the computer whose key signed the first act that admits experts and
    specialists and that Annotation counts.

    Attributes:
        own: The module's own file, which keeps the acts that admit experts and specialists.
        fields: Which versions of a field Annotation counts.
        cloud: The cloud store.
        root: The path of «PACHA · name» from the store's root, which holds the third folder.
        key: This computer's key.
    """

    own: OwnFile
    fields: FieldVersionsSource
    cloud: CloudStore
    root: str
    key: ComputerKeyId

    def make(self) -> None:
        """Make the folder once if ``key`` signed the first counted act that admits its readers.

        The act admits experts and specialists, and Annotation counts it, as ``ThirdFolder``
        tells. The exchange calls the maker before it sends, so the folder exists before any answer
        goes there. The store makes the folder as founding makes the other two, with «editors
        can share» off where the storage allows it, so no reader of the restricted answers
        shares them on (UC-46 main.4; D-357, D-955). Sharing the folder with experts and
        specialists waits for the task that shares a folder on a grant, since the storage port
        has no method that shares one.

        Raises:
            CloudStoreError: When the store did not make the folder; no act is marked made, so
                the next exchange makes it.
        """
        with self.own.transaction() as connection:
            waits = ThirdFolder(connection, self.fields).waits_for(self.key)
        if not waits:
            return
        self.cloud.make_folders(self.root, (THIRD_FOLDER,))
        # The mark follows the store's answer, so a folder that the store did not make stays
        # unmarked for the next exchange.
        with self.own.transaction() as connection:
            ThirdFolder(connection, self.fields).mark_made()


HANDLERS: Final[Mapping[str, AnyHandlerFactory[OwnFile]]] = MappingProxyType(
    {OBSERVATION_FIELD: ThirdFolderHandler}
)
"""The handler of Annotation's field versions, which may admit experts and specialists."""
