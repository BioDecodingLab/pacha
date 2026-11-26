"""The contract binding of recompute_proposals: an annotator asks again for a night sequence.

The detector's threshold is 0.2, and the annotator asks for 0.1 on a brighter copy of the photos
(UC-02 V16). Models reads no assignment, so the arrangement gives one batch that holds the
sequence, which stands for the assignment that Annotation's view would show (UC-02 pre).
"""

import uuid

from pacha.shared_kernel.dtos import RecomputeSettings
from pacha.shared_kernel.identifiers import BatchId, SequenceId
from tests.contract_bindings.models.table import Arguments, Binding, opener
from tests.support.inference import (
    current_detector,
    only_run,
    run_column,
    runs,
    uses_of,
)
from tests.support.models import PRACTITIONER, ModelsWorld

_THRESHOLD = 0.1
_DETECTORS_OWN = 0.2


def _arranged(world: ModelsWorld, settings: RecomputeSettings) -> Arguments:
    current_detector(world, _DETECTORS_OWN)
    imported = world.import_card([2, 1])
    sequence = imported.sequences[0]
    world.scopes.batches[BatchId(uuid.uuid4())] = (sequence,)
    return {"annotator": PRACTITIONER, "sequence": sequence, "settings": settings}


def _lower_threshold(world: ModelsWorld) -> Arguments:
    return _arranged(world, RecomputeSettings(detection_threshold=_THRESHOLD, brighter_copy=False))


def _brighter(world: ModelsWorld) -> Arguments:
    return _arranged(world, RecomputeSettings(detection_threshold=None, brighter_copy=True))


def _sequence(args: Arguments) -> SequenceId:
    sequence = args["sequence"]
    assert isinstance(sequence, uuid.UUID)  # The arrangements pass a sequence.
    return SequenceId(sequence)


def _threshold_of_the_use(world: ModelsWorld, args: Arguments) -> bool:
    (use,) = uses_of(world, only_run(world))
    settings = args["settings"]
    assert isinstance(settings, RecomputeSettings)  # The arrangements pass the settings.
    wanted = (
        _DETECTORS_OWN if settings.detection_threshold is None else settings.detection_threshold
    )
    return use[1] == "current" and use[3] == wanted


open_world = opener(
    Binding(
        plain=_lower_threshold,
        arranged={"Q5": _brighter},
        meets={
            "P1": lambda world, args: args["annotator"] in world.people,
            "P2": lambda world, args: any(
                _sequence(args) in sequences for sequences in world.scopes.batches.values()
            ),
            "P3": lambda world, args: any(
                _sequence(args) in sequences for sequences in world.scopes.batches.values()
            ),
        },
        holds={
            "Q1": lambda world, _args: len(runs(world)) == 1,
            "Q2": lambda world, args: (
                run_column(world, only_run(world), "started_by") == str(args["annotator"])
            ),
            "Q3": _threshold_of_the_use,
            "Q4": lambda world, _args: (
                run_column(world, only_run(world), "uses_usual_settings") == 0
            ),
            "Q5": lambda world, _args: (
                run_column(world, only_run(world), "uses_brighter_copy") == 1
            ),
        },
    )
)
