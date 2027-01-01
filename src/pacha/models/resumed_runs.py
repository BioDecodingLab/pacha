"""A stored run as the line holds it again, built from its latest record and its journal (QA-4).

A retry of an Interrupted run continues with the media that the journal lacks, so the sheet lists
only those, and the run takes the boxes of the finished media back from the journal (UC-33 E10,
D-577).
"""

from collections.abc import Callable
from dataclasses import dataclass

from pacha.models.line_runs import LineDetector, LineRun, line_classifiers, sheet_of
from pacha.models.ports import RunnableModel
from pacha.models.run_bodies import InferenceRunBody
from pacha.models.run_fields import RunFields
from pacha.models.run_journal import RunJournals
from pacha.models.run_models import sheet_classifiers
from pacha.models.run_tasks import RunTasks
from pacha.models.runs import media_to_resume, run_detector
from pacha.models.store import ModelStore
from pacha.models.waiting_sequences import LineMedia
from pacha.models.worker_messages import JobKind
from pacha.shared_kernel.identifiers import InferenceRunId, ModelId, PersonId, RecordId


@dataclass(frozen=True, slots=True, kw_only=True)
class ResumeSources:
    """What the rebuild of a run reads and uses.

    Attributes:
        store: The models of the module's file.
        fields: The fields whose models run and the values that Annotation knows (D-1038).
        runnable: What the worker needs to run a model; it raises UnknownIdentifierError when
            the model's files are missing or damaged on this computer.
        media: The media of the sequences that a run was sent.
        journals: The journals of the runs.
        tasks: The list of background work, which gives the run's task back.
    """

    store: ModelStore
    fields: RunFields
    runnable: Callable[[ModelId], RunnableModel]
    media: LineMedia
    journals: RunJournals
    tasks: RunTasks


def resumed_run(
    latest: RecordId, stored: InferenceRunBody, author: PersonId, sources: ResumeSources
) -> LineRun:
    """Give a run of the module's file as the line holds it, with what its journal kept.

    Args:
        latest: The run's latest record.
        stored: The body of that record.
        author: The person who signs the run's next records.
        sources: What the rebuild reads and uses.

    Returns:
        The run, whose sheet lists only the media that the journal lacks.

    Raises:
        UnknownIdentifierError: When a model was removed since, or its files are missing or
            damaged on this computer.
    """
    run = stored.id
    detector = _detector_of(run, stored, sources.store)
    model = sources.runnable(detector.model)
    classifiers = line_classifiers(
        sources.store.facts(use.model) for use in stored.model_uses if use.names_boxes
    )
    boxes = sheet_classifiers(
        sources.fields, detector, model.categories, classifiers, sources.runnable
    )
    media = {medium.path: medium for medium in sources.media.of(stored.sent_sequences)}
    kept = sources.journals.finished_media(run, media)
    rebuilt = LineRun(
        latest=latest,
        body=stored,
        detector=detector,
        categories=model.categories,
        author=author,
        sheet=sheet_of(
            JobKind.RESUME, stored, detector, model, media_to_resume(list(media), kept), boxes
        ),
        media=media,
        task=sources.tasks.task_to_resume(run),
        classifiers=classifiers,
    )
    for result in kept.values():
        rebuilt.take_in(result)
    return rebuilt


def _detector_of(run: InferenceRunId, stored: InferenceRunBody, store: ModelStore) -> LineDetector:
    """Give the detector that a stored run ran, picked as the run picked it at its start."""
    facts = {use.model: store.facts(use.model) for use in stored.model_uses}
    chosen = run_detector(
        (use.model, use.role) for use in stored.model_uses if facts[use.model].detector
    )
    if chosen is None:
        problem = f"run {run} used no current or named detector, whose boxes a run reads"
        raise ValueError(problem)
    return LineDetector.of(facts[chosen])
