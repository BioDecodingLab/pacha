"""The rules of the five commands of UC-27 and UC-28, through the service and the subscriber.

Each test arranges a world of its own, acts once through the service, lets the records arrive
when the rule depends on it, and reads the module's file (C18 of D-1066).
"""

import json
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Final

import pytest

from pacha.models.errors import (
    DetectorBoxesInUse,
    ModelAlreadyRegistered,
    ModelInUse,
    ModelStateKeepsWeights,
    ModelWeightsInUse,
    NoRoomForModelWeights,
    WeightsAlreadyDeleted,
)
from pacha.models.records import RecordType, refresh_model
from pacha.shared_kernel.dtos import CategoryMapping, DeclaredTraining
from pacha.shared_kernel.enumerations import ModelState, ModelUseKind, RunKind, TrainingAnswer
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import DatasetVersionId, FieldValueId, ModelId, StationId
from pacha.shared_kernel.records import Verdict
from tests.support.models import (
    EXPERT,
    NO_SPECIES,
    PERSON,
    PRACTITIONER,
    VEHICLE,
    ModelsWorld,
    declaration,
)

VALLE_2025 = DatasetVersionId(uuid.UUID(int=61))
ALT02 = StationId(uuid.UUID(int=72))


def _removed(world: ModelsWorld, model: ModelId) -> bool:
    return bool(world.rows("SELECT 1 FROM model_removal WHERE model = ? AND counted", str(model)))


def _rejected(world: ModelsWorld) -> ModelId:
    model = world.detector()
    world.set_state(model, ModelState.REJECTED)
    return model


def test_a_classifier_reads_the_boxes_of_its_detector_and_maps_every_label(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = world.detector()
        classifier = world.classifier(detector)
        readers = world.rows("SELECT reads_detector FROM classifier WHERE id = ?", str(classifier))
        mapping = json.loads(str(world.column(classifier, "mapped_value")))
    assert readers == [(str(detector),)]
    assert mapping == {"animal": str(NO_SPECIES)}


@pytest.mark.parametrize(
    ("answer", "learned", "stations"),
    [
        (TrainingAnswer.LEARNED_FROM_ORGANISATION_PHOTOS, 1, [str(ALT02)]),
        (TrainingAnswer.NOBODY_KNOWS, None, []),
    ],
)
def test_the_model_keeps_the_declaration_of_its_training(
    tmp_path: Path, answer: TrainingAnswer, learned: int | None, stations: list[str]
) -> None:
    named = frozenset({ALT02}) if learned else frozenset()
    version = VALLE_2025 if learned else None
    training = DeclaredTraining(training_answer=answer, dataset_version=version, stations=named)
    with ModelsWorld.open(tmp_path) as world:
        model = world.import_model(declaration("Lab-Valle", training=training))
        kept = world.column(model, "learned_from_own_photos")
        seen = json.loads(str(world.column(model, "stations_may_have_seen")))
    assert kept == learned
    assert seen == stations


def test_weights_as_large_as_the_free_room_fit(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.room.free = 280.0
        world.detector()
    assert len(world.source.stored) == 1


def test_weights_larger_than_the_free_room_are_refused(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.room.free = 279.9
        with pytest.raises(NoRoomForModelWeights):
            world.detector()
    assert not world.source.stored


def test_a_removed_model_frees_its_name_once_the_removal_counts(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        model = world.detector()
        world.service.delete_model(PRACTITIONER, model)
        with pytest.raises(ModelAlreadyRegistered):
            world.detector()
        world.arrive()
        again = world.detector()
    assert again != model


# Each size of a model is a model of its own, imported and deleted on its own (D-818), so only the
# same name, version and size make a second import a duplicate (UC-28 E2).
@pytest.mark.parametrize(
    ("version", "size"),
    [("v6", "MDV6-mit-yolov9-e"), ("v5a", "MDV6-mit-yolov9-c")],
    ids=["another size", "another version"],
)
def test_the_same_name_in_another_version_or_size_is_a_new_model(
    tmp_path: Path, version: str, size: str
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        first = world.detector()
        second = world.import_model(declaration("MegaDetector", version=version, size=size))
        models = set(world.rows("SELECT version, model_size FROM model"))
    assert second != first
    assert models == {("v6", "MDV6-mit-yolov9-c"), (version, size)}


def test_a_removal_refused_on_arrival_keeps_the_model_and_its_file(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        model = world.detector()
        world.arrive()
        world.service.delete_model(PRACTITIONER, model)
        waiting = _removed(world, model)
        world.arrive(Verdict.NOT_COUNTED)
        rows = world.rows("SELECT 1 FROM model_removal")
        retired = world.column(model, "weights_retired")
    assert not waiting
    assert not rows
    assert retired == 0
    assert model in world.cloud.files


def test_a_new_mapping_supersedes_the_model_record_and_a_refused_one_falls_back(
    tmp_path: Path,
) -> None:
    change = {CategoryMapping(model_category="vehicle", mapped_value=PERSON)}
    with ModelsWorld.open(tmp_path) as world:
        model = world.detector()
        world.arrive()
        world.service.update_category_mappings(PRACTITIONER, model, change)
        changed = json.loads(str(world.column(model, "mapped_value")))["vehicle"]
        world.arrive(Verdict.NOT_COUNTED)
        restored = json.loads(str(world.column(model, "mapped_value")))["vehicle"]
        first, second = world.outbox.waiting.made
    assert changed == str(PERSON)
    assert restored != str(PERSON)
    assert second.type == RecordType.MODEL
    assert second.superseded_record == first.identifier


@pytest.mark.parametrize("state", [ModelState.REGISTERED, ModelState.ACCEPTED, ModelState.CURRENT])
def test_a_model_in_use_keeps_its_weights(tmp_path: Path, state: ModelState) -> None:
    with ModelsWorld.open(tmp_path) as world:
        model = world.detector()
        world.set_state(model, state)
        with pytest.raises(ModelStateKeepsWeights):
            world.service.delete_model_weights(EXPERT, model)


# A row of a test names the model it arranges with this mark, since the model exists only once the
# test imports it.
_IT: Final = "<the model>"
Rows = tuple[tuple[str, dict[str, object]], ...]


def _arrange(world: ModelsWorld, model: ModelId, rows: Rows) -> None:
    for table, columns in rows:
        world.write(
            table,
            **{name: str(model) if value == _IT else value for name, value in columns.items()},
        )


def _inference_run(state: str) -> Rows:
    run: dict[str, object] = {"id": "run-7", "state": state}
    return (("inference_run", run), ("model_use", {"inference_run": "run-7", "model": _IT}))


@pytest.mark.parametrize(
    ("kind", "rows"),
    [
        (ModelUseKind.EVALUATION, (("evaluation", {"model": _IT, "state": "Finished"}),)),
        (ModelUseKind.EVALUATION, (("evaluation", {"model_in_use": _IT, "state": "Finished"}),)),
        (ModelUseKind.EVALUATION, (("evaluation", {"detector_in_use": _IT, "state": "Failed"}),)),
        (ModelUseKind.RUN, _inference_run("Finished")),
        (
            ModelUseKind.ACCEPTANCE,
            (
                ("model_decision", {"id": "decision-3", "model": _IT}),
                ("acceptance", {"id": "decision-3"}),
            ),
        ),
        (ModelUseKind.CURRENT_MODEL_OF_JOB, (("job_setting", {"current_model": _IT}),)),
        (
            ModelUseKind.BASE_OF_CONFIGURED_RUN,
            (("training_run", {"base_model": _IT, "state": "Finished"}),),
        ),
    ],
    ids=["evaluated", "model in use", "detector in use", "run", "accepted", "current", "base"],
)
def test_work_that_used_a_model_keeps_it_and_names_the_use(
    tmp_path: Path, kind: ModelUseKind, rows: Rows
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        model = world.detector()
        _arrange(world, model, rows)
        with pytest.raises(ModelInUse, match=rf"in use: {kind}$"):
            world.service.delete_model(PRACTITIONER, model)
        removals = world.rows("SELECT 1 FROM model_removal")
    assert not removals


# A rejection needs only a Registered model (reject_model P3), so an expert may reject a model
# imported by mistake before any evaluation. Only an acceptance keeps a model (UC-28 E9).
def test_a_model_rejected_before_any_work_is_deleted(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        model = _rejected(world)
        world.write("model_decision", id="decision-4", model=str(model))
        world.write("rejection", id="decision-4")
        world.service.delete_model(PRACTITIONER, model)
        removed = _removed(world, model)
    assert removed


def test_the_model_that_a_finished_run_made_is_deleted_and_the_run_stays(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        model = world.detector()
        world.write("training_run", id="run-19", model=str(model), state="Finished")
        world.service.delete_model(PRACTITIONER, model)
        removed = _removed(world, model)
        run = world.rows("SELECT state, model FROM training_run WHERE id = 'run-19'")
    assert removed
    assert run == [("Finished", str(model))]


def test_a_detector_is_free_once_the_classifier_that_reads_it_is_removed(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        detector = world.detector()
        classifier = world.classifier(detector)
        with pytest.raises(ModelInUse, match=r"in use: DetectorOfClassifier$"):
            world.service.delete_model(PRACTITIONER, detector)
        world.service.delete_model(PRACTITIONER, classifier)
        world.service.delete_model(PRACTITIONER, detector)
        removed = _removed(world, detector)
    assert removed


def _superseded_with(world: ModelsWorld, rows: Rows) -> ModelId:
    model = world.detector()
    world.set_state(model, ModelState.SUPERSEDED)
    _arrange(world, model, rows)
    return model


@pytest.mark.parametrize(
    ("kind", "rows"),
    [
        (RunKind.INFERENCE_RUN, _inference_run("Queued")),
        (RunKind.INFERENCE_RUN, _inference_run("Out on an HPC")),
        (RunKind.EVALUATION, (("evaluation", {"model": _IT, "state": "Out on an HPC"}),)),
        (RunKind.EVALUATION, (("evaluation", {"model_in_use": _IT, "state": "Running"}),)),
        (RunKind.EVALUATION, (("evaluation", {"detector_in_use": _IT, "state": "Queued"}),)),
        (
            RunKind.CONFIGURED_TRAINING_RUN,
            (("training_run", {"base_model": _IT, "state": "Configured"}),),
        ),
        (RunKind.TRAINING_RUN, (("training_run", {"base_model": _IT, "state": "Interrupted"}),)),
        (RunKind.TRAINING_RUN, (("training_run", {"model": _IT, "state": "Running"}),)),
    ],
    ids=[
        "inference queued",
        "inference on an HPC",
        "evaluation on an HPC",
        "evaluation of a classifier",
        "evaluation through its detector",
        "configured base",
        "interrupted base",
        "running run of the model",
    ],
)
def test_a_run_that_has_not_ended_needs_the_weights(
    tmp_path: Path, kind: RunKind, rows: Rows
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        model = _superseded_with(world, rows)
        with pytest.raises(ModelWeightsInUse, match=rf"weights: {kind}$"):
            world.service.delete_model_weights(EXPERT, model)


@pytest.mark.parametrize(
    "rows",
    [
        _inference_run("Finished"),
        _inference_run("Failed"),
        (("evaluation", {"model": _IT, "state": "Finished"}),),
        (("evaluation", {"model_in_use": _IT, "state": "Failed"}),),
        (("evaluation", {"detector_in_use": _IT, "state": "Failed"}),),
        (("training_run", {"base_model": _IT, "state": "Finished"}),),
        (("training_run", {"base_model": _IT, "state": "Failed"}),),
        (("training_run", {"model": _IT, "state": "Finished"}),),
    ],
    ids=[
        "inference finished",
        "inference failed",
        "evaluation finished",
        "evaluation of a classifier failed",
        "evaluation through its detector failed",
        "base finished",
        "base failed",
        "run of the model finished",
    ],
)
def test_a_run_that_ended_leaves_the_weights_free(tmp_path: Path, rows: Rows) -> None:
    with ModelsWorld.open(tmp_path) as world:
        model = _superseded_with(world, rows)
        world.service.delete_model_weights(EXPERT, model)
        waiting = world.rows("SELECT model FROM weights_deletion")
    assert waiting == [(str(model),)]


@pytest.mark.parametrize("state", [ModelState.CURRENT, ModelState.ACCEPTED])
def test_a_species_model_in_use_keeps_the_weights_of_its_detector(
    tmp_path: Path, state: ModelState
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = world.detector()
        classifier = world.classifier(detector)
        world.set_state(detector, ModelState.SUPERSEDED)
        world.set_state(classifier, state)
        with pytest.raises(DetectorBoxesInUse, match=rf"detector: {classifier}$"):
            world.service.delete_model_weights(EXPERT, detector)


@pytest.mark.parametrize(
    "state", [ModelState.REGISTERED, ModelState.REJECTED, ModelState.SUPERSEDED]
)
def test_a_species_model_out_of_use_leaves_the_weights_of_its_detector_free(
    tmp_path: Path, state: ModelState
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = world.detector()
        classifier = world.classifier(detector)
        world.set_state(detector, ModelState.SUPERSEDED)
        world.set_state(classifier, state)
        world.service.delete_model_weights(EXPERT, detector)
        waiting = world.rows("SELECT model FROM weights_deletion")
    assert waiting == [(str(detector),)]


def test_a_removed_species_model_leaves_the_weights_of_its_detector_free(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        detector = world.detector()
        classifier = world.classifier(detector)
        world.set_state(classifier, ModelState.CURRENT)
        world.service.delete_model(PRACTITIONER, classifier)
        world.set_state(detector, ModelState.SUPERSEDED)
        world.service.delete_model_weights(EXPERT, detector)
        retired = world.column(detector, "weights_retired")
    assert retired == 1


def test_a_waiting_deletion_refuses_a_second_and_a_refused_one_allows_it(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        model = _rejected(world)
        world.arrive()
        world.service.delete_model_weights(EXPERT, model)
        with pytest.raises(WeightsAlreadyDeleted):
            world.service.delete_model_weights(PRACTITIONER, model)
        world.arrive(Verdict.NOT_COUNTED)
        # No record of this test rejects the model, so the replay leaves the rejection out.
        world.set_state(model, ModelState.REJECTED)
        world.service.delete_model_weights(PRACTITIONER, model)
        world.arrive()
        retired = world.column(model, "weights_retired")
    assert retired == 1


def test_the_file_waits_for_an_account_that_may_delete_it(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        model = _rejected(world)
        world.service.delete_model_weights(EXPERT, model)
        world.arrive()
        world.service.delete_retired_weight_files(EXPERT)
        kept = model in world.cloud.files
        world.service.delete_retired_weight_files(PRACTITIONER)
        world.arrive()
        world.service.delete_retired_weight_files(PRACTITIONER)
        gone = world.rows("SELECT model, deleted_by, space_freed FROM file_deleted_for_good")
    assert kept
    assert world.cloud.removed == [model]
    # The record keeps the 280,000,000 bytes that the listing held before the file went (D-895).
    assert gone == [(str(model), str(PRACTITIONER), 280_000_000)]


def test_a_record_handed_twice_leaves_the_same_rows(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        model = _rejected(world)
        world.service.delete_model_weights(EXPERT, model)
        before = world.snapshot()
        world.outbox.bus.hand_on_waiting(world.outbox.waiting.records())
        after = world.snapshot()
    assert before == after


def test_a_detector_refused_on_arrival_leaves_no_row_and_frees_its_name(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        model = world.detector()
        world.arrive(Verdict.NOT_COUNTED)
        left = world.rows("SELECT id FROM model UNION ALL SELECT id FROM detector")
        again = world.detector()
    assert not left
    assert again != model


def test_a_classifier_refused_on_arrival_no_longer_reads_its_detector(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = world.detector()
        world.arrive()
        world.classifier(detector)
        world.arrive(Verdict.NOT_COUNTED)
        left = world.rows("SELECT id FROM model UNION ALL SELECT id FROM classifier")
        world.service.delete_model(PRACTITIONER, detector)
    assert left == [(str(detector),)]


def test_a_refused_record_of_a_file_removed_for_good_drops_its_row(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        model = _rejected(world)
        world.service.delete_model_weights(PRACTITIONER, model)
        world.arrive()
        world.service.delete_retired_weight_files(PRACTITIONER)
        kept = world.rows("SELECT model FROM file_deleted_for_good")
        world.arrive(Verdict.NOT_COUNTED)
        gone = world.rows("SELECT model FROM file_deleted_for_good")
    assert kept == [(str(model),)]
    assert not gone


def test_the_removal_supersedes_the_latest_record_of_the_model(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        model = world.detector()
        world.service.delete_model(PRACTITIONER, model)
        imported, removal = world.outbox.waiting.made
    assert removal.type == RecordType.MODEL_REMOVAL
    assert removal.superseded_record == imported.identifier


def _give_the_older_record_the_larger_identifier(
    world: ModelsWorld, model: ModelId, *, same_time: bool
) -> None:
    older, newer = world.rows(
        "SELECT record, recorded_at FROM model_record WHERE model = ? ORDER BY recorded_at",
        str(model),
    )
    with world.own.transaction() as connection:
        largest, smallest = uuid.UUID(int=2**128 - 1), uuid.UUID(int=1)
        update = "UPDATE model_record SET record = ? WHERE record = ?"
        connection.execute(update, (str(largest), older[0]))
        connection.execute(update, (str(smallest), newer[0]))
        if same_time:
            connection.execute("UPDATE model_record SET recorded_at = ?", (older[1],))
        refresh_model(connection, model)


@pytest.mark.parametrize(("times", "vehicle"), [("apart", PERSON), ("equal", VEHICLE)])
def test_the_latest_record_by_time_wins_and_the_identifier_breaks_a_tie(
    tmp_path: Path, times: str, vehicle: FieldValueId
) -> None:
    change = {CategoryMapping(model_category="vehicle", mapped_value=PERSON)}
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        model = world.detector()
        world.service.update_category_mappings(PRACTITIONER, model, change)
        _give_the_older_record_the_larger_identifier(world, model, same_time=times == "equal")
        mapped = json.loads(str(world.column(model, "mapped_value")))["vehicle"]
    assert mapped == str(vehicle)


@pytest.mark.parametrize(
    ("source", "weights_file", "public"),
    [("https://models.example.org", None, 1), (None, "lab-valle.onnx", 0)],
)
def test_only_a_model_from_a_public_source_counts_as_public(
    tmp_path: Path, source: str | None, weights_file: str | None, public: int
) -> None:
    named = declaration("Lab-Valle", public_source=source, weights_file=weights_file)
    with ModelsWorld.open(tmp_path) as world:
        model = world.import_model(named)
        imported_public = world.column(model, "imported_public")
    assert imported_public == public


NO_SUCH_MODEL: Final = ModelId(uuid.UUID(int=0x404))


def _delete(world: ModelsWorld) -> None:
    world.service.delete_model(PRACTITIONER, NO_SUCH_MODEL)


def _map(world: ModelsWorld) -> None:
    world.service.update_category_mappings(PRACTITIONER, NO_SUCH_MODEL, set())


def _delete_weights(world: ModelsWorld) -> None:
    world.service.delete_model_weights(EXPERT, NO_SUCH_MODEL)


@pytest.mark.parametrize("act", [_delete, _map, _delete_weights])
def test_a_model_that_the_store_lacks_names_nothing(
    tmp_path: Path, act: Callable[[ModelsWorld], None]
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.detector()
        before = world.snapshot()

        with pytest.raises(UnknownIdentifierError):
            act(world)

        assert world.snapshot() == before
