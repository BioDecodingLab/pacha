"""Tests of the proposals that a species model's guesses become, and of when its model runs.

Each test arranges a current detector, its classifiers and an imported card in its own folder, has
the fake worker name the animals in the detector's boxes, and asserts on the job sheets and the
records (UC-33 V1, D-130, D-835, D-980).
"""

import json
import uuid
from pathlib import Path, PurePosixPath
from typing import Final

import pytest

from pacha.models.ports import SequenceFacts
from pacha.models.run_bodies import InferenceRunBody, ProposalBody
from pacha.models.store import ModelStore
from pacha.models.worker_messages import (
    BoxRanking,
    Detected,
    DetectedBox,
    Ended,
    JobOutcome,
    JobSheet,
    RankedCategory,
)
from pacha.shared_kernel.dtos import Box, CategoryMapping, InferenceRequest, RecomputeSettings
from pacha.shared_kernel.enumerations import InferenceRunState, ModelKind, ModelUseRole
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import (
    BatchId,
    DeploymentId,
    DetectorId,
    FieldValueId,
    ModelId,
    SequenceId,
)
from tests.support.inference import (
    EMPTY_SCOPE,
    current_detector,
    interrupt,
    only_run,
    regroup_first_sequence,
    request_over,
)
from tests.support.models import EXPERT, PRACTITIONER, SPECIES, ModelsWorld, declaration
from tests.support.result_scene import NOBODY
from tests.support.run_views import record_run, use_of

_MAZAMA: Final = FieldValueId(uuid.UUID(int=61))
_CATEGORIES: Final = ("Mazama rufina", "Leopardus pardinoides")


def _species_model(world: ModelsWorld, detector: ModelId, name: str) -> ModelId:
    """Import a classifier whose mapping has a line for the sensitive deer alone.

    The worker of a test may still name the other category, which then has no mapping line.
    """
    world.fields.values[SPECIES]["mazama rufina"] = _MAZAMA
    world.source.categories[name] = _CATEGORIES[:1]
    mapping = CategoryMapping(model_category=_CATEGORIES[0], mapped_value=_MAZAMA)
    return world.import_model(
        declaration(
            name,
            kind=ModelKind.CLASSIFIER,
            detector=DetectorId(detector),
            job=SPECIES,
            mapping=frozenset({mapping}),
        )
    )


def _box(
    score: float, *rankings: tuple[int, tuple[tuple[str, float], ...]], left: float = 0.1
) -> DetectedBox:
    """Give an animal box with the ranking of each classifier, its most probable category first."""
    return DetectedBox(
        box=Box(bbox_x=left, bbox_y=0.2, bbox_width=0.3, bbox_height=0.4),
        category=0,
        score=score,
        rankings=tuple(
            BoxRanking(
                classifier=classifier,
                field=SPECIES,
                categories=tuple(
                    RankedCategory(category=category, probability=share)
                    for category, share in ranked
                ),
            )
            for classifier, ranked in rankings
        ),
    )


def _guess(classifier: int, share: float) -> tuple[int, tuple[tuple[str, float], ...]]:
    """Give a ranking of the first category alone, for the tests that need no second one."""
    return classifier, ((_CATEGORIES[0], share),)


def _position(world: ModelsWorld, sheet: JobSheet, model: ModelId) -> int:
    """Give a classifier's position in a sheet, whose weights follow the detector's."""
    return sheet.weights.index(world.line_files.runnable(model).weights[0]) - 1


def _deliver(
    world: ModelsWorld, sheet: JobSheet, medium: PurePosixPath | Path, *boxes: DetectedBox
) -> None:
    found = Detected(subject=sheet.subject, medium=Path(medium), boxes=boxes)
    world.runs.receive(found)
    world.runs.deliver()


def _end(world: ModelsWorld, sheet: JobSheet) -> None:
    world.runs.receive(Ended(subject=sheet.subject, outcome=JobOutcome.FINISHED))
    world.runs.deliver()


def _proposals(world: ModelsWorld) -> list[ProposalBody]:
    return [
        ProposalBody.model_validate_json(json.dumps(record.body))
        for record in world.outbox.waiting.made
        if record.type == "Proposal"
    ]


def _last_run(world: ModelsWorld) -> InferenceRunBody:
    record = [made for made in world.outbox.waiting.made if made.type == "InferenceRun"][-1]
    return InferenceRunBody.model_validate_json(json.dumps(record.body))


def test_each_model_names_each_animal_once_by_the_mean_over_its_photos(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        world.run_fields.sensitive = {_MAZAMA}
        detector = current_detector(world)
        species = _species_model(world, detector, "PACHA-Andes")
        other = _species_model(world, detector, "PACHA-Global")
        world.choose_current(species, job=SPECIES, comparison=other)
        imported = world.import_card([2])

        world.service.start_inference_run(PRACTITIONER, request_over(imported))
        sheet = world.worker.submitted[-1]
        first, second = sheet.media_paths
        of_species = _position(world, sheet, species)
        of_other = _position(world, sheet, other)
        # One animal stands still on both photos, and a second one appears beside it on the second.
        _deliver(
            world,
            sheet,
            first,
            _box(
                0.7,
                (of_species, ((_CATEGORIES[0], 0.6), (_CATEGORIES[1], 0.3))),
                (of_other, ((_CATEGORIES[0], 0.5), (_CATEGORIES[1], 0.4))),
            ),
        )
        _deliver(
            world,
            sheet,
            second,
            _box(0.9, (of_species, ((_CATEGORIES[0], 0.88), (_CATEGORIES[1], 0.1)))),
            _box(0.8, (of_species, ((_CATEGORIES[1], 0.71), (_CATEGORIES[0], 0.2))), left=0.6),
        )
        _end(world, sheet)

        # The classifiers read the boxes of animals only, the detector's first category.
        assert [classifier.detector_categories for classifier in sheet.classifiers] == [(0,), (0,)]
        classified = [body for body in _proposals(world) if body.proposed_by != detector]
        guesses = [
            (
                body.proposed_by,
                body.field,
                body.value,
                body.classification_probability,
                body.names_sensitive_species,
                tuple(box.score for box in body.boxes),
            )
            for body in sorted(
                classified, key=lambda body: (body.track.number, body.proposed_by != species)
            )
        ]
        assert guesses == [
            (species, SPECIES, _MAZAMA, pytest.approx(0.74), 1, (0.9, 0.7)),
            (other, SPECIES, _MAZAMA, 0.5, 1, (0.9, 0.7)),
            (species, SPECIES, None, 0.71, 0, (0.8,)),
        ]
        # Both models named the deer in this sequence, and each proposal keeps its own record.
        assert len({body.id for body in classified}) == len(classified)


def test_a_model_of_a_field_that_no_coordinator_turned_on_is_not_run(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        world.run_fields.turned_on = set()
        detector = current_detector(world)
        world.choose_current(_species_model(world, detector, "PACHA-Andes"), job=SPECIES)
        imported = world.import_card([1])

        world.service.start_inference_run(PRACTITIONER, request_over(imported))

        assert world.worker.submitted[-1].classifiers == ()
        assert [use.model for use in _last_run(world).model_uses] == [detector]


def test_a_recompute_names_the_animals_of_its_new_boxes_with_the_comparison_model_too(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        detector = current_detector(world)
        species = _species_model(world, detector, "PACHA-Andes")
        other = _species_model(world, detector, "PACHA-Global")
        world.choose_current(species, job=SPECIES, comparison=other)
        imported = world.import_card([1])
        settings = RecomputeSettings(detection_threshold=0.1, brighter_copy=False)

        world.service.recompute_proposals(PRACTITIONER, imported.sequences[0], settings)

        sheet = world.worker.submitted[-1]
        assert len(sheet.classifiers) == 2
        box = _box(0.15, _guess(0, 0.4), _guess(1, 0.4))
        _deliver(world, sheet, sheet.media_paths[0], box)
        _end(world, sheet)
        assert {body.proposed_by for body in _proposals(world)} == {detector, species, other}


@pytest.mark.parametrize("below", [True, False], ids=["comparison-below", "comparison-above"])
def test_a_retry_keeps_each_guess_with_the_model_that_gave_it(
    tmp_path: Path, *, below: bool
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        detector = current_detector(world)
        lower, higher = sorted(
            (_species_model(world, detector, name) for name in ("PACHA-Andes", "PACHA-Global")),
            key=str,
        )
        current, comparison = (higher, lower) if below else (lower, higher)
        world.choose_current(current, job=SPECIES, comparison=comparison)
        imported = world.import_card([1, 1])
        world.service.start_inference_run(PRACTITIONER, request_over(imported))
        run = only_run(world)
        first = world.worker.submitted[-1]
        box = _box(
            0.9,
            _guess(_position(world, first, current), 0.6),
            _guess(_position(world, first, comparison), 0.3),
        )
        _deliver(world, first, first.media_paths[0], box)
        interrupt(world, run)
        world.restart()

        world.service.retry_inference_run(PRACTITIONER, run)

        resumed = world.worker.submitted[-1]
        assert resumed.classifiers == first.classifiers
        box = _box(
            0.9,
            _guess(_position(world, resumed, current), 0.7),
            _guess(_position(world, resumed, comparison), 0.4),
        )
        _deliver(world, resumed, resumed.media_paths[0], box)
        _end(world, resumed)
        shares = {
            (body.proposed_by, body.classification_probability)
            for body in _proposals(world)
            if body.proposed_by != detector
        }
        assert shares == {(current, 0.6), (current, 0.7), (comparison, 0.3), (comparison, 0.4)}


def _batch_of(world: ModelsWorld, sequence: SequenceId) -> InferenceRequest:
    """Ask for a run over a batch that holds one sequence alone."""
    batch = BatchId(uuid.uuid4())
    world.scopes.batches[batch] = (sequence,)
    scope = EMPTY_SCOPE.model_copy(update={"batches": frozenset({batch})})
    return InferenceRequest(scope=scope, named_model=None)


def _finish_all(world: ModelsWorld) -> JobSheet:
    """Let the worker find an animal on every medium of the last sheet, name it and end the job."""
    sheet = world.worker.submitted[-1]
    guesses = (_guess(position, 0.5) for position in range(len(sheet.classifiers)))
    box = _box(0.9, *guesses)
    for medium in sheet.media_paths:
        _deliver(world, sheet, medium, box)
    _end(world, sheet)
    return sheet


def test_a_classifier_records_only_what_it_lacks_and_is_not_sent_once_it_lacks_nothing(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        detector = current_detector(world)
        species = _species_model(world, detector, "PACHA-Andes")
        other = _species_model(world, detector, "PACHA-Global")
        third = _species_model(world, detector, "PACHA-Montane")
        world.choose_current(species, job=SPECIES)
        # Another card's results, which no record of a run over this card may list.
        world.service.start_inference_run(PRACTITIONER, request_over(world.import_card([1])))
        _finish_all(world)
        imported = world.import_card([1, 1])
        first, second = imported.sequences
        world.service.start_inference_run(PRACTITIONER, _batch_of(world, imported.sequences[0]))
        _finish_all(world)
        world.choose_current(species, job=SPECIES, comparison=other)
        made = len(_proposals(world))

        world.service.start_inference_run(PRACTITIONER, request_over(imported))
        _finish_all(world)

        # The comparison model alone lacks the first sequence, so the two others read it again.
        recorded = {(body.proposed_by, body.sequence) for body in _proposals(world)[made:]}
        assert recorded == {(detector, second), (species, second), (other, first), (other, second)}

        world.choose_current(species, job=SPECIES, comparison=third)
        world.service.start_inference_run(PRACTITIONER, request_over(imported))

        sent = world.worker.submitted[-1]
        assert len(sent.classifiers) == 1
        uses = {use.model: use.names_boxes for use in _last_run(world).model_uses}
        assert uses == {detector: False, species: False, third: True}
        again = {use.model: set(use.read_again) for use in _last_run(world).model_uses}
        assert again == {detector: {first, second}, species: set(), third: set()}
        run = _last_run(world).id
        interrupt(world, run)
        world.restart()
        world.service.retry_inference_run(PRACTITIONER, run)
        assert world.worker.submitted[-1].classifiers == sent.classifiers
        made = len(_proposals(world))
        _finish_all(world)

        # The retried run still leaves out what its detector reads again for the new model.
        assert {body.proposed_by for body in _proposals(world)[made:]} == {third}


def test_a_run_that_waits_behind_another_over_the_same_card_keeps_its_later_results(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        detector = current_detector(world)
        species = _species_model(world, detector, "PACHA-Andes")
        world.choose_current(species, job=SPECIES)
        imported = world.import_card([1])
        world.service.start_inference_run(PRACTITIONER, request_over(imported))
        world.service.start_inference_run(PRACTITIONER, request_over(imported))
        _finish_all(world)
        made = len(_proposals(world))

        _finish_all(world)

        # The later result of a model version stays in the history (D-926).
        assert {body.proposed_by for body in _proposals(world)[made:]} == {detector, species}


def test_a_new_detectors_boxes_get_the_species_models_guesses_too(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        detector = current_detector(world)
        species = _species_model(world, detector, "PACHA-Andes")
        world.choose_current(species, job=SPECIES)
        imported = world.import_card([1])
        deployment = DeploymentId(uuid.uuid4())
        world.sequence_views.sequences = [
            SequenceFacts(imported.sequences[0], deployment, imported.card)
        ]
        world.service.start_inference_run(PRACTITIONER, request_over(imported))
        _finish_all(world)
        assert world.service.get_sequences_without_result(EXPERT, NOBODY).count == 0
        held = world.service.list_existing_results(PRACTITIONER, request_over(imported))
        assert {result.model for result in held} == {detector, species}
        newer = world.detector("MegaDetector", size="MDV6-mit-yolov9-e")
        world.choose_current(newer, comparison=detector)
        made = len(_proposals(world))

        # The species model holds a result of the older detector's boxes alone, while the older
        # detector, now the comparison one, keeps its own result.
        assert world.service.get_sequences_without_result(EXPERT, NOBODY).count == 1
        held = world.service.list_existing_results(PRACTITIONER, request_over(imported))
        assert [result.model for result in held] == [detector]
        world.service.start_inference_run(PRACTITIONER, request_over(imported))
        assert len(_finish_all(world).classifiers) == 1
        assert {body.proposed_by for body in _proposals(world)[made:]} == {newer, species}


@pytest.mark.parametrize("role", ["current", "comparison"])
def test_an_import_leaves_out_a_species_model_that_a_removal_names(
    tmp_path: Path, role: str
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        detector = current_detector(world)
        species = _species_model(world, detector, "PACHA-Andes")
        other = _species_model(world, detector, "PACHA-Global")
        world.choose_current(species, job=SPECIES, comparison=other)
        # A removal from another computer may arrive after the expert's choice of the model.
        removed, kept = (species, other) if role == "current" else (other, species)
        world.write("model_removal", record="removal", model=str(removed), counted=1)
        # A removal that still waits for its arrival takes no model out of the run (D-228).
        world.write("model_removal", record="waiting", model=str(kept), counted=0)
        world.import_card([1])

        world.runs.start_owed()

        assert [use.model for use in _last_run(world).model_uses] == [detector, kept]


@pytest.mark.parametrize("finished", [True, False], ids=["finished", "at-work"])
def test_a_named_species_model_leaves_the_card_owed_to_the_current_one(
    tmp_path: Path, *, finished: bool
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        detector = current_detector(world)
        current = _species_model(world, detector, "PACHA-Andes")
        named = _species_model(world, detector, "PACHA-Global")
        world.choose_current(current, job=SPECIES)
        world.line_files.absent.add(current)
        imported = world.import_card([1])
        request = request_over(imported).model_copy(update={"named_model": named})
        world.service.start_inference_run(PRACTITIONER, request)
        if finished:
            _finish_all(world)
        world.line_files.absent.clear()

        assert len(world.runs.start_owed()) == 1

        if not finished:
            _finish_all(world)
        made = len(_proposals(world))
        _finish_all(world)
        later = {body.proposed_by for body in _proposals(world)[made:]}
        # A run that started before the named one gave the detector's result records it again.
        assert later == ({current} if finished else {detector, current})


def test_an_import_waits_for_the_files_of_its_species_model(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        detector = current_detector(world)
        species = _species_model(world, detector, "PACHA-Andes")
        world.choose_current(species, job=SPECIES)
        world.line_files.absent.add(species)
        world.import_card([1])

        assert world.runs.start_owed() == []

        world.line_files.absent.clear()
        (run,) = world.runs.start_owed()
        assert len(world.worker.submitted[-1].classifiers) == 1
        uses = {use.model: (use.role, use.names_boxes) for use in _last_run(world).model_uses}
        assert uses == {
            detector: (ModelUseRole.CURRENT, False),
            species: (ModelUseRole.CURRENT, True),
        }
        assert ModelStore(world.own).usual_results(species, detector) == frozenset()
        assert run == only_run(world)


def test_a_start_whose_species_model_lacks_its_files_records_no_run(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        detector = current_detector(world)
        species = _species_model(world, detector, "PACHA-Andes")
        world.choose_current(species, job=SPECIES)
        imported = world.import_card([1])
        world.line_files.absent.add(species)
        before = world.snapshot()

        with pytest.raises(UnknownIdentifierError, match="not whole on this computer"):
            world.service.start_inference_run(PRACTITIONER, request_over(imported))

        assert world.snapshot() == before
        assert not [
            made
            for made in world.outbox.waiting.made
            if made.type == "InferenceRun" and made.body["state"] == InferenceRunState.RUNNING
        ]


def test_a_recompute_records_again_what_each_model_already_holds(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        detector = current_detector(world)
        species = _species_model(world, detector, "PACHA-Andes")
        world.choose_current(species, job=SPECIES)
        imported = world.import_card([1])
        world.service.start_inference_run(PRACTITIONER, request_over(imported))
        usual = world.worker.submitted[-1]
        _deliver(world, usual, usual.media_paths[0], _box(0.9, _guess(0, 0.6)))
        _end(world, usual)
        recorded = len(_proposals(world))
        settings = RecomputeSettings(detection_threshold=0.1, brighter_copy=False)

        world.service.recompute_proposals(PRACTITIONER, imported.sequences[0], settings)

        again = world.worker.submitted[-1]
        _deliver(world, again, again.media_paths[0], _box(0.9, _guess(0, 0.7)))
        _end(world, again)
        later = {body.proposed_by for body in _proposals(world)[recorded:]}
        assert later == {detector, species}
        assert not any(use.read_again for use in _last_run(world).model_uses)


def test_a_comparison_detector_is_not_sent_as_a_classifier(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        detector = current_detector(world)
        other = world.detector("MegaDetector", size="MDV6-mit-yolov9-e")
        world.choose_current(detector, comparison=other)
        imported = world.import_card([1])

        world.runs.start_owed()

        assert world.worker.submitted[-1].classifiers == ()
        assert [use.model for use in _last_run(world).model_uses] == [detector]
        world.service.start_inference_run(PRACTITIONER, request_over(imported))
        uses = {use.model: use.names_boxes for use in _last_run(world).model_uses}
        assert uses == {detector: False, other: False}


def _end_stopped_job(world: ModelsWorld) -> None:
    """Let the worker report that the replaced run's job stopped, so the next sheet goes out."""
    sheet = world.worker.submitted[-1]
    world.runs.receive(Ended(subject=sheet.subject, outcome=JobOutcome.STOPPED))
    world.runs.deliver()


def test_a_run_started_again_after_a_regrouping_keeps_what_a_classifier_lacks(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        detector = current_detector(world)
        andes = _species_model(world, detector, "PACHA-Andes")
        montane = _species_model(world, detector, "PACHA-Montane")
        imported = world.import_card([1, 1, 1])
        # The detector gets the last two sequences, and each species model only one of them.
        for species, held in zip((andes, montane), imported.sequences[1:], strict=True):
            world.choose_current(species, job=SPECIES)
            world.service.start_inference_run(PRACTITIONER, _batch_of(world, held))
            _finish_all(world)
        world.choose_current(andes, job=SPECIES, comparison=montane)
        world.service.start_inference_run(PRACTITIONER, request_over(imported))
        new = regroup_first_sequence(world, imported)

        world.runs.start_owed()

        again = _last_run(world)
        assert set(again.sent_sequences) == {new, *imported.sequences[1:]}
        assert {use.model for use in again.model_uses if use.names_boxes} == {andes, montane}
        _end_stopped_job(world)
        resumed = world.worker.submitted[-1]
        assert (resumed.subject, len(resumed.classifiers)) == (str(again.id), 2)


def test_a_regrouping_starts_again_the_run_of_a_named_model_that_no_other_run_sends_to(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        detector = current_detector(world)
        current = _species_model(world, detector, "PACHA-Andes")
        named = _species_model(world, detector, "PACHA-Global")
        world.choose_current(current, job=SPECIES)
        imported = world.import_card([1, 1])
        world.runs.start_owed()
        request = request_over(imported).model_copy(update={"named_model": named})
        world.service.start_inference_run(PRACTITIONER, request)
        new = regroup_first_sequence(world, imported)

        restarted = world.runs.start_owed()

        records = [made for made in world.outbox.waiting.made if made.type == "InferenceRun"]
        bodies = {
            body.id: body
            for body in (
                InferenceRunBody.model_validate_json(json.dumps(made.body)) for made in records
            )
        }
        sent = [
            (
                new in bodies[run].sent_sequences,
                {use.model for use in bodies[run].model_uses if use.names_boxes},
            )
            for run in restarted
        ]
        assert sent == [(True, {current}), (True, {named})]


def test_a_run_started_again_after_a_regrouping_leaves_out_what_each_of_its_models_holds(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        detector = current_detector(world)
        species = _species_model(world, detector, "PACHA-Andes")
        world.choose_current(species, job=SPECIES)
        imported = world.import_card([1, 1])
        world.service.start_inference_run(PRACTITIONER, request_over(imported))
        world.service.start_inference_run(PRACTITIONER, request_over(imported))
        # The first run ends, so both models hold both sequences while the second one works.
        _finish_all(world)
        new = regroup_first_sequence(world, imported)

        world.runs.start_owed()

        assert _last_run(world).sent_sequences == (new,)


def test_an_import_runs_a_species_model_that_an_earlier_run_listed_without_running_it(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        detector = current_detector(world)
        species = _species_model(world, detector, "PACHA-Andes")
        world.choose_current(species, job=SPECIES)
        world.line_files.absent.add(species)
        imported = world.import_card([1])
        # An earlier version recorded a species model and sent the worker the detector alone.
        record_run(
            world,
            cards=(imported.card,),
            covered_sequences=tuple(imported.sequences),
            model_uses=(use_of(detector), use_of(species)),
        )
        world.line_files.absent.clear()

        assert len(world.runs.start_owed()) == 1

        assert len(world.worker.submitted[-1].classifiers) == 1


def test_a_regrouping_leaves_a_run_as_it_is_while_a_classifier_lacks_its_files(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        detector = current_detector(world)
        species = _species_model(world, detector, "PACHA-Andes")
        world.choose_current(species, job=SPECIES)
        imported = world.import_card([1, 1])
        world.service.start_inference_run(PRACTITIONER, request_over(imported))
        world.line_files.absent.add(species)
        regroup_first_sequence(world, imported)

        assert world.runs.start_owed() == []

        assert len(world.worker.submitted) == 1


def test_no_sequence_lacks_a_classifiers_result_without_a_current_detector(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        species = _species_model(world, world.detector(), "PACHA-Andes")
        world.choose_current(species, job=SPECIES)
        imported = world.import_card([1])
        deployment = DeploymentId(uuid.uuid4())
        world.sequence_views.sequences = [
            SequenceFacts(imported.sequences[0], deployment, imported.card)
        ]

        found = world.service.get_sequences_without_result(EXPERT, NOBODY)

        assert found.count == 0
