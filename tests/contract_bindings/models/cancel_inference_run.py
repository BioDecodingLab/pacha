"""The contract binding of cancel_inference_run: a coordinator cancels a run three minutes into it.

The run starts through the operation of UC-33 over one imported card, so it holds the hardware
of the fake worker until the test cancels it (UC-33 V3).
"""

from pacha.shared_kernel.enumerations import InferenceRunState, StopReason
from tests.contract_bindings.models.table import Arguments, Binding, opener
from tests.support.inference import (
    current_detector,
    member_may_run,
    only_run,
    request_over,
    run_column,
    run_exists,
    run_named,
)
from tests.support.models import PRACTITIONER, ModelsWorld


def _running(world: ModelsWorld) -> Arguments:
    current_detector(world)
    request = request_over(world.import_card([2, 1]))
    world.service.start_inference_run(PRACTITIONER, request)
    return {"member": PRACTITIONER, "inference_run": only_run(world)}


def _already_cancelled(world: ModelsWorld) -> Arguments:
    arguments = _running(world)
    world.service.cancel_inference_run(PRACTITIONER, run_named(arguments))
    return arguments


open_world = opener(
    Binding(
        plain=_running,
        arranged={"X1": _already_cancelled},
        meets={
            "P1": member_may_run,
            "P2": run_exists,
        },
        holds={
            "Q1": lambda world, args: (
                run_column(world, run_named(args), "state") == InferenceRunState.FAILED.value
            ),
            "Q2": lambda world, args: (
                run_column(world, run_named(args), "stop_reason") == StopReason.CANCELLED.value
            ),
            "Q3": lambda world, args: (
                '"end":null' not in str(run_column(world, run_named(args), "period"))
            ),
        },
    )
)
