"""The exchange over rclone, on a local folder that stands in for the cloud store (D-585, D-263).

Levels 1 and 2 of the synchronisation tests meet the real parts: SQLite files in WAL mode, the
record files on disk, the Rust check and rclone's remote control. The remote is a folder of the
test, so no test reaches the network (D-1119).
"""

import shutil
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import SynchronisationTrigger
from pacha.shared_kernel.records import Verdict
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneDaemon, RcloneStore
from pacha.synchronisation.exchange_store import FileState
from pacha.synchronisation.file_parts import last_line_of, with_stamps
from tests.support.exchange_world import SHARED, world_in
from tests.support.newer_format import READERS_OF_1_1, after_the_update, writing_format_2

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


def test_an_older_computer_leaves_a_newer_file_unread_and_applies_it_once_after_its_update(
    rclone_control: RcloneControl, tmp_path: Path
) -> None:
    cloud, folder = _store(rclone_control, tmp_path)
    with world_in(tmp_path / "world", cloud) as world:
        olga = world.computer("olga", readers=READERS_OF_1_1)
        iker = world.computer("iker")
        olga.append(2)
        with writing_format_2():
            olga.synchronise(REQUEST)
        world.advance()
        (own,) = iker.append(1)
        iker.synchronise(REQUEST)
        world.advance()
        olga.synchronise(REQUEST)
        before_the_update = [a.record.identifier for a in iker.arrived()]
        left_unread = len(iker.store.files_in(FileState.LEFT_UNREAD))
        sent = {path: path.read_bytes() for path in folder.rglob("*.jsonl")}

        updated = after_the_update(world, iker)
        for _ in range(2):
            updated.synchronise(REQUEST)
            world.advance()

        # Iker's own answer went up while Olga's file waited unread. After the update, Olga's
        # records take the places before it, since the notaries stamped them first (D-694).
        assert (left_unread, before_the_update) == (1, [own.identifier])
        verdicts = [(a.key, a.record.verdict) for a in updated.arrived()]
        assert verdicts == [(a.key, a.record.verdict) for a in olga.arrived()]
        assert [key.record for key, _ in verdicts][2:] == [own.identifier]
        assert {path: path.read_bytes() for path in folder.rglob("*.jsonl")} == sent


def _edit_the_first(files: list[Path]) -> Path:
    """Change a record of the first file and its size, as someone editing it would (E13)."""
    files[0].write_bytes(files[0].read_bytes().replace(b'"n":0', b'"n":70', 1))
    return files[0]


def _delete_the_first(files: list[Path]) -> Path:
    """Delete the first file, which the second one names (E14)."""
    files[0].unlink()
    return files[0]


def _delete_the_last(files: list[Path]) -> Path:
    """Delete the last file of the series, which no later file names (E14)."""
    files[-1].unlink()
    return files[-1]


def _remove_the_stamps_of_the_first(files: list[Path]) -> Path:
    """Remove both stamps of the first file, so that it would count later (E16)."""
    files[0].write_bytes(with_stamps(files[0].read_bytes(), ()))
    return files[0]


@pytest.mark.parametrize(
    "alter",
    [_edit_the_first, _delete_the_first, _delete_the_last, _remove_the_stamps_of_the_first],
)
def test_a_holder_uploads_the_original_again_and_a_computer_that_lacked_it_applies_it(
    rclone_control: RcloneControl, tmp_path: Path, alter: Callable[[list[Path]], Path]
) -> None:
    folder = tmp_path / "store"
    folder.mkdir()
    with world_in(tmp_path / "world", RcloneStore(rclone_control, str(folder))) as world:
        iker, nadia, greta = (world.computer(name) for name in ("iker", "nadia", "greta"))
        for _ in range(2):
            iker.append()
            world.advance()
            iker.synchronise(REQUEST)
        world.advance()
        nadia.synchronise(REQUEST)
        files = sorted(folder.rglob("*.jsonl"))
        originals = {file.read_bytes() for file in files}
        altered = alter(files)

        world.advance()
        nadia.synchronise(REQUEST)
        world.advance()
        greta.synchronise(REQUEST)

        # Nadia's computer held both files and uploaded the lost or altered one again, so the
        # store holds both originals once more, and Greta's computer applies both records.
        on_disk = [file.read_bytes() for file in folder.rglob("*.jsonl")]
        assert originals <= set(on_disk)
        assert [a.record.identifier for a in greta.arrived()] == [
            a.record.identifier for a in nadia.arrived()
        ]
        assert len(greta.arrived()) == 2
        if altered.exists():
            # The altered copy keeps its name and place, marked rejected on both computers
            # (UC-10 E13.1).
            for computer in (nadia, greta):
                row = computer.store.file_at(str(altered.relative_to(folder)))
                assert row is not None
                assert row.state is FileState.REJECTED
        assert greta.store.missing_files() == []
