"""The scenario binding of UC-29, Train the model: flow V2, deleting a model that no work uses.

The flow reads the model of a training run through the queries of Models and datasets and deletes
it through delete_model. The other flows start, cancel and read training runs, and the scenario
runtime reports each pending while an operation of its steps keeps its skeleton body (D-1114).
The task that builds such an operation writes its steps here.
"""

# pylint: disable=duplicate-code  # Every binding reads its steps in the same shape.

import dataclasses
import re
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.models.errors import ModelInUse
from pacha.shared_kernel.enumerations import ModelUseKind
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import ModelId, TrainingRunId
from tests.acceptance.steps.scenario import Keyword, Step
from tests.support.models import PRACTITIONER, ModelsWorld

_REGISTRY: Final[list[tuple[Keyword, re.Pattern[str], Callable[..., None]]]] = []
_BACKGROUND: Final = (
    "Bruno is an identified ML practitioner",
    # The dataset version's stations are no row that these flows read.
    (
        "in the dataset version valle-2026-v1 the 12 stations of groups 3 to 5 train, and the 4 "
        "stations of group 2 validate"
    ),
    "valle-2026-v1 holds back EST04, EST09, ALT02 and ALT06 for the test",
)


def _step(keyword: Keyword, pattern: str) -> Callable[[Callable[..., None]], Callable[..., None]]:
    """Register a method as the handler of the steps whose text matches the pattern in full."""

    def register(method: Callable[..., None]) -> Callable[..., None]:
        _REGISTRY.append((keyword, re.compile(pattern), method))
        return method

    return register


@dataclasses.dataclass
class TrainingWorld:
    """The practitioner's computer, with the models that her training runs made.

    Attributes:
        world: Models and datasets with its fakes.
        detector: The detector whose boxes each model reads, registered with the first model.
        models: The model of each run, by the run's number.
        runs: Each run by its number.
        failure: The refusal that the last deletion raised.
    """

    world: ModelsWorld
    detector: ModelId | None = None
    models: dict[int, ModelId] = dataclasses.field(default_factory=dict)
    runs: dict[int, TrainingRunId] = dataclasses.field(default_factory=dict)
    failure: ModelInUse | None = None

    def given(self, step: Step) -> None:
        """Arrange the state that a Given step states."""
        self._run(Keyword.GIVEN, step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states."""
        self._run(Keyword.WHEN, step)

    def then(self, step: Step) -> bool:
        """Check what a Then step states; a failed check raises with its reason."""
        self._run(Keyword.THEN, step)
        return True

    def snapshot(self) -> bytes:
        """Digest the module's file, the records made and the fakes."""
        return self.world.snapshot()

    def _run(self, keyword: Keyword, step: Step) -> None:
        if step.text in _BACKGROUND:
            return
        for registered, pattern, method in _REGISTRY:
            found = pattern.fullmatch(step.text)
            if registered is keyword and found is not None:
                method(self, step)
                return
        message = f"UC-29 flow {step.flow} has no binding for the {keyword} step «{step.text}»"
        raise AssertionError(message)

    def _train(self, number: int, **columns: object) -> None:
        """Write a Finished run of the number, which made the model that goes with it."""
        run = TrainingRunId(uuid.uuid4())
        self.runs[number] = run
        self.world.write(
            "training_run",
            id=str(run),
            state="Finished",
            configured_at=to_column(self.world.clock.now()),
            **columns,
        )

    def _make_model(self, number: int) -> ModelId:
        """Register the model that a run made and link the run to it."""
        if self.detector is None:
            self.detector = self.world.detector()
        return self.world.classifier(self.detector, name=f"PACHA-Valle run {number}")

    def _use_kinds(self, number: int) -> list[ModelUseKind]:
        uses = self.world.service.list_model_uses(PRACTITIONER, self.models[number])
        return [use.use_kind for use in uses]

    def _try_to_delete(self, number: int) -> None:
        """Ask for the uses of the run's model, as the screen does, then delete it."""
        self.failure = None
        self.world.service.list_model_uses(PRACTITIONER, self.models[number])
        try:
            self.world.service.delete_model(PRACTITIONER, self.models[number])
        except ModelInUse as error:
            self.failure = error

    @_step(Keyword.GIVEN, r"run 19 learned with a learning rate of 0\.001 and lost to run 18")
    def run_19_lost_to_run_18(self, step: Step) -> None:
        """Make the models of runs 18 and 19, and run 19's row with its learning rate."""
        del step
        self.models[18] = self._make_model(18)
        self.models[19] = self._make_model(19)
        self._train(18, model=str(self.models[18]))
        self._train(19, model=str(self.models[19]), learning_rate=0.001)

    @_step(
        Keyword.GIVEN,
        r"no evaluation, inference run or acceptance used the model of run 19, and no training "
        r"run took it or takes it as its base",
    )
    def nothing_used_the_model_of_run_19(self, step: Step) -> None:
        """Read that no use keeps it; the run that made it is no use of it (UC-29 V2.1)."""
        del step
        assert not self._use_kinds(19)

    @_step(Keyword.GIVEN, r"evaluation 14 used the model of run 18")
    def evaluation_14_used_run_18(self, step: Step) -> None:
        """Write the evaluation that used the model of run 18."""
        del step
        self.world.write(
            "evaluation",
            id=str(uuid.uuid4()),
            model=str(self.models[18]),
            state="Finished",
            ran_at=to_column(self.world.clock.now()),
        )

    @_step(Keyword.WHEN, r"Bruno (?:deletes|tries to delete) the model of run (?P<number>\d+)")
    def deletes_the_model_of_a_run(self, step: Step) -> None:
        """Delete the model of a run, or try to."""
        self._try_to_delete(int(step.text.rsplit(" ", 1)[1]))

    @_step(Keyword.THEN, r"PACHA shows the model removed")
    def shows_the_model_removed(self, step: Step) -> None:
        """Read the removal of the model of run 19."""
        del step
        removal = self.world.service.get_model_removal(PRACTITIONER, self.models[19])
        assert removal.model_name == "PACHA-Valle run 19"

    @_step(Keyword.THEN, r"run 19 stays Finished, with its figures")
    def run_19_stays_finished(self, step: Step) -> None:
        """Read that the run's row keeps its state and its learning rate."""
        del step
        rows = self.world.rows(
            "SELECT state, learning_rate FROM training_run WHERE id = ?", str(self.runs[19])
        )
        assert rows == [("Finished", 0.001)]

    @_step(Keyword.THEN, r"PACHA keeps it and says that evaluation 14 used it")
    def keeps_it_for_evaluation_14(self, step: Step) -> None:
        """Read that the deletion was refused and the evaluation is the use."""
        del step
        assert self.failure is not None
        assert self._use_kinds(18) == [ModelUseKind.EVALUATION]
        assert self.world.column(self.models[18], "weights_retired") == 0

    @_step(Keyword.GIVEN, r"the model of run 19 is registered, and run 21 fine-tuned it")
    def run_21_fine_tuned_the_model(self, step: Step) -> None:
        """Register the model of run 19 again, and write run 21, which took it as its base."""
        del step
        self.models[19] = self._make_model(19)
        self._train(21, base_model=str(self.models[19]))

    @_step(Keyword.THEN, r"PACHA keeps it and names run 21")
    def keeps_it_for_run_21(self, step: Step) -> None:
        """Read that the deletion was refused and run 21 is the use."""
        del step
        assert self.failure is not None
        uses = self.world.service.list_model_uses(PRACTITIONER, self.models[19])
        assert [(use.use_kind, use.training_run) for use in uses] == [
            (ModelUseKind.BASE_OF_CONFIGURED_RUN, self.runs[21])
        ]


@contextmanager
def open_world(folder: Path) -> Iterator[TrainingWorld]:
    """Open the practitioner's computer in the folder; the cloud store accepts each act at once."""
    with ModelsWorld.open(folder, accepting=True) as world:
        yield TrainingWorld(world)
