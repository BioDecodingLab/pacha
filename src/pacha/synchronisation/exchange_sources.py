"""The parts that the core composes the exchange from: this computer, its folders and its keys.

The exchange reads who this computer is, which folders it exchanges and which keys it trusts
through the protocols of ``exchange_parts``. This module serves them from the module's own rows
and the secure store. A founding makes the organisation and its first key while the core runs
(UC-46), so ``FoundedExchange`` reads this computer anew at every run, and the core composes the
exchange once, at its start.
"""

import contextlib
import json
import uuid
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Final, Protocol

from pacha.shared_kernel.bus import RecordBus, WaitingRecord, WaitingRecords
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import (
    FolderKind,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import ComputerKeyId, OrganisationId, PersonId
from pacha.shared_kernel.record_files import RecordSigner
from pacha.shared_kernel.records import Verdict
from pacha.shared_kernel.services import RecordOutbox, TrustedClock
from pacha.shared_kernel.work import BackgroundWork
from pacha.synchronisation.arrival_check import rust_file_check
from pacha.synchronisation.domain import COORDINATORS_FOLDER, SHARED_FOLDER
from pacha.synchronisation.exchange import Exchange
from pacha.synchronisation.exchange_parts import FolderPlan, SigningKeys, ThisComputer
from pacha.synchronisation.exchange_store import (
    ExchangeOutcome,
    ExchangeStore,
    OwnWaitingRecords,
)
from pacha.synchronisation.incoming import Incoming
from pacha.synchronisation.media_upload import MediaUpload, UploadParts
from pacha.synchronisation.outgoing import Outgoing
from pacha.synchronisation.ports import (
    CloudStore,
    CloudStoreError,
    NotaryPort,
    OrganisationFolderStore,
    ProviderHashes,
    SecretStore,
    SigningKeyMissingError,
    StampChecker,
    TimeCheck,
    TimeSourceError,
)
from pacha.synchronisation.records import FOUNDING_RECORD

_NO_KEY: Final = ComputerKeyId("")


class FolderList(FolderPlan):
    """The folders that this computer writes and reads, one list for both.

    Until task S2-LIST reads the folders of each role, a computer exchanges the shared folder
    alone (D-354). A computer that belongs to no organisation exchanges no folder.
    """

    def __init__(self, folders: Sequence[SharedFolder]) -> None:
        """Keep the folders.

        Args:
            folders: The folders, each by the text that the storage gives it.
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


def folders_in(root: str) -> Mapping[FolderKind, SharedFolder]:
    """Name the organisation's two folders inside its folder «PACHA · name» (D-354, D-779).

    A network drive reports nobody who shared a folder, as ``folder_in_place`` reads it, and only
    the folder's text tells two folders apart.

    Args:
        root: The path of «PACHA · name» from the store's root.

    Returns:
        The shared folder and the coordinators' folder, by kind.
    """
    return MappingProxyType(
        {
            FolderKind.SHARED_FOLDER: SharedFolder(folder=f"{root}/{SHARED_FOLDER}", shared_by=""),
            FolderKind.COORDINATORS_FOLDER: SharedFolder(
                folder=f"{root}/{COORDINATORS_FOLDER}", shared_by=""
            ),
        }
    )


class KeptFolders(FolderPlan):
    """The folders of the organisation whose folder this computer keeps, read at every call.

    A founding keeps the folder while the core runs, so the plan reads it anew. Until task
    S2-LIST reads the folders of each role, a computer exchanges the shared folder alone (D-354),
    and a computer of no organisation exchanges none.
    """

    def __init__(self, kept: OrganisationFolderStore) -> None:
        """Read the folders from where the module's file keeps the organisation's folder.

        Args:
            kept: The kept path of «PACHA · name».
        """
        self._kept = kept

    def written(self) -> Sequence[SharedFolder]:
        """List the folders whose record files this computer sends.

        Returns:
            The shared folder, or none before this computer founded or joined.
        """
        root = self._kept.last()
        return () if root is None else (folders_in(root)[FolderKind.SHARED_FOLDER],)

    def readable(self) -> Sequence[SharedFolder]:
        """List the folders whose record files this computer receives.

        Returns:
            The shared folder, or none before this computer founded or joined.
        """
        return self.written()


class ThisComputersKey:
    """This computer's key, read anew from the module's file and the secure store at each call.

    A founding makes the key while the core runs, so the core asks before each act, as
    ``ThisComputersWaiting`` asks before each hand-on. The key comes from ``this_computer``,
    which reads the founding records alone, so the key that a sign-up makes counts only once the
    tasks that join a computer teach ``this_computer`` to find it.
    """

    def __init__(self, own: OwnFile, secrets: SecretStore) -> None:
        """Keep where the key is read.

        Args:
            own: The module's own file, which lists the founding records.
            secrets: The secure store, which holds this computer's private keys (D-885).
        """
        self._own = own
        self._secrets = secrets

    def key(self) -> ComputerKeyId | None:
        """Give this computer's key.

        Returns:
            The key by its full fingerprint, or None before this computer founded.

        Raises:
            SecretStoreError: When the secure store refuses to answer.
        """
        computer = this_computer(self._own, self._secrets)
        return None if computer is None else computer.key


class NoCountersignedKeys(SigningKeys):
    """The keys that a coordinator's computer countersigned, of which none is read yet.

    Task S4 reads the countersigned registrations (UC-10 V6, D-954). Until then a file of any key
    but the founder's first one waits for its key, unapplied.
    """

    _KNOWN: Final[Mapping[ComputerKeyId, bytes]] = MappingProxyType({})

    def public_key_of(self, key: ComputerKeyId) -> bytes | None:
        """Know no countersigned key.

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
    """Trusts the founder's first key, which the founding record carries, then the countersigned.

    The founding record holds the first key's public part beside its fingerprint, so a computer
    checks the founder's files with no countersignature (UC-10 V6, D-954). The founding record is
    a counted arrived record, or a record of this computer's own that waits in the outbox.
    """

    def __init__(
        self,
        own: OwnFile,
        outbox: RecordOutbox,
        folders: FolderPlan,
        countersigned: SigningKeys,
    ) -> None:
        """Read the founding records from the module's file and the outbox.

        Args:
            own: The module's own file.
            outbox: The outbox, which holds this computer's records not yet sent.
            folders: The folders whose waiting records the outbox lists.
            countersigned: The keys that a coordinator's computer countersigned.
        """
        self._own = own
        self._outbox = outbox
        self._folders = folders
        self._countersigned = countersigned

    def public_key_of(self, key: ComputerKeyId) -> bytes | None:
        """Give the public key of the founder's first key, or of a countersigned key.

        Args:
            key: The computer's key, by its full fingerprint.

        Returns:
            The 32 bytes of the public key, or None while no record makes the key trusted.
        """
        for body in self._founding_bodies():
            if body.get("computer_key") == key:
                return bytes.fromhex(str(body["computer_public_key"]))
        return self._countersigned.public_key_of(key)

    def _founding_bodies(self) -> Iterator[Mapping[str, object]]:
        rows = self._own.connection.execute(
            "SELECT body FROM record WHERE type = ? AND verdict = ?",
            (FOUNDING_RECORD, to_column(Verdict.COUNTS)),
        ).fetchall()
        for (body,) in rows:
            yield json.loads(str(body))
        for folder in self._folders.written():
            for record in self._outbox.records_for(folder):
                if record.type == FOUNDING_RECORD:
                    yield record.body


def this_computer(own: OwnFile, secrets: SecretStore) -> ThisComputer | None:
    """Name this computer's organisation and key, or None on a computer of no organisation.

    The key is the founder's first key whose private part the secure store holds (D-885). The
    tasks that join a computer to an organisation add the key of a joining computer.

    Args:
        own: The module's own file.
        secrets: The operating system's secure store.

    Returns:
        This computer, or None before a founding.

    Raises:
        SecretStoreError: When the secure store refuses to answer.
    """
    rows = own.connection.execute("SELECT organisation, computer_key FROM founding_record")
    for organisation, key in rows.fetchall():
        try:
            secrets.signer_of(ComputerKeyId(str(key)))
        except SigningKeyMissingError:
            continue
        return ThisComputer(OrganisationId(uuid.UUID(str(organisation))), ComputerKeyId(str(key)))
    return None


def carries_media(scope: SynchronisationScope, outcome: ExchangeOutcome | None) -> bool:
    """Tell whether an exchange goes on to upload the card files that wait.

    A person who asks for the records alone leaves the media for later (UC-10 V3). An exchange
    that did not reach the store uploads nothing, so an offline clock exchange lists no failed
    upload every five minutes (D-583).

    Args:
        scope: Whether the exchange carries media too, or the records only.
        outcome: How the exchange's records went, or None when it logged nothing.

    Returns:
        True for an exchange of records and media whose records went up and came down.
    """
    return scope is SynchronisationScope.RECORDS_AND_MEDIA and outcome is ExchangeOutcome.COMPLETED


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


@dataclass(frozen=True, slots=True)
class ExchangeServices:  # pylint: disable=too-many-instance-attributes  # One field per outside service.
    """The services outside PACHA that the exchange uses, which the core's start-up hands over.

    Attributes:
        cloud: The cloud store's files, through rclone (D-263).
        folders: The folders that this computer exchanges (D-354).
        notary: The notaries that stamp each sent file (D-597).
        stamps: The check of the stamps of each arriving file (D-370).
        countersigned: The keys that a coordinator's computer countersigned (D-954).
        time: The sources of the time, which every exchange asks again (D-371). The trusted
            clock of the core's ports must be the same object, so that the acts read the
            time that the check kept.
        hashes: The hashes that the storage computes, which check each uploaded medium
            (D-584); None for a core that uploads no media.
        kept: The kept path of the organisation's folder, where the media go; None for a core
            that uploads no media.
    """

    cloud: CloudStore
    folders: FolderPlan
    notary: NotaryPort
    stamps: StampChecker
    countersigned: SigningKeys
    time: TimeCheck
    hashes: ProviderHashes | None = None
    kept: OrganisationFolderStore | None = None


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
        uploads: The parts that the upload of a card's files uses beyond the module's own, or
            None for a core that uploads no media, such as one whose tests exchange records
            alone.
    """

    own: OwnFile
    outbox: RecordOutbox
    bus: RecordBus
    work: BackgroundWork
    clock: TrustedClock
    secrets: SecretStore
    services: ExchangeServices
    outgoing: Path
    uploads: UploadParts | None = None


class FoundedExchange(ExchangeRun):
    """Runs the exchange of the organisation that this computer founded."""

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
        computer = this_computer(parts.own, parts.secrets)
        if computer is None:
            message = "this computer belongs to no organisation, so it has no cloud store"
            raise CloudStoreError(message)
        services = parts.services
        # PACHA checks the time at every synchronisation (D-371). An exchange without a fresh
        # time still runs: the stopwatch carries the last check, and the notaries' stamps fix
        # when each file arrives.
        with contextlib.suppress(TimeSourceError):
            services.time.check()
        store = ExchangeStore(parts.own)
        keys = OwnKey(
            parts.secrets.signer_of(computer.key),
            FounderKey(parts.own, parts.outbox, services.folders, services.countersigned),
        )
        outgoing = Outgoing(
            computer=computer,
            outbox=parts.outbox,
            store=store,
            folders=services.folders,
            signers=parts.secrets,
            cloud=services.cloud,
            notary=services.notary,
            clock=parts.clock,
            outgoing=parts.outgoing,
        )
        incoming = Incoming(
            store=store,
            cloud=services.cloud,
            folders=services.folders,
            keys=keys,
            check=rust_file_check,
            stamps=services.stamps,
            clock=parts.clock,
        )
        Exchange(
            computer=computer,
            store=store,
            outgoing=outgoing,
            incoming=incoming,
            outbox=parts.outbox,
            cloud=services.cloud,
            folders=services.folders,
            bus=parts.bus,
            work=parts.work,
            clock=parts.clock,
        ).run(member, trigger, scope)
        if carries_media(scope, store.last_outcome(computer.key)):
            self._upload_media(member)

    def _upload_media(self, member: PersonId) -> None:
        """Start the upload of each card whose import finished, after the records went up.

        The records of an import travel first, so another computer learns the card before its
        files arrive (D-574). The files go up on a thread of their own, so this exchange ends
        at once and the next one runs while they go up (D-575, D-1059).
        """
        parts = self._parts
        services = parts.services
        root = None if services.kept is None else services.kept.last()
        if parts.uploads is None or services.hashes is None or root is None:
            return
        MediaUpload(
            parts=parts.uploads,
            cloud=services.cloud,
            hashes=services.hashes,
            folders={kind: folder.folder for kind, folder in folders_in(root).items()},
            own=parts.own,
            work=parts.work,
            clock=parts.clock,
        ).upload_waiting(member)


class ThisComputersWaiting(WaitingRecords):
    """This computer's records that have not arrived, with its key read anew at every call.

    The founding makes the key while the core runs, so the bus asks the module's file each time.
    """

    def __init__(
        self, own: OwnFile, outbox: RecordOutbox, folders: FolderPlan, secrets: SecretStore
    ) -> None:
        """Keep where the waiting records lie.

        Args:
            own: The module's own file.
            outbox: The outbox, which holds the records not yet sent.
            folders: The folders that this computer writes.
            secrets: The secure store, which tells this computer's key.
        """
        self._own = own
        self._outbox = outbox
        self._folders = folders
        self._secrets = secrets

    def waiting(self) -> list[WaitingRecord]:
        """List the waiting records, in the order this computer made them.

        Returns:
            The records in the outbox and in this computer's files that wait for their stamps,
            each with the fingerprint of its stored line.
        """
        computer = this_computer(self._own, self._secrets)
        key = _NO_KEY if computer is None else computer.key
        store = ExchangeStore(self._own)
        return list(OwnWaitingRecords(store, self._outbox, self._folders.written(), key).waiting())
