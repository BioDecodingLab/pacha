"""The rules of set_current_model and of its sibling commands beyond their contracts (UC-26).

The contract tests check each exception and postcondition once. These tests check the refusals of
preconditions that the window guarantees, the states that follow from a choice, and the order in
which a choice, its refusal and its arrival reach this computer.
"""

import datetime as dt
import math
from pathlib import Path

import pytest
from pydantic import JsonValue

from pacha.models.errors import (
    ComparisonSettingChanged,
    CurrentModelChanged,
    DetectionThresholdChanged,
    DetectorBoxesNeverEvaluated,
    ModelNotUsable,
)
from pacha.models.job_settings import CURRENT_MODELS, CurrentModelBody, SettingRecorded
from pacha.models.records import RECORD_VERSION, RecordType
from pacha.shared_kernel.dtos import CategoryMapping
from pacha.shared_kernel.enumerations import EvaluationState, ModelState
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.files import Module, to_column
from pacha.shared_kernel.identifiers import DetectorId, ModelId, ObservationFieldId
from pacha.shared_kernel.records import Record, Verdict, make_record
from pacha.shared_kernel.views import ModelView, OwnerFile
from tests.support.bus import arrival
from tests.support.models import (
    COLLEAGUE,
    EXPERT,
    KEY,
    NO_SPECIES,
    OBSERVATION_TYPE,
    SPECIES,
    ModelsWorld,
    declaration,
)
from tests.support.settings import (
    accepted_species_model,
    colleague_compares_first,
    comparison_of,
    current_of,
    species_in_use,
    threshold_of,
    thresholded,
)

_LARGE = "MDV6-mit-yolov9-e"


def _two_detectors(world: ModelsWorld) -> tuple[ModelId, ModelId]:
    large = world.detector("MegaDetector large", size=_LARGE)
    return world.detector(), thresholded(world, large)


def _species_detector(world: ModelsWorld) -> ModelId:
    """Import a detector that also names species, so it serves the species job."""
    world.source.categories["SpeciesDetector"] = ("animal",)
    mapping = frozenset({CategoryMapping(model_category="animal", mapped_value=NO_SPECIES)})
    detector = world.import_model(
        declaration("SpeciesDetector", job=SPECIES, size="species-detector", mapping=mapping)
    )
    return thresholded(world, detector)


def _finished(
    world: ModelsWorld, model: ModelId, detector: ModelId, state: EvaluationState
) -> None:
    world.write(
        "evaluation",
        id=str(model),
        state=state.value,
        model=str(model),
        detector_in_use=str(detector),
    )


def _serving_both_jobs(world: ModelsWorld) -> None:
    with world.own.transaction() as connection:
        connection.execute("UPDATE model SET jobs = ?", (f'["{SPECIES}", "{OBSERVATION_TYPE}"]',))


def _record(world: ModelsWorld, kind: str, body: dict[str, JsonValue]) -> Record:
    return make_record(
        world.clock,
        record_type=kind,
        version=RECORD_VERSION,
        author=EXPERT,
        key=KEY,
        body=body,
    )


def _records(world: ModelsWorld, kind: str) -> int:
    return sum(record.type == kind for record in world.outbox.waiting.made)


@pytest.mark.parametrize("operation", ["post_choice_notice", "set_current_model"])
def test_a_job_that_no_field_has_is_refused_before_anything_is_written(
    tmp_path: Path, operation: str
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = world.detector()
        unknown = ObservationFieldId(detector)
        before = world.snapshot()
        arguments: dict[str, object] = {"expert": EXPERT, "job": unknown}
        if operation == "set_current_model":
            arguments |= {"model": detector, "warning_confirmed": False}
        with pytest.raises(UnknownIdentifierError):
            getattr(world.service, operation)(**arguments)
        assert world.snapshot() == before


def test_the_expert_may_choose_again_after_another_expert_came_first(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector, large = _two_detectors(world)
        world.service.post_choice_notice(EXPERT, OBSERVATION_TYPE)
        world.service.set_current_model(COLLEAGUE, OBSERVATION_TYPE, large, warning_confirmed=False)
        with pytest.raises(CurrentModelChanged):
            world.service.set_current_model(
                EXPERT, OBSERVATION_TYPE, detector, warning_confirmed=False
            )
        world.service.set_current_model(EXPERT, OBSERVATION_TYPE, detector, warning_confirmed=False)
        assert current_of(world, OBSERVATION_TYPE) == detector


def test_the_expert_may_compare_again_after_another_expert_came_first(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        mine = colleague_compares_first(world)
        with pytest.raises(ComparisonSettingChanged):
            world.service.set_comparison_model(EXPERT, mine)
        world.service.set_comparison_model(EXPERT, mine)
        assert comparison_of(world) == mine


def test_the_expert_may_set_the_threshold_again_after_another_expert_came_first(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = world.detector()
        world.service.post_choice_notice(EXPERT, OBSERVATION_TYPE)
        world.service.set_detection_threshold(COLLEAGUE, DetectorId(detector), 0.4)
        with pytest.raises(DetectionThresholdChanged):
            world.service.set_detection_threshold(EXPERT, DetectorId(detector), 0.3)
        world.service.set_detection_threshold(EXPERT, DetectorId(detector), 0.3)
        assert threshold_of(world, detector) == 0.3


def test_choosing_the_model_in_use_again_records_nothing(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = world.detector()
        for _ in range(2):
            world.service.set_current_model(
                EXPERT, OBSERVATION_TYPE, detector, warning_confirmed=False
            )
        assert _records(world, "CurrentModel link of the job") == 1


def test_the_model_in_use_that_she_confirms_counts_as_seen(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector, large = _two_detectors(world)
        world.service.set_current_model(COLLEAGUE, OBSERVATION_TYPE, large, warning_confirmed=False)
        world.service.set_current_model(EXPERT, OBSERVATION_TYPE, large, warning_confirmed=False)
        world.service.set_current_model(
            COLLEAGUE, OBSERVATION_TYPE, detector, warning_confirmed=False
        )
        with pytest.raises(CurrentModelChanged):
            world.service.set_current_model(
                EXPERT, OBSERVATION_TYPE, large, warning_confirmed=False
            )


def test_the_empty_slot_that_she_confirms_counts_as_seen(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector, _ = species_in_use(world)
        theirs = accepted_species_model(world, detector, "SpeciesNet theirs")
        world.service.set_comparison_model(EXPERT, None)
        world.service.set_comparison_model(COLLEAGUE, theirs)
        with pytest.raises(ComparisonSettingChanged):
            world.service.set_comparison_model(EXPERT, None)


def test_a_model_that_does_not_do_the_job_is_refused(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = world.detector()
        with pytest.raises(InvalidInputError):
            world.service.set_current_model(EXPERT, SPECIES, detector, warning_confirmed=False)


@pytest.mark.parametrize(
    ("state", "column", "usable"),
    [
        (ModelState.REGISTERED, "untested = 0", False),
        (ModelState.REGISTERED, "imported_public = 0", False),
        (ModelState.SUPERSEDED, "weights_retired = 0", True),
        (ModelState.SUPERSEDED, "weights_retired = 1", False),
        (ModelState.ACCEPTED, "weights_retired = 1", False),
    ],
)
def test_the_state_of_a_model_and_its_weights_decide_whether_it_may_be_used(
    tmp_path: Path, state: ModelState, column: str, *, usable: bool
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = world.detector()
        world.set_state(detector, state)
        with world.own.transaction() as connection:
            connection.execute(f"UPDATE model SET {column}")  # noqa: S608  # The test names it.
        choose = world.service.set_current_model
        if usable:
            choose(EXPERT, OBSERVATION_TYPE, detector, warning_confirmed=False)
            assert current_of(world, OBSERVATION_TYPE) == detector
        else:
            with pytest.raises(ModelNotUsable):
                choose(EXPERT, OBSERVATION_TYPE, detector, warning_confirmed=False)


def test_a_model_in_use_for_one_job_may_serve_a_second_one(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = _species_detector(world)
        world.service.set_current_model(EXPERT, SPECIES, detector, warning_confirmed=False)
        _serving_both_jobs(world)
        world.service.set_current_model(EXPERT, OBSERVATION_TYPE, detector, warning_confirmed=False)
        assert current_of(world, OBSERVATION_TYPE) == detector
        replacement = world.detector()
        world.service.set_current_model(
            EXPERT, OBSERVATION_TYPE, replacement, warning_confirmed=False
        )
        # The species job still holds it, so deleting its weights would break a model in use.
        assert world.column(detector, "state") == ModelState.CURRENT.value


def test_the_first_detector_is_chosen_although_the_species_model_read_no_boxes(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector, _ = species_in_use(world)
        world.service.set_current_model(EXPERT, OBSERVATION_TYPE, detector, warning_confirmed=False)
        assert current_of(world, OBSERVATION_TYPE) == detector


@pytest.mark.parametrize(
    ("evaluation", "evaluated"),
    [
        ("finished", True),
        ("running", False),
        ("of another species model", False),
        ("on the old detector's boxes", False),
    ],
)
def test_a_new_detector_needs_a_finished_evaluation_of_the_species_model_on_its_boxes(
    tmp_path: Path, evaluation: str, *, evaluated: bool
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector, species = species_in_use(world)
        world.service.set_current_model(EXPERT, OBSERVATION_TYPE, detector, warning_confirmed=False)
        large = thresholded(world, world.detector("MegaDetector large", size=_LARGE))
        of_model = species
        if evaluation == "of another species model":
            of_model = world.classifier(detector, "SpeciesNet other")
        on_boxes = detector if evaluation == "on the old detector's boxes" else large
        state = EvaluationState.RUNNING if evaluation == "running" else EvaluationState.FINISHED
        _finished(world, of_model, on_boxes, state)
        choose = world.service.set_current_model
        if evaluated:
            choose(EXPERT, OBSERVATION_TYPE, large, warning_confirmed=False)
            assert current_of(world, OBSERVATION_TYPE) == large
        else:
            with pytest.raises(DetectorBoxesNeverEvaluated):
                choose(EXPERT, OBSERVATION_TYPE, large, warning_confirmed=False)


def test_a_species_job_served_by_a_detector_asks_no_evaluation_of_a_new_detector(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector, large = _two_detectors(world)
        for job, model in [(SPECIES, _species_detector(world)), (OBSERVATION_TYPE, detector)]:
            world.service.set_current_model(EXPERT, job, model, warning_confirmed=False)
        world.service.set_current_model(EXPERT, OBSERVATION_TYPE, large, warning_confirmed=False)
        assert current_of(world, OBSERVATION_TYPE) == large


def test_a_detector_that_replaces_the_species_model_itself_needs_no_evaluation(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector, _ = species_in_use(world)
        world.service.set_current_model(EXPERT, OBSERVATION_TYPE, detector, warning_confirmed=False)
        both = _species_detector(world)
        world.service.set_current_model(EXPERT, SPECIES, both, warning_confirmed=False)
        assert current_of(world, SPECIES) == both


def test_the_replaced_model_is_superseded_and_the_new_one_is_current(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector, large = _two_detectors(world)
        world.set_state(detector, ModelState.ACCEPTED)
        for model in (detector, large):
            world.service.set_current_model(
                EXPERT, OBSERVATION_TYPE, model, warning_confirmed=False
            )
        states = [world.column(model, "state") for model in (detector, large)]
        assert states == [ModelState.SUPERSEDED.value, ModelState.CURRENT.value]


def test_a_choice_that_the_cloud_store_refuses_leaves_the_models_as_they_were(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = world.detector()
        world.arrive()
        world.service.set_current_model(EXPERT, OBSERVATION_TYPE, detector, warning_confirmed=False)
        world.arrive(Verdict.NOT_COUNTED)
        assert current_of(world, OBSERVATION_TYPE) is None
        assert world.column(detector, "state") == ModelState.REGISTERED.value


def test_a_refused_notice_disappears(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.service.post_choice_notice(EXPERT, OBSERVATION_TYPE)
        world.arrive(Verdict.NOT_COUNTED)
        assert world.rows("SELECT * FROM choice_notice") == []


@pytest.mark.parametrize(
    "candidate",
    [
        "registered",
        "superseded",
        "current",
        "current with an accepted state",
        "public model current for another job",
        "detector",
        "retired",
    ],
)
def test_only_an_accepted_species_model_that_is_not_current_can_be_compared(
    tmp_path: Path, candidate: str
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector, species = species_in_use(world)
        accepted = accepted_species_model(world, detector, "SpeciesNet accepted")
        chosen = accepted
        if candidate == "retired":
            world.retire_weights(accepted)
        if candidate in ("registered", "superseded"):
            world.set_state(accepted, ModelState(candidate.capitalize()))
        if candidate.startswith("current"):
            chosen = species
        if candidate == "current with an accepted state":
            world.set_state(species, ModelState.ACCEPTED)
        if candidate == "detector":
            world.set_state(detector, ModelState.ACCEPTED)
            chosen = detector
        if candidate == "public model current for another job":
            chosen = world.classifier(detector, "SpeciesNet public")
            _serving_both_jobs(world)
            world.service.set_current_model(
                EXPERT, OBSERVATION_TYPE, chosen, warning_confirmed=False
            )
        with pytest.raises(InvalidInputError):
            world.service.set_comparison_model(EXPERT, chosen)
        assert comparison_of(world) is None


def test_a_comparison_model_may_be_set_before_the_species_job_has_a_current_one(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        compared = accepted_species_model(world, world.detector(), "SpeciesNet compared")
        world.service.set_comparison_model(EXPERT, compared)
        assert comparison_of(world) == compared


def test_a_new_current_species_model_leaves_the_comparison_that_the_expert_was_shown(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector, _ = species_in_use(world)
        compared = accepted_species_model(world, detector, "SpeciesNet compared")
        other = accepted_species_model(world, detector, "SpeciesNet other")
        world.service.post_choice_notice(EXPERT, SPECIES)
        world.service.set_comparison_model(EXPERT, compared)
        world.service.set_current_model(EXPERT, SPECIES, other, warning_confirmed=False)
        world.service.set_comparison_model(EXPERT, None)
        assert comparison_of(world) is None


def test_an_expert_who_was_never_shown_a_setting_meets_no_refusal(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector, large = _two_detectors(world)
        world.service.set_current_model(COLLEAGUE, OBSERVATION_TYPE, large, warning_confirmed=False)
        world.service.set_current_model(EXPERT, OBSERVATION_TYPE, detector, warning_confirmed=False)
        assert current_of(world, OBSERVATION_TYPE) == detector


def test_every_record_of_a_choice_names_the_expert_who_made_it(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector, _ = species_in_use(world)
        compared = accepted_species_model(world, detector, "SpeciesNet compared")
        start = len(world.outbox.waiting.made)
        world.service.post_choice_notice(COLLEAGUE, SPECIES)
        world.service.set_comparison_model(COLLEAGUE, compared)
        world.service.set_detection_threshold(COLLEAGUE, DetectorId(detector), 0.3)
        world.service.set_current_model(
            COLLEAGUE, OBSERVATION_TYPE, detector, warning_confirmed=False
        )
        made = world.outbox.waiting.made[start:]
        assert [record.author for record in made] == [COLLEAGUE] * 4


def test_the_rows_of_a_choice_carry_the_time_of_its_record(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = world.detector()
        world.clock.advance(dt.timedelta(minutes=7))
        world.service.set_current_model(EXPERT, OBSERVATION_TYPE, detector, warning_confirmed=False)
        record = world.outbox.waiting.made[-1]
        moment = to_column(record.time)
        assert world.rows("SELECT current_since FROM job_setting") == [(moment,)]
        assert world.rows("SELECT made_at FROM setting_record") == [(moment,)]


def test_the_view_answers_whether_a_model_is_current_for_a_job(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector, species = species_in_use(world)
        view = ModelView(OwnerFile.of(world.folder, Module.MODELS))
        asked = [(species, SPECIES), (species, OBSERVATION_TYPE), (detector, SPECIES)]
        assert [view.is_current_for(model, job) for model, job in asked] == [True, False, False]


def test_of_two_choices_that_follow_one_the_first_to_reach_the_cloud_store_stands(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        first, later = (ModelId(DetectorId(world.detector(name))) for name in ("first", "later"))
        made = []
        for model in (first, later):
            body = CurrentModelBody(job=OBSERVATION_TYPE, current_model=model)
            record = _record(world, RecordType.CURRENT_MODEL, body.model_dump(mode="json"))
            made.append(record)
            world.clock.advance(dt.timedelta(minutes=5))
        world.history.land(arrival(made[1], 100), arrival(made[0], 101))
        world.outbox.bus.catch_up()
        assert current_of(world, OBSERVATION_TYPE) == later


@pytest.mark.parametrize(
    ("kind", "body"),
    [
        (RecordType.CHOICE_NOTICE, {"expert": "nobody"}),
        (RecordType.DETECTOR_THRESHOLD, {"detection_threshold": 1.5}),
        (RecordType.DETECTOR_THRESHOLD, {"detection_threshold": -0.5}),
    ],
)
def test_a_record_whose_body_cannot_be_read_stops_no_record_behind_it(
    tmp_path: Path, kind: str, body: dict[str, JsonValue]
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = world.detector()
        if "detection_threshold" in body:
            body = body | {"detector": str(detector)}
        world.outbox.append(_record(world, kind, body))
        assert world.rows("SELECT * FROM setting_record") == []
        world.service.set_detection_threshold(EXPERT, DetectorId(detector), 0.3)
        world.arrive()
        assert threshold_of(world, detector) == 0.3
        assert world.rows("SELECT * FROM choice_notice") == []


@pytest.mark.parametrize("accepted_first", [True, False])
def test_a_refused_threshold_gives_the_detector_back_the_one_before(
    tmp_path: Path, *, accepted_first: bool
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = world.detector()
        if accepted_first:
            world.service.set_detection_threshold(EXPERT, DetectorId(detector), 0.3)
        world.arrive()
        world.service.set_detection_threshold(EXPERT, DetectorId(detector), 0.4)
        world.arrive(Verdict.NOT_COUNTED)
        assert threshold_of(world, detector) == (0.3 if accepted_first else None)


@pytest.mark.parametrize("times", [("set", "set"), ("clear",)])
def test_a_comparison_that_changes_nothing_records_nothing(
    tmp_path: Path, times: tuple[str, ...]
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector, _ = species_in_use(world)
        compared = accepted_species_model(world, detector, "SpeciesNet compared")
        for action in times:
            world.service.set_comparison_model(EXPERT, compared if action == "set" else None)
        expected = 1 if "set" in times else 0
        assert _records(world, "ComparisonModel link of the species job") == expected


def test_a_compared_model_that_became_current_leaves_the_slot_empty_for_good(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector, species = species_in_use(world)
        compared = accepted_species_model(world, detector, "SpeciesNet compared")
        world.service.post_choice_notice(EXPERT, SPECIES)
        world.service.set_comparison_model(EXPERT, compared)
        world.service.set_current_model(EXPERT, SPECIES, compared, warning_confirmed=False)
        world.service.set_current_model(EXPERT, SPECIES, species, warning_confirmed=False)
        world.service.set_comparison_model(EXPERT, None)
        assert comparison_of(world) is None
        assert world.column(compared, "state") == ModelState.SUPERSEDED.value


@pytest.mark.parametrize("value", [0.04, 1.01, math.nan])
def test_a_threshold_outside_the_kept_scores_is_refused(tmp_path: Path, value: float) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = world.detector()
        with pytest.raises(InvalidInputError):
            world.service.set_detection_threshold(EXPERT, DetectorId(detector), value)
        assert threshold_of(world, detector) is None


@pytest.mark.parametrize("value", [0.05, 1.0])
def test_the_bounds_of_the_kept_scores_are_thresholds(tmp_path: Path, value: float) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = world.detector()
        world.service.set_detection_threshold(EXPERT, DetectorId(detector), value)
        assert threshold_of(world, detector) == value


def test_confirming_the_threshold_in_force_still_records_who_confirmed_it(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = world.detector()
        for _ in range(2):
            world.service.set_detection_threshold(EXPERT, DetectorId(detector), 0.3)
        assert _records(world, "Detector threshold") == 2


def test_a_classifier_has_no_threshold(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        _, species = species_in_use(world)
        with pytest.raises(UnknownIdentifierError):
            world.service.set_detection_threshold(EXPERT, DetectorId(species), 0.3)


def test_the_experts_own_choices_are_never_refused_as_those_of_another(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector, species = species_in_use(world)
        first = accepted_species_model(world, detector, "SpeciesNet first")
        second = accepted_species_model(world, detector, "SpeciesNet second")
        world.service.post_choice_notice(EXPERT, SPECIES)
        for compared, threshold, current in [(first, 0.3, species), (second, 0.4, first)]:
            world.service.set_comparison_model(EXPERT, compared)
            world.service.set_detection_threshold(EXPERT, DetectorId(detector), threshold)
            world.service.set_current_model(EXPERT, SPECIES, current, warning_confirmed=False)
        assert current_of(world, SPECIES) == first
        assert comparison_of(world) == second
        assert threshold_of(world, detector) == 0.4


@pytest.mark.parametrize(
    ("decision", "state"),
    [("acceptance", ModelState.ACCEPTED), ("rejection", ModelState.REJECTED)],
)
def test_a_refused_choice_gives_a_model_back_the_state_that_its_review_gave(
    tmp_path: Path, decision: str, state: ModelState
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = world.detector()
        world.write("model_decision", id=str(detector), model=str(detector))
        world.write(decision, id=str(detector))
        world.set_state(detector, ModelState.ACCEPTED)
        world.arrive()
        world.service.set_current_model(EXPERT, OBSERVATION_TYPE, detector, warning_confirmed=False)
        (choice,) = (
            record
            for record in world.outbox.waiting.records()
            if record.type == RecordType.CURRENT_MODEL
        )
        # The handler alone hears the refusal: no record of the test gives the model's state, so
        # a replay would leave the model Registered (C52 of D-1079).
        refused = arrival(choice, 9, Verdict.NOT_COUNTED)
        with world.own.transaction():
            SettingRecorded(world.own, CURRENT_MODELS).handle(refused.record, refused.key)
        assert world.column(detector, "state") == state.value


def test_a_detector_without_a_default_needs_a_typed_threshold_before_it_is_used(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        large = world.detector("MegaDetector large", size=_LARGE)
        choose = world.service.set_current_model
        with pytest.raises(InvalidInputError):
            choose(EXPERT, OBSERVATION_TYPE, large, warning_confirmed=False)
        thresholded(world, large)
        choose(EXPERT, OBSERVATION_TYPE, large, warning_confirmed=False)
        assert current_of(world, OBSERVATION_TYPE) == large
