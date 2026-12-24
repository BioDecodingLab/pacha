"""Steps on the line of this computer's inference runs, for the tests of its failures and restarts.

Each step works on a ``ModelsWorld``: it starts runs as a person does, answers as the worker does,
or reads what the module's file and the list of background work say of a run.
"""

import json
import uuid
from pathlib import Path

from pacha.desktop_shell.domain import BackgroundTask
from pacha.models.run_bodies import InferenceRunBody
from pacha.models.worker_messages import Detected, DetectedBox, Ended, JobOutcome, JobSheet
from pacha.shared_kernel.identifiers import InferenceRunId, ModelId
from pacha.shared_kernel.records import Record
from tests.support.classification import ImportedCard
from tests.support.inference import current_detector, request_over, run_column
from tests.support.models import PRACTITIONER, ModelsWorld


def start_over(world: ModelsWorld, card: ImportedCard) -> InferenceRunId:
    """Start a run over a card, as the practitioner does.

    Args:
        world: The world of the test.
        card: The card.

    Returns:
        The new run.
    """
    world.service.start_inference_run(PRACTITIONER, request_over(card))
    return InferenceRunBody.model_validate_json(run_lines(world)[-1]).id


def start_runs(world: ModelsWorld, *cards: list[int]) -> list[InferenceRunId]:
    """Start one run over each new card, so the first one works and the others wait.

    The look of PACHA's opening comes first, as in the core, so no later look takes these runs
    for runs of the last launch.

    Args:
        world: The world of the test, which has no current detector yet.
        *cards: The number of media of each sequence, for each card.

    Returns:
        The runs, in the order of their start.
    """
    current_detector(world)
    world.runs.start_owed()
    return [start_over(world, world.import_card(sizes)) for sizes in cards]


def cut_and_open(world: ModelsWorld) -> None:
    """Cut the power, then open PACHA: the first look, then the recovery of the list.

    Args:
        world: The world of the test.
    """
    world.restart()
    world.runs.start_owed()
    world.shell.service.recover_background_work(PRACTITIONER)


def press_retry(world: ModelsWorld, run: InferenceRunId) -> None:
    """Press «Reintentar» on the run's task in the list, which tells the line of nothing.

    Args:
        world: The world of the test.
        run: The run, whose task failed or was interrupted.
    """
    world.shell.service.retry_task(PRACTITIONER, task_of(world, run).task)


def run_records(world: ModelsWorld) -> list[Record]:
    """Give the InferenceRun records that this computer made, in order."""
    return [record for record in world.outbox.waiting.made if record.type == "InferenceRun"]


def run_lines(world: ModelsWorld) -> list[str]:
    """Give the body of each InferenceRun record, as JSON text."""
    return [json.dumps(record.body) for record in run_records(world)]


def state(world: ModelsWorld, run: InferenceRunId) -> object:
    """Give the run's state in the module's file."""
    return run_column(world, run, "state")


def reason(world: ModelsWorld, run: InferenceRunId) -> object:
    """Give the run's stop reason in the module's file."""
    return run_column(world, run, "stop_reason")


def task_of(world: ModelsWorld, run: InferenceRunId) -> BackgroundTask:
    """Give the task that lists the run, which the module's file names."""
    ((task,),) = world.rows("SELECT task FROM run_task WHERE run = ?", str(run))
    (listed,) = [found for found in world.tasks() if str(found.task) == task]
    return listed


def journal_of(world: ModelsWorld, run: InferenceRunId) -> Path:
    """Give the file that keeps the run's results for a retry, whether or not it exists."""
    return world.folder / "journals" / f"{run}.jsonl"


def detect(world: ModelsWorld, sheet: JobSheet, count: int, *boxes: DetectedBox) -> None:
    """Let the worker finish the first media of a sheet.

    Args:
        world: The world of the test.
        sheet: The sheet.
        count: How many media the worker finished.
        *boxes: What it found in each of them; nothing unless the test names a box.
    """
    for path in sheet.media_paths[:count]:
        world.runs.receive(Detected(subject=sheet.subject, medium=path, boxes=boxes))
    world.runs.deliver()


def end(world: ModelsWorld, sheet: JobSheet, outcome: JobOutcome = JobOutcome.FINISHED) -> None:
    """Let the worker end the job of a sheet.

    Args:
        world: The world of the test.
        sheet: The sheet.
        outcome: How the job ended; a failed job names lost memory as its reason.
    """
    why = "the memory ran out" if outcome is JobOutcome.FAILED else None
    world.runs.receive(Ended(subject=sheet.subject, outcome=outcome, reason=why))
    world.runs.deliver()


def current_model(world: ModelsWorld) -> ModelId:
    """Give the one current detector."""
    ((detector,),) = world.rows("SELECT current_model FROM job_setting")
    return ModelId(uuid.UUID(str(detector)))
