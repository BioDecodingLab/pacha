"""Version 1.1 of PACHA, which writes and reads a second format of the record file (UC-10 E6).

No version of PACHA has a second format yet, so the tests invent one: format 2 has the lines of
format 1 and another number in its signed first line. ``writing_format_2`` makes a computer pack
its records in that format, and ``READERS_OF_1_1`` is the table of the formats that version 1.1
reads, one reader for each (D-1093). ``after_the_update`` opens a computer's files again with that
table, as the first start of version 1.1 does. A real format may also give its first line other
fields, and ``first_lines_as_version_1_0_reads_them`` shows such a line to version 1.0.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final, Literal
from unittest.mock import patch

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from pacha.shared_kernel import services
from pacha.shared_kernel.record_files import FORMAT_VERSION, FirstLine, signed_part
from pacha.shared_kernel.records import fingerprint_of
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation import file_parts
from pacha.synchronisation.arrival_check import Checked, FormatReaders, rust_file_check
from pacha.synchronisation.file_parts import first_line_of, last_line_of, lines_of
from tests.support.exchange_world import Computer, World, back_up

FORMAT_2: Final = FORMAT_VERSION + 1
"""The format that version 1.1 writes, the first one that version 1.0 cannot read."""


@contextmanager
def writing_format_2() -> Iterator[None]:
    """Make every record file packed inside the with block one of format 2, signed as such."""
    with patch.object(services, "FORMAT_VERSION", FORMAT_2):
        yield


class _FirstLineOf1(FirstLine):
    # Every other number fails, as a line with an unknown field would.
    format: Literal[1]


@contextmanager
def first_lines_as_version_1_0_reads_them() -> Iterator[None]:
    """Make the first line of a file of format 2 unreadable inside the with block.

    Version 1.0 knows the fields of format 1 alone, so a first line with another field tells it
    neither the key nor the number of the file. The invented format 2 keeps the fields of format 1,
    and the block refuses its number instead.
    """
    with patch.object(file_parts, "FirstLine", _FirstLineOf1):
        yield


def check_format_2(content: bytes, public_key: bytes, previous: Fingerprint | None) -> Checked:
    """Check a file of format 2, in place of the Rust reader that version 1.1 would add.

    Args:
        content: The file's bytes.
        public_key: The 32 bytes of the signer's public key.
        previous: The previous file's fingerprint, or None.

    Returns:
        The verdict on the signature, on the file's place in its series and on each record.
    """
    first_line, *records, _ = lines_of(content)
    last = last_line_of(content)
    signed = signed_part(first_line, last.fingerprints)
    try:
        Ed25519PublicKey.from_public_bytes(public_key).verify(bytes.fromhex(last.signature), signed)
    except InvalidSignature:
        return Checked("the signature of the file of format 2 does not check", None, ())
    if previous is not None and first_line_of(content).previous != previous:
        return Checked("the file of format 2 names another previous file", None, ())
    matches = tuple(
        fingerprint_of(line) == listed
        for line, listed in zip(records, last.fingerprints, strict=True)
    )
    return Checked(None, fingerprint_of(signed), matches)


READERS_OF_1_1: Final = FormatReaders({FORMAT_VERSION: rust_file_check, FORMAT_2: check_format_2})
"""The formats that version 1.1 reads: the earlier one, which stays, and its own."""


def after_the_update(world: World, computer: Computer) -> Computer:
    """Start version 1.1 over a computer's files, with its key, its outbox and its rows.

    Args:
        world: The world of the computer.
        computer: The computer as version 1.0 left it, which the test uses no more.

    Returns:
        The same computer under version 1.1.
    """
    name = f"{computer.name}-1.1"
    files = back_up(computer, Path(world.root) / f"{name}-files")
    return world.computer(
        name, signer=computer.signer, backup=files, readers=READERS_OF_1_1, author=computer.author
    )
