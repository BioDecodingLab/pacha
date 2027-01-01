"""A coordinator's computer whose storage reports who can open each folder (UC-10 E10).

Greta, a coordinator, synchronises over the fake cloud store, and a scripted storage reports
the accesses of the shared folder, the third folder and the coordinators' folder. The members
and their roles are written straight into her computer's file, as their counted records would
write them. Every person, account and organisation is invented.
"""

import datetime as dt
import json
import uuid
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pydantic import JsonValue

from pacha.shared_kernel.enumerations import (
    FolderKind,
    InterfaceLanguage,
    PersonStatus,
    Role,
    SynchronisationTrigger,
)
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import PersonId, StorageAccountId
from pacha.shared_kernel.records import Verdict, new_record_id
from pacha.synchronisation.exchange_parts import FolderSharing
from pacha.synchronisation.exchange_sources import FolderList
from pacha.synchronisation.ports import (
    CloudStore,
    CloudStoreRefusedError,
    FolderAccess,
    FolderAccessId,
    StoredFile,
)
from pacha.synchronisation.records import PERSON as PERSON_RECORD
from pacha.synchronisation.records import (
    PERSON_REMOVAL,
    ROLE_GRANT,
    Audience,
    OrganisationBody,
    PersonBody,
    PersonRemovalBody,
    RemovedAccess,
)
from pacha.synchronisation.store import MembershipRows
from tests.support.clock import START
from tests.support.exchange_world import ORGANISATION, PERSON, SHARED, Computer, World, world_in
from tests.support.misplaced_copy import COORDINATORS, KINDS, THIRD
from tests.support.storage_console import ConsoleScript, ScriptedStorage
from tests.support.store_room import KeptNotices, grant_role
from tests.support.synchronisation import FakeCloudStore

GRETA: Final = StorageAccountId("greta@example.org")
"""The storage account of Greta, the coordinator whose computer runs the check."""
_A_KEY: Final = "5e" * 32
"""The computer key that the kept records name, in the form that the module reads."""
_REFUSED: Final = "her role did not allow the act"
"""The reason that every record which does not count must carry."""


def account(name: str, *, owner: bool = False) -> FolderAccess:
    """Give the access of one storage account, named by the account itself.

    Args:
        name: The account, such as «iker@example.org».
        owner: True for the folder's owner.

    Returns:
        The access.
    """
    return FolderAccess(
        access=FolderAccessId(f"permission-{name}"),
        audience=Audience.ACCOUNT,
        account=StorageAccountId(name),
        owner=owner,
        granted_by=GRETA,
        granted_at=dt.datetime(2030, 1, 6, 16, 30, tzinfo=dt.UTC),
    )


LINK: Final = FolderAccess(
    access=FolderAccessId("anyone-with-link"), audience=Audience.ANYONE, account=None
)
"""A link that opens a folder to anyone, of which the storage names no grantor."""


def removed_link(folder: FolderKind) -> RemovedAccess:
    """Give the removal record's entry for a link open to anyone that a check removed.

    Args:
        folder: The folder that the link opened.

    Returns:
        The entry, which names no person and no account, since a link names no one.
    """
    return RemovedAccess(
        folder=folder,
        audience=Audience.ANYONE,
        holder=None,
        account=None,
        granter=None,
        granted_by=None,
        granted_at=None,
    )


def member_id(contact: str) -> PersonId:
    """Give the identifier that ``member`` makes from a member's contact by default.

    Args:
        contact: Her storage account, such as «iker@example.org».

    Returns:
        Her identifier, the same at every call.
    """
    return PersonId(uuid.uuid5(uuid.NAMESPACE_URL, f"pacha-test-member/{contact}"))


def member(
    own: OwnFile,
    contact: str,
    *roles: Role,
    status: PersonStatus = PersonStatus.ACTIVE,
    person: PersonId | None = None,
) -> PersonId:
    """Write a member into the computer's file, with her contact and her roles in force.

    Args:
        own: The computer's Synchronisation file.
        contact: Her storage account, which the folders are shared with (D-933).
        *roles: The roles she holds, whose acts left no record here, so the check shares nothing
            for them (``give_role`` keeps the record too); none for a member awaiting a role.
        status: Her status.
        person: Her identifier; one made from the contact by default.

    Returns:
        Her identifier.
    """
    who = person or member_id(contact)
    with own.transaction() as connection:
        rows = MembershipRows(connection)
        rows.put_organisation(OrganisationBody(organisation=ORGANISATION, name="Ridge Trust"))
        rows.put_person(
            PersonBody(person=who, organisation=ORGANISATION, display_name=contact, status=status)
        )
        rows.put_person_names(who, contact, contact)
    for role in roles:
        grant_role(own, who, role)
    return who


def give_role(
    own: OwnFile, person: PersonId, role: Role, *, verdict: Verdict | None = Verdict.COUNTS
) -> uuid.UUID:
    """Give a member a role by a coordinator's act, which arrived and counts by default.

    Args:
        own: The computer's Synchronisation file.
        person: The member.
        role: The role.
        verdict: What the arrival check found of the act; None for an act that still waits.

    Returns:
        The identifier of the act's record, which names the grant.
    """
    act = grant_role(own, person, role)
    if verdict is not None:
        body: dict[str, JsonValue] = {"person": str(person), "role": role.value}
        keep_record(own, ROLE_GRANT, body, verdict=verdict, identifier=act)
    return act


def person_record(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # Each varies one part of the record.
    own: OwnFile,
    *,
    about: PersonId,
    author: PersonId = PERSON,
    minute: int = 1,
    verdict: Verdict = Verdict.COUNTS,
    status: PersonStatus | None = None,
    identifier: uuid.UUID | None = None,
) -> None:
    """Keep a Person record about a person, as its arrival leaves it, a minute after the start.

    Args:
        own: The computer's Synchronisation file.
        about: The person whom the record names.
        author: Who wrote it; the coordinator of the computer by default.
        minute: The minute of its arrival after the start.
        verdict: What the arrival check found.
        status: The status that the record sets; None for a record that names a language alone,
            as the one that creates a person does.
        identifier: The record's identifier, which orders two records of one stamp; a random one
            by default.
    """
    body: dict[str, JsonValue] = {"person": str(about)}
    if status is None:
        body["language"] = InterfaceLanguage.SPANISH
    else:
        body["status"] = status
    keep_record(
        own,
        PERSON_RECORD,
        body,
        author=author,
        minute=minute,
        verdict=verdict,
        identifier=identifier,
    )


def keep_record(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # Each is one column of the row.
    own: OwnFile,
    kind: str,
    body: Mapping[str, JsonValue],
    *,
    author: PersonId = PERSON,
    minute: int = 1,
    verdict: Verdict = Verdict.COUNTS,
    identifier: uuid.UUID | None = None,
) -> None:
    """Keep the row of one record that arrived, without handing it to a module.

    Args:
        own: The computer's Synchronisation file.
        kind: The record's type.
        body: The record's body.
        author: Who wrote it.
        minute: The minute of its arrival after the start.
        verdict: What the arrival check found.
        identifier: The record's identifier; a random one by default.
    """
    arrival = START + dt.timedelta(minutes=minute)
    record = str(identifier or new_record_id(arrival))
    arrived = to_column(arrival)
    with own.transaction() as connection:
        connection.execute(
            'INSERT INTO "record" ("id", "identifier", "type", "version", "author", "key", "time",'
            ' "body", "verdict", "reason", "arrived_at", "file", "line")'
            " VALUES (?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, 'file', 'line')",
            (
                record,
                record,
                kind,
                str(author),
                _A_KEY,
                arrived,
                json.dumps(body),
                verdict.value,
                None if verdict is Verdict.COUNTS else _REFUSED,
                arrived,
            ),
        )


def count_late(own: OwnFile, act: uuid.UUID, *, minute: int) -> None:
    """Count an act that arrived too late, as a coordinator's decision does (CE-7).

    Args:
        own: The computer's Synchronisation file, which holds the act's row as counted.
        act: The identifier of the act's record.
        minute: The minute of the decision's arrival after the start, from which the act counts.
    """
    counted_from = to_column(START + dt.timedelta(minutes=minute))
    with own.transaction() as connection:
        connection.execute(
            'INSERT INTO "late_count" ("id", "counted_from", "decision", "reason")'
            " VALUES (?, ?, ?, 'her role had ended')",
            (str(act), counted_from, str(uuid.uuid4())),
        )


def end_access(own: OwnFile, person: PersonId, *, deleted: bool) -> None:
    """Delete a member or set her inactive, by a coordinator's act that arrived and counts.

    Args:
        own: The computer's Synchronisation file.
        person: The member.
        deleted: Whether the act deletes her; otherwise it sets her inactive.
    """
    with own.transaction() as connection:
        rows = MembershipRows(connection)
        if deleted:
            rows.put_person_removal(PersonRemovalBody(person=person, organisation=ORGANISATION))
        else:
            rows.put_person(
                PersonBody(person=person, organisation=ORGANISATION, status=PersonStatus.INACTIVE)
            )
    if deleted:
        keep_record(own, PERSON_REMOVAL, {"person": str(person)})
    else:
        person_record(own, about=person, status=PersonStatus.INACTIVE)


class SharedStore:
    """The store as one person's computer reaches it: only the folders that her account opens.

    A web storage answers under the account that signed in, so a folder whose access was removed
    refuses every reading and writing of that account at once (UC-10 E8, D-769).
    """

    def __init__(self, store: CloudStore, script: ConsoleScript, contact: str) -> None:
        """Serve one account over the store.

        Args:
            store: The whole store.
            script: What the storage says of who can open each folder.
            contact: The account that signed in on the computer.
        """
        self._store = store
        self._script = script
        self._account = StorageAccountId(contact)

    def write_file(self, path: str, content: bytes) -> None:
        """Write a file into a folder that the account opens."""
        self._store.write_file(self._opened(path), content)

    def read_file(self, path: str) -> bytes:
        """Give a file of a folder that the account opens."""
        return self._store.read_file(self._opened(path))

    def list_files(self, folder: str) -> list[StoredFile]:
        """List the files under a folder that the account opens."""
        return self._store.list_files(self._opened(folder))

    def list_folders(self, folder: str) -> list[str]:
        """List the folders inside a folder that the account opens."""
        return self._store.list_folders(self._opened(folder))

    def remove_file(self, path: str) -> None:
        """Remove a file of a folder that the account opens."""
        self._store.remove_file(self._opened(path))

    def make_folder(self, path: str) -> None:
        """Make a folder inside one that the account opens."""
        self._store.make_folder(self._opened(path))

    def make_folders(self, parent: str, names: Sequence[str]) -> None:
        """Make folders inside one that the account opens."""
        self._store.make_folders(self._opened(parent), names)

    def remove_folder(self, path: str) -> None:
        """Remove a folder inside one that the account opens."""
        self._store.remove_folder(self._opened(path))

    def _opened(self, path: str) -> str:
        """Give the path back, unless the storage no longer shares its folder with the account."""
        folder = path.partition("/")[0]
        if self._account not in {a.account for a in self._script.accesses.get(folder, [])}:
            message = f"{self._account} may not open {folder}"
            raise CloudStoreRefusedError(message)
        return path


@dataclass(frozen=True)
class AccessScene:
    """Greta's computer, the scripted storage of her organisation and the notices she reads.

    Attributes:
        world: The cloud store and the computers.
        greta: Greta's computer, which reads every folder.
        script: What the storage reports and keeps; a test changes it before the exchange.
        notices: The notices that her exchanges hand to the shell.
    """

    world: World
    greta: Computer
    script: ConsoleScript
    notices: KeptNotices

    def synchronise(self) -> None:
        """Run one exchange of Greta's computer, five minutes after the last."""
        self.world.advance()
        self.greta.synchronise(SynchronisationTrigger.CLOCK)

    def remaining(self, folder: str) -> list[FolderAccess]:
        """Give the accesses that the storage still reports for a folder."""
        return list(self.script.accesses.get(folder, []))


@contextmanager
def access_scene(
    folder: Path, *, coordinator: bool = True, sharing: FolderSharing | None = None
) -> Iterator[AccessScene]:
    """Open Greta's computer over a storage that shares each folder with her alone.

    Args:
        folder: The test's own folder.
        coordinator: Whether Greta holds the coordinator role in force.
        sharing: The storage that reports the accesses; the scripted one by default. A test that
            gives its own sets each folder's accesses there.

    Yields:
        The scene.
    """
    with world_in(folder) as world:
        script = ConsoleScript()
        # The check reads only the script, so the storage needs no files of the world's store.
        storage = ScriptedStorage(FakeCloudStore(), script)
        notices = KeptNotices()
        greta = world.computer(
            "greta",
            plan=FolderList((SHARED, THIRD, COORDINATORS)),
            kinds=KINDS,
            notices=notices,
            sharing=storage if sharing is None else sharing,
        )
        roles = (Role.COORDINATOR,) if coordinator else (Role.ANNOTATOR,)
        member(greta.own, GRETA, *roles, person=PERSON)
        for shared in (SHARED, THIRD, COORDINATORS):
            script.accesses[shared.folder] = [account(GRETA, owner=True)]
        yield AccessScene(world=world, greta=greta, script=script, notices=notices)
