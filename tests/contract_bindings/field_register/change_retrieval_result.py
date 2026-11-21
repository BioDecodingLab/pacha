"""The contract binding of change_retrieval_result: a result typed wrong (UC-12 V8)."""

from pacha.field_register.domain import Deployment
from pacha.field_register.tables import CameraEventRow
from pacha.shared_kernel.enumerations import CameraEventKind, RetrievalResult
from pacha.shared_kernel.values import Interval
from tests.contract_bindings.field_register.camera_events import (
    CORRECTION_HOLDS,
    History,
    called,
    deployments_of,
    events_of_kind,
    failed_periods,
    fails_a_check,
    placed_again,
    retrieved,
)
from tests.contract_bindings.field_register.cameras import camera_row
from tests.contract_bindings.field_register.scenes import RETRIEVED, events_of
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import COORDINATOR, PLACED, RegisterWorld

_KIND_OF = {
    RetrievalResult.RETRIEVED_WORKING: CameraEventKind.RETRIEVED_AND_WORKING,
    RetrievalResult.RETRIEVED_FAILED: CameraEventKind.RETRIEVED_AND_FAILED,
}


def _call(history: History, result: RetrievalResult) -> Arguments:
    return {
        "coordinator": COORDINATOR,
        "camera": history.camera,
        "event": history.event,
        "result": result,
    }


def _typed_working(world: RegisterWorld) -> Arguments:
    return _call(retrieved(world, camera_on=True), RetrievalResult.RETRIEVED_FAILED)


def _typed_failed(world: RegisterWorld) -> Arguments:
    return _call(retrieved(world, camera_on=False), RetrievalResult.RETRIEVED_WORKING)


def _changed(world: RegisterWorld) -> Arguments:
    history = retrieved(world, camera_on=True)
    fails_a_check(world, history)
    return _call(history, RetrievalResult.RETRIEVED_FAILED)


def _later(world: RegisterWorld) -> Arguments:
    history = retrieved(world, camera_on=True)
    placed_again(world, history)
    return _call(history, RetrievalResult.RETRIEVED_FAILED)


def _new_kind(arguments: Arguments) -> CameraEventKind:
    result = arguments["result"]
    assert isinstance(result, RetrievalResult)
    return _KIND_OF[result]


def _named_kinds(world: RegisterWorld, arguments: Arguments) -> list[str]:
    camera, named = called(arguments)
    return [row.kind for row in events_of(world, camera) if row.id == named]


def _retrieval_of(world: RegisterWorld, arguments: Arguments) -> CameraEventRow:
    # The first retrieval carries the other result, so the one row of the new kind is the new one.
    (row,) = events_of_kind(world, called(arguments)[0], _new_kind(arguments))
    return row


def _ended(world: RegisterWorld, arguments: Arguments) -> Deployment:
    (deployment,) = deployments_of(world, called(arguments)[0])
    return deployment


def _is_retrieval_with_another_result(world: RegisterWorld, arguments: Arguments) -> bool:
    kinds = _named_kinds(world, arguments)
    retrievals = {
        CameraEventKind.RETRIEVED_AND_WORKING.value,
        CameraEventKind.RETRIEVED_AND_FAILED.value,
    }
    return len(kinds) == 1 and kinds[0] in retrievals and kinds[0] != _new_kind(arguments).value


open_world = opener(
    Binding(
        plain=_typed_working,
        arranged={"Q14": _typed_failed, "X1": _changed, "X2": _later},
        meets={
            "P1": coordinator_holds_role,
            "P2": lambda world, args: camera_row(world, args).deleted_at is None,
            "P3": lambda world, args: len(_named_kinds(world, args)) == 1,
            "P4": _is_retrieval_with_another_result,
        },
        holds={
            **CORRECTION_HOLDS,
            "Q6": lambda world, args: bool(_retrieval_of(world, args).id),
            "Q7": lambda world, args: _retrieval_of(world, args).kind == _new_kind(args).value,
            "Q8": lambda world, args: _retrieval_of(world, args).date == "2026-05-25",
            "Q9": lambda world, args: _retrieval_of(world, args).camera == str(called(args)[0]),
            "Q10": lambda world, args: (
                str(_ended(world, args).ending_event) == _retrieval_of(world, args).id
            ),
            "Q11": lambda world, args: len(failed_periods(world, _ended(world, args).id)) == 1,
            "Q12": lambda world, args: (
                [period.period for period in failed_periods(world, _ended(world, args).id)]
                == [Interval(PLACED, RETRIEVED)]
            ),
            "Q13": lambda world, args: all(
                period.deployment == _ended(world, args).id
                for period in failed_periods(world, _ended(world, args).id)
            ),
            "Q14": lambda world, args: not failed_periods(world, _ended(world, args).id),
        },
    )
)
