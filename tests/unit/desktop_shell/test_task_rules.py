"""The rules of a background task: its progress, its shown state and its place in the queue."""

import datetime as dt
import uuid

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from pacha.desktop_shell.domain import (
    NETWORK_KINDS,
    BackgroundTask,
    HardwareQueue,
    KeptUnits,
    StateChange,
    TaskSource,
    shown_change,
)
from pacha.shared_kernel.enumerations import RestartReason, TaskKind, TaskState
from pacha.shared_kernel.identifiers import PersonId, TaskId
from pacha.shared_kernel.work import HardwareUse, Progress
from tests.support.clock import START
from tests.support.desktop_shell import FakeReadings

_PERSON = PersonId(uuid.UUID("0f6b3c1a-8d2e-4a57-b9c4-71e2d5a8f603"))
_MINUTE = dt.timedelta(minutes=1)


def _change(state: TaskState, minute: int) -> StateChange:
    return StateChange(state, KeptUnits(0), None, START + minute * _MINUTE)


def _task(
    state: TaskState,
    hardware: HardwareUse = HardwareUse.NONE,
    *,
    minute: int = 0,
    kind: TaskKind = TaskKind.IMPORT,
) -> BackgroundTask:
    return BackgroundTask(
        TaskId(uuid.UUID(int=minute + 1)),
        kind,
        _PERSON,
        shown=_change(state, minute),
        hardware=hardware,
        started_at=START + minute * _MINUTE,
        reported_at=START + minute * _MINUTE,
        progress=Progress(4, 10, 2 * _MINUTE),
    )


def test_the_time_left_follows_the_speed_so_far() -> None:
    progress = Progress(30, 120, dt.timedelta(minutes=10))

    assert progress.time_left == dt.timedelta(minutes=30)
    assert progress.speed == pytest.approx(0.05)


@pytest.mark.parametrize(
    ("done", "total", "left"),
    [(0, 10, None), (5, None, None), (10, 10, dt.timedelta(0)), (1, 2, dt.timedelta(minutes=1))],
)
def test_the_time_left_at_its_boundaries(
    done: int, total: int | None, left: dt.timedelta | None
) -> None:
    assert Progress(done, total, _MINUTE).time_left == left


@pytest.mark.parametrize(("done", "total", "seconds"), [(-1, 10, 0), (11, 10, 0), (0, 10, -1)])
def test_a_progress_refuses_negative_counts_and_more_units_than_its_total(
    done: int, total: int, seconds: int
) -> None:
    with pytest.raises(ValueError, match=r"progress|cannot pass"):
        Progress(done, total, dt.timedelta(seconds=seconds))


# The nightly profile drew this case: its exact share, 9,007,199,254,807,056 microseconds, lies
# above 2**53, where a float no longer holds every whole number, so the bounds compare integers.
@example(done=1, more=90_576, microseconds=99_443_552_981)
@given(
    done=st.integers(min_value=1, max_value=10**6),
    more=st.integers(min_value=0, max_value=10**6),
    microseconds=st.integers(min_value=0, max_value=10**12),
)
def test_the_time_left_is_the_remaining_share_of_the_time_worked(
    done: int, more: int, microseconds: int
) -> None:
    elapsed = dt.timedelta(microseconds=microseconds)
    left = Progress(done, done + more, elapsed).time_left

    assert left is not None
    # The time left is the exact share rounded down to a whole microsecond.
    left_microseconds = left // dt.timedelta(microseconds=1)
    assert left_microseconds * done <= microseconds * more < (left_microseconds + 1) * done


def test_kept_units_refuse_a_negative_count() -> None:
    with pytest.raises(ValueError, match="negative"):
        KeptUnits(-1)


# The derandomized pr profile draws no tie, so the tie of a record and a change is pinned here.
@example(
    listed=TaskState.FAILED,
    changed=TaskState.CANCELLED,
    minutes_later=0,
    has_change=True,
    source=TaskSource.RECORD,
)
# The trusted time may step back a second before a command (D-371); a started task's change
# still shows, since each report of an end or a resume clears the change.
@example(
    listed=TaskState.FAILED,
    changed=TaskState.RUNNING,
    minutes_later=-1,
    has_change=True,
    source=TaskSource.START,
)
@given(
    listed=st.sampled_from(TaskState),
    changed=st.sampled_from(TaskState),
    minutes_later=st.integers(-5, 5),
    has_change=st.booleans(),
    source=st.sampled_from(TaskSource),
)
def test_a_change_shows_unless_a_record_set_the_task_later(
    *,
    listed: TaskState,
    changed: TaskState,
    minutes_later: int,
    has_change: bool,
    source: TaskSource,
) -> None:
    record = _change(listed, 0)
    change = _change(changed, minutes_later) if has_change else None

    shown = shown_change(record, change, source)

    record_later = source is TaskSource.RECORD and minutes_later < 0
    assert shown is (record if change is None or record_later else change)


def test_a_restart_reason_sets_the_units_done_and_the_working_time_back_to_0() -> None:
    task = _task(TaskState.FAILED)

    task.set_restart_reason(RestartReason.FILE_ERASED)

    assert task.restart_reason is RestartReason.FILE_ERASED
    assert task.progress == Progress(0, 10, dt.timedelta(0))


def test_only_a_queued_task_is_at_a_safe_point() -> None:
    states = {state for state in TaskState if _task(state).at_safe_point()}

    assert states == {TaskState.QUEUED}


@pytest.mark.parametrize("kind", list(TaskKind))
def test_only_uploads_downloads_fetches_and_stamps_are_network_tasks(kind: TaskKind) -> None:
    network = {TaskKind.UPLOAD, TaskKind.DOWNLOAD, TaskKind.EPICOLLECT_FETCH, TaskKind.NOTARY_STAMP}

    assert _task(TaskState.RUNNING, kind=kind).is_network_task() is (kind in network)
    assert network == NETWORK_KINDS


@pytest.mark.parametrize(
    ("member", "allowed", "expected"),
    [
        (_PERSON, {_PERSON}, True),
        (_PERSON, set(), False),
        (PersonId(uuid.UUID(int=9)), None, False),
    ],
)
def test_access_still_allows_only_her_own_task_while_her_access_holds(
    *, member: PersonId, allowed: set[PersonId] | None, expected: bool
) -> None:
    readings = FakeReadings({member} if allowed is None else allowed)

    assert _task(TaskState.RUNNING).access_still_allows(member, readings) is expected


@pytest.mark.parametrize(
    ("state", "hardware", "held"),
    [
        (TaskState.RUNNING, HardwareUse.LONG_RUN, True),
        (TaskState.STOPPING, HardwareUse.LONG_RUN, True),
        (TaskState.QUEUED, HardwareUse.LONG_RUN, False),
        (TaskState.RUNNING, HardwareUse.QUICK_REQUEST, False),
        (TaskState.RUNNING, HardwareUse.NONE, False),
    ],
)
def test_only_a_long_run_that_runs_or_stops_holds_the_hardware(
    *, state: TaskState, hardware: HardwareUse, held: bool
) -> None:
    assert HardwareQueue([_task(state, hardware)]).is_held() is held


def test_a_quick_request_goes_ahead_of_the_waiting_long_runs_which_keep_their_order() -> None:
    first = _task(TaskState.QUEUED, HardwareUse.LONG_RUN, minute=1)
    second = _task(TaskState.QUEUED, HardwareUse.LONG_RUN, minute=2)
    quick = _task(TaskState.QUEUED, HardwareUse.QUICK_REQUEST, minute=3)
    running = _task(TaskState.RUNNING, HardwareUse.LONG_RUN, minute=0)
    light = _task(TaskState.QUEUED, HardwareUse.NONE, minute=4)

    order = HardwareQueue([second, light, running, quick, first]).order()

    assert order == [quick, first, second]
