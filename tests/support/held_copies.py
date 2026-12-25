"""A fake of the record files that a computer holds, which a test keeps in memory.

``FakeHeldCopies`` serves both ports through which Media reads the record files: the list and the
bytes (C12 of D-1066). A test puts a file with ``put`` and rewrites it with a second ``put``, as an
act that blanks a record does (D-953). ``damage`` makes the disk change a file (UC-10 E13).
"""

import hashlib
from dataclasses import dataclass, field

from pacha.shared_kernel.enumerations import FolderKind
from pacha.shared_kernel.held_copies import (
    HeldCopy,
    HeldCopyBytes,
    HeldCopyDamagedError,
    HeldCopyGoneError,
)
from pacha.shared_kernel.values import Fingerprint


@dataclass
class FakeHeldCopies(HeldCopyBytes):
    """Lists and reads the files that a test puts in the three folders.

    Attributes:
        files: Each file's bytes, by its folder and its name there.
        damaged: The files whose bytes the disk changed; the list still gives their old hash.
    """

    files: dict[tuple[FolderKind, str], bytes] = field(default_factory=dict)
    damaged: set[tuple[FolderKind, str]] = field(default_factory=set)

    def put(self, folder: FolderKind, name: str, content: bytes) -> None:
        """Hold a file, in place of an earlier one with its name."""
        self.files[folder, name] = content
        self.damaged.discard((folder, name))

    def damage(self, folder: FolderKind, name: str) -> None:
        """Let the disk change the bytes of a file, until a later ``put`` writes it again."""
        self.damaged.add((folder, name))

    def held_copies(self, folder: FolderKind) -> list[HeldCopy]:
        """List the files of one folder, ordered by name."""
        return [
            HeldCopy(
                folder=folder,
                name=name,
                size=len(content),
                sha256=Fingerprint(hashlib.sha256(content).hexdigest()),
            )
            for (kind, name), content in sorted(self.files.items())
            if kind is folder
        ]

    def bytes_of(self, copy: HeldCopy) -> bytes:
        """Read a listed file by its hash, as ``HeldCopyReader`` does."""
        with_the_hash = {
            file: content
            for file, content in self.files.items()
            if hashlib.sha256(content).hexdigest() == copy.sha256
        }
        for file, content in with_the_hash.items():
            if file not in self.damaged:
                return content
        if with_the_hash:
            message = f"the test damaged {copy.name}"
            raise HeldCopyDamagedError(message)
        message = f"the test holds no {copy.name} with the listed bytes"
        raise HeldCopyGoneError(message)
