"""The contract binding of update_deployment: CAM 207's deployment corrected and ended as failed."""

# pylint: disable=duplicate-code  # The bindings of related commands read the same rows.

import datetime as dt
import uuid
from typing import Final

from pacha.field_register.tables import (
    CameraEventRow,
    CameraRow,
    StationRow,
    SurveyDeploymentsRow,
    SurveyRow,
)
from pacha.shared_kernel.dtos import CameraSettings, DeploymentChange, DetectionGeometry
from pacha.shared_kernel.enumerations import (
    CameraEventKind,
    DeploymentState,
    DeploymentWarning,
    PeriodOrigin,
    RetrievalResult,
)
from pacha.shared_kernel.identifiers import CameraId, DeploymentId, SurveyId
from tests.contract_bindings.field_register.scenes import (
    RETRIEVED,
    SECOND_COORDINATOR,
    change,
    data_of,
    deployment_row,
    events_of,
    periods_of,
    placed,
    retrieve,
    second_station,
    station_out_of_range,
)
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import COORDINATOR, PLACED, RegisterWorld

STARTED: Final = PLACED + dt.timedelta(hours=1)
UTC_MINUS_4: Final = dt.timedelta(hours=-4)
SETTINGS: Final = CameraSettings(camera_delay=dt.timedelta(seconds=10), capture_setting="video")
GEOMETRY: Final = DetectionGeometry(
    distance=3.0,
    height=0.5,
    tilt=-4.0,
    heading=90.0,
    angle_of_view_degrees=42.0,
    marked_area_square_metres=9.0,
)
EVERY_WARNING: Final = frozenset(DeploymentWarning)


def _deployment(args: Arguments) -> DeploymentId:
    value = args["deployment"]
    assert isinstance(value, uuid.UUID)  # Every arrangement passes a DeploymentId.
    return DeploymentId(value)


def _change(args: Arguments) -> DeploymentChange:
    value = args["change"]
    assert isinstance(value, DeploymentChange)  # Every arrangement passes one.
    return value


def _call(world: RegisterWorld) -> Arguments:
    scene = placed(world)
    station = second_station(world)
    camera, survey = world.camera("CAM 208"), world.survey("Dry season 2026")
    given = change(
        camera=camera,
        station=station,
        start=STARTED,
        end=RETRIEVED,
        retrieval_result=RetrievalResult.RETRIEVED_FAILED,
        utc_offset=UTC_MINUS_4,
        surveys=frozenset({survey}),
        set_up_by=frozenset({"a field technician"}),
        camera_settings=SETTINGS,
        detection_geometry=GEOMETRY,
        acknowledged_warnings=EVERY_WARNING,
    )
    return {"coordinator": COORDINATOR, "deployment": scene.deployment, "change": given}


def _ended(world: RegisterWorld, *, camera_on: bool, result: RetrievalResult) -> Arguments:
    scene = placed(world)
    retrieve(world, scene.deployment, camera_on=camera_on)
    given = change(retrieval_result=result)
    return {"coordinator": COORDINATOR, "deployment": scene.deployment, "change": given}


def _camera_deployed(world: RegisterWorld) -> Arguments:
    scene = placed(world)
    second_station(world, "CAM 216")
    (busy,) = world.rows(CameraRow, CameraRow.identifier == "CAM 216")
    given = change(camera=CameraId(uuid.UUID(busy.id)))
    return {"coordinator": COORDINATOR, "deployment": scene.deployment, "change": given}


def _end_before_start(world: RegisterWorld) -> Arguments:
    scene = placed(world)
    given = change(
        end=PLACED - dt.timedelta(days=1), retrieval_result=RetrievalResult.RETRIEVED_WORKING
    )
    return {"coordinator": COORDINATOR, "deployment": scene.deployment, "change": given}


def _out_of_range(world: RegisterWorld) -> Arguments:
    scene = placed(world)
    given = change(station=station_out_of_range(world))
    return {"coordinator": COORDINATOR, "deployment": scene.deployment, "change": given}


def _start_after_media(world: RegisterWorld) -> Arguments:
    scene = placed(world)
    world.media.first_times[scene.deployment] = PLACED + dt.timedelta(days=1)
    given = change(start=PLACED + dt.timedelta(days=2))
    return {"coordinator": COORDINATOR, "deployment": scene.deployment, "change": given}


def _survey_unconfirmed(world: RegisterWorld) -> Arguments:
    scene = placed(world)
    given = change(surveys=frozenset({world.survey("Dry season 2026")}))
    return {"coordinator": COORDINATOR, "deployment": scene.deployment, "change": given}


def _changed_meanwhile(world: RegisterWorld) -> Arguments:
    scene = placed(world)
    world.service.update_deployment(COORDINATOR, scene.deployment, change(camera_settings=SETTINGS))
    other = change(detection_geometry=GEOMETRY)
    world.service.update_deployment(SECOND_COORDINATOR, scene.deployment, other)
    given = change(set_up_by=frozenset({"a field technician"}))
    return {"coordinator": COORDINATOR, "deployment": scene.deployment, "change": given}


def _live_deployment(world: RegisterWorld, args: Arguments) -> bool:
    row = deployment_row(world, _deployment(args))
    return row.deleted_at is None


def _named_exist(world: RegisterWorld, args: Arguments) -> bool:
    given = _change(args)
    cameras = {r.id: r for r in world.rows(CameraRow)}
    stations = {r.id for r in world.rows(StationRow)}
    live = {r.id for r in world.rows(SurveyRow, SurveyRow.deleted_at.is_null())}
    camera = cameras.get(str(given.camera)) if given.camera else None
    return (
        (given.camera is None or (camera is not None and camera.deleted_at is None))
        and (given.station is None or str(given.station) in stations)
        and (given.surveys is None or {str(s) for s in given.surveys} <= live)
    )


def _row(world: RegisterWorld, args: Arguments) -> dict[str, object]:
    return data_of(deployment_row(world, _deployment(args)))


def _surveys(world: RegisterWorld, args: Arguments) -> set[str]:
    links = world.rows(
        SurveyDeploymentsRow, SurveyDeploymentsRow.deployment == str(_deployment(args))
    )
    return {link.survey for link in links}


def _ending(world: RegisterWorld, args: Arguments) -> CameraEventRow:
    ending = _row(world, args)["ending_event"]
    (row,) = world.rows(CameraEventRow, CameraEventRow.id == ending)
    return row


def _failed_periods(world: RegisterWorld, args: Arguments) -> list[dict[str, object]]:
    rows = periods_of(world, _deployment(args))
    return [data_of(r) for r in rows if r.origin == PeriodOrigin.FAILED_RETRIEVAL.value]


def _given_survey(args: Arguments) -> SurveyId:
    return next(iter(_change(args).surveys or frozenset()))


def _iso(moment: dt.datetime) -> str:
    return moment.isoformat(timespec="microseconds")


open_world = opener(
    Binding(
        plain=_call,
        arranged={
            "X1": _camera_deployed,
            "X2": _end_before_start,
            "X3": _out_of_range,
            "X4": _start_after_media,
            "X5": _survey_unconfirmed,
            "X6": _changed_meanwhile,
            "Q24": lambda world: _ended(
                world, camera_on=True, result=RetrievalResult.RETRIEVED_FAILED
            ),
            "Q25": lambda world: _ended(
                world, camera_on=False, result=RetrievalResult.RETRIEVED_WORKING
            ),
        },
        meets={
            "P1": coordinator_holds_role,
            "P2": _live_deployment,
            "P3": _named_exist,
            "P4": lambda _world, args: (
                _change(args).end is None or _change(args).retrieval_result is not None
            ),
        },
        holds={
            "Q1": lambda world, args: _row(world, args)["camera"] == str(_change(args).camera),
            "Q2": lambda world, args: _row(world, args)["station"] == str(_change(args).station),
            "Q3": lambda world, args: (
                _row(world, args)["period"]
                == f'{{"end":"{_iso(RETRIEVED)}","start":"{_iso(STARTED)}"}}'
            ),
            "Q4": lambda world, args: (
                _row(world, args)["utc_offset"] == UTC_MINUS_4 // dt.timedelta(microseconds=1)
            ),
            "Q5": lambda world, args: str(_given_survey(args)) in _surveys(world, args),
            "Q6": lambda world, args: _surveys(world, args) == {str(_given_survey(args))},
            "Q7": lambda world, args: _row(world, args)["setup_by"] == "a field technician",
            "Q8": lambda world, args: (
                _row(world, args)["camera_delay"]
                == SETTINGS.camera_delay // dt.timedelta(microseconds=1)
            ),
            "Q9": lambda world, args: _row(world, args)["capture_setting"] == "video",
            "Q10": lambda world, args: _row(world, args)["detection_distance"] == GEOMETRY.distance,
            "Q11": lambda world, args: _row(world, args)["camera_height"] == GEOMETRY.height,
            "Q12": lambda world, args: _row(world, args)["camera_tilt"] == GEOMETRY.tilt,
            "Q13": lambda world, args: _row(world, args)["camera_heading"] == GEOMETRY.heading,
            "Q14": lambda world, args: _row(world, args)["angle_of_view_degrees"] == 42.0,
            "Q15": lambda world, args: _row(world, args)["marked_area_square_metres"] == 9.0,
            "Q16": lambda world, _args: len(events_of(world, world.camera_id("CAM 208"))) == 2,
            "Q17": lambda world, args: (
                _ending(world, args).kind == CameraEventKind.RETRIEVED_AND_FAILED.value
            ),
            # 25 May 2026 at 14:30 UTC falls on 25 May at the corrected UTC-4 (FR1-8).
            "Q18": lambda world, args: _ending(world, args).date == "2026-05-25",
            "Q19": lambda world, args: _ending(world, args).camera == str(_change(args).camera),
            "Q20": lambda world, args: (
                _row(world, args)["state"] == DeploymentState.ENDED.value
                and _ending(world, args).id == _row(world, args)["ending_event"]
            ),
            "Q21": lambda world, args: len(_failed_periods(world, args)) == 1,
            "Q22": lambda world, args: (
                _failed_periods(world, args)[0]["period"]
                == f'{{"end":"{_iso(RETRIEVED)}","start":"{_iso(STARTED)}"}}'
            ),
            "Q23": lambda world, args: (
                _failed_periods(world, args)[0]["deployment"] == str(_deployment(args))
            ),
            "Q24": lambda world, args: (
                _ending(world, args).kind == CameraEventKind.RETRIEVED_AND_FAILED.value
                and len(_failed_periods(world, args)) == 1
            ),
            "Q25": lambda world, args: (
                _ending(world, args).kind == CameraEventKind.RETRIEVED_AND_WORKING.value
                and not _failed_periods(world, args)
            ),
        },
    )
)
