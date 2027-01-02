"""Tests of the rules of the job sheet and of the messages between the core and the worker."""

import datetime as dt
import math
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from uuid import UUID

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from pacha.models import domain
from pacha.models.worker_messages import (
    FROM_WORKER,
    LOWEST_KEPT_SCORE,
    TO_WORKER,
    BoxClassifier,
    BoxRanking,
    Checkpointed,
    Crop,
    CropPrediction,
    CropRole,
    Detected,
    DetectedBox,
    Ended,
    FieldMetricFigures,
    Filled,
    FromWorker,
    JobKind,
    JobOutcome,
    JobSheet,
    KnownBox,
    LearnedField,
    MediumUnread,
    RankedCategory,
    RunJob,
    RunSettings,
    Scored,
    SheetFrame,
    StopJob,
    Timed,
    ToWorker,
    Trained,
    TrainingSettings,
    TrainingStop,
    is_clip,
)
from pacha.shared_kernel.dtos import Box, CategoryMetricFigure
from pacha.shared_kernel.enumerations import StopReason
from pacha.shared_kernel.identifiers import BoundingBoxId, ObservationFieldId
from tests.support.worker_messages import TRAINING_SETTINGS

_PATHS = st.lists(st.sampled_from(["a", "b", "ñ", "c.jpg"]), min_size=1, max_size=3).map(
    lambda parts: Path(*parts)
)
_SUBJECTS = st.text(min_size=1, max_size=8)
_SHARES = st.floats(min_value=0.0, max_value=1.0)
_FIELDS = st.builds(ObservationFieldId, st.uuids())
_CATEGORIES = st.text(min_size=1, max_size=12)
_LEARNED = st.builds(
    LearnedField, field=_FIELDS, categories=st.lists(_CATEGORIES, min_size=1, max_size=4).map(tuple)
)
_SETTINGS = st.builds(
    RunSettings,
    input_size=st.integers(1, 4096),
    lowest_score=_SHARES,
    fields=st.lists(_LEARNED, max_size=2).map(tuple),
    training=st.none() | TRAINING_SETTINGS,
    resume_after=st.none() | _PATHS,
)
_BOX = st.builds(Box, bbox_x=_SHARES, bbox_y=_SHARES, bbox_width=_SHARES, bbox_height=_SHARES)
_CROPS = st.builds(
    Crop,
    crop=st.builds(BoundingBoxId, st.uuids()),
    medium=_PATHS,
    box=_BOX,
    role=st.sampled_from(CropRole),
    answers=st.lists(st.none() | st.integers(0, 8), max_size=2).map(tuple),
)
_INSTANTS = st.none() | st.integers(0, 10**9).map(lambda each: dt.timedelta(microseconds=each))
_KNOWN = st.builds(
    KnownBox,
    frame=st.builds(SheetFrame, medium=_PATHS, instant=_INSTANTS),
    box=_BOX,
    follow=st.booleans(),
)
_CLASSIFIERS = st.builds(
    BoxClassifier,
    input_size=st.integers(1, 4096),
    fields=st.lists(_LEARNED, min_size=1, max_size=2).map(tuple),
    detector_categories=st.lists(st.integers(0, 2), max_size=2).map(tuple),
)
_SHEETS = st.builds(
    JobSheet,
    kind=st.sampled_from(JobKind),
    subject=_SUBJECTS,
    weights=st.lists(_PATHS, max_size=2).map(tuple),
    media_paths=st.lists(_PATHS, max_size=3).map(tuple),
    settings=_SETTINGS,
    crops=st.lists(_CROPS, max_size=3).map(tuple),
    known=st.lists(_KNOWN, max_size=3).map(tuple),
    classifiers=st.lists(_CLASSIFIERS, max_size=2).map(tuple),
)
_RANKED = st.builds(RankedCategory, category=_CATEGORIES, probability=_SHARES)
_RANKINGS = st.builds(
    BoxRanking,
    classifier=st.integers(0, 3),
    field=_FIELDS,
    categories=st.lists(_RANKED, max_size=8).map(tuple),
)
_BOXES = st.builds(
    DetectedBox,
    box=_BOX,
    category=st.integers(0, 2),
    score=_SHARES,
    rankings=st.lists(_RANKINGS, max_size=2).map(tuple),
)
_ENDS = st.one_of(
    st.builds(Ended, subject=_SUBJECTS, outcome=st.just(JobOutcome.FINISHED)),
    st.builds(Ended, subject=_SUBJECTS, outcome=st.just(JobOutcome.STOPPED)),
    st.builds(
        Ended,
        subject=_SUBJECTS,
        outcome=st.sampled_from([JobOutcome.FAILED, JobOutcome.REFUSED]),
        reason=st.text(max_size=20),
        stop_reason=st.none() | st.sampled_from(StopReason),
    ),
)
_LOSSES = st.floats(min_value=0.0, allow_infinity=False)
_EPOCHS = st.integers(0, 500)
_CATEGORY_FIGURES = st.builds(
    CategoryMetricFigure,
    category=_CATEGORIES,
    precision=st.none() | _SHARES,
    recall=st.none() | _SHARES,
    f1=st.none() | _SHARES,
)
_FIELD_FIGURES = st.builds(
    FieldMetricFigures,
    field=_FIELDS,
    validation_accuracy=st.none() | _SHARES,
    macro_f1=st.none() | _SHARES,
    categories=st.lists(_CATEGORY_FIGURES, max_size=3).map(tuple),
)
_PREDICTIONS = st.builds(
    CropPrediction,
    crop=st.builds(BoundingBoxId, st.uuids()),
    field=_FIELDS,
    categories=st.lists(_RANKED, max_size=5).map(tuple),
)
_TRAINING_RESULTS = st.one_of(
    st.builds(
        Checkpointed,
        subject=_SUBJECTS,
        epoch=_EPOCHS,
        learning_rate=_LOSSES,
        training_loss=_LOSSES,
        validation_loss=st.none() | _LOSSES,
        best_epoch=st.none() | _EPOCHS,
        epochs_without_improvement=_EPOCHS,
        figures=st.lists(_FIELD_FIGURES, max_size=2).map(tuple),
    ),
    st.builds(
        Trained,
        subject=_SUBJECTS,
        weights=_PATHS,
        onnx=_PATHS,
        kept_epoch=_EPOCHS,
        last_epoch=_EPOCHS,
        stop=st.sampled_from(TrainingStop),
        figures=st.lists(_FIELD_FIGURES, max_size=2).map(tuple),
    ),
    st.builds(
        Scored,
        subject=_SUBJECTS,
        medium=_PATHS,
        predictions=st.lists(_PREDICTIONS, max_size=3).map(tuple),
    ),
)
_FROM_WORKER: st.SearchStrategy[FromWorker] = st.one_of(
    st.builds(Detected, subject=_SUBJECTS, medium=_PATHS, boxes=st.lists(_BOXES).map(tuple)),
    st.builds(Filled, subject=_SUBJECTS, medium=_PATHS, instant=_INSTANTS, box=_BOX, score=_SHARES),
    st.builds(MediumUnread, subject=_SUBJECTS, medium=_PATHS, reason=st.text()),
    st.builds(
        Timed,
        subject=_SUBJECTS,
        minutes_per_1000_media=st.floats(min_value=0.0, allow_infinity=False),
    ),
    _TRAINING_RESULTS,
    _ENDS,
)
_TO_WORKER: st.SearchStrategy[ToWorker] = st.one_of(
    st.builds(RunJob, sheet=_SHEETS), st.builds(StopJob, subject=_SUBJECTS)
)


def _settings() -> RunSettings:
    return RunSettings(input_size=640)


def test_the_kinds_are_those_that_the_sequence_diagrams_create_sheets_of() -> None:
    assert {kind.value for kind in JobKind} == {
        "PrepareModel",
        "Timing",
        "Recompute",
        "Training",
        "Resume",
        "Evaluation",
        "Inference",
        "FillTrack",
        "CheckPhoto",
    }


def test_only_the_jobs_that_answer_a_person_at_the_screen_are_quick() -> None:
    assert {kind for kind in JobKind if kind.quick} == {
        JobKind.RECOMPUTE,
        JobKind.TIMING,
        JobKind.FILL_TRACK,
        JobKind.CHECK_PHOTO,
    }


def test_a_detector_result_keeps_boxes_down_to_the_proposed_lowest_score() -> None:
    assert LOWEST_KEPT_SCORE == 0.05
    assert _settings().lowest_score == LOWEST_KEPT_SCORE


@pytest.mark.parametrize("input_size", [0, -1])
def test_settings_refuse_an_input_without_pixels(input_size: int) -> None:
    with pytest.raises(ValueError, match="at least one pixel"):
        RunSettings(input_size=input_size)


@pytest.mark.parametrize("score", [-0.01, 1.01, math.nan])
def test_settings_refuse_a_lowest_score_outside_the_range_of_scores(score: float) -> None:
    with pytest.raises(ValueError, match="between 0 and 1"):
        RunSettings(input_size=640, lowest_score=score)


@pytest.mark.parametrize("stride", [0, -5])
def test_settings_refuse_a_stride_of_less_than_one_frame(stride: int) -> None:
    with pytest.raises(ValueError, match="at least one frame"):
        RunSettings(input_size=640, frame_stride=stride)


@pytest.mark.parametrize("score", [0.0, 1.0])
def test_settings_take_a_lowest_score_at_either_end_of_the_range(score: float) -> None:
    assert RunSettings(input_size=1, lowest_score=score).lowest_score == score


def test_a_sheet_refuses_an_empty_subject() -> None:
    with pytest.raises(ValueError, match="names the run or model"):
        JobSheet(JobKind.INFERENCE, "", (), (), _settings())


def test_create_keeps_the_lists_of_paths_as_tuples_in_their_order() -> None:
    weights, media = [Path("w.onnx")], [Path("b.jpg"), Path("a.jpg")]

    sheet = JobSheet.create(JobKind.INFERENCE, "run-1", weights, media, _settings())

    assert sheet == JobSheet(
        JobKind.INFERENCE, "run-1", (Path("w.onnx"),), (Path("b.jpg"), Path("a.jpg")), _settings()
    )


def test_the_domain_file_names_the_same_classes() -> None:
    assert (domain.JobSheet, domain.JobKind, domain.RunSettings) == (JobSheet, JobKind, RunSettings)


@pytest.mark.parametrize("outcome", [JobOutcome.FAILED, JobOutcome.REFUSED])
def test_a_failed_or_refused_end_needs_its_reason(outcome: JobOutcome) -> None:
    with pytest.raises(ValidationError, match="gives its reason"):
        Ended(subject="run-1", outcome=outcome)


@pytest.mark.parametrize("outcome", [JobOutcome.FINISHED, JobOutcome.STOPPED])
def test_a_finished_or_stopped_end_gives_no_reason(outcome: JobOutcome) -> None:
    with pytest.raises(ValidationError, match="no other job gives one"):
        Ended(subject="run-1", outcome=outcome, reason="no reason to give")


def test_a_message_of_unknown_name_fails_at_the_pipe() -> None:
    with pytest.raises(ValidationError):
        TO_WORKER.validate_json(b'{"message": "train_now", "subject": "run-1"}', strict=True)


def test_a_sheet_with_an_empty_subject_fails_at_the_pipe() -> None:
    sheet = JobSheet.create(JobKind.TIMING, "m", [], [], _settings())
    line = TO_WORKER.dump_json(RunJob(sheet=sheet))

    with pytest.raises(ValidationError, match="names the run or model"):
        TO_WORKER.validate_json(line.replace(b'"subject":"m"', b'"subject":""'), strict=True)


@given(message=_TO_WORKER)
def test_each_message_to_the_worker_reads_back_equal(message: ToWorker) -> None:
    line = TO_WORKER.dump_json(message)

    assert TO_WORKER.validate_json(line, strict=True) == message


@given(message=_FROM_WORKER)
def test_each_message_from_the_worker_reads_back_equal(message: FromWorker) -> None:
    line = FROM_WORKER.dump_json(message)

    assert FROM_WORKER.validate_json(line, strict=True) == message


def _training() -> TrainingSettings:
    return TrainingSettings(
        checkpoint=Path("run/checkpoint.pt"),
        model_folder=Path("model"),
        max_epochs=50,
        learning_rate=0.0003,
        batch_size=32,
        seed=7,
    )


@pytest.mark.parametrize(
    ("changed", "problem"),
    [
        (lambda: replace(_training(), max_epochs=0), "a run's epochs is at least 1, not 0"),
        (lambda: replace(_training(), batch_size=0), "a run's batch size is at least 1, not 0"),
        (lambda: replace(_training(), patience=0), "a run's patience is at least 1, not 0"),
        (lambda: replace(_training(), seed=-1), "a run's seed is 0 or more, not -1"),
        (lambda: replace(_training(), learning_rate=0.0), "a positive rate, not at 0.0"),
        (lambda: replace(_training(), learning_rate=math.nan), "a positive rate, not at nan"),
        (lambda: replace(_training(), architecture="EfficientNetV2"), "and its size, and no"),
        (lambda: replace(_training(), model_size="S"), "and its size, and no other"),
    ],
)
def test_training_settings_refuse_what_no_run_trains_with(
    changed: Callable[[], TrainingSettings], problem: str
) -> None:
    with pytest.raises(ValueError, match=problem):
        changed()


def test_training_settings_take_the_patience_of_10_by_default() -> None:
    from_scratch = replace(_training(), architecture="EfficientNetV2", model_size="S")

    assert _training().patience == 10
    assert from_scratch.model_size == "S"


def test_a_learned_field_refuses_to_have_no_category() -> None:
    with pytest.raises(ValueError, match="has categories"):
        LearnedField(field=ObservationFieldId(UUID(int=1)), categories=())


def test_only_a_failed_or_refused_end_gives_a_stop_reason() -> None:
    with pytest.raises(ValidationError, match="only a failed or refused job gives a stop reason"):
        Ended(
            subject="run-1",
            outcome=JobOutcome.FINISHED,
            stop_reason=StopReason.OUT_OF_GRAPHICS_MEMORY,
        )


def test_a_sheet_with_crops_keeps_everything_else() -> None:
    sheet = JobSheet.create(JobKind.TRAINING, "run-1", [Path("base.pt")], [], _settings())
    crop = Crop(
        BoundingBoxId(UUID(int=9)),
        Path("p.jpg"),
        Box(bbox_x=0.0, bbox_y=0.0, bbox_width=1.0, bbox_height=1.0),
        CropRole.TRAIN,
        (0,),
    )

    with_crops = sheet.with_crops([crop])

    assert with_crops.crops == (crop,)
    assert (with_crops.kind, with_crops.weights, with_crops.settings) == (
        sheet.kind,
        sheet.weights,
        sheet.settings,
    )
    assert not sheet.crops


def test_a_sheet_that_starts_from_no_box_is_refused() -> None:
    sheet = JobSheet.create(JobKind.FILL_TRACK, "fill", [Path("t.onnx")], [], _settings())

    with pytest.raises(ValueError, match="at least one box"):
        sheet.with_known([])


@pytest.mark.parametrize("name", ["walk.mp4", "WALK.MP4", "walk.Avi"])
def test_a_clip_is_known_by_the_extension_of_its_file_in_any_case(name: str) -> None:
    assert is_clip(Path(name))


@pytest.mark.parametrize("name", ["walk.jpg", "walk"])
def test_a_photo_is_no_clip(name: str) -> None:
    assert not is_clip(Path(name))


@pytest.mark.parametrize(
    ("input_size", "fields", "problem"),
    [
        (0, (LearnedField(ObservationFieldId(UUID(int=1)), ("puma",)),), "at least one pixel"),
        (8, (), "names at least one field"),
    ],
)
def test_a_classifier_refuses_what_it_cannot_name_boxes_with(
    input_size: int, fields: tuple[LearnedField, ...], problem: str
) -> None:
    with pytest.raises(ValueError, match=problem):
        BoxClassifier(input_size=input_size, fields=fields, detector_categories=(0,))


def test_a_sheet_lists_the_weights_of_its_classifiers_after_the_detectors_in_their_order() -> None:
    sheet = JobSheet.create(JobKind.INFERENCE, "run-1", [Path("detector.onnx")], [], _settings())
    species = BoxClassifier(8, (LearnedField(ObservationFieldId(UUID(int=1)), ("puma",)),), (0,))
    other = replace(species, input_size=16)

    named = sheet.with_classifiers([(Path("species.onnx"), species)]).with_classifiers(
        [(Path("b.onnx"), other)]
    )

    assert named.weights == (Path("detector.onnx"), Path("species.onnx"), Path("b.onnx"))
    assert named.classifiers == (species, other)
