"""The values that Media reads from the files of a card folder, before it imports them.

The class diagram types each file of a card folder as FileView, the five fields that the window
shows. The contracts of the import also read each file's fingerprint, camera serial number and
GPS mark, and CardMedium.create takes its size and clip length from the same file, so Media keeps
the whole reading in a CardFile and gives the window its FileView. Each value is a frozen data
class (C8 of D-1066).
"""

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Final, Self

import pacha_loops

from pacha.shared_kernel.dtos import FileView
from pacha.shared_kernel.enumerations import FileProblem, MediaKind, UnreadableReason
from pacha.shared_kernel.values import Fingerprint

DIGEST_LENGTHS: Final = (32, 20, 16, 20)
"""The byte lengths of SHA-256, SHA-1, MD5 and QuickXorHash, in the order of MediaDigests."""


@dataclass(frozen=True, slots=True)
class MediaDigests:
    """The four digests of one media file's bytes, which one Rust loop computes at once.

    SHA-256 is the medium's fingerprint (D-584). After an upload, Media compares the digest that
    the storage provider reports: Google Drive gives MD5, SHA-1 and SHA-256, and OneDrive gives
    only QuickXorHash. The rule exists once, in Rust, so no Python copy of it is kept (D-1046).

    Attributes:
        sha256: The SHA-256 digest, 32 bytes.
        sha1: The SHA-1 digest, 20 bytes.
        md5: The MD5 digest, 16 bytes.
        quick_xor: OneDrive's QuickXorHash, 20 bytes.
    """

    sha256: bytes
    sha1: bytes
    md5: bytes
    quick_xor: bytes

    def __post_init__(self) -> None:
        """Refuses a digest of the wrong length, which no hash of these four can produce.

        Raises:
            ValueError: When a digest's length differs from its hash's length.
        """
        lengths = (len(self.sha256), len(self.sha1), len(self.md5), len(self.quick_xor))
        if lengths != DIGEST_LENGTHS:
            message = f"digest lengths {lengths} differ from {DIGEST_LENGTHS}"
            raise ValueError(message)

    @classmethod
    def of(cls, content: bytes) -> Self:
        """Computes the four digests of a file's bytes through the Rust loop (D-1046).

        The binding releases Python's interpreter lock, so several threads hash several files at
        once.

        Args:
            content: The whole file, as the card holds it.

        Returns:
            The file's four digests.
        """
        sha256, sha1, md5, quick_xor = pacha_loops.digest_media(content)
        return cls(sha256=sha256, sha1=sha1, md5=md5, quick_xor=quick_xor)

    @property
    def fingerprint(self) -> Fingerprint:
        """The medium's fingerprint: its SHA-256 as 64 lower-case hexadecimal characters."""
        return Fingerprint(self.sha256.hex())


def fingerprint_of(content: bytes) -> Fingerprint:
    """Computes a file's fingerprint alone, its SHA-256, through the Rust loop (D-1046).

    The check of a copy compares the fingerprint only, and SHA-256 alone costs about a fifth of
    the four digests: 6 ms against 33 ms for a photo of 10 MB on one core of the node.

    Args:
        content: The whole file.

    Returns:
        The fingerprint, equal to that of MediaDigests.of for the same bytes.
    """
    return Fingerprint(pacha_loops.digest_media(content, 1)[0].hex())


@dataclass(frozen=True, slots=True)
class CameraTags:
    """The make, model and serial number that a camera wrote into a file, each absent when unread.

    The import proposes the make and model of a camera whose record lacks them, and the serial
    number tells apart two cameras of one station (UC-14 main.2, D-683).

    Attributes:
        make: The maker's name, such as ``ACME``.
        model: The model's name, such as ``TR-1``.
        serial_number: The camera's serial number.
    """

    make: str | None = None
    model: str | None = None
    serial_number: str | None = None


@dataclass(frozen=True, slots=True)
class FileReading:
    """What a reader found inside one file of a card.

    Attributes:
        kind: A still or a clip. A file that no reader opens and a recording of sound alone
            read as a clip, because the import keeps them as unreadable videos (UC-14 E6.1).
        time: The time the camera wrote, as its clock showed it, without a time zone; a clip's
            time is its own start time (D-260). Absent when the file holds no readable time.
        duration: A clip's length; absent for a still and for a clip whose length is unknown.
        camera: The camera's make, model and serial number written into the file.
        carries_gps: Whether the file holds a GPS position, so its original goes only to the
            coordinators (QA-0, D-355).
        unreadable: Why no reader can show the file, or absent when one can (D-1048, D-1052).
    """

    kind: MediaKind
    time: dt.datetime | None
    duration: dt.timedelta | None
    camera: CameraTags
    carries_gps: bool
    unreadable: UnreadableReason | None

    @classmethod
    def unread(cls, kind: MediaKind, reason: UnreadableReason) -> Self:
        """Gives the reading of a file that its reader cannot open at all.

        Args:
            kind: The kind that the file's format promises.
            reason: Why the reader cannot open the file.

        Returns:
            A reading with no time, no length, no camera tags and no GPS position.
        """
        return cls(
            kind=kind,
            time=None,
            duration=None,
            camera=CameraTags(),
            carries_gps=False,
            unreadable=reason,
        )


@dataclass(frozen=True, slots=True)
class CardFile:
    """One file of a card folder, as Media reads it before the import.

    Attributes:
        file: The file's path inside the card folder, with «/» between folders, such as
            ``DCIM/100MEDIA/IMG_0042.JPG``.
        file_name: The name that the camera gave the file, such as ``IMG_0042.JPG``.
        size_bytes: The file's size on the card.
        file_system_time: The time that this computer's file system gives the file, in local
            time; the coordinator may import a file without a readable time with it (UC-14 E5).
        digests: The four digests of the file's bytes.
        reading: What the file's reader found inside it.
        shared_copy: The fingerprint of the file's copy without its tags, for a file that carries
            GPS coordinates and has such a copy (QA-0, D-881); None for every other file.
    """

    file: str
    file_name: str
    size_bytes: int
    file_system_time: dt.datetime
    digests: MediaDigests
    reading: FileReading
    shared_copy: Fingerprint | None = None

    @property
    def time(self) -> dt.datetime | None:
        """The time the camera wrote, or None when the file holds no readable time."""
        return self.reading.time

    @property
    def fingerprint(self) -> Fingerprint:
        """The SHA-256 fingerprint by which the import recognises a file it already holds."""
        return self.digests.fingerprint

    @property
    def end(self) -> dt.datetime | None:
        """The end of the firing, from which the grouping interval counts (D-260).

        A still ends when it was taken, and a clip ends at its start time plus its length. The
        end is None when the time is unknown, or when a clip's length is unknown.
        """
        if self.reading.time is None or self.reading.kind is not MediaKind.CLIP:
            return self.reading.time
        if self.reading.duration is None:
            return None
        return self.reading.time + self.reading.duration

    @property
    def problem(self) -> FileProblem | None:
        """The problem that the file alone shows: a file without a readable time (UC-14 E5).

        The other problems of FileProblem compare the file with a deployment, so the import
        finds them.
        """
        return FileProblem.NO_READABLE_TIME if self.reading.time is None else None

    def file_view(self) -> FileView:
        """Gives the five fields of the file that the window shows.

        Returns:
            The file's path, name, size, time and problem.
        """
        return FileView(
            file=self.file,
            file_name=self.file_name,
            size_bytes=self.size_bytes,
            time=self.reading.time,
            problem=self.problem,
        )


@dataclass(frozen=True, slots=True)
class UnreadFile:
    """One file of a card folder whose bytes this computer cannot read (UC-14 main.4).

    PACHA records no medium for such a file, because a medium names its file by the fingerprint
    of the bytes (row MR5 of docs/design/media.md). A later import of the card adds the file once
    it reads (UC-14 V1).

    Attributes:
        file: The file's path inside the card folder, with «/» between folders.
        file_name: The name that the camera gave the file.
        size_bytes: The size that the file system gives the file.
    """

    file: str
    file_name: str
    size_bytes: int

    def file_view(self) -> FileView:
        """Gives the file as an import's result lists it among the missing ones.

        Returns:
            The file's path, name and size, without a time or a problem.
        """
        return FileView(
            file=self.file,
            file_name=self.file_name,
            size_bytes=self.size_bytes,
            time=None,
            problem=None,
        )


@dataclass(frozen=True, slots=True)
class CardContents:
    """What the reading of a card folder gives: the files it read and those it could not.

    A card of which no file can be read is unreadable as a whole, so no such value exists for it
    (UC-14 E18). A folder without any file is no such card.

    Attributes:
        files: The files read, in the order of their paths.
        unread: The files whose bytes cannot be read, in the order of their paths.
    """

    files: tuple[CardFile, ...]
    unread: tuple[UnreadFile, ...]

    def __post_init__(self) -> None:
        """Refuses the contents of a card of which no file can be read (UC-14 E18).

        Raises:
            OSError: When files went unread and none was read. The callers answer it as they
                answer a folder that cannot be listed.
        """
        if self.unread and not self.files:
            message = f"none of the {len(self.unread)} files of the card can be read"
            raise OSError(message)

    @classmethod
    def of(cls, readings: Iterable[CardFile | UnreadFile]) -> Self:
        """Sorts the readings of a card's files into the files read and those not read.

        Args:
            readings: What the reading of each file gave, in the order of the paths.

        Returns:
            The contents, each part in the order that the readings came.

        Raises:
            OSError: When the card holds files and none can be read (UC-14 E18).
        """
        found = tuple(readings)
        return cls(
            files=tuple(reading for reading in found if isinstance(reading, CardFile)),
            unread=tuple(reading for reading in found if isinstance(reading, UnreadFile)),
        )
