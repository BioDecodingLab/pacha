"""The waiting records of a computer leave out each line that already arrived (D-370, D-1091).

PACHA can stop after the cloud store took a file and before the outbox let its records go. The
outbox then still holds records that the computer reads back from its own file. The first two
tests put a sent record into the outbox once more, which gives that state over real files.

A record can also stand neither among the waiting records nor in the history. The other tests
check that the waiting list tells of each such state, so that no module takes the record for one
that does not exist (D-577).
"""

import dataclasses
from pathlib import Path
from typing import NoReturn

import pytest

from pacha.synchronisation.exchange_store import FileState
from pacha.synchronisation.ports import CloudStoreUnreachableError
from tests.support.bus import PowerCutError
from tests.support.exchange_world import Computer, World, world_in


def _exchange(world: World, computer: Computer) -> None:
    # A request sends at most once a minute, so each exchange starts minutes later (D-589).
    world.advance()
    computer.synchronise()


def _no_connection() -> CloudStoreUnreachableError:
    return CloudStoreUnreachableError("the connection stopped")


def _lose_the_connection() -> NoReturn:
    raise _no_connection()


def _cut_the_power(*_judged: object) -> NoReturn:
    message = "the power went out before the judgement"
    raise PowerCutError(message)


def test_a_record_that_the_outbox_still_holds_after_its_arrival_no_longer_waits(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        ana = world.computer("ana")
        (sent,) = ana.append(1)
        waiting_before = ana.waiting()
        ana.synchronise()

        ana.outbox.append(sent)

        assert waiting_before == [sent]
        assert ana.waiting() == []


def test_a_copy_that_reuses_an_arrived_identifier_waits_until_its_own_line_arrives(
    tmp_path: Path,
) -> None:
    # The first copy counts and the second never does, yet the second still waits until the
    # exchange reads its line (UC-10 E17).
    with world_in(tmp_path) as world:
        ana = world.computer("ana")
        (first,) = ana.append(1)
        ana.synchronise()
        second = first.model_copy(update={"body": {"n": 2}})
        ana.outbox.append(second)
        waiting_before = ana.waiting()
        world.advance()
        ana.synchronise()

        ana.outbox.append(second)

        assert waiting_before == [second]
        assert ana.waiting() == []


def test_the_two_lists_miss_a_record_from_the_end_of_its_upload_until_its_file_comes_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with world_in(tmp_path) as world:
        ana = world.computer("ana")
        # The row of a file that does not read holds no fingerprint, and it hides no missing file.
        world.store.write_file("shared/records/2030-01-07/094500-note.jsonl", b"no record file\n")
        ana.synchronise()
        ana.append(1)
        world.store.refuse = _no_connection
        _exchange(world, ana)
        packed = ana.waiting_records.completes_history()
        world.store.refuse = None
        with monkeypatch.context() as cut:
            cut.setattr(ana.incoming, "receive", _lose_the_connection)
            _exchange(world, ana)
        sent = ana.waiting_records.completes_history()

        _exchange(world, ana)

        assert (packed, sent) == (True, False)
        assert ana.waiting_records.completes_history()


@pytest.mark.parametrize(
    ("state", "keeps_fingerprint", "complete"),
    [
        (FileState.WAITING_FOR_STAMPS, True, True),
        (FileState.REPEATED, True, True),
        # A file that broke its series came back, and none of its records counts (UC-10 E14.2).
        (FileState.REJECTED, True, True),
        # A file that waits for the act on a blanked record gives its records to neither list, and
        # neither does one that waits for its key. No check has read the second one yet.
        (FileState.WAITING_FOR_ACT, True, False),
        (FileState.WAITING_FOR_KEY, False, False),
        # Someone edited the file in the store first, so the check rejected it (UC-10 E13).
        (FileState.REJECTED, False, False),
    ],
)
def test_a_sent_file_is_back_once_its_row_has_its_fingerprint_and_waits_for_no_act(
    tmp_path: Path, state: FileState, *, keeps_fingerprint: bool, complete: bool
) -> None:
    with world_in(tmp_path) as world:
        ana = world.computer("ana")
        ana.append(1)
        ana.synchronise()
        (file,) = ana.store.files_in(FileState.ACCEPTED)

        fingerprint = file.fingerprint if keeps_fingerprint else None
        ana.store.note_file(dataclasses.replace(file, state=state, fingerprint=fingerprint))

        assert ana.waiting_records.completes_history() is complete


def test_the_two_lists_miss_the_records_that_nothing_judged_since_a_power_cut(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with world_in(tmp_path) as world:
        ana, iker = world.computer("ana"), world.computer("iker")
        iker.append(1)
        iker.synchronise()
        with monkeypatch.context() as cut:
            cut.setattr(ana.store, "judge_acts", _cut_the_power)
            with pytest.raises(PowerCutError):
                _exchange(world, ana)
        after_the_cut = ana.waiting_records.completes_history()

        _exchange(world, ana)

        assert not after_the_cut
        assert ana.waiting_records.completes_history()
