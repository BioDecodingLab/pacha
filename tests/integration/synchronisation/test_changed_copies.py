"""A copy that the store's listing names changed stays named until the repair resolves it.

A held record file altered at the same size shows only through the listing's changes, so the
mark of change must outlive a repair that could not resolve it: an upload that waits for room
(D-891) or a repair that the store cut short (D-590). Each test builds a world of its own over a
fake store that lists like a network drive (UC-10 E13).
"""

from dataclasses import dataclass, field
from pathlib import Path

from pacha.shared_kernel.enumerations import SynchronisationTrigger
from pacha.synchronisation.exchange_store import FileState
from pacha.synchronisation.listings import KeptListings
from pacha.synchronisation.ports import CloudStoreUnreachableError
from tests.support.exchange_world import SHARED, Computer, RoomWatchParts, World, world_in
from tests.support.store_changes import NetworkListing
from tests.support.store_room import RESERVE_LEFT, ROOMY, FakeRoom, KeptNotices
from tests.support.synchronisation import FakeCloudStore

REQUEST = SynchronisationTrigger.REQUEST


@dataclass
class _ReadingStore(FakeCloudStore):
    """A fake store that records each read, and can fail or lose a path at its next read.

    Attributes:
        reads: Each path read, in order.
        fail_at: A path whose next read fails as a lost connection does.
        lose_at: A path that leaves the store just before its next read.
    """

    reads: list[str] = field(default_factory=list)
    fail_at: str | None = None
    lose_at: str | None = None

    def read_file(self, path: str) -> bytes:
        """Give the bytes at a path, recording the read."""
        self.reads.append(path)
        if path == self.fail_at:
            self.fail_at = None
            raise CloudStoreUnreachableError(path)
        if path == self.lose_at:
            self.lose_at = None
            del self.files[path]
        return super().read_file(path)


def _received(world: World, cloud: _ReadingStore, iker: Computer) -> str:
    """Let Nadia send two answers that Iker receives; return the path of her file."""
    nadia = world.computer("nadia")
    nadia.append(2)
    nadia.synchronise(REQUEST)
    world.advance()
    iker.synchronise(REQUEST)
    (path,) = [path for path in cloud.files if path.endswith(".jsonl")]
    return path


def _alter(cloud: _ReadingStore, path: str) -> None:
    """Change one letter of the file's second line, so its size stays (UC-10 E13)."""
    lines = cloud.files[path].split(b"\n")
    lines[1] = lines[1].replace(b'"', b"'", 1)
    cloud.files[path] = b"\n".join(lines)


def test_an_alteration_found_while_the_upload_waits_for_room_is_still_found_with_room(
    tmp_path: Path,
) -> None:
    cloud = _ReadingStore()
    room = FakeRoom(ROOMY)
    with world_in(tmp_path / "world", cloud) as world:
        iker = world.computer(
            "iker", changes=NetworkListing(cloud), room=RoomWatchParts(room, KeptNotices())
        )
        path = _received(world, cloud, iker)
        original = cloud.files[path]
        _alter(cloud, path)
        room.reading = RESERVE_LEFT
        for _ in range(2):
            world.advance()
            iker.synchronise(REQUEST)
        waiting = len(cloud.files)
        room.reading = ROOMY
        world.advance()

        iker.synchronise(REQUEST)

        row = iker.store.file_at(path)
        uploaded = [other for other, content in cloud.files.items() if content == original]
        arrived = len(iker.arrived())
        still_named = KeptListings(iker.own, NetworkListing(cloud)).look([SHARED]).changed
    # The reserve held the upload back at both exchanges, and the first exchange with room
    # uploads the original and rejects the altered copy (UC-10 E13.1, E13.2).
    assert waiting == 1
    assert len(uploaded) == 1
    assert row is not None
    assert row.state is FileState.REJECTED
    assert arrived == 2
    # The judgement took the altered copy, so the listing names it changed no more.
    assert still_named == frozenset()


def test_a_repair_that_the_store_cut_short_reads_the_changed_copy_again(tmp_path: Path) -> None:
    cloud = _ReadingStore()
    with world_in(tmp_path / "world", cloud) as world:
        iker = world.computer("iker", changes=NetworkListing(cloud))
        path = _received(world, cloud, iker)
        original = cloud.files[path]
        _alter(cloud, path)
        cloud.fail_at = path
        world.advance()
        iker.synchronise(REQUEST)
        world.advance()

        iker.synchronise(REQUEST)

        row = iker.store.file_at(path)
        uploaded = [other for other, content in cloud.files.items() if content == original]
    assert len(uploaded) == 1
    assert row is not None
    assert row.state is FileState.REJECTED


def test_a_copy_written_again_with_the_same_bytes_is_read_once(tmp_path: Path) -> None:
    cloud = _ReadingStore()
    listing = NetworkListing(cloud)
    with world_in(tmp_path / "world", cloud) as world:
        iker = world.computer("iker", changes=listing)
        path = _received(world, cloud, iker)
        before = cloud.reads.count(path)
        listing.touched[path] = 1
        world.advance()
        iker.synchronise(REQUEST)
        reads = cloud.reads.count(path)
        world.advance()

        iker.synchronise(REQUEST)

        row = iker.store.file_at(path)
    # The repair found the copy whole by its bytes, so the next exchange reads it no more.
    assert reads == before + 1
    assert cloud.reads.count(path) == reads
    assert len(cloud.files) == 1
    assert row is not None
    assert row.state is FileState.ACCEPTED


def test_a_changed_copy_that_left_the_store_before_its_read_goes_up_again(
    tmp_path: Path,
) -> None:
    cloud = _ReadingStore()
    with world_in(tmp_path / "world", cloud) as world:
        iker = world.computer("iker", changes=NetworkListing(cloud))
        path = _received(world, cloud, iker)
        original = cloud.files[path]
        _alter(cloud, path)
        cloud.lose_at = path
        world.advance()

        iker.synchronise(REQUEST)

        uploaded = [other for other, content in cloud.files.items() if content == original]
    assert path not in cloud.files
    assert len(uploaded) == 1
