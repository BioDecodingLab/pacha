"""The domain classes of Synchronisation and membership: its entities, values and other classes.

Each class keeps the attributes and the method signatures of the class diagram. A value is a frozen
data class (C8 of D-1066), and a kind of a general class inherits from it, since it can replace the
general class everywhere (C11 of D-1066). A method's body raises NotImplementedError until the task
that needs it fills it (D-1114).
"""

# pylint: disable=duplicate-code  # Every skeleton has the same body until its task fills it.
# pylint: disable=too-many-lines  # The class diagrams give the module 45 classes, and each keeps its place here.

import base64
import datetime as dt
import hmac
import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final, Self

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)

from pacha.shared_kernel import dtos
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
    ClientAudience,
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
from pacha.shared_kernel.record_files import computer_key_of
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.services import TrustedClock
from pacha.shared_kernel.values import Fingerprint, Interval, Schedule
from pacha.synchronisation import records as record_bodies
from pacha.synchronisation.records import RecordMaker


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


@dataclass(frozen=True, slots=True)
class Admission:
    """The founder and her first grant, which admitting the first member of an organisation makes.

    The class diagram's step returns the records. The service makes them once it holds the
    founder's key, which needs her identifier first.

    Attributes:
        founder: The person who founds the organisation and belongs to it.
        grant: Her grant of the coordinator role.
    """

    founder: "Person"
    grant: "RoleGrant"


# The recovery code is the spare key's 32-byte seed in base32, whose alphabet has no 0, 1, 8 or 9
# to mistake for a letter, written in groups of four so that a person copies it by hand (D-1004).
RECOVERY_CODE_GROUP: Final = 4
_SEED_BYTES: Final = 32
_BASE32_PADDED_LENGTH: Final = 56


# PACHA creates the folder «PACHA · name» in the place the founder picks, with two folders inside:
# the shared folder, which every member reads, and the coordinators' folder (D-779, D-354).
FOLDER_PREFIX: Final = "PACHA · "
SHARED_FOLDER: Final = "shared"
COORDINATORS_FOLDER: Final = "coordinators"


def folder_name_of(organisation_name: str) -> str:
    """Name the folder that PACHA creates for an organisation: «PACHA · name» (D-779).

    A slash or a backslash in the name would open a folder inside a folder in the storage, so
    each becomes a hyphen.

    Args:
        organisation_name: The name its founder wrote.

    Returns:
        The folder's name.
    """
    safe = organisation_name.strip().replace("/", "-").replace("\\", "-")
    return f"{FOLDER_PREFIX}{safe}"


def _public_bytes(private: Ed25519PrivateKey) -> bytes:
    """Give the 32 raw bytes of a private key's public part."""
    return private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)


def recovery_code_of(private: Ed25519PrivateKey) -> str:
    """Write a spare key's private part as the recovery code that the founder keeps on paper.

    Args:
        private: The spare key.

    Returns:
        The seed in base32, 52 characters in 13 groups of four, joined by hyphens.
    """
    seed = private.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
    text = base64.b32encode(seed).decode().rstrip("=")
    groups = [text[i : i + RECOVERY_CODE_GROUP] for i in range(0, len(text), RECOVERY_CODE_GROUP)]
    return "-".join(groups)


def private_key_of_recovery_code(code: str) -> Ed25519PrivateKey:
    """Read a spare key's private part from a recovery code, as a person types it.

    Args:
        code: The code, in any letter case, with or without hyphens and spaces.

    Returns:
        The spare key.

    Raises:
        ValueError: When the text is no base32 of a 32-byte seed.
    """
    text = "".join(code.split()).replace("-", "").upper()
    padded = text.ljust(_BASE32_PADDED_LENGTH, "=")
    try:
        seed = base64.b32decode(padded)
    except ValueError as error:
        message = "the recovery code holds a character that its alphabet lacks"
        raise ValueError(message) from error
    if len(seed) != _SEED_BYTES or len(padded) != _BASE32_PADDED_LENGTH:
        message = "the recovery code has the wrong length"
        raise ValueError(message)
    return Ed25519PrivateKey.from_private_bytes(seed)


# The fingerprint of a contact sits in a file that every member reads, so a member who guesses
# an address must not be able to test it with one hash. The salt belongs to one person and the
# function is slow and needs memory: Argon2id, as D-991 requires. The setting is the lowest that
# the OWASP guidance for password storage gives for Argon2id; the file carries it with the salt,
# so a later release can raise it and still check an old file.
CONTACT_SALT_BYTES: Final = 16
CONTACT_DIGEST_BYTES: Final = 32
CONTACT_MEMORY_KIB: Final = 19456
CONTACT_ITERATIONS: Final = 2
CONTACT_LANES: Final = 1


@dataclass(frozen=True, slots=True)
class ContactFingerprint:
    """The fingerprint of a person's contact, with the salt that makes it hers (D-991).

    The shared person file tells every member that a contact was given, without the contact: a
    member who guesses «valeria.montes@example.org» needs the salt and the whole Argon2id
    computation to test the guess, once for each person.

    Attributes:
        salt: The random bytes of this person's fingerprint, which travel with the file.
        digest: The Argon2id output of the contact under the salt.
        memory_kib: The memory that the computation used, in kibibytes.
        iterations: The passes over that memory.
        lanes: The degree of parallelism.
    """

    salt: bytes
    digest: bytes
    memory_kib: int = CONTACT_MEMORY_KIB
    iterations: int = CONTACT_ITERATIONS
    lanes: int = CONTACT_LANES

    @classmethod
    def create(cls, contact: str) -> Self:
        """Fingerprint a contact under a new random salt.

        Args:
            contact: The contact as the person gave it.

        Returns:
            The fingerprint, with its salt.
        """
        return cls.of(contact, secrets.token_bytes(CONTACT_SALT_BYTES))

    @classmethod
    def of(cls, contact: str, salt: bytes) -> Self:
        """Fingerprint a contact under a given salt, as a computer that read the file does.

        Args:
            contact: The contact as the person gave it.
            salt: The salt that the person's file carries.

        Returns:
            The fingerprint.
        """
        return cls(
            salt,
            cls._digest_of(contact, salt, CONTACT_MEMORY_KIB, CONTACT_ITERATIONS, CONTACT_LANES),
        )

    def matches(self, contact: str) -> bool:
        """Tell whether a contact is the one that this fingerprint hides.

        Args:
            contact: The contact to test.

        Returns:
            True when the contact gives the same digest under the same salt and setting.
        """
        guess = self._digest_of(contact, self.salt, self.memory_kib, self.iterations, self.lanes)
        return hmac.compare_digest(guess, self.digest)

    @staticmethod
    def _digest_of(
        contact: str, salt: bytes, memory_kib: int, iterations: int, lanes: int
    ) -> bytes:
        function = Argon2id(
            salt=salt,
            length=CONTACT_DIGEST_BYTES,
            iterations=iterations,
            lanes=lanes,
            memory_cost=memory_kib,
        )
        return function.derive(contact.encode())


# pylint: disable-next=too-many-instance-attributes  # The conceptual model gives the class its settings.
class Organisation:
    """A group that runs camera traps with PACHA.

    Its members, store, consensus rule and data are kept apart from every other organisation.
    """

    id: OrganisationId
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

    def __init__(self, identifier: OrganisationId, name: str) -> None:
        """Make an organisation with the starting values of its settings.

        Args:
            identifier: The organisation's identifier.
            name: The name its founder wrote; PACHA names the folder after it (D-779).

        Raises:
            ValueError: When the name is blank, since the folder takes its name from it.
        """
        if not name.strip():
            message = "an organisation needs a name, since PACHA names its folder after it (D-779)"
            raise ValueError(message)
        self.id = identifier
        self.name = name
        # The starting values come from the conceptual model's initial values; a coordinator
        # changes each one later, so a record of the setting overrides it (D-260, D-519, D-968).
        self.default_data_licence = None
        self.default_media_licence = None
        self.recycle_bin_days = 30
        self.default_grouping_interval = dt.timedelta(seconds=30)
        self.arrival_photo_tolerance = dt.timedelta(minutes=30)
        self.station_join_metres_with_name = 100.0
        self.station_join_metres_any_name = 30.0
        self.far_coordinates_metres = None
        self.assignment_idle_days = 14
        self.reminder_field_count = 50
        self.reminder_wait_days = 3
        self.includes_people_media = False
        self.allows_clip_sound = False
        self.frames_per_second = 1.0
        self.crops_per_track = 40
        self.test_share = 0.2
        self.minimum_held_back_stations = 3
        self.maximum_draws = 100_000
        self.minimum_crops = 150
        self.default_threshold = 0.5
        self.default_independence_interval = dt.timedelta(minutes=30)
        self.minimum_stations_with_effort = 20
        self.minimum_detections_per_species = 20
        self.national_threat_list = None
        self.experts_check_size = 100
        # Both are derived and never set (D-235); a new organisation has no schedule, and the
        # founder is no expert yet, so both start false.
        self.calibration_clock_on = False
        self.has_active_expert = False
        self.minimum_effort = None
        self.inference_time_limit = dt.timedelta(hours=8)
        self.inference_frame_stride = None
        self.calibration_schedule = None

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
    def create(cls, name: str, *, clock: TrustedClock) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: found_organisation 3.

        Args:
            name: The name its founder wrote.
            clock: The trusted clock, which gives the identifier its time (D-371).

        Raises:
            ValueError: When the name is blank.
        """
        return cls(OrganisationId(record_bodies.new_identifier(clock)), name)

    def admit_founder(
        self, details: FoundingDetails, language: InterfaceLanguage, *, clock: TrustedClock
    ) -> "Admission":
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: found_organisation 4.

        The class diagram returns the records. The founder's key needs her identifier, and her
        records need the key's fingerprint, so this step returns the founder and her grant, and
        the service makes the records once it holds the key.

        Args:
            details: What the founder wrote.
            language: The language of this computer, which starts as hers (Q9).
            clock: The trusted clock.

        Returns:
            The founder, who belongs to this organisation, and her coordinator grant.

        Raises:
            ValueError: When her full name or her display name is blank (P3 of
                found_organisation).
        """
        if not details.display_name.strip():
            message = "the founder needs a display name (D-933)"
            raise ValueError(message)
        founder = Person.create(
            details.full_name,
            contact=details.contact,
            display_name=details.display_name,
            language=language,
            organisation=self,
            clock=clock,
        )
        return Admission(founder, founder.grant(Role.COORDINATOR, clock=clock))

    def record_of(self, maker: RecordMaker, author: PersonId) -> Record:
        """Make the Organisation record that gives this organisation its name.

        Args:
            maker: Makes the record with this computer's key and the trusted clock.
            author: The person who founds the organisation.

        Returns:
            The record.
        """
        return maker.make(
            record_bodies.ORGANISATION,
            record_bodies.OrganisationBody(organisation=self.id, name=self.name),
            author=author,
        )


# pylint: disable-next=too-many-instance-attributes  # The conceptual model gives the class its attributes.
class Person:
    """A person of the organisation who works with PACHA, in any role.

    The roles are annotator, expert, specialist, coordinator and ML practitioner.
    """

    id: PersonId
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
    organisation: Organisation

    def __init__(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One argument for each attribute that a person starts with.
        self,
        identifier: PersonId,
        full_name: str,
        *,
        contact: str | None,
        display_name: str | None,
        language: InterfaceLanguage,
        organisation: Organisation,
        specialties: frozenset[TaxonomicGroupId],
    ) -> None:
        """Make an active person who belongs to an organisation.

        Args:
            identifier: The person's identifier.
            full_name: Her full name; a first name and a surname are enough (D-811).
            contact: How to reach her.
            display_name: The name that PACHA shows beside her work.
            language: The language of her screens.
            organisation: The organisation she belongs to (A29).
            specialties: The taxonomic groups of a specialist; none for other roles.

        Raises:
            ValueError: When the full name is blank.
        """
        if not full_name.strip():
            message = "a person needs a full name (D-811)"
            raise ValueError(message)
        self.id = identifier
        self.full_name = full_name
        self.contact = contact
        self.display_name = display_name
        self.language = language
        self.organisation = organisation
        self.specialties = specialties
        # The initial values and derived attributes of the conceptual model (s12.6.2, p. 232).
        self.status = PersonStatus.ACTIVE
        self.anonymised = False
        self.last_batch_size = None
        self.last_review_batch_size = None
        self.median_time_with_proposals = None
        self.median_time_without_proposals = None
        self.awaiting_role = False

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
        clock: TrustedClock,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: create_person 5.1, sign_up 6.1 and found_organisation 4.1.

        Args:
            full_name: Her full name.
            contact: How to reach her.
            display_name: The name that PACHA shows beside her work.
            language: The language of her screens.
            organisation: The organisation she belongs to.
            specialties: The taxonomic groups of a specialist.
            clock: The trusted clock, which gives her identifier its time (D-371).

        Raises:
            ValueError: When the full name is blank.
        """
        return cls(
            PersonId(record_bodies.new_identifier(clock)),
            full_name,
            contact=contact,
            display_name=display_name,
            language=language,
            organisation=organisation,
            specialties=specialties,
        )

    def grant(self, role: Role, *, clock: TrustedClock) -> "RoleGrant":
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: create_person 5.2 and found_organisation 4.2.

        Args:
            role: The role to give her.
            clock: The trusted clock; the grant is valid from now with no end (D-371).

        Returns:
            The grant.
        """
        return RoleGrant.create(role, clock.now(), person=self)

    def record_of(self, maker: RecordMaker) -> Record:
        """Make the Person record that names her display name, her language and her organisation.

        The record names her by identifier and carries her display name and her language; her
        full name and contact live in her person files (D-770, D-933).

        Args:
            maker: Makes the record with this computer's key and the trusted clock.

        Returns:
            The record, whose author is the person herself.

        Raises:
            ValueError: When she has no display name, which every Person record carries.
        """
        if self.display_name is None:
            message = "a Person record carries a display name (D-933)"
            raise ValueError(message)
        body = record_bodies.PersonBody(
            person=self.id,
            organisation=self.organisation.id,
            display_name=self.display_name,
            language=self.language,
        )
        return maker.make(record_bodies.PERSON, body, author=self.id)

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
    person: Person

    def __init__(  # pylint: disable=too-many-arguments  # One argument for each attribute that a grant starts with.
        self,
        role: Role,
        validity: Interval[dt.datetime],
        person: Person,
        *,
        escalation_days: int | None,
        review_batch_days: int | None,
    ) -> None:
        """Make a grant that is in force.

        Args:
            role: The role given.
            validity: The span in which the grant holds; its end stays empty while it has none.
            person: The person who receives it (A30).
            escalation_days: A specialist's time limit to answer, in days.
            review_batch_days: How many days a review batch of hers lasts.
        """
        self.role = role
        self.validity = validity
        self.person = person
        self.escalation_days = escalation_days
        self.review_batch_days = review_batch_days
        self.removed_at = None
        # The state is derived from the span and the removal (D-278); a new grant is granted.
        self.state = RoleGrantState.GRANTED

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

        Args:
            role: The role to give.
            valid_from: The first instant of the grant, from the trusted clock.
            ends_on: The last instant at which the grant holds, itself included, or None for a
                grant with no end.
            escalation_days: A specialist's time limit to answer, in days.
            review_batch_days: How many days a review batch of hers lasts.
            person: The person who receives it.
        """
        return cls(
            role,
            Interval(valid_from, ends_on),
            person,
            escalation_days=escalation_days,
            review_batch_days=review_batch_days,
        )

    def record_of(self, maker: RecordMaker, author: PersonId) -> Record:
        """Make the RoleGrant record that gives the role to the person.

        Args:
            maker: Makes the record with this computer's key and the trusted clock.
            author: The person who made the act; the founder grants herself the first role.

        Returns:
            The record.
        """
        body = record_bodies.RoleGrantBody(
            person=self.person.id,
            role=self.role,
            valid_from=self.validity.start,
            valid_to=self.validity.end,
        )
        return maker.make(record_bodies.ROLE_GRANT, body, author=author)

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
    public_key: bytes

    def __init__(
        self,
        person: PersonId,
        computer: ComputerId,
        private: Ed25519PrivateKey,
    ) -> None:
        """Make a key from its private part, which the entity keeps until the secure store has it.

        Args:
            person: The person whose computer holds the key.
            computer: The computer that holds it.
            private: The key's private part, which the class diagram's attributes leave out; the
                secure store keeps it (D-885).
        """
        self._private: Ed25519PrivateKey | None = private
        self.person = person
        self.computer = computer
        self.public_key = _public_bytes(private)
        self.computer_key = computer_key_of(self.public_key)
        self.revoked = False

    @property
    def private(self) -> Ed25519PrivateKey:
        """The key's private part, which only the secure store keeps (D-885).

        Raises:
            ValueError: When this object was made without it.
        """
        if self._private is None:
            message = f"key {self.computer_key} holds no private part; the secure store has it"
            raise ValueError(message)
        return self._private

    def revoke(self) -> "ComputerKeyRevocation":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: revoke_computer_key 3 and disconnect_computer 3.
        """
        raise NotImplementedError

    @classmethod
    def create(cls, person: PersonId, *, clock: TrustedClock) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: sign_up 8, register_computer_key 4, found_organisation 5 and
        make_computer_key 2.

        Args:
            person: The person whose computer the key belongs to.
            clock: The trusted clock, which gives the computer's identifier its time (D-371).

        Returns:
            A key with a new private part, which the caller hands to the secure store.
        """
        return cls(
            person, ComputerId(record_bodies.new_identifier(clock)), Ed25519PrivateKey.generate()
        )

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
    public_key: bytes
    fingerprint: ComputerKeyId

    def __init__(self, person: PersonId, private: Ed25519PrivateKey) -> None:
        """Make a spare key from its private part, which only the recovery code keeps.

        Args:
            person: The coordinator whose spare key it is.
            private: The key's private part. The object keeps it until the founder has read the
                recovery code once, and PACHA keeps no copy on the computer (D-1004).
        """
        self._private: Ed25519PrivateKey | None = private
        self.person = person
        self.public_key = _public_bytes(private)
        self.fingerprint = computer_key_of(self.public_key)

    @property
    def recovery_code(self) -> str:
        """The spare key's private part as the text that the founder keeps on paper (D-1004).

        Raises:
            ValueError: When this object was made without the private part.
        """
        if self._private is None:
            message = f"spare key {self.fingerprint} holds no private part"
            raise ValueError(message)
        return recovery_code_of(self._private)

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

        Args:
            person: The coordinator whose spare key it is.

        Returns:
            A spare key with a new private part.
        """
        return cls(person, Ed25519PrivateKey.generate())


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
    secret_expiry: dt.date | None
    audience: ClientAudience | None

    def __init__(
        self,
        client_id: ClientId,
        secret_expiry: dt.date | None,
        audience: ClientAudience | None,
    ) -> None:
        """Make the client as the records keep it.

        Args:
            client_id: The client's identifier at the storage provider.
            secret_expiry: The day the client's secret expires, if the storage sets one.
            audience: Who may sign in through the client, for the storage that distinguishes.
        """
        self.client_id = client_id
        self.secret_expiry = secret_expiry
        self.audience = audience

    @classmethod
    def create(cls, client: dtos.StorageClient) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: found_organisation 7.

        The secret stays out: the join code carries it, and no record file does (D-772).

        Args:
            client: The client the founder or a coordinator brought.
        """
        return cls(client.client_id, client.secret_expiry, client.audience)

    def facts(self) -> record_bodies.ClientFacts:
        """Give what the records keep of this client.

        Returns:
            The client's identifier, the expiry of its secret and its audience.
        """
        return record_bodies.ClientFacts(
            client_id=self.client_id, secret_expiry=self.secret_expiry, audience=self.audience
        )


class JoinCode:
    """The short text a coordinator sends an invited person.

    The join code carries the organisation's storage client and the fingerprint of its founding
    record.
    """

    organisation: OrganisationId

    def __init__(self, organisation: OrganisationId) -> None:
        """Make the join code of an organisation.

        The code's text needs the founding record's fingerprint, which exists only after this
        object, so a query makes the text when it is shown (D-772).

        Args:
            organisation: The organisation whose client and founding record the code carries.
        """
        self.organisation = organisation

    @classmethod
    def create(cls, organisation: OrganisationId) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: found_organisation 8.

        Args:
            organisation: The organisation the code belongs to.
        """
        return cls(organisation)


class FoundingRecord:
    """The first record of an organisation's store, signed by its founder.

    The record holds the organisation's name and its first coordinator. The founding record never
    changes.
    """

    id: RecordId
    organisation: OrganisationId
    computer_key: ComputerKeyId
    spare_key: ComputerKeyId
    has_join_code: bool
    client: ClientId | None
    record: Record | None

    def __init__(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One argument for each link of the record's body.
        self,
        identifier: RecordId,
        organisation: OrganisationId,
        computer_key: ComputerKeyId,
        spare_key: ComputerKeyId,
        *,
        has_join_code: bool,
        client: ClientId | None,
        record: Record | None = None,
    ) -> None:
        """Hold the founding record, made now or read back from the module's file.

        The founding record names the spare key and the join code by link. The file keeps the
        spare key's fingerprint and whether a join code exists, and nothing needs more of them
        once the record exists, so this object holds those two facts and no key material.

        Args:
            identifier: The record's identifier.
            organisation: The organisation it founds.
            computer_key: The first trusted key, by fingerprint.
            spare_key: The founder's spare key, by fingerprint.
            has_join_code: Whether the record has a join code; none on a network drive (D-812).
            client: The organisation's client, or None on a network drive.
            record: The record in the envelope of D-580; None for a record read from the file.
        """
        self.id = identifier
        self.organisation = organisation
        self.computer_key = computer_key
        self.spare_key = spare_key
        self.has_join_code = has_join_code
        self.client = client
        self.record = record

    @classmethod
    def create(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The class diagram fixes five parameters and the record needs its maker.
        cls,
        organisation: OrganisationId,
        computer_key: ComputerKey,
        spare_key: SpareKey,
        join_code: JoinCode | None,
        client: StorageClient | None,
        *,
        maker: RecordMaker,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: found_organisation 9.

        The class diagram passes the key's fingerprint; the record also carries the public part,
        which a fingerprint cannot give back, so this step takes the key itself (D-954).

        Args:
            organisation: The organisation it founds.
            computer_key: The founder's key, the first trusted key; its person is the first
                coordinator.
            spare_key: The founder's spare key.
            join_code: The join code, or None on a network drive.
            client: The organisation's client, or None on a network drive.
            maker: Makes the record, signed by the founder's key.
        """
        body = record_bodies.FoundingBody(
            organisation=organisation,
            coordinator=computer_key.person,
            computer=computer_key.computer,
            computer_key=computer_key.computer_key,
            computer_public_key=computer_key.public_key.hex(),
            spare_key=spare_key.fingerprint,
            spare_public_key=spare_key.public_key.hex(),
            join_code=join_code is not None,
            client=None if client is None else client.facts(),
        )
        record = maker.make(record_bodies.FOUNDING_RECORD, body, author=computer_key.person)
        return cls(
            record.identifier,
            organisation,
            computer_key.computer_key,
            spare_key.fingerprint,
            has_join_code=join_code is not None,
            client=None if client is None else client.client_id,
            record=record,
        )

    @property
    def made_record(self) -> Record:
        """The record that ``create`` made, ready for the outbox.

        Raises:
            ValueError: When this object was read back from the module's file, which keeps the
                facts of the record and not its line.
        """
        if self.record is None:
            message = f"founding record {self.id} was read from the file and holds no record"
            raise ValueError(message)
        return self.record

    def replace_client(
        self,
        client: StorageClient,
        *,
        maker: RecordMaker,
        author: PersonId,
        replaces: RecordId | None,
    ) -> "ClientRecord":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: replace_storage_client 3.

        The founding record never changes (TC-15), so this step makes the client record that
        supersedes the client it carries, and returns it.

        Args:
            client: The new client.
            maker: Makes the record, signed by the coordinator's computer.
            author: The coordinator who replaces the client.
            replaces: The client record that the new one replaces, or None at the first
                replacement. The founding record never changes, and no record may name it as
                superseded, since a reader would then stop trusting the key it carries (TC-15,
                D-580).

        Returns:
            The client record.
        """
        body = record_bodies.ClientRecordBody(organisation=self.organisation, client=client.facts())
        record = maker.make(
            record_bodies.CLIENT_RECORD, body, author=author, superseded_record=replaces
        )
        return ClientRecord(record, body)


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

    id: RecordId
    organisation: OrganisationId
    client: StorageClient
    record: Record

    def __init__(self, record: Record, body: record_bodies.ClientRecordBody) -> None:
        """Hold the client record that was made, with the client its body names.

        Args:
            record: The record in the envelope of D-580.
            body: The record's body.
        """
        self.id = record.identifier
        self.record = record
        self.organisation = body.organisation
        self.client = StorageClient(
            body.client.client_id, body.client.secret_expiry, body.client.audience
        )


# A system names a locale by its language in one of three forms: the code of the Unix systems and of
# macOS («es_EC», «es-EC»), and the word of the Windows C runtime («Spanish_Ecuador.1252»). The
# language comes first in each, so the letters before the first other character name it. The
# first two letters would take «Estonian_Estonia» for Spanish (Q9 of found_organisation).
_LANGUAGE_OF_LOCALE: Final = re.compile(r"[A-Za-z]+")
_SPANISH_NAMES: Final = frozenset({"es", "spanish"})


class LocalSettings:
    """The settings of this computer, in one instance.

    A new person's language starts as the language of this computer when that language is Spanish or
    English, and English otherwise (Object-Oriented Analysis and Design for Information Systems,
    §13.3.4).
    """

    def __init__(self, locale_name: Callable[[], str | None]) -> None:
        """Make the settings of this computer.

        Args:
            locale_name: Reads the locale of the computer's interface, in any form that a system
                gives: «es_EC», «es-EC» or «Spanish_Ecuador.1252». The core's start-up passes the
                adapter that reads each system's own setting, and a test passes its own.
        """
        self._locale_name = locale_name

    def computer_language(self) -> InterfaceLanguage:
        """Asks this service for data and changes nothing.

        Steps that call it: create_person 4 and found_organisation 2.

        Returns:
            Spanish where the computer's interface is Spanish, and English otherwise.
        """
        language = _LANGUAGE_OF_LOCALE.match((self._locale_name() or "").strip())
        if language is not None and language.group().lower() in _SPANISH_NAMES:
            return InterfaceLanguage.SPANISH
        return InterfaceLanguage.ENGLISH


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
