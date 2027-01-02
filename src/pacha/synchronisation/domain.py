"""The domain classes of Synchronisation and membership: its entities, values and other classes.

Each class keeps the attributes and the method signatures of the class diagram. A value is a frozen
data class (C8 of D-1066), and a kind of a general class inherits from it, since it can replace the
general class everywhere (C11 of D-1066). A method's body raises NotImplementedError until the task
that needs it fills it (D-1114).
"""

# pylint: disable=duplicate-code  # Every skeleton has the same body until its task fills it.
# pylint: disable=too-many-lines  # The class diagrams give the module 46 classes, and each keeps its place here.

import base64
import datetime as dt
import hashlib
import hmac
import json
import re
import secrets
from collections.abc import Callable, Iterable, Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from types import MappingProxyType
from typing import Annotated, Final, Self

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)
from pydantic import Field

from pacha.shared_kernel import dtos
from pacha.shared_kernel.dtos import (
    AssignmentSummary,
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
    FolderKind,
    InterfaceLanguage,
    KeyState,
    NotCountedReason,
    PersonStatus,
    Role,
    RoleGrantState,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import (
    BatchCode,
    CardId,
    ClientId,
    ComputerId,
    ComputerKeyId,
    ObservationFieldId,
    OrganisationId,
    PersonId,
    RecordId,
    SequenceId,
    StorageAccountId,
    TaxonomicGroupId,
)
from pacha.shared_kernel.record_files import FingerprintText, computer_key_of
from pacha.shared_kernel.records import SHA256_HEX, Record
from pacha.shared_kernel.role_grants import role_grant_at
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
    """The SHA-256 of a weekly bundle's bytes, which the bundle record signs (D-596).

    A new computer hashes the bundle it downloads and compares the result with this value, so a
    bundle that someone replaced never delivers a file (UC-10 E25). For example, the bundle of
    an empty ZIP has the hash «8739c76e681f900923b900c9df0ef75cf421d39cabb54650c4b9ad19b6a76d85».

    Attributes:
        digest: The hash in 64 lower-case hexadecimal characters.

    Raises:
        ValueError: When the digest is not 64 lower-case hexadecimal characters.
    """

    digest: str

    def __post_init__(self) -> None:
        """Refuse a digest that no SHA-256 gives."""
        if re.fullmatch(SHA256_HEX, self.digest) is None:
            message = (
                f"a bundle's hash is 64 lower-case hexadecimal characters, not {self.digest!r}"
            )
            raise ValueError(message)

    @classmethod
    def of(cls, content: bytes) -> Self:
        """Hash a bundle's bytes.

        Args:
            content: The bundle as packed or as downloaded.

        Returns:
            The bundle's hash.
        """
        return cls(hashlib.sha256(content).hexdigest())


@dataclass(frozen=True, slots=True)
class DriveFolder:
    """A folder of a network drive that a person opens herself, since the drive shares nothing.

    A storage without accounts has nobody to share a folder with her, so she opens the
    organisation's folder «PACHA · name» on the drive (UC-44 E3.2, D-812).

    Attributes:
        path: The folder's path, as this computer names it, such as «/mnt/office/PACHA · X».
    """

    path: str


@dataclass(frozen=True, slots=True)
class RecordVersion:
    """The version of a person's record that a coordinator read, so that a change can be refused.

    The class diagrams name this type without its fields. The version is a digest of what a
    coordinator's act changes about a person: her status, her specialties and each of her role
    grants. A change that another coordinator's act made after she read it changes the digest,
    and a display name or a language that the person wrote herself does not.

    Attributes:
        digest: The SHA-256 of those attributes, as 64 lower-case hexadecimal characters.
    """

    digest: str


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


@dataclass(frozen=True, slots=True, order=True)
class Week:
    """One week of uploads, from Monday 00:00 to the next Monday 00:00 in UTC (D-596).

    A record file's path names the day of its upload (D-582), so every computer puts a file in
    the same week, whatever its own time zone. For example, the files uploaded from Monday 6
    October to Sunday 12 October 2025 form the week whose ``monday`` is 6 October 2025. Weeks
    sort in time order.

    Attributes:
        monday: The week's first day.

    Raises:
        ValueError: When the day is not a Monday.
    """

    monday: dt.date

    def __post_init__(self) -> None:
        """Refuse a first day that is not a Monday, since two weeks must never overlap."""
        if self.monday.weekday() != 0:
            message = f"a week starts on a Monday, and {self.monday.isoformat()} is no Monday"
            raise ValueError(message)

    @classmethod
    def of(cls, day: dt.date) -> Self:
        """Give the week that holds a day.

        Args:
            day: Any day, such as the day that names a record file's folder.

        Returns:
            The week whose Monday is that day or the last Monday before it.
        """
        return cls(day - dt.timedelta(days=day.weekday()))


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


@dataclass(frozen=True, slots=True)
class Admitted:
    """The person that a coordinator recorded and the grants of her roles.

    The class diagram's step returns the records. The coordinator's key already exists when she
    records a person, so the service makes the records from this value with her key and her
    identifier, as it does for a founding.

    Attributes:
        person: The new person, who belongs to the organisation.
        grants: One grant for each role the coordinator gave, in the order of the role names.
    """

    person: "Person"
    grants: "tuple[RoleGrant, ...]"


# The recovery code is the spare key's 32-byte seed in base32, whose alphabet has no 0, 1, 8 or 9
# to mistake for a letter, written in groups of four so that a person copies it by hand (D-1004).
RECOVERY_CODE_GROUP: Final = 4
_SEED_BYTES: Final = 32
_BASE32_PADDED_LENGTH: Final = 56


# PACHA creates the folder «PACHA · name» in the place the founder picks, with two folders inside:
# the shared folder, which every member reads, and the coordinators' folder (D-779, D-354). The
# third folder joins them once a field admits experts and specialists (D-955). The signed first
# line of a record file and the exchange's own rows name a folder by its constant below, since each
# computer may reach «PACHA · name» at another path (D-581, UC-10 E22).
FOLDER_PREFIX: Final = "PACHA · "
ORGANISATION_FOLDER: Final = ""
"""The name of «PACHA · name» itself, for a call about the folder that holds the others."""
SHARED_FOLDER: Final = "shared"
COORDINATORS_FOLDER: Final = "coordinators"
PEOPLE_FOLDER: Final = "people"
"""The folder beside «records» in both of those folders, with one file per person (D-770)."""
THIRD_FOLDER: Final = "third"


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


def last_instant_of(day: dt.date) -> dt.datetime:
    """Give the last instant of a day, in UTC, which a grant that ends on that day holds through.

    A grant holds through its last instant, itself included, and the form gives only a date
    (D-278). The computer's time zone decides nothing in PACHA, so the day ends in UTC (D-371).

    Args:
        day: The date on which the grant ends.

    Returns:
        The day's last microsecond.
    """
    return dt.datetime.combine(day, dt.time.max, tzinfo=dt.UTC)


def _public_bytes(private: Ed25519PrivateKey) -> bytes:
    """Give the 32 raw bytes of a private key's public part."""
    return private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)


def _public_part(private: Ed25519PrivateKey | None, public_key: bytes | None) -> bytes:
    """Give a key's public part from exactly one of its two parts, as a key's constructor needs.

    Raises:
        ValueError: When both parts or neither part is given.
    """
    if private is None and public_key is not None:
        return public_key
    if private is not None and public_key is None:
        return _public_bytes(private)
    message = "a key takes its private part or its public part, exactly one of them"
    raise ValueError(message)


def folders_of(roles: AbstractSet[Role]) -> frozenset[FolderKind]:
    """Name the folders that a set of roles holds (D-354, D-955).

    Every role holds the shared folder. The coordinator, the expert and the specialist also hold
    the third folder. Only the coordinator holds the coordinators' folder. A person without a
    role holds no folder, since removing her last role withdraws the shared folder (D-278).

    Args:
        roles: The roles in force.

    Returns:
        The folders that those roles hold.
    """
    return frozenset(folder for role in roles for folder in ROLE_FOLDERS[role])


ROLE_FOLDERS: Final[Mapping[Role, frozenset[FolderKind]]] = MappingProxyType(
    {
        Role.ANNOTATOR: frozenset({FolderKind.SHARED_FOLDER}),
        Role.ML_PRACTITIONER: frozenset({FolderKind.SHARED_FOLDER}),
        Role.EXPERT: frozenset({FolderKind.SHARED_FOLDER, FolderKind.THIRD_FOLDER}),
        Role.SPECIALIST: frozenset({FolderKind.SHARED_FOLDER, FolderKind.THIRD_FOLDER}),
        Role.COORDINATOR: frozenset(
            {FolderKind.SHARED_FOLDER, FolderKind.THIRD_FOLDER, FolderKind.COORDINATORS_FOLDER}
        ),
    }
)
"""The folders that each role holds, the rule of D-354 and D-955 that folders_of applies."""


def _instant_of(computer: ComputerId) -> dt.datetime:
    """Read the instant that a computer's identifier holds: its first 48 bits, in milliseconds."""
    milliseconds = computer.int >> 80
    return dt.datetime.fromtimestamp(milliseconds / 1000, tz=dt.UTC)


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


# A spare key signs these bytes, never the bare fingerprint, so its signature cannot pass for a
# signature of any other PACHA message (D-1004).
_COUNTERSIGNED_PREFIX: Final = b"PACHA countersigns the computer key "


def countersigned_text(key: ComputerKeyId) -> bytes:
    """Give the bytes that a spare key signs to countersign a new computer key (D-1004).

    The key's full fingerprint is the SHA-256 of its public part, so the signature binds the
    public part too.

    Args:
        key: The new key, by its full fingerprint.

    Returns:
        A fixed prefix followed by the fingerprint in ASCII.
    """
    return _COUNTERSIGNED_PREFIX + key.encode("ascii")


def spare_signature_holds(spare_public_key: bytes, key: ComputerKeyId, signature: bytes) -> bool:
    """Tell whether a spare key signed its countersignature of a new computer key (D-1004).

    Args:
        spare_public_key: The 32 bytes of the spare key's public part.
        key: The new key, by its full fingerprint.
        signature: The 64 bytes that the countersignature carries.

    Returns:
        Whether the signature checks against the spare key.
    """
    try:
        Ed25519PublicKey.from_public_bytes(spare_public_key).verify(
            signature, countersigned_text(key)
        )
    except (InvalidSignature, ValueError):
        return False
    return True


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

    def admit(
        self, person: PersonData, language: InterfaceLanguage, *, clock: TrustedClock
    ) -> Admitted:
        """Create the person that a coordinator recorded, and a grant for each of her roles.

        Steps that call it: create_person 5.

        The person starts in the language of the coordinator's computer. Every grant is valid
        from now with no end, since only a specialist grant has an end date and the form does not
        offer that role here (I-02).

        Args:
            person: What the coordinator gave: full name, contact, roles and specialty.
            language: The language of this computer, which starts as hers (Q4).
            clock: The trusted clock, which gives each identifier and each grant its time (D-371).

        Returns:
            The person and her grants.

        Raises:
            ValueError: When the full name is blank, or the roles hold the specialist, which is
                granted apart with its end date and its time limits (P4 and P5).
        """
        if Role.SPECIALIST in person.roles:
            message = "the specialist role is granted apart, with its end date (UC-36 V2)"
            raise ValueError(message)
        new_person = Person.create(
            person.full_name,
            contact=person.contact,
            language=language,
            organisation=self,
            specialties=frozenset(person.specialty),
            clock=clock,
        )
        grants = tuple(new_person.grant(role, clock=clock) for role in sorted(person.roles))
        new_person.role_grants.extend(grants)
        return Admitted(new_person, grants)

    def remove_member(
        self, person: "Person", *, maker: RecordMaker, author: PersonId
    ) -> list[Record]:
        """Remove a member and blank her display name, and make the records that say so.

        Steps that call it: delete_person 7 and the join of update_person, which removes the entry
        (D-1114).

        The organisation sends the destroy message, since it holds its members through A29
        (Object-Oriented Analysis and Design for Information Systems, §13.4.2). The removal is a
        record, and nothing is deleted in place (D-228).

        Args:
            person: The member to remove.
            maker: Makes the records with the signing key of this computer and the trusted clock.
            author: The coordinator, who signs both records.

        Returns:
            The PersonRemoval record, then the BlankingAct record.

        Raises:
            ValueError: When the person belongs to another organisation.
        """
        if person.organisation.id != self.id:
            message = f"the person {person.id} is no member of the organisation {self.id}"
            raise ValueError(message)
        removal = person.destroy()
        blanking = BlankingAct.create(person.id)
        return [removal.record_of(maker, author), blanking.record_of(maker, author)]

    def enrol(
        self,
        full_name: str,
        display_name: str,
        language: InterfaceLanguage,
        *,
        clock: TrustedClock,
    ) -> "Person":
        """Create the member that nobody recorded, who awaits a role.

        Steps that call it: sign_up 6.

        Args:
            full_name: The full name she wrote.
            display_name: The display name she wrote (D-810).
            language: The language she chose.
            clock: The trusted clock, which gives her identifier its time (D-371).

        Returns:
            The new person, with no role grant.

        Raises:
            ValueError: When the full name is blank.
        """
        return Person.create(
            full_name,
            display_name=display_name,
            language=language,
            organisation=self,
            clock=clock,
        )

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


def _refuse_blank_full_name(full_name: str) -> None:
    """Refuse a blank full name; a first name and a surname are enough (D-811).

    The reading of a person file follows the same rule, ``records.is_blank``, so no name that an
    exchange keeps is one that a person refuses here (``person_files``).

    Args:
        full_name: The full name that a person starts with or takes.

    Raises:
        ValueError: When the full name is blank.
    """
    if record_bodies.is_blank(full_name):
        message = "a person needs a full name (D-811)"
        raise ValueError(message)


_SIGN_UP_INPUT: Final = "request"
"""The parameter of ``sign_up`` that carries the form, which the local API names in its refusal."""


def refuse_unfinished_form(form: dtos.SignUpRequest) -> None:
    """Refuse a sign-up whose commitment the person declined, or whose form lacks a name.

    Declining the commitment is withdrawing, so PACHA may keep nothing of her (UC-44 V2, D-959).
    She gives two names. A first name and a surname are enough for the full name, and she writes
    the display name herself (UC-44 E6, D-810, D-811). The function checks only that neither name
    is blank. A person whom a coordinator recorded gives both names too: the other computers read
    them in her person file, and a blank full name there would hide the one that the coordinator
    typed (D-770).

    Args:
        form: What she wrote in the sign-up form.

    Raises:
        InvalidInputError: When she declined the commitment, or when a name is empty or holds
            only spaces.
    """
    if not form.commitment_accepted:
        problem = "a person joins only once she accepts the organisation's commitment"
    elif not form.full_name.strip():
        problem = "the full name is missing; a first name and a surname are enough"
    elif not form.display_name.strip():
        problem = "the display name is missing; each person writes her own"
    else:
        return
    raise InvalidInputError(_SIGN_UP_INPUT, problem)


# pylint: disable-next=too-many-instance-attributes,too-many-public-methods  # The conceptual model gives the class its attributes and its steps.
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
        full_name: str | None,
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
            full_name: Her full name; a first name and a surname are enough (D-811). None on a
                computer that holds the person's record and not her person file, which keeps the
                names (D-770).
            contact: How to reach her.
            display_name: The name that PACHA shows beside her work.
            language: The language of her screens.
            organisation: The organisation she belongs to (A29).
            specialties: The taxonomic groups of a specialist; none for other roles.

        Raises:
            ValueError: When the full name is blank.
        """
        if full_name is not None:
            _refuse_blank_full_name(full_name)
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
        # A30: the grants that this object knows, which the service fills when it reads her.
        self.role_grants: list[RoleGrant] = []

    @classmethod
    def restore(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One argument for each attribute that a stored person holds.
        cls,
        identifier: PersonId,
        *,
        full_name: str | None,
        contact: str | None,
        display_name: str | None,
        language: InterfaceLanguage,
        organisation: Organisation,
        specialties: frozenset[TaxonomicGroupId],
        status: PersonStatus,
        anonymised: bool,
        role_grants: "Iterable[RoleGrant]",
    ) -> Self:
        """Rebuild a person from the rows of the module's file.

        Args:
            identifier: The person's identifier.
            full_name: Her full name, or None where this computer does not hold it.
            contact: How to reach her, or None where this computer does not hold it.
            display_name: Her display name, or None while she has not written it.
            language: The language of her screens.
            organisation: The organisation she belongs to.
            specialties: Her taxonomic groups.
            status: Her status.
            anonymised: Whether a coordinator anonymised her.
            role_grants: Her role grants, removed ones included.

        Returns:
            The person.
        """
        person = cls(
            identifier,
            full_name,
            contact=contact,
            display_name=display_name,
            language=language,
            organisation=organisation,
            specialties=specialties,
        )
        person.status = status
        person.anonymised = anonymised
        person.role_grants.extend(role_grants)
        return person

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

    def record_of(self, maker: RecordMaker, *, author: PersonId | None = None) -> Record:
        """Make the Person record that gives her to the organisation.

        The record names her by identifier and carries her display name, her language and her
        specialties; her full name and contact live in her person files (D-770, D-933). A person
        that a coordinator recorded has no display name yet, and the record leaves it empty.

        Args:
            maker: Makes the record with the signing key of this computer and the trusted clock.
            author: The person who made the act; the person herself when it is left out, as a
                founder is, and the coordinator who recorded her otherwise.

        Returns:
            The record.
        """
        body = record_bodies.PersonBody(
            person=self.id,
            organisation=self.organisation.id,
            display_name=self.display_name,
            language=self.language,
            specialties=self.specialties or None,
        )
        return maker.make(record_bodies.PERSON, body, author=self.id if author is None else author)

    def adoption_record_of(self, maker: RecordMaker) -> Record:
        """Make the Person record in which she writes her display name and chooses her language.

        The record carries nothing else, so it never undoes a change that a coordinator made to her
        status or specialties after she read her own record (D-810, D-933).

        Args:
            maker: Makes the record with the key of her new computer.

        Returns:
            The record, whose author is the person herself.
        """
        body = record_bodies.PersonBody(
            person=self.id,
            organisation=self.organisation.id,
            display_name=self.display_name,
            language=self.language,
        )
        return maker.make(record_bodies.PERSON, body, author=self.id)

    def version(self) -> RecordVersion:
        """Digest what a coordinator's act changes about her, as it stands now.

        Returns:
            The version of her status, her specialties and her grants.
        """
        grants = sorted(
            (
                grant.role.value,
                to_column(grant.validity.start),
                to_column(grant.validity.end),
                to_column(grant.removed_at),
                grant.escalation_days,
                grant.review_batch_days,
            )
            for grant in self.role_grants
        )
        facts = [self.status.value, sorted(str(group) for group in self.specialties), grants]
        text = json.dumps(facts, separators=(",", ":"))
        return RecordVersion(hashlib.sha256(text.encode()).hexdigest())

    def superseded_since(self, read_version: RecordVersion) -> bool:
        """Tell whether another act changed her after a coordinator read the version.

        Steps that call it: update_person 5 and anonymise_person 3.

        Args:
            read_version: The version that the coordinator read.

        Returns:
            True when her status, specialties or grants differ from that version.
        """
        return self.version() != read_version

    def get_anonymised(self) -> bool:
        """Tell whether a coordinator anonymised her.

        Steps that call it: update_person 6.
        """
        return self.anonymised

    def apply(
        self, changes: PersonChanges, *, maker: RecordMaker, author: PersonId
    ) -> list[Record]:
        """Carry out a coordinator's changes and make the records that say so.

        Steps that call it: update_person 7.

        The records come in this order: the removals, which end grants that stood before the
        change, then the new grants, then one Person record for the specialty and the status. A
        role that the changes both remove and grant ends the old grant and begins a new one. The
        Person record carries her whole specialty after the change, so a repeat sets the same
        groups (C52 of D-1079).

        Args:
            changes: What the coordinator changes.
            maker: Makes the records with the signing key of this computer and the trusted clock.
            author: The coordinator, who signs every record.

        Returns:
            The records, ready for the outbox.
        """
        now = maker.clock.now()
        records: list[Record] = []
        for role in sorted(changes.roles_to_remove):
            standing = [g for g in self.role_grants if g.role == role and g.removed_at is None]
            records.extend(grant.end(now).record_of(maker, author) for grant in standing)
        for data in sorted(changes.roles_to_grant, key=lambda given: given.role):
            grant = RoleGrant.create(
                data.role,
                now,
                ends_on=None if data.ends_on is None else last_instant_of(data.ends_on),
                escalation_days=data.escalation_days,
                review_batch_days=data.review_batch_days,
                person=self,
            )
            records.append(grant.record_of(maker, author))
            self.role_grants.append(grant)
        reactivated = (
            self.status is PersonStatus.INACTIVE
            and bool(changes.roles_to_grant)
            and changes.status is None
        )
        regrouped = self.specialties_after(changes) != self.specialties
        specialty_named = changes.specialty is not None or regrouped
        if specialty_named or changes.status is not None or reactivated:
            self.revise(changes, reactivate=reactivated)
            # A status change names no specialties. A record that arrives last is handled last,
            # so groups copied from this computer's row would overwrite another coordinator's
            # change that this computer has not received yet (D-1091).
            body = record_bodies.PersonBody(
                person=self.id,
                organisation=self.organisation.id,
                specialties=self.specialties if specialty_named else None,
                status=PersonStatus.ACTIVE if reactivated else changes.status,
            )
            records.append(maker.make(record_bodies.PERSON, body, author=author))
        return records

    def specialties_after(self, changes: PersonChanges) -> frozenset[TaxonomicGroupId]:
        """Give the taxonomic groups she holds once the changes apply.

        The changes may name a specialty, and each granted role may carry groups. The design's
        postconditions are silent on the groups of a grant, which UC-36 V2.1 gives with the
        specialist role, so the groups join her specialties (A68) and no group she holds is
        dropped. A specialty that the changes name wins where both appear, because Q8 of
        update_person says she holds exactly its groups.

        Args:
            changes: What the coordinator changes.

        Returns:
            Her specialties after the change.
        """
        if changes.specialty is not None:
            return frozenset(changes.specialty)
        granted = frozenset[TaxonomicGroupId]().union(
            *(data.specialty for data in changes.roles_to_grant)
        )
        return self.specialties | granted

    def revise(self, changes: PersonChanges, *, reactivate: bool = False) -> "Person":
        """Set the specialties and the status that the changes name.

        Steps that call it: update_person 7.4.

        Args:
            changes: What the coordinator changes; an empty field leaves its attribute alone.
            reactivate: True when a role granted to an inactive person makes her active again
                (Q10).

        Returns:
            This person.
        """
        self.specialties = self.specialties_after(changes)
        if reactivate:
            self.status = PersonStatus.ACTIVE
        elif changes.status is not None:
            self.status = changes.status
        return self

    def anonymise(self, *, maker: RecordMaker, author: PersonId) -> list[Record]:
        """Erase her names and contact, blank her display name, and make the records that say so.

        Steps that call it: anonymise_person 5.

        Her records keep naming her by identifier, so her work stays under the anonymised
        record (UC-36 main-update.1).

        Args:
            maker: Makes the records with the signing key of this computer and the trusted clock.
            author: The coordinator, who signs both records.

        Returns:
            The Person record that marks her anonymised, then the BlankingAct record.

        Raises:
            ValueError: When she is still active, since an anonymised person stays inactive for
                good (UC-36 E7, E13).
        """
        if self.status is not PersonStatus.INACTIVE:
            message = f"the person {self.id} must be set inactive before she is anonymised"
            raise ValueError(message)
        self.blank()
        body = record_bodies.PersonBody(
            person=self.id, organisation=self.organisation.id, anonymised=True
        )
        blanking = BlankingAct.create(self.id)
        return [
            maker.make(record_bodies.PERSON, body, author=author),
            blanking.record_of(maker, author),
        ]

    def blank(self) -> "Person":
        """Mark her anonymised, and drop her full name, her contact and her display name.

        Steps that call it: anonymise_person 5.1.

        One superseding Person record carries the four changes, so they happen together (D-265).

        Returns:
            This person.
        """
        self.anonymised = True
        self.full_name = None
        self.contact = None
        self.display_name = None
        return self

    def destroy(self) -> "PersonRemoval":
        """Give the removal of this person, which a record carries to every computer (D-228).

        Steps that call it: delete_person 7.1.

        Returns:
            The removal.
        """
        return PersonRemoval(self.id, self.organisation.id)

    def take_full_name(self, full_name: str) -> None:
        """Take the full name of her person file, which her records never carry (D-770).

        A computer that holds only her records reads her name from the file that matched her
        account, so the sign-up form fills in what the coordinator recorded (UC-44 main.3).

        Args:
            full_name: The full name that her person file holds.

        Raises:
            ValueError: When the full name is blank (D-811).
        """
        _refuse_blank_full_name(full_name)
        self.full_name = full_name

    def adopt(self, display_name: str, language: InterfaceLanguage) -> "Person":
        """Take the display name she wrote and the language she chose at sign-up.

        Steps that call it: sign_up 7.

        Args:
            display_name: The display name she wrote, also when a coordinator recorded her first
                (D-810).
            language: The language she chose.

        Returns:
            This person.
        """
        self.display_name = display_name
        self.language = language
        return self

    def rename(self, display_name: str) -> "Person":
        """Take another display name, which she writes when another member took hers.

        Steps that call it: change_display_name 4.

        Args:
            display_name: The new display name (UC-44 E13.3).

        Returns:
            This person.

        Raises:
            ValueError: When the display name is blank (UC-44 E6).
        """
        if not display_name.strip():
            message = "a display name may not be blank (UC-44 E6)"
            raise ValueError(message)
        self.display_name = display_name
        return self

    def use_language(self, language: InterfaceLanguage) -> "Person":
        """Take the language she chose for her screens (D-775).

        Steps that call it: change_language 3.

        Args:
            language: Spanish or English.

        Returns:
            This person.
        """
        self.language = language
        return self

    def display_name_record_of(self, maker: RecordMaker) -> Record:
        """Make the Person record that carries only her new display name (UC-44 E13.3).

        The record leaves her other fields empty, so it never undoes a coordinator's change to her
        status or specialties that this computer has not received yet (D-1091).

        Args:
            maker: Makes the record with the key of her computer.

        Returns:
            The record, whose author is the person herself.
        """
        body = record_bodies.PersonBody(
            person=self.id, organisation=self.organisation.id, display_name=self.display_name
        )
        return maker.make(record_bodies.PERSON, body, author=self.id)

    def language_record_of(self, maker: RecordMaker) -> Record:
        """Make the Person record that carries only the language of her screens (D-775).

        The record leaves her other fields empty, for the reason that display_name_record_of gives.

        Args:
            maker: Makes the record with the key of her computer.

        Returns:
            The record, whose author is the person herself.
        """
        body = record_bodies.PersonBody(
            person=self.id, organisation=self.organisation.id, language=self.language
        )
        return maker.make(record_bodies.PERSON, body, author=self.id)

    def get_language(self) -> InterfaceLanguage:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_language 3.
        """
        return self.language

    def summarise_item(self, open_load: int, at: dt.datetime) -> PersonListItem:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_person_by_contact 3, get_person_by_full_name 3,
        list_active_coordinators 3 and get_people_listing 3.

        Args:
            open_load: Her Issued and Being worked assignments, which Annotation's view counts.
            at: The instant at which her roles are read, from the trusted clock (D-371).

        Returns:
            Her line in a list of people. An anonymised person keeps no full name, so her line
            shows an empty one (UC-36 main-update.2).
        """
        return PersonListItem(
            person=self.id,
            full_name=self.full_name or "",
            roles=frozenset(self.roles_in_force(at)),
            status=self.status,
            open_load=open_load,
        )

    def describe(
        self, at: dt.datetime, roles: Iterable[RoleHeld], facts: "PersonFacts"
    ) -> PersonDetail:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_person 3.

        Args:
            at: The instant at which her roles are read, from the trusted clock (D-371).
            roles: Her grants in force at that instant, each with the author and time that its
                record's envelope gives (D-580).
            facts: Her assignments, computers and counts, which the service reads for her.

        Returns:
            Her record as a coordinator opens it. Her full name is empty once she was anonymised
            (UC-36 main-update.2). It is also empty when another computer typed it, until an
            exchange of this computer reads her person file (D-770). Her folders follow the roles
            she holds at the instant (D-354, D-955). An inactive person keeps her roles and holds
            no folder.
        """
        # Setting her inactive withdraws every folder and ends her access, while no record
        # removes her grants (UC-36 main-update.2, D-769). The contract reads rolesInForce()
        # without the status, so the use case decides which folders she holds.
        roles_with_folders = (
            self.roles_in_force(at) if self.status is PersonStatus.ACTIVE else set()
        )
        return PersonDetail(
            person=self.id,
            full_name=self.full_name or "",
            contact=self.contact,
            display_name=self.display_name,
            roles=tuple(roles),
            status=self.status,
            specialty=self.specialties,
            assignments=facts.assignments,
            devices=facts.devices,
            imported=facts.imported,
            started=facts.started,
            accepted=facts.accepted,
            shared_folders=folders_of(roles_with_folders),
        )

    def invite(self, at: dt.datetime, join_code: str | None) -> PersonInvitation:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_person_invitation 3.

        Args:
            at: The instant at which her roles are read, from the trusted clock (D-371).
            join_code: The organisation's join code; None on a network drive (D-812).

        Returns:
            What the coordinator sends her: her roles, her status, the folders her roles hold and
            the join code.
        """
        roles = frozenset(self.roles_in_force(at))
        return PersonInvitation(
            person=self.id,
            full_name=self.full_name or "",
            roles=roles,
            status=self.status,
            shared_folders=folders_of(roles),
            join_code=join_code,
        )

    def roles_in_force(self, at: dt.datetime) -> set[Role]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_sign_up_result 3.

        Args:
            at: The instant, from the trusted clock (D-371).

        Returns:
            The roles of her grants that hold at the instant. The kernel's ``role_grant_at``
            decides each grant, as the people view does, so a specialist's grant ends at its end
            date whatever its stored state (D-278).
        """
        return {
            grant.role
            for grant in self.role_grants
            if role_grant_at(grant.validity, grant.removed_at, at).in_force
        }


# pylint: disable-next=too-many-instance-attributes  # The model's attributes and the record that gave it.
class RoleGrant:
    """One role given to one person for a span of time."""

    role: Role
    validity: Interval[dt.datetime]
    removed_at: dt.datetime | None
    escalation_days: int | None
    review_batch_days: int | None
    state: RoleGrantState
    person: Person
    record: RecordId | None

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
        # The record that gave the grant, which a removal supersedes (D-265); a grant that no
        # record has given yet holds none.
        self.record = None

    @classmethod
    def restore(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One argument for each attribute that a stored grant holds.
        cls,
        record: RecordId,
        role: Role,
        validity: Interval[dt.datetime],
        person: Person,
        *,
        escalation_days: int | None,
        review_batch_days: int | None,
        removed_at: dt.datetime | None,
        state: RoleGrantState,
    ) -> Self:
        """Rebuild a grant from its row, which takes the identifier of the record that gave it.

        Args:
            record: The identifier of the record that gave the grant.
            role: The role.
            validity: The span in which the grant holds.
            person: The person who holds it.
            escalation_days: A specialist's time limit to answer, in days.
            review_batch_days: How many days a review batch of hers lasts.
            removed_at: The instant of the removal, if a coordinator removed the grant.
            state: The state that the row keeps.

        Returns:
            The grant.
        """
        grant = cls(
            role,
            validity,
            person,
            escalation_days=escalation_days,
            review_batch_days=review_batch_days,
        )
        grant.record = record
        grant.removed_at = removed_at
        grant.state = state
        return grant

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
        """Make the RoleGrant record that gives the role to the person, or ends the grant.

        A grant that a coordinator removed gets a record that carries the instant of the removal
        and names the record that gave the grant as the one it supersedes (D-265).

        Args:
            maker: Makes the record with the signing key of this computer and the trusted clock.
            author: The person who made the act; the founder grants herself the first role.

        Returns:
            The record. A grant that no record has given yet remembers it.

        Raises:
            ValueError: When the grant is removed and no record has given it.
        """
        body = record_bodies.RoleGrantBody(
            person=self.person.id,
            role=self.role,
            valid_from=self.validity.start,
            valid_to=self.validity.end,
            escalation_days=self.escalation_days,
            review_batch_days=self.review_batch_days,
            removed_at=self.removed_at,
        )
        if self.removed_at is None:
            record = maker.make(record_bodies.ROLE_GRANT, body, author=author)
            self.record = record.identifier
            return record
        if self.record is None:
            message = "a record can end only a grant that a record gave (D-265)"
            raise ValueError(message)
        return maker.make(
            record_bodies.ROLE_GRANT, body, author=author, superseded_record=self.record
        )

    def end(self, removed_at: dt.datetime) -> "RoleGrant":
        """Record the instant at which a coordinator removed the grant.

        Steps that call it: update_person 7.3.

        Args:
            removed_at: The instant of the removal, from the trusted clock (D-371).

        Returns:
            This grant, withdrawn.
        """
        self.removed_at = removed_at
        self.state = RoleGrantState.WITHDRAWN
        return self

    def describe(self, granted_by: str, granted_at: dt.datetime) -> RoleHeld:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_person 3.1.

        Args:
            granted_by: The display name of the author in the grant record's envelope (D-580).
            granted_at: The time in that envelope.

        Returns:
            The role as a person's record shows it, with the day a specialist's grant ends.
        """
        end = self.validity.end
        return RoleHeld(
            role=self.role,
            granted_by=granted_by,
            granted_at=granted_at,
            ends_on=None if end is None else end.date(),
            escalation_days=self.escalation_days,
            review_batch_days=self.review_batch_days,
        )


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


@dataclass(frozen=True, slots=True)
class Bundle:
    """One week's record files of one folder, packed unchanged into one ZIP (D-596).

    The first coordinator's computer to synchronise each Monday makes the bundle. A new computer
    receives a season as bundles. The class diagram gives the bundle its folder and its hash;
    the week enters through ``create`` too, since the bundle record names the week it packs.

    Attributes:
        week: The week whose files the bundle packs.
        folder: The folder whose files the bundle packs.
        hash: The SHA-256 of the bundle's bytes.
    """

    week: Week
    folder: SharedFolder
    hash: BundleHash

    @classmethod
    def create(
        cls,
        week: Week,
        folder: SharedFolder,
        hash: BundleHash,  # noqa: A002  # pylint: disable=redefined-builtin  # The class diagram fixes this method's parameters.
    ) -> Self:
        """Create the bundle of one week and one folder with its hash.

        Steps that call it: pack_bundles 4.

        Args:
            week: The week whose files the bundle packs.
            folder: The folder whose files the bundle packs.
            hash: The SHA-256 of the bundle's bytes.

        Returns:
            The bundle.
        """
        return cls(week=week, folder=folder, hash=hash)


@dataclass(frozen=True, slots=True)
class CardUpload:
    """The record that every medium this computer imported of a card lies in the cloud store.

    The computer that imported the card writes it once the last such medium, photo or video,
    reached the store with its fingerprint, and its next record file carries it (UC-10 V3.2,
    D-584). A later import that adds media to the card gives it a record of its own. A
    coordinator's computer looks for a missing or altered medium of the card only after the
    record (UC-10 E20.1).

    Attributes:
        card: The card.
    """

    card: CardId

    def record_of(self, maker: RecordMaker, author: PersonId) -> Record:
        """Make the CardUpload record, whose envelope names its author and time (D-580).

        Args:
            maker: Makes the record with this computer's key and the trusted clock.
            author: The person whose import the upload sent.

        Returns:
            The record.
        """
        body = record_bodies.CardUploadBody(card=self.card)
        return maker.make(record_bodies.CARD_UPLOAD, body, author=author)


# The folders that hold a person file: her names in the shared folder and her contact in the
# coordinators' folder (D-770). The third folder holds no person file (D-955).
PERSON_FILE_FOLDERS: Final = (FolderKind.SHARED_FOLDER, FolderKind.COORDINATORS_FOLDER)


@dataclass(frozen=True, slots=True, order=True)
class PersonFile:
    """The file that holds what PACHA knows of a person.

    The shared folder holds her names, and the coordinators' folder holds her contact.

    Attributes:
        person: The person whose file it is.
        folder: The folder that holds the file. The class diagram gives only the person, and
            the folder tells her two files apart (D-770).
    """

    person: PersonId
    folder: FolderKind

    def destroy(self) -> "PersonFileErasure":
        """Give the erasure of this file, which a signed record carries to every computer (D-884).

        Steps that call it: anonymise_person 6 and delete_person 8.

        Returns:
            The erasure. The file itself goes only once the record has passed the arrival check
            (D-370).
        """
        return PersonFileErasure(self.person, self.folder)


@dataclass(frozen=True, slots=True)
class BlankingAct:
    """The act that blanks the text of a person's display-name records (D-770).

    The act keeps the fingerprints of those records, so the record series still passes its check
    after the person is anonymised (strike S9).

    Attributes:
        person: The person whose display-name records lose their text.
    """

    person: PersonId

    @classmethod
    def create(cls, person: PersonId) -> Self:
        """Create the act for one person.

        Steps that call it: anonymise_person 5.2 and delete_person 7.2.

        Args:
            person: The person deleted or anonymised.

        Returns:
            The act.
        """
        return cls(person)

    def record_of(self, maker: RecordMaker, author: PersonId) -> Record:
        """Make the BlankingAct record, which blanks her display names on every computer (D-770).

        Args:
            maker: Makes the record with this computer's key and the trusted clock.
            author: The coordinator who deleted or anonymised the person.

        Returns:
            The record.
        """
        body = record_bodies.BlankingActBody(person=self.person)
        return maker.make(record_bodies.BLANKING_ACT, body, author=author)


@dataclass(frozen=True, slots=True)
class PersonFacts:
    """What a person's record shows beyond her own object, which the service reads for her.

    A person rebuilt from the module's rows holds no port, so the service asks the views of
    other modules (D-1038) and its own rows, and hands the answers to ``Person.describe``.

    Attributes:
        assignments: Her Issued and Being worked assignments, from Annotation's view.
        devices: Her computers, each with its last synchronisation and its revocation.
        imported: The media and the Epicollect entries she imported (A27, A193).
        started: The training runs and inference runs she started (A26, A141).
        accepted: The models she accepted (A250).
    """

    assignments: tuple[AssignmentSummary, ...]
    devices: tuple[ConnectedDevice, ...]
    imported: int
    started: int
    accepted: int


@dataclass(frozen=True, slots=True)
class KeyRevocation:
    """A revocation of a computer's key, as a person's list of devices shows it (UC-36 V4.2).

    Attributes:
        revoked_by: The display name of the author in the revocation record's envelope (D-580).
        revoked_at: The record's arrival at the cloud store, from which the revocation counts
            (D-603); None while the record waits on the computer that made it.
    """

    revoked_by: str
    revoked_at: dt.datetime | None


class ComputerKey:
    """The signing key of one of a person's computers, one per organisation.

    The operating system's secure store keeps the key. A coordinator revokes it when the computer is
    lost.
    """

    person: PersonId
    computer: ComputerId
    computer_key: ComputerKeyId
    revoked: bool

    def __init__(
        self,
        person: PersonId,
        computer: ComputerId,
        private: Ed25519PrivateKey | None,
        *,
        public_key: bytes | None = None,
        fingerprint: ComputerKeyId | None = None,
    ) -> None:
        """Make a key from its private part, from its public part, or from its fingerprint alone.

        Args:
            person: The person whose computer holds the key.
            computer: The computer that holds it.
            private: The key's private part, which the class diagram's attributes leave out and
                the entity keeps until the secure store has it (D-885); None for a key that only
                another computer holds.
            public_key: The 32 bytes of the public part of a key given without its private part.
            fingerprint: The fingerprint of a key given without either part, as the module's rows
                keep it.

        Raises:
            ValueError: When not exactly one of the private part, the public part and the
                fingerprint is given.
        """
        self._private = private
        self._public_key: bytes | None = None
        if fingerprint is None:
            public = _public_part(private, public_key)
            self._public_key = public
            self.computer_key = computer_key_of(public)
        elif private is None and public_key is None:
            self.computer_key = fingerprint
        else:
            message = "a key known by its fingerprint takes neither of its two parts"
            raise ValueError(message)
        self.person = person
        self.computer = computer
        self.revoked = False

    @classmethod
    def registered(cls, person: PersonId, computer: ComputerId, public_key: bytes) -> Self:
        """Restore another computer's key from its registration, which carries no private part.

        Args:
            person: The person whose computer holds the key.
            computer: The computer that holds it.
            public_key: The 32 bytes of the key's public part.

        Returns:
            The key, whose ``private`` raises, since only its own computer holds that part.
        """
        return cls(person, computer, None, public_key=public_key)

    @classmethod
    def stored(
        cls, person: PersonId, computer: ComputerId, computer_key: ComputerKeyId, *, revoked: bool
    ) -> Self:
        """Restore a key from its row of the module's file, which keeps its fingerprint only.

        A revocation names the key by its fingerprint alone, so revoking a key needs nothing more
        from its row.

        Args:
            person: The person whose computer holds the key.
            computer: The computer that holds it.
            computer_key: The key's fingerprint.
            revoked: Whether a revocation of the key arrived here and counts.

        Returns:
            The key, whose ``private`` and ``public_key`` raise.
        """
        key = cls(person, computer, None, fingerprint=computer_key)
        key.revoked = revoked
        return key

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

    @property
    def public_key(self) -> bytes:
        """The 32 bytes of the key's public part, which a registration carries (D-954).

        Raises:
            ValueError: When this object was made from its fingerprint alone.
        """
        if self._public_key is None:
            message = f"key {self.computer_key} was read from its row, which keeps no public part"
            raise ValueError(message)
        return self._public_key

    def revoke(self) -> "ComputerKeyRevocation":
        """Make the revocation of this key, after which no file that the key signs counts.

        The method changes nothing here: the key is a record class, so the revocation is a
        record (D-265). The revocation counts from its arrival at the cloud store, never from its
        making, so each computer marks the key revoked once the record arrives (D-603).

        Steps that call it: revoke_computer_key 3 and disconnect_computer 3.

        Returns:
            The revocation, whose record the author's own key signs.
        """
        return ComputerKeyRevocation(self.computer_key)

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

    def record_of(
        self, maker: RecordMaker, act: record_bodies.AddedComputerAct | None = None
    ) -> Record:
        """Make the ComputerKeyRegistration record that registers this key under her person.

        The key signs the record itself, since it is the first act of a new computer, and the
        first coordinator's computer that receives it countersigns it (D-954, D-361).

        Args:
            maker: Makes the record with this key and the trusted clock.
            act: The command that adds this computer to a person who has a key, which the shell
                reads to tell the coordinators; None for her first key (UC-10 E12.3).

        Returns:
            The record, whose author is the person who holds the key.
        """
        body = record_bodies.ComputerKeyRegistrationBody(
            person=self.person,
            computer=self.computer,
            computer_key=self.computer_key,
            public_key=self.public_key.hex(),
            act=act,
        )
        return maker.make(record_bodies.COMPUTER_KEY_REGISTRATION, body, author=self.person)

    def countersign(self, signer: ComputerKeyId) -> "Countersignature":
        """Make the countersignature of a coordinator's key, which vouches for this key (D-954).

        Steps that call it: countersign_key_registration 3.

        Args:
            signer: The coordinator's key on this computer, whose record file signs the act.

        Returns:
            The countersignature, which needs no signature of its own.
        """
        return Countersignature.create(self.computer_key, signer)

    def reject(self, signer: ComputerKeyId, reason: str) -> "RegistrationRejection":
        """Make the refusal of a coordinator's key to countersign this key (UC-10 E15).

        Steps that call it: reject_key_registration 3.

        Args:
            signer: The coordinator's key on this computer.
            reason: Why the registration failed its check.

        Returns:
            The rejection.
        """
        return RegistrationRejection.create(self.computer_key, signer, reason)

    def describe(
        self,
        this_computer: ComputerKeyId | None,
        last_synchronised: dt.datetime | None,
        revocation: KeyRevocation | None,
    ) -> ConnectedDevice:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_connected_device 3 and list_connected_devices 3.

        Args:
            this_computer: The key of the computer that asks, which the screen marks in use;
                None when the asking computer holds none of the person's keys.
            last_synchronised: The arrival of the latest record file that the key signed; None
                before its first file arrived.
            revocation: The revocation of the key that this computer holds, arrived or still
                waiting here; None while it holds none.

        Returns:
            The computer as the person's list of devices shows it. The key shows revoked as soon
            as this computer holds its revocation, as UC-36 V4.2 asks.
        """
        # A computer whose first file has not arrived yet shows the instant its key was made.
        # Its identifier holds that instant, since each new key takes a new identifier made by
        # the trusted clock (D-361, D-371), and the result names a time for every computer.
        synchronised = (
            last_synchronised if last_synchronised is not None else _instant_of(self.computer)
        )
        return ConnectedDevice(
            computer=self.computer,
            # No record and no class of the design keeps a name that the person gives her
            # computer, so the window words each computer from its other fields.
            name="",
            in_use=this_computer is not None and self.computer_key == this_computer,
            last_synchronised=synchronised,
            revoked=self.revoked or revocation is not None,
            revoked_by=None if revocation is None else revocation.revoked_by,
            revoked_at=None if revocation is None else revocation.revoked_at,
        )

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

    def __init__(
        self,
        person: PersonId,
        private: Ed25519PrivateKey | None,
        *,
        public_key: bytes | None = None,
    ) -> None:
        """Make a spare key from its private part, which only the recovery code keeps.

        Args:
            person: The coordinator whose spare key it is.
            private: The key's private part. The object keeps it until the founder has read the
                recovery code once, and PACHA keeps no copy on the computer (D-1004). None for a
                spare key that a record names.
            public_key: The 32 bytes of the public part of a spare key given without its code.

        Raises:
            ValueError: When both parts or neither part is given.
        """
        self._private = private
        self.person = person
        self.public_key = _public_part(private, public_key)
        self.fingerprint = computer_key_of(self.public_key)

    @classmethod
    def registered(cls, person: PersonId, public_key: bytes) -> Self:
        """Restore a coordinator's spare key from the record that names it, without its code.

        Args:
            person: The coordinator whose spare key it is.
            public_key: The 32 bytes of the spare key's public part.

        Returns:
            The spare key, which can check a recovery code but cannot sign.
        """
        return cls(person, None, public_key=public_key)

    @classmethod
    def unlocked(cls, person: PersonId, recovery_code: str) -> Self:
        """Restore a coordinator's spare key, with its private part, from the code she types.

        Args:
            person: The coordinator whose spare key it is.
            recovery_code: The code, as ``private_key_of_recovery_code`` reads it.

        Returns:
            The spare key, which can sign.

        Raises:
            ValueError: When the code is no base32 text of a 32-byte seed.
        """
        return cls(person, private_key_of_recovery_code(recovery_code))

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
        """Tell whether a typed recovery code is this spare key's private part (D-1004).

        Steps that call it: enter_recovery_code 3.

        Args:
            recovery_code: The code as she typed it, in any letter case, with or without hyphens
                and spaces.

        Returns:
            Whether the code's key has this spare key's public part; False for a text that is no
            recovery code at all.
        """
        try:
            typed = private_key_of_recovery_code(recovery_code)
        except ValueError:
            return False
        return hmac.compare_digest(_public_bytes(typed), self.public_key)

    def countersign(self, new_key: ComputerKeyId) -> "Countersignature":
        """Make the spare key's countersignature of a coordinator's new key (D-1004).

        Steps that call it: enter_recovery_code 5.

        The new key's computer is not trusted yet, so its record file proves nothing. The spare
        key therefore signs the new key's fingerprint itself, and every computer checks that
        signature against the spare key that the founding record carries.

        Args:
            new_key: The coordinator's new key, by its full fingerprint.

        Returns:
            The countersignature, with the spare key's signature.

        Raises:
            ValueError: When this object was made without the private part.
        """
        if self._private is None:
            message = f"spare key {self.fingerprint} holds no private part"
            raise ValueError(message)
        signature = self._private.sign(countersigned_text(new_key))
        return Countersignature.create(new_key, self.fingerprint, signature)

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
    spare_signature: bytes | None

    def __init__(
        self, key: ComputerKeyId, signed_by: ComputerKeyId, spare_signature: bytes | None
    ) -> None:
        """Keep the countersigned key, the key that signs and a spare key's signature.

        Args:
            key: The new key, by its full fingerprint.
            signed_by: The coordinator's key or spare key that countersigns.
            spare_signature: The spare key's signature of the new key, which the class diagram
                leaves out; None when a coordinator's computer signs through its record file.
        """
        self.key = key
        self.signed_by = signed_by
        self.spare_signature = spare_signature

    @classmethod
    def create(
        cls,
        key: ComputerKeyId,
        signed_by: ComputerKeyId,
        spare_signature: bytes | None = None,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: countersign_key_registration 3.1 and enter_recovery_code 5.1.

        Args:
            key: The new key, by its full fingerprint.
            signed_by: The coordinator's key or spare key that countersigns.
            spare_signature: The spare key's signature, or None for a coordinator's computer.

        Returns:
            The countersignature.
        """
        return cls(key, signed_by, spare_signature)

    def record_of(self, maker: RecordMaker, registered: ComputerKey, author: PersonId) -> Record:
        """Make the Countersignature record, which carries the new key's public part (D-954).

        Args:
            maker: Makes the record with this computer's key and the trusted clock.
            registered: The key that the countersignature vouches for.
            author: The coordinator who countersigns.

        Returns:
            The record.
        """
        body = record_bodies.CountersignatureBody(
            person=registered.person,
            computer_key=self.key,
            public_key=registered.public_key.hex(),
            signed_by=self.signed_by,
            spare_signature=None if self.spare_signature is None else self.spare_signature.hex(),
        )
        return maker.make(record_bodies.COUNTERSIGNATURE, body, author=author)


class RegistrationRejection:
    """The answer of a coordinator's computer that rejects a key registration, with its reason.

    Every computer then applies nothing from the files that the rejected key signs (UC-10 E15,
    D-954).
    """

    key: ComputerKeyId
    signed_by: ComputerKeyId
    reason: str

    def __init__(self, key: ComputerKeyId, signed_by: ComputerKeyId, reason: str) -> None:
        """Keep the refused key, the coordinator's key that refuses it and why.

        Args:
            key: The refused key, by its full fingerprint.
            signed_by: The coordinator's key on the computer that refuses.
            reason: Why the registration failed its check.
        """
        self.key = key
        self.signed_by = signed_by
        self.reason = reason

    @classmethod
    def create(cls, key: ComputerKeyId, signed_by: ComputerKeyId, reason: str) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: reject_key_registration 3.1.

        Args:
            key: The refused key.
            signed_by: The coordinator's key that refuses it.
            reason: Why the registration failed its check.

        Returns:
            The rejection.
        """
        return cls(key, signed_by, reason)

    def record_of(self, maker: RecordMaker, registered: ComputerKey, author: PersonId) -> Record:
        """Make the RegistrationRejection record, which every computer reads (UC-10 E15).

        Args:
            maker: Makes the record with this computer's key and the trusted clock.
            registered: The refused key.
            author: The coordinator who refuses it.

        Returns:
            The record.
        """
        body = record_bodies.RegistrationRejectionBody(
            person=registered.person,
            computer_key=self.key,
            signed_by=self.signed_by,
            reason=self.reason,
        )
        return maker.make(record_bodies.REGISTRATION_REJECTION, body, author=author)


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


_JOIN_CODE_PREFIX: Final = "pacha-join-1."
"""The start of a join code, which names the form of what follows, so a later form may differ."""


class JoinCodeContent(FrozenModel):
    """What a join code carries: the organisation's client and its founding record's fingerprint.

    Attributes:
        client_id: The client's identifier at the storage provider.
        secret: The client's secret, which no record file carries (D-772); None for a client
            that has none.
        founding_fingerprint: The fingerprint of the founding record, so that a member's PACHA
            opens only the folder whose founding record matches (D-772, D-1092).
    """

    client_id: Annotated[ClientId, Field(min_length=1)]
    secret: str | None
    founding_fingerprint: FingerprintText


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

    def text(self, content: JoinCodeContent) -> str:
        """Write the code that a coordinator sends: one line of letters, digits, «-», «_» and «.».

        The text is a prefix and the content's JSON in URL-safe base64, so a chat or an e-mail
        carries it without breaking it. A person pastes it at sign-up, and ``read_join_code``
        gives the content back (UC-44 main.1, D-772).

        Args:
            content: The client and the fingerprint of the founding record.

        Returns:
            The code.
        """
        payload = content.model_dump_json().encode()
        return _JOIN_CODE_PREFIX + base64.urlsafe_b64encode(payload).decode().rstrip("=")


def read_join_code(text: str) -> JoinCodeContent:
    """Read the client and the founding record's fingerprint out of a join code.

    Args:
        text: The code as a person pastes it, with or without spaces around it.

    Returns:
        What the code carries.

    Raises:
        ValueError: When the text is no join code of this form, or its content breaks a rule.
            Pydantic's ValidationError is a ValueError.
    """
    code = text.strip()
    if not code.startswith(_JOIN_CODE_PREFIX):
        message = "a join code starts with its form's name"
        raise ValueError(message)
    encoded = code.removeprefix(_JOIN_CODE_PREFIX)
    try:
        payload = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
    except ValueError as error:
        message = "a join code's content is URL-safe base64"
        raise ValueError(message) from error
    return JoinCodeContent.model_validate_json(payload)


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


@dataclass(frozen=True, slots=True)
class LateAct:
    """An act that does not count and that a coordinator may count (CE-7).

    The act carries no value of an answer and no text of a message, since the coordinator decides
    on the work and never on what it says (UC-09 V3).

    Attributes:
        record: The act's record.
        author: Its author.
        record_type: The type of the record, such as «Answer».
        arrived_at: The instant at which it arrived (D-371).
        sequence: The sequence that an answer or a message is about; None for any other act.
        field: The observation field that an answer or a message is about; None for any other act.
    """

    record: RecordId
    author: PersonId
    record_type: str
    arrived_at: dt.datetime
    sequence: SequenceId | None = None
    field: ObservationFieldId | None = None


@dataclass(frozen=True, slots=True)
class LateActGroup:
    """A group of the acts that arrived too late to count, by batch, person and reason.

    A coordinator counts or leaves each group in one act (UC-51; strike S13, D-370). The class
    diagram gives the group no attributes, so these hold what her home and the list of late acts
    show of it (D-1114).

    Attributes:
        author: The person who made the acts.
        batch: The code of the batch, or None for acts outside any batch, such as a message.
        reason: Why they do not count.
        left: Whether a coordinator already decided that they stay out of the work.
        acts: The acts, in arrival order; a group holds at least one.
    """

    author: PersonId
    batch: BatchCode | None
    reason: NotCountedReason
    left: bool
    acts: tuple[LateAct, ...]

    @property
    def since(self) -> dt.datetime:
        """The instant at which the first of the acts arrived."""
        return self.acts[0].arrived_at


class ExchangeLog:
    """The rows of the exchanges this computer made (D-1057).

    The rows sit in the file of Synchronisation and membership, which only that module writes. The
    methods Synchronisation.last_exchange and last_success return them (Object-Oriented Analysis and
    Design for Information Systems, §13.6).
    """


@dataclass(frozen=True, slots=True)
class PersonRemoval:
    """The record of the deletion of a person, which delete_person writes (D-228).

    Attributes:
        person: The person deleted.
        organisation: The organisation she belonged to.
    """

    person: PersonId
    organisation: OrganisationId

    def record_of(self, maker: RecordMaker, author: PersonId) -> Record:
        """Make the PersonRemoval record, which drops her row on every computer (D-228).

        The record series keeps the removal itself, so no record of hers is erased.

        Args:
            maker: Makes the record with this computer's key and the trusted clock.
            author: The coordinator who deleted the person.

        Returns:
            The record.
        """
        body = record_bodies.PersonRemovalBody(person=self.person, organisation=self.organisation)
        return maker.make(record_bodies.PERSON_REMOVAL, body, author=author)


@dataclass(frozen=True, slots=True)
class PersonFileErasure:
    """The signed record that a person file is erased (D-884).

    Each change of a person file writes a signed record of the file's current number or of its
    erasure, and anonymise_person and delete_person write the erasure.

    Attributes:
        person: The person whose file it is.
        folder: The folder that holds the file.
    """

    person: PersonId
    folder: FolderKind

    def record_of(self, maker: RecordMaker, author: PersonId) -> Record:
        """Make the PersonFileErasure record, which tells every computer to erase its copy (D-884).

        Args:
            maker: Makes the record with this computer's key and the trusted clock.
            author: The coordinator who deleted or anonymised the person.

        Returns:
            The record.
        """
        body = record_bodies.PersonFileErasureBody(person=self.person, folder=self.folder)
        return maker.make(record_bodies.PERSON_FILE_ERASURE, body, author=author)


# The fields of a Person record that her sign-up and her own changes fill. Her status, her
# specialties and the mark of her anonymisation come only from a coordinator's act, so a record
# that fills any other field lies beyond her sign-up (UC-36 E2).
_SIGN_UP_FIELDS: Final = frozenset({"person", "organisation", "display_name", "language"})


def points_beyond_sign_up(
    record: Record, person: PersonId, keys: AbstractSet[ComputerKeyId] = frozenset()
) -> bool:
    """Tell whether a record that a person signed stops a coordinator from deleting her.

    Her sign-up and her computers' keys leave her deletable, and anything else she signed points
    at her, such as an answer, an import or a role she granted (UC-36 E2). Her sign-up includes
    the Person records about herself that carry only her display name or her language. She writes
    them at sign-up, after a clash of display names (UC-44 E13) or when she changes her language
    (UC-36 V8). A coordinator who sets her own specialty writes a record beyond her sign-up. A
    revocation of one of her own keys belongs to her keys; one of another person's key does not.

    Args:
        record: A record whose author is the person.
        person: The person to delete.
        keys: Every key of hers, revoked ones included; none by default.

    Returns:
        True when the record keeps her from being deleted.
    """
    if record.type == record_bodies.COMPUTER_KEY_REGISTRATION:
        return False
    if record.type == record_bodies.COMPUTER_KEY_REVOCATION:
        return record.body.get("computer_key") not in keys
    if record.type != record_bodies.PERSON or record.body.get("person") != str(person):
        return True
    filled = {field for field, value in record.body.items() if value is not None}
    return not filled <= _SIGN_UP_FIELDS


@dataclass(frozen=True, slots=True)
class ComputerKeyRevocation:
    """The record that revokes the key of a computer (D-361, D-600).

    Both revoke_computer_key and disconnect_computer write the record, since disconnecting a
    computer revokes its key as a coordinator's revocation does.

    Attributes:
        computer_key: The key revoked. The class diagram gives the class no attribute, and every
            computer's arrival check needs the key, so the record names it (D-370).
    """

    computer_key: ComputerKeyId

    def record_of(self, maker: RecordMaker, author: PersonId) -> Record:
        """Make the ComputerKeyRevocation record, whose envelope names its author and time (D-580).

        Args:
            maker: Makes the record with the author's key on this computer and the trusted clock.
            author: The coordinator who revokes the key, or the person who disconnects her own
                computer.

        Returns:
            The record.
        """
        body = record_bodies.ComputerKeyRevocationBody(computer_key=self.computer_key)
        return maker.make(record_bodies.COMPUTER_KEY_REVOCATION, body, author=author)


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


def _no_people() -> frozenset[PersonId]:
    """List no person, for a login that checks only its storage account (UC-46 E13)."""
    return frozenset()


def _names_nobody(_account: StorageAccountId | None) -> PersonId | None:
    """Name no person, for a login that checks only its storage account (UC-46 E13)."""
    return None


class LocalLogin:
    """The login of this computer, in one instance.

    Before a person signs up or registers a computer key, PACHA asks whether another person or
    storage account already uses PACHA under this login (Object-Oriented Analysis and Design for
    Information Systems, §13.3.4). The same two readings name the person who uses PACHA under the
    login, whom the window acts for. The login belongs to the operating system, outside the model,
    so the instance reads what this computer holds through two functions that the service gives it.
    """

    def __init__(
        self,
        holders: Callable[[], frozenset[PersonId]],
        named_by: Callable[[StorageAccountId | None], PersonId | None],
        *,
        account: StorageAccountId | None,
    ) -> None:
        """Make the login over what this computer and this login hold.

        Both functions are required, so a caller that skips the person check says so with
        ``of_account`` and never drops it by leaving an argument out (UC-44 E7).

        Args:
            holders: Gives the people whose signing key this computer holds, which its secure
                store keeps (D-885).
            named_by: Gives the person that a storage account names in this organisation, or None
                where the account names nobody.
            account: The storage account that PACHA already uses under this login, which the
                operating system's secure store keeps for each login apart (D-885); None before
                the first.
        """
        self._holders = holders
        self._named_by = named_by
        self._account = account

    @classmethod
    def of_account(cls, account: StorageAccountId | None) -> Self:
        """Make a login that checks only its storage account, with no person check.

        ``get_storage_account`` uses it, since the founder signs in before the organisation
        exists. The account then names nobody, so a person check would count the key of the
        founder herself as another person's, and her second sign-in would be refused (UC-46
        E13). Steps that need the person check build the login with its two functions.

        Args:
            account: The storage account that PACHA already uses under this login, or None before
                the first.

        Returns:
            A login that counts no key of this computer and no person behind an account.
        """
        return cls(_no_people, _names_nobody, account=account)

    def holds_another(self, storage_account: StorageAccountId | None) -> bool:
        """Tell whether another person or another storage account already uses this login.

        Steps that call it: sign_up 4, register_computer_key 3 and get_storage_account 2.

        Another person is someone other than the person the account names. A computer that holds a
        key of the person the account names, or of nobody, leaves the login free: the first
        sign-up finds no key, and a person who signs in again on her own computer finds her own.
        Another account is one that differs from the account of the login. A person reaches all
        her organisations through the one account of her login, so the same account again is no
        other (UC-46 E13, UC-44 E7).

        Args:
            storage_account: The account that signs in now, or None on a storage with no
                accounts.

        Returns:
            True when this computer holds a key of a person other than the account's, or when the
            login holds an account and the given one differs from it.
        """
        named = self._named_by(storage_account)
        another_person = bool(self._holders() - ({named} if named is not None else frozenset()))
        another_account = (
            self._account is not None
            and storage_account is not None
            and self._account != storage_account
        )
        return another_person or another_account

    def signed_in_person(self) -> PersonId | None:
        """Name the person who uses PACHA under this login, for the window to act for.

        Steps that call it: get_signed_in_person 3.

        She holds a signing key on this computer, in the secure store of this login (D-885). Where
        the login's storage account names a person, the key must be hers, since UC-44 E7 lets no
        other person's key into the login. The account names nobody on a network drive, which has
        no accounts, nor for a member who signed up, whose contact only a coordinator's computer
        keeps (D-770); then the one person whose key the login holds is the person.

        Returns:
            The person, or None in three cases: before a founding or a sign-up, while the account
            names someone who holds no key here, and when the account names nobody and the login
            holds keys of several people.
        """
        held = self._holders()
        named = self._named_by(self._account)
        if named is not None:
            return named if named in held else None
        return next(iter(held)) if len(held) == 1 else None


@dataclass(frozen=True, slots=True)
class RoleMatrix:
    """Which use cases each role may start, and which part of a use case it may do (D-606).

    Every act outside a role is refused at one enforcement point, and the matrix grants no path that
    the model does not intend. The result of list_role_permissions names the matrix (D-190 and
    QA-5). Each row names the sets of roles that an operation asks of the person who acts: she must
    hold one role of every set, so a row of one set lists the roles that may act alone.

    Attributes:
        rows: The sets of roles of each operation that asks for a role, by the catalog's name.
    """

    rows: Mapping[str, tuple[frozenset[Role], ...]]

    def admits(self, operation: str, held: AbstractSet[Role]) -> bool:
        """Tell whether a person who holds some roles in force may make an act.

        Args:
            operation: The catalog's name of the act.
            held: The roles that the person holds in force.

        Returns:
            True when the operation has no row, or when the person holds one role of every set
            of its row.
        """
        return all(held & needed for needed in self.rows.get(operation, ()))
