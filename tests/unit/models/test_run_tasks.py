"""Unit tests of the task that lists each run this computer starts, which the module keeps.

The shell makes each task's identifier at its start, and no record carries it (D-1059). Models
and datasets therefore keeps which task lists each run it starts here, and InferenceRunView gives
that task in the result of an import, where a coordinator follows and cancels the run (UC-14
main.4, UC-50). Every card, model and person is invented.
"""

from pathlib import Path

from pacha.shared_kernel.dtos import ClassificationTask, ModelInUse
from pacha.shared_kernel.enumerations import TaskKind
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.views import InferenceRunView, OwnerFile
from tests.support.classification import DETECTOR, OBSERVATION_TYPE, add_current_detector
from tests.support.classification import ModelsWorld as LineWorld
from tests.support.inference import current_detector, interrupt, only_run, request_over
from tests.support.models import PRACTITIONER, ModelsWorld


def test_the_run_after_an_import_names_the_task_that_lists_it(tmp_path: Path) -> None:
    with LineWorld.open(tmp_path) as world:
        add_current_detector(world.own, untested=True)
        imported = world.import_here([2, 1])
        world.classifications.start_owed()
        view = InferenceRunView(OwnerFile.of(tmp_path / "models", Module.MODELS))

        found = view.classification_of(imported.card)

        (task,) = world.tasks()
        assert task.kind is TaskKind.INFERENCE
        # The test detector is «Detector de prueba», version 1, still marked «sin probar».
        assert found == ClassificationTask(
            task=task.task,
            models=(
                ModelInUse(
                    model=DETECTOR, name="Detector de prueba 1", job=OBSERVATION_TYPE, untested=True
                ),
            ),
            sequence_count=2,
        )


def test_a_retried_run_keeps_the_new_task_that_lists_it(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        current_detector(world)
        world.service.start_inference_run(PRACTITIONER, request_over(world.import_card([1, 1])))
        run = only_run(world)
        (first,) = world.tasks()
        kept = world.rows("SELECT task FROM run_task WHERE run = ?", str(run))
        interrupt(world, run)
        world.restart()

        world.service.retry_inference_run(PRACTITIONER, run)

        (retried,) = [task.task for task in world.tasks() if task.task != first.task]
        assert kept == [(str(first.task),)]
        assert world.rows("SELECT task FROM run_task WHERE run = ?", str(run)) == [(str(retried),)]
