"""The exchange of record files between computers, run over a fake cloud store.

Each test builds a world of its own: computers with their own folders and SQLite files, one
cloud store, one clock and two notaries (D-583). The tests read what a computer sent through
the store and what arrived through the history that the bus reads (D-694).
"""

# pylint: disable=no-member  # World.store narrows the store's type by an isinstance check that Pylint does not follow.

from collections.abc import Callable
from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import SynchronisationScope, SynchronisationTrigger, TaskKind
from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.records import Verdict
from pacha.synchronisation.errors import KeyFilesNotRemembered
from pacha.synchronisation.exchange_store import ExchangeOutcome, FileState
from pacha.synchronisation.file_parts import last_line_of, record_lines_of
from pacha.synchronisation.ports import CloudStoreFullError, CloudStoreRefusedError
from tests.support.exchange_world import SHARED, Computer, World, world_in

REQUEST = SynchronisationTrigger.REQUEST
CLOCK = SynchronisationTrigger.CLOCK


def _stored(world: World) -> list[str]:
    return sorted(world.store.files)


def test_a_request_sends_what_waits_and_every_computer_receives_it(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        nadia = world.computer("nadia")
        sent = iker.append(3)

        iker.synchronise(REQUEST)
        world.advance()
        nadia.synchronise(REQUEST)

        assert _ids(nadia) == sorted(r.identifier for r in sent)
        assert {a.record.verdict for a in nadia.arrived()} == {Verdict.COUNTS}
        assert iker.outbox.records_for(SHARED) == []
        # The author's own records arrive too, once their file passed the check at the store.
        assert len(iker.arrived()) == 3


def test_every_file_carries_the_stamps_of_two_notaries(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        iker.append(2)

        iker.synchronise(REQUEST)

        (path,) = _stored(world)
        assert path.startswith("shared/records/2030-01-07/093000-")
        assert path.endswith("-0001.jsonl")
        assert len(last_line_of(world.store.files[path]).stamps) == 2


def test_a_clock_exchange_sends_only_after_fifteen_minutes(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        iker.append()
        iker.synchronise(REQUEST)
        iker.append()

        world.advance(10)
        iker.synchronise(CLOCK)
        assert len(_stored(world)) == 1
        world.advance(5)
        iker.synchronise(CLOCK)

        assert len(_stored(world)) == 2
        assert iker.exchange.minutes_since_last_send() == 0


def test_an_urgent_act_goes_up_at_once(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        iker.append()
        iker.synchronise(REQUEST)
        iker.append()

        world.advance(1)
        iker.synchronise(SynchronisationTrigger.URGENT_ACT)

        assert len(_stored(world)) == 2


def test_a_second_request_within_a_minute_only_receives(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        iker.append()
        iker.synchronise(REQUEST)
        iker.append()

        world.advance(0.5)
        iker.synchronise(REQUEST)

        assert len(_stored(world)) == 1
        assert len(iker.outbox.records_for(SHARED)) == 1


def test_a_file_sent_while_no_notary_answers_waits_for_its_stamps(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        nadia = world.computer("nadia")
        sent = iker.append(2)
        world.silence_notaries()

        iker.synchronise(REQUEST)
        world.advance()
        nadia.synchronise(REQUEST)

        (path,) = _stored(world)
        assert last_line_of(world.store.files[path]).stamps == ()
        assert not nadia.arrived()
        (waiting,) = nadia.store.files_in(FileState.WAITING_FOR_STAMPS)
        assert waiting.reason == "the file waits for the stamps of two notaries"
        # The author's own computer still shows its answers as waiting (D-1091).
        assert {r.identifier for r in iker.waiting()} == {r.identifier for r in sent}


def test_the_next_file_carries_the_stamps_and_every_computer_counts_the_file(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        nadia = world.computer("nadia")
        sent = iker.append(2)
        world.silence_notaries()
        iker.synchronise(REQUEST)
        world.silence_notaries(silent=False)

        world.advance()
        iker.synchronise(REQUEST)  # Obtains the stamps and queues them.
        world.advance()
        iker.synchronise(REQUEST)  # Sends the next file, which carries them.
        world.advance()
        nadia.synchronise(REQUEST)

        identifiers = _ids(nadia)
        assert identifiers[:2] == sorted(r.identifier for r in sent)
        assert nadia.arrived()[2].record.type == "FileStamps"
        assert nadia.store.files_in(FileState.WAITING_FOR_STAMPS) == []
        assert _ids(iker) == identifiers


def test_a_file_half_sent_is_sent_again_whole_and_applied_once(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        nadia = world.computer("nadia")
        sent = iker.append(3)
        world.store.cut_next_write = True

        iker.synchronise(REQUEST)
        world.advance()
        nadia.synchronise(REQUEST)

        assert iker.work.tasks[-1].state == "failed"
        assert len(iker.outbox.records_for(SHARED)) == 3
        assert not nadia.arrived()
        assert nadia.store.files_in(FileState.REJECTED) == []

        world.advance()
        iker.synchronise(CLOCK)  # A clock exchange completes the file whatever the interval.
        world.advance()
        nadia.synchronise(REQUEST)

        assert len(_stored(world)) == 1
        assert _ids(nadia) == sorted(r.identifier for r in sent)


@pytest.mark.parametrize(
    ("error", "outcome"),
    [
        (lambda: CloudStoreFullError("full"), ExchangeOutcome.FULL),
        (lambda: CloudStoreRefusedError("refused"), ExchangeOutcome.REFUSED),
    ],
)
def test_a_store_that_refuses_the_computer_leaves_the_records_waiting(
    tmp_path: Path, error: Callable[[], Exception], outcome: ExchangeOutcome
) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        iker.append(2)
        world.store.refuse = error

        iker.synchronise(REQUEST)

        assert len(iker.outbox.records_for(SHARED)) == 2
        assert iker.work.tasks[-1].failure is not None
        assert _last_outcome(iker) == outcome.value


def test_a_store_that_cannot_be_reached_ends_the_exchange_without_an_error(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        iker.append(2)
        world.store.unreachable = True

        iker.synchronise(REQUEST)

        assert len(iker.outbox.records_for(SHARED)) == 2
        assert _last_outcome(iker) == ExchangeOutcome.UNREACHABLE.value
        assert [(t.kind, t.state) for t in iker.work.tasks] == [
            (TaskKind.SYNCHRONISATION, "failed")
        ]


def test_the_exchange_is_listed_as_background_work_that_finishes(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        iker.append()

        iker.synchronise(REQUEST, SynchronisationScope.RECORDS_ONLY)

        assert [(t.kind, t.state) for t in iker.work.tasks] == [
            (TaskKind.SYNCHRONISATION, "finished")
        ]


def test_a_file_that_fails_its_signature_is_rejected_with_its_reason(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        nadia = world.computer("nadia")
        iker = world.computer("iker")
        nadia.append(2)
        nadia.synchronise(REQUEST)
        (path,) = _stored(world)
        content = world.store.files[path]
        last = last_line_of(content)
        forged = content.replace(last.signature.encode(), ("0" * 128).encode())
        world.store.write_file(path, forged)

        world.advance()
        iker.synchronise(REQUEST)

        (rejected,) = iker.store.files_in(FileState.REJECTED)
        assert rejected.reason == "the signature of the file does not check"
        assert rejected.key == nadia.key
        assert not iker.arrived()
        assert path in _stored(world)


def test_a_file_of_a_key_without_registration_waits_until_it_arrives(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        nadia = world.computer("nadia", register=False)
        iker = world.computer("iker")
        nadia.append(2)
        nadia.synchronise(REQUEST)

        world.advance()
        iker.synchronise(REQUEST)
        assert not iker.arrived()
        assert len(iker.store.files_in(FileState.WAITING_FOR_KEY)) == 1

        world.registry.add(nadia.signer)
        world.advance()
        iker.synchronise(REQUEST)

        assert len(iker.arrived()) == 2
        assert iker.store.files_in(FileState.WAITING_FOR_KEY) == []


def test_a_file_with_one_changed_record_is_rejected_whole_and_applies_nothing(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        nadia = world.computer("nadia")
        iker = world.computer("iker")
        nadia.append(2)
        nadia.synchronise(REQUEST)
        (path,) = _stored(world)
        content = world.store.files[path]
        lines = record_lines_of(content)
        edited = content.replace(lines[1], lines[1].replace(b'"n":1', b'"n":9'))
        world.store.write_file(path, edited)

        world.advance()
        iker.synchronise(REQUEST)

        # An edited record makes the file an edited one, so its untouched record does not apply
        # either, and the file stays in the store marked rejected (UC-10 E13, D-267).
        assert iker.arrived() == []
        rejected = iker.store.file_at(path)
        assert rejected is not None
        assert (rejected.state, rejected.reason) == (
            FileState.REJECTED,
            "a record of the file no longer matches the fingerprint that its author signed",
        )
        assert world.store.files[path] == edited


def test_a_byte_for_byte_copy_of_an_applied_file_stays_marked_repeated_and_adds_nothing(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        nadia = world.computer("nadia")
        iker = world.computer("iker")
        nadia.append(2)
        nadia.synchronise(REQUEST)
        (path,) = _stored(world)
        copy_path = "shared/records/2030-01-08/copy.jsonl"
        world.store.write_file(copy_path, world.store.files[path])

        world.advance()
        iker.synchronise(REQUEST)

        # The copy applies nothing twice and keeps the arrival of the file it copies (D-601).
        original, copy = iker.store.file_at(path), iker.store.file_at(copy_path)
        assert original is not None
        assert copy is not None
        assert len(iker.arrived()) == 2
        assert (original.state, copy.state) == (FileState.ACCEPTED, FileState.REPEATED)
        assert copy.arrived_at == original.arrived_at


def test_the_bus_receives_the_records_in_the_order_the_notaries_stamped_them(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        early = world.computer("early")
        late = world.computer("late")
        reader = world.computer("reader")
        first = early.append(1)
        early.synchronise(REQUEST)
        world.advance()
        second = late.append(1)
        late.synchronise(REQUEST)

        world.advance()
        reader.synchronise(REQUEST)

        assert [r.identifier for r, _ in reader.collector.handled] == [
            first[0].identifier,
            second[0].identifier,
        ]
        keys = [key for _, key in reader.collector.handled]
        assert keys == sorted(key for key in keys if key is not None)


def test_a_computer_restored_from_a_backup_refuses_to_send(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        iker.append()
        iker.synchronise(REQUEST)
        # A restore from a backup brings back the key with an outbox that never wrote the file
        # that the store holds (UC-10 E12).
        restored = world.computer("restored", signer=iker.signer)
        restored.append()

        with pytest.raises(KeyFilesNotRemembered):
            restored.synchronise(REQUEST)

        assert len(_stored(world)) == 1
        assert not restored.work.tasks
        assert len(restored.outbox.records_for(SHARED)) == 1


def test_an_exchange_logs_its_counts(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        nadia = world.computer("nadia")
        iker.append(2)
        iker.synchronise(REQUEST)
        world.advance()
        nadia.synchronise(REQUEST)

        row = nadia.own.connection.execute(
            "SELECT sent_files, sent_records, received_files, received_records, outcome,"
            " trigger, scope FROM exchange_log"
        ).fetchone()

        assert row == (0, 0, 1, 2, "completed", "Request", "RecordsAndMedia")
        assert nadia.exchange.minutes_since_last_send() is None
        assert iker.exchange.minutes_since_last_send() == 5


def _ids(computer: Computer) -> list[RecordId]:
    # Records of one file share their arrival stamp, so the identifier orders them (D-1091).
    return [arrival.record.identifier for arrival in computer.arrived()]


def _last_outcome(computer: Computer) -> str:
    row = computer.own.connection.execute(
        "SELECT outcome FROM exchange_log ORDER BY finished_at DESC LIMIT 1"
    ).fetchone()
    return str(row[0])
