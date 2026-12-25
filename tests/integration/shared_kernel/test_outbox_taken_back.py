"""The outbox takes back an act that never reached the cloud store, over a real SQLite file.

An act that needs the store marks its records, and ``write_file`` puts them into record files with
the answers that wait. Taking the act back must leave a series of files in which each file still
names the one before it (UC-01 E6, UC-10 E2, D-581).
"""

import shutil
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.identifiers import OrganisationId
from pacha.shared_kernel.records import Record, encode_record
from pacha.shared_kernel.services import (
    OUTBOX_FILE,
    FolderRule,
    OneFolder,
    RecordOutbox,
    UndecidedAct,
)
from pacha.shared_kernel.values import SentFile
from tests.support.records import sample_record, signer_for_test

_SHARED: Final = SharedFolder(folder="invented-shared-folder", shared_by="a coordinator")
_THIRD: Final = SharedFolder(folder="invented-third-folder", shared_by="a coordinator")
_ORGANISATION: Final = OrganisationId(uuid.UUID("7d2e9c41-5a3b-4f6e-9b8a-1c0d2e3f4a5b"))
_SIGNER: Final = signer_for_test()


class _ByNumber(FolderRule):
    """Sends the records numbered from 100 to the third folder and the others to the shared one."""

    def folder_of(self, record: Record) -> SharedFolder:
        return _THIRD if int(str(record.body["number"])) >= 100 else _SHARED


@pytest.fixture
def outbox(tmp_path: Path) -> Iterator[RecordOutbox]:
    with RecordOutbox(tmp_path / OUTBOX_FILE, _ByNumber()) as opened:
        yield opened


def _save_act(outbox: RecordOutbox, *numbers: int) -> UndecidedAct:
    """Save one act that needs the store, and give it as the exchange reads it."""
    with outbox.act_needing_store() as name:
        outbox.append(*(sample_record(number=number) for number in numbers))
    return _undecided(outbox)[name]


def _undecided(outbox: RecordOutbox) -> dict[uuid.UUID, UndecidedAct]:
    return {act.act: act for act in outbox.undecided_acts()}


def _write(
    outbox: RecordOutbox, folder: SharedFolder, records: list[Record], path: Path
) -> SentFile:
    written = outbox.write_file(folder, records, _ORGANISATION, _SIGNER, path)
    assert written is not None
    return written


def test_only_the_records_of_the_act_leave_and_every_later_file_of_the_series_is_forgotten(
    outbox: RecordOutbox, tmp_path: Path
) -> None:
    first, second, third = (sample_record(number=number) for number in (1, 2, 3))
    outbox.append(first)
    kept = _write(outbox, _SHARED, [first], tmp_path / "1.jsonl")
    outbox.append(second)
    act = _save_act(outbox, 10)
    with_the_act = _write(outbox, _SHARED, [second, *act.records], tmp_path / "2.jsonl")
    outbox.append(third)
    after_it = _write(outbox, _SHARED, [third], tmp_path / "3.jsonl")
    outbox.note_upload(with_the_act)

    taken = outbox.take_back([act])

    assert taken.acts == (act,)
    assert taken.files == (with_the_act, after_it)
    assert outbox.records_for(_SHARED) == [first, second, third]
    assert outbox.remembers_sending([kept])
    assert not outbox.remembers_sending([with_the_act])
    # A cancelled act could still take the third record back, since no file carries it any more.
    assert outbox.withdraw([third]).taken_back == (third,)
    # The next file takes the number that the forgotten file gave back, and none of its bytes went
    # up yet (D-581).
    assert _write(outbox, _SHARED, [second], tmp_path / "2.jsonl").number == kept.number + 1
    assert outbox.unconfirmed_uploads() == frozenset()


def test_an_act_in_two_files_of_one_series_leaves_with_both(
    outbox: RecordOutbox, tmp_path: Path
) -> None:
    act = _save_act(outbox, 1, 2)
    files = tuple(
        _write(outbox, _SHARED, [record], tmp_path / f"{place}.jsonl")
        for place, record in enumerate(act.records)
    )

    assert outbox.take_back([act]).files == files


def test_an_act_in_two_folders_leaves_both_series(outbox: RecordOutbox, tmp_path: Path) -> None:
    act = _save_act(outbox, 1, 100)
    shared = _write(outbox, _SHARED, [act.records[0]], tmp_path / "shared.jsonl")
    third = _write(outbox, _THIRD, [act.records[1]], tmp_path / "third.jsonl")

    taken = outbox.take_back([act])

    assert set(taken.files) == {shared, third}
    assert outbox.size() == 0


def test_an_act_waits_once_the_store_holds_a_later_file_of_its_series(
    outbox: RecordOutbox, tmp_path: Path
) -> None:
    act = _save_act(outbox, 1)
    file = _write(outbox, _SHARED, list(act.records), tmp_path / "1.jsonl")
    urgent = sample_record(number=2)
    outbox.append(urgent)
    _write(outbox, _SHARED, [urgent], tmp_path / "2.jsonl")
    outbox.remove([urgent])

    taken = outbox.take_back([act])

    # The later file names this one, so the store needs it as it was written (D-581).
    assert (taken.acts, taken.files) == ((), ())
    assert outbox.records_for(_SHARED) == list(act.records)
    assert outbox.remembers_sending([file])
    assert outbox.undecided_acts() == []


def test_an_act_with_one_record_in_the_store_is_decided_whole(
    outbox: RecordOutbox, tmp_path: Path
) -> None:
    act = _save_act(outbox, 1, 100)
    _write(outbox, _SHARED, [act.records[0]], tmp_path / "shared.jsonl")

    outbox.remove([act.records[0]])

    assert outbox.undecided_acts() == []
    assert outbox.records_for(_THIRD) == [act.records[1]]


def test_an_upload_stays_unconfirmed_until_its_records_leave(
    outbox: RecordOutbox, tmp_path: Path
) -> None:
    act = _save_act(outbox, 1)
    file = _write(outbox, _SHARED, list(act.records), tmp_path / "1.jsonl")
    before = outbox.undecided_acts()
    outbox.note_upload(file)
    outbox.note_upload(file)
    during = (outbox.undecided_acts(), outbox.unconfirmed_uploads())
    outbox.remove(list(act.records))

    assert [each.uploads for each in before] == [frozenset()]
    assert [each.uploads for each in during[0]] == [{file}]
    assert during[1] == {file}
    assert outbox.unconfirmed_uploads() == frozenset()


def test_an_act_is_unknown_while_the_store_may_hold_a_later_file_of_its_series(
    outbox: RecordOutbox, tmp_path: Path
) -> None:
    act = _save_act(outbox, 1)
    _write(outbox, _SHARED, list(act.records), tmp_path / "1.jsonl")
    urgent, elsewhere = sample_record(number=2), sample_record(number=100)
    outbox.append(urgent, elsewhere)
    later = _write(outbox, _SHARED, [urgent], tmp_path / "2.jsonl")

    outbox.note_upload(_write(outbox, _THIRD, [elsewhere], tmp_path / "third.jsonl"))
    after_another_folder = outbox.undecided_acts()
    # While only the reserve is left, a later file with a security act goes up first (UC-10 E3).
    outbox.note_upload(later)

    # Taking the act back would write that number a second time (D-581).
    assert [each.uploads for each in after_another_folder] == [frozenset()]
    assert [each.uploads for each in outbox.undecided_acts()] == [{later}]


def test_two_acts_keep_their_records_apart_in_the_order_they_were_saved(
    outbox: RecordOutbox,
) -> None:
    first = _save_act(outbox, 1, 2)
    second = _save_act(outbox, 3)
    outbox.append(sample_record(number=4))

    assert outbox.undecided_acts() == [first, second]
    outbox.let_wait([first.act])
    assert outbox.undecided_acts() == [second]


def test_an_act_opened_inside_another_is_refused_and_leaves_the_first_open(
    outbox: RecordOutbox,
) -> None:
    with outbox.act_needing_store():
        with pytest.raises(RuntimeError, match="still open"), outbox.act_needing_store():
            pass
        outbox.append(sample_record(number=1))

    assert len(outbox.undecided_acts()) == 1


def test_an_act_of_the_reserve_stays_one_after_a_restart_and_its_neighbours_do_not(
    tmp_path: Path,
) -> None:
    with RecordOutbox(tmp_path / OUTBOX_FILE, _ByNumber()) as outbox:
        with outbox.act_needing_store(uses_reserve=True):
            outbox.append(sample_record(number=1))
        with outbox.act_needing_store():
            outbox.append(sample_record(number=2))

    with RecordOutbox(tmp_path / OUTBOX_FILE, _ByNumber()) as again:
        acts = again.undecided_acts()

    assert [(act.records[0].body["number"], act.uses_reserve) for act in acts] == [
        (1, True),
        (2, False),
    ]


def test_a_call_that_fails_closes_its_act(outbox: RecordOutbox) -> None:
    class _CallError(Exception):
        """The call failed after its append."""

    with pytest.raises(_CallError), outbox.act_needing_store():
        raise _CallError
    outbox.append(sample_record(number=1))

    assert outbox.undecided_acts() == []


def test_a_power_cut_keeps_the_marks_and_the_lines_taken_back(tmp_path: Path) -> None:
    before, after = tmp_path / "before", tmp_path / "after"
    before.mkdir()
    after.mkdir()
    rule = OneFolder(_SHARED)
    with RecordOutbox(before / OUTBOX_FILE, rule) as outbox:
        taken, left = _save_act(outbox, 1), _save_act(outbox, 2)
        outbox.take_back([taken])
        # The copy holds what the disk holds while PACHA still runs, as after a cut (D-577).
        for file in before.iterdir():
            shutil.copy2(file, after / file.name)

    with RecordOutbox(after / OUTBOX_FILE, rule) as restarted:
        assert restarted.undecided_acts() == [left]
        with restarted.lines_taken_back() as lines:
            assert lines == [encode_record(taken.records[0])]


def test_the_lines_taken_back_stay_until_every_module_dropped_their_rows(
    outbox: RecordOutbox,
) -> None:
    class _ModuleError(Exception):
        """A module could not drop its rows."""

    outbox.take_back([_save_act(outbox, 1)])

    with pytest.raises(_ModuleError), outbox.lines_taken_back() as lines:
        raise _ModuleError
    with outbox.lines_taken_back() as again:
        pass  # Every module drops its rows this time.
    with outbox.lines_taken_back() as once_dropped:
        pass

    assert len(lines) == 1
    assert again == lines
    assert once_dropped == []
