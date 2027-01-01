"""The reading of the person files, which gives each member's full name and contact.

No record carries a full name or a contact, because an erased person must leave the records
(D-770). Each person therefore has two small JSON files. The one in the shared folder gives her
full name, and the one in the coordinators' folder gives her contact, the address of her storage
account (D-933). After an exchange applied its records, this module reads the files that changed
and writes what they give into the person's row. A coordinator's computer thus knows the people
whom another coordinator recorded (UC-36 Retrieve), and the access check that follows keeps their
accesses (UC-10 E10).

The person's row also keeps the version of each file that this computer read, so an exchange
downloads only the files whose version in the store's listing differs. Whatever empties or
deletes the row takes the versions along, so the next exchange reads the files again.

Once a note of erasure counts, no file gives the person a name or a contact again, and her row
loses both (UC-36 E7, D-884). A file that someone puts back changes nothing.
"""

import logging
import sqlite3
import uuid
from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass
from typing import Annotated, Final

from pydantic import AfterValidator, Field

from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation.domain import (
    CONTACT_SALT_BYTES,
    COORDINATORS_FOLDER,
    PEOPLE_FOLDER,
    SHARED_FOLDER,
    ContactFingerprint,
)
from pacha.synchronisation.erased_person_files import erased_people
from pacha.synchronisation.exchange_parts import FolderPlan
from pacha.synchronisation.listings import content_of, files_of
from pacha.synchronisation.ports import CloudStore, CloudStoreError, FolderItems, StoreChanges
from pacha.synchronisation.records import is_blank
from pacha.synchronisation.store import MembershipRows
from pacha.synchronisation.store_silence import is_silence

_LOG: Final = logging.getLogger(__name__)

_EMPTY: Final = (
    'UPDATE "person" SET "full_name" = NULL, "contact" = NULL, "names_version" = NULL,'
    ' "contact_version" = NULL WHERE "id" = ?'
)


def _written(text: str) -> str:
    # A person of the domain refuses a blank full name by the same rule. A blank one that reached
    # her row would stop each later exchange and query that loads her, and any member can write
    # one into the shared folder (D-811).
    if is_blank(text):
        message = "a person file gives a text that is not blank"
        raise ValueError(message)
    return text


_Written = Annotated[str, AfterValidator(_written)]
"""A text with something written in it, since a blank name or address says nothing (D-811)."""


class _PersonFile(FrozenModel, extra="ignore"):
    """What PACHA takes from a person file: whose it is and the one text that its folder gives."""

    person: PersonId
    given: _Written


class _NamesFile(_PersonFile):
    """A file of the shared folder, which gives a full name.

    Any member can write in the shared folder, so a contact there counts for nothing, as every
    other field does. Her display name comes from its own record (D-810).
    """

    given: _Written = Field(alias="full_name")


class _ContactFile(_PersonFile):
    """A file of the coordinators' folder, which gives a contact."""

    given: _Written = Field(alias="contact")


class _Fingerprint(FrozenModel, extra="ignore"):
    """The salt and the digest of a contact, in hexadecimal, as the shared person file has them."""

    salt: str
    digest: str


class _HiddenContactFile(FrozenModel, extra="ignore"):
    """What PACHA takes from a shared person file to recognise a contact that it hides (D-770)."""

    person: PersonId
    contact_fingerprint: _Fingerprint


def hidden_contact_in(person: PersonId, content: bytes) -> ContactFingerprint | None:
    """Give the fingerprint of the contact that a person's file in the shared folder hides.

    Any member can write in that folder, so the file gives the salt and the digest alone. The cost
    of the computation stays PACHA's own, since a file that named its own could make a coordinator's
    computer spend it at every exchange (D-991).

    Args:
        person: The person whose identifier names the file.
        content: The file's bytes.

    Returns:
        The fingerprint; None when the file hides no contact, is not what PACHA writes or speaks
        of another person.
    """
    try:
        file = _HiddenContactFile.model_validate_json(content)
        salt = bytes.fromhex(file.contact_fingerprint.salt)
        digest = bytes.fromhex(file.contact_fingerprint.digest)
    except ValueError:
        return None
    # Argon2id refuses a shorter salt with an error, which would stop the whole exchange.
    if file.person != person or len(salt) != CONTACT_SALT_BYTES:
        return None
    return ContactFingerprint(salt, digest)


@dataclass(frozen=True, slots=True)
class _PersonRow:
    """What a person's row holds before one of her files is read.

    Attributes:
        person: The person.
        full_name: Her full name; None while no file has given it.
        contact: Her contact; None while no file has given it.
        version: The version of the file that this computer read; None before the first reading.
    """

    person: PersonId
    full_name: str | None
    contact: str | None
    version: str | None


@dataclass(frozen=True, slots=True)
class PersonFileKind:
    """One of the two files of each person: where it lies, what it gives and what her row keeps.

    ``NAMES_FILE`` and ``CONTACT_FILE`` are the two kinds. The reading takes a kind itself and
    never a folder's name, so no name can lack its kind.

    Attributes:
        folder: The folder of the organisation that holds the files.
        shape: The model that a file of the kind reads as.
        rows: The query for the row of each person who is not anonymised. An anonymised row takes
            no text again, although her files stay in the store until the notes of their erasure
            count (UC-36 main-update.2, D-770).
        note_version: The statement that keeps the version read of a person's file.
        held: Gives what a row already holds of the text that the kind gives.
        keep: Writes the text that a file gives into the person's row.
    """

    folder: str
    shape: type[_PersonFile]
    rows: str
    note_version: str
    held: Callable[[_PersonRow], str | None]
    keep: Callable[[MembershipRows, _PersonRow, str], None]

    def text_in(self, person: PersonId, content: bytes) -> str | None:
        """Give what a person's file says of her: her full name or her contact, by its kind.

        Args:
            person: The person whose identifier names the file.
            content: The file's bytes, which anyone who writes in the folder may have changed.

        Returns:
            The text; None when the file is not what PACHA writes or speaks of another person.
        """
        try:
            file = self.shape.model_validate_json(content)
        except ValueError:
            # The error quotes the file, so neither the log nor the caller receives it (D-770).
            return None
        return file.given if file.person == person else None


NAMES_FILE: Final = PersonFileKind(
    folder=SHARED_FOLDER,
    shape=_NamesFile,
    rows='SELECT "id", "full_name", "contact", "names_version" FROM "person"'
    ' WHERE "anonymised" = 0',
    note_version='UPDATE "person" SET "names_version" = ? WHERE "id" = ?',
    held=lambda row: row.full_name,
    keep=lambda rows, row, full_name: rows.keep_full_name(row.person, full_name),
)
"""The file of the shared folder, which gives every member a person's full name (D-770)."""

CONTACT_FILE: Final = PersonFileKind(
    folder=COORDINATORS_FOLDER,
    shape=_ContactFile,
    rows='SELECT "id", "full_name", "contact", "contact_version" FROM "person"'
    ' WHERE "anonymised" = 0',
    note_version='UPDATE "person" SET "contact_version" = ? WHERE "id" = ?',
    held=lambda row: row.contact,
    keep=lambda rows, row, contact: rows.put_person_names(row.person, row.full_name, contact),
)
"""The file of the coordinators' folder, which gives a coordinator a person's contact (D-933)."""


class _PersonFileRows:
    """The person rows, as the reading of the files uses them inside the caller's transaction."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Work on the module's file through one connection."""
        self._connection = connection

    def people(self, kind: PersonFileKind) -> list[_PersonRow]:
        """List each person who is not anonymised, with the version read of her file."""
        rows = self._connection.execute(kind.rows).fetchall()
        return [_PersonRow(PersonId(uuid.UUID(row[0])), *row[1:]) for row in rows]

    def note_version(self, kind: PersonFileKind, person: PersonId, version: str) -> None:
        """Keep the version just read of the person's file."""
        self._connection.execute(kind.note_version, (version, to_column(person)))

    def empty(self, people: Iterable[PersonId]) -> None:
        """Take the full name, the contact and both versions out of each person's row."""
        self._connection.executemany(_EMPTY, [(to_column(person),) for person in people])


@dataclass(frozen=True, slots=True)
class PersonFileReading:
    """Reads the changed person files of the folders that this computer's person may read.

    Attributes:
        own: The module's own file, which holds the people and the notes of erasure.
        cloud: The cloud store's files.
        changes: The store's listing with the size and the time of change of each file.
        folders: The folders that the person's roles in force open. Every member reads the shared
            folder, and a coordinator reads the coordinators' folder too (D-354).
    """

    own: OwnFile
    cloud: CloudStore
    changes: StoreChanges
    folders: FolderPlan

    def read(self) -> bool:
        """Read each person file that changed since this computer last read it.

        First, each person whose erasure counts loses her full name and her contact here. A note of
        either file empties both, since her erasure takes everything that names her (UC-36 E7).

        A file waits for the next exchange when its person has no row yet, because her record is
        still to arrive, or when the store fails to give it. A file that does not read changes
        nothing, and the log names its path and nothing that it holds.

        Returns:
            True when this computer holds the contact of each person whose file the coordinators'
            folder lists. False when a contact may be missing: this computer does not reach that
            folder or sees no file there, the store failed to list it, or a person's row has no
            contact because the store failed to give her file or the file is damaged. A file whose
            person has no row yet changes neither answer.
        """
        erased = set[PersonId]().union(*erased_people(self.own.connection).values())
        if erased:
            with self.own.transaction() as connection:
                _PersonFileRows(connection).empty(erased)
        readable = {shared.folder for shared in self.folders.readable()}
        try:
            if NAMES_FILE.folder in readable:
                self._read_folder(NAMES_FILE, erased)
            return CONTACT_FILE.folder in readable and self._read_folder(CONTACT_FILE, erased)
        except CloudStoreError:
            # The store fell silent. rclone may try it for minutes at each call while the window
            # waits, so every file left waits for the next exchange, in both folders (D-379).
            return False

    def _read_folder(self, kind: PersonFileKind, erased: Collection[PersonId]) -> bool:
        """Read the changed files of one folder, and say whether each listed person has her text.

        A folder that lists no file answers False, since nothing then says whose text is missing.

        Raises:
            CloudStoreError: When the store fell silent, which ends the reading.
        """
        people = f"{kind.folder}/{PEOPLE_FOLDER}"
        try:
            listed = _versions_in(self.changes.list_folder(people))
        except CloudStoreError as error:
            _LOG.warning("the person files of %s stay unlisted: %s", people, type(error).__name__)
            if is_silence(error):
                raise
            return False
        # The founding writes the founder's files, and rclone lists a folder that the storage denies
        # as an empty one (``adapters/folder_access``). An empty listing therefore means that this
        # computer does not see the files, never that the folder holds none.
        each_has_her_text = bool(listed)
        for row in _PersonFileRows(self.own.connection).people(kind):
            name = f"{row.person}.json"
            version = listed.get(name)
            if version is None or row.person in erased:
                continue
            if version == row.version:
                # A damaged file keeps its version, so the row alone still tells that it gave none.
                has_her_text = kind.held(row) is not None
            else:
                has_her_text = self._read_file(kind, row, f"{people}/{name}", version)
            each_has_her_text = each_has_her_text and has_her_text
        return each_has_her_text

    def _read_file(self, kind: PersonFileKind, row: _PersonRow, path: str, version: str) -> bool:
        """Read one changed file into the person's row, and say whether the row has her text now.

        The row takes the version of a file that does not read too, so the next exchange downloads
        that file only once somebody changed it. A text that the row held before stays and still
        counts, since no operation of PACHA gives a person a second contact.

        Raises:
            CloudStoreError: When the store fell silent.
        """
        try:
            given = kind.text_in(row.person, self.cloud.read_file(path))
        except CloudStoreError as error:
            _LOG.warning("the person file %s stays unread: %s", path, type(error).__name__)
            if is_silence(error):
                raise
            return kind.held(row) is not None
        with self.own.transaction() as connection:
            if given is not None:
                kind.keep(MembershipRows(connection), row, given)
            _PersonFileRows(connection).note_version(kind, row.person, version)
        if given is None:
            _LOG.warning("the person file %s does not read", path)
        return given is not None or kind.held(row) is not None


def _versions_in(listing: FolderItems) -> dict[str, str]:
    """Give the version of each listed file, as a person's row keeps it, by the file's path."""
    items = {item.item: item for item in listing.items}
    return {
        path: "|".join(str(part) for part in content_of(item))
        for path, item in files_of(listing.root, items).items()
    }
