"""Read the verdicts of the Rust record-file check, and rebuild the golden file its tests share.

The check returns a list of byte strings that the module ``pacha_loops`` documents: the file's
entry, then one entry for each record, each starting with a verdict code (D-1046). Every test
that checks a file decodes the list here, so no test repeats the codes. The golden file is a
record file that the writer of the core made with a key fixed for the tests. Rust's tests read
the same bytes from ``rust/tests/fixtures``, so one writer feeds both checks of the rule. Run
``uv run python -m tests.support.record_check`` after a change of the writer to write the
fixtures again.
"""

import datetime as dt
import uuid
from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path
from typing import Final

import pacha_loops
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from pacha.shared_kernel.identifiers import OrganisationId, PersonId
from pacha.shared_kernel.record_files import (
    Ed25519Signer,
    FirstLine,
    WrittenRecordFile,
    write_record_file,
)
from pacha.shared_kernel.records import Record, encode_record
from pacha.shared_kernel.values import Fingerprint
from tests.support.records import uuid7

FIXTURES: Final = Path(__file__).resolve().parents[2] / "rust" / "tests" / "fixtures"
GOLDEN_FILE: Final = FIXTURES / "k1_record_file.jsonl"
GOLDEN_PUBLIC_KEY: Final = FIXTURES / "k1_record_file.public_key"
ORGANISATION: Final = OrganisationId(uuid.UUID("0b6e4f2a-9c1d-4e7b-8a5f-3d2c1b0a9e8f"))
# A key made of one repeated byte, which exists for the tests and signs nothing else.
_GOLDEN_SEED: Final = bytes([7]) * 32
GOLDEN_PREVIOUS: Final = Fingerprint("cd" * 32)
_FINGERPRINT_LENGTH: Final = 32


class FileVerdict(IntEnum):
    """The verdict on a whole file, by the code that starts the file's entry."""

    ACCEPTED = 0
    MALFORMED = 1
    UNSUPPORTED_FORMAT = 2
    RECORD_COUNT_DIFFERS = 3
    KEY_DIFFERS = 4
    SIGNATURE_INVALID = 5
    PREVIOUS_DIFFERS = 6


@dataclass(frozen=True, slots=True)
class CheckedRecord:
    """The verdict on one record of an accepted file.

    Attributes:
        matches: Whether the record's line hashes to its listed fingerprint.
        fingerprint: The fingerprint that the signed list gives the record.
    """

    matches: bool
    fingerprint: Fingerprint


@dataclass(frozen=True, slots=True)
class CheckedFile:
    """The verdict on a file and on each of its records.

    Attributes:
        verdict: The verdict on the file.
        fingerprint: The file's own fingerprint when it is accepted, otherwise None.
        records: The records' verdicts in file order; empty when the file is rejected.
    """

    verdict: FileVerdict
    fingerprint: Fingerprint | None
    records: tuple[CheckedRecord, ...]


def check_file(
    content: bytes, public_key: bytes, previous: Fingerprint | None = None
) -> CheckedFile:
    """Run the Rust check and decode its entries.

    Args:
        content: The file's bytes.
        public_key: The 32 bytes of the signer's public key.
        previous: The fingerprint of the file before this one in the series, or None when the
            test holds none.

    Returns:
        The verdict on the file and on each record.
    """
    entries = pacha_loops.check_record_file(
        content, public_key, b"" if previous is None else bytes.fromhex(previous)
    )
    file_entry, *record_entries = entries
    verdict = FileVerdict(file_entry[0])
    if verdict is not FileVerdict.ACCEPTED:
        assert len(entries) == 1
        assert len(file_entry) == 1
        return CheckedFile(verdict, None, ())
    assert len(file_entry) == 1 + _FINGERPRINT_LENGTH
    assert all(len(entry) == 1 + _FINGERPRINT_LENGTH for entry in record_entries)
    return CheckedFile(
        verdict,
        Fingerprint(file_entry[1:].hex()),
        tuple(
            CheckedRecord(entry[0] == 0, Fingerprint(entry[1:].hex())) for entry in record_entries
        ),
    )


def golden_signer() -> Ed25519Signer:
    """Make the signer of the golden file, whose key is the same in every run.

    Returns:
        The signer.
    """
    return Ed25519Signer(Ed25519PrivateKey.from_private_bytes(_GOLDEN_SEED))


def first_line_for(
    signer: Ed25519Signer, number: int, previous: Fingerprint | None, folder: str = "shared-folder"
) -> FirstLine:
    """Make the first line of a file that ``signer`` writes, in the organisation of the tests.

    Args:
        signer: The computer whose key signs the file.
        number: The file's place in the key's series, from 1.
        previous: The fingerprint of the file before it, or None for the first file.
        folder: The folder that holds the file.

    Returns:
        The first line.
    """
    return FirstLine(
        format=1,
        organisation=ORGANISATION,
        folder=folder,
        key=signer.key,
        number=number,
        previous=previous,
    )


def golden_written() -> WrittenRecordFile:
    """Write the golden file with the core's writer: file 2 of a series, with three answers.

    Returns:
        The file, whose content equals ``rust/tests/fixtures/k1_record_file.jsonl`` and whose
        fingerprint the golden file's check must give back.
    """
    signer = golden_signer()
    first = first_line_for(signer, 2, GOLDEN_PREVIOUS)
    lines = [encode_record(_golden_record(signer, number)) for number in range(3)]
    return write_record_file(first, lines, signer)


def _golden_record(signer: Ed25519Signer, number: int) -> Record:
    return Record(
        identifier=uuid7(0x018F_0000_0000 + number, number, number),
        type="Answer",
        version=1,
        author=PersonId(uuid.UUID("6f1c2a4e-0b7d-4c55-9a3e-2d8f1b6c7e90")),
        key=signer.key,
        time=dt.datetime(2030, 1, 7, 9, 30, number, tzinfo=dt.UTC),
        superseded_record=None,
        body={"species": "tapir", "number": number},
    )


def write_golden_fixtures() -> None:
    """Write the golden file and its public key into ``rust/tests/fixtures``."""
    FIXTURES.mkdir(parents=True, exist_ok=True)
    GOLDEN_FILE.write_bytes(golden_written().content)
    GOLDEN_PUBLIC_KEY.write_bytes(golden_signer().public_key())


if __name__ == "__main__":
    write_golden_fixtures()
