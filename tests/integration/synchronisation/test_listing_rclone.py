"""The kept listing over rclone's local backend, which lists as a network drive does.

A network drive keeps no list of changes, so each exchange lists the folder whole and compares
it with the last listing by path, size and modification time (UC-10 main.2). The remote is a
folder of the test, so no test reaches the network (D-1119).
"""

import os
from pathlib import Path

from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import SynchronisationTrigger
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneStore
from pacha.synchronisation.adapters.store_changes import RcloneChanges
from pacha.synchronisation.exchange_store import FileState
from pacha.synchronisation.listings import KeptListings, records_of
from pacha.synchronisation.tables import open_own_file
from tests.support.exchange_world import SHARED, world_in

RIDGE = SharedFolder(folder="PACHA · Ridge/shared", shared_by="")
REQUEST = SynchronisationTrigger.REQUEST


def _later(path: Path, seconds: int) -> None:
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + seconds * 1_000_000_000))


def test_a_network_drive_listing_finds_each_added_changed_moved_and_removed_file(
    rclone_control: RcloneControl, tmp_path: Path
) -> None:
    store = tmp_path / "store"
    day = store / records_of(RIDGE) / "2030-01-07"
    day.mkdir(parents=True)
    for name in ("a", "b", "c"):
        (day / f"{name}.jsonl").write_bytes(b"0123456789")
    changes = RcloneChanges(rclone_control, str(store))
    (tmp_path / "data").mkdir()
    with open_own_file(tmp_path / "data") as own:
        listing = KeptListings(own, changes)
        listing.look([RIDGE])
        (day / "a.jsonl").write_bytes(b"9876543210")
        _later(day / "a.jsonl", 10)
        (day / "b.jsonl").rename(day / "moved.jsonl")
        (day / "c.jsonl").unlink()
        (day / "d.jsonl").write_bytes(b"new")

        looked = listing.look([RIDGE])
        whole = RcloneStore(rclone_control, str(store)).list_files(records_of(RIDGE))

    assert dict(looked.files) == {stored.path: stored for stored in whole}
    assert looked.changed == {f"{records_of(RIDGE)}/2030-01-07/a.jsonl"}


def test_a_held_file_altered_at_the_same_size_goes_up_again_and_its_copy_is_rejected(
    rclone_control: RcloneControl, tmp_path: Path
) -> None:
    folder = tmp_path / "store"
    folder.mkdir()
    remote = str(folder)
    with world_in(tmp_path / "world", RcloneStore(rclone_control, remote)) as world:
        nadia = world.computer("nadia")
        iker = world.computer("iker", changes=RcloneChanges(rclone_control, remote))
        nadia.append(2)
        nadia.synchronise(REQUEST)
        world.advance()
        iker.synchronise(REQUEST)
        (sent,) = folder.rglob("*.jsonl")
        content = sent.read_bytes()
        # One letter of the second line changes and the size stays, so only the time of change
        # and the bytes tell the copy apart (UC-10 E13).
        lines = content.split(b"\n")
        lines[1] = lines[1].replace(b'"', b"'", 1)
        sent.write_bytes(b"\n".join(lines))
        _later(sent, 10)
        world.advance()

        iker.synchronise(REQUEST)

        path = f"{sent.relative_to(folder).as_posix()}"
        files = sorted(folder.rglob("*.jsonl"))
        row = iker.store.file_at(path)
        arrived = len(iker.arrived())
    # Iker's repair uploaded its held copy beside the altered one, and the altered copy no longer
    # counts, while both records still do.
    assert len(files) == 2
    assert row is not None
    assert row.state is FileState.REJECTED
    assert arrived == 2
    assert path.startswith(SHARED.folder)
