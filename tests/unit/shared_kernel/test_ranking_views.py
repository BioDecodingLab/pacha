"""The view methods that a ranking reads from Media and from Models and datasets (UC-20).

Each test arranges rows in the owners' files of its own data folder, as the owners' commands would
write them, and reads them back through the kernel's read-only views (D-1038, D-1057, D-868).
"""

import datetime as dt
import json
import uuid
from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import (
    FileState,
    ModelState,
    RankingExclusionReason,
    TrainingAnswer,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import (
    DeploymentId,
    FieldValueId,
    ModelId,
    ObservationFieldId,
    SequenceId,
)
from pacha.shared_kernel.views import BatchView, DeploymentView, MediaView, ModelsView
from tests.support.module_files import ModuleFiles
from tests.support.partition_views import Medium, PartitionFiles

REASONS = RankingExclusionReason
REGISTERED = dt.datetime(2030, 3, 4, 9, 30, tzinfo=dt.UTC)


def _media(module_files: ModuleFiles, folder: Path) -> MediaView:
    return MediaView(
        module_files.owner_file(Module.MEDIA),
        BatchView(module_files.owner_file(Module.ANNOTATION)),
        DeploymentView(module_files.owner_file(Module.FIELD_REGISTER)),
        local_store=folder,
    )


def _models(module_files: ModuleFiles) -> ModelsView:
    return ModelsView(module_files.owner_file(Module.MODELS))


def _made(arrange: PartitionFiles, *states: FileState, withdrawn: bool = False) -> SequenceId:
    """Arrange a sequence whose media have the states, in this order."""
    deployment = DeploymentId(uuid.uuid4())
    media = [
        Medium(state=each, after=dt.timedelta(seconds=place)) for place, each in enumerate(states)
    ]
    return arrange.sequence(deployment, arrange.card(deployment), *media, withdrawn=withdrawn)


def test_a_sequence_stays_out_of_a_ranking_for_its_first_reason(  # pylint: disable=too-many-locals  # One sequence for each reason.
    module_files: ModuleFiles, tmp_path: Path
) -> None:
    """UC-20 E6 lists five reasons, and a sequence that two name counts for one only (D-956).

    Media of one sequence that lie in more than one of «Papelera», erased and retained leave
    nothing to show, and the contract names no reason for the mix, so the order of the three
    states gives it: «Papelera», then erased, then retained.
    """
    arrange = PartitionFiles(module_files)
    fine = _made(arrange, FileState.AVAILABLE)
    one_erased = _made(arrange, FileState.AVAILABLE, FileState.ERASED)
    bin_and_erased = _made(arrange, FileState.IN_THE_RECYCLE_BIN, FileState.ERASED)
    bin_and_retained = _made(arrange, FileState.RETAINED, FileState.IN_THE_RECYCLE_BIN)
    erased_and_retained = _made(arrange, FileState.RETAINED, FileState.ERASED)
    both_reasons = _made(arrange, FileState.UNVERIFIED, withdrawn=True)
    unreadable = _made(arrange, FileState.AVAILABLE, FileState.UNREADABLE)
    unverified = _made(arrange, FileState.UNVERIFIED)
    in_the_bin = _made(arrange, FileState.IN_THE_RECYCLE_BIN, FileState.IN_THE_RECYCLE_BIN)
    erased = _made(arrange, FileState.ERASED)
    retained = _made(arrange, FileState.RETAINED)
    retained_twice = _made(arrange, FileState.RETAINED, FileState.RETAINED)
    not_asked = _made(arrange, FileState.UNVERIFIED)
    media = _media(module_files, tmp_path)
    asked = [
        fine,
        one_erased,
        bin_and_erased,
        bin_and_retained,
        erased_and_retained,
        both_reasons,
        unreadable,
        unverified,
        in_the_bin,
        erased,
        retained,
        retained_twice,
    ]

    counts = {each.reason: each.count for each in media.excluded_sequences(asked)}

    assert counts == {
        REASONS.MEDIUM_UNVERIFIED_OR_UNREADABLE: 2,
        REASONS.WITHDRAWN_FROM_ANNOTATION: 1,
        REASONS.EVERY_MEDIUM_IN_PAPELERA: 3,
        REASONS.EVERY_MEDIUM_ERASED: 2,
        REASONS.EVERY_MEDIUM_RETAINED: 2,
    }
    assert media.rankable([*asked, not_asked]) == {fine, one_erased}


def test_a_sequence_that_media_does_not_hold_has_no_reason_to_stay_out(
    module_files: ModuleFiles, tmp_path: Path
) -> None:
    """Media counts only what its file holds, and rankable keeps what no reason names."""
    module_files.create(Module.MEDIA)
    stranger = SequenceId(uuid.uuid4())
    media = _media(module_files, tmp_path)
    assert media.rankable([stranger]) == {stranger}
    assert all(each.count == 0 for each in media.excluded_sequences([stranger]))


def _species_model(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One keyword each.
    module_files: ModuleFiles,
    job: ObservationFieldId,
    *,
    name: str = "Andean species",
    classifier: bool = True,
    threshold: float | None = None,
    learned: bool | None = None,
    current: bool = True,
    comparison: ModelId | None = None,
) -> ModelId:
    """Arrange a registered model with its row of kind, its first record and its job setting."""
    value = FieldValueId(uuid.uuid4())
    identifier = module_files.arrange(
        Module.MODELS,
        "model",
        {
            "name": name,
            "version": "3",
            "model_size": "40 MB",
            "state": ModelState.CURRENT.value,
            "provenance": "an invented public model",
            "licence": "MIT",
            "mapped_value": json.dumps({"tapir": str(value)}),
            "learned_from_own_photos": learned,
            "architecture": "resnet",
        },
    )[0]
    kind = {"id": identifier} | ({} if classifier else {"detection_threshold": threshold})
    module_files.arrange(Module.MODELS, "classifier" if classifier else "detector", kind)
    module_files.arrange(
        Module.MODELS,
        "model_record",
        {"record": str(uuid.uuid4()), "model": identifier, "recorded_at": REGISTERED.isoformat()},
        {
            "record": str(uuid.uuid4()),
            "model": identifier,
            "recorded_at": (REGISTERED + dt.timedelta(days=9)).isoformat(),
        },
    )
    if current:
        module_files.arrange(
            Module.MODELS,
            "job_setting",
            {
                "job": str(job),
                "current_model": identifier,
                "comparison_model": None if comparison is None else str(comparison),
            },
        )
    return ModelId(uuid.UUID(identifier))


def _removed(module_files: ModuleFiles, model: ModelId, *, counted: bool = True) -> None:
    """Arrange the removal of a model, which counts unless a later record undid it."""
    module_files.arrange(
        Module.MODELS,
        "model_removal",
        {"record": str(uuid.uuid4()), "model": str(model), "counted": counted},
    )


def _jobs(count: int) -> list[ObservationFieldId]:
    """Make jobs whose identifiers sort in the order given, which orders the settings read."""
    return sorted((ObservationFieldId(uuid.uuid4()) for _ in range(count)), key=str)


def test_the_current_species_model_is_the_classifier_of_the_first_job(
    module_files: ModuleFiles,
) -> None:
    """The summary carries the row's facts, its mapping and the day of its first record."""
    first, second = sorted(
        (ObservationFieldId(uuid.uuid4()), ObservationFieldId(uuid.uuid4())), key=str
    )
    _species_model(module_files, ObservationFieldId(uuid.uuid4()), classifier=False, threshold=0.4)
    other = _species_model(module_files, second, name="Second job's model")
    wanted = _species_model(module_files, first, learned=False)
    models = _models(module_files)

    summary = models.current_species_model()

    assert summary is not None
    assert summary.model == wanted
    assert summary.model != other
    assert (summary.model_name, summary.model_version, summary.model_size) == (
        "Andean species",
        "3",
        "40 MB",
    )
    assert (summary.provenance, summary.licence) == ("an invented public model", "MIT")
    assert summary.registered_on == REGISTERED.date()
    assert [each.model_category for each in summary.mapping] == ["tapir"]
    assert summary.declared_training.training_answer is TrainingAnswer.DID_NOT_LEARN
    assert (summary.training_can_start, summary.detection_threshold) == (True, None)


def test_no_species_model_is_current_while_no_job_has_a_classifier(
    module_files: ModuleFiles,
) -> None:
    """A job whose current model is a detector, or none, gives no species model (UC-20 E1)."""
    _species_model(module_files, ObservationFieldId(uuid.uuid4()), classifier=False)
    assert _models(module_files).current_species_model() is None
    assert _models(module_files).comparison_model() is None


def test_the_comparison_model_is_the_one_set_on_the_species_job(module_files: ModuleFiles) -> None:
    """The setting of the species job names it (D-965)."""
    job = ObservationFieldId(uuid.uuid4())
    comparison = _species_model(module_files, job, name="Comparison", current=False)
    _species_model(module_files, job, comparison=comparison)
    found = _models(module_files).comparison_model()
    assert found is not None
    assert (found.model, found.model_name) == (comparison, "Comparison")


def test_the_species_job_has_no_comparison_model_until_the_expert_sets_one(
    module_files: ModuleFiles,
) -> None:
    """A job whose setting names no comparison model gives none."""
    _species_model(module_files, ObservationFieldId(uuid.uuid4()))
    assert _models(module_files).comparison_model() is None


def test_the_usual_threshold_is_the_one_of_the_current_detector_and_a_classifier_has_none(
    module_files: ModuleFiles,
) -> None:
    """D-965 makes the threshold a setting of each detector, and none set reads as None."""
    job = ObservationFieldId(uuid.uuid4())
    _species_model(module_files, job)
    assert _models(module_files).usual_detection_threshold() is None
    _species_model(module_files, ObservationFieldId(uuid.uuid4()), classifier=False, threshold=0.35)
    assert _models(module_files).usual_detection_threshold() == pytest.approx(0.35)


def test_a_removed_classifier_is_no_current_species_model_and_a_removal_that_did_not_count_is_none(
    module_files: ModuleFiles,
) -> None:
    """The first job's classifier was removed, so the second job's stands for the species job.

    A removal that no longer counts leaves its model in place, and the removed model's comparison
    model goes with it (UC-20 E1, D-965).
    """
    first, second, third = _jobs(3)
    gone_comparison = _species_model(module_files, first, name="Gone's comparison", current=False)
    gone = _species_model(module_files, first, name="Removed", comparison=gone_comparison)
    _removed(module_files, gone)
    kept_comparison = _species_model(module_files, second, name="Kept's comparison", current=False)
    kept = _species_model(module_files, second, name="Kept", comparison=kept_comparison)
    _removed(module_files, kept, counted=False)
    _species_model(module_files, third, name="Third")
    models = _models(module_files)

    summary = models.current_species_model()
    comparison = models.comparison_model()

    assert summary is not None
    assert (summary.model, summary.model_name) == (kept, "Kept")
    assert comparison is not None
    assert comparison.model == kept_comparison


def test_the_comparison_model_belongs_to_the_species_job_and_not_to_a_detectors_job(
    module_files: ModuleFiles,
) -> None:
    """A detector's job that sorts first, with a comparison model of its own, gives none (D-965)."""
    detector_job, species_job = _jobs(2)
    other = _species_model(module_files, detector_job, name="Detector's", current=False)
    _species_model(module_files, detector_job, classifier=False, comparison=other)
    wanted = _species_model(module_files, species_job, name="Species'", current=False)
    _species_model(module_files, species_job, comparison=wanted)
    found = _models(module_files).comparison_model()
    assert found is not None
    assert found.model == wanted


def test_the_usual_threshold_is_the_current_detectors_and_never_a_removed_or_replaced_ones(
    module_files: ModuleFiles,
) -> None:
    """The first job's detector was removed, and a replaced detector has no job.

    The threshold is a setting of the detector that a job has as current (D-965), so a detector
    that no job has as current, such as an earlier version, gives none to the screen. A removal
    that no longer counts leaves the second job's detector in force, and the third job's comes
    after it.
    """
    removed_job, kept_job, last_job = _jobs(3)
    removed = _species_model(module_files, removed_job, classifier=False, threshold=0.9)
    _removed(module_files, removed)
    _species_model(module_files, kept_job, classifier=False, threshold=0.77, current=False)
    kept = _species_model(module_files, kept_job, classifier=False, threshold=0.35)
    _removed(module_files, kept, counted=False)
    _species_model(module_files, last_job, classifier=False, threshold=0.5)
    assert _models(module_files).usual_detection_threshold() == pytest.approx(0.35)


def test_the_summary_of_a_detector_carries_its_threshold(module_files: ModuleFiles) -> None:
    """A model of the detector kind gives the threshold that its row holds (D-965)."""
    job = ObservationFieldId(uuid.uuid4())
    detector = _species_model(module_files, job, classifier=False, threshold=0.4, current=False)
    _species_model(module_files, job, comparison=detector)
    found = _models(module_files).comparison_model()
    assert found is not None
    assert found.model == detector
    assert found.detection_threshold == pytest.approx(0.4)


def test_a_model_summary_names_the_model_and_its_untested_mark(module_files: ModuleFiles) -> None:
    """A ranking shows the model's name, with «sin probar» while it was never tested."""
    identifier = module_files.arrange(
        Module.MODELS, "model", {"name": "Andean species", "untested": True}
    )[0]
    model = ModelId(uuid.UUID(identifier))
    summary = _models(module_files).summary(model)
    assert (summary.model, summary.name, summary.untested) == (model, "Andean species", True)
    with pytest.raises(UnknownIdentifierError):
        _models(module_files).summary(ModelId(uuid.uuid4()))


def test_no_stored_result_ranks_a_sequence_until_proposals_are_stored(
    module_files: ModuleFiles,
) -> None:
    """The file keeps no probability that a run gave to a sequence, so no sequence ranks yet."""
    arrange = PartitionFiles(module_files)
    sequence = _made(arrange, FileState.AVAILABLE)
    for only in (False, True):
        assert not _models(module_files).ranking_scores([sequence], None, with_proposals_only=only)
