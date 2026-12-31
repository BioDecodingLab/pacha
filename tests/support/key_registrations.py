"""Key registrations that wait on a computer, for the tests of countersigning (UC-10 V6, E30).

A new computer's first record file carries the registration of its key and waits on every other
computer until a countersignature makes the key trusted (D-954). These helpers write such a file
with the core's own writer and keep it as the exchange keeps a file that waits for its key, or
keep a record as arrived in an accepted file of a given key.
"""

import datetime as dt
import hashlib
from collections.abc import Sequence
from typing import Final

from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import ComputerKeyId, OrganisationId, PersonId
from pacha.shared_kernel.record_files import Ed25519Signer, WrittenRecordFile, write_record_file
from pacha.shared_kernel.records import Record, Verdict, encode_record
from pacha.shared_kernel.services import TrustedClock
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.domain import ComputerKey
from pacha.synchronisation.exchange_store import (
    ExchangeStore,
    FileState,
    ReadRecord,
    ReceivedFile,
)
from pacha.synchronisation.records import RecordMaker
from tests.support.record_check import ORGANISATION, first_line_for

_CHANGED: Final = "its line no longer matches the fingerprint that its author signed"


def new_key_file(
    person: PersonId, clock: TrustedClock, *, more: Sequence[Record] = ()
) -> tuple[ComputerKey, WrittenRecordFile]:
    """Make a new key and the first record file that it signs, with its registration first.

    Args:
        person: The person whose new computer makes the key.
        clock: The trusted clock, which times the key and its records.
        more: Records that follow the registration in the same file.

    Returns:
        The key, with its private part, and its file.
    """
    key = ComputerKey.create(person, clock=clock)
    registration = key.record_of(RecordMaker(clock, key.computer_key), act="make_computer_key")
    return key, record_file_of(key, [registration, *more])


def record_file_of(
    key: ComputerKey,
    records: Sequence[Record],
    *,
    organisation: OrganisationId = ORGANISATION,
    folder: str = "shared-folder",
) -> WrittenRecordFile:
    """Write a key's first record file with the records given, in their order.

    Args:
        key: The key that signs the file, with its private part.
        records: The file's records.
        organisation: The organisation that the file's first line names.
        folder: The folder that the first line names.

    Returns:
        The file.
    """
    signer = Ed25519Signer(key.private)
    lines = [encode_record(record) for record in records]
    first = first_line_for(signer, 1, None, folder)
    named = first.model_copy(update={"organisation": organisation})
    return write_record_file(named, lines, signer)


def keep_waiting(
    own: OwnFile,
    key: ComputerKey,
    file: WrittenRecordFile,
    clock: TrustedClock,
    *,
    name: str | None = None,
) -> str:
    """Keep a file in a computer's exchange rows as a file that waits for its key (UC-10 V6).

    Args:
        own: The computer's module file.
        key: The key that signed the file.
        file: The file.
        clock: The trusted clock, which dates the sight of the file.
        name: The file's name, by which the computer orders the files that wait; None for a name
            that starts with the key.

    Returns:
        The file's path in the store.
    """
    path = f"shared-folder/records/{name or key.computer_key[:16]}-0001.jsonl"
    ExchangeStore(own).note_file(
        ReceivedFile(
            path=path,
            key=key.computer_key,
            folder="shared-folder",
            number=1,
            fingerprint=None,
            state=FileState.WAITING_FOR_KEY,
            reason="this computer holds no registration of the file's key yet",
            arrived_at=None,
            seen_at=clock.now(),
            content=file.content,
        )
    )
    return path


def keep_waiting_records(
    own: OwnFile, key: ComputerKey, records: Sequence[Record], clock: TrustedClock
) -> str:
    """Write a key's first record file with the records given, and keep it as a file that waits.

    Args:
        own: The computer's module file.
        key: The key that signs the file, with its private part.
        records: The file's records, in their order.
        clock: The trusted clock, which dates the sight of the file.

    Returns:
        The file's path in the store.
    """
    return keep_waiting(own, key, record_file_of(key, records), clock)


def keep_arrived_in_file(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # Each argument is one fact of an arrival.
    own: OwnFile,
    record: Record,
    file_key: ComputerKeyId,
    *,
    arrived_at: dt.datetime | None = None,
    counts: bool = True,
    folder: str = "shared-folder",
) -> None:
    """Keep a record as arrived in an accepted file that a key signed, as the exchange keeps it.

    The trust in a countersignature reads the key that signed the file that carried it, never
    the record's envelope (D-954). A test therefore names the file's key apart from the record's.

    Args:
        own: The computer's module file.
        record: The record; ``counts`` gives its verdict.
        file_key: The key that signed the file.
        arrived_at: The file's later stamp; the record's own time by default.
        counts: Whether the record counts. A record that does not count stands for a line that
            someone changed in the cloud store, which the file still carries (UC-10 E13).
        folder: The folder that the file's first line names.
    """
    stamp = record.time if arrived_at is None else arrived_at
    digest = hashlib.sha256(f"{record.identifier} {file_key}".encode()).hexdigest()
    file = ReceivedFile(
        path=f"shared-folder/records/{file_key[:16]}-{digest[:8]}.jsonl",
        key=file_key,
        folder=folder,
        number=1,
        fingerprint=Fingerprint(digest),
        state=FileState.WAITING_FOR_STAMPS,
        reason=None,
        arrived_at=None,
        seen_at=stamp,
        content=None,
    )
    ExchangeStore(own).settle(file, [ReadRecord.read(encode_record(record))], stamp)
    # The exchange keeps each record unjudged until the arrival check of acts judges it at the
    # end of its turn (D-370). The test stands in for that judgement: a changed line's record
    # stays not counted with its reason, and any other record counts.
    verdict, reason = (Verdict.COUNTS, None) if counts else (Verdict.NOT_COUNTED, _CHANGED)
    with own.transaction() as connection:
        connection.execute(
            "UPDATE record SET verdict = ?, reason = ? WHERE id = ?",
            (to_column(verdict), reason, str(record.identifier)),
        )
