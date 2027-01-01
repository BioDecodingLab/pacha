"""The rules of the comparison of a job's models and of the threshold preview (UC-26)."""

import dataclasses
import datetime as dt
import uuid

import pytest

from pacha.models.comparison import (
    EvaluationFigures,
    count_moves,
    errors_per_1000,
    may_be_compared,
    may_do_the_job,
    measure_readings,
    model_row,
    result_beside_mark,
    suggested_trade_off,
    threshold_in_force,
)
from pacha.models.domain import BoxResult
from pacha.models.setting_rules import comparison_in_force, slot_change
from pacha.models.store import ModelFacts
from pacha.shared_kernel.dtos import ErrorsPer1000, MeasureFigure, ModelRow
from pacha.shared_kernel.enumerations import ModelState, RecommendedVerdict, VerdictValue
from pacha.shared_kernel.identifiers import ModelId, ObservationFieldId, RecordId, SequenceId
from pacha.shared_kernel.setting_chains import Change
from pacha.shared_kernel.values import Estimate
from tests.support.comparison import EVERY_FIGURE

_JOB = ObservationFieldId(uuid.UUID(int=1))
_OTHER_JOB = ObservationFieldId(uuid.UUID(int=2))
_A, _B, _C = (ModelId(uuid.UUID(int=number)) for number in (10, 11, 12))
_NOON = dt.datetime(2026, 11, 3, 12, 0, tzinfo=dt.UTC)

_FACTS = ModelFacts(
    id=_A,
    state=ModelState.ACCEPTED,
    weights_retired=False,
    untested=False,
    jobs=frozenset({_JOB}),
    mapping={},
    detector=False,
    detection_threshold=None,
    imported_public=False,
    name="PACHA-Valle",
    version="v4",
    model_size="s",
)


@pytest.mark.parametrize(
    ("facts", "listed"),
    [
        (_FACTS, True),
        (dataclasses.replace(_FACTS, state=ModelState.CURRENT), True),
        (dataclasses.replace(_FACTS, state=ModelState.SUPERSEDED), True),
        (dataclasses.replace(_FACTS, state=ModelState.REGISTERED), False),
        (dataclasses.replace(_FACTS, state=ModelState.REJECTED), False),
        (dataclasses.replace(_FACTS, state=ModelState.REJECTED, imported_public=True), True),
        (dataclasses.replace(_FACTS, weights_retired=True), False),
        (dataclasses.replace(_FACTS, jobs=frozenset({_OTHER_JOB})), False),
    ],
)
def test_a_comparison_lists_the_fit_models_of_the_job(*, facts: ModelFacts, listed: bool) -> None:
    assert may_do_the_job(facts, _JOB) is listed


@pytest.mark.parametrize(
    ("facts", "current", "offered"),
    [
        (_FACTS, _B, True),
        (_FACTS, _A, False),
        (dataclasses.replace(_FACTS, state=ModelState.SUPERSEDED), _B, False),
        (dataclasses.replace(_FACTS, weights_retired=True), _B, False),
        (dataclasses.replace(_FACTS, jobs=frozenset({_OTHER_JOB})), _B, False),
    ],
)
def test_only_an_accepted_species_model_beside_the_current_one_compares(
    *,
    facts: ModelFacts,
    current: ModelId,
    offered: bool,
) -> None:
    assert may_be_compared(facts, _JOB, current) is offered


@pytest.mark.parametrize(
    ("facts", "threshold"),
    [
        (_FACTS, None),
        (dataclasses.replace(_FACTS, detection_threshold=0.4), None),
        (dataclasses.replace(_FACTS, detector=True, detection_threshold=0.4), 0.4),
        # MegaDetector v6's compact size carries its default of 0.2 (UC-28 main.2).
        (
            dataclasses.replace(
                _FACTS,
                detector=True,
                name="MegaDetector",
                version="v6",
                model_size="MDV6-mit-yolov9-c",
            ),
            0.2,
        ),
        (dataclasses.replace(_FACTS, detector=True), None),
    ],
)
def test_a_detector_shows_the_threshold_set_else_its_default(
    facts: ModelFacts, threshold: float | None
) -> None:
    assert threshold_in_force(facts) == threshold


@pytest.mark.parametrize(
    ("figures", "detector", "errors"),
    [
        (None, False, None),
        # A classifier's errors come from the unseen stations, not from those it learned.
        (EVERY_FIGURE, False, (None, 100)),
        (EVERY_FIGURE, True, (30, None)),
        (EvaluationFigures(), False, None),
        (EvaluationFigures(unseen_accuracy=0.985), False, (None, 15)),
        (EvaluationFigures(animal_recall=Estimate(0.97, 0.96, 0.98)), True, (30, None)),
        # Each kind of model errs in its own job, so the other kind's figure gives nothing.
        (EvaluationFigures(animal_recall=Estimate(0.97, 0.96, 0.98)), False, None),
        (EvaluationFigures(unseen_accuracy=0.985), True, None),
    ],
)
def test_the_errors_per_1000_are_those_of_the_models_own_job(
    *,
    figures: EvaluationFigures | None,
    detector: bool,
    errors: tuple[int | None, int | None] | None,
) -> None:
    found = errors_per_1000(figures, detector=detector)
    expected = (
        None
        if errors is None
        else ErrorsPer1000(
            animals_missed=errors[0], false_alarms=None, animals_named_wrongly=errors[1]
        )
    )
    assert found == expected


def test_each_measure_shows_its_own_figure_with_its_range_and_its_keys() -> None:
    readings = measure_readings(EVERY_FIGURE)

    assert [(reading.measure, reading.figures) for reading in readings] == [
        (
            key,
            frozenset({MeasureFigure(category=None, value=value, range_low=low, range_high=high)}),
        )
        for key, value, low, high in [
            ("AnimalSequencesFound", 0.97, 0.96, 0.98),
            ("UnseenStationAccuracy", 0.9, None, None),
            ("SeenStationAccuracy", 0.99, None, None),
            ("CoreScore", 0.8, None, None),
            ("LargestF1Drop", 0.07, 0.06, 0.08),
            ("ExpectedCalibrationError", 0.03, 0.02, 0.05),
            ("GhostsPer100Individuals", 4.0, 3.0, 5.0),
        ]
    ]
    assert all(
        (reading.what_it_measures, reading.how_to_read)
        == (f"{reading.measure}Meaning", f"{reading.measure}Method")
        for reading in readings
    )


def test_a_model_without_a_finished_evaluation_has_no_measure() -> None:
    assert not measure_readings(None)


@pytest.mark.parametrize(
    ("figures", "public", "accepted", "result"),
    [
        (
            EvaluationFigures(recommended=RecommendedVerdict.NOT_ENOUGH_EVIDENCE),
            True,
            False,
            "not enough evidence",
        ),
        (
            EvaluationFigures(recommended=RecommendedVerdict.WORTH_ACCEPTING),
            True,
            False,
            "worth accepting",
        ),
        # The expert's verdict outranks PACHA's recommendation (UC-25).
        (
            EvaluationFigures(
                verdict=VerdictValue.NOT_WORTH_ACCEPTING,
                recommended=RecommendedVerdict.WORTH_ACCEPTING,
            ),
            True,
            False,
            "not worth accepting",
        ),
        (EvaluationFigures(recommended=RecommendedVerdict.WORTH_ACCEPTING), True, True, None),
        (EvaluationFigures(recommended=RecommendedVerdict.WORTH_ACCEPTING), False, False, None),
        (EvaluationFigures(), True, False, None),
        (None, True, False, None),
    ],
)
def test_a_tested_public_model_shows_its_result_until_it_is_accepted(
    *,
    figures: EvaluationFigures | None,
    public: bool,
    accepted: bool,
    result: str | None,
) -> None:
    assert result_beside_mark(figures, imported_public=public, accepted=accepted) == result


def _row(
    model: ModelId, minutes: int | None, wrong: int | None, *, current: bool = False
) -> ModelRow:
    return ModelRow(
        model=model,
        model_size="s",
        state=ModelState.ACCEPTED,
        is_current=current,
        minutes_per1000_media=None if minutes is None else dt.timedelta(minutes=minutes),
        minutes_to_time=dt.timedelta(),
        errors=None
        if wrong is None
        else ErrorsPer1000(animals_missed=None, false_alarms=None, animals_named_wrongly=wrong),
        evaluation_measures=(),
        untested=False,
        test_result=None,
        detection_threshold=None,
    )


def test_the_trade_off_names_the_model_that_errs_least_and_its_extra_minutes() -> None:
    rows = [_row(_A, 32, 40, current=True), _row(_B, 47, 25), _row(_C, 61, 30)]

    trade_off = suggested_trade_off(rows, {_A, _B, _C})

    assert trade_off is not None
    assert (trade_off.better_model, trade_off.errors_less_per1000) == (_B, 15)
    assert trade_off.extra_minutes_per1000 == dt.timedelta(minutes=15)


@pytest.mark.parametrize(
    ("rows", "usable"),
    [
        ([_row(_A, 32, 40), _row(_B, 47, 25)], {_B}),
        ([_row(_A, None, 40, current=True), _row(_B, 47, 25)], {_B}),
        ([_row(_A, 32, None, current=True), _row(_B, 47, 25)], {_B}),
        ([_row(_A, 32, 40, current=True), _row(_B, None, 25)], {_B}),
        ([_row(_A, 32, 40, current=True), _row(_B, 47, 40)], {_B}),
        ([_row(_A, 32, 40, current=True), _row(_B, 47, 25)], set()),
    ],
    ids=["no current", "current untimed", "current untested", "untimed", "no fewer", "unusable"],
)
def test_no_trade_off_without_two_comparable_rows(
    rows: list[ModelRow], usable: set[ModelId]
) -> None:
    assert suggested_trade_off(rows, usable) is None


def _missing(model: ModelId, minutes: int, missed: int, *, current: bool = False) -> ModelRow:
    errors = ErrorsPer1000(animals_missed=missed, false_alarms=None, animals_named_wrongly=None)
    return _row(model, minutes, None, current=current).model_copy(update={"errors": errors})


def test_a_detector_trade_off_counts_the_animals_that_it_misses() -> None:
    rows = [_missing(_A, 32, 30, current=True), _missing(_B, 47, 20)]

    trade_off = suggested_trade_off(rows, {_A, _B})

    assert trade_off is not None
    assert (trade_off.better_model, trade_off.errors_less_per1000) == (_B, 10)


def test_of_two_models_that_err_equally_the_faster_one_is_suggested() -> None:
    rows = [_row(_A, 32, 40, current=True), _row(_B, 61, 25), _row(_C, 47, 25)]

    trade_off = suggested_trade_off(rows, {_A, _B, _C})

    assert trade_off is not None
    assert (trade_off.better_model, trade_off.extra_minutes_per1000) == (
        _C,
        dt.timedelta(minutes=15),
    )


def test_a_model_current_for_another_job_is_not_current_for_this_one() -> None:
    elsewhere = dataclasses.replace(_FACTS, state=ModelState.CURRENT)

    row = model_row(elsewhere, None, current=_B, minutes=None, accepted=True)

    assert row.is_current is False


def test_a_sequence_moves_by_the_best_box_of_all_its_stored_results() -> None:
    first, second, third, answered, empty = (SequenceId(uuid.uuid4()) for _ in range(5))
    results = [
        BoxResult(first, 0.17),
        BoxResult(first, None),
        BoxResult(first, 0.1),
        BoxResult(second, 0.9),
        BoxResult(third, 0.15),
        BoxResult(answered, 0.17),
        # A stored result without a box is a result too, which UC-26 V3 counts.
        BoxResult(empty, None),
    ]

    moves = count_moves(results, {first, second, third, empty}, old=0.2, new=0.15)

    assert (moves.to_detection, moves.to_nothing_found, moves.with_result) == (2, 0, 4)


def test_a_higher_threshold_moves_sequences_to_nothing_found() -> None:
    low, high = (SequenceId(uuid.uuid4()) for _ in range(2))

    moves = count_moves([BoxResult(low, 0.25), BoxResult(high, 0.3)], {low, high}, old=0.2, new=0.3)

    # A box at the threshold still counts as a detection.
    assert (moves.to_detection, moves.to_nothing_found) == (0, 1)


def test_a_detector_without_a_threshold_shows_nothing_before() -> None:
    sequence = SequenceId(uuid.uuid4())

    moves = count_moves([BoxResult(sequence, 0.4)], {sequence}, old=None, new=0.3)

    assert (moves.to_detection, moves.to_nothing_found) == (1, 0)


def _change[V](value: V, minute: int) -> Change[V]:
    return Change(
        record=RecordId(uuid.uuid4()),
        supersedes=None,
        made_at=_NOON + dt.timedelta(minutes=minute),
        arrived=None,
        refused=False,
        value=value,
    )


def test_the_slot_is_dated_by_the_change_that_emptied_it() -> None:
    chosen: Change[ModelId | None] = _change(_B, 1)
    taken = _change(_B, 2)

    emptied = slot_change([_change(_A, 0), taken], [chosen])

    assert emptied == taken


def test_the_slot_is_dated_by_the_first_change_that_took_the_model() -> None:
    chosen: Change[ModelId | None] = _change(_B, 1)
    # Even a change of the same instant takes the model, and a later one takes nothing.
    first, again = _change(_B, 1), _change(_B, 5)

    emptied = slot_change([first, _change(_A, 3), again], [chosen])

    assert emptied == first


def test_the_slot_is_dated_by_the_last_change_when_no_current_change_took_it() -> None:
    chosen: Change[ModelId | None] = _change(_B, 3)
    removed: Change[ModelId | None] = _change(None, 4)
    # B was current before the expert set it aside for comparison, so that change took nothing.
    earlier = _change(_B, 1)

    assert slot_change([earlier, _change(_A, 2)], [chosen]) == chosen
    assert slot_change([_change(_A, 0)], [chosen, removed]) == removed


def test_a_later_choice_of_a_third_model_leaves_the_slot_to_its_own_change() -> None:
    chosen: Change[ModelId | None] = _change(_B, 3)
    current = [_change(_A, 0), _change(_C, 4)]

    assert (comparison_in_force(current, [chosen]), slot_change(current, [chosen])) == (_B, chosen)


def test_the_slot_of_a_model_that_was_already_current_names_the_change_that_kept_it() -> None:
    # Two experts each acted without seeing the other, and the current choice came first (I-39).
    kept = _change(_B, 1)
    chosen: Change[ModelId | None] = _change(_B, 2)
    current = [_change(_A, 0), kept]

    assert (comparison_in_force(current, [chosen]), slot_change(current, [chosen])) == (None, kept)
