"""The rules that shape what the screens read of the inference runs, on invented runs."""

import dataclasses
import datetime as dt
import uuid

import pytest

from pacha.models.report_rules import (
    ResultKey,
    RunFilter,
    StoredRun,
    StoredUse,
    counting_results,
    failure_reason,
    parts_needed,
    run_name,
    sequences_not_used,
)
from pacha.shared_kernel.dtos import Period, RunCoverage
from pacha.shared_kernel.enumerations import InferenceRunState, ModelUseRole, StopReason
from pacha.shared_kernel.identifiers import (
    BatchId,
    CardId,
    DeploymentId,
    InferenceRunId,
    ModelId,
    ObservationFieldId,
    SequenceId,
    SurveyId,
)

_CARD = CardId(uuid.UUID(int=1))
_DEPLOYMENT = DeploymentId(uuid.UUID(int=2))
_SURVEY = SurveyId(uuid.UUID(int=3))
_BATCH = BatchId(uuid.UUID(int=4))
_DETECTOR = ModelId(uuid.UUID(int=5))
_OTHER_MODEL = ModelId(uuid.UUID(int=6))
_FIRST = SequenceId(uuid.UUID(int=11))
_SECOND = SequenceId(uuid.UUID(int=12))
_MORNING = dt.datetime(2026, 10, 20, 9, 0, tzinfo=dt.UTC)


def _use(model: ModelId = _DETECTOR, *, detector: bool = True) -> StoredUse:
    return StoredUse(
        model=model,
        name="An invented model",
        version="1",
        job=ObservationFieldId(uuid.UUID(int=21)),
        detector=detector,
        role=ModelUseRole.CURRENT,
        untested_when_run=False,
        detection_threshold=0.2 if detector else None,
    )


def _key(sequence: SequenceId, model: ModelId = _DETECTOR) -> ResultKey:
    """Name a result over the boxes of the usual detector."""
    return ResultKey(model, _DETECTOR, sequence)


def _run(number: int = 1, **changes: object) -> StoredRun:
    """A finished run over a card, recorded and arrived a minute after the run numbered before."""
    run = StoredRun(
        id=InferenceRunId(uuid.UUID(int=100 + number)),
        state=InferenceRunState.FINISHED,
        started_at=_MORNING,
        ended_at=_MORNING,
        stop_reason=None,
        usual=True,
        brighter_copy=False,
        media_not_read=0,
        batch=None,
        deployments=frozenset(),
        survey=None,
        cards=frozenset({_CARD}),
        sent=frozenset({_FIRST, _SECOND}),
        covered=frozenset({_FIRST}),
        started_by=None,
        recorded_at=_MORNING + dt.timedelta(minutes=number),
        record=str(number),
        arrived_at=_MORNING + dt.timedelta(minutes=number),
        uses=(_use(),),
    )
    return dataclasses.replace(run, **changes)  # type: ignore[arg-type]  # Each test names fields.


def _coverage(**chosen: object) -> RunCoverage:
    fields: dict[str, object] = {
        "card": None,
        "deployments": frozenset(),
        "survey": None,
        "batches": frozenset(),
        **chosen,
    }
    return RunCoverage.model_validate(fields)


@pytest.mark.parametrize(
    "coverage",
    [
        _coverage(card=_CARD),
        _coverage(deployments=frozenset({_DEPLOYMENT})),
        _coverage(survey=_SURVEY),
        _coverage(batches=frozenset({_BATCH})),
    ],
    ids=["card", "deployment", "survey", "batch"],
)
def test_a_run_passes_the_coverage_that_it_names(coverage: RunCoverage) -> None:
    run = _run(deployments=frozenset({_DEPLOYMENT}), survey=_SURVEY, batch=_BATCH)

    assert RunFilter(coverage).matches(run)


@pytest.mark.parametrize(
    ("state", "sequence", "passes"),
    [
        (InferenceRunState.FINISHED, _FIRST, True),
        (InferenceRunState.FINISHED, _SECOND, False),
        (InferenceRunState.RUNNING, _SECOND, True),
    ],
    ids=["read by a finished run", "sent but unread", "sent to a run that works"],
)
def test_a_run_reaches_the_sequences_that_it_read_or_else_was_sent(
    state: InferenceRunState, sequence: SequenceId, *, passes: bool
) -> None:
    survey_filter = RunFilter(_coverage(survey=_SURVEY), sequences=frozenset({sequence}))

    assert survey_filter.matches(_run(state=state)) is passes


@pytest.mark.parametrize(
    ("start", "end", "passes"),
    [(20, 20, True), (19, 20, True), (21, 22, False), (18, 19, False)],
)
def test_a_period_holds_the_runs_made_from_its_first_day_to_its_last(
    start: int, end: int, *, passes: bool
) -> None:
    period = Period(start=dt.date(2026, 10, start), end=dt.date(2026, 10, end))

    assert RunFilter(period=period).matches(_run()) is passes


def test_a_queued_run_counts_as_made_on_the_day_of_its_record() -> None:
    queued = _run(state=InferenceRunState.QUEUED, started_at=None)

    assert queued.made_on == dt.date(2026, 10, 20)


@pytest.mark.parametrize(
    ("model", "passes"),
    [(_OTHER_MODEL, True), (ModelId(uuid.UUID(int=7)), False)],
    ids=["its second model", "a model it did not use"],
)
def test_a_model_filter_keeps_only_the_runs_that_used_the_model(
    model: ModelId, *, passes: bool
) -> None:
    run = _run(uses=(_use(), _use(_OTHER_MODEL, detector=False)))

    assert RunFilter(model=model).matches(run) is passes


@pytest.mark.parametrize(
    "changes",
    [{"usual": False}, {"cards": frozenset()}],
    ids=["a recompute", "one sequence that an annotator opened"],
)
def test_the_work_on_one_persons_sequence_is_not_listed(changes: dict[str, object]) -> None:
    assert not _run(1, **changes).listed


def test_the_earliest_usual_result_of_a_sequence_counts() -> None:
    later = _run(2, covered=frozenset({_FIRST, _SECOND}))
    earlier = _run(1)

    counting = counting_results([later, earlier])

    assert counting == {_key(_FIRST): earlier, _key(_SECOND): later}
    assert (sequences_not_used(later, counting), sequences_not_used(earlier, counting)) == (1, 0)


@pytest.mark.parametrize("arrived_at", [_MORNING, None], ids=["one stamp", "both waiting"])
def test_the_identifier_orders_two_runs_of_one_time(arrived_at: dt.datetime | None) -> None:
    first, second = (_run(number, recorded_at=_MORNING, arrived_at=arrived_at) for number in (1, 2))

    for runs in ((first, second), (second, first)):
        assert counting_results(runs)[_key(_FIRST)] == first
        assert sorted(runs, key=lambda run: run.order) == [first, second]


def test_a_result_that_waits_comes_after_every_result_that_arrived() -> None:
    waiting = _run(1, arrived_at=None)
    arrived = _run(2)

    assert counting_results([waiting, arrived])[_key(_FIRST)] == arrived


def test_the_result_of_another_detector_counts_no_sequence_apart() -> None:
    old = _run(1, uses=(_use(_OTHER_MODEL),))
    new = _run(2)

    assert sequences_not_used(new, counting_results([old, new])) == 0


@pytest.mark.parametrize(
    "changes",
    [
        {"usual": False},
        {"state": InferenceRunState.FAILED},
        {"uses": (_use(detector=False),)},
    ],
    ids=["a recompute", "a failed run", "a species model alone"],
)
def test_only_a_finished_run_of_a_detector_with_the_usual_settings_holds_a_result(
    changes: dict[str, object],
) -> None:
    assert not counting_results([_run(1, **changes)])


def test_a_sequence_that_a_species_model_alone_needed_counts_as_used() -> None:
    species = dataclasses.replace(_use(_OTHER_MODEL, detector=False), names_boxes=True)
    old = _run(1)
    new = _run(2, uses=(_use(), species))

    counting = counting_results([old, new])

    # The detector's result gives way to the earlier one, but the species model's result counts.
    assert counting[_key(_FIRST, _OTHER_MODEL)] == new
    assert sequences_not_used(new, counting) == 0


def test_a_species_models_guesses_give_way_only_to_guesses_over_the_same_detector() -> None:
    species = dataclasses.replace(_use(_OTHER_MODEL, detector=False), names_boxes=True)
    another = ModelId(uuid.UUID(int=7))
    old = _run(1, uses=(_use(), species))
    between = _run(2, uses=(_use(another),))
    new = _run(3, uses=(_use(another), species))

    later = _run(4, uses=(_use(another), species))

    counting = counting_results([old, between, new, later])

    # The boxes of the second detector had no guess yet, so the third run's guesses are in use.
    # The fourth run's guesses give way to them, as its boxes give way to the second run's.
    assert sequences_not_used(new, counting) == 0
    assert sequences_not_used(later, counting) == 1


def test_a_recompute_counts_no_sequence_apart() -> None:
    counting = counting_results([_run(1)])

    assert sequences_not_used(_run(2, usual=False), counting) == 0


@pytest.mark.parametrize(
    ("cards", "name"),
    [(["B_R1", "A_R1"], "A_R1, B_R1"), ([], "RIO01, RIO03, Survey 2026, LOTE-1")],
    ids=["over cards", "over the person's choice"],
)
def test_a_run_is_named_by_its_cards_or_else_by_the_persons_choice(
    cards: list[str], name: str
) -> None:
    assert run_name(cards, ["RIO03", "RIO01"], "Survey 2026", ["LOTE-1"]) == name


@pytest.mark.parametrize(
    ("state", "reason", "shown"),
    [
        (InferenceRunState.FAILED, StopReason.CANCELLED, "cancelada"),
        (InferenceRunState.FAILED, StopReason.CANNOT_CONTINUE, "CannotContinue"),
        (InferenceRunState.INTERRUPTED, StopReason.CRASH_OR_SHUTDOWN, None),
    ],
)
def test_only_a_failed_run_shows_why_it_stopped(
    state: InferenceRunState, reason: StopReason, shown: str | None
) -> None:
    assert failure_reason(state, reason) == shown


@pytest.mark.parametrize(
    ("needed", "free", "parts"),
    [(48.0, 20.0, 3), (40.0, 20.0, 2), (0.0, 20.0, 0), (48.0, 0.0, 0)],
    ids=["a third at a time", "an exact fit", "no media", "no room"],
)
def test_the_parts_are_as_many_as_fit_the_free_room(needed: float, free: float, parts: int) -> None:
    assert parts_needed(needed, free) == parts
