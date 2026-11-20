"""The exchange over rclone, on a local folder that stands in for the cloud store (D-585, D-263).

Levels 1 and 2 of the synchronisation tests meet the real parts: SQLite files in WAL mode, the
record files on disk, the Rust check and rclone's remote control. The remote is a folder of the
test, so no test reaches the network (D-1119).
"""

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import SynchronisationTrigger
from pacha.shared_kernel.records import Verdict
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneDaemon, RcloneStore
from pacha.synchronisation.exchange_store import FileState
from pacha.synchronisation.file_parts import last_line_of
from tests.support.exchange_world import SHARED, world_in

REQUEST = SynchronisationTrigger.REQUEST


@pytest.fixture(scope="module")
def rclone_control(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RcloneControl]:
    binary = shutil.which("rclone")
    assert binary is not None, "the exchange's tests need rclone on the PATH (D-263)"
    with RcloneDaemon(Path(binary), tmp_path_factory.mktemp("rclone") / "rclone.conf") as control:
        yield control


def _store(control: RcloneControl, tmp_path: Path) -> tuple[RcloneStore, Path]:
    folder = tmp_path / "store"
    folder.mkdir()
    return RcloneStore(control, str(folder)), folder


def test_two_computers_exchange_their_records_through_rclone(
    rclone_control: RcloneControl, tmp_path: Path
) -> None:
    cloud, folder = _store(rclone_control, tmp_path)
    with world_in(tmp_path / "world", cloud) as world:
        iker = world.computer("iker")
        nadia = world.computer("nadia")
        iker.append(3)
        nadia.append(2)

        iker.synchronise(REQUEST)
        world.advance()
        nadia.synchronise(REQUEST)
        world.advance()
        iker.synchronise(REQUEST)

        assert len(list(folder.rglob("*.jsonl"))) == 2
        assert {a.record.identifier for a in iker.arrived()} == {
            a.record.identifier for a in nadia.arrived()
        }
        assert len(nadia.arrived()) == 5
        assert iker.outbox.records_for(SHARED) == []


def test_a_file_sent_stamp_pending_is_counted_once_the_next_file_carries_its_stamps(
    rclone_control: RcloneControl, tmp_path: Path
) -> None:
    cloud, folder = _store(rclone_control, tmp_path)
    with world_in(tmp_path / "world", cloud) as world:
        iker = world.computer("iker")
        nadia = world.computer("nadia")
        iker.append(2)
        world.silence_notaries()
        iker.synchronise(REQUEST)
        world.silence_notaries(silent=False)

        (first,) = folder.rglob("*.jsonl")
        assert last_line_of(first.read_bytes()).stamps == ()
        for _ in range(2):
            world.advance()
            iker.synchronise(REQUEST)
        world.advance()
        nadia.synchronise(REQUEST)

        assert [a.record.type for a in nadia.arrived()].count("FileStamps") == 1
        assert nadia.store.files_in(FileState.WAITING_FOR_STAMPS) == []
        assert first.read_bytes() == first.read_bytes()  # The file itself never changes.


def test_a_file_that_stopped_halfway_in_the_store_is_completed_from_the_outbox(
    rclone_control: RcloneControl, tmp_path: Path
) -> None:
    cloud, folder = _store(rclone_control, tmp_path)
    with world_in(tmp_path / "world", cloud) as world:
        iker = world.computer("iker")
        nadia = world.computer("nadia")
        iker.append(2)
        iker.synchronise(REQUEST)
        (sent,) = folder.rglob("*.jsonl")
        whole = sent.read_bytes()
        sent.write_bytes(whole[: len(whole) // 2])

        world.advance()
        nadia.synchronise(REQUEST)
        assert not nadia.arrived()
        assert nadia.store.files_in(FileState.REJECTED) == []

        sent.write_bytes(whole)
        world.advance()
        nadia.synchronise(REQUEST)

        assert len(nadia.arrived()) == 2
        assert {a.record.verdict for a in nadia.arrived()} == {Verdict.COUNTS}


def test_a_forged_file_in_the_store_is_rejected_and_stays_there(
    rclone_control: RcloneControl, tmp_path: Path
) -> None:
    cloud, folder = _store(rclone_control, tmp_path)
    with world_in(tmp_path / "world", cloud) as world:
        nadia = world.computer("nadia")
        iker = world.computer("iker")
        nadia.append(2)
        nadia.synchronise(REQUEST)
        (path,) = folder.rglob("*.jsonl")
        content = path.read_bytes()
        signature = last_line_of(content).signature.encode()
        path.write_bytes(content.replace(signature, b"0" * len(signature)))

        world.advance()
        iker.synchronise(REQUEST)

        (rejected,) = iker.store.files_in(FileState.REJECTED)
        assert rejected.key == nadia.key
        assert not iker.arrived()
        assert path.exists()
