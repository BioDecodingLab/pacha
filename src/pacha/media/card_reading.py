"""Reads the bytes of a card's files from this computer's disk.

CardFolder of adapters.py serves SourceFolder through these two readings: one file of a card, and
the file that places a card folder of an archive. A file whose bytes the disk refuses does not stop
the card while another file of it reads (UC-14 main.4).
"""

import datetime as dt
from collections.abc import Iterable
from pathlib import Path, PurePosixPath

from pacha.media.archive import reading_that_dates
from pacha.media.card_files import CardFile, FileReading, MediaDigests, UnreadFile
from pacha.media.readers import reader_for
from pacha.media.shared_copies import shared_copy_fingerprint
from pacha.shared_kernel.paths import joined


def read_card_file(card_folder: Path, file: PurePosixPath) -> CardFile | UnreadFile:
    """Reads one file of a card: its bytes once, then its digests and its reader's findings.

    Args:
        card_folder: The card folder on this computer.
        file: The file's path inside the card folder.

    Returns:
        The file's reading, or an UnreadFile when the computer cannot read the bytes, such as
        a file without read permission or on a damaged part of the card.

    Raises:
        OSError: When the system cannot give a file's size or time, as for a card pulled out
            of its reader, which then fails as a whole (UC-14 E18).
    """
    path = joined(card_folder, file)
    try:
        content = path.read_bytes()
    except OSError:
        return UnreadFile(file=str(file), file_name=file.name, size_bytes=path.stat().st_size)
    modified = dt.datetime.fromtimestamp(path.stat().st_mtime, tz=dt.UTC)
    reading = reader_for(file.name).read(content)
    return CardFile(
        file=str(file),
        file_name=file.name,
        size_bytes=len(content),
        # The file system's time stands in for a missing camera time, which has no time zone
        # either, so it keeps this computer's local clock time (UC-14 E5).
        file_system_time=modified.astimezone().replace(tzinfo=None),
        digests=MediaDigests.of(content),
        reading=reading,
        shared_copy=shared_copy_fingerprint(content) if reading.carries_gps else None,
    )


def read_dating_file(folder: Path, paths: Iterable[PurePosixPath]) -> FileReading | None:
    """Read the file of a card folder on this computer whose time places it.

    Args:
        folder: The card folder.
        paths: The paths of its files.

    Returns:
        The reading that reading_that_dates gives for the files on the disk.

    Raises:
        OSError: When the folder holds photos and no file of it gives its bytes (UC-14 E18).
    """

    def read(path: PurePosixPath) -> FileReading:
        return reader_for(path.name).read(joined(folder, path).read_bytes())

    return reading_that_dates(paths, read)
