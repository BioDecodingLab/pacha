"""The record file: how a computer writes its records, signs them and keeps the file whole on disk.

A record file is JSON Lines with three parts (D-581):

1. A signed first line: the format version, the organisation, the folder, the computer's key, the
   file's number in that computer's series in the folder, and the fingerprint of its previous
   file there.
2. The records, one line each, as the outbox wrote them (D-580, D-1092).
3. A last line with the fingerprints of those records, the computer key's Ed25519 signature and,
   once task S2 adds them, the two notaries' RFC 3161 stamps.

The signature covers the first line as written and the list of record fingerprints, so a record
whose body a coordinator blanks keeps the file's signature valid (D-953). The SHA-256 of the same
bytes is the file's fingerprint, which the next file of the series names (D-581). The Rust check
of each arriving file reads this form (D-1046); Python keeps no copy of that check.
"""

import hashlib
import os
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Final, Protocol, Self

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from pydantic import Field, model_validator

from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import ComputerKeyId, OrganisationId
from pacha.shared_kernel.records import LINE_END, SHA256_HEX, KeyFingerprint, fingerprint_of
from pacha.shared_kernel.values import Fingerprint

# The form of the record file that this version of PACHA writes. A later form raises the number,
# and Synchronisation and membership keeps one reader per earlier form (D-1093).
FORMAT_VERSION: Final = 1
# A file being written carries this suffix until it is whole on disk; a power cut leaves at most
# such a file, never a half-written record file under its own name (D-577).
PARTIAL_SUFFIX: Final = ".partial"
_SIGNATURE_HEX: Final = r"^[0-9a-f]{128}$"

type FingerprintText = Annotated[Fingerprint, Field(pattern=SHA256_HEX)]


class FirstLine(FrozenModel):
    """The signed first line of a record file, which places the file in its computer's series.

    Every computer reads a file's computer and number from this line, never from the file's name
    or folder (UC-10 E21). The first file of a series names no previous file, and every later one
    names the fingerprint of the file before it, so a missing or repeated file shows at once
    (D-581).

    Attributes:
        format: The version of the record file's form.
        organisation: The organisation whose folder holds the file.
        folder: The folder, by its name inside «PACHA · name», such as ``shared``. Every computer
            gives the folder this name, whatever path leads it there (UC-10 E22).
        key: The computer's key, by its full fingerprint.
        number: The file's place in the computer's series in this folder, from 1.
        previous: The fingerprint of the file before it in the series, or None for the first.
    """

    format: Annotated[int, Field(ge=1)]
    organisation: OrganisationId
    folder: Annotated[str, Field(min_length=1)]
    key: KeyFingerprint
    number: Annotated[int, Field(ge=1)]
    previous: FingerprintText | None

    @model_validator(mode="after")
    def _continues_its_series(self) -> Self:
        if (self.previous is None) != (self.number == 1):
            message = "only the first file of a series, number 1, names no previous file"
            raise ValueError(message)
        return self


class LastLine(FrozenModel):
    """The last line of a record file: the record fingerprints, the signature and the stamps.

    Attributes:
        fingerprints: The fingerprint of each record line, in file order (D-1092).
        signature: The Ed25519 signature of the signed part, in lower-case hexadecimal.
        stamps: The notaries' RFC 3161 stamps over the file's fingerprint; empty until task S2
            adds them (D-597).
    """

    fingerprints: Annotated[tuple[FingerprintText, ...], Field(min_length=1)]
    signature: Annotated[str, Field(pattern=_SIGNATURE_HEX)]
    stamps: tuple[str, ...]


class RecordSigner(Protocol):
    """Signs with this computer's key, which the operating system's secure store keeps (D-885).

    The protocol hides the secure store, so a test signs with a key made for it (C12 of D-1066).
    """

    @property
    def key(self) -> ComputerKeyId:
        """The full fingerprint of the key that signs."""

    def public_key(self) -> bytes:
        """Give the 32 bytes of the public key, which checks this signer's signatures.

        Returns:
            The raw public key.
        """

    def sign(self, message: bytes) -> bytes:
        """Sign a message with the computer's private key.

        Args:
            message: The bytes to sign.

        Returns:
            The 64 bytes of the Ed25519 signature.
        """


@dataclass(frozen=True, slots=True)
class Ed25519Signer:
    """Signs with an Ed25519 private key through the library cryptography (D-581, D-1050).

    The adapter of the secure store hands the computer's private key to this class; the key
    never leaves memory through it.

    Attributes:
        private: The computer's private key, which holds its public key too.
    """

    private: Ed25519PrivateKey

    @property
    def key(self) -> ComputerKeyId:
        """The full fingerprint of the key: the SHA-256 of its 32-byte public key."""
        return computer_key_of(self.public_key())

    def public_key(self) -> bytes:
        """Give the 32 bytes of the public key, which every computer uses to check a signature.

        Returns:
            The raw public key.
        """
        return self.private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)

    def sign(self, message: bytes) -> bytes:
        """Sign a message with the private key.

        Args:
            message: The bytes to sign.

        Returns:
            The 64 bytes of the signature; Ed25519 gives the same signature for the same message.
        """
        return self.private.sign(message)


@dataclass(frozen=True, slots=True)
class WrittenRecordFile:
    """The bytes of a record file and the file's fingerprint.

    Attributes:
        content: The whole file, each line ended by a line feed.
        fingerprint: The SHA-256 of the signed part, which the next file of the series names.
    """

    content: bytes
    fingerprint: Fingerprint


def computer_key_of(public_key: bytes) -> ComputerKeyId:
    """Name a computer's key by its full fingerprint, the SHA-256 of its raw public key (D-580).

    Args:
        public_key: The 32 bytes of the Ed25519 public key.

    Returns:
        The key's full fingerprint, in lower-case hexadecimal.
    """
    return ComputerKeyId(hashlib.sha256(public_key).hexdigest())


def signed_part(first_line: bytes, fingerprints: Sequence[Fingerprint]) -> bytes:
    """Join what the signature covers: the first line as written, then each record fingerprint.

    A line feed separates the parts, so the bytes of the first line run up to the first line
    feed and each fingerprint follows as 64 ASCII characters (D-581, D-953).

    Args:
        first_line: The first line of the file as written, without its line end.
        fingerprints: The fingerprint of each record, in file order.

    Returns:
        The bytes that the computer's key signs and whose SHA-256 is the file's fingerprint.
    """
    return LINE_END.join(
        [first_line, *(fingerprint.encode("ascii") for fingerprint in fingerprints)]
    )


def write_record_file(
    first: FirstLine, lines: Sequence[bytes], signer: RecordSigner
) -> WrittenRecordFile:
    """Write a record file in memory: its first line, the records' lines and its signed last line.

    The record lines go into the file byte for byte as given, so each keeps the fingerprint
    that the outbox computed (D-1092). Ed25519 signs the same bytes alike every time, so the same
    file written twice gives the same content.

    Args:
        first: The first line, which names the signer's key.
        lines: The records' lines as written, in order, without their line ends.
        signer: This computer's key.

    Returns:
        The file's content and fingerprint.

    Raises:
        ValueError: When no line is given, a line holds a line end, or the first line names
            another key than the signer's.
    """
    if not lines:
        message = "a record file holds at least one record"
        raise ValueError(message)
    if any(LINE_END in line for line in lines):
        message = "a record's line comes without its line end, which its fingerprint leaves out"
        raise ValueError(message)
    if first.key != signer.key:
        message = f"the first line names key {first.key}, but key {signer.key} signs"
        raise ValueError(message)
    first_line = first.model_dump_json().encode()
    fingerprints = tuple(fingerprint_of(line) for line in lines)
    signed = signed_part(first_line, fingerprints)
    last = LastLine(fingerprints=fingerprints, signature=signer.sign(signed).hex(), stamps=())
    content = b"".join(
        part + LINE_END for part in (first_line, *lines, last.model_dump_json().encode())
    )
    return WrittenRecordFile(content=content, fingerprint=fingerprint_of(signed))


def save_whole(path: Path, content: bytes) -> None:
    """Put a file on disk whole, or leave only its partial copy if the power goes off.

    The bytes go first to a partial copy beside the file, which is flushed to the disk and then
    renamed; the rename replaces the file in one step. A cut therefore leaves the old file or the
    new one, never half of it (D-577).

    Args:
        path: Where the file goes; its folder must exist.
        content: The whole file.
    """
    partial = path.with_name(path.name + PARTIAL_SUFFIX)
    with partial.open("wb") as file:
        file.write(content)
        file.flush()
        os.fsync(file.fileno())
    partial.replace(path)
    _flush_folder(path.parent)


def discard_partial_files(folder: Path) -> list[Path]:
    """Delete the partial copies that a power cut left in a folder.

    The records of a partial file still wait in the outbox, so the next exchange writes their
    file again, whole (D-577).

    Args:
        folder: The folder of the record files.

    Returns:
        The partial copies deleted, sorted by path.
    """
    partials = sorted(folder.glob(f"*{PARTIAL_SUFFIX}"))
    for partial in partials:
        partial.unlink()
    return partials


def _flush_folder(folder: Path, system: str = os.name) -> None:
    # A rename lives in the folder's own entry, so POSIX systems flush the folder too. Windows
    # cannot open a folder this way; NTFS journals the rename, which keeps it in one step. The
    # system's name, as os.name gives it, comes as an argument, because a test that patched
    # os.name to «nt» would break pathlib on Linux.
    if system != "posix":
        return
    descriptor = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
