"""The state of a medium's file follows from every change by its time (GF9 of docs/design/media.md).

Two computers may receive the same changes in two orders, so each walks them in time order. The
tests give the walk one case for each of its rules, and a property that an erasure outlasts every
other change, whatever its time.
"""

import dataclasses
import datetime as dt

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.file_standing import FileChange, FileStanding, NamedAct, change_in
from tests.support.clock import START
from tests.support.photo_records import PhotoRecords

AVAILABLE, BIN, ERASED = FileState.AVAILABLE, FileState.IN_THE_RECYCLE_BIN, FileState.ERASED
UNREADABLE, LOST = FileState.UNREADABLE, FileState.LOST
RESTORED = NamedAct.RESTORED_FROM_BIN


def _moment(hour: int) -> dt.datetime:
    return START + dt.timedelta(hours=hour)


def _change(
    state: FileState, hour: int, reason: str | None = None, act: NamedAct | None = None
) -> FileChange:
    return FileChange(state, reason, _moment(hour), _moment(hour), act)


def _walk(*changes: FileChange) -> FileStanding:
    standing = FileStanding()
    for change in changes:
        standing = standing.after(change)
    return standing


def test_the_latest_change_gives_the_state_with_its_reason_and_its_time() -> None:
    standing = _walk(_change(UNREADABLE, 1), _change(BIN, 2, "shows a face"))

    assert (standing.state, standing.reason, standing.since) == (BIN, "shows a face", _moment(2))


def test_a_change_older_than_the_one_that_gave_the_state_changes_nothing() -> None:
    binned = _walk(_change(BIN, 3, "shows a face"))

    # A restore and a lost mark both change a file in the bin when they come after its act.
    assert binned.after(_change(AVAILABLE, 2, act=RESTORED)) == binned
    assert binned.after(_change(LOST, 2, "no copy")) == binned


@pytest.mark.parametrize("hour", [1, 5], ids=["an older erasure", "a later erasure"])
def test_an_erasure_is_final_whatever_the_time_of_the_other_act(hour: int) -> None:
    # One coordinator restores the file at 3 while another erases it (UC-10 V7, D-956).
    erasure = _change(ERASED, hour, "asked for it")
    restore = _change(AVAILABLE, 3, act=RESTORED)

    states = {
        _walk(_change(BIN, 0, "blurred"), *acts).state
        for acts in ((erasure, restore), (restore, erasure))
    }

    assert states == {ERASED}


@pytest.mark.parametrize("before", [AVAILABLE, UNREADABLE, FileState.UNVERIFIED])
def test_a_file_in_the_bin_keeps_the_state_that_a_restore_gives_back(before: FileState) -> None:
    binned = _walk(_change(before, 1), _change(BIN, 2, "blurred"))

    assert binned.before_bin is before
    # A second coordinator's act on the same file replaces no kept state.
    assert binned.after(_change(BIN, 3, "blurred too")).before_bin is before


@pytest.mark.parametrize("before", [AVAILABLE, UNREADABLE])
def test_a_restore_takes_a_file_out_of_the_bin(before: FileState) -> None:
    binned = _walk(_change(before, 1), _change(BIN, 2, "blurred"))

    restored = binned.after(_change(before, 3, act=RESTORED))

    assert (restored.state, restored.reason, restored.since) == (before, None, _moment(3))


@pytest.mark.parametrize("gone", [BIN, ERASED])
@pytest.mark.parametrize("state", [AVAILABLE, UNREADABLE, FileState.UNVERIFIED, FileState.RETAINED])
def test_a_change_that_names_no_act_leaves_a_gone_file_as_it_is(
    gone: FileState, state: FileState
) -> None:
    standing = _walk(_change(gone, 1, "blurred"))

    # An import, a restore from the backup or a move, on a computer that had not received the act.
    assert standing.after(_change(state, 4)) == standing


@pytest.mark.parametrize("gone", [BIN, ERASED])
def test_a_lost_mark_on_a_gone_file_only_has_its_sequence_answered_without_it(
    gone: FileState,
) -> None:
    standing = _walk(_change(gone, 1, "blurred"))

    marked = standing.after(_change(LOST, 2, "no copy"))

    assert marked == dataclasses.replace(standing, left_out=True)
    assert marked.after(_change(AVAILABLE, 3)) == marked


@pytest.mark.parametrize("gone", [BIN, ERASED])
@pytest.mark.parametrize("act", [NamedAct.SEQUENCE_TO_REPAIR, NamedAct.ANIMAL_TO_REPAIR])
def test_a_repair_changes_nothing_of_a_file_that_is_gone(gone: FileState, act: NamedAct) -> None:
    standing = _walk(_change(gone, 1, "blurred"))

    # Its writer may have seen the file unreadable, before the coordinator's act reached her.
    assert standing.after(_change(gone, 2, act=act)) == standing
    assert standing.after(_change(UNREADABLE, 2, act=act)) == standing


@pytest.mark.parametrize("claimed", [BIN, ERASED])
def test_a_repair_never_takes_a_file_out_of_use(claimed: FileState) -> None:
    # Any member may sign a repair, and only a coordinator takes a file out of use (D-190).
    forged = _change(claimed, 1, act=NamedAct.SEQUENCE_TO_REPAIR)

    assert _walk(forged) == FileStanding()


def test_a_repair_of_a_file_in_use_makes_it_unreadable() -> None:
    assert _walk(_change(UNREADABLE, 1, act=NamedAct.ANIMAL_TO_REPAIR)).state is UNREADABLE


def test_a_repair_older_than_the_last_change_of_the_file_changes_nothing() -> None:
    # The coordinator restored the file at 3, and a repair signed at 2 arrives afterwards.
    restored = _walk(_change(AVAILABLE, 3))

    assert restored.after(_change(UNREADABLE, 2, act=NamedAct.SEQUENCE_TO_REPAIR)) == restored


def test_a_decision_on_a_gone_file_stands_until_the_file_returns() -> None:
    decision = _change(BIN, 2, act=NamedAct.DECIDED_AS_LOST)
    decided = _walk(_change(BIN, 1, "blurred"), decision)

    assert (decided.state, decided.left_out) == (BIN, True)
    assert decided.after(_change(ERASED, 3)).left_out
    # Someone else may still send the sequence to repair after the decision.
    assert decided.after(_change(BIN, 3, act=NamedAct.SEQUENCE_TO_REPAIR)).left_out
    restored = decided.after(_change(AVAILABLE, 3, act=RESTORED))
    assert not restored.left_out
    assert not restored.after(_change(BIN, 4, "again")).left_out


def test_a_named_act_takes_its_own_time_and_any_other_change_the_time_of_its_state() -> None:
    photo = PhotoRecords()
    photo.rows[1].file_state = BIN.value
    photo.rows[1].file_state_since = _moment(1).isoformat()
    photo.clock.advance(dt.timedelta(hours=5))

    # Both records repeat the state that the file took at 1, and the repair happens at 5.
    copied, repaired = change_in(photo.moved()), change_in(photo.repaired_while_gone())

    assert copied is not None
    assert repaired is not None
    assert (copied.at, repaired.at) == (_moment(1), _moment(5))


def test_only_an_import_tells_that_a_file_without_a_time_is_whole() -> None:
    photo = PhotoRecords()

    imported, moved = change_in(photo.recording), change_in(photo.moved())

    assert imported == FileChange(AVAILABLE, None, None, photo.recording.time, is_import=True)
    assert moved is None


def test_only_the_recording_of_a_file_is_an_import() -> None:
    photo = PhotoRecords()
    damaged = change_in(photo.imported_damaged())
    photo.clock.advance(dt.timedelta(minutes=1))
    records = (photo.put(AVAILABLE), photo.repaired(), photo.repaired_while_gone())
    acts = [change_in(record) for record in records]

    assert damaged is not None
    assert (damaged.state, damaged.since, damaged.is_import) == (UNREADABLE, damaged.at, True)
    assert [act is None or act.is_import for act in acts] == [False, False, False]


@given(
    others=st.lists(
        st.builds(
            _change,
            st.sampled_from(FileState),
            st.integers(min_value=0, max_value=9),
            act=st.none() | st.sampled_from(NamedAct),
        ),
        max_size=6,
    ),
    place=st.integers(min_value=0, max_value=6),
    hour=st.integers(min_value=0, max_value=9),
)
def test_a_file_that_was_erased_once_stays_erased(
    others: list[FileChange], place: int, hour: int
) -> None:
    walk = [*others[:place], _change(ERASED, hour, "asked for it"), *others[place:]]

    assert _walk(*walk).state is ERASED
