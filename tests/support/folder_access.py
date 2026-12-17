"""A coordinator's computer whose storage reports who can open each folder (UC-10 E10).

Greta, a coordinator, synchronises over the fake cloud store, and a scripted storage reports
the accesses of the shared folder, the third folder and the coordinators' folder. The members
and their roles are written straight into her computer's file, as their counted records would
write them. Every person, account and organisation is invented.
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pacha.shared_kernel.enumerations import (
    FolderKind,
    PersonStatus,
    Role,
    SynchronisationTrigger,
)
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import PersonId, StorageAccountId
from pacha.synchronisation.exchange_sources import FolderList
from pacha.synchronisation.ports import FolderAccess, FolderAccessId
from pacha.synchronisation.records import Audience, OrganisationBody, PersonBody, RemovedAccess
from pacha.synchronisation.store import MembershipRows
from tests.support.exchange_world import ORGANISATION, PERSON, SHARED, Computer, World, world_in
from tests.support.misplaced_copy import COORDINATORS, KINDS, THIRD
from tests.support.storage_console import ConsoleScript, ScriptedStorage
from tests.support.store_room import KeptNotices, grant_role
from tests.support.synchronisation import FakeCloudStore

GRETA: Final = StorageAccountId("greta@example.org")
"""The storage account of Greta, the coordinator whose computer runs the check."""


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
        *roles: The roles she holds; none for a member awaiting a role.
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
def access_scene(folder: Path, *, coordinator: bool = True) -> Iterator[AccessScene]:
    """Open Greta's computer over a storage that shares each folder with her alone.

    Args:
        folder: The test's own folder.
        coordinator: Whether Greta holds the coordinator role in force.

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
            sharing=storage,
        )
        roles = (Role.COORDINATOR,) if coordinator else (Role.ANNOTATOR,)
        member(greta.own, GRETA, *roles, person=PERSON)
        for shared in (SHARED, THIRD, COORDINATORS):
            script.accesses[shared.folder] = [account(GRETA, owner=True)]
        yield AccessScene(world=world, greta=greta, script=script, notices=notices)
