"""The computer keys that the chain of trust makes trusted, and the registrations that wait.

Trust starts from the first key of the organisation's founding record. Every other key counts
only once a coordinator's computer countersigns its registration, never because a storage
account wrote it (D-954). When no coordinator's computer is left, her spare key countersigns her
new key through the recovery code (D-1004). Until then the files of a new key wait, unapplied,
and the registration inside them is the one that a coordinator's computer reads (UC-10 V6).

A key's holder is the person whom the record that made the key trusted names: the founding
record for the founder's first key, and the countersignature for every other key. A key's own
registration never names its holder, since the person who holds the key writes it.

On a network drive nothing shows who wrote a file, so a coordinator confirms each first sign-up
before her computer countersigns its key (UC-44 E2.4, D-1003). ``waiting_sign_ups`` gives the
sign-ups that she can confirm, each with the one key that counts as the person's first (D-1114).
"""

import contextlib
import datetime as dt
import json
import sqlite3
import uuid
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Self

from pacha.shared_kernel.bus import WaitingRecord
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.record_files import computer_key_of
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation import records
from pacha.synchronisation.act_check import KeyHolders
from pacha.synchronisation.arrival_check import FORMAT_READERS, FileCheck
from pacha.synchronisation.domain import (
    ComputerKey,
    SpareKey,
    points_beyond_sign_up,
    spare_signature_holds,
)
from pacha.synchronisation.exchange_parts import SigningKeys
from pacha.synchronisation.exchange_store import ExchangeStore, FileState, ReadRecord
from pacha.synchronisation.file_parts import SHORTEST_RECORD_LINE, last_line_of, record_lines_of
from pacha.synchronisation.ports import FileCopy, StampChecker
from pacha.synchronisation.stamps import arrival_of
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


@dataclass(frozen=True, slots=True)
class WaitingKey:
    """A new key that waits on this computer, with each file that registers it for one person.

    Attributes:
        registration: The one registration under which a coordinator's computer answers the key.
        copies: Every waiting file that registers the key for the person of ``registration``.
            Anyone who writes in the folder can put a copy beside the first file (D-1114).
    """

    registration: WaitingRegistration
    copies: Sequence[FileCopy]


@dataclass(frozen=True, slots=True)
class KeyTrust:
    """What the founding record and the coordinators' counted answers say of each key (D-954).

    Attributes:
        trusted: The person who holds each key that counts, under the key's fingerprint.
        refused: The person whom the registration of each refused key named, under the key's
            fingerprint. The founder's first key needs no answer, so no refusal lists it.
    """

    trusted: Mapping[ComputerKeyId, PersonId]
    refused: Mapping[ComputerKeyId, PersonId]

    @classmethod
    def read(cls, own: OwnFile) -> Self:
        """Follow the chain of trust in the module's own file.

        Args:
            own: The module's own file, which holds the arrived records.

        Returns:
            The keys that count and the refused ones; none before the founding record arrives.
        """
        chain = _Chain.read(own.connection)
        refusals = {key: who for key, who in chain.refused.items() if key not in chain.founder}
        trusted = {key: who for key, who in chain.holders.items() if key not in refusals}
        return cls(trusted, refusals)


@dataclass(frozen=True, slots=True)
class WaitingSignUp:
    """A first sign-up on a network drive, whose file waits for the stamp of its key.

    Attributes:
        person: The person who signed up.
        key: The key of the computer that she signed up on, by its full fingerprint.
        record: The ``Person`` record that she wrote, with the fingerprint of its line.
    """

    person: PersonId
    key: ComputerKeyId
    record: WaitingRecord


def waiting_registrations(
    own: OwnFile, check: FileCheck = FORMAT_READERS.check
) -> Mapping[ComputerKeyId, WaitingRegistration]:
    """List the key registrations that wait on this computer, by key.

    The commands that answer a registration take it from this list (P2 of the contract of
    countersign_key_registration). A registration counts as waiting when a file of its own key
    carries it and the file checks against the public part that the registration gives. A line
    that someone changed in a copy of the file gives none (UC-10 E13). Such a file proves only
    that its writer holds the key; whose key it is stays for the countersigning check (UC-10
    E15).

    Args:
        own: The module's own file.
        check: The arrival check of a record file, whatever its format (D-1046, D-1093).

    Returns:
        Each waiting registration under its key's fingerprint.
    """
    return _listed(_new_key_files(own, check))


def waiting_keys(
    own: OwnFile, check: FileCheck = FORMAT_READERS.check
) -> Mapping[ComputerKeyId, WaitingKey]:
    """List each new key that waits on this computer with the files that register it.

    Args:
        own: The module's own file.
        check: The arrival check of a record file, whatever its format (D-1046, D-1093).

    Returns:
        Each key of ``waiting_registrations`` under its fingerprint, a refused one included. The
        copies stand in the order of their paths, so no order of arrival changes the list.
    """
    files = list(_new_key_files(own, check))
    listed = _listed(files)
    copies: dict[ComputerKeyId, list[FileCopy]] = {key: [] for key in listed}
    for file in files:
        person = listed[file.key].body.person
        if any(registration.body.person == person for registration in file.registrations):
            copies[file.key].append(file.copy)
    return {key: WaitingKey(listed[key], tuple(held)) for key, held in copies.items()}


def granted_people(own: OwnFile) -> frozenset[PersonId]:
    """List the people to whom a counted record gives a role.

    Args:
        own: The module's own file.

    Returns:
        The people, whether or not the role is still in force. A grant that waits in the outbox,
        or in a file without its stamps, names nobody here (D-597).
    """
    grants = _counted_bodies(own, records.ROLE_GRANT, records.RoleGrantBody)
    return frozenset(grant.person for grant in grants)


def waiting_sign_ups(
    own: OwnFile, stamps: StampChecker, check: FileCheck = FORMAT_READERS.check
) -> Sequence[WaitingSignUp]:
    """List the first sign-ups that wait on this computer, at most one for each person (D-1114).

    A file holds a sign-up when it carries the registration of its own key beside the ``Person``
    record that the same person wrote about herself. A command that adds a computer names itself
    in the registration, so its key is a later one and gives no sign-up. Neither does a key that
    a coordinator refused (UC-10 E15), nor a file that claims a person whom this computer knows:
    a sign-up on a network drive always takes a new identifier, so that file is a forgery.

    When two keys claim one person, one of the two files is a forgery, whose author read her
    identifier in her file. PACHA gets a file's stamps before it sends the file, so the forgery
    arrived later, and the sign-up that arrived first is given. While one of the files lacks two
    valid stamps, nothing proves the order, so neither is given.

    Args:
        own: The module's own file.
        stamps: The check of a notary's stamp, which gives the arrival of a file (D-371).
        check: The arrival check of a record file, whatever its format (D-1046, D-1093).

    Returns:
        The sign-ups, in the order of their files' paths.
    """
    files = list(_new_key_files(own, check))
    listed = _listed(files)
    found = [
        (file, sign_up)
        for file in files
        if (sign_up := _sign_up_in(file, listed[file.key])) is not None
    ]
    # The chain of trust and the people take a read of the record table each, which an exchange
    # without a waiting sign-up saves (QA-4).
    if not found:
        return ()
    refused_keys = _Chain.read(own.connection).refused
    known = _known_people(own)
    claims: dict[PersonId, list[tuple[_NewKeyFile, WaitingSignUp]]] = {}
    for file, sign_up in found:
        if sign_up.key not in refused_keys and sign_up.person not in known:
            claims.setdefault(sign_up.person, []).append((file, sign_up))
    firsts = (_first_to_arrive(rivals, stamps) for rivals in claims.values())
    return tuple(sign_up for sign_up in firsts if sign_up is not None)


def waiting_person_records(own: OwnFile) -> Sequence[WaitingRecord]:
    """List every ``Person`` record of the files that wait for their key, whoever wrote it.

    Args:
        own: The module's own file.

    Returns:
        The records, each with the fingerprint of its line. No check has passed them, so they
        serve only to name what a module may have applied before (D-370).
    """
    return [
        WaitingRecord(read.record, read.fingerprint)
        for read in _records_in(own, FileState.WAITING_FOR_KEY)
        if read.record.type == records.PERSON
    ]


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


@dataclass(frozen=True, slots=True)
class _NewKeyFile:
    """A file that waits for its key and passes its check with the key that it registers.

    Attributes:
        key: The key that signed the file.
        copy: The file's path and bytes.
        fingerprint: The file's fingerprint, which the notaries stamped.
        stamps: The stamps of the file's last line.
        records: The records of the file, without a line that someone changed after its author
            signed the file (UC-10 E13).
        registrations: The registrations of the key among those records, one at least.
    """

    key: ComputerKeyId
    copy: FileCopy
    fingerprint: Fingerprint
    stamps: Sequence[str]
    records: Sequence[ReadRecord]
    registrations: Sequence[WaitingRegistration]


def _new_key_files(own: OwnFile, check: FileCheck) -> Iterator[_NewKeyFile]:
    for key, copy in _files_in(own, FileState.WAITING_FOR_KEY):
        content = copy.content
        lines = _read_lines(content)
        named = _registrations_of(key, [read for read in lines if read is not None])
        if not named:
            continue
        checked = check(content, bytes.fromhex(named[0].body.public_key), None)
        if not checked.accepted or checked.fingerprint is None:
            continue
        # The signature covers the list of the lines' fingerprints, so a file with a changed line
        # still passes, and only the comparison of each line shows the change (D-581, D-953).
        signed = [
            read
            for read, matches in zip(lines, checked.records_match, strict=True)
            if matches and read is not None
        ]
        registrations = _registrations_of(key, signed)
        if registrations:
            stamps = last_line_of(content).stamps
            yield _NewKeyFile(key, copy, checked.fingerprint, stamps, signed, registrations)


def _registrations_of(
    key: ComputerKeyId, reads: Sequence[ReadRecord]
) -> Sequence[WaitingRegistration]:
    """Give the registrations among a file's records that name the key and its public part."""
    found: list[WaitingRegistration] = []
    for read in reads:
        if read.record.type != records.COMPUTER_KEY_REGISTRATION:
            continue
        body = _body_or_none(records.ComputerKeyRegistrationBody, read.record)
        if (
            body is not None
            and body.computer_key == key
            and computer_key_of(bytes.fromhex(body.public_key)) == key
        ):
            found.append(WaitingRegistration(read.record, body))
    return found


def _listed(files: Iterable[_NewKeyFile]) -> Mapping[ComputerKeyId, WaitingRegistration]:
    # A key has one registration here, so a coordinator's answer to the key always concerns the
    # person of that registration (P2 of the contract of countersign_key_registration).
    return {file.key: file.registrations[-1] for file in files}


def _sign_up_in(file: _NewKeyFile, listed: WaitingRegistration) -> WaitingSignUp | None:
    """Give the sign-up that a file holds, or None when it holds none.

    ``listed`` is the one registration under which a coordinator's computer answers the file's
    key. The holder of a key can register two people with it, in two files. A file that carries
    another registration than the listed one therefore gives nothing, or the coordinator would
    confirm one person and her computer would countersign the key for the other (D-954).
    """
    person = listed.body.person
    if listed.body.act is not None or listed not in file.registrations:
        return None
    for read in file.records:
        record = read.record
        if (
            record.type == records.PERSON
            and record.author == person
            # The record must be about herself. The arrival check also refuses a person without a
            # role who sets more than her display name and her language, such as a specialty, so
            # no list shows her here (D-370).
            and not points_beyond_sign_up(record, person)
            and _body_or_none(records.PersonBody, record) is not None
        ):
            return WaitingSignUp(person, file.key, WaitingRecord(record, read.fingerprint))
    return None


def _first_to_arrive(
    rivals: Sequence[tuple[_NewKeyFile, WaitingSignUp]], stamps: StampChecker
) -> WaitingSignUp | None:
    """Give the sign-up of the key whose file arrived first among those that claim one person."""
    sign_ups = {sign_up.key: sign_up for _, sign_up in rivals}
    if len(sign_ups) == 1:
        return next(iter(sign_ups.values()))
    arrivals: dict[ComputerKeyId, dt.datetime] = {}
    for file, sign_up in rivals:
        # Only the stamps inside the file count. Those that her next file may carry are later
        # than her file, and a forger can stamp his own file before she gets them (D-597).
        arrival = arrival_of(stamps, file.fingerprint, file.stamps)
        if arrival is not None:
            # Anyone may put a copy of a file beside it, without its stamps or with later ones,
            # so a key's earliest arrival counts and a copy never delays it (UC-10 E17).
            arrivals[sign_up.key] = min(arrival, arrivals.get(sign_up.key, arrival))
    if arrivals.keys() != sign_ups.keys():
        return None
    first = min(arrivals.values())
    earliest = [key for key, arrival in arrivals.items() if arrival == first]
    # Two files stamped at one instant prove no order either.
    return sign_ups[earliest[0]] if len(earliest) == 1 else None


type _NamingBody = records.PersonBody | records.PersonRemovalBody

_NAMING_BODIES: Final[Mapping[str, type[_NamingBody]]] = MappingProxyType(
    {records.PERSON: records.PersonBody, records.PERSON_REMOVAL: records.PersonRemovalBody}
)


def _known_people(own: OwnFile) -> frozenset[PersonId]:
    """List the people whom a record creates or removes, so that no sign-up may claim them.

    The record that creates a person always names a language. A coordinator's later change names
    none, so the specialty that she gives a sign-up leaves the sign-up to stand until her stamp.
    A record counts here too while its file waits only for its notary stamps, since its key is
    already trusted and a forger can read the file (D-597).
    """
    bodies: list[_NamingBody | None] = [*_counted_bodies(own, records.PERSON, records.PersonBody)]
    bodies += [
        _body_or_none(_NAMING_BODIES[read.record.type], read.record)
        for read in _records_in(own, FileState.WAITING_FOR_STAMPS)
        if read.record.type in _NAMING_BODIES
    ]
    named = {
        body.person
        for body in bodies
        if isinstance(body, records.PersonRemovalBody)
        or (body is not None and body.language is not None)
    }
    # The table holds each removal that counts. It also holds the one that a coordinator just made
    # here, whose record still waits in the outbox (D-1091).
    removed = own.connection.execute('SELECT "id" FROM "person_removal"').fetchall()
    return frozenset(named | {PersonId(uuid.UUID(str(person))) for (person,) in removed})


def _counted_bodies[B: FrozenModel](own: OwnFile, record_type: str, model: type[B]) -> list[B]:
    """Read the body of each counted record of a type, without those that do not read."""
    rows = own.connection.execute(
        'SELECT "body" FROM "record" WHERE "verdict" = ? AND "type" = ?',
        (to_column(Verdict.COUNTS), record_type),
    ).fetchall()
    read = (_read_or_none(model, str(body)) for (body,) in rows)
    return [body for body in read if body is not None]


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
        refused: The keys that a coordinator's counted refusal names, each with the person whom
            the refused registration named.
    """

    founder: Mapping[ComputerKeyId, bytes]
    spares: Mapping[ComputerKeyId, SpareKey]
    holders: Mapping[ComputerKeyId, PersonId]
    vouched: Mapping[ComputerKeyId, bytes]
    refused: Mapping[ComputerKeyId, PersonId]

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
        refused_keys = {
            rejection.computer_key: rejection.person
            for record, rejection in refusals
            if signers.by_a_coordinator(record, rejection.signed_by)
        }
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
    for read in _records_in(own, FileState.WAITING_FOR_KEY):
        if read.record.type != records.COUNTERSIGNATURE:
            continue
        countersignature = _body_or_none(records.CountersignatureBody, read.record)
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


def _records_in(own: OwnFile, state: FileState) -> Iterator[ReadRecord]:
    for _, copy in _files_in(own, state):
        yield from (read for read in _read_lines(copy.content) if read is not None)


def _files_in(own: OwnFile, state: FileState) -> Iterator[tuple[ComputerKeyId, FileCopy]]:
    for file in ExchangeStore(own).files_in(state):
        if file.key is not None and file.content is not None:
            yield file.key, FileCopy(file.path, file.content)


def _read_lines(content: bytes) -> Sequence[ReadRecord | None]:
    """Read each record line of a file, with None in the place of a line that is no record.

    The file's check answers for each line by its place. A line left out here would therefore stop
    the comparison in ``_new_key_files``, and one member's file with such a line would empty the
    list of every coordinator (UC-44 E2.4).
    """
    return [_read_line(line) for line in record_lines_of(content)]


def _read_line(line: bytes) -> ReadRecord | None:
    # Each exchange reads a file that waits for its key once for each module, so a file of
    # millions of lines too short for a record must cost no call to the reader (RF-5 in
    # docs/security/threat-model.md).
    if len(line) < SHORTEST_RECORD_LINE:
        return None
    with contextlib.suppress(ValueError):
        return ReadRecord.read(line)
    return None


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
