"""The contract binding of undo_deployment_restore: the restore with an end and a code undone."""

# pylint: disable=duplicate-code  # The bindings of related commands read the same rows.

import uuid

from pacha.shared_kernel.enumerations import CameraEventKind
from pacha.shared_kernel.identifiers import DeploymentId
from tests.contract_bindings.field_register.scenes import (
    data_of,
    deployment_row,
    events_of,
    periods_of,
    restored_with_fixes,
)
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import COORDINATOR, NOW, RegisterWorld


def _deployment(args: Arguments) -> DeploymentId:
    value = args["deployment"]
    assert isinstance(value, uuid.UUID)  # Every arrangement passes a DeploymentId.
    return DeploymentId(value)


def _call(world: RegisterWorld) -> Arguments:
    scene = restored_with_fixes(world)
    return {"coordinator": COORDINATOR, "deployment": scene.deployment}


def _depended_on(world: RegisterWorld) -> Arguments:
    """The coordinator records after the restore that the deployment produced no media."""
    arguments = _call(world)
    world.service.record_deployment_without_media(
        COORDINATOR, _deployment(arguments), "the card came back empty"
    )
    return arguments


def _row(world: RegisterWorld, args: Arguments) -> dict[str, object]:
    return data_of(deployment_row(world, _deployment(args)))


def _correction(world: RegisterWorld) -> dict[str, object]:
    (event,) = [
        data_of(e)
        for e in events_of(world, world.camera_id("CAM 207"))
        if e.kind == CameraEventKind.CORRECTION.value
    ]
    return event


def _restore_event_id(world: RegisterWorld) -> str:
    """The retrieval event that the restore created, the one with no visit on 15 May."""
    (event,) = [
        e.id
        for e in events_of(world, world.camera_id("CAM 207"))
        if e.kind == CameraEventKind.RETRIEVED_AND_FAILED.value and e.visit is None
    ]
    return event


open_world = opener(
    Binding(
        plain=_call,
        arranged={"X1": _depended_on},
        meets={
            "P1": coordinator_holds_role,
            "P2": lambda world, args: _row(world, args)["deleted_at"] is None,
            "P3": lambda world, args: _row(world, args)["standing_restore"] is not None,
        },
        holds={
            "Q1": lambda world, args: (
                _row(world, args)["deleted_at"] == NOW.isoformat(timespec="microseconds")
            ),
            "Q2": lambda world, args: '"end":null' in str(_row(world, args)["period"]),
            "Q3": lambda world, args: _row(world, args)["code"] == "ST22 CAM 207 2026-05-15",
            "Q4": lambda world, args: _row(world, args)["ending_event"] is None,
            "Q5": lambda world, _args: bool(_correction(world)),
            "Q6": lambda world, _args: (
                _correction(world)["kind"] == CameraEventKind.CORRECTION.value
            ),
            # 19 October 2026 at 15:00 UTC falls on 19 October at UTC-5 (FR1-8).
            "Q7": lambda world, _args: _correction(world)["date"] == "2026-10-19",
            "Q8": lambda world, args: _correction(world)["camera"] == _row(world, args)["camera"],
            "Q9": lambda world, _args: _correction(world)["corrected"] == _restore_event_id(world),
            "Q10": lambda world, args: not periods_of(world, _deployment(args)),
        },
    )
)
