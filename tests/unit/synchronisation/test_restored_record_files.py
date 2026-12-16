"""Unit tests of record files that a restore writes back into the cloud folder (UC-15 V5.4).

A restored file passes the arrival check of any other file: each record against its
fingerprint, the list of fingerprints against its signature, and the file against its stamps
(D-953, D-597). Each test builds a world of its own, as test_exchange does: one computer's
file leaves the store before another computer reads it, then comes back as the restore writes
it. Every person, key and record is invented.
"""

# pylint: disable=no-member  # World.store narrows the store's type by an isinstance check that Pylint does not follow.

import datetime as dt
from pathlib import Path
from typing import TYPE_CHECKING, Final

from pacha.shared_kernel.enumerations import SynchronisationTrigger
from pacha.shared_kernel.record_files import LastLine
from pacha.shared_kernel.records import LINE_END, Verdict
from pacha.shared_kernel.values import ArrivalKey
from pacha.synchronisation.adapters.notaries import NotaryList
from pacha.synchronisation.exchange_store import FileState
from pacha.synchronisation.file_parts import fingerprint_of_file, last_line_of, lines_of
from pacha.synchronisation.records import FILE_STAMPS
from pacha.synchronisation.stamps import encode_stamp
from tests.support.exchange_world import Computer, World, world_in

if TYPE_CHECKING:
    from pydantic import JsonValue

REQUEST: Final = SynchronisationTrigger.REQUEST


def _sent_unstamped(world: World) -> tuple[Computer, str]:
    """Send two answers of Iker's computer while no notary answers; give the file's path."""
    iker = world.computer("iker")
    iker.append(2)
    world.silence_notaries()
    iker.synchronise(REQUEST)
    world.silence_notaries(silent=False)
    (path,) = world.store.files
    return iker, path


def _sent_with_stamps_in_the_next_file(world: World) -> tuple[Computer, str]:
    """Send two answers without stamps, then the file that carries their stamps."""
    iker, first = _sent_unstamped(world)
    world.advance()
    iker.synchronise(REQUEST)  # Obtains the stamps and queues them.
    world.advance()
    iker.synchronise(REQUEST)  # Sends the next file, which carries them.
    return iker, first


def test_a_restored_file_whose_stamps_arrived_first_in_a_later_file_arrives(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker, first = _sent_with_stamps_in_the_next_file(world)
        nadia = world.computer("nadia")
        lost = world.store.files.pop(first)
        assert last_line_of(lost).stamps == ()
        world.advance()
        nadia.synchronise(REQUEST)
        assert [arrival.record.type for arrival in nadia.arrived()] == ["FileStamps"]

        world.store.write_file(first, lost)
        world.advance()
        nadia.synchronise(REQUEST)

        restored = nadia.store.file_at(first)
        assert restored is not None
        assert restored.state is FileState.ACCEPTED
        assert [arrival.key for arrival in nadia.arrived()] == [
            arrival.key for arrival in iker.arrived()
        ]


def test_a_restored_file_whose_record_line_changed_does_not_count_that_record(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        changed, kept = iker.append(2)
        iker.synchronise(REQUEST)
        (path,) = world.store.files
        lost = world.store.files.pop(path)
        nadia = world.computer("nadia")

        assert b'"n":0' in lost
        world.store.write_file(path, lost.replace(b'"n":0', b'"n":7', 1))
        world.advance()
        nadia.synchronise(REQUEST)

        # The changed record never counts; whether the rest of the file counts is the rule of
        # an edited file (UC-10 E13), which this test leaves open.
        assert nadia.store.file_at(path) is not None
        verdicts = {
            arrival.record.identifier: arrival.record.verdict for arrival in nadia.arrived()
        }
        assert verdicts.get(changed.identifier) is not Verdict.COUNTS
        assert verdicts.get(kept.identifier) in {None, Verdict.COUNTS}


def test_a_restored_file_whose_signed_list_changed_is_rejected_with_its_records(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        iker.append(2)
        iker.synchronise(REQUEST)
        (path,) = world.store.files
        lines = lines_of(world.store.files.pop(path))
        last = LastLine.model_validate_json(lines[-1])
        swapped = LastLine(
            fingerprints=tuple(reversed(last.fingerprints)),
            signature=last.signature,
            stamps=last.stamps,
        )
        lines[-1] = swapped.model_dump_json().encode()
        nadia = world.computer("nadia")

        world.store.write_file(path, LINE_END.join(lines) + LINE_END)
        world.advance()
        nadia.synchronise(REQUEST)

        rejected = nadia.store.file_at(path)
        assert rejected is not None
        assert rejected.state is FileState.REJECTED
        assert not nadia.arrived()


def test_stamps_that_another_key_carried_leave_a_restored_file_waiting(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        _iker, path = _sent_unstamped(world)
        greta = world.computer("greta")
        lost = world.store.files.pop(path)
        # Only the author's computer may carry the stamps of its file (D-597), so the valid
        # stamps that Greta's computer sends under its own key never fix Iker's file.
        fingerprint = fingerprint_of_file(lost)
        notaries = NotaryList(world.notaries, world.stopwatch)
        carried: list[JsonValue] = [
            encode_stamp(answer) for answer in notaries.stamp_fingerprint(fingerprint)
        ]
        greta.outbox.append(greta.record(FILE_STAMPS, file=fingerprint, stamps=carried))
        world.advance()
        greta.synchronise(REQUEST)
        nadia = world.computer("nadia")
        world.advance()
        nadia.synchronise(REQUEST)

        world.store.write_file(path, lost)
        world.advance()
        nadia.synchronise(REQUEST)

        waiting = nadia.store.file_at(path)
        assert waiting is not None
        assert waiting.state is FileState.WAITING_FOR_STAMPS


def _stamps_obtained_after_the_loss(world: World) -> tuple[Computer, str, bytes]:
    """Send Iker's file without stamps, let his computer obtain them, then lose the file.

    Returns:
        Iker's computer, the file's path and its bytes, which a restore writes back.
    """
    iker, path = _sent_unstamped(world)
    world.advance()
    iker.synchronise(REQUEST)  # Obtains the stamps and queues them for the next file.
    return iker, path, world.store.files.pop(path)


def _forged_stamps(world: World, lost: bytes, author: Computer) -> dt.datetime:
    """Send later stamps of a file from Greta's computer, in a record that names its author's key.

    The envelope's key is the sender's to write, so Greta's file claims to carry the stamps
    that only the author's next file may carry (D-597, RF-2 of the threat model).

    Returns:
        The later of the two stamps, the arrival that the forged record would give the file.
    """
    greta = world.computer("greta")
    world.advance()
    fingerprint = fingerprint_of_file(lost)
    answers = NotaryList(world.notaries, world.stopwatch).stamp_fingerprint(fingerprint)
    carried: list[JsonValue] = [encode_stamp(answer) for answer in answers]
    forged = greta.record(FILE_STAMPS, file=fingerprint, stamps=carried)
    greta.outbox.append(forged.model_copy(update={"key": author.key}))
    greta.synchronise(REQUEST)
    return max(answer.stamped_at for answer in answers)


def _drop_copies_of(world: World, file: bytes) -> None:
    """Take out of the store every copy of a file, such as a holder's repair uploads."""
    for path in [name for name, content in world.store.files.items() if content == file]:
        world.store.remove_file(path)


def _exchange(world: World, computer: Computer) -> None:
    world.advance()
    computer.synchronise(REQUEST)


def _state_at(computer: Computer, path: str) -> FileState | None:
    file = computer.store.file_at(path)
    return None if file is None else file.state


def _answer_arrivals(computer: Computer) -> list[ArrivalKey]:
    return [arrival.key for arrival in computer.arrived() if arrival.record.type == "Answer"]


def test_forged_stamps_release_no_restored_file_that_waits(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker, path, lost = _stamps_obtained_after_the_loss(world)
        nadia = world.computer("nadia")
        world.store.write_file(path, lost)
        _exchange(world, nadia)
        assert _state_at(nadia, path) is FileState.WAITING_FOR_STAMPS

        forged_at = _forged_stamps(world, lost, author=iker)
        _exchange(world, nadia)
        assert _state_at(nadia, path) is FileState.WAITING_FOR_STAMPS
        _exchange(world, iker)  # Sends Iker's next file, which carries the true stamps.
        _exchange(world, nadia)

        assert _state_at(nadia, path) is FileState.ACCEPTED
        assert _answer_arrivals(nadia) == _answer_arrivals(iker)
        assert all(key.stamp < forged_at for key in _answer_arrivals(nadia))


def test_forged_stamps_that_arrived_first_leave_a_restored_file_waiting(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker, path, lost = _stamps_obtained_after_the_loss(world)
        forged_at = _forged_stamps(world, lost, author=iker)
        nadia = world.computer("nadia")
        _exchange(world, nadia)

        world.store.write_file(path, lost)
        _exchange(world, nadia)
        assert _state_at(nadia, path) is FileState.WAITING_FOR_STAMPS
        _exchange(world, iker)  # Sends Iker's next file, which carries the true stamps.
        _exchange(world, nadia)

        assert _state_at(nadia, path) is FileState.ACCEPTED
        assert _answer_arrivals(nadia) == _answer_arrivals(iker)
        assert all(key.stamp < forged_at for key in _answer_arrivals(nadia))


def test_a_file_restored_after_forged_and_true_stamps_takes_the_true_ones(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker, path, lost = _stamps_obtained_after_the_loss(world)
        forged_at = _forged_stamps(world, lost, author=iker)
        nadia = world.computer("nadia")
        # Nadia reads the forged record first, so a table keyed by the envelope's key would
        # keep the forged stamps and ignore the true ones that come later.
        _exchange(world, nadia)
        _exchange(world, iker)  # Sends Iker's next file, which carries the true stamps.
        # Iker's computer also uploads the lost file again (UC-10 E14.2), so the test takes that
        # copy away, and the restore brings the first copy that Nadia's computer reads.
        _drop_copies_of(world, lost)
        _exchange(world, nadia)

        world.store.write_file(path, lost)
        _exchange(world, nadia)

        assert _state_at(nadia, path) is FileState.ACCEPTED
        assert _answer_arrivals(nadia) == _answer_arrivals(iker)
        assert all(key.stamp < forged_at for key in _answer_arrivals(nadia))


def _carried(computer: Computer, file: bytes, author: Computer) -> list[list[str]]:
    return computer.store.carried_stamps(fingerprint_of_file(file), author.key)


def test_a_carrying_file_restored_under_another_path_carries_its_stamps_once(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker, first = _sent_with_stamps_in_the_next_file(world)
        carrying = next(path for path in world.store.files if path != first)
        nadia = world.computer("nadia")
        world.advance()
        nadia.synchronise(REQUEST)
        unstamped = world.store.files[first]
        carried, arrived = _carried(nadia, unstamped, iker), nadia.arrived()
        assert len(carried) == 1
        # A restore into an empty folder writes the file back under a path of its own, so the
        # computer reads the record of the stamps a second time, as a repeated copy that adds
        # nothing (UC-15 V5.4, UC-10 E17).
        restored = carrying.replace("/records/", "/records/restored/", 1)
        world.store.write_file(restored, world.store.files.pop(carrying))

        world.advance()
        nadia.synchronise(REQUEST)

        copy = nadia.store.file_at(restored)
        assert copy is not None
        assert copy.state is FileState.REPEATED
        assert _carried(nadia, unstamped, iker) == carried
        assert nadia.arrived() == arrived
