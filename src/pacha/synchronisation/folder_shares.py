"""The folders that a coordinator's computer shares with each member (UC-36 main-create.2).

The access check withdraws each access that no role explains (``access_check``). This module gives
the accesses that a role explains and a folder lacks (D-896). One rule therefore serves a person
just invited, a role granted later, a person set active again, a former coordinator who left a
shared drive and keeps another role, and a folder that somebody unshared by hand.

PACHA shares a folder only for an act that passed the arrival check. A grant that still waits, or
that the check refused, shares nothing, and neither does a status that waits (D-370, D-896). The
roles name the folders (``folders_of``, D-354, D-955), so a member who awaits a role gets none.

An act that takes a folder away works the other way round. Another coordinator's computer withdraws
the folder as soon as she removes a role, so this computer must not give the folder back while the
file of her act still waits for its stamps (``roles_about_to_end``, D-896). The access check shares
nothing at all while this computer lacks a coordinator's file, since that file may hold such an act
(``unapplied_files``).

The storage decides how a folder is shared:

- On a shared drive of Google, a coordinator becomes a manager of the drive, which opens every
  folder in it. PACHA shares each folder alone with anyone else, because a member of the drive
  would open the coordinators' folder too (D-878, D-1023).
- On a network drive PACHA shares nothing, since the coordinator gives access through the drive's
  own permissions (UC-36 V11, D-812).
- A storage that refuses leaves the share to a coordinator. The alert names the person, with the
  folder to share with her, or without one when the shared drive refused her as a manager.

A storage that kept a folder's accesses from this computer shares nothing here, because PACHA
cannot tell who lacks the folder. The computer of the folder's owner shares it then.

Release 2 brings job kits, whose sign-in stays on an HPC, a remote computer that runs heavy jobs.
PACHA must then cancel a person's sign-ins there before this module shares the third folder or the
coordinators' folder with her (D-882, D-990). Release 1 makes no such sign-in.
"""

import contextlib
import datetime as dt
import logging
from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from enum import Enum, auto
from typing import Final

from pacha.shared_kernel.enumerations import FolderKind, PersonStatus, Role
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId, StorageAccountId
from pacha.shared_kernel.records import Record
from pacha.synchronisation.domain import folders_of
from pacha.synchronisation.exchange_parts import FolderSharing
from pacha.synchronisation.exchange_store import UnstampedRecord
from pacha.synchronisation.ports import CloudStoreError, CloudStoreRefusedError, FolderAccess
from pacha.synchronisation.records import (
    PERSON,
    PERSON_REMOVAL,
    ROLE_GRANT,
    Audience,
    PersonBody,
    PersonRemovalBody,
    RoleGrantBody,
    read_body,
)
from pacha.synchronisation.store import MembershipRows
from pacha.synchronisation.store_silence import is_silence

_LOG: Final = logging.getLogger(__name__)

ACTS_ON_MEMBERS: Final = frozenset({PERSON, PERSON_REMOVAL, ROLE_GRANT})
"""The types of the records that may end a role, a membership or a status."""


@dataclass(frozen=True, slots=True)
class FolderReading:
    """Who can open one folder of the organisation, as the storage reported it.

    Attributes:
        folder: The folder's name.
        kind: The folder's kind.
        accesses: Every access to it.
    """

    folder: str
    kind: FolderKind
    accesses: tuple[FolderAccess, ...]

    def is_open_to(self, account: StorageAccountId) -> bool:
        """Tell whether an account opens the folder, compared without case as storages do.

        A group or a link names no one member, and the check withdraws it, so neither counts.
        """
        return any(
            access.audience is Audience.ACCOUNT
            and access.account is not None
            and access.account.casefold() == account.casefold()
            for access in self.accesses
        )


@dataclass(frozen=True, slots=True)
class Member:
    """A member whose roles open folders, with the account that PACHA shares them with.

    Attributes:
        person: Her identifier, the one name of hers that a log or a notice may hold (D-770).
        account: Her storage account, which is her contact (D-933).
        roles: Her roles in force whose grants passed the arrival check.
    """

    person: PersonId
    account: StorageAccountId
    roles: frozenset[Role]


@dataclass(frozen=True, slots=True)
class RefusedShare:
    """A share that the storage refused, so a coordinator makes it in the storage herself.

    Attributes:
        folder: The folder; None for the shared drive of Google that holds every folder, whose
            members the coordinators are (D-878).
        person: The member who lacks it.
    """

    folder: FolderKind | None
    person: PersonId


class _Answer(Enum):
    """What the storage made of one request to share."""

    GIVEN = auto()
    """The account opens the folder now."""
    NOT_HERE = auto()
    """PACHA shares nothing this way on this storage, or not from this computer."""
    REFUSED = auto()
    """The storage refused, so a coordinator must share the folder in the storage itself."""
    FAILED = auto()
    """The storage told nothing certain, so the next exchange asks again."""


def roles_about_to_end(
    waiting: Iterable[UnstampedRecord], coordinators: Mapping[ComputerKeyId, PersonId]
) -> Mapping[PersonId, AbstractSet[Role]]:
    """Name the roles that the waiting acts take away, by the person who holds them.

    The rows of this computer show another coordinator's act only once its file arrived. Until
    then, her own computer withdraws a removed role's folders at each of its exchanges, and this
    one would give them back. A deletion or an inactive status takes every role away.

    For example, Beatriz removes Félix's coordinator role while no notary answers. Greta's rows
    still call him a coordinator, and this answer keeps the coordinators' folder closed to him.

    Args:
        waiting: The records of ``ACTS_ON_MEMBERS`` in the files that wait for their stamps.
        coordinators: The holder of each key of somebody who is or was a coordinator, as
            ``keys_that_may_end_roles`` names them.

    Returns:
        The roles by person. Somebody from whom no act takes a role is missing or has none there.
    """
    ending: defaultdict[PersonId, set[Role]] = defaultdict(set)
    for act in waiting:
        # Only a coordinator ends a role, and the arrival check refuses an act signed with another
        # person's key than its author's (D-190, D-954). An annotator who writes a coordinator's
        # name into her record therefore takes nothing away.
        if coordinators.get(act.signed_by) != act.record.author:
            continue
        # A coordinator may sign a body that does not read. The arrival check refuses it, so it
        # takes nothing away, and it must not stop the check of every folder (D-370).
        with contextlib.suppress(ValueError):
            person, roles = _taken_away_by(act.record)
            ending[person] |= roles
    return ending


def _taken_away_by(record: Record) -> tuple[PersonId, frozenset[Role]]:
    """Give the person whom a record of ``ACTS_ON_MEMBERS`` names and the roles that it ends."""
    every_role, none = frozenset(Role), frozenset[Role]()
    if record.type == ROLE_GRANT:
        grant = read_body(RoleGrantBody, record)
        return grant.person, none if grant.removed_at is None else frozenset({grant.role})
    if record.type == PERSON_REMOVAL:
        return read_body(PersonRemovalBody, record).person, every_role
    change = read_body(PersonBody, record)
    return change.person, every_role if change.status is PersonStatus.INACTIVE else none


def members_to_share_with(
    rows: MembershipRows,
    now: dt.datetime,
    *,
    among: Collection[PersonId],
    inactive: Collection[PersonId],
    ending: Mapping[PersonId, AbstractSet[Role]],
) -> list[Member]:
    """List the members who have a role that counts, each with her account.

    Args:
        rows: The module's rows.
        now: The instant at which a role is in force, from the trusted clock (D-371).
        among: The person who holds each account. Two records may name one account, and the check
            judges the account's accesses by this person alone.
        inactive: The people whose latest status that counts is inactive, whatever their rows say.
        ending: The roles that a waiting act takes away, as ``roles_about_to_end`` gives them.

    Returns:
        The members, in the order of their identifiers.
    """
    members = []
    for person in rows.people():
        if (
            person.contact is None
            or person.id not in among
            or person.id in inactive
            or person.status is not PersonStatus.ACTIVE
        ):
            continue
        # The role must hold in the rows too. This computer's own removal changes them at once, and
        # ``ending`` holds the removals that another computer wrote.
        counted = rows.roles_in_force(person.id, now, arrived_only=True)
        if roles := counted - ending.get(person.id, frozenset()):
            members.append(Member(person.id, StorageAccountId(person.contact), roles))
    return members


class FolderShares:
    """Shares the folders that members lack, in one access check.

    The window waits while PACHA asks the storage. After the first silence, this class therefore
    asks nothing more, and the next exchange shares the rest (UC-10 V1.2, D-379).
    """

    def __init__(self, storage: FolderSharing) -> None:
        """Share the folders of one storage.

        Args:
            storage: The storage.
        """
        self._storage = storage
        self._silent = False
        self._left_alone: set[str] = set()

    def give(
        self, readings: Sequence[FolderReading], members: Iterable[Member]
    ) -> list[RefusedShare]:
        """Share each folder that a member's roles open and that she lacks.

        Args:
            readings: Who can open each folder now. A folder that the storage did not describe is
                missing here, so it is shared with nobody.
            members: The members. This computer's own person is none of them, since her account
                just read the folders.

        Returns:
            The shares that the storage refused, which the alert names.
        """
        refused: list[RefusedShare] = []
        for member in members:
            opened = folders_of(member.roles)
            lacking = [
                reading
                for reading in readings
                if reading.kind in opened and not reading.is_open_to(member.account)
            ]
            if lacking:
                refused.extend(self._open_to(member, lacking))
        return refused

    def _open_to(self, member: Member, lacking: Sequence[FolderReading]) -> list[RefusedShare]:
        """Open to one member the folders that she lacks, and list those that were refused."""
        if Role.COORDINATOR in member.roles:
            # Every folder of a shared drive lies in the same drive, so one of them names it.
            joined = self._join_drive(member, lacking[0].folder)
            if joined is _Answer.REFUSED:
                # Sharing each folder by hand would leave a coordinator who cannot manage the
                # drive, and no later check would notice. The alert therefore names the drive.
                return [RefusedShare(None, member.person)]
            if joined is not _Answer.NOT_HERE:
                return []
        return [
            RefusedShare(reading.kind, member.person)
            for reading in lacking
            if self._share(member, reading.folder) is _Answer.REFUSED
        ]

    def _join_drive(self, member: Member, folder: str) -> _Answer:
        return self._ask(
            f"make the person {member.person} a manager of the shared drive of {folder}",
            self._storage.add_drive_member,
            folder,
            member.account,
        )

    def _share(self, member: Member, folder: str) -> _Answer:
        if folder in self._left_alone:
            return _Answer.NOT_HERE
        answer = self._ask(
            f"share {folder} with the person {member.person}",
            self._storage.share_folder,
            folder,
            member.account,
        )
        if answer is _Answer.NOT_HERE:
            # The storage or this computer's account keeps PACHA from sharing the folder, so the
            # answer holds for every other member, and the window waits for each question.
            self._left_alone.add(folder)
        return answer

    def _ask(
        self,
        act: str,
        change: Callable[[str, StorageAccountId], bool],
        folder: str,
        account: StorageAccountId,
    ) -> _Answer:
        """Ask the storage for one change, unless it fell silent, and read its answer.

        Args:
            act: What PACHA asks for, as the log names it: the person by her identifier, never
                by her account (D-770).
            change: The storage's method, which answers False where it changes nothing.
            folder: The folder's name.
            account: The member's account.

        Returns:
            What the storage made of it.
        """
        if self._silent:
            return _Answer.FAILED
        try:
            return _Answer.GIVEN if change(folder, account) else _Answer.NOT_HERE
        except CloudStoreError as error:
            _LOG.warning("the access check could not %s: %s", act, error)
            self._silent = is_silence(error)
            refused = isinstance(error, CloudStoreRefusedError)
            return _Answer.REFUSED if refused else _Answer.FAILED
