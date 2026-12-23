"""The file that keeps a person's unsent answers once she loses her access (D-769, D-929).

Her PACHA deletes the organisation's whole local copy then, the outbox included, so it first saves
her unsent answers in a file that she can give a coordinator (UC-36 main-update.2). No PACHA reads
the file in this version.

The file keeps the form of a record file where it fits (D-581). It is JSON Lines, and its three
parts are the following:

1. A first line, ``UnsentAnswersHead``, which names the form, the organisation, this computer's
   key and the time.
2. One line per answer or behaviour span, in the order she gave them. A line that every member may
   read stays as the outbox stored it, byte for byte (D-1092). An answer to a restricted field, or
   a span of such an answer, is a ``LockedAnswer``, which only a coordinator's computer opens
   (rule 25 of D-993). A field whose readers this computer does not know counts as restricted.
3. A last line, ``UnsentAnswersEnd``, with the Ed25519 signature of this computer's key over every
   byte before that line. A record file's signature covers fingerprints, so that a coordinator can
   blank a record later (D-953). Nobody blanks this file, so its signature covers the bytes.
"""

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Final, Literal, Protocol

from pydantic import AwareDatetime, Field

from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import ComputerKeyId, OrganisationId
from pacha.shared_kernel.record_files import RecordSigner
from pacha.shared_kernel.records import LINE_END, KeyFingerprint, Record, decode_record
from pacha.shared_kernel.services import RecordOutbox, TrustedClock
from pacha.synchronisation.answer_lock import LockingKey, lock
from pacha.synchronisation.exchange_parts import SigningKeys, ThisComputer
from pacha.synchronisation.exchange_sources import this_computer
from pacha.synchronisation.key_trust import ChainHolders
from pacha.synchronisation.ports import DocumentsFolder, SecretStore
from pacha.synchronisation.restricted_fields import AnsweredFieldsSource, every_member_reads
from pacha.synchronisation.store import MembershipRows

UNSENT_ANSWERS_FORMAT: Final = 1
"""The form of the file that this version writes; a later form raises the number (D-1093)."""
_SIGNATURE_HEX: Final = r"^[0-9a-f]{128}$"
# The name is a text that she reads in her Documents folder, so it is in Spanish and says «por
# enviar», as the screens call the records that wait (D-1063).
_FILE_NAME: Final = "PACHA - respuestas por enviar {day}.jsonl"


class NoCoordinatorKeyError(Exception):
    """This computer knows no coordinator's key that counts, so it cannot lock an answer."""


class NoSigningKeyError(Exception):
    """This computer holds no key of its own that counts, so it cannot sign the file."""


class UnsentAnswersHead(FrozenModel):
    """The first line of the file.

    Attributes:
        kind: What the file is, which tells it from a record file.
        format: The version of the file's form.
        organisation: The organisation that the answers belong to.
        key: The key of the computer that signs the file, by its full fingerprint.
        saved_at: When PACHA saved the file, by the trusted clock (D-371).
    """

    kind: Literal["unsent answers"] = "unsent answers"
    format: Annotated[int, Field(ge=1)] = UNSENT_ANSWERS_FORMAT
    organisation: OrganisationId
    key: KeyFingerprint
    saved_at: AwareDatetime


class UnsentAnswersEnd(FrozenModel):
    """The last line of the file.

    Attributes:
        signature: The Ed25519 signature of every byte before this line, in lower-case hexadecimal.
    """

    signature: Annotated[str, Field(pattern=_SIGNATURE_HEX)]


class LostAccess(Protocol):
    """Holds the one rule of lost access, as the kernel's ``ComputerView`` does (C12 of D-1066)."""

    def has_lost_access(self, key: ComputerKeyId) -> bool:
        """Tell whether the person of this computer has lost her access.

        Args:
            key: This computer's key, by its full fingerprint.

        Returns:
            True while she is deleted or inactive, or while the storage refuses this computer the
            shared folder.
        """


@dataclass(frozen=True, slots=True)
class UnsentAnswerParts:  # pylint: disable=too-many-instance-attributes  # One field per part the file is made from.
    """What the file of unsent answers is made from.

    Attributes:
        own: The module's own file, which lists the coordinators and their keys.
        outbox: The records that wait to be sent.
        secrets: The secure store, whose key signs the file (D-885).
        access: The rule of lost access.
        answer_types: The types of the records that hold an answer or a part of one, which
            Annotation lists and the composition hands over (C13 and C14 of D-1066).
        fields: The readers of each field and the field of each answer, from Annotation's file
            (D-1057).
        keys: The trusted public keys of the organisation's computers.
        clock: The trusted clock (D-371).
        documents: The person's Documents folder.
    """

    own: OwnFile
    outbox: RecordOutbox
    secrets: SecretStore
    access: LostAccess
    answer_types: frozenset[str]
    fields: AnsweredFieldsSource
    keys: SigningKeys
    clock: TrustedClock
    documents: DocumentsFolder


class UnsentAnswers:
    """Saves the unsent answers of a person who lost her access, before the local copy goes."""

    def __init__(self, parts: UnsentAnswerParts) -> None:
        """Keep the parts that the file is made from.

        Args:
            parts: The parts.
        """
        self._parts = parts

    def save(self) -> Path | None:
        """Save her unsent answers in a new file, once she has lost her access.

        Every call writes a file while an answer waits, so a caller that then deletes the outbox
        must remember that it saved one.

        Returns:
            Where the file is; None while she has her access, and when no answer waits.

        Raises:
            NoSigningKeyError: When answers wait and this computer's own key was revoked, or its
                private part is gone. Nothing is saved, so the outbox must stay.
            NoCoordinatorKeyError: When an answer to a restricted field waits and this computer
                knows no coordinator's key that counts. Nothing is saved.
            TimeSourceError: When the clock states no time, so nobody's role can be judged (D-371).
            SecretStoreError: When the secure store refuses to answer.
            OSError: When the Documents folder does not take the file.
        """
        parts = self._parts
        waiting = self._waiting_answers()
        # The keys that made the waiting answers name her, even once this computer's key was
        # revoked or is gone, and then ``this_computer`` names nobody.
        keys = {record.key for _, record in waiting}
        if not any(parts.access.has_lost_access(key) for key in keys):
            return None
        computer = this_computer(parts.own, parts.secrets)
        if computer is None:
            message = "this computer holds no key of its own that counts, to sign the answers"
            raise NoSigningKeyError(message)
        now = parts.clock.now()
        content = self._written(computer, waiting, now)
        # She reads the name on her own computer, so the day is the one of her calendar.
        return parts.documents.keep_new(_FILE_NAME.format(day=now.astimezone().date()), content)

    def _waiting_answers(self) -> list[tuple[bytes, Record]]:
        """List each waiting answer with its line, in the order she gave them.

        The outbox is read whole and not by folder, since a person without a role in force reads
        the shared folder alone, and her answers to restricted fields wait for another one (D-354).
        """
        waiting = ((line, decode_record(line)) for line in self._parts.outbox.every_line())
        return [(line, record) for line, record in waiting if self._is_answer(record)]

    def _is_answer(self, record: Record) -> bool:
        # A coordinator's blanking has the type of the answer that it blanks and holds no answer
        # (D-953).
        return record.type in self._parts.answer_types and record.body.get("blanked") is not True

    def _written(
        self,
        computer: ThisComputer,
        waiting: Sequence[tuple[bytes, Record]],
        now: dt.datetime,
    ) -> bytes:
        parts = self._parts
        to_lock = {line for line, given in waiting if not every_member_reads(given, parts.fields)}
        keys = coordinators_keys(parts.own, parts.keys, now) if to_lock else ()
        if to_lock and not keys:
            message = "this computer knows no coordinator's key that counts, to lock the answers"
            raise NoCoordinatorKeyError(message)
        head = UnsentAnswersHead(organisation=computer.organisation, key=computer.key, saved_at=now)
        lines = [
            lock(line, keys).model_dump_json().encode() if line in to_lock else line
            for line, _ in waiting
        ]
        return signed_file(head, lines, parts.secrets.signer_of(computer.key))


def coordinators_keys(
    own: OwnFile, trusted: SigningKeys, at: dt.datetime
) -> tuple[LockingKey, ...]:
    """List the keys of the coordinators' computers that count, as this computer knows them.

    A key counts when a countersignature or the founding made it trusted, its registration has
    arrived here and nobody revoked or refused it (D-357, D-600, D-954). Its holder must be an
    active person who holds the coordinator role: setting a coordinator inactive withdraws every
    folder from her, so she may not open the answers either.

    Args:
        own: The module's own file.
        trusted: The trusted public keys.
        at: The instant at which the role must hold.

    Returns:
        The keys, in the order of their fingerprints.
    """
    rows = MembershipRows(own.connection)
    coordinators = {person.id for person in rows.active_coordinators(at)}
    registered = rows.people_with_keys()
    found: list[LockingKey] = []
    for key, holder in sorted(ChainHolders(own).holders().items()):
        if holder not in coordinators or (holder, key) not in registered:
            continue
        public_key = trusted.public_key_of(key)
        if public_key is not None:
            found.append(LockingKey(key, public_key))
    return tuple(found)


def signed_file(head: UnsentAnswersHead, lines: Sequence[bytes], signer: RecordSigner) -> bytes:
    """Write the file in memory: its first line, the answers and the signature over both.

    Args:
        head: The first line, which names the signer's key.
        lines: The answers' lines, open or locked, without their line ends.
        signer: This computer's key.

    Returns:
        The whole file, each line ended by a line feed.
    """
    signed = b"".join(part + LINE_END for part in (head.model_dump_json().encode(), *lines))
    end = UnsentAnswersEnd(signature=signer.sign(signed).hex())
    return signed + end.model_dump_json().encode() + LINE_END
