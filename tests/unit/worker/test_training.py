"""Tests of training: the loop, its rolling checkpoint, its stop reasons and its ONNX export.

Each test trains the tiny network of tests/support/training.py on invented photos in its own
folder, on one thread, so the tests run in parallel without sharing a file.
"""

from dataclasses import replace
from pathlib import Path
from typing import Final
from uuid import UUID

import numpy as np
import pytest
import torch

from pacha.models.worker_messages import (
    Checkpointed,
    Crop,
    CropRole,
    Ended,
    FieldMetricFigures,
    FromWorker,
    JobKind,
    JobOutcome,
    LearnedField,
    Trained,
    TrainingStop,
)
from pacha.shared_kernel.dtos import CategoryMetricFigure
from pacha.shared_kernel.enumerations import StopReason
from pacha.shared_kernel.identifiers import ObservationFieldId
from pacha_worker.crops import cut_all
from pacha_worker.scoring import OnnxClassifier
from pacha_worker.training import EfficientNetV2, load_model
from tests.support.training import (
    CROP_INPUT,
    SPECIES,
    FakePack,
    Photos,
    Run,
    TinyArchitecture,
    tiny,
    train_with,
    trainer,
)

EXPORT_TOLERANCE: Final = 1e-5
"""The largest difference allowed between an output of the ONNX export and of its original.

Both run the same operations in 32-bit floats, and only the order of the additions may differ.
"""

OVERFIT_LOSS: Final = 0.05
"""The mean loss below which the tiny network has learned its two crops by heart."""


def _checkpoints(messages: list[FromWorker]) -> list[Checkpointed]:
    return [message for message in messages if isinstance(message, Checkpointed)]


def _trained(messages: list[FromWorker]) -> Trained:
    (trained,) = [message for message in messages if isinstance(message, Trained)]
    return trained


def _end(messages: list[FromWorker]) -> Ended:
    assert isinstance(messages[-1], Ended)
    return messages[-1]


def _weights(path: Path) -> dict[str, torch.Tensor]:
    network, _ = load_model(path, tiny())
    return network.state_dict()


def _same(first: dict[str, torch.Tensor], second: dict[str, torch.Tensor]) -> bool:
    return first.keys() == second.keys() and all(
        torch.equal(first[name], second[name]) for name in first
    )


def _swapped(photos: Photos) -> list[Crop]:
    """Give validation crops that carry the other category's answer.

    Every epoch that learns the training crops raises their validation loss, so epoch 1 stays
    the best, and a network that tells the colours apart names both crops wrongly.
    """
    return [
        photos.crop(1, CropRole.VALIDATE, colour=0),
        photos.crop(0, CropRole.VALIDATE, colour=1),
    ]


def test_a_training_loop_overfits_one_small_batch_of_invented_crops(tmp_path: Path) -> None:
    photos = Photos(tmp_path)
    run = Run(tmp_path, epochs=60, rate=0.05)
    sheet = run.sheet([*photos.pair(), *photos.pair(CropRole.VALIDATE)])

    messages = train_with(trainer(), sheet)

    losses = [checkpoint.training_loss for checkpoint in _checkpoints(messages)]
    assert losses[-1] < OVERFIT_LOSS < losses[0]
    trained = _trained(messages)
    (figures,) = trained.figures
    assert figures.validation_accuracy == 1.0
    assert figures.macro_f1 == 1.0
    assert _end(messages).outcome is JobOutcome.FINISHED


def test_each_epoch_overwrites_the_single_checkpoint_before_it_reports_the_epoch(
    tmp_path: Path,
) -> None:
    photos = Photos(tmp_path)
    run = Run(tmp_path, epochs=3)
    sheet = run.sheet(photos.pair())
    training = trainer()[JobKind.TRAINING]
    epochs_on_disk: list[tuple[int, int]] = []

    for message in training(sheet):
        if isinstance(message, Checkpointed):
            content = torch.load(run.settings().checkpoint, weights_only=True)
            epochs_on_disk.append((message.epoch, content["epoch"]))

    assert epochs_on_disk == [(1, 1), (2, 2), (3, 3)]
    assert sorted(path.name for path in run.settings().checkpoint.parent.iterdir()) == [
        "checkpoint.pt"
    ]


def test_the_learning_rate_of_each_epoch_follows_the_schedule(tmp_path: Path) -> None:
    run = Run(tmp_path, epochs=5, rate=0.03)
    sheet = run.sheet(Photos(tmp_path).pair())

    rates = [checkpoint.learning_rate for checkpoint in _checkpoints(train_with(trainer(), sheet))]

    assert rates == pytest.approx([0.01, 0.02, 0.03, 0.015, 0.0])


def test_running_out_of_graphics_memory_fails_the_run_and_keeps_the_last_checkpoint(
    tmp_path: Path,
) -> None:
    photos = Photos(tmp_path)
    run = Run(tmp_path, epochs=6)
    sheet = run.sheet([*photos.pair(), *photos.pair(CropRole.VALIDATE)])
    # Each epoch calls the network once to train and once to validate, so call 5 trains epoch 3.
    failing = TinyArchitecture(fail_at_call=5, error=torch.OutOfMemoryError)

    messages = train_with(trainer(failing), sheet)

    assert [checkpoint.epoch for checkpoint in _checkpoints(messages)] == [1, 2]
    assert _end(messages) == Ended(
        subject="run-1",
        outcome=JobOutcome.FAILED,
        reason="the graphics card ran out of memory in epoch 3 with a batch of 2",
        stop_reason=StopReason.OUT_OF_GRAPHICS_MEMORY,
    )
    assert torch.load(run.settings().checkpoint, weights_only=True)["epoch"] == 2


def test_a_failure_of_the_graphics_card_fails_the_run_as_a_crash(tmp_path: Path) -> None:
    run = Run(tmp_path, epochs=3)
    sheet = run.sheet(Photos(tmp_path).pair())
    failing = TinyArchitecture(fail_at_call=2, error=torch.AcceleratorError)

    end = _end(train_with(trainer(failing), sheet))

    assert end.outcome is JobOutcome.FAILED
    assert end.stop_reason is StopReason.CRASH_OR_SHUTDOWN
    assert (
        end.reason == "the graphics card failed in epoch 2: invented failure of the graphics card"
    )


def test_a_retry_continues_from_the_checkpoint_and_trains_as_the_run_would_have(
    tmp_path: Path,
) -> None:
    photos = Photos(tmp_path / "photos")
    (tmp_path / "photos").mkdir()
    crops = [*photos.pair(), *photos.pair(CropRole.VALIDATE)]
    whole, stopped = Run(tmp_path / "whole"), Run(tmp_path / "stopped")
    failing = TinyArchitecture(fail_at_call=5)

    whole_messages = train_with(trainer(), whole.sheet(crops))
    failed = train_with(trainer(failing), stopped.sheet(crops))
    retried = train_with(trainer(), stopped.sheet(crops, JobKind.RESUME))

    assert _end(failed).stop_reason is StopReason.OUT_OF_GRAPHICS_MEMORY
    assert [checkpoint.epoch for checkpoint in _checkpoints(retried)] == [3, 4]
    assert _checkpoints(retried)[-1] == _checkpoints(whole_messages)[-1]
    assert _same(_weights(_trained(retried).weights), _weights(_trained(whole_messages).weights))


def test_a_retry_keeps_the_best_epoch_the_best_loss_and_the_count_of_early_stopping(
    tmp_path: Path,
) -> None:
    photos = Photos(tmp_path / "photos")
    (tmp_path / "photos").mkdir()
    crops = [*photos.pair(), *_swapped(photos)]
    whole = Run(tmp_path / "whole", epochs=10, patience=2)
    stopped = Run(tmp_path / "stopped", epochs=10, patience=2)
    # Call 15 trains epoch 8, so the stop leaves the checkpoint of epoch 7: best epoch 1 and a
    # count of 1, since epoch 7 is the first whose rate lies below half the top.
    failing = TinyArchitecture(fail_at_call=15)

    whole_messages = train_with(trainer(), whole.sheet(crops))
    train_with(trainer(failing), stopped.sheet(crops))
    on_disk = torch.load(stopped.settings().checkpoint, weights_only=True)
    retried = train_with(trainer(), stopped.sheet(crops, JobKind.RESUME))

    assert (on_disk["epoch"], on_disk["best_epoch"], on_disk["without_improvement"]) == (7, 1, 1)
    assert [checkpoint.epoch for checkpoint in _checkpoints(retried)] == [8]
    assert _checkpoints(retried) == _checkpoints(whole_messages)[7:]
    trained = _trained(retried)
    assert (trained.kept_epoch, trained.last_epoch) == (1, 8)
    assert trained.stop is TrainingStop.EARLY_STOPPING
    assert _same(_weights(trained.weights), _weights(_trained(whole_messages).weights))


def test_a_retry_of_a_run_continued_from_another_continues_from_its_own_checkpoint(
    tmp_path: Path,
) -> None:
    photos = Photos(tmp_path / "photos")
    (tmp_path / "photos").mkdir()
    first = Run(tmp_path / "first", epochs=4)
    train_with(trainer(), first.sheet([*photos.pair(), *photos.pair(CropRole.VALIDATE)]))
    crops = [*photos.pair(), *_swapped(photos)]
    whole, stopped = Run(tmp_path / "whole"), Run(tmp_path / "stopped")
    other = first.settings().checkpoint
    whole_sheet = whole.sheet(crops, settings=whole.settings(continued_from=other))
    stopped_settings = stopped.settings(continued_from=other)
    # Call 5 trains epoch 3, so the stopped run has written its own checkpoint of epoch 2.
    failing = TinyArchitecture(fail_at_call=5)

    whole_messages = train_with(trainer(), whole_sheet)
    train_with(trainer(failing), stopped.sheet(crops, settings=stopped_settings))
    retried = train_with(trainer(), stopped.sheet(crops, JobKind.RESUME, settings=stopped_settings))

    assert [checkpoint.epoch for checkpoint in _checkpoints(retried)] == [3, 4]
    assert _checkpoints(retried) == _checkpoints(whole_messages)[2:]
    trained = _trained(retried)
    assert (trained.kept_epoch, trained.last_epoch) == (0, 4)
    best = torch.load(first.settings().checkpoint, weights_only=True)["best"]
    assert _same(_weights(trained.weights), best)


def test_a_retry_of_a_run_stopped_in_its_first_epoch_starts_again_from_epoch_1(
    tmp_path: Path,
) -> None:
    run = Run(tmp_path, epochs=2)
    sheet = run.sheet(Photos(tmp_path).pair(), JobKind.RESUME)

    messages = train_with(trainer(), sheet)

    assert [checkpoint.epoch for checkpoint in _checkpoints(messages)] == [1, 2]


def test_a_damaged_checkpoint_fails_the_retry_with_its_stop_reason(tmp_path: Path) -> None:
    run = Run(tmp_path, epochs=2)
    run.settings().checkpoint.parent.mkdir()
    run.settings().checkpoint.write_bytes(b"not a checkpoint")
    sheet = run.sheet(Photos(tmp_path).pair(), JobKind.RESUME)

    end = _end(train_with(trainer(), sheet))

    assert end.outcome is JobOutcome.FAILED
    assert end.stop_reason is StopReason.CHECKPOINT_DAMAGED


def test_a_computer_without_the_training_pack_refuses_the_sheet_with_its_stop_reason(
    tmp_path: Path,
) -> None:
    run = Run(tmp_path)
    pack = FakePack(installed=False)

    messages = train_with(trainer(pack=pack), run.sheet(Photos(tmp_path).pair()))

    assert messages == [
        Ended(
            subject="run-1",
            outcome=JobOutcome.REFUSED,
            reason="this computer lacks the training pack: invented absence",
            stop_reason=StopReason.TRAINING_PACK_NOT_DOWNLOADED,
        )
    ]
    assert pack.loads == 1
    assert not run.settings().checkpoint.exists()


def test_early_stopping_counts_only_below_half_the_top_rate_and_keeps_the_best_epoch(
    tmp_path: Path,
) -> None:
    photos = Photos(tmp_path)
    run = Run(tmp_path, epochs=10, patience=1)
    sheet = run.sheet([*photos.pair(), *_swapped(photos)])

    messages = train_with(trainer(), sheet)

    # Over 10 epochs the rate first falls below half its top at epoch 7, so the count of one
    # epoch stops the run there.
    counts = [checkpoint.epochs_without_improvement for checkpoint in _checkpoints(messages)]
    assert counts == [0, 0, 0, 0, 0, 0, 1]
    trained = _trained(messages)
    assert (trained.kept_epoch, trained.last_epoch) == (1, 7)
    assert trained.stop is TrainingStop.EARLY_STOPPING
    best = torch.load(run.settings().checkpoint, weights_only=True)["best"]
    assert _same(_weights(trained.weights), best)


def test_each_epoch_reports_the_validation_figures_of_its_own_weights(tmp_path: Path) -> None:
    photos = Photos(tmp_path)
    run = Run(tmp_path, epochs=10, patience=1)
    sheet = run.sheet([*photos.pair(), *_swapped(photos)])

    messages = train_with(trainer(), sheet)

    # By epoch 7 the network tells red from blue, so it names both swapped crops wrongly.
    wrong = FieldMetricFigures(
        field=SPECIES.field,
        validation_accuracy=0.0,
        macro_f1=0.0,
        categories=tuple(
            CategoryMetricFigure(category=name, precision=0.0, recall=0.0, f1=0.0)
            for name in SPECIES.categories
        ),
    )
    checkpoints = _checkpoints(messages)
    assert checkpoints[-1].epoch == 7
    assert checkpoints[-1].figures == (wrong,)
    trained = _trained(messages)
    assert trained.kept_epoch == 1
    assert trained.figures == checkpoints[0].figures
    assert trained.figures != (wrong,)


def test_a_run_without_validation_keeps_its_last_epoch(tmp_path: Path) -> None:
    run = Run(tmp_path, epochs=3)

    messages = train_with(trainer(), run.sheet(Photos(tmp_path).pair()))

    assert all(checkpoint.figures == () for checkpoint in _checkpoints(messages))
    trained = _trained(messages)
    assert (trained.kept_epoch, trained.last_epoch) == (3, 3)
    assert trained.stop is TrainingStop.LAST_EPOCH
    assert trained.figures == ()
    final = torch.load(run.settings().checkpoint, weights_only=True)["state"]
    assert _same(_weights(trained.weights), final)


def test_a_new_run_from_a_checkpoint_keeps_its_best_weights_and_starts_its_schedule_over(
    tmp_path: Path,
) -> None:
    photos = Photos(tmp_path)
    first = Run(tmp_path / "first", epochs=4)
    train_with(trainer(), first.sheet([*photos.pair(), *photos.pair(CropRole.VALIDATE)]))
    second = Run(tmp_path / "second", epochs=2)
    settings = second.settings(continued_from=first.settings().checkpoint)
    crops = [*photos.pair(), *_swapped(photos)]

    messages = train_with(trainer(), second.sheet(crops, settings=settings))

    assert _checkpoints(messages)[0].learning_rate == pytest.approx(second.rate / 3)
    trained = _trained(messages)
    assert trained.kept_epoch == 0
    best = torch.load(first.settings().checkpoint, weights_only=True)["best"]
    assert _same(_weights(trained.weights), best)


def test_fine_tuning_gives_the_last_layer_one_output_per_category_of_the_run(
    tmp_path: Path,
) -> None:
    photos = Photos(tmp_path)
    base = _trained(train_with(trainer(), Run(tmp_path / "base").sheet(photos.pair())))
    three = LearnedField(
        field=ObservationFieldId(UUID(int=2)), categories=("Adulto", "Juvenil", "Cría")
    )
    run = Run(tmp_path / "tuned", epochs=1)
    settings = run.settings(from_scratch=False)
    sheet = run.sheet(photos.pair(), settings=settings, weights=[base.weights], fields=[three])

    tuned = _trained(train_with(trainer(), sheet))

    network, about = load_model(tuned.weights, tiny())
    assert about.categories == (three.categories,)
    assert network.state_dict()["head.weight"].shape == (3, 4)
    base_features = _weights(base.weights)["features.0.weight"]
    assert network.state_dict()["features.0.weight"].shape == base_features.shape


def test_an_unreadable_medium_fails_the_run_as_missing_media(tmp_path: Path) -> None:
    photos = Photos(tmp_path)
    crops = photos.pair()
    crops[1].medium.write_bytes(b"no photo")
    run = Run(tmp_path, epochs=1)

    end = _end(train_with(trainer(), run.sheet(crops)))

    assert end.stop_reason is StopReason.MEDIA_MISSING_OR_CHANGED


def test_crops_whose_answers_do_not_match_the_fields_fail_the_sheet(tmp_path: Path) -> None:
    photos = Photos(tmp_path)
    crop = photos.crop(0)
    run = Run(tmp_path)
    sheet = run.sheet([replace(crop, answers=(0, 1))])

    end = _end(train_with(trainer(), sheet))

    assert end.outcome is JobOutcome.FAILED
    assert end.stop_reason is None
    assert end.reason is not None
    assert "do not match the 1 fields" in end.reason


def test_the_onnx_export_gives_the_outputs_of_its_pytorch_original(tmp_path: Path) -> None:
    photos = Photos(tmp_path)
    trained = _trained(train_with(trainer(), Run(tmp_path, epochs=3).sheet(photos.pair())))
    network, _ = load_model(trained.weights, tiny())
    crops = [photos.crop(0, CropRole.SCORE), photos.crop(1, CropRole.SCORE), photos.crop(0)]
    pixels = cut_all(crops, CROP_INPUT)

    with torch.no_grad():
        original = network.eval()(torch.from_numpy(pixels)).numpy()
    exported = OnnxClassifier(trained.onnx).outputs(pixels)

    assert exported.shape == original.shape == (3, 2)
    assert np.abs(exported - original).max() <= EXPORT_TOLERANCE


def test_efficientnet_v2_builds_its_small_size_and_replaces_its_last_layer() -> None:
    torch.set_num_threads(1)
    architecture = EfficientNetV2()
    network = architecture.build("S", 9)

    architecture.replace_head(network, 3)

    with torch.no_grad():
        outputs = network.eval()(torch.zeros(1, 3, 32, 32))
    assert outputs.shape == (1, 3)


def test_efficientnet_v2_refuses_a_size_that_pacha_does_not_ship() -> None:
    with pytest.raises(ValueError, match=r"sizes \['L', 'M', 'S'\], not XL"):
        EfficientNetV2().build("XL", 2)
