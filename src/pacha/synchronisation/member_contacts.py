"""The storage account of a person whose new key waits for a coordinator's answer (D-933).

A coordinator's computer countersigns a key only when the person's own account wrote its
registration (D-954). For a person whom a coordinator recorded, that account is the contact in her
file of the coordinators' folder. For a person who signed up unrecorded, it is the account with
which the shared folder is shared and whose fingerprint her shared person file holds. Once that
account proved to be the writer, PACHA writes it into the coordinators' folder, as if a
coordinator had recorded it (UC-44 main.3, E2.3).
"""

import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import PurePosixPath

from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import PersonId, StorageAccountId
from pacha.synchronisation.domain import PEOPLE_FOLDER, SHARED_FOLDER
from pacha.synchronisation.exchange_parts import FolderSharing
from pacha.synchronisation.person_files import CONTACT_FILE, hidden_contact_in
from pacha.synchronisation.ports import CloudStore, StoredFileMissingError
from pacha.synchronisation.records import Audience
from pacha.synchronisation.store import MembershipRows


@dataclass(frozen=True, slots=True)
class FoundContact:
    """The storage account that the check takes for a person's own.

    Attributes:
        account: The account.
        recorded: Whether her row or her file in the coordinators' folder names it already. If
            not, only the fingerprint that she left in the shared folder names it.
    """

    account: StorageAccountId
    recorded: bool


@dataclass(frozen=True, slots=True)
class MemberContacts:
    """Finds the contact of a person who registered a key, on a coordinator's computer.

    Attributes:
        own: The module's own file, which holds the people.
        cloud: The cloud store's files, which hold the two person files.
        storage: The storage, which names the accounts that open a folder.
    """

    own: OwnFile
    cloud: CloudStore
    storage: FolderSharing

    def contact_of(self, person: PersonId) -> FoundContact | None:
        """Give the person's contact, from a coordinator's record or from her fingerprint.

        Args:
            person: The person whom the registration names.

        Returns:
            The contact; None for a person who was removed or anonymised, when her file in the
            coordinators' folder does not read, when no account of the shared folder matches her
            fingerprint, and when that account is the contact of somebody else.

        Raises:
            CloudStoreError: When the storage does not answer.
        """
        rows = MembershipRows(self.own.connection)
        known = rows.person(person)
        if rows.is_removed(person) or (known is not None and known.anonymised):
            return None
        if known is not None and known.contact is not None:
            return FoundContact(StorageAccountId(known.contact), recorded=True)
        written = self._read(CONTACT_FILE.folder, person)
        if written is None:
            account = self._behind_the_fingerprint(rows, person)
            return None if account is None else FoundContact(account, recorded=False)
        contact = CONTACT_FILE.text_in(person, written)
        return None if contact is None else FoundContact(StorageAccountId(contact), recorded=True)

    def record(self, person: PersonId, contact: FoundContact) -> None:
        """Write a contact that no coordinator recorded into the coordinators' folder.

        The caller records it only once that account wrote the person's registration. Any member
        can compute the fingerprint of an address that she knows, so an account written sooner
        could be one whose owner never signed up, and her own sign-up would then find it taken.

        Args:
            person: The person.
            contact: Her contact, as ``contact_of`` gave it; nothing happens when it is recorded.

        Raises:
            CloudStoreError: When the storage does not keep the file.
        """
        if not contact.recorded:
            self.storage.write_contact_file(person, contact.account)

    def _behind_the_fingerprint(
        self, rows: MembershipRows, person: PersonId
    ) -> StorageAccountId | None:
        """Find the account of the shared folder that her shared person file hides."""
        shared = self._read(SHARED_FOLDER, person)
        hidden = None if shared is None else hidden_contact_in(person, shared)
        if hidden is None:
            return None
        for access in self.storage.accesses_of(SHARED_FOLDER):
            account = access.account
            if (
                access.audience is Audience.ACCOUNT
                and account is not None
                and hidden.matches(account)
            ):
                # The account of another person never becomes the contact of a second one, because
                # the access check would read it under the wrong person's roles (UC-10 E10).
                others = self._contacts_of_others(rows)
                return None if account.casefold() in others else account
        return None

    def _contacts_of_others(self, rows: MembershipRows) -> frozenset[str]:
        """Give every contact that a coordinator knows, in lower case, as storages compare it.

        The person whose fingerprint led here has none among them yet. Another newcomer has no row
        until her countersignature arrives, so the coordinators' folder alone names the account
        that this check, or an earlier one, gave her.
        """
        people = rows.people()
        in_rows = {each.contact.casefold() for each in people if each.contact is not None}
        # An anonymised person has no contact, whatever file somebody puts back (D-884).
        settled = {each.id for each in people if each.contact is not None or each.anonymised}
        in_files = {
            contact.casefold()
            for other in self._people_with_a_file()
            if other not in settled and not rows.is_removed(other)
            if (content := self._read(CONTACT_FILE.folder, other)) is not None
            if (contact := CONTACT_FILE.text_in(other, content)) is not None
        }
        return frozenset(in_rows | in_files)

    def _people_with_a_file(self) -> Iterator[PersonId]:
        for file in self.cloud.list_files(f"{CONTACT_FILE.folder}/{PEOPLE_FOLDER}"):
            try:
                yield PersonId(uuid.UUID(PurePosixPath(file.path).stem))
            except ValueError:
                # PACHA names each person file by her identifier, so any other file is no contact.
                continue

    def _read(self, folder: str, person: PersonId) -> bytes | None:
        """Read a person's file in one folder of the organisation; None when no file lies there."""
        try:
            return self.cloud.read_file(f"{folder}/{PEOPLE_FOLDER}/{person}.json")
        except StoredFileMissingError:
            return None
