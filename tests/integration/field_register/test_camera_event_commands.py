"""Integration tests of the camera events of UC-12 against the real SQLite file and record files.

Each test acts through the service, whose records reach the subscriber through the outbox and the
bus, so every row comes from a record (D-1056). Every camera and station is invented (D-1082).
"""

import datetime as dt
from collections.abc import Callable
from pathlib import Path
from typing import Final

import pytest

from pacha.field_register.domain import Camera
from pacha.field_register.errors import (
    CameraHasLaterDeployment,
    EventDateOutsideAllowedDates,
    LastVerifiedWorkingTooEarly,
    NewerDeploymentHoldsMedia,
)
from pacha.field_register.records import entity_of
from pacha.field_register.rules import end_of_day
from pacha.field_register.tables import CameraRow, CameraSpellingRow
from pacha.shared_kernel.dtos import NewStation
from pacha.shared_kernel.enumerations import (
    CameraEventKind,
    CameraState,
    DeploymentState,
    EndCause,
    RetrievalResult,
    VisitAction,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import CameraId, SurveyId
from pacha.shared_kernel.values import Interval
from tests.contract_bindings.field_register.camera_events import (
    History,
    deployment_of,
    event,
    events_of_kind,
    failed_periods,
    only_event,
    placed_again,
    retrieved,
    stolen,
    swapped,
)
from tests.contract_bindings.field_register.cameras import details
from tests.contract_bindings.field_register.scenes import RETRIEVED, Placed, placed
from tests.support.field_register import (
    COORDINATOR,
    NEAR,
    PLACED,
    UTC_MINUS_5,
    RegisterWorld,
    new_deployment,
    new_visit,
    second_computer,
)

LAST_CONFIRMED: Final = dt.datetime(2026, 7, 13, 2, 0, tzinfo=dt.UTC)
"""CAM 207's last photo with a confirmed time: 21:00 on 12 July 2026 at ST22, at UTC-5."""

AFTERNOON: Final = dt.datetime(2026, 5, 25, 20, 0, tzinfo=dt.UTC)
"""15:00 on 25 May 2026 at ST22, the afternoon after CAM 207's retrieval at 09:30."""

LATE_EVENING: Final = dt.datetime(2026, 10, 20, 3, 0, tzinfo=dt.UTC)
"""22:00 on 19 October 2026 at ST22, when UTC has already reached 20 October."""


def _state(world: RegisterWorld, camera: CameraId) -> CameraState:
    (row,) = world.rows(CameraRow, CameraRow.id == str(camera))
    with world.own.bound():
        return entity_of(Camera, row).state


def test_a_theft_undone_on_one_computer_reads_the_same_on_another(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path / "author") as author:
        history = stolen(author)
        ended = deployment_of(author, history.deployment)
        author.service.undo_last_camera_event(COORDINATOR, history.camera, history.event)

        with second_computer(author, tmp_path / "reader") as (reader, _read_back):
            for world in (author, reader):
                reopened = deployment_of(world, history.deployment)
                assert _state(world, history.camera) is CameraState.DEPLOYED
                assert reopened.state is DeploymentState.ACTIVE
                assert reopened.period == Interval(ended.period.start, None)
                assert reopened.ending_event is None
                assert len(events_of_kind(world, history.camera, CameraEventKind.STOLEN)) == 1


def test_a_theft_leaves_the_camera_lost_and_its_deployment_ended_by_the_theft(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        history = stolen(world)

        ended = deployment_of(world, history.deployment)
        assert _state(world, history.camera) is CameraState.LOST
        assert (ended.state, ended.end_cause) == (DeploymentState.ENDED, EndCause.STOLEN)


def test_a_result_typed_working_and_corrected_twice_returns_to_where_it_began(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        history = retrieved(world, camera_on=True)
        # The last photo with a confirmed time is of 19 May, six nights before the retrieval of
        # 25 May at UTC-5, as in UC-12 V8.
        last_photo = dt.datetime(2026, 5, 19, 20, 0, tzinfo=dt.UTC)
        world.times.times[history.deployment] = last_photo

        world.service.change_retrieval_result(
            COORDINATOR, history.camera, history.event, RetrievalResult.RETRIEVED_FAILED
        )
        (idle,) = failed_periods(world, history.deployment)
        (first,) = events_of_kind(world, history.camera, CameraEventKind.RETRIEVED_AND_WORKING)
        (second,) = events_of_kind(world, history.camera, CameraEventKind.RETRIEVED_AND_FAILED)
        assert _state(world, history.camera) is CameraState.FAULTY
        assert (idle.period, idle.nights) == (Interval(last_photo, RETRIEVED), 6)
        assert deployment_of(world, history.deployment).end_cause is EndCause.RETRIEVED_AND_FAILED
        assert (second.visit, second.date) == (first.visit, first.date)
        assert second.visit is not None

        failed = only_event(world, history.camera, CameraEventKind.RETRIEVED_AND_FAILED)
        world.service.change_retrieval_result(
            COORDINATOR, history.camera, failed, RetrievalResult.RETRIEVED_WORKING
        )
        assert _state(world, history.camera) is CameraState.REGISTERED
        assert not failed_periods(world, history.deployment)
        corrections = events_of_kind(world, history.camera, CameraEventKind.CORRECTION)
        assert len(corrections) == 2
        assert deployment_of(world, history.deployment).end_cause is EndCause.RETRIEVED_AND_WORKING


def test_a_photo_confirmed_after_the_typed_retrieval_leaves_no_night_out_of_the_effort(
    tmp_path: Path,
) -> None:
    # The camera photographed the team 3 minutes after the visit time they typed, so it worked
    # to the end; only the retrieval's own visit carries the result typed wrong (D-784, D-664).
    with RegisterWorld.open(tmp_path) as world:
        history = retrieved(world, camera_on=True)
        world.times.times[history.deployment] = RETRIEVED + dt.timedelta(minutes=3)

        world.service.change_retrieval_result(
            COORDINATOR, history.camera, history.event, RetrievalResult.RETRIEVED_FAILED
        )

        (idle,) = failed_periods(world, history.deployment)
        assert (idle.period, idle.nights) == (Interval(RETRIEVED, RETRIEVED), 0)


@pytest.mark.parametrize(
    ("arrange", "result"),
    [
        (lambda world: retrieved(world, camera_on=False), RetrievalResult.RETRIEVED_FAILED),
        (stolen, RetrievalResult.RETRIEVED_FAILED),
    ],
    ids=["same result", "theft"],
)
def test_a_result_change_that_names_no_other_retrieval_result_writes_nothing(
    tmp_path: Path, arrange: Callable[[RegisterWorld], History], result: RetrievalResult
) -> None:
    # A second failed result would add a second period over the same nights (I-09), and a theft
    # has no result to change (P4 of change_retrieval_result).
    with RegisterWorld.open(tmp_path) as world:
        history = arrange(world)
        before = world.snapshot()

        with pytest.raises(ValueError, match="is no retrieval to change"):
            world.service.change_retrieval_result(
                COORDINATOR, history.camera, history.event, result
            )

        assert world.snapshot() == before


def test_undoing_a_swap_deletes_the_spare_deployment_and_frees_the_spare(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        history, replacing = swapped(world)
        spare = world.camera_id("CAM 216")
        assert _state(world, spare) is CameraState.DEPLOYED

        world.service.undo_last_camera_event(COORDINATOR, history.camera, history.event)

        assert deployment_of(world, replacing).deleted_at is not None
        assert _state(world, spare) is CameraState.REGISTERED
        assert _state(world, history.camera) is CameraState.DEPLOYED


def test_undoing_a_failed_retrieval_returns_its_nights_to_the_effort(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        history = retrieved(world, camera_on=False)
        assert failed_periods(world, history.deployment)

        world.service.undo_last_camera_event(COORDINATOR, history.camera, history.event)

        assert not failed_periods(world, history.deployment)
        assert _state(world, history.camera) is CameraState.DEPLOYED


def test_a_spelling_that_two_cameras_record_moves_whole_to_the_camera_it_names(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        # Two cameras were labelled CAM 210 in turn and renamed, so both keep «CAM 210».
        for renamed_to in ("CAM 211", "CAM 212"):
            first = world.camera("CAM 210")
            world.service.update_camera(COORDINATOR, first, details(renamed_to))
        target = world.camera("CAM 230")

        world.service.correct_register_camera_grouping(COORDINATOR, "CAM 210", target)

        rows = world.rows(CameraSpellingRow, CameraSpellingRow.text == "CAM 210")
        assert [row.camera for row in rows] == [str(target), str(target)]
        assert all(row.record is not None for row in rows)


def test_a_spelling_that_the_camera_already_records_writes_nothing(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera = world.camera("CAM 230")
        world.service.correct_register_camera_grouping(COORDINATOR, "CAMCT22", camera)
        before = world.snapshot()

        world.service.correct_register_camera_grouping(COORDINATOR, "CAMCT22", camera)

        assert world.snapshot() == before


@pytest.mark.parametrize(
    "kind",
    [
        CameraEventKind.RETRIEVED_AND_WORKING,
        CameraEventKind.REGISTERED,
        CameraEventKind.CORRECTION,
    ],
)
def test_manage_cameras_refuses_the_events_of_other_forms(
    tmp_path: Path, kind: CameraEventKind
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera = world.camera()
        with pytest.raises(InvalidInputError, match="Manage cameras records no") as refused:
            world.service.record_camera_event(COORDINATOR, camera, event(kind))

    assert refused.value.location == "event"


def test_a_loss_without_its_last_date_verified_working_is_refused(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        history = stolen(world)
        later = event(CameraEventKind.LOST, last_verified_working=dt.date(2026, 10, 20))
        missing = event(CameraEventKind.LOST)

        for refused in (later, missing):
            with pytest.raises(InvalidInputError, match="last date verified working") as error:
                world.service.record_camera_event(COORDINATOR, history.camera, refused)
            assert error.value.location == "event"


def test_the_registration_is_no_event_that_an_undo_takes_back(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera = world.camera()
        registration = only_event(world, camera, CameraEventKind.REGISTERED)

        with pytest.raises(ValueError, match="registration"):
            world.service.undo_last_camera_event(COORDINATOR, camera, registration)


def test_a_changed_result_of_a_swap_keeps_the_cause_swapped(tmp_path: Path) -> None:
    # A swap ends the deployment whatever the retrieval found, so only the ending event and the
    # period without work change (UC-12 V8, D-649).
    with RegisterWorld.open(tmp_path) as world:
        history, _replacing = swapped(world)

        world.service.change_retrieval_result(
            COORDINATOR, history.camera, history.event, RetrievalResult.RETRIEVED_FAILED
        )

        ended = deployment_of(world, history.deployment)
        failed = only_event(world, history.camera, CameraEventKind.RETRIEVED_AND_FAILED)
        assert (ended.end_cause, ended.ending_event) == (EndCause.SWAPPED, failed)
        assert failed_periods(world, history.deployment)


def test_a_last_date_verified_working_before_the_last_confirmed_photo_is_refused(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        world.times.times[scene.deployment] = LAST_CONFIRMED
        theft = event(CameraEventKind.STOLEN, last_verified_working=dt.date(2026, 7, 11))

        with pytest.raises(LastVerifiedWorkingTooEarly):
            world.service.record_camera_event(COORDINATOR, scene.camera, theft)


def test_the_day_of_the_last_confirmed_photo_is_a_last_date_verified_working(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        world.times.times[scene.deployment] = LAST_CONFIRMED
        theft = event(CameraEventKind.STOLEN, last_verified_working=dt.date(2026, 7, 12))

        world.service.record_camera_event(COORDINATOR, scene.camera, theft)

        end = end_of_day(dt.date(2026, 7, 12), UTC_MINUS_5)
        assert deployment_of(world, scene.deployment).period == Interval(PLACED, end)


def test_an_event_before_the_start_of_the_camera_deployment_is_refused(tmp_path: Path) -> None:
    # The last event, the retrieval of 25 May, comes before the deployment of 1 June, so the
    # deployment's start is the earliest date allowed (UC-12 E4, D-622).
    with RegisterWorld.open(tmp_path) as world:
        history = retrieved(world, camera_on=True)
        placed_again(world, history)
        day = dt.date(2026, 5, 31)
        early = event(CameraEventKind.STOLEN, day, last_verified_working=day)

        with pytest.raises(EventDateOutsideAllowedDates, match="from 2026-06-01"):
            world.service.record_camera_event(COORDINATOR, history.camera, early)


def test_an_event_on_the_day_the_camera_deployment_started_is_recorded(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        history = retrieved(world, camera_on=True)
        placed_again(world, history)
        day = dt.date(2026, 6, 1)

        world.service.record_camera_event(
            COORDINATOR,
            history.camera,
            event(CameraEventKind.STOLEN, day, last_verified_working=day),
        )

        (theft,) = events_of_kind(world, history.camera, CameraEventKind.STOLEN)
        assert theft.date == day.isoformat()


def _undo(world: RegisterWorld, history: History) -> None:
    world.service.undo_last_camera_event(COORDINATOR, history.camera, history.event)


def _change_to_failed(world: RegisterWorld, history: History) -> None:
    world.service.change_retrieval_result(
        COORDINATOR, history.camera, history.event, RetrievalResult.RETRIEVED_FAILED
    )


@pytest.mark.parametrize("correct", [_undo, _change_to_failed])
def test_a_deployment_placed_on_the_day_of_the_retrieval_blocks_its_correction(
    tmp_path: Path, correct: Callable[[RegisterWorld, History], None]
) -> None:
    # Reopened, the first deployment would stand Active beside the afternoon's (FR4-5, UC-12 E9).
    with RegisterWorld.open(tmp_path) as world:
        history = retrieved(world, camera_on=True)
        first = deployment_of(world, history.deployment)
        world.place(
            new_deployment(history.camera, first.surveys, start=AFTERNOON, station=first.station)
        )

        with pytest.raises(CameraHasLaterDeployment):
            correct(world, history)


def test_an_undo_reopens_a_deployment_that_started_on_the_day_of_its_retrieval(
    tmp_path: Path,
) -> None:
    # The deployment that the retrieval ended starts on the retrieval's day and blocks nothing.
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        evening = new_visit(VisitAction.RETRIEVAL, PLACED + dt.timedelta(hours=6))
        world.service.add_visit_by_hand(COORDINATOR, scene.deployment, evening)
        retrieval = only_event(world, scene.camera, CameraEventKind.RETRIEVED_AND_WORKING)

        world.service.undo_last_camera_event(COORDINATOR, scene.camera, retrieval)

        assert deployment_of(world, scene.deployment).state is DeploymentState.ACTIVE


def test_one_photo_in_the_replacing_deployment_keeps_the_swap(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        history, replacing = swapped(world)
        world.media.counts[replacing] = 1

        with pytest.raises(NewerDeploymentHoldsMedia, match="holds 1 photos"):
            _undo(world, history)


def test_an_undo_leaves_a_replacing_deployment_already_deleted_as_it_was(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        history, replacing = swapped(world)
        world.service.delete_deployment(
            COORDINATOR, replacing, reopen_replaced_deployment=False, warning_confirmed=False
        )
        deleted_at = deployment_of(world, replacing).deleted_at
        world.clock.advance(dt.timedelta(minutes=5))

        _undo(world, history)

        assert deleted_at is not None
        assert deployment_of(world, replacing).deleted_at == deleted_at
        assert deployment_of(world, history.deployment).state is DeploymentState.ACTIVE


def test_a_repair_keeps_no_last_date_verified_working(tmp_path: Path) -> None:
    # Only a camera not found, lost or stolen asks for that date (D-910).
    with RegisterWorld.open(tmp_path) as world:
        history = retrieved(world, camera_on=False)
        repair = event(CameraEventKind.REPAIRED, last_verified_working=dt.date(2026, 10, 1))

        world.service.record_camera_event(COORDINATOR, history.camera, repair)

        (repaired,) = events_of_kind(world, history.camera, CameraEventKind.REPAIRED)
        assert repaired.last_verified_working is None


def _place_at_st23(world: RegisterWorld, camera: CameraId, surveys: frozenset[SurveyId]) -> None:
    """Place a camera on 1 June 2026 at ST23, a station at UTC+1."""
    east = NewStation(code="ST23", location_name="Lower ford", coordinates=NEAR)
    start = dt.datetime(2026, 6, 1, 14, 0, tzinfo=dt.UTC)
    request = new_deployment(camera, surveys, start=start, place=east)
    world.place(request.model_copy(update={"utc_offset": dt.timedelta(hours=1)}))


def _late_evening_at_st22(world: RegisterWorld) -> Placed:
    """Place CAM 207 at ST22, then CAM 216 later at UTC+1, and move the clock to LATE_EVENING."""
    scene = placed(world)
    _place_at_st23(world, world.camera("CAM 216"), frozenset({scene.survey}))
    world.clock.advance(LATE_EVENING - world.clock.now())
    return scene


def test_the_latest_date_allowed_is_today_at_the_camera_place(tmp_path: Path) -> None:
    # The register's latest deployment, at UTC+1, has reached 20 October; ST22 has not (FR4-4).
    with RegisterWorld.open(tmp_path) as world:
        scene = _late_evening_at_st22(world)
        theft = event(
            CameraEventKind.STOLEN, dt.date(2026, 10, 20), last_verified_working=dt.date(2026, 6, 1)
        )

        with pytest.raises(EventDateOutsideAllowedDates, match="to 2026-10-19"):
            world.service.record_camera_event(COORDINATOR, scene.camera, theft)


def test_a_correction_takes_today_at_the_camera_place(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = _late_evening_at_st22(world)
        theft = event(
            CameraEventKind.STOLEN, dt.date(2026, 10, 19), last_verified_working=dt.date(2026, 6, 1)
        )
        world.service.record_camera_event(COORDINATOR, scene.camera, theft)
        stolen_event = only_event(world, scene.camera, CameraEventKind.STOLEN)

        world.service.undo_last_camera_event(COORDINATOR, scene.camera, stolen_event)

        (correction,) = events_of_kind(world, scene.camera, CameraEventKind.CORRECTION)
        assert correction.date == "2026-10-19"


def test_a_camera_placed_again_takes_today_at_its_latest_place(tmp_path: Path) -> None:
    # CAM 207 moved from ST22 at UTC-5, where 19 October lasts, to ST23 at UTC+1, where
    # 20 October has begun, so its latest deployment gives today (FR4-4).
    with RegisterWorld.open(tmp_path) as world:
        history = retrieved(world, camera_on=True)
        _place_at_st23(world, history.camera, deployment_of(world, history.deployment).surveys)
        world.clock.advance(LATE_EVENING - world.clock.now())
        day = dt.date(2026, 10, 20)
        theft = event(CameraEventKind.STOLEN, day, last_verified_working=dt.date(2026, 6, 1))

        world.service.record_camera_event(COORDINATOR, history.camera, theft)

        (recorded,) = events_of_kind(world, history.camera, CameraEventKind.STOLEN)
        assert recorded.date == day.isoformat()


def test_a_camera_never_placed_takes_today_at_the_latest_deployment_of_the_register(
    tmp_path: Path,
) -> None:
    # CAM 230 has no place of its own, so ST22's deployment, the register's latest, gives its
    # today, while UTC has already reached 20 October (FR4-4).
    with RegisterWorld.open(tmp_path) as world:
        spare = world.camera("CAM 230")
        placed(world)
        world.clock.advance(LATE_EVENING - world.clock.now())
        check = event(CameraEventKind.FAILS_A_CHECK_BEFORE_GOING_OUT, dt.date(2026, 10, 20))

        with pytest.raises(EventDateOutsideAllowedDates, match="to 2026-10-19"):
            world.service.record_camera_event(COORDINATOR, spare, check)
