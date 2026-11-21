"""The contract binding of record_camera_event: CAM 207 at ST22 is stolen (UC-12 Update, D-910)."""

import datetime as dt
from typing import Final

from pacha.field_register.domain import Deployment
from pacha.field_register.tables import CameraEventRow
from pacha.shared_kernel.dtos import CameraEventRecord
from pacha.shared_kernel.enumerations import CameraEventKind
from pacha.shared_kernel.values import Interval
from tests.contract_bindings.field_register.camera_events import (
    TODAY,
    deployment_of,
    deployments_of,
    event,
    events_of_kind,
)
from tests.contract_bindings.field_register.cameras import (
    camera_of,
    camera_row,
    changed_by_another,
    details,
)
from tests.contract_bindings.field_register.scenes import placed
from tests.contract_bindings.field_register.table import (
    Arguments,
    Arranger,
    Binding,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import COORDINATOR, PLACED, RegisterWorld

WORKING: Final = dt.date(2026, 6, 1)
"""The last date the team verified CAM 207 working, on a revision at ST22."""

REASON: Final = "Strap cut at the tree"
"""The reason she types for the theft."""

STOLEN: Final = event(CameraEventKind.STOLEN, last_verified_working=WORKING, reason=REASON)
"""The event of a plain call."""

END: Final = dt.datetime(2026, 6, 2, 4, 59, 59, 999000, tzinfo=dt.UTC)
"""The last millisecond of 1 June 2026 at UTC-5, where the deployment ends."""

TOMORROW: Final = event(
    CameraEventKind.STOLEN, TODAY + dt.timedelta(days=1), last_verified_working=WORKING
)
"""A theft dated after today, outside the dates allowed (UC-12 E4)."""

BEFORE_THE_START: Final = event(CameraEventKind.STOLEN, last_verified_working=dt.date(2026, 5, 10))
"""A theft whose last date verified working falls before the deployment's start (UC-12 E10)."""

_NOT_HERE: Final = {
    CameraEventKind.RETRIEVED_AND_WORKING,
    CameraEventKind.RETRIEVED_AND_FAILED,
    CameraEventKind.REGISTERED,
    CameraEventKind.CORRECTION,
}


def _with(given: CameraEventRecord, *, deployed: bool = True) -> Arranger:
    def arrange(world: RegisterWorld) -> Arguments:
        camera = placed(world).camera if deployed else world.camera()
        return {"coordinator": COORDINATOR, "camera": camera, "event": given}

    return arrange


def _changed_meanwhile(world: RegisterWorld) -> Arguments:
    # She saves a note on CAM 207, so PACHA knows the version she has; a note from the field
    # computer then arrives before she records the theft (UC-12 E5).
    arguments = _with(STOLEN)(world)
    camera = camera_of(arguments)
    world.service.update_camera(COORDINATOR, camera, details("CAM 207", comment="64 GB card"))
    changed_by_another(world, camera, "Battery changed on 17 October")
    return arguments


def _event_of(arguments: Arguments) -> CameraEventRecord:
    given = arguments["event"]
    assert isinstance(given, CameraEventRecord)
    return given


def _new_row(world: RegisterWorld, arguments: Arguments) -> CameraEventRow:
    (row,) = events_of_kind(world, camera_of(arguments), CameraEventKind.STOLEN)
    return row


def _ended(world: RegisterWorld, arguments: Arguments) -> Deployment:
    (deployment,) = deployments_of(world, camera_of(arguments))
    return deployment_of(world, deployment.id)


open_world = opener(
    Binding(
        plain=_with(STOLEN),
        arranged={
            "X1": _with(STOLEN, deployed=False),
            "X2": _with(TOMORROW),
            "X3": _with(BEFORE_THE_START),
            "X4": _changed_meanwhile,
        },
        meets={
            "P1": coordinator_holds_role,
            "P2": lambda world, args: camera_row(world, args).deleted_at is None,
            "P3": lambda _world, args: _event_of(args).kind not in _NOT_HERE,
            "P4": lambda _world, args: _event_of(args).last_verified_working is not None,
        },
        holds={
            "Q1": lambda world, args: bool(_new_row(world, args).id),
            "Q2": lambda world, args: _new_row(world, args).kind == "stolen",
            "Q3": lambda world, args: _new_row(world, args).date == TODAY.isoformat(),
            "Q4": lambda world, args: _new_row(world, args).camera == str(camera_of(args)),
            "Q5": lambda world, args: (
                _new_row(world, args).last_verified_working == WORKING.isoformat()
            ),
            "Q6": lambda world, args: _new_row(world, args).reason == REASON,
            "Q7": lambda world, args: (
                str(_ended(world, args).ending_event) == _new_row(world, args).id
            ),
            "Q8": lambda world, args: _ended(world, args).period == Interval(PLACED, END),
        },
    )
)
