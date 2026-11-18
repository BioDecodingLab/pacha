"""The contract binding of create_deployment: a camera placed at a new station «ST22»."""

import datetime as dt
from typing import Final

from pacha.field_register.tables import (
    CameraRow,
    DeploymentRow,
    StationRow,
    SurveyDeploymentsRow,
    SurveyRow,
    VisitRow,
)
from pacha.shared_kernel.dtos import DetectionGeometry, NewDeployment, NewStation, Period, Position
from pacha.shared_kernel.enumerations import CameraState, DeploymentState, VisitAction
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import (
    COORDINATOR,
    HERE,
    ORGANISATION,
    PLACED,
    SETTINGS,
    UTC_MINUS_5,
    RegisterWorld,
    new_deployment,
    new_visit,
)

GEOMETRY: Final = DetectionGeometry(
    distance=4.5,
    height=0.6,
    tilt=-5.0,
    heading=270.0,
    angle_of_view_degrees=40.0,
    marked_area_square_metres=12.0,
)


def _request(args: Arguments) -> NewDeployment:
    request = args["new_deployment"]
    assert isinstance(request, NewDeployment)  # Every arrangement below passes one.
    return request


def _call(world: RegisterWorld) -> Arguments:
    request = new_deployment(world.camera(), frozenset({world.survey()}))
    changes = {"detection_geometry": GEOMETRY, "set_up_by": frozenset({"a field technician"})}
    return {"coordinator": COORDINATOR, "new_deployment": request.model_copy(update=changes)}


def _deployed(world: RegisterWorld) -> Arguments:
    camera, survey = world.camera(), world.survey()
    world.deployment(camera, frozenset({survey}))
    return {
        "coordinator": COORDINATOR,
        "new_deployment": new_deployment(camera, frozenset({survey})),
    }


def _future(world: RegisterWorld) -> Arguments:
    start = world.clock.now() + dt.timedelta(days=1)
    request = new_deployment(world.camera(), frozenset({world.survey()}), start=start)
    return {"coordinator": COORDINATOR, "new_deployment": request}


def _swapped_coordinates(world: RegisterWorld) -> Arguments:
    place = NewStation(
        code="ST22",
        location_name="Upper lookout",
        coordinates=Position(latitude=-78.29, longitude=-180.61),
    )
    request = new_deployment(world.camera(), frozenset({world.survey()}), place=place)
    return {"coordinator": COORDINATOR, "new_deployment": request}


def _outside_survey(world: RegisterWorld) -> Arguments:
    spring = Period(start=dt.date(2026, 1, 1), end=dt.date(2026, 3, 31))
    request = new_deployment(world.camera(), frozenset({world.survey(period=spring)}))
    return {"coordinator": COORDINATOR, "new_deployment": request}


def _registered_twice(world: RegisterWorld) -> Arguments:
    # The camera came back at once, so it is Registered and its first deployment still names
    # the same station and start (UC-13 E15).
    camera, survey = world.camera(), world.survey()
    first = world.deployment(camera, frozenset({survey}))
    retrieval = new_visit(VisitAction.RETRIEVAL, PLACED + dt.timedelta(hours=1))
    world.service.add_visit_by_hand(COORDINATOR, first, retrieval)
    request = new_deployment(camera, frozenset({survey}), station=world.station_of(first))
    return {"coordinator": COORDINATOR, "new_deployment": request}


def _new(world: RegisterWorld) -> DeploymentRow:
    (row,) = world.rows(DeploymentRow, DeploymentRow.state == DeploymentState.ACTIVE.value)
    return row


def _station(world: RegisterWorld) -> StationRow:
    (row,) = world.rows(StationRow, StationRow.id == _new(world).station)
    return row


def _placement(world: RegisterWorld) -> VisitRow:
    (row,) = world.rows(VisitRow, VisitRow.deployment == _new(world).id)
    return row


def _camera_exists(world: RegisterWorld, args: Arguments) -> bool:
    rows = world.rows(CameraRow, CameraRow.id == str(_request(args).camera))
    return len(rows) == 1 and rows[0].deleted_at is None


def _one_station(world: RegisterWorld, args: Arguments) -> bool:
    request = _request(args)
    listed = request.station is None or bool(
        world.rows(StationRow, StationRow.id == str(request.station))
    )
    return (request.station is None) != (request.new_station is None) and listed


def _live_surveys(world: RegisterWorld, args: Arguments) -> bool:
    wanted = {str(survey) for survey in _request(args).surveys}
    live = {row.id for row in world.rows(SurveyRow, SurveyRow.deleted_at.is_null())}
    return bool(wanted) and wanted <= live


def _camera_deployed(world: RegisterWorld) -> bool:
    (camera,) = world.rows(CameraRow, CameraRow.id == _new(world).camera)
    return camera.state == CameraState.DEPLOYED.value


open_world = opener(
    Binding(
        plain=_call,
        arranged={
            "X1": _deployed,
            "X2": _future,
            "X3": _swapped_coordinates,
            "X4": _outside_survey,
            "X5": _registered_twice,
        },
        meets={
            "P1": coordinator_holds_role,
            "P2": _camera_exists,
            "P3": _one_station,
            "P4": _live_surveys,
        },
        holds={
            "Q1": lambda world, _args: len(world.rows(StationRow)) == 1,
            "Q2": lambda world, _args: _station(world).code == "ST22",
            "Q3": lambda world, _args: _station(world).organisation == str(ORGANISATION),
            "Q4": lambda world, _args: _station(world).location_name == "Upper lookout",
            "Q5": lambda world, _args: _station(world).position == HERE.model_dump_json(),
            "Q6": lambda world, _args: _camera_deployed(world),
            "Q7": lambda world, _args: _new(world).code == "ST22 CAM 207 2026-05-15",
            "Q8": lambda world, _args: (
                _new(world).period == '{"end":null,"start":"2026-05-15T14:30:00.000000+00:00"}'
            ),
            "Q9": lambda world, _args: (
                dt.timedelta(microseconds=_new(world).utc_offset) == UTC_MINUS_5
            ),
            "Q10": lambda world, args: _new(world).camera == str(_request(args).camera),
            "Q11": lambda world, _args: _new(world).station == _station(world).id,
            "Q12": lambda world, args: (
                {
                    link.survey
                    for link in world.rows(
                        SurveyDeploymentsRow, SurveyDeploymentsRow.deployment == _new(world).id
                    )
                }
                == {str(survey) for survey in _request(args).surveys}
            ),
            "Q13": lambda world, _args: _new(world).setup_by == "a field technician",
            "Q14": lambda world, _args: (
                _new(world).camera_delay == SETTINGS.camera_delay // dt.timedelta(microseconds=1)
            ),
            "Q15": lambda world, _args: _new(world).capture_setting == SETTINGS.capture_setting,
            "Q16": lambda world, _args: _new(world).detection_distance == GEOMETRY.distance,
            "Q17": lambda world, _args: _new(world).camera_height == GEOMETRY.height,
            "Q18": lambda world, _args: _new(world).camera_tilt == GEOMETRY.tilt,
            "Q19": lambda world, _args: _new(world).camera_heading == GEOMETRY.heading,
            "Q20": lambda world, _args: (
                _new(world).angle_of_view_degrees == GEOMETRY.angle_of_view_degrees
            ),
            "Q21": lambda world, _args: (
                _new(world).marked_area_square_metres == GEOMETRY.marked_area_square_metres
            ),
            "Q22": lambda world, _args: len(world.rows(VisitRow)) == 1,
            "Q23": lambda world, _args: (
                _placement(world).moment == PLACED.isoformat(timespec="microseconds")
            ),
            "Q24": lambda world, _args: _placement(world).action == VisitAction.PLACEMENT.value,
            "Q25": lambda world, _args: _placement(world).deployment == _new(world).id,
        },
    )
)
