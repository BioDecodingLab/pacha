"""The rules of changing, deleting and restoring deployments, with their boundary values."""

import datetime as dt
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.field_register.domain import StandingRestore
from pacha.field_register.records import Removal
from pacha.field_register.rules import (
    StationDeployment,
    group_recording_time,
    proposed_previous,
    restore_conflicts,
)
from pacha.shared_kernel.enumerations import DeploymentState, EndCause, RestoreConflictKind
from pacha.shared_kernel.identifiers import CameraEventId, CameraId, DeploymentId
from pacha.shared_kernel.values import Interval

JUNE = dt.datetime(2026, 6, 1, 12, 0, tzinfo=dt.UTC)
CAM_207 = CameraId(uuid.UUID(int=207))
CAM_216 = CameraId(uuid.UUID(int=216))
CAM_301 = CameraId(uuid.UUID(int=301))


def _day(number: int) -> dt.datetime:
    return JUNE + dt.timedelta(days=number)


def _at_station(number: int, camera: CameraId, start: int, end: int | None) -> StationDeployment:
    period = Interval(_day(start), None if end is None else _day(end))
    return StationDeployment(DeploymentId(uuid.UUID(int=number)), camera, period)


def test_the_proposal_is_the_deployment_that_ended_last_before_the_start() -> None:
    station = [_at_station(1, CAM_207, 0, 9), _at_station(2, CAM_216, 9, 14)]
    assert proposed_previous(CAM_301, _day(15), station) == DeploymentId(uuid.UUID(int=2))


def test_an_end_at_the_start_counts_and_an_end_after_it_does_not() -> None:
    station = [_at_station(1, CAM_207, 0, 9), _at_station(2, CAM_216, 9, 15)]
    assert proposed_previous(CAM_301, _day(15), station) == DeploymentId(uuid.UUID(int=2))
    assert proposed_previous(CAM_301, _day(14), station) == DeploymentId(uuid.UUID(int=1))


def test_two_cameras_at_once_propose_the_same_camera() -> None:
    station = [_at_station(1, CAM_207, 0, 10), _at_station(2, CAM_216, 2, 12)]
    assert proposed_previous(CAM_207, _day(13), station) == DeploymentId(uuid.UUID(int=1))
    assert proposed_previous(CAM_301, _day(13), station) == DeploymentId(uuid.UUID(int=2))


def test_a_station_whose_deployments_still_run_proposes_nothing() -> None:
    assert proposed_previous(CAM_207, _day(5), [_at_station(1, CAM_216, 0, None)]) is None


@given(ends=st.lists(st.integers(min_value=1, max_value=40), min_size=1, max_size=6))
def test_the_proposal_ended_at_or_before_the_start_and_no_later_one_did(ends: list[int]) -> None:
    station = [_at_station(n, CAM_207, 0, end) for n, end in enumerate(ends)]
    start = _day(20)
    proposed = proposed_previous(CAM_207, start, station)
    ended = [d for d in station if d.period.end is not None and d.period.end <= start]
    if not ended:
        assert proposed is None
        return
    (chosen,) = [d for d in station if d.id == proposed]
    assert chosen.period.end == max(d.period.end for d in ended if d.period.end is not None)


def test_a_group_adds_its_recording_time_and_skips_the_gap() -> None:
    periods = [Interval(_day(0), _day(10)), Interval(_day(11), _day(21)), Interval(_day(22), None)]
    assert group_recording_time(periods) == dt.timedelta(days=20)


@given(lengths=st.lists(st.integers(min_value=0, max_value=1000), max_size=8))
def test_the_recording_time_is_the_sum_of_the_lengths(lengths: list[int]) -> None:
    periods = [Interval(JUNE, JUNE + dt.timedelta(hours=h)) for h in lengths]
    assert group_recording_time(periods) == dt.timedelta(hours=sum(lengths))


@pytest.mark.parametrize(
    ("end", "registered", "expected"),
    [
        (None, False, [RestoreConflictKind.CAMERA_UNAVAILABLE, RestoreConflictKind.PERIOD_OVERLAP]),
        (None, True, [RestoreConflictKind.PERIOD_OVERLAP]),
        (9, False, []),
        (10, False, []),
        (11, False, [RestoreConflictKind.PERIOD_OVERLAP]),
    ],
)
def test_an_end_before_the_camera_left_again_resolves_the_restore(
    end: int | None, *, registered: bool, expected: list[RestoreConflictKind]
) -> None:
    # The camera went out to another station on day 10, as in UC-13 E13.
    found = restore_conflicts(
        Interval(_day(0), None if end is None else _day(end)),
        "ST18 CAM 207 2026-06-01",
        camera_registered=registered,
        camera_periods=[Interval(_day(10), None)],
        taken=set(),
    )
    assert found == expected


def test_a_code_that_another_deployment_took_conflicts() -> None:
    found = restore_conflicts(
        Interval(_day(0), _day(2)),
        "ST18 CAM 207 2026-06-01",
        camera_registered=True,
        camera_periods=[],
        taken={"ST18 CAM 207 2026-06-01"},
    )
    assert found == [RestoreConflictKind.IDENTIFIER_TAKEN]


@given(
    end=st.none() | st.integers(min_value=0, max_value=30),
    cause=st.none() | st.sampled_from(EndCause),
    event=st.none() | st.uuids(),
)
def test_a_standing_restore_reads_back_from_its_text(
    end: int | None, cause: EndCause | None, event: uuid.UUID | None
) -> None:
    standing = StandingRestore(
        deleted_at=_day(40),
        period_end=None if end is None else _day(end),
        code="ST18 CAM 207 2026-06-01",
        state=DeploymentState.ACTIVE,
        end_cause=cause,
        ending_event=None if event is None else CameraEventId(event),
        restore_event=None,
        restore_period=None,
    )
    assert StandingRestore.from_text(standing.to_text()) == standing


def test_only_a_period_without_work_can_be_removed() -> None:
    with pytest.raises(ValueError, match="removes a Deployment"):
        Removal("Deployment", uuid.UUID(int=1))
