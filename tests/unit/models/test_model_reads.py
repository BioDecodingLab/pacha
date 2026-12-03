"""The rules that shape what the screens read of a model to import (UC-28, UC-29 V2.1).

Each test arranges a world of its own, reads through the service and checks one rule. The
queries change nothing, which the contract tests of each operation already check (C18 of D-1066).
"""

import uuid
from pathlib import Path

import pytest

from pacha.models.errors import ModelInUse
from pacha.shared_kernel.dtos import (
    CategoryMapping,
    DeclaredTraining,
    DownloadOutcome,
    HardwareNeed,
    ModelSummary,
)
from pacha.shared_kernel.enumerations import (
    DownloadFault,
    Hardware,
    LicenceRestriction,
    ModelKind,
    ModelState,
    ModelUseKind,
    TrainingAnswer,
    ValidationFailureReason,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    DatasetVersionId,
    DetectorId,
    ModelId,
    ObservationFieldId,
    StationId,
)
from tests.support.model_reads import DAY, LARGE_SIZE, to_import, uses_scene
from tests.support.models import (
    ANIMAL,
    DETECTOR_MAPPING,
    MB,
    NO_SPECIES,
    OBSERVATION_TYPE,
    PERSON,
    PRACTITIONER,
    SPECIES,
    VEHICLE,
    ModelsWorld,
    declaration,
)

NO_SUCH_FIELD = ObservationFieldId(uuid.UUID(int=999))
VALLE_2025 = DatasetVersionId(uuid.UUID(int=61))
ALT02 = StationId(uuid.UUID(int=72))


def _summary(
    world: ModelsWorld, name: str = "MegaDetector", size: str = "MDV6-mit-yolov9-c"
) -> ModelSummary:
    return world.service.get_model_summary(PRACTITIONER, name, "v6", size)


def test_a_detector_summary_carries_the_default_threshold_of_its_compact_size(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.detector()
        assert _summary(world).detection_threshold == 0.2


def test_another_size_of_the_detector_carries_no_threshold_until_an_expert_sets_one(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.detector("MegaDetector", size=LARGE_SIZE)
        assert _summary(world, size=LARGE_SIZE).detection_threshold is None


def test_the_threshold_that_an_expert_set_replaces_the_default(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        model = world.detector()
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE detector SET detection_threshold = 0.35 WHERE id = ?", (str(model),)
            )
        assert _summary(world).detection_threshold == 0.35


def test_a_classifier_summary_carries_no_threshold_whatever_its_name(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = world.detector("MegaDetector", size=LARGE_SIZE)
        world.classifier(detector, name="MegaDetector")
        assert _summary(world).detection_threshold is None


def test_a_summary_names_the_registration_date_and_keeps_it_after_a_mapping_change(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        model = world.detector()
        registered = world.clock.now().date()
        world.clock.advance(DAY * 40)
        world.service.update_category_mappings(
            PRACTITIONER,
            model,
            {CategoryMapping(model_category="animal", mapped_value=PERSON)},
        )
        assert _summary(world).registered_on == registered


def test_a_summary_lists_the_mapping_by_category_name(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.detector()
        found = _summary(world).mapping
        assert [line.model_category for line in found] == ["animal", "person", "vehicle"]
        assert {line.mapped_value for line in found} == {ANIMAL, PERSON, VEHICLE}


@pytest.mark.parametrize(
    ("training", "answer", "version", "stations"),
    [
        (
            DeclaredTraining(
                training_answer=TrainingAnswer.LEARNED_FROM_ORGANISATION_PHOTOS,
                dataset_version=VALLE_2025,
                stations=frozenset({ALT02}),
            ),
            TrainingAnswer.LEARNED_FROM_ORGANISATION_PHOTOS,
            VALLE_2025,
            frozenset({ALT02}),
        ),
        (
            DeclaredTraining(
                training_answer=TrainingAnswer.NOBODY_KNOWS,
                dataset_version=None,
                stations=frozenset(),
            ),
            TrainingAnswer.NOBODY_KNOWS,
            None,
            frozenset(),
        ),
    ],
)
def test_a_summary_gives_back_what_the_practitioner_declared_about_the_training(
    tmp_path: Path,
    training: DeclaredTraining,
    answer: TrainingAnswer,
    version: DatasetVersionId | None,
    stations: frozenset[StationId],
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.import_model(declaration("MegaDetector", training=training))
        declared = _summary(world).declared_training
        assert (declared.training_answer, declared.dataset_version, declared.stations) == (
            answer,
            version,
            stations,
        )


def test_a_training_run_can_start_only_from_a_model_with_an_architecture(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        model = world.detector()
        assert not _summary(world).training_can_start
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE model SET architecture = 'EfficientNetV2-S' WHERE id = ?", (str(model),)
            )
        assert _summary(world).training_can_start


def test_a_summary_reads_the_model_of_its_own_size_and_no_other(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        compact = world.detector()
        large = world.detector("MegaDetector", size=LARGE_SIZE)
        assert _summary(world).model == compact
        assert _summary(world, size=LARGE_SIZE).model == large


def test_a_summary_of_a_name_nobody_registered_is_unknown(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.detector()
        with pytest.raises(UnknownIdentifierError):
            _summary(world, name="SpeciesNet")


def test_a_removed_model_has_no_summary_and_a_registered_name_may_return(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        first = world.detector()
        world.service.delete_model(PRACTITIONER, first)
        with pytest.raises(UnknownIdentifierError):
            _summary(world)
        second = world.detector()
        assert _summary(world).model == second


def test_a_removal_shows_the_size_of_the_weights_after_their_file_left(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        world.source.sizes["MegaDetector"] = 610 * MB
        model = world.detector("MegaDetector", size=LARGE_SIZE)
        world.service.delete_model(PRACTITIONER, model)
        removal = world.service.get_model_removal(PRACTITIONER, model)
        # The file left at once, and the listing reads 0 from then on (D-895).
        assert world.cloud.removed == [model]
        assert world.cloud.file_size(model) == 0
        assert (removal.model_name, removal.model_size) == ("MegaDetector", LARGE_SIZE)
        assert removal.weights_size == 610.0


def test_a_removal_that_leaves_the_file_shows_the_size_that_the_listing_holds(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        world.cloud.deleters.clear()
        world.source.sizes["MegaDetector"] = 610 * MB
        model = world.detector("MegaDetector", size=LARGE_SIZE)
        world.service.delete_model(PRACTITIONER, model)
        removal = world.service.get_model_removal(PRACTITIONER, model)
        assert not world.cloud.removed
        assert removal.weights_size == 610.0


def test_a_removal_shows_the_size_that_another_computer_kept_when_it_deleted_the_file(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        world.cloud.deleters.clear()
        world.source.sizes["MegaDetector"] = 610 * MB
        model = world.detector("MegaDetector", size=LARGE_SIZE)
        world.service.delete_model(PRACTITIONER, model)
        # Another computer's account deletes the file, and its record reaches this computer.
        world.cloud.remove_file(model)
        world.write(
            "file_deleted_for_good", id=str(uuid.uuid4()), model=str(model), space_freed=610_000_000
        )
        assert world.service.get_model_removal(PRACTITIONER, model).weights_size == 610.0


def test_two_records_of_a_deleted_file_give_the_size_of_the_first(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        world.cloud.deleters.clear()
        model = world.detector("MegaDetector", size=LARGE_SIZE)
        world.service.delete_model(PRACTITIONER, model)
        # Two computers may each write such a record. Every computer picks the first by its
        # time, whatever the order of arrival, so all show one size (D-371, D-1091).
        for made_at, size in (("2026-11-02T10:00:00Z", 0), ("2026-11-01T10:00:00Z", 610_000_000)):
            world.write(
                "file_deleted_for_good",
                id=str(uuid.uuid4()),
                model=str(model),
                deleted_at=made_at,
                space_freed=size,
            )
        assert world.service.get_model_removal(PRACTITIONER, model).weights_size == 610.0


def test_a_removal_that_has_not_arrived_is_no_removal_yet(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        model = world.detector()
        world.service.delete_model(PRACTITIONER, model)
        with pytest.raises(UnknownIdentifierError):
            world.service.get_model_removal(PRACTITIONER, model)
        world.arrive()
        assert world.service.get_model_removal(PRACTITIONER, model).model_name == "MegaDetector"


def test_a_model_that_was_never_deleted_has_no_removal_to_show(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        model = world.detector()
        with pytest.raises(UnknownIdentifierError):
            world.service.get_model_removal(PRACTITIONER, model)


def test_the_mapping_of_a_model_reads_in_the_order_of_its_category_names(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        model = world.detector()
        found = world.service.list_category_mappings(PRACTITIONER, model)
        assert found == sorted(found, key=lambda line: line.model_category)
        assert set(found) == set(DETECTOR_MAPPING)


def test_the_mapping_shows_the_change_that_superseded_the_first_record(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        model = world.detector()
        world.clock.advance(DAY)
        world.service.update_category_mappings(
            PRACTITIONER,
            model,
            {CategoryMapping(model_category="vehicle", mapped_value=NO_SPECIES)},
        )
        shown = {
            line.model_category: line.mapped_value
            for line in world.service.list_category_mappings(PRACTITIONER, model)
        }
        assert shown["vehicle"] == NO_SPECIES


def test_a_model_that_does_not_exist_has_no_mapping_to_list(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world, pytest.raises(UnknownIdentifierError):
        world.service.list_category_mappings(PRACTITIONER, ModelId(uuid.uuid4()))


def test_each_kind_of_use_names_its_own_identifier_and_the_oldest_comes_first(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        scene = uses_scene(world)
        assert world.service.list_model_uses(PRACTITIONER, scene.detector) == scene.expected


def test_a_run_that_used_the_model_in_two_roles_is_one_use(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        scene = uses_scene(world)
        uses = world.service.list_model_uses(PRACTITIONER, scene.detector)
        assert [use.use_kind for use in uses].count(ModelUseKind.RUN) == 1


def test_a_run_that_waits_began_at_its_latest_record(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        model = world.detector()
        run, waited = uuid.uuid4(), world.clock.now() + DAY
        world.write(
            "inference_run",
            id=str(run),
            state="Queued",
            recorded_at=to_column(waited),
            record=str(uuid.uuid4()),
        )
        world.write(
            "model_use",
            id=str(uuid.uuid4()),
            role="current",
            inference_run=str(run),
            model=str(model),
        )
        (use,) = world.service.list_model_uses(PRACTITIONER, model)
        assert (use.use_kind, use.since) == (ModelUseKind.RUN, waited)


def test_the_model_that_a_run_made_is_no_use_of_it(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        model = world.detector()
        world.write("training_run", id=str(uuid.uuid4()), model=str(model), state="Finished")
        assert world.service.list_model_uses(PRACTITIONER, model) == []


def test_a_run_that_took_the_model_as_its_base_is_a_use_in_any_state(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        model = world.detector()
        since = world.clock.now() + DAY
        run = uuid.uuid4()
        world.write(
            "training_run",
            id=str(run),
            base_model=str(model),
            state="Finished",
            configured_at=to_column(since),
        )
        (use,) = world.service.list_model_uses(PRACTITIONER, model)
        assert (use.use_kind, use.training_run, use.since) == (
            ModelUseKind.BASE_OF_CONFIGURED_RUN,
            run,
            since,
        )


def test_uses_that_began_together_come_by_kind_and_then_by_identifier(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        model = world.detector()
        at = to_column(world.clock.now() + DAY)
        first, second = uuid.UUID(int=1), uuid.UUID(int=2)
        for run in (second, first):
            world.write(
                "training_run",
                id=str(run),
                base_model=str(model),
                state="Finished",
                configured_at=at,
            )
        world.write(
            "evaluation", id=str(uuid.uuid4()), model=str(model), state="Finished", ran_at=at
        )
        world.write(
            "job_setting",
            id=str(uuid.uuid4()),
            job=str(OBSERVATION_TYPE),
            current_model=str(model),
            current_since=at,
        )
        uses = world.service.list_model_uses(PRACTITIONER, model)
        assert [(use.use_kind, use.training_run) for use in uses] == [
            (ModelUseKind.BASE_OF_CONFIGURED_RUN, first),
            (ModelUseKind.BASE_OF_CONFIGURED_RUN, second),
            (ModelUseKind.CURRENT_MODEL_OF_JOB, None),
            (ModelUseKind.EVALUATION, None),
        ]


def test_a_classifier_that_was_removed_is_no_longer_a_use_of_its_detector(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        detector = world.detector()
        classifier = world.classifier(detector)
        assert len(world.service.list_model_uses(PRACTITIONER, detector)) == 1
        world.service.delete_model(PRACTITIONER, classifier)
        assert world.service.list_model_uses(PRACTITIONER, detector) == []


def test_a_use_whose_row_holds_no_time_is_a_fault_of_the_task_that_wrote_it(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        model = world.detector()
        world.write(
            "job_setting", id=str(uuid.uuid4()), job=str(OBSERVATION_TYPE), current_model=str(model)
        )
        with pytest.raises(ValueError, match="holds no time"):
            world.service.list_model_uses(PRACTITIONER, model)


def test_a_model_that_does_not_exist_has_no_uses_to_list(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world, pytest.raises(UnknownIdentifierError):
        world.service.list_model_uses(PRACTITIONER, ModelId(uuid.uuid4()))


def test_the_uses_that_the_list_names_are_those_that_keep_the_model_from_deletion(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        scene = uses_scene(world)
        with pytest.raises(ModelInUse):
            world.service.delete_model(PRACTITIONER, scene.detector)
        assert world.service.list_model_uses(PRACTITIONER, scene.detector)


def test_the_proposal_pairs_each_category_with_the_value_of_the_same_name(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.source.categories["Lab-Valle"] = ("Vehicle", "PERSON", "animal")
        found = world.service.list_proposed_category_mappings(
            PRACTITIONER, to_import("Lab-Valle"), OBSERVATION_TYPE
        )
        assert [(line.model_category, line.mapped_value) for line in found] == [
            ("Vehicle", VEHICLE),
            ("PERSON", PERSON),
            ("animal", ANIMAL),
        ]


def test_the_proposal_leaves_out_a_category_that_no_value_matches(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.source.categories["Lab-Valle"] = ("animal", "tapir")
        found = world.service.list_proposed_category_mappings(
            PRACTITIONER, to_import("Lab-Valle"), OBSERVATION_TYPE
        )
        assert [line.model_category for line in found] == ["animal"]


def test_a_category_that_the_source_names_twice_is_proposed_once(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.source.categories["Lab-Valle"] = ("animal", "person", "animal")
        found = world.service.list_proposed_category_mappings(
            PRACTITIONER, to_import("Lab-Valle"), OBSERVATION_TYPE
        )
        assert [line.model_category for line in found] == ["animal", "person"]


def test_the_unmatched_categories_keep_the_order_of_the_source(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.source.categories["Lab-Valle"] = ("tapir", "animal", "puma", "tapir")
        unmatched = world.service.list_unmatched_categories(
            PRACTITIONER, to_import("Lab-Valle"), OBSERVATION_TYPE
        )
        assert unmatched == ["tapir", "puma"]


def test_the_proposal_and_the_unmatched_categories_split_the_source_between_them(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.source.categories["Lab-Valle"] = ("tapir", "animal", "puma", "person")
        proposed = world.service.list_proposed_category_mappings(
            PRACTITIONER, to_import("Lab-Valle"), OBSERVATION_TYPE
        )
        unmatched = world.service.list_unmatched_categories(
            PRACTITIONER, to_import("Lab-Valle"), OBSERVATION_TYPE
        )
        assert {line.model_category for line in proposed} | set(unmatched) == {
            "tapir",
            "animal",
            "puma",
            "person",
        }
        assert not {line.model_category for line in proposed} & set(unmatched)


@pytest.mark.parametrize("reading", ["proposal", "unmatched"])
def test_a_field_that_the_organisation_lacks_has_no_values_to_match(
    tmp_path: Path, reading: str
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        ask = (
            world.service.list_proposed_category_mappings
            if reading == "proposal"
            else world.service.list_unmatched_categories
        )
        with pytest.raises(UnknownIdentifierError):
            ask(PRACTITIONER, to_import(), NO_SUCH_FIELD)


def test_a_file_that_is_no_model_fails_with_that_reason_and_no_category(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.source.broken.add("fotos_ladera")
        failures = world.service.list_validation_failures(
            PRACTITIONER, declaration("fotos_ladera", mapping=frozenset())
        )
        assert [(f.reason, f.model_category) for f in failures] == [
            (ValidationFailureReason.NOT_RUNNABLE_MODEL, None)
        ]


def test_a_model_fails_for_each_category_without_a_mapped_value_in_name_order(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        only_animal = frozenset({CategoryMapping(model_category="animal", mapped_value=ANIMAL)})
        failures = world.service.list_validation_failures(
            PRACTITIONER, declaration("MegaDetector", mapping=only_animal)
        )
        assert [(f.reason, f.model_category) for f in failures] == [
            (ValidationFailureReason.CATEGORY_UNMAPPED, "person"),
            (ValidationFailureReason.CATEGORY_UNMAPPED, "vehicle"),
        ]


def test_a_model_that_runs_and_maps_every_category_passes_validation(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        assert (
            world.service.list_validation_failures(PRACTITIONER, declaration("MegaDetector")) == []
        )


def test_validation_names_the_declared_job_when_the_organisation_lacks_it(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world, pytest.raises(UnknownIdentifierError):
        world.service.list_validation_failures(
            PRACTITIONER, declaration("MegaDetector", job=NO_SUCH_FIELD)
        )


def test_validation_refuses_a_detector_that_is_unknown_or_no_detector(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = world.detector()
        classifier = world.classifier(detector)
        unknown = declaration(
            "SpeciesNet",
            kind=ModelKind.CLASSIFIER,
            job=SPECIES,
            detector=DetectorId(uuid.uuid4()),
        )
        no_detector = declaration(
            "SpeciesNet", kind=ModelKind.CLASSIFIER, job=SPECIES, detector=DetectorId(classifier)
        )
        for declared in (unknown, no_detector):
            with pytest.raises(UnknownIdentifierError):
                world.service.list_validation_failures(PRACTITIONER, declared)


def test_validation_accepts_a_classifier_that_reads_a_registered_detector(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = world.detector()
        world.source.categories["SpeciesNet"] = ("animal",)
        declared = declaration(
            "SpeciesNet",
            kind=ModelKind.CLASSIFIER,
            job=SPECIES,
            detector=DetectorId(detector),
            mapping=frozenset({CategoryMapping(model_category="animal", mapped_value=NO_SPECIES)}),
        )
        assert world.service.list_validation_failures(PRACTITIONER, declared) == []


def test_the_room_for_the_weights_gives_their_size_and_the_free_room(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.source.sizes["SpeciesNet"] = 224 * MB
        world.room.free = 150 * MB
        room = world.service.get_weights_room(PRACTITIONER, to_import("SpeciesNet"))
        assert (room.weights_size, room.free_room) == (224.0, 150.0)


def test_the_outcome_of_a_download_comes_from_the_model_source(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        damaged = DownloadOutcome(
            download_fault=DownloadFault.FILE_DAMAGED, received=224.0, expected=224.0
        )
        world.source.downloads["SpeciesNet"] = damaged
        assert world.service.get_download_outcome(PRACTITIONER, to_import("SpeciesNet")) == damaged


def test_the_hardware_need_comes_from_the_port_of_this_computer(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        need = HardwareNeed(hardware=Hardware.HPC, slowdown=11.5)
        world.hardware.needs[LARGE_SIZE] = need
        assert world.service.get_hardware_need(PRACTITIONER, to_import(size=LARGE_SIZE)) == need
        assert world.service.get_hardware_need(PRACTITIONER, to_import()).slowdown == 1.0


@pytest.mark.parametrize(
    ("licence", "restrictions"),
    [
        ("MIT", set()),
        ("CC BY-NC 4.0", {LicenceRestriction.FORBIDS_COMMERCIAL_USE}),
        ("proprietary", {LicenceRestriction.FORBIDS_REDISTRIBUTION}),
        ("shared by a colleague", {LicenceRestriction.UNKNOWN}),
        ("", {LicenceRestriction.UNKNOWN}),
    ],
)
def test_a_licence_text_gives_the_restrictions_that_it_carries(
    tmp_path: Path, licence: str, restrictions: set[LicenceRestriction]
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        assert world.service.get_licence_restriction(PRACTITIONER, licence) == restrictions


def test_the_state_of_a_summary_follows_the_model_row(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        model = world.detector()
        assert _summary(world).state is ModelState.REGISTERED
        world.set_state(model, ModelState.ACCEPTED)
        assert _summary(world).state is ModelState.ACCEPTED
