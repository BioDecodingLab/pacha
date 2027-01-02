"""Which models a run holds, and what the run records of them (UC-33).

A run has the current detector, the current species model, the model of each other field that a
coordinator turned on, the comparison model, and a model that a person names in the place of a
current one (UC-33 main.2, D-306, D-852, D-980). A person's start and the run after a card's
import read the same models here. The sheet's classifiers and the run's proposals come from here
too, since both ask Annotation about the detector's values.
"""

import dataclasses
import datetime as dt
from collections.abc import Callable, Sequence
from pathlib import Path

from pacha.models.line_runs import (
    Launch,
    LineClassifier,
    LineDetector,
    LineRun,
    animal_categories,
    box_classifiers,
    flagged,
    marks_of,
    proposals_of,
    unheld,
)
from pacha.models.ports import RunnableModel
from pacha.models.run_bodies import ModelUseBody, ProposalBody, ProposedMarkBody
from pacha.models.run_fields import RunFields
from pacha.models.runs import NamedModel, OrderedModel, choices_that_run, models_of_run
from pacha.models.store import ModelStore
from pacha.models.worker_messages import BoxClassifier
from pacha.shared_kernel.identifiers import ModelId, SequenceId


def model_use(use: OrderedModel, *, names_boxes: bool) -> ModelUseBody:
    """Give what a run's record keeps of one of its models (A18).

    Args:
        use: The model of the run.
        names_boxes: Whether the run sends the model, a classifier, to the worker.

    Returns:
        The use of the model.
    """
    return ModelUseBody(
        model=use.model,
        role=use.role,
        untested_when_run=use.untested,
        detection_threshold=use.detection_threshold,
        names_boxes=names_boxes,
    )


def with_read_again(launch: Launch, store: ModelStore) -> Launch:
    """Give each model that the worker runs the sequences that it reads only for another model.

    The run's first record keeps them, because the run records no proposal of them. A retry after
    a power cut therefore leaves out the same ones (D-835, UC-33 E10). A recompute lists none,
    since its annotator asked to look again and it records every proposal.

    Args:
        launch: What the new run needs.
        store: The module's own file, which holds the usual result of each model.

    Returns:
        The launch, whose uses each hold their sequences to read again.
    """
    if launch.recompute:
        return launch
    detector = launch.detector.model
    sent = {medium.sequence for medium in launch.media}

    def held(model: ModelId) -> tuple[SequenceId, ...]:
        return tuple(sorted(store.usual_results_among(model, detector, sent), key=str))

    uses = tuple(
        use.model_copy(update={"read_again": held(use.model)})
        if use.model == detector or use.names_boxes
        else use
        for use in launch.uses
    )
    return dataclasses.replace(launch, uses=uses)


def planned_models(
    store: ModelStore, fields: RunFields, named: ModelId | None
) -> tuple[OrderedModel, ...]:
    """Give the models of a run, each with what the run's ModelUse keeps of it (UC-33 main.2).

    Args:
        store: The module's own file, which holds each job's choice of model.
        fields: The fields whose models run.
        named: The model that the person named in place of its job's current model, which is
            Accepted or Superseded with its weights kept (UC-33 V1), or None.

    Returns:
        The models in the order of their jobs, with no sequence yet.
    """
    chosen = None if named is None else NamedModel(named, store.facts(named).jobs)
    choices = store.job_choices()
    detectors = {
        choice.current
        for choice in choices
        if choice.current is not None and store.facts(choice.current).detector
    }
    running = choices_that_run(choices, fields.model_fields(), detectors)
    ordered: list[OrderedModel] = []
    for use in models_of_run(running, chosen):
        facts = store.facts(use.model)
        ordered.append(
            OrderedModel(
                model=use.model,
                role=use.role,
                untested=facts.untested,
                detection_threshold=facts.detection_threshold if facts.detector else None,
                detector=facts.detector,
            )
        )
    return tuple(ordered)


def sheet_classifiers(
    fields: RunFields,
    detector: LineDetector,
    categories: Sequence[str],
    classifiers: Sequence[LineClassifier],
    load: Callable[[ModelId], RunnableModel],
) -> list[tuple[Path, BoxClassifier]]:
    """Give the classifiers of a job sheet, which read the boxes of the detector's animals.

    Args:
        fields: The values that stand for an animal.
        detector: The detector that the worker runs, whose mapping names its categories.
        categories: The detector's own categories, in the order of its output.
        classifiers: The classifiers of the run.
        load: Gives a model's files on this computer, or raises when they are not whole.

    Returns:
        Each classifier's weights and settings, in the order given.
    """
    if not classifiers:
        return []
    loaded = [(classifier, load(classifier.model)) for classifier in classifiers]
    animals = fields.animal_among(set(detector.mapping.values()))
    return box_classifiers(loaded, animal_categories(categories, detector.mapping, animals))


def recorded_results(
    fields: RunFields, run: LineRun, now: dt.datetime
) -> tuple[list[ProposalBody], list[ProposedMarkBody]]:
    """Give the proposals that a finished run records, and the marks not public that they set.

    A proposal that names a sensitive species carries its mark (D-949). No proposal is recorded of
    a sequence that its model read again for another model (D-835), so none sets a mark either.

    Args:
        fields: What the detector's values stand for, and the values that name a sensitive species.
        run: The run, with what the worker found.
        now: The time the run ends.

    Returns:
        The proposals, then one mark for each medium that shows a person or a vehicle (D-966).
    """
    kinds = fields.kinds_among(set(run.detector.mapping.values()))
    bodies = unheld(proposals_of(run, now, kinds), run.body.model_uses)
    values = {body.value for body in bodies if body.value is not None}
    sensitive = fields.sensitive_among(values) if values else set()
    return flagged(bodies, sensitive), marks_of(bodies, run.threshold)
