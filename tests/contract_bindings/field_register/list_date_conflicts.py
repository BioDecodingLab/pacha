"""The contract binding of list_date_conflicts: a start inside an open deployment (UC-13 E2)."""

# pylint: disable=duplicate-code  # The deployment queries share their preconditions and readings.

import datetime as dt

from pacha.shared_kernel.dtos import DateConflict, DatesToCheck
from pacha.shared_kernel.enumerations import DateConflictKind
from tests.contract_bindings.field_register.camera_queries import camera_exists
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener
from tests.contract_bindings.field_register.scenes import placed
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, PLACED, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    scene = placed(world)
    dates = DatesToCheck(
        camera=scene.camera,
        deployment=None,
        start=PLACED - dt.timedelta(days=1),
        end=None,
        visit_moment=None,
    )
    return {"coordinator": COORDINATOR, "dates": dates}


def _camera_and_deployment_exist(world: RegisterWorld, args: Arguments) -> bool:
    dates = args["dates"]
    assert isinstance(dates, DatesToCheck)  # Every arrangement passes the dates.
    return camera_exists(world, {"camera": dates.camera})


def _the_overlap_names_its_deployment(
    world: RegisterWorld, args: Arguments, result: object
) -> bool:
    del world, args  # The scene fixes the expected conflict.
    assert isinstance(result, list)
    found = [x for x in result if isinstance(x, DateConflict)]
    return [
        (x.kind, None if x.conflicting_deployment is None else x.conflicting_deployment.start)
        for x in found
    ] == [(DateConflictKind.OVERLAPS_OTHER_DEPLOYMENT, PLACED)]


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": coordinator_holds_role, "P2": _camera_and_deployment_exist},
        result=_the_overlap_names_its_deployment,
    )
)
