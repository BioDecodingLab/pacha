"""The scene that the tests of a card's results and of the sequences without result share.

A current detector ran over one card and covered two of its three sequences. It proposed an
animal for the first, which the model automates, and a person for the same sequence, which it does
not, and it found nothing in the second. A fourth sequence belongs to another card that no run
covered. The scene gives the results that the contract asks for, written out from what it arranged
(UC-14 V13, UC-20 E3). Every identifier is invented (D-1082).
"""

import dataclasses
import json
import uuid
from typing import Final

from pacha.models.ports import SequenceFacts
from pacha.shared_kernel.dtos import (
    CardModelResult,
    PrioritisationScope,
    SequenceLabel,
    SequencesWithoutResult,
)
from pacha.shared_kernel.identifiers import (
    BatchId,
    CardId,
    DeploymentId,
    InferenceRunId,
    ModelId,
    SequenceId,
)
from tests.support.models import ModelsWorld

CARD: Final = CardId(uuid.UUID(int=7000))
OTHER_CARD: Final = CardId(uuid.UUID(int=7001))
RUN: Final = InferenceRunId(uuid.UUID(int=7100))
BATCH: Final = BatchId(uuid.UUID(int=7200))
NOBODY: Final = PrioritisationScope(
    survey=None, stations=frozenset(), deployments=frozenset(), period=None
)
"""A scope that names nothing, which the fake views read as every sequence."""


def _sequence(number: int) -> SequenceId:
    """Give the sequence a scene names by its number."""
    return SequenceId(uuid.UUID(int=8000 + number))


@dataclasses.dataclass(frozen=True)
class ResultScene:
    """A card, a finished run over it and what the run proposed.

    Attributes:
        detector: The current detector.
        labelled: The proposal that the model automates.
        apart: The proposal that the model does not automate.
        result: The result that the contract gives for the card.
        without: The result that the contract gives for the sequences without a result.
    """

    detector: ModelId
    labelled: SequenceLabel
    apart: SequenceLabel
    result: CardModelResult
    without: SequencesWithoutResult


def result_scene(world: ModelsWorld) -> ResultScene:
    """Arrange the run, the sequences and the proposals, and write out the two results."""
    detector = world.detector()
    world.choose_current(detector)
    sequences = [_sequence(n) for n in range(4)]
    covered = sequences[:2]
    world.write(
        "inference_run",
        id=str(RUN),
        state="Finished",
        uses_usual_settings=1,
        cards=json.dumps([str(CARD)]),
        covered_sequences=json.dumps([str(found) for found in covered]),
    )
    world.write(
        "model_use", id="use-1", role="current", inference_run=str(RUN), model=str(detector)
    )
    views = world.sequence_views
    views.sequences = [
        SequenceFacts(
            found, DeploymentId(uuid.UUID(int=9000 + n // 2)), CARD if n < 3 else OTHER_CARD
        )
        for n, found in enumerate(sequences)
    ]
    views.batches[sequences[3]] = BATCH
    labelled = SequenceLabel(
        sequence=covered[0],
        scientific_name="Tapirus pinchaque",
        model="MegaDetector",
        probability=0.97,
        automated=True,
    )
    apart = labelled.model_copy(update={"scientific_name": "Homo sapiens", "automated": False})
    views.labels = [(RUN, apart), (RUN, labelled)]
    return ResultScene(
        detector=detector,
        labelled=labelled,
        apart=apart,
        result=CardModelResult(
            labelled_sequences=(labelled,),
            listed_apart=(apart,),
            without_result=(sequences[2],),
            detector_found_nothing=(sequences[1],),
        ),
        without=SequencesWithoutResult(
            count=2,
            deployments=frozenset({DeploymentId(uuid.UUID(int=9001))}),
            cards=frozenset({CARD, OTHER_CARD}),
            batches=frozenset({BATCH}),
        ),
    )
