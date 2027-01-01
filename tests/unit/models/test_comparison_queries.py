"""The queries of the comparison of a job's models, over the module's real file (UC-26)."""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.models.comparison_reads import ComparisonReads
from pacha.models.errors import ThresholdOutOfRange
from pacha.shared_kernel.dtos import ChoiceNotice, ModelStateNotice, TradeOff
from pacha.shared_kernel.enumerations import (
    EvaluationState,
    ModelState,
    RecommendedVerdict,
    VerdictValue,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import DetectorId, ModelId, ObservationFieldId
from tests.support.comparison import EVERY_FIGURE, accept, evaluate
from tests.support.comparison_scene import ComparisonScene, species_scene
from tests.support.models import (
    COLLEAGUE,
    COORDINATOR,
    EXPERT,
    OBSERVATION_TYPE,
    SPECIES,
    ModelsWorld,
)


@dataclasses.dataclass
class _Arranged:
    world: ModelsWorld
    scene: ComparisonScene

    @property
    def detector(self) -> DetectorId:
        return DetectorId(self.scene.detector)


@pytest.fixture(name="arranged")
def _arranged(tmp_path: Path) -> Iterator[_Arranged]:
    with ModelsWorld.open(tmp_path) as world:
        yield _Arranged(world, species_scene(world))


def _mark_tested(world: ModelsWorld, model: ModelId) -> None:
    """Take the mark «sin probar» off a model, as its first evaluation does (D-851)."""
    with world.own.transaction() as connection:
        connection.execute("UPDATE model SET untested = 0 WHERE id = ?", (str(model),))


def test_the_first_model_of_a_job_supersedes_none(arranged: _Arranged) -> None:
    summary = arranged.world.service.get_current_model(EXPERT, SPECIES)

    assert (summary.current, summary.superseded) == (arranged.scene.current, None)


def test_a_job_without_a_current_model_has_no_summary(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world, pytest.raises(UnknownIdentifierError):
        world.service.get_current_model(EXPERT, SPECIES)


def test_a_comparison_model_made_current_leaves_an_empty_slot_dated_by_that_act(
    arranged: _Arranged,
) -> None:
    service = arranged.world.service
    service.set_comparison_model(EXPERT, arranged.scene.candidate)
    at = arranged.world.clock.now()
    service.set_current_model(COLLEAGUE, SPECIES, arranged.scene.candidate, warning_confirmed=False)

    setting = service.get_comparison_setting(EXPERT)

    assert (setting.current_species_model, setting.comparison_model) == (
        arranged.scene.candidate,
        None,
    )
    assert (setting.set_by, setting.set_at) == (COLLEAGUE, at)


def test_a_comparison_never_set_has_no_setting(arranged: _Arranged) -> None:
    with pytest.raises(UnknownIdentifierError):
        arranged.world.service.get_comparison_setting(EXPERT)


def test_a_default_threshold_has_no_setting_and_a_classifier_none(arranged: _Arranged) -> None:
    service = arranged.world.service

    with pytest.raises(UnknownIdentifierError):
        service.get_detection_setting(EXPERT, arranged.detector)
    with pytest.raises(UnknownIdentifierError):
        service.get_detection_setting(EXPERT, DetectorId(arranged.scene.current))


def test_the_comparison_names_the_latest_other_expert_who_is_choosing(arranged: _Arranged) -> None:
    service = arranged.world.service
    service.post_choice_notice(EXPERT, SPECIES)
    service.post_choice_notice(COLLEAGUE, OBSERVATION_TYPE)

    assert service.get_model_comparison(EXPERT, SPECIES).other_chooser is None

    service.post_choice_notice(COLLEAGUE, SPECIES)
    service.post_choice_notice(COORDINATOR, SPECIES)
    since = arranged.world.clock.now() - dt.timedelta(seconds=1)
    assert service.get_model_comparison(EXPERT, SPECIES).other_chooser == ChoiceNotice(
        expert=COORDINATOR, since=since
    )


def test_the_comparison_reads_the_latest_finished_evaluation(arranged: _Arranged) -> None:
    world, model = arranged.world, arranged.scene.candidate
    evaluate(world, model, accuracy=0.5, ran_at=world.clock.now())
    evaluate(world, model, accuracy=0.9, ran_at=world.clock.now() + dt.timedelta(days=1))
    # A run that has not finished says nothing yet of the model.
    later = world.clock.now() + dt.timedelta(days=2)
    evaluate(world, model, accuracy=0.1, ran_at=later, state=EvaluationState.RUNNING)

    rows = world.service.get_model_comparison(EXPERT, SPECIES).models

    (row,) = [each for each in rows if each.model == model]
    assert row.errors is not None
    assert row.errors.animals_named_wrongly == 100


def test_the_comparison_suggests_the_accepted_model_that_errs_least(arranged: _Arranged) -> None:
    world, scene = arranged.world, arranged.scene
    world.timing_log.measured[scene.current] = dt.timedelta(minutes=32)
    world.timing_log.measured[scene.candidate] = dt.timedelta(minutes=47)
    evaluate(world, scene.current, accuracy=0.96)
    evaluate(world, scene.candidate, accuracy=0.975)
    # A tested public model that is only Registered errs least, but no expert may put it in use.
    world.timing_log.measured[scene.untested] = dt.timedelta(minutes=10)
    evaluate(world, scene.untested, accuracy=0.999)
    _mark_tested(world, scene.untested)

    comparison = world.service.get_model_comparison(EXPERT, SPECIES)

    assert comparison.suggestion == TradeOff(
        better_model=scene.candidate,
        errors_less_per1000=15,
        extra_minutes_per1000=dt.timedelta(minutes=15),
    )


def test_a_tested_public_model_shows_its_result_until_an_acceptance(
    arranged: _Arranged,
) -> None:
    world, scene = arranged.world, arranged.scene
    for model in (scene.untested, scene.candidate):
        evaluation = evaluate(world, model, accuracy=0.5)
        verdict = str(uuid.uuid4())
        world.write("verdict", id=verdict, evaluation=evaluation, value="not worth accepting")
    # A rejection is a decision on the model too, and it accepts nothing.
    world.write("model_decision", id=str(uuid.uuid4()), model=str(scene.untested))
    _mark_tested(world, scene.untested)

    rows = {row.model: row for row in world.service.get_model_comparison(EXPERT, SPECIES).models}

    tested = rows[scene.untested]
    assert (tested.untested, tested.test_result) == (False, "not worth accepting")
    # The accepted public model shows no result, since its state says it was accepted, and the
    # state Current that follows does not bring the result back.
    assert rows[scene.candidate].test_result is None
    world.service.set_current_model(EXPERT, SPECIES, scene.candidate, warning_confirmed=False)
    rows = {row.model: row for row in world.service.get_model_comparison(EXPERT, SPECIES).models}
    assert rows[scene.candidate].test_result is None


def test_the_preview_refuses_a_threshold_that_no_stored_box_can_show(arranged: _Arranged) -> None:
    preview = arranged.world.service.get_threshold_preview

    for threshold, reason in [
        (0.02, "only down to 0.05"),
        (1.5, "from 0.05 to 1"),
        (float("nan"), "from 0.05 to 1"),
    ]:
        with pytest.raises(ThresholdOutOfRange, match=reason):
            preview(EXPERT, arranged.detector, threshold)


def test_the_preview_reads_a_classifier_as_no_detector(arranged: _Arranged) -> None:
    with pytest.raises(UnknownIdentifierError):
        arranged.world.service.get_threshold_preview(
            EXPERT, DetectorId(arranged.scene.current), 0.15
        )


def test_an_accepted_model_of_another_job_cannot_be_compared(arranged: _Arranged) -> None:
    accept(arranged.world, arranged.scene.detector)

    offers = arranged.world.service.list_comparison_candidates(EXPERT)

    assert [offer.model for offer in offers] == [arranged.scene.candidate]


def test_the_timings_of_an_unknown_model_are_refused(arranged: _Arranged) -> None:
    with pytest.raises(UnknownIdentifierError):
        arranged.world.service.list_model_timings(EXPERT, {ModelId(uuid.uuid4())})


def test_no_species_model_is_unevaluated_once_evaluated_on_the_detector(
    arranged: _Arranged,
) -> None:
    world, scene = arranged.world, arranged.scene
    other = world.detector(size="MDV6-mit-yolov9-e")
    service = world.service
    assert service.list_species_models_not_evaluated_on(EXPERT, DetectorId(other)) == {
        scene.current
    }

    evaluate(world, scene.current, detector=other, accuracy=0.9)

    assert service.list_species_models_not_evaluated_on(EXPERT, DetectorId(other)) == set()


def test_without_a_current_species_model_nothing_reads_the_boxes(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = world.detector()

        listed = world.service.list_species_models_not_evaluated_on(EXPERT, DetectorId(detector))
        named = world.service.list_values_not_named(EXPERT, SPECIES, detector)

    assert (listed, named) == (set(), set())


def test_the_comparison_reads_each_figure_from_its_own_column(arranged: _Arranged) -> None:
    world, model = arranged.world, arranged.scene.candidate
    evaluation = str(uuid.uuid4())
    world.write(
        "evaluation",
        id=evaluation,
        model=str(model),
        state=EvaluationState.FINISHED.value,
        ran_at=to_column(world.clock.now()),
        unseen_accuracy=EVERY_FIGURE.unseen_accuracy,
        seen_accuracy=EVERY_FIGURE.seen_accuracy,
        core_score=EVERY_FIGURE.core_score,
        ghost_rate=to_column(EVERY_FIGURE.ghost_rate),
        calibration_error=to_column(EVERY_FIGURE.calibration_error),
        largest_f1_drop=to_column(EVERY_FIGURE.largest_f1_drop),
        animal_recall_per_sequence=to_column(EVERY_FIGURE.animal_recall),
        recommended_verdict=RecommendedVerdict.NOT_ENOUGH_EVIDENCE.value,
    )
    world.write(
        "verdict",
        id=str(uuid.uuid4()),
        evaluation=evaluation,
        value=VerdictValue.WORTH_ACCEPTING.value,
    )

    assert ComparisonReads(world.own).latest_evaluation(model) == dataclasses.replace(
        EVERY_FIGURE,
        verdict=VerdictValue.WORTH_ACCEPTING,
        recommended=RecommendedVerdict.NOT_ENOUGH_EVIDENCE,
    )


def test_a_detector_shows_the_animals_that_it_misses(arranged: _Arranged) -> None:
    world, detector = arranged.world, arranged.scene.detector
    evaluate(world, detector, recall=0.97)

    rows = world.service.get_model_comparison(EXPERT, OBSERVATION_TYPE).models

    (row,) = [each for each in rows if each.model == detector]
    assert row.errors is not None
    assert row.errors.animals_missed == 30


def test_the_superseded_model_is_the_one_that_the_latest_choice_replaced(
    arranged: _Arranged,
) -> None:
    service, scene = arranged.world.service, arranged.scene
    for model in (scene.candidate, scene.current):
        service.set_current_model(EXPERT, SPECIES, model, warning_confirmed=False)

    summary = service.get_current_model(EXPERT, SPECIES)

    assert (summary.current, summary.superseded) == (scene.current, scene.candidate)


def test_a_superseded_model_without_weights_says_so(arranged: _Arranged) -> None:
    world, scene = arranged.world, arranged.scene
    world.service.set_current_model(EXPERT, SPECIES, scene.candidate, warning_confirmed=False)
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE model SET weights_retired = 1 WHERE id = ?", (str(scene.current),)
        )

    notice = world.service.get_model_state_notice(EXPERT, scene.current)

    assert notice == ModelStateNotice(
        model=scene.current,
        state=ModelState.SUPERSEDED,
        weights_deleted=True,
        imported_public=True,
    )


@pytest.mark.parametrize("threshold", [0.05, 1.0], ids=["the lowest kept score", "one"])
def test_the_preview_takes_both_limits(arranged: _Arranged, threshold: float) -> None:
    preview = arranged.world.service.get_threshold_preview(EXPERT, arranged.detector, threshold)

    assert preview.detection_threshold == threshold


@pytest.mark.parametrize(
    "query", ["get_model_comparison", "get_current_model", "list_values_not_named"]
)
def test_the_queries_on_a_job_refuse_a_job_that_nobody_holds(
    arranged: _Arranged, query: str
) -> None:
    unknown = ObservationFieldId(uuid.uuid4())
    arguments = (
        (unknown, arranged.scene.candidate) if query == "list_values_not_named" else (unknown,)
    )

    with pytest.raises(UnknownIdentifierError, match="no field"):
        getattr(arranged.world.service, query)(EXPERT, *arguments)


def test_the_unevaluated_species_models_need_a_detector(arranged: _Arranged) -> None:
    with pytest.raises(UnknownIdentifierError, match="no detector"):
        arranged.world.service.list_species_models_not_evaluated_on(
            EXPERT, DetectorId(arranged.scene.current)
        )


def test_a_comparison_model_without_a_current_species_model_has_no_setting(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        candidate = world.classifier(world.detector())
        accept(world, candidate)
        world.service.set_comparison_model(EXPERT, candidate)

        with pytest.raises(UnknownIdentifierError):
            world.service.get_comparison_setting(EXPERT)


def _remove(world: ModelsWorld, model: ModelId) -> None:
    """Count a removal of a model, as a record of another computer may after a choice (D-228)."""
    world.write("model_removal", record=str(uuid.uuid4()), model=str(model), counted=1)


def test_a_removed_current_model_reads_as_no_current_model(arranged: _Arranged) -> None:
    world, scene = arranged.world, arranged.scene
    service = world.service
    service.set_comparison_model(EXPERT, scene.candidate)
    other = world.detector(size="MDV6-mit-yolov9-e")

    _remove(world, scene.current)

    with pytest.raises(UnknownIdentifierError, match="no model is current"):
        service.get_current_model(EXPERT, SPECIES)
    with pytest.raises(UnknownIdentifierError):
        service.get_comparison_setting(EXPERT)
    assert service.list_values_not_named(EXPERT, SPECIES, scene.candidate) == set()
    assert service.list_species_models_not_evaluated_on(EXPERT, DetectorId(other)) == set()


def test_a_removed_comparison_model_leaves_an_empty_slot(arranged: _Arranged) -> None:
    world, scene = arranged.world, arranged.scene
    world.service.set_comparison_model(EXPERT, scene.candidate)

    _remove(world, scene.candidate)

    assert world.service.get_comparison_setting(EXPERT).comparison_model is None
