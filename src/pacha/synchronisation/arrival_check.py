"""The arrival check of a record file, as the Rust loop gives it and the exchange reads it.

Each arriving file passes the check of ``pacha_loops.check_record_file`` before any record counts
(D-1046, D-370). The loop returns a list of byte strings, and this module turns the list into a
value, so the code of the exchange never reads a verdict code. A rejected file is no error: the
file stays in the cloud store, marked rejected with its reason (UC-10 V1).

``FORMAT_READERS`` is the table of the formats that this version of PACHA reads. It holds one reader
for each format: the ``FileCheck`` that judges the files of that format, which D-1093 calls an
adapter. A file whose first line names a later format gets no verdict: a newer version of PACHA
wrote it, and the exchange leaves it unread until the update (UC-10 E6, D-592). Python reads no
more of such a file than its format number.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Annotated, Final, Protocol

import pacha_loops
from pydantic import BaseModel, ConfigDict, Field

from pacha.shared_kernel.record_files import FORMAT_VERSION
from pacha.shared_kernel.records import LINE_END
from pacha.shared_kernel.values import Fingerprint

_FINGERPRINT_BYTES: Final = 32
_ACCEPTED: Final = 0
_UNSUPPORTED_FORMAT: Final = 2
# The largest whole number that a column of SQLite holds. The exchange keeps the format of a file
# left unread in one, so a greater number, which no version of PACHA writes, reads as no format.
_LARGEST_FORMAT: Final = 2**63 - 1
# The reason of each verdict code of the file, in words for the coordinator who reads the log.
# The codes come from rust/src/record_file.rs, which docs/repository-layout.md lists.
_REASONS: Final = {
    1: "the file does not follow the form of a record file",
    _UNSUPPORTED_FORMAT: "the file's format is not one that this version of PACHA reads",
    3: "the last line lists another number of fingerprints than the file has records",
    4: "the file's first line names another key than the one that signed it",
    5: "the signature of the file does not check",
    6: "the file's first line names another previous file than the one that this computer holds",
}


@dataclass(frozen=True, slots=True)
class Checked:
    """The verdict of the arrival check on one file and on each of its records.

    Attributes:
        reason: Why the file is rejected, or None when it passed.
        fingerprint: The file's own fingerprint when it passed.
        records_match: For each record in file order, whether its line hashes to the fingerprint
            that the signed list gives it. A record that does not match may be a blanked one
            (D-953).
    """

    reason: str | None
    fingerprint: Fingerprint | None
    records_match: tuple[bool, ...]

    @property
    def accepted(self) -> bool:
        """Whether the file passed."""
        return self.reason is None


class FileCheck(Protocol):
    """Judges the bytes of a record file against the key that should have signed it."""

    def __call__(self, content: bytes, public_key: bytes, previous: Fingerprint | None) -> Checked:
        """Check one file.

        Args:
            content: The file's bytes as read from the cloud store.
            public_key: The 32 bytes of the signer's public key.
            previous: The fingerprint of the file before this one in the key's series in the
                folder, or None when this computer does not hold it.

        Returns:
            The verdict on the file and on each record.
        """


def rust_file_check(content: bytes, public_key: bytes, previous: Fingerprint | None) -> Checked:
    """Run the Rust check of a record file and read its entries (D-1046).

    Args:
        content: The file's bytes.
        public_key: The 32 bytes of the signer's public key.
        previous: The previous file's fingerprint, or None.

    Returns:
        The verdict on the file and on each record.
    """
    entries: list[bytes] = pacha_loops.check_record_file(
        content, public_key, b"" if previous is None else bytes.fromhex(previous)
    )
    file_entry, *record_entries = entries
    code = file_entry[0]
    if code != _ACCEPTED:
        return Checked(_REASONS[code], None, ())
    return Checked(
        None,
        Fingerprint(file_entry[1 : 1 + _FINGERPRINT_BYTES].hex()),
        tuple(entry[0] == _ACCEPTED for entry in record_entries),
    )


class _FormatOnly(BaseModel):
    # A later format may give its first line other fields, so this model passes over every field
    # but the number, as the Rust check does (D-1093).
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    format: Annotated[int, Field(ge=1, le=_LARGEST_FORMAT)]


def format_of(content: bytes) -> int | None:
    """Read the format number that a record file's first line names, and nothing else of the file.

    Args:
        content: The file's bytes, whole or half sent.

    Returns:
        The number, or None when the bytes hold no whole first line or it names no format.
    """
    first_line, line_end, _ = content.partition(LINE_END)
    if not line_end:
        return None
    try:
        return _FormatOnly.model_validate_json(first_line).format
    except ValueError:
        return None


@dataclass(frozen=True, slots=True)
class FormatReaders:
    """The formats of the record file that a version of PACHA reads, with one reader for each.

    Attributes:
        by_format: The reader of each format, by the number that a file's first line names; at
            least one.
    """

    by_format: Mapping[int, FileCheck]

    def __post_init__(self) -> None:
        """Copy the table and refuse one without a reader.

        Every file is compared with the highest format of the table, so an empty table would fail
        at the first file that arrives, long after the caller built it.

        Raises:
            ValueError: When the table holds no reader.
        """
        # The copy keeps a caller's later change of its own mapping out of the table.
        object.__setattr__(self, "by_format", MappingProxyType(dict(self.by_format)))
        if not self.by_format:
            message = "a version of PACHA reads at least one format of the record file"
            raise ValueError(message)

    def newer_format_of(self, content: bytes) -> int | None:
        """Give the format of a file that only a newer version of PACHA reads.

        Args:
            content: The file's bytes.

        Returns:
            The format number when it is above every format of the table, or None for any other
            file, which ``check`` judges.
        """
        number = format_of(content)
        return number if number is not None and number > max(self.by_format) else None

    def check(self, content: bytes, public_key: bytes, previous: Fingerprint | None) -> Checked:
        """Check one file with the reader of its format, as ``FileCheck`` says.

        Args:
            content: The file's bytes.
            public_key: The 32 bytes of the signer's public key.
            previous: The previous file's fingerprint, or None.

        Returns:
            The verdict of the format's reader, or a rejection when the table has none.
        """
        number = format_of(content)
        reader = None if number is None else self.by_format.get(number)
        if reader is None:
            return Checked(_REASONS[_UNSUPPORTED_FORMAT], None, ())
        return reader(content, public_key, previous)


FORMAT_READERS: Final = FormatReaders({FORMAT_VERSION: rust_file_check})
"""The formats that this version of PACHA reads.

A version that writes a new format takes two steps. It adds the format's reader here, beside every
earlier one, so no file is rewritten for the new format (D-592, D-1093). It also teaches
``file_parts`` the lines of the new format, because a reader gives the verdict alone: the exchange
takes the file's place, stamps and records from ``file_parts``, which reads the lines of format 1.
With the first step alone, PACHA rejects every file whose first or last line holds another field.

A first line with other fields also hides the file's key from every earlier version. A computer
restored to one of them would send under its old key until the update, and UC-10 E6 and E12 leave
that case open.
"""
