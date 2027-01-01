"""The fakes and the arrangements behind the comparison of a job's models (UC-26).

The measurement log of the Desktop shell and the stored results of a detector are fakes of the
views of other modules (D-1038). The acceptance and the evaluations that no merged operation
writes yet are rows that a test writes by hand.
"""

import dataclasses
import datetime as dt
import uuid
from typing import TYPE_CHECKING, Final

from pacha.models.comparison import EvaluationFigures
from pacha.models.domain import BoxResult
from pacha.shared_kernel.enumerations import EvaluationState, ModelState
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import ComputerKeyId, DetectorId, ModelId, SequenceId
from pacha.shared_kernel.values import Estimate

if TYPE_CHECKING:
    from pacha.shared_kernel.records import Record
    from tests.support.models import ModelsWorld


# One evaluation with a different figure in each field, so that no field can stand in for another.
EVERY_FIGURE: Final = EvaluationFigures(
    unseen_accuracy=0.9,
    seen_accuracy=0.99,
    core_score=0.8,
    ghost_rate=Estimate(4.0, 3.0, 5.0),
    calibration_error=Estimate(0.03, 0.02, 0.05),
    largest_f1_drop=Estimate(0.07, 0.06, 0.08),
    animal_recall=Estimate(0.97, 0.96, 0.98),
)


@dataclasses.dataclass
class FakeTimingLog:
    """The measurement log of the shell: the timings of this computer's records and set ones.

    Attributes:
        made: Every record made on the world's computers, among which the timings are read.
        computer: The computer whose timings count.
        measured: The timings that a test arranges.
    """

    made: list["Record"]
    computer: ComputerKeyId
    measured: dict[ModelId, dt.timedelta] = dataclasses.field(default_factory=dict)

    def minutes_per_1000(self, models: set[ModelId]) -> dict[ModelId, dt.timedelta]:
        """Give the latest timing of each model that this computer made."""
        latest = dict(self.measured)
        for record in self.made:
            if record.type == "ModelTiming" and record.key == self.computer:
                model = ModelId(uuid.UUID(str(record.body["model"])))
                latest[model] = dt.timedelta(
                    minutes=float(str(record.body["minutes_per_1000_media"]))
                )
        return {model: minutes for model, minutes in latest.items() if model in models}


@dataclasses.dataclass
class FakeDetectorResults:
    """The stored results of each detector and the sequences that nobody has answered.

    Attributes:
        stored: The stored results of each detector.
        open_sequences: The unanswered sequences.
    """

    stored: dict[DetectorId, list[BoxResult]] = dataclasses.field(default_factory=dict)
    open_sequences: set[SequenceId] = dataclasses.field(default_factory=set)

    def stored_results(self, detector: DetectorId) -> set[BoxResult]:
        """Give what the detector's stored results found."""
        return set(self.stored.get(detector, []))

    def unanswered(self) -> set[SequenceId]:
        """List the unanswered sequences."""
        return set(self.open_sequences)

    def open_with_scores(self, detector: ModelId, *scores: float | None) -> list[SequenceId]:
        """Add one unanswered sequence for each score that the detector's stored result holds."""
        sequences = [SequenceId(uuid.uuid4()) for _ in scores]
        self.open_sequences.update(sequences)
        self.stored.setdefault(DetectorId(detector), []).extend(
            BoxResult(sequence, score) for sequence, score in zip(sequences, scores, strict=True)
        )
        return sequences


def accept(world: "ModelsWorld", model: ModelId) -> None:
    """Accept a model, so that every refresh of its state reads it as accepted (UC-25)."""
    decision = str(uuid.uuid4())
    world.write(
        "model_decision",
        id=decision,
        model=str(model),
        decided_at=to_column(world.clock.now()),
    )
    world.write("acceptance", id=decision)
    world.set_state(model, ModelState.ACCEPTED)


def evaluate(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A test sets any column.
    world: "ModelsWorld",
    model: ModelId,
    *,
    detector: ModelId | None = None,
    ran_at: dt.datetime | None = None,
    state: EvaluationState = EvaluationState.FINISHED,
    accuracy: float | None = None,
    recall: float | None = None,
) -> str:
    """Keep one evaluation of a model, with its accuracy or its detector's animal recall."""
    evaluation = str(uuid.uuid4())
    figures: dict[str, object] = {}
    if accuracy is not None:
        figures["unseen_accuracy"] = accuracy
    if recall is not None:
        figures["animal_recall_per_sequence"] = to_column(
            Estimate(value=recall, low=recall - 0.01, high=recall + 0.01)
        )
    if detector is not None:
        figures["detector_in_use"] = str(detector)
    world.write(
        "evaluation",
        id=evaluation,
        model=str(model),
        state=state.value,
        ran_at=to_column(world.clock.now() if ran_at is None else ran_at),
        **figures,
    )
    return evaluation
