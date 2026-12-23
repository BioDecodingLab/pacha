"""Test parts for the weekly bundles: a store that counts its reads, weeks of sent files, and ZIPs.

The people and folders are invented (D-1082).
"""

import struct
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import Role, SynchronisationTrigger
from pacha.synchronisation.records import BUNDLE, BundleBody, read_body
from tests.support.exchange_world import PERSON, SHARED, Computer, HalfWritingStore, World, world_in
from tests.support.store_room import grant_role

# A central entry starts with these four bytes, takes 46 bytes before its name and gives the name's
# length at its byte 28. The end record fills a ZIP's last 22 bytes and gives the central
# directory's length at its byte 12 (APPNOTE.TXT, sections 4.3.12 and 4.3.16).
_CENTRAL: Final = b"PK\x01\x02"
_ENTRY: Final = 46
_NAME_LENGTH: Final = 28
_END_RECORD: Final = 22
_DIRECTORY_LENGTH: Final = 12


class WriteOnly:
    """The folders of a computer that sends into one folder and receives nothing.

    A sender that only fills the store skips the listing that receiving costs, so a test can
    send thousands of files at a cost that stays the same for each.
    """

    def __init__(self, folder: SharedFolder) -> None:
        """Set the one folder that the computer writes.

        Args:
            folder: The folder.
        """
        self._folder = folder

    def written(self) -> Sequence[SharedFolder]:
        """Name the one folder that the computer writes."""
        return (self._folder,)

    def readable(self) -> Sequence[SharedFolder]:
        """Name no folder, since the sender reads none."""
        return ()


class ReadingStore(HalfWritingStore):
    """The fake cloud store, which also notes every path that a computer reads.

    Attributes:
        reads: Each path read, in order.
        writes: Each path written, in order.
    """

    def __init__(self) -> None:
        """Start with no file and no read."""
        super().__init__()
        self.reads: list[str] = []
        self.writes: list[str] = []

    def write_file(self, path: str, content: bytes) -> None:
        """Note the write, then keep the file.

        Args:
            path: The file's path.
            content: Its bytes.
        """
        self.writes.append(path)
        super().write_file(path, content)

    def read_file(self, path: str) -> bytes:
        """Note the read, then give the file's bytes.

        Args:
            path: The file's path.

        Returns:
            Its bytes.
        """
        self.reads.append(path)
        return super().read_file(path)


@contextmanager
def bundle_world(folder: Path) -> Iterator[tuple[World, ReadingStore]]:
    """Open a world over a store that notes its reads.

    Args:
        folder: The test's own folder.

    Yields:
        The world and its store.
    """
    store = ReadingStore()
    with world_in(folder, store) as world:
        yield world, store


def coordinator(world: World, name: str) -> Computer:
    """Add a computer whose person holds the coordinator role, which packs the bundles.

    Args:
        world: The world.
        name: The computer's name.

    Returns:
        The computer.
    """
    computer = world.computer(name, bundles=True)
    grant_role(computer.own, PERSON, Role.COORDINATOR)
    return computer


def send_days(world: World, computer: Computer, days: int) -> list[str]:
    """Send one file a day from the computer, from the world's current day on.

    Args:
        world: The world.
        computer: The computer that sends.
        days: How many days, and files.

    Returns:
        The paths of the record files sent, in order; a bundle that the exchanges packed meanwhile
        is no record file.
    """
    before = set(world.store.files)
    for _ in range(days):
        computer.append(2)
        computer.synchronise(SynchronisationTrigger.REQUEST)
        world.advance(24 * 60)
    return sorted(path for path in set(world.store.files) - before if "/records/" in path)


def bundle_bodies(computer: Computer) -> list[BundleBody]:
    """Read the Bundle records that wait in the computer's outbox, oldest first.

    Args:
        computer: The computer.

    Returns:
        Each record's body.
    """
    return [
        read_body(BundleBody, record)
        for record in computer.outbox.records_for(SHARED)
        if record.type == BUNDLE
    ]


def with_empty_entries(packed: bytes, count: int) -> bytes:
    """Put entries with an empty name at the start of a bundle's central directory.

    Each entry copies the 46 bytes of the first file's entry, so it points at that file's header,
    and its name takes no bytes. The end record gives the directory's new length, so zipfile reads
    every entry and still finds each file where ``pack`` put it.

    Args:
        packed: A bundle that ``pack`` wrote with no ZIP64 end.
        count: How many entries to add.

    Returns:
        The changed bundle.
    """
    start = packed.index(_CENTRAL)
    entry = bytearray(packed[start : start + _ENTRY])
    struct.pack_into("<H", entry, _NAME_LENGTH, 0)
    changed = bytearray(packed[:start] + bytes(entry) * count + packed[start:])
    at = len(changed) - _END_RECORD + _DIRECTORY_LENGTH
    (length,) = struct.unpack_from("<I", changed, at)
    struct.pack_into("<I", changed, at, length + _ENTRY * count)
    return bytes(changed)
