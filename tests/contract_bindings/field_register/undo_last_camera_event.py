"""The contract binding of undo_last_camera_event: CAM 207's theft is undone (UC-12 V5)."""

from pacha.field_register.domain import Deployment
from pacha.shared_kernel.enumerations import CameraEventKind
from tests.contract_bindings.field_register.camera_events import (
    CORRECTION_HOLDS,
    History,
    called,
    deployments_of,
    failed_periods,
    fails_a_check,
    placed_again,
    retrieved,
    stolen,
    swapped,
)
from tests.contract_bindings.field_register.cameras import camera_row
from tests.contract_bindings.field_register.scenes import events_of
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import COORDINATOR, RegisterWorld


def _call(history: History) -> Arguments:
    return {"coordinator": COORDINATOR, "camera": history.camera, "event": history.event}


def _plain(world: RegisterWorld) -> Arguments:
    return _call(stolen(world))


def _swapped(world: RegisterWorld, media: int = 0) -> Arguments:
    # CAM 216 took CAM 207's place at ST22 on 25 May; its deployment holds no photo, or the
    # 3,918 of UC-12 E8.
    history, replacing = swapped(world)
    world.media.counts[replacing] = media
    return _call(history)


def _failed(world: RegisterWorld) -> Arguments:
    return _call(retrieved(world, camera_on=False))


def _changed(world: RegisterWorld) -> Arguments:
    history = retrieved(world, camera_on=True)
    fails_a_check(world, history)
    return _call(history)


def _later(world: RegisterWorld) -> Arguments:
    history = retrieved(world, camera_on=True)
    placed_again(world, history)
    return _call(history)


def _ended(world: RegisterWorld, arguments: Arguments) -> Deployment:
    # CAM 207 has one deployment in every scene that reaches a postcondition.
    (deployment,) = deployments_of(world, called(arguments)[0])
    return deployment


def _replacing(world: RegisterWorld) -> Deployment:
    (deployment,) = deployments_of(world, world.camera_id("CAM 216"))
    return deployment


def _named_event(world: RegisterWorld, arguments: Arguments) -> list[str]:
    camera, named = called(arguments)
    return [row.kind for row in events_of(world, camera) if row.id == named]


open_world = opener(
    Binding(
        plain=_plain,
        arranged={
            "Q8": _swapped,
            "Q9": _failed,
            "X1": _changed,
            "X2": _later,
            "X3": lambda world: _swapped(world, media=3918),
        },
        meets={
            "P1": coordinator_holds_role,
            "P2": lambda world, args: camera_row(world, args).deleted_at is None,
            "P3": lambda world, args: len(_named_event(world, args)) == 1,
            "P4": lambda world, args: (
                CameraEventKind.CORRECTION.value not in _named_event(world, args)
            ),
        },
        holds={
            **CORRECTION_HOLDS,
            "Q6": lambda world, args: _ended(world, args).ending_event is None,
            "Q7": lambda world, args: _ended(world, args).period.end is None,
            "Q8": lambda world, _args: _replacing(world).deleted_at is not None,
            "Q9": lambda world, args: not failed_periods(world, _ended(world, args).id),
        },
    )
)
