"""Tests of the pure rules of the inference runs that a person starts (UC-33, UC-02 V16)."""

import random
import uuid
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.models.runs import (
    JobChoice,
    NamedModel,
    OrderedModel,
    RunOrder,
    lowest_score_for,
    media_to_resume,
    models_of_run,
    run_detector,
    sequences_to_classify,
)
from pacha.shared_kernel.enumerations import ModelUseRole
from pacha.shared_kernel.identifiers import (
    BatchId,
    CardId,
    ModelId,
    ObservationFieldId,
    PersonId,
    SequenceId,
)

_PERSON = PersonId(uuid.UUID(int=1))
_JOBS = [ObservationFieldId(uuid.UUID(int=100 + n)) for n in range(3)]
_MODELS = [ModelId(uuid.UUID(int=200 + n)) for n in range(8)]
_SEQUENCES = [SequenceId(uuid.UUID(int=300 + n)) for n in range(10)]

_models = st.sampled_from(_MODELS)
_choices = st.lists(
    st.builds(
        JobChoice,
        job=st.sampled_from(_JOBS),
        current=st.none() | _models,
        comparison=st.none() | _models,
    ),
    unique_by=lambda choice: choice.job,
    max_size=3,
)
_named = st.none() | st.builds(
    NamedModel,
    model=_models,
    jobs=st.frozensets(st.sampled_from(_JOBS), min_size=1, max_size=2),
)


def _detector(
    model: ModelId = _MODELS[0],
    role: ModelUseRole = ModelUseRole.CURRENT,
    sequences: tuple[SequenceId, ...] = (_SEQUENCES[0],),
) -> OrderedModel:
    return OrderedModel(
        model,
        role,
        untested=False,
        detection_threshold=0.2,
        detector=True,
        sequences=sequences,
    )


def _species(model: ModelId = _MODELS[1], sequences: tuple[SequenceId, ...] = ()) -> OrderedModel:
    return OrderedModel(
        model,
        ModelUseRole.NAMED,
        untested=False,
        detection_threshold=None,
        detector=False,
        sequences=sequences,
    )


def test_a_named_model_takes_the_place_of_the_current_model_of_its_job() -> None:
    detector, species, other, comparison = _MODELS[:4]
    choices = [
        JobChoice(_JOBS[0], detector, None),
        JobChoice(_JOBS[1], species, comparison),
    ]

    uses = models_of_run(choices, NamedModel(other, frozenset({_JOBS[1]})))

    assert [(use.model, use.role) for use in uses] == [
        (detector, ModelUseRole.CURRENT),
        (other, ModelUseRole.NAMED),
        (comparison, ModelUseRole.COMPARISON),
    ]


def test_a_named_model_serves_a_job_that_has_no_choice_yet() -> None:
    uses = models_of_run(
        [JobChoice(_JOBS[0], _MODELS[0], None)], NamedModel(_MODELS[1], frozenset({_JOBS[2]}))
    )

    assert [(use.model, use.role) for use in uses] == [
        (_MODELS[0], ModelUseRole.CURRENT),
        (_MODELS[1], ModelUseRole.NAMED),
    ]


def test_a_job_without_a_current_model_adds_only_its_comparison_model() -> None:
    uses = models_of_run([JobChoice(_JOBS[0], None, _MODELS[3])], None)

    assert [(use.model, use.role) for use in uses] == [(_MODELS[3], ModelUseRole.COMPARISON)]


def test_a_model_that_two_jobs_share_runs_once_in_its_first_role() -> None:
    choices = [JobChoice(_JOBS[0], _MODELS[0], None), JobChoice(_JOBS[1], None, _MODELS[0])]

    uses = models_of_run(choices, None)

    assert [(use.model, use.role) for use in uses] == [(_MODELS[0], ModelUseRole.CURRENT)]


@given(_choices, _named)
def test_each_model_of_a_run_appears_once(
    choices: list[JobChoice], named: NamedModel | None
) -> None:
    uses = models_of_run(choices, named)

    models = [use.model for use in uses]
    assert len(models) == len(set(models))


@given(_choices, _named)
def test_the_named_model_is_in_the_run_and_no_other_model_is_named(
    choices: list[JobChoice], named: NamedModel | None
) -> None:
    uses = models_of_run(choices, named)

    named_models = {use.model for use in uses if use.role is ModelUseRole.NAMED}
    assert named_models <= (set() if named is None else {named.model})
    assert named is None or named.model in {use.model for use in uses}


@given(_choices, _named, st.randoms())
def test_the_order_of_the_choices_does_not_change_the_run(
    choices: list[JobChoice], named: NamedModel | None, shuffler: random.Random
) -> None:
    shuffled = list(choices)
    shuffler.shuffle(shuffled)

    assert models_of_run(shuffled, named) == models_of_run(choices, named)


def test_a_model_keeps_the_sequences_that_lack_its_usual_result() -> None:
    first, second, third = _SEQUENCES[:3]

    kept = sequences_to_classify([first, second, third], frozenset({first, second}))

    assert kept == (third,)


def test_a_model_without_results_lacks_every_sequence() -> None:
    assert sequences_to_classify(_SEQUENCES[:3], frozenset()) == tuple(_SEQUENCES[:3])


def test_a_model_that_covers_every_sequence_needs_no_run() -> None:
    assert not sequences_to_classify(_SEQUENCES[:3], frozenset(_SEQUENCES[:3]))


def test_a_sequence_that_one_model_covers_stays_on_the_list_of_another() -> None:
    first, second = _SEQUENCES[:2]

    detector = sequences_to_classify([first, second], frozenset({first, second}))
    species = sequences_to_classify([first, second], frozenset({first}))

    assert (detector, species) == ((), (second,))


_covers = st.frozensets(st.sampled_from(_SEQUENCES))
_candidates = st.lists(st.sampled_from(_SEQUENCES), max_size=12)


@given(_candidates, _covers)
def test_the_sequences_to_classify_are_candidates_in_order_without_repeat(
    candidates: list[SequenceId], usual: frozenset[SequenceId]
) -> None:
    kept = sequences_to_classify(candidates, usual)

    assert len(kept) == len(set(kept))
    assert list(kept) == [s for s in dict.fromkeys(candidates) if s in kept]
    assert set(kept) <= set(candidates)


@given(_candidates, _covers)
def test_a_sequence_is_kept_exactly_when_the_model_lacks_it(
    candidates: list[SequenceId], usual: frozenset[SequenceId]
) -> None:
    kept = set(sequences_to_classify(candidates, usual))

    for sequence in candidates:
        assert (sequence in kept) is (sequence not in usual)


@given(_candidates, _covers, _covers)
def test_more_usual_results_never_add_a_sequence(
    candidates: list[SequenceId], usual: frozenset[SequenceId], more: frozenset[SequenceId]
) -> None:
    assert set(sequences_to_classify(candidates, usual | more)) <= set(
        sequences_to_classify(candidates, usual)
    )


@pytest.mark.parametrize(
    ("default", "threshold", "expected"),
    [
        (0.05, None, 0.05),
        (0.05, 0.2, 0.05),
        (0.05, 0.05, 0.05),
        (0.05, 0.049, 0.049),
        (0.05, 0.0, 0.0),
    ],
)
def test_the_lowest_score_follows_a_threshold_that_falls_below_the_default(
    default: float, threshold: float | None, expected: float
) -> None:
    assert lowest_score_for(default, threshold) == expected


@given(st.floats(0.0, 1.0), st.none() | st.floats(0.0, 1.0))
def test_the_lowest_score_never_rises_above_the_default_or_the_threshold(
    default: float, threshold: float | None
) -> None:
    lowest = lowest_score_for(default, threshold)

    assert lowest <= default
    assert threshold is None or lowest <= threshold


_MEDIA = [Path(f"IMG_{n:04d}.JPG") for n in range(5)]


def test_a_retry_scores_the_media_that_the_journal_lacks() -> None:
    assert media_to_resume(_MEDIA, {_MEDIA[0], _MEDIA[1]}) == _MEDIA[2:]


def test_a_retry_scores_a_medium_that_joined_between_two_finished_ones() -> None:
    added = Path("IMG_0000a.JPG")
    today = [_MEDIA[0], added, _MEDIA[1]]

    assert media_to_resume(today, {_MEDIA[0], _MEDIA[1]}) == [added]


def test_a_retry_without_a_journal_scores_every_medium() -> None:
    assert media_to_resume(_MEDIA, set()) == _MEDIA


def test_a_retry_whose_journal_holds_every_medium_scores_none() -> None:
    assert media_to_resume(_MEDIA, set(_MEDIA)) == []


@given(st.lists(st.integers(0, 30), unique=True), st.frozensets(st.integers(0, 30)))
def test_the_retry_keeps_the_order_of_the_media_and_drops_only_the_finished(
    numbers: list[int], finished: frozenset[int]
) -> None:
    media = [Path(f"{n}.jpg") for n in numbers]

    left = media_to_resume(media, {Path(f"{n}.jpg") for n in finished})

    assert left == [Path(f"{n}.jpg") for n in numbers if n not in finished]


def test_the_detector_that_runs_is_the_current_one_and_not_the_comparison_one() -> None:
    first, second = _MODELS[:2]

    assert (
        run_detector([(first, ModelUseRole.COMPARISON), (second, ModelUseRole.CURRENT)]) == second
    )


def test_a_current_and_a_named_detector_give_the_lowest_identifier() -> None:
    first, second = _MODELS[:2]

    assert run_detector([(second, ModelUseRole.NAMED), (first, ModelUseRole.CURRENT)]) == first


def test_a_run_with_only_a_comparison_detector_runs_none() -> None:
    assert run_detector([(_MODELS[0], ModelUseRole.COMPARISON)]) is None


@given(
    st.lists(
        st.tuples(_models, st.sampled_from(list(ModelUseRole))),
        unique_by=lambda use: use[0],
        max_size=5,
    ),
    st.randoms(),
)
def test_the_detector_that_runs_does_not_depend_on_the_order_of_the_uses(
    uses: list[tuple[ModelId, ModelUseRole]], shuffler: random.Random
) -> None:
    shuffled = list(uses)
    shuffler.shuffle(shuffled)

    assert run_detector(shuffled) == run_detector(uses)


def _order(**changes: object) -> RunOrder:
    fields: dict[str, object] = {"author": _PERSON, "started_by": _PERSON, "models": (_detector(),)}
    return RunOrder(**{**fields, **changes})  # type: ignore[arg-type]  # Each test names its field.


def test_an_order_names_its_detector() -> None:
    assert _order(models=(_species(), _detector(_MODELS[2]))).detector.model == _MODELS[2]


def test_an_order_runs_the_current_detector_and_not_the_comparison_one() -> None:
    comparison = _detector(_MODELS[0], ModelUseRole.COMPARISON)

    assert _order(models=(comparison, _detector(_MODELS[2]))).detector.model == _MODELS[2]


def test_an_order_whose_detector_has_no_sequence_may_hold_a_species_sequence() -> None:
    order = _order(models=(_detector(sequences=()), _species(sequences=(_SEQUENCES[1],))))

    assert order.detector.sequences == ()


def test_an_order_without_sequences_is_refused() -> None:
    with pytest.raises(ValueError, match="at least one sequence"):
        _order(models=(_detector(sequences=()), _species()))


def test_an_order_without_a_detector_is_refused() -> None:
    with pytest.raises(ValueError, match="needs a current or named detector"):
        _order(models=(_species(sequences=(_SEQUENCES[0],)),))


def test_an_order_with_only_a_comparison_detector_is_refused() -> None:
    with pytest.raises(ValueError, match="needs a current or named detector"):
        _order(models=(_detector(role=ModelUseRole.COMPARISON),))


def test_an_order_for_a_batch_names_no_cards() -> None:
    batch = BatchId(uuid.UUID(int=7))

    assert _order(batch=batch).batch == batch
    with pytest.raises(ValueError, match="names no cards"):
        _order(batch=batch, cards=frozenset({CardId(uuid.UUID(int=8))}))
