"""The computer keys that the chain of trust makes trusted, and the registrations that wait.

Trust starts from the first key of the organisation's founding record. Every other key counts
only once a coordinator's computer countersigns its registration, never because a storage
account wrote it (D-954). When no coordinator's computer is left, her spare key countersigns her
new key through the recovery code (D-1004). Until then the files of a new key wait, unapplied,
and the registration inside them is the one that a coordinator's computer reads (UC-10 V6).

A key's holder is the person whom the record that made the key trusted names: the founding
record for the founder's first key, and the countersignature for every other key. A key's own
registration never names its holder, since the person who holds the key writes it.
"""

import contextlib
import datetime as dt
import json
import sqlite3
import uuid
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Final, Self

from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.record_files import computer_key_of
from pacha.shared_kernel.records import Record, Verdict, decode_record
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation import records
from pacha.synchronisation.act_check import KeyHolders
from pacha.synchronisation.arrival_check import FORMAT_READERS, FileCheck
from pacha.synchronisation.domain import ComputerKey, SpareKey, spare_signature_holds
from pacha.synchronisation.exchange_parts import SigningKeys
from pacha.synchronisation.exchange_store import ExchangeStore, FileState
from pacha.synchronisation.file_parts import record_lines_of
from pacha.synchronisation.store import MembershipRows


@dataclass(frozen=True, slots=True)
class WaitingRegistration:
    """A key registration inside a file that waits for its key, as a coordinator reads it.

    Attributes:
        record: The ComputerKeyRegistration record.
        body: Its body.
    """

    record: Record
    body: records.ComputerKeyRegistrationBody

    def key(self) -> ComputerKey:
        """Give the registered key, without its private part."""
        return ComputerKey.registered(
            self.body.person, self.body.computer, bytes.fromhex(self.body.public_key)
        )


def waiting_registrations(
    own: OwnFile, check: FileCheck = FORMAT_READERS.check
) -> Mapping[ComputerKeyId, WaitingRegistration]:
    """List the key registrations that wait on this computer, by key.

    The commands that answer a registration take it from this list (P2 of the contract of
    countersign_key_registration). A registration counts as waiting when a file of its own key
    carries it and the file checks against the public part that the registration gives. Such a
    file proves only that its writer holds the key; whose key it is stays for the countersigning
    check (UC-10 E15).

    Args:
        own: The module's own file.
        check: The arrival check of a record file, whatever its format (D-1046, D-1093).

    Returns:
        Each waiting registration under its key's fingerprint.
    """
    found: dict[ComputerKeyId, WaitingRegistration] = {}
    for key, content, record in _waiting_records(own):
        if record.type != records.COMPUTER_KEY_REGISTRATION:
            continue
        body = _body_or_none(records.ComputerKeyRegistrationBody, record)
        if body is None or body.computer_key != key:
            continue
        public_key = bytes.fromhex(body.public_key)
        if computer_key_of(public_key) == key and check(content, public_key, None).accepted:
            found[key] = WaitingRegistration(record, body)
    return found


class TrustedKeys(SigningKeys):
    """Trusts the founder's first key and the keys that a coordinator countersigned (D-954).

    The organisation's founding record is the root of trust: its first key needs no
    countersignature. Any other key counts once a coordinator's computer, or her spare key,
    countersigns it (D-1004), unless a coordinator's computer refused it (UC-10 E15). The rows
    are read at every call, since a countersignature may arrive within the exchange that asks:
    the exchange retries the waiting files after it applies the new ones (UC-10 V6.2).
    """

    def __init__(self, own: OwnFile, others: SigningKeys) -> None:
        """Read the chain of trust from the module's file, and ask the others after.

        Args:
            own: The module's own file, which holds the arrived records and the waiting files.
            others: The sources of keys that the chain of trust does not name.
        """
        self._own = own
        self._others = others

    def public_key_of(self, key: ComputerKeyId) -> bytes | None:
        """Give the public part of a key that the chain of trust names, or ask the other sources.

        Args:
            key: The computer's key, by its full fingerprint.

        Returns:
            The key's 32 bytes, or None while no source trusts it. A key that a coordinator's
            computer refused gives None, except the founder's first key.
        """
        chain = _Chain.read(self._own.connection)
        # The founder's first key never waits for a countersignature, so no coordinator's
        # computer answers its registration (P2 of the contract of reject_key_registration).
        founder = chain.founder.get(key)
        if founder is not None:
            return founder
        if key in chain.refused:
            return None
        vouched = _vouched(self._own, chain, key)
        return vouched if vouched is not None else self._others.public_key_of(key)


class ChainHolders(KeyHolders):
    """Names the holder of each key of the chain of trust, which the arrival check of acts reads.

    The holder of a key is fixed by the record that made the key trusted, so a registration that
    another member writes about the key hands it to nobody (UC-10 E15, D-954).
    """

    def __init__(self, own: OwnFile) -> None:
        """Read the chain of trust from the module's file.

        Args:
            own: The module's own file, which holds the arrived records.
        """
        self._own = own

    def holders(self) -> Mapping[ComputerKeyId, PersonId]:
        """Give the holder of each key that the founding record or a countersignature names.

        Returns:
            Each such key's holder, under the key's fingerprint; none before the founding.
        """
        return _Chain.read(self._own.connection).holders


def founder_key(own: OwnFile) -> ComputerKeyId | None:
    """Give the first key of the organisation's founding record, where trust starts (D-954).

    Any trusted key can sign a later founding record, so a founding record that names a key
    proves nothing alone; the chain of trust finds the organisation's own.

    Args:
        own: The module's own file.

    Returns:
        The founder's first key, or None before the founding record arrives.
    """
    return next(iter(_Chain.read(own.connection).founder), None)


def vouched_key(own: OwnFile, key: ComputerKeyId) -> bytes | None:
    """Give the public part of a key that a countersignature vouches for, unless it was refused.

    A refusal by a coordinator's computer wins over every countersignature, so a key that one
    check refused never counts; the person makes a new key instead (UC-10 E15).

    Args:
        own: The module's own file.
        key: The key, by its full fingerprint.

    Returns:
        The key's 32 bytes, or None when no valid countersignature names it.
    """
    chain = _Chain.read(own.connection)
    return None if key in chain.refused else _vouched(own, chain, key)


def refused(own: OwnFile, key: ComputerKeyId) -> bool:
    """Tell whether a coordinator's computer refused to countersign a key (UC-10 E15).

    Args:
        own: The module's own file.
        key: The key, by its full fingerprint.

    Returns:
        Whether a counted RegistrationRejection names the key and passes the same check of its
        signer as a countersignature.
    """
    return key in _Chain.read(own.connection).refused


def spare_keys(own: OwnFile) -> Mapping[ComputerKeyId, SpareKey]:
    """List the spare key that the organisation's founding record carries (D-1004).

    Args:
        own: The module's own file.

    Returns:
        The founder's spare key, without its private part, under its fingerprint; none before
        the founding record arrives.
    """
    return _Chain.read(own.connection).spares


_TRUST_RECORDS: Final = (
    records.FOUNDING_RECORD,
    records.COUNTERSIGNATURE,
    records.REGISTRATION_REJECTION,
)


@dataclass(frozen=True, slots=True)
class _Counted:
    """A counted record as the arrival check kept it, with the file that carried it.

    Attributes:
        author: The author that the record's envelope names.
        file: The fingerprint of the file that carried the record.
        arrived_at: The file's later stamp (D-371).
        body: The record's body, as the JSON of its line.
    """

    author: PersonId
    file: Fingerprint
    arrived_at: dt.datetime
    body: str


@dataclass(frozen=True, slots=True)
class _Signers:
    """Tells whether a counted record comes from a coordinator's own key and file (D-954).

    Attributes:
        connection: The module's file, which holds the role grants.
        file_keys: The key of each accepted file that carried a record of the chain.
        holders: The holder of each key of the chain, which grows while the chain is read.
    """

    connection: sqlite3.Connection
    file_keys: Mapping[Fingerprint, ComputerKeyId]
    holders: Mapping[ComputerKeyId, PersonId]

    def by_a_coordinator(self, record: _Counted, signer: ComputerKeyId) -> bool:
        """Tell whether the signer's holder wrote the record as a coordinator, in a file of hers.

        The writer of a record sets its envelope's author and key, and the arrival check binds
        neither to the file's signature. Only the file's own key proves who vouched, so the
        envelope's key is never read: the file's key must be the signer that the record names,
        that key's holder in the chain the record's author, and the holder a coordinator when
        the file arrived (D-954, D-370).

        Args:
            record: The counted Countersignature or RegistrationRejection.
            signer: The key that the record's body names as its signer.

        Returns:
            Whether the record counts as a coordinator's answer.
        """
        holder = self.holders.get(signer)
        return (
            holder is not None
            and holder == record.author
            and self.file_keys.get(record.file) == signer
            and Role.COORDINATOR
            in MembershipRows(self.connection).roles_in_force(holder, record.arrived_at)
        )


@dataclass(frozen=True, slots=True)
class _Chain:
    """The keys that the founding record and the counted countersignatures make trusted.

    Attributes:
        founder: The public part of the founding record's first key, under its fingerprint.
        spares: The founder's spare key, under its fingerprint.
        holders: The person who holds each key of the chain.
        vouched: The public part of each key that a counted countersignature vouches for.
        refused: The keys that a coordinator's counted refusal names.
    """

    founder: Mapping[ComputerKeyId, bytes]
    spares: Mapping[ComputerKeyId, SpareKey]
    holders: Mapping[ComputerKeyId, PersonId]
    vouched: Mapping[ComputerKeyId, bytes]
    refused: frozenset[ComputerKeyId]

    @classmethod
    def read(cls, connection: sqlite3.Connection) -> Self:
        """Follow the chain of trust from the founding record through the countersignatures.

        Args:
            connection: The module's file.

        Returns:
            The chain, empty before the founding record arrives.
        """
        # The exchange asks for a key once per arriving file, and QA-4 times the check of a
        # season's files, so one call reads the record table once and the received files once.
        counted = _counted(connection)
        file_keys = _file_keys(connection, counted)
        founding = _founding(file_keys, counted[records.FOUNDING_RECORD])
        founder: dict[ComputerKeyId, bytes] = {}
        holders: dict[ComputerKeyId, PersonId] = {}
        if founding is not None:
            founder[founding.computer_key] = bytes.fromhex(founding.computer_public_key)
            holders[founding.computer_key] = founding.coordinator
        spares = _spares_of(founding)
        signers = _Signers(connection, file_keys, holders)
        vouched = _follow(signers, spares, holders, counted[records.COUNTERSIGNATURE])
        refusals = _rejections(counted[records.REGISTRATION_REJECTION])
        refused_keys = frozenset(
            rejection.computer_key
            for record, rejection in refusals
            if signers.by_a_coordinator(record, rejection.signed_by)
        )
        return cls(founder, spares, holders, vouched, refused_keys)


def _follow(
    signers: _Signers,
    spares: Mapping[ComputerKeyId, SpareKey],
    holders: dict[ComputerKeyId, PersonId],
    countersignature_records: Sequence[_Counted],
) -> Mapping[ComputerKeyId, bytes]:
    """Give the public part of each key that a counted countersignature vouches for.

    Each vouched key's holder joins ``holders``, which ``signers`` reads, so a countersignature
    of a newly trusted key counts in the next pass.
    """
    vouched: dict[ComputerKeyId, bytes] = {}
    countersignatures = list(_countersignatures(countersignature_records))
    # A file may arrive before the countersignature that trusted its key, since the file waited
    # for it, so a countersignature in that file counts once its signer's holder is known. The
    # chain therefore grows until no countersignature adds a key (D-954).
    grown = True
    while grown:
        grown = False
        for record, countersignature in countersignatures:
            if countersignature.computer_key in vouched:
                continue
            if _countersigned(signers, spares, record, countersignature):
                # The coordinator's computer took this person from the registration that it
                # showed, so the countersignature names the key's holder (UC-10 V6.1).
                vouched[countersignature.computer_key] = bytes.fromhex(countersignature.public_key)
                holders.setdefault(countersignature.computer_key, countersignature.person)
                grown = True
    return vouched


def _founding(
    file_keys: Mapping[Fingerprint, ComputerKeyId], founding_records: Sequence[_Counted]
) -> records.FoundingBody | None:
    # Every member's file arrives after the organisation's founding, so the earliest counted
    # founding record in a file of the first key that it names is the organisation's own. Any
    # trusted key could sign a later one, which therefore names nobody (D-954, D-371).
    for record in founding_records:
        founding = _read_or_none(records.FoundingBody, record.body)
        if founding is not None and file_keys.get(record.file) == founding.computer_key:
            return founding
    return None


def _spares_of(founding: records.FoundingBody | None) -> Mapping[ComputerKeyId, SpareKey]:
    if founding is None:
        return {}
    spare = SpareKey.registered(founding.coordinator, bytes.fromhex(founding.spare_public_key))
    return {spare.fingerprint: spare} if spare.fingerprint == founding.spare_key else {}


def _countersignatures(
    countersignature_records: Sequence[_Counted],
) -> Iterator[tuple[_Counted, records.CountersignatureBody]]:
    for record in countersignature_records:
        countersignature = _read_or_none(records.CountersignatureBody, record.body)
        if countersignature is not None and (
            _named_public_key(countersignature, countersignature.computer_key) is not None
        ):
            yield record, countersignature


def _rejections(
    rejection_records: Sequence[_Counted],
) -> Iterator[tuple[_Counted, records.RegistrationRejectionBody]]:
    for record in rejection_records:
        rejection = _read_or_none(records.RegistrationRejectionBody, record.body)
        if rejection is not None:
            yield record, rejection


def _countersigned(
    signers: _Signers,
    spares: Mapping[ComputerKeyId, SpareKey],
    record: _Counted,
    countersignature: records.CountersignatureBody,
) -> bool:
    if countersignature.spare_signature is not None:
        return _spare_signed(spares, countersignature)
    return signers.by_a_coordinator(record, countersignature.signed_by)


def _vouched(own: OwnFile, chain: _Chain, key: ComputerKeyId) -> bytes | None:
    counted = chain.vouched.get(key)
    return counted if counted is not None else _vouched_while_waiting(own, chain.spares, key)


def _vouched_while_waiting(
    own: OwnFile, spares: Mapping[ComputerKeyId, SpareKey], key: ComputerKeyId
) -> bytes | None:
    # A coordinator's new computer is not trusted yet, so the spare key's countersignature waits
    # inside her new key's own file. The spare's signature proves it on its own (D-1004).
    for _, _, record in _waiting_records(own):
        if record.type != records.COUNTERSIGNATURE:
            continue
        countersignature = _body_or_none(records.CountersignatureBody, record)
        if countersignature is not None and _spare_signed(spares, countersignature):
            named = _named_public_key(countersignature, key)
            if named is not None:
                return named
    return None


def _named_public_key(
    countersignature: records.CountersignatureBody, key: ComputerKeyId
) -> bytes | None:
    # The record names the key twice, by fingerprint and by public part. Both must agree, since
    # every computer checks the key's files with that public part (UC-10 V6.2, D-954).
    public_key = bytes.fromhex(countersignature.public_key)
    if countersignature.computer_key == key and computer_key_of(public_key) == key:
        return public_key
    return None


def _spare_signed(
    spares: Mapping[ComputerKeyId, SpareKey], countersignature: records.CountersignatureBody
) -> bool:
    spare = spares.get(countersignature.signed_by)
    return (
        spare is not None
        and countersignature.spare_signature is not None
        # A spare key countersigns only a new key of its own coordinator (UC-10 E30.2).
        and spare.person == countersignature.person
        and spare_signature_holds(
            spare.public_key,
            countersignature.computer_key,
            bytes.fromhex(countersignature.spare_signature),
        )
    )


def _counted(connection: sqlite3.Connection) -> Mapping[str, Sequence[_Counted]]:
    counted: dict[str, list[_Counted]] = {record_type: [] for record_type in _TRUST_RECORDS}
    rows = connection.execute(
        'SELECT "type", "author", "file", "arrived_at", "body" FROM "record"'
        ' WHERE "verdict" = ? AND "type" IN (?, ?, ?) ORDER BY "arrived_at", "identifier"',
        (to_column(Verdict.COUNTS), *_TRUST_RECORDS),
    ).fetchall()
    for record_type, author, file, arrived_at, body in rows:
        counted[str(record_type)].append(
            _Counted(
                author=PersonId(uuid.UUID(str(author))),
                file=Fingerprint(str(file)),
                arrived_at=dt.datetime.fromisoformat(str(arrived_at)),
                body=str(body),
            )
        )
    return counted


def _file_keys(
    connection: sqlite3.Connection, counted: Mapping[str, Sequence[_Counted]]
) -> Mapping[Fingerprint, ComputerKeyId]:
    files = sorted({record.file for group in counted.values() for record in group})
    rows = connection.execute(
        'SELECT "fingerprint", "file_key" FROM "received_file"'
        ' WHERE "state" = ? AND "file_key" IS NOT NULL'
        ' AND "fingerprint" IN (SELECT "value" FROM json_each(?))',
        (to_column(FileState.ACCEPTED), json.dumps(files)),
    ).fetchall()
    return {Fingerprint(str(file)): ComputerKeyId(str(key)) for file, key in rows}


def _waiting_records(own: OwnFile) -> Iterator[tuple[ComputerKeyId, bytes, Record]]:
    for waiting in ExchangeStore(own).files_in(FileState.WAITING_FOR_KEY):
        if waiting.key is None or waiting.content is None:
            continue
        for line in record_lines_of(waiting.content):
            try:
                record = decode_record(line)
            except ValueError:
                continue
            yield waiting.key, waiting.content, record


def _read_or_none[B: FrozenModel](model: type[B], body: str) -> B | None:
    # A body that does not read vouches for nothing, as the arrival check refuses it (D-370).
    with contextlib.suppress(ValueError):
        return model.model_validate_json(body)
    return None


def _body_or_none[B: FrozenModel](model: type[B], record: Record) -> B | None:
    # A body that does not read vouches for nothing, as the arrival check refuses it (D-370).
    with contextlib.suppress(ValueError):
        return records.read_body(model, record)
    return None
