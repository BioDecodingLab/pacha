"""The contract binding of restore_deployment: CAM 207's deleted deployment back at ST22."""

# pylint: disable=duplicate-code  # The bindings of related commands read the same rows.

import datetime as dt
import uuid

from pacha.shared_kernel.enumerations import CameraEventKind, DeploymentState, PeriodOrigin
from pacha.shared_kernel.identifiers import DeploymentId
from tests.contract_bindings.field_register.scenes import (
    FIXES,
    data_of,
    deleted_with_its_code_taken,
    deployment_row,
    events_of,
    periods_of,
    placed,
    second_station,
)
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import COORDINATOR, PLACED, RegisterWorld, new_deployment

ENDED_AT = FIXES.ended_at or PLACED


def _deployment(args: Arguments) -> DeploymentId:
    value = args["deployment"]
    assert isinstance(value, uuid.UUID)  # Every arrangement passes a DeploymentId.
    return DeploymentId(value)


def _deleted(world: RegisterWorld) -> Arguments:
    scene = placed(world)
    world.service.delete_deployment(
        COORDINATOR, scene.deployment, reopen_replaced_deployment=False, warning_confirmed=False
    )
    return {"coordinator": COORDINATOR, "deployment": scene.deployment, "fixes": None}


def _fixed(world: RegisterWorld) -> Arguments:
    scene = deleted_with_its_code_taken(world)
    return {"coordinator": COORDINATOR, "deployment": scene.deployment, "fixes": FIXES}


def _camera_elsewhere(world: RegisterWorld) -> Arguments:
    """CAM 207 went out to ST23 after the deletion, and the restore gives no end."""
    arguments = _deleted(world)
    station = second_station(world, "CAM 216")
    row = deployment_row(world, _deployment(arguments))
    request = new_deployment(
        world.camera_id("CAM 207"),
        frozenset({world.survey("Third 2026")}),
        start=PLACED + dt.timedelta(days=30),
        station=station,
    )
    world.place(request)
    assert row.deleted_at is not None  # The deployment stays deleted while CAM 207 is out.
    return arguments


def _row(world: RegisterWorld, args: Arguments) -> dict[str, object]:
    return data_of(deployment_row(world, _deployment(args)))


def _restore_event(world: RegisterWorld, args: Arguments) -> dict[str, object]:
    (event,) = [
        data_of(e)
        for e in events_of(world, world.camera_id("CAM 207"))
        if e.id == _row(world, args)["ending_event"]
    ]
    return event


def _idle(world: RegisterWorld, args: Arguments) -> list[dict[str, object]]:
    return [
        data_of(p)
        for p in periods_of(world, _deployment(args))
        if p.origin == PeriodOrigin.FAILED_RETRIEVAL.value
    ]


def _iso(moment: dt.datetime) -> str:
    return moment.isoformat(timespec="microseconds")


_FIXED = ("Q2", "Q3", "Q4", "Q5", "Q6", "Q7", "Q8", "Q9", "Q10", "Q11")

open_world = opener(
    Binding(
        plain=_deleted,
        arranged={"X1": _camera_elsewhere, **dict.fromkeys(_FIXED, _fixed)},
        meets={
            "P1": coordinator_holds_role,
            "P2": lambda world, args: _row(world, args)["deleted_at"] is not None,
        },
        holds={
            "Q1": lambda world, args: _row(world, args)["deleted_at"] is None,
            "Q2": lambda world, args: (
                f'"end":"{_iso(ENDED_AT)}"' in str(_row(world, args)["period"])
            ),
            "Q3": lambda world, args: _row(world, args)["code"] == FIXES.new_readable_code,
            "Q4": lambda world, args: _restore_event(world, args)["visit"] is None,
            "Q5": lambda world, args: (
                _restore_event(world, args)["kind"] == CameraEventKind.RETRIEVED_AND_FAILED.value
            ),
            "Q6": lambda world, args: _restore_event(world, args)["date"] == "2026-05-15",
            "Q7": lambda world, args: (
                _restore_event(world, args)["camera"] == _row(world, args)["camera"]
            ),
            "Q8": lambda world, args: _row(world, args)["state"] == DeploymentState.ENDED.value,
            "Q9": lambda world, args: len(_idle(world, args)) == 1,
            "Q10": lambda world, args: (
                _idle(world, args)[0]["period"]
                == f'{{"end":"{_iso(ENDED_AT)}","start":"{_iso(PLACED)}"}}'
            ),
            "Q11": lambda world, args: (
                _idle(world, args)[0]["deployment"] == str(_deployment(args))
            ),
        },
    )
)
