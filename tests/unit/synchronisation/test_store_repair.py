"""A computer that holds a record file uploads it again when the store loses or alters it.

Each test builds a world of its own, whose computers share one fake cloud store. A computer that
holds the original uploads it under a new name of D-582, and a computer that lacked it applies it
in its place (D-267; UC-10 E13.2, E14, E16.1). The holder marks the altered copy rejected, as the
other computers do (E13.1). A file that counted before its predecessor gets the rule of its series
once the predecessor arrives (UC-10 E14.2, D-581).
"""

# pylint: disable=no-member  # World.store narrows the store's type by an isinstance check that Pylint does not follow.
# pylint: disable=too-many-lines  # The withdrawal tests reuse the repair tests' power cuts.

import datetime as dt
import json
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.bus import EVERY_ROW, SUBSCRIBER_STATEMENTS, Arrival, Subscriber
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import SynchronisationTrigger
from pacha.shared_kernel.files import Module, OwnFile, Tables, prepare_own_file
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.records import Record, encode_record
from pacha.shared_kernel.values import ArrivalKey, Fingerprint
from pacha.synchronisation.exchange_store import (
    ArrivalHistory,
    ExchangeStore,
    FileState,
    ReadRecord,
    ReceivedFile,
)
from pacha.synchronisation.file_parts import first_line_of, store_path, with_stamps
from pacha.synchronisation.held_files import HeldFiles
from pacha.synchronisation.ports import CloudStoreFullError
from pacha.synchronisation.stamps import encode_stamp
from pacha.synchronisation.tables import TABLES, open_own_file
from tests.support.bus import History, Waiting, stamp_at
from tests.support.clock import START
from tests.support.exchange_world import (
    SHARED,
    Computer,
    EveryActCounts,
    HalfWritingStore,
    RoomWatchParts,
    World,
    waiting_file,
    world_in,
)
from tests.support.records import sample_record
from tests.support.store_room import RESERVE_LEFT, ROOMY, FakeRoom

REQUEST = SynchronisationTrigger.REQUEST


def _paths_of(world: World, computer: Computer) -> list[str]:
    """List the store's files that name a computer's key, in the order of their names (D-582)."""
    prefix = computer.key[:16]
    return sorted(path for path in world.store.files if prefix in path)


def _send(world: World, author: Computer, files: int) -> list[str]:
    """Send files of one record each from the author, and give their paths in series order."""
    for _ in range(files):
        author.append()
        world.advance()
        author.synchronise(REQUEST)
    return _paths_of(world, author)


def _row(computer: Computer, path: str) -> ReceivedFile:
    row = computer.store.file_at(path)
    assert row is not None, f"{computer.name} never saw {path}"
    return row


def _identifiers(computer: Computer) -> list[object]:
    return [arrival.record.identifier for arrival in computer.arrived()]


def _exchange(world: World, *computers: Computer) -> None:
    for computer in computers:
        world.advance()
        computer.synchronise(REQUEST)


def test_a_holder_uploads_a_deleted_file_again_and_a_computer_that_lacked_it_applies_it(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker, nadia, greta = (world.computer(name) for name in ("iker", "nadia", "greta"))
        first, _ = _send(world, iker, 2)
        _exchange(world, nadia)
        original = world.store.files.pop(first)

        _exchange(world, greta)
        named = greta.store.missing_files()
        lacked = set(world.store.files)
        upload_time = world.advance()
        nadia.synchronise(REQUEST)
        _exchange(world, greta)

        # Greta's computer lacked the file: it names it and uploads nothing (UC-10 E14.1).
        assert named == [(iker.key, "shared", 1)]
        (upload,) = set(world.store.files) - lacked - set(_paths_of(world, greta))
        # Nadia's computer uploads the very bytes it accepted, under the name that D-582 gives
        # an upload at its own day and time (UC-10 E14.2).
        assert world.store.files[upload] == original
        assert upload == store_path(first_line_of(original), upload_time)
        assert _row(greta, upload).state is FileState.ACCEPTED
        assert greta.store.missing_files() == []
        assert _identifiers(greta) == _identifiers(nadia)
        assert len(greta.arrived()) == 2


def test_the_deleted_last_file_of_a_series_stays_named_until_its_upload_returns(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker, nadia = world.computer("iker"), world.computer("nadia")
        (last,) = _send(world, iker, 1)
        _exchange(world, nadia)
        original = world.store.files.pop(last)

        _exchange(world, nadia)
        named = nadia.store.missing_files()
        uploads = [path for path, content in world.store.files.items() if content == original]
        _exchange(world, nadia)

        # No later file names the last one, so only a computer that holds it can tell it is gone
        # (UC-10 E14.1). The name stays until the computer finds its upload whole in the store.
        assert named == [(iker.key, "shared", 1)]
        assert len(uploads) == 1
        assert nadia.store.missing_files() == []
        assert _row(nadia, uploads[0]).state is FileState.REPEATED


def test_the_first_file_of_a_series_goes_up_again_and_its_successor_keeps_counting(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker, nadia, greta = (world.computer(name) for name in ("iker", "nadia", "greta"))
        first, second = _send(world, iker, 2)
        _exchange(world, nadia)
        del world.store.files[first]

        _exchange(world, greta, nadia, greta)

        # The late first file passes the rule of the series that the second file names, so the
        # second file keeps counting where it counted before its predecessor (UC-10 E14.2).
        assert _row(greta, second).state is FileState.ACCEPTED
        assert _identifiers(greta) == _identifiers(nadia)
        assert len(greta.arrived()) == 2


def _add_a_byte(content: bytes) -> bytes:
    """Add one byte inside the first record, as damage by the storage would; the size changes."""
    place = content.index(b"\n") + 10
    return content[:place] + b"x" + content[place:]


def _rename_an_answer(content: bytes) -> bytes:
    """Change a record's text, as someone editing the file would; the size changes."""
    return content.replace(b'"n":0', b'"n":10', 1)


def _remove_the_stamps(content: bytes) -> bytes:
    """Remove both notaries' stamps from the last line, so the file would count later (E16)."""
    return with_stamps(content, ())


@pytest.mark.parametrize("alter", [_add_a_byte, _rename_an_answer, _remove_the_stamps])
def test_an_altered_file_stays_rejected_and_its_original_counts_from_its_stamps(
    tmp_path: Path, alter: Callable[[bytes], bytes]
) -> None:
    with world_in(tmp_path) as world:
        iker, nadia, greta = (world.computer(name) for name in ("iker", "nadia", "greta"))
        (path,) = _send(world, iker, 1)
        _exchange(world, nadia)
        original = world.store.files[path]
        world.store.files[path] = alter(original)

        _exchange(world, nadia, greta)

        # Nadia's computer holds the original and finds the store's copy changed, so it uploads
        # the original again. Both computers mark the altered copy rejected with the same reason,
        # and count the original from its stamps (UC-10 E13, E16).
        uploads = [name for name, content in world.store.files.items() if content == original]
        assert len(uploads) == 1
        for computer in (nadia, greta):
            assert _row(computer, path).state is FileState.REJECTED
            assert _row(computer, uploads[0]).state is FileState.ACCEPTED
        assert _row(nadia, path).reason == _row(greta, path).reason
        assert len(nadia.store.files_in(FileState.ACCEPTED)) == 1
        assert [arrival.key for arrival in greta.arrived()] == [
            arrival.key for arrival in nadia.arrived()
        ]


def test_a_copy_with_later_stamps_is_no_whole_copy_when_the_original_is_lost(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker, nadia, greta = (world.computer(name) for name in ("iker", "nadia", "greta"))
        (path,) = _send(world, iker, 1)
        _exchange(world, nadia)
        original = world.store.files[path]
        fingerprint = _row(nadia, path).fingerprint
        assert fingerprint is not None
        world.advance()
        # A notary stamps any fingerprint on request, so someone may upload the same file with
        # genuine stamps of a later time (D-597).
        later = [encode_stamp(notary.stamp_fingerprint(fingerprint)) for notary in world.notaries]
        copy = "shared/records/2030-01-08/copy.jsonl"
        world.store.files[copy] = with_stamps(original, later)
        _exchange(world, nadia)
        del world.store.files[path]

        _exchange(world, nadia, greta)

        # The copy has the original's size, yet its records would count from the later stamps,
        # so Nadia's computer marked it rejected and never takes it for a whole copy. Nadia's
        # computer therefore uploads the original again, and Greta counts the original from its
        # own stamps (UC-10 E14.2, E16.1, D-601).
        assert len(world.store.files[copy]) == len(original)
        assert _row(nadia, copy).state is FileState.REJECTED
        (upload,) = (name for name, content in world.store.files.items() if content == original)
        assert upload != path
        assert [arrival.key for arrival in greta.arrived()] == [
            arrival.key for arrival in nadia.arrived()
        ]


def test_two_holders_that_upload_at_once_add_nothing(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        computers = [world.computer(name) for name in ("iker", "nadia", "olga", "greta")]
        iker, nadia, olga, greta = computers
        (path,) = _send(world, iker, 1)
        _exchange(world, nadia, olga)
        original = world.store.files.pop(path)
        _exchange(world, nadia)
        # Olga's computer looks before Nadia's upload reaches the store, so it uploads too.
        (first_upload,) = (
            name for name, content in world.store.files.items() if content == original
        )
        aside = world.store.files.pop(first_upload)
        _exchange(world, olga)
        world.store.files[first_upload] = aside
        uploads = sorted(name for name, content in world.store.files.items() if content == original)

        _exchange(world, greta, nadia, olga, iker, greta)

        # Each computer counts one upload and marks the other repeated (UC-10 E17.1, D-601).
        assert len(uploads) == 2
        assert (
            sorted(name for name, content in world.store.files.items() if content == original)
            == uploads
        )
        states = sorted(_row(greta, upload).state for upload in uploads)
        assert states == [FileState.ACCEPTED, FileState.REPEATED]
        assert len(greta.arrived()) == 1
        assert all(computer.store.missing_files() == [] for computer in computers)


def test_a_store_that_refuses_the_upload_leaves_the_file_named_for_the_next_exchange(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker, nadia = world.computer("iker"), world.computer("nadia")
        (first,) = _send(world, iker, 1)
        _exchange(world, nadia)
        _send(world, iker, 1)
        original = world.store.files.pop(first)
        world.store.refuse = lambda: CloudStoreFullError("the store is full")

        _exchange(world, nadia)
        handled = len(nadia.collector.handled)
        named = nadia.store.missing_files()
        world.store.refuse = None
        _exchange(world, nadia, nadia)

        # The refused upload ends the exchange after the new file applied (D-591). The lost file
        # stays named until an exchange uploads it and a later listing finds it (UC-10 E14).
        assert handled == 2
        assert named == [(iker.key, "shared", 1)]
        assert original in world.store.files.values()
        assert nadia.store.missing_files() == []


def test_a_lost_file_of_answers_waits_for_room_and_a_lost_revocation_uses_the_reserve(
    tmp_path: Path,
) -> None:
    room = FakeRoom(ROOMY)
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        nadia = world.computer("nadia", room=RoomWatchParts(room))
        (answers,) = _send(world, iker, 1)
        iker.append(record_type="ComputerKeyRevocation")
        _exchange(world, iker, nadia)
        (revocation,) = set(_paths_of(world, iker)) - {answers}
        lost = {path: world.store.files.pop(path) for path in (answers, revocation)}
        before = set(world.store.files.values())
        room.reading = RESERVE_LEFT

        _exchange(world, nadia)
        added = set(world.store.files.values()) - before
        named = nadia.store.missing_files()
        room.reading = ROOMY
        _exchange(world, nadia)

        # While only the reserve is left, the store counts as full for the answers, so their file
        # stays named missing (UC-10 E3.1, E14.1). The revocation's file goes up at once, since
        # D-891 keeps the reserve for such acts.
        assert added == {lost[revocation]}
        assert (iker.key, "shared", 1) in named
        # Once the reading shows room again, the next exchange uploads the file of answers.
        assert lost[answers] in world.store.files.values()


class _ReadsSharedWritesOther:
    """A computer that reads the shared folder and writes only another folder."""

    def written(self) -> tuple[SharedFolder, ...]:
        """Name the one folder that the computer writes."""
        return (SharedFolder(folder="coordinators", shared_by="the founder"),)

    def readable(self) -> tuple[SharedFolder, ...]:
        """Name the shared folder, which the computer reads."""
        return (SHARED,)


def test_a_computer_that_does_not_write_the_folder_names_the_lost_file_and_uploads_nothing(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        reader = world.computer("reader", plan=_ReadsSharedWritesOther())
        (path,) = _send(world, iker, 1)
        _exchange(world, reader)
        del world.store.files[path]

        _exchange(world, reader)

        assert reader.store.missing_files() == [(iker.key, "shared", 1)]
        assert world.store.files == {}


def test_a_computer_that_does_not_write_the_folder_keeps_counting_a_held_file_that_was_altered(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker, nadia = world.computer("iker"), world.computer("nadia")
        reader = world.computer("reader", plan=_ReadsSharedWritesOther())
        (path,) = _send(world, iker, 1)
        _exchange(world, nadia, reader)
        original = world.store.files[path]
        world.store.files[path] = _add_a_byte(original)
        before = dict(world.store.files)

        _exchange(world, reader)
        row, named, counted = _row(reader, path), reader.store.missing_files(), reader.arrived()
        stored = dict(world.store.files)
        _exchange(world, nadia, reader)

        # The store keeps no whole copy, and the reader does not write the shared folder. The
        # reader therefore keeps the altered copy's accepted row, so the file's record still
        # counts, and names the file missing without an upload (UC-10 E14.1). Once Nadia's
        # computer uploads the original, the reader counts the file from the upload and marks
        # the altered copy rejected (UC-10 E13.1, E16.1).
        assert row.state is FileState.ACCEPTED
        assert named == [(iker.key, "shared", 1)]
        assert len(counted) == 1
        assert stored == before
        (upload,) = (name for name, content in world.store.files.items() if content == original)
        assert _row(reader, path).state is FileState.REJECTED
        assert _row(reader, upload).state is FileState.ACCEPTED
        assert reader.store.missing_files() == []
        assert _identifiers(reader) == _identifiers(nadia)


def _fork(world: World, iker: Computer, records: int = 2) -> dict[str, bytes]:
    """Send Iker's files 1 and 2, then a second file 1 of his key with other records.

    The second file 1 stands for a copy of Iker's computer that signs with his key, so his key
    holds two files numbered 1. The store keeps none of the three, and the test places them.

    Args:
        world: The world of the test.
        iker: The author of files 1 and 2.
        records: The number of records in the second file 1.

    Returns:
        The bytes of file 2 under «second» and of the second file 1 under «forged».
    """
    first, second = _send(world, iker, 2)
    held = {"second": world.store.files.pop(second)}
    del world.store.files[first]
    copy = world.computer("copy", signer=iker.signer, register=False)
    copy.append(records)
    world.advance()
    copy.synchronise(REQUEST)
    (forged,) = _paths_of(world, iker)
    held["forged"] = world.store.files.pop(forged)
    return held | {"second path": second.encode(), "forged path": forged.encode()}


def test_a_file_that_counted_before_its_predecessor_fails_its_series_when_another_arrives(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        # Olga's record arrives before file 2, so a replay hands it again and a catch-up does not.
        _send(world, world.computer("olga"), 1)
        files = _fork(world, world.computer("iker"))
        second, forged = files["second path"].decode(), files["forged path"].decode()
        nadia, greta = world.computer("nadia"), world.computer("greta")
        world.store.files[second] = files["second"]
        _exchange(world, nadia)  # Applies file 2 while no file 1 lies in the store.
        counted_before = len(nadia.arrived())
        handed = len(nadia.collector.handled)
        del world.store.files[second]
        world.store.files[forged] = files["forged"]
        _exchange(world, greta)  # Applies the second file 1 before file 2.
        world.store.files[second] = files["second"]

        _exchange(world, nadia, greta)

        # File 2 names another file 1, so it fails its series on both computers, whatever order
        # they read the files in, and its record counts nowhere (UC-10 E14.2, D-581). The second
        # file 1 lands after Nadia's checkpoint, so only the withdrawal changes her count. Her
        # modules receive every record again without file 2's, Olga's included, as Greta's
        # received them (D-585, D-694).
        assert counted_before == 2
        assert _row(nadia, second).state is FileState.REJECTED
        assert _row(greta, second).state is FileState.REJECTED
        assert _row(nadia, second).reason == _row(greta, second).reason
        assert _identifiers(nadia) == _identifiers(greta)
        assert len(nadia.arrived()) == 3
        assert _handed_since(nadia, handed) == _handed_since(greta, 0) == _arrivals(greta)


def test_a_withdrawal_replays_the_modules_when_the_late_file_brings_as_many_records(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        files = _fork(world, world.computer("iker"), records=1)
        second, forged = files["second path"].decode(), files["forged path"].decode()
        nadia, olga, greta = (world.computer(name) for name in ("nadia", "olga", "greta"))
        world.store.files[second] = files["second"]
        _exchange(world, nadia)  # Applies file 2 while no file 1 lies in the store.
        del world.store.files[second]
        _send(world, olga, 1)
        _exchange(world, nadia)  # Olga's record moves the checkpoint past file 2's record.
        handed = len(nadia.collector.handled)
        world.store.files[forged] = files["forged"]
        _exchange(world, greta)  # Reads the second file 1 and Olga's file in order.
        world.store.files[second] = files["second"]

        _exchange(world, nadia, greta)

        # The second file 1 lands before the checkpoint with one record and file 2 leaves with
        # one, so only the withdrawal changes the count. Nadia's modules still receive every
        # record again without file 2's, as Greta's received them (UC-10 E14.2, D-585).
        assert _row(nadia, second).state is FileState.REJECTED
        assert _identifiers(nadia) == _identifiers(greta)
        assert _handed_since(nadia, handed) == _handed_since(greta, 0) == _arrivals(greta)


class _PowerCutError(Exception):
    """Stands for a power cut, which stops the exchange where it is."""


def _cut(*_: object) -> None:
    raise _PowerCutError


def test_a_power_cut_before_the_withdrawal_leaves_the_late_file_for_the_next_exchange(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with world_in(tmp_path) as world:
        files = _fork(world, world.computer("iker"))
        second, forged = files["second path"].decode(), files["forged path"].decode()
        nadia = world.computer("nadia")
        world.store.files[second] = files["second"]
        _exchange(world, nadia)  # Applies file 2 while no file 1 lies in the store.
        world.store.files[forged] = files["forged"]
        monkeypatch.setattr(nadia.store, "withdraw", _cut)
        with pytest.raises(_PowerCutError):
            _exchange(world, nadia)
        monkeypatch.undo()

        _exchange(world, nadia)

        # File 2 leaves before the second file 1 counts, so the cut leaves that file uncounted
        # and the next exchange judges it again and withdraws file 2 (D-577, UC-10 E14.2).
        assert _row(nadia, second).state is FileState.REJECTED
        assert _row(nadia, forged).state is FileState.ACCEPTED
        assert len(nadia.arrived()) == 2


def test_a_power_cut_before_a_withdrawal_by_a_file_without_stamps_leaves_that_file_unread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with world_in(tmp_path) as world:
        files = _fork(world, world.computer("iker"))
        second, forged = files["second path"].decode(), files["forged path"].decode()
        nadia = world.computer("nadia")
        world.store.files[second] = files["second"]
        _exchange(world, nadia)  # Applies file 2 while no file 1 lies in the store.
        world.store.files[forged] = _remove_the_stamps(files["forged"])
        monkeypatch.setattr(nadia.store, "withdraw", _cut)
        with pytest.raises(_PowerCutError):
            _exchange(world, nadia)
        monkeypatch.undo()

        _exchange(world, nadia)

        # A file waiting for its stamps holds its place in its series (UC-10 E11.1), and file 2
        # leaves before that file's row is written. The cut therefore leaves the second file 1
        # unread, and the next exchange reads it again and withdraws file 2 (D-577, UC-10 E14.2).
        assert _row(nadia, second).state is FileState.REJECTED
        assert _row(nadia, forged).state is FileState.WAITING_FOR_STAMPS
        assert not nadia.arrived()


def test_a_power_cut_after_the_withdrawal_leaves_a_copy_that_nobody_uploads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with world_in(tmp_path) as world:
        files = _fork(world, world.computer("iker"))
        second, forged = files["second path"].decode(), files["forged path"].decode()
        nadia = world.computer("nadia")
        world.store.files[second] = files["second"]
        _exchange(world, nadia)  # Applies file 2 while no file 1 lies in the store.
        fingerprint = _row(nadia, second).fingerprint
        assert fingerprint is not None
        world.store.files[forged] = files["forged"]
        # ExchangeStore.held opens the kept copies anew at each call, so the cut sits on the class.
        monkeypatch.setattr(HeldFiles, "forget", _cut)
        with pytest.raises(_PowerCutError):
            _exchange(world, nadia)
        monkeypatch.undo()
        before = dict(world.store.files)

        _exchange(world, nadia, nadia)

        # The cut came after the withdrawal's commit, so file 2's copy stays and only a rejected
        # row names it. A file that no row accepts no longer counts, so no exchange names it
        # missing or uploads it (UC-10 E14.1, D-577).
        assert nadia.store.held.content_of(fingerprint) == files["second"]
        assert nadia.store.missing_files() == []
        assert world.store.files == before


def test_a_power_cut_before_a_file_is_accepted_leaves_it_for_the_next_exchange_with_its_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with world_in(tmp_path) as world:
        iker, nadia = world.computer("iker"), world.computer("nadia")
        (path,) = _send(world, iker, 1)
        monkeypatch.setattr(HeldFiles, "hold", _cut)
        with pytest.raises(_PowerCutError):
            _exchange(world, nadia)
        monkeypatch.undo()

        _exchange(world, nadia)

        # The copy goes before the transaction that accepts the file, so the cut leaves the file
        # unaccepted, and the next exchange reads it again and keeps its copy. A computer that
        # accepted a file without its copy could never upload it once the store loses it
        # (D-577, D-267).
        fingerprint = _row(nadia, path).fingerprint
        assert fingerprint is not None
        assert _row(nadia, path).state is FileState.ACCEPTED
        assert nadia.store.held.content_of(fingerprint) == world.store.files[path]


def _handed_since(computer: Computer, start: int) -> list[tuple[object, object]]:
    """List the arrived records that the computer's modules received from a handing on."""
    return [
        (record.identifier, arrival)
        for record, arrival in computer.collector.handled[start:]
        if arrival is not None
    ]


def _arrivals(computer: Computer) -> list[tuple[object, object]]:
    return [(arrival.record.identifier, arrival.key) for arrival in computer.arrived()]


def _renumber(content: bytes) -> bytes:
    """Change file 2's number in its signed first line; the size changes (UC-10 E21.1)."""
    return content.replace(b'"number":2', b'"number":12', 1)


def _move_to_the_coordinators(content: bytes) -> bytes:
    """Change the folder that the signed first line names; the size changes (UC-10 E22)."""
    return content.replace(b'"folder":"shared"', b'"folder":"coordinators"', 1)


@pytest.mark.parametrize("edit", [_renumber, _move_to_the_coordinators])
def test_the_author_keeps_sending_after_someone_edits_the_first_line_of_its_own_file(
    tmp_path: Path, edit: Callable[[bytes], bytes]
) -> None:
    with world_in(tmp_path) as world:
        iker, greta = world.computer("iker"), world.computer("greta")
        _, second = _send(world, iker, 2)
        original = world.store.files[second]
        world.store.files[second] = edit(original)

        _exchange(world, iker, iker)
        _send(world, iker, 1)
        _exchange(world, greta)

        # The edited copy fails its check, so it is no file of Iker's key that his computer
        # forgot (UC-10 E12.1). His computer rejects it, uploads the original and keeps sending,
        # and Greta counts his three records (UC-10 E13).
        assert world.store.files[second] != original
        assert _row(iker, second).state is FileState.REJECTED
        assert _row(greta, second).state is FileState.REJECTED
        assert sum(content == original for content in world.store.files.values()) == 1
        assert len(greta.arrived()) == 3
        assert _identifiers(greta) == _identifiers(iker)


class _CountingStore(HalfWritingStore):
    """The world's fake store, which also lists each path that a computer read."""

    def __init__(self) -> None:
        """Start with no read."""
        super().__init__()
        self.reads: list[str] = []

    def read_file(self, path: str) -> bytes:
        """Note the path and read the file.

        Args:
            path: The file's path.

        Returns:
            The file's bytes.
        """
        self.reads.append(path)
        return super().read_file(path)


def test_an_exchange_downloads_an_altered_copy_once_and_no_whole_held_file(
    tmp_path: Path,
) -> None:
    store = _CountingStore()
    with world_in(tmp_path, store) as world:
        iker, nadia = world.computer("iker"), world.computer("nadia")
        paths = _send(world, iker, 3)
        _exchange(world, nadia)
        original = store.files[paths[0]]
        store.files[paths[0]] = _rename_an_answer(original)
        store.reads.clear()

        _exchange(world, nadia)
        first_reads = list(store.reads)
        store.reads.clear()
        _exchange(world, nadia)

        # The listing's sizes show which held file changed, so the holder reads only the altered
        # copy, once, to judge it again (QA-4, UC-10 E13.1); a later exchange reads nothing.
        assert first_reads == [paths[0]]
        assert not store.reads
        assert sum(content == original for content in store.files.values()) == 1


def _rebuild(computer: Computer) -> None:
    """Drop the computer's module tables and create them empty, as an update that changes them."""
    computer.own.connection.execute("PRAGMA user_version = 0")
    prepare_own_file(computer.own.connection, TABLES)


def test_a_holder_whose_module_file_was_rebuilt_still_uploads_a_lost_file(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker, nadia, greta = (world.computer(name) for name in ("iker", "nadia", "greta"))
        first, _ = _send(world, iker, 2)
        _exchange(world, nadia)
        original = world.store.files.pop(first)
        _rebuild(nadia)

        _exchange(world, nadia)
        named = nadia.store.missing_files()
        _exchange(world, greta)

        # The update rebuilt the rows from the store, which no longer holds file 1, and the
        # copy kept apart from the module's file still goes up (S2 of D-1061, D-267).
        assert named == [(iker.key, "shared", 1)]
        (upload,) = (name for name, content in world.store.files.items() if content == original)
        assert _row(greta, upload).state is FileState.ACCEPTED
        assert len(greta.arrived()) == 2


class _StopsReadingShared:
    """A computer that writes the shared folder and stops reading it, as a test decides."""

    def __init__(self) -> None:
        """Read the shared folder at first."""
        self.reads_shared = True

    def written(self) -> tuple[SharedFolder, ...]:
        """Name the shared folder, which the computer writes."""
        return (SHARED,)

    def readable(self) -> tuple[SharedFolder, ...]:
        """Name the shared folder while the computer reads it, and another folder after."""
        if self.reads_shared:
            return (SHARED,)
        return (SharedFolder(folder="coordinators", shared_by="the founder"),)


def test_a_folder_that_the_computer_no_longer_reads_has_no_missing_file(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        plan = _StopsReadingShared()
        reader = world.computer("reader", plan=plan)
        _send(world, iker, 2)
        _exchange(world, reader)
        plan.reads_shared = False
        before = dict(world.store.files)

        _exchange(world, reader)

        # The listing leaves out a folder that the computer no longer reads, which tells nothing
        # of its files, so none of them is named missing or uploaded (UC-10 E14.1).
        assert reader.store.missing_files() == []
        assert world.store.files == before


def _settled(computer: Computer, names: Sequence[str]) -> list[ReceivedFile]:
    """Settle one file of one record per name, five minutes apart; give the accepted rows."""
    rows: list[ReceivedFile] = []
    for place, name in enumerate(names):
        file = replace(waiting_file(name, f"{place + 1:x}" * 64), key=computer.key)
        record = ReadRecord.read(encode_record(computer.record()))
        computer.store.settle(file, [record], START + dt.timedelta(minutes=5 * place))
        rows.append(_row(computer, file.path))
    return rows


def test_a_withdrawn_file_sends_the_records_after_it_back_to_the_arrival_check(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        withdrawn = _settled(iker, ("one", "two", "three"))[1]
        iker.store.judge_acts(world.acts, {})

        iker.store.withdraw(withdrawn, "the file names another file before it")
        left = iker.own.connection.execute(
            "SELECT verdict, reason FROM record ORDER BY arrived_at"
        ).fetchall()

        # A record of file 3 may rest on an act of file 2, so it waits for the arrival check of
        # acts, which judges every later record again (D-370, D-585).
        assert left == [
            ("counts", None),
            ("not counted", "the arrival check of acts has not judged it yet"),
        ]
        assert iker.store.judge_acts(world.acts, {}) == 1


def test_a_withdrawal_with_nothing_landing_raises_the_count_at_the_withdrawn_record(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        withdrawn = _settled(iker, ("one", "two"))[1]
        iker.store.judge_acts(world.acts, {})
        checkpoint = iker.arrived()[1].key
        before = iker.history.count_through(checkpoint)

        iker.store.withdraw(withdrawn, "the file names another file before it")

        # A subscriber whose checkpoint sits on the withdrawn record must replay, though no
        # record lands before it. The records alone now count one, and one per withdrawn record
        # would give back the two of before; two per record give three (UC-10 E14.2, D-585).
        assert (before, iker.history.count_through(checkpoint)) == (2, 3)


# The tests below settle files straight into the exchange's rows, as test_reused_identifiers.py
# does, and keep each file's invented bytes, as Incoming does when it accepts a file (D-267).
_KEY = ComputerKeyId("b" * 64)
_ANSWER = sample_record(record_type="Answer")
_OTHER = sample_record(record_type="Answer", number=3)
_SERIES_BROKEN = "the file names another file before it"
_TAKEN_TABLE: Final = (
    'CREATE TABLE "taken" ("copy" TEXT NOT NULL PRIMARY KEY, "body" TEXT NOT NULL,'
    ' "stamp" TEXT NOT NULL, "files" TEXT NOT NULL) STRICT'
)

type Files = Sequence[tuple[str, int, Record]]
"""The files that a computer reads, in its order: each name, stamp minute and one record."""


def _answer(value: int) -> Record:
    """Give a copy of the one answer of these tests, whose body holds the value."""
    return _ANSWER.model_copy(update={"body": {"value": value}})


class _Module:
    """A module that keeps each copy that its bus hands on, and counts the handings."""

    def __init__(self, folder: Path) -> None:
        tables = Tables(Module.MEDIA, (_TAKEN_TABLE, *SUBSCRIBER_STATEMENTS))
        self.own = OwnFile.prepare(open_file(folder / "module.sqlite3"), tables)
        self.handings = 0
        self.subscriber = Subscriber(
            Module.MEDIA, self.own, {"Answer": self}, rebuilt={"taken": EVERY_ROW}, refusals=self
        )

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        self.handings += 1
        if arrival is not None:
            self._take(f"counted {record.identifier}", record, arrival, "")

    def refused(self, arrival: Arrival) -> None:
        self.handings += 1
        if arrival.reused is not None:
            self._take(
                f"reused {arrival.fingerprint}", arrival.record, arrival.key, str(arrival.reused)
            )

    def _take(self, copy: str, record: Record, arrival: ArrivalKey, files: str) -> None:
        self.own.connection.execute(
            "INSERT OR REPLACE INTO taken (copy, body, stamp, files) VALUES (?, ?, ?, ?)",
            (copy, json.dumps(record.body), arrival.stamp.isoformat(), files),
        )

    def taken(self) -> list[tuple[object, ...]]:
        return self.own.connection.execute("SELECT * FROM taken ORDER BY copy").fetchall()


@contextmanager
def _computer(folder: Path) -> Iterator[tuple[ExchangeStore, ArrivalHistory, _Module]]:
    folder.mkdir(parents=True)
    with open_own_file(folder) as own:
        module = _Module(folder)
        with module.own:
            yield ExchangeStore(own), ArrivalHistory(own), module


def _read(store: ExchangeStore, history: ArrivalHistory, module: _Module, files: Files) -> None:
    """Accept each file with its bytes and judge its acts, then let the module catch up."""
    for name, minute, record in files:
        line = encode_record(record)
        content = b"\n".join((b"{}", line, b"{}")) + b"\n"
        waiting = replace(waiting_file(name, name.rjust(64, "0")), content=content)
        file = replace(waiting, key=_KEY, folder="shared", number=1)
        store.settle(file, [ReadRecord.read(line)], stamp_at(minute))
        store.judge_acts(EveryActCounts(), {})
    module.subscriber.catch_up(history, Waiting(History()))


def _withdraw_two(store: ExchangeStore, history: ArrivalHistory, module: _Module) -> None:
    """Withdraw the file «two» as ``Incoming._check_successor`` does, then judge and catch up."""
    store.withdraw(_row_of(store, "two"), _SERIES_BROKEN)
    store.judge_acts(EveryActCounts(), {})
    module.subscriber.catch_up(history, Waiting(History()))


def _row_of(store: ExchangeStore, name: str) -> ReceivedFile:
    row = store.file_at(waiting_file(name, "0").path)
    assert row is not None
    return row


type Kept = tuple[list[Arrival], list[tuple[object, ...]]]
"""What a computer's history lists, vacated places included, then what its module took."""


def _withdrawn_and_never_read(folder: Path, files: Files) -> tuple[Kept, Kept]:
    """Read the files on a computer that then withdraws «two», and on one that skips «two».

    Returns:
        What the withdrawing computer keeps, then what the other one keeps.
    """
    with _computer(folder / "withdrawing") as (store, history, module):
        _read(store, history, module, files)
        _withdraw_two(store, history, module)
        withdrawing = (list(history.after(None)), module.taken())
    with _computer(folder / "never") as (store, history, module):
        _read(store, history, module, [file for file in files if file[0] != "two"])
        never = (list(history.after(None)), module.taken())
    return withdrawing, never


def test_a_withdrawn_counted_copy_hands_the_count_to_a_reused_copy_and_replays_once(
    tmp_path: Path,
) -> None:
    files = [
        ("one", 30, _OTHER),
        ("two", 31, _answer(1)),
        ("gee", 32, _answer(2)),
        ("hee", 33, _answer(3)),
    ]
    with _computer(tmp_path / "withdrawing") as (store, history, module):
        _read(store, history, module, files)
        _withdraw_two(store, history, module)
        handings = module.handings

        module.subscriber.catch_up(history, Waiting(History()))

        withdrawing = (list(history.after(None)), module.taken())
        replayed = module.handings - handings
    _, never = _withdrawn_and_never_read(tmp_path / "pair", files)

    # Of the copies with other content, gee's has the earliest stamp, so it counts once «two»
    # leaves and hee's stays reused, as on a computer that never read «two» (UC-10 E17.2,
    # D-601). The replay saves the history's count, so the next catch-up hands nothing again
    # (C52 of D-1079).
    assert withdrawing == never
    assert [(item.key.stamp, item.reused is None) for item in never[0]] == [
        (stamp_at(30), True),
        (stamp_at(32), True),
        (stamp_at(33), False),
    ]
    assert replayed == 0


def test_a_withdrawn_reused_copy_leaves_the_history_and_tells_nobody(tmp_path: Path) -> None:
    files = [("gee", 31, _answer(1)), ("two", 32, _answer(2))]

    withdrawing, never = _withdrawn_and_never_read(tmp_path, files)

    # The reused copy came with «two», so no coordinator hears of it (UC-10 E17.2, D-583).
    assert withdrawing == never
    assert [item.reused for item in withdrawing[0]] == [None]


def test_a_withdrawn_earlier_copy_gives_the_count_back_to_the_later_one(tmp_path: Path) -> None:
    files = [("gee", 32, _answer(1)), ("two", 31, _answer(1))]

    withdrawing, never = _withdrawn_and_never_read(tmp_path, files)

    # «Two» took the count from gee's copy of the same line and left a vacated place at minute
    # 32. Both go with «two», and gee's copy counts at its own stamp (UC-10 E17.1, D-601).
    assert withdrawing == never
    assert [(item.key.stamp, item.vacated) for item in withdrawing[0]] == [(stamp_at(32), False)]


def test_a_withdrawn_first_copy_leaves_the_count_to_the_same_line_in_a_later_file(
    tmp_path: Path,
) -> None:
    files = [("two", 31, _answer(1)), ("gee", 32, _answer(1))]

    withdrawing, never = _withdrawn_and_never_read(tmp_path, files)

    # Gee's copy left no row, as a later copy of the same line adds nothing, so the kept bytes
    # of gee's file give it back its count (UC-10 E17.1, D-601, D-267).
    assert withdrawing == never
    assert [item.key.stamp for item in withdrawing[0]] == [stamp_at(32)]


def test_a_withdrawn_reused_copy_leaves_its_line_to_the_earliest_copy_in_a_later_file(
    tmp_path: Path,
) -> None:
    files = [
        ("gee", 31, _answer(1)),
        ("two", 32, _answer(2)),
        ("kay", 33, _answer(2)),
        ("hee", 34, _answer(2)),
        ("late", 40, _OTHER),
    ]

    withdrawing, never = _withdrawn_and_never_read(tmp_path, files)

    # Kay's and hee's copies of the reused line left no row behind the copy of «two». Once «two»
    # leaves, kay's copy, the earliest, is the reused one, and the coordinators' notice names
    # kay's file (UC-10 E17.2, D-601).
    assert withdrawing == never
    assert [(item.key.stamp, item.reused is None) for item in withdrawing[0]] == [
        (stamp_at(31), True),
        (stamp_at(33), False),
        (stamp_at(40), True),
    ]


def test_a_withdrawal_counts_each_vacated_place_that_it_takes_out(tmp_path: Path) -> None:
    files = [("gee", 33, _answer(1)), ("hee", 32, _answer(1)), ("two", 31, _answer(1))]

    (arrived, taken), (never_arrived, never_taken) = _withdrawn_and_never_read(tmp_path, files)

    # Hee's copy and then the copy of «two» each took the count, so two vacated places sit at
    # minutes 32 and 33. Without both of them in the withdrawal's count, the count at the
    # module's checkpoint stays, and the module keeps the answer of minute 31. A computer that
    # read gee before hee keeps its own vacated place, which hands nothing (C52 of D-1079).
    assert taken == never_taken
    assert [item for item in arrived if not item.vacated] == [
        item for item in never_arrived if not item.vacated
    ]


def test_a_withdrawal_takes_no_copy_from_a_file_withdrawn_before(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _computer(tmp_path / "withdrawing") as (store, history, module):
        _read(store, history, module, [("two", 31, _answer(1)), ("tre", 32, _answer(1))])
        monkeypatch.setattr(HeldFiles, "forget", _cut)
        with pytest.raises(_PowerCutError):
            store.withdraw(_row_of(store, "tre"), _SERIES_BROKEN)
        monkeypatch.undo()

        _withdraw_two(store, history, module)

        kept = (list(history.after(None)), module.taken())

    # The cut kept the bytes of «tre», whose row now rejects it, so its copy counts nowhere, as
    # on a computer that read neither file (D-577, UC-10 E14.2).
    assert kept == ([], [])


def test_a_power_cut_inside_a_withdrawal_still_replays_the_modules_when_it_runs_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = [("two", 31, _answer(1)), ("gee", 32, _answer(1)), ("late", 40, _OTHER)]
    noted = HeldFiles.note_withdrawn

    def _noted_then_cut(held: HeldFiles, fingerprint: Fingerprint, arrivals: int) -> None:
        noted(held, fingerprint, arrivals)
        raise _PowerCutError

    with _computer(tmp_path / "withdrawing") as (store, history, module):
        _read(store, history, module, files)
        monkeypatch.setattr(HeldFiles, "note_withdrawn", _noted_then_cut)
        with pytest.raises(_PowerCutError):
            store.withdraw(_row_of(store, "two"), _SERIES_BROKEN)
        monkeypatch.undo()
        module.subscriber.catch_up(history, Waiting(History()))

        _withdraw_two(store, history, module)

        taken = module.taken()
    _, (_, never) = _withdrawn_and_never_read(tmp_path / "pair", files)

    # The module caught up with the count that the cut left. The second run moves the answer
    # from minute 31 to minute 32, before the module's checkpoint at minute 40, so only its own
    # note changes that count and makes the module replay (D-577, C52 of D-1079).
    assert taken == never
