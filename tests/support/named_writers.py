"""A fake storage that names the account that wrote each file, and an office that checks new keys.

Google Drive and OneDrive tell which account last wrote a file, and a network drive names nobody.
``NamedWriters`` answers as they do over a fake cloud store, so a test says which account each
computer signs in with and reads what the check of the new keys decides (UC-10 V6, D-954).
``KeyOffice`` holds the scene that those tests share: Greta coordinates, and Mía annotates.
"""

import json
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from pydantic import JsonValue

from pacha.shared_kernel.enumerations import (
    NoticeKind,
    Role,
    StorageKind,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import (
    ComputerKeyId,
    PersonId,
    StorageAccountId,
)
from pacha.shared_kernel.records import Verdict, decode_record
from pacha.synchronisation import records
from pacha.synchronisation.act_check import MembershipCheck
from pacha.synchronisation.adapters.organisation_folder import KeptOrganisationFolder
from pacha.synchronisation.domain import ContactFingerprint
from pacha.synchronisation.exchange_parts import FolderSharing
from pacha.synchronisation.exchange_sources import FolderList
from pacha.synchronisation.file_parts import record_lines_of, sent_file_of
from pacha.synchronisation.folder_paths import WholeFolder
from pacha.synchronisation.ports import (
    CloudStore,
    CloudStoreFullError,
    CloudStoreUnreachableError,
    FileCopy,
    FolderAccess,
    FolderAccessId,
    StorageTellsNothingError,
)
from pacha.synchronisation.records import Audience
from tests.support.exchange_world import ORGANISATION, SHARED, Computer, World, world_in
from tests.support.membership import found, grant, person_of, put
from tests.support.misplaced_copy import COORDINATORS, KINDS
from tests.support.store_changes import NetworkListing
from tests.support.store_room import KeptNotices

_REQUEST: Final = SynchronisationTrigger.REQUEST
_SALT: Final = bytes(range(16))
_FOLDER: Final = WholeFolder("PACHA · Ridge Trust")


def account_of(name: str) -> StorageAccountId:
    """Give the storage account of an invented person, such as «felix@example.org»."""
    return StorageAccountId(f"{name}@example.org")


def opens_shared(name: str) -> FolderAccess:
    """Give the access of an invented person's account to the shared folder."""
    account = account_of(name)
    return FolderAccess(FolderAccessId(f"permission-{name}"), Audience.ACCOUNT, account)


def keep_folder_on(own: OwnFile, storage: StorageKind) -> None:
    """Tell a computer which storage holds its organisation's folder, as a founding does."""
    KeptOrganisationFolder(own).keep(_FOLDER, storage)


@dataclass
class NamedWriters(FolderSharing):
    """The storage's word on who wrote each file of a fake cloud store.

    Attributes:
        cloud: The store whose files it describes.
        accounts: The account that each computer signs in with, by the computer's key, which
            the first line of every file of that computer names.
        copies: The account that wrote a file by hand, by the file's path; None where the storage
            names nobody.
        accesses: Who can open each folder.
        failure: The error to raise at every question about a writer; None answers.
        untold: The path of each file that the storage answers about without describing it.
        asked: The path of each file that a caller asked about, in order.
    """

    cloud: CloudStore
    accounts: dict[ComputerKeyId, StorageAccountId] = field(default_factory=dict)
    copies: dict[str, StorageAccountId | None] = field(default_factory=dict)
    accesses: dict[str, list[FolderAccess]] = field(default_factory=dict)
    failure: Exception | None = None
    untold: set[str] = field(default_factory=set)
    asked: list[str] = field(default_factory=list)

    def account_that_wrote(self, file: FileCopy) -> StorageAccountId | None:
        """Name the writer of the bytes that the store holds; None for other bytes."""
        self.asked.append(file.path)
        if self.failure is not None:
            raise self.failure
        if file.path in self.untold:
            message = f"an invented answer that describes no file, for {file.path}"
            raise StorageTellsNothingError(message)
        if self.cloud.read_file(file.path) != file.content:
            return None
        if file.path in self.copies:
            return self.copies[file.path]
        return self.accounts.get(sent_file_of(file.content).key)

    def write_contact_file(self, person: PersonId, contact: str) -> None:
        """Write the contact where the real adapter writes it."""
        content = json.dumps({"person": str(person), "contact": contact}).encode()
        self.cloud.write_file(f"coordinators/people/{person}.json", content)

    def accesses_of(self, folder: str) -> list[FolderAccess]:
        """Give the accesses that the test set for a folder."""
        return list(self.accesses.get(folder, []))

    def remove_access(self, folder: str, access: FolderAccess) -> bool:
        """Remove an access that the test set."""
        self.accesses[folder].remove(access)
        return True

    def remove_from_drive(self, folder: str, access: FolderAccess) -> bool:
        """Report that the account is no member of the drive that holds the folder."""
        del folder, access
        return True

    def lock_sharing(self, folder: str) -> bool:
        """Report that «editors can share» was off already."""
        del folder
        return False

    def share_folder(self, folder: str, account: StorageAccountId) -> bool:
        """Give an account an access to a folder."""
        given = FolderAccess(FolderAccessId(account), Audience.ACCOUNT, account)
        self.accesses.setdefault(folder, []).append(given)
        return True

    def add_drive_member(self, folder: str, account: StorageAccountId) -> bool:
        """Report that no shared drive holds the folder, so the account joins none."""
        del folder, account
        return False


@dataclass
class KeyOffice:
    """Greta's organisation, whose computer checks the new keys, and Mía, who annotates.

    Attributes:
        world: The computers, their clock and their store.
        storage: What the storage says of each file.
        told: The notices of every person.
        greta: The coordinator's computer, whose key founded the organisation.
        mia: The computer of an annotator, which trusts what the coordinators countersign.
    """

    world: World
    storage: NamedWriters
    told: KeptNotices
    greta: Computer
    mia: Computer

    def computer(self, name: str) -> Computer:
        """Open the computer of a person, signed in with her own account.

        Its key counts only from a coordinator's countersignature, as in the running core.
        """
        made = self.world.computer(
            name,
            register=False,
            author=person_of(name.partition("-")[0]),
            reacts=True,
            countersigned=True,
            sharing=self.storage,
            notices=self.told,
        )
        keep_folder_on(made.own, StorageKind.GOOGLE_DRIVE)
        self.storage.accounts[made.key] = account_of(name.partition("-")[0])
        return made

    def record_person(self, name: str, *, contact: str | None = None) -> None:
        """Record a person from Greta's computer, with her role and her contact (UC-15 V1)."""
        person = person_of(name)
        put(self.greta, records.PERSON, new_person(person, name))
        grant(self.greta, person, Role.ANNOTATOR, self.world.clock.now())
        # A contact reaches the row of a person whom the computer already knows.
        self.synchronise(self.greta, self.greta)
        self.storage.write_contact_file(person, account_of(name) if contact is None else contact)
        self.synchronise(self.greta)

    def contact_file_of(self, name: str) -> bytes | None:
        """Read a person's contact file in the coordinators' folder; None when none lies there."""
        return _file_at(self.world, f"coordinators/people/{person_of(name)}.json")

    def hide_contact(self, name: str, contact: str | None = None) -> None:
        """Write the shared person file that a sign-up writes, with the fingerprint alone."""
        person = person_of(name)
        hidden = ContactFingerprint.of(contact or account_of(name), _SALT)
        content = {
            "person": str(person),
            "contact_fingerprint": {"salt": hidden.salt.hex(), "digest": hidden.digest.hex()},
        }
        self.world.cloud.write_file(f"shared/people/{person}.json", json.dumps(content).encode())

    def sign_up(self, name: str, account: str | None = None) -> Computer:
        """Sign a person up on a new computer, which sends her record and its registration.

        Args:
            name: The person whom the registration names.
            account: The person whose storage account writes it; None for the same person.
        """
        made = self.computer(name)
        if account is not None:
            self.storage.accounts[made.key] = account_of(account)
        put(made, records.PERSON, new_person(made.author, name))
        self._register(made, act=None)
        return made

    def add_computer(self, name: str, account: str | None = None) -> Computer:
        """Add a later computer of a member, such as «felix-second», with its new key (V4).

        Args:
            name: The computer, by the name of the person whom the registration names.
            account: The person whose storage account writes it; None for the same person.
        """
        made = self.computer(name)
        if account is not None:
            self.storage.accounts[made.key] = account_of(account)
        self._register(made, act="make_computer_key")
        return made

    def _register(self, made: Computer, act: str | None) -> None:
        body: dict[str, JsonValue] = {
            "person": str(made.author),
            "computer": str(uuid.uuid5(uuid.NAMESPACE_URL, made.name)),
            "computer_key": made.key,
            "public_key": made.signer.public_key().hex(),
        }
        put(made, records.COMPUTER_KEY_REGISTRATION, body if act is None else body | {"act": act})
        self.synchronise(made)

    def synchronise(self, *computers: Computer) -> None:
        """Let each computer synchronise in turn, five minutes apart, for its own person."""
        for computer in computers:
            self.world.advance()
            computer.service.synchronise(
                computer.author, _REQUEST, SynchronisationScope.RECORDS_AND_MEDIA
            )

    def answers_about(self, key: ComputerKeyId) -> list[str]:
        """List the types of the records that answer a key, in the store or in an outbox."""
        sent = [
            decode_record(line)
            for content in _record_files(self.world).values()
            for line in record_lines_of(content)
        ]
        unsent = [
            record for computer in self.world.computers.values() for record in computer.waiting()
        ]
        kinds = {records.COUNTERSIGNATURE, records.REGISTRATION_REJECTION}
        return [
            record.type
            for record in {each.identifier: each for each in sent + unsent}.values()
            if record.type in kinds and record.body["computer_key"] == key
        ]

    def paths_of(self, computer: Computer) -> list[str]:
        """List the path of each file that a computer sent."""
        files = _record_files(self.world)
        return [path for path in files if sent_file_of(files[path]).key == computer.key]

    def newcomers_sign_up(self, *names: str) -> list[Computer]:
        """Let people whom nobody recorded sign up, each with her access to the shared folder."""
        for name in names:
            self.hide_contact(name)
        self.storage.accesses["shared"] = [opens_shared(name) for name in names]
        return [self.sign_up(name) for name in names]

    def give_mia_a_role(self) -> None:
        """Let Greta give Mía a role, an act that PACHA takes back when the store misses it.

        A change of a role needs the cloud store, unlike an answer, which waits (UC-10 E3). Taking
        it back clears the rows that records gave on Greta's computer and replays the records.
        """
        with self.greta.outbox.act_needing_store():
            given = grant(self.greta, self.mia.author, Role.EXPERT, self.world.clock.now())
        self.greta.bus.hand_on_waiting([given])

    def answer_by_hand(
        self, coordinator: Computer, key: ComputerKeyId, *, refusal: str | None = None
    ) -> None:
        """Let a coordinator answer a waiting key with the commands of her service.

        Args:
            coordinator: Her computer, on which the key's registration waits.
            key: The key.
            refusal: Why she refuses the key; None when she countersigns it.
        """
        coordinator.secrets.keep_private_key(coordinator.signer.private)
        if refusal is None:
            coordinator.service.countersign_key_registration(coordinator.key, key)
        else:
            coordinator.service.reject_key_registration(coordinator.key, key, refusal)

    def only_receive(self, computer: Computer) -> None:
        """Let a computer receive the waiting registrations without answering them."""
        self.storage.failure = CloudStoreUnreachableError("an invented silence")
        self.synchronise(computer)
        self.storage.failure = None

    def fill_the_store(self) -> None:
        """Let the store refuse every write for want of room, which stops an exchange that sends."""
        self.world.store.refuse = lambda: CloudStoreFullError("an invented full store")

    def lose_the_connection(self) -> None:
        """Let the store answer nothing, which stops an exchange at its first question."""
        self.world.store.unreachable = True

    def kinds_told(self) -> set[NoticeKind]:
        """Give the kind of each notice that any person has."""
        return {kind for _, kind, _ in self.told.told}

    def refusals_told(self, computer: Computer) -> list[dict[str, JsonValue]]:
        """Read the notices of a refused key that a computer's person has."""
        return [
            json.loads(text or "")
            for (person, kind, _), text in self.told.told.items()
            if kind is NoticeKind.KEY_REGISTRATION_REFUSED and person == computer.author
        ]


def _file_at(world: World, path: str) -> bytes | None:
    return world.store.files.get(path)


def _record_files(world: World) -> dict[str, bytes]:
    files = world.store.files
    return {path: files[path] for path in sorted(files) if path.endswith(".jsonl")}


def new_person(person: PersonId, name: str) -> dict[str, JsonValue]:
    # The record that creates a person names her language, and a later change of hers names none.
    return {
        "person": str(person),
        "organisation": str(ORGANISATION),
        "display_name": name,
        "language": "Spanish",
    }


def counted(on: Computer, writer: Computer) -> list[str]:
    """List the types of a writer's records that count on a computer, in their arrival order."""
    return [
        item.record.type
        for item in on.arrived()
        if item.record.key == writer.key and item.record.verdict is Verdict.COUNTS
    ]


@contextmanager
def key_office(root: Path, storage: StorageKind = StorageKind.GOOGLE_DRIVE) -> Iterator[KeyOffice]:
    """Open the office, with Greta and Mía already members, on a storage of one kind.

    Args:
        root: The test's own folder.
        storage: The storage that holds the organisation's folder.

    Yields:
        The office; its files close at the end of the with block.
    """
    with world_in(root) as world:
        world.acts = MembershipCheck()
        named = NamedWriters(world.cloud)
        told = KeptNotices()
        opened: Mapping[str, Computer] = {
            name: world.computer(
                name,
                author=person_of(name),
                reacts=True,
                countersigned=True,
                sharing=named,
                notices=told,
                # Greta reads the contacts in the coordinators' folder, as her role lets her.
                plan=FolderList((SHARED, COORDINATORS)) if name == "greta" else None,
                kinds=KINDS if name == "greta" else None,
                changes=NetworkListing(world.store) if name == "greta" else None,
            )
            for name in ("greta", "mia")
        }
        for name, computer in opened.items():
            keep_folder_on(computer.own, storage)
            named.accounts[computer.key] = account_of(name)
        office = KeyOffice(world, named, told, opened["greta"], opened["mia"])
        found(office.greta)
        about = {"organisation": str(ORGANISATION), "name": "Ridge Trust"}
        put(office.greta, records.ORGANISATION, {**about})
        grant(office.greta, office.greta.author, Role.COORDINATOR, world.clock.now())
        office.synchronise(office.greta)
        yield office
