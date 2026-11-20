"""Integration tests of training and scoring through the worker's own process and pipe.

The core's adapter starts the worker's entry point in a process of its own, as it does on a
computer that trains (S9 of D-1061). The process runs the worker's own runners with the tiny
network of tests/support/training.py, whose building prints a line to the standard output, as
PyTorch's exporter prints its progress, so the test also shows that such a line never reaches the
pipe to the core (D-1050).
"""

import sys
from pathlib import Path
from typing import Final

from pacha.models.adapters import WorkerProcess
from pacha.models.worker_messages import (
    Checkpointed,
    CropRole,
    Ended,
    JobKind,
    JobOutcome,
    JobSheet,
    RunSettings,
    Scored,
    Trained,
)
from tests.support.training import CROP_INPUT, SPECIES, Photos, Run
from tests.support.worker import WorkerResults

# The process imports PyTorch, which takes some seconds on a busy node, so a wait allows minutes.
_WAIT: Final = 180.0
_COMMAND: Final = (
    sys.executable,
    "-c",
    (
        "import sys; from pacha_worker.__main__ import main; "
        "from tests.support.training import process_runners; sys.exit(main(process_runners()))"
    ),
)


def _evaluation(photos: Photos, onnx: Path) -> JobSheet:
    """Give a sheet that scores a red photo and a blue one with the trained model."""
    scoring = [photos.crop(None, CropRole.SCORE), photos.crop(None, CropRole.SCORE, colour=1)]
    settings = RunSettings(input_size=CROP_INPUT, fields=(SPECIES,))
    media = [crop.medium for crop in scoring]
    sheet = JobSheet.create(JobKind.EVALUATION, "evaluation-1", [onnx], media, settings)
    return sheet.with_crops(scoring)


def test_the_worker_trains_a_model_and_then_scores_with_its_onnx_export(tmp_path: Path) -> None:
    photos = Photos(tmp_path)
    run = Run(tmp_path, epochs=30, rate=0.05)
    training = run.sheet([*photos.pair(), *photos.pair(CropRole.VALIDATE)])
    results = WorkerResults(_WAIT)

    with WorkerProcess(results, command=_COMMAND) as adapter:
        adapter.submit(training)
        (trained_end,) = results.wait_for_ends(1)
        (trained,) = [message for message in results.messages if isinstance(message, Trained)]
        adapter.submit(_evaluation(photos, trained.onnx))
        ends = results.wait_for_ends(2)

    assert trained_end == Ended(subject="run-1", outcome=JobOutcome.FINISHED)
    epochs = [message.epoch for message in results.messages if isinstance(message, Checkpointed)]
    assert epochs == list(range(1, 31))
    assert trained.weights.exists()
    assert trained.onnx.exists()
    assert ends[1] == Ended(subject="evaluation-1", outcome=JobOutcome.FINISHED)
    scored = [message for message in results.messages if isinstance(message, Scored)]
    best = [message.predictions[0].categories[0].category for message in scored]
    assert best == list(SPECIES.categories)
