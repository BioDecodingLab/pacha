"""The records of founding, of membership and keys, and of a card whose media reached the store.

Every act is a signed record with the same envelope (D-265, D-580). The envelope's body differs by
type, so this module gives each type of Synchronisation and membership that its commands write a
frozen Pydantic model, which writes the body and reads it back. The three kinds of reader share
the models: the handlers of this module's subscriber, the arrival check of the other computers
and the subscribers of other modules, which read a body through the kernel's ``Record`` and
never import this file (C14 of D-1066).

Each body names a person by identifier. The Person record also carries her display name, and
her full name and contact stay out of every record file (D-770, D-933).
"""

import datetime as dt
import json
import uuid
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated, Final, Literal

from pydantic import AfterValidator, Field

from pacha.shared_kernel.enumerations import (
    ClientAudience,
    FolderKind,
    InterfaceLanguage,
    LateActsChoice,
    PersonStatus,
    Role,
)
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import (
    CardId,
    ClientId,
    ComputerId,
    ComputerKeyId,
    MediaId,
    OrganisationId,
    PersonId,
    RecordId,
    StorageAccountId,
    TaxonomicGroupId,
)
from pacha.shared_kernel.records import SHA256_HEX, Record, make_record, new_record_id
from pacha.shared_kernel.services import TrustedClock

# The types that founding writes, as the contracts of found_organisation and
# replace_storage_client list them.
ORGANISATION: Final = "Organisation"
PERSON: Final = "Person"
ROLE_GRANT: Final = "RoleGrant"
FOUNDING_RECORD: Final = "FoundingRecord"
CLIENT_RECORD: Final = "ClientRecord"
COMPUTER_KEY_REGISTRATION: Final = "ComputerKeyRegistration"
# The types that a coordinator's computer writes in answer to a key registration, and the type
# that a spare key writes through the recovery code (UC-10 V6, E15, E30).
COUNTERSIGNATURE: Final = "Countersignature"
REGISTRATION_REJECTION: Final = "RegistrationRejection"
# The types that delete_person and anonymise_person write, as their contracts list them.
PERSON_REMOVAL: Final = "PersonRemoval"
BLANKING_ACT: Final = "BlankingAct"
MESSAGE: Final = "Message"
MESSAGE_ERASURE: Final = "MessageErasure"
STATION: Final = "Station"
RECORD_BLANKING: Final = "RecordBlanking"
"""The act that takes the body of the records it names, on every computer (D-953, D-998)."""
PERSON_FILE_ERASURE: Final = "PersonFileErasure"
# The type of the record that carries the stamps of a file that went up stamp pending. Its body
# names the file by its fingerprint and lists the stamps as the last line writes them (D-597).
FILE_STAMPS: Final = "FileStamps"
# The type of the record by which a coordinator's computer witnesses a file that went up stamp
# pending while no notary answered. Its body names the file by its fingerprint and gives the
# time that computer received it (D-908, D-602).
WITNESS_RECORD: Final = "WitnessRecord"
# The type of the record that revokes a computer's key, which revoke_computer_key and
# disconnect_computer write (D-361, D-600).
COMPUTER_KEY_REVOCATION: Final = "ComputerKeyRevocation"
# The type of the record by which the computer that imported a card states that every medium it
# imported of the card lies in the cloud store with its fingerprint (UC-10 V3.2, D-584). The
# exchange's upload writes it, so the contract of synchronise lists it.
CARD_UPLOAD: Final = "CardUpload"
# The type of the record that pack_bundles writes: one week's bundle of one folder, with its hash
# and the fingerprint of every file inside (D-596). The record holds no record's content, so it
# goes to the shared folder, where every new computer reads it.
BUNDLE: Final = "Bundle"
# The type of the record that names a medium or a bundle which failed its check three times, so
# every coordinator hears of a failure that only the sending computer sees (UC-10 E29, D-971).
UPLOAD_FAILURE: Final = "UploadFailure"
# The type of the record that a coordinator's computer signs on a day when it has nothing else to
# send, so every member can tell that such a computer still synchronises (UC-10 E28, D-908).
COORDINATOR_DAY: Final = "CoordinatorDay"
# The type of the record that decide_late_acts writes: a coordinator's decision to count a group of
# late acts or to leave it out (CE-7, D-370).
LATE_ACTS_DECISION: Final = "LateActsDecision"
# The type of the record that remove_misplaced_copy writes (UC-10 E22, D-970). The record names a
# copy of a record file that a coordinator's computer removed from a folder where the copy must not
# stay.
MISPLACED_COPY_REMOVAL: Final = "MisplacedCopyRemoval"
# The type of the record by which a coordinator's computer tells every other coordinator what its
# access check removed and turned off (UC-10 E10.2, D-877). The design draws no message for the
# check, so the module names the type, as it names its other types.
FOLDER_ACCESS_REMOVAL: Final = "FolderAccessRemoval"
# The type of the record that write_confidentiality_commitment writes: the text that each member
# accepts at sign-up (UC-46 main.4, D-959). The record goes to the shared folder, because a person
# who signs up reads that folder before she has a role.
CONFIDENTIALITY_COMMITMENT: Final = "ConfidentialityCommitment"
# The types that this module writes into the coordinators' folder. A removed copy names a file of
# the coordinators' folder or of the third folder, a removed access names who could open such a
# folder, and only coordinators hear of either (D-354, D-877, D-970).
COORDINATOR_RECORD_TYPES: Final = frozenset({MISPLACED_COPY_REMOVAL, FOLDER_ACCESS_REMOVAL})
# Version 1 of every type. A change of a body raises its version, and the module keeps one
# adapter for each old version of each type it owns (D-1093).
VERSION: Final = 1

# The 32 raw bytes of an Ed25519 public key, written as 64 lower-case hexadecimal characters,
# so that another computer can check a signature with the key that the record carries (D-954).
type PublicKeyHex = Annotated[str, Field(pattern=SHA256_HEX)]
type KeyFingerprint = Annotated[ComputerKeyId, Field(pattern=SHA256_HEX)]
# The 64 bytes of an Ed25519 signature, written as 128 lower-case hexadecimal characters.
type SignatureHex = Annotated[str, Field(pattern=r"^[0-9a-f]{128}$")]
# The two commands that add a computer to a person who already has a key. The shell tells the
# coordinators about a new computer only for these (UC-44 V4.1, UC-10 E12.3).
type AddedComputerAct = Literal["register_computer_key", "make_computer_key"]


class OrganisationBody(FrozenModel):
    """The body of an Organisation record: the organisation and the name its founder wrote."""

    organisation: OrganisationId
    name: Annotated[str, Field(min_length=1)]


class PersonBody(FrozenModel):
    """The body of a Person record: what the act gives or changes about one person.

    The record carries the display name, so that the record series decides which of two equal
    display names counts: the one that comes first, and the author of the later one is asked for
    another (D-933). The full name and the contact stay in the person's files (D-770).

    A field left empty says that the record leaves that attribute as it is, so a coordinator who
    changes a person's status never restores a display name that she wrote after the coordinator
    read her. An empty set of specialties differs from none: it removes every group (D-265).

    Attributes:
        person: The person the record is about.
        organisation: The organisation she belongs to.
        display_name: Her display name; empty while she has not written it, which happens at
            sign-up (D-810).
        language: The language of her screens.
        specialties: The taxonomic groups of her specialty.
        status: Her status.
        anonymised: True in the record of anonymise_person, which erases her names and her
            contact for good; empty in every other record (D-770).
    """

    person: PersonId
    organisation: OrganisationId
    display_name: Annotated[str, Field(min_length=1)] | None = None
    language: InterfaceLanguage | None = None
    specialties: frozenset[TaxonomicGroupId] | None = None
    status: PersonStatus | None = None
    anonymised: bool | None = None


class RoleGrantBody(FrozenModel):
    """The body of a RoleGrant record: one role of one person for a span of time.

    ``valid_to`` is empty while the grant has no end. A record that ends a grant carries the same
    fields as the grant and the instant of the removal, and names the grant's record as the one
    it supersedes (D-265).

    Attributes:
        person: The person who holds the role.
        role: The role.
        valid_from: The first instant of the grant.
        valid_to: The last instant of the grant, itself included; empty while it has no end.
        escalation_days: A specialist's time limit to answer an escalation, in days.
        review_batch_days: How many days a review batch of a specialist lasts.
        removed_at: The instant at which a coordinator removed the grant; empty for a grant
            that is given.
    """

    person: PersonId
    role: Role
    valid_from: dt.datetime
    valid_to: dt.datetime | None
    escalation_days: int | None = None
    review_batch_days: int | None = None
    removed_at: dt.datetime | None = None


class ClientFacts(FrozenModel):
    """What the records keep of an organisation's storage client.

    The secret itself never enters a record file. The class diagram types the client of the
    founding record as a ClientId, with no secret, and the join code that the coordinator sends
    to each member carries the secret, which the member pastes at sign-up (UC-46 main.4, D-772).
    The expiry date lets PACHA remind the coordinators 60 days ahead (UC-46 V3).
    """

    client_id: ClientId
    secret_expiry: dt.date | None
    audience: ClientAudience | None


class FoundingBody(FrozenModel):
    """The body of the FoundingRecord, the first record of an organisation (D-268, D-770).

    The record names the first coordinator by identifier and carries the first trusted key and
    the spare key, each by fingerprint and by public key, since a fingerprint cannot check a
    signature (D-954, D-1004). ``join_code`` says that the record has a join code, which the
    client and the record's own fingerprint make once the record exists (D-772, D-812).
    """

    organisation: OrganisationId
    coordinator: PersonId
    computer: ComputerId
    computer_key: KeyFingerprint
    computer_public_key: PublicKeyHex
    spare_key: KeyFingerprint
    spare_public_key: PublicKeyHex
    join_code: bool
    client: ClientFacts | None


class ClientRecordBody(FrozenModel):
    """The body of a ClientRecord: the client that replaces the one of the founding record."""

    organisation: OrganisationId
    client: ClientFacts


class ComputerKeyRegistrationBody(FrozenModel):
    """The body of a ComputerKeyRegistration record: a computer's key, registered under a person.

    The record carries the public key beside its fingerprint, since a fingerprint cannot check
    a signature, and the first coordinator's computer that receives it countersigns it (D-954,
    D-361).

    Attributes:
        person: The person whose computer the key belongs to.
        computer: The computer that holds the key.
        computer_key: The key's fingerprint.
        public_key: The key's 32 bytes, as 64 lower-case hexadecimal characters.
        act: The command that added a computer to a person who has a key, or None for the key
            of her first computer.
    """

    person: PersonId
    computer: ComputerId
    computer_key: KeyFingerprint
    public_key: PublicKeyHex
    act: AddedComputerAct | None = None


class CountersignatureBody(FrozenModel):
    """The body of a Countersignature record: a coordinator's key vouches for a new key (D-954).

    The record carries the new key's public part, so a computer trusts the key from the
    countersignature alone, even when the file that registered the key was deleted and uploaded
    again by another account (UC-10 V6.2). A coordinator's computer signs the record through its
    own record file. A spare key cannot sign a file, so its signature of the new key's
    fingerprint travels in the body (D-1004).

    Attributes:
        person: The person whose key is countersigned.
        computer_key: The new key's fingerprint.
        public_key: The new key's 32 bytes, as 64 lower-case hexadecimal characters.
        signed_by: The coordinator's key or spare key that countersigns, by fingerprint.
        spare_signature: The spare key's signature of the new key's fingerprint, or None when a
            coordinator's computer countersigns.
    """

    person: PersonId
    computer_key: KeyFingerprint
    public_key: PublicKeyHex
    signed_by: KeyFingerprint
    spare_signature: SignatureHex | None


class RegistrationRejectionBody(FrozenModel):
    """The body of a RegistrationRejection record: a coordinator's computer refuses a new key.

    Attributes:
        person: The person whose record the registration names.
        computer_key: The refused key's fingerprint.
        signed_by: The coordinator's key that refuses, by fingerprint.
        reason: Why the registration fails its check (UC-10 E15, UC-44 E15.1).
    """

    person: PersonId
    computer_key: KeyFingerprint
    signed_by: KeyFingerprint
    reason: Annotated[str, Field(min_length=1)]


class LateActsDecisionBody(FrozenModel):
    """The body of a LateActsDecision record: what a coordinator decided on a group of late acts.

    The record travels in the folder that holds the acts, so whoever reads the acts reads the
    decision too (D-955). The body names that folder, because the outbox files a record by what
    the record says (``restricted_fields.AnswerFolderRule``).

    Attributes:
        records: The acts of the group that lie in the folder.
        choice: Whether they count from now on or stay out (CE-7).
        folder: The folder that holds them.
    """

    records: Annotated[tuple[RecordId, ...], Field(min_length=1)]
    choice: LateActsChoice
    folder: FolderKind


class ComputerKeyRevocationBody(FrozenModel):
    """The body of a ComputerKeyRevocation record: the key that no file may count under any more.

    The design gives the record no attribute, and the arrival check needs the key it revokes, so
    the body names it (D-361, D-370). A file of the key that arrives after the revocation counts
    for nothing (UC-10 E18).

    Attributes:
        computer_key: The key revoked, by its full fingerprint.
    """

    computer_key: KeyFingerprint


class MisplacedCopyRemovalBody(FrozenModel):
    """The body of a MisplacedCopyRemoval record: the copy removed, and the folder it lay in.

    The record tells every coordinator what PACHA removed and from where (UC-10 E22.1, D-970). A
    copy keeps the signed first line of its file, so the body names the file as that line does.
    The field found_in names the folder where the copy lay, which in E22 differs from the line's.

    Attributes:
        computer_key: The key of the series that the file belongs to, by its full fingerprint.
        folder: The folder that the file's first line names, by its name inside «PACHA · name».
        number: The file's place in that key's series in that folder, from 1.
        found_in: The folder that the copy was removed from.
    """

    computer_key: KeyFingerprint
    folder: Annotated[str, Field(min_length=1)]
    number: Annotated[int, Field(ge=1)]
    found_in: FolderKind


class BundledFile(FrozenModel):
    """One record file inside a weekly bundle, as the bundle record lists it (D-596).

    Attributes:
        path: The file's path from its folder, such as ``records/2030-01-07/name.jsonl``. The
            bundle keeps the file under this name, and the store keeps it at the folder's path
            joined to this one.
        fingerprint: The file's own fingerprint: the SHA-256 of its signed first line and list,
            which every computer that accepted the file keeps (D-953, D-581).
        blanked: The number of the file's records that the bundle holds without their body. A
            week whose files lost more bodies since is packed again (D-987).
    """

    path: Annotated[str, Field(min_length=1)]
    fingerprint: Annotated[str, Field(pattern=SHA256_HEX)]
    blanked: Annotated[int, Field(ge=0)] = 0


class BundleBody(FrozenModel):
    """The body of a Bundle record: where one week's bundle of one folder lies, and what it holds.

    A new computer downloads the bundle at ``path``, compares its SHA-256 with ``hash`` and
    takes from it only the files listed here (UC-10 V2.3, E25). A coordinator's computer
    compares the bundle in the store with the strongest of the four hashes that the storage
    reports, since OneDrive reports QuickXorHash alone (D-584).

    Attributes:
        week: The Monday that starts the week whose files the bundle packs, in UTC.
        folder: The folder whose files the bundle packs, by its name inside «PACHA · name».
        path: The bundle's path from «PACHA · name», which starts with that folder's name, so
            every computer finds the bundle under the same path.
        hash: The SHA-256 of the bundle's bytes, in lower-case hexadecimal.
        quick_xor: OneDrive's QuickXorHash of the bundle's bytes, in lower-case hexadecimal.
        sha1: The SHA-1 of the bundle's bytes, in lower-case hexadecimal.
        md5: The MD5 of the bundle's bytes, in lower-case hexadecimal.
        size: The bundle's length in bytes, which the store's listing gives too.
        files: Every file inside, ordered by path.
    """

    week: dt.date
    folder: Annotated[str, Field(min_length=1)]
    path: Annotated[str, Field(min_length=1)]
    hash: Annotated[str, Field(pattern=SHA256_HEX)]
    quick_xor: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")]
    sha1: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")]
    md5: Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
    size: Annotated[int, Field(ge=1)]
    files: Annotated[tuple[BundledFile, ...], Field(min_length=1)]


class Audience(StrEnum):
    """Who an access to a folder opens it to, as the storage reports the access (D-595)."""

    ACCOUNT = "Account"
    """One storage account, such as a person's Google account."""
    GROUP = "Group"
    """A group of accounts or a whole domain, whose members PACHA cannot list."""
    ANYONE = "Anyone"
    """Anyone who has the folder's link, or everyone that a network drive's permissions admit."""


class RemovedAccess(FrozenModel):
    """One access that a coordinator's access check removed from a folder (UC-10 E10.2).

    A person's storage account is her contact, so the record names a person of PACHA by her
    identifier and keeps an account only when no person holds it as her contact (D-770, D-933).
    For example, Iker's removed access names Iker as the holder and his account as None, while a
    stranger's access keeps the stranger's account.

    Attributes:
        folder: The folder that the access opened.
        audience: Who the access opened the folder to.
        holder: The person of PACHA whose contact the access named; None for anyone else.
        account: The account or the group's address when no person holds it as her contact; None
            for a person of PACHA, for a link open to anyone and, in the check's own notice, for an
            account that may be a member's while this computer may lack a contact.
        granter: The person of PACHA whose contact gave the access; None for anyone else.
        granted_by: The account that gave the access, where the storage reported it and no
            person holds it as her contact; None too while this computer may lack a contact.
        granted_at: When the access was given, where the storage reported it.
    """

    folder: FolderKind
    audience: Audience
    holder: PersonId | None
    account: StorageAccountId | None
    granter: PersonId | None
    granted_by: StorageAccountId | None
    granted_at: dt.datetime | None


class FolderAccessRemovalBody(FrozenModel):
    """The body of a FolderAccessRemoval record: what one access check changed in the storage.

    The computer that removes an access tells its own coordinator at once, and the record tells
    every other coordinator, whose computer finds the access already gone (UC-10 E10.1, D-877).

    Attributes:
        accesses: Each access removed, in the order the check met them.
        sharing_turned_off: Each folder whose «editors can share» the check turned off (D-933).
    """

    accesses: tuple[RemovedAccess, ...]
    sharing_turned_off: tuple[FolderKind, ...]


def is_blank(text: str) -> bool:
    """Say whether a text holds nothing but white space, such as spaces, tabs and line ends.

    A member must accept something at sign-up, so the command refuses a blank commitment and
    every reader of a ConfidentialityCommitment record refuses one too (UC-46 main.4, D-959). A
    full name and a contact that a person file gives follow the same rule (D-811).

    Args:
        text: The text.

    Returns:
        True when the text holds no character other than white space.
    """
    return not text.strip()


def _commitment_text(text: str) -> str:
    if is_blank(text):
        message = "a commitment's text needs a character that is not white space"
        raise ValueError(message)
    return text


class ConfidentialityCommitmentBody(FrozenModel):
    """The body of a ConfidentialityCommitment record: the text that each member accepts.

    The organisation writes the text, and a person who signs up accepts it before her record is
    saved (D-959). The coordinator who saves the text accepts it by saving it, so the record is
    also her acceptance (D-992).

    Attributes:
        organisation: The organisation whose members accept the text.
        text: The text as the coordinator wrote it, with at least one character that is not
            white space.
    """

    organisation: OrganisationId
    text: Annotated[str, AfterValidator(_commitment_text)]


class PersonRemovalBody(FrozenModel):
    """The body of a PersonRemoval record: the person whom a coordinator deleted (D-228).

    Attributes:
        person: The person deleted.
        organisation: The organisation she belonged to.
    """

    person: PersonId
    organisation: OrganisationId


class RecordBlankingBody(FrozenModel):
    """The body of a RecordBlanking record: the records that lose their body on every computer.

    The records are the Station records that hold a protected station's position at about 1 km
    (UC-10 V8), and the answer copies that a restricted field left in a wider folder (UC-10 V7).

    Attributes:
        records: The identifiers of the records, at least one.
    """

    records: Annotated[tuple[RecordId, ...], Field(min_length=1)]


class BlankingActBody(FrozenModel):
    """The body of a BlankingAct record: the person whose display-name records lose their text.

    Every computer blanks the display name of each Person record about her and keeps each
    record's fingerprint, so the record series still passes its check (D-933, D-953).

    Attributes:
        person: The person whose display name goes.
    """

    person: PersonId


class PersonFileErasureBody(FrozenModel):
    """The body of a PersonFileErasure record: one person file to erase, and to never upload again.

    Every computer deletes its copy of the file once the record has passed the arrival check
    (D-370, D-884).

    Attributes:
        person: The person whose file it is.
        folder: The folder that holds the file: the shared folder keeps her names, and the
            coordinators' folder keeps her contact (D-770).
    """

    person: PersonId
    folder: FolderKind


class CardUploadBody(FrozenModel):
    """The body of a CardUpload record: the card whose imported media all lie in the cloud store.

    The body names the card alone, because Media's import records already tie each medium to its
    card and its fingerprint (D-584). A coordinator's computer looks for a missing or altered
    medium of the card only once this record arrives (UC-10 E20.1).

    Attributes:
        card: The card.
    """

    card: CardId


class UploadFailureBody(FrozenModel):
    """The body of an UploadFailure record: the file that a computer stopped sending (E29).

    Attributes:
        path: The file's path: a medium's inside the media folder, a bundle's from
            «PACHA · name».
        medium: The medium that failed; None for a weekly bundle.
    """

    path: str
    medium: MediaId | None


class CoordinatorDayBody(FrozenModel):
    """The body of a CoordinatorDay record: the day on which the computer synchronised (E28).

    Attributes:
        day: The day in UTC.
    """

    day: dt.date


def read_body[B: FrozenModel](model: type[B], record: Record) -> B:
    """Read a record's body as the model of its type.

    Args:
        model: The body model of the record's type.
        record: The record, as it arrived or as the outbox keeps it.

    Returns:
        The body.

    Raises:
        ValueError: When the body lacks a field, holds another, or breaks a rule. Pydantic's
            ValidationError is a ValueError.
    """
    # The record keeps JSON values, which the strict models read only from JSON text, since
    # strict mode asks for a UUID object where a Python dictionary holds its text.
    return model.model_validate_json(json.dumps(record.body))


@dataclass(frozen=True, slots=True)
class RecordMaker:
    """Makes the records of one act, all signed by this computer's key and timed by the clock.

    No computer's clock decides when a record was made (D-371), so the time and the time part of
    every identifier come from the trusted clock.

    Attributes:
        clock: The trusted clock.
        key: This computer's key, by its full fingerprint.
    """

    clock: TrustedClock
    key: ComputerKeyId

    def make(
        self,
        record_type: str,
        body: FrozenModel,
        *,
        author: PersonId,
        superseded_record: RecordId | None = None,
    ) -> Record:
        """Make a record of version 1 of a type.

        Args:
            record_type: One of the constants of this module.
            body: The body model of that type.
            author: The person who made the act.
            superseded_record: The record that this one replaces, if any.

        Returns:
            The record, ready for the outbox.
        """
        return make_record(
            self.clock,
            record_type=record_type,
            version=VERSION,
            author=author,
            key=self.key,
            body=body.model_dump(mode="json"),
            superseded_record=superseded_record,
        )


def new_identifier(clock: TrustedClock) -> uuid.UUID:
    """Make the identifier of a new entity: a UUID version 7 that starts with the trusted time.

    Args:
        clock: The trusted clock.

    Returns:
        The identifier, which the caller wraps in the entity's own identifier type.
    """
    return uuid.UUID(str(new_record_id(clock.now())))


def derived_identifier(record: RecordId, role: str) -> uuid.UUID:
    """Name a row that a record gives, by the record's identifier and the row's role.

    A record gives several rows, such as the key and the spare key of the founding record. Each
    computer derives the same identifier from the record, so the handler leaves the same rows
    after a repeat or a replay (C52 of D-1079).

    Args:
        record: The identifier of the record that gives the row.
        role: A short name of the row's part in the record, such as «computer key».

    Returns:
        The row's identifier, a UUID version 5 of the record's identifier and the role.
    """
    return uuid.uuid5(record, role)
