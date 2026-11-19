"""Tests of the rules of the job sheet and of the messages between the core and the worker."""

import math
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from pacha.models import domain
from pacha.models.worker_messages import (
    FROM_WORKER,
    LOWEST_KEPT_SCORE,
    TO_WORKER,
    Detected,
    DetectedBox,
    Ended,
    FromWorker,
    JobKind,
    JobOutcome,
    JobSheet,
    MediumUnread,
    RunJob,
    RunSettings,
    StopJob,
    Timed,
    ToWorker,
)
from pacha.shared_kernel.dtos import Box

_PATHS = st.lists(st.sampled_from(["a", "b", "ñ", "c.jpg"]), min_size=1, max_size=3).map(
    lambda parts: Path(*parts)
)
_SUBJECTS = st.text(min_size=1, max_size=8)
_SHARES = st.floats(min_value=0.0, max_value=1.0)
_SETTINGS = st.builds(RunSettings, input_size=st.integers(1, 4096), lowest_score=_SHARES)
_SHEETS = st.builds(
    JobSheet,
    kind=st.sampled_from(JobKind),
    subject=_SUBJECTS,
    weights=st.lists(_PATHS, max_size=2).map(tuple),
    media_paths=st.lists(_PATHS, max_size=3).map(tuple),
    settings=_SETTINGS,
)
_BOXES = st.builds(
    DetectedBox,
    box=st.builds(Box, bbox_x=_SHARES, bbox_y=_SHARES, bbox_width=_SHARES, bbox_height=_SHARES),
    category=st.integers(0, 2),
    score=_SHARES,
)
_ENDS = st.one_of(
    st.builds(Ended, subject=_SUBJECTS, outcome=st.just(JobOutcome.FINISHED)),
    st.builds(Ended, subject=_SUBJECTS, outcome=st.just(JobOutcome.STOPPED)),
    st.builds(
        Ended,
        subject=_SUBJECTS,
        outcome=st.sampled_from([JobOutcome.FAILED, JobOutcome.REFUSED]),
        reason=st.text(max_size=20),
    ),
)
_FROM_WORKER: st.SearchStrategy[FromWorker] = st.one_of(
    st.builds(Detected, subject=_SUBJECTS, medium=_PATHS, boxes=st.lists(_BOXES).map(tuple)),
    st.builds(MediumUnread, subject=_SUBJECTS, medium=_PATHS, reason=st.text()),
    st.builds(
        Timed,
        subject=_SUBJECTS,
        minutes_per_1000_media=st.floats(min_value=0.0, allow_infinity=False),
    ),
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
    }


def test_only_the_proposals_of_a_sequence_and_a_timing_are_quick() -> None:
    assert {kind for kind in JobKind if kind.quick} == {JobKind.RECOMPUTE, JobKind.TIMING}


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
