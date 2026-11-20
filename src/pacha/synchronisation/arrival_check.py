"""The arrival check of a record file, as the Rust loop gives it and the exchange reads it.

Each arriving file passes the check of ``pacha_loops.check_record_file`` before any record counts
(D-1046, D-370). The loop returns a list of byte strings, and this module turns the list into a
value, so the code of the exchange never reads a verdict code. A rejected file is no error: the
file stays in the cloud store, marked rejected with its reason (UC-10 V1).
"""

from dataclasses import dataclass
from typing import Final, Protocol

import pacha_loops

from pacha.shared_kernel.values import Fingerprint

_FINGERPRINT_BYTES: Final = 32
_ACCEPTED: Final = 0
# The reason of each verdict code of the file, in words for the coordinator who reads the log.
# The codes come from rust/src/record_file.rs, which docs/repository-layout.md lists.
_REASONS: Final = {
    1: "the file does not follow the form of a record file",
    2: "the file's format is not one that this version of PACHA reads",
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
