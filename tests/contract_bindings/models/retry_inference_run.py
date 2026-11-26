"""The contract binding of retry_inference_run: a coordinator retries run inf-35 after a power cut.

The record of the Interrupted run is all that this computer holds of it after the restart, as in
UC-33 E10, so the arrangement writes that record and leaves the line of runs empty.
"""

from pacha.shared_kernel.enumerations import InferenceRunState
from tests.contract_bindings.models.table import Arguments, Binding, opener
from tests.support.inference import (
    current_detector,
    interrupted_run,
    member_may_run,
    run_column,
    run_exists,
    run_named,
)
from tests.support.models import PRACTITIONER, ModelsWorld


def _interrupted(world: ModelsWorld) -> Arguments:
    detector = current_detector(world)
    run = interrupted_run(world, world.import_card([2, 1]), detector)
    return {"member": PRACTITIONER, "inference_run": run}


open_world = opener(
    Binding(
        plain=_interrupted,
        meets={
            "P1": member_may_run,
            "P2": run_exists,
            "P3": lambda world, args: (
                run_column(world, run_named(args), "state") == InferenceRunState.INTERRUPTED.value
            ),
        },
        holds={
            "Q1": lambda world, args: (
                run_column(world, run_named(args), "state") == InferenceRunState.RUNNING.value
            ),
            "Q2": lambda world, args: run_column(world, run_named(args), "stop_reason") is None,
        },
    )
)
