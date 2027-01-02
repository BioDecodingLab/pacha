"""The operations of Synchronisation and membership, one method of Synchronisation each.

Each operation keeps the catalog's name and signature, and its docstring states its design contract:
the preconditions, the postconditions and the exceptions, each with the use-case steps and decisions
behind it. A body raises NotImplementedError until the task that builds the operation fills it
(D-1114).
"""

# pylint: disable=duplicate-code  # Every skeleton has the same body until its task fills it.
# pylint: disable=too-many-lines  # The generator writes every item of the design here.

import contextlib
import datetime as dt
import sqlite3
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Self

from pacha.shared_kernel import dtos
from pacha.shared_kernel.bus import RecordBus, WaitingRecords
from pacha.shared_kernel.dtos import (
    AccessReach,
    AnonymisationWarning,
    AudienceOption,
    ClientCheck,
    ClientGuideStep,
    ClientInForce,
    ConnectedDevice,
    ConnectionState,
    DriveCredentials,
    ExchangeReport,
    ExchangeStatus,
    FirstSynchronisationPlan,
    FolderCheck,
    FoundingDetails,
    FoundingSummary,
    LateActsSummary,
    OrganisationFound,
    OutboxSummary,
    PeopleListing,
    PersonChanges,
    PersonData,
    PersonDetail,
    PersonInvitation,
    PersonListItem,
    PlaceAdvice,
    RecordFileRef,
    RoleHeld,
    RolePermissions,
    SecurityActRecord,
    SharedFolder,
    SignedInPerson,
    SignUpPrefill,
    SignUpRequest,
    SignUpResult,
    StorageAccess,
    StorageClient,
    StorageFacts,
    StoragePlace,
    SynchronisationState,
)
from pacha.shared_kernel.dtos import LateAct as LateActItem
from pacha.shared_kernel.enumerations import (
    AccountKind,
    ClientAudience,
    DestructiveEffect,
    DiskLockAdvice,
    FolderKind,
    FolderState,
    InterfaceLanguage,
    KeyState,
    LateActsChoice,
    PersonStatus,
    PlaceKind,
    Role,
    SecurityAct,
    StorageKind,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.enumerations import ExchangeOutcome as ShownOutcome
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import (
    ComputerId,
    ComputerKeyId,
    OrganisationId,
    PersonId,
    RecordId,
    StorageAccountId,
    StoragePlaceId,
)
from pacha.shared_kernel.record_files import RecordSigner
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.role_grants import role_grant_at
from pacha.shared_kernel.seen_versions import SeenVersions
from pacha.shared_kernel.services import RecordOutbox, TrustedClock
from pacha.synchronisation import domain, errors, guide
from pacha.synchronisation.activity import PersonActivity
from pacha.synchronisation.assignments import AssignmentsOfAPerson
from pacha.synchronisation.changed_fields import FieldsOfAnExchange
from pacha.synchronisation.client_rows import ClientRows
from pacha.synchronisation.commitments import CommitmentRows, ConfidentialityCommitment
from pacha.synchronisation.domain import (
    BundleHash,
    ComputerKey,
    DriveFolder,
    ExchangeLog,
    FoundingRecord,
    JoinCode,
    JoinCodeContent,
    KeyRevocation,
    LocalLogin,
    LocalSettings,
    Organisation,
    Person,
    PersonFacts,
    PersonFile,
    RecordVersion,
    SpareKey,
    Week,
    folder_name_of,
    read_join_code,
)
from pacha.synchronisation.errors import ComputerLoginInUse, KeyFilesNotRemembered
from pacha.synchronisation.exchange_reports import (
    ExchangeReads,
    LoggedExchange,
    offline_for,
    reminder_due,
    shown_outcome,
)
from pacha.synchronisation.exchange_sources import ExchangeRun
from pacha.synchronisation.exchange_store import ExchangeOutcome, ExchangeStore
from pacha.synchronisation.joining import FoldersToJoin, JoinableFolder
from pacha.synchronisation.key_trust import (
    founder_key,
    refused,
    spare_keys,
    vouched_key,
    waiting_registrations,
)
from pacha.synchronisation.late_acts import UncountedAnswersSource, folders_of, late_acts_in
from pacha.synchronisation.ports import (
    CloudStoreError,
    DiskLockPort,
    ListingOccasion,
    PersonFileMatch,
    PersonFiles,
    SecretStore,
    SecretStoreError,
    SharedFolderReading,
    SigningKeyMissingError,
    StorageProviderPort,
)
from pacha.synchronisation.records import (
    COMPUTER_KEY_REVOCATION,
    LATE_ACTS_DECISION,
    PERSON,
    PERSON_REMOVAL,
    ROLE_GRANT,
    LateActsDecisionBody,
    RecordMaker,
)
from pacha.synchronisation.role_use_cases import role_permissions
from pacha.synchronisation.store import ArrivedAct, MembershipRows


@dataclass(frozen=True, slots=True)
# pylint: disable-next=too-many-instance-attributes  # One field for each outside service of the module.
class Collaborators:
    """The services that the operations of Synchronisation and membership use.

    The core's start-up builds each one from ``ADAPTERS`` and hands them over together, and a
    test plugs a fake in behind each protocol (C12 of D-1066).

    Attributes:
        storage: The storage provider, which holds the folders and the person files.
        secrets: The operating system's secure store, which holds the computer keys, the client's
            secret and the account of this login.
        clock: The trusted clock, which times every record (D-371).
        settings: The settings of this computer.
        outbox: The records that wait to be sent, which Synchronisation and membership owns.
        bus: The event bus, which hands each new record to the modules that react to it (D-1056).
        assignments: Annotation's view of the assignments a person holds open (D-1038).
        disk_lock: Tells whether this computer's disk is locked (D-959).
        exchange: The exchange with the cloud store, which ``synchronise`` runs (D-583).
        activity: The views of other modules that count a person's work and find the backups
            that hold her person files (D-1038).
        waiting: This computer's records that have not arrived yet, in the outbox or in a sent
            file that waits for its stamps (D-1091).
        annotation: The answers that Annotation keeps as not counted, from its view (D-1038).
        people_read: The version of each person that each coordinator last saw, so that a change
            over another coordinator's is refused (UC-36 E8).
        fields: Annotation's view of the fields whose state an exchange changed (D-1038).
    """

    storage: StorageProviderPort
    secrets: SecretStore
    clock: TrustedClock
    settings: LocalSettings
    outbox: RecordOutbox
    bus: RecordBus
    assignments: AssignmentsOfAPerson
    disk_lock: DiskLockPort
    exchange: ExchangeRun
    activity: PersonActivity
    waiting: WaitingRecords
    annotation: UncountedAnswersSource
    people_read: SeenVersions[PersonId, RecordVersion]
    fields: FieldsOfAnExchange


# The kind of act that each type of record makes when it changes a person's access (UC-36 E12.2):
# a RoleGrant record that removes a grant, a Person record that sets her inactive and the
# revocation of one of her keys.
_SECURITY_ACTS: Final = MappingProxyType(
    {
        ROLE_GRANT: SecurityAct.ROLE_REMOVED,
        PERSON: SecurityAct.PERSON_SET_INACTIVE,
        COMPUTER_KEY_REVOCATION: SecurityAct.COMPUTER_KEY_REVOKED,
    }
)


@dataclass(frozen=True, slots=True)
class _WaitingHere:
    """This computer's records that have not arrived yet, by identifier, for the people queries.

    An act made here changes this computer's rows at once, while its record arrives only after
    an exchange (D-1091). The queries read the record's envelope here in the meantime, so they
    show the act and its author before its arrival.

    Attributes:
        records: The records, in the order this computer made them.
    """

    records: Mapping[RecordId, Record]

    @classmethod
    def of(cls, waiting: WaitingRecords) -> Self:
        """Read this computer's waiting records once, for one query.

        Args:
            waiting: Where this computer keeps them.

        Returns:
            The records by identifier.
        """
        found = {item.record.identifier: item.record for item in waiting.waiting()}
        return cls(MappingProxyType(found))

    def revocation_of(self, computer_key: ComputerKeyId) -> Record | None:
        """Give the first waiting revocation of a key, or None.

        Args:
            computer_key: The key's fingerprint.
        """
        return self._first(COMPUTER_KEY_REVOCATION, "computer_key", computer_key)

    def removal_of(self, person: PersonId) -> Record | None:
        """Give the first waiting removal of a person, or None.

        Args:
            person: The person's identifier.
        """
        return self._first(PERSON_REMOVAL, "person", str(person))

    def _first(self, record_type: str, field: str, value: str) -> Record | None:
        """Give the first record of a type whose body field holds a value, or None."""
        return next(
            (
                record
                for record in self.records.values()
                if record.type == record_type and record.body.get(field) == value
            ),
            None,
        )


@dataclass(frozen=True, slots=True)
class _Kept:
    """What a founding keeps in the operating system's secure store (D-885).

    Attributes:
        key: The founder's computer key, with its private part.
        spare: Her spare key, whose recovery code she reads once.
        account: The storage account she signed in with, which becomes the account of this
            computer login; None on a network drive.
    """

    key: ComputerKey
    spare: SpareKey
    account: StorageAccountId | None


@dataclass(frozen=True, slots=True)
class _Leftover:
    """The folders of a founding that failed and that PACHA still has to remove (UC-46 E4.1).

    Attributes:
        place: The place that the founder picked.
        organisation_name: The organisation's name, which names the folder.
        founder: The founder of the failed attempt, whose person files may stand in the folders.
            Files of anyone else show that another computer founded there since, and PACHA then
            leaves the folders alone.
    """

    place: StoragePlaceId
    organisation_name: str
    founder: PersonId

    @property
    def folder(self) -> tuple[StoragePlaceId, str]:
        """Name the folder as the store does, so that two leftovers of one folder compare equal."""
        return self.place, folder_name_of(self.organisation_name)


@dataclass(frozen=True, slots=True)
class _ContactMatch:
    """Whom a contact names, in this computer's rows and in the shared person files (D-770).

    Attributes:
        known: The person who has a row here and is not anonymised, or None.
        unarrived: The newest matching file of a person whose records have not reached this
            computer; None when ``known`` answers or no such file matches.
    """

    known: Person | None
    unarrived: PersonFileMatch | None = None


@dataclass(frozen=True, slots=True)
class _RecordedEntry:
    """A person whom a coordinator recorded and who never signed up, ready to join a sign-up.

    Attributes:
        person: The recorded person, whom the join removes.
        contact: How to reach her, which the sign-up takes over.
    """

    person: Person
    contact: str


# pylint: disable-next=too-many-public-methods  # The design gives each method.
class Synchronisation:
    """Runs the 66 operations of the catalog that Synchronisation and membership owns.

    Each public method is one operation of the operations catalog, with the catalog's signature and
    the design contract in its docstring; the local API gives each operation an address of its own
    (S1 of D-1061). The private methods are the internal steps that the class diagram gives this
    class, and only this class calls them.
    """

    def __init__(self, own: OwnFile, collaborators: Collaborators) -> None:
        """Compose the service over the module's own file and its collaborators.

        Args:
            own: The module's own SQLite file, open for writing (D-1057).
            collaborators: The services that the operations use.
        """
        self._own = own
        self._collaborators = collaborators
        # The removals that the store did not answer, which a later founding carries out. The list
        # lives in memory, since UC-46 E4.1 says that PACHA records nothing on the computer.
        self._leftovers: list[_Leftover] = []
        # Whether the last exchange found a file of this computer's key that it does not remember
        # sending. The refused call must leave the module's file as it was, so the core keeps the
        # refusal in memory until an exchange runs, and the first exchange after a start finds
        # the file again (UC-10 E12, D-581).
        self._new_key_needed = False
        # The folders that the sign-up queries showed, so that sign_up joins through the folder
        # whose founding record the join code matched (UC-44 main.2, E12).
        self._folders_to_join = FoldersToJoin(collaborators.storage)
        # The people whose files a sign-up sent to the store since this core started. The store may
        # keep such a file although its answer never came, and on a network drive no account tells
        # that the file is her own when she tries again (UC-44 E3, E6).
        self._people_with_files_from_here: set[PersonId] = set()

    def anonymise_person(self, coordinator: PersonId, person: PersonId) -> None:
        """Anonymises a person: her name and contact go, her answers stay.

        Use-case steps: UC-36 main-update.1b.

        Preconditions:
            P3: The actor holds the coordinator role in force (UC-36 main-update.1b).
            P4: The person is inactive (UC-36 E7).
            P5: The coordinator saw the warning of every destructive effect and confirmed it (UC-36
                main-update.1a, UC-36 main-update.1b).

        Postconditions:
            Q1: The person is marked anonymised, and her records keep naming her by identifier.
            Q2: Her full name is gone.
            Q3: Her contact is gone.
            Q4: Her display name is gone from the person.
            Q5: A blanking act exists for the person, so the record series still checks.
            Q6: Her person files are erased, and a signed note of their erasure goes into the
                records so that every computer deletes its copy.

        Effects outside PACHA's files:
            Erases her person files from the shared folder and the coordinators' folder (UC-36
            main-update.2, D-770).

        Arrival:
            Her person files are erased only once the act has passed the arrival check (UC-36
            main-update.2; D-370, D-770).

        Records:
            Person (D-265, D-580).
            BlankingAct (D-265, D-580).
            PersonFileErasure (D-884, D-580).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-36 pre).
            person: A person with this identifier exists in the organisation (UC-36 pre).

        Raises:
            PersonChangedMeanwhile: Another coordinator changed the person after the version this
                coordinator read (UC-36 E8).
        """
        target = self._find_person(person)
        read_version = self._collaborators.people_read.last_seen(coordinator, person)
        if read_version is not None and target.superseded_since(read_version):
            raise errors.PersonChangedMeanwhile(str(person))
        before = target.version()
        files = self._find_person_files(person)
        maker = self._maker_of(coordinator)
        made = target.anonymise(maker=maker, author=coordinator)
        made.extend(file.destroy().record_of(maker, coordinator) for file in sorted(files))
        self._send(made)
        self._note_change(coordinator, person, before, made)

    def change_display_name(self, person: PersonId, display_name: str) -> None:
        """Changes the display name of the person.

        The person gives another display name when two members took the same one within minutes.
        Use-case steps: UC-44 E13.3.

        Postconditions:
            Q1: The person has the new display name; her record, her role and her key stay as they
                are (UC-44 E13.4).

        Records:
            Person (D-265, D-580).

        Args:
            person: A person with this identifier exists in the organisation (UC-44 pre).
            display_name: The display name is not empty (UC-44 E13.3, UC-44 E6).

        Raises:
            DisplayNameInUse: Another member of the organisation already uses the display name
                (UC-44 E6, I-01).
        """
        if self._find_person_with_display_name(display_name, other_than=person) is not None:
            raise errors.DisplayNameInUse(display_name)
        target = self._find_person(person).rename(display_name)
        # She acts on her own record, so her own key signs it (UC-44 E13.3).
        self._send([target.display_name_record_of(self._maker_of(person))])

    def change_language(self, person: PersonId, language: InterfaceLanguage) -> None:
        """Changes the interface language of the person.

        The person chooses Spanish or English from her own record. Use-case steps: UC-36 V8.1.

        Postconditions:
            Q1: The person has the language she chose; PACHA shows in it from then on (UC-36 V8.2;
                D-775).

        Records:
            Person (D-265, D-580).

        Args:
            person: A person with this identifier exists in the organisation (UC-36 pre).
            language: The contract states no precondition on this argument.
        """
        target = self._find_person(person).use_language(language)
        # She changes her language from her own record, so her own key signs it (UC-36 V8.1).
        self._send([target.language_record_of(self._maker_of(person))])

    def countersign_key_registration(
        self, coordinator_computer: ComputerKeyId, computer_key: ComputerKeyId
    ) -> None:
        """Countersigns the registration of a new computer key with the coordinator's own key.

        The countersignature comes from the first coordinator's computer that receives the
        registration. Use-case steps: UC-10 V6.1, UC-44 main.4, UC-44 V4.1, UC-44 E2.3.

        Preconditions:
            P3: The registration was written by the storage account that is the contact in the
                person file in the coordinators' folder, or, on a network drive, proves that its
                author knows her PACHA password (UC-44 E15, UC-10 E15, D-954).

        Postconditions:
            Q1: The key registration carries the countersignature of the coordinator's key; every
                computer trusts the key from it, never from the storage account that wrote it
                (D-954).

        Arrival:
            Every computer trusts the new key once it has applied the countersignature in stamped
            order (UC-10 V6.2; D-370, D-954).

        Records:
            Countersignature (D-954, D-580).

        Args:
            coordinator_computer: A trusted key of an active coordinator has this identifier on this
                computer (UC-10 V6.1, UC-10 E30, UC-44 main.4).
            computer_key: A key registration with this identifier waits on this computer (UC-10
                V6.1, UC-44 main.4).
        """
        registered = self._find_key_by_id(computer_key)
        countersignature = registered.countersign(coordinator_computer)
        # The coordinator's own key signs the act, so her record file proves it (D-954).
        maker = RecordMaker(self._collaborators.clock, coordinator_computer)
        author = self._holder_here(coordinator_computer)
        self._send([countersignature.record_of(maker, registered, author)])

    def create_person(self, coordinator: PersonId, person: PersonData) -> None:
        """Creates a person and an invitation to sign up.

        The person has a full name, contact, roles and specialties.

        The record lets the sign-up match the person's storage account. Use-case steps: UC-36
        main-create.1, UC-36 V7.2.

        Preconditions:
            P2: The actor holds the coordinator role in force (UC-36 main-create.1).
            P4: The full name and the contact are not empty (UC-36 E5).
            P5: The roles hold no specialist, which is granted apart with its end date (UC-36
                main-create.1, UC-36 V2).

        Postconditions:
            Q1: A new person exists.
            Q2: The person has the full name the coordinator gave.
            Q3: The person has the contact the coordinator gave.
            Q4: The language starts as the language of this computer when it is Spanish or English,
                and English otherwise.
            Q5: The person belongs to the organisation.
            Q6: If person.specialty->notEmpty(): the person holds each taxonomic group of her
                specialty.
            Q7: One role grant exists for each role the coordinator gave.
            Q8: Each grant holds its role r.
            Q9: Each grant is valid from now with no end, since only a specialist grant has an end
                date (I-02).
            Q10: Each grant belongs to the new person.

        Effects outside PACHA's files:
            Shares the shared folder with her storage account, the coordinators' folder when she
            holds the coordinator role, and the third folder when she holds the coordinator or the
            expert role, once the act has passed the arrival check (UC-36 main-create.2, D-354,
            D-955).
            Writes her person file in the shared folder (full name, fingerprint of the contact) and
            her contact into a person file of the coordinators' folder (UC-36 main-create.2, D-356,
            D-770).

        Arrival:
            The person and her grants count once their records pass the arrival check, and the
            folders are shared only then (UC-36 main-create.2; D-370).

        Records:
            Person (D-265, D-580).
            RoleGrant (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-36 pre).
            person: Every taxonomic group of the specialty exists in the organisation's species list
                (UC-36 main-create.1, D-768).

        Raises:
            ContactAlreadyRegistered: A person with the same storage account already exists,
                whatever her name (UC-36 E1).
            shared_kernel.errors.InvalidInputError: The full name or the address of the storage
                account is missing. The local API answers 422 with a message that names it
                (UC-36 E5).
        """
        collaborators = self._collaborators
        # An invitation without an address reaches nobody, so the refusal names what is missing
        # and PACHA records no one (UC-36 E5).
        parameter = "person"
        if not person.full_name.strip():
            message = "the full name of the person to invite is missing"
            raise InvalidInputError(parameter, message)
        if not person.contact.strip():
            message = f"the address of {person.full_name}'s storage account is missing"
            raise InvalidInputError(parameter, message)
        # The contract refuses a contact whatever the person's name, also when another computer
        # recorded her or she signed up herself, and only her shared file then holds her account
        # (UC-36 E1, D-770). The lookup therefore reads the shared files when the rows hold none.
        if self._find_person_by_contact(person.contact) is not None:
            raise errors.ContactAlreadyRegistered(person.contact)
        organisation = self._find_organisation()
        with self._own.transaction() as connection:
            keys = MembershipRows(connection).keys_of(coordinator)
        language = collaborators.settings.computer_language()
        signer = self._signer_of_this_computer(keys)
        maker = RecordMaker(collaborators.clock, signer.key)
        admitted = organisation.admit(person, language, clock=collaborators.clock)
        made = [
            admitted.person.record_of(maker, author=coordinator),
            *(grant.record_of(maker, coordinator) for grant in admitted.grants),
        ]
        # The files come before the records, so a store that does not answer leaves PACHA with no
        # record of a person whose files do not exist (B1 of create_person, D-370). The
        # coordinators' file comes first: a failure between the two leaves a contact that no
        # record names, which only coordinators read, and no shared file that a sign-up could
        # match.
        storage = collaborators.storage
        storage.write_contact_file(admitted.person.id, person.contact)
        storage.write_person_file(
            PersonFiles(
                person=admitted.person.id,
                full_name=person.full_name,
                display_name=None,
                contact=person.contact,
            )
        )
        collaborators.outbox.append(*made)
        collaborators.bus.hand_on_waiting(made)
        # No record carries her full name or her contact (D-770), so the handlers cannot write
        # them; the coordinator's computer keeps what she typed.
        with self._own.transaction() as connection:
            MembershipRows(connection).put_person_names(
                admitted.person.id, person.full_name, person.contact
            )

    def decide_late_acts(
        self, coordinator: PersonId, records: set[RecordId], choice: LateActsChoice
    ) -> None:
        """Counts a group of late acts, or leaves it.

        A coordinator decides on one group of the list in one signed act, after PACHA showed her
        which fields would change state. The acts join the work from then on, or stay out of it.
        Use-case steps: UC-05 V4.1, UC-06 V6.1, UC-45 E2.1, UC-48 E10.2.

        Postconditions:
            Q1: For each folder that holds an act of the group: one signed record names the acts and
                the choice, in the folder that holds the acts (D-955).
            Q2: If choice = #Count: the acts count from the arrival of the decision, and each module
                handles them once more without a second effect (C52 of D-1079).

        Arrival:
            The decision counts once its record passes the arrival check (D-370). A Count stands
            over a Leave, whichever arrives first.

        Records:
            LateActsDecision (D-1114, D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (CE-7,
                D-190).
            records: Each record stands in the list of late acts, so none was refused for a revoked
                key, a false signature or a missing permission (CE-7, UC-10 E18, UC-10 E23).
            choice: Whether the acts count from now on or stay out (CE-7).
        """
        uncounted = self._collaborators.annotation.uncounted_answers()
        with self._own.transaction() as connection:
            groups = late_acts_in(connection, uncounted)
            listed = {act.record for group in groups for act in group.acts}
            if not records or not records <= listed:
                parameter, message = "records", "each act must stand in the list of late acts"
                raise InvalidInputError(parameter, message)
            held = folders_of(connection, records)
        maker = self._maker_of(coordinator)
        # Whoever reads a folder must read the decision on the acts that it holds, and nobody
        # may read there that a restricted folder holds an act (D-955).
        self._send(
            [
                maker.make(
                    LATE_ACTS_DECISION,
                    LateActsDecisionBody(records=acts, choice=choice, folder=folder),
                    author=coordinator,
                )
                for folder, acts in held.items()
            ]
        )

    def delete_person(self, coordinator: PersonId, person: PersonId) -> None:
        """Deletes a person who holds no records.

        Use-case steps: UC-36 main-delete.1.

        Preconditions:
            P3: The actor holds the coordinator role in force (UC-36 main-delete.1).

        Postconditions:
            Q1: The person no longer exists; the destruction is a record of removal and nothing is
                deleted in place (D-228).
            Q2: Her person files are erased, and a signed note of their erasure goes into the
                records.
            Q3: The text of her display-name records is blanked and their fingerprints stay.

        Effects outside PACHA's files:
            Withdraws the shared folder, the coordinators' folder and the third folder from her
            storage account, and removes her from the members of a shared drive (UC-36
            main-delete.2, D-354, D-955).

        Arrival:
            The person files go only once the act has passed the arrival check (UC-36 main-delete.2;
            D-370, D-770).

        Records:
            PersonRemoval (D-228, D-580).
            PersonFileErasure (D-884, D-580).
            BlankingAct (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-36 pre).
            person: A person with this identifier exists in the organisation (UC-36 pre).

        Raises:
            PersonHoldsRecords: Something points at the person beyond her own sign-up and her
                computers' keys (UC-36 E2).
            OwnChangeNeedsAnotherCoordinator: The coordinator selected herself while another active
                coordinator exists (UC-36 E6).
            LastActiveCoordinator: The deletion would leave the organisation without an active
                coordinator (UC-36 E9, UC-36 main-delete.1).
        """
        target = self._find_person(person)
        # The guards come in the order of the design's exceptions, X1 to X3 (UC-36 E2, E6, E9).
        signed = self._find_records_signed_by(person)
        with self._own.transaction() as connection:
            keys = MembershipRows(connection).every_key_of(person)
        if any(domain.points_beyond_sign_up(record, person, keys) for record in signed):
            raise errors.PersonHoldsRecords(str(person))
        others = {p.id for p in self._find_active_coordinators() if p.id != person}
        if coordinator == person and others:
            raise errors.OwnChangeNeedsAnotherCoordinator(str(person))
        if not others:
            raise errors.LastActiveCoordinator(str(person))
        self._send(self._removal_of(target, self._maker_of(coordinator), coordinator))

    def disconnect_computer(
        self, person: PersonId, computer: ComputerId, this_computer: ComputerKeyId
    ) -> None:
        """Disconnects one of the person's own computers.

        The computer is lost, stolen or no longer the person's. Use-case steps: UC-36 V6.3, UC-36
        E12.1.

        Preconditions:
            P4: The computer to disconnect is not the computer she is using (UC-36 E11).

        Postconditions:
            Q1: The computer's key in this organisation is revoked, signed by her (UC-36 V6.4;
                D-600, D-885).

        Arrival:
            The revocation counts from its arrival at the cloud store (UC-36 V6.4; D-603).

        Records:
            ComputerKeyRevocation (D-600, D-580).

        Args:
            person: A person with this identifier exists in the organisation (UC-36 pre).
            computer: A computer with this identifier is connected to the person (UC-36 V6.3).
            this_computer: A computer key with this identifier is registered for the person on this
                computer (UC-36 V6.3).

        Raises:
            shared_kernel.errors.InvalidInputError: The computer is the one she is using. The
                local API answers 422 with a message that says how else to disconnect it
                (UC-36 E11).
        """
        a_key = self._find_key(person, computer)
        # A computer that revoked its own key could send nothing more, the revocation included
        # (UC-36 E11).
        if a_key.computer_key == this_computer:
            parameter = "computer"
            message = (
                "PACHA never disconnects the computer in use; disconnect it from another of your"
                " computers, or ask a coordinator to revoke its key"
            )
            raise InvalidInputError(parameter, message)
        revocation = a_key.revoke()
        # The key of the computer she uses signs her act, so the record file proves that she made
        # it on a computer of hers that still counts (D-600, D-885).
        maker = RecordMaker(self._collaborators.clock, this_computer)
        self._send([revocation.record_of(maker, person)])

    def enter_recovery_code(self, coordinator: PersonId, recovery_code: str) -> None:
        """Countersigns the registration of the coordinator's new computer key with her spare key.

        The recovery code she types spells the spare key.

        Use-case steps: UC-10 E30.2.

        Preconditions:
            P2: The registration of her new computer key waits and no trusted coordinator's computer
                can countersign it (UC-10 E30, UC-10 E30.1).

        Postconditions:
            Q1: The registration of her new key carries the countersignature of her spare key, and
                every computer applies the acts that waited (UC-10 E30.3, E30.4; D-1004).

        Arrival:
            Every computer trusts the new key from the countersignature and applies the acts that
            waited, her revocation included (UC-10 E30.4; D-954).

        Records:
            Countersignature (D-1004, D-580).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-10 pre).
            recovery_code: The contract states no precondition on this argument.

        Raises:
            RecoveryCodeNotRecognised: The recovery code does not spell the spare key of the
                coordinator (UC-10 E30.2).
        """
        self._find_person(coordinator)
        spare = self._find_spare_key(coordinator)
        spelled = spare.spells(recovery_code)
        new_key = self._find_uncountersigned_key(coordinator)
        if not spelled:
            message = "the recovery code does not spell the coordinator's spare key"
            raise errors.RecoveryCodeNotRecognised(message)
        countersignature = SpareKey.unlocked(coordinator, recovery_code).countersign(
            new_key.computer_key
        )
        # The new key's computer writes the record; the spare key's signature inside it is
        # what every computer checks (D-1004).
        maker = RecordMaker(self._collaborators.clock, new_key.computer_key)
        self._send([countersignature.record_of(maker, new_key, coordinator)])

    def found_organisation(
        self, founder: StorageAccess, place: StoragePlaceId, details: FoundingDetails
    ) -> None:
        """Creates the organisation with its folder, its first coordinator and its founding record.

        Use-case steps: UC-46 main.3.

        Preconditions:
            P3: The organisation's name, her full name and her display name are not empty (UC-46
                E10, UC-46 main.3, D-811).
            P4: No folder with the organisation's name in the place holds a founding record, or the
                folder does not exist (UC-46 E12, UC-46 main.3).

        Postconditions:
            Q1: A new organisation exists, with its default settings.
            Q2: The organisation has the name the founder wrote; PACHA names the folder «PACHA ·
                name» after it (D-779).
            Q5: The founder's person record exists.
            Q6: The person has her full name.
            Q7: The person has her contact.
            Q8: The person has her display name.
            Q9: Her language starts as the language of this computer when it is Spanish or English,
                and English otherwise.
            Q10: She belongs to the new organisation.
            Q11: A role grant exists for her.
            Q12: The grant gives the coordinator role.
            Q13: The grant is valid from now with no end.
            Q14: The grant belongs to the founder.
            Q15: The key of the founder's computer is registered under her record.
            Q16: The founder has a spare key that countersigns a new key of hers once every trusted
                coordinator's computer is gone (D-1004).
            Q17: The founding record names the organisation and its first coordinator by identifier
                and carries the first trusted key (D-770, D-954).
            Q18: If founder.client->notEmpty(): with a storage account, the founding record carries
                the organisation's client; on a network drive it carries none (D-772, D-812).
            Q19: If founder.client->notEmpty(): members can paste a join code that carries the
                client and the fingerprint of the founding record.

        Effects outside PACHA's files:
            Creates the folder «PACHA · name» in the place she picked, with the shared folder and
            the coordinators' folder inside, and turns off «editors can share» where the storage
            allows it (UC-46 main.4, D-779, D-354, D-357).
            Writes her person files: full name and display name in the shared folder, contact in the
            coordinators' folder (UC-46 main.4, D-770, D-933).
            Stores the founder's signing key in the operating system's secure store and prints the
            spare key as a recovery code (UC-46 main.4, D-954, D-1004).

        Arrival:
            The organisation exists on the founder's computer at once; every other computer opens
            the folder only when its founding record carries the founder's valid signature (UC-46
            main.4; D-268, D-773).

        Records:
            Organisation (D-265, D-580).
            Person (D-265, D-580).
            RoleGrant (D-265, D-580).
            FoundingRecord (D-580, D-268).

        Args:
            founder: The storage account of the access is one the storage confirmed for her, or none
                where the storage has no accounts (UC-46 main.1, UC-46 E2).
            place: The place is one of the places the storage offers for the organisation's folders
                (UC-46 main.1, UC-46 E2.3).
            details: The contract states no precondition on this argument.
        """
        collaborators = self._collaborators
        clock = collaborators.clock
        language = collaborators.settings.computer_language()
        organisation = Organisation.create(details.organisation_name, clock=clock)
        admission = organisation.admit_founder(details, language, clock=clock)
        # The founder's key comes before her records, since each record names the key that
        # signs it; the design draws the key after them (D-954).
        key = ComputerKey.create(admission.founder.id, clock=clock)
        spare = SpareKey.create(admission.founder.id)
        made = self._founding_records(organisation, admission, key, spare, founder.client)
        # The secret goes into the secure store first, so a refusal leaves nothing made outside. A
        # later failure leaves the secret there, and the retry with the same client replaces it
        # (UC-46 E9, D-772).
        self._keep_client_secret(founder.client)
        # The outside effects come before the records, so a refusal leaves PACHA with no record
        # of an organisation whose folders do not exist (UC-46 E4, D-370).
        kept = _Kept(key, spare, founder.account)
        self._found_outside(place, details, admission.founder, founder.storage, kept)
        collaborators.outbox.append(*made)
        collaborators.bus.hand_on_waiting(made)
        # No record carries her full name or her contact (D-770), so the handlers cannot write
        # them; the founder's computer keeps what she typed.
        with self._own.transaction() as connection:
            MembershipRows(connection).put_person_names(
                admission.founder.id, details.full_name, details.contact
            )

    def get_access_reach(self, storage: StorageKind) -> AccessReach:
        """Returns what the access PACHA asks of the storage reaches.

        The result uses the storage's own words and says whether an administrator blocks the access.

        Use-case steps: UC-46 E9.1.

        Effects outside PACHA's files:
            Reads the wording of the access from the storage (UC-46 E9.1).

        Args:
            storage: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            wording: what the access reaches, as the storage words it.
            blocked_by_administrator: whether the organisation's storage account blocks the access.
            client_may_be_full: whether the last sign-in through a Google client that anyone may use
                ended without an answer, as one does when Google admits no more people through the
                client (UC-44 E14).
        """
        return self._collaborators.storage.access_reach(storage)

    def get_anonymisation_warning(
        self, coordinator: PersonId, person: PersonId
    ) -> AnonymisationWarning:
        """Returns what anonymising the person would remove.

        Use-case steps: UC-36 main-update.1.

        Preconditions:
            P3: The person is inactive (UC-36 E7).
            P4: The actor holds the coordinator role in force (UC-36 main-update.1).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-36 pre).
            person: A person with this identifier exists in the organisation (UC-36 pre).

        Returns:
            Each field of the result and the data it comes from:
            effects: the fixed list of destructive effects that UC-36 main-update.1a names: name and
                contact erased for good, the storage keeping the account that uploaded each file,
                her other organisations keeping her name, a return as a new person, copies on
                computers that never connect again, backups keeping her person files, and no undo
                (D-770, D-958).
            backups_holding_files: the backups that a run reached, since each keeps her person
                files until its next run after their erasure (UC-36 main-update.1a, D-958; BC5
                view).
        """
        del coordinator  # The role matrix judged her (D-190).
        self._find_person(person)
        # The fixed list of UC-36 main-update.1a, in the order the warning reads it (D-770, D-958).
        return AnonymisationWarning(
            effects=tuple(DestructiveEffect),
            backups_holding_files=tuple(
                self._collaborators.activity.backups_holding_person_files(person)
            ),
        )

    def get_client_check(self, storage: StorageKind, client: StorageClient) -> ClientCheck:
        """Returns what PACHA's check of the organisation's client found wrong or missing.

        The result adds the console page to open.

        Use-case steps: UC-46 main.1, UC-46 V3.1.

        Preconditions:
            P2: The storage has accounts, so it needs a client (UC-46 E2, UC-46 main.1).

        Effects outside PACHA's files:
            Asks the storage about the client the founder pasted (UC-46 E11.1).

        Args:
            storage: The contract states no precondition on this argument.
            client: The client carries a client identifier and the confirmation that the founder
                published it (UC-46 main.1, UC-46 E11).

        Returns:
            Each field of the result and the data it comes from:
            problems: the storage's answer to PACHA's check: client not recognised, client not
                published, interface for programs not switched on (UC-46 E11.1).
            page_to_open: the console page where the founder fixes the first problem.
        """
        return self._collaborators.storage.check_client(storage, client)

    def get_computer_key_state(self, this_computer: ComputerKeyId) -> KeyState:
        """Returns the state of this computer's key: waiting, countersigned or rejected.

        Use-case steps: UC-44 E15.3.

        Args:
            this_computer: A key with this identifier is registered on this computer (UC-44 E15.3).

        Returns:
            Each field of the result and the data it comes from:
            state: the ComputerKey (strike S10): rejected when it has a RegistrationRejection,
                countersigned when it has a Countersignature, waiting otherwise.
        """
        self._refuse_unknown_key(this_computer)
        # A refusal wins over every countersignature, and the founder's first key needs none,
        # since the founding record that the organisation trusts carries it (D-954, UC-10 E15).
        if refused(self._own, this_computer):
            return KeyState.REJECTED
        if this_computer == self._founders_first_key():
            return KeyState.COUNTERSIGNED
        if vouched_key(self._own, this_computer) is not None:
            return KeyState.COUNTERSIGNED
        return KeyState.WAITING

    def get_connected_device(
        self, member: PersonId, person: PersonId, computer: ComputerId, this_computer: ComputerKeyId
    ) -> ConnectedDevice:
        """Returns one computer connected to the person.

        The result gives its last synchronisation and its revocation.

        Use-case steps: UC-36 V4.2, UC-36 V6.4.

        Preconditions:
            P5: The member is a coordinator, or is the person herself (UC-36 V4.2, UC-36 V6.4).

        Args:
            member: A person with this identifier exists in the organisation (UC-36 pre).
            person: A person with this identifier exists in the organisation (UC-36 pre).
            computer: A computer with this identifier is connected to the person (UC-36 V4.2, UC-36
                V6.4).
            this_computer: A computer key with this identifier is registered on this computer (UC-36
                V6.4).

        Returns:
            Each field of the result and the data it comes from:
            computer: k.computer (the ComputerKey of strike S10).
            name: k.name, the name the person gave the computer.
            in_use: whether k.computer_key equals this_computer.
            last_synchronised: the arrival time of the latest record file of that key (S9).
            revoked: whether the key has a revocation (D-361).
            revoked_by: the author in the envelope of the revocation record (D-580).
            revoked_at: the arrival time of the revocation record (D-370).
        """
        # The one enforcement point of D-190 has no row for this query, so every member passes.
        # The contract leaves P5 to the screens: a coordinator reaches the revoke screen (UC-36
        # V4), and a person reaches her own devices (V6).
        del member
        key = self._find_key(person, computer)
        return self._describe_device(key, this_computer, self._waiting_here())

    def get_connection_state(self, storage: StorageKind) -> ConnectionState:
        """Returns whether this computer reaches the storage service.

        Use-case steps: UC-46 E3.1.

        Effects outside PACHA's files:
            Tests the network and the storage service (UC-46 E3.1).

        Args:
            storage: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            network_answers: whether the network answers.
            storage_answers: whether the storage service answers.
        """
        return self._collaborators.storage.connection_state(storage)

    def get_disk_lock_advice(self, this_computer: ComputerKeyId) -> DiskLockAdvice | None:
        """Returns the advice to lock the disk of this computer, if it is not locked.

        Use-case steps: UC-44 V7.1, UC-50 V3.1.

        Effects outside PACHA's files:
            Asks the operating system whether the disk of this computer is locked (UC-44 V7.1,
            D-959).

        Args:
            this_computer: A key with this identifier is registered on this computer (UC-44 V7.1,
                UC-50 V3.1).

        Returns:
            Each field of the result and the data it comes from:
            advice: the lock the operating system offers (BitLocker or «Cifrado de dispositivo» on
                Windows, FileVault on macOS, LUKS on Linux), read from the system when the disk is
                not locked (D-959).
        """
        disk_lock = self._collaborators.disk_lock
        if disk_lock.is_locked(this_computer):
            return None
        return disk_lock.offered_lock()

    def get_display_name_conflict(self, person: PersonId) -> str | None:
        """Returns the display name of another member that clashes with hers, if any.

        Use-case steps: UC-44 E13.2.

        Args:
            person: A person with this identifier exists in the organisation (UC-44 pre).

        Returns:
            Each field of the result and the data it comes from:
            name: the display name of the member whose record comes first in the record series
                (C9.displayName, I-01).
        """
        mine = self._find_person(person).display_name
        if mine is None:
            return None
        # Two computers may each let one member take a name before either hears of the other.
        # The member whose record of the name comes first in the record series counts, so only
        # she keeps it without a clash (D-933, UC-44 E13.1). Every computer orders the records
        # alike, by the later notary stamp of their files (D-1091). A record that waits has no
        # place there yet, so a member whose record waits takes the name from nobody. She still
        # hears of the clash herself once another member's record of the name has arrived, since
        # her own will come later in the series. A coordinator's computer can hold a newcomer's
        # waiting record beside the coordinator's own (UC-44 E2.4).
        counted = self._find_person_with_display_name(mine, arrived_only=True)
        if counted is None or counted.id == person:
            return None
        return counted.display_name

    def get_exchange_report(self, member: PersonId) -> ExchangeReport:
        """Returns what the last synchronisation sent, received and refused.

        Use-case steps: UC-10 main.2, UC-10 E4.1, UC-10 E7.1, UC-10 E8.1, UC-10 E9.1, UC-10 E14.1.

        Preconditions:
            P2: A synchronisation has ended on this computer, and the cases it met are among those
                that UC-10 lists at step 2: two computers changing one field, an answer before the
                record it depends on, media that did not fit, access or role changed, an open
                folder, a restored copy, a damaged, missing, forged, repeated, renamed or misplaced
                file, a revoked key, a clock set wrong, an act not allowed, an unknown file, a
                bundle that no longer matches, an old person file, or no coordinator synchronised
                for three days (UC-10 E4, UC-10 E5, UC-10 E7, UC-10 E8, UC-10 E9, UC-10 E10, UC-10
                E12, UC-10 E13, UC-10 E14, UC-10 E15, UC-10 E16, UC-10 E17, UC-10 E18, UC-10 E19,
                UC-10 E20, UC-10 E21, UC-10 E22, UC-10 E23, UC-10 E24, UC-10 E25, UC-10 E26, UC-10
                E28).

        Args:
            member: A person with this identifier exists in the organisation (UC-10 pre).

        Returns:
            Each field of the result and the data it comes from:
            synchronised_at: the end time of the last exchange in the exchange log.
            records_sent: the records of the files this computer sent (S9).
            records_received: the records of the files this computer received (S9).
            media_sent: the media files this computer sent.
            media_received: the media files this computer received.
            fields_changed: the fields whose state changed, from the view of BC1
                (FieldOfASequence.state, C51).
            media_waiting: the media that wait for their fingerprint or room (BC5 view).
            records_not_counted: the RefusedAct items (strike S13) that arrived in the exchange.
            media_not_fitted: the media that did not fit, with the room they need and the room free
                above the 2 GB kept free (UC-10 E7.1).
            files_missing: the record files missing from a computer's series, by computer key,
                folder and number (UC-10 E14.1; D-581).
        """
        # An exchange that could not reach the store, stopped halfway or met a refusing or full
        # store leaves no new report, and get_exchange_status says why (B1; UC-10 E1 to E3).
        with self._own.transaction() as connection:
            reads = ExchangeReads(connection)
            last = reads.last_completed()
            if last is None:
                message = "no exchange has completed on this computer"
                raise UnknownIdentifierError(message)
            covered = reads.reported_with(last)
            not_counted = reads.refused_in(last)
            media_sent = reads.media_sent_in(last)
            roles = MembershipRows(connection).roles_in_force(
                member, self._collaborators.clock.now()
            )
        # The files of kept bytes open as an attached schema, which SQLite cannot attach inside a
        # transaction, so the missing files are read once the block above has closed.
        missing = ExchangeStore(self._own).missing_files()
        # The rest of the report is this computer's. The fields alone depend on the reader, who
        # sees no field that her roles do not open and no Final value of a sequence that she still
        # has to answer or to review (D-955, D-1018). An exchange that stopped halfway has no report
        # of its own, so this one lists what the records that it received changed (UC-10 E2).
        fields_changed = self._collaborators.fields.changed_by(covered, member, roles)
        # The media that wait or did not fit come from Media's view, which keeps skeleton bodies,
        # so the report leaves them empty. No part of PACHA downloads media during an exchange
        # yet, so none came down (D-1038, D-1057); the task that receives a batch's photos
        # (UC-10 E7) will count them.
        return ExchangeReport(
            synchronised_at=last.finished_at,
            records_sent=last.sent_records,
            records_received=last.received_records,
            media_sent=media_sent,
            media_received=0,
            fields_changed=tuple(fields_changed),
            media_waiting=(),
            records_not_counted=not_counted,
            media_not_fitted=(),
            files_missing=tuple(
                RecordFileRef(computer_key=key, folder=folder, number=number)
                for key, folder, number in missing
            ),
        )

    def get_exchange_status(self, member: PersonId) -> ExchangeStatus:
        """Returns whether this computer can exchange changes now and what blocks it.

        Use-case steps: UC-10 E1.1, UC-10 E2.1, UC-10 E3.1, UC-10 E12.1.

        Args:
            member: A person with this identifier exists in the organisation (UC-10 pre).

        Returns:
            Each field of the result and the data it comes from:
            outcome: the outcome of the last exchange: Succeeded, NotConnected, StoppedHalfway,
                StoreRefused, StoreFull or NewKeyNeeded.
            last_exchange_succeeded_at: the end time of the last exchange that succeeded, empty if
                none did.
            records_waiting: the records in the outbox (S9).
        """
        del member  # The status is this computer's, which the person reads (UC-10 E1.1).
        with self._own.transaction() as connection:
            reads = ExchangeReads(connection)
            last = reads.last()
            succeeded = reads.last_success()
        if self._new_key_needed:
            # The refused exchange left the log as it was, so the status names the refusal from
            # the core's memory and asks the person for a new key (UC-10 E12.1, D-581).
            outcome = ShownOutcome.NEW_KEY_NEEDED
        elif last is None:
            message = "no exchange has ended on this computer"
            raise UnknownIdentifierError(message)
        else:
            outcome = shown_outcome(last.outcome)
        return ExchangeStatus(
            outcome=outcome,
            last_exchange_succeeded_at=succeeded,
            records_waiting=self._collaborators.outbox.size(),
        )

    def get_first_synchronisation_plan(self, member: PersonId) -> FirstSynchronisationPlan:
        """Returns what the first synchronisation on this computer will download.

        Use-case steps: UC-10 V2.1.

        Preconditions:
            P2: This computer has not synchronised before (UC-10 V2).

        Effects outside PACHA's files:
            Reads the sizes of the bundles and files in the cloud store (UC-10 V2.1).

        Args:
            member: A person with this identifier exists in the organisation (UC-10 pre).

        Returns:
            Each field of the result and the data it comes from:
            computer_key: the ComputerKey of this computer registered under her (strike S10).
            volume_to_receive: the size of the weekly bundles and record files to download, in
                megabytes or gigabytes.
            time_to_receive: the time that download takes at the speed PACHA measured.
        """
        key = self._key_here_of(member)
        if key is None:
            message = f"this computer holds no key of person {member}"
            raise UnknownIdentifierError(message)
        storage = self._collaborators.storage
        return FirstSynchronisationPlan(
            computer_key=key,
            volume_to_receive=storage.size_to_receive(member),
            time_to_receive=storage.time_to_receive(member),
        )

    def get_folder_check(
        self, founder: StorageAccess, place: StoragePlaceId, organisation_name: str
    ) -> FolderCheck:
        """Returns whether the founder may create the organisation's folder in the place.

        Use-case steps: UC-46 main.3.

        Effects outside PACHA's files:
            Reads the folder of that name in the place and its founding record (UC-46 main.3, UC-46
            E12.1).

        Args:
            founder: The storage account of the access is one the storage confirmed for her, or none
                where the storage has no accounts (UC-46 main.1, UC-46 E2).
            place: The place is one of the places the storage offers (UC-46 main.1).
            organisation_name: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            state: Free when no folder of that name exists in the place, OrganisationExists when its
                founding record is valid, NoValidFoundingRecord otherwise (UC-46 E12.1).
            existing: the organisation's name and its founder, read from the valid founding record
                (ExistingOrganisation).
        """
        del founder  # The storage adapter holds the founder's sign-in, so the check needs no more.
        found = self._collaborators.storage.folder_named(place, organisation_name)
        if found is None:
            return FolderCheck(state=FolderState.FREE, existing=None)
        if found.founding is None:
            # A folder without a valid founding record may be a copy by hand or a forgery, and
            # PACHA writes nothing into it, since it cannot tell whose it is (UC-46 E12, D-267).
            return FolderCheck(state=FolderState.NO_VALID_FOUNDING_RECORD, existing=None)
        return FolderCheck(state=FolderState.ORGANISATION_EXISTS, existing=found.founding)

    def get_founding_summary(
        self, founder: StorageAccess, place: StoragePlaceId, organisation_name: str
    ) -> FoundingSummary:
        """Returns what the founding created: the folders, the join code and the coordinator.

        Use-case steps: UC-46 main.4.

        Preconditions:
            P3: The founding wrote every part of step 4: the organisation exists under this name
                (UC-46 E4, UC-46 main.4).

        Effects outside PACHA's files:
            Reads the sharing setting of the two folders (UC-46 main.4, D-357).
            Asks the operating system whether the disk is locked (UC-46 main.4, D-959).

        Args:
            founder: The storage account of the access is one the storage confirmed for her, or none
                where the storage has no accounts (UC-46 main.1, UC-46 E2).
            place: The place is one of the places the storage offers (UC-46 main.4).
            organisation_name: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            organisation_name: the organisation's name (C20.name).
            folder_name: the folder «PACHA · name» that PACHA created in the place (D-779).
            first_trusted_key: the fingerprint of the founder's computer key, the first trusted key
                (D-954).
            recovery_code: the spare key printed as a recovery code, shown once (D-1004).
            join_code: the join code that carries the client and the fingerprint of the founding
                record, empty on a network drive (D-772, D-812).
            sharing_lock: whether «editors can share» is off on both folders, or the warning that
                the storage does not allow it (D-357, D-933).
            disk_lock: whether the disk of this computer is locked (D-959).
            checklist: the steps left to prepare the organisation, each marked as she goes (D-813).
        """
        del (
            founder,
            place,
        )  # The organisation's own rows and the storage hold what the summary reads.
        collaborators = self._collaborators
        organisation = self._find_organisation_by_name(organisation_name)
        with self._own.transaction() as connection:
            rows = MembershipRows(connection)
            founding = rows.founding_record()
            if founding is None:
                message = f"organisation {organisation_name!r} has no founding record in this store"
                raise LookupError(message)
            checklist = guide.founding_checklist(
                committed=CommitmentRows(connection).any_written(organisation.id),
                invited=rows.person_count() > 1,
            )
            join_code = self._join_code_or_none(connection, founding)
        # The storage and the disk come first, because the recovery code leaves memory once it is
        # taken: a failure after it would burn the only chance to read it (UC-10 E30, D-1004).
        sharing_lock = collaborators.storage.sharing_lock_of(organisation.id)
        disk_lock = collaborators.disk_lock.state()
        recovery_code = collaborators.secrets.take_recovery_code(founding.spare_key)
        return FoundingSummary(
            organisation_name=organisation.name,
            folder_name=folder_name_of(organisation.name),
            first_trusted_key=founding.computer_key,
            recovery_code="" if recovery_code is None else recovery_code,
            join_code=join_code,
            sharing_lock=str(sharing_lock),
            disk_lock=disk_lock,
            checklist=checklist,
        )

    def get_join_code(self, coordinator: PersonId) -> str:
        """Returns the join code that members paste at Sign up.

        The code carries the client and the fingerprint of the founding record.

        Use-case steps: UC-46 V3.2.

        Preconditions:
            P2: The actor holds the coordinator role in force (UC-46 V3.2).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-46 pre).

        Returns:
            Each field of the result and the data it comes from:
            code: the join code of the organisation: its client and the fingerprint of its founding
                record (D-772).
        """
        del (
            coordinator
        )  # The role matrix judged her, and each store holds one organisation (D-776).
        return self._join_code_of_organisation()

    def get_language(self, person: PersonId) -> InterfaceLanguage:
        """Returns the interface language of the person.

        Use-case steps: UC-36 V8.2.

        Args:
            person: A person with this identifier exists in the organisation (UC-36 pre).

        Returns:
            Each field of the result and the data it comes from:
            language: people[person].language (C9.language).
        """
        return self._find_person(person).get_language()

    def get_last_synchronisation(self, member: PersonId) -> SynchronisationState:
        """Returns when the person's computer last synchronised.

        The result says whether the figures may be out of date.

        Use-case steps: UC-51 E1.1.

        Args:
            member: A person with this identifier exists in the organisation (UC-51 pre).

        Returns:
            Each field of the result and the data it comes from:
            last_synchronised_at: the end time of the last exchange that succeeded.
            figures_may_be_out_of_date: true while the computer works offline, since counts that
                depend on other people may be out of date (UC-51 E1.1).
        """
        del member  # The computer's exchanges answer for the person who uses it (UC-51 E1.1).
        with self._own.transaction() as connection:
            reads = ExchangeReads(connection)
            last = self._find_last_exchange(reads)
            succeeded = reads.last_success()
        if succeeded is None:
            message = "no exchange has completed on this computer"
            raise UnknownIdentifierError(message)
        # Only an exchange that completed received everyone's records, so any other last
        # outcome leaves the counts of other people's work as they stood then (UC-51 E1.1).
        return SynchronisationState(
            last_synchronised_at=succeeded,
            figures_may_be_out_of_date=last.outcome is not ExchangeOutcome.COMPLETED,
        )

    def get_last_synchronisation_time(self, this_computer: ComputerKeyId) -> dt.datetime | None:
        """Returns when this computer last synchronised, if it ever did.

        Use-case steps: UC-42 E2.1.

        Args:
            this_computer: A key with this identifier is registered on this computer (UC-42 E2.1).

        Returns:
            Each field of the result and the data it comes from:
            time: the end time of the last exchange that succeeded, empty if none did.
        """
        # A computer restored from a backup logs under its old key and then under its new one,
        # and the key passed names the computer as it stands now (UC-42 E2.1, UC-10 E12).
        with self._own.transaction() as connection:
            return ExchangeReads(connection).last_success(this_computer)

    def get_latest_security_act(self, member: PersonId, person: PersonId) -> SecurityActRecord:
        """Returns the last act that changed the person's access.

        The result adds who made the act and from when it counts.

        Use-case steps: UC-36 E12.2.

        Preconditions:
            P3: An act that changes her access exists for the person (UC-36 E12.2).

        Args:
            member: A person with this identifier exists in the organisation (UC-36 pre).
            person: A person with this identifier exists in the organisation (UC-36 pre).

        Returns:
            Each field of the result and the data it comes from:
            act: the kind of the latest record that changes her access: a grant or removal of a
                role, a status change or a key revocation (UC-36 E12.2).
            made_by: the display name of the author in the record's envelope (D-580).
            counts_from: the arrival time of the record at the cloud store (TC-9; D-370).
        """
        # The contract asks no role, since the coordinator or the person herself reads the act
        # (UC-36 E12, reached from V4 and V6). The enforcement point of D-190 has no row for it.
        del member
        act = self._find_latest_access_act(person)
        return SecurityActRecord(
            act=_SECURITY_ACTS[act.type],
            made_by=self._name_of(act.author),
            counts_from=act.arrived_at,
        )

    def get_organisation_in_folder(self, drive_folder: str) -> OrganisationFound | None:
        """Returns the organisation whose founding record sits in the folder, if any.

        Use-case steps: UC-44 E3.2.

        Preconditions:
            P1: The folder is on a storage without accounts, and she gave a user name and a password
                (UC-44 E3.2).

        Effects outside PACHA's files:
            Opens the network drive's folder with the user name and password she gave and reads its
            founding record (UC-44 E3.2, D-812).

        Args:
            drive_folder: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            organisation: f.organisation (the OrganisationId of the founding record).
            name: the organisation's name in the founding record (C20.name).
            shared_by: the person who shared the folder, as the storage reports it.
        """
        folder = self._collaborators.storage.folder_at(DriveFolder(drive_folder))
        # A network drive has no accounts, so the folder is noted under none (UC-44 E3, D-812).
        return None if folder is None else self._folders_to_join.show(None, folder)

    def get_outbox_summary(self, member: PersonId) -> OutboxSummary:
        """Returns the answers that wait to be sent and how long this computer has been offline.

        Use-case steps: UC-02 E3.1, UC-16 E4.1, UC-18 V8.2.

        Args:
            member: A person with this identifier exists in the organisation (UC-02 pre).

        Returns:
            Each field of the result and the data it comes from:
            answers_waiting: the records in the outbox (S9).
            offline_for: the time since the last exchange that reached the store.
            reminder_due: true after an hour offline: the line that reminds her once that her
                answers count only when they arrive (UC-02 E3.1).
        """
        del member  # The outbox is this computer's, which the person uses (UC-02 E3.1).
        with self._own.transaction() as connection:
            reached = ExchangeReads(connection).last_reached()
        offline = offline_for(self._collaborators.clock.now(), reached)
        return OutboxSummary(
            answers_waiting=self._collaborators.outbox.size(),
            offline_for=offline,
            reminder_due=reminder_due(offline),
        )

    def get_people_listing(
        self, coordinator: PersonId, role: Role | None, status: PersonStatus | None
    ) -> PeopleListing:
        """Returns the people of the organisation, narrowed by role and status.

        The result adds the folder holder counts.

        Use-case steps: UC-36 main-list.1.

        Preconditions:
            P2: The actor holds the coordinator role in force (UC-36 main-list.1).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-36 pre).
            role: The contract states no precondition on this argument.
            status: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            people: the people that match the role and the status, each as a PersonListItem (C9,
                A30).
            coordinators_folder_holders: the Active people whose A30 grants hold the coordinator
                role: the people of the coordinators' folder (D-354).
            only_active_coordinator: whether that count is 1, so the screen can warn before E9 of
                UC-36 (UC-36 main-list.2).
        """
        del coordinator  # The role matrix judged her (D-190).
        at = self._collaborators.clock.now()
        people = self._find_people(role, status)
        holders = self._count_coordinators_folder_holders()
        return PeopleListing(
            people=tuple(self._summarise(found, at) for found in people),
            coordinators_folder_holders=holders,
            only_active_coordinator=holders == 1,
        )

    def get_person(self, coordinator: PersonId, person: PersonId) -> PersonDetail:
        """Returns one person with her roles, assignments, devices and activity.

        Use-case steps: UC-36 main-update.2, UC-36 main-retrieve.1, UC-36 V2.2, UC-36 V3.2, UC-36
        V7.2, UC-36 E8.1.

        Preconditions:
            P3: The actor holds the coordinator role in force (UC-36 main-retrieve.1).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-36 pre).
            person: A person with this identifier exists in the organisation (UC-36 pre).

        Returns:
            Each field of the result and the data it comes from:
            person: p.id (C9).
            full_name: p.fullName (C9.fullName); empty for an anonymised person.
            contact: p.contact (C9.contact), shown to a coordinator only.
            display_name: p.displayName (C9.displayName).
            roles: the A30 grants as RoleHeld: C21.role, the end of C21.validity,
                C21.escalationDays, C21.reviewBatchDays; granted_by and granted_at come from the
                grant record's envelope (D-580).
            status: p.status (C9.status).
            specialty: the A68 taxonomic groups (C80) of the person.
            assignments: every assignment that she holds or held, with its state, as
                AssignmentSummary (UC-36 main-retrieve.2; BC1 view).
            devices: her ComputerKey items of strike S10, each as a ConnectedDevice (see
                get_connected_device).
            imported: the media she imported (A27) and the Epicollect entries she imported (A193),
                counted through the views of BC5 and BC4.
            started: the training runs (A26) and inference runs (A141) she started, counted through
                the view of BC3.
            accepted: the models she accepted (A250, Acceptance), counted through the view of BC3.
            shared_folders: the shared folder for every member, the coordinators' folder for the
                coordinator role and the third folder for the coordinator, expert and specialist
                roles (D-354, D-955).
        """
        target = self._find_person(person)
        at = self._collaborators.clock.now()
        activity = self._collaborators.activity
        waiting = self._waiting_here()
        facts = PersonFacts(
            assignments=tuple(self._collaborators.assignments.held_by(person)),
            devices=tuple(self._list_devices(person, self._key_here_of(person), waiting)),
            imported=activity.imported_by(person),
            started=activity.started_by(person),
            accepted=activity.accepted_by(person),
        )
        detail = target.describe(at, self._describe_grants(target, at, waiting), facts)
        # update_person compares the version that the coordinator read here with the one it
        # finds when she saves, so a change made meanwhile is never overwritten (UC-36 E8).
        self._note_read(coordinator, person)
        return detail

    def get_person_by_contact(self, coordinator: PersonId, contact: str) -> PersonListItem | None:
        """Returns the person who carries the contact, if any.

        Use-case steps: UC-36 E1.1.

        Preconditions:
            P2: The actor holds the coordinator role in force (UC-36 E1.1).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-36 pre).
            contact: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            person: p.id (C9).
            full_name: p.fullName (C9.fullName).
            roles: p.rolesInForce(): the roles of A30 grants that are Granted (C21.role, C21.state).
            status: p.status (C9.status).
            open_load: AssignmentView.openLoad(p.id): her Issued and Being worked assignments (BC1
                view).
        """
        del coordinator  # The role matrix judged her (D-190).
        found = self._find_person_by_contact(contact)
        return None if found is None else self._summarise(found, self._collaborators.clock.now())

    def get_person_by_full_name(
        self, coordinator: PersonId, full_name: str
    ) -> PersonListItem | None:
        """Returns the person who carries the full name, if any.

        Use-case steps: UC-36 V7.1.

        Preconditions:
            P2: The actor holds the coordinator role in force (UC-36 V7.1).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-36 pre).
            full_name: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            person: p.id (C9).
            full_name: p.fullName (C9.fullName).
            roles: p.rolesInForce(): the roles of A30 grants that are Granted (C21.role, C21.state).
            status: p.status (C9.status).
            open_load: AssignmentView.openLoad(p.id): her Issued and Being worked assignments (BC1
                view).
        """
        del coordinator  # The role matrix judged her (D-190).
        found = self._find_person_by_full_name(full_name)
        return None if found is None else self._summarise(found, self._collaborators.clock.now())

    def get_person_invitation(self, coordinator: PersonId, contact: str) -> PersonInvitation:
        """Returns the invitation that the coordinator sends to the contact.

        Use-case steps: UC-36 main-create.2, UC-36 V11.1.

        Preconditions:
            P2: A person who carries this contact exists, recorded by the coordinator (UC-36
                main-create.2, UC-36 V11.1).
            P3: The actor holds the coordinator role in force (UC-36 main-create.2).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-36 pre).
            contact: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            person: p.id (C9).
            full_name: p.fullName (C9.fullName).
            roles: the roles of the A30 grants that are Granted.
            status: p.status (C9.status), Active after create_person.
            shared_folders: the folders her roles hold: shared folder, coordinators' folder, third
                folder (D-354, D-955).
            join_code: the join code of the organisation (strike S10); empty on a network drive,
                which needs no client and no join code (D-812).
        """
        del coordinator  # The role matrix judged her (D-190).
        found = self._find_person_by_contact(contact)
        if found is None:
            message = "no person carries this contact"
            raise UnknownIdentifierError(message)
        return found.invite(self._collaborators.clock.now(), self._get_join_code_of_organisation())

    def get_person_removal(self, coordinator: PersonId, person: PersonId) -> dtos.PersonRemoval:
        """Returns the folders withdrawn from the deleted person.

        The result adds the backups that still hold her person files.

        Use-case steps: UC-36 main-delete.2.

        Preconditions:
            P3: The actor holds the coordinator role in force (UC-36 main-delete.2).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-36 pre).
            person: A person with this identifier was deleted from the organisation (UC-36
                main-delete.2).

        Returns:
            Each field of the result and the data it comes from:
            person: the identifier of the deleted person.
            withdrawn_folders: the folders her roles held when she was deleted: shared folder,
                coordinators' folder, third folder (D-955).
            backups_not_cleaned: the backups whose last run is older than the erasure of her person
                files (D-958; BC5 view of backup places).
        """
        del coordinator  # The role matrix judged her (D-190).
        removal = self._find_removal(person)
        # A deletion keeps her grants, so the grants in force when the removal was made give the
        # roles she held then. A specialist's grant may have ended before (UC-36 V2).
        removed_at = self._removal_time(removal.person)
        with self._own.transaction() as connection:
            roles = MembershipRows(connection).roles_in_force(removal.person, removed_at)
        return dtos.PersonRemoval(
            person=person,
            withdrawn_folders=domain.folders_of(roles),
            backups_not_cleaned=tuple(
                self._collaborators.activity.backups_holding_person_files(person)
            ),
        )

    def get_place_advice(self, place_kind: PlaceKind) -> PlaceAdvice:
        """Returns the advice for the kind of place the founder picked.

        Use-case steps: UC-46 main.1.

        Args:
            place_kind: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            kind: the kind of place of the call.
            warnings: the warnings that go with the kind: an own drive, a shared drive with its
                Contributor role and member rules, a network drive folder (D-354, D-357, D-1023).
        """
        return self._place_advice(place_kind)

    def get_sign_up_prefill(
        self, storage_account: StorageAccountId | None, organisation: OrganisationId
    ) -> SignUpPrefill:
        """Returns the values that the sign-up form starts with.

        Use-case steps: UC-44 main.2, UC-44 V6.2.

        Preconditions:
            P3: At least one folder shared with the account holds an organisation, and one founding
                record matches a pasted join code and carries its founder's valid signature (UC-44
                E4, UC-44 E5, UC-44 E12).

        Args:
            storage_account: The storage account is one the storage confirmed for her, or none where
                the storage has no accounts (UC-44 main.2, UC-44 V6.2, UC-44 E3).
            organisation: An organisation with this identifier is among those found, and its
                founding record carries its founder's valid signature (UC-44 main.2, UC-44 V6.2).

        Returns:
            Each field of the result and the data it comes from:
            suggested_full_name: the full name of the person a coordinator recorded for her account
                (C9.fullName), empty when nobody did (D-810).
            recorded_by_coordinator: whether a person record matches her account by the fingerprint
                of her contact (D-770).
            commitment_text: the text of the confidentiality commitment that the organisation wrote
                (D-959).
        """
        if self._holds_an_organisation():
            joined = self._find_joined_organisation(organisation)
            text = self._commitment_text(organisation)
        else:
            # The records reach this computer only after the sign-up, so she reads the text from
            # the folder that she confirmed (UC-44 main.3, D-959).
            joining = self._enter_confirmed_folder(storage_account, organisation)
            joined = Organisation(joining.shown.organisation, joining.shown.name)
            text = self._collaborators.storage.commitment_text_in(
                joining.folder, organisation, joining.founder_key
            )
        a_person = self._find_person_by_account(storage_account, joined)
        return SignUpPrefill(
            suggested_full_name=None if a_person is None else a_person.full_name,
            recorded_by_coordinator=a_person is not None,
            commitment_text=text,
        )

    def get_sign_up_result(
        self, storage_account: StorageAccountId | None, organisation: OrganisationId
    ) -> SignUpResult:
        """Returns the person that the sign-up created and her state.

        Use-case steps: UC-44 main.4, UC-44 V4.1, UC-44 E2.3.

        Preconditions:
            P3: A person record of the organisation matches her account, and this computer holds a
                key registered under it (UC-44 main.4, UC-44 V4.1, UC-44 E2.3).
            P4: The computer login holds no other person and no other storage account (UC-44 E7).
            P5: The registration of this computer's key is not rejected, and no earlier member
                counted the same display name (UC-44 E15, UC-44 E13).

        Args:
            storage_account: The storage account is one the storage confirmed for her, or none where
                the storage has no accounts (UC-44 main.4, UC-44 E2.3, UC-44 E3).
            organisation: An organisation with this identifier is among those found, and its
                founding record carries its founder's valid signature (UC-44 main.4, UC-44 V4.1).

        Returns:
            Each field of the result and the data it comes from:
            organisation: p.organisation.name (A29, C20.name).
            roles: the roles of her Granted A30 grants; empty for a member awaiting a role (D-774).
            account: the storage account of the call.
            computer_key: the ComputerKey of this computer registered under her (strike S10).
        """
        joined = self._find_joined_organisation(organisation)
        a_person = self._signed_up_person(storage_account, joined)
        with self._own.transaction() as connection:
            roles = MembershipRows(connection).roles_in_force(
                a_person, self._collaborators.clock.now()
            )
        return SignUpResult(
            organisation=joined.name,
            roles=roles,
            account=storage_account,
            computer_key=self._find_key_of_this_computer(a_person).computer_key,
        )

    def get_signed_in_person(self) -> SignedInPerson | None:
        """Returns the person who uses PACHA on this computer, with her organisation and roles.

        The window learns from this query whom it acts for, so the query takes no person, as the
        planner's ruling of 26 November 2026 under D-1114 sets.

        Use-case steps: UC-50 V3.1.

        Effects outside PACHA's files:
            Reads the storage account of this login and the signing keys that this computer holds
            from the operating system's secure store (UC-44 post, D-885).

        Returns:
            None in four cases: before the organisation's record is here, as before a founding and
            after a sign-up until an exchange brings it; while the login's account names someone
            who holds no key here; when the account names nobody and the login holds keys of
            several people; and for an anonymised person. Otherwise each field of the result and
            the data it comes from:
            organisation: the organisation of this computer's store, one for each local store
                (D-776).
            organisation_name: the organisation's name.
            person: the person whom ``LocalLogin.signed_in_person`` names (UC-44 E7, D-885).
            display_name: the name she wrote at her founding or sign-up (D-810).
            roles: the roles of her grants in force now; empty for a member awaiting a role
                (D-774).
            this_computer: her key whose private part the secure store of this login holds
                (D-885).
        """
        with self._own.transaction() as connection:
            organisation = MembershipRows(connection).organisation()
        if organisation is None:
            return None
        login = LocalLogin(
            self._people_with_a_key_here,
            self._person_named_here,
            account=self._collaborators.secrets.login_account(),
        )
        person = login.signed_in_person()
        if person is None:
            return None
        now = self._collaborators.clock.now()
        with self._own.transaction() as connection:
            rows = MembershipRows(connection)
            found = rows.person(person)
            keys = rows.keys_of(person)
            roles = rows.roles_in_force(person, now)
        # Anonymising blanks a person's names, and only an inactive person is anonymised, so a key
        # of hers left in the secure store names nobody who uses PACHA (UC-36 main.1, UC-36 E7).
        if found is None or found.display_name is None:
            return None
        return SignedInPerson(
            organisation=organisation.id,
            organisation_name=organisation.name,
            person=person,
            display_name=found.display_name,
            roles=roles,
            this_computer=self._signer_of_this_computer(keys).key,
        )

    def get_storage_account(self, storage: StorageKind, client: StorageClient) -> StorageAccountId:
        """Returns the account that the storage client is signed in with.

        Use-case steps: UC-46 main.1.

        Effects outside PACHA's files:
            Signs in through the client and reads the account (UC-46 main.1, D-361).
            Removes the sign-in of an account that this computer login may not use (UC-46 E13,
            D-933).
            Keeps the client's secret in the secure store, so that a member who becomes a
            coordinator hands it on in the join code (UC-36 Create, D-772).

        Args:
            storage: The contract states no precondition on this argument.
            client: The client carries a client identifier (UC-46 main.1).

        Returns:
            Each field of the result and the data it comes from:
            account: the account the storage client is signed in with, as the storage reports it.

        Raises:
            ComputerLoginInUse: Her computer login already holds another storage account (UC-46
                E13).
        """
        collaborators = self._collaborators
        account = collaborators.storage.signed_in_account(storage, client)
        login = LocalLogin.of_account(collaborators.secrets.login_account())
        if login.holds_another(account):
            message = f"this computer login already uses another storage account than {account}"
            refusal = ComputerLoginInUse(message)
            # Two people share this computer login, so the first one's login must not keep a
            # sign-in that opens the second one's storage (D-933).
            try:
                collaborators.storage.forget_account(storage, account)
            except CloudStoreError as error:
                # An rclone that fails here changes nothing about the login, and the person must
                # still read that she needs a login of her own (UC-46 E13.1).
                raise refusal from error
            raise refusal
        self._keep_client_secret(client)
        return account

    def get_storage_client(self, coordinator: PersonId) -> ClientInForce | None:
        """Returns the organisation's client in force, with its storage and its secret's expiry day.

        Use-case steps: UC-46 V3.1.

        Preconditions:
            P2: The actor holds the coordinator role in force (UC-46 V3.1).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-46 pre).

        Returns:
            None while the founding record carries no client, as on a network drive (D-812).
            Otherwise, each field of the result and the data it comes from:
            storage: the storage that holds the organisation's folder, which this computer kept at
                its founding or sign-up, since no record carries it (D-1057).
            client_id: the client's identifier, from the newest client record, or from the founding
                record while no client record exists (UC-46 V3.2, TC-15).
            audience: who may sign in through the client; None where the record names no audience
                (UC-46 V4).
            secret_expiry: the day the client's secret expires; None where the record names no day.
                The secret itself stays out, since no record holds it (D-772).
        """
        del coordinator  # The role matrix judged her (D-190).
        return self._client_in_force()

    def get_storage_facts(
        self, storage: StorageKind, account_kind: AccountKind | None
    ) -> StorageFacts:
        """Returns what the storage service offers for the kind of account.

        Use-case steps: UC-46 main.1.

        Preconditions:
            P1: The account kind is given when the storage has accounts, and empty for a network
                drive (UC-46 main.1, UC-46 E2).

        Args:
            storage: The contract states no precondition on this argument.
            account_kind: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            storage: the storage of the call.
            account_kind: the kind of account of the call, empty where the storage has no accounts.
            needs_client: whether the storage has accounts, so that the organisation registers its
                own client (D-772, D-812).
            needs_join_code: whether members paste a join code, which a network drive needs not
                (D-812).
            keeps_own_login: whether PACHA keeps a user name and a password of its own, as for a
                drive without accounts (D-812).
            quota: the room the account kind gives, in bytes (D-263).
            people_limit: the most people the client admits, for an external Google client (D-772).
            item_limit: the item limit of a shared drive (UC-10 E27).
            files_per_season: the files the organisation writes for each season (D-1023).
            alert_share: the share of a limit at which PACHA alerts the coordinators.
            required_account: the account the storage requires, such as an organisation's account
                for a shared drive.
        """
        return self._storage_facts(storage, account_kind)

    def list_active_coordinators(self, coordinator: PersonId) -> list[PersonListItem]:
        """Lists the coordinators whose status is Active.

        Use-case steps: UC-36 E6.1.

        Preconditions:
            P2: The actor holds the coordinator role in force (UC-36 E6.1).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-36 pre).

        Returns:
            Each field of the result and the data it comes from:
            person: p.id (C9).
            full_name: p.fullName (C9.fullName).
            roles: p.rolesInForce(): the roles of A30 grants that are Granted (C21.role, C21.state).
            status: p.status (C9.status).
            open_load: AssignmentView.openLoad(p.id): her Issued and Being worked assignments (BC1
                view).
        """
        del coordinator  # The role matrix judged her (D-190).
        at = self._collaborators.clock.now()
        found = sorted(self._find_active_coordinators(), key=lambda person: str(person.id))
        return [self._summarise(person, at) for person in found]

    def list_client_audiences(
        self, storage: StorageKind, account_kind: AccountKind
    ) -> list[AudienceOption]:
        """Lists the audiences that the client guide covers for the kind of account.

        Use-case steps: UC-46 V4.1.

        Preconditions:
            P1: The storage is Google Drive and the account belongs to an organisation (UC-46 V4.1,
                UC-46 V4).

        Args:
            storage: The contract states no precondition on this argument.
            account_kind: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            audience: Internal or External, the two clients a Google Workspace organisation may
                create (UC-46 V4.1).
            shows_warning: whether Google shows a warning: an Internal client shows none.
            people_limit: the 100 people an External client admits, empty for an Internal client.
            admits: whether the client admits Workspace accounts only or any Google account.
        """
        return self._client_audiences(storage, account_kind)

    def list_client_guide_steps(
        self, storage: StorageKind, account_kind: AccountKind, audience: ClientAudience | None
    ) -> list[ClientGuideStep]:
        """Lists the steps that create the organisation's client in the storage's console.

        The steps depend on the kind of account.

        Use-case steps: UC-46 main.1, UC-46 V3.1, UC-46 V4.2.

        Preconditions:
            P1: The storage has accounts, and an audience is given only for a Google Workspace
                account (UC-46 main.1, UC-46 V4.2, UC-46 E2).

        Args:
            storage: The contract states no precondition on this argument.
            account_kind: The contract states no precondition on this argument.
            audience: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            page: the console page of the step.
            instruction: what the founder does on that page.
            confirmed_by_founder: whether the founder marked the step as done.
        """
        return self._client_guide_steps(storage, account_kind, audience)

    def list_connected_devices(
        self, person: PersonId, this_computer: ComputerKeyId
    ) -> list[ConnectedDevice]:
        """Lists the computers connected to the person.

        Use-case steps: UC-36 V6.1.

        Args:
            person: A person with this identifier exists in the organisation (UC-36 pre).
            this_computer: A computer key with this identifier is registered on this computer (UC-36
                V6.1).

        Returns:
            Each field of the result and the data it comes from:
            computer: k.computer (the ComputerKey of strike S10).
            name: k.name, the name the person gave the computer.
            in_use: whether k.computer_key equals this_computer.
            last_synchronised: the arrival time of the latest record file of that key (S9).
            revoked: whether the key has a revocation (D-361).
            revoked_by: the author in the envelope of the revocation record (D-580).
            revoked_at: the arrival time of the revocation record (D-370).
        """
        return self._list_devices(person, this_computer, self._waiting_here())

    def list_folders_failing_check(
        self, storage_account: StorageAccountId, join_codes: set[str]
    ) -> list[SharedFolder]:
        """Lists the shared folders that fail the founding check, each with the failed check.

        Use-case steps: UC-44 E5.1.

        Effects outside PACHA's files:
            Reads the folders shared with the account and their founding records (UC-44 E5.1).

        Args:
            storage_account: The storage account is one the storage confirmed for her (UC-44
                main.2).
            join_codes: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            folder: the folder whose founding record fails its check.
            shared_by: the person who shared it, as the storage reports it.
        """
        return [
            folder.shown()
            for folder in self._folders_to_join.listed_for(storage_account)
            if self._founding_record_matches(folder, join_codes)
            and not self._founding_record_is_valid(folder)
        ]

    def list_folders_with_founding_record(
        self, storage_account: StorageAccountId
    ) -> list[SharedFolder]:
        """Lists the shared folders that hold a founding record.

        Use-case steps: UC-44 E12.1.

        Effects outside PACHA's files:
            Reads the folders shared with the account (UC-44 E12.1).

        Args:
            storage_account: The storage account is one the storage confirmed for her (UC-44
                main.2).

        Returns:
            Each field of the result and the data it comes from:
            folder: the folder that holds a founding record.
            shared_by: the person who shared it, as the storage reports it.
        """
        return [
            folder.shown()
            for folder in self._folders_to_join.listed_for(storage_account)
            if folder.founding_record is not None
        ]

    def list_late_acts(self, coordinator: PersonId) -> list[LateActsSummary]:
        """Lists, in groups, the acts that do not count and that a coordinator may count.

        Gives a coordinator what arrived too late, and what a coordinator discarded, by author,
        batch and reason, so that she decides each group in one act. Use-case steps: UC-05 V4.1,
        UC-06 V6.1, UC-45 E2.1, UC-48 E10.2.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (CE-7,
                D-190).

        Returns:
            Each field of the result and the data it comes from:
            author: the author in each record's envelope (D-580).
            author_name: her name as the people list shows it.
            batch: the batch that the acts belong to, empty for acts outside any batch (CE-7).
            reason: the one reason why the acts of the group do not count (CE-7, D-370).
            left: true once a coordinator left the acts, and for answers that a coordinator
                discarded (D-967); acts that arrive after she left a group form a group of their
                own.
            acts: the acts in arrival order, each with its record, type, sequence, field and
                arrival; never an answer's value or a message's text (UC-09 V3).
        """
        del coordinator  # The role matrix judged her (D-190).
        uncounted = self._collaborators.annotation.uncounted_answers()
        with self._own.transaction() as connection:
            groups = late_acts_in(connection, uncounted)
            people = {
                group.author: MembershipRows(connection).person(group.author) for group in groups
            }
        # The deletion of a person takes her row away and leaves her acts, which then name nobody.
        names = {
            author: "" if person is None else person.full_name or ""
            for author, person in people.items()
        }
        return [
            LateActsSummary(
                author=group.author,
                author_name=names[group.author],
                batch=group.batch,
                reason=group.reason,
                left=group.left,
                acts=tuple(
                    LateActItem(
                        record=act.record,
                        record_type=act.record_type,
                        sequence=act.sequence,
                        field=act.field,
                        arrived_at=act.arrived_at,
                    )
                    for act in group.acts
                ),
            )
            for group in groups
        ]

    def list_organisations_found(
        self, storage_account: StorageAccountId, join_codes: set[str]
    ) -> list[OrganisationFound]:
        """Lists the organisations whose shared folders the storage account can reach.

        Each listed organisation's join code also matches. A folder opens only when both hold,
        so a look-alike folder or a forged founding record never shows as the organisation
        (UC-44 E5, E12; D-268, D-773).

        Use-case steps: UC-44 main.1, UC-44 V5.1.

        Preconditions:
            P2: The storage has accounts (UC-44 E3).
            P3: Each pasted join code is valid and carries a client PACHA can use (UC-44 E11, UC-44
                main.1).

        Effects outside PACHA's files:
            Reads the folders shared with the account and their founding records (UC-44 main.2).

        Args:
            storage_account: The storage account is one the storage confirmed for her (UC-44
                main.2).
            join_codes: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            organisation: f.organisation (the OrganisationId of the founding record).
            name: the organisation's name in the founding record (C20.name).
            shared_by: the person who shared the folder, as the storage reports it.
        """
        return [
            found
            for folder in self._folders_to_join.list_again(storage_account)
            if self._founding_record_matches(folder, join_codes)
            and (found := self._folders_to_join.show(storage_account, folder)) is not None
        ]

    def list_organisations_offered(self, person: PersonId) -> list[OrganisationFound]:
        """Lists the organisations that the person may still join.

        Use-case steps: UC-44 V6.1.

        Effects outside PACHA's files:
            Reads the folders shared with her account and their founding records (UC-44 V6.1).

        Args:
            person: A person with this identifier exists in the organisation (UC-44 pre).

        Returns:
            Each field of the result and the data it comes from:
            organisation: f.organisation (the OrganisationId of the founding record).
            name: the organisation's name in the founding record (C20.name).
            shared_by: the person who shared the folder, as the storage reports it.
        """
        self._find_person(person)
        account = self._collaborators.secrets.login_account()
        if account is None:
            # A storage without accounts shares nothing with anyone (UC-44 E3, D-885).
            return []
        # Each local store holds one organisation, so she is a member of this store's alone and
        # may still join every other (D-776).
        joined = self._find_organisation().id
        # The contract keeps every shared folder whose founding record counts, so two folders
        # that name one organisation under two founders' keys both show, each with its sharer
        # (UC-44 V6.1, E12). A folder that the storage lists twice is still one folder, so its
        # path keeps one entry.
        offered: dict[str, OrganisationFound] = {}
        shared = self._collaborators.storage.folders_shared_with(account, ListingOccasion.START)
        for folder in shared:
            found = _organisation_found(folder)
            if found is not None and found.organisation != joined:
                offered.setdefault(folder.folder.folder, found)
        return list(offered.values())

    def list_refused_acts(self, coordinator: PersonId) -> list[dtos.RefusedAct]:
        """Lists the refused acts of other members that no coordinator can count, with their cause.

        The acts that a coordinator may count stay out: they arrived after their author's access
        or role ended, and a notice tells the coordinators of them (UC-10 E9.1, CE-7).

        Use-case steps: UC-10 E18.1, UC-10 E23.1.

        Preconditions:
            P2: The actor holds the coordinator role in force (UC-10 E23.1).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-10 pre).

        Returns:
            Each field of the result and the data it comes from:
            record_file: the file of the refused record: key, folder and number (S9).
            record: the record, empty when PACHA cannot read it.
            author: the author in the record's envelope (D-580).
            computer_key: the key that signed the file.
            reason: KeyRevoked, ActNotAllowed or Unreadable (UC-10 E18, E23).
            arrived_at: the arrival time of the file (D-370).
        """
        # The enforcement point of the local API admits only a coordinator in force, as the role
        # matrix gives it, so the service itself checks no role (D-190).
        del coordinator
        with self._own.transaction() as connection:
            return ExchangeReads(connection).refused_acts()

    def list_role_permissions(self, coordinator: PersonId) -> list[RolePermissions]:
        """Lists what each role may do and which folders it holds.

        Use-case steps: UC-36 V5.1.

        Preconditions:
            P2: The actor holds the coordinator role in force (UC-36 V5.1).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-36 pre).

        Returns:
            Each field of the result and the data it comes from:
            role: each value of the Role enumeration (C21.role).
            use_cases: the role matrix: the use cases the role may start, and the part of a use case
                when it may do only that part (D-190, D-606).
            folders: the folders the role holds: shared folder, coordinators' folder for the
                coordinator, third folder for coordinator, expert and specialist (D-354, D-955).
        """
        del coordinator  # The role matrix judged her (D-190).
        return self._role_matrix()

    def list_storage_places(self, access: StorageAccess) -> list[StoragePlace]:
        """Lists the places in the storage where the organisation's folders may go.

        Use-case steps: UC-46 main.1, UC-46 E2.2.

        Effects outside PACHA's files:
            Reads the places of the storage, with the user name and password for a drive without
            accounts (UC-46 main.1, UC-46 E2.2).

        Args:
            access: The storage account of the access is one the storage confirmed for her, or none
                where the storage has no accounts (UC-46 main.1, UC-46 E2).

        Returns:
            Each field of the result and the data it comes from:
            place: the identifier of the place in the storage.
            name: the name of the place as the storage shows it.
            kind: an own drive, a shared drive or a folder of a network drive (D-1023).
        """
        return self._collaborators.storage.places_for(access)

    def make_computer_key(self, member: PersonId) -> None:
        """Makes a new key for this computer after a restore or a copy.

        The operation registers the key under the person's record and tells the coordinators; the
        operation register_computer_key does the same for a computer she adds (UC-44 V4).

        Use-case steps: UC-10 E12.2.

        Preconditions:
            P2: This computer found, before it sent, a record file of its key that it does not
                remember sending, and she confirmed the new key (UC-10 E12.1, UC-10 E12.2).

        Postconditions:
            Q1: This computer has a new signing key registered under her person (D-361).

        Effects outside PACHA's files:
            Stores the new key in the operating system's secure store (UC-10 E12.3, D-885).

        Arrival:
            Other computers trust the new key once a coordinator's computer countersigns its
            registration (UC-10 E12.3; D-954).

        Records:
            ComputerKeyRegistration (D-361, D-580).

        Args:
            member: A person with this identifier exists in the organisation (UC-10 pre).
        """
        self._find_person(member)
        with self._own.transaction() as connection:
            old_keys = MembershipRows(connection).keys_of(member)
        secrets = self._collaborators.secrets
        new_key = ComputerKey.create(member, clock=self._collaborators.clock)
        secrets.store_key(new_key)
        # The new key signs its own registration, as the first act of a new computer, and a
        # coordinator's computer countersigns it later (D-954).
        maker = RecordMaker(self._collaborators.clock, new_key.computer_key)
        self._send([new_key.record_of(maker, act="make_computer_key")])
        # Another computer may hold the old key too, and two writers of one key would clash in
        # its series, so this computer never signs with the old key again (D-601).
        for key in old_keys:
            secrets.forget_private_key(key)

    def pack_bundles(self, coordinator: PersonId) -> None:
        """Packs the record files of each past week not yet bundled into one bundle per folder.

        The operation records each bundle's fingerprint.

        Use-case steps: UC-10 V4.1.

        Preconditions:
            P2: The actor holds the coordinator role in force (UC-10 V4.1).

        Postconditions:
            Q1: One bundle exists for each folder and each past week not yet bundled; its
                fingerprint is recorded in a signed record (UC-10 V4.2).

        Effects outside PACHA's files:
            Writes each bundle into the folder of the cloud store, unchanged record files inside
            (UC-10 V4.2).

        Arrival:
            A new computer checks each bundle against the signed record of its fingerprint (UC-10
            V2.3; E25).

        Records:
            Bundle (D-581, D-580).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-10 pre).
        """
        # A store that does not answer stops the act, as for every act on the store (B1). A
        # bundle that fails its check after upload goes up again, three times at most (B2). After
        # the third failure this computer sends the bundle no more, and every coordinator hears
        # of it (UC-10 E29, D-971).
        # The exchange holds the cloud store and the folders, and each exchange of a
        # coordinator's computer packs the same way, so the act lives in one place (D-596).
        self._collaborators.exchange.pack_bundles(coordinator)

    def register_computer_key(
        self,
        storage_account: StorageAccountId | None,
        organisation: OrganisationId,
        credentials: DriveCredentials | None,
    ) -> None:
        """Registers the key of a new computer for a person who already signed up.

        Use-case steps: UC-44 V4.1.

        Preconditions:
            P3: A person record of the organisation matches her account: she already signed up on
                another computer (UC-44 V4.1, UC-44 V4).
            P4: The storage account that writes the registration is the contact in her person file,
                or, on a network drive, the registration proves that its author knows her PACHA
                password (UC-44 E15, D-812, D-1003).

        Postconditions:
            Q1: This computer has a signing key for the organisation, registered under her person.

        Effects outside PACHA's files:
            Stores the new key in the operating system's secure store (UC-44 V4.1, D-885).

        Arrival:
            The key counts once the first coordinator's computer that receives the registration
            countersigns it (UC-44 V4.1; D-954).

        Records:
            ComputerKeyRegistration (D-361, D-580).

        Args:
            storage_account: The storage account is one the storage confirmed for her, or none where
                the storage has no accounts (UC-44 V4.1, UC-44 E3).
            organisation: An organisation with this identifier is among those found, and its
                founding record carries its founder's valid signature (UC-44 V4.1).
            credentials: The contract states no precondition on this argument.

        Raises:
            ComputerLoginInUse: Another person, or another storage account, already uses PACHA under
                this computer login (UC-44 E7).
        """
        # No record keeps a person's PACHA user name or password, so nothing here or in the
        # countersigning check can judge the credentials of a network drive yet (P4, D-1003);
        # the design page lists this open point.
        del credentials
        collaborators = self._collaborators
        joined = self._find_joined_organisation(organisation)
        a_person = self._find_person_by_account(storage_account, joined)
        login = LocalLogin(
            self._people_with_a_key_here,
            lambda _account: None if a_person is None else a_person.id,
            account=collaborators.secrets.login_account(),
        )
        if login.holds_another(storage_account):
            raise errors.ComputerLoginInUse(str(storage_account))
        new_key = ComputerKey.create(
            _signed_up(a_person, storage_account).id, clock=collaborators.clock
        )
        # The secure store takes the key before any record exists, so a store that refuses leaves
        # no registration of a key that this computer lacks (UC-44 V4.1, D-885).
        collaborators.secrets.store_key(new_key)
        # The new computer offers her later the folders shared with her account, as the computer
        # where she signed up does (UC-44 V6.1, D-776).
        self._keep_login_account(storage_account)
        # The new key signs its own registration, as the first act of a new computer, and the
        # first coordinator's computer that receives it countersigns it (D-954). The act tells the
        # shell to tell the coordinators about the added computer (UC-44 V4.1).
        maker = RecordMaker(collaborators.clock, new_key.computer_key)
        self._send([new_key.record_of(maker, act="register_computer_key")])

    def reject_key_registration(
        self, coordinator_computer: ComputerKeyId, computer_key: ComputerKeyId, reason: str
    ) -> None:
        """Rejects the registration of a computer key, with the reason.

        The first coordinator's computer that receives the registration refuses to countersign it.
        Use-case steps: UC-10 V6.1, UC-10 E15.2, UC-44 E15.1.

        Postconditions:
            Q1: The key registration is marked rejected with its reason; every computer applies
                nothing from the files the key signs (UC-10 E15).

        Records:
            RegistrationRejection (D-954, D-580).

        Args:
            coordinator_computer: A trusted key of an active coordinator has this identifier on this
                computer (UC-10 V6.1, UC-10 E30, UC-44 main.4).
            computer_key: A key registration with this identifier waits on this computer (UC-10
                V6.1, UC-44 main.4).
            reason: The reason is not empty (UC-10 V6.1, UC-44 E15.1).
        """
        registered = self._find_key_by_id(computer_key)
        rejection = registered.reject(coordinator_computer, reason)
        maker = RecordMaker(self._collaborators.clock, coordinator_computer)
        author = self._holder_here(coordinator_computer)
        self._send([rejection.record_of(maker, registered, author)])

    def remove_misplaced_copy(
        self, coordinator: PersonId, misplaced_copy: RecordFileRef, found_in: FolderKind
    ) -> None:
        """Removes a misplaced copy of a record file from the folder where it was found.

        The first coordinator's computer that finds the copy removes it at once and tells every
        coordinator what it removed and from where. Use-case steps: UC-10 E17.3, UC-10 E22.1.

        Preconditions:
            P4: The actor holds the coordinator role in force (UC-10 E22.1, UC-10 E17.3, D-970).

        Postconditions:
            Q1: The copy is gone from found_in (UC-10 E22.1, E17.3; D-970).
            Q2: A record MisplacedCopyRemoval in the coordinators' folder names the copy and
                found_in, so every coordinator learns what was removed and from where (D-970).

        Effects outside PACHA's files:
            Removes the copy from found_in in the cloud store, through rclone (UC-10 E22.1, UC-10
            E17.3, D-970, D-987).

        Arrival:
            Every computer that took the copy deletes its own copy (UC-10 E22.1, E17.3; D-970).

        Records:
            MisplacedCopyRemoval (D-970, D-580).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-10 pre).
            misplaced_copy: A copy of the record file with this reference lies in found_in (UC-10
                E22.1, UC-10 E17.3).
            found_in: This folder has wider readers than the folder that the copy's signed first
                line names, or the copy holds the text of a record that a coordinator blanked (UC-10
                E22.1, UC-10 E17.3, D-354, D-955, D-987).
        """
        # The exchange holds the cloud store and the folders, and its own arrival check calls
        # the same removal at once, so the act lives in one place (D-970).
        self._collaborators.exchange.remove_misplaced_copy(coordinator, misplaced_copy, found_in)

    def replace_storage_client(self, coordinator: PersonId, client: StorageClient) -> None:
        """Creates a client record, signed by the coordinator.

        The record replaces the client in the founding record.

        Use-case steps: UC-46 V3.1.

        Preconditions:
            P2: The actor holds the coordinator role in force (UC-46 V3.1).

        Postconditions:
            Q1: A client record signed by the coordinator replaces the client in the founding
                record; the founding record itself stays as it is (TC-15).

        Arrival:
            Every other computer takes the client record at its next synchronisation, through the
            old client while it still works (UC-46 V3.3).

        Records:
            ClientRecord (D-580, D-772).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-46 pre).
            client: The new client carries a client identifier and passes PACHA's check (UC-46 V3.1,
                UC-46 V3.2, UC-46 E11).
        """
        collaborators = self._collaborators
        with self._own.transaction() as connection:
            rows = MembershipRows(connection)
            founding = rows.founding_record()
            if founding is None:
                # P1 names a person of the organisation (UC-46 pre), so a data folder that founded
                # or joined none means the caller broke it, which the local API answers with 404.
                message = "no organisation is founded in this store, so it has no client to replace"
                raise UnknownIdentifierError(message)
            # The founding record never changes (TC-15), so the first client record names no record
            # as superseded; a later one supersedes the client record before it (D-899, D-580).
            replaces = rows.latest_client_record()
            keys = rows.keys_of(coordinator)
        signer = self._signer_of_this_computer(keys)
        # The secret is kept before the record is signed, so a refusal of the secure store leaves
        # no record whose client the join code could not carry (UC-46 V3.2).
        self._keep_client_secret(client)
        maker = RecordMaker(collaborators.clock, signer.key)
        replacement = founding.replace_client(
            domain.StorageClient.create(client),
            maker=maker,
            author=coordinator,
            replaces=replaces,
        )
        collaborators.outbox.append(replacement.record)
        collaborators.bus.hand_on_waiting([replacement.record])

    def revoke_computer_key(
        self, coordinator: PersonId, person: PersonId, computer: ComputerId
    ) -> None:
        """Revokes the key of one of the person's computers.

        The computer is lost, stolen or no longer the person's. Use-case steps: UC-36 V4.1, UC-36
        E12.1.

        Preconditions:
            P4: The actor holds the coordinator role in force (UC-36 V4.1).

        Postconditions:
            Q1: The key of the computer is revoked; the envelope of the record names the coordinator
                and the time (D-580). Answers signed before stay valid and later ones are rejected
                (D-361, D-600).

        Arrival:
            The revocation counts from its arrival at the cloud store; a file signed by the key with
            neither stamp nor witness counts for nothing (UC-36 V4.2; D-603).

        Records:
            ComputerKeyRevocation (D-361, D-580).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-36 pre).
            person: A person with this identifier exists in the organisation (UC-36 pre).
            computer: A computer with this identifier is connected to the person (UC-36 V4.1).
        """
        a_key = self._find_key(person, computer)
        revocation = a_key.revoke()
        # The coordinator's own key on this computer signs the act, so the envelope names her and
        # the trusted time, and every computer checks her role on arrival (D-580, D-190).
        self._send([revocation.record_of(self._maker_of(coordinator), coordinator)])

    def sign_up(self, storage_account: StorageAccountId | None, request: SignUpRequest) -> None:
        """Creates a person in the organisation from the sign-up request, with her key.

        Use-case steps: UC-44 main.3, UC-44 E2.2.

        Preconditions:
            P3: The full name and the display name are not empty, and she accepted the commitment of
                her organisation (UC-44 main.3, UC-44 E6, UC-44 E2, UC-44 V2, D-811).

        Postconditions:
            Q1: If a_person->isEmpty(): a new person exists when no coordinator recorded her: a
                member awaiting a role.
            Q2: If a_person->isEmpty(): the new person has her full name.
            Q3: If a_person->isEmpty(): the new person has the language she chose.
            Q4: If a_person->isEmpty(): the new person belongs to the organisation.
            Q5: The person has the display name she wrote, also when a coordinator recorded her
                first (D-810).
            Q6: If a_person->notEmpty(): a recorded person has the language she chose.
            Q7: This computer has its own signing key for the organisation, registered under her
                person.

        Effects outside PACHA's files:
            Writes her full name, display name and the fingerprint of her contact into her person
            file in the shared folder (UC-44 main.3, D-770, D-933).
            Stores this computer's signing key in the operating system's secure store (UC-44 main.4,
            D-885).

        Arrival:
            Her key counts once a coordinator's computer countersigns its registration; on a network
            drive a first sign-up waits until a coordinator confirms it (UC-44 main.4, E2; D-954,
            D-1003).

        Records:
            Person (D-265, D-580).
            ComputerKeyRegistration (D-361, D-580).

        Args:
            storage_account: The storage account is one the storage confirmed for her, or none where
                the storage has no accounts (UC-44 main.3, UC-44 E3, UC-44 E2).
            request: The organisation of the request is among those found, and its founding record
                carries its founder's valid signature (UC-44 main.2, UC-44 main.3).

        Raises:
            DisplayNameInUse: Another member of the organisation already uses the display name
                (UC-44 E6, I-01).
            ComputerLoginInUse: Another person, or another storage account, already uses PACHA under
                this computer login (UC-44 E7).
            shared_kernel.errors.InvalidInputError: She declined the commitment, or a name is empty
                or holds only spaces, which P3 leaves to the form (UC-44 V2, E6); the local API
                answers 422.
        """
        # The form is judged before any read or write, since a person who declined the commitment
        # leaves nothing of herself and takes no copy of the organisation (UC-44 V2, D-959).
        domain.refuse_unfinished_form(request)
        collaborators = self._collaborators
        # The folder precedes every write, since the person files and the records lie in it.
        organisation = self._join_organisation(storage_account, request.organisation)
        a_person = self._find_person_by_account(storage_account, organisation)
        taken = self._find_person_with_display_name(request.display_name)
        if taken is not None and (a_person is None or taken.id != a_person.id):
            raise errors.DisplayNameInUse(request.display_name)
        if self._is_used_in_person_files(request.display_name, storage_account):
            raise errors.DisplayNameInUse(request.display_name)
        login = LocalLogin(
            self._people_with_a_key_here,
            lambda _account: None if a_person is None else a_person.id,
            account=collaborators.secrets.login_account(),
        )
        if login.holds_another(storage_account):
            raise errors.ComputerLoginInUse(str(storage_account))
        clock = collaborators.clock
        if a_person is None:
            member = organisation.enrol(
                request.full_name, request.display_name, request.language, clock=clock
            )
        else:
            member = a_person.adopt(request.display_name, request.language)
        key = ComputerKey.create(member.id, clock=clock)
        # The outside effects come before the records, so a store or a secure store that refuses
        # leaves PACHA with no record of a person whose file or key does not exist (B1 of sign_up,
        # D-370). The key comes before the file: after a refused key no record names the person, so
        # nothing would erase her file, and her display name would stay taken (UC-44 E6, D-770).
        collaborators.secrets.store_key(key)
        # The note comes before the write, since a store that fails may have kept the file.
        self._people_with_files_from_here.add(member.id)
        # The contact of her file is the account that the storage confirmed: for a person that
        # nobody recorded it is the contact (UC-44 main.3).
        collaborators.storage.write_person_file(
            PersonFiles(
                person=member.id,
                full_name=request.full_name,
                display_name=request.display_name,
                contact=None if storage_account is None else str(storage_account),
            )
        )
        # A later start offers her the folders that other organisations share with the account of
        # her login, so the login keeps the account that she joined with (UC-44 V6.1, D-776).
        self._keep_login_account(storage_account)
        # The new key signs every record of the sign-up, since no other key of hers exists on this
        # computer (UC-44 main.4).
        maker = RecordMaker(clock, key.computer_key)
        made = [
            member.record_of(maker) if a_person is None else member.adoption_record_of(maker),
            key.record_of(maker),
        ]
        collaborators.outbox.append(*made)
        collaborators.bus.hand_on_waiting(made)
        with self._own.transaction() as connection:
            MembershipRows(connection).keep_full_name(member.id, request.full_name)
        self._run_first_exchange(member.id)

    def synchronise(
        self, member: PersonId, trigger: SynchronisationTrigger, scope: SynchronisationScope
    ) -> None:
        """Exchanges changes with the organisation's cloud store for the person.

        The exchange covers the scope that the trigger names.

        The computer sends what waits in its outbox and receives and checks the records of the
        folders it may read. Use-case steps: UC-10 main.1, UC-10 V1.1, UC-10 V2.2, UC-10 V3.1, UC-10
        E12.2, UC-11 V1.1.

        Preconditions:
            P2: A cloud store is configured for the organisation: Google Drive, OneDrive or a
                network drive (UC-10 pre, D-812).

        Postconditions:
            Q1: If trigger = #Request or trigger = #UrgentAct or trigger = #Closing or trigger =
                #ConnectionReturned or minutesSinceLastSend() >= 15: one signed record file exists
                in the cloud store for each folder that has new records (UC-10 main.2; D-581).
            Q2: Each sent file carries the stamps of two notaries; the later one is its arrival time
                (D-370, D-597).
            Q3: The records of the files that reached the cloud store leave the outbox.
            Q4: Each received record that fails the check stays in the history, marked not counted
                with its reason (D-370).

        Effects outside PACHA's files:
            Sends one record file for each folder with new records, and receives the files of the
            folders this computer may read, through rclone (UC-10 main.2, D-263, D-584).
            Asks two time-stamp authorities for a stamp over each file's fingerprint (UC-10 main.2,
            TC-16, D-597).

        Arrival:
            A sent record counts only once it passes the arrival check at the cloud store; a
            received file counts only once its signed last line has arrived whole (UC-10 main.2;
            D-370, D-590).

        Records:
            RecordFile (D-581, D-580).

        Args:
            member: A person with this identifier exists in the organisation (UC-10 pre).
            trigger: The contract states no precondition on this argument.
            scope: The contract states no precondition on this argument.

        Raises:
            KeyFilesNotRemembered: The cloud store holds a record file of this computer's key that
                this computer does not remember sending (UC-10 E12).
        """
        exchange = self._collaborators.exchange
        try:
            exchange.run(member, trigger, scope)
        except KeyFilesNotRemembered:
            self._new_key_needed = True
            raise
        self._new_key_needed = False
        # Each Monday the first coordinator's computer to synchronise packs every past week not
        # yet bundled, after the records of this exchange told it which weeks another computer
        # packed first (UC-10 V4.1, D-596). A store that fails meanwhile leaves the weeks for the
        # next exchange, as a failed exchange leaves its records (D-590).
        if exchange.packs_for(member):
            with contextlib.suppress(CloudStoreError):
                self.pack_bundles(member)

    def update_person(
        self, coordinator: PersonId, person: PersonId, changes: PersonChanges
    ) -> None:
        """Changes a person's roles, specialties or status.

        Use-case steps: UC-36 main-update.1, UC-36 V2.1, UC-36 V3.1, UC-36 V10.2, UC-36 E12.1.

        Preconditions:
            P3: The actor holds the coordinator role in force (UC-36 main-update.1).
            P5: A role to remove is held by the person, and a specialist grant carries its end date
                and both time limits (UC-36 main-update.1, UC-36 V2.1, I-02).

        Postconditions:
            Q1: One role grant exists for each role to grant.
            Q2: Each grant holds its role.
            Q3: Each grant is valid from now to the end date of a specialist, and with no end for
                the other roles.
            Q4: Each grant belongs to the person.
            Q5: If g.role = #specialist: a specialist grant holds the time limit of each escalation.
            Q6: If g.role = #specialist: a specialist grant holds the time limit of each review
                batch.
            Q7: Each grant of a role to remove records when it was removed.
            Q8: If changes.specialty->notEmpty(): the person holds exactly the taxonomic groups of
                the new specialty.
            Q9: If changes.status->notEmpty(): the person has the status the coordinator chose.
            Q10: If a_person.status = #Inactive and changes.roles_to_grant->notEmpty() and
                changes.status->isEmpty(): a person set inactive becomes active again when a role is
                granted to her.

        When ``changes.recorded_as`` names an entry, a person whom a coordinator recorded before
        she signed up on a network drive, the act also joins the two (UC-44 E2.4, D-1114):

            The sign-up takes the entry's contact and keeps the names that she wrote herself.
            The entry no longer exists, as after delete_person.

        Effects outside PACHA's files:
            Writes the entry's contact into the sign-up's person file of the coordinators' folder
            (D-770, D-1114).
            Shares or withdraws the shared folder, the coordinators' folder and the third folder as
            the roles she holds change, through the storage where it allows it, and removes her from
            the members of a shared drive when she loses the coordinator role or is set inactive
            (UC-36 main-update.2, D-354, D-357, D-955).
            Makes a spare key for a person who becomes a coordinator and prints it as a recovery
            code (UC-36 post, D-1004).

        Arrival:
            A grant, a removal or a status counts once its record passes the arrival check, and the
            folders move only then (UC-36 main-update.2; V2.2; V3.2; D-370, D-896).

        Records:
            RoleGrant (D-265, D-580).
            Person (D-265, D-580).
            Those of delete_person for the entry of ``changes.recorded_as`` (D-1114).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-36 pre).
            person: A person with this identifier exists in the organisation (UC-36 pre).
            changes: Every taxonomic group named in the changes exists in the organisation's species
                list (UC-36 main-update.1, UC-36 V2.1, D-768).

        Raises:
            PersonHoldsOpenAssignment: The person to set inactive, or the entry to join, holds an
                assignment that is Issued or Being worked (UC-36 E3).
            OwnChangeNeedsAnotherCoordinator: The coordinator selected herself to set inactive or
                strip of the coordinator role while another active coordinator exists (UC-36 E6).
            LastActiveCoordinator: The change would leave the organisation without an active
                coordinator (UC-36 E9, UC-36 main-update.1).
            PersonChangedMeanwhile: Another coordinator changed the person after the version this
                coordinator read (UC-36 E8).
            AnonymisedStaysInactive: The person to set active again, or the entry to join, is
                anonymised (UC-36 E13).
            PersonHoldsRecords: The entry to join has a display name, a computer or a record that
                she signed (UC-36 E2).
            shared_kernel.errors.InvalidInputError: The changes name an entry, and the person is no
                sign-up that waits for a coordinator, the changes give her no role, or the
                organisation's storage has accounts; the local API answers 422.
        """
        collaborators = self._collaborators
        target = self._find_person(person)
        # The guards come in the order of the design's exceptions, X1 to X5, and each reads only
        # what it needs (UC-36 E3, E6, E9, E8, E13).
        steps_down = changes.status is PersonStatus.INACTIVE
        if steps_down and collaborators.assignments.open_of(person):
            raise errors.PersonHoldsOpenAssignment(str(person))
        steps_down = steps_down or Role.COORDINATOR in changes.roles_to_remove
        others = {p.id for p in self._find_active_coordinators() if p.id != person}
        if steps_down and coordinator == person and others:
            raise errors.OwnChangeNeedsAnotherCoordinator(str(person))
        if steps_down and not others:
            raise errors.LastActiveCoordinator(str(person))
        read_version = self._collaborators.people_read.last_seen(coordinator, person)
        if read_version is not None and target.superseded_since(read_version):
            raise errors.PersonChangedMeanwhile(str(person))
        if target.get_anonymised() and (
            changes.status is PersonStatus.ACTIVE or changes.roles_to_grant
        ):
            raise errors.AnonymisedStaysInactive(str(person))
        entry = self._find_entry_to_join(target, changes)
        maker = self._maker_of(coordinator)
        before = target.version()
        made = target.apply(changes, maker=maker, author=coordinator)
        if entry is not None:
            # The file comes before the records, so a store that does not answer leaves both people
            # as they were. The entry's own file goes only once her removal arrives (D-370).
            collaborators.storage.write_contact_file(person, entry.contact)
            made.extend(self._removal_of(entry.person, maker, coordinator))
        if made:
            self._send(made)
        if entry is not None:
            # No record carries the contact (D-770), so the handlers cannot write it.
            with self._own.transaction() as connection:
                MembershipRows(connection).put_person_names(person, target.full_name, entry.contact)
        self._note_change(coordinator, person, before, made)

    def write_confidentiality_commitment(self, coordinator: PersonId, text: str) -> None:
        """Saves the text of the confidentiality commitment that each member accepts at sign-up.

        The coordinator accepts the text by saving it, so the act writes no separate acceptance.
        Use-case steps: UC-46 main.4.

        Postconditions:
            Q1: A record ConfidentialityCommitment in the shared folder carries the text, because a
                person who signs up reads that folder before she has a role (UC-44 main.3; D-959,
                D-992).
            Q2: get_sign_up_prefill returns the text of the latest such record in the record series,
                so the new text counts once its record arrives; a person who accepted an earlier
                text is not asked again (UC-44 main.3; D-694, D-959).
            Q3: The checklist step WriteConfidentialityCommitment shows marked, since a commitment
                exists (UC-46 main.4; D-813).

        Arrival:
            The text becomes the one that members accept at sign-up once its record arrives and
            counts, until a later such record arrives (UC-44 main.3; D-370, D-694).

        Records:
            ConfidentialityCommitment (D-959, D-992, D-580).

        Args:
            coordinator: The person holds the coordinator role in force (UC-46 main.4, D-992,
                D-190).
            text: The text holds at least one character that is not white space, such as a letter
                (UC-46 main.4, D-959).

        Raises:
            shared_kernel.errors.InvalidInputError: The text holds nothing but white space, which
                P2 leaves to the form (UC-46 main.4); the local API answers 422.
        """
        commitment = ConfidentialityCommitment(self._find_organisation().id, text)
        # She writes the text on her own computer and accepts it by writing it, so her own key
        # signs the one record of the act (UC-46 main.4, D-992).
        self._send([commitment.record_of(self._maker_of(coordinator), coordinator)])

    def _note_read(self, coordinator: PersonId, person: PersonId) -> RecordVersion:
        """Remember the version of a person that a coordinator sees, and give it.

        ``get_person`` calls it when a coordinator opens a record, so that her next change compares
        with what she saw (UC-36 E8). The contract gives ``update_person`` no argument that
        carries the version, so the service notes it per coordinator and person.

        Args:
            coordinator: The coordinator who reads.
            person: The person she reads.

        Returns:
            The version.
        """
        version = self._find_person(person).version()
        self._collaborators.people_read.note_read(coordinator, person, version)
        return version

    def _note_change(
        self, coordinator: PersonId, person: PersonId, before: RecordVersion, made: list[Record]
    ) -> None:
        """Remember the version of a person that a coordinator's own act wrote.

        She wrote what she sees now, so her next change to this person is not «meanwhile». When
        PACHA takes the act back, her note returns to the version that she last read, or to the
        one that the act replaced when she had read none (UC-01 E6).

        Args:
            coordinator: The coordinator who made the act.
            person: The person whom the act changed.
            before: The version that the act replaced.
            made: The records of the act; none when it changed nothing.
        """
        version = self._find_person(person).version()
        read = self._collaborators.people_read
        if made:
            read.note_change(
                coordinator, person, over=before, version=version, by=made[0].identifier
            )
        else:
            read.note_read(coordinator, person, version)

    def _summarise(self, person: Person, at: dt.datetime) -> PersonListItem:
        """Give a person's line in a list, with the open load that Annotation's view counts.

        Her open load is the count of her Issued and Being worked assignments, which the view of
        open assignments returns (UC-36 main-list; BC1 view). The sequence diagrams call
        ``AssignmentView.open_load``, which gives the same count. The module's port has no
        ``open_load``, because ``update_person`` reads ``open_of`` too and one read serves both.
        """
        open_load = len(self._collaborators.assignments.open_of(person.id))
        return person.summarise_item(open_load, at)

    def _waiting_here(self) -> _WaitingHere:
        """Read this computer's records that have not arrived yet, once for one query (D-1091)."""
        return _WaitingHere.of(self._collaborators.waiting)

    def _describe_grants(
        self, person: Person, at: dt.datetime, waiting: _WaitingHere
    ) -> list[RoleHeld]:
        """Describe the grants in force of a person, each with the author and time of its record.

        Step 3.1 of get_person describes each grant, and ``Person.describe`` takes the result,
        since only the service reads the envelopes. The module's file keeps a grant's record once
        it arrived, and this computer's waiting records hold a grant made here until then (D-580,
        D-1091). A record whose file went up and has not been read back yet sits in neither place
        until the next exchange reads it. Until then its grant shows an empty author and the start
        of its validity, which the coordinator's act set, so the query still answers for a person
        who exists (P2).
        """
        held = []
        for grant in person.role_grants:
            if not role_grant_at(grant.validity, grant.removed_at, at).in_force:
                continue
            envelope = None if grant.record is None else self._envelope_of(grant.record, waiting)
            if envelope is None:
                held.append(grant.describe("", grant.validity.start))
            else:
                author, made_at = envelope
                held.append(grant.describe(self._name_of(author), made_at))
        return held

    def _envelope_of(
        self, record: RecordId, waiting: _WaitingHere
    ) -> tuple[PersonId, dt.datetime] | None:
        """Give the author and the time in a record's envelope, arrived or waiting here, or None."""
        with self._own.transaction() as connection:
            arrived = MembershipRows(connection).envelope_of(record)
        if arrived is not None:
            return arrived
        made_here = waiting.records.get(record)
        return None if made_here is None else (made_here.author, made_here.time)

    def _removal_time(self, person: PersonId) -> dt.datetime:
        """Give the time in the envelope of a person's removal, arrived or waiting here.

        A removal whose file went up and has not been read back yet sits in neither place until
        the next exchange. The trusted clock's instant stands in for it, which changes the answer
        only when one of her grants ended in that span.
        """
        with self._own.transaction() as connection:
            arrived = MembershipRows(connection).arrived_removal_time(person)
        if arrived is not None:
            return arrived
        made_here = self._waiting_here().removal_of(person)
        return self._collaborators.clock.now() if made_here is None else made_here.time

    def _name_of(self, author: PersonId) -> str:
        """Give the name that a screen shows for the author of a record.

        The display name comes first, since every member sees it (D-810). A person who has not
        signed up yet has none, and her full name stands in; an anonymised or deleted author shows
        an empty name.
        """
        with self._own.transaction() as connection:
            found = MembershipRows(connection).person(author)
        if found is None:
            return ""
        return found.display_name or found.full_name or ""

    def _describe_device(
        self, key: ComputerKey, this_computer: ComputerKeyId | None, waiting: _WaitingHere
    ) -> ConnectedDevice:
        """Describe one of a person's computers, with its last arrival and its revocation.

        A revocation made here shows the key revoked at once, with its author, as UC-36 V4.2
        asks. Its arrival time stays empty until the record arrives, since the revocation counts
        from then (D-603).
        """
        with self._own.transaction() as connection:
            rows = MembershipRows(connection)
            last = rows.last_arrival_of_key(key.computer_key)
            arrived = rows.arrived_revocation(key.computer_key)
        revocation = None
        if arrived is not None:
            revocation = KeyRevocation(self._name_of(arrived.author), arrived.arrived_at)
        elif (made_here := waiting.revocation_of(key.computer_key)) is not None:
            revocation = KeyRevocation(self._name_of(made_here.author), None)
        return key.describe(this_computer, last, revocation)

    @staticmethod
    def _find_last_exchange(reads: ExchangeReads) -> LoggedExchange:
        """Give the exchange that started last, as the exchange log keeps it.

        Raises:
            UnknownIdentifierError: No exchange has ended on this computer.
        """
        last = reads.last()
        if last is None:
            message = "no exchange has ended on this computer"
            raise UnknownIdentifierError(message)
        return last

    def _key_here_of(self, person: PersonId) -> ComputerKeyId | None:
        """Give the person's key that this computer's secure store holds, or None.

        get_person names no key of its own, so the computer in use is the one whose key this
        computer's secure store holds. A person who has no key here, such as a member whose record
        a coordinator opens, has no computer in use.
        """
        with self._own.transaction() as connection:
            keys = MembershipRows(connection).keys_of(person)
        for key in keys:
            try:
                self._collaborators.secrets.signer_of(key)
            except SigningKeyMissingError:
                continue
            return key
        return None

    def _people_with_a_key_here(self) -> frozenset[PersonId]:
        """List the people whose signing key this computer's secure store holds (D-885).

        Returns:
            The people with a key that is not revoked and that the secure store keeps.
        """
        with self._own.transaction() as connection:
            pairs = MembershipRows(connection).people_with_keys()
        held: set[PersonId] = set()
        for holder, key in sorted(pairs):
            try:
                self._collaborators.secrets.signer_of(key)
            except SigningKeyMissingError:
                continue
            held.add(holder)
        return frozenset(held)

    def _person_named_here(self, account: StorageAccountId | None) -> PersonId | None:
        """Name the person whose contact in this computer's rows is the storage account.

        Steps that call it: get_signed_in_person 3, through ``LocalLogin``.

        Only the rows answer, never the storage: a storage sign-in that lapses leaves her record
        and this computer's key as they are, so PACHA still knows her (D-933). The rows hold the
        contacts typed on this computer and, on a coordinator's computer, those that its exchanges
        read in the coordinators' folder (D-770).

        Args:
            account: The storage account of this login; None on a storage with no accounts.

        Returns:
            The person, or None where no row holds the account.
        """
        if account is None:
            return None
        with self._own.transaction() as connection:
            found = MembershipRows(connection).person_by_contact(account)
        return None if found is None else found.id

    def _find_person_by_contact(self, contact: str) -> Person | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: create_person 2, get_person_by_contact 2, get_person_invitation 2 and
        sign_up 2 (through ``_find_person_by_account``).

        The rows hold a contact once this computer typed it or read it in the coordinators' folder.
        No record carries a contact (D-770), so a member who signed up herself has none here, nor
        has any other member on an annotator's computer. Her file in the shared folder still holds
        the fingerprint of her account, so ``_match_contact`` falls back to it. The lookup finds
        nobody for a person whose records have not reached this computer yet.

        Raises:
            CloudStoreError: When the rows hold no match and the store does not answer.
        """
        return self._match_contact(contact).known

    def _match_contact(self, contact: str) -> _ContactMatch:
        """Find whom a contact names, in the rows first and then in the shared person files.

        Steps that call it: those of ``_find_person_by_contact`` and ``_find_person_by_account``.

        The match takes the first person of the files who has a row here and is not anonymised,
        with the full name of her file where her row holds none. Failing her, the match keeps the
        newest file whose person has no record here, since a person who returned after a removal
        left an older file behind.

        Raises:
            CloudStoreError: When the rows hold no match and the store does not answer.
        """
        with self._own.transaction() as connection:
            held = MembershipRows(connection).person_by_contact(contact)
        if held is not None:
            return _ContactMatch(held)
        unarrived: PersonFileMatch | None = None
        for named in self._collaborators.storage.people_of_account(StorageAccountId(contact)):
            with self._own.transaction() as connection:
                rows = MembershipRows(connection)
                found, removed = rows.person(named.person), rows.is_removed(named.person)
            if removed or (found is not None and found.get_anonymised()):
                # Deleting a person removes her row and anonymising erases her contact, both for
                # good, and she returns as a new person (D-770). Her old file goes only once the
                # record of the act arrives, so until then it still matches her account, and the
                # next file may name the person she became.
                continue
            if found is None:
                # An identifier starts with the time of its making, so the greater is the newer.
                if unarrived is None or named.person > unarrived.person:
                    unarrived = named
                continue
            if found.full_name is None and named.full_name is not None:
                # No record carries a full name (D-770), so a computer that holds only her
                # records takes the name that the coordinator recorded from her person file,
                # which the sign-up form fills in (UC-44 main.3). A name that her row holds wins
                # over a later rewrite of the file, because every other query of this computer
                # reads the row, and one computer shows one name for her.
                found.take_full_name(named.full_name)
            return _ContactMatch(found)
        return _ContactMatch(None, unarrived)

    def _find_organisation(self) -> Organisation:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: create_person 3, delete_person 6 and sign_up 5 (through
        ``_join_organisation``, once the store holds the organisation).
        """
        with self._own.transaction() as connection:
            organisation = MembershipRows(connection).organisation()
        if organisation is None:
            # Every caller but sign_up acts inside an organisation that this store holds, so a
            # store without one means that the caller broke its precondition (D-776).
            message = "no organisation is founded or joined in this store"
            raise UnknownIdentifierError(message)
        return organisation

    def _find_person(self, person: PersonId) -> Person:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: update_person 2, anonymise_person 2, delete_person 2,
        change_display_name 3, change_language 2, get_language 2, get_person 2,
        get_anonymisation_warning 2 and 2 more.
        """
        with self._own.transaction() as connection:
            found = MembershipRows(connection).person(person)
        if found is None:
            # P2 of update_person and delete_person makes the caller name a person of the
            # organisation (UC-36 pre), so the local API answers a missing one with 404.
            message = f"no person {person} exists in this organisation"
            raise UnknownIdentifierError(message)
        return found

    def _find_active_coordinators(self) -> set[Person]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: update_person 4, delete_person 4 and list_active_coordinators 2.
        """
        with self._own.transaction() as connection:
            return MembershipRows(connection).active_coordinators(self._collaborators.clock.now())

    def _removal_of(self, person: Person, maker: RecordMaker, author: PersonId) -> list[Record]:
        """Make the records that remove a person and erase her names and contact.

        The records are her removal, the act that blanks her display name and one erasure for each
        of her person files. ``delete_person`` removes a person with them, and ``update_person``
        removes an entry that it joins to a sign-up. Each caller checks first that nothing points
        at the person.

        Args:
            person: The person to remove.
            maker: Makes the records with the key of this computer.
            author: The coordinator, who signs every record.
        """
        made = self._find_organisation().remove_member(person, maker=maker, author=author)
        files = sorted(self._find_person_files(person.id))
        made.extend(file.destroy().record_of(maker, author) for file in files)
        return made

    def _find_entry_to_join(self, sign_up: Person, changes: PersonChanges) -> _RecordedEntry | None:
        """Find the entry that a coordinator joins to a sign-up, or refuse the join (D-1114).

        A network drive has no accounts, so only the coordinator can say that the two are one
        person. On a web storage her account joined them when she signed up (UC-44 E2.4).

        Args:
            sign_up: The person whom the act changes.
            changes: The coordinator's change, which names the entry that she chose.

        Returns:
            The entry, or None when the change names none and so joins nobody.

        Raises:
            InvalidInputError: The storage has accounts, the person is no waiting sign-up, or the
                change gives her no role.
            PersonHoldsRecords: The entry already signed up, connected a computer or signed a
                record, so she is a person of her own (UC-36 E2).
            AnonymisedStaysInactive: The entry is anonymised, and whoever returns after that is a
                new person (UC-36 E13).
            PersonHoldsOpenAssignment: The entry holds an open assignment, which the removal would
                leave without its holder (UC-36 E3).
            CloudStoreError: This computer has not read the entry's contact in the store yet.
        """
        recorded_as = changes.recorded_as
        if recorded_as is None:
            return None
        entry = self._find_person(recorded_as)
        with self._own.transaction() as connection:
            rows = MembershipRows(connection)
            founding = rows.founding_record()
            sign_up_keys = rows.every_key_of(sign_up.id)
            entry_keys = rows.every_key_of(recorded_as)
        parameter = "changes"
        if founding is None or founding.has_join_code:
            message = "only an organisation on a network drive joins a sign-up to an entry by hand"
            raise InvalidInputError(parameter, message)
        # Her key counts here only once a coordinator confirmed her, so a person with a role or a
        # key, even a revoked one, is no sign-up that waits (UC-44 E2.4, D-1003).
        now = self._collaborators.clock.now()
        if sign_up.display_name is None or sign_up_keys or sign_up.roles_in_force(now):
            message = f"the person {sign_up.id} is no sign-up that waits for a coordinator"
            raise InvalidInputError(parameter, message)
        if not changes.roles_to_grant:
            # A role confirms her. Without one the entry would go while a coordinator could still
            # refuse her key, and the contact would be lost with her (D-1003).
            message = f"a join confirms the sign-up {sign_up.id}, so it gives her a role"
            raise InvalidInputError(parameter, message)
        signed = self._find_records_signed_by(recorded_as)
        if entry.display_name is not None or entry_keys or signed:
            raise errors.PersonHoldsRecords(str(recorded_as))
        if entry.get_anonymised():
            raise errors.AnonymisedStaysInactive(str(recorded_as))
        if self._collaborators.assignments.open_of(recorded_as):
            raise errors.PersonHoldsOpenAssignment(str(recorded_as))
        if entry.contact is None:
            # Another coordinator typed the contact, and the removal would erase the only file that
            # holds it. The next exchange that reaches the store reads that file (D-770).
            message = f"this computer has not read the contact of the entry {recorded_as} yet"
            raise CloudStoreError(message)
        return _RecordedEntry(entry, entry.contact)

    def _find_person_files(self, person: PersonId) -> set[PersonFile]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: anonymise_person 4, delete_person 5 and the join of update_person,
        which removes the entry (D-1114).

        Every person has a file in the shared folder for her names, and a file in the
        coordinators' folder for her contact when someone gave it (D-770). The module's file keeps
        no row of either, so the set names both files. Erasing a file that does not exist changes
        nothing, so the set may name a file she never had.
        """
        return {PersonFile(person, folder) for folder in domain.PERSON_FILE_FOLDERS}

    def _find_records_signed_by(self, person: PersonId) -> list[Record]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: delete_person 3 and the join of update_person, which removes the entry
        (D-1114).

        The rows of the record table, which the exchange writes as each record arrives, are the
        records that this computer knows of hers (S9).
        """
        with self._own.transaction() as connection:
            return MembershipRows(connection).records_signed_by(person)

    def _find_key(self, person: PersonId, computer: ComputerId) -> ComputerKey:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: revoke_computer_key 2, disconnect_computer 2 and get_connected_device 2.
        """
        with self._own.transaction() as connection:
            found = MembershipRows(connection).key_of_computer(person, computer)
        if found is None:
            # P3 makes the caller name a computer connected to the person (UC-36 V4.1, V6.3).
            message = f"no key of {person} belongs to computer {computer}"
            raise UnknownIdentifierError(message)
        return found

    def _find_person_by_account(
        self, storage_account: StorageAccountId | None, organisation: Organisation
    ) -> Person | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: sign_up 2, register_computer_key 2, get_sign_up_prefill 2 and
        get_sign_up_result 2.

        A storage with no accounts gives no account, and no person matches it. The person of a
        matching file is hers also before the coordinator's Person record reaches this computer,
        as on every new computer, so a sign-up never makes a second person (UC-44 main.3, D-770).

        Args:
            storage_account: The account that the storage confirmed, or None.
            organisation: The organisation whose shared folder holds the files.

        Returns:
            The person, or None when no row and no file matches. A person known from her file
            alone holds its full name, and her records bring the rest later.

        Raises:
            CloudStoreError: When the rows hold no match and the store does not answer.
        """
        if storage_account is None:
            return None
        match = self._match_contact(storage_account)
        if match.known is not None or match.unarrived is None:
            return match.known
        return Person(
            match.unarrived.person,
            match.unarrived.full_name,
            contact=None,
            display_name=None,
            # Her file holds no language, so she starts with PACHA's until she chooses (D-775).
            language=InterfaceLanguage.ENGLISH,
            organisation=organisation,
            specialties=frozenset(),
        )

    def _find_person_with_display_name(
        self, display_name: str, *, other_than: PersonId | None = None, arrived_only: bool = False
    ) -> Person | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: sign_up 3, change_display_name 2 and get_display_name_conflict 3.

        Of two people who hold the name, it returns the one whose record of it comes first in
        the record series (D-933). The person who asks for the name may hold it already, as
        after a clash of two display names (UC-44 E13), so change_display_name leaves her out
        and looks for another member. A name whose record still waits is in use for a person who
        asks for it (UC-44 E6), while get_display_name_conflict compares arrived records alone.
        """
        with self._own.transaction() as connection:
            return MembershipRows(connection).person_with_display_name(
                display_name, other_than=other_than, arrived_only=arrived_only
            )

    def _is_used_in_person_files(
        self, display_name: str, storage_account: StorageAccountId | None
    ) -> bool:
        """Tell whether another member's shared person file holds a display name (UC-44 E6).

        Steps that call it: sign_up 3.

        A new computer holds no other member's record before its first exchange, so
        ``_find_person_with_display_name`` finds nobody there. Every file that matches the account
        is her own, the one of a person she was before a removal included (D-770). So is a file
        that a failed sign-up sent earlier in this run of the core, because one login serves one
        person (UC-44 E7).

        Args:
            display_name: The display name that the person who signs up wrote.
            storage_account: The account that the storage confirmed, or None on a network drive.

        Raises:
            CloudStoreError: When the store does not answer.
        """
        storage = self._collaborators.storage
        holders = set(storage.people_with_display_name(display_name))
        holders -= self._people_with_files_from_here
        holders = {person for person in holders if self._takes_name_from_file(person)}
        # Matching an account costs one slow computation for each file (D-991), so PACHA matches
        # only where a file holds the name.
        if holders and storage_account is not None:
            holders -= {file.person for file in storage.people_of_account(storage_account)}
        return bool(holders)

    def _takes_name_from_file(self, person: PersonId) -> bool:
        """Tell whether this computer takes a person's display name from her shared file.

        Steps that call it: sign_up 3.

        The name that her row holds decides over her file, which keeps the name of her sign-up
        after she writes another (UC-44 E13.3). A deleted or anonymised person uses no name, and
        her file only waits for its erasure (D-770).
        """
        with self._own.transaction() as connection:
            rows = MembershipRows(connection)
            found, removed = rows.person(person), rows.is_removed(person)
        if found is None:
            return not removed
        return found.display_name is None and not found.get_anonymised()

    def _find_key_by_id(self, computer_key: ComputerKeyId) -> ComputerKey:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: countersign_key_registration 2, reject_key_registration 2 and
        get_computer_key_state 2.
        """
        waiting = waiting_registrations(self._own).get(computer_key)
        if waiting is None:
            # P2 makes the caller name a registration that waits here (UC-10 V6.1).
            message = f"no registration of key {computer_key} waits on this computer"
            raise UnknownIdentifierError(message)
        return waiting.key()

    def _find_spare_key(self, coordinator: PersonId) -> SpareKey:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: enter_recovery_code 2.
        """
        for spare in spare_keys(self._own).values():
            if spare.person == coordinator:
                return spare
        message = f"no counted founding record names a spare key of {coordinator}"
        raise UnknownIdentifierError(message)

    def _find_uncountersigned_key(self, coordinator: PersonId) -> ComputerKey:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: enter_recovery_code 4.
        """
        with self._own.transaction() as connection:
            keys = MembershipRows(connection).keys_of(coordinator)
        founder = founder_key(self._own)
        for key in keys:
            # The founder's first key is trusted from the organisation's founding record, and a
            # countersigned key needs nothing more. A member can plant a later founding record
            # that names her new key, so only the chain of trust names the founder's (D-954).
            if key == founder or vouched_key(self._own, key) is not None:
                continue
            try:
                public_key = self._collaborators.secrets.signer_of(key).public_key()
            except SigningKeyMissingError:
                continue
            return ComputerKey.registered(coordinator, self._computer_of(key), public_key)
        # P2 makes the caller come here only while her new key waits (UC-10 E30.1).
        message = f"no key of {coordinator} on this computer waits for a countersignature"
        raise UnknownIdentifierError(message)

    def _holder_here(self, key: ComputerKeyId) -> PersonId:
        """Give the person whose key this computer holds, for the author of a key's answer.

        Args:
            key: A key whose private part this computer's secure store keeps (D-885).

        Returns:
            The person registered under the key.

        Raises:
            UnknownIdentifierError: When no key of a person has the fingerprint here, or this
                computer does not hold it.
        """
        row = self._own.connection.execute(
            'SELECT "person" FROM "computer_key" WHERE "computer_key" = ? AND "revoked" = 0',
            (key,),
        ).fetchone()
        try:
            self._collaborators.secrets.signer_of(key)
        except SigningKeyMissingError:
            row = None
        if row is None:
            # P1 makes the caller name a coordinator's key that this computer holds (UC-10 V6.1).
            message = f"this computer holds no registered key {key}"
            raise UnknownIdentifierError(message)
        return PersonId(uuid.UUID(str(row[0])))

    def _computer_of(self, key: ComputerKeyId) -> ComputerId:
        """Give the computer that a registered key names."""
        row = self._own.connection.execute(
            'SELECT "computer" FROM "computer_key" WHERE "computer_key" = ?', (key,)
        ).fetchone()
        return ComputerId(uuid.UUID(str(row[0])))

    def _find_founding_record(self) -> FoundingRecord:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: replace_storage_client 2.
        """
        raise NotImplementedError

    def _minutes_since_last_send(self) -> int:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: synchronise 4.
        """
        raise NotImplementedError

    def _unbundled_weeks(self) -> list[Week]:
        """Derived query of the design for pack_bundles 2, which nothing calls.

        ``Bundling._unbundled_weeks`` answers that step beside the cloud store and the folders
        that the exchange holds (D-596).
        """
        raise NotImplementedError

    def _hash_of(self, week: Week, folder: SharedFolder) -> BundleHash:
        """Derived query of the design for pack_bundles 3, which nothing calls.

        ``Bundling.pack`` answers that step with ``BundleHash.of`` over the packed bytes.
        """
        raise NotImplementedError

    def _find_person_by_full_name(self, full_name: str) -> Person | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_person_by_full_name 2.
        """
        with self._own.transaction() as connection:
            return MembershipRows(connection).person_by_full_name(full_name)

    def _find_people(self, role: Role | None, status: PersonStatus | None) -> list[Person]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_people_listing 2.

        Args:
            role: The role that each person holds in force; None for every person.
            status: The status of each person; None for every person.

        Returns:
            The people that match, in the order of their identifiers.
        """
        at = self._collaborators.clock.now()
        with self._own.transaction() as connection:
            people = MembershipRows(connection).people()
        return [
            person
            for person in people
            if (status is None or person.status is status)
            and (role is None or role in person.roles_in_force(at))
        ]

    def _count_coordinators_folder_holders(self) -> int:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_people_listing 4.
        """
        return len(self._find_active_coordinators())

    def _list_devices(
        self, person: PersonId, this_computer: ComputerKeyId | None, waiting: _WaitingHere
    ) -> list[ConnectedDevice]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_person 4.

        Args:
            person: The person whose computers the list shows.
            this_computer: The key that marks the computer in use; None for none of hers.
            waiting: This computer's records that have not arrived, read once for the query.
        """
        return [
            self._describe_device(key, this_computer, waiting) for key in self._find_keys(person)
        ]

    def _get_join_code_of_organisation(self) -> str | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_person_invitation 4.
        """
        with self._own.transaction() as connection:
            rows = MembershipRows(connection)
            founding = rows.founding_record()
            return None if founding is None else self._join_code_or_none(connection, founding)

    def _find_removal(self, person: PersonId) -> domain.PersonRemoval:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_person_removal 2.
        """
        with self._own.transaction() as connection:
            removed = MembershipRows(connection).is_removed(person)
        if not removed:
            # P2 names a deleted person, so the local API answers a person still here with 404.
            message = f"no removal of {person} exists"
            raise UnknownIdentifierError(message)
        return domain.PersonRemoval(person, self._find_organisation().id)

    def _find_keys(self, person: PersonId) -> list[ComputerKey]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_connected_devices 2.

        Returns:
            Every key that the person registered, revoked ones included, in the order of the
            instant each was made, so the list stays the same between two reads.
        """
        self._find_person(person)
        with self._own.transaction() as connection:
            return MembershipRows(connection).computer_keys_of(person)

    def _find_latest_access_act(self, person: PersonId) -> ArrivedAct:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_latest_security_act 2.

        Returns:
            The latest act that arrived, counts and changed the person's access (UC-36 E12.2).

        Raises:
            UnknownIdentifierError: No such act has arrived for the person.
        """
        with self._own.transaction() as connection:
            act = MembershipRows(connection).latest_access_act(person)
        if act is None:
            # P3 makes the screen ask only after an act, so the local API answers 404.
            message = f"no act that changes the access of {person} has arrived"
            raise UnknownIdentifierError(message)
        return act

    def _role_matrix(self) -> list[RolePermissions]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_role_permissions 2.
        """
        return role_permissions()

    @staticmethod
    def _founding_record_matches(folder: SharedFolderReading, join_codes: set[str]) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_organisations_found 3 and list_folders_failing_check 3.

        A join code matches a folder when it carries the fingerprint of the folder's founding
        record (D-772, D-1092). The sign-up form checks each pasted code first (UC-44 E11.1), so
        a text that reads as no code matches no folder.
        """
        if folder.founding_record is None:
            return False
        return folder.founding_record.fingerprint in _founding_fingerprints(join_codes)

    @staticmethod
    def _founding_record_is_valid(folder: SharedFolderReading) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_folders_failing_check 3. list_organisations_found,
        list_organisations_offered and get_organisation_in_folder read the same rule, which
        ``JoinableFolder.of`` holds beside the organisation that the record names.
        """
        return _organisation_found(folder) is not None

    def _find_key_of_this_computer(self, person: PersonId) -> ComputerKey:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_sign_up_result 4 and get_first_synchronisation_plan 2.

        This computer's key of hers is the one whose private part the secure store keeps (D-885).

        Raises:
            UnknownIdentifierError: When this computer holds no key of hers.
        """
        with self._own.transaction() as connection:
            keys = MembershipRows(connection).keys_of(person)
        try:
            signer = self._signer_of_this_computer(keys)
        except SigningKeyMissingError as error:
            # P3 makes the caller ask after this computer registered a key of hers (UC-44 main.4).
            message = f"this computer holds no key of {person}"
            raise UnknownIdentifierError(message) from error
        return ComputerKey.registered(person, self._computer_of(signer.key), signer.public_key())

    def _refuse_unknown_key(self, this_computer: ComputerKeyId) -> None:
        """Refuse a key that was never registered on this computer.

        Steps that call it: get_computer_key_state 2, the design's ``find_key_by_id``.

        A key that waits, was countersigned or was refused keeps its row, so the row proves that
        the key was registered here; ``_find_key_by_id`` finds only a key that still waits.

        Raises:
            UnknownIdentifierError: When no key of a person has the identifier.
        """
        row = self._own.connection.execute(
            'SELECT 1 FROM "computer_key" WHERE "computer_key" = ?', (this_computer,)
        ).fetchone()
        if row is None:
            # P1 makes the caller name a key registered on this computer (UC-44 E15.3).
            message = f"no key {this_computer} is registered on this computer"
            raise UnknownIdentifierError(message)

    def _founders_first_key(self) -> ComputerKeyId | None:
        """Give the founder's first key, which the organisation trusts without a countersignature.

        Steps that call it: get_computer_key_state 3.

        The chain of trust names it once the founding record has arrived (D-954). Before that,
        this store's founding row comes from the founding that this computer made or from the
        founding record whose fingerprint the join code carried, so its key is the founder's
        (D-772).
        """
        chained = founder_key(self._own)
        if chained is not None:
            return chained
        with self._own.transaction() as connection:
            founding = MembershipRows(connection).founding_record()
        return None if founding is None else founding.computer_key

    def _find_joined_organisation(self, organisation: OrganisationId) -> Organisation:
        """Give the organisation of this store when it is the one that the caller names.

        Steps that call it: get_sign_up_prefill 3, get_sign_up_result 2, register_computer_key
        before its step 2, and sign_up 5 (through ``_join_organisation``, once the store holds an
        organisation).

        Raises:
            UnknownIdentifierError: When this store holds no organisation of the identifier.
        """
        joined = self._find_organisation()
        if joined.id != organisation:
            # P2 makes the caller name the organisation that list_organisations_found gave, and
            # each local store holds one organisation (UC-44 main.2; D-776).
            message = f"this store holds no organisation {organisation}"
            raise UnknownIdentifierError(message)
        return joined

    def _join_organisation(
        self, storage_account: StorageAccountId | None, organisation: OrganisationId
    ) -> Organisation:
        """Give the organisation that a person joins, and hand the storage its folder if new here.

        Steps that call it: sign_up 5.

        A new computer holds no row of the organisation, so its founding record in the shared
        folder names it (UC-44 main.2, D-268). A store that already holds an organisation knows
        its folder and keeps it, since each local store holds one (D-776).

        Args:
            storage_account: The account that the storage confirmed, or None on a network drive.
            organisation: The organisation that she confirmed.

        Returns:
            The organisation.

        Raises:
            UnknownIdentifierError: When this store holds another organisation, or when no folder
                shared with her names this one.
            CloudStoreError: When the storage did not answer.
        """
        if self._holds_an_organisation():
            return self._find_joined_organisation(organisation)
        joining = self._enter_confirmed_folder(storage_account, organisation)
        return Organisation(joining.shown.organisation, joining.shown.name)

    def _holds_an_organisation(self) -> bool:
        """Tell whether this store holds an organisation, founded here or joined.

        Steps that call it: get_sign_up_prefill 3 and sign_up 5 (through ``_join_organisation``).
        """
        with self._own.transaction() as connection:
            return MembershipRows(connection).organisation() is not None

    def _enter_confirmed_folder(
        self, storage_account: StorageAccountId | None, organisation: OrganisationId
    ) -> JoinableFolder:
        """Hand the storage the folder that a person confirmed, on a computer new to it.

        Steps that call it: get_sign_up_prefill 3 and sign_up 5 (through ``_join_organisation``).

        The storage keeps the folder in memory until a sign-up writes her person file, so a person
        who leaves the form leaves nothing on this computer (UC-44 V2).

        Args:
            storage_account: The account that the storage confirmed, or None on a network drive.
            organisation: The organisation that she confirmed.

        Returns:
            The folder, with the organisation and the founder's key of its founding record.

        Raises:
            UnknownIdentifierError: When no folder she can reach names the organisation.
            CloudStoreError: When the storage did not answer.
        """
        joining = self._folders_to_join.folder_of(storage_account, organisation)
        self._collaborators.storage.enter_shared_folder(
            joining.folder, joining.storage, joining.founder_key
        )
        return joining

    def _run_first_exchange(self, member: PersonId) -> None:
        """Send a sign-up's records and receive the organisation's (UC-44 main.4, UC-10 V2).

        The sign-up stands once its records wait in the outbox. A store or a secure store that
        fails now leaves them for the next exchange of the clock, as every failed exchange does
        (D-590), since a refusal here would make her sign up twice.

        Args:
            member: The person who signed up.
        """
        with contextlib.suppress(CloudStoreError, SecretStoreError):
            # A new computer has no card to upload, so the records suffice.
            self.synchronise(
                member, SynchronisationTrigger.REQUEST, SynchronisationScope.RECORDS_ONLY
            )

    def _signed_up_person(
        self, storage_account: StorageAccountId | None, organisation: Organisation
    ) -> PersonId:
        """Give the person whom the account names, or on a network drive the login's person.

        Steps that call it: get_sign_up_result 2.

        A network drive has no accounts, so no account names her; the person of this login is the
        one whose key the login's secure store holds (UC-44 E3, D-885).

        Raises:
            UnknownIdentifierError: When nobody of the organisation matches.
        """
        a_person = self._find_person_by_account(storage_account, organisation)
        if a_person is not None:
            return a_person.id
        named = (
            None
            if storage_account is not None
            else LocalLogin(
                self._people_with_a_key_here, self._person_named_here, account=None
            ).signed_in_person()
        )
        if named is None:
            # P3 makes the caller ask only after sign_up or register_computer_key (UC-44 main.4).
            message = f"no person of the organisation matches the account {storage_account}"
            raise UnknownIdentifierError(message)
        return named

    def _commitment_text(self, organisation: OrganisationId) -> str:
        """Give the text of the confidentiality commitment that the organisation wrote (D-959).

        Steps that call it: get_sign_up_prefill 3, on a computer that holds the organisation.

        The design reads the text through ``OrganisationView``. This module owns the file, so the
        step runs the view's statement on its own connection, and both give the same text.

        Args:
            organisation: The organisation whose commitment it is.

        Returns:
            The text of the latest ConfidentialityCommitment record that arrived and counts;
            empty while none did (D-694).
        """
        with self._own.transaction() as connection:
            return CommitmentRows(connection).text_of(organisation)

    def _storage_facts(
        self, storage: StorageKind, account_kind: AccountKind | None
    ) -> StorageFacts:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_storage_facts 2.

        The class diagram types the storage as ``StorageProvider``, a class without fields. The
        step takes the storage's kind, the value the operation received, since nothing else
        distinguishes one provider from another (D-263, D-812).
        """
        return guide.storage_facts(storage, account_kind)

    def _place_advice(self, place_kind: PlaceKind) -> PlaceAdvice:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_place_advice 2.
        """
        return guide.place_advice(place_kind)

    def _client_audiences(
        self, storage: StorageKind, account_kind: AccountKind
    ) -> list[AudienceOption]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_client_audiences 2.
        """
        return guide.client_audiences(storage, account_kind)

    def _client_guide_steps(
        self, storage: StorageKind, account_kind: AccountKind, audience: ClientAudience | None
    ) -> list[ClientGuideStep]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_client_guide_steps 2.

        The class diagram types the audience as ``Audience``, a class without fields, and
        passes it without the choice that the operation may leave empty; the step takes the
        enumeration the operation received.
        """
        return guide.client_guide_steps(storage, account_kind, audience)

    def _find_organisation_by_name(self, organisation_name: str) -> Organisation:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_founding_summary 2.

        Args:
            organisation_name: The organisation's name.

        Returns:
            The organisation, with its identifier and its name.

        Raises:
            UnknownIdentifierError: When this store holds no organisation of that name. The
                contract of ``get_founding_summary`` makes this the caller's error (P3), so the
                local API answers 404.
        """
        with self._own.transaction() as connection:
            found = MembershipRows(connection).organisation_named(organisation_name)
        if found is None:
            # P3 of get_founding_summary names the organisation that found_organisation wrote
            # (UC-46 main.4), so a missing one means the caller broke it.
            message = f"no organisation named {organisation_name!r} is founded in this store"
            raise UnknownIdentifierError(message)
        return found

    def _join_code_of_organisation(self) -> str:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_join_code 2.

        Returns:
            The join code, or an empty text for an organisation on a network drive, which has no
            client and no join code (D-812). The contract types the result as a text and names no
            exception for this case, and a coordinator reaches the screen only for a client (UC-46
            V3.2), so the empty text keeps the answer in the type.

        Raises:
            UnknownIdentifierError: When this store holds no organisation, since P1 of
                get_join_code names a person of the organisation (UC-46 pre); the local API
                answers 404.
        """
        with self._own.transaction() as connection:
            rows = MembershipRows(connection)
            founding = rows.founding_record()
            if founding is None:
                message = "no organisation is founded in this store, so it has no join code"
                raise UnknownIdentifierError(message)
            return self._join_code_or_none(connection, founding) or ""

    def _join_code_or_none(
        self, connection: sqlite3.Connection, founding: FoundingRecord
    ) -> str | None:
        """Write the join code of the organisation, or None where its founding record has none.

        The code carries the client that the organisation uses now, which the newest client
        record gives, the secret that this computer keeps for it and the fingerprint of the
        founding record (UC-46 main.4, V3.2; D-772).

        Args:
            connection: The connection of the module's file, inside a transaction.
            founding: The founding record read from the module's file.

        Returns:
            The code, or None for a founding record without a join code.

        Raises:
            LookupError: When the file holds no client or no fingerprint for a record that has a
                join code, which only a file written before the fingerprint existed does.
        """
        if not founding.has_join_code:
            return None
        client = ClientRows(connection).in_force()
        fingerprint = MembershipRows(connection).founding_fingerprint()
        if client is None or fingerprint is None:
            message = (
                "the founding record has a join code, but the store lacks its client or fingerprint"
            )
            raise LookupError(message)
        secret = self._collaborators.secrets.client_secret_of(client.client_id)
        content = JoinCodeContent(
            client_id=client.client_id, secret=secret, founding_fingerprint=fingerprint
        )
        return JoinCode(founding.organisation).text(content)

    def _client_in_force(self) -> ClientInForce | None:
        """Give the organisation's client in force with the storage that holds its folder.

        Steps that call it: get_storage_client 2.

        Returns:
            The client, or None while the founding record carries none (D-812).

        Raises:
            CloudStoreError: When the organisation has a client and this computer keeps no folder
                of the organisation.
        """
        with self._own.transaction() as connection:
            rows = ClientRows(connection)
            client = rows.in_force()
            storage = rows.folder_storage()
        if client is None:
            return None
        if storage is None:
            # An update that rebuilds the module's file clears the folder's row and keeps the
            # records (S2 of D-1061). None would tell the coordinator that the organisation has no
            # client, so the query fails with the error that the storage adapter raises without a
            # folder.
            message = "this computer keeps no folder of the organisation, so it knows no storage"
            raise CloudStoreError(message)
        return ClientInForce(
            storage=storage,
            client_id=client.client_id,
            audience=client.audience,
            secret_expiry=client.secret_expiry,
        )

    def _last_exchange(self) -> ExchangeLog:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_exchange_report 2 and get_exchange_status 2.
        """
        raise NotImplementedError

    def _size(self) -> int:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_exchange_status 3 and get_outbox_summary 2.
        """
        raise NotImplementedError

    def _find_refused_acts(self) -> set[domain.RefusedAct]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_refused_acts 2.
        """
        raise NotImplementedError

    def _offline_for(self) -> dt.timedelta:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_outbox_summary 3.
        """
        raise NotImplementedError

    def _last_success(self, this_computer: ComputerKeyId | None) -> ExchangeLog | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_last_synchronisation 2 and get_last_synchronisation_time 2.
        """
        raise NotImplementedError

    def _founding_records(
        self,
        organisation: Organisation,
        admission: domain.Admission,
        key: ComputerKey,
        spare: SpareKey,
        brought: dtos.StorageClient | None,
    ) -> list[Record]:
        """Make the four records of a founding, all signed by the founder's key.

        Args:
            organisation: The organisation being founded.
            admission: The founder and her coordinator grant.
            key: The founder's computer key.
            spare: The founder's spare key.
            brought: The client the founder brought, or None on a network drive (D-812).

        Returns:
            The founding record first, then the organisation, the person and the grant.
        """
        person = admission.founder
        client = None if brought is None else domain.StorageClient.create(brought)
        join_code = None if client is None else JoinCode.create(organisation.id)
        maker = RecordMaker(self._collaborators.clock, key.computer_key)
        founding = FoundingRecord.create(
            organisation.id, key, spare, join_code, client, maker=maker
        )
        return [
            founding.made_record,
            organisation.record_of(maker, person.id),
            person.record_of(maker),
            admission.grant.record_of(maker, person.id),
        ]

    def _found_outside(
        self,
        place: StoragePlaceId,
        details: FoundingDetails,
        founder: Person,
        storage_kind: StorageKind,
        kept: _Kept,
    ) -> None:
        """Make the folders and person files, and keep the keys; undo them if one step fails.

        Args:
            place: The place the founder picked.
            details: What she wrote.
            founder: Her person record.
            storage_kind: The storage that she chose, which this computer keeps with the folder.
            kept: What the secure store keeps for the founding.

        Raises:
            CloudStoreError: When the storage refused a write or did not answer (UC-46 E3, E4), or
                when the folders of an earlier failed founding under the same name still stand.
            SecretStoreError: When the secure store refused to keep the key or the account.
        """
        storage = self._collaborators.storage
        secrets = self._collaborators.secrets
        name = details.organisation_name
        self._remove_leftover_folders(_Leftover(place, name, founder.id))
        files = PersonFiles(
            person=founder.id,
            full_name=details.full_name,
            display_name=details.display_name,
            contact=details.contact,
        )
        folders_made = False
        try:
            storage.create_folders(place, name)
            folders_made = True
            storage.write_person_files(place, name, files, storage_kind)
            secrets.store_key(kept.key)
            secrets.show_recovery_code(kept.spare)
            # The account comes last, so a login holds the account of a founding that finished.
            self._keep_login_account(kept.account)
        except (CloudStoreError, SecretStoreError) as error:
            # PACHA keeps nothing of a founding that did not finish (UC-46 E4, D-370). Taking the
            # recovery code drops it from memory, and the call changes nothing when the founding
            # never showed it.
            secrets.take_recovery_code(kept.spare.fingerprint)
            self._undo_folders(_Leftover(place, name, founder.id), error, folders_made=folders_made)
            try:
                secrets.forget_private_key(kept.key.computer_key)
            except SecretStoreError as forgetting:
                # A step that cannot undo leaves a note on the error, which the founder's screen
                # shows.
                error.add_note(f"PACHA could not forget the key it made: {forgetting}")
            raise

    def _keep_login_account(self, account: StorageAccountId | None) -> None:
        """Make a person's storage account the account of this computer login, once.

        A person reaches every organisation she founds or joins through the one storage account of
        her login, and ``get_storage_account`` refuses another one (UC-46 E13.1). Her first
        founding, sign-up or added computer fixes the account. A login that holds one keeps it,
        since replacing it would refuse the account of the organisations she already reaches. A
        network drive has no account and keeps nothing.

        Args:
            account: The storage account she signed in with; None on a network drive.

        Raises:
            SecretStoreError: When the secure store refuses to give or keep the account.
        """
        secrets = self._collaborators.secrets
        if account is not None and secrets.login_account() is None:
            secrets.keep_login_account(account)

    def _keep_client_secret(self, client: dtos.StorageClient | None) -> None:
        """Keep a client's secret in the secure store, so that ``get_join_code`` can hand it on.

        No record file carries the secret (D-772). A client without a secret, or no client at
        all, keeps nothing.

        Args:
            client: The client that the founder, a coordinator or a person who signs in brought.

        Raises:
            SecretStoreError: When the secure store refuses to keep the secret.
        """
        if client is not None and client.secret is not None:
            self._collaborators.secrets.keep_client_secret(client.client_id, client.secret)

    def _undo_folders(self, folders: _Leftover, error: Exception, *, folders_made: bool) -> None:
        """Remove the folders of a failed founding, or keep their removal for the store's return.

        UC-46 E4.1 asks PACHA to remove the folders at once or, when the store cannot be
        reached, as soon as the store answers again.

        Args:
            folders: The folders of the failed founding.
            error: The error that stopped the founding; a removal that fails leaves a note on it.
            folders_made: Whether this attempt created the folders. A founding that stopped while
                creating them may have made none, so the note only names them when it surely did.
        """
        try:
            self._remove_folders_left_by(folders)
        except CloudStoreError as removal:
            # PACHA keeps the removal even when the creation stopped midway and it cannot tell
            # whether a folder stands: the check before each removal finds a folder of another
            # computer and leaves it alone, and a folder that does not exist needs no removal.
            self._leftovers.append(folders)
            if folders_made:
                error.add_note(
                    "PACHA could not remove the folders it created, and removes them when the"
                    f" store answers again: {removal}"
                )

    def _remove_folders_left_by(self, folders: _Leftover) -> None:
        """Remove the folders of a failed founding, unless another computer's files stand in them.

        The check comes first because a removal purges whatever stands at the folder's path when
        it runs, and a removal that waited for the store may run after another computer founded
        an organisation there (B1 of found_organisation: only the folders of this attempt).

        Args:
            folders: The folders of the failed founding.

        Raises:
            CloudStoreError: When the store did not answer or refused.
        """
        storage = self._collaborators.storage
        if storage.holds_only_files_of(folders.place, folders.organisation_name, folders.founder):
            storage.remove_folders(folders.place, folders.organisation_name)

    def _remove_leftover_folders(self, next_founding: _Leftover) -> None:
        """Remove the folders that earlier failed foundings left, now that the store may answer.

        A removal that fails stays in the list for the next call. A removal whose folder now holds
        another computer's files is dropped, since those folders are not PACHA's to remove.

        The screen calls ``found_organisation`` only when ``get_folder_check`` answers Free, and
        the leftover folders answer NoValidFoundingRecord (UC-46 E12), so this removal runs when
        the founder founds under another name or in another place. A call under the same name,
        which the local API still accepts, stops when the old folders cannot be removed yet,
        because they would hide the new ones.

        Args:
            next_founding: The folders that the founding about to start will make.

        Raises:
            CloudStoreError: When the folders of an earlier failed founding under the same name
                cannot be removed yet.
        """
        remaining: list[_Leftover] = []
        blocking: CloudStoreError | None = None
        for leftover in self._leftovers:
            try:
                self._remove_folders_left_by(leftover)
            except CloudStoreError as error:
                remaining.append(leftover)
                if leftover.folder == next_founding.folder:
                    blocking = error
        self._leftovers = remaining
        if blocking is not None:
            raise blocking

    def _maker_of(self, author: PersonId) -> RecordMaker:
        """Give the record maker of an author's key that this computer holds.

        Args:
            author: The person who makes the act.

        Returns:
            The maker, timed by the trusted clock (D-371).

        Raises:
            SigningKeyMissingError: When this computer holds none of her keys.
        """
        with self._own.transaction() as connection:
            keys = MembershipRows(connection).keys_of(author)
        return RecordMaker(self._collaborators.clock, self._signer_of_this_computer(keys).key)

    def _send(self, made: list[Record]) -> None:
        """Put the records of one act in the outbox, then hand them to the bus.

        One append keeps the act whole: its records commit together or not at all (D-577).

        Args:
            made: The records of the act.
        """
        self._collaborators.outbox.append(*made)
        self._collaborators.bus.hand_on_waiting(made)

    def _signer_of_this_computer(self, keys: list[ComputerKeyId]) -> RecordSigner:
        """Find which of a person's keys this computer holds, and give its signer.

        A person may have a key on each of her computers, and the secure store keeps only the
        private parts of this computer's keys (D-885).

        Args:
            keys: The fingerprints of her keys that are not revoked.

        Returns:
            The signer of the first key that the secure store keeps.

        Raises:
            SigningKeyMissingError: When this computer holds none of the keys.
        """
        for key in keys:
            try:
                return self._collaborators.secrets.signer_of(key)
            except SigningKeyMissingError:
                continue
        message = "this computer holds no key of the coordinator, so it cannot sign her act"
        raise SigningKeyMissingError(message)


def _organisation_found(folder: SharedFolderReading) -> OrganisationFound | None:
    """Give what a screen shows of a folder through which a person may join, or None.

    Args:
        folder: A folder that the storage shares with her, with its founding record.

    Returns:
        The organisation, its name and who shared the folder; None when the founding record does
        not count or the folder holds none.
    """
    joinable = JoinableFolder.of(folder)
    return None if joinable is None else joinable.shown


def _founding_fingerprints(join_codes: set[str]) -> frozenset[str]:
    """Read the founding record's fingerprint out of each join code that reads (D-772).

    Args:
        join_codes: The codes that the person pasted.

    Returns:
        The fingerprints; a text that reads as no join code adds none (UC-44 E11.1).
    """
    found: set[str] = set()
    for code in join_codes:
        try:
            found.add(read_join_code(code).founding_fingerprint)
        except ValueError:
            continue
    return frozenset(found)


def _signed_up(a_person: Person | None, storage_account: StorageAccountId | None) -> Person:
    """Give the person whom a storage account found, for a computer she adds.

    Args:
        a_person: The person whose contact is the account, or None.
        storage_account: The account, which the message names.

    Returns:
        The person.

    Raises:
        UnknownIdentifierError: When the account found nobody, which P3 of register_computer_key
            rules out, or when a network drive gives no account.
    """
    if a_person is not None:
        return a_person
    if storage_account is None:
        # A network drive has no accounts (P1, UC-44 E3.1), and no record keeps a person's PACHA
        # user name, so nothing finds her there yet; the design page lists this open point.
        message = "a network drive gives no account, and no record finds a person without one"
    else:
        # P3 makes the caller come here only for a person who signed up before (UC-44 V4).
        message = f"no person of the organisation has the contact {storage_account}"
    raise UnknownIdentifierError(message)
