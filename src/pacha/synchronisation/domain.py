"""The domain classes of Synchronisation and membership: its entities, values and other classes.

Each class keeps the attributes and the method signatures of the class diagram. A value is a frozen
data class (C8 of D-1066), and a kind of a general class inherits from it, since it can replace the
general class everywhere (C11 of D-1066). A method's body raises NotImplementedError until the task
that needs it fills it (D-1114).
"""

# pylint: disable=duplicate-code  # Every skeleton has the same body until its task fills it.

import datetime as dt
from dataclasses import dataclass
from typing import Self

from pacha.shared_kernel.dtos import (
    ConnectedDevice,
    FoundingDetails,
    PersonChanges,
    PersonData,
    PersonDetail,
    PersonInvitation,
    PersonListItem,
    RoleHeld,
    SharedFolder,
)
from pacha.shared_kernel.enumerations import (
    InterfaceLanguage,
    KeyState,
    PersonStatus,
    Role,
    RoleGrantState,
)
from pacha.shared_kernel.identifiers import (
    ClientId,
    ComputerId,
    ComputerKeyId,
    OrganisationId,
    PersonId,
    RecordId,
    StorageAccountId,
    TaxonomicGroupId,
)
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import Fingerprint, Interval, Schedule


@dataclass(frozen=True, slots=True)
class Audience:
    """The class diagrams name this type without its fields.

    Synchronisation uses it. The task that first needs its fields gives them.
    """


@dataclass(frozen=True, slots=True)
class BundleHash:
    """The class diagrams name this type without its fields.

    Bundle and Synchronisation use it. The task that first needs its fields gives them.
    """


@dataclass(frozen=True, slots=True)
class DriveFolder:
    """The class diagrams name this type without its fields.

    StorageProviderPort uses it. The task that first needs its fields gives them.
    """


@dataclass(frozen=True, slots=True)
class RecordVersion:
    """The class diagrams name this type without its fields.

    Person uses it. The task that first needs its fields gives them.
    """


@dataclass(frozen=True, slots=True)
class StampAnswer:
    """One notary's checked answer to a request for a stamp over a fingerprint (TC-16, D-371).

    The answer keeps the notary's whole reply, which holds the notary's certificate, so the stamp
    stays checkable after the notary closes (D-599).

    Attributes:
        notary: The name by which PACHA lists the notary.
        stamped_at: The time that the notary certifies, in UTC.
        response: The notary's reply as RFC 3161 encodes it, a DER TimeStampResp.
    """

    notary: str
    stamped_at: dt.datetime
    response: bytes


@dataclass(frozen=True, slots=True)
class StorageProvider:
    """The class diagrams name this type without its fields.

    StorageProviderPort and Synchronisation use it. The task that first needs its fields gives them.
    """


@dataclass(frozen=True, slots=True)
class Week:
    """The class diagrams name this type without its fields.

    Bundle and Synchronisation use it. The task that first needs its fields gives them.
    """


class Organisation:
    """A group that runs camera traps with PACHA.

    Its members, store, consensus rule and data are kept apart from every other organisation.
    """

    name: str
    default_data_licence: str | None
    default_media_licence: str | None
    recycle_bin_days: int
    default_grouping_interval: dt.timedelta
    arrival_photo_tolerance: dt.timedelta
    station_join_metres_with_name: float
    station_join_metres_any_name: float
    far_coordinates_metres: float | None
    assignment_idle_days: int
    reminder_field_count: int
    reminder_wait_days: int
    includes_people_media: bool
    allows_clip_sound: bool
    frames_per_second: float
    crops_per_track: int
    test_share: float
    minimum_held_back_stations: int
    maximum_draws: int
    minimum_crops: int
    default_threshold: float
    default_independence_interval: dt.timedelta
    minimum_stations_with_effort: int
    minimum_detections_per_species: int
    national_threat_list: str | None
    experts_check_size: int
    calibration_clock_on: bool
    has_active_expert: bool
    minimum_effort: int | None
    inference_time_limit: dt.timedelta
    inference_frame_stride: int | None
    calibration_schedule: Schedule | None

    def admit(self, person: PersonData, language: InterfaceLanguage) -> list[Record]:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: create_person 5.
        """
        raise NotImplementedError

    def remove_member(self, person: "Person") -> list[Record]:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: delete_person 7.
        """
        raise NotImplementedError

    def enrol(self, full_name: str, display_name: str, language: InterfaceLanguage) -> "Person":
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: sign_up 6.
        """
        raise NotImplementedError

    @classmethod
    def create(cls, name: str) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: found_organisation 3.
        """
        raise NotImplementedError

    def admit_founder(self, details: FoundingDetails, language: InterfaceLanguage) -> list[Record]:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: found_organisation 4.
        """
        raise NotImplementedError


class Person:
    """A person of the organisation who works with PACHA, in any role.

    The roles are annotator, expert, specialist, coordinator and ML practitioner.
    """

    display_name: str | None
    full_name: str | None
    contact: str | None
    status: PersonStatus
    anonymised: bool
    language: InterfaceLanguage
    last_batch_size: int | None
    last_review_batch_size: int | None
    median_time_with_proposals: dt.timedelta | None
    median_time_without_proposals: dt.timedelta | None
    awaiting_role: bool
    specialties: frozenset[TaxonomicGroupId]

    @classmethod
    def create(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The class diagram fixes this method's parameters.
        cls,
        full_name: str,
        *,
        contact: str | None = None,
        display_name: str | None = None,
        language: InterfaceLanguage,
        organisation: Organisation,
        specialties: frozenset[TaxonomicGroupId] = frozenset(),
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: create_person 5.1, sign_up 6.1 and found_organisation 4.1.
        """
        raise NotImplementedError

    def grant(self, role: Role) -> "RoleGrant":
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: create_person 5.2 and found_organisation 4.2.
        """
        raise NotImplementedError

    def superseded_since(self, read_version: RecordVersion) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: update_person 5 and anonymise_person 3.
        """
        raise NotImplementedError

    def get_anonymised(self) -> bool:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: update_person 6.
        """
        raise NotImplementedError

    def apply(self, changes: PersonChanges) -> list[Record]:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: update_person 7.
        """
        raise NotImplementedError

    def revise(self, changes: PersonChanges) -> "Person":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: update_person 7.4.
        """
        raise NotImplementedError

    def anonymise(self) -> list[Record]:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: anonymise_person 5.
        """
        raise NotImplementedError

    def blank(self) -> "Person":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: anonymise_person 5.1.
        """
        raise NotImplementedError

    def destroy(self) -> "PersonRemoval":
        """Destroys this object.

        Steps that call it: delete_person 7.1.
        """
        raise NotImplementedError

    def adopt(self, display_name: str, language: InterfaceLanguage) -> "Person":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: sign_up 7.
        """
        raise NotImplementedError

    def rename(self, display_name: str) -> "Person":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: change_display_name 4.
        """
        raise NotImplementedError

    def use_language(self, language: InterfaceLanguage) -> "Person":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: change_language 3.
        """
        raise NotImplementedError

    def get_language(self) -> InterfaceLanguage:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_language 3.
        """
        raise NotImplementedError

    def summarise_item(self) -> PersonListItem:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_person_by_contact 3, get_person_by_full_name 3,
        list_active_coordinators 3 and get_people_listing 3.
        """
        raise NotImplementedError

    def describe(self) -> PersonDetail:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_person 3.
        """
        raise NotImplementedError

    def invite(self) -> PersonInvitation:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_person_invitation 3.
        """
        raise NotImplementedError

    def roles_in_force(self) -> set[Role]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_sign_up_result 3.
        """
        raise NotImplementedError


class RoleGrant:
    """One role given to one person for a span of time."""

    role: Role
    validity: Interval[dt.datetime]
    removed_at: dt.datetime | None
    escalation_days: int | None
    review_batch_days: int | None
    state: RoleGrantState

    @classmethod
    def create(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The class diagram fixes this method's parameters.
        cls,
        role: Role,
        valid_from: dt.datetime,
        *,
        ends_on: dt.datetime | None = None,
        escalation_days: int | None = None,
        review_batch_days: int | None = None,
        person: Person,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: create_person 5.2.2, update_person 7.2 and found_organisation 4.2.2.
        """
        raise NotImplementedError

    def end(self, removed_at: dt.datetime) -> "RoleGrant":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: update_person 7.3.
        """
        raise NotImplementedError

    def describe(self) -> RoleHeld:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_person 3.1.
        """
        raise NotImplementedError


class RecordFile:
    """The file in which one computer sends its new records.

    A computer sends at most one file every fifteen minutes, unless an act is urgent. The record
    file is signed, stamped twice, uploaded once and never changed. The notaries stamp its
    fingerprint, the SHA-256 of its signed first line and its record fingerprints (D-953).
    """

    folder: SharedFolder
    fingerprint: Fingerprint

    @classmethod
    def create(cls, folder: SharedFolder, records: list[Record]) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: synchronise 6.
        """
        raise NotImplementedError

    def add_stamp(self, answer: StampAnswer) -> "NotaryStamp":
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: synchronise 8.
        """
        raise NotImplementedError


class NotaryStamp:
    """A signed receipt from a time-stamp authority (RFC 3161).

    The receipt proves that a record file's fingerprint existed at a given time. Each file gets two
    stamps from different authorities, and the later one is its arrival time.
    """

    file: RecordFile

    @classmethod
    def create(cls, file: RecordFile, answer: StampAnswer) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: synchronise 8.1.
        """
        raise NotImplementedError


class WitnessRecord:
    """A signed record of when PACHA received a file marked stamp pending.

    A coordinator's computer signs the record while no notary answers.
    """


class Bundle:
    """One week's record files of one folder, packed unchanged into one ZIP.

    The first coordinator's computer to synchronise each Monday makes the bundle. A new computer
    receives a season as bundles.
    """

    folder: SharedFolder
    hash: BundleHash

    @classmethod
    def create(
        cls,
        week: Week,
        folder: SharedFolder,
        hash: BundleHash,  # noqa: A002  # pylint: disable=redefined-builtin  # The class diagram fixes this method's parameters.
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: pack_bundles 4.
        """
        raise NotImplementedError


class PersonFile:
    """The file that holds what PACHA knows of a person.

    The shared folder holds her names, and the coordinators' folder holds her contact.
    """

    person: PersonId

    def destroy(self) -> "PersonFileErasure":
        """Destroys this object.

        Steps that call it: anonymise_person 6 and delete_person 8.
        """
        raise NotImplementedError


class BlankingAct:
    """The act that blanks the text of a person's display-name records (D-770).

    The act keeps the fingerprints of those records, so the record series still passes its check
    after the person is anonymised (strike S9).
    """

    person: PersonId

    @classmethod
    def create(cls, person: PersonId) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: anonymise_person 5.2 and delete_person 7.2.
        """
        raise NotImplementedError


class ComputerKey:
    """The signing key of one of a person's computers, one per organisation.

    The operating system's secure store keeps the key. A coordinator revokes it when the computer is
    lost.
    """

    person: PersonId
    computer: ComputerId
    computer_key: ComputerKeyId
    revoked: bool

    def revoke(self) -> "ComputerKeyRevocation":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: revoke_computer_key 3 and disconnect_computer 3.
        """
        raise NotImplementedError

    @classmethod
    def create(cls, person: PersonId) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: sign_up 8, register_computer_key 4, found_organisation 5 and
        make_computer_key 2.
        """
        raise NotImplementedError

    def countersign(self, signer: ComputerKeyId) -> "Countersignature":
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: countersign_key_registration 3.
        """
        raise NotImplementedError

    def reject(self, signer: ComputerKeyId, reason: str) -> "RegistrationRejection":
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: reject_key_registration 3.
        """
        raise NotImplementedError

    def describe(self, this_computer: ComputerKeyId) -> ConnectedDevice:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_connected_device 3 and list_connected_devices 3.
        """
        raise NotImplementedError

    def state(self) -> KeyState:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_computer_key_state 3.
        """
        raise NotImplementedError


class SpareKey:
    """A coordinator's spare key, trusted from the start and printed as a recovery code.

    When the last trusted coordinator's computer is gone, the spare key countersigns a new key of
    the coordinator (strike S10, D-1004).
    """

    person: PersonId

    def spells(self, recovery_code: str) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: enter_recovery_code 3.
        """
        raise NotImplementedError

    def countersign(self, new_key: ComputerKeyId) -> "Countersignature":
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: enter_recovery_code 5.
        """
        raise NotImplementedError

    @classmethod
    def create(cls, person: PersonId) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: found_organisation 6.
        """
        raise NotImplementedError


class Countersignature:
    """The signed record by which a coordinator's computer stamps a new key's registration.

    The computer is the first coordinator's computer to receive the registration. Every computer
    trusts the key by it (D-954: the storage's record of who wrote a registration is not trusted).
    """

    key: ComputerKeyId
    signed_by: ComputerKeyId

    @classmethod
    def create(cls, key: ComputerKeyId, signed_by: ComputerKeyId) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: countersign_key_registration 3.1 and enter_recovery_code 5.1.
        """
        raise NotImplementedError


class RegistrationRejection:
    """The answer of a coordinator's computer that rejects a key registration, with its reason.

    Every computer then applies nothing from the files that the rejected key signs (UC-10 E15,
    D-954).
    """

    key: ComputerKeyId
    signed_by: ComputerKeyId
    reason: str

    @classmethod
    def create(cls, key: ComputerKeyId, signed_by: ComputerKeyId, reason: str) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: reject_key_registration 3.1.
        """
        raise NotImplementedError


@dataclass(frozen=True, slots=True)
class RegistrationProof:
    """What a coordinator's computer checks before it countersigns a key registration.

    The storage account that wrote the registration must be the contact in that person's file; on a
    network drive, the registration must prove her PACHA password. The preconditions of
    register_computer_key and countersign_key_registration name the check (D-991, D-954 and D-1003).
    """


class StorageClient:
    """The registration in the storage's console through which PACHA reaches people's storage.

    Each organisation registers its own.
    """

    client_id: ClientId

    @classmethod
    def create(cls, client: "StorageClient") -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: found_organisation 7.
        """
        raise NotImplementedError


class JoinCode:
    """The short text a coordinator sends an invited person.

    The join code carries the organisation's storage client and the fingerprint of its founding
    record.
    """

    organisation: OrganisationId

    @classmethod
    def create(cls, organisation: OrganisationId) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: found_organisation 8.
        """
        raise NotImplementedError


class FoundingRecord:
    """The first record of an organisation's store, signed by its founder.

    The record holds the organisation's name and its first coordinator. The founding record never
    changes.
    """

    organisation: OrganisationId
    computer_key: ComputerKeyId
    spare_key: SpareKey
    join_code: JoinCode | None
    client: ClientId | None

    @classmethod
    def create(
        cls,
        organisation: OrganisationId,
        computer_key: ComputerKeyId,
        spare_key: SpareKey,
        join_code: JoinCode | None,
        client: StorageClient | None,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: found_organisation 9.
        """
        raise NotImplementedError

    def replace_client(self, client: StorageClient) -> "ClientRecord":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: replace_storage_client 3.
        """
        raise NotImplementedError


class RefusedAct:
    """A received record that failed the arrival check, kept with its reason.

    The record stays in the history, marked not counted (strike S13, D-370).
    """

    record: RecordId
    reason: str

    @classmethod
    def create(cls, record: Record, reason: str) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: synchronise 12.
        """
        raise NotImplementedError

    def describe(self) -> "RefusedAct":
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_refused_acts 3.
        """
        raise NotImplementedError


class LateActGroup:
    """A group of the acts that arrived too late to count, by batch, person and reason.

    A coordinator counts or leaves each group in one act, and the class diagram gives the group no
    attributes yet (UC-51; strike S13, D-370).
    """


class ExchangeLog:
    """The rows of the exchanges this computer made (D-1057).

    The rows sit in the file of Synchronisation and membership, which only that module writes. The
    methods Synchronisation.last_exchange and last_success return them (Object-Oriented Analysis and
    Design for Information Systems, §13.6).
    """


class PersonRemoval:
    """The record of the deletion of a person, which delete_person writes (D-228)."""


class PersonFileErasure:
    """The signed record that a person file is erased (D-884).

    Each change of a person file writes a signed record of the file's current number or of its
    erasure, and anonymise_person and delete_person write the erasure.
    """


class ComputerKeyRevocation:
    """The record that revokes the key of a computer (D-361, D-600).

    Both revoke_computer_key and disconnect_computer write the record, since disconnecting a
    computer revokes its key as a coordinator's revocation does.
    """


class ClientRecord:
    """A signed record by which a coordinator replaces the client of the founding record."""


class LocalSettings:
    """The settings of this computer, in one instance.

    A new person's language starts as the language of this computer when that language is Spanish or
    English, and English otherwise (Object-Oriented Analysis and Design for Information Systems,
    §13.3.4).
    """

    def computer_language(self) -> InterfaceLanguage:
        """Asks this service for data and changes nothing.

        Steps that call it: create_person 4 and found_organisation 2.
        """
        raise NotImplementedError


class LocalLogin:
    """The login of this computer, in one instance.

    Before a person signs up or registers a computer key, PACHA asks whether another person or
    storage account already uses PACHA under this login (Object-Oriented Analysis and Design for
    Information Systems, §13.3.4).
    """

    def holds_another(self, storage_account: StorageAccountId | None) -> bool:
        """Asks this service for data and changes nothing.

        Steps that call it: sign_up 4 and register_computer_key 3.
        """
        raise NotImplementedError


@dataclass(frozen=True, slots=True)
class RoleMatrix:
    """Which use cases each role may start, and which part of a use case it may do (D-606).

    Every act outside a role is refused at one enforcement point, and the matrix grants no path that
    the model does not intend. The result of list_role_permissions names the matrix (D-190 and
    QA-5).
    """
