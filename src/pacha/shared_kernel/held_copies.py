"""One record file that this computer keeps a copy of, and the port that reads its bytes.

A backup copies the record files of the shared, coordinators' and third folders as they lie there,
so that a restore can write them back and every computer checks them again (D-267, D-972, UC-15
main.4). A backup takes no text that an act took, so a file that still holds such a text here comes
without the text (D-953, D-957). ``RecordView.held_copies`` lists the entries and names the one case
in which a text stays. Synchronisation and membership keeps the bytes and Media makes the backups,
and neither imports the other (C14 of D-1066). The entry and the port that both use therefore live
here.
"""

from typing import Annotated, Protocol

from pydantic import Field

from pacha.shared_kernel.enumerations import FolderKind
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.records import SHA256_HEX
from pacha.shared_kernel.values import Fingerprint


class HeldCopy(FrozenModel):
    """One record file of the cloud store as this computer holds it now.

    An act that takes a text out of a record rewrites the file, so the same name may carry other
    bytes later (D-953). The hash therefore says which bytes the entry stands for.

    Attributes:
        folder: The folder that the file belongs to.
        name: The file's path inside that folder, such as
            ``records/2030-01-07/120500-0a1b2c3d4e5f6071-0003.jsonl``.
        size: The length of the file, in bytes.
        sha256: The SHA-256 hash of the file's bytes. A record file's own fingerprint is another
            hash, which covers the file's first line and the fingerprints of its records (D-581).
    """

    folder: FolderKind
    name: Annotated[str, Field(min_length=1)]
    size: Annotated[int, Field(ge=0)]
    sha256: Annotated[Fingerprint, Field(pattern=SHA256_HEX)]


class HeldCopyGoneError(LookupError):
    """This computer no longer holds the bytes that an entry stands for.

    The file was rewritten or left this computer after the list was read. The caller lists the
    folder again: the new list gives the file with its new hash, or no longer gives it.
    """


class HeldCopyDamagedError(Exception):
    """The disk changed the bytes that this computer kept for an entry.

    A backup of such bytes would restore a file that every computer rejects (UC-10 E13). Until an
    exchange writes the file again, a new list gives the same entry and a new read fails again. The
    caller therefore reports the file, as UC-15 E2.1 shows each file that fails its check, and goes
    on with the next one.
    """


class HeldCopyBytes(Protocol):
    """Reads the bytes of a listed file, as they lie in its folder (D-972).

    A file comes without the texts that acts took, as ``RecordView.held_copies`` says.
    """

    def bytes_of(self, copy: HeldCopy) -> bytes:
        """Read one listed file.

        Args:
            copy: The file's entry, as ``RecordView.held_copies`` gave it.

        Returns:
            The file's bytes, whose SHA-256 is the entry's.

        Raises:
            HeldCopyGoneError: When this computer keeps no file with that hash any more, so the
                caller lists the folder again.
            HeldCopyDamagedError: When the disk changed the file's bytes, so the caller reports the
                file and goes on.
        """
