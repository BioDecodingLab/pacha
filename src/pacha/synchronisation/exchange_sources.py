"""The parts that the core composes the exchange from: this computer, its folders and its keys.

The exchange reads who this computer is, which folders it exchanges and which keys it trusts
through the protocols of ``exchange_parts``. This module serves them from the module's own rows
and the secure store. A founding or a sign-up gives this computer its organisation and its key
while the core runs (UC-46, UC-44), so ``FoundedExchange`` reads this computer anew at every run,
and the core composes the exchange once, at its start.
"""

import contextlib
import uuid
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Final, Protocol

from pacha.shared_kernel.bus import RecordBus, WaitingRecord, WaitingRecords
from pacha.shared_kernel.dtos import RecordFileRef, SharedFolder
from pacha.shared_kernel.enumerations import (
    FolderKind,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import ComputerKeyId, OrganisationId, PersonId
from pacha.shared_kernel.record_files import RecordSigner, computer_key_of
from pacha.shared_kernel.services import RecordOutbox, TrustedClock
from pacha.shared_kernel.work import BackgroundWork
from pacha.synchronisation.access_check import AccessAlert, AccessCheck
from pacha.synchronisation.answer_moves import AnswerMover, MovedFields
from pacha.synchronisation.arrival_check import FORMAT_READERS
from pacha.synchronisation.blankings import Blankings, StationTexts
from pacha.synchronisation.bundles import (
    BundledArrivals,
    BundleServices,
    Bundling,
)
from pacha.synchronisation.clock_rule import ClockErrorCheck, ClockReminder
from pacha.synchronisation.coordinator_days import CoordinatorDays
from pacha.synchronisation.domain import COORDINATORS_FOLDER, SHARED_FOLDER, THIRD_FOLDER
from pacha.synchronisation.erased_person_files import ErasedPersonFiles
from pacha.synchronisation.exchange import Exchange
from pacha.synchronisation.exchange_parts import (
    FolderPlan,
    FolderSharing,
    SigningKeys,
    ThisComputer,
)
from pacha.synchronisation.exchange_store import ExchangeStore, OwnWaitingRecords
from pacha.synchronisation.failed_uploads import FailedUploads, OutboxFailureReports
from pacha.synchronisation.file_findings import FileFindings
from pacha.synchronisation.folder_paths import WholeFolder
from pacha.synchronisation.incoming import ActJudgement, Incoming
from pacha.synchronisation.key_trust import ChainHolders, TrustedKeys
from pacha.synchronisation.listings import KeptListings
from pacha.synchronisation.media_upload import MediaUpload, OutboxCardUploads, UploadParts
from pacha.synchronisation.misplaced_copies import CopyRemoval, folder_kinds
from pacha.synchronisation.outgoing import Outgoing
from pacha.synchronisation.person_files import PersonFileReading
from pacha.synchronisation.ports import (
    CloudStore,
    CloudStoreError,
    NotaryPort,
    OrganisationFolderStore,
    ProviderHashes,
    SecretStore,
    SigningKeyMissingError,
    StampChecker,
    StoreChanges,
    TimeCheck,
    TimeSourceError,
)
from pacha.synchronisation.records import FOUNDING_RECORD, RecordMaker
from pacha.synchronisation.restricted_fields import (
    FieldVersionsSource,
    ThirdFolder,
    ThirdFolderMaker,
)
from pacha.synchronisation.room_ports import StoreNotices, StoreRoom
from pacha.synchronisation.room_watch import RoomWatch
from pacha.synchronisation.schedule import carries_media
from pacha.synchronisation.shared_folder_watch import SharedFolderWatch
from pacha.synchronisation.store_silence import StoreSilence
from pacha.synchronisation.waiting_keys import SignUpsToConfirm, WaitingKeyNotices
from pacha.synchronisation.witnesses import NotaryWatch, RoleRows, Witnessing


class FolderList(FolderPlan):
    """The folders that this computer writes and reads, one list for both.

    The running core reads the folders of each role through ``role_folders.RoleFolders``
    (D-354), and this list serves a computer whose folders a caller fixes. A computer that
    belongs to no organisation exchanges no folder.
    """

    def __init__(self, folders: Sequence[SharedFolder]) -> None:
        """Keep the folders.

        Args:
            folders: The folders, each by its name inside «PACHA · name».
        """
        self._folders = tuple(folders)

    def written(self) -> Sequence[SharedFolder]:
        """List the folders whose record files this computer sends.

        Returns:
            The folders.
        """
        return self._folders

    def readable(self) -> Sequence[SharedFolder]:
        """List the folders whose record files this computer receives.

        Returns:
            The folders.
        """
        return self._folders


ORGANISATION_FOLDERS: Final[Mapping[FolderKind, SharedFolder]] = MappingProxyType(
    {
        FolderKind.SHARED_FOLDER: SharedFolder(folder=SHARED_FOLDER, shared_by=""),
        FolderKind.COORDINATORS_FOLDER: SharedFolder(folder=COORDINATORS_FOLDER, shared_by=""),
        FolderKind.THIRD_FOLDER: SharedFolder(folder=THIRD_FOLDER, shared_by=""),
    }
)
"""The organisation's three folders by kind, each by its name in «PACHA · name» (D-354, D-955).

Every computer names a folder alike, whatever path leads it there, so the first line that one
computer signs matches the place where another finds the file (D-581, UC-10 E22).
``NamedFolderStore`` joins this computer's path to a name. A network drive reports nobody who shared
a folder, so ``shared_by`` stays empty. The store holds the third folder only once a field admits
experts and specialists, so a reader of the store asks ``folders_held`` instead."""


def folders_held(own: OwnFile, fields: FieldVersionsSource) -> Mapping[FolderKind, SharedFolder]:
    """Name the organisation's folders that the store holds, as far as this computer knows.

    Founding makes the shared folder and the coordinators' folder (D-779). The third folder joins
    them once an act that admits experts and specialists to a field arrives here and Annotation
    counts it (D-955), so a reader of the store skips it before then. The signer of that act makes
    the folder before the act leaves her computer, which holds the folder from that moment, even
    when a rival then wins over the act.

    Args:
        own: The module's own file, which keeps the acts that admit experts and specialists.
        fields: Which versions of a field Annotation counts.

    Returns:
        The folders by kind, the third folder only once ``ThirdFolder.admitted`` tells of it.
    """
    if ThirdFolder(own.connection, fields).admitted():
        return ORGANISATION_FOLDERS
    return MappingProxyType(
        {k: f for k, f in ORGANISATION_FOLDERS.items() if k is not FolderKind.THIRD_FOLDER}
    )


class KeptFolders(FolderPlan):
    """The folders of the organisation whose folder this computer keeps, asked at every call.

    A founding or a sign-up keeps the folder while the core runs, so the plan asks anew. The plan
    gives the shared folder alone, and a computer of no organisation exchanges none; the
    running core reads the folders of each role through ``role_folders.RoleFolders`` (D-354).
    """

    def __init__(self, kept: OrganisationFolderStore) -> None:
        """Keep where the module's file tells whether this computer founded or joined.

        Args:
            kept: The kept paths of the organisation's folders.
        """
        self._kept = kept

    def written(self) -> Sequence[SharedFolder]:
        """List the folders whose record files this computer sends.

        Returns:
            The shared folder, or none before this computer founded or joined.
        """
        if self._kept.last() is None:
            return ()
        return (ORGANISATION_FOLDERS[FolderKind.SHARED_FOLDER],)

    def readable(self) -> Sequence[SharedFolder]:
        """List the folders whose record files this computer receives.

        Returns:
            The shared folder, or none before this computer founded or joined.
        """
        return self.written()


class ThisComputersKey:
    """This computer's key, read anew from the module's file and the secure store at each call.

    A founding or a sign-up makes the key while the core runs, so the core asks before each act,
    as ``ThisComputersWaiting`` asks before each hand-on. The key comes from ``this_computer``,
    which finds the key of a sign-up at once, before any record of the organisation arrives.
    """

    def __init__(self, own: OwnFile, secrets: SecretStore) -> None:
        """Keep where the key is read.

        Args:
            own: The module's own file, which lists the founding record and the registered keys.
            secrets: The secure store, which holds this computer's private keys (D-885).
        """
        self._own = own
        self._secrets = secrets

    def key(self) -> ComputerKeyId | None:
        """Give this computer's key.

        Returns:
            The key by its full fingerprint, or None before this computer founded or joined.

        Raises:
            SecretStoreError: When the secure store refuses to answer.
        """
        computer = this_computer(self._own, self._secrets)
        return None if computer is None else computer.key


class NoExtraKeys(SigningKeys):
    """No key beyond those that the module's own records make trusted.

    The exchange reads the chain of trust from the module's file (``TrustedKeys``), so the
    running core trusts no key from anywhere else (UC-10 V6, D-954). A test hands the
    exchange a registry of its computers' keys here instead.
    """

    _KNOWN: Final[Mapping[ComputerKeyId, bytes]] = MappingProxyType({})

    def public_key_of(self, key: ComputerKeyId) -> bytes | None:
        """Know no key that the module's records do not name.

        Args:
            key: The computer's key, by its full fingerprint.

        Returns:
            None, for every key.
        """
        return self._KNOWN.get(key)


class OwnKey(SigningKeys):
    """Trusts this computer's own key, then asks the other sources of trusted keys.

    The founder's computer holds the private part of the founder's first key, where trust starts
    (UC-10 V6, D-954). Its public part therefore checks the founder's files on that computer, the
    file that carries the founding record included. That file comes back from the store after its
    records left the outbox, and no arrived record names the key until the file itself counts.
    """

    def __init__(self, signer: RecordSigner, others: SigningKeys) -> None:
        """Keep this computer's signer and the other sources.

        Args:
            signer: The signer of this computer's key, from the secure store (D-885).
            others: The sources that know the keys of other computers.
        """
        self._signer = signer
        self._others = others

    def public_key_of(self, key: ComputerKeyId) -> bytes | None:
        """Give the public key of this computer's key, or ask the other sources.

        Args:
            key: The computer's key, by its full fingerprint.

        Returns:
            The 32 bytes of the public key, or None while no source trusts the key.
        """
        if key == self._signer.key:
            return self._signer.public_key()
        return self._others.public_key_of(key)


class FounderKey(SigningKeys):
    """Trusts the first key of this computer's own founding record, then the other sources.

    On the founder's computer, the founding record waits in the outbox until its file goes up,
    and no arrived record names its first key yet (UC-10 V6, D-954). Once the record arrives,
    ``TrustedKeys`` trusts the first key of the organisation's founding record on every computer.
    The outbox holds only this computer's own records, so no other computer's founding record
    trusts a key here.
    """

    def __init__(self, outbox: RecordOutbox, folders: FolderPlan, others: SigningKeys) -> None:
        """Read this computer's founding record from the outbox.

        Args:
            outbox: The outbox, which holds this computer's records not yet sent.
            folders: The folders whose waiting records the outbox lists.
            others: The sources of every other trusted key.
        """
        self._outbox = outbox
        self._folders = folders
        self._others = others

    def public_key_of(self, key: ComputerKeyId) -> bytes | None:
        """Give the public key of this computer's own founding key, or ask the other sources.

        Args:
            key: The computer's key, by its full fingerprint.

        Returns:
            The 32 bytes of the public key, or None while no source trusts the key.
        """
        for folder in self._folders.written():
            for record in self._outbox.records_for(folder):
                if record.type == FOUNDING_RECORD and record.body.get("computer_key") == key:
                    return bytes.fromhex(str(record.body["computer_public_key"]))
        return self._others.public_key_of(key)


class JoinedFounderKey(SigningKeys):
    """Trusts the founder's key of the founding record that a sign-up joined through.

    Trust starts from the organisation's founding record (D-954), but on a computer that joins,
    that record lies in a file of the founder's key, which would wait for its own content. The
    person confirmed the founding record that her join code matched, or whose folder she opened,
    so its first key checks the founder's files from the first exchange on (UC-44 main.2, D-772).
    """

    def __init__(self, own: OwnFile, others: SigningKeys) -> None:
        """Read the key that the sign-up kept with the organisation's folder.

        Args:
            own: The module's own file.
            others: The sources of every other trusted key.
        """
        self._own = own
        self._others = others

    def public_key_of(self, key: ComputerKeyId) -> bytes | None:
        """Give the public part of the founder's key, or ask the other sources.

        Args:
            key: The computer's key, by its full fingerprint.

        Returns:
            The 32 bytes of the public key, or None while no source trusts the key.
        """
        row = self._own.connection.execute(
            "SELECT founder_key FROM organisation_folder WHERE founder_key IS NOT NULL"
        ).fetchone()
        if row is not None:
            founder_key = bytes.fromhex(row[0])
            if computer_key_of(founder_key) == key:
                return founder_key
        return self._others.public_key_of(key)


def signing_keys(
    own: OwnFile,
    outbox: RecordOutbox,
    folders: FolderPlan,
    signer: RecordSigner,
    others: SigningKeys,
) -> SigningKeys:
    """Compose the sources of the public keys that check each arriving file (UC-10 V6, D-954).

    Beside this computer's own key, only the first key of the organisation's founding record and
    the countersigned keys count. A founding record that another key's file carries trusts no
    key, so a member cannot make a key trusted without a coordinator's countersignature.

    Args:
        own: The module's own file, which holds the chain of trust.
        outbox: The outbox, which holds this computer's records not yet sent.
        folders: The folders whose waiting records the outbox lists.
        signer: The signer of this computer's key, from the secure store (D-885).
        others: The sources of keys that the module's records do not name.

    Returns:
        This computer's own key first, then its own founding record in the outbox, then the
        founder's key that a sign-up kept, then the chain of trust of the module's file, and the
        other sources last.
    """
    chain = TrustedKeys(own, others)
    return OwnKey(signer, FounderKey(outbox, folders, JoinedFounderKey(own, chain)))


def this_computer(own: OwnFile, secrets: SecretStore) -> ThisComputer | None:
    """Name this computer's organisation and key, or None on a computer of no organisation.

    The key is the founder's first key whose private part the secure store holds (D-885), or
    else the newest registered key that it holds. A computer restored from a backup makes a new
    key and forgets its old one, so only the new key signs from then on (UC-10 E12.3, D-601).

    The founding record names the organisation once it is here. A computer that has just joined
    holds no record of the organisation yet, and its first exchange needs this computer to bring
    them, so there the person whose key it is names the organisation (UC-44 main.4, A29).

    Args:
        own: The module's own file.
        secrets: The operating system's secure store.

    Returns:
        This computer, or None before a founding or a sign-up.

    Raises:
        SecretStoreError: When the secure store refuses to answer.
    """
    founded = own.connection.execute(
        "SELECT organisation, computer_key FROM founding_record"
    ).fetchall()
    # The row order is the order in which the registrations were written, so the newest key
    # comes first: after a restore, the new key alone signs (UC-10 E12.3, D-601).
    registered = own.connection.execute(
        'SELECT person."organisation", registration."computer_key"'
        ' FROM "computer_key" AS registration'
        ' LEFT JOIN "person" AS person ON person."id" = registration."person"'
        ' WHERE registration."revoked" = 0 ORDER BY registration.rowid DESC'
    ).fetchall()
    if founded:
        # Each local store holds one organisation (D-776), so the founding record names that of
        # every key, also of a key whose person was deleted and left no row (D-228).
        registered = [(founded[0][0], key) for _, key in registered]
    for organisation, key in (*founded, *registered):
        if organisation is None:
            continue
        try:
            secrets.signer_of(ComputerKeyId(str(key)))
        except SigningKeyMissingError:
            continue
        return ThisComputer(OrganisationId(uuid.UUID(str(organisation))), ComputerKeyId(str(key)))
    return None


class ExchangeRun(Protocol):
    """Runs one exchange, which ``synchronise`` asks for."""

    def run(
        self, member: PersonId, trigger: SynchronisationTrigger, scope: SynchronisationScope
    ) -> None:
        """Run one exchange.

        Args:
            member: The person whose act started the exchange.
            trigger: What started the exchange.
            scope: Whether the exchange carries media too, or the records only.
        """

    def remove_misplaced_copy(
        self, coordinator: PersonId, misplaced_copy: RecordFileRef, found_in: FolderKind
    ) -> None:
        """Remove a misplaced copy from the folder where it lies, and record the removal.

        Args:
            coordinator: The coordinator whose computer removes the copy.
            misplaced_copy: The file that the copy's first line names.
            found_in: The folder that holds the copy.
        """

    def pack_bundles(self, coordinator: PersonId) -> None:
        """Pack each folder's record files of every past week not yet bundled (UC-10 V4).

        Args:
            coordinator: The coordinator in whose name the Bundle records go.
        """

    def packs_for(self, member: PersonId) -> bool:
        """Tell whether this computer packs the past weeks after the exchange that just ran.

        Args:
            member: The person of this computer.
        """


@dataclass(frozen=True, slots=True)
class ExchangeServices:  # pylint: disable=too-many-instance-attributes  # One field per outside service.
    """The services outside PACHA that the exchange uses, which the core's start-up hands over.

    The exchange names a folder by its name in «PACHA · name» and a file by its path from there, so
    ``cloud``, ``hashes``, ``room``, ``sharing`` and ``changes`` take those names. In the running
    core, one ``NamedFolderStore`` serves the five and joins this computer's path to each name.

    Attributes:
        cloud: The cloud store's files, through rclone (D-263).
        folders: The folders that this computer exchanges, each by its name (D-354).
        notary: The notaries that stamp each sent file (D-597).
        stamps: The check of the stamps of each arriving file (D-370).
        extra_keys: The keys that the module's records do not name, which the chain of trust
            asks last; the running core knows none (D-954).
        time: The sources of the time, which every exchange asks again (D-371). The trusted
            clock of the core's ports must be the same object, so that the acts read the
            time that the check kept.
        hashes: The hashes that the storage computes, which check each uploaded medium
            (D-584); None for a core that uploads no media.
        kept: The kept path of the organisation's folder, which tells whether this computer
            founded or joined; None for a core whose exchange works on the record files alone.
        room: The reading of the store's room and items (D-890, D-891); None for a store that
            gives none, whose writes alone tell that it is full.
        clock_error: The check of this computer's clock against the cloud's, which reminds its
            person of a clock that is off and which a coordinator's computer passes before it
            witnesses a file (D-371, D-602); None reminds nobody and witnesses no file.
        sharing: The storage that reports and removes the accesses of each folder (D-595);
            None for a core that runs no access check.
        changes: The storage's whole listings and lists of changes, so each exchange asks only
            for what changed since the last listing (UC-10 main.2). None lists each folder whole
            at every exchange and reads no person file, since only this listing tells which files
            changed.
    """

    cloud: CloudStore
    folders: FolderPlan
    notary: NotaryPort
    stamps: StampChecker
    extra_keys: SigningKeys
    time: TimeCheck
    hashes: ProviderHashes | None = None
    kept: OrganisationFolderStore | None = None
    room: StoreRoom | None = None
    sharing: FolderSharing | None = None
    clock_error: ClockErrorCheck | None = None
    changes: StoreChanges | None = None


@dataclass(frozen=True, slots=True)
class ExchangeParts:  # pylint: disable=too-many-instance-attributes  # One field per part the run shares.
    """The parts of the core that every exchange shares.

    Attributes:
        own: The module's own file.
        outbox: The records that wait to be sent.
        bus: The event bus, which hands the arrived records to the modules (D-1056).
        work: The list of background work (D-1059).
        clock: The trusted clock (D-371).
        secrets: The secure store, which signs each file with this computer's key (D-885).
        services: The services outside PACHA.
        outgoing: The folder where a packed file waits until the store holds it whole (D-590).
        fields: The readers of each field and the versions that Annotation counts, through its
            ``FieldView``, so the third folder and the answer copies follow only an act that
            counts (D-955, D-1057).
        uploads: The parts that the upload of a card's files uses beyond the module's own, or
            None for a core that uploads no media, such as one whose tests exchange records
            alone.
        notices: The Desktop shell's notices about the store and the files that fail the
            arrival check (D-591, UC-10 E13); None lists none.
        stations: The protected stations, whose fine position a coordinator's computer blanks
            (D-998); None blanks no position.
    """

    own: OwnFile
    outbox: RecordOutbox
    bus: RecordBus
    work: BackgroundWork
    clock: TrustedClock
    secrets: SecretStore
    services: ExchangeServices
    outgoing: Path
    fields: MovedFields
    uploads: UploadParts | None = None
    notices: StoreNotices | None = None
    stations: StationTexts | None = None


def clock_reminder(
    services: ExchangeServices, notices: StoreNotices | None
) -> ClockReminder | None:
    """Give the check of the time that reminds this computer's person of a clock that is off.

    Args:
        services: The services outside PACHA, which measure the computer's clock.
        notices: The Desktop shell's notices to this computer's person.

    Returns:
        The reminder, or None for a core that measures no clock or lists no notice.
    """
    if services.clock_error is None or notices is None:
        return None
    return ClockReminder(services.clock_error, notices)


class FoundedExchange(ExchangeRun):
    """Runs the exchange of the organisation that this computer founded or joined."""

    def __init__(self, parts: ExchangeParts) -> None:
        """Keep the parts that every exchange shares.

        Args:
            parts: The parts.
        """
        self._parts = parts

    def run(
        self, member: PersonId, trigger: SynchronisationTrigger, scope: SynchronisationScope
    ) -> None:
        """Run one exchange for this computer's organisation.

        Args:
            member: The person whose act started the exchange.
            trigger: What started the exchange.
            scope: Whether the exchange carries media too, or the records only.

        Raises:
            CloudStoreError: When this computer belongs to no organisation, so it has no cloud
                store to exchange with (UC-10 pre).
        """
        parts = self._parts
        computer = self._this_computer()
        services = parts.services
        reminder = clock_reminder(services, parts.notices)
        if reminder is None:
            # PACHA checks the time at every synchronisation (D-371). An exchange without a fresh
            # time still runs: the stopwatch carries the last check, and the notaries' stamps fix
            # when each file arrives. With a reminder, the exchange itself checks the time.
            with contextlib.suppress(TimeSourceError):
                services.time.check()
        store = ExchangeStore(parts.own)
        keys = signing_keys(
            parts.own,
            parts.outbox,
            services.folders,
            parts.secrets.signer_of(computer.key),
            services.extra_keys,
        )
        # The send, the author's stamps and the witness share one watch of the notaries, so the
        # witness learns from their answers whether a notary answers (D-908).
        notary = NotaryWatch(services.notary)
        # The two halves share one listing, so the files of this computer's key and the new
        # files come from the same changes since the last listing (UC-10 main.2).
        listing = None if services.changes is None else KeptListings(parts.own, services.changes)
        outgoing = Outgoing(
            computer=computer,
            outbox=parts.outbox,
            store=store,
            folders=services.folders,
            signers=parts.secrets,
            cloud=services.cloud,
            notary=notary,
            clock=parts.clock,
            outgoing=parts.outgoing,
        )
        blankings = self._blankings(computer)
        incoming = Incoming(
            store=store,
            cloud=services.cloud,
            folders=services.folders,
            keys=keys,
            readers=FORMAT_READERS,
            stamps=services.stamps,
            clock=parts.clock,
            organisation=computer.organisation,
            judgement=ActJudgement.of_membership(parts.own),
            coordinators=RoleRows(parts.own.connection),
            bundles=BundledArrivals(parts.own, services.cloud, parts.clock),
            listing=listing,
            blankings=blankings,
        )
        Exchange(
            computer=computer,
            store=store,
            outgoing=outgoing,
            incoming=incoming,
            outbox=parts.outbox,
            cloud=services.cloud,
            folders=services.folders,
            signers=parts.secrets,
            readers=FORMAT_READERS,
            bus=parts.bus,
            work=parts.work,
            clock=parts.clock,
            silence=StoreSilence(parts.own, computer.key),
            room=RoomWatch(
                parts.own,
                room=services.room,
                clock=parts.clock,
                notices=parts.notices,
            ),
            findings=None
            if parts.notices is None
            else FileFindings(parts.own, clock=parts.clock, notices=parts.notices),
            new_keys=None
            if parts.notices is None
            else WaitingKeyNotices(parts.own, clock=parts.clock, notices=parts.notices),
            copies=self._copy_removal(computer),
            bundles=self._bundling(computer),
            access=self._access_check(computer),
            witnessing=None
            if services.clock_error is None
            else Witnessing(
                computer=computer,
                store=store,
                outbox=parts.outbox,
                folders=services.folders,
                notary=notary,
                clock=parts.clock,
                roles=RoleRows(parts.own.connection),
                clock_error=services.clock_error,
                holders=ChainHolders(parts.own),
                notices=parts.notices,
            ),
            third=self._third_folder(),
            listing=listing,
            mover=self._mover(computer),
            blankings=blankings,
            reminder=reminder,
            shared=SharedFolderWatch(
                parts.own, cloud=services.cloud, folders=services.folders, clock=parts.clock
            ),
            days=CoordinatorDays(
                own=parts.own,
                folders=services.folders,
                outbox=parts.outbox,
                bus=parts.bus,
                maker=RecordMaker(parts.clock, computer.key),
                clock=parts.clock,
                notices=parts.notices,
            ),
            erased=self._erased_person_files(),
            people=self._person_file_reading(),
            sign_ups=SignUpsToConfirm(parts.own, parts.outbox, parts.clock, services.stamps),
        ).run(member, trigger, scope)
        if carries_media(scope, store.last_outcome(computer.key)):
            self._upload_media(member, computer)

    def remove_misplaced_copy(
        self, coordinator: PersonId, misplaced_copy: RecordFileRef, found_in: FolderKind
    ) -> None:
        """Remove a misplaced copy from the folder where it lies, and record the removal.

        Args:
            coordinator: The coordinator whose computer removes the copy.
            misplaced_copy: The file that the copy's first line names.
            found_in: The folder that holds the copy.

        Raises:
            CloudStoreError: When this computer belongs to no organisation, or when the cloud
                store did not remove the copy.
        """
        self._copy_removal(self._this_computer()).remove(coordinator, misplaced_copy, found_in)

    def pack_bundles(self, coordinator: PersonId) -> None:
        """Pack each folder's record files of every past week not yet bundled (UC-10 V4).

        Args:
            coordinator: The coordinator in whose name the Bundle records go.

        Raises:
            CloudStoreError: When this computer belongs to no organisation, or when the cloud
                store did not answer or refused a write.
        """
        self._bundling(self._this_computer()).pack(coordinator)

    def packs_for(self, member: PersonId) -> bool:
        """Tell whether this computer packs the past weeks after the exchange that just ran.

        The rule lives in ``Bundling.packs_now``, which the tests' exchange asks too.

        Args:
            member: The person of this computer.

        Returns:
            What ``Bundling.packs_now`` says; False on a computer of no organisation.
        """
        computer = this_computer(self._parts.own, self._parts.secrets)
        return computer is not None and self._bundling(computer).packs_now(member)

    def _bundling(self, computer: ThisComputer) -> Bundling:
        """Give the weekly bundles over the folders that this computer reads (D-596)."""
        parts = self._parts
        return Bundling(
            BundleServices(
                own=parts.own,
                cloud=parts.services.cloud,
                hashes=parts.services.hashes,
                folders=parts.services.folders,
                outbox=parts.outbox,
                bus=parts.bus,
                maker=RecordMaker(parts.clock, computer.key),
                clock=parts.clock,
                failures=self._failed_uploads(computer),
                notices=parts.notices,
            )
        )

    def _failed_uploads(self, computer: ThisComputer) -> FailedUploads:
        """Give the counts of failed checks, which the media and the bundles share (E29)."""
        parts = self._parts
        maker = RecordMaker(parts.clock, computer.key)
        return FailedUploads(parts.own, OutboxFailureReports(maker, parts.outbox, parts.bus))

    def _this_computer(self) -> ThisComputer:
        """Give this computer's key in its organisation, which every act on the store needs.

        Raises:
            CloudStoreError: When this computer belongs to no organisation, so it has no cloud
                store (UC-10 pre).
        """
        computer = this_computer(self._parts.own, self._parts.secrets)
        if computer is None:
            message = "this computer belongs to no organisation, so it has no cloud store"
            raise CloudStoreError(message)
        return computer

    def _copy_removal(self, computer: ThisComputer) -> CopyRemoval:
        """Give the removal of misplaced copies over the organisation's folders (D-970).

        A computer that keeps no folder names no folder kind, so it removes no copy.
        """
        parts = self._parts
        return CopyRemoval(
            own=parts.own,
            cloud=parts.services.cloud,
            kinds=folder_kinds(self._folder_names()),
            outbox=parts.outbox,
            bus=parts.bus,
            maker=RecordMaker(parts.clock, computer.key),
            clock=parts.clock,
        )

    def _keeps_a_folder(self) -> bool:
        """Tell whether this computer keeps the paths of an organisation's folders.

        A name leads to a file only through that path (``NamedFolderStore``), so a part that works
        on the folders runs only after a founding or a sign-up kept it.
        """
        kept = self._parts.services.kept
        return kept is not None and kept.last() is not None

    def _folder_names(self) -> Mapping[FolderKind, str]:
        """Give each folder's name by its kind, or none on a computer that keeps no folder."""
        if not self._keeps_a_folder():
            return {}
        return {kind: folder.folder for kind, folder in ORGANISATION_FOLDERS.items()}

    def _erased_person_files(self) -> ErasedPersonFiles:
        """Give the removal of erased person files, which removes none where no folder is kept."""
        parts = self._parts
        return ErasedPersonFiles(parts.own, parts.services.cloud, self._folder_names(), parts.clock)

    def _person_file_reading(self) -> PersonFileReading | None:
        """Give the reading of the person files, or None over a store that lists no changes."""
        parts = self._parts
        services = parts.services
        if services.changes is None:
            return None
        return PersonFileReading(parts.own, services.cloud, services.changes, services.folders)

    def _third_folder(self) -> ThirdFolderMaker | None:
        """Give the making of the third folder, or None on a computer that cannot make it.

        The maker reads which acts Annotation counts, so this computer makes the folder only when
        it signed the first counted act that admits experts and specialists (UC-43 V5.2, D-955).
        The folder lies in «PACHA · name», so a computer that reaches only lone folders makes
        none, and its exchange goes on.
        """
        parts = self._parts
        kept = parts.services.kept
        if kept is None or not isinstance(kept.last(), WholeFolder):
            return None
        return ThirdFolderMaker(parts.own, parts.fields, parts.services.cloud, parts.outbox)

    def _mover(self, computer: ThisComputer) -> AnswerMover | None:
        """Give the copies of moved answers, or None on a computer that keeps no folder."""
        if not self._keeps_a_folder():
            return None
        parts = self._parts
        return AnswerMover(
            own=parts.own,
            fields=parts.fields,
            folders=ORGANISATION_FOLDERS,
            held=lambda: folders_held(parts.own, parts.fields),
            outbox=parts.outbox,
            maker=RecordMaker(parts.clock, computer.key),
        )

    def _blankings(self, computer: ThisComputer) -> Blankings:
        """Give the acts that take a record's body, over the organisation's folders (D-953).

        A computer that keeps no folder names no folder kind, so it blanks no answer.
        """
        parts = self._parts
        return Blankings(
            own=parts.own,
            roles=RoleRows(parts.own.connection),
            clock=parts.clock,
            maker=RecordMaker(parts.clock, computer.key),
            outbox=parts.outbox,
            bus=parts.bus,
            kinds=folder_kinds(self._folder_names()),
            fields=parts.fields,
            stations=parts.stations,
        )

    def _access_check(self, computer: ThisComputer) -> AccessCheck | None:
        """Give the access check over the organisation's folders, when the core can run it.

        The check needs the storage, the kept folder and the shell's notices, so a core that
        lacks one of them checks no access (UC-10 E10). The check reads the folders that
        ``folders_held`` names, so it skips the third folder until a field admits experts and
        specialists.
        """
        parts = self._parts
        services = parts.services
        if services.sharing is None or parts.notices is None or not self._keeps_a_folder():
            return None
        return AccessCheck(
            parts.own,
            storage=services.sharing,
            kinds=folder_kinds(
                {k: f.folder for k, f in folders_held(parts.own, parts.fields).items()}
            ),
            clock=parts.clock,
            alert=AccessAlert(
                notices=parts.notices,
                maker=RecordMaker(parts.clock, computer.key),
                outbox=parts.outbox,
            ),
            waiting=OwnWaitingRecords(
                ExchangeStore(parts.own), parts.outbox, services.folders.written()
            ),
        )

    def _upload_media(self, member: PersonId, computer: ThisComputer) -> None:
        """Start the upload of each card whose import finished, after the records went up.

        The records of an import travel first, so another computer learns the card before its
        files arrive (D-574). The files go up on a thread of their own, so this exchange ends
        at once and the next one runs while they go up (D-575, D-1059). The record that a
        card's media are all up waits in the outbox for the next exchange (UC-10 V3.2).
        """
        parts = self._parts
        services = parts.services
        if parts.uploads is None or services.hashes is None or not self._keeps_a_folder():
            return
        MediaUpload(
            parts=parts.uploads,
            cloud=services.cloud,
            hashes=services.hashes,
            folders=self._folder_names(),
            own=parts.own,
            work=parts.work,
            clock=parts.clock,
            records=OutboxCardUploads(
                RecordMaker(parts.clock, computer.key), parts.outbox, parts.bus
            ),
            failures=self._failed_uploads(computer),
        ).upload_waiting(member)


class ThisComputersWaiting(WaitingRecords):
    """This computer's records that have not arrived, with its folders read anew at every call.

    A founding or a role opens folders while the core runs, so the bus asks the plan each time.
    On a coordinator's computer, the sign-ups that she can confirm follow them (UC-44 E2.4).
    """

    def __init__(
        self,
        own: OwnFile,
        outbox: RecordOutbox,
        folders: FolderPlan,
        sign_ups: SignUpsToConfirm | None = None,
    ) -> None:
        """Keep where the waiting records lie.

        Args:
            own: The module's own file.
            outbox: The outbox, which holds the records not yet sent.
            folders: The folders that this computer writes.
            sign_ups: The sign-ups that a coordinator can confirm; None for a reader that asks
                only for what this computer made.
        """
        self._own = own
        self._outbox = outbox
        self._folders = folders
        self._sign_ups = sign_ups

    def waiting(self) -> Iterator[WaitingRecord]:
        """List the waiting records, in the order this computer made them, then the sign-ups.

        Yields:
            The records in the outbox and in this computer's files that wait for their stamps,
            each with the fingerprint of its stored line. The ``Person`` record of each sign-up
            that a coordinator can confirm follows.
        """
        yield from self._in_the_folders().waiting()
        # The bus applies each record before it asks for the next. After a replay has cleared the
        # rows, the sign-ups therefore read the roles and the removals that still wait above.
        if self._sign_ups is not None:
            yield from self._sign_ups.records()

    def completes_history(self) -> bool:
        """Tell whether the waiting list and the history together hold every record."""
        return self._in_the_folders().completes_history()

    def _in_the_folders(self) -> OwnWaitingRecords:
        store = ExchangeStore(self._own)
        return OwnWaitingRecords(store, self._outbox, self._folders.written())
