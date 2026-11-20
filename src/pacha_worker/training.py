"""Training: a classifier learns its fields from the crops of a job sheet, with PyTorch.

PyTorch trains the models (D-1045), and only a computer with the training pack holds it (S5 of
D-1061), so the worker imports this module only once the pack has loaded. A run starts from a
base model, whose last layer it replaces when the categories differ (D-847), or from an
architecture that PACHA ships (D-848). After each epoch it overwrites its single rolling
checkpoint, which holds the last epoch's state, the best weights so far and the count of early
stopping, so that a retry loses at most the epoch in progress (D-119, D-821, D-815). It then
reports the epoch's losses, rate and validation figures, which UC-30 shows per epoch. At its end
the run writes the model of its best epoch, or of its last epoch without validation (D-975), and
exports it to ONNX, so that every computer runs it with ONNX Runtime (D-1045). A failure of the
graphics card ends the job with the stop reason that UC-29 E19 and E20 show.
"""

# torch.load with weights_only reads pickle's format through a restricted unpickler, which raises
# pickle's error for any object beyond tensors and plain values, so a file cannot run code.
import pickle  # nosec B403  # Only the error class is caught; this module unpickles nothing.
from collections.abc import Callable, Generator, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Protocol, Self, cast

import numpy as np
import torch
from torch import nn
from torch.nn import functional
from torchvision import models  # type: ignore[import-untyped]  # torchvision ships no types.

from pacha.models.worker_messages import (
    Checkpointed,
    Crop,
    CropRole,
    FieldMetricFigures,
    JobKind,
    JobSheet,
    LearnedField,
    Trained,
    TrainingSettings,
    TrainingStop,
)
from pacha.shared_kernel.enumerations import StopReason
from pacha_worker.crops import cut_all
from pacha_worker.detection import UNREADABLE
from pacha_worker.figures import field_figures, field_slices
from pacha_worker.schedule import Progress, counts_toward_stopping, learning_rate
from pacha_worker.scheduler import JobError, Steps

type StateDict = dict[str, torch.Tensor]
"""The weights of a network, by the name of each layer's tensor."""

type Epoch[T] = Generator[None, None, T]
"""One pass over crops, which pauses after each batch and returns its result."""

IGNORED: Final = -100
"""The label of a crop without an answer for a field, which the loss leaves out."""

MODEL_WEIGHTS: Final = "model.pt"
"""The file of a trained model's PyTorch weights, in the sheet's model folder."""

MODEL_ONNX: Final = "model.onnx"
"""The file of a trained model's ONNX export, in the sheet's model folder."""

ONNX_INPUT: Final = "image"
"""The name of the ONNX export's input: crops of shape [batch, 3, size, size] from 0 to 1."""

ONNX_OUTPUT: Final = "logits"
"""The name of the ONNX export's output: one row of outputs per crop."""

_EXAMPLE_BATCH: Final = 2
"""The batch of the export's example; PyTorch's exporter fixes a dimension of 1 for good."""


class Architecture(Protocol):
    """The design of a network that PACHA ships, which a run trains from scratch (D-848)."""

    def build(self, size: str, outputs: int) -> nn.Module:
        """Build a network of one size, with fresh weights and the given number of outputs."""

    def replace_head(self, network: nn.Module, outputs: int) -> None:
        """Replace the network's last layer with one of the given number of outputs (D-847)."""


_EFFICIENTNET_V2: Final[Mapping[str, Callable[..., nn.Module]]] = {
    "S": models.efficientnet_v2_s,
    "M": models.efficientnet_v2_m,
    "L": models.efficientnet_v2_l,
}


class EfficientNetV2:
    """EfficientNetV2 in its small, medium and large sizes, S, M and L, as torchvision builds it."""

    def build(self, size: str, outputs: int) -> nn.Module:
        """Build the network of one size with fresh weights.

        Args:
            size: S, M or L.
            outputs: The outputs of the last layer.

        Returns:
            The network.

        Raises:
            ValueError: PACHA ships no such size.
        """
        if size not in _EFFICIENTNET_V2:
            problem = f"EfficientNetV2 comes in sizes {sorted(_EFFICIENTNET_V2)}, not {size}"
            raise ValueError(problem)
        return _EFFICIENTNET_V2[size](weights=None, num_classes=outputs)

    def replace_head(self, network: nn.Module, outputs: int) -> None:
        """Replace the last layer of the network's classifier.

        Args:
            network: A network that this architecture built.
            outputs: The outputs of the new last layer.
        """
        classifier = cast("nn.Sequential", network.get_submodule("classifier"))
        last = cast("nn.Linear", classifier[-1])
        classifier[-1] = nn.Linear(last.in_features, outputs)


ARCHITECTURES: Final[Mapping[str, Architecture]] = {"EfficientNetV2": EfficientNetV2()}
"""The architectures that PACHA ships, by name; a new one is one class and one line.

C13 of D-1066 extends the worker by a new class and one line in a table, without editing the loop.
"""


@dataclass(frozen=True, slots=True)
class ModelFile:
    """What a trained model's weights file says of its network, beside the weights.

    Attributes:
        architecture: The architecture, such as EfficientNetV2.
        model_size: The size, such as S.
        categories: The categories of each field, in the order of the outputs.
        input_size: The side of the square input, in pixels.
    """

    architecture: str
    model_size: str
    categories: tuple[tuple[str, ...], ...]
    input_size: int

    @property
    def outputs(self) -> int:
        """Count the network's outputs: every category of every field."""
        return sum(len(names) for names in self.categories)


def save_model(path: Path, network: nn.Module, about: ModelFile) -> None:
    """Write a model's weights with what they belong to, replacing the file whole.

    Args:
        path: The weights file.
        network: The network whose weights to write.
        about: The network's architecture, size, categories and input size.
    """
    content = {
        "architecture": about.architecture,
        "model_size": about.model_size,
        "categories": [list(names) for names in about.categories],
        "input_size": about.input_size,
        "state": _on_processor(network.state_dict()),
    }
    _replace_whole(path, content)


def load_model(
    path: Path, architectures: Mapping[str, Architecture]
) -> tuple[nn.Module, ModelFile]:
    """Read a model that the worker wrote and build its network.

    Args:
        path: The weights file.
        architectures: The architectures that PACHA ships.

    Returns:
        The network with its weights, and what the file says of it.

    Raises:
        ValueError: The file names an architecture that PACHA does not ship.
    """
    # weights_only reads tensors, numbers, texts, lists and maps and refuses any other object,
    # so a weights file cannot run code when the worker opens it.
    content = cast("dict[str, object]", torch.load(path, map_location="cpu", weights_only=True))
    categories = cast("list[list[str]]", content["categories"])
    about = ModelFile(
        architecture=cast("str", content["architecture"]),
        model_size=cast("str", content["model_size"]),
        categories=tuple(tuple(names) for names in categories),
        input_size=cast("int", content["input_size"]),
    )
    network = _architecture(about.architecture, architectures).build(
        about.model_size, about.outputs
    )
    network.load_state_dict(cast("StateDict", content["state"]))
    return network, about


def export_onnx(network: nn.Module, input_size: int, path: Path) -> None:
    """Export a network to ONNX, with a batch of any size, replacing the file whole.

    Args:
        network: The network, which this function moves to the processor.
        input_size: The side of the square input, in pixels.
        path: The ONNX file.
    """
    network = network.to("cpu").eval()
    example = torch.zeros(_EXAMPLE_BATCH, 3, input_size, input_size)
    batch = torch.export.Dim("batch")
    program = torch.onnx.export(
        network,
        (example,),
        dynamo=True,
        verbose=False,
        input_names=[ONNX_INPUT],
        output_names=[ONNX_OUTPUT],
        dynamic_shapes=({0: batch},),
        external_data=False,
    )
    if program is None:
        problem = "PyTorch's exporter gave no ONNX program"
        raise RuntimeError(problem)
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(f"{path.name}.partial")
    program.save(str(partial))
    partial.replace(path)


def train(sheet: JobSheet, architectures: Mapping[str, Architecture], threads: int) -> Steps:
    """Train a run, or continue it from its checkpoint, epoch by epoch.

    Args:
        sheet: A sheet of kind Training, or of kind Resume for a run to continue, with its
            training settings, its fields and its crops.
        architectures: The architectures that PACHA ships.
        threads: The processor threads that PyTorch may use.

    Yields:
        None after each batch, each epoch's checkpoint, and finally the trained model.

    Raises:
        ValueError: The sheet lacks its training settings or fields, holds a crop whose answers
            do not match the fields, or names its base model and architecture wrongly.
        JobError: The graphics card ran out of memory or failed, a medium could not be read,
            or the checkpoint could not be read.
    """
    settings = _settings_of(sheet)
    torch.set_num_threads(threads)
    learning, validating = _crops_of(sheet)
    run = _Run.start(sheet, settings, architectures)
    with _stop_reasons(settings, run):
        while run.epoch < settings.max_epochs and not run.stops(validating):
            yield (yield from run.train_one(learning, validating))
        trained = yield from run.finish(validating)
    yield trained


def _settings_of(sheet: JobSheet) -> TrainingSettings:
    settings = sheet.settings.training
    if settings is None or not sheet.settings.fields:
        problem = "a training sheet carries its training settings and the fields it learns"
        raise ValueError(problem)
    return settings


def _crops_of(sheet: JobSheet) -> tuple[list[Crop], list[Crop]]:
    """Split the sheet's crops into those to train on and those to validate on, checked."""
    fields = sheet.settings.fields
    for crop in sheet.crops:
        if crop.role is not CropRole.SCORE and not _answers_fit(crop, fields):
            problem = f"the answers of crop {crop.crop} do not match the {len(fields)} fields"
            raise ValueError(problem)
    learning = [crop for crop in sheet.crops if crop.role is CropRole.TRAIN]
    validating = [crop for crop in sheet.crops if crop.role is CropRole.VALIDATE]
    if not any(_answered(crop) for crop in learning):
        problem = "a run trains on at least one crop with an answer"
        raise ValueError(problem)
    if validating and not any(_answered(crop) for crop in validating):
        problem = "a run's validation crops carry at least one answer"
        raise ValueError(problem)
    return learning, validating


def _answers_fit(crop: Crop, fields: Sequence[LearnedField]) -> bool:
    if len(crop.answers) != len(fields):
        return False
    return all(
        answer is None or 0 <= answer < len(learned.categories)
        for answer, learned in zip(crop.answers, fields, strict=True)
    )


def _answered(crop: Crop) -> bool:
    return any(answer is not None for answer in crop.answers)


@contextmanager
def _stop_reasons(settings: TrainingSettings, run: "_Run") -> Iterator[None]:
    """Turn the failures that UC-29 names into the stop reason the core records."""
    try:
        yield
    except torch.OutOfMemoryError as error:
        # The run keeps its last good checkpoint, and the core proposes a smaller batch instead
        # of a retry with the same one (UC-29 E20, D-923).
        problem = (
            f"the graphics card ran out of memory in epoch {run.epoch + 1} "
            f"with a batch of {settings.batch_size}"
        )
        raise JobError(problem, StopReason.OUT_OF_GRAPHICS_MEMORY) from error
    except torch.AcceleratorError as error:
        # A failure of the graphics card's driver interrupts the run, and the core counts the
        # crashes in a row to name a repeated crash (UC-29 E3, E19).
        problem = f"the graphics card failed in epoch {run.epoch + 1}: {error}"
        raise JobError(problem, StopReason.CRASH_OR_SHUTDOWN) from error


@dataclass(slots=True)
class _Run:
    """The state of one run while it trains: its network, its optimiser and its progress.

    Attributes:
        sheet: The job sheet.
        network: The network, on the device that trains it.
        about: What the network's weights file will say of it.
        optimiser: AdamW over the network's weights.
        progress: Where the run stands toward early stopping.
        best: The weights of the best epoch, on the processor; None before the first.
        epoch: The last epoch finished, 0 before the first.
    """

    sheet: JobSheet
    network: nn.Module
    about: ModelFile
    optimiser: torch.optim.AdamW
    progress: Progress
    best: StateDict | None
    epoch: int

    @classmethod
    def start(
        cls,
        sheet: JobSheet,
        settings: TrainingSettings,
        architectures: Mapping[str, Architecture],
    ) -> Self:
        """Build the run's network and continue from a checkpoint where the sheet asks.

        A retry continues the same run from its own checkpoint, with its count of early stopping
        (D-923). A run stopped in its first epoch has no checkpoint yet and starts again from
        epoch 1 (UC-29 E3). A new run from another run's checkpoint keeps that run's best
        weights and best loss, and starts its schedule and its count over (UC-29 V4).
        """
        torch.manual_seed(settings.seed)
        network, about = _network(sheet, settings, architectures)
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        network.to(device)
        optimiser = torch.optim.AdamW(network.parameters(), lr=settings.learning_rate)
        run = cls(sheet, network, about, optimiser, Progress(), None, 0)
        if sheet.kind is JobKind.RESUME and settings.checkpoint.exists():
            run.resume(settings.checkpoint)
        elif settings.continued_from is not None:
            run.continue_from(settings.continued_from)
        return run

    def resume(self, path: Path) -> None:
        """Take the state of the run's own checkpoint, its optimiser and count included."""
        with _readable(path):
            content = _read_checkpoint(path)
            self.network.load_state_dict(cast("StateDict", content["state"]))
            self.optimiser.load_state_dict(cast("dict[str, object]", content["optimiser"]))
            self.best = cast("StateDict | None", content["best"])
            self.epoch = cast("int", content["epoch"])
            self.progress = Progress(
                best_loss=cast("float | None", content["best_loss"]),
                best_epoch=cast("int | None", content["best_epoch"]),
                without_improvement=cast("int", content["without_improvement"]),
            )

    def continue_from(self, path: Path) -> None:
        """Take another run's best weights and best loss, or its last weights without them."""
        with _readable(path):
            content = _read_checkpoint(path)
            best = cast("StateDict | None", content["best"])
            self.network.load_state_dict(
                cast("StateDict", content["state"]) if best is None else best
            )
            best_loss = cast("float | None", content["best_loss"])
            if best is not None and best_loss is not None:
                self.best = best
                self.progress = Progress(best_loss=best_loss, best_epoch=0)

    @property
    def settings(self) -> TrainingSettings:
        """The sheet's training settings."""
        return _settings_of(self.sheet)

    @property
    def device(self) -> torch.device:
        """The graphics card when PyTorch found one at the start, else the processor."""
        return next(self.network.parameters()).device

    def stops(self, validating: Sequence[Crop]) -> bool:
        """Tell whether early stopping has ended the run; a run without validation never stops."""
        return bool(validating) and self.progress.stops(self.settings.patience)

    def train_one(self, learning: list[Crop], validating: list[Crop]) -> Epoch[Checkpointed]:
        """Train the next epoch at its rate, validate it, and overwrite the rolling checkpoint."""
        settings = self.settings
        epoch = self.epoch + 1
        rate = learning_rate(epoch, settings.max_epochs, settings.learning_rate)
        for group in self.optimiser.param_groups:
            group["lr"] = rate
        # Each epoch draws its order and its random layers from the run's seed and the epoch's
        # number, so a retry trains each epoch as the run would have without the stop.
        torch.manual_seed(_epoch_seed(settings.seed, epoch))
        order = np.random.default_rng([settings.seed, epoch]).permutation(len(learning))
        training_loss = yield from self._learn([learning[index] for index in order])
        validation_loss: float | None = None
        figures: tuple[FieldMetricFigures, ...] = ()
        if validating:
            validation_loss, predicted = yield from self._measure(validating)
            figures = self._figures(predicted, validating)
            counts = counts_toward_stopping(epoch, settings.max_epochs, settings.learning_rate)
            self.progress = self.progress.after(epoch, validation_loss, counts=counts)
            if self.progress.improved_at(epoch):
                self.best = _on_processor(self.network.state_dict())
        self.epoch = epoch
        self._save_checkpoint()
        return Checkpointed(
            subject=self.sheet.subject,
            epoch=epoch,
            learning_rate=rate,
            training_loss=training_loss,
            validation_loss=validation_loss,
            best_epoch=self.progress.best_epoch,
            epochs_without_improvement=self.progress.without_improvement,
            figures=figures,
        )

    def finish(self, validating: list[Crop]) -> Epoch[Trained]:
        """Write the kept model and its ONNX export, with its validation figures (D-975)."""
        early = self.stops(validating)
        kept_epoch = self.epoch
        if validating and self.best is not None and self.progress.best_epoch is not None:
            self.network.load_state_dict(self.best)
            kept_epoch = self.progress.best_epoch
        figures: tuple[FieldMetricFigures, ...] = ()
        if validating:
            _, predicted = yield from self._measure(validating)
            figures = self._figures(predicted, validating)
        weights = self.settings.model_folder / MODEL_WEIGHTS
        onnx = self.settings.model_folder / MODEL_ONNX
        save_model(weights, self.network, self.about)
        export_onnx(self.network, self.about.input_size, onnx)
        return Trained(
            subject=self.sheet.subject,
            weights=weights,
            onnx=onnx,
            kept_epoch=kept_epoch,
            last_epoch=self.epoch,
            stop=TrainingStop.EARLY_STOPPING if early else TrainingStop.LAST_EPOCH,
            figures=figures,
        )

    def _figures(
        self, predicted: list[list[int]], validating: list[Crop]
    ) -> tuple[FieldMetricFigures, ...]:
        """Measure each learned field from the category predicted for each validation crop."""
        return tuple(
            field_figures(learned, predicted[index], [crop.answers[index] for crop in validating])
            for index, learned in enumerate(self.sheet.settings.fields)
        )

    def _save_checkpoint(self) -> None:
        content = {
            "epoch": self.epoch,
            "state": _on_processor(self.network.state_dict()),
            "optimiser": self.optimiser.state_dict(),
            "best": self.best,
            "best_loss": self.progress.best_loss,
            "best_epoch": self.progress.best_epoch,
            "without_improvement": self.progress.without_improvement,
        }
        _replace_whole(self.settings.checkpoint, content)

    def _learn(self, crops: list[Crop]) -> Epoch[float]:
        """Train on each batch once and give the mean loss per answer."""
        settings = self.settings
        self.network.train()
        total, answers = 0.0, 0
        for start in range(0, len(crops), settings.batch_size):
            images, labels = self._tensors(crops[start : start + settings.batch_size])
            self.optimiser.zero_grad()
            loss, counted = _loss(self.network(images), labels, self.sheet.settings.fields)
            if counted:
                torch.autograd.backward(loss / counted)
                self.optimiser.step()
            total += float(loss.item())
            answers += counted
            yield None
        return total / answers if answers else 0.0

    def _measure(self, crops: list[Crop]) -> Epoch[tuple[float, list[list[int]]]]:
        """Give the mean loss per answer and each field's predicted category for each crop."""
        settings = self.settings
        fields = self.sheet.settings.fields
        self.network.eval()
        total, answers = 0.0, 0
        predicted: list[list[int]] = [[] for _ in fields]
        with torch.no_grad():
            for start in range(0, len(crops), settings.batch_size):
                images, labels = self._tensors(crops[start : start + settings.batch_size])
                outputs = self.network(images)
                loss, counted = _loss(outputs, labels, fields)
                total += float(loss.item())
                answers += counted
                for index, (_, part) in enumerate(field_slices(fields)):
                    predicted[index].extend(outputs[:, part].argmax(dim=1).tolist())
                yield None
        return total / answers, predicted

    def _tensors(self, crops: Sequence[Crop]) -> tuple[torch.Tensor, torch.Tensor]:
        try:
            pixels = cut_all(crops, self.about.input_size)
        except UNREADABLE as error:
            # A medium that changed or left this computer since the core checked the version
            # stops the run with the reason of UC-29 E11.
            problem = f"a medium of {self.sheet.subject} cannot be read: {error}"
            raise JobError(problem, StopReason.MEDIA_MISSING_OR_CHANGED) from error
        images = torch.from_numpy(pixels).to(self.device)
        rows = [
            [IGNORED if answer is None else answer for answer in crop.answers] for crop in crops
        ]
        labels = torch.tensor(rows, dtype=torch.long, device=self.device)
        return images, labels


def _network(
    sheet: JobSheet, settings: TrainingSettings, architectures: Mapping[str, Architecture]
) -> tuple[nn.Module, ModelFile]:
    """Build the run's network from its base model or from its architecture, never both (D-848)."""
    fields = sheet.settings.fields
    categories = tuple(learned.categories for learned in fields)
    bases = [path for path in sheet.weights if path.suffix.lower() == ".pt"]
    from_scratch = settings.architecture is not None
    if (from_scratch and bases) or (not from_scratch and len(bases) != 1):
        problem = "a run starts from one base model's weights or from an architecture, not both"
        raise ValueError(problem)
    if settings.architecture is None or settings.model_size is None:
        network, base = load_model(bases[0], architectures)
        about = ModelFile(base.architecture, base.model_size, categories, sheet.settings.input_size)
        if base.categories != categories:
            # Fine-tuning keeps what the base learned about images and gives the last layer one
            # output per category of the fields the run learns (D-847).
            _architecture(base.architecture, architectures).replace_head(network, about.outputs)
        return network, about
    about = ModelFile(
        settings.architecture, settings.model_size, categories, sheet.settings.input_size
    )
    architecture = _architecture(settings.architecture, architectures)
    return architecture.build(settings.model_size, about.outputs), about


def _architecture(name: str, architectures: Mapping[str, Architecture]) -> Architecture:
    if name not in architectures:
        problem = f"PACHA ships the architectures {sorted(architectures)}, not {name}"
        raise ValueError(problem)
    return architectures[name]


def _loss(
    outputs: torch.Tensor, labels: torch.Tensor, fields: Sequence[LearnedField]
) -> tuple[torch.Tensor, int]:
    """Add each field's cross-entropy over the crops with an answer for it."""
    total = outputs.new_zeros(())
    for index, (_, part) in enumerate(field_slices(fields)):
        total = total + functional.cross_entropy(
            outputs[:, part], labels[:, index], ignore_index=IGNORED, reduction="sum"
        )
    return total, int((labels != IGNORED).sum().item())


def _epoch_seed(seed: int, epoch: int) -> int:
    return int(np.random.SeedSequence([seed, epoch]).generate_state(1)[0])


def _on_processor(state: Mapping[str, torch.Tensor]) -> StateDict:
    return {name: tensor.detach().to("cpu").clone() for name, tensor in state.items()}


def _replace_whole(path: Path, content: object) -> None:
    """Write a file beside the old one, then put it in its place in one step.

    A stop while the file is written leaves the last good file whole, so a retry finds the
    checkpoint of the last finished epoch (D-577).
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(f"{path.name}.partial")
    torch.save(content, partial)
    partial.replace(path)


_CHECKPOINT_KEYS: Final = frozenset(
    {"epoch", "state", "optimiser", "best", "best_loss", "best_epoch", "without_improvement"}
)


def _read_checkpoint(path: Path) -> dict[str, object]:
    content = torch.load(path, map_location="cpu", weights_only=True)
    if not isinstance(content, dict) or not set(content) >= _CHECKPOINT_KEYS:
        problem = f"the checkpoint {path} lacks the parts of a run's checkpoint"
        raise ValueError(problem)
    return cast("dict[str, object]", content)


@contextmanager
def _readable(path: Path) -> Iterator[None]:
    """Turn a checkpoint that cannot be read into the stop reason of a damaged checkpoint."""
    try:
        yield
    except (OSError, EOFError, RuntimeError, ValueError, KeyError, pickle.UnpicklingError) as error:
        # A damaged checkpoint ends the run Failed, with no retry (UC-29 E3, D-936).
        problem = f"the checkpoint {path} cannot be read: {error}"
        raise JobError(problem, StopReason.CHECKPOINT_DAMAGED) from error
