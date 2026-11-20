"""The refusals and warnings of a deployment change, each with its classes and boundary values.

Every test changes the deployment «ST22 CAM 207 2026-05-15», which starts on 15 May 2026 at
09:30 local time (UTC-5), on the real SQLite file of the Field register.
"""

import contextlib
import datetime as dt
from pathlib import Path
from typing import Final

import pytest

from pacha.field_register.errors import DatesExcludeImportedMedia, WarningNotConfirmed
from pacha.field_register.tables import CameraRow
from pacha.shared_kernel.dtos import NewStation, Period, Position
from pacha.shared_kernel.enumerations import CameraState, DeploymentWarning, RetrievalResult
from pacha.shared_kernel.identifiers import DeploymentId, StationId, SurveyId
from tests.contract_bindings.field_register.scenes import (
    RETRIEVED,
    change,
    deployment_row,
    placed,
    retrieve,
    second_station,
)
from tests.support.field_register import COORDINATOR, PLACED, RegisterWorld, new_deployment

FAR: Final = Position(latitude=-2.0, longitude=-78.29)
"""A place about 155 km south of ST22, past the 100 km of UC-13 E4."""

ONE_SECOND: Final = dt.timedelta(seconds=1)
MAY: Final = Period(start=dt.date(2026, 5, 1), end=dt.date(2026, 5, 31))


def _state(world: RegisterWorld, label: str) -> str:
    (row,) = world.rows(CameraRow, CameraRow.identifier == label)
    return str(row.state)


def _refused(*, refused: bool) -> contextlib.AbstractContextManager[object]:
    """Expect WarningNotConfirmed when refused, and nothing otherwise."""
    return pytest.raises(WarningNotConfirmed) if refused else contextlib.nullcontext()


def _far_station(world: RegisterWorld) -> StationId:
    """Place CAM 216 at the new station ST95, far from ST22, in another survey."""
    place = NewStation(code="ST95", location_name="Far ridge", coordinates=FAR)
    surveys = frozenset({world.survey("Other 2026")})
    return world.station_of(
        world.place(new_deployment(world.camera("CAM 216"), surveys, place=place))
    )


def _placed_in_may(world: RegisterWorld) -> tuple[SurveyId, DeploymentId]:
    """Place CAM 207 from 15 to 25 May in the survey of May, whose period then ends (UC-13 E5).

    The deployment stays open while it is created, so its nights run to today, past May; she
    confirms that warning, as UC-13 E5 lets her.
    """
    survey = world.survey("May 2026", MAY)
    confirmed = frozenset({DeploymentWarning.DATES_OUTSIDE_SURVEY_PERIODS})
    request = new_deployment(world.camera(), frozenset({survey}))
    deployment = world.place(request.model_copy(update={"acknowledged_warnings": confirmed}))
    retrieve(world, deployment, camera_on=True)
    return survey, deployment


def test_a_corrected_camera_frees_the_camera_it_replaces(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        world.service.update_deployment(
            COORDINATOR, scene.deployment, change(camera=world.camera("CAM 208"))
        )
        assert _state(world, "CAM 207") == CameraState.REGISTERED.value
        assert _state(world, "CAM 208") == CameraState.DEPLOYED.value
        # A free camera must take a new placement, which UC-13 E1 refuses while it is Deployed.
        later = PLACED + dt.timedelta(days=1)
        world.place(new_deployment(scene.camera, frozenset({scene.survey}), start=later))
        assert _state(world, "CAM 207") == CameraState.DEPLOYED.value


def test_naming_the_deployments_own_camera_raises_nothing(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        world.service.update_deployment(COORDINATOR, scene.deployment, change(camera=scene.camera))
        assert deployment_row(world, scene.deployment).camera == str(scene.camera)


def test_her_own_visit_between_two_changes_raises_nothing(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        world.service.update_deployment(
            COORDINATOR, scene.deployment, change(set_up_by=frozenset({"a"}))
        )
        retrieve(world, scene.deployment, camera_on=True)
        world.service.update_deployment(
            COORDINATOR, scene.deployment, change(set_up_by=frozenset({"b"}))
        )
        assert deployment_row(world, scene.deployment).setup_by == "b"


@pytest.mark.parametrize(("past_first", "refused"), [(dt.timedelta(0), False), (ONE_SECOND, True)])
def test_a_start_later_than_the_first_medium_is_refused(
    tmp_path: Path, past_first: dt.timedelta, *, refused: bool
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        first = PLACED + dt.timedelta(days=1)
        world.media.first_times[scene.deployment] = first
        given = change(start=first + past_first)
        with pytest.raises(DatesExcludeImportedMedia) if refused else contextlib.nullcontext():
            world.service.update_deployment(COORDINATOR, scene.deployment, given)


@pytest.mark.parametrize(("before_last", "refused"), [(dt.timedelta(0), False), (ONE_SECOND, True)])
def test_an_end_earlier_than_the_last_confirmed_time_is_refused(
    tmp_path: Path, before_last: dt.timedelta, *, refused: bool
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        retrieve(world, scene.deployment, camera_on=True)
        last = RETRIEVED - dt.timedelta(days=1)
        world.times.times[scene.deployment] = last
        result = RetrievalResult.RETRIEVED_WORKING
        given = change(end=last - before_last, retrieval_result=result)
        with pytest.raises(DatesExcludeImportedMedia) if refused else contextlib.nullcontext():
            world.service.update_deployment(COORDINATOR, scene.deployment, given)


@pytest.mark.parametrize(
    ("far", "confirmed", "refused"),
    [(True, False, True), (True, True, False), (False, False, False)],
    ids=["far", "far-confirmed", "near"],
)
def test_a_station_far_from_the_surveys_deployments_waits_for_her_confirmation(
    tmp_path: Path, *, far: bool, confirmed: bool, refused: bool
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        station = _far_station(world) if far else second_station(world)
        warnings = {DeploymentWarning.FAR_COORDINATES} if confirmed else set()
        given = change(station=station, acknowledged_warnings=frozenset(warnings))
        with _refused(refused=refused):
            world.service.update_deployment(COORDINATOR, scene.deployment, given)


@pytest.mark.parametrize(
    ("given", "refused"),
    [
        # The survey of May counts the nights of 15 to 31 May; an end on 1 June spends none after.
        ({"end": dt.datetime(2026, 6, 1, 14, 30, tzinfo=dt.UTC)}, False),
        ({"end": dt.datetime(2026, 6, 2, 14, 30, tzinfo=dt.UTC)}, True),
        ({"start": dt.datetime(2026, 5, 1, 14, 30, tzinfo=dt.UTC)}, False),
        ({"start": dt.datetime(2026, 4, 30, 14, 30, tzinfo=dt.UTC)}, True),
    ],
    ids=["end-on-last-day", "end-a-day-later", "start-on-first-day", "start-a-day-earlier"],
)
def test_dates_outside_the_surveys_wait_for_her_confirmation(
    tmp_path: Path, given: dict[str, object], *, refused: bool
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _, deployment = _placed_in_may(world)
        result = {"retrieval_result": RetrievalResult.RETRIEVED_WORKING} if "end" in given else {}
        with _refused(refused=refused):
            world.service.update_deployment(COORDINATOR, deployment, change(**given, **result))


def test_dates_are_checked_against_the_surveys_she_keeps(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey, deployment = _placed_in_may(world)
        # The survey of the whole year, which she adds, counts the June nights that May leaves out.
        given = change(
            end=dt.datetime(2026, 6, 5, 14, 30, tzinfo=dt.UTC),
            retrieval_result=RetrievalResult.RETRIEVED_WORKING,
            surveys=frozenset({survey, world.survey()}),
            acknowledged_warnings=frozenset({DeploymentWarning.SURVEY_TRAP_NIGHTS_CHANGE}),
        )
        world.service.update_deployment(COORDINATOR, deployment, given)


@pytest.mark.parametrize(
    ("last_day", "refused"), [(dt.date(2026, 5, 14), False), (dt.date(2026, 5, 15), True)]
)
def test_a_survey_change_warns_only_when_the_survey_counts_one_of_its_nights(
    tmp_path: Path, last_day: dt.date, *, refused: bool
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        retrieve(world, scene.deployment, camera_on=True)
        added = world.survey("Early May 2026", Period(start=dt.date(2026, 5, 1), end=last_day))
        given = change(surveys=frozenset({scene.survey, added}))
        with _refused(refused=refused):
            world.service.update_deployment(COORDINATOR, scene.deployment, given)


@pytest.mark.parametrize(("media", "refused"), [(0, False), (1, True)])
def test_a_deployment_with_one_medium_waits_for_the_deletion_warning(
    tmp_path: Path, *, media: int, refused: bool
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        world.media.counts[scene.deployment] = media
        with _refused(refused=refused):
            world.service.delete_deployment(
                COORDINATOR,
                scene.deployment,
                reopen_replaced_deployment=False,
                warning_confirmed=False,
            )
