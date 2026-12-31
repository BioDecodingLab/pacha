"""The record envelope, its line in a record file, and the verdict of the arrival check.

Every act of PACHA is a signed record, and the record is the event between modules (D-265, D-1056).
The kernel holds the envelope once, so every module writes and reads the same form (D-1050).

A record travels as one line of JSON in a record file (D-581). Its fingerprint is the SHA-256 of
that line as written, in UTF-8 and without the line end. A program that checks a record hashes the
bytes it reads and never serialises the record again, so every computer computes the same
fingerprint (D-1092). The following line shows the form, with its identifiers and body cut short:

    {"identifier":"019a5c3e-…","type":"Answer","version":1,"author":"6f1c…","key":"3b7e…",
    "time":"2030-01-07T09:30:00Z","superseded_record":null,"body":{"species":"…"}}
"""

import datetime as dt
import hashlib
import json
import math
import secrets
import uuid
from enum import StrEnum
from pathlib import PurePath
from typing import TYPE_CHECKING, Annotated, Final, NewType, Self

import pydantic_core
from pydantic import Field, JsonValue, field_validator, model_validator

from pacha.shared_kernel.dtos import ArchiveSource
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import (
    CardId,
    ComputerKeyId,
    PersonId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.values import Fingerprint

if TYPE_CHECKING:
    # The outbox in services.py imports this module, so the clock's protocol comes in only for
    # the type checker, which keeps the two modules free of an import cycle.
    from pacha.shared_kernel.services import TrustedClock

ArchiveId = NewType("ArchiveId", uuid.UUID)
"""Identifies one archive in the list of background work; the catalog declares no type for it."""

_SEQUENCE_NAMESPACE: Final = uuid.UUID("3f9d2b61-74ae-4c05-b8e2-6a1d0c94f5b7")
"""The namespace of the identifiers that ``sequence_opened_by`` derives (UUID version 5)."""

_CARD_NAMESPACE: Final = uuid.UUID("5d0c3f0e-6a41-4b1f-9b7e-2c58e0a7d6a1")
"""The namespace of the identifiers that ``card_named`` derives (UUID version 5)."""

_ARCHIVE_NAMESPACE: Final = uuid.UUID("fe15a432-8c0d-4d8a-9380-369c4d3c6e9e")
"""The namespace of the identifiers that ``archive_named`` derives (UUID version 5)."""

# The eight fields of the envelope, in the order a line writes them (D-580). The verdict and its
# reason stay out of the line, because each computer reaches them when the record arrives (D-370).
ENVELOPE_FIELDS: Final = (
    "identifier",
    "type",
    "version",
    "author",
    "key",
    "time",
    "superseded_record",
    "body",
)
# A fingerprint, and a computer's key by its full fingerprint, are SHA-256 hashes written as 64
# lower-case hexadecimal characters, so each has exactly one written form (D-580, D-1092).
SHA256_HEX: Final = r"^[0-9a-f]{64}$"
# The fingerprint covers the line without its end, so a line may never hold one (D-1092).
LINE_END: Final = b"\n"
_UUID_VERSION_7: Final = 7
# RFC 9562 lays out a UUID version 7 as a 48-bit Unix time in milliseconds, the version, 12 random
# bits, the two variant bits and 62 random bits.
_MILLISECOND_BITS: Final = 48
_RANDOM_A_BITS: Final = 12
_RANDOM_B_BITS: Final = 62
_VARIANT_BITS: Final = 0b10

type KeyFingerprint = Annotated[ComputerKeyId, Field(pattern=SHA256_HEX)]


class Verdict(StrEnum):
    """The verdict of a record's arrival check, which every computer reaches alike.

    A record that passes the check counts. A record that fails stays in the history, marked
    not counted with its reason, and a coordinator may count it after all by a signed act of
    her own (D-370).
    """

    COUNTS = "counts"
    NOT_COUNTED = "not counted"


class Record(FrozenModel):
    """One record: the envelope of eight fields with its body, and the verdict of its arrival.

    Every record has the same envelope: its identifier, a UUID version 7; its type; the version of
    its type; its author; the computer's key, by its full fingerprint; the time it was made; the
    record it supersedes, if any; and its body (D-580). Each computer judges the record when it
    arrives and keeps the verdict with its reason (D-370). A record that waits in the outbox has
    arrived nowhere yet, so its verdict and reason stay empty. A record is the event between
    modules (D-1056).

    ``counted_by_decision`` tells that a coordinator's decision counts a record that did not count
    (CE-7). A computer may hold such an answer only as a copy in another folder, without the
    decision, so the mark travels beside the verdict (UC-10 V7).

    The body holds JSON values only, and no float that JSON cannot write, so a record read back
    from its line equals the record written. The design types the body as a dictionary of any
    object; the narrower type keeps that promise.
    """

    identifier: RecordId
    type: Annotated[str, Field(min_length=1)]
    version: Annotated[int, Field(ge=1)]
    author: PersonId
    key: KeyFingerprint
    time: dt.datetime
    superseded_record: RecordId | None
    body: dict[str, JsonValue]
    verdict: Verdict | None = None
    reason: str | None = None
    counted_by_decision: bool = False

    @field_validator("identifier", "superseded_record")
    @classmethod
    def _made_by_pacha(cls, value: RecordId | None) -> RecordId | None:
        # PACHA makes every record identifier as a UUID version 7, whose time part keeps the
        # records of one computer near each other in every index (D-580).
        if value is not None and value.version != _UUID_VERSION_7:
            message = f"a record identifier is a UUID version 7, not version {value.version}"
            raise ValueError(message)
        return value

    @field_validator("time")
    @classmethod
    def _in_utc(cls, value: dt.datetime) -> dt.datetime:
        # The trusted clock gives an instant with its zone (D-371). A naive time would mean a
        # different instant on each computer, so the envelope refuses it and keeps UTC.
        if value.tzinfo is None or value.utcoffset() is None:
            message = f"a record's time needs its time zone, not {value!r}"
            raise ValueError(message)
        try:
            return value.astimezone(dt.UTC)
        except OverflowError as error:
            # The first hours of the year 1 lie in the year 0 for a zone east of UTC, and Python's
            # calendar has no such year. A reader of record files expects a ValueError for every
            # broken line, so any other error would let one unsigned file stop every exchange
            # (RF-5 in docs/security/threat-model.md).
            message = f"a record's time needs a year from 1 to 9999 in UTC, unlike {value!r}"
            raise ValueError(message) from error

    @field_validator("body")
    @classmethod
    def _writes_as_json(cls, value: dict[str, JsonValue]) -> dict[str, JsonValue]:
        # JSON has no NaN and no infinity; a writer would put null in their place, and the record
        # read back would differ from the record written.
        if not _finite(value):
            message = "a record's body may hold no NaN and no infinity, which JSON cannot write"
            raise ValueError(message)
        return value

    @model_validator(mode="after")
    def _keeps_its_rules(self) -> Self:
        if self.superseded_record == self.identifier:
            message = f"record {self.identifier} cannot supersede itself"
            raise ValueError(message)
        # A record that fails the arrival check keeps the reason, and one that counts has none
        # to keep (D-370).
        if (self.reason is not None) != (self.verdict is Verdict.NOT_COUNTED):
            message = "a record has a reason exactly when its verdict is «not counted»"
            raise ValueError(message)
        if self.counted_by_decision and self.verdict is not Verdict.COUNTS:
            message = "a record that a decision counts has the verdict «counts»"
            raise ValueError(message)
        return self


def _finite(value: JsonValue) -> bool:
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, dict):
        return all(_finite(item) for item in value.values())
    if isinstance(value, list):
        return all(_finite(item) for item in value)
    return True


RANDOM_VALUE: Final = "random_value"
"""The key of the random value in the body of a record that a coordinator may blank."""
_TYPES_WITH_RANDOM_VALUE: Final = frozenset({"Answer", "Message", "Station"})
_RANDOM_BYTES: Final = 16


def with_random_value(record_type: str, body: dict[str, JsonValue]) -> dict[str, JsonValue]:
    """Give the body of a record that a coordinator may blank a random value of its own.

    A blanked record keeps the fingerprint of its line (D-953). An answer has few possible
    values, so without the random value anyone could try each one against the fingerprint and
    learn the text that the act took away (D-987).

    Args:
        record_type: The record's type.
        body: The record's content.

    Returns:
        The body with 128 random bits under ``RANDOM_VALUE``, or the body itself for any other
        type.
    """
    if record_type not in _TYPES_WITH_RANDOM_VALUE:
        return body
    return {**body, RANDOM_VALUE: secrets.token_hex(_RANDOM_BYTES)}


def encode_record(record: Record) -> bytes:
    """Write a record's envelope as its line of a record file, without the line end.

    The line holds the eight fields of the envelope in their order, in compact JSON and UTF-8
    (D-580, D-581). The same record always gives the same bytes.

    Args:
        record: The record to write; what its arrival gave it stays out of the line.

    Returns:
        The line, in UTF-8.
    """
    return record.model_dump_json(include=set(ENVELOPE_FIELDS)).encode()


def decode_record(line: bytes) -> Record:
    """Read a record from its line of a record file.

    Args:
        line: The line as written, without its line end.

    Returns:
        The record, with no verdict yet.

    Raises:
        ValueError: When the line holds a line end, is not a JSON object of exactly the eight
            fields of the envelope, or breaks a rule of the envelope. Pydantic's
            ValidationError is a ValueError.
    """
    if LINE_END in line:
        message = "a record's line comes without its line end, which its fingerprint leaves out"
        raise ValueError(message)
    fields = pydantic_core.from_json(line)
    if not isinstance(fields, dict) or set(fields) != set(ENVELOPE_FIELDS):
        message = f"a record's line is a JSON object of the fields {', '.join(ENVELOPE_FIELDS)}"
        raise ValueError(message)
    return Record.model_validate_json(line)


def fingerprint_of(line: bytes) -> Fingerprint:
    """Compute the fingerprint of a line as written: its SHA-256 in lower-case hexadecimal.

    Args:
        line: The bytes as written, without the line end (D-1092).

    Returns:
        The fingerprint.
    """
    return Fingerprint(hashlib.sha256(line).hexdigest())


def sequence_opened_by(card: CardId, first_medium: Fingerprint) -> SequenceId:
    """Give the identifier of the sequence that a medium opens, the same on every computer.

    Media names a sequence by its card and its first medium, so two computers that group one card
    write the same sequences (MI1 in docs/design/media.md). A medium's first CardMedium record
    names the sequence that the medium opens, and the grouping's record names the sequence it
    joins. A module that reads these records tells the two apart with this rule (MI19).

    Args:
        card: The card of the sequence.
        first_medium: The fingerprint of the sequence's first medium.

    Returns:
        The sequence's identifier.
    """
    return SequenceId(uuid.uuid5(_SEQUENCE_NAMESPACE, f"{card}|{first_medium}"))


def places_medium(record: Record) -> bool:
    """Tell whether a CardMedium record only places its medium, so it records no file.

    A record that supersedes another comes from an act on a recorded medium, such as a move or a
    clock correction, so it places the medium even in the sequence that the medium opens (MC9 in
    docs/design/media.md). Otherwise the grouping's record names a sequence that the medium joins
    (MI19). Such a record repeats the columns that its writer last saw.

    Args:
        record: The CardMedium record, whose body the caller has checked.

    Returns:
        True for a placement; False for the recording of a file that an import kept.
    """
    if record.superseded_record is not None:
        return True
    card = CardId(uuid.UUID(str(record.body["card"])))
    opened = sequence_opened_by(card, Fingerprint(str(record.body["fingerprint"])))
    return record.body["sequence"] != str(opened)


def folder_label(card_folder: str, system_path: type[PurePath] = PurePath) -> str:
    """Name the card that a folder holds: the folder's own name, such as CAM03_R4 (C36, TC-11).

    Args:
        card_folder: The card folder's path, or its own name.
        system_path: The pure path class of the system that names the folder, such as
            PureWindowsPath; this computer's by default.

    Returns:
        The folder's name.

    Raises:
        ValueError: When the folder has no name of its own, such as a drive root, since the store
            keeps one folder per card and two cards would share it (MR9 in docs/design/media.md).
    """
    name = system_path(card_folder).name
    if name in {"", ".", ".."}:
        message = f"{card_folder} has no name of its own to name its card"
        raise ValueError(message)
    return name


def card_named(card_folder: str, system_path: type[PurePath] = PurePath) -> CardId:
    """Give the identifier of the card that a folder stands for, the same on every computer.

    Media names a card by its folder's own name, so two computers that import one card meanwhile
    make one row (UC-14 E16). The Field register finds a card's visit by the same rule, from the
    folder that the import screen names (UC-14 V7.1). Both modules call this function, so the
    folder's name and the identifier follow one rule.

    Args:
        card_folder: The card folder's path or its own name, such as /cards/ST03_R1 or ST03_R1,
            which give the same identifier.
        system_path: The pure path class of the system that names the folder, such as
            PureWindowsPath; this computer's by default.

    Returns:
        The card's identifier.

    Raises:
        ValueError: When the folder has no name of its own (``folder_label``).
    """
    return CardId(uuid.uuid5(_CARD_NAMESPACE, folder_label(card_folder, system_path)))


def archive_named(source: ArchiveSource) -> ArchiveId:
    """Give the identifier under which an archive's import task names its archive.

    The list of background work keeps what each task works on as an identifier (D-1059). An
    archive's import names its archive by this identifier when its task joins the list, and the
    import's result finds the task by the same identifier (UC-14 V9.4). Media and the shell's view
    both call this function, so the archive and the identifier follow one rule.

    Args:
        source: The archive's location and top folder, as the import screen sends them.

    Returns:
        The identifier, the same for the same location and top folder in every version of PACHA.
    """
    # The list keeps the identifier from one version to the next, so the name holds these two
    # texts alone, and a field that ArchiveSource gains later changes no identifier. JSON keeps the
    # texts apart, so «disk/» with «archives» and «disk» with «/archives» give two identifiers.
    name = json.dumps([source.location, source.top_folder])
    return ArchiveId(uuid.uuid5(_ARCHIVE_NAMESPACE, name))


def new_record_id(instant: dt.datetime) -> RecordId:
    """Make a new record identifier, a UUID version 7 that starts with the given instant.

    Args:
        instant: The trusted time at which the record is made, with its time zone (D-371).

    Returns:
        The identifier; its 74 random bits make two identifiers of one millisecond differ.

    Raises:
        ValueError: When the instant has no time zone or falls outside what 48 bits of
            milliseconds since 1970 can hold.
    """
    if instant.tzinfo is None or instant.utcoffset() is None:
        message = f"a record identifier needs an instant with its time zone, not {instant!r}"
        raise ValueError(message)
    milliseconds = (instant - dt.datetime(1970, 1, 1, tzinfo=dt.UTC)) // dt.timedelta(
        milliseconds=1
    )
    if not 0 <= milliseconds < 1 << _MILLISECOND_BITS:
        message = f"a UUID version 7 holds no instant before 1970 or after 10889, as {instant} is"
        raise ValueError(message)
    random_a = secrets.randbits(_RANDOM_A_BITS)
    random_b = secrets.randbits(_RANDOM_B_BITS)
    value = (
        milliseconds << (128 - _MILLISECOND_BITS)
        | _UUID_VERSION_7 << (128 - _MILLISECOND_BITS - 4)
        | random_a << (_RANDOM_B_BITS + 2)
        | _VARIANT_BITS << _RANDOM_B_BITS
        | random_b
    )
    return RecordId(uuid.UUID(int=value))


# pylint: disable-next=too-many-arguments  # The envelope has eight fields, and the clock gives two.
def make_record(  # noqa: PLR0913  # The same reason: the envelope has eight fields.
    clock: "TrustedClock",
    *,
    record_type: str,
    version: int,
    author: PersonId,
    key: ComputerKeyId,
    body: dict[str, JsonValue],
    superseded_record: RecordId | None = None,
) -> Record:
    """Make a new record, with its identifier and its time from the trusted clock.

    No computer's clock decides when a record was made (D-371), so the time and the time part of
    the identifier both come from the trusted clock.

    Args:
        clock: The trusted clock.
        record_type: The record's type, such as «Answer».
        version: The version of that type, from 1.
        author: The person who made the act.
        key: This computer's key, by its full fingerprint.
        body: The record's content, as JSON values.
        superseded_record: The record that this one supersedes, if any.

    Returns:
        The record, ready for the outbox.
    """
    time = clock.now()
    return Record(
        identifier=new_record_id(time),
        type=record_type,
        version=version,
        author=author,
        key=key,
        time=time,
        superseded_record=superseded_record,
        body=with_random_value(record_type, body),
    )
