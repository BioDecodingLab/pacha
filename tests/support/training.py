"""Invented crops, a tiny architecture and a fake training pack for the tests of training.

The tests train a network of a few hundred weights on invented photos, so a run of many epochs
takes well under a second on one thread. Every photo is a plain square of one colour, red for
the first category and blue for the second, so a network that learns tells them apart.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final
from uuid import UUID

import torch
from PIL import Image
from torch import nn

from pacha.models.worker_messages import (
    Crop,
    CropRole,
    FromWorker,
    JobKind,
    JobSheet,
    LearnedField,
    RunSettings,
    TrainingSettings,
)
from pacha.shared_kernel.dtos import Box
from pacha.shared_kernel.identifiers import BoundingBoxId, ObservationFieldId
from pacha_worker.pack import TrainingPackError
from pacha_worker.runners import Training, runners
from pacha_worker.scheduler import Runner, Scheduler
from pacha_worker.training import Architecture

TINY: Final = "Tiny"
"""The name under which the tests register the tiny architecture."""

CROP_INPUT: Final = 16
"""The side of a crop that the tiny network reads, in pixels."""

SPECIES: Final = LearnedField(
    field=ObservationFieldId(UUID(int=1)), categories=("Tapirus pinchaque", "Puma concolor")
)
"""An invented field of two species, the first red and the second blue in the photos."""

COLOURS: Final = ((200, 30, 30), (30, 30, 200))
"""The colour of the photos of each category."""

WHOLE: Final = Box(bbox_x=0.0, bbox_y=0.0, bbox_width=1.0, bbox_height=1.0)
"""A box that covers its whole photo."""


class _Tiny(nn.Module):
    """A convolution, a pooling and a last layer: enough to tell two colours apart."""

    def __init__(self, outputs: int) -> None:
        super().__init__()
        self.features = nn.Sequential(nn.Conv2d(3, 4, 3, padding=1), nn.ReLU())
        self.pool = nn.AdaptiveAvgPool2d(1)
        self.head = nn.Linear(4, outputs)

    def forward(self, images: torch.Tensor) -> torch.Tensor:
        pooled = self.pool(self.features(images)).flatten(1)
        result: torch.Tensor = self.head(pooled)
        return result


class _Failing(_Tiny):
    """The tiny network, which raises a chosen error at one call of its forward pass."""

    def __init__(self, outputs: int, call: int, error: Callable[[str], Exception]) -> None:
        super().__init__(outputs)
        self.calls = 0
        self.call = call
        self.error = error

    def forward(self, images: torch.Tensor) -> torch.Tensor:
        self.calls += 1
        if self.calls == self.call:
            problem = "invented failure of the graphics card"
            raise self.error(problem)
        return super().forward(images)


@dataclass(frozen=True)
class TinyArchitecture:
    """Builds the tiny network; a test may make its forward pass fail at one call.

    Attributes:
        fail_at_call: The call of the forward pass that fails, counted from 1; None for none.
        error: Makes the error that the failing call raises.
        prints: Whether building the network prints a line to the standard output.
    """

    fail_at_call: int | None = None
    error: Callable[[str], Exception] = torch.OutOfMemoryError
    prints: bool = False

    def build(self, size: str, outputs: int) -> nn.Module:
        """Build the tiny network; it comes in one size, whatever the size says."""
        del size  # The tiny network has one size only.
        if self.prints:
            # A library may print its progress to the standard output, as PyTorch's exporter
            # does, which the worker must keep off its pipe to the core.
            print("invented progress line of a library")  # noqa: T201  # The test needs a print.
        if self.fail_at_call is None:
            return _Tiny(outputs)
        return _Failing(outputs, self.fail_at_call, self.error)

    def replace_head(self, network: nn.Module, outputs: int) -> None:
        """Give the network a new last layer of the given outputs."""
        last = network.get_submodule("head")
        assert isinstance(last, nn.Linear)
        network.register_module("head", nn.Linear(last.in_features, outputs))


def tiny(architecture: TinyArchitecture | None = None) -> dict[str, Architecture]:
    """Give the architectures of a test: the tiny one alone."""
    return {TINY: TinyArchitecture() if architecture is None else architecture}


@dataclass
class FakePack:
    """A training pack that is installed, or missing, and counts its loads.

    Attributes:
        installed: Whether this computer holds the pack.
        loads: How many times a job asked for PyTorch.
    """

    installed: bool = True
    loads: int = 0

    def load(self) -> None:
        """Give PyTorch, which the tests' environment holds, or say that the pack is missing."""
        self.loads += 1
        if not self.installed:
            problem = "this computer lacks the training pack: invented absence"
            raise TrainingPackError(problem)


@dataclass
class Photos:
    """Writes invented photos of one colour per category under a test's folder.

    Attributes:
        folder: The test's own folder.
        written: The photos written so far.
    """

    folder: Path
    written: list[Path] = field(default_factory=list)

    def crop(
        self, category: int | None, role: CropRole = CropRole.TRAIN, *, colour: int | None = None
    ) -> Crop:
        """Write one photo and give its crop, whose answer is the category.

        Args:
            category: The answer, or None for a crop without one; it also picks the colour.
            role: What the job does with the crop.
            colour: The category whose colour the photo takes, when it differs from the answer.

        Returns:
            The crop that covers the whole photo.
        """
        painted = COLOURS[colour if colour is not None else (category or 0)]
        path = self.folder / f"photo-{len(self.written):03d}.png"
        Image.new("RGB", (24, 24), painted).save(path)
        self.written.append(path)
        answers = () if role is CropRole.SCORE else (category,)
        number = len(self.written)
        return Crop(BoundingBoxId(UUID(int=number)), path, WHOLE, role, answers)

    def pair(self, role: CropRole = CropRole.TRAIN) -> list[Crop]:
        """Write one photo of each category and give their crops."""
        return [self.crop(0, role), self.crop(1, role)]


@dataclass(frozen=True)
class Run:
    """The settings of an invented training run, with the folder that holds its files.

    Attributes:
        folder: The test's own folder.
        epochs: «Épocas».
        rate: The top of the learning rate.
        batch: The batch size.
        patience: The epochs without improvement before early stopping.
        seed: The seed of the run.
    """

    folder: Path
    epochs: int = 4
    rate: float = 0.05
    batch: int = 2
    patience: int = 10
    seed: int = 7

    def settings(
        self, *, from_scratch: bool = True, continued_from: Path | None = None
    ) -> TrainingSettings:
        """Give the run's training settings.

        Args:
            from_scratch: True for a run on the tiny architecture, False for a run from a base.
            continued_from: The checkpoint of the run that this run continues, if any.
        """
        return TrainingSettings(
            checkpoint=self.folder / "run" / "checkpoint.pt",
            model_folder=self.folder / "model",
            max_epochs=self.epochs,
            learning_rate=self.rate,
            batch_size=self.batch,
            seed=self.seed,
            patience=self.patience,
            architecture=TINY if from_scratch else None,
            model_size="S" if from_scratch else None,
            continued_from=continued_from,
        )

    def sheet(
        self,
        crops: Sequence[Crop],
        kind: JobKind = JobKind.TRAINING,
        settings: TrainingSettings | None = None,
        weights: Sequence[Path] = (),
        fields: Sequence[LearnedField] = (SPECIES,),
    ) -> JobSheet:
        """Give a sheet that trains the run on the crops."""
        run_settings = RunSettings(
            input_size=CROP_INPUT,
            fields=tuple(fields),
            training=self.settings() if settings is None else settings,
        )
        return JobSheet.create(kind, "run-1", list(weights), [], run_settings).with_crops(
            list(crops)
        )


def train_with(table: Mapping[JobKind, Runner], *sheets: JobSheet) -> list[FromWorker]:
    """Run each sheet through a scheduler, one after the other, and give every message.

    Args:
        table: The runner of each kind.
        sheets: The sheets, each run to its end before the next starts.

    Returns:
        The messages of every sheet, in order, the ends included.
    """
    messages: list[FromWorker] = []
    for sheet in sheets:
        scheduler = Scheduler(table)
        messages.extend(scheduler.order(sheet))
        while scheduler.busy:
            messages.extend(scheduler.step())
    return messages


def process_runners() -> dict[JobKind, Runner]:
    """Give the runners of a worker's process in a test: its own, with a chatty tiny network."""
    training = Training(
        pack=FakePack(), architectures=tiny(TinyArchitecture(prints=True)), threads=1
    )
    return runners(training=training)


def trainer(
    architecture: TinyArchitecture | None = None, pack: FakePack | None = None
) -> dict[JobKind, Runner]:
    """Give the runners of training on one thread, with the tiny architecture and a fake pack."""
    training = Training(
        pack=FakePack() if pack is None else pack, architectures=tiny(architecture), threads=1
    )
    return {JobKind.TRAINING: training, JobKind.RESUME: training}
