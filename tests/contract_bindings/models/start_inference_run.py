"""The contract binding of start_inference_run: the current detector runs over one imported card.

One imported card holds three sequences, and the detector that is current for its job runs over
them. The worker is a fake, so a run that holds the hardware sends its sheet to it and no model
runs (D-1058).
"""

from pacha.shared_kernel.dtos import InferenceRequest
from pacha.shared_kernel.enumerations import ModelState
from tests.contract_bindings.models.table import Arguments, Binding, opener
from tests.support.inference import (
    current_detector,
    member_may_run,
    only_run,
    request_over,
    request_over_batches,
    run_column,
    runs,
    uses_of,
)
from tests.support.models import PRACTITIONER, ModelsWorld


def _request(arguments: Arguments) -> InferenceRequest:
    request = arguments["request"]
    assert isinstance(request, InferenceRequest)  # The arrangements pass a request.
    return request


def _plain(world: ModelsWorld) -> Arguments:
    current_detector(world)
    return {"member": PRACTITIONER, "request": request_over(world.import_card([2, 1, 1]))}


def _weights_deleted(world: ModelsWorld) -> Arguments:
    detector = current_detector(world)
    imported = world.import_card([1])
    world.retire_weights(detector)
    return {"member": PRACTITIONER, "request": request_over(imported)}


def _two_batches(world: ModelsWorld) -> Arguments:
    current_detector(world)
    imported = world.import_card([1, 1, 1])
    return {"member": PRACTITIONER, "request": request_over_batches(world, imported)}


def _every_job_has_a_current_model(world: ModelsWorld) -> bool:
    rows = world.rows("SELECT current_model FROM job_setting")
    return all(row[0] is not None for row in rows)


def _named_model_may_run(world: ModelsWorld, request: InferenceRequest) -> bool:
    if request.named_model is None:
        return True
    state = world.column(request.named_model, "state")
    retired = world.column(request.named_model, "weights_retired")
    return state in {ModelState.ACCEPTED, ModelState.SUPERSEDED} and not retired


def _something_to_classify(world: ModelsWorld, request: InferenceRequest) -> bool:
    parts = world.scopes.sequences_in(request.scope)
    return any(world.runs.readable(part.sequences) for part in parts)


def _batch_of_each_run(world: ModelsWorld, arguments: Arguments) -> bool:
    expected = {str(batch) for batch in _request(arguments).scope.batches}
    found = {str(row[0]) for row in world.rows("SELECT batch FROM inference_run")}
    return found == expected


def _scope_of_the_run(world: ModelsWorld, arguments: Arguments) -> bool:
    scope = _request(arguments).scope
    run = only_run(world)
    cards = run_column(world, run, "cards")
    return all(str(card) in str(cards) for card in scope.cards) and (
        run_column(world, run, "batch") is None
    )


def _models_of_the_run(world: ModelsWorld, arguments: Arguments) -> bool:
    del arguments  # The plan holds the one current detector.
    (detector,) = world.rows(
        "SELECT model.id, model.untested, detector.detection_threshold FROM model"
        " JOIN detector USING (id)"
    )
    expected = {(detector[0], "current", detector[1], detector[2])}
    return all(uses_of(world, run) == expected for run in runs(world))


open_world = opener(
    Binding(
        plain=_plain,
        arranged={"X1": _weights_deleted, "Q1": _two_batches, "Q4": _two_batches},
        meets={
            "P1": member_may_run,
            "P2": lambda world, args: world.scopes.knows(_request(args).scope),
            "P3": lambda world, args: _named_model_may_run(world, _request(args)),
            "P4": lambda world, _args: _every_job_has_a_current_model(world),
            "P5": lambda world, args: _something_to_classify(world, _request(args)),
        },
        holds={
            "Q1": lambda world, args: (
                len(runs(world)) == len(world.scopes.sequences_in(_request(args).scope))
            ),
            "Q2": lambda world, args: (
                {run_column(world, run, "started_by") for run in runs(world)}
                == {str(args["member"])}
            ),
            "Q3": _models_of_the_run,
            "Q4": _batch_of_each_run,
            "Q5": _scope_of_the_run,
        },
    )
)
