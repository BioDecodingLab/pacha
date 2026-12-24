"""What Annotation reads of each model through the view of Models and datasets (D-1057, D-1058).

The tests hold the fake view and seed the proposals in Annotation's file. The reaction to a
doubted model label runs through the bus, in
``tests/integration/annotation/test_model_label_doubts.py``.
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import EvidenceLevel
from pacha.shared_kernel.identifiers import InferenceRunId, ModelId, SequenceId, SurveyId
from pacha.shared_kernel.model_results import RunSettings
from tests.support.annotation import PartitionWorld
from tests.support.annotation_models import USUAL_RUN
from tests.support.answers import insert_proposal
from tests.support.level_queries import filters_of, scope_of
from tests.support.review_queries import ReviewQueue

_CURRENT = ModelId(uuid.UUID(int=1))
_SECOND = ModelId(uuid.UUID(int=2))  # The current model of another job.
_COMPARISON = ModelId(uuid.UUID(int=3))
_OTHER = ModelId(uuid.UUID(int=4))  # A model that holds no job.
_RECOMPUTE = replace(USUAL_RUN, usual_settings=False)
_UNFINISHED = replace(USUAL_RUN, finished=False)
_MADE_AT = dt.datetime(2030, 1, 7, 9, 0, tzinfo=dt.UTC)


@pytest.fixture(name="queue")
def _queue(tmp_path: Path) -> Iterator[ReviewQueue]:
    with PartitionWorld.open(tmp_path) as world:
        yield ReviewQueue.take(world)


@dataclass(frozen=True)
class _Seeded:
    """One proposal that a case seeds, later ones of the list being made later."""

    model: ModelId = _CURRENT
    value: int | None = 0
    probability: float | None = 0.9
    arrived: bool = True
    run: RunSettings | None = USUAL_RUN
    other_animal: bool = False


def _seed(queue: ReviewQueue, proposals: tuple[_Seeded, ...]) -> None:
    for minute, seeded in enumerate(proposals):
        row = uuid.UUID(int=99) if seeded.other_animal else queue.scene.field
        identifier = insert_proposal(
            queue.world,
            queue.scene.sequence,
            str(row),
            (queue.scene.values[seeded.value or 0], 0.9, seeded.model),
        )
        made_at = (_MADE_AT + dt.timedelta(minutes=minute)).isoformat()
        with queue.world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation SET classification_timestamp = ?, arrived_at = ? WHERE id = ?",
                (made_at, made_at if seeded.arrived else None, identifier),
            )
            connection.execute(
                "UPDATE proposal SET classification_probability = ? WHERE id = ?",
                (seeded.probability, identifier),
            )
            if seeded.value is None:
                connection.execute(
                    "DELETE FROM observation_values WHERE observation = ?", (identifier,)
                )
        ((run,),) = queue.world.rows("SELECT inference_run FROM proposal WHERE id = ?", identifier)
        queue.world.models.runs[InferenceRunId(uuid.UUID(str(run)))] = seeded.run


def _counted_by_models_alone(queue: ReviewQueue, *, in_scope: bool = True) -> int:
    threshold = {queue.scene.values[0]: 0.55, queue.scene.values[1]: 0.55}
    only_first = {queue.scene.values[0]: 0.55}
    queue.world.models.automated = {_CURRENT: only_first, _SECOND: threshold}
    queue.world.models.compared = {_COMPARISON: threshold}
    survey = SurveyId(uuid.uuid4())
    sequence = queue.scene.sequence if in_scope else SequenceId(uuid.uuid4())
    queue.world.reads.agreed[scope_of(survey)] = frozenset({sequence})

    counts = queue.world.service.list_sequence_counts_by_level(
        queue.scene.expert, filters_of(survey)
    )

    return {each.level: each.sequences for each in counts}[EvidenceLevel.MODELS_ONLY]


@pytest.mark.parametrize(
    ("proposals", "counted"),
    [
        pytest.param((_Seeded(probability=0.55),), 1, id="at the threshold"),
        pytest.param((_Seeded(probability=0.549),), 0, id="under the threshold"),
        pytest.param((_Seeded(probability=None),), 0, id="no probability"),
        pytest.param((_Seeded(value=1),), 0, id="a category that is not automated"),
        pytest.param((_Seeded(model=_OTHER),), 0, id="a model that holds no job"),
        pytest.param((_Seeded(), _Seeded(probability=0.1)), 0, id="a later run is unsure"),
        pytest.param((_Seeded(model=_SECOND), _Seeded(model=_SECOND, value=1)), 1, id="latest"),
        pytest.param((_Seeded(arrived=False),), 0, id="not arrived"),
        pytest.param((_Seeded(run=_RECOMPUTE),), 0, id="a recompute"),
        pytest.param((_Seeded(run=_UNFINISHED),), 0, id="a run that did not finish"),
        pytest.param((_Seeded(run=None),), 0, id="a run that Models does not hold"),
        pytest.param((_Seeded(), _Seeded(value=None)), 0, id="a later run names nothing"),
        pytest.param(
            (_Seeded(), _Seeded(model=_COMPARISON, value=1, other_animal=True)),
            1,
            id="the comparison names another animal",
        ),
        pytest.param((_Seeded(model=_COMPARISON),), 0, id="the comparison model alone"),
        pytest.param((_Seeded(), _Seeded(model=_COMPARISON)), 1, id="the comparison agrees"),
        pytest.param(
            (_Seeded(), _Seeded(model=_COMPARISON, value=1)), 0, id="the comparison disagrees"
        ),
        pytest.param((_Seeded(), _Seeded(model=_SECOND)), 1, id="two labels, one sequence"),
    ],
)
def test_the_level_of_models_alone_counts_what_the_level_would_analyse(
    queue: ReviewQueue, proposals: tuple[_Seeded, ...], counted: int
) -> None:
    _seed(queue, proposals)

    assert _counted_by_models_alone(queue) == counted


def test_a_sequence_outside_the_scope_of_the_analysis_is_not_counted(queue: ReviewQueue) -> None:
    _seed(queue, (_Seeded(),))

    assert _counted_by_models_alone(queue, in_scope=False) == 0


def test_a_blank_that_a_model_proposed_is_not_counted(queue: ReviewQueue) -> None:
    _seed(queue, (_Seeded(),))
    with queue.world.own.transaction() as connection:
        connection.execute(
            "UPDATE field_value SET camtrap_term = 'blank' WHERE id = ?",
            (str(queue.scene.values[0]),),
        )

    assert _counted_by_models_alone(queue) == 0


@pytest.mark.parametrize(("made_with", "shown"), [(None, 0.2), (0.3, 0.3)])
def test_a_proposal_keeps_the_threshold_of_its_run_after_the_setting_changes(
    queue: ReviewQueue, made_with: float | None, shown: float
) -> None:
    _seed(queue, (_Seeded(run=replace(USUAL_RUN, detection_threshold=made_with)),))
    queue.world.models.detector_threshold = 0.15
    queue.world.models.untested = {_CURRENT}
    queue.answer()

    field = queue.world.service.get_answered_field(queue.scene.expert, queue.scene.field)

    assert [(each.detection_threshold, each.untested) for each in field.proposals] == [
        (shown, True)
    ]


@pytest.mark.parametrize(("her_own", "shown"), [(True, [_CURRENT]), (False, [])])
def test_a_recompute_shows_its_proposals_to_the_person_who_asked_alone(
    queue: ReviewQueue, *, her_own: bool, shown: list[ModelId]
) -> None:
    asker = queue.scene.expert if her_own else queue.flagger
    _seed(queue, (_Seeded(run=replace(_RECOMPUTE, started_by=asker)),))
    queue.answer()

    field = queue.world.service.get_answered_field(queue.scene.expert, queue.scene.field)

    assert [each.model for each in field.proposals] == shown


def test_the_answered_field_keeps_a_proposal_of_a_run_that_models_does_not_hold(
    queue: ReviewQueue,
) -> None:
    _seed(queue, (_Seeded(run=None),))
    queue.answer()

    field = queue.world.service.get_answered_field(queue.scene.expert, queue.scene.field)

    assert [each.model for each in field.proposals] == [_CURRENT]
