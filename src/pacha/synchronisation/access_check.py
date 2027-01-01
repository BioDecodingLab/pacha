"""The access check: who can open each folder of the organisation, read at every exchange.

A coordinator's computer reads who can open each folder from the storage itself, read-only
(UC-10 E10.1, D-595). PACHA removes at once the following three kinds of access, where the storage
lets it, and the alert tells every coordinator what it removed (D-877, D-955):

- an access to the coordinators' folder of anyone who is not a coordinator;
- an access to the third folder of anyone who is neither a coordinator, an expert nor a
  specialist;
- an access open to anyone, on any folder.

A person whom a coordinator deleted or set inactive also loses every access to the three folders,
the shared one too, and her membership of the shared drive that holds them (UC-36 main-update.2 and
main-delete.2, UC-10 E8, D-769). Her accesses leave only once that act arrived and counts, so an
act that still waits, or that the arrival check refuses, shuts nobody out (D-370). ``ended_access``
tells who these people are and keeps the account of one whose contact the act erased.

A member keeps the shared folder. Any other extra access, such as a person outside the
organisation on the shared folder, and any access that the storage keeps, such as an owner's,
stays in the alert of every exchange until a coordinator removes it in the storage (D-357). The
check also turns off «editors can share» on each folder (D-933) and reports each member awaiting
a role whom no coordinator invited (UC-44 E2).

The check knows a member by her contact, which another coordinator's computer may have written
where this computer could not read it yet (``person_files``). While a contact may be missing, an
account that no contact here names may be a coordinator's. The check then leaves its access in
place, and the alert says that nobody here knows the account, without its address. No record and
no notice may hold a member's contact (D-770). The rest of the check needs no contact, so it goes
on: a link open to anyone still leaves at once.

The notices reach this computer's coordinator through the port ``StoreNotices`` and the Desktop
shell, as the arrival check's do (D-1059). Another coordinator's computer finds a removed access
already gone, so a ``FolderAccessRemoval`` record in the coordinators' folder tells every other
coordinator what the check removed and turned off, as the removal of a misplaced copy does
(D-970).
"""

import datetime as dt
import json
import logging
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from pacha.shared_kernel.bus import WaitingRecord, WaitingRecords
from pacha.shared_kernel.enumerations import FolderKind, NoticeKind, Role
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import PersonId, StorageAccountId
from pacha.shared_kernel.services import RecordOutbox, TrustedClock
from pacha.synchronisation.domain import folders_of
from pacha.synchronisation.ended_access import EndedAccess
from pacha.synchronisation.exchange_parts import FolderSharing
from pacha.synchronisation.ports import CloudStoreError, FolderAccess
from pacha.synchronisation.records import (
    FOLDER_ACCESS_REMOVAL,
    PERSON,
    Audience,
    FolderAccessRemovalBody,
    PersonBody,
    RecordMaker,
    RemovedAccess,
    read_body,
)
from pacha.synchronisation.room_ports import StoreNotices
from pacha.synchronisation.store import MembershipRows

_LOG: Final = logging.getLogger(__name__)


class AccessVerdict(StrEnum):
    """What the access check does with one access to a folder."""

    KEEP = "Keep"
    """The access is one that the holder's roles give."""
    REMOVE = "Remove"
    """PACHA removes the access at once, where the storage lets it (D-877, D-955)."""
    REPORT = "Report"
    """The alert names the access until a coordinator removes it in the storage (D-357)."""


def access_verdict(
    folder: FolderKind,
    audience: Audience,
    roles: frozenset[Role] | None,
    *,
    access_ended: bool,
) -> AccessVerdict:
    """Decide what the access check does with one access to one of the organisation's folders.

    For example, an annotator's access to the coordinators' folder is removed, an expert's
    access to the third folder stays, and an account of no member on the shared folder stays in
    the alert until a coordinator removes it. A person set inactive loses the shared folder too.

    Args:
        folder: The folder that the access opens.
        audience: Who the access opens the folder to.
        roles: The roles in force of the active member whom the access names; an empty set for
            a member whom no grant names yet; None for anyone else, such as an account of no
            member or a member whose roles all ended. A group or a link names no one member, so
            its roles count for nothing.
        access_ended: Whether the access names a person whose removal or inactive status arrived
            and counts, whatever roles her grants still give (D-370, D-769).

    Returns:
        KEEP when the holder's roles give the access, and REMOVE or REPORT otherwise.
    """
    if audience is Audience.ANYONE:
        return AccessVerdict.REMOVE
    if access_ended and audience is Audience.ACCOUNT:
        return AccessVerdict.REMOVE
    # A group names no one person, so no member's roles give it (D-357).
    held = roles if audience is Audience.ACCOUNT else None
    if folder is FolderKind.SHARED_FOLDER:
        # Every member holds the shared folder, one whom no grant names yet too (UC-36
        # main-create, UC-44 E2.3).
        return AccessVerdict.KEEP if held is not None else AccessVerdict.REPORT
    if held is not None and folder in folders_of(held):
        return AccessVerdict.KEEP
    return AccessVerdict.REMOVE


@dataclass(frozen=True, slots=True)
class _Contact:
    """A person of PACHA whose contact is a storage account, with the folders she holds.

    Attributes:
        person: The person's identifier.
        roles: Her roles in force; an empty set for an active member whom no grant names yet;
            None when she holds no folder, as ``access_verdict`` reads it.
        access_ended: Whether her removal or inactive status arrived and counts.
    """

    person: PersonId
    roles: frozenset[Role] | None
    access_ended: bool


@dataclass(frozen=True, slots=True)
class _Contacts:
    """The contacts that this computer holds, and whether a member's may be missing among them.

    Attributes:
        by_account: Each person whose contact this computer holds, by the contact in lower case.
        complete: Whether no contact is missing, so an account outside ``by_account`` is no
            member's.
    """

    by_account: Mapping[str, _Contact]
    complete: bool

    def person_of(self, account: str | None) -> _Contact | None:
        """Give the person whose contact is the account, compared without case, if any."""
        return None if account is None else self.by_account.get(account.casefold())


@dataclass(frozen=True, slots=True)
class _Reading:
    """Who can open one folder of the organisation, as the storage reported it.

    Attributes:
        folder: The folder's name.
        kind: The folder's kind.
        accesses: Every access to it.
    """

    folder: str
    kind: FolderKind
    accesses: tuple[FolderAccess, ...]


@dataclass(frozen=True, slots=True)
class _Found:
    """One extra access that the check found, with what became of it.

    Attributes:
        named: The access as the alert and the record name it.
        removed: Whether the storage removed it.
    """

    named: RemovedAccess
    removed: bool


@dataclass(frozen=True, slots=True)
class AccessAlert:
    """Where the access check's alert goes: this computer's coordinator and every other one.

    Attributes:
        notices: The Desktop shell's notices, which tell this computer's coordinator at once
            (D-1059).
        maker: Makes the removal record with this computer's key and the trusted clock (D-371).
        outbox: The outbox, which keeps the record until an exchange sends the coordinators'
            folder.
    """

    notices: StoreNotices
    maker: RecordMaker
    outbox: RecordOutbox

    def tell(self, member: PersonId, kind: NoticeKind, occasion: str, **details: object) -> None:
        """List one notice for this computer's coordinator, its details written as JSON.

        Args:
            member: The coordinator of this computer.
            kind: The notice's kind.
            occasion: The check's instant, which names the notice.
            **details: What the notice names, by key.
        """
        text = json.dumps(details, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        self.notices.tell(member, kind, text, occasion)

    def record(self, member: PersonId, body: FolderAccessRemovalBody) -> None:
        """Write the record that tells every other coordinator what one check changed.

        Args:
            member: The coordinator of this computer, the record's author.
            body: What the check removed and turned off.
        """
        # Only the record's arrival tells another coordinator, and this computer told its own
        # coordinator already, so the record waits in the outbox until an exchange sends the
        # coordinators' folder, and no subscriber takes it earlier (D-577, D-1056).
        self.outbox.append(self.maker.make(FOLDER_ACCESS_REMOVAL, body, author=member))


class AccessCheck:
    """Reads, removes and reports the accesses of the organisation's folders (UC-10 E10)."""

    def __init__(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The check needs each of these parts, none twice.
        self,
        own: OwnFile,
        *,
        storage: FolderSharing,
        kinds: Mapping[str, FolderKind],
        clock: TrustedClock,
        alert: AccessAlert,
        waiting: WaitingRecords,
    ) -> None:
        """Set the check over the module's file, the storage and the alert.

        Args:
            own: The module's own file, which holds the people and their grants.
            storage: The storage, which reports and removes each access.
            kinds: The kind of each folder of the organisation, by the folder's name.
            clock: The trusted clock, which dates the roles in force (D-371).
            alert: Where the notices and the removal record go.
            waiting: This computer's records that have not arrived, which show the people that
                its coordinator recorded before their records arrive.
        """
        self._own = own
        self._storage = storage
        self._kinds = kinds
        self._clock = clock
        self._alert = alert
        self._waiting = waiting

    def run(self, member: PersonId, *, knows_every_contact: bool) -> None:
        """Run the check, once at each exchange, on a computer whose person is a coordinator.

        Each check that finds an extra access, a setting turned off or a member awaiting a role
        lists one new notice of its kind, named by the check's instant, so the alert repeats at
        every exchange while the access stays (D-877). A check that removed an access or turned
        a setting off also writes one ``FolderAccessRemoval`` record. A folder whose storage
        does not answer is left for the next exchange, and so is an access whose removal finds
        the storage silent; the alert names that access as not removed.

        The check erases the kept account of a deleted or anonymised person once every folder
        answered and no access of hers is left. A computer whose person is no coordinator
        withdraws no access, so it erases every kept account at once (D-770).

        Args:
            member: The person of this computer; only a coordinator in force runs the check
                (D-357, D-595).
            knows_every_contact: Whether this computer holds the contact of every member who has
                one. If not, the check leaves in place the access of each account that no contact
                here names, and the alert lists that access without the account.
        """
        now = self._clock.now()
        rows = MembershipRows(self._own.connection)
        if Role.COORDINATOR not in rows.roles_in_force(member, now):
            self._forget(EndedAccess(self._own.connection).kept_accounts())
            return
        found, turned_off = self._check_folders(rows, now, knows_every_contact=knows_every_contact)
        occasion = now.isoformat()
        if found or turned_off:
            self._alert.tell(
                member,
                NoticeKind.FOLDER_ACCESS,
                occasion,
                accesses=[_described(each) for each in found],
                sharing_turned_off=[kind.value for kind in turned_off],
            )
        removed = tuple(each.named for each in found if each.removed)
        if removed or turned_off:
            body = FolderAccessRemovalBody(accesses=removed, sharing_turned_off=tuple(turned_off))
            self._alert.record(member, body)
        awaiting = rows.awaiting_role(first_waiting_authors(self._waiting.waiting()))
        if awaiting:
            members = [str(person) for person in awaiting]
            self._alert.tell(member, NoticeKind.MEMBER_AWAITING_ROLE, occasion, members=members)

    def _check_folders(
        self, rows: MembershipRows, now: dt.datetime, *, knows_every_contact: bool
    ) -> tuple[list[_Found], list[FolderKind]]:
        """Read every folder and withdraw what nobody should hold.

        Then erase each kept account whose last access is gone, if every folder answered.
        """
        ended = EndedAccess(self._own.connection)
        kept, ended_people = ended.kept_accounts(), ended.people()
        contacts = _Contacts(_contacts(rows, kept, ended_people, now), complete=knows_every_contact)
        readings = self._read()
        found, turned_off = self._withdraw_from_all(readings, contacts)
        if len(readings) == len(self._kinds):
            still_open = {each.named.holder for each in found if not each.removed}
            # A person whose contact came back, since the arrival check refused the act that erased
            # it, has it in her row again and needs no kept account (D-370).
            held_again = {person.id for person in rows.people() if person.contact is not None}
            self._forget((kept.keys() & (ended_people | held_again)) - still_open)
        return found, turned_off

    def _read(self) -> list[_Reading]:
        """Read who can open each folder, leaving out a folder whose storage does not answer."""
        readings: list[_Reading] = []
        for folder, kind in sorted(self._kinds.items()):
            try:
                accesses = self._storage.accesses_of(folder)
            except CloudStoreError as error:
                _LOG.warning("the access check could not read folder %s: %s", folder, error)
                continue
            readings.append(_Reading(folder, kind, tuple(accesses)))
        return readings

    def _withdraw_from_all(
        self, readings: Iterable[_Reading], contacts: _Contacts
    ) -> tuple[list[_Found], list[FolderKind]]:
        """Withdraw what nobody should hold; give the extra accesses and the settings turned off.

        Every folder was read before the first removal. A person who leaves a shared drive loses
        all its folders at once, and the alert still names each folder that she could open.
        """
        found: list[_Found] = []
        turned_off: list[FolderKind] = []
        for reading in readings:
            folder, kind = reading.folder, reading.kind
            found += self._withdraw_from(folder, kind, reading.accesses, contacts)
            if self._locked(folder):
                turned_off.append(kind)
        return found, turned_off

    def _withdraw_from(
        self,
        folder: str,
        kind: FolderKind,
        accesses: Sequence[FolderAccess],
        contacts: _Contacts,
    ) -> list[_Found]:
        """Remove what the rule removes in one folder, and list every extra access found."""
        found: list[_Found] = []
        for access in accesses:
            holder = contacts.person_of(access.account)
            roles = None if holder is None else holder.roles
            ended = holder is not None and holder.access_ended
            verdict = access_verdict(kind, access.audience, roles, access_ended=ended)
            if verdict is AccessVerdict.KEEP:
                continue
            # An account that no contact names may be a coordinator's whose contact this computer
            # could not read yet, and removing her access would shut her out. A group or a link
            # is no member, so neither waits for a contact (D-357).
            may_be_a_member = (
                access.audience is Audience.ACCOUNT and holder is None and not contacts.complete
            )
            # No storage removes the owner's access, so it stays in the alert until a
            # coordinator removes it in the storage itself (UC-10 E10.2, D-877).
            removed = (
                verdict is AccessVerdict.REMOVE
                and not access.owner
                and not may_be_a_member
                and self._remove(folder, access, from_drive=ended)
            )
            found.append(_Found(named=_named(kind, access, contacts), removed=removed))
        return found

    def _remove(self, folder: str, access: FolderAccess, *, from_drive: bool) -> bool:
        """Remove one access, and say whether the storage removed it.

        A person whose access ended also leaves the shared drive, whose members open every folder
        of it (UC-36 main-update.2 and main-delete.2). A member who only lost a role stays in the
        drive, since another role may still give her the shared folder.
        """
        try:
            left = not from_drive or self._storage.remove_from_drive(folder, access)
            gone = self._storage.remove_access(folder, access)
        except CloudStoreError as error:
            # The storage fell silent on this access only, so the accesses removed before it stay
            # in the alert, and this one waits for the next exchange (UC-10 E10.2, D-877).
            _LOG.warning("the access check could not remove an access of %s: %s", folder, error)
            return False
        return left and gone

    def _forget(self, people: Collection[PersonId]) -> None:
        """Erase the kept account of each person, writing to the file only when there is one."""
        if not people:
            return
        with self._own.transaction() as connection:
            EndedAccess(connection).forget_accounts(people)

    def _locked(self, folder: str) -> bool:
        """Turn «editors can share» off on one folder, and say whether it was on (D-933)."""
        try:
            return self._storage.lock_sharing(folder)
        except CloudStoreError as error:
            _LOG.warning("the access check could not lock the sharing of %s: %s", folder, error)
            return False


def _contacts(
    rows: MembershipRows,
    kept_accounts: Mapping[PersonId, StorageAccountId],
    ended: Collection[PersonId],
    now: dt.datetime,
) -> dict[str, _Contact]:
    """Give each person whose contact this computer holds, by her contact in lower case.

    A member's contact is the storage account that her folders are shared with (D-933). This
    computer holds the contacts typed on it and those that its exchanges read in the coordinators'
    folder (``person_files``). Nobody writes a contact there for a member who signed up without
    being recorded first, so she counts as no member here. Storages compare an address without its
    case, so the check does too.

    An active member holds the folders of her roles in force. One whom no grant names yet holds
    the shared folder alone: a coordinator may record her without a role and grant a specialist's
    role apart, and a member awaiting a role is one of them (UC-36 main-create and V2, UC-44
    E2.3). A member whose roles all ended holds no folder, since the shared folder leaves with her
    last role (D-769, UC-36 Update). A person whose access ended holds none either.

    A person who returns after her removal signs up anew, often with the same account, so the
    account counts as hers under the record that holds a folder (UC-36 E12, E13).

    Args:
        rows: The module's rows.
        kept_accounts: The account of each person whose contact an act erased here.
        ended: The people whose removal or inactive status arrived and counts.
        now: The instant at which a role is in force.

    Returns:
        The person of each account, by the account in lower case.
    """
    people = {person.id: person for person in rows.people()}
    accounts: dict[PersonId, str] = {
        **kept_accounts,
        **{who: person.contact for who, person in people.items() if person.contact is not None},
    }
    found: dict[str, _Contact] = {}
    for who, account in accounts.items():
        roles = rows.roles_in_force(who, now)
        # A deletion that still waits took the row and not the grants. Until it counts, her
        # folders stay as they are, so she passes here as one whom no grant names yet.
        awaits_her_first_grant = who not in people or not people[who].role_grants
        holds_a_folder = who not in ended and (bool(roles) or awaits_her_first_grant)
        if holds_a_folder or account.casefold() not in found:
            found[account.casefold()] = _Contact(
                person=who, roles=roles if holds_a_folder else None, access_ended=who in ended
            )
    return found


def first_waiting_authors(waiting: Iterable[WaitingRecord]) -> dict[PersonId, PersonId]:
    """Give who wrote the waiting Person record that made each person known, by the person.

    The record that creates a person always names a language, so the first one that names a
    language created her. A coordinator's later change names none, and it leaves a member who
    signed up among those who await a role (UC-44 E2.4). A coordinator who records a person
    writes the record that creates that person herself (UC-36 main-create). That record waits
    while this computer is offline, and its file waits for its stamps while no notary answers
    (D-597). The person's row exists at once, so the report of the access check and the
    coordinators' home read the waiting record too.

    Args:
        waiting: The records that wait on this computer.

    Returns:
        The author by the person, as ``MembershipRows.awaiting_role`` takes them.
    """
    authors: dict[PersonId, PersonId] = {}
    for item in waiting:
        if item.record.type == PERSON:
            body = read_body(PersonBody, item.record)
            if body.language is not None:
                authors.setdefault(body.person, item.record.author)
    return authors


def _named(folder: FolderKind, access: FolderAccess, contacts: _Contacts) -> RemovedAccess:
    """Name an access as the alert and the record write it.

    An uploaded record never changes, and anonymising a person erases her contact, so the
    record names a person of PACHA by her identifier and an account only when no person holds
    it as her contact (D-770, D-933, TC-15). While a contact may be missing, both leave out an
    account that no contact here names. A group is no person, so its address stays.
    """
    holder = contacts.person_of(access.account)
    granter = contacts.person_of(access.granted_by)
    may_be_named = contacts.complete or access.audience is Audience.GROUP
    return RemovedAccess(
        folder=folder,
        audience=access.audience,
        holder=None if holder is None else holder.person,
        account=access.account if holder is None and may_be_named else None,
        granter=None if granter is None else granter.person,
        granted_by=access.granted_by if granter is None and contacts.complete else None,
        granted_at=access.granted_at,
    )


def _described(found: _Found) -> dict[str, object]:
    """Write one extra access for the notice in the record's form, marked removed or not."""
    return {**found.named.model_dump(mode="json"), "removed": found.removed}
