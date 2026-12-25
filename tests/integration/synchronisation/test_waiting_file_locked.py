"""The record files that a computer keeps under PACHA's own lock: packed or accepted (D-880)."""

from pathlib import Path

from pacha.shared_kernel.enumerations import SynchronisationTrigger
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.shared_kernel.own_lock import read_locked
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.held_files import HeldFiles
from pacha.synchronisation.ports import CloudStoreUnreachableError
from pacha.synchronisation.tables import open_own_file
from tests.support.exchange_world import HalfWritingStore, world_in


def _out_of_reach() -> Exception:
    return CloudStoreUnreachableError("the store does not answer")


def test_a_file_that_waits_is_locked_and_goes_up_in_the_clear(tmp_path: Path) -> None:
    cloud = HalfWritingStore()
    with world_in(tmp_path / "world", cloud) as world:
        greta = world.computer("greta")
        cloud.refuse = _out_of_reach
        (record,) = greta.append(1)
        text = str(record.identifier).encode()

        greta.synchronise(SynchronisationTrigger.REQUEST)
        (waiting,) = (greta.folder / "outgoing").iterdir()
        on_disk, with_key = waiting.read_bytes(), read_locked(waiting)
        cloud.refuse = None
        world.advance()
        greta.synchronise(SynchronisationTrigger.REQUEST)

        assert text in with_key
        assert text not in on_disk
        assert b'"type"' not in on_disk
        assert [content for content in cloud.files.values() if text in content]
        assert not list((greta.folder / "outgoing").iterdir())


def test_a_waiting_file_that_is_damaged_never_stops_its_records(tmp_path: Path) -> None:
    cloud = HalfWritingStore()
    with world_in(tmp_path / "world", cloud) as world:
        greta = world.computer("greta")
        cloud.refuse = _out_of_reach
        (record,) = greta.append(1)
        text = str(record.identifier).encode()
        greta.synchronise(SynchronisationTrigger.REQUEST)
        (waiting,) = (greta.folder / "outgoing").iterdir()

        # The last byte belongs to the seal of AES-GCM, so the file no longer opens.
        locked = waiting.read_bytes()
        waiting.write_bytes(locked[:-1] + bytes([locked[-1] ^ 1]))
        cloud.refuse = None
        world.advance()
        greta.synchronise(SynchronisationTrigger.REQUEST)

        assert [content for content in cloud.files.values() if text in content]
        assert not list((greta.folder / "outgoing").iterdir())


def test_the_kept_files_open_after_the_modules_file_is_built_anew(tmp_path: Path) -> None:
    fingerprint = Fingerprint("a" * 64)
    with open_own_file(tmp_path) as own:
        HeldFiles(own).hold(fingerprint, (ComputerKeyId("b" * 64), "shared", 1), b"a record file")
    own_file_path(tmp_path, Module.SYNCHRONISATION).unlink()

    # The store may have lost the file by now, so the kept bytes are its last copy (D-267).
    with open_own_file(tmp_path) as own:
        assert HeldFiles(own).content_of(fingerprint) == b"a record file"
