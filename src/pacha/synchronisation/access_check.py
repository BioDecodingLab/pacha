"""The access check: who can open each folder of the organisation, read at every exchange.

A coordinator's computer reads who can open each folder from the storage itself, read-only
(UC-10 E10.1, D-595). PACHA removes at once the following three kinds of access, where the storage
lets it, and the alert tells every coordinator what it removed (D-877, D-955):

- an access to the coordinators' folder of anyone who is not a coordinator;
- an access to the third folder of anyone who is neither a coordinator, an expert nor a
  specialist;
- an access open to anyone, on any folder.

A person whom a coordinator deleted or set inactive also loses every access to the three folders,
the shared one too (UC-36 main-update.2 and main-delete.2, UC-10 E8, D-769). Her accesses leave
only once that act arrived and counts, so an act that still waits, or that the arrival check
refuses, shuts nobody out (D-370). ``ended_access`` tells who these people are and keeps the
account of one whose contact the act erased. A member whose last role ended loses every access
too, because the shared folder leaves with that role (UC-36 main-update.2 and V2, D-278).

Whoever loses an access here also leaves the shared drive of Google that holds the folders. Its
members open every folder of the drive, so only coordinators belong there (D-878).

A member keeps the shared folder. Any other extra access, such as a person outside the
organisation on the shared folder, and any access that the storage keeps, such as an owner's,
stays in the alert of every exchange until a coordinator removes it in the storage (D-357). The
check also turns off «editors can share» on each folder (D-933) and reports each member awaiting
a role whom no coordinator invited (UC-44 E2).

The check then shares with each member the folders that her roles open and that she lacks, once the
acts that gave the roles count (UC-36 main-create.2, D-896). ``folder_shares`` holds that rule. The
alert names each folder that the storage refuses to share, and each person whom the shared drive
refuses, for a coordinator to make the share there. An access leaves even after an exchange that
stopped (D-877), and a folder is shared only when this computer applied every coordinator's file
that the store holds or shows to be missing. A file that it lacks may end the very role that opens
the folder, and another coordinator's computer may have closed the folder for it
(``unapplied_files``).

The check knows a member by her contact, which another coordinator's computer may have written
where this computer could not read it yet (``person_files``). While a contact may be missing, an
account that no contact here names may be a coordinator's. The check then leaves its access in
place, and the alert says that nobody here knows the account, without its address. No record and
no notice may hold a member's contact (D-770). A storage may also report an account without its
address, as OneDrive does at times, and the check leaves that access in place too. The rest of the
check needs no contact, so it goes on: a link open to anyone still leaves at once.

The notices reach this computer's coordinator through the port ``StoreNotices`` and the Desktop
shell, as the arrival check's do (D-1059). Another coordinator's computer finds a removed access
already gone, so a ``FolderAccessRemoval`` record in the coordinators' folder tells every other
coordinator what the check removed and turned off, as the removal of a misplaced copy does
(D-970).
"""

import datetime as dt
import json
import logging
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from pacha.shared_kernel.bus import WaitingRecord, WaitingRecords
from pacha.shared_kernel.enumerations import FolderKind, NoticeKind, Role
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId, StorageAccountId
from pacha.shared_kernel.services import RecordOutbox, TrustedClock
from pacha.synchronisation.domain import folders_of
from pacha.synchronisation.ended_access import EndedAccess
from pacha.synchronisation.exchange_parts import FolderSharing
from pacha.synchronisation.exchange_store import ExchangeStore
from pacha.synchronisation.file_parts import key_start
from pacha.synchronisation.folder_shares import (
    ACTS_ON_MEMBERS,
    FolderReading,
    FolderShares,
    Member,
    RefusedShare,
    members_to_share_with,
    roles_about_to_end,
)
from pacha.synchronisation.key_trust import keys_that_may_end_roles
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
from pacha.synchronisation.store_silence import is_silence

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
            member. A group or a link names no one member, so its roles count for nothing.
        access_ended: Whether the access names a person of PACHA who holds no folder any more: her
            roles all ended, or her removal or inactive status arrived and counts (D-278, D-769).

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
        access_ended: Whether she holds no folder any more, as ``access_verdict`` reads it.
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


@dataclass(frozen=True, slots=True, kw_only=True)
class Completeness:
    """What this computer holds in full after an exchange, which limits what the check changes.

    Attributes:
        contacts: Whether this computer holds the contact of every member who has one. If not, the
            check leaves in place the access of each account that no contact here names, and the
            alert lists that access without the account.
        files: Whether the exchange received every record file and left none unread. If not, the
            check shares nothing, because a file that it lacks may end the role that opens a
            folder.
        unapplied: The start of each key of which the store shows a file that this computer never
            applied (``keys_with_unapplied_files``).
    """

    contacts: bool
    files: bool
    unapplied: AbstractSet[str]

    def every_file_of(self, keys: Collection[ComputerKeyId]) -> bool:
        """Tell whether this computer applied every file that it knows of some keys.

        Args:
            keys: The keys, by their full fingerprints.

        Returns:
            False too while the exchange left any file out, since that file may be one of theirs.
        """
        return self.files and not any(key_start(key) in self.unapplied for key in keys)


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
class _Outcome:
    """What one check changed or could not change, which the alert tells.

    Attributes:
        found: Each extra access, with what became of it.
        turned_off: The folders whose «editors can share» the check turned off.
        refused: Each share with a member that the storage refused.
    """

    found: Sequence[_Found]
    turned_off: Sequence[FolderKind]
    refused: Sequence[RefusedShare]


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
    """Keeps each folder of the organisation open to exactly the people whose roles open it.

    The check reads, removes and reports the accesses (UC-10 E10), and it shares a folder with each
    member who lacks it (UC-36 main-create.2).
    """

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
            storage: The storage, which reports, removes and gives each access.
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

    def run(self, member: PersonId, holds: Completeness) -> None:
        """Run the check, once at each exchange, on a computer whose person is a coordinator.

        Each check that finds an extra access, a setting turned off, a share that the storage
        refused or a member awaiting a role lists one new notice of its kind, named by the check's
        instant, so the alert repeats at every exchange while the cause stays (D-877). A check
        that removed an access or turned a setting off also writes one ``FolderAccessRemoval``
        record. A storage that does not answer for one folder is asked for no other, and the next
        exchange reads those folders. A storage that falls silent on a change is asked for no
        other change either. The alert then names each access left as not removed, and the next
        exchange removes it and shares what is missing.

        The check erases the kept account of a deleted or anonymised person once every folder
        answered, no access of hers is left and the storage named every other account by its
        address. A computer whose person is no coordinator withdraws no access, so it erases every
        kept account at once (D-770).

        Args:
            member: The person of this computer; only a coordinator in force runs the check
                (D-357, D-595).
            holds: What this computer holds in full after the exchange that just ended.
        """
        now = self._clock.now()
        rows = MembershipRows(self._own.connection)
        if Role.COORDINATOR not in rows.roles_in_force(member, now):
            self._forget(EndedAccess(self._own.connection).kept_accounts())
            return
        outcome = self._check_folders(rows, now, member, holds)
        occasion = now.isoformat()
        if outcome.found or outcome.turned_off or outcome.refused:
            self._alert.tell(
                member,
                NoticeKind.FOLDER_ACCESS,
                occasion,
                accesses=[_described(each) for each in outcome.found],
                sharing_turned_off=[kind.value for kind in outcome.turned_off],
                not_shared=[_refusal(share) for share in outcome.refused],
            )
        removed = tuple(each.named for each in outcome.found if each.removed)
        if removed or outcome.turned_off:
            body = FolderAccessRemovalBody(
                accesses=removed, sharing_turned_off=tuple(outcome.turned_off)
            )
            self._alert.record(member, body)
        awaiting = rows.awaiting_role(first_waiting_authors(self._waiting.waiting()))
        if awaiting:
            members = [str(person) for person in awaiting]
            self._alert.tell(member, NoticeKind.MEMBER_AWAITING_ROLE, occasion, members=members)

    def _check_folders(
        self, rows: MembershipRows, now: dt.datetime, member: PersonId, holds: Completeness
    ) -> _Outcome:
        """Read every folder, withdraw what nobody should hold and share what a member lacks.

        Then erase each kept account whose last access is gone. An access may still be open where
        a folder gave no answer or holds an account without an address.
        """
        ended = EndedAccess(self._own.connection)
        kept, ended_people = ended.kept_accounts(), ended.people()
        contacts = _Contacts(_contacts(rows, kept, ended_people, now), complete=holds.contacts)
        readings = self._read(self._kinds)
        changes = _ChangesUntilSilence(self._storage)
        found, turned_off = self._withdraw_from_all(changes, readings, contacts)
        if len(readings) == len(self._kinds) and not any(map(_hides_an_account, readings)):
            self._forget(kept.keys() & _people_with_no_kept_access(rows, ended_people, found))
        # This computer's account just read the folders, so its own person opens them. OneDrive may
        # give an owner without her address, and PACHA would invite her to her own folder.
        holders = {contact.person for contact in contacts.by_account.values()} - {member}
        members = self._members_to_share_with(rows, now, holds, among=holders)
        return _Outcome(found, turned_off, self._share(changes, readings, members))

    def _members_to_share_with(
        self,
        rows: MembershipRows,
        now: dt.datetime,
        holds: Completeness,
        *,
        among: Collection[PersonId],
    ) -> Sequence[Member]:
        """Choose whom PACHA may share with: nobody while a coordinator's file may be missing."""
        # A computer's first exchange learns only now who coordinates, after it left the files of
        # every new key waiting. The question therefore comes here, after the records applied.
        coordinators = keys_that_may_end_roles(self._own, now)
        if not holds.every_file_of(coordinators):
            return ()
        waiting = ExchangeStore(self._own).records_awaiting_stamps(ACTS_ON_MEMBERS)
        return members_to_share_with(
            rows,
            now,
            among=among,
            inactive=EndedAccess(self._own.connection).inactive_by_arrival(),
            ending=roles_about_to_end(waiting, coordinators),
        )

    def _read(self, kinds: Mapping[str, FolderKind]) -> list[FolderReading]:
        """Read who can open each folder, up to the first folder on which the storage is silent.

        A folder that the storage refuses or does not find is left out, and the others are read.
        """
        readings: list[FolderReading] = []
        for folder, kind in sorted(kinds.items()):
            try:
                accesses = self._storage.accesses_of(folder)
            except CloudStoreError as error:
                _LOG.warning("the access check could not read folder %s: %s", folder, error)
                if is_silence(error):
                    # One storage holds every folder, and the window waits while PACHA asks it.
                    # A storage that is silent on one folder would be waited for at each of the
                    # others too, so the next exchange reads them (UC-10 V1.2, D-379).
                    break
                continue
            readings.append(FolderReading(folder, kind, tuple(accesses)))
        return readings

    def _withdraw_from_all(
        self,
        changes: "_ChangesUntilSilence",
        readings: Iterable[FolderReading],
        contacts: _Contacts,
    ) -> tuple[list[_Found], list[FolderKind]]:
        """Withdraw what nobody should hold; give the extra accesses and the settings turned off.

        Every folder was read before the first removal. A person who leaves a shared drive loses
        all its folders at once, and the alert still names each folder that she could open.
        """
        found = [
            each for reading in readings for each in _withdraw_from(changes, reading, contacts)
        ]
        # The settings come last, so a silence on one of them holds back no removal.
        turned_off = [reading.kind for reading in readings if changes.lock_sharing(reading.folder)]
        return found, turned_off

    def _share(
        self,
        changes: "_ChangesUntilSilence",
        readings: Sequence[FolderReading],
        members: Sequence[Member],
    ) -> list[RefusedShare]:
        """Share with each member the folders that she lacks; give the shares that were refused."""
        if changes.silent or not members:
            return []
        if changes.asked_to_remove:
            # A former coordinator who left the shared drive lost the folders of her other roles
            # with it, so PACHA reads the folders again and shares those now (UC-36 main-update.2).
            readings = self._read({reading.folder: reading.kind for reading in readings})
        return FolderShares(self._storage).give(readings, members)

    def _forget(self, people: Collection[PersonId]) -> None:
        """Erase the kept account of each person, writing to the file only when there is one."""
        if not people:
            return
        with self._own.transaction() as connection:
            EndedAccess(connection).forget_accounts(people)


def _people_with_no_kept_access(
    rows: MembershipRows, ended_people: Collection[PersonId], found: Iterable[_Found]
) -> set[PersonId]:
    """Name the people whose kept account finds nothing any more, once every folder answered."""
    still_open = {each.named.holder for each in found if not each.removed}
    # A person whose contact came back, since the arrival check refused the act that erased it, has
    # it in her row again and needs no kept account (D-370).
    held_again = {person.id for person in rows.people() if person.contact is not None}
    return {*ended_people, *held_again} - still_open


class _ChangesUntilSilence:
    """Changes who can open the folders in one check, until the storage falls silent.

    The window waits while the check asks, and each question to a silent storage costs its whole
    wait. After the first silence, this class therefore asks nothing more and answers that the
    change was not made, so the next exchange makes it (UC-10 V1.2, D-379).
    """

    def __init__(self, storage: FolderSharing) -> None:
        """Change the folders of one storage.

        Args:
            storage: The storage. It may have fallen silent on a folder already, since the check
                still changes the folders that it read before.
        """
        self._storage = storage
        self._asked_to_remove = False
        self._silent = False

    @property
    def silent(self) -> bool:
        """Whether the storage fell silent on a change, so nobody asks it for more."""
        return self._silent

    @property
    def asked_to_remove(self) -> bool:
        """Whether PACHA asked for a removal, after which another folder may have closed too."""
        return self._asked_to_remove

    def remove(self, folder: str, access: FolderAccess) -> bool:
        """Remove one access, and say whether the storage removed it.

        The account also leaves the shared drive, where only coordinators belong (D-878). The
        check removes no access of a coordinator in force, so no member who belongs there leaves.
        A former coordinator who keeps another role loses the folders of that role with the drive,
        and the check shares them again with her account.

        Args:
            folder: The folder's name.
            access: The access, as the storage reported it.

        Returns:
            True when the access is gone; False when the storage keeps it or is silent.
        """

        def end_both() -> bool:
            left = self._storage.remove_from_drive(folder, access)
            gone = self._storage.remove_access(folder, access)
            return left and gone

        self._asked_to_remove = True
        return self._made(f"remove an access of {folder}", end_both)

    def lock_sharing(self, folder: str) -> bool:
        """Turn «editors can share» off on one folder, and say whether it was on (D-933).

        Args:
            folder: The folder's name.

        Returns:
            True when the setting was on and is now off.
        """
        return self._made(
            f"lock the sharing of {folder}", lambda: self._storage.lock_sharing(folder)
        )

    def _made(self, act: str, change: Callable[[], bool]) -> bool:
        """Ask for one change, unless the storage is silent, and say whether it was made."""
        if self._silent:
            return False
        try:
            return change()
        except CloudStoreError as error:
            # What the check changed before stays in the alert, and this change waits for the next
            # exchange (UC-10 E10.2, D-877).
            _LOG.warning("the access check could not %s: %s", act, error)
            self._silent = is_silence(error)
            return False


def _withdraw_from(
    changes: _ChangesUntilSilence, reading: FolderReading, contacts: _Contacts
) -> list[_Found]:
    """Remove what the rule removes in one folder, and list every extra access found."""
    found: list[_Found] = []
    for access in reading.accesses:
        holder = contacts.person_of(access.account)
        roles = None if holder is None else holder.roles
        ended = holder is not None and holder.access_ended
        verdict = access_verdict(reading.kind, access.audience, roles, access_ended=ended)
        if verdict is AccessVerdict.KEEP:
            continue
        # An account that no contact names may be a coordinator's whose contact this computer could
        # not read yet, or whose address the storage does not give. Removing her access would shut
        # her out. A group or a link is no member, so neither waits for a contact (D-357).
        may_be_a_member = (
            access.audience is Audience.ACCOUNT
            and holder is None
            and (access.account is None or not contacts.complete)
        )
        # No storage removes the owner's access, so it stays in the alert until a coordinator
        # removes it in the storage itself (UC-10 E10.2, D-877).
        removed = (
            verdict is AccessVerdict.REMOVE
            and not access.owner
            and not may_be_a_member
            and changes.remove(reading.folder, access)
        )
        found.append(_Found(named=_named(reading.kind, access, contacts), removed=removed))
    return found


def _hides_an_account(reading: FolderReading) -> bool:
    """Tell whether a folder is open to an account that the storage gave without its address.

    The account may be that of a person whose contact an act erased. The check needs the kept
    account to know her once the storage gives the address, and would otherwise take her for a
    stranger and record the address (D-770). The owner's entry never leaves, so waiting for its
    address would keep every erased contact for good.
    """
    return any(
        access.audience is Audience.ACCOUNT and access.account is None and not access.owner
        for access in reading.accesses
    )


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
                person=who,
                roles=roles if holds_a_folder else None,
                access_ended=not holds_a_folder,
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


def _refusal(share: RefusedShare) -> dict[str, str | None]:
    """Write one refused share for the notice, with no folder when it names the shared drive."""
    folder = None if share.folder is None else share.folder.value
    return {"folder": folder, "person": str(share.person)}


def _described(found: _Found) -> dict[str, object]:
    """Write one extra access for the notice in the record's form, marked removed or not."""
    return {**found.named.model_dump(mode="json"), "removed": found.removed}
